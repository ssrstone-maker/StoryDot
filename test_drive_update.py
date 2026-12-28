"""Isolated fake Drive. All manuscripts and accounts are disposable."""
import copy,json,tempfile,time,unittest
from unittest.mock import patch
from pathlib import Path
from forest import Library
from drive_api import Account,Drive,name
from drive_sync import Shelf,exchange,uid
import drive_folders as f
import drive_presence as live

class Fake(Drive):
    def __init__(self):
        self.folders={};self.data={};self.writes=[];self.owner='owner'
        self.lose='';self.root='root'
    def user(self):return {'permissionId':self.owner}
    def list(self,q,**kw):
        if q==f.QUERY:return copy.deepcopy(list(self.folders.values()))
        if q==f.QUERY+" and 'root' in parents":return copy.deepcopy([v for v in self.folders.values() if v['parents']==[self.root]])
        if 'appProperties' in q:return [x for x in self.folders.values() if x['appProperties'].get('storydot')==q.split("'")[-2]]
        folder=q.split("'")[1]
        return [dict(id=k,name=name(v),shared=False,trashed=False,ownedByMe=True,owners=[self.user()],
                     parents=[folder],mimeType='application/json') for k,(p,v) in self.data.items() if p==folder]
    def call(self,path,method='GET',obj=None,**args):
        if path=='files/root':raise ValueError('root metadata not accessible')
        if path=='files/generateIds':return dict(ids=[uid()])
        if method=='GET':return copy.deepcopy(self.folders[path[6:]])
        self.writes.append((method,path,args))
        if method=='POST':
            k=obj['id'];assert k not in self.folders
            obj.setdefault('parents',[self.root])
            row=self.folders[k]=dict(obj,owners=[self.user()],shared=False,ownedByMe=True,trashed=False,
                capabilities=dict(canMoveItemWithinDrive=True,canAddChildren=True))
        else:
            row=self.folders[path[6:]]
            if 'name' in obj:row['name']=obj['name']
            if 'addParents' in args:
                resolve=lambda k:self.root if args[k]=='root' else args[k]
                assert row['parents']==[resolve('removeParents')]
                row['parents']=[resolve('addParents')]
            elif 'appProperties' in obj:row['appProperties'].update(obj['appProperties'])
        if self.lose==method:
            self.lose='';raise ValueError('응답 유실')
        return copy.deepcopy(row)
    def upload(self,folder,raw):self.data[uid()]=(folder,raw)
    def read(self,fid,n):
        raw=self.data[fid][1]
        if name(raw)!=n:raise ValueError()
        return raw

