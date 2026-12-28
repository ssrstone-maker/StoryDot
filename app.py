"""스토리닷 / Korean serial fiction workspace."""
from ui import *
from library_ui import LibraryUI
from aid_ui import Assistance
from sentence_ui import SentenceBar
from forest import *
from studio import Studio
from guides import Guides
from safety import Safety
from writing_view import BookPaper,ViewOptions,SCALES
import korean as ko
from functools import partial

class Window(QMainWindow,LibraryUI,Assistance,SentenceBar,Studio,Guides,Safety,ViewOptions):
    def __init__(self,store):
        super().__init__()
        scale=store.option('uiPercent',100)
        apply_theme(store.option('dark',False),scale if scale in SCALES else 100)
        self.store=store;self.workers=set();self.loading=True;self.eid=None;self.readonly=False
        self.setWindowIcon(QIcon(ico('logo',40)));self.setWindowTitle('스토리닷  '+VERSION+'   /   웹소설 집필실')
        self.setMinimumSize(1030,670);self.resize(1420,900)
        self.auto=QTimer(self);self.auto.setSingleShot(True);self.auto.setInterval(450);self.auto.timeout.connect(self.timedSave)
        self.recheck=QTimer(self);self.recheck.setSingleShot(True);self.recheck.setInterval(200);self.recheck.timeout.connect(self.refresh)
        self.kiwiTimer=QTimer(self);self.kiwiTimer.setSingleShot(True);self.kiwiTimer.setInterval(1200);self.kiwiTimer.timeout.connect(self.deep)
        self.caret=QTimer(self);self.caret.setSingleShot(True);self.caret.setInterval(270);self.caret.timeout.connect(self.caretChanged)
        self.ver=0;self.runningProof=False;self.lastBlock=-1;self.proofError='';self.full=False
        self.left=self.leftBar();self.right=self.inspector();self.main=self.center()
        self.initStudio()
        self.phoneLink=None
        shortcut(self,'Ctrl+Shift+L',self.phoneConnect)
        self.themeBtn=btn('',self.switchTheme,'moon')
        self.themeIcon()
        shortcut(self,'Ctrl+Shift+D',self.switchTheme)
        shortcut(self,'Ctrl+G',self.bookSettings)
        self.focusBtn=btn('집중',self.focusMode,'focus',tip='집중 모드  F11')
        menu=btn('더보기',tip='작품, 연결, 백업 및 설정')
        m=QMenu(self);menu.setMenu(m)
        m.addAction('새 소설 쓰기    Ctrl+Shift+N',self.newBook)
        m.addAction('작품 정보',self.bookProfile)
        m.addAction('원고 가져오기',self.importText)
        m.addAction('게시 전 점검',lambda:self.launchTool(self.publication))
        m.addSeparator()
        self.cloudAction=m.addAction('Google Drive와 외부 집필    Ctrl+Shift+Y',lambda:self.cloud.show())
        shortcut(self,'Ctrl+Shift+Y',lambda:self.cloud.show())
        self.phoneAction=m.addAction('휴대폰 연결    Ctrl+Shift+L',self.phoneConnect)
        aiMenu=m.addMenu('AI 설정과 사용 기록')
        for t,cb in [('PC AI 간편 설치',self.setupLocal),('키와 추론 설정',self.settingsAI),('문장 추천 설정',self.ideaSettings),('작품별 전송 설정',self.privacy),('API 사용 기록',self.logAI)]:
            aiMenu.addAction(t,cb)
        m.addSeparator()
        m.addAction('모든 작품 백업',self.backup)
        restore=m.addMenu('백업 관리와 복구')
        restore.addAction('백업에서 사본 복원',self.restoreCopy)
        restore.addAction('백업 관리 및 복원 검사',self.backupDesk)
        restore.addAction('비정상 종료 원고 복구',self.recoveryDesk)
        m.addSeparator()
        m.addAction('튜토리얼 설정',self.tutorialSettings)
        m.addAction('사용 안내',self.help)
        m.addAction('스토리닷 정보',self.aboutStoryDot)
        self.leftSwitch=btn('',self.toggleLeft,'leftpanel',tip='회차 목록 열기 또는 접기  Ctrl+1')
        self.rightSwitch=btn('',self.toggleRight,'rightpanel',tip='오른쪽 노트 열기 또는 접기  Ctrl+2')
        self.leftOpen=store.option('leftOpen',True)
        self.rightOpen=store.option('rightOpen',True)
        brand=panel(box(iconlabel('logo',24),label('스토리닷','brand'),1,
                        btn('내 서재',self.booksMenu,'book',tip='작품 목록과 새 소설 쓰기'),self.leftSwitch,
                        pad=(15,0,8,0),gap=4))
        brand.setFixedWidth(self.left.width())
        actions=panel(box(self.themeBtn,self.focusBtn,
                      btn('내보내기',self.export,'export','primary'),menu,sep(True),self.rightSwitch,
                      pad=(5,0,6,0),gap=2))
        actions.setFixedWidth(self.right.width())
        top=panel(box(brand,sep(True),(self.tools,1),sep(True),actions,gap=0),'top')
        top.setFixedHeight(45)
        self.brandPane=brand;self.actionPane=actions;self.toolTop=top
        self.scaleControls()
        self.toolbar=panel(col(top,sep(),gap=0))
        self.backupWarning=panel(box(label('오늘 자동 백업 실패','accent'),label('저장 공간과 backups 폴더의 쓰기 권한을 확인하세요.'),1,
            btn('다른 위치에 백업',self.backup,role='outline'),btn('다시 시도',self.checkDailyBackup,role='primary'),pad=(14,3,14,3)),'top')
        self.backupWarning.setToolTip(str(store.home/'backups'))
        self.backupWarning.hide()
        self.initSafety()
        self.setCentralWidget(panel(col(self.toolbar,self.recoveryBar,self.backupWarning,box(self.left,(self.main,1),self.right,gap=0),gap=0),'main'))
        self.layoutPanes()
        shortcut(self,'Ctrl+1',self.toggleLeft);shortcut(self,'Ctrl+2',self.toggleRight)
        for keys,cb in [('Ctrl+S',self.manual),('Ctrl+F',self.searchWork),('Ctrl+N',self.addEp),('Ctrl+Shift+N',self.newBook),('Ctrl+E',self.export),('Ctrl+Shift+M',self.memoDialog),('F11',self.focusMode),('F7',lambda:self.showPanel(1)),('Ctrl+Shift+K',self.library)]:
            shortcut(self,keys,cb)
        last=store.option('last')
        self.openEp(last if last and store.ep(last) else store.one('select max(id) n from episodes')['n'])
        self.checkDailyBackup()
        self.archiveNow()
        from drive_ui import DriveDesk
        self.cloud=DriveDesk(self)
        self.calendar=QTimer(self)
        self.calendar.timeout.connect(self.checkDay);self.calendar.start(15000)
        self.editor.setFocus()
    def aboutStoryDot(self):
        d,l=dialog(self,'스토리닷 정보',388)
        l.addLayout(box(iconlabel('logo',32),label('스토리닷','brand'),1,label('버전 '+VERSION,'muted')))
        l.addWidget(label('작가를 위한 웹소설 집필실','',True))
        l.addWidget(sep())
        l.addLayout(box(label('제작','muted'),label(STUDIO,'brand'),1))
        l.addLayout(box(btn('사용 안내',lambda:(d.accept(),self.help()),role='link'),1,btn('닫기',d.accept,role='primary')))
        d.exec()
    def checkDailyBackup(self):
        if not self.backupWarning.isHidden() and not self.flush():return
        try:
            path=self.store.daily()
            self.store.put('dailyVerified',now()+' / '+path.name)
        except (OSError,sqlite3.Error,ValueError,RuntimeError):
            self.backupWarning.show()
            return
        if not self.backupWarning.isHidden():
            self.backupWarning.hide()
            self.note('오늘 자동 백업 확인 완료')
    def phoneConnect(self):
        self.guide('phoneConnect')
        from phone_ui import open_phone
        open_phone(self)
    def themeIcon(self):
        tip=('라이트 모드' if isDark() else '다크 모드')+'로 전환  Ctrl+Shift+D'
        self.themeBtn.setToolTip(tip);self.themeBtn.setAccessibleName(tip)
        self.themeBtn.iconSpec=('sun' if isDark() else 'moon',16,INK)
        self.themeBtn.setIcon(QIcon(ico(*self.themeBtn.iconSpec)))
    def switchTheme(self):
        self.guide('theme')
        dark=not isDark()
        self.store.put('dark',dark)
        apply_theme(dark);self.themeIcon()
        self.setWindowIcon(QIcon(ico('logo',40)))
        self.chapters.viewport().update()
        self.refreshIdea()
    def leftBar(self):
        self.bookBtn=btn('',self.booksMenu,role='book',tip='작품 변경 및 새 작품 만들기')
        self.bookBtn.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed);self.bookBtn.setFixedWidth(132)
        self.info=label('','muted')
        self.platform=label('','muted')
        self.platform.hide()
        self.coverBtn=btn('',self.bookProfile,tip='작품 정보 및 표지 변경')
        self.coverBtn.setFixedSize(38,50);self.coverBtn.setIconSize(QSize(38,50))
        self.coverBtn.setStyleSheet('padding:0;border:0;')
        self.chapters=QListWidget();self.chapters.setObjectName('chapters');self.chapters.setMouseTracking(True)
        self.chapters.setItemDelegate(ChapterPaint(self.chapters));self.chapters.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.chapters.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.chapters.currentItemChanged.connect(lambda it,*_:self.openEp(it.data(Qt.UserRole)) if it and not self.loading else None)
        self.chapters.setContextMenuPolicy(Qt.CustomContextMenu);self.chapters.customContextMenuRequested.connect(self.chapterMenu)
        self.day=label('','muted',True)
        self.metrics={}
        goals=col(pad=(6,2,6,0),gap=6)
        self.goalEdit=btn('목표 설정',self.bookSettings,'target','goalEdit','작품별 집필 목표  Ctrl+G')
        goals.addLayout(box(self.goalEdit,1,btn('원고 기록',self.history,'clock',tip='이전 원고와 복원')))
        for key,name in [('daily','오늘'),('weekly','이번 주'),('manuscript','전체')]:
            number=label('','stat');bar=QProgressBar();bar.setTextVisible(False)
            bar.setAccessibleName(name+' 목표 진행률')
            row=panel(col(box(label(name,'section'),1,number,gap=2),bar,gap=4))
            goals.addWidget(row)
            self.metrics[key]=(row,number,bar)
        details=btn('작품 정보',self.bookProfile,role='link')
        book=box(self.coverBtn,col(self.bookBtn,self.platform,box(self.info,1,details),gap=1),1,pad=(6,10,2,9),gap=10)
        head=box(label('회차','section'),1,btn('가져오기',self.importText,role='link',tip='파일마다 새 회차로 가져오기'),btn('새 회차',self.addEp,'plus','outline','새 회차  Ctrl+N'),pad=(6,5,0,0),gap=5)
        foot=col(box(btn('설정과 사전',self.library,'book',tip='작품 설정과 사전  Ctrl+Shift+K'),1,btn('작가 도구',self.toolbox,role='link',tip='작가 도구  Ctrl+J'),gap=0),
                 sep(),goals,box(self.day,1,pad=(6,3,0,4)),gap=6)
        self.newNovel=btn('＋  새 소설 쓰기',self.newBook,role='create',tip='새 소설 쓰기  Ctrl+Shift+N')
        self.newNovel.setAccessibleName('새 소설 쓰기')
        f=panel(col(self.newNovel,book,sep(),head,(self.chapters,1),foot,pad=(10,12,10,10),gap=5),'left')
        f.setFixedWidth(212)
        return f
    def chapterMenu(self,pos):
        it=self.chapters.itemAt(pos)
        if not it:return
        eid=it.data(Qt.UserRole)
        def move(delta):
            self.chapters.setCurrentItem(it)
            if self.eid==eid:self.moveEp(delta)
        m=QMenu(self);m.addAction('오른쪽에 원고 열기',lambda:self.preview(eid))
        m.addAction('위로 이동',lambda:move(-1));m.addAction('아래로 이동',lambda:move(1))
        m.exec(self.chapters.mapToGlobal(pos))
    def inspector(self):
        self.tabs=QStackedWidget();self.tabBtns=[]
        self.cardView,self.cardList=scroll()
        self.allToggle=btn('전체',self.library,role='link')
        self.addMemoBtn=btn('메모 추가',lambda:self.cardEdit(kind='메모'),'plus','outline')
        self.organizeBtn=btn('메모 자동 정리',self.organizeMemos,role='outline')
        self.cardPane=panel(col(box(label('관련 설정','section'),1,self.allToggle,btn('',self.cardEdit,'plus','flat','새 설정 추가'),pad=(16,8,12,0)),
                                box((self.addMemoBtn,1),(self.organizeBtn,1),pad=(14,7,14,6)),self.cardView,gap=0),'side')
        self.tabs.addWidget(self.cardPane)
        self.proofView,self.proofList=scroll();self.proofStatus=label('','proofSummary',True)
        self.proofList.setContentsMargins(14,0,14,8)
        self.dictionaryBtn=btn('교정 사전',lambda:self.library('사전'),role='outline',tip='이 작품의 사전 등록과 제안 제외 관리')
        self.batchProofBtn=btn('일괄 검토',self.allHints,'check','primary')
        self.dictionaryNote=label('','muted',True)
        self.dictionaryNote.setContentsMargins(14,6,14,0)
        self.dictionaryTimer=QTimer(self);self.dictionaryTimer.setSingleShot(True)
        self.dictionaryTimer.timeout.connect(self.dictionaryHelp)
        self.dictionaryHelp()
        self.tabs.addWidget(panel(col(
            box(self.proofStatus,1,btn('',self.proofOptions,'settings',tip='교정 옵션'),pad=(16,6,12,6)),sep(),
            self.proofView,sep(),self.dictionaryNote,
            box(self.dictionaryBtn,self.batchProofBtn,pad=(12,8,12,12)),gap=0),'side'))
        self.tabs.addWidget(self.initAI())
        self.refStack=[];self.refId=None;self.refVersion=None
        self.pinPreview=QCheckBox('고정')
        self.previewTitle=label('','bold',True)
        self.pv=QTextEdit();self.pv.setReadOnly(True);self.pv.setObjectName('preview')
        self.tabs.addWidget(panel(col(box(btn('',lambda:self.tabs.setCurrentIndex(0),'back',tip='돌아가기'),self.previewTitle,1),box(btn('참조 변경',self.lookup),btn('뒤로',self.refBack),1,self.pinPreview),self.pv,pad=10),'side'))
        for i,s in enumerate(['작품 설정','교정','AI 보조']):
            b=btn(s,partial(self.showPanel,i),role='tab')
            b.setCheckable(True);b.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed);self.tabBtns.append(b)
        self.tabBtns[0].setChecked(True);self.tabs.currentChanged.connect(self.setTab)
        f=panel(col(box(*self.tabBtns,gap=0,pad=(10,0,10,0)),sep(),self.tabs,gap=0),'right');f.setFixedWidth(282);return f
    def setTab(self,i):
        for j,b in enumerate(self.tabBtns):b.setChecked(j==i)
        if i==0:self.drawCards()
        if i==1:self.drawProof()
    def center(self):
        self.title=field('','회차 제목');self.title.setObjectName('title');self.title.setClearButtonEnabled(False)
        self.title.setFixedHeight(41);self.title.returnPressed.connect(lambda:self.editor.setFocus())
        self.title.textChanged.connect(self.dirty)
        self.editor=BookPaper();self.editor.setPlaceholderText('첫 문장을 적어 보세요.')
        self.initView()
        self.editor.textChanged.connect(self.dirty);self.editor.changed.connect(self.dirty)
        self.editor.cursorPositionChanged.connect(self.caret.start)
        self.editor.selectionChanged.connect(self.caret.start)
        self.editor.replaceRule=lambda t:ko.expand(t,self.usable,self.skipdialog)
        self.editor.setContextMenuPolicy(Qt.CustomContextMenu);self.editor.customContextMenuRequested.connect(self.editMenu)
        self.episode=label('','accent');self.stage=combo(STATES);self.stage.setObjectName('stage');self.stage.setFixedWidth(62);self.stage.currentIndexChanged.connect(self.changeState)
        self.faceMap={'맑은 고딕':'Malgun Gothic','바탕':'Batang','굴림':'Gulim','돋움':'Dotum'}
        available=QFontDatabase.families()
        for name in ('Noto Sans KR','Noto Serif KR'):
            if name in available:self.faceMap[name]=name
        self.faces=combo(list(self.faceMap));self.faces.setFixedWidth(117)
        choose(self.faces,self.store.option('face','Noto Sans KR'))
        self.textSize=QSpinBox();self.textSize.setRange(14,36);self.textSize.setSuffix(' px')
        self.textSize.setValue(self.store.option('px',17));self.textSize.setFixedWidth(53)
        self.faces.setToolTip('본문 글꼴');self.textSize.setToolTip('본문 글자 크기')
        self.setFontStyle()
        self.textSize.valueChanged.connect(self.setFontStyle);self.faces.currentIndexChanged.connect(self.setFontStyle)
        self.buildSentence()
        self.previousBtn=btn('이전 화',self.previous,'split',tip='이전 회차와 나란히 보기')
        self.memoBtn=btn('메모',self.memoDialog,'memo',tip='이번 화 메모  Ctrl+Shift+M')
        self.findBtn=btn('찾기',self.searchWork,'search',tip='작품 전체 찾기  Ctrl+F')
        self.tools=panel(box(btn('',self.editor.undo,'undo',tip='되돌리기  Ctrl+Z'),
                          btn('',self.editor.redo,'redo',tip='다시 실행  Ctrl+Y'),sep(True),
                          self.faces,self.textSize,1,self.findBtn,self.previousBtn,self.memoBtn,sep(True),self.ideaToggle,
                          pad=(12,0,12,0),gap=5),'tool')
        self.count=label('','bold');self.excl=label('','muted');self.goal=btn('회차 목표',self.bookSettings,role='goal',tip='회차 목표 변경  Ctrl+G');self.bar=QProgressBar();self.bar.setTextVisible(False);self.bar.setFixedWidth(78)
        self.selection=label('','muted')
        self.cloudBadge=btn('Drive',lambda:self.cloud.show(),role='link')
        self.cloudMode=label('','cloudOn')
        self.cloudMode.setAlignment(Qt.AlignCenter)
        self.cloudMode.setFixedHeight(25)
        self.cloudMode.setMinimumWidth(108)
        self.cloudMode.hide()
        self.cloudNow=btn('지금 동기화',lambda:self.cloud.syncNow(),'sync',role='sync',tip='지금 동기화 / 현재 작품의 수정 내용을 보내고 Google Drive에서 변경 사항 가져오기')
        self.phoneBadge=btn('휴대폰 연결됨',self.phoneConnect,role='link')
        self.phoneBadge.hide()
        self.saved=label('저장됨','muted')
        self.saveIcon=iconlabel('check',14,'#89847b')
        self.saved.setToolTip('입력을 멈추면 자동 저장합니다. 판본 저장은 Ctrl+S')
        self.exitFocus=btn('집중 해제',self.focusMode,'focus',tip='집중 모드 나가기  F11')
        footer=panel(col(sep(),box(self.exitFocus,self.saveIcon,self.saved,sep(True),self.count,self.excl,self.selection,1,self.phoneBadge,
                                 self.bar,self.goal,pad=(16,8,16,9),gap=8),gap=0),'foot')
        self.episodeBar=box(self.episode,sep(True),self.stage,self.viewBtn,1,gap=9)
        self.driveBar=box(1,self.cloudBadge,self.cloudNow,gap=9)
        self.writingHeader=box(self.episodeBar,self.driveBar,gap=9)
        self.peerText=label('','brand',True)
        self.peerHide=btn('오늘 안 보기',role='link')
        self.peerBar=panel(box((self.peerText,1),self.peerHide,gap=6))
        self.peerBar.hide()
        self.article=col(self.writingHeader,
                         box((self.title,1),self.cloudMode,gap=9),self.peerBar,sep(),
                         (self.editor,1),self.pageBar,self.ideaPanel,gap=8,pad=(40,24,40,12))
        return panel(col(self.article,footer,gap=0),'main')
    def setFontStyle(self,*args):
        face=self.faceMap[self.faces.currentText()]
        px=round(self.textSize.value()*self.uiPercent/100)
        self.editor.setStyleSheet(f"QTextEdit#paper {{font-family:'{face}'; font-size:{px}px;}}")
        self.editor.reflow()
        if not self.loading:self.store.put('face',self.faces.currentText());self.store.put('px',self.textSize.value())
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if hasattr(self,'tools') and hasattr(self,'leftOpen'):self.layoutPanes()
    def layoutPanes(self):
        self.viewLayout()
        if self.full!=getattr(self,'_focusLayout',False):
            self._focusLayout=self.full
            self.ideaToggle.setChecked(self.store.option('sentenceBarFocus' if self.full else 'sentenceBar',not self.full))
    def toggleLeft(self):
        self.recentPane='left';self.leftOpen=self.left.isHidden() or self.full
        self.full=False;self.store.put('leftOpen',self.leftOpen);self.layoutPanes()
    def toggleRight(self):
        self.recentPane='right';self.rightOpen=self.right.isHidden() or self.full
        self.full=False;self.store.put('rightOpen',self.rightOpen);self.layoutPanes()
    def showPanel(self,i):
        if i in (0,1,2):self.guide(('memory','proof','assist')[i])
        if self.full or self.right.isHidden():self.toggleRight()
        if i==self.tabs.currentIndex():self.setTab(i)
        else:self.tabs.setCurrentIndex(i)
    def focusMode(self):
        self.guide('focusMode')
        self.full=not self.full
        self.layoutPanes();self.editor.setFocus()
    def openEp(self,e):
        if self.eid and not self.flush():
            with QSignalBlocker(self.chapters):self.chapters.setCurrentRow(self.ep['pos']-1)
            return
        self.loadSaved(e)
    def loadSaved(self,e):
        """Refresh from committed state. Never flush the outgoing editor here."""
        self.loading=True;self.ver+=1
        oldbook=getattr(self,'bid',None)
        self.paidTimer.stop();self.paidEdit=None
        self.ep=self.store.ep(e);self.eid=e;self.bid=self.ep['book'];self.book=self.store.book(self.bid)
        self.refSelections=[]
        if oldbook!=self.bid:
            self.endPaidIdeas()
            if oldbook is not None:self.finishSession()
            self.query.clear();self.aiView.clear();self.jumpProof.hide();self.applyBtn.setEnabled(False);self.keepBtn.setEnabled(False)
        self.modelChanged()
        self.eps=self.store.episodes(self.bid);self.chapters.clear()
        for r in self.eps:
            it=item(self.chapters,'',r['id']);self.updateItem(it,r)
        self.chapters.setCurrentRow(self.ep['pos']-1)
        self.loadGoals()
        self.refreshProfile(oldbook!=self.bid)
        self.title.setText(self.ep['title']);self.editor.setBody(self.ep['body'],self.ep['cursor'])
        choose(self.stage,self.ep['state']);self.lock()
        self.skipdialog=self.store.option('dialog',False);self.style=self.store.option('style',True);self.useKiwi=self.store.option('kiwi',True)
        if hasattr(self,'cloud'):self.cloud.paint()
        self.loading=False;self.store.put('last',e);self.store.put('resume'+str(self.bid),e)
        self.showAIResult()
        self.slow=[];self.ignored=set();self.note('저장됨');self.stats();self.reindex()
        if self.refId and self.store.ep(self.refId).get('book')!=self.bid:
            self.refStack.clear();self.refId=None;self.refVersion=None;self.pv.clear();self.previewTitle.clear();self.pinPreview.setChecked(False)
        elif self.refId:self.syncReference(self.store.ep(self.refId))
        if self.tabs.currentIndex()==3 and not self.pinPreview.isChecked():self.tabs.setCurrentIndex(0)
    def updateItem(self,it,r):
        size=count(r['body'],self.book['include'],self.book['nl'])
        it.setData(Qt.UserRole+1,(r['pos'],r['title'],r['state'],size))
        description=f"{r['pos']}화   {r['title'] or '제목 없음'}\n{r['state']}    /    {size:,}자"
        it.setToolTip(description)
        it.setData(Qt.AccessibleTextRole,description)
    def lock(self):
        self.readonly=self.stage.currentText()=='발행';self.title.setReadOnly(self.readonly);self.editor.setReadOnly(self.readonly)
        if self.readonly:self.endPaidIdeas()
        self.episode.setText(f"제{self.ep['pos']}화"+('    /    발행본 잠금' if self.readonly else ''))
        self.fitWritingHeader()
        self.batchProofBtn.setEnabled(not self.readonly)
        for row in getattr(self,'proofRows',{}).values():
            row.apply.setEnabled(row.hint.actionable and not self.readonly)
    def changeState(self,*a):
        if self.loading:return
        state=self.stage.currentText()
        # Keep showing committed state during a failed flush or cancelled unlock.
        with QSignalBlocker(self.stage):choose(self.stage,self.ep['state'])
        if state==self.ep['state'] or not self.flush():return
        if self.readonly and not ask(self,'발행 당시 원고를 보관하고 잠금을 풀까요?'):return
        was_locked=self.readonly
        try:self.store.state(self.eid,state)
        except (OSError,sqlite3.Error,ValueError) as e:
            self.note('상태 저장 실패')
            return msg(self,'상태를 변경하지 못했습니다. 기존 상태를 유지합니다.\n'+str(e))
        self.ep=self.store.ep(self.eid);self.eps[self.ep['pos']-1]=self.ep
        with QSignalBlocker(self.stage):choose(self.stage,self.ep['state'])
        self.lock();self.stats();self.refreshIdea()
        if was_locked!=self.readonly:
            self.cloud.edited()
            if self.readonly:self.guide('lock')
        self.aiActions()
        self.updateItem(self.chapters.currentItem(),self.ep)
    def loadGoals(self):
        self.bookBtn.setText(QFontMetrics(self.bookBtn.font()).elidedText(self.book['title'],Qt.ElideRight,129).replace('&','&&'))
        self.bookBtn.setToolTip(self.book['title']+'  /  작품 목록')
        self.targets=self.store.targets(self.bid)
        self.otherChars=sum(count(r['body'],self.book['include'],self.book['nl']) for r in self.eps
                            if r['id']!=self.eid) if self.targets['manuscript'] else 0
    def checkDay(self):
        if self.paceDate!=dt.date.today() and not self.loading:
            self.stats();self.counts()
    def updateGoals(self,current,net):
        for key,(row,number,bar) in self.metrics.items():
            target=self.targets[key]
            row.setVisible(bool(target) or key=='daily')
            bar.setVisible(bool(target))
            value=self.otherChars+current if key=='manuscript' else self.pace[key]+net
            if not target:
                if key!='daily':continue
                number.setText(f'{value:+,}자');row.setToolTip('오늘 본문 순증가량');continue
            bar.setRange(0,target);bar.setValue(min(target,max(0,value)))
            remaining=target-value
            pct=max(0,value)*100//target
            text=f'{value:,} / {target:,}자'
            if number.fontMetrics().horizontalAdvance(text)>130:text=f'{value:,}자  /  {pct}%'
            number.setText(text if remaining>0 else f'{value:,}자   달성')
            row.setToolTip(f'{value:,} / {target:,}자   '+(f'{remaining:,}자 남음' if remaining>0 else '목표 달성'))
    def stats(self):
        self.paceDate=dt.date.today()
        self.pace=self.store.pace(self.bid,self.paceDate)
        self.savedChars=count(self.ep['body'])
        self.updateGoals(count(self.ep['body'],self.book['include'],self.book['nl']),0)
        stock=sum(x['state']=='비축' for x in self.eps)
        import studio_data as sd
        plan=self.store.pref(self.bid,'schedule',{})
        ready=0
        for ep in self.eps:
            if ep['state']=='발행':continue
            if ep['state']!='비축':break
            ready+=1
        risk=next((d for d,_,names in sd.schedule(self.eps,self.book['days'],plan.get('days',{}),dt.date.today(),366) if any('확인' in a for a in names)),None)
        self.day.setText(f'비축 {ready}/{stock}화'+(f'  /  {risk.month}월 {risk.day}일 부족' if risk else ''))
        self.day.setToolTip('연속 비축 / 전체 비축. 오늘부터 1년간 첫 부족일을 계산합니다.')
    def dirty(self,*args):
        if hasattr(self,'guardTimer'):self.guardInput()
        if self.loading or self.readonly or self.editor.composing:return
        if self.aiResult:self.aiActions()
        self.ver+=1;self.slow=[];self.hints=[]
        if hasattr(self,'cloud'):self.cloud.edited(typing=True)
        self.note('저장 중');self.auto.start();self.recheck.start();self.counts()
    def note(self,s):
        self.saved.setText(s)
        self.saveIcon.setVisible(s in ('저장됨','판본 저장됨'))
    def flush(self):
        if self.loading or not self.eid:return True
        if self.editor.composing:
            QApplication.inputMethod().commit()
            if self.editor.composing:return False
        self.auto.stop()
        try:
            self.store.save(self.eid,self.title.text(),self.editor.toPlainText(),self.ep['memo'],self.editor.textCursor().position())
            self.savedCleanup()
            self.ep=self.store.ep(self.eid);self.eps[self.ep['pos']-1]=self.ep
            self.updateItem(self.chapters.item(self.ep['pos']-1),self.ep)
            if self.refId==self.eid:self.syncReference(self.ep)
            self.stats();self.note('저장됨');return True
        except Exception as e:
            self.saveDeadline.stop();self.guardTimer.stop();self.checkpoint()
            self.note('저장 실패');msg(self,'원고를 저장할 수 없습니다. 현재 창을 유지하세요.\n'+str(e));return False
    def manual(self):
        self.guide('manual')
        if self.flush():self.store.snap(self.eid,'직접 저장');self.note('판본 저장됨')
    def counts(self):
        s=self.editor.toPlainText();a=count(s,True,self.book['nl']);b=count(s,False,self.book['nl']);v=a if self.book['include'] else b
        self.count.setText(f'{a:,}자');self.count.setToolTip('공백 포함')
        self.excl.setText(f'공백 제외 {b:,}자')
        goal=self.book['goal'];self.bar.setRange(0,goal);self.bar.setValue(min(v,goal))
        self.goal.setText(f'{v*100//goal}%   '+(f'{goal-v:,}자 남음' if goal>v else '목표 달성'))
        self.goal.setToolTip(f'이번 화 목표 {goal:,}자   /   목표 설정  Ctrl+G')
        self.updateGoals(v,(count(s) if self.book['nl'] else a)-self.savedChars)
    def select(self,i,j):
        self.editor.setTextCursor(cursor(self.editor,i,j));self.editor.ensureCursorVisible();self.editor.setFocus()
    def caretChanged(self):
        if self.loading or self.editor.composing:return
        c=self.editor.textCursor();self.selection.setText(f'선택 {count(c.selectedText(),self.book['include'],self.book['nl'])}자' if c.hasSelection() else '')
        self.excl.setVisible(self.main.width()>=575 or not c.hasSelection())
        if self.lastBlock!=c.blockNumber() and not self.recheck.isActive():
            self.lastBlock=c.blockNumber()
            if self.tabs.currentIndex()==0:self.drawCards()
    def reindex(self):
        self.dictionaryHelp()
        self.cards=self.store.cards(self.bid);self.usable=ko.active(self.cards,self.ep['pos'])
        self.names=ko.Names(self.usable);self.before={}
        for r in self.eps[:self.ep['pos']-1]:
            for k,ls in self.names.find(r['body']).items():self.before[k]=(r['id'],r['pos'],ls[-1])
        self.ver+=1;self.slow=[];self.refresh();self.refreshIdea()
    def refresh(self):
        if self.loading or self.editor.composing:return
        s=self.editor.toPlainText();self.counts()
        self.hits=self.names.find(s)
        self.fast=ko.hints(s,self.usable,self.skipdialog,self.style)
        self.paintHints()
        if self.tabs.currentIndex()==0:self.drawCards()
        if self.useKiwi:self.kiwiTimer.start()
    def deep(self):
        if not self.useKiwi:return
        if self.runningProof or self.editor.composing:self.kiwiTimer.start();return
        self.runningProof=True;t=self.editor.toPlainText();v=self.ver;cards=self.usable;dialog=self.skipdialog
        def done(h,err):
            self.runningProof=False
            if self.ver!=v or self.editor.composing:return
            self.slow=h or [];self.proofError=err;self.paintHints()
        self.worker(lambda:ko.deep(t,cards,dialog),done)
    def closeEvent(self,e):
        if self.running:
            e.ignore();self.note('AI 응답을 받은 뒤 닫아 주세요.');return
        if not self.flush():e.ignore();return
        if self.phoneLink:
            if self.phoneLink.pair and self.phoneLink.pair.device and not ask(self,'휴대폰에서 PC 저장 완료를 확인하셨나요? 종료하면 연결이 끊깁니다.'):
                e.ignore();return
            self.phoneLink.reject()
        self.endPaidIdeas()
        self.cloud.stop()
        self.kiwiTimer.stop();self.ideaTimer.stop();self.pcTimer.stop();self.calendar.stop();self.finishSession()
        if self.workers:
            e.ignore();self.note('작업 종료 후 닫습니다');self.setEnabled(False);QTimer.singleShot(300,self.close);return
        self.store.db.close();e.accept()

    def related(self):
        line=self.editor.textCursor().block().text();near=self.names.find(line)
        cards=[c for c in self.usable if c['kind']!='사전' and (c['id'] in self.hits or c['pin'] or c['source']==self.eid or (c['kind']=='복선' and c['status']=='진행 중' and (not c['target'] or c['target']<=self.ep['pos'])))]
        return sorted(cards,key=lambda c:(not c['pin'],c['id'] not in near,c['id'] not in self.hits,c['kind']!='인물',c['id']))
    def drawCards(self):
        if not hasattr(self,'hits'):return
        layout=self.cardList;value=self.cardView.verticalScrollBar().value();clear(layout)
        if self.ep['memo']:
            layout.addWidget(panel(col(box(label('이번 화 메모','accent'),1,btn('',self.memoDialog,'pen',tip='메모 편집')),label(self.ep['memo'][:180],'',True),pad=11),'card'))
        here=self.names.find(self.editor.textCursor().block().text())
        cards=self.related()
        if not cards:
            layout.addWidget(label('이름이 등장하면 여기에 관련 설정과 이전 회차가 표시됩니다.','muted',True))
            layout.addWidget(btn('인물 등록',self.cardEdit,'person','outline'))
        for c in cards:
            k=c['id'];hits=self.hits.get(k,[])
            ambiguous=any(x[2] for x in hits)
            info='동명 확인' if ambiguous else '현재 문단' if k in here else f'언급 {len(hits)}회' if hits else c['status'] if c['kind']=='복선' else ''
            symbol,hue={'인물':('person','#477382'),'복선':('flag','#b45833'),
                        '장소':('pin','#728154'),'아이템':('box','#846793'),
                        '세계관':('book','#877244'),'사건':('clock','#506b9b')}.get(c['kind'],('memo',INK))
            kind=iconlabel(symbol,15,hue);kind.setToolTip(c['kind'])
            heading=label(c['name'],'bold',True)
            if c['kind']=='메모':
                heading.setText(heading.fontMetrics().elidedText(c['name'],Qt.ElideRight,148))
                heading.setToolTip(c['name'])
            activity=[] if c['kind']=='메모' else [btn(info or '등장 기록',partial(self.appearances,c),role='ref',tip='모든 등장 기록 보기')]
            badge=c['kind']
            if badge=='메모' and c['folder']:badge=c['folder'][:5]+' 메모'
            top=box(kind,(heading,1),label(badge,'amber' if c['kind']=='복선' else 'badge'),*activity,
                    btn('',partial(self.cardEdit,c),'pen',tip='설정 편집'),gap=5)
            line=col(top,gap=5,pad=(0,10,0,11))
            if c['detail']:line.addWidget(label(c['detail'][:165]+('…' if len(c['detail'])>165 else ''),'detail',True))
            if c['known']:line.addWidget(label('공개  '+c['known'],'muted',True))
            if c['target']:line.addWidget(label(f"{c['target']}화 회수 예정",'accent'))
            row=box(gap=7)
            if c['kind']=='메모':
                row.addWidget(btn('삭제',partial(self.moveMemo,c),role='ref',tip='메모 삭제'))
            if hits:row.addWidget(btn('위치 찾기',partial(self.nextHit,k),role='ref'))
            row.addStretch()
            if k in self.before:
                e,n,hit=self.before[k];row.addWidget(btn(f'{n}화 마지막 언급',partial(self.preview,e,hit[1],hit[0]),role='ref'))
            if c['source'] and c['quote']:row.addWidget(btn('근거',partial(self.preview,c['source'],c['quote']),role='ref'))
            if row.count()>1:line.addLayout(row)
            layout.addWidget(panel(line,'card'))
        layout.addSpacing(10)
        layout.addWidget(btn('복선 추가',lambda:self.cardEdit(kind='복선'),'plus'))
        self.cardView.verticalScrollBar().setValue(value)
    def nextHit(self,k):
        hits=self.names.find(self.editor.toPlainText()).get(k,[])
        if not hits:return
        t=self.editor.toPlainText();pos=index(t,self.editor.textCursor().position())
        i,w,_=next((r for r in hits if r[0]>=pos),hits[0]);self.select(i,i+len(w))
    def previous(self):
        if self.ep['pos']==1:return self.note('첫 번째 회차입니다')
        self.preview(self.eps[self.ep['pos']-2]['id'])
    def syncReference(self,r,reset=False):
        version=(r['id'],r['rev'],r['pos'],r['title'])
        if not reset and version==self.refVersion:return
        self.previewTitle.setText(f"{r['pos']}화  {r['title']}")
        c=self.pv.textCursor()
        scroll=self.pv.verticalScrollBar().value()
        start,end,selected=c.anchor(),c.position(),c.selectedText()
        self.pv.setPlainText(r['body'])
        if not reset:
            # Keep the reading position without highlighting an unrelated quote.
            bound=self.pv.document().characterCount()-1
            new=self.pv.textCursor()
            new.setPosition(min(start,bound))
            new.setPosition(min(end,bound),QTextCursor.KeepAnchor)
            if new.selectedText()!=selected:new.clearSelection()
            self.pv.setTextCursor(new);self.pv.verticalScrollBar().setValue(scroll)
        self.refVersion=version

    def preview(self,e,word='',at=None,back=False):
        if not self.flush() or self.store.ep(e).get('book')!=self.bid:return
        if self.refId and not back:
            self.refStack.append((self.refId,self.pv.textCursor().position(),self.pv.verticalScrollBar().value()))
            self.refStack=self.refStack[-24:]
        self.refId=e
        self.store.config(self.bid,'recentRefs',([e]+[x for x in self.store.pref(self.bid,'recentRefs',[]) if x!=e])[:5])
        r=self.store.ep(e);self.syncReference(r,True)
        if word:
            i=r['body'].find(word) if at is None else at
            if i>=0 and r['body'][i:i+len(word)]==word:self.pv.setTextCursor(cursor(self.pv,i,i+len(word)))
            else:self.previewTitle.setText('근거 문장 변경됨 / 확인 필요')
        self.showPanel(3);self.pv.ensureCursorVisible()
    def paintHints(self):
        # A background check may have started before a dictionary entry was saved.
        slow=ko.allowed_hints(self.slow,self.usable)
        self.hints=[h for h in ko.merge(self.fast,slow) if (h.raw,h.kind) not in self.ignored]
        marks=[];t=self.editor.toPlainText();last=offset=0
        for h in self.hints:
            offset+=units(t[last:h.start]);last=h.start
            c=self.editor.textCursor();c.setPosition(offset)
            c.setPosition(offset+units(h.raw),QTextCursor.KeepAnchor)
            m=QTextEdit.ExtraSelection();m.cursor=c
            m.format.setUnderlineStyle(QTextCharFormat.WaveUnderline);m.format.setUnderlineColor(QColor('#d76647' if h.actionable else '#aa883c'))
            m.format.setToolTip(h.kind+'  '+(h.fix or h.reason));marks.append(m)
        self.editor.setExtraSelections(marks)
        self.tabBtns[1].setText('교정'+(f'  {len(marks)}' if marks else ''))
        if self.tabs.currentIndex()==1:self.drawProof()
    def proofRow(self,h):
        row=frame('card');row.hint=h
        row.pair=ProofPair(h)
        row.pair.setToolTip(html.escape(h.kind+' / '+h.reason+'\n클릭하면 원고에서 위치를 표시합니다.'))
        row.apply=btn('적용',lambda:self.applyHint(row.hint),role='proofApply')
        row.apply.setVisible(h.actionable)
        def locate():
            if row.hint in self.hints:self.select(row.hint.start,row.hint.end)
        row.pair.locate.connect(locate)
        row.locate=btn((h.kind if h.actionable else '위치 보기')+' ',locate,'locate','proofLocate','원고에서 위치 보기')
        row.locate.setLayoutDirection(Qt.RightToLeft)
        row.ignore=btn('이번 화 무시',lambda:self.ignore(row.hint),role='proofMinor')
        row.never=btn('교정 사전에 저장',lambda:self.neverSuggest(row.hint),role='proofMinor',
                      tip='교정 사전에 저장하고 이 작품의 모든 회차에서 이 수정안을 제외합니다.')
        row.never.setVisible(self.canExclude(h))
        details=[]
        if not h.actionable:
            reason=h.reason if h.kind=='문장부호' else f'‘{h.raw}’ / {h.reason}'
            explanation=label(reason,'muted',True);explanation.setContentsMargins(3,0,3,0)
            details.append(explanation)
        divider=sep(True);divider.setFixedHeight(12);divider.setVisible(self.canExclude(h))
        row.setLayout(col(box((row.pair,1),(row.locate,0,Qt.AlignTop),pad=(3,0,0,0)),*details,
                          box(row.ignore,divider,row.never,1,row.apply,gap=6),gap=5,pad=(0,9,0,10)))
        return row
    def drawProof(self):
        layout=self.proofList
        count=sum(h.actionable for h in self.hints)
        review=len(self.hints)-count
        summary='     '.join(text for n,text in [(count,f'수정안 {count}개'),(review,f'직접 확인 {review}개')] if n)
        if self.proofError:summary=(summary+'\n' if summary else '')+'추가 검사 불가 / '+self.proofError
        self.proofStatus.setText(summary or '교정 목록')
        self.proofStatus.setToolTip('로컬 검사' if self.useKiwi else '기본 규칙')
        if not hasattr(self,'proofRows'):
            self.proofRows={}
            self.proofExtra=label('','muted',True);layout.addWidget(self.proofExtra)
        wanted=self.hints[:80]
        keep=set(wanted)
        bar=self.proofView.verticalScrollBar()
        position=bar.value() if getattr(self,'proofEpisode',None)==self.eid else 0
        self.proofEpisode=self.eid
        for h in list(self.proofRows):
            if h not in keep:
                row=self.proofRows.pop(h)
                layout.removeWidget(row);row.hide();row.deleteLater()
        for i,h in enumerate(wanted):
            row=self.proofRows.get(h)
            if row is None:
                row=self.proofRows[h]=self.proofRow(h)
                layout.insertWidget(i,row);row.show()
            row.apply.setEnabled(h.actionable and not self.readonly)
        note=('현재 표시할 제안이 없습니다.' if not self.hints else
              '앞의 80개만 표시합니다. 원고 밑줄에서는 모두 확인할 수 있습니다.' if len(self.hints)>80 else '')
        self.proofExtra.setText(note);self.proofExtra.setVisible(bool(note))
        layout.activate()
        bar.setValue(position)
    def proofOptions(self):
        self.guide('proofOptions')
        d,l=dialog(self,'교정 설정',400);opts=[]
        for k,t,v in [('kiwi','Kiwi 오프라인 오타와 띄어쓰기 검사',self.useKiwi),('dialog','대화문은 표기 교정에서 제외',self.skipdialog),('style','긴 문장과 반복된 어미 표시',self.style)]:
            cb=QCheckBox(t);cb.setChecked(v);opts.append((k,cb));l.addWidget(cb)
        l.addWidget(label('대사와 고유명사는 제안만 합니다. 직접 등록한 자동 교체는 공백이나 Enter 입력 시 실행됩니다.','muted',True))
        l.addLayout(endrow(d,'적용',btn('이번 화 무시 초기화',self.ignored.clear)))
        if d.exec():
            for k,cb in opts:self.store.put(k,cb.isChecked())
            self.useKiwi,self.skipdialog,self.style=[cb.isChecked() for _,cb in opts]
            self.proofError='';self.reindex()
    def editMenu(self,pt):
        c=self.editor.cursorForPosition(pt);pos=index(self.editor.toPlainText(),c.position())
        selected=self.editor.textCursor().selectedText()
        menu=self.editor.createStandardContextMenu()
        for h in self.hints:
            if h.start<=pos<=h.end:
                menu.addSeparator()
                if h.actionable and not self.readonly:menu.addAction('교정   '+proofWord(h.raw)+' → '+proofWord(h.fix),partial(self.applyHint,h))
                menu.addAction('이번 화에서 무시',partial(self.ignore,h))
                if self.canExclude(h):menu.addAction('교정 사전에 저장하고 이 작품에서 제안 제외',partial(self.neverSuggest,h))
                menu.addAction('작품 사전에 보호 등록',lambda:self.cardEdit(kind='사전',name=h.raw));break
        if selected:
            menu.addSeparator();menu.addAction('인물로 등록',lambda:self.cardEdit(name=selected[:40]))
            menu.addAction('복선으로 기록',lambda:self.cardEdit(kind='복선',name=selected[:35]))
            menu.addAction('사전에 추가',lambda:self.cardEdit(kind='사전',name=selected[:60]))
            menu.addAction('작품 전체에서 찾기',partial(self.searchWork,selected))
            menu.addAction('구절 메모',lambda:self.editRecord('메모'))
            menu.addAction('장면 서랍에 복사',lambda:self.editRecord('장면 서랍'))
            menu.addAction('복선에 단서 연결',lambda:self.editRecord('복선 단서'))
            menu.addAction('제보와 연결',lambda:self.editRecord('제보'))
            menu.addAction('대사 따옴표로 감싸기',lambda:self.insertTemplate('“{선택}”'))
            menu.addAction('단어와 용례',self.lexicon)
        menu.addAction('작가 도구  Ctrl+J',self.toolbox)
        menu.exec(self.editor.viewport().mapToGlobal(pt))
    def ignore(self,h):
        self.ignored.add((h.raw,h.kind));self.paintHints()
    def dictionaryHelp(self):
        self.dictionaryTimer.stop()
        self.dictionaryNote.setToolTip('')
        self.dictionaryNote.setText('사전에 저장하면 이 작품의 모든 회차에서 해당 제안을 숨깁니다.')
    @staticmethod
    def canExclude(h):
        # A lone particle or a run of spaces would silence unrelated sentences.
        return bool(h.actionable and h.raw.strip() and h.fix.strip() and h.kind!='조사')
    def neverSuggest(self,h):
        if not self.canExclude(h) or self.editor.composing or h not in self.hints:return
        text=self.editor.toPlainText()
        if text[h.start:h.end]!=h.raw:return
        try:
            if ko.suggestion_key(h.raw,h.fix) not in ko.exclusions(self.store.cards(self.bid)):
                self.store.card(self.bid,dict(kind='사전',name=h.raw,detail=h.fix,status=ko.EXCLUDE))
        except Exception as exc:
            msg(self,'교정 사전에 저장하지 못했습니다.\n'+str(exc));return
        self.cards=self.store.cards(self.bid);self.usable=ko.active(self.cards,self.ep['pos'])
        self.fast=ko.hints(text,self.usable,self.skipdialog,self.style)
        self.paintHints()
        if self.ideaSource.currentIndex()==0:
            self.ideaKey=None;self.refreshIdea()
        pair=h.raw+' → '+h.fix
        note=self.dictionaryNote
        short=note.fontMetrics().elidedText(pair,Qt.ElideMiddle,max(140,self.right.width()-42))
        note.setText(short+'\n교정 사전에 저장했습니다. 이 작품 전체에서 제외됩니다.')
        note.setToolTip(pair)
        self.dictionaryTimer.start(5500)
        if not note.isVisible():
            from html import escape
            QToolTip.showText(QCursor.pos(),escape(note.text()),self.editor)
    def applyHint(self,h):
        self.applyCorrections([h])
    def applyCorrections(self,changes,batch=False):
        if not changes or self.readonly or self.editor.composing:return
        active=set(self.hints)
        text=self.editor.toPlainText()
        edits=sorted(changes,key=lambda h:h.start,reverse=True)
        limit=len(text)
        for h in edits:
            if h not in active or not h.actionable or h.end>limit or text[h.start:h.end]!=h.raw:return
            limit=h.start
        if batch:self.store.snap(self.eid,'일괄 교정 전')
        # textChanged invalidates the old analysis synchronously. Keep unaffected
        # results usable while the next morphological check runs.
        def rebase(old):
            for edit in edits:
                if old is None:break
                old=old.after_edit(edit)
            return old
        retained=[m for old in self.slow if (m:=rebase(old)) is not None]
        c=self.editor.textCursor()
        c.beginEditBlock()
        try:
            for h in edits:
                start=units(text[:h.start])
                c.setPosition(start);c.setPosition(start+units(h.raw),QTextCursor.KeepAnchor)
                c.insertText(h.fix)
        finally:c.endEditBlock()
        if not batch:self.editor.setTextCursor(c)
        if getattr(self,'proofEpisode',None)==self.eid:
            shifted={}
            for old,row in self.proofRows.items():
                new=rebase(old)
                if new is None:
                    self.proofList.removeWidget(row);row.hide();row.deleteLater()
                else:
                    row.hint=new;shifted[new]=row
            self.proofRows=shifted
        self.slow=retained
        self.recheck.stop()
        if batch:self.flush()
        self.refresh()
    def allHints(self):
        self.guide('allHints')
        if self.readonly:return msg(self,'발행한 원고는 잠겨 있습니다.')
        if not self.flush():return
        hints=[h for h in self.hints if h.actionable]
        if not hints:return msg(self,'적용할 수정안이 없습니다.')
        d,l=dialog(self,'선택한 표현만 교정',630,490);lst=QListWidget()
        for h in hints:
            it=item(lst,f'{h.kind}     {proofWord(h.raw)}   →   {proofWord(h.fix)}',h);it.setCheckState(Qt.Unchecked)
        def check():
            for i in range(lst.count()):lst.item(i).setCheckState(Qt.Checked)
        l.addWidget(lst);l.addLayout(endrow(d,'선택 적용',btn('모두 선택',check)))
        if d.exec():
            self.applyCorrections([h for i,h in enumerate(hints) if lst.item(i).checkState()==Qt.Checked],batch=True)
    def help(self):
        msg(self,'왼쪽 위 새 소설 쓰기(Ctrl+Shift+N)로 시작하세요. 왼쪽 회차를 오른쪽 클릭하면 순서를 바꿀 수 있습니다.\n\n원고의 이름이나 문장을 선택하고 오른쪽 클릭해 인물, 복선, 사전으로 등록하세요. 작품 설정 탭에 나온 언급은 실제 등장 여부를 직접 확인하세요.\n\nCtrl+J   작가 도구    Ctrl+Shift+P   게시 전 점검\nCtrl+S   판본 저장      Ctrl+N   새 회차\nCtrl+F   전체 찾기       Ctrl+E   내보내기\nF7   교정      F11   집중 모드\nCtrl+Shift+R   문장 추천 열기 또는 접기\nCtrl+1   회차 목록      Ctrl+2   오른쪽 노트\nCtrl+G   목표 설정      Ctrl+Shift+D   다크 모드 전환\n\n저장 위치  '+str(self.store.home)+'\n매일 첫 실행 때 백업합니다. 다른 드라이브에도 정기적으로 백업하세요.','스토리닷  '+VERSION)
