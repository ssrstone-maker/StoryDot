"""Append-only episode versions; no remote overwrite, propagation of deletions or database upload."""
import json,uuid,time,re
from drive_api import name,unpack,is_trial
from phone_sync import checked,doc,merge
from forest import now

def uid():return uuid.uuid4().hex
def valid(v):return isinstance(v,str) and bool(re.fullmatch('[a-f0-9]{32}',v))
def decode(data,book):
    n=unpack(data)
    if (not isinstance(n,dict) or n.get('schema')!=1 or n.get('book')!=book or
        not valid(n.get('ep')) or not valid(n.get('id')) or not isinstance(n.get('prev'),list) or
        not all(valid(k) and k!=n['id'] for k in n['prev']) or not isinstance(n.get('work'),str) or
        type(n.get('locked'))!=bool or type(n.get('pos'))!=int or n['pos']<1 or type(n.get('at'))!=int):
        raise ValueError('판본 형식을 확인하세요.')
    checked(n)
    return n

def heads(nodes):
    parents={k for v in nodes.values() for k in v['prev']}
    if not parents.issubset(nodes):raise ValueError('연결된 이전 판본이 없습니다. 양쪽 사본을 유지합니다.')
    # Walk from the newest versions back to the roots, including disconnected branches.
    children=dict.fromkeys(nodes,0)
    for v in nodes.values():
        for k in v['prev']:children[k]+=1
    queue=[k for k,c in children.items() if not c]
    for k in queue:
        for p in nodes[k]['prev']:
            children[p]-=1
            if not children[p]:queue.append(p)
    if len(queue)!=len(nodes):raise ValueError('순환하는 판본을 발견했습니다.')
    result=sorted(set(nodes)-parents)
    if not result:raise ValueError('판본 순서를 확인하세요.')
    return result

def common(nodes,i,j):
    def lineage(x):
        seen=set();todo=[x]
        while todo:
            k=todo.pop()
            if k not in seen:seen.add(k);todo.extend(nodes[k]['prev'])
        return seen
    shared=lineage(i)&lineage(j)
    if not shared:return
    ids=heads({k:nodes[k] for k in shared})
    if len(ids)==1:return nodes[ids[0]]

def catalogue(account,owner):
    d=account.client()
    if d.user()['permissionId']!=owner:raise ValueError('연결 계정을 확인하세요.')
    groups={}
    for f in d.list("mimeType='application/vnd.google-apps.folder'"):
        if is_trial(f):continue
        key=(f.get('appProperties') or {}).get('storydot')
        if valid(key):groups.setdefault(key,[]).append(f)
    return [(key,fs[0]['id'],fs[0]['name']) for key,fs in groups.items() if len(fs)==1 and fs[0].get('shared') is False]

def check_batch(task,incoming):
    """Validate new edges against the already accepted version IDs before any upload."""
    owners=dict(task.get('accepted',{}))
    groups={}
    for raw in incoming+list(task['pending'].values()):
        n=decode(raw,task['book'])
        if n['id'] in owners:raise ValueError('이미 있는 판본 번호입니다. 전송을 보류합니다.')
        owners[n['id']]=n['ep']
        groups.setdefault(n['ep'],{})[n['id']]=n
    for ep,g in groups.items():
        boundary={p for n in g.values() for p in n['prev'] if p not in g}
        if any(owners.get(p)!=ep for p in boundary):
            raise ValueError('이전 판본이 없거나 다른 회차에 연결됩니다. 전송을 보류합니다.')
        g.update({p:{'prev':[]} for p in boundary})
        heads(g)

