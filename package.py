from pathlib import Path
import zipfile,hashlib,re,subprocess,sys,os,tempfile
from forest import VERSION
name='StoryDot-'+VERSION+'-Windows-x64'
target=Path('dist')/(name+'.zip')
target.parent.mkdir(exist_ok=True)
sources=['drive_api.py','drive_sync.py','drive_ui.py','Google Drive 연습.cmd','외부 집필 안내.txt','phone_ui.py','phone_server.py','phone_sync.py','phone.html','phone.js','휴대폰 연결 안내.txt','휴대폰 연결 연습.cmd','studio.py','studio_data.py','studio_publish.py','studio_records.py','studio_review.py','studio_widgets.py','narrate.ps1','작가 도구 안내.txt','app.py','forest.py','library_ui.py','ui.py','aid_ui.py','writer_ai.py','korean.py','sentence.py','sentence_ui.py','drop.svg','drop-dark.svg','스토리닷 실행.cmd','사용 안내.txt','distribution.json']
sources.extend(['local_setup.py','guides.py','archives.py','public_login.py','일반 계정 별도 서재.cmd'])
sources.append('safety.py')
sources.append('memo_organizer.py')
sources.append('writing_view.py')
sources.extend(['drive_presence.py','drive_folders.py','drive_organize.py'])
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as zip:
    files=[Path(s) for s in sources]+sorted(p for root in ['runtime','licenses'] for p in Path(root).rglob('*') if p.is_file())
    for p in files:
        if '__pycache__' in p.parts or p.suffix=='.pyc':continue
        if p.suffix in ('.log','.sqlite3','.gguf','.env','.dpapi','.db','.key'):raise ValueError(p)
        b=p.read_bytes()
        if p.suffix in ['.txt','.cmd'] and p.name in sources:
            b=b.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
            if p.suffix=='.txt':b=b'\xef\xbb\xbf'+b
        if p.name in sources and re.search(rb'(?:sk-|gh[pousr]_)[0-9a-zA-Z_-]{20,}|github_pat_|codex-clipboard-|C:.Users.',b):raise ValueError(p)
        zip.writestr(name+'/'+p.as_posix(),b)
with tempfile.TemporaryDirectory(dir='cache') as tmp:
    with zipfile.ZipFile(target) as z:z.extractall(tmp)
    p=(Path(tmp)/name).resolve()
    check="""import app,korean
a=app.app()
w=app.Window(app.Library());w.show();a.processEvents()
assert a.applicationName()=='스토리닷' and w.windowTitle().startswith('스토리닷')
assert w.cloudBadge.isVisible() and not w.cloudNow.isVisible()
w.cloud.show();a.processEvents();assert w.cloud.image.pixmap().width()>150;w.cloud.dialog.reject()
assert w.isVisible() and w.ep['pos']==5
assert len(w.related())>=3
from pathlib import Path
assert Path('narrate.ps1').is_file() and Path('작가 도구 안내.txt').is_file()
assert len(w.toolboxGroups)==6
w.store.config(w.bid,'locked',True)
assert w.store.pref(w.bid,'locked')
def close_dialog():
    modal=a.activeModalWidget()
    if modal:modal.reject()
for fn in (w.toolbox,w.publication,w.calendarView):
    app.QTimer.singleShot(100,close_dialog)
    fn()
w.themeBtn.click();a.processEvents()
assert app.isDark() and w.store.option('dark')
w.themeBtn.click()
assert not app.isDark() and w.goalEdit.isVisible()
assert w.ideaToggle.isChecked() and w.ideaPanel.isVisible()
w.addEp();w.editor.insertPlainText('그는 고개를 아래로 숙였다.')
w.refreshIdea();w.ideaApply.click()
assert w.editor.toPlainText()=='그는 고개를 숙였다.'
w.editor.undo()
assert w.editor.toPlainText()=='그는 고개를 아래로 숙였다.'
w.addEp();w.editor.insertPlainText('웬일일까. 할수있다.')
w.refresh();w.applyHint(w.hints[0]);w.flush()
assert w.store.ep(w.eid)['body']=='웬일일까. 할 수 있다.'
assert korean.deep('왠일인지 모르겠다.',[],False)
print(app.VERSION,w.windowTitle(),'checked')
w.close()
"""
    subprocess.run([str(p/'runtime/python.exe'),'-B','-X','utf8','-c',check],cwd=p,env=dict(os.environ,MOONFOREST_HOME=str(p.parent/'testdata'),QT_QPA_PLATFORM='offscreen'),check=True,timeout=60)
print(target,target.stat().st_size,hashlib.sha256(target.read_bytes()).hexdigest())