class Update(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Library(tmp.name);self.addCleanup(self.db.db.close)
        self.s=Shelf(self.db);self.d=Fake()
        self.a=Account(tmp.name);self.a.client=lambda:self.d;self.a.cfg={'owner':'owner'}
        self.path=f.storage(self.a)
    def new(self,group=False):
        e=self.db.newbook('가상 작품');b=self.db.ep(e)['book']
        self.db.save(e,'첫 회','가상 원고입니다.','개인 메모',0)
        self.s.link(b,'owner',group)
        self.sync(b);return b
    def task(self,b):
        t=self.s.prepare(b)
        t.update(storage=self.path,episodes=self.db.all('select e,ep,tip from sd_map where b=?',b),
            copies={x['filename']:x['raw'] for x in self.db.all('select * from sd_nodes where b=?',b)})
        t['verified']={name(raw) for raw in t['copies'].values()}
        return t
    def sync(self,b):
        return self.s.finish(b,exchange(self.a,self.task(b)))
    def plan(self,b):
        root,rows=f.scan(self.d,'owner')
        group=f.parent(rows,'owner',root)
        t=dict(self.s.info(b),storage=self.path,work=self.db.book(b)['title'])
        row=next(x for x in rows if x['id']==t['folder'])
        p=row['parents'][0]
        return {'root':root,'group':group,'from':p,'to':root if p!=root else group,'selected':f.selection(t,row)}
    def move(self,b):return f.move(self.a,self.task(b),self.plan(b))
    def test_initial_and_mixed(self):
        a=self.new();b=self.new();c=self.new();self.assertEqual(len(self.d.writes),3)
        before=self.d.data.copy()
        self.move(b)
        self.assertEqual(self.d.data,before)
        self.assertEqual(self.plan(a)['from'],self.plan(c)['from'])
        self.assertNotEqual(self.plan(b)['from'],self.plan(c)['from'])
        self.db.newep(b,'이동 후','새 판본');self.sync(b)
        self.move(b);self.assertEqual(self.plan(b)['from'],self.d.root)
        self.assertTrue(before.items()<=self.d.data.items());self.assertEqual(len(self.d.data),4)
        self.assertNotIn('가상 원고',f.journal(self.task(b)).read_text())
        self.assertEqual(len(list(self.path.glob('*/*.dpapi'))),3)
        self.assertTrue(any(v['body']=='새 판본' for i in self.path.glob('*/index.json') for v in f.recovery_versions(i,'owner')))
    def test_first_use(self):
        self.d.lose='POST'
        for i in range(3):self.new(True)
        self.assertEqual(len(self.d.folders),4)
        self.assertEqual(len({r['parents'][0] for r in self.d.folders.values()}),2)
    def test_interrupted(self):
        b=self.new()
        with patch.object(f,'verify',side_effect=TimeoutError()):
            with self.assertRaises(TimeoutError):self.move(b)
        self.s=Shelf(self.db);self.sync(b)
        self.assertEqual(f.load(f.journal(self.task(b)))['stage'],'done')
        self.assertEqual(len(self.d.writes),3)
        self.d.lose='PATCH';self.move(b)
        self.assertEqual(len(self.d.writes),4)
    def test_corrupt_after_move(self):
        b=self.new()
        with patch.object(f,'verify',side_effect=ValueError()):
            with self.assertRaises(ValueError):self.move(b)
        self.d.data.clear();self.db.newep(b,'미전송','보호')
        with self.assertRaises(ValueError):self.sync(b)
        self.assertTrue(self.task(b)['pending']);self.assertFalse(self.d.data)
    def test_wrong_folder_account_permissions(self):
        b=self.new();t=self.task(b);p=self.plan(b);row=self.d.folders[t['folder']]
        for change in (dict(trashed=True),dict(shared=True),dict(parents=['other']),dict(capabilities={}),dict(ownedByMe=False)):
            with patch.dict(row,change),self.assertRaises(ValueError):f.move(self.a,t,p)
        with patch.dict(self.d.folders,{'dup':dict(row,id='dup')}),self.assertRaises(ValueError):f.move(self.a,t,p)
        with patch.object(self.d,'owner','other'),self.assertRaises(ValueError):f.move(self.a,t,p)
        with patch.object(f,'atomic',side_effect=OSError()),self.assertRaises(OSError):f.move(self.a,t,p)
        self.assertEqual(len(self.d.writes),1)
    def test_unconfirmed_pending_conflict(self):
        b=self.new()
        self.db.newep(b,'대기','미전송')
        with self.assertRaises(ValueError):self.move(b)
        self.sync(b)
        t=self.task(b);v=json.loads(next(iter(t['copies'].values())))
        raw=json.dumps(dict(v,id=uid(),body='분기')).encode()
        self.d.upload(t['folder'],raw)
        with self.assertRaises(ValueError):self.move(b)
        self.sync(b)
        with self.assertRaises(ValueError):self.move(b)
        self.assertEqual(len(self.d.writes),1)
    def test_late_sharing(self):
        b=self.new(True);a=self.new()
        t=self.task(a);p=self.plan(a)
        self.d.folders[p['group']]['shared']=True
        with self.assertRaises(ValueError):f.move(self.a,t,p)
        self.assertEqual(len(self.d.writes),3)
    def test_duplicate_parent_and_partial_listing(self):
        b=self.new(True);t=self.task(b);group=self.plan(b)['group']
        with patch.dict(self.d.folders,{'dup':dict(self.d.folders[group],id='dup')}):
            with self.assertRaises(ValueError):self.new(True)
        self.assertEqual(len(self.d.writes),2)
        with patch.object(Drive,'call',return_value={'incompleteSearch':True}):
            with self.assertRaises(ValueError):Drive('fake').list(f.QUERY,details=True)
        with patch.dict(self.d.folders[group],trashed=True):
            with self.assertRaises(ValueError):self.new(True)
        self.assertEqual(len(self.d.writes),2)
    def test_interrupted_before_patch_and_recovery(self):
        b=self.new();t=self.task(b);original=self.d.call
        def stop(path,method='GET',**kw):
            if method=='PATCH':raise TimeoutError()
            return original(path,method,**kw)
        with patch.object(self.d,'call',stop),self.assertRaises(TimeoutError):self.move(b)
        self.s=Shelf(self.db);self.sync(b)
        self.assertEqual(self.plan(b)['from'],'root')
        self.assertFalse(any(m=='PATCH' for m,_,_ in self.d.writes))
        self.move(b)
        self.assertNotEqual(self.plan(b)['from'],'root')
    def test_concurrent_same_end_both_orders(self):
        for remote_first in (False,True):
            b=self.new();t=self.task(b);ep=self.db.episodes(b)[0]
            base=json.loads(next(iter(t['copies'].values())))
            web=dict(base,prev=[base['id']],id=uid(),body=base['body']+' 웹')
            self.db.save(ep['id'],base['title'],base['body']+' PC','',0)
            if not remote_first:self.sync(b)
            self.d.upload(t['folder'],json.dumps(web).encode())
            _,issues=self.sync(b)
            self.assertEqual(len(issues),1)
            key,tips=issues[0];g=self.s.graph(b,key)
            self.assertEqual({g[x]['body'] for x in tips},{base['body']+' PC',web['body']})
    def test_different_paragraphs(self):
        b=self.new();e=self.db.episodes(b)[0]['id']
        self.db.save(e,'첫 회','서두\n사건\n결말','',0);self.sync(b)
        t=self.task(b);base=json.loads(next(raw for raw in t['copies'].values() if json.loads(raw)['prev']))
        web=dict(base,prev=[base['id']],id=uid(),body='서두\n사건\n마지막')
        self.db.save(e,'첫 회','도입\n사건\n결말','',0)
        self.d.upload(t['folder'],json.dumps(web).encode())
        _,issues=self.sync(b)
        self.assertFalse(issues)
        self.assertEqual(self.db.ep(e)['body'],'도입\n사건\n마지막')
    def test_presence(self):
        b=self.new();t=self.task(b);ep=t['episodes'][0]['ep'];now=int(time.time())
        scope=('owner',t['book'],t['folder'],ep);key='sdLive'+'f'*12
        props=live.send(self.d,scope,key,now)
        self.assertEqual(props['storydot'],t['book'])
        self.assertEqual(live.state(props,key,ep,now),'')
        self.assertEqual(live.state(props,'other',uid(),now),'')
        self.assertIn('편집 중',live.state(props,'other',ep,now))
        self.assertIn('열어 둠',live.state(props,'other',ep,now+37))
        self.assertEqual(live.state(props,'other',ep,now+68),'')
        self.d.folders[t['folder']]['shared']=True
        with self.assertRaises(ValueError):live.send(self.d,scope,key,now)
        self.assertEqual(len(self.d.writes),2)

class WriterUI(unittest.TestCase):
    def test_notice_and_cancel(self):
        import test_forest
        from ui import QTimer,QListWidget,QPushButton,QCheckBox,QLabel,Qt
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        s=Library(tmp.name);s.put('kiwi',False);s.put('firstUse',dict(enabled=False,seen=[]))
        w=test_forest.a.Window(s);w.resize(1200,810);w.show()
        self.addCleanup(w.close)
        d=w.cloud;d.timer.stop()
        d.a.cfg={'owner':'owner','expires_at':time.time()+5000,'access_token':'fake'}
        fake=Fake();d.a.client=lambda:fake
        d.s.link(w.bid,'owner')
        t=d.s.prepare(w.bid);t['storage']=f.storage(d.a)
        d.s.finish(w.bid,exchange(d.a,t))
        owner='owner';folder=d.s.info(w.bid)['folder']
        ep=s.one('select ep from sd_map where e=?',w.eid)['ep']
        now=int(time.time())
        fake.folders[folder]['appProperties']['sdLive000000000001']=f'{ep}|W|{now}|{now}'
        w.worker=lambda fn,done:done(fn(),'')
        d.peer.tick();d.peer.tick()
        self.assertFalse(w.peerBar.isHidden())
        self.assertFalse(w.peerHide.isHidden())
        self.assertIn('편집 중',w.peerText.text())
        w.peerHide.click()
        self.assertTrue(w.peerHide.isHidden())
        self.assertIn('편집 중',w.peerText.text())
        self.assertEqual(s.option('driveMuteDay'),time.strftime('%Y-%m-%d'))
        d.issues[w.bid]=[('ep',[])];d.paint()
        self.assertIn('충돌',w.cloudBadge.text())
        d.issues.clear();d.failed(w.bid,ValueError('오프라인'))
        self.assertIn('보류',w.cloudBadge.text())
        with patch('drive_presence.time.strftime',return_value='2099-01-01'):
            d.peer.tick();self.assertFalse(w.peerHide.isHidden())
        d.phase.clear();d.show();test_forest.root.processEvents()
        seen=[]
        def decline():
            dialog=test_forest.root.activeModalWidget()
            view=dialog.findChild(QListWidget)
            if view:
                seen.append(view.item(0).checkState()==Qt.Unchecked and bool(view.item(0).flags()&Qt.ItemIsEnabled))
                view.item(0).setCheckState(Qt.Checked)
                button=next(x for x in dialog.findChildren(QPushButton) if '폴더 정리' in x.text())
                seen.append(not button.isEnabled() and any('모든 항목이 함께 이동' in x.text() for x in dialog.findChildren(QLabel)))
                confirm=dialog.findChild(QCheckBox)
                confirm.click()
                seen.append(button.width()>=button.fontMetrics().horizontalAdvance(button.text()) and button.isEnabled())
                view.item(0).setCheckState(Qt.Unchecked)
                view.item(0).setCheckState(Qt.Checked)
                seen.append(not confirm.isChecked() and not button.isEnabled())
                dialog.grab().save('cache/drive-review.png')
            dialog.reject()
        d.dialog.grab().save('cache/drive-settings.png')
        before=len(fake.writes)
        QTimer.singleShot(50,decline);d.organize()
        self.assertEqual(seen,[True]*4);self.assertEqual(len(fake.writes),before)
        self.assertGreater(d.location.width(),d.location.fontMetrics().horizontalAdvance(d.location.text()))
        def approve():
            dlg=test_forest.root.activeModalWidget()
            dlg.findChild(QListWidget).item(0).setCheckState(Qt.Checked)
            dlg.findChild(QCheckBox).click()
            dlg.accept()
        with patch('drive_organize.msg') as messages:
            QTimer.singleShot(50,approve);d.organize()
            self.assertIn('정리 완료 / 스토리닷 → '+s.book(w.bid)['title'],messages.call_args.args[1])
            self.assertFalse(d.busy)
        d.dialog.close()
