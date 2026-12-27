"""Recovery checkpoints and backup inspection. No network access."""
import datetime, shutil, sqlite3, tempfile, uuid
from contextlib import closing
from pathlib import Path
from ui import *
from forest import Library, now
import archives

def file_size(n):
    return f'{n:,} B' if n<1024 else f'{n/1024:.1f} KB' if n<1048576 else f'{n/1048576:.2f} MB'

def recovery_copy(store,record):
    # A copy has no Drive mapping. Do not touch the live episode or publish lock.
    with store.db:
        b=store.db.execute('insert into books(title) values(?)',(record['work']+' (긴급 복구)',)).lastrowid
        eid=store.db.execute('insert into episodes(book,pos,title,body,memo,updated) values(?,1,?,?,?,?)',
            (b,record['title'],record['body'],record['memo'],now())).lastrowid
        if store.ep(eid)['body']!=record['body']:raise ValueError('사본을 확인하지 못했습니다.')
        store.db.execute('delete from rescue where id=?',(record['id'],))
        return eid

class Safety:
    def initSafety(self):
        self.runID=uuid.uuid4().hex
        self.store.db.execute('''create table if not exists rescue(
            id text primary key, ep integer, work text, title text, body text, memo text, stamp text)''')
        self.guardTimer=QTimer(self)
        self.guardTimer.setSingleShot(True)
        self.guardTimer.setInterval(85)
        self.guardTimer.timeout.connect(self.checkpoint)
        self.saveDeadline=QTimer(self)
        self.saveDeadline.setSingleShot(True)
        self.saveDeadline.setInterval(1200)
        self.saveDeadline.timeout.connect(self.timedSave)
        self.recoveryBar=panel(box(label('비정상 종료 전 임시 원고가 남아 있습니다.','accent'),1,
            btn('원고 비교 및 복구',self.recoveryDesk,role='primary'),pad=(14,3,14,3)),'top')
        self.refreshRescue()
    def refreshRescue(self):
        self.recoveryBar.setVisible(bool(self.store.one('select 1 from rescue where id<>? limit 1',self.runID)))
    def guardInput(self):
        if self.loading or self.readonly or not self.eid:return
        if self.editor.document().characterCount()<=32000:self.checkpoint()
        elif not self.guardTimer.isActive():self.guardTimer.start()
        if not self.saveDeadline.isActive():self.saveDeadline.start()
    def timedSave(self):
        if self.editor.composing:
            self.checkpoint()
            self.saveDeadline.start()
        else:self.flush()
    def checkpoint(self):
        if self.loading or not self.eid or self.readonly:return
        # Qt pre-edit text isn't part of the committed document.
        try:
            with self.store.db:
                self.store.db.execute('insert or replace into rescue values(?,?,?,?,?,?,?)',
                    (self.runID,self.eid,self.book['title'],self.title.text(),self.editor.toPlainText(),self.ep['memo'],now()))
        except (sqlite3.Error,OSError):
            self.note('임시 저장 실패 / 창을 닫지 마세요')
    def savedCleanup(self):
        self.saveDeadline.stop();self.guardTimer.stop()
        if self.store.one('select 1 from rescue where id=?',self.runID):
            with self.store.db:self.store.db.execute('delete from rescue where id=?',(self.runID,))
    def recoveryDesk(self):
        if not self.flush():return
        records=self.store.all('select * from rescue where id<>? order by stamp desc',self.runID)
        if not records:return msg(self,'복구 대기 중인 원고가 없습니다.')
        d,l=dialog(self,'비정상 종료 원고 복구',740,510)
        pick=combo([x['stamp']+'  /  '+x['work'][:36] for x in records])
        l.addWidget(pick)
        left,right=QPlainTextEdit(),QPlainTextEdit()
        for a in (left,right):a.setReadOnly(True)
        l.addLayout(box(label('현재 저장본','bold'),1,label('종료 전 임시 원고','accent'),1))
        l.addLayout(box((left,1),(right,1)),1)
        l.addWidget(label('복구하면 별도 작품을 만듭니다. 원본은 유지하며 새 사본은 Drive에 보내지 않습니다.','muted',True))
        def view(i):
            r=records[i];old=self.store.ep(r['ep'])
            for a,x in [(left,old),(right,r)]:
                a.setPlainText(x.get('title','')+'\n\n'+x.get('body','')+'\n\n메모\n'+x.get('memo',''))
        def apply():
            try:
                if not self.flush():return
                eid=recovery_copy(self.store,records[pick.currentIndex()])
                d.accept();self.refreshRescue();self.openEp(eid)
            except Exception as e:msg(d,'복구 기록을 유지합니다.\n'+str(e))
        pick.currentIndexChanged.connect(view);view(0)
        l.addLayout(box(btn('나중에',d.reject),1,btn('새 작품으로 복구',apply,role='primary')))
        d.exec()
    def backupDesk(self):
        if not self.flush():return
        d,l=dialog(self,'백업 관리',620,480)
        info=label('','',True);l.addWidget(info)
        files=QListWidget();l.addWidget(files)
        result=label('선택한 파일을 임시 서재에 복원해 본문과 이전 판본을 검사합니다.','muted',True)
        l.addWidget(result)
        def reloadFiles():
            files.clear()
            folder=self.store.home/'backups'
            try:
                paths=sorted([p for p in folder.glob('*') if p.is_file() and p.suffix.lower() in ('.sqlite3','.zip')],key=lambda p:p.stat().st_mtime,reverse=True)
                size=0
                for p in paths:
                    stat=p.stat();size+=stat.st_size
                    stamp=datetime.datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M')
                    item(files,f'{stamp}    {file_size(stat.st_size)}    {p.name}',str(p))
                free=shutil.disk_usage(self.store.home).free/1073741824
                info.setText(f'자동 백업 {len(paths)}개   /   {file_size(size)}   /   남은 공간 {free:.1f} GB\n'
                    +'최근 자동 백업 확인  '+self.store.option('dailyVerified','기록 없음')+'\n외부 백업  '+self.store.option('copyStatus','기록 없음'))
                if paths:files.setCurrentRow(0)
            except OSError:info.setText('백업 폴더를 확인하세요. 다른 위치에 먼저 사본을 저장하세요.')
        def test(path):
            if not path:return
            result.setText('별도 서재에서 복원 확인 중…');d.repaint()
            try:
                counts=trial_restore(path)
                result.setText('복원 확인 완료  /  작품 %d개, 회차 %d개, 이전 판본 %d개'%counts)
            except Exception as ex:result.setText('복원 확인 실패. 기존 파일은 그대로 두고 다른 백업을 확인하세요.\n'+str(ex)[:160])
        reloadFiles()
        l.addLayout(box(btn('선택한 백업 검사',lambda:test(data(files)),role='outline'),
            btn('다른 파일 검사',lambda:test(QFileDialog.getOpenFileName(d,'본인의 백업 선택','','백업 (*.zip *.sqlite3)')[0])),
            1,btn('닫기',d.reject)))
        l.addLayout(box(btn('지금 백업',lambda:(self.backup(),reloadFiles()),role='primary'),
            btn('외부 백업 설정',lambda:(self.archives(),reloadFiles())),1,btn('사본 복원',lambda:(d.accept(),self.restoreCopy()))))
        d.exec()

def trial_restore(path):
    with archives.database(path) as snap,tempfile.TemporaryDirectory() as home,closing(sqlite3.connect(Path(snap).resolve().as_uri()+'?mode=ro',uri=True)) as src:
        archives.validate(src)
        probe=Library(home)
        try:
            books=probe.import_book(snap)
            if not books:raise ValueError('빈 서재입니다.')
            total=history=0
            for b in books:
                eid=probe.import_book(snap,b)
                rows=probe.episodes(probe.ep(eid)['book'])
                orig=src.execute('select id,title,body,memo,state from episodes where book=? order by pos',(b,)).fetchall()
                if not orig or len(orig)!=len(rows):raise ValueError('회차 수 불일치')
                total+=len(rows)
                for (key,*before),r in zip(orig,rows):
                    if before!=[r[k] for k in ('title','body','memo','state')]:raise ValueError('회차 불일치')
                    sql='select stamp,label,title,body,memo from history where ep=? order by id'
                    h=src.execute(sql,(key,)).fetchall()
                    if h!=[tuple(v) for v in probe.db.execute(sql,(r['id'],))]:raise ValueError('판본 불일치')
                    history+=len(h)
            return len(books),total,history
        finally:probe.db.close()
