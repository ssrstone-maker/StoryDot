"""Isolated mobile sync tests. Never bind to an external interface."""
import tempfile,unittest,time,ssl,http.client,json
from forest import Library
from phone_sync import Session,merge,doc
from phone_server import Pair,LocalServer
from unittest.mock import patch

class Mobile(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.s=s=Library(t.name);self.addCleanup(s.db.close)
        self.e=s.newep(1,'초고','A\nB\nC')
        self.link=Session(s,self.e,'연습')
        self.view=self.link.view()
        self.base=self.view['doc']
    def send(self,body,**extra):
        return self.link.run(dict(op='write',scope=self.view['scope'],base=self.base,doc=dict(self.base,body=body),**extra))
    def change(self,body):self.s.save(self.e,'초고',body,'회차 메모',0)
    def history(self):return [r['body'] for r in self.s.all('select body from history where ep=? order by id',self.e)]
    def test_reopen_and_snapshot(self):
        self.send('한글 😄\n다음 문단')
        s=Library(self.s.home);self.addCleanup(s.db.close)
        self.assertEqual(s.ep(self.e)['body'],'한글 😄\n다음 문단')
        self.assertIn(self.base['body'],self.history())
    def test_transaction_failure(self):
        real=self.s._save_body
        def fail(*args):
            real(*args);raise OSError()
        with patch.object(self.s,'_save_body',side_effect=fail),self.assertRaises(OSError):self.send('실패')
        self.assertEqual(self.link.view(),self.view);self.assertEqual(self.history(),[])
        self.assertEqual(self.send('재시도')['doc']['body'],'재시도')
    def test_publish_during_disconnect(self):
        self.s.state(self.e,'발행')
        self.assertEqual(self.send('수정')['state'],'conflict')
        self.assertEqual(self.send('수정',resolve='phone',rev=0)['state'],'conflict')
        self.assertEqual(self.link.view()['doc'],self.base);self.assertIn('수정',self.history())
    def test_conflict_copies(self):
        self.change('PC');r=self.send('모바일');self.send('모바일')
        self.assertEqual(r['state'],'conflict');self.assertEqual(self.history()[-2:],['PC','모바일'])
        self.assertEqual(self.history().count('모바일'),1)
        self.change('PC 2');self.assertEqual(self.send('모바일',resolve='phone',rev=r['rev'])['state'],'conflict')
        self.assertEqual(self.link.view()['doc']['body'],'PC 2')
    def test_merge_and_retry(self):
        self.change('A\nB\nPC')
        for _ in range(2):self.assertEqual(self.send('휴대폰\nB\nC')['doc']['body'],'휴대폰\nB\nPC')
        self.assertEqual(self.s.ep(self.e)['memo'],'회차 메모')
        self.assertIn('휴대폰\nB\nC',self.history())
    def test_simultaneous_delete(self):
        self.change('A\nC');self.assertEqual(self.send('A\n수정\nC')['state'],'conflict')
    def test_repeat_ambiguous(self):
        f=lambda x:dict(body=x,title='t')
        self.assertIsNone(merge(f('A\nB\nA'),f('B\nA'),f('A\nB\nAA')))
    def test_scope(self):
        r=Session(self.s,5,'연습')
        self.assertEqual(r.run(dict(op='write',scope=self.view['scope']))['state'],'changed')
        self.assertNotEqual(Session(self.s,self.e,'다른 서재').scope,self.link.scope)
    def test_note_duplicate(self):
        p=dict(op='note',id='a'*32,rev=0,index=2,note='마지막',scope=self.link.scope)
        self.link.run(p);self.link.run(p)
        self.assertEqual(sum(r.get('phoneID')==p['id'] for r in self.s.records(1,'메모')),1)
        self.change('D');self.assertEqual(self.link.run(p)['state'],'stale')
    def test_new_retry(self):
        p=dict(op='new',id='a'*32,rev=0,scope=self.link.scope)
        a=self.link.run(p)
        self.assertEqual(a,self.link.run(p))
        self.assertEqual(a,Session(self.s,self.e,'연습').run(p))
        self.assertEqual(len(self.s.episodes(1)),7)
        self.assertEqual(self.send('old')['state'],'changed')
    def test_bad_input(self):
        for v in ['X\0','Y'*400001,{},3]:
            with self.assertRaises(ValueError):self.send(v)
        self.assertEqual(self.link.view(),self.view)
    def test_pair(self):
        p=Pair();v={'key':'1'*64,'token':p.secret}
        self.assertEqual(p.check(dict(v,token='wrong'),'local'),'expired')
        self.assertEqual(p.check(v,'local'),'wait')
        self.assertEqual(p.check(dict(v,key='2'*64),'other'),'expired')
        p.approve()
        self.assertEqual(p.check(v,'local'),'ok')
        self.assertEqual(p.check(dict(v,key='2'*64),'other'),'expired')
        p.expires=0;self.assertEqual(p.check(v,'local'),'expired')
    def test_request_boundaries(self):
        s=LocalServer('127.0.0.1',0);self.addCleanup(s.stop)
        for origin,host in [('',s.host),('https://example.org',s.host),(s.url,'example.org')]:
            c=http.client.HTTPSConnection(s.host,context=ssl._create_unverified_context(),timeout=5)
            c.request('POST','/sync',b'{}',{'Host':host,'Origin':origin,'Content-Type':'application/json'})
            self.assertEqual(c.getresponse().status,403);c.close()
        self.assertTrue(s.calls.empty())
if __name__=='__main__':unittest.main(verbosity=2)

