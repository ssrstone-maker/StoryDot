"""Single episode grant. Execute all commands on the desktop event thread."""
import json, re
from forest import now
from studio_publish import mergeVersions,digest
from studio_data import anchor

def doc(row):
    return {k:row[k] for k in ('title','body')}

def checked(obj):
    if not isinstance(obj,dict):raise ValueError()
    for key,limit in [('body',400000),('title',1000)]:
        s=obj.get(key)
        if not isinstance(s,str) or len(s)>limit or any(c in s for c in '\0\r\u2028\u2029') or (key=='title' and '\n' in s):raise ValueError()
        s.encode()
    return doc(obj)

def merge(base,pc,phone):
    result={}
    for k in ('title','body'):
        a,b,c=base[k],pc[k],phone[k]
        if b==c or a==c:result[k]=b
        elif a==b:result[k]=c
        elif k=='title' or max(s.count('\n') for s in (a,b,c))>1500:return None
        else:
            # Repeated paragraphs can yield ambiguous edit positions.
            lines=[line for line in a.split('\n') if line.strip()]
            if len(lines)!=len(set(lines)):return None
            result[k]=mergeVersions(a,b,c)
            if result[k] is None:return None
    return result

class Session:
    def __init__(self,store,eid,shelf):
        self.s=store
        self.eid=eid
        self.book=store.ep(eid)['book']
        self.prefix=digest(f'{shelf}/{self.book}/')[:24]
        self.last_conflict=None
        self.last_new=None
    @property
    def scope(self):return self.prefix+'-'+str(self.eid)
    def view(self,state='ok'):
        r=self.s.ep(self.eid)
        if r.get('book')!=self.book:raise ValueError()
        b=self.s.book(self.book)
        return dict(state=state,scope=self.scope,work=b['title'],pos=r['pos'],rev=r['rev'],
                    locked=r['state']=='발행',goal=b['goal'],spaces=b['include'],nl=b['nl'],doc=doc(r))
    def run(self,p):
        s=self.s
        op=p.get('op')
        if op=='read':return self.view()
        if op=='new' and self.last_new==(p.get('scope'),p.get('id')):return self.view()
        if p.get('scope')!=self.scope:return dict(state='changed')
        row=s.ep(self.eid)
        if row.get('book')!=self.book:raise ValueError()
        pc=doc(row)
        if op in ('note','new'):
            if p.get('rev')!=row['rev']:return self.view('stale')
            req=p.get('id')
            if not isinstance(req,str) or not re.fullmatch('[0-9a-f]{32}',req):raise ValueError()
            if op=='new':
                self.last_new=None
                old=self.scope
                key='mobileNew/'+old+'/'+req
                with s.db:
                    nxt=s.option(key)
                    if not nxt:
                        nxt=s.db.execute("insert into episodes(book,pos,title,updated) select ?,max(pos)+1,'',? from episodes where book=?",(self.book,now(),self.book)).lastrowid
                        s.db.execute('insert into options values(?,?)',(key,str(nxt)))
                self.last_new=(old,req);self.eid=nxt
            else:
                i,text=p.get('index'),p.get('note')
                lines=pc['body'].split('\n')
                if type(i)!=int or not 0<=i<len(lines) or not isinstance(text,str) or not text.strip() or len(text)>30000:raise ValueError()
                at=sum(len(x)+1 for x in lines[:i])
                if not any(r.get('phoneID')==req and r['ep']==self.eid for r in s.records(self.book,'메모')):
                    data=dict(anchor(pc['body'],at,at+len(lines[i])),phoneID=req,name=f'휴대폰 {i+1}문단',body=text,state='할 일')
                    s.record(self.book,'메모',data,self.eid)
            return self.view()
        if op!='write':raise ValueError()
        base,other=checked(p.get('base')),checked(p.get('doc'))
        merged=merge(base,pc,other)
        if p.get('resolve'):
            if p['resolve'] not in ('pc','phone'):raise ValueError()
            merged=(pc if p['resolve']=='pc' else other) if row['rev']==p.get('rev') else None
        if row['state']=='발행' and other!=pc:merged=None
        if merged is None:
            sig=(self.scope,row['rev'],digest(json.dumps(other,ensure_ascii=False)))
            if sig!=self.last_conflict:
                with s.db:
                    s._snap(row,'충돌 / PC 원고')
                    s._snap(dict(row,**other),'충돌 / 휴대폰 초안')
                self.last_conflict=sig
            return self.view('conflict')
        if merged!=pc:
            checked(merged)
            with s.db:
                s._snap(row,'휴대폰 동기화 직전')
                if merged!=other:s._snap(dict(row,**other),'병합 전 휴대폰 초안')
                s._save_body(self.eid,pc['body'],merged['title'],merged['body'],row['memo'],row['cursor'])
        return self.view()

