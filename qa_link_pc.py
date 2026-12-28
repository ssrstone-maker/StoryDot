"""Deterministic PC-side QA against disposable Qt/SQLite and Drive fixtures only."""
import time,json,tempfile,itertools
from pathlib import Path
from unittest.mock import patch
from test_drive_update import Fake,Update
from drive_sync import exchange,uid,decode
from drive_api import name
from forest import Library
from phone_sync import merge
import test_forest as qt
from PySide6.QtGui import QInputMethodEvent
log=[]
def check(label,ok,detail=''):
    log.append(dict(label=label,ok=bool(ok),detail=detail))
    print('PASS' if ok else 'ISSUE',label,detail,flush=True)

def setup():
    q=Update();q.setUp();b=q.new()
    return q,b,q.task(b),q.db.episodes(b)[0]['id']

def transaction_tests():
    for mode in ['flip','shared-file','same-name','duplicate','missing','other-account']:
        q,b,t,e=setup()
        try:
            d=q.d;folder=d.folders[t['folder']];real=d.list
            def listing(query,**kw):
                rows=real(query,**kw)
                if 'in parents' in query:
                    if mode=='flip':folder['shared']=True
                    if mode=='shared-file':rows[0]['shared']=True
                    if mode=='same-name':
                        fid=rows[0]['id']
                        d.data[fid]=(t['folder'],b'changed')
                    if mode=='duplicate':rows.append(dict(rows[0],id='dup'))
                    if mode=='missing':return []
                return rows
            if mode=='other-account':d.owner='different'
            d.list=listing
            q.db.save(e,'첫 회','새 글','보호 메모',0)
            try:q.sync(b);blocked=False
            except ValueError:blocked=True
            check(mode+' withheld',blocked and len(d.data)==1,'uploads='+str(len(d.data)-1))
            check(mode+' PC text and memo retained',q.db.ep(e)['body']=='새 글' and q.db.ep(e)['memo']=='보호 메모')
        finally:q.doCleanups()
    q,b,t,e=setup()
    try:
        q.db.save(e,'첫 회','PC에 먼저 저장','',0)
        task=q.task(b);result=exchange(q.a,task)
        q.db.save(e,'첫 회','전송 중 추가 수정','',0)
        q.s.finish(b,result)
        check('late edit remains queued',len(q.task(b)['pending'])==1)
        q.sync(b)
        check('late edit delivered once',sum(json.loads(raw)['body']=='전송 중 추가 수정' for _,raw in q.d.data.values())==1)
    finally:q.doCleanups()
    q,b,t,e=setup()
    try:
        n=json.loads(next(iter(t['copies'].values())))
        def incoming(**kw):
            node=dict(n,id=uid(),prev=[n['id']]);node.update(kw)
            q.d.upload(t['folder'],json.dumps(node).encode());q.sync(b)
        incoming(locked=True)
        check('publication lock received from other PC',q.db.ep(e)['state']=='발행',q.db.ep(e)['state'])
        check('no automatic counter-revision after lock',not q.task(b)['pending'])
    finally:q.doCleanups()

def upgrade_login():
    import drive_api,public_login
    from drive_sync import Shelf
    for client,legacy in [(public_login.CLIENT,False),(drive_api.DESKTOP_ID,True)]:
        with tempfile.TemporaryDirectory() as tmp:
            s=Library(tmp);s.put('kiwi',False);s.put('firstUse',dict(enabled=False,seen=[]))
            e=s.newbook('가상 서재');b=s.ep(e)['book']
            Shelf(s).link(b,'fixture')
            drive_api.Account(s.home).store(dict(client_id=client,owner='fixture',access_token='fake',expires_at=1))
            w=qt.a.Window(s);w.cloud.timer.stop()
            try:
                check('recover saved login mode '+('old' if legacy else 'public'),
                    w.cloud.legacy==legacy and w.cloud.a.cfg.get('owner')=='fixture' and
                    s.option('driveProvider')==('legacy' if legacy else 'public') and w.cloud.s.info(b)['owner']=='fixture')
            finally:w.close();qt.root.processEvents()