def exchange(account,task):
    drive=account.client()
    pinned={}
    if drive.user()['permissionId']!=task['owner']:raise ValueError('연결한 Google 계정이 다릅니다.')
    if task['folder']:
        if 'storage' in task:
            from drive_folders import guard
            pinned=guard(drive,task)
        folder=drive.folder(task['book'],task['folder'])
    else:
        from drive_folders import connect
        folder=connect(drive,task)
    files=drive.files(folder,known=task['sent'])
    if not pinned.items()<=files.items():raise ValueError('이동 전 판본 파일이 바뀌었습니다. 원고와 복구 사본을 유지합니다.')
    if not task['sent'].issubset(files):raise ValueError('기존 Drive 판본을 찾을 수 없습니다. 원본을 보존하고 동기화를 보류했습니다.')
    incoming=[];sent=[]
    def fetch(pair):
        n,fid=pair
        if account.cancel.is_set():raise ValueError('동기화 중단')
        raw=drive.read(fid,n);decode(raw,task['book']);return raw
    missing=[p for p in files.items() if p[0] not in task['sent'] and p[0] not in task['pending']]
    if len(missing)>2:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=3) as pool:
            for start in range(0,len(missing),12):
                incoming.extend(pool.map(fetch,missing[start:start+12]))
    else:incoming=list(map(fetch,missing))
    check_batch(task,incoming)
    for n,raw in task['pending'].items():
        if name(raw)!=n:raise ValueError('PC 판본 확인값이 다릅니다.')
        if n in files:
            if account.cancel.is_set():raise ValueError('동기화 중단')
            if drive.read(files[n],n)!=raw:raise ValueError('Drive 판본이 다릅니다. PC 원고를 유지합니다.')
    for n,raw in task['pending'].items():
        if account.cancel.is_set():raise ValueError('동기화 중단')
        if n not in files:
            if drive.folder(task['book'],folder)!=folder or account.cancel.is_set():
                raise ValueError('전송 전 작품 폴더 확인이 필요합니다.')
            drive.upload(folder,raw)
        sent.append(n)
    if sent:
        current=drive.files(folder)
        if (not files.items()<=current.items() or not set(sent)<=current.keys() or
                drive.folder(task['book'],folder)!=folder or drive.user()['permissionId']!=task['owner']):
            raise ValueError('전송 후 파일과 폴더를 확인하지 못했습니다. PC 판본은 유지됩니다.')
    return folder,incoming,sent