def app():
    a=QApplication.instance() or QApplication(sys.argv)
    for name in ('NotoSansKR-VF.ttf','NotoSerifKR-VF.ttf','segoeui.ttf','malgun.ttf','malgunbd.ttf','seguiemj.ttf','batang.ttc','gulim.ttc'):
        QFontDatabase.addApplicationFont(str(Path(os.environ['WINDIR'])/'Fonts'/name))
    a.setFont(font('Noto Sans KR' if 'Noto Sans KR' in QFontDatabase.families() else 'Malgun Gothic',13))
    a.setApplicationName('스토리닷');a.setStyle('Fusion');apply_theme(False)
    tr=QTranslator(a)
    if tr.load('qtbase_ko',QLibraryInfo.path(QLibraryInfo.TranslationsPath)):a.installTranslator(tr)
    return a
def openWorkspace(home):
    import archives
    archives.before_update(home,VERSION)
    store=Library(home)
    try:
        window=Window(store)
        if store.option('libraryRelease')!=VERSION:store.put('libraryRelease',VERSION)
        return window
    except Exception:
        store.db.close()
        raise

def main():
    a=app()
    try:HOME.mkdir(parents=True,exist_ok=True)
    except OSError:return msg(None,'서재 폴더를 만들 수 없습니다. 저장 공간과 쓰기 권한을 확인하세요.\n'+str(HOME))
    lock=QLockFile(str(HOME/'library.lock'))
    if not lock.tryLock(50):return msg(None,'이미 스토리닷을 실행 중이거나 저장 폴더를 열 수 없습니다.')
    import traceback
    def report(t,e,tb):
        frames=' '.join(Path(f.filename).name+'#'+str(f.lineno) for f in traceback.extract_tb(tb))
        try:(HOME/'error.log').write_text(now()+' '+t.__name__+' '+frames,'utf8')
        except OSError:pass
        msg(None,'처리 중 오류가 발생했습니다. 현재 원고를 확인하세요.\n'+t.__name__+' '+frames[-120:])
    sys.excepthook=report
    try:w=openWorkspace(HOME)
    except ValueError as ex:
        return msg(None,'서재를 열지 못했습니다.\n'+str(ex)+'\n'+str(HOME))
    except (OSError,sqlite3.Error) as ex:
        return msg(None,'서재 열기 또는 업데이트 전 백업에 실패했습니다. 파일을 삭제하지 말고 폴더를 복사해 보관한 뒤 저장 공간과 쓰기 권한을 확인하세요.\n'+str(HOME)+'\n'+type(ex).__name__)
    w.show()
    if HOME.name=='StoryDotPublic':w.setWindowTitle('일반 계정 별도 서재   /   '+w.windowTitle())
    w.startGuides()
    if '--mobile-cloud' in sys.argv:
        if HOME.name=='StoryDotCloudPractice':w.setWindowTitle('외부 집필 연습   /   '+w.windowTitle())
        QTimer.singleShot(200,w.cloud.show)
    if '--phone' in sys.argv:
        if HOME.name=='StoryDotPhonePractice':w.setWindowTitle('휴대폰 연결 연습   /   '+w.windowTitle())
        QTimer.singleShot(200,w.phoneConnect)
    a.exec()
if __name__=='__main__':main()
