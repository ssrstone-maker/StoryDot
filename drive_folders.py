"""My Drive only. No delete, file replacement or movement by display name."""
import hashlib,json,re,time,uuid
from forest import atomic
from writer_ai import protect
from drive_api import name,is_trial
from drive_sync import decode,heads,valid

MIME='application/vnd.google-apps.folder'
QUERY="mimeType='"+MIME+"'"
ROOT='storydotRoot'
BOOK='storydot'
CONTAINER='스토리닷'

def work_name(title):
    check(isinstance(title,str),'작품 제목을 확인하세요.')
    text=re.sub(r'[\x00-\x1f\x7f]+',' ',title).strip()
    check(text and text not in ('.','..'),'작품 제목을 입력한 뒤 다시 연결하세요.')
    return text

def folder_name(rows,pid,t):
    title=work_name(t['work'])
    taken={row['name'] for row in rows if row.get('parents')==[pid] and not row.get('trashed')
           and row['id']!=t.get('folder') and (row.get('appProperties') or {}).get(BOOK)!=t['book']}
    if title not in taken:return title
    for length in (8,12,32):
        candidate=title+' ('+t['book'][:length]+')'
        if candidate not in taken:return candidate
    raise ValueError('같은 이름의 작품 폴더를 확인하세요.')

def check(ok,reason='폴더 정보가 변경됐습니다. 위치와 권한을 다시 확인하세요.'):
    if not ok:raise ValueError(reason)

def storage(account):
    c=account.cfg
    return account.path.parent/'drive-folders'/hashlib.sha256((c.get('client_id','')+'/'+c['owner']).encode()).hexdigest()

def write_local(path,data):
    # Retry only local Windows sharing violations. Never retry the network mutation.
    for delay in (0,.05,.15,.35,.65):
        if delay:time.sleep(delay)
        try:return atomic(path,data)
        except PermissionError as exc:
            if getattr(exc,'winerror',None) not in (32,33):raise
    raise ValueError('PC에서 복구 파일을 사용 중입니다. 다른 프로그램을 닫고 지금 동기화로 위치를 확인하세요.')

def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    write_local(path,json.dumps(obj,separators=(',',':')).encode())

def load(path):
    if not path.exists():return {}
    data=json.loads(path.read_bytes())
    check(isinstance(data,dict) and data,'위치 기록을 확인할 수 없습니다.')
    return data

def safe(f,owner):
    check(f.get('mimeType')==MIME and f.get('ownedByMe') is True and not f.get('driveId')
          and [o.get('permissionId') for o in f.get('owners',[])]==[owner],'소유자 또는 폴더 형식 확인 필요')
    check(f.get('trashed') is False and f.get('shared') is False,'공유 또는 휴지통 상태 확인 필요')
    check(isinstance(f.get('parents'),list) and len(f['parents'])==1 and f['parents'][0]
          and re.fullmatch(r'[-\w]+',f.get('id','')) and f['id'] not in ('root',f['parents'][0]),'위치 확인 필요')
    return f

def scan(d,owner):
    check(d.user()['permissionId']==owner,'계정이 변경됐습니다.')
    # drive.file can list a work at root without granting files.get on root itself.
    rows=[x for x in d.list(QUERY,details=True) if not is_trial(x)]
    if not rows:return 'root',[]
    roots=[x for x in d.list(QUERY+" and 'root' in parents",details=True) if not is_trial(x)]
    direct={f['id']:f for f in roots}
    check(len(direct)==len(roots) and len({x['id'] for x in rows})==len(rows),'목록의 폴더가 중복됩니다. 다시 확인하세요.')
    check(direct.keys()<={row['id'] for row in rows},'폴더 목록이 변경됐습니다. 다시 열어 확인하세요.')
    for row in rows:
        directRow=direct.get(row['id'])
        if directRow:
            for field in ('name','parents','shared','trashed','ownedByMe','owners','capabilities','driveId'):
                check(row.get(field)==directRow.get(field))
            for key in (ROOT,BOOK):
                check((row.get('appProperties') or {}).get(key)==(directRow.get('appProperties') or {}).get(key))
            check(len(row.get('parents',[]))==1 and row['parents'][0],'내 드라이브 위치를 확인할 수 없습니다.')
            row['_rootParent']=row['parents'][0]
            row['parents']=['root']
    return 'root',rows

