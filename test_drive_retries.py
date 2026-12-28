"""Interrupted first uploads and rollback. Temporary shelves and a fake Drive only."""
import copy,unittest
from unittest.mock import patch
import drive_folders as f
from drive_sync import Shelf,uid
from drive_api import name
import test_drive_update as fixture

class Retry(unittest.TestCase):
    def setup_case(self):
        q=fixture.Update()
        self.addCleanup(q.doCleanups)
        q.setUp()
        return q

    def failed_upload(self,grouped,partial):
        q=self.setup_case()
        e=q.db.newbook('첫 제목')
        b=q.db.ep(e)['book']
        q.db.save(e,'1화','처음','내 메모',0)
        q.db.newep(b,'2화','둘째')
        q.s.link(b,'owner',grouped)
        upload=q.d.upload
        def drop(folder,raw):
            if partial:upload(folder,raw)
            raise TimeoutError()
        with patch.object(q.d,'upload',side_effect=drop),self.assertRaises(TimeoutError):q.sync(b)
        q.s=Shelf(q.db)
        q.db.saveProfile(b,'첫 제목','바뀐 제목',q.db.profile(b))
        q.db.save(e,'1화','수정 후','내 메모',0)
        return q,b,e

    def test_first_retry(self):
        for grouped in (True,False):
            for partial in (True,False):
                with self.subTest(grouped=grouped,partial=partial):
                    q,b,e=self.failed_upload(grouped,partial)
                    folders=copy.deepcopy(q.d.folders);before=q.d.data.copy()
                    pending=q.task(b)['pending']
                    q.sync(b);q.sync(b)
                    self.assertEqual(folders,q.d.folders)
                    self.assertTrue(before.items()<=q.d.data.items())
                    self.assertEqual(sorted(pending),sorted(name(raw) for _,raw in q.d.data.values()))
                    self.assertFalse(q.task(b)['pending'])
                    self.assertEqual(q.db.book(b)['title'],'바뀐 제목')
                    self.assertEqual((q.db.ep(e)['body'],q.db.ep(e)['memo']),('수정 후','내 메모'))

    def test_old_link_record(self):
        q,b,e=self.failed_upload(True,True)
        path=q.path/(q.task(b)['book']+'.link.json')
        record=f.load(path)
        f.save(path,{k:record[k] for k in ('id','parent','confirmed')})
        q.sync(b)
        self.assertFalse(q.task(b)['pending'])

    def test_changed_target(self):
        q,b,e=self.failed_upload(True,True)
        d=q.d;payload=d.data.copy();folder=next(iter(payload.values()))[0];row=d.folders[folder]
        for updates in (dict(name='바뀐 제목'),dict(parents=['root']),dict(shared=True),
                        dict(owners=[dict(permissionId='another')]),dict(trashed=True)):
            with patch.dict(row,updates),self.assertRaises(ValueError):q.sync(b)
        with patch.dict(d.folders):
            del d.folders[folder]
            replacement=uid()
            d.folders[replacement]=dict(row,id=replacement)
            with self.assertRaises(ValueError):q.sync(b)
        self.assertEqual(d.data,payload)
        self.assertTrue(q.task(b)['pending'])
        self.assertEqual(q.db.ep(e)['body'],'수정 후')

    def test_unverified_first_target(self):
        q,b,_=self.failed_upload(True,False)
        task=q.task(b)
        path=q.path/(task['book']+'.link.json')
        record=f.load(path)
        api=q.d.call
        for target in (record['id'],record['parent']):
            def stale(route,**kw):
                obj=api(route,**kw)
                if route=='files/'+target:obj['parents']=['elsewhere']
                return obj
            with patch.object(q.d,'call',side_effect=stale),self.assertRaises(ValueError):q.sync(b)
        path.unlink()
        with self.assertRaises(ValueError):q.sync(b)
        self.assertFalse(q.d.data)

    def test_bad_partial_revision_prevents_writing_other_chapters(self):
        q,b,_=self.failed_upload(False,True)
        task=q.task(b)
        # Put the existing file last. An earlier missing chapter must not be
        # uploaded until the copy already on Drive has been checked.
        task['pending']=dict(reversed(list(task['pending'].items())))
        from drive_sync import exchange
        with patch.object(q.d,'read',return_value=b'bad'),self.assertRaises(ValueError):
            exchange(q.a,task)
        self.assertEqual(len(q.d.data),1)
        self.assertTrue(q.task(b)['pending'])

    def test_long_names_display_only(self):
        import test_forest
        from ui import QListWidget,QStyleOptionViewItem,Qt,QListView
        from drive_organize import FolderRow
        v=QListWidget();v.resize(460,235)
        v.setItemDelegate(FolderRow(v));v.setWordWrap(True)
        v.setTextElideMode(Qt.ElideNone);v.setResizeMode(QListView.Adjust)
        text='폴더 번호 끝 123456\n내 드라이브 / '+'표지📖'*90+'→ 스토리닷 / '+'A'*160+'끝'
        v.addItem(text);v.show();self.addCleanup(v.close)
        test_forest.root.processEvents()
        opt=QStyleOptionViewItem();opt.initFrom(v)
        v.itemDelegate().initStyleOption(opt,v.model().index(0,0))
        self.assertEqual(v.item(0).text(),text)
        self.assertGreater(len(opt.text.splitlines()),3)
        for line in opt.text.splitlines():
            self.assertLess(opt.fontMetrics.horizontalAdvance(line),v.viewport().width()-36)
        self.assertEqual(''.join(opt.text.splitlines()),''.join(text.splitlines()))
        self.assertEqual(v.horizontalScrollBar().maximum(),0)

    def test_undo_after_two_failures(self):
        q=self.setup_case();b=q.new();t=q.task(b);row=q.d.folders[t['folder']]
        old=row['name']='스토리닷 '+t['book'][:8]
        before=q.d.data.copy()
        q.move(b)
        group=row['parents'][0]
        call=q.d.call
        def drop(path,method='GET',**kw):
            if method=='PATCH':raise TimeoutError()
            return call(path,method,**kw)
        for _ in range(2):
            with patch.object(q.d,'call',side_effect=drop),self.assertRaises(TimeoutError):q.move(b)
            q.s=Shelf(q.db);q.sync(b)
            self.assertEqual(row['parents'],[group])
        other=uid()
        with patch.dict(q.d.folders,{other:dict(row,id=other,name=old,parents=['root'],appProperties={})}):
            with self.assertRaises(ValueError):q.move(b)
            self.assertEqual(row['parents'],[group])
        q.move(b)
        self.assertEqual((row['name'],row['parents']),(old,['root']))
        self.assertEqual(before,q.d.data)
