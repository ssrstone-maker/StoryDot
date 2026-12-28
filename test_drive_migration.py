"""Disposable folder move faults. No Google credentials or live documents."""
import copy,json,unittest
from unittest.mock import patch
import drive_folders as f
from drive_sync import Shelf,uid,heads
import test_drive_update as fixtures

class Migration(unittest.TestCase):
    def setUp(self):
        q=self.q=fixtures.Update();q.setUp();self.addCleanup(q.doCleanups)
        self.d=q.d
        self.b=q.new()
        self.t=q.task(self.b)
        self.folder=self.t['folder']
        self.path=f.journal(self.t)
    def patches(self):
        return sum(m=='PATCH' for m,_,_ in self.d.writes)
    def add(self,**kw):
        node=json.loads(next(iter(self.t['copies'].values())))
        node.update(id=uid(),body='다른 기기 변경',prev=[node['id']]);node.update(kw)
        self.d.upload(self.folder,json.dumps(node).encode())
    def test_same_title_mixed_and_undo(self):
        q=self.q
        other=q.new();third=q.new()
        personal=dict(copy.deepcopy(self.d.folders[self.folder]),name='스토리닷',id='mine',appProperties={})
        self.d.folders['mine']=personal
        before=copy.deepcopy(self.d.folders)
        plans=[q.plan(b) for b in (self.b,other)]
        for b,p in zip((self.b,other),plans):f.move(q.a,q.task(b),p)
        for key in ('mine',q.task(third)['folder']):self.assertEqual(self.d.folders[key],before[key])
        self.assertEqual(len(self.d.folders),5)
        self.assertEqual(q.plan(self.b)['from'],q.plan(other)['from'])
        q.db.newep(self.b,'추가','가'*150000);q.sync(self.b)
        saved=copy.deepcopy(self.d.data)
        q.move(self.b)
        self.assertEqual(saved,self.d.data)
        self.assertEqual(q.plan(self.b)['from'],'root')
        self.assertNotEqual(q.plan(other)['from'],'root')
        self.assertEqual(self.patches(),3)
    def test_wrong_undo_and_record_rejected_before_patch(self):
        q=self.q;q.move(self.b);p=q.plan(self.b);r=f.load(self.path)
        for key,value in [('to','outside'),('root','x'),('group','x'),('from','x')]:
            with self.assertRaises(ValueError):f.move(q.a,self.t,dict(p,**{key:value}))
        for key in ['owner','book','folder','root','to','group']:
            f.save(self.path,dict(r,**{key:uid()}))
            with self.assertRaises(ValueError):q.move(self.b)
        self.assertEqual(self.patches(),1)
    def test_interrupted_both_directions(self):
        q=self.q
        for i in range(4):
            original=self.d.call
            def stop(path,method='GET',**kw):
                if method=='PATCH':raise TimeoutError()
                return original(path,method,**kw)
            with patch.object(self.d,'call',stop),self.assertRaises(TimeoutError):q.move(self.b)
            q.s=Shelf(q.db);q.sync(self.b);q.sync(self.b)
            self.assertEqual(f.load(self.path)['stage'],'stayed')
            self.assertEqual(self.patches(),i)
            self.d.lose='PATCH';q.move(self.b)
            self.assertEqual(self.patches(),i+1)
            self.assertEqual(f.load(self.path)['stage'],'done')
        self.assertEqual(q.plan(self.b)['from'],'root')
    def test_journal_disk_full(self):
        q=self.q
        save=f.save
        for stage in ('requested','verify','done'):
            def fault(path,r):
                if path==self.path and r['stage']==stage:raise OSError('disk full')
                save(path,r)
            count=self.patches()
            with patch.object(f,'save',fault),self.assertRaises(OSError):q.move(self.b)
            q.s=Shelf(q.db);q.sync(self.b)
            self.assertEqual(self.patches(),count+(stage!='requested'))
            self.assertEqual(q.task(self.b)['copies'],self.t['copies'])
    def test_arrival_while_backing_up(self):
        q=self.q;backup=f.backup
        def hook(*a):
            backup(*a);self.add()
        with patch.object(f,'backup',hook),self.assertRaises(ValueError):q.move(self.b)
        self.assertEqual(len(self.d.writes),1)
        q.sync(self.b);q.move(self.b)
        self.assertEqual(q.db.episodes(self.b)[0]['body'],'다른 기기 변경')
    def test_arrival_during_patch(self):
        q=self.q;call=self.d.call
        def hook(path,method='GET',**kw):
            result=call(path,method,**kw)
            if method=='PATCH':self.add()
            return result
        with patch.object(self.d,'call',hook):q.move(self.b)
        q.sync(self.b);q.move(self.b)
        self.assertEqual(len(self.d.data),2)
        self.assertEqual(q.db.episodes(self.b)[0]['body'],'다른 기기 변경')
    def test_late_broken_chain(self):
        q=self.q;verify=f.verify
        def hook(*args):
            self.add(prev=[uid()]);return verify(*args)
        with patch.object(f,'verify',hook),self.assertRaises(ValueError):q.move(self.b)
        q.db.newep(self.b,'과거 판본 없음','PC만')
        with self.assertRaises(ValueError):q.sync(self.b)
        self.assertEqual(len(self.d.data),2)
        self.assertEqual(self.patches(),1)
        self.assertTrue(q.task(self.b)['pending'])
    def test_replaced_id_after_success(self):
        q=self.q;q.move(self.b)
        self.d.data[uid()]=self.d.data.pop(next(iter(self.d.data)))
        q.db.newep(self.b,'보호','보관')
        with self.assertRaises(ValueError):q.sync(self.b)
        self.assertTrue(q.task(self.b)['pending'])
        self.assertEqual(len(self.d.data),1)
    def test_checksum_and_missing_flag(self):
        q=self.q;listing=self.d.list
        for fields in (dict(sha256Checksum='1'*64),dict(shared=None),dict(shared=True)):
            def inject(query,**kw):
                rows=listing(query,**kw)
                if query.startswith("'"):rows[0].update(fields)
                return rows
            with patch.object(self.d,'list',inject):
                with self.assertRaises(ValueError):q.sync(self.b)
                with self.assertRaises(ValueError):q.move(self.b)
        self.assertEqual(len(self.d.writes),1)
    def test_permission_changes_between_queries(self):
        listing=self.d.list
        def alter(query,**kw):
            rows=listing(query,**kw)
            if "'root' in parents" in query:rows[0]['shared']=True
            return rows
        with patch.object(self.d,'list',alter),self.assertRaises(ValueError):self.q.move(self.b)
        self.assertEqual(len(self.d.writes),1)
    def test_concurrent_group_on_another_pc(self):
        q=self.q;plan=q.plan(self.b)
        f.ensure(self.d,q.path/'second','owner',f.ROOT,'1','root','스토리닷')
        with self.assertRaises(ValueError):f.move(q.a,self.t,plan)
        self.assertEqual(self.patches(),0)
        q.move(self.b)
        self.assertEqual(len(self.d.folders),2)
    def test_late_cancel_and_broken_copy(self):
        q=self.q;backup=f.backup
        def cancel(*a):
            backup(*a);q.a.cancel.set()
        with patch.object(f,'backup',cancel),self.assertRaises(ValueError):q.move(self.b)
        self.assertEqual(len(self.d.writes),1)
        q.a.cancel.clear();q.move(self.b)
        i=q.path/f.load(self.path)['backup']/'index.json'
        with self.assertRaises(ValueError):list(f.recovery_versions(i,'wrong'))
        next(i.parent.glob('*.dpapi')).write_bytes(b'broken')
        with self.assertRaises(ValueError):list(f.recovery_versions(i,'owner'))
        self.assertEqual(q.task(self.b)['copies'],self.t['copies'])
        self.assertEqual(len(self.d.data),1)
    def test_cycle_with_healthy_branch(self):
        with self.assertRaises(ValueError):heads({'a':dict(prev=['b']),'b':dict(prev=['a']),'c':dict(prev=[])})
    def test_confirm_only_cannot_move_after_location_changes(self):
        q=self.q
        with patch.object(f,'verify',side_effect=TimeoutError()),self.assertRaises(TimeoutError):q.move(self.b)
        r=f.load(self.path);plan=dict(r,verify_only=True,selected=f.selection(self.t,self.d.folders[self.folder]))
        f.save(self.path,dict(r,stage='requested'))
        self.d.folders[self.folder]['parents']=['root']
        with self.assertRaises(ValueError):f.move(q.a,self.t,plan)
        self.assertEqual(self.patches(),1)
        self.assertEqual(q.plan(self.b)['from'],'root')
    def test_batch_late_edit_cancel_and_no_response(self):
        import test_forest
        from drive_organize import Organization
        from types import SimpleNamespace
        from ui import QProgressDialog
        q=self.q;other=q.new();third=q.new()
        class Desk(Organization):
            dialog=None;issues={};due={};s=q.s;a=q.a
            def paint(self):pass
            def failed(self,b,error):self.error=str(error)
        desk=Desk()
        def queue():
            return [(q.task(b),q.plan(b),str(b)) for b in (self.b,other,third)]
        def worker(fn,done):
            result=fn()
            next(x for x in test_forest.root.topLevelWidgets() if isinstance(x,QProgressDialog) and x.isVisible()).cancel()
            done(result,'')
        desk.w=SimpleNamespace(flush=lambda:True,store=q.db,worker=worker)
        items=queue()
        q.db.newep(self.b,'대기','전송 전 원고')
        with patch('drive_organize.msg') as result:
            desk.moveSelected(items);test_forest.root.processEvents()
            self.assertFalse(desk.busy)
            self.assertEqual(self.patches(),1)
            self.assertIn('위치 유지',result.call_args.args[1])
            self.assertEqual(q.plan(self.b)['from'],'root')
            self.assertNotEqual(q.plan(other)['from'],'root')
            self.assertEqual(q.plan(third)['from'],'root')
            desk.w.worker=lambda fn,done:done(None,'')
            desk.moveSelected(queue()[1:])
            self.assertFalse(desk.busy)
            self.assertIn('응답',desk.error)
            self.assertEqual(self.patches(),1)
    def test_repeated_moves(self):
        q=self.q
        for i in range(10):
            before=dict(self.d.data)
            q.move(self.b);q.s=Shelf(q.db);q.sync(self.b)
            self.assertEqual(before,self.d.data)
            self.assertEqual(q.task(self.b)['folder'],self.folder)
        self.assertEqual(len(self.d.folders),2)
        self.assertEqual(self.patches(),10)
        self.assertEqual(q.plan(self.b)['from'],'root')
    def test_windows_transient_and_persistent_locks(self):
        error=PermissionError('locked');error.winerror=32
        with patch.object(f.time,'sleep'),patch.object(f,'atomic',side_effect=error) as attempts:
            with self.assertRaisesRegex(ValueError,'사용 중'):self.q.move(self.b)
            self.assertEqual(attempts.call_count,5)
            self.assertEqual(self.patches(),0)
        original=f.atomic
        failures=[1,2]
        def temporarily(path,raw):
            if failures:
                failures.pop();raise error
            return original(path,raw)
        with patch.object(f.time,'sleep'),patch.object(f,'atomic',temporarily):self.q.move(self.b)
        self.assertEqual(self.patches(),1)
        self.assertEqual(f.load(self.path)['stage'],'done')
