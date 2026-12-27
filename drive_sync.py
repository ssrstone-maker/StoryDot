"""Append-only episode versions; no remote overwrite, propagation of deletions or database upload."""
import json,uuid,time,re
from drive_api import name,unpack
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
        key=(f.get('appProperties') or {}).get('storydot')
        if valid(key):groups.setdefault(key,[]).append(f)
    return [(key,fs[0]['id'],fs[0]['name']) for key,fs in groups.items() if len(fs)==1 and not fs[0].get('shared')]

def exchange(account,task):
    drive=account.client()
    if drive.user()['permissionId']!=task['owner']:raise ValueError('연결한 Google 계정이 다릅니다.')
    folder=drive.folder(task['book'],task['folder'])
    files=drive.files(folder)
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
    for n,raw in task['pending'].items():
        if account.cancel.is_set():raise ValueError('동기화 중단')
        if n not in files:drive.upload(folder,raw)
        else:drive.read(files[n],n)
        sent.append(n)
    return folder,incoming,sent

class Shelf:
    legacy=False
    def __init__(self,s):
        self.s=s
        s.db.executescript("""
        CREATE TABLE IF NOT EXISTS sd_books(b INTEGER PRIMARY KEY,book TEXT UNIQUE,owner TEXT,folder TEXT,active INTEGER);
        CREATE TABLE IF NOT EXISTS sd_map(b INTEGER,e INTEGER UNIQUE,ep TEXT PRIMARY KEY,tip TEXT);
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
            # A healthy branch must not conceal a disconnected cycle.
            remaining={k:set(v['prev']) for k,v in g.items()}
            children={}
            for k,parents in remaining.items():
                for parent in parents:children.setdefault(parent,[]).append(k)
            queue=[k for k,p in remaining.items() if not p]
            for k in queue:
                for child in children.get(k,[]):
                    remaining[child].remove(k)
                    if not remaining[child]:queue.append(child)
            if len(queue)!=len(g):raise ValueError('순환하는 판본을 발견했습니다.')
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
            for pos,n in enumerate(sorted(tips,key=lambda x:(x['pos'],x['at'],x['ep'])),1):
                e=s.db.execute('insert into episodes(book,pos,title,body,state,updated) values(?,?,?,?,?,?)',
                    (b,pos,n['title'],n['body'],'발행' if n['locked'] else '초고',now())).lastrowid
                ids.append(e)
                s.db.execute('insert into sd_map values(?,?,?,?)',(b,e,n['ep'],n['id']))
                for old in sorted(groups[n['ep']].values(),key=lambda x:x['at']):
                    if old['id']!=n['id']:s._snap(dict(id=e,memo='',**doc(old)),'Drive 가져오기')
        return b,ids[0],issues
    def link(self,b,owner):
        prev=self.info(b)
        if prev and prev['owner']!=owner:raise ValueError('이 작품은 다른 계정에 연결돼 있습니다.')
        with self.s.db:self.s.db.execute('insert into sd_books values(?,?,?,null,1) on conflict(b) do update set active=1',(b,uid(),owner))
    def info(self,b):return self.s.one('select * from sd_books where b=?',b)
    def insert(self,b,node,raw,sent):
        self.s.db.execute('insert into sd_nodes values(?,?,?,?,?,?)',(b,node['ep'],node['id'],name(raw),raw,sent))
    def append(self,b,r,ep,prev):
        book=self.s.book(b)
        v=dict(schema=1,book=self.info(b)['book'],ep=ep,id=uid(),prev=prev,work=book['title'],
               at=int(time.time()*1000),pos=r['pos'],locked=r['state']=='발행',goal=book['goal'],**checked(r))
        if not self.legacy:
            v['workRevision']=self.s.one('select revision from sd_work where b=?',b)['revision']
        raw=json.dumps(v,ensure_ascii=False,separators=(',',':')).encode()
        self.insert(b,v,raw,0)
        self.s.db.execute('insert into sd_map values(?,?,?,?) on conflict(ep) do update set tip=excluded.tip',(b,r['id'],ep,v['id']))
    def capture(self,b):
        book=self.s.book(b)
        last=self.s.one('select * from sd_work where b=?',b)
        metadata=not last or any(last[k]!=book[k] for k in ('title','goal'))
        if metadata and not self.legacy:
            self.s.db.execute('insert or replace into sd_work values(?,?,?,?)',
                (b,book['title'],book['goal'],last.get('revision',0)+1))
        changed=[];smallest=None
        for row in self.s.episodes(b):
            m=self.s.one('select * from sd_map where e=?',row['id'])
            if not m:changed.append((row,uid(),[]));continue
            v=unpack(self.s.one('select raw from sd_nodes where id=?',m['tip'])['raw'])
            item=(row,m['ep'],[m['tip']])
            if smallest is None or len(row['body'])<len(smallest[0]['body']):smallest=item
            if (doc(v)!=doc(row) or v['locked']!=(row['state']=='발행') or v['pos']!=row['pos']
                or self.legacy and (v['work']!=book['title'] or v.get('goal')!=book['goal'])):
                changed.append(item)
        # Carry a book edit once on the smallest episode if no body edit is already pending.
        if metadata and not self.legacy and not changed and smallest:changed.append(smallest)
        for args in changed:self.append(b,*args)
    def prepare(self,b):
        info=self.info(b)
        if not info.get('active'):raise ValueError('연결이 중지된 작품입니다.')
        with self.s.db:self.capture(b)
        info['sent']={v['filename'] for v in self.s.all('select filename from sd_nodes where b=? and sent=1',b)}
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
        with s.db:
            self.capture(b) # includes edits typed while the request was in flight
            s.db.execute('update sd_books set folder=? where b=?',(folder,b))
            s.db.executemany('update sd_nodes set sent=1 where b=? and filename=?',[(b,n) for n in sent])
            for raw in raws:
                v=decode(raw,cfg['book'])
                self.insert(b,v,raw,1)
            groups=s.all('select distinct ep from sd_nodes where b=?',b)
            def rank(row):
                key=row['ep']
                if s.one('select e from sd_map where ep=?',key):return 0
                return min(x['pos'] for x in self.graph(b,key).values())
            for row in sorted(groups,key=rank):
                ep=row['ep'];g=self.graph(b,ep);tips=heads(g);m=s.one('select * from sd_map where ep=? and b=?',ep,b)
                if not m:
                    new=g[tips[0]]
                    e=s.db.execute("insert into episodes(book,pos,title,body,state,updated) select ?,coalesce(max(pos),0)+1,?,?,?,? from episodes where book=?",(b,new['title'],new['body'],'발행' if new['locked'] else '초고',now(),b)).lastrowid
                    s.db.execute('insert into sd_map values(?,?,?,?)',(b,e,ep,new['id']))
                    m=dict(e=e,tip=new['id']);changed.add(e)
                r=s.ep(m['e'])
                if r.get('book')!=b:raise ValueError('작품 확인 필요')
                if len(tips)==1 and tips[0]==m['tip']:continue
                target=None
                if len(tips)==1:target=g[tips[0]]
                elif len(tips)==2:
                    a,c=(g[k] for k in tips)
                    base=common(g,*tips)
                    if base:target=merge(doc(base),doc(a),doc(c))
                if target is None or (r['state']=='발행' and doc(target)!=doc(r)):
                    for k in tips:
                        if not s.one('select id from history where ep=? and label=?',m['e'],'Drive 충돌 '+k):
                            s._snap(dict(r,**doc(g[k])),'Drive 충돌 '+k)
                    issues.append((ep,tips));continue
                if doc(target)!=doc(r):
                    self.put(r,target);changed.add(r['id'])
                if len(tips)>1:self.append(b,s.ep(r['id']),ep,tips)
                else:s.db.execute('update sd_map set tip=? where ep=?',(tips[0],ep))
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
            self.append(b,s.ep(m['e']),ep,tips)
            return m['e']