def find(rows,owner,key,value):
    found=[f for f in rows if not is_trial(f) and (f.get('appProperties') or {}).get(key)==value]
    check(len(found)<=1,'같은 식별자의 폴더가 여러 개입니다. 중복을 확인하세요.')
    if not found:return None
    f=safe(found[0],owner)
    check(not (ROOT in f['appProperties'] and BOOK in f['appProperties']))
    return f

def parent(rows,owner,root):
    f=find(rows,owner,ROOT,'1')
    if f:
        check(f.get('name')==CONTAINER,'전용 상위 폴더의 이름이 ‘스토리닷’인지 확인하세요.')
        check(f['parents']==[root] and f.get('capabilities',{}).get('canAddChildren'),'상위 폴더 위치 또는 쓰기 권한 확인 필요')
        return f['id']
    return ''

def ensure(d,folder,owner,key,value,pid,title,expected=None):
    """Persist the preallocated ID before POST. Never silently pick a replacement."""
    record=folder/('container.json' if key==ROOT else value+'.link.json')
    prior=load(record)
    def locate():
        root,rows=scan(d,owner)
        check(root==pid if key==ROOT or pid==root else parent(rows,owner,root)==pid)
        f=find(rows,owner,key,value)
        if f:check(f['parents']==[pid] and f['name']==title and f.get('capabilities',{}).get('canAddChildren'),
                   '생성한 폴더의 이름 또는 실제 저장 위치를 확인하세요.')
        return f
    f=locate()
    if expected:check(f and f['id']==expected,'기존 상위 폴더가 변경됐습니다.')
    if key==ROOT and expected=='' and f:
        check(prior.get('id')==f['id'],'다른 기기에서 상위 폴더를 만들었습니다. 위치를 다시 확인하세요.')
    if prior:check(prior['parent']==pid and (not f or prior['id']==f['id']))
    if not f:
        check(not prior.get('confirmed'),'기존 폴더를 찾을 수 없습니다. 휴지통과 접근 권한을 확인하세요.')
        fid=prior['id'] if prior else d.call('files/generateIds',count=1,space='drive')['ids'][0]
        save(record,dict(id=fid,parent=pid,confirmed=False,name=title))
        try:
            meta=dict(id=fid,name=title,mimeType=MIME,appProperties={key:value})
            if pid!='root':meta['parents']=[pid]
            d.call('files','POST',obj=meta,fields='id')
        except ValueError:
            # A network timeout may follow a successful create. Only accept the reserved ID.
            if not locate():raise
        f=locate()
        check(f and f['id']==fid,'생성한 폴더 확인 대기 중입니다.')
    save(record,dict(id=f['id'],parent=pid,confirmed=True,name=title))
    return f['id']

def initial_name(t):
    # Older reservations did not include the name. Recover the first title
    # only from checked pending snapshots for this work, never by scanning names.
    first=None
    titles=set()
    for filename,raw in t['pending'].items():
        check(name(raw)==filename,'전송 대기 판본을 확인하세요.')
        node=decode(raw,t['book'])
        if node['prev']:continue
        rev=node.get('workRevision',0)
        check(type(rev)==int and rev>=0,'작품 제목의 변경 기록을 확인하세요.')
        order=(rev,node['at'])
        if first is None or order<first:
            first=order
            titles.clear()
        if order==first:titles.add(work_name(node['work']))
    check(len(titles)==1,'처음 연결한 작품 이름을 확인할 수 없습니다.')
    return titles.pop()

