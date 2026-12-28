"""Use only the in-memory Drive. Check the write log even when an exception is raised."""
import copy,unittest
from unittest.mock import patch
import drive_folders as f
from drive_api import Drive
from drive_sync import uid
import test_drive_update as fixture


class MoveSafety(unittest.TestCase):
    def setUp(self):
        self.q=q=fixture.Update()
        self.addCleanup(q.doCleanups);q.setUp()
        self.b=q.new()
        self.t=q.task(self.b)
        self.d=q.d
        self.row=self.d.folders[self.t['folder']]
        self.plan=q.plan(self.b)

    def writes(self):
        return [path for method,path,_ in self.d.writes if method=='PATCH']

    def blocked(self,task=None,plan=None):
        before=self.writes()
        with self.assertRaises(ValueError):
            f.move(self.q.a,task or self.t,plan or self.plan)
        self.assertEqual(self.writes(),before)

    def test_swap_identical_titles_and_paths(self):
        b=self.q.new()
        other=self.q.task(b)
        self.d.folders[other['folder']]['name']=self.row['name']
        self.blocked(task=other)
        self.blocked(plan=self.q.plan(b))
        self.blocked(plan={k:v for k,v in self.plan.items() if k!='selected'})
        self.assertEqual(len(self.d.folders),2)

    def test_wrong_connection_same_account(self):
        with patch.dict(self.q.a.cfg,client_id='different-project'):
            self.blocked()
        with patch.dict(self.q.a.cfg,owner='different-account'):
            self.blocked()

    def test_confusing_and_replaced_names(self):
        for v in ['another','표시\u202e이름','두\n줄']:
            with self.subTest(v=v),patch.dict(self.row,name=v):
                self.blocked()
        with patch.dict(self.row,name='A\u202eB'),self.assertRaises(ValueError):
            f.selection(self.t,self.row)
        new=uid()
        with patch.dict(self.d.folders,{new:dict(self.row,id=new)}):
            del self.d.folders[self.t['folder']]
            self.blocked()

    def test_unrelated_folder_same_name_is_ignored(self):
        for marker in ({},{'sdTestRun':'test','storydot':self.t['book']}):
            false_id=uid()
            self.d.folders[false_id]=dict(self.row,id=false_id,appProperties=marker)
        unrelated=copy.deepcopy(self.d.folders)
        del unrelated[self.row['id']]
        self.q.move(self.b)
        self.assertEqual(self.writes(),['files/'+self.row['id']])
        for k,v in unrelated.items():self.assertEqual(self.d.folders[k],v)

    def test_move_inventory_includes_visible_items_not_owned_by_user(self):
        with patch.object(Drive,'call',return_value={'files':[]}) as api:
            Drive('fixture').files(self.t['folder'],move_owner='owner')
            req=api.call_args.kwargs
            self.assertNotIn("'me' in owners",req['q'])
            self.assertIn("'"+self.t['folder']+"' in parents",req['q'])
            self.assertIn('trashed=false',req['q'])
            self.assertIn('parents',req['fields'])

    def test_block_mixed_contents_and_unknown_ownership(self):
        listing=self.d.list
        for change in [dict(name='notes.txt'),dict(mimeType=f.MIME),dict(shared=True),dict(ownedByMe=False),
                       dict(owners=[{'permissionId':'other'}]),dict(owners=[]),dict(driveId='team'),dict(trashed=True),
                       dict(mimeType='application/vnd.google-apps.shortcut'),dict(parents=[uid()]),dict(parents=[])]:
            def inject(query,**kw):
                rows=listing(query,**kw)
                if query.startswith("'"):rows[0].update(change)
                return rows
            with self.subTest(change=change),patch.object(self.d,'list',inject):
                self.blocked()
                root,rows=f.scan(self.d,'owner')
                ready,skipped=f.remote_candidates(self.d,'owner',rows,set(),self.q.path,root)
                self.assertFalse(ready);self.assertTrue(skipped)
        self.assertEqual(len(self.d.folders),1)

    def test_extra_visible_child_in_linked_work(self):
        listing=self.d.list
        def inject(query,**kw):
            rows=listing(query,**kw)
            if query.startswith("'"):rows.append(dict(id='extra',name='personal.pdf',shared=False))
            return rows
        with patch.object(self.d,'list',inject):
            self.blocked()
            self.q.sync(self.b)  # The guard applies to moves only.
        self.assertEqual(self.row['parents'],['root'])

    def test_file_replaced_between_confirmation_and_backup(self):
        files=self.d.files(self.t['folder'])
        self.d.data[uid()]=self.d.data.pop(next(iter(files.values())))
        self.blocked(plan=dict(self.plan,approvedFiles=files))

    def test_another_books_real_revision_is_rejected(self):
        other=self.q.task(self.q.new())
        self.d.upload(self.t['folder'],next(iter(other['copies'].values())))
        self.blocked()
        root,rows=f.scan(self.d,'owner')
        ready,skipped=f.remote_candidates(self.d,'owner',rows,set(),self.q.path,root)
        self.assertEqual([x['book'] for x in ready],[other['book']])
        self.assertEqual(len(skipped),1)

    def test_destination_taken_after_preview(self):
        self.q.new(True)
        plan=self.q.plan(self.b)
        plan['approvedTarget']=self.t['work']
        self.blocked(plan=plan)

    def test_post_request_location_drift_never_reports_success(self):
        api=self.d.call
        def change(path,method='GET',**kw):
            result=api(path,method,**kw)
            if method=='PATCH':self.row['parents']=['different']
            return result
        with patch.object(self.d,'call',change),self.assertRaises(ValueError):
            self.q.move(self.b)
        self.assertEqual(f.load(f.journal(self.t))['stage'],'verify')
        with self.assertRaises(ValueError):self.q.sync(self.b)
        self.assertEqual(len(self.writes()),1)
        self.assertEqual(self.q.task(self.b)['copies'],self.t['copies'])

    def test_rename_and_sharing_at_last_step(self):
        save=f.save
        for kind in ('renamed','shared','wrong book','relocated','changed owner','lost permission','same name'):
            def change(path,obj):
                save(path,obj)
                if obj.get('stage')!='requested':return
                parent=self.d.folders[obj['group']]
                if kind=='renamed':self.row['name']='changed'
                if kind=='shared':parent['shared']=True
                if kind=='wrong book':self.row['appProperties'][f.BOOK]=uid()
                if kind=='relocated':self.row['parents']=['elsewhere']
                if kind=='changed owner':self.row['owners']=[dict(permissionId='other')]
                if kind=='lost permission':self.row['capabilities']={}
                if kind=='same name':
                    fid=uid()
                    self.d.folders[fid]=dict(self.row,id=fid,appProperties={},parents=[obj['group']],name=obj['targetName'])
            with self.subTest(kind=kind),patch.object(f,'save',change):
                self.plan=self.q.plan(self.b)
                self.blocked()
                self.assertEqual(f.load(f.journal(self.t))['stage'],'stayed')
            self.doCleanups()
            self.setUp()

    def test_stale_list_vs_fresh_folder_lookup(self):
        api=self.d.call
        for change in (dict(id=uid()),dict(name='swapped'),dict(shared=True),dict(appProperties={}),
                       dict(parents=['other']),dict(trashed=True),dict(capabilities={})):
            def mismatch(path,method='GET',**kw):
                row=api(path,method,**kw)
                if method=='GET' and path=='files/'+self.t['folder']:row.update(change)
                return row
            with self.subTest(change=change),patch.object(self.d,'call',mismatch):
                self.blocked()

    def test_undo_and_rename_also_recheck_original(self):
        self.q.move(self.b)
        self.row['name']='이전 표시명'
        p=self.q.plan(self.b)
        api=self.d.call
        def replace(path,method='GET',**kw):
            row=api(path,method,**kw)
            if path=='files/'+self.t['folder'] and method=='GET':row['id']=uid()
            return row
        with patch.object(self.d,'call',replace):
            self.blocked(plan=p)
            self.blocked(plan=dict(p,rename=self.t['work']))
        self.assertEqual(len(self.writes()),1)

    def test_actual_root_id_is_not_the_alias(self):
        self.row['parents']=['actual-root-id']
        self.d.root='actual-root-id'
        root,rows=f.scan(self.d,'owner')
        self.assertEqual(rows[0]['parents'],[root])
        self.q.move(self.b)
        self.assertEqual(len(self.writes()),1)
        self.assertNotEqual(self.row['parents'],[self.d.root])
        self.q.move(self.b)
        self.assertEqual(self.row['parents'],[self.d.root])
