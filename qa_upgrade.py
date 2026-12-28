"""Offline Windows upgrade QA using released packages and a candidate build.
Usage: runtime/python.exe -B -X utf8 qa_upgrade.py cache/upgrade-build/dist
"""
import os,sys,tempfile,subprocess,hashlib,zipfile,sqlite3,json
from contextlib import closing
from pathlib import Path

INSTALL=r"""
$ErrorActionPreference='Stop'
$root=$env:QA_ROOT
$menu=Join-Path $root 'menu'
$desk=Join-Path $root 'desk'
$programs=Join-Path $root 'Programs\StoryDot'
New-Item -ItemType Directory -Force -Path $desk | Out-Null
$assembly=[Reflection.Assembly]::LoadFile($env:QA_EXE)
$fn=$assembly.GetType('Setup').GetMethod('Install',[Reflection.BindingFlags]'Static,NonPublic')
$shell=New-Object -ComObject WScript.Shell
$normal='스토리닷.lnk'
$desktop=Join-Path $desk $normal
if($env:QA_PHASE -eq 'old'){
    if($fn.GetParameters().Length -ne 3){throw 'Expected release installer'}
    $dir=$fn.Invoke($null,@($programs.ToString(),$menu.ToString(),$false))
    Copy-Item -LiteralPath (Join-Path $menu $normal) -Destination $desktop
}else{
    if($fn.GetParameters().Length -ne 5){throw 'Expected candidate installer'}
    $dir=$fn.Invoke($null,@($programs.ToString(),$menu.ToString(),$desk.ToString(),$false,$true))
    $link=$shell.CreateShortcut((Join-Path $menu '스토리닷 (일반 계정 별도 서재).lnk'))
    if($link.TargetPath -ne (Join-Path $dir '일반 계정 별도 서재.cmd')){throw 'Separate shelf shortcut'}
}
foreach($p in @($desktop,(Join-Path $menu $normal))){
    $lnk=$shell.CreateShortcut($p)
    if($lnk.TargetPath -ne (Join-Path $dir 'runtime\pythonw.exe') -or $lnk.WorkingDirectory -ne $dir -or !$lnk.Arguments.Contains((Join-Path $dir 'app.py'))){throw 'Stale application link'}
}
[IO.File]::WriteAllText((Join-Path $root 'location.txt'),$dir)
"""
FIXTURE=r"""
import app,writer_ai as ai,drive_api,drive_sync,public_login,os,sys,sqlite3,time
from pathlib import Path
assert app.HOME.resolve()==Path(os.environ['QA_HOME']).resolve()
a=app.app()
profile=app.HOME.name
if sys.argv[1]=='old':
 s=app.Library()
 s.daily()
 e=s.newbook('시험 작품 '+profile)
 b=s.ep(e)['book']
 s.save(e,'원고 1','초안','메모',0);s.snap(e,'이전 판본')
 s.save(e,'원고 1','확정 원고','발행 메모',0);s.state(e,'발행')
 e2=s.newep(b,'긴 원고','가나다 🌙\n'*25000)
 s.save(e2,'긴 원고',s.ep(e2)['body']+'최종 수정','개인 메모',4)
 s.setTargets(b,s.book(b)['title'],4200,1,0,'125',1100,3900,56000)
 s.saveProfile(b,s.book(b)['title'],s.book(b)['title'],dict(author='작가',genre='판타지',platform='연재처',synopsis='소개',memo='작품 메모',cover=b'test-cover-bytes'))
 for kind in ['인물','복선','사전','메모']:
  s.card(b,dict(kind=kind,name='테스트'+kind,detail='설정',source=e,status='제안 제외' if kind=='사전' else ''))
 s.config(b,'locked',True);s.record(b,'test',dict(detail='참고'),e2)
 for k,v in dict(dark=True,px=19,kiwi=False,uiPercent=110,pageMode=2,writingWidth='넓게',
    firstUse={'enabled':False,'seen':['welcome','drive']},last=e2,leftOpen=False,rightOpen=False,
    ideaOptions=dict(interval=120,cap=2.0),sentenceBar=False,driveProvider='public',
    ai=dict(engine=ai.OLLAMA,pcEngine=ai.OLLAMA,ollama='qwen3:8b',budget=4.5)).items():s.put(k,v)
 ai.save_key(s.home,'dummy-'+profile)
 drive_api.Account(s.home).store(dict(client_id=public_login.CLIENT,access_token='dummy',owner='fixture',expires_at=1))
 shelf=drive_sync.Shelf(s);shelf.link(b,'fixture');t=shelf.prepare(b)
 shelf.finish(b,('fake_folder',[],list(t['pending'])))
 s.newep(b,'전송 대기','보낼 문장');shelf.prepare(b)
 w=app.Window(s);w.cloud.timer.stop()
 with s.db:
  s.db.execute("insert into charges(stamp,model,task,effort,cost,status,usage) values('2026','model','sample','low',0,'test','{}')")
  s.db.execute("insert into rescue values(?,?,?,?,?,?,?)",('rescue',e2,'test','title','임시 원고','메모','2026'))
 assert w.close()
else:
 w=app.openWorkspace(app.HOME);w.cloud.timer.stop()
 w.show();a.processEvents()
 s=w.store
 assert w.book['title']=='시험 작품 '+profile
 assert w.editor.toPlainText().endswith('최종 수정') and w.ep['memo']=='개인 메모'
 assert w.aikey=='dummy-'+profile and w.settings['budget']==4.5 and w.settings['ollama']=='qwen3:8b'
 assert w.cloud.a.cfg['owner']=='fixture' and not w.cloud.legacy and w.cloud.s.info(w.bid)['folder']=='fake_folder'
 assert w.guidePrefs()['enabled']==False and w.recoveryBar.isVisible()
 assert app.isDark() and w.pageMode==2 and w.uiPercent==110 and w.writingWidth=='넓게'
 assert not w.leftOpen and not w.rightOpen and not w.ideaToggle.isChecked()
 assert w.close()
"""
def launch(directory,root,profile,phase):
    env=dict(os.environ,LOCALAPPDATA=str(root),USERPROFILE=str(root),APPDATA=str(root),
             QT_QPA_PLATFORM='offscreen',QA_HOME=str(root/profile))
    env.pop('MOONFOREST_HOME',None)
    if profile!='MoonForest':env['MOONFOREST_HOME']=env['QA_HOME']
    subprocess.run([str(directory/'runtime/python.exe'),'-B','-X','utf8','-c',FIXTURE,phase],
                   env=env,cwd=directory,check=True,timeout=70)