class Shelf:
    legacy=False
    def __init__(self,s):
        self.s=s
        s.db.executescript("""
        CREATE TABLE IF NOT EXISTS sd_books(b INTEGER PRIMARY KEY,book TEXT UNIQUE,owner TEXT,folder TEXT,active INTEGER);
        CREATE TABLE IF NOT EXISTS sd_location(book TEXT PRIMARY KEY,grouped INTEGER,expected TEXT);
        CREATE TABLE IF NOT EXISTS sd_map(b INTEGER,e INTEGER UNIQUE,ep TEXT PRIMARY KEY,tip TEXT);
        CREATE TABLE IF NOT EXISTS sd_positions(ep TEXT PRIMARY KEY,display INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS sd_nodes(b INTEGER,ep TEXT,id TEXT PRIMARY KEY,filename TEXT UNIQUE,raw BLOB,sent INTEGER);
        CREATE TABLE IF NOT EXISTS sd_work(b INTEGER PRIMARY KEY,title TEXT,goal INTEGER,revision INTEGER);
        CREATE INDEX IF NOT EXISTS sd_ep_history ON sd_nodes(b,ep);
        """)
    def import_remote(self,book,folder,owner,raws):
        if not valid(book) or not folder or not owner or not raws:raise ValueError('Drive에서 완전한 작품을 찾지 못했습니다.')
        s=self.s
        if s.one('select 1 from sd_books where book=?',book):raise ValueError('이미 이 PC에 있는 작품입니다. 기존 작품에서 동기화하세요.')
        groups={};seen=set();meta=None
        for raw in raws:
            n=decode(raw,book)
            if n['id'] in seen:raise ValueError('중복된 판본입니다.')
            seen.add(n['id'])
            groups.setdefault(n['ep'],{})[n['id']]=n
            rank=(n.get('workRevision',0),n['at'])
            if type(rank[0])!=int:raise ValueError('작품 설정 확인 필요')
            if meta is None or rank>meta[0]:meta=rank,n
        tips=[];issues=[]
        for ep,g in groups.items():
            ends=heads(g)
            if len(ends)>1:issues.append((ep,ends))
            tips.append(max((g[i] for i in ends),key=lambda n:(n['locked'],n['at'],n['id'])))
        title=meta[1]['work'];goal=meta[1].get('goal',5000)
        if type(goal)!=int or not 0<goal<=1000000:raise ValueError('작품 목표 확인 필요')
        with s.db:
            b=s.db.execute('insert into books(title,goal) values(?,?)',(title,goal)).lastrowid
            s.db.execute('insert into sd_books values(?,?,?,?,1)',(b,book,owner,folder))
            s.db.execute('insert into sd_work values(?,?,?,?)',(b,title,goal,meta[0][0]))
            for raw in raws:self.insert(b,unpack(raw),raw,1)
            ids=[]
            for pos,n in enumerate(sorted(tips,key=lambda x:(x['pos'],x['ep'])),1):
                e=s.db.execute('insert into episodes(book,pos,title,body,state,updated) values(?,?,?,?,?,?)',
                    (b,pos,n['title'],n['body'],'발행' if n['locked'] else '초고',now())).lastrowid
                ids.append(e)
                s.db.execute('insert into sd_map values(?,?,?,?)',(b,e,n['ep'],n['id']))
                self.remember_position(n,pos)
                for old in sorted(groups[n['ep']].values(),key=lambda x:x['at']):
                    if old['id']!=n['id']:s._snap(dict(id=e,memo='',**doc(old)),'Drive 가져오기')
        return b,ids[0],issues
    def link(self,b,owner,grouped=False,expected=''):
        prev=self.info(b)
        if prev and prev['owner']!=owner:raise ValueError('이 작품은 다른 계정에 연결돼 있습니다.')
        with self.s.db:
            key=uid()
            self.s.db.execute('insert into sd_books values(?,?,?,null,1) on conflict(b) do update set active=1',(b,key,owner))
            if not prev:self.s.db.execute('insert into sd_location values(?,?,?)',(key,int(grouped),expected))
    def info(self,b):return self.s.one('select * from sd_books where b=?',b)
    def insert(self,b,node,raw,sent):
        self.s.db.execute('insert into sd_nodes values(?,?,?,?,?,?)',(b,node['ep'],node['id'],name(raw),raw,sent))
    def remember_position(self,node,display):
        prior=self.s.one('select display from sd_positions where ep=?',node['ep'])
        if node['pos']!=display:
            if prior and prior['display']==display:return
            self.s.db.execute('insert or replace into sd_positions values(?,?)',(node['ep'],display))
        elif prior:self.s.db.execute('delete from sd_positions where ep=?',(node['ep'],))
    def append(self,b,r,ep,prev,*,reorder=False):
        book=self.s.book(b)
        pos=r['pos']
        if not reorder and self.s.one('select 1 from sd_positions where ep=? and display=?',ep,pos):
            old=self.s.one('select raw from sd_nodes join sd_map on tip=id where sd_map.ep=? and sd_map.b=?',ep,b)
            if old:pos=unpack(old['raw'])['pos']
        v=dict(schema=1,book=self.info(b)['book'],ep=ep,id=uid(),prev=prev,work=book['title'],
               at=int(time.time()*1000),pos=pos,locked=r['state']=='발행',goal=book['goal'],**checked(r))
        if not self.legacy:
            v['workRevision']=self.s.one('select revision from sd_work where b=?',b)['revision']
        raw=json.dumps(v,ensure_ascii=False,separators=(',',':')).encode()
        self.insert(b,v,raw,0)
        self.remember_position(v,r['pos'])
        self.s.db.execute('insert into sd_map values(?,?,?,?) on conflict(ep) do update set tip=excluded.tip',(b,r['id'],ep,v['id']))
    def capture(self,b):
        book=self.s.book(b)
        last=self.s.one('select * from sd_work where b=?',b)
        metadata=not last or any(last[k]!=book[k] for k in ('title','goal'))
        if metadata and not self.legacy:
            self.s.db.execute('insert or replace into sd_work values(?,?,?,?)',
                (b,book['title'],book['goal'],last.get('revision',0)+1))
        changed=[];smallest=None;reorder=False;normalized=[]
        displayed={x['ep']:x['display'] for x in self.s.all('select ep,display from sd_positions join sd_map using(ep) where b=?',b)}
        for row in self.s.episodes(b):
            m=self.s.one('select * from sd_map where e=?',row['id'])
            if not m:changed.append((row,uid(),[]));continue
            v=unpack(self.s.one('select raw from sd_nodes where id=?',m['tip'])['raw'])
            item=(row,m['ep'],[m['tip']])
            if smallest is None or len(row['body'])<len(smallest[0]['body']):smallest=item
            moved=displayed.get(m['ep'],v['pos'])!=row['pos']
            reorder|=moved
            if (doc(v)!=doc(row) or v['locked']!=(row['state']=='발행') or moved
                or self.legacy and (v['work']!=book['title'] or v.get('goal')!=book['goal'])):
                changed.append(item)
            elif row['pos']!=v['pos']:normalized.append(item)
        if reorder:changed.extend(normalized)
        # Carry a book edit once on the smallest episode if no body edit is already pending.
        if metadata and not self.legacy and not changed and smallest:changed.append(smallest)
        for args in changed:self.append(b,*args,reorder=reorder)
    def prepare(self,b):
        info=self.info(b)
        if not info.get('active'):raise ValueError('연결이 중지된 작품입니다.')
        with self.s.db:self.capture(b)
        info['work']=self.s.book(b)['title']
        if not info['folder']:info.update(self.s.one('select grouped,expected from sd_location where book=?',info['book']))
        info['sent']={v['filename'] for v in self.s.all('select filename from sd_nodes where b=? and sent=1',b)}
        info['accepted']=dict(self.s.db.execute('select id,ep from sd_nodes where b=? and sent=1',(b,)))
        info['pending']={v['filename']:v['raw'] for v in self.s.all('select filename,raw from sd_nodes where b=? and sent=0',b)}
        return info
    def graph(self,b,ep):
        return {v['id']:unpack(v['raw']) for v in self.s.all('select * from sd_nodes where b=? and ep=?',b,ep)}
    def put(self,r,other):
        if doc(r)==doc(other):return
        if r['state']=='발행':raise ValueError('발행본 편집 잠금')
        self.s._snap(r,'Drive 반영 직전')
        self.s._save_body(r['id'],r['body'],other['title'],other['body'],r['memo'],r['cursor'])
    def finish(self,b,result):
        folder,raws,sent=result
        s=self.s;issues=[];changed=set()
        cfg=self.info(b)
        if not cfg.get('active'):return changed,issues
        if not folder or cfg['folder'] and cfg['folder']!=folder:
            raise ValueError('작품 폴더가 변경됐습니다. 다시 동기화하세요.')
        with s.db:
            self.capture(b) # includes edits typed while the request was in flight
            s.db.execute('update sd_books set folder=? where b=?',(folder,b))
            s.db.executemany('update sd_nodes set sent=1 where b=? and filename=?',[(b,n) for n in sent])
            for raw in raws:
                v=decode(raw,cfg['book'])
                self.insert(b,v,raw,1)
            groups=s.all('select distinct ep from sd_nodes where b=?',b)
            order=[]
            for row in groups:
                ep=row['ep'];g=self.graph(b,ep);tips=heads(g);m=s.one('select * from sd_map where ep=? and b=?',ep,b)
                if not m:
                    new=g[tips[0]]
                    e=s.db.execute("insert into episodes(book,pos,title,body,state,updated) select ?,coalesce(max(pos),0)+1,?,?,?,? from episodes where book=?",(b,new['title'],new['body'],'발행' if new['locked'] else '초고',now(),b)).lastrowid
                    s.db.execute('insert into sd_map values(?,?,?,?)',(b,e,ep,new['id']))
                    m=dict(e=e,tip=new['id']);changed.add(e)
                r=s.ep(m['e'])
                if r.get('book')!=b:raise ValueError('작품 확인 필요')
                if len(tips)==1:
                    latest=g[tips[0]]
                    order.append((latest['pos'],ep,m['e'],r['pos']))
                    if tips[0]==m['tip']:continue
                target=None
                if len(tips)==1:target=g[tips[0]]
                elif len(tips)==2:
                    a,c=(g[k] for k in tips)
                    base=common(g,*tips)
                    if base:target=merge(doc(base),doc(a),doc(c))
                if target is None or (r['state']=='발행' and (doc(target)!=doc(r) or not target.get('locked'))) or (len(tips)>1 and any(g[k]['locked'] for k in tips)):
                    for k in tips:
                        if not s.one('select id from history where ep=? and label=?',m['e'],'Drive 충돌 '+k):
                            s._snap(dict(r,**doc(g[k])),'Drive 충돌 '+k)
                    issues.append((ep,tips));continue
                if doc(target)!=doc(r):
                    self.put(r,target);changed.add(r['id'])
                if len(tips)==1 and target['locked'] and r['state']!='발행':
                    s._snap(s.ep(r['id']),'Drive 발행 잠금')
                    s.db.execute("update episodes set state='발행' where id=?",(r['id'],))
                    changed.add(r['id'])
                if len(tips)>1:self.append(b,s.ep(r['id']),ep,tips)
                else:s.db.execute('update sd_map set tip=? where ep=?',(tips[0],ep))
            # Project colliding positions identically on every device, without publishing
            # another revision for a display-only change or rewriting an unresolved branch.
            if not issues and len(order)==len(groups):
                for display,(pos,ep,e,prior) in enumerate(sorted(order),1):
                    if display!=prior:
                        s.db.execute('update episodes set pos=? where id=?',(display,e))
                        changed.add(e)
                    self.remember_position({'ep':ep,'pos':pos},display)
            else:
                # While another episode awaits a comparison, the order on screen
                # is provisional. It must not become a user-initiated reorder.
                for row in s.all('select n.raw,e.pos from sd_map m join sd_nodes n on n.id=m.tip join episodes e on e.id=m.e where m.b=?',b):
                    self.remember_position(unpack(row['raw']),row['pos'])
        return changed,issues
    def resolve(self,b,ep,tips,choice):
        s=self.s
        with s.db:
            self.capture(b)
            g=self.graph(b,ep)
            m=s.one('select * from sd_map where ep=? and b=?',ep,b)
            if heads(g)!=tips or not m:raise ValueError('원고가 달라졌습니다. 다시 동기화한 뒤 비교하세요.')
            row=s.ep(m['e'])
            if choice:
                if choice not in tips:raise ValueError()
                self.put(row,g[choice])
                if g[choice]['locked'] and row['state']!='발행':
                    s.db.execute("update episodes set state='발행' where id=?",(row['id'],))
            self.append(b,s.ep(m['e']),ep,tips)
            return m['e']