def connect(d,t):
    check(not t['sent'] and valid(t['book']) and 'storage' in t,'기존 판본과 저장 위치를 확인하세요.')
    owner,key,path=t['owner'],t['book'],t['storage']
    work_name(t['work'])
    root,rows=scan(d,owner)
    f=find(rows,owner,BOOK,key)
    if f:
        prior=load(path/(key+'.link.json'))
        pid=parent(rows,owner,root) if t.get('grouped') else root
        check(pid and f['parents']==[pid] and (not prior or (f['id']==prior['id'] and prior['parent']==pid)),
              '기존 작품이 요청한 폴더 안에 없습니다. 위치를 확인하세요.')
        check(not t.get('expected') or not t.get('grouped') or t['expected']==pid)
        if pid!=root:confirm_folder(d,owner,find(rows,owner,ROOT,'1'),ROOT,'1')
        confirm_folder(d,owner,f,BOOK,key)
        if prior:
            expected=prior.get('name')
            if 'name' not in prior:
                expected=folder_name(rows,pid,dict(t,work=initial_name(t)))
            check(f['name']==expected,'처음 연결한 Drive 폴더의 이름이 변경됐습니다. 원래 폴더를 확인하세요.')
            if 'name' not in prior or not prior.get('confirmed'):
                save(path/(key+'.link.json'),dict(prior,name=expected,confirmed=True))
        else:
            check(f['name']==folder_name(rows,pid,t),'기존 작품 폴더의 이름을 확인하세요.')
            # Missing reservation: no writes into an unproven lookalike.
            files=d.files(f['id'],move_owner=owner)
            check(files.keys() & t['pending'].keys(),'연결 기록이 없어 기존 폴더의 원고를 확인할 수 없습니다.')
        check(f.get('capabilities',{}).get('canAddChildren'),'작품 폴더 쓰기 권한을 확인하세요.')
        return f['id']
    if t.get('grouped'):
        root=ensure(d,path,owner,ROOT,'1',root,CONTAINER,t.get('expected') or None)
        _,rows=scan(d,owner)
    return ensure(d,path,owner,BOOK,key,root,folder_name(rows,root,t))

def journal(t):
    check(valid(t['book']))
    return t['storage']/(t['book']+'.move.json')

def undo_name(record):
    # After an interrupted undo, priorName is the *grouped* name. The
    # original name is now the recorded destination of that same undo.
    if record['from']==record['root'] and record['stage']=='done':
        title=record.get('priorName')
    elif record['to']==record['root'] and record['stage'] in ('requested','verify','stayed','backup'):
        title=record.get('targetName')
    else:title=None
    check(isinstance(title,str) and title.strip() and not re.search(r'[\x00-\x1f\x7f\u2028-\u202e\u2066-\u2069]',title),
          '원래 폴더 이름을 확인할 수 없어 복원을 보류했습니다.')
    return title

def remote_candidates(d,owner,rows,known,path,root):
    """Prepare read-only snapshots for works that aren't linked on this PC."""
    check(d.user()['permissionId']==owner,'연결 계정 확인 필요')
    group=parent(rows,owner,root)
    ready=[];skipped=[]
    for row in rows:
        key=(row.get('appProperties') or {}).get(BOOK)
        if not valid(key) or key in known or is_trial(row):continue
        try:
            item=find(rows,owner,BOOK,key)
            check(item and item['parents'][0] in (root,group),'사용자 지정 위치 유지')
            files=d.files(item['id'],move_owner=owner)
            check(files,'판본이 없습니다.')
            graph={};seen=set();titles={}
            for filename,fid in files.items():
                raw=d.read(fid,filename)
                check(name(raw)==filename)
                node=decode(raw,key)
                check(node['id'] not in seen,'중복된 판본이 있습니다.')
                seen.add(node['id'])
                graph.setdefault(node['ep'],{})[node['id']]={'prev':node['prev']}
                rev=node.get('workRevision',0)
                check(type(rev)==int and rev>=0,'제목 변경 기록을 확인하세요.')
                titles.setdefault((rev,node['at']),set()).add(work_name(node['work']))
            latest=titles[max(titles)]
            check(len(latest)==1,'최신 작품 제목이 다릅니다.')
            episodes=[]
            for ep,nodes in graph.items():
                ends=heads(nodes)
                check(len(ends)==1,'여러 판본이 있습니다. 먼저 작품을 가져와 비교하세요.')
                episodes.append(dict(ep=ep,tip=ends[0]))
            ready.append(dict(b=None,owner=owner,book=key,folder=item['id'],work=next(iter(latest)),
                              sent=set(files),pending={},active=True,storage=path,verified=set(files),
                              episodes=episodes,remoteFiles=files))
        except (KeyError,TypeError,ValueError) as e:
            skipped.append(row['name'][:55]+' / 확인 필요 / '+str(e))
    return ready,skipped

def manifest(d,t):
    files=d.files(t['folder'],move_owner=t['owner'])
    check(files,'판본이 없습니다.')
    if 'remoteFiles' in t:
        check(files==t['remoteFiles'],
              '미리보기 이후 작품 폴더의 내용이 변경됐습니다. 다시 확인하세요.')
    return files

