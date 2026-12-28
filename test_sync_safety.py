"""Isolated regression tests for upgrade and simultaneous edits."""
import unittest,json
from unittest.mock import patch
import test_drive_update as fixtures
from drive_sync import uid

class SyncSafety(unittest.TestCase):
    def setUp(self):
        q=self.q=fixtures.Update()
        self.addCleanup(q.doCleanups)
        q.setUp()
        self.b=q.new()
        t=q.task(self.b)
        self.folder=t['folder']
        self.base=json.loads(next(iter(t['copies'].values())))
    def remote(self,**changes):
        v=dict(self.base,id=uid(),prev=[self.base['id']])
        v.update(changes)
        self.q.d.upload(self.folder,json.dumps(v).encode())
        return v
    def hold(self):
        q=self.q;b=self.b
        q.db.newep(b,'새 회차','로컬')
        before=dict(q.d.data)
        with self.assertRaises(ValueError):q.sync(b)
        self.assertEqual(q.d.data,before)
        self.assertEqual(len(q.task(b)['pending']),1)
    def test_orphan(self):
        self.remote(prev=[uid()])
        self.hold()
    def test_mixed_episodes(self):
        self.remote(ep=uid())
        self.hold()
    def test_cycle(self):
        i,j=uid(),uid()
        self.remote(id=i,prev=[j])
        self.remote(id=j,prev=[i])
        self.hold()
    def test_reused_revision_id(self):
        self.remote(id=self.base['id'],prev=[],title='다른 내용')
        self.hold()
    def test_new_folder_rejected(self):
        with self.assertRaises(ValueError):self.q.s.finish(self.b,('elsewhere',[],[]))
        self.assertEqual(self.q.s.info(self.b)['folder'],self.folder)
    def test_changed_permissions_and_retry(self):
        q=self.q;b=self.b
        q.db.newep(b,'두 번째','로컬 원고')
        send=q.d.upload
        def change(folder,raw):
            send(folder,raw)
            q.d.folders[folder]['shared']=True
        with patch.object(q.d,'upload',side_effect=change):
            with self.assertRaises(ValueError):q.sync(b)
        self.assertEqual(len(q.task(b)['pending']),1)
        files=dict(q.d.data)
        q.d.folders[self.folder]['shared']=False
        q.sync(b)
        self.assertFalse(q.task(b)['pending'])
        self.assertEqual(files,q.d.data)
    def test_collision_keeps_order_on_edit_and_allows_move(self):
        q=self.q;b=self.b
        for i,stamp in [('f',1),('0',3),('a',2)]:
            self.remote(ep=i*32,at=stamp,pos=2,prev=[],title=i)
        def order():
            q.sync(b)
            self.assertFalse(q.task(b)['pending'])
            return [r['title'] for r in q.db.episodes(b)][1:]
        self.assertEqual(order(),['0','a','f'])
        self.assertEqual(len(q.d.data),4)
        e=q.db.episodes(b)[2]['id']
        q.db.save(e,'a','수정 원고','메모',0)
        self.assertEqual(order(),['0','a','f'])
        self.assertEqual(len(q.d.data),5)
        q.db.move(e,1)
        self.assertEqual(order(),['0','f','a'])
        self.assertEqual(order(),['0','f','a'])
        self.assertEqual(q.db.ep(e)['memo'],'메모')
    def test_order_is_not_published_while_other_episode_has_conflict(self):
        q=self.q;b=self.b
        q.db.save(q.db.episodes(b)[0]['id'],'첫 회','PC','',0)
        self.remote(body='web')
        self.remote(ep='0'*32,prev=[],title='추가')
        _,issues=q.sync(b)
        self.assertEqual(len(issues),1)
        self.assertFalse(q.task(b)['pending'])
        q.s.resolve(b,*issues[0],None)
        self.assertEqual(len(q.task(b)['pending']),1)
        q.sync(b)
        self.assertEqual([v['title'] for v in q.db.episodes(b)],['추가','첫 회'])
        self.assertFalse(q.task(b)['pending'])
    def test_lock_must_not_be_removed_by_remote(self):
        q=self.q;b=self.b
        locked=self.remote(locked=True)
        q.sync(b)
        self.remote(locked=False,prev=[locked['id']])
        _,issues=q.sync(b)
        self.assertEqual(len(issues),1)
        self.assertEqual(q.db.episodes(b)[0]['state'],'발행')
    def test_explicit_lock_choice(self):
        q=self.q;b=self.b
        e=q.db.episodes(b)[0]['id']
        q.db.save(e,'첫 회','내 원고','메모',0)
        v=self.remote(body='발행 원고',locked=True)
        _,issues=q.sync(b)
        q.s.resolve(b,*issues[0],v['id'])
        q.sync(b)
        self.assertEqual((q.db.ep(e)['body'],q.db.ep(e)['state']),('발행 원고','발행'))
