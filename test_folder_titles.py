"""Temporary libraries only. Exercise the same consent screen used by writers."""
import time,tempfile,unittest
from unittest.mock import patch
import test_drive_update as fixture
import drive_folders as f
from drive_sync import catalogue
from forest import Library

class FolderTitles(unittest.TestCase):
    def setUp(self):
        self.q=fixture.Update()
        self.addCleanup(self.q.doCleanups)
        self.q.setUp()
        self.d=self.q.d

    def old(self,group=False):
        b=self.q.new(group)
        t=self.q.task(b)
        row=self.d.folders[t['folder']]
        row['name']='스토리닷 '+t['book'][:8]
        return b,t,row

    def remote(self):
        root,rows=f.scan(self.d,'owner')
        return f.remote_candidates(self.d,'owner',rows,set(),self.q.path,root)

    def test_grouped_names(self):
        a,b=[self.q.task(self.q.new(True)) for _ in range(2)]
        x,y=[self.d.folders[t['folder']] for t in (a,b)]
        self.assertEqual(x['parents'],y['parents'])
        p=self.d.folders[x['parents'][0]]
        self.assertEqual((p['name'],p['parents']),('스토리닷',['root']))
        self.assertEqual((x['name'],y['name']),('가상 작품','가상 작품 ('+b['book'][:8]+')'))

    def test_restore_is_not_completion(self):
        b,t,x=self.old()
        old=x['name'];files=self.d.data.copy()
        self.assertIn('정리 완료',self.q.move(b))
        self.assertEqual(x['name'],t['work'])
        self.assertIn('원위치 복원',self.q.move(b))
        self.assertEqual((x['name'],x['parents']),(old,['root']))
        self.q.move(b)
        self.assertEqual(self.d.data,files)

    def test_partial_move_must_fail(self):
        for field in ('name','parents'):
            b,t,x=self.old()
            request=self.d.call
            def partial(path,method='GET',obj=None,**kw):
                if method=='PATCH':
                    if field=='name':obj={}
                    else:kw.pop('addParents')
                return request(path,method,obj,**kw)
            with patch.object(self.d,'call',partial),self.assertRaises(ValueError):self.q.move(b)
            self.assertNotEqual(f.load(f.journal(t))['stage'],'done')

    def test_grouped_rename(self):
        b,t,x=self.old(True)
        g=x['parents'][0];files=self.d.data.copy()
        plan=dict(group=g,rename=t['work'],sourceName=x['name'],selected=f.selection(t,x))
        f.move(self.q.a,t,plan)
        self.assertEqual((x['parents'],x['name'],self.d.data),([g],t['work'],files))
        with self.assertRaises(ValueError):f.move(self.q.a,t,plan)

    def test_test_and_shared_works(self):
        b,t,x=self.old()
        x['appProperties']['sdTestRun']='trial'
        self.assertEqual(f.scan(self.d,'owner')[1],[])
        self.assertEqual(catalogue(self.q.a,'owner'),[])
        with self.assertRaises(ValueError):self.q.sync(b)
        _,_,other=self.old()
        other['shared']=True
        ready,blocked=self.remote()
        self.assertFalse(ready)
        self.assertEqual(len(blocked),1)

    def test_remote_updated_after_consent(self):
        b,t,x=self.old()
        ready,_=self.remote()
        self.q.db.newep(b,'새 회차','기존 폴더 유지');self.q.sync(b)
        before=len(self.d.writes)
        with self.assertRaises(ValueError):f.move(self.q.a,ready[0],self.q.plan(b))
        self.assertEqual(len(self.d.writes),before)
        self.assertEqual(x['parents'],['root'])

    def test_corrupt_remote_never_selected(self):
        self.old()
        fid=next(iter(self.d.data))
        self.d.data[fid]=(self.d.data[fid][0],b'{}')
        ready,blocked=self.remote()
        self.assertFalse(ready)
        self.assertEqual(len(blocked),1)

    def test_new_pc_consent_and_batch(self):
        import test_forest
        from ui import QTimer,QListWidget,QPushButton,QCheckBox,Qt
        a=self.old();b=self.old();c=self.old()
        c[2]['name']='사용자가 정한 이름'
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        s=Library(tmp.name);s.put('kiwi',False);s.put('firstUse',dict(enabled=False,seen=[]))
        w=test_forest.a.Window(s);w.show();self.addCleanup(w.close)
        desk=w.cloud;desk.timer.stop()
        desk.a.cfg=dict(owner='owner',expires_at=time.time()+600,access_token='fake')
        desk.a.client=lambda:self.d
        w.worker=lambda fn,done:done(fn(),'')
        orig=self.d.data.copy()
        before=len(self.d.writes)
        desk.show()
        self.assertIn('3개',desk.organizer.text())
        seen=[];routes=[]
        def respond(accept):
            dlg=test_forest.root.activeModalWidget()
            view=dlg.findChild(QListWidget)
            seen.append([view.item(i).checkState()==Qt.Checked for i in range(view.count())])
            if accept:
                routes.append([view.item(i).text() for i in range(view.count())])
                dlg.findChild(QCheckBox).click()
                next(x for x in dlg.findChildren(QPushButton) if '폴더 정리' in x.text()).click()
            else:dlg.reject()
        QTimer.singleShot(50,lambda:respond(False));desk.organizer.click()
        self.assertEqual(len(self.d.writes),before)
        self.assertIn('3개',desk.organizer.text())
        desk.legacy=True
        QTimer.singleShot(50,lambda:respond(False));desk.organizer.click()
        self.assertEqual(seen.pop(),[False]*3)
        self.assertEqual(len(self.d.writes),before)
        desk.legacy=False
        with patch('drive_organize.msg') as messages:
            QTimer.singleShot(50,lambda:respond(True));desk.organizer.click()
            self.assertEqual(messages.call_args.args[1].count('정리 완료'),2)
        self.assertEqual(seen,[[True,True,False]]*2)
        self.assertIn('1개',desk.organizer.text())
        self.assertEqual(orig,self.d.data)
        self.assertEqual(c[2]['parents'],['root'])
        self.assertEqual(a[2]['parents'],b[2]['parents'])
        self.assertEqual(self.d.folders[a[2]['parents'][0]]['name'],'스토리닷')
        self.assertNotEqual(a[2]['name'],b[2]['name'])
        for i,(_,t,row) in enumerate((a,b)):
            self.assertIn('스토리닷 '+t['book'][:8]+'  →  스토리닷 / '+row['name'],routes[0][i])
        self.assertFalse(s.one('select 1 from sd_books'))
        desk.dialog.close()
