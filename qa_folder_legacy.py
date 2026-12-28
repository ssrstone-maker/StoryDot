"""Replay the shipped PC modules against disposable local Drive objects, never a user account."""
import subprocess,tempfile,importlib.util,sys
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
from test_drive_update import Fake
from drive_api import Account
import drive_folders as f
import drive_sync as current
from forest import Library

def load(folder,module):
    file=folder/(module+'.py')
    file.write_bytes(subprocess.check_output(['git','show','10b493b:'+file.name]))
    spec=importlib.util.spec_from_file_location('release_'+module,file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    return m

def run(tmp):
    legacy=load(tmp,'forest')
    assert legacy.VERSION=='0.7.0'
    with patch.dict(sys.modules,{'forest':legacy}):
        api=load(tmp,'drive_api')
        with patch.dict(sys.modules,{'drive_api':api}):
            old=load(tmp,'drive_sync')
    d=Fake()
    class OldClient(api.Drive):
        user=d.user
        list=d.list
        read=d.read
        upload=d.upload
        def call(self,path,method='GET',obj=None,**kw):
            if method=='POST':obj.setdefault('id',old.uid())
            return d.call(path,method,obj=obj,**kw)
    a=Account(tmp);a.cfg={'owner':'owner'};a.client=lambda:d
    olda=Account(tmp);olda.client=lambda:OldClient('not-a-key')
    def flush(s,b):
        assert not s.finish(b,old.exchange(olda,s.prepare(b)))[1]
    db=legacy.Library(tmp)
    with closing(db.db):
        s=old.Shelf(db)
        ids=[]
        for i in range(3):
            e=db.newbook('이전 작품');b=db.ep(e)['book']
            db.save(e,'회차','배포판 원고 '+str(i),'보호 메모',0)
            s.link(b,'owner');s.prepare(b)
            if i!=2:flush(s,b)
            ids.append((b,e))
        (b,e),(other,_),(pending,_)=ids
        child=s.info(b)['folder'];second=s.info(other)['folder']
    before=list(d.writes)
    db=Library(tmp)
    with closing(db.db):
        s=current.Shelf(db)
        def task(b):
            t=s.prepare(b)
            t.update(storage=f.storage(a),episodes=db.all('select e,ep,tip from sd_map where b=?',b),
                     verified={api.name(r[0]) for r in db.db.execute('select raw from sd_nodes where b=?',(b,))})
            return t
        def sync(b):assert not s.finish(b,current.exchange(a,task(b)))[1]
        sync(b);sync(other);assert d.writes==before
        sync(pending);assert d.folders[s.info(pending)['folder']]['parents']==['root']
        f.move(a,task(b),dict(root='root',group='',to='',selected=f.selection(task(b),d.folders[child]),**{'from':'root'}))
        group=d.folders[child]['parents'][0]
        assert group!='root' and d.folders[second]['parents']==['root']
        assert d.folders[group]['name']=='스토리닷' and d.folders[group]['parents']==['root']
        assert d.folders[child]['name']=='이전 작품' and d.folders[child]['parents']==[group]
        sync(b)
        db.save(e,'회차','업데이트 후 수정','보호 메모',0);sync(b)
        # Separate, older PC imports the moved work and saves a new version.
        older=legacy.Library(tmp/'second')
        with closing(older.db):
            oshelf=old.Shelf(older)
            key=s.info(b)['book']
            assert any(k==key and v==child for k,v,_ in old.catalogue(olda,'owner'))
            ob,oe,issues=oshelf.import_remote(key,child,'owner',[v for p,v in d.data.values() if p==child])
            assert not issues and older.ep(oe)['body']=='업데이트 후 수정'
            older.save(oe,'회차','구버전 PC에서 수정','',0);flush(oshelf,ob)
            sync(b)
            assert db.ep(e)['body']=='구버전 PC에서 수정' and db.ep(e)['memo']=='보호 메모'
            before=dict(d.data)
            f.move(a,task(b),dict(root='root',group=group,to='root',selected=f.selection(task(b),d.folders[child]),**{'from':group}))
            assert d.data==before and d.folders[child]['parents']==['root']
            db.save(e,'회차','되돌린 후 새 원고','보호 메모',0);sync(b)
            flush(oshelf,ob)
            assert older.ep(oe)['body']=='되돌린 후 새 원고'
        assert len(d.folders)==4 and len(d.data)==6 and s.info(b)['folder']==child
if __name__=='__main__':
    for _ in range(5):
        with tempfile.TemporaryDirectory() as temp:run(Path(temp))
    print('PASS 5 x 0.7.0 -> upgrade -> move -> other 0.7.0 PC -> undo -> exchange')