def install(exe,root,phase):
    subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',INSTALL],
        check=True,env=dict(os.environ,QA_ROOT=str(root),QA_EXE=str(exe.resolve()),QA_PHASE=phase),timeout=90)
    installed=Path((root/'location.txt').read_text('utf-8-sig'))
    assert installed.is_relative_to(root)
    return installed
def snapshot(file):
    with closing(sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        assert db.execute('pragma integrity_check').fetchall()==[('ok',)]
        data={}
        for table, in db.execute("select name from sqlite_master where type='table'"):
            cols=[x[1] for x in db.execute('pragma table_info("'+table+'")')]
            rows=db.execute('select * from "'+table+'" order by rowid').fetchall()
            if table=='options':rows=[r for r in rows if r[0] not in ('dailyVerified','libraryRelease')]
            data[table]=(cols,rows)
        return data
def compare(before,after):
    for table,(cols,rows) in before.items():
        names,now=after[table]
        same=[tuple(row[names.index(c)] for c in cols) for row in now]
        assert rows==same,(table,len(rows),len(now),[c for c in cols if [x[cols.index(c)] for x in rows]!=[x[cols.index(c)] for x in same]])
def check_version(ver,new):
    released=Path('dist')
    for line in (released/f'StoryDot-{ver}-SHA256.txt').read_text('utf-8-sig').splitlines():
        sha,n=line.split()
        assert hashlib.sha256((released/n).read_bytes()).hexdigest()==sha
    with tempfile.TemporaryDirectory(dir='cache',prefix='up-') as tmp:
        root=Path(tmp).resolve()
        old=install(released/f'StoryDot-{ver}-Setup-x64.exe',root,'old')
        profiles=['MoonForest','StoryDotPublic']
        for p in profiles:launch(old,root,p,'old')
        data={p:snapshot(root/p/'library.sqlite3') for p in profiles}
        sensitive={p:p.read_bytes() for p in root.glob('*/*.dpapi')}
        assert len(sensitive)==4
        previous={f:(old/f).read_bytes() for f in ('app.py','forest.py','distribution.json')}
        current=install(next(new.glob('*Setup-x64.exe')),root,'new')
        assert current==old and (current/'StoryDot.install').is_file()
        [backup]=list(old.parent.glob('previous-'+ver+'-*'))
        assert all((backup/f).read_bytes()==raw for f,raw in previous.items())
        assert not list(old.parent.glob('*.storydot-updating'))
        print('PASS',ver,'same install path, previous program retained',flush=True)
        for p in profiles:
            home=root/p
            assert snapshot(home/'library.sqlite3')==data[p]
            launch(current,root,p,'new')
            compare(data[p],snapshot(home/'library.sqlite3'))
            [archive]=list((home/'backups').glob('*-update-*.zip'))
            with zipfile.ZipFile(archive) as a:
                assert a.namelist()==['library.sqlite3']
                (root/'copy.db').write_bytes(a.read('library.sqlite3'))
                assert snapshot(root/'copy.db')==data[p]
            print('PASS',ver,p,len(data[p]),'tables + backup + installed UI',flush=True)
        with zipfile.ZipFile(next(new.glob('*Windows-x64.zip'))) as z:
            dest=root/'zip'
            z.extractall(dest)
            [unpacked]=list(dest.iterdir())
        for p in profiles:
            launch(unpacked,root,p,'again')
            compare(data[p],snapshot(root/p/'library.sqlite3'))
            assert len(list((root/p/'backups').glob('*-update-*.zip')))==1
        assert all(k.read_bytes()==v for k,v in sensitive.items())
        print('PASS ZIP reopen + credentials unchanged + shortcuts',flush=True)
if __name__=='__main__':
    for version in ('0.6.0','0.7.0'):check_version(version,Path(sys.argv[1]))
