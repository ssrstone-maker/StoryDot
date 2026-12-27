import tempfile,unittest,json,threading
from unittest.mock import Mock,patch
from pathlib import Path
from forest import Library
from drive_sync import Shelf,uid,exchange,decode
from drive_api import Account,Drive,name,client_settings,client_fields,DESKTOP_ID,WEB_ID

class Cloud(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.s=s=Library(tmp.name);self.addCleanup(s.db.close)
        self.d=d=Shelf(s);self.e=s.newep(1,'테스트','하나\n둘\n셋')
        d.link(1,'owner');self.initial=t=d.prepare(1)
        self.base=next(json.loads(x) for x in t['pending'].values() if json.loads(x)['title']=='테스트')
        self.assertEqual(d.finish(1,('dir',[],list(t['pending']))),(set(),[]))
    def raw(self,body='새 본문',**kw):
        r=dict(self.base,id=uid(),prev=[self.base['id']],body=body);r.update(kw)
        return json.dumps(r,ensure_ascii=False).encode()
    def local(self,body):
        self.s.save(self.e,'테스트',body,'비공개 메모',0)
    def receive(self,*parts):
        return self.d.finish(1,('dir',parts,[]))
    def test_first_download(self):
        self.assertEqual(self.receive(self.raw()),({self.e},[]))
        self.assertEqual(self.s.ep(self.e)['body'],'새 본문')
        self.assertFalse(self.d.prepare(1)['pending'])
        self.assertEqual(self.s.one('select * from history where ep=? order by id desc',self.e)['body'],self.base['body'])
    def test_offline_restart(self):
        self.local('보존');t=self.d.prepare(1)
        self.assertEqual(len(t['pending']),1)
        self.assertNotIn('비공개 메모',str(json.loads(next(iter(t['pending'].values())))))
        restored=Library(self.s.home)
        try:self.assertEqual(Shelf(restored).prepare(1)['pending'],t['pending'])
        finally:restored.db.close()
    def test_edit_during_upload(self):
        self.d.prepare(1);self.local('첫째\n둘\n셋')
        self.assertEqual(self.receive(self.raw('하나\n둘\n셋째')),({self.e},[]))
        self.assertEqual(self.s.ep(self.e)['body'],'첫째\n둘\n셋째')
        self.assertEqual(self.s.ep(self.e)['memo'],'비공개 메모')
    def test_concurrent(self):
        self.local('PC 수정')
        changed,issues=self.receive(self.raw('갤럭시 수정'))
        self.assertFalse(changed);ep,tips=issues[0]
        self.assertEqual(len(tips),2)
        self.assertEqual(self.s.ep(self.e)['body'],'PC 수정')
        self.assertEqual(len(self.s.all("select * from history where ep=? and label like 'Drive 충돌 %'",self.e)),2)
        pick=next(k for k in tips if self.d.graph(1,ep)[k]['body']=='갤럭시 수정')
        self.d.resolve(1,ep,tips,pick)
        self.assertEqual(self.s.ep(self.e)['body'],'갤럭시 수정')
        self.assertEqual(self.receive(),(set(),[]))
    def test_stale_selection(self):
        self.local('수정');ep,tips=self.receive(self.raw())[1][0]
        self.local('다른 원고')
        with self.assertRaises(ValueError):self.d.resolve(1,ep,tips,tips[0])
        self.assertEqual(self.s.ep(self.e)['body'],'다른 원고')
    def test_publish_lock(self):
        self.s.state(self.e,'발행')
        ch,issues=self.receive(self.raw());self.assertFalse(ch);self.assertTrue(issues)
        self.assertEqual(self.s.ep(self.e)['body'],self.base['body'])
    def test_bad_input(self):
        for bad in [self.raw(book=uid()),self.raw(prev=[uid()]),self.raw('형식\r오류')]:
            with self.assertRaises(ValueError):self.receive(self.raw(),bad)
            self.assertEqual(len(self.d.graph(1,self.base['ep'])),1)
    def test_failure_rolls_back(self):
        with patch.object(self.s,'_save_body',side_effect=OSError()):
            with self.assertRaises(OSError):self.receive(self.raw())
        self.assertEqual(self.s.ep(self.e)['body'],self.base['body'])
        self.assertEqual(len(self.d.graph(1,self.base['ep'])),1)
    def test_phone_chapters(self):
        extras=[self.raw(str(i),ep=uid(),prev=[],pos=i) for i in (8,7)]
        ch,issues=self.receive(*extras);self.assertEqual(len(ch),2)
        self.assertEqual([x['body'] for x in self.s.episodes(1)[-2:]],['7','8'])
    def test_no_upload_other_owner(self):
        a=Mock();drive=a.client.return_value;drive.user.return_value={'permissionId':'other'}
        with self.assertRaises(ValueError):exchange(a,self.initial)
        drive.upload.assert_not_called()
        with self.assertRaises(ValueError):self.d.link(1,'other')
    def test_missing_history(self):
        a=Mock();drive=a.client.return_value;drive.user.return_value={'permissionId':'owner'}
        drive.files.return_value={}
        self.local('원고');t=self.d.prepare(1)
        with self.assertRaises(ValueError):exchange(a,t)
        drive.upload.assert_not_called()
    def test_modified_file(self):
        with patch.object(Drive,'call',return_value=b'wrong'):
            with self.assertRaises(ValueError):Drive('fake').read('id',name(b'expected'))
    def test_shared(self):
        with patch.object(Drive,'list',return_value=[dict(id='dir',shared=True)]):
            with self.assertRaises(ValueError):Drive('fake').folder(uid(),'dir')
    def test_key_storage(self):
        a=Account(self.s.home);a.store({'refresh_token':'fake-example-secret'})
        self.assertNotIn(b'fake-example-secret',a.path.read_bytes())
        self.assertEqual(Account(self.s.home).cfg,a.cfg)
        a.store({});self.assertFalse(Account(self.s.home).cfg)
    def test_clients(self):
        with patch('drive_api.client_path',return_value=Path(self.s.home)/'absent'):
            c=client_settings()
            self.assertEqual(c,{'client_id':DESKTOP_ID,'web':WEB_ID})
            self.assertEqual(client_fields(c),dict(client_id=DESKTOP_ID))
        self.assertEqual(WEB_ID.split('-')[0],DESKTOP_ID.split('-')[0])
        self.assertNotEqual(WEB_ID,DESKTOP_ID)