def selection(t,row):
    """Immutable identity captured when the user sees this particular row."""
    check(row['id']==t['folder'] and (row.get('appProperties') or {}).get(BOOK)==t['book'])
    check(not any(re.search(r'[\x00-\x1f\x7f\u2028-\u202e\u2066-\u2069]',s) for s in (t['work'],row['name'])),
          '제목이나 폴더 이름에 화면 표시를 바꾸는 문자가 있습니다. 이름을 확인하세요.')
    return (t['owner'],t['storage'],t['book'],t['folder'],t['work'],row['name'],row['parents'][0])

def confirm_folder(d,owner,row,key,value,moving=False):
    fields='id,name,parents,mimeType,ownedByMe,owners(permissionId),shared,trashed,driveId,appProperties,capabilities(canAddChildren,canMoveItemWithinDrive)'
    fresh=safe(d.call('files/'+row['id'],fields=fields),owner)
    check(fresh['id']==row['id'] and fresh['name']==row['name']
          and fresh['parents']==[row.get('_rootParent',row['parents'][0])]
          and find([fresh],owner,key,value) is not None
          and fresh.get('capabilities',{}).get('canAddChildren') is True
          and (not moving or fresh['capabilities'].get('canMoveItemWithinDrive') is True),
          '선택한 폴더의 정보 또는 접근 권한이 변경됐습니다. 다시 확인하세요.')

def confirm_write(d,t,plan,r,rename=False):
    """Recheck the selected folder and destination after backup and journal I/O."""
    root,rows=scan(d,t['owner'])
    group=parent(rows,t['owner'],root)
    check(group and group==r['group'] and group!=t['folder'],'전용 폴더가 바뀌었습니다. 다시 선택하세요.')
    item=find(rows,t['owner'],BOOK,t['book'])
    check(item and selection(t,item)==plan['selected'],'선택한 작품의 이름이나 위치가 바뀌었습니다. 다시 선택하세요.')
    check(item['parents']==[group if rename else r['from']])
    check(not any(x['name']==r['targetName'] and x['parents']==[r['to']] and not x.get('trashed')
                  and x['id']!=t['folder'] for x in rows),'목적지에 같은 이름의 폴더가 생겼습니다. 목록을 다시 확인하세요.')
    check(manifest(d,t)==r['files'],'변경 직전에 폴더 내용이 달라졌습니다.')
    # Compare by ID too. A stale listing or a replacement with the same name is insufficient.
    confirm_folder(d,t['owner'],find(rows,t['owner'],ROOT,'1'),ROOT,'1')
    confirm_folder(d,t['owner'],item,BOOK,t['book'],moving=True)

def binding(t,record):
    check(all(record.get(k)==t[k] for k in ('book','folder','owner')) and record['root']=='root',
          '이동 기록의 계정 또는 작품이 다릅니다.')
    group=record['group']
    check(group!='root' and (record['from'],record['to']) in (('root',group),(group,'root')),
          '허용된 원래 위치와 목적지가 다릅니다. 다시 선택하세요.')
    check(group or record['from']=='root' and record.get('stage') in (None,'backup','stayed'))

def locate(d,t,record):
    binding(t,record)
    root,rows=scan(d,t['owner'])
    check(root==record['root'] and record['folder']==t['folder'] and record['owner']==t['owner'])
    f=find(rows,t['owner'],BOOK,t['book'])
    check(f and f['id']==t['folder'] and all(f.get('capabilities',{}).get(k) for k in
          ('canMoveItemWithinDrive','canAddChildren')),'폴더 식별자 또는 이동과 쓰기 권한 확인 필요')
    p=parent(rows,t['owner'],root)
    check(not record['group'] or record['group']==p,'상위 폴더가 변경됐습니다.')
    pos=f['parents'][0]
    check(pos in (root,p),'사용자 지정 위치입니다. 자동 정리하지 않습니다.')
    if pos==record['to'] and record.get('targetName'):
        check(f['name']==record['targetName'],'작품 폴더의 이름이 일치하지 않아 정리 완료로 표시하지 않습니다.')
    return pos

def verify(d,t,r):
    locate(d,t,r)
    current=manifest(d,t)
    check(r['files'].items()<=current.items(),'이전 판본이 누락되거나 바뀌었습니다. 복구 사본을 확인하세요.')
    groups={};seen=set()
    for i,(n,fid) in enumerate(current.items(),1):
        t['progress']=f'이동 위치와 판본 확인 중  {i} / {len(current)}'
        raw=d.read(fid,n)
        check(name(raw)==n)
        node=decode(raw,t['book'])
        check(node['id'] not in seen,'중복된 판본 식별자입니다.')
        seen.add(node['id'])
        groups.setdefault(node['ep'],{})[node['id']]={'prev':node['prev']}
    for g in groups.values():heads(g)
    check(manifest(d,t)==current,'검사 중 판본이 변경됐습니다. 지금 동기화로 다시 확인하세요.')
    return locate(d,t,r)

