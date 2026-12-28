"""PC controller. Only plain snapshots leave the GUI thread."""
import time
from pathlib import Path
from ui import *
from phone_ui import qr
from drive_api import Account,authorize,client_settings,DESKTOP_ID
import public_login
from drive_presence import Presence
from drive_organize import Organization
from drive_folders import storage
from drive_sync import Shelf,exchange,catalogue,decode

SITE='https://storydot.web.app'

class DriveDesk(Organization,QObject):
    def __init__(self,w):
        super().__init__(w)
        self.w=w;self.s=Shelf(w.store);self.a=Account(w.store.home)
        # Old files are scoped to the original OAuth project. Never relabel or re-send them.
        known=w.store.option('driveProvider')
        if not known:
            client=self.a.cfg.get('client_id')
            legacy=client==DESKTOP_ID or (client!=public_login.CLIENT and bool(w.store.one('select 1 from sd_books limit 1')))
            known='legacy' if legacy else 'public'
            if legacy or client==public_login.CLIENT:w.store.put('driveProvider',known)
        self.legacy=known=='legacy'
        if self.a.cfg and self.a.cfg.get('client_id') not in (None,DESKTOP_ID if self.legacy else public_login.CLIENT):
            self.a.cfg={}
        self.s.legacy=self.legacy
        w.cloudAction.setText(('기존 외부 집필 (테스트 계정)' if self.legacy else 'Google Drive와 외부 집필')+'    Ctrl+Shift+Y')
        self.dialog=None;self.busy=False;self.pending=None;self.issues={}
        self.due={};self.status={};self.phase={};self.last_ok={};self.lastUrl=None
        self.peer=Presence(self)
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(1000)
        self.paint()
    def stop(self):
        self.timer.stop();self.a.cancel.set()
    def edited(self,typing=False):
        b=self.w.bid
        if typing:self.peer.change=(b,self.w.eid,int(time.time()))
        if self.a.cfg and self.s.info(b).get('active'):
            if self.phase.get(b) not in ('보류','로그인 확인','로그인 중'):
                self.phase[b]='전송 대기'
                self.status[b]='PC 편집 중 / Drive 전송 대기'
            self.due[b]=time.monotonic()+5
            self.paint()
    def paint(self):
        w=self.w;b=w.bid;c=self.a.cfg;info=self.s.info(b)
        active=bool(c and info.get('active') and c['owner']==info['owner'])
        conflict=active and bool(self.issues.get(b))
        state=self.status.get(b,'첫 동기화 대기' if active else '이 작품은 PC에만 저장합니다.')
        phase=self.phase.get(b,'대기' if active else '작품 미연결' if c else '로그인 필요')
        expired=c and c.get('expires_at',float('inf'))<=time.time()
        soon=bool(c and not expired and c.get('expires_at',float('inf'))-time.time()<=300)
        if expired and not self.busy:
            phase='로그인 확인'
            state='Google 로그인이 만료됐습니다. PC 원고는 보존됩니다. 다시 로그인해서 동기화하세요.'
        if not active and phase in ('확인','전송 대기','동기화 중'):
            phase='로그인 필요' if not c or info.get('active') else '작품 미연결'
            state='지금은 PC에만 저장합니다. 연결 상태를 확인하세요.'
        # This describes the current work's link, independently of the last transfer.
        mode=w.cloudMode
        mode.setVisible(bool(info.get('active')))
        if info.get('active'):
            if phase=='로그인 중':caption=phase
            elif not active or phase=='로그인 확인':caption='로그인 필요'
            elif conflict:caption='충돌'
            elif phase=='보류':caption='보류'
            elif not info.get('folder'):caption='연결 중'
            else:caption='켜짐'
            role='cloudOn' if caption=='켜짐' else 'cloudHold'
            if mode.objectName()!=role:
                mode.setObjectName(role)
                mode.style().unpolish(mode);mode.style().polish(mode)
            mode.setText('●  외부 집필 '+caption)
            mode.setToolTip('이 작품은 Google Drive를 통해 다른 기기와 동기화합니다.' if caption=='켜짐'
                            else 'Drive 상태를 눌러 계정과 동기화 상태를 확인하세요.')
        if conflict:
            phase=f'충돌 {len(self.issues[b])}건'+(' / '+phase if phase in ('보류','로그인 중','로그인 확인') else '')
            if '충돌' not in state:state=phase+' / '+state
        stamp=self.last_ok.get(b,'') if active else ''
        if soon:
            state='5분 안에 로그인이 만료됩니다. 다시 로그인하세요.\n'+state
            if not conflict and not self.busy and phase!='보류':phase='곧 만료';stamp=''
        w.cloudBadge.setText('Drive 연결' if not c and not info.get('active') and phase=='로그인 필요'
                             else 'Drive '+phase+(' '+stamp if stamp else ''))
        w.cloudBadge.setToolTip(state+('\n마지막 정상 동기화 '+stamp if stamp else '')+'\n클릭하면 외부 집필 설정을 엽니다.')
        w.cloudNow.setVisible(active)
        w.cloudNow.setEnabled(active and not self.busy and not expired)
        w.fitWritingHeader()
        if not self.dialog:return
        self.work.setText(w.book['title'][:60])
        self.state.setText(state)
        self.account.setText((c.get('email') or 'Google 연결됨') if c else
            '이전 연결 유지 중 / 등록된 테스트 계정용' if self.legacy else '휴대폰에서도 같은 Google 계정으로 로그인하세요.')
        self.direct.setVisible(not c)
        self.offline.setVisible(not c)
        self.login.setText('다시 로그인' if c else 'Google로 로그인')
        self.release.setVisible(bool(c))
        self.connectBtn.setVisible(bool(c))
        self.connectBtn.setText('PC 동기화 중지' if active else '이 작품 연결')
        self.now.setVisible(active);self.compare.setVisible(active and conflict)
        for button in self.actions:button.setEnabled(not self.busy)
        self.fetchBtn.setVisible(bool(c))
        self.recoverBtn.setVisible(bool(c))
        self.fetchBtn.setEnabled(bool(c and not expired and not self.busy))
        for button in (self.location,self.organizer):
            button.setVisible(bool(c));button.setEnabled(bool(c and not expired and not self.busy))
        if c:self.location.setText(self.storageCaption())
        ready=active and bool(info['folder'])
        if expired:
            self.now.setEnabled(False)
            if not active:self.connectBtn.setEnabled(False)
        site=SITE if self.legacy else public_login.SITE
        url=site+'/'
        if self.lastUrl!=url:
            self.lastUrl=url
            px=QPixmap();px.loadFromData(qr(url));self.image.setPixmap(px)
        self.tip.setText(('갤럭시 카메라로 스캔한 뒤 Chrome에서 열고 PC와 같은 Google 계정을 선택하세요.' if ready else
          'QR은 모바일 편집기를 엽니다. PC에서 로그인하고 ‘이 작품 연결’을 누르세요. 계정 권한이 만료되면 다시 로그인하세요.'))
        self.caption.setText('갤럭시에서 열기   /   '+site.removeprefix('https://'))
    def show(self):
        if self.dialog:
            self.dialog.raise_();self.dialog.activateWindow();return
        self.w.guide('drive')
        d,l=dialog(self.w,'Google Drive와 외부 집필',560)
        self.dialog=d;d.finished.connect(self.closed)
        self.image=label();self.image.setAlignment(Qt.AlignCenter)
        self.caption=label('','brand');self.caption.setAlignment(Qt.AlignCenter)
        self.tip=label('','muted',True)
        self.work=label('','brand',True);self.account=label('','muted',True);self.account.setMinimumWidth(170);self.state=label('','',True)
        self.login=btn('Google로 로그인',self.signIn,role='outline')
        self.release=btn('로그아웃',self.logout)
        self.connectBtn=btn('이 작품 연결',self.toggle,role='primary')
        self.now=btn('지금 동기화',self.syncNow,'sync',role='sync')
        self.compare=btn('충돌 비교',self.resolve,role='primary')
        self.fetchBtn=btn('Drive 작품 가져오기',self.fetchWork,role='outline')
        self.actions=[self.login,self.release,self.connectBtn,self.now,self.compare,self.fetchBtn]
        def direct():
            d.accept()
            QTimer.singleShot(0,self.w.phoneConnect)
        self.direct=btn('로그인 없이 같은 Wi-Fi로 휴대폰 연결',direct,role='outline')
        self.actions.append(self.direct)
        l.addWidget(self.direct)
        self.offline=label('밖에서는 아래 QR로 ‘이 기기 전용’을 열어 쓰고 TXT 보관을 누르세요. 파일을 PC로 옮긴 뒤 더보기 → 가져오기로 새 회차를 만들 수 있습니다. 자동 동기화는 되지 않습니다.','muted',True)
        l.addWidget(self.offline)
        l.addLayout(box(self.account,1,self.release,self.login))
        self.recoverBtn=btn('이동 전 사본 보기',self.recoverCopies,role='outline')
        l.addLayout(box((self.fetchBtn,1),self.recoverBtn))
        self.location=btn('새 작품 저장 위치',self.chooseLocation,role='outline')
        self.organizer=btn('기존 작품 정리',lambda:self.organize(True),role='outline')
        l.addLayout(box((self.location,1),self.organizer))
        self.folderHint=label('','muted',True);self.folderHint.hide();l.addWidget(self.folderHint)
        l.addWidget(sep());l.addLayout(box(self.work,1,self.connectBtn))
        l.addLayout(box((self.state,1),self.compare,self.now));l.addWidget(sep())
        l.addWidget(self.caption);l.addWidget(self.image);l.addWidget(self.tip)
        l.addLayout(box(btn('외부 집필 안내',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(__file__).with_name('외부 집필 안내.txt').resolve()))),role='link'),1,btn('닫기',d.accept,role='outline')))
        self.paint();d.show()
        if self.a.cfg:self.detectFolders()
    def closed(self,*args):
        self.dialog=None;self.lastUrl=None
    def fetchWork(self):
        if self.busy or not self.a.cfg or not self.w.flush():return
        owner=self.a.cfg['owner']
        self.busy=True;self.paint()
        def finish(reason=''):
            self.busy=False;self.paint()
            if reason:msg(self.dialog or self.w,reason)
        def listed(rows,error):
            if self.a.cancel.is_set():return
            if error:return finish(error)
            if not self.dialog or self.a.cfg.get('owner')!=owner:return finish()
            rows=[r for r in rows if not self.w.store.one('select 1 from sd_books where book=?',r[0])]
            if not rows:return finish('새로 가져올 비공유 작품이 없습니다. 계정과 폴더 공유 설정을 확인하세요.')
            labels=[f'{i+1}. {row[2][:70]}' for i,row in enumerate(rows)]
            pick,ok=QInputDialog.getItem(self.dialog,'Drive 작품 가져오기','가져올 폴더를 선택하세요. 다음 단계에서 작품 제목을 확인할 수 있습니다.',labels,0,False)
            if not ok:return finish()
            key,folder,_=rows[labels.index(pick)]
            task=dict(owner=owner,book=key,folder=folder,sent=set(),pending={})
            def loaded(result,error):
                if self.a.cancel.is_set():return
                if error:return finish(error)
                if not self.dialog or self.a.cfg.get('owner')!=owner:return finish()
                try:
                    fid,raws,_=result
                    if not raws or fid!=folder:raise ValueError('이 폴더에 읽을 수 있는 판본이 없습니다.')
                    meta=max((decode(raw,key) for raw in raws),key=lambda x:(x.get('workRevision',0),x['at']))
                    if not ask(self.dialog,'「'+meta['work'][:80]+'」을 새 작품으로 추가하고 동기화할까요?\nDrive에 저장된 회차와 판본을 가져옵니다. 다른 PC의 메모와 설정 자료는 포함되지 않습니다.'):return finish()
                    if not self.w.flush():return finish()
                    b,e,issues=self.s.import_remote(key,fid,owner,raws)
                    self.issues[b]=issues
                    self.w.loadSaved(e)
                except Exception as ex:return finish('가져오기 확인 필요\n'+str(ex))
                finish('작품을 가져왔습니다.'+(' 여러 판본이 남아 있습니다. 충돌 비교에서 확인하세요.' if issues else ''))
            self.w.worker(lambda:exchange(self.a,task),loaded)
        self.w.worker(lambda:catalogue(self.a,owner),listed)
    def signIn(self):
        if self.busy:return
        b=self.w.bid;c=self.a.cfg
        try:settings=client_settings() if self.legacy else None
        except ValueError as e:return msg(self.dialog,str(e))
        self.busy=True;self.phase[b]='로그인 중';self.status[b]='브라우저에서 로그인을 마쳐 주세요.';self.paint()
        def done(result,error):
            if self.a.cancel.is_set():return
            self.busy=False
            if not error:
                try:
                    if c and c['owner']!=result['owner']:error='다른 계정은 먼저 로그아웃해 주세요.'
                    else:
                        self.w.store.put('driveProvider','legacy' if self.legacy else 'public')
                        self.a.store(result);self.due.clear()
                        for key in list(self.phase):
                            if self.phase[key]=='로그인 확인':
                                self.phase.pop(key,None);self.status.pop(key,None)
                except Exception:error='Windows 계정에 로그인 정보를 저장할 수 없습니다.'
            self.phase.pop(b,None)
            if error:self.phase[b]='로그인 확인'
            self.status[b]=error or ('Drive 동기화 대기' if self.s.info(b).get('active') else '로그인했습니다. 휴대폰에서 쓸 작품만 연결하세요.')
            self.paint()
            if not error:self.detectFolders()
        self.w.worker(lambda:authorize(settings,self.a.cancel) if self.legacy else public_login.authorize(self.a.cancel),done)
    def logout(self):
        if self.busy or not ask(self.dialog,'이 PC의 모든 작품 동기화를 중지하고 저장한 로그인 정보를 지울까요? Drive와 휴대폰의 사본은 유지됩니다.'):return
        with self.w.store.db:self.w.store.db.execute('update sd_books set active=0')
        self.a.store({});self.status.clear();self.phase.clear();self.last_ok.clear();self.issues.clear();self.due.clear();self.folderHint.hide();self.paint()
    def toggle(self):
        if self.busy:return
        b=self.w.bid
        if self.s.info(b).get('active'):
            if not ask(self.dialog,'이 PC의 동기화를 멈출까요? 아직 보내지 않은 수정은 이 PC에만 남습니다.'):return
            with self.w.store.db:self.w.store.db.execute('update sd_books set active=0 where b=?',(b,))
            self.status.pop(b,None);self.phase.pop(b,None);self.last_ok.pop(b,None);self.issues.pop(b,None);self.due.pop(b,None);self.paint();return
        if not self.s.info(b):return self.chooseLocation(b)
        if not ask(self.dialog,'이전에 연결한 작품 폴더를 그대로 사용해 다시 동기화할까요?\n판본은 읽을 수 있는 파일입니다. 폴더를 공유하지 마세요.'):return
        if not self.w.flush():return
        try:self.s.link(b,self.a.cfg['owner'])
        except ValueError as e:return msg(self.dialog,str(e))
        self.syncNow()
    def syncNow(self):
        if self.busy or self.w.editor.composing or not self.w.flush():return
        b=self.w.bid
        self.phase[b]='대기';self.status[b]='Drive 동기화 대기'
        self.due[b]=-1;self.paint();self.tick()
    def tick(self):
        w=self.w
        if not w.loading:self.peer.tick()
        warn=self.a.cfg.get('expires_at',float('inf'))-time.time()<=300
        if getattr(self,'warning',False)!=warn:self.warning=warn;self.paint()
        if not self.busy and self.a.cfg.get('expires_at',float('inf'))<=time.time():
            if self.phase.get(w.bid)!='로그인 확인':
                self.phase[w.bid]='로그인 확인';self.paint()
            return
        if not self.a.cfg or self.a.cancel.is_set() or w.loading or w.editor.composing or w.auto.isActive() or QApplication.activeModalWidget():return
        if self.pending:
            b,result=self.pending
            if not w.flush():return
            self.pending=None;self.busy=False
            try:
                changed,issues=self.s.finish(b,result);self.issues[b]=issues
                if changed and w.bid==b:
                    current=w.store.ep(w.eid)
                    if w.eid in changed and any(current[k]!=w.ep[k] for k in ('title','body','state')):w.loadSaved(w.eid)
                    else:
                        w.ep=current
                        w.eps=w.store.episodes(b)
                        with QSignalBlocker(w.chapters):
                            w.chapters.clear()
                            for row in w.eps:
                                w.updateItem(item(w.chapters,'',row['id']),row)
                                if row['id']==w.eid:w.chapters.setCurrentRow(w.chapters.count()-1)
                        w.stats();w.reindex()
                unsent=w.store.one('select 1 from sd_nodes where b=? and sent=0 limit 1',b)
                self.due[b]=time.monotonic()+(3 if unsent else 20)
                self.phase[b]='충돌' if issues else '전송 대기' if unsent else '확인'
                if not issues and not unsent:self.last_ok[b]=time.strftime('%H:%M:%S')
                self.status[b]=(f'충돌 {len(issues)}건 / 두 판본 보관 중' if issues else 'PC 저장 / Drive 전송 대기' if unsent else '확인 완료  '+self.last_ok[b])
            except Exception as e:self.failed(b,e)
            self.paint();return
        if self.busy:return
        books=[v['b'] for v in w.store.all('select b from sd_books where owner=? and active=1',self.a.cfg['owner'])]
        if not books:return
        b=min(books,key=lambda k:self.due.get(k,0))
        if self.due.get(b,0)>time.monotonic() or not w.flush():return
        try:
            task=self.s.prepare(b)
            task['storage']=storage(self.a)
        except Exception as e:self.failed(b,e);return
        self.busy=True;self.phase[b]='동기화 중';self.status[b]='Drive와 동기화 중';self.paint()
        def done(result,error):
            if self.a.cancel.is_set():return
            if error:self.busy=False;self.failed(b,ValueError(error))
            else:self.pending=(b,result)
        self.w.worker(lambda:exchange(self.a,task),done)
    def failed(self,b,e):
        if not self.legacy and '로그인' in str(e) and 'expires_at' in self.a.cfg:
            self.a.cfg['expires_at']=0
        self.due[b]=time.monotonic()+60
        self.phase[b]='보류'
        self.status[b]='동기화 보류 / '+(str(e) if type(e)==ValueError and str(e) else 'PC 원고와 Drive 판본을 확인하세요.')
        self.paint()
    def resolve(self):
        w=self.w;b=w.bid
        if self.busy or not self.issues.get(b) or not w.flush():return
        ep,tips=self.issues[b][0];g=self.s.graph(b,ep)
        r=w.store.ep(w.store.one('select e from sd_map where ep=?',ep)['e'])
        d,l=dialog(self.dialog,'두 판본 비교  /  '+str(r['pos'])+'화',740)
        opts=combo(['판본 '+str(i+1)+(' / 발행 잠금' if g[k]['locked'] else '')+'   '+g[k]['title'][:30] for i,k in enumerate(tips)])
        a=area(r['title']+'\n\n'+r['body'],height=300);a.setReadOnly(True)
        other=area();other.setReadOnly(True)
        def display(i):
            v=g[tips[i]];other.setPlainText(v['title']+'\n\n'+v['body'])
        opts.currentIndexChanged.connect(display);display(0)
        l.addLayout(box(panel(col(label('현재 PC 원고'),a)),panel(col(opts,other))))
        l.addWidget(label('선택한 내용을 새 판본으로 저장하며 이전 원고는 기록에 남습니다.','muted'))
        use=btn('오른쪽 판본 채택',lambda:d.done(2),role='primary');use.setEnabled(r['state']!='발행')
        l.addLayout(box(btn('나중에',d.reject),1,btn('현재 PC 원고 유지',d.accept,role='outline'),use))
        answer=d.exec()
        if not answer:return
        try:
            self.s.resolve(b,ep,tips,tips[opts.currentIndex()] if answer==2 else None)
            self.issues[b].pop(0);w.loadSaved(w.eid);self.syncNow()
        except ValueError as e:msg(self.dialog,str(e));self.syncNow()