def ui_tests():
    with tempfile.TemporaryDirectory() as tmp:
        s=Library(tmp);s.put('kiwi',False);s.put('firstUse',dict(enabled=False,seen=[]))
        w=qt.a.Window(s);w.resize(1320,830);w.show();qt.root.processEvents()
        try:
            c=w.cloud;c.timer.stop();d=Fake();b=w.bid;e=w.eid
            c.a.cfg={'owner':'owner','expires_at':time.time()+3600,'access_token':'fake'}
            c.a.client=lambda:d;c.s.link(b,'owner')
            def run(fn,done):
                try:r=fn()
                except Exception as ex:done(None,str(ex))
                else:done(r,'')
            w.worker=run
            c.syncNow();c.tick();info=c.s.info(b);folder=info['folder']
            def send(row,body,**changes):
                m=s.one('select tip from sd_map where e=?',row)
                raw=s.one('select raw from sd_nodes where id=?',m['tip'])['raw']
                n=json.loads(raw);n.update(body=body,id=uid(),prev=[n['id']],at=int(time.time()*1000))
                n.update(changes)
                d.upload(folder,json.dumps(n).encode())
            before=w.editor.toPlainText()
            w.editor.setFocus();w.editor.insertPlainText('수정 내용');w.flush()
            text=w.editor.toPlainText();hadUndo=w.editor.document().isUndoAvailable()
            other=next(v['id'] for v in s.episodes(b) if v['id']!=e and v['state']!='발행')
            send(other,'다른 회차만 웹에서 바꿈')
            c.syncNow();c.tick()
            check('different episode updates in background',s.ep(other)['body']=='다른 회차만 웹에서 바꿈' and w.editor.toPlainText()==text)
            check('undo kept when only another episode changed',hadUndo and w.editor.document().isUndoAvailable(),str((hadUndo,w.editor.document().isUndoAvailable())))
            previous=s.ep(e)['pos']
            send(e,text,pos=999 if previous==1 else 1)
            if previous!=1:
                first=s.episodes(b)[0]
                send(first['id'],first['body'],pos=previous)
            c.syncNow();c.tick()
            check('position changes keep editor and undo',s.ep(e)['pos']!=previous and w.ep['pos']==s.ep(e)['pos'] and w.editor.document().isUndoAvailable() and w.editor.toPlainText()==text,(previous,s.ep(e)['pos'],w.ep['pos'],w.editor.document().isUndoAvailable()))
            send(e,'웹에서 수정')
            c.syncNow()
            ev=QInputMethodEvent('ㅎ',[]);qt.root.sendEvent(w.editor,ev);c.tick()
            check('IME prevents replacing current document',w.editor.composing and c.pending and s.ep(e)['body']==text)
            ev=QInputMethodEvent();ev.setCommitString('한글');qt.root.sendEvent(w.editor,ev);w.flush();c.tick()
            check('IME committed before conflict','한글' in s.ep(e)['body'] and c.issues.get(b),w.cloudBadge.text())
            check('two snapshots after conflict',len(s.all("select id from history where ep=? and label like 'Drive 충돌 %'",e))==2)
            c.a.cfg['expires_at']=0;c.tick()
            check('expiry does not mask existing conflict','충돌' in w.cloudBadge.text() and not w.cloudNow.isEnabled(),w.cloudBadge.text())
        finally:w.close();qt.root.processEvents()

def combinations():
    rows=['시작','별빛','어제','안개','끝']
    def doc(lines):return {'title':'제목','body':'\n'.join(lines)}
    count=failed=skipped=0
    for a,b in itertools.permutations(range(len(rows)),2):
        for op1,op2 in itertools.product(['insert','change','delete'],repeat=2):
            left=rows[:];right=rows[:];both=rows[:]
            for ix,op,target,word in sorted([(a,op1,left,'PC'),(b,op2,right,'웹')],reverse=True):
                for l in [target,both]:l[ix:ix+(op!='insert')]=[word] if op!='delete' else []
            result=merge(doc(rows),doc(left),doc(right))
            if result is None:skipped+=1
            elif result!=doc(both):failed+=1
            count+=1
    check('nonoverlapping paragraph pairs',not failed,dict(total=count,manual=skipped,wrong=failed))

if __name__=='__main__':
    transaction_tests();upgrade_login();ui_tests();combinations()
    dest=Path('cache/link-qa');dest.mkdir(exist_ok=True)
    (dest/'pc.json').write_text(json.dumps(log,ensure_ascii=False,indent=2),'utf8')
    if not all(row['ok'] for row in log):raise SystemExit(1)