def guard(d,t):
    """Read-only reconciliation of an interrupted move, including on restart."""
    path=journal(t);r=load(path)
    if not r:return {}
    binding(t,r)
    if r['stage'] in ('done','stayed'):return r['files']
    check(r['stage'] in ('backup','requested','verify'),'이동 기록을 확인하세요.')
    pos=verify(d,t,r)
    if pos==r['to'] and r['to']:
        save(path,dict(r,stage='done'))
    else:
        check(pos==r['from'] and r['stage']!='verify','이동 기록과 현재 위치가 다릅니다.')
        # Reconcile a request that never moved the work. Never replay it on sync.
        save(path,dict(r,stage='stayed'))
    return r['files']

def backup(d,t,r):
    directory=t['storage']/r['backup']
    directory.mkdir(parents=True,exist_ok=False)
    groups={}
    for i,(n,fid) in enumerate(r['files'].items(),1):
        t['progress']=f'이동 전 복구 사본 확인 중  {i} / {len(r["files"])}'
        raw=d.read(fid,n)
        check(name(raw)==n and n in t['verified'],'PC와 Drive의 판본이 다릅니다.')
        node=decode(raw,t['book'])
        group=groups.setdefault(node['ep'],{})
        check(node['id'] not in group)
        group[node['id']]={'prev':node['prev']}
        dest=directory/(n+'.dpapi')
        write_local(dest,protect(raw))
        check(protect(dest.read_bytes(),True)==raw,'복구 사본 확인에 실패했습니다.')
    check(all(len(heads(g))==1 for g in groups.values()),'충돌 비교를 먼저 마쳐 주세요.')
    check({(row['ep'],row['tip']) for row in t['episodes']}=={(ep,heads(g)[0]) for ep,g in groups.items()},
          '회차별 최신 판본을 다시 동기화하세요.')
    save(directory/'index.json',dict(r,episodes=t['episodes']))

def recovery_versions(index,owner):
    r=load(index)
    check(r['owner']==owner and valid(r['book']) and r['backup']==index.parent.name)
    for n in r['files']:yield recover(index,r,n)

def recover(index,r,n):
    check(n in r['files'] and re.fullmatch(r'sd1-[a-f0-9]{64}\.json',n))
    raw=protect((index.parent/(n+'.dpapi')).read_bytes(),True)
    check(name(raw)==n,'이 사본의 판본 검증값이 다릅니다.')
    return decode(raw,r['book'])

def move(account,t,plan):
    check(t['owner']==account.cfg.get('owner') and t['storage']==storage(account),
          'Google 연결이 변경됐습니다. 다시 선택하세요.')
    selected=plan.get('selected')
    check(selected and selected[:5]==(t['owner'],t['storage'],t['book'],t['folder'],t['work']),
          '선택한 작품과 작업 대상이 다릅니다. 다시 선택하세요.')
    d=account.client()
    path=journal(t)
    check(not t['pending'] and t['active'] and not account.cancel.is_set(),'지금 동기화를 먼저 마쳐 주세요.')
    older=load(path)
    if older:
        binding(t,older)
        if older['stage'] not in ('done','stayed'):
            guard(d,t)
            older=load(path)
            if older['stage']=='done':
                if older['to']==older['root']:return '원위치 복원 확인 / 내 드라이브 바로 아래'
                check(older.get('targetName'),'이전 이동의 작품 폴더 이름을 다시 확인하세요.')
                return '정리 완료 / 스토리닷 → '+older['targetName']
    check(not plan.get('verify_only'),'현재 위치가 변경됐습니다. 새로 이동하지 않았습니다. 목록을 다시 확인하세요.')
    check(plan.get('work',t['work'])==t['work'],'작품 제목이 변경됐습니다. 목록을 다시 확인하세요.')
    root,rows=scan(d,t['owner'])
    original=find(rows,t['owner'],BOOK,t['book'])
    check(original and selection(t,original)==selected and original['name']==plan.get('sourceName',original['name']),
          '현재 작품 폴더 이름이 변경됐습니다. 다시 선택하세요.')
    def approved_files():
        files=manifest(d,t)
        check(plan.get('approvedFiles',files)==files,'목록 확인 후 원고 파일이 변경됐습니다. 다시 확인하세요.')
        return files
    if plan.get('rename'):
        group=parent(rows,t['owner'],root)
        check(group and plan['group']==group and original['parents']==[group])
        title=folder_name(rows,group,t)
        check(title==plan['rename'] and original['name']!=title)
        check(plan.get('approvedTarget',title)==title)
        files=approved_files()
        check(set(files)==t['sent'] and (not older or older['files'].items()<=files.items()))
        proof=dict(book=t['book'],folder=t['folder'],owner=t['owner'],root=root,group=group,
                   files=files,backup=uuid.uuid4().hex,stage='backup',to=group,**{'from':root})
        backup(d,t,proof)
        check(verify(d,t,proof)==group and not account.cancel.is_set())
        confirm_write(d,t,plan,dict(proof,targetName=title),rename=True)
        check(not account.cancel.is_set())
        d.call('files/'+t['folder'],'PATCH',obj={'name':title},fields='id,name,parents')
        check(verify(d,t,dict(proof,targetName=title))==group)
        return '이름 정리 완료 / 스토리닷 → '+title
    r={k:plan[k] for k in ('root','from','group','to')}
    r.update(owner=t['owner'],folder=t['folder'],book=t['book'],backup=uuid.uuid4().hex)
    check(locate(d,t,r)==r['from'])
    if r['from']!=r['root']:
        check(older and older['folder']==t['folder'] and older['owner']==t['owner'] and
              ((older['stage']=='done' and older['to']==r['from'] and older['from']==r['root']) or
               (older['stage']=='stayed' and older['from']==r['from'] and older['to']==r['root'])))
    files=approved_files()
    if older:check(older['files'].items()<=files.items(),'이동 기록과 판본 파일이 다릅니다.')
    check(set(files)==t['sent'],'판본 수가 바뀌었습니다. 먼저 동기화하세요.')
    r.update(files=files,stage='backup',priorName=original['name'])
    backup(d,t,r)
    t['progress']='원래 위치와 목적지 권한을 다시 확인합니다.'
    check(not account.cancel.is_set() and locate(d,t,r)==r['from'] and manifest(d,t)==files,
          '백업 중인 작품이 변경됐습니다. 동기화 후 다시 선택하세요.')
    if r['from']==r['root']:
        r['group']=r['to']=ensure(d,t['storage'],t['owner'],ROOT,'1',r['root'],CONTAINER,r['group'])
    _,rows=scan(d,t['owner'])
    current=find(rows,t['owner'],BOOK,t['book'])
    check(current and current['name']==original['name'],'작품 폴더 이름이 바뀌었습니다. 다시 확인하세요.')
    if r['to']==root:
        r['targetName']=undo_name(older)
        check(not any(x['parents']==[root] and x['name']==r['targetName'] and not x.get('trashed')
                      for x in rows),'원래 위치에 같은 이름의 폴더가 있습니다.')
    else:r['targetName']=folder_name(rows,r['to'],t)
    check(plan.get('approvedTarget',r['targetName'])==r['targetName'],
          '예정한 폴더 이름이 달라졌습니다. 목록을 다시 확인하세요.')
    check(not account.cancel.is_set() and manifest(d,t)==files and locate(d,t,r)==r['from'])
    save(path,dict(r,stage='requested'))
    t['progress']='작품 폴더의 위치를 변경하고 있습니다.'
    try:
        confirm_write(d,t,plan,r)
        check(not account.cancel.is_set(),'이동을 중단했습니다.')
    except Exception:
        save(path,older or dict(r,stage='stayed'))
        raise
    try:
        changes={'name':r['targetName']} if current['name']!=r['targetName'] else {}
        d.call('files/'+t['folder'],'PATCH',obj=changes,addParents=r['to'],removeParents=r['from'],fields='id,name,parents')
    except ValueError:
        if locate(d,t,r)!=r['to']:raise
    save(path,dict(r,stage='verify'))
    check(verify(d,t,r)==r['to'],'이동 후 위치 확인 필요')
    save(path,dict(r,stage='done'))
    return '원위치 복원 완료 / 내 드라이브 바로 아래' if r['to']==r['root'] else '정리 완료 / 스토리닷 → '+r['targetName']
