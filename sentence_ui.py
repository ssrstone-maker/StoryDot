"""A non-modal, cursor-linked suggestion strip for the manuscript editor."""
from ui import *
import sentence
import writer_ai as ai
import sqlite3,time

BASIC,PC,PAID=range(3)

class SentenceBar:
    def buildSentence(self):
        self.ideaKey=None
        self.ideas=[]
        self.ideaIndex=0
        self.ideaBusy=False
        self.ideaStatus=''
        self.ideaSource=combo(['기본 추천','내 PC AI','유료 API'])
        self.ideaSource.setAccessibleName('문장 추천 방식')
        self.ideaSource.setFixedWidth(106)
        source=self.store.option('ideaSource',PC)
        self.ideaSource.setCurrentIndex(source if source in (BASIC,PC,PAID) else PC)
        self.ideaSource.currentIndexChanged.connect(self.sourceChanged)
        self.ideaOptions=self.store.option('ideaOptions',dict(interval=60,cap=1.0))
        self.ideaSession=0
        self.paidConsent=None
        self.lastIdeaCall=float('-inf')
        self.lastPaidTarget=None
        self.paidEdit=None
        self.paidTimer=QTimer(self)
        self.paidTimer.setSingleShot(True)
        self.paidTimer.timeout.connect(self.autoPaidIdea)
        self.editor.document().contentsChange.connect(self.queuePaidEdit)
        self.ideaTimer=QTimer(self)
        self.ideaTimer.setSingleShot(True)
        self.ideaTimer.setInterval(360)
        self.ideaTimer.timeout.connect(self.refreshIdea)
        self.pcTimer=QTimer(self)
        self.pcTimer.setSingleShot(True)
        self.pcTimer.setInterval(1200)
        self.pcTimer.timeout.connect(self.autoIdea)
        self.ideaAuto=QCheckBox('자동')
        self.ideaAuto.setChecked(self.ideaSource.currentIndex()==PC and self.store.option('autoOllamaIdeas',False))
        self.ideaAuto.toggled.connect(self.toggleAutoIdea)
        self.ideaToggle=btn('문장 추천',key='editline',tip='문장 추천 열기 또는 접기  Ctrl+Shift+R')
        self.ideaToggle.setCheckable(True)
        self.ideaToggle.setChecked(self.store.option('sentenceBar',True))
        def toggle():
            self.guide('ideas')
            self.ideaToggle.toggle()
        shortcut(self,'Ctrl+Shift+R',toggle)
        self.ideaToggle.clicked.connect(lambda *_:self.guide('ideas'))
        self.ideaKind=label('','muted')
        self.ideaNext=btn('다른 표현',self.nextIdea,role='link')
        self.ideaAsk=btn('추천 받기',self.askIdea,role='outline')
        self.ideaConfig=btn('',self.ideaSettings,'settings',tip='문장 추천 설정 및 비용')
        self.ideaApply=btn('적용',self.applyIdea,role='link',tip='현재 문장만 교체  /  Ctrl+Z로 되돌리기')
        self.ideaView=QTextBrowser()
        self.ideaView.setAccessibleName('추천 문장과 추천 이유')
        self.ideaView.setObjectName('ideaText')
        self.ideaView.document().setDocumentMargin(0)
        self.ideaView.setFixedHeight(52)
        self.ideaView.document().documentLayout().documentSizeChanged.connect(self.fitIdea)
        self.ideaView.setFocusPolicy(Qt.NoFocus)
        self.ideaHeading=label('문장 추천','accent')
        header=box(self.ideaHeading,self.ideaSource,self.ideaAuto,self.ideaConfig,1,self.ideaKind,self.ideaNext,self.ideaAsk,self.ideaApply,gap=5)
        self.ideaPanel=panel(col(header,self.ideaView,pad=(0,6,0,0),gap=2),'suggest')
        self.ideaPanel.setVisible(self.ideaToggle.isChecked())
        self.ideaToggle.toggled.connect(self.toggleIdea)
        self.editor.cursorPositionChanged.connect(self.scheduleIdea)
        self.editor.selectionChanged.connect(self.scheduleIdea)
        self.editor.textChanged.connect(self.scheduleIdea)
        self.editor.changed.connect(self.scheduleIdea)

    def fitIdea(self,size):
        self.ideaView.setFixedHeight(min(105,max(43,int(size.height())+4)))

    def toggleIdea(self,enabled):
        if not enabled:self.endPaidIdeas()
        self.store.put('sentenceBarFocus' if self.full else 'sentenceBar',enabled)
        self.ideaPanel.setVisible(enabled)
        self.refreshIdea()
        self.editor.setFocus()

    def scheduleIdea(self):
        self.pcTimer.stop()
        if self.loading or not self.ideaToggle.isChecked():return
        self.ideaApply.setEnabled(False)
        self.ideaTimer.start()

    def toggleAutoIdea(self,on):
        if self.ideaSource.currentIndex()==PAID:
            self.endPaidIdeas()
            if on:self.enablePaidIdeas()
            self.showIdea()
            return
        self.store.put('autoOllamaIdeas',on)
        self.pcTimer.stop()
        if on:
            self.refreshIdea()
            self.pcTimer.start()

    def autoIdea(self):
        if self.ideaSource.currentIndex()!=PC:return
        if not self.ideaAuto.isChecked() or not self.ideaKey or self.ideas or self.ideaBusy or self.running:return
        if self.ideaKey!=self.currentIdeaKey() or not self.isEnabled() or QApplication.activeModalWidget():return
        if ai.pc_engine(self.settings,self.mode.currentText())!=ai.OLLAMA:
            self.ideaStatus='자동 추천은 Ollama에서 사용할 수 있어요. GGUF는 내 PC AI를 눌러 주세요.'
            self.showIdea();return
        self.askIdea(automatic=True)

    def sourceChanged(self,source):
        self.pcTimer.stop()
        self.endPaidIdeas()
        self.ideaSession+=1
        with QSignalBlocker(self.ideaAuto):
            self.ideaAuto.setChecked(source==PC and self.store.option('autoOllamaIdeas',False))
        self.store.put('ideaSource',source)
        self.ideaKey=None
        self.ideaStatus=''
        self.ideas=[]
        self.refreshIdea()

    def endPaidIdeas(self):
        self.paidTimer.stop()
        self.paidEdit=None
        self.paidConsent=None
        if self.ideaSource.currentIndex()==PAID:
            with QSignalBlocker(self.ideaAuto):self.ideaAuto.setChecked(False)

    def ideaSettings(self):
        d,l=dialog(self,'문장 추천 설정',468)
        l.addWidget(label('유료 API','accent'))
        l.addWidget(label(f"{ai.MODEL_ID}  /  추론 {self.settings['effort']}  /  키 "+('등록됨' if ai.valid_key(self.aikey) else '미등록')))
        interval=QSpinBox();interval.setRange(10,3600);interval.setSuffix(' 초');interval.setValue(self.ideaOptions['interval'])
        cap=QDoubleSpinBox();cap.setDecimals(2);cap.setRange(0,10000);cap.setPrefix('US$ ');cap.setValue(self.ideaOptions['cap'])
        cap.setButtonSymbols(QAbstractSpinBox.NoButtons)
        for name,control in [('자동 요청 최소 간격',interval),('문장 추천 하루 한도',cap)]:
            control.setAccessibleName(name);control.setMinimumWidth(145)
            l.addLayout(box(label(name),1,control))
        l.addWidget(label(f"오늘 추천 사용 및 유보액 US$ {ai.idea_spend(self.store):.4f}  /  서재 한도 US$ {self.settings['budget']:.2f}",'muted',True))
        l.addWidget(label('수동과 자동 추천 비용을 합산합니다. 두 한도 중 하나라도 넘을 것으로 예상되면 요청하지 않습니다. 금액은 앱 추정치입니다.','',True))
        l.addWidget(label('유료 자동 추천은 이 작품에서만 작동합니다. 설정 저장, 작품 전환, 추천창 닫기 또는 앱 종료 시 꺼집니다.','muted',True))
        l.addLayout(box(btn('키와 추론 설정',lambda:d.done(2),role='link'),btn('API 사용 기록',self.logAI,role='link'),1))
        l.addLayout(endrow(d))
        result=d.exec()
        if result==2:return self.settingsAI()
        if result:
            opts=dict(interval=interval.value(),cap=cap.value())
            try:self.store.put('ideaOptions',opts)
            except sqlite3.Error:return msg(self,'추천 설정을 저장하지 못했습니다.')
            self.ideaOptions=opts
            self.endPaidIdeas();self.showIdea()

    def paidReady(self):
        if self.store.pref(self.bid,'locked',False):return '이 작품은 외부 전송이 차단되어 있습니다.'
        if not ai.valid_key(self.aikey):return '추천 설정에서 OpenAI 키를 등록하세요.'
        if not self.ideaOptions['cap'] or not self.settings['budget']:return '추천 또는 서재의 하루 한도가 0입니다.'
        return ''

    def ideaLimit(self):
        return ai.output_limit('문장 추천','',self.settings['effort'],self.settings['limit'])

    def enablePaidIdeas(self):
        reason=self.paidReady()
        if reason:
            self.ideaStatus=reason
            return
        book=self.bid
        limit=self.ideaLimit()
        cost=ai.quote(sentence.prompt_for('글'*400,'글'*350,'글'*170),limit,ai.IDEA_SYSTEM)[1]
        d,l=dialog(self,'유료 자동 추천 켜기',506)
        l.addWidget(label('현재 작품  /  '+self.book['title'],'bold',True))
        l.addWidget(label('직접 입력을 멈추면 현재 문장(최대 400자)과 앞 350자, 뒤 170자 이내를 OpenAI로 보냅니다. 매번 묻지 않고 비용이 발생합니다.','',True))
        l.addWidget(label(f"{ai.MODEL_ID}  /  {self.settings['effort']}  /  최대 출력 {limit:,}토큰\n최대 길이 한글 예시 기준 약 US$ {cost:.4f} / 회\n최소 {self.ideaOptions['interval']}초 간격  /  추천 하루 US$ {self.ideaOptions['cap']:.2f}\n서재 전체 하루 US$ {self.settings['budget']:.2f}",'accent',True))
        l.addWidget(label('실제 비용은 달라질 수 있습니다. 자동을 해제하거나 작품을 바꾸면 중지합니다. 이미 보낸 요청은 취소되지 않습니다.','muted',True))
        l.addLayout(endrow(d,'이 작품에서 유료 자동 추천 켜기'))
        if d.exec() and self.bid==book and self.ideaSource.currentIndex()==PAID and not self.paidReady():
            self.paidConsent=book
            self.ideaStatus=''
            with QSignalBlocker(self.ideaAuto):self.ideaAuto.setChecked(True)
            self.editor.setFocus()

    def queuePaidEdit(self,pos,removed,added):
        if self.loading or not self.paidConsent or not self.ideaAuto.isChecked():return
        if self.paidConsent!=self.bid or not self.editor.hasFocus() or not added:return
        self.paidEdit=(self.eid,pos,pos+added)
        self.paidTimer.start(2000)

    def autoPaidIdea(self):
        edit=self.paidEdit
        if not edit or self.paidConsent!=self.bid or self.ideaSource.currentIndex()!=PAID:return
        if not self.editor.hasFocus() or not self.isActiveWindow() or QApplication.activeModalWidget():return
        key=self.currentIdeaKey()
        if not key or key!=self.ideaKey or key[0]!=edit[0] or edit[1]>=key[2]+units(key[3]) or edit[2]<=key[2]:return
        if self.lastPaidTarget==(key[0],key[2],key[3]):return
        wait=self.lastIdeaCall+self.ideaOptions['interval']-time.monotonic()
        if wait>0 or self.running or self.ideaBusy:
            self.paidTimer.start(max(1000,int(wait*1000)+1));return
        self.paidEdit=None
        self.askPaidIdea(True)

    def askPaidIdea(self,automatic):
        self.refreshIdea()
        key=self.ideaKey
        if self.ideaSource.currentIndex()!=PAID or not key or key!=self.currentIdeaKey() or self.ideaBusy or self.running:return
        if automatic and (self.paidConsent!=self.bid or not self.ideaAuto.isChecked()):return
        self.paidTimer.stop();self.paidEdit=None
        def stop(reason):
            self.endPaidIdeas()
            self.ideaStatus=reason
            self.showIdea()
        if reason:=self.paidReady():
            stop(reason)
            if not automatic and not ai.valid_key(self.aikey):self.settingsAI()
            return
        book=self.bid
        session=self.ideaSession
        effort=self.settings['effort']
        limit=self.ideaLimit()
        prompt=sentence.prompt_for(key[-1],*self.ideaContext(key))
        n,cost,maximum=ai.quote(prompt,limit,ai.IDEA_SYSTEM)
        cap=self.ideaOptions['cap'];budget=self.settings['budget']
        if not automatic:
            d,l=dialog(self,'문장 추천 유료 요청',580)
            l.addWidget(label('OpenAI로 보낼 문장과 앞뒤 문맥','bold'))
            preview=area(prompt);preview.setReadOnly(True);l.addWidget(preview)
            l.addWidget(label(f"{ai.MODEL_ID}  /  {effort}  /  예상 입력 {n:,}토큰, 최대 출력 {limit:,}토큰\n출력 상한 기준 약 US$ {cost:.4f}  /  요청 예산 US$ {maximum:.4f}\n오늘 추천 사용 및 유보 US$ {ai.idea_spend(self.store):.4f}  /  하루 US$ {cap:.2f}",'accent',True))
            l.addWidget(label('실제 청구액과 다를 수 있습니다. 후보가 없어도 비용이 발생할 수 있습니다.','muted',True))
            l.addLayout(endrow(d,'유료 요청 1회 승인'))
            if not d.exec():return
        if key!=self.currentIdeaKey() or session!=self.ideaSession or self.bid!=book or self.ideaBusy or self.running:return
        if reason:=self.paidReady():return stop(reason)
        try:charge=ai.reserve_idea(self.store,book,effort,maximum,budget,cap,automatic)
        except ValueError as e:return stop(str(e))
        except sqlite3.Error:return stop('비용 기록을 저장하지 못해 요청을 중단했습니다.')
        secret=self.aikey
        receipt={}
        self.lastPaidTarget=(key[0],key[2],key[3])
        self.lastIdeaCall=time.monotonic()
        self.ideaBusy=True;self.sendBtn.setEnabled(False);self.ideaStatus=''
        self.showIdea()
        def done(ideas,error):
            self.ideaBusy=False;self.sendBtn.setEnabled(not self.running)
            try:ai.finish_idea(self.store,charge,receipt,error)
            except sqlite3.Error:error='비용 기록 저장 실패로 예산을 유보했습니다.'
            if 'cost' not in receipt:
                error=(error or '')+' 사용량 미확인으로 예산을 유보했습니다.'
            if error and self.paidConsent==book:self.endPaidIdeas()
            if session!=self.ideaSession or self.currentIdeaKey()!=key or self.ideaKey!=key:
                if error and self.bid==book:self.note('문장 추천 중단 / API 사용 기록을 확인하세요.')
                self.refreshIdea();return
            if error:self.ideaStatus=error
            else:
                self.ideas=ideas+[v for v in self.ideas if v.kind!='유료 API' and v.text not in {i.text for i in ideas}]
                self.ideaIndex=0
                self.ideaStatus=''
            self.showIdea()
        try:self.worker(lambda:ai.paid(prompt,secret,effort,limit,receipt,sentence_text=key[-1]),done)
        except RuntimeError:
            receipt.update(cost=0,reason='전송 전 중단')
            done(None,'작업을 시작하지 못했습니다.')

    def currentIdeaKey(self):
        if self.loading or self.editor.composing or self.readonly or not self.ideaToggle.isChecked():return None
        c=self.editor.textCursor()
        if c.hasSelection():return None
        line=c.block().text()
        start,text=sentence.sentence_at(line,index(line,c.positionInBlock()))
        if not text or len(text)>400:return None
        return self.eid,self.ver,c.block().position()+units(line[:start]),text

    def ideaContext(self,key):
        _,_,offset,text=key
        raw=self.editor.toPlainText()
        i=index(raw,offset)
        return raw[max(0,i-350):i],raw[i+len(text):i+len(text)+170]

    def refreshIdea(self):
        if self.loading or self.editor.composing:return
        self.ideaTimer.stop()
        key=self.currentIdeaKey()
        if key!=self.ideaKey:
            self.pcTimer.stop()
            self.ideaKey=key
            self.ideaIndex=0
            self.ideaStatus=''
            self.ideas=[]
            if key:
                before,_=self.ideaContext(key)
                self.ideas=sentence.suggestions(key[-1],before.strip(),self.usable,self.skipdialog)
                self.ideaGuide=sentence.guidance(key[-1],before.strip())
                if self.ideaSource.currentIndex()==PC and self.ideaAuto.isChecked() and not self.ideas:self.pcTimer.start()
        self.showIdea()

    def showIdea(self):
        active=self.ideaKey is not None
        idea=self.ideas[self.ideaIndex] if self.ideas else None
        source=self.ideaSource.currentIndex()
        paid=source==PAID
        self.ideaHeading.setVisible(self.ideaPanel.width()>=580*displayScale())
        self.ideaKind.setVisible(bool(idea) and self.ideaPanel.width()>=675*displayScale())
        self.ideaAuto.setVisible(source!=BASIC)
        self.ideaAuto.setText('유료 자동' if paid else '자동')
        self.ideaAuto.setToolTip('이 작품에서 새로 입력한 문장을 OpenAI로 자동 전송합니다. 별도 승인이 필요합니다.' if paid else '기본 추천이 없을 때 이 PC의 Ollama로만 검토합니다.')
        self.ideaAsk.setVisible(source!=BASIC)
        self.ideaAsk.setToolTip('원고 범위와 예상 비용을 확인하고 한 번 전송합니다.' if paid else '내 PC 모델로 검토합니다. 유료 호출은 없습니다.')
        self.ideaNext.setVisible(len(self.ideas)>1)
        self.ideaNext.setText(f'다른 표현  {self.ideaIndex+1}/{len(self.ideas)}')
        if self.ideaPanel.width()<490 and len(self.ideas)>1:self.ideaNext.setText(f'다음 {self.ideaIndex+1}/{len(self.ideas)}')
        self.ideaAsk.setEnabled(active and not self.ideaBusy)
        self.ideaAsk.setText('분석 중…' if self.ideaBusy else '유료 요청' if paid else '추천 받기')
        self.ideaApply.setEnabled(bool(active and idea))
        if idea:
            self.ideaKind.setText(idea.kind)
            main=idea.text
            note=self.ideaStatus or idea.why
        else:
            if active:main,note=self.ideaGuide
            else:
                main='원고에 문장을 입력하면 이곳에 다른 표현을 제안해요.'
                note='직접 적용할 때만 원문이 바뀝니다.'
                if self.readonly:main='발행한 원고는 잠겨 있어요.'
                elif self.editor.textCursor().hasSelection():main='다듬고 싶은 문장 안에 커서를 놓아 주세요.'
                elif self.editor.textCursor().block().text().strip():main='한 번에 400자 이내의 문장을 추천해요.'
            if self.ideaStatus:
                main=self.ideaStatus
                note=self.ideaGuide[1] if active and self.ideaGuide!=sentence.NO_RULE else ''
            elif active and self.ideaBusy:main='OpenAI에서 추천을 기다리고 있어요.' if paid else '내 PC에서 다른 표현을 찾고 있어요.'
            elif active and self.ideaAuto.isChecked() and self.pcTimer.isActive():
                note='입력을 잠시 멈추면 내 PC AI가 문장을 검토해요.'
            elif active and self.ideaGuide==sentence.NO_RULE:
                note='다른 추천 방식도 선택할 수 있어요.' if source==BASIC else '유료 요청을 눌러 예상 비용을 확인하세요.' if paid else '추천 받기를 누르거나 자동을 켜세요.'
        if paid and self.paidConsent and not self.ideaStatus:
            note=f"유료 자동 추천 중  /  최소 {self.ideaOptions['interval']}초 간격  /  하루 US$ {self.ideaOptions['cap']:.2f} 한도"
        self.ideaView.setHtml('<b>'+html.escape(main)+'</b><br><span style="font-size:12px;color:'+tone('#716d65','#b3b1ad')+'">'+html.escape(note)+'</span>')
        self.ideaView.verticalScrollBar().setValue(0)
        self.ideaView.setToolTip('<qt>'+html.escape(main)+'<br>'+html.escape(note)+'</qt>')
        self.fitIdea(self.ideaView.document().size())

    def nextIdea(self):
        self.guide('ideas')
        if self.ideas and self.ideaKey==self.currentIdeaKey():
            self.ideaIndex=(self.ideaIndex+1)%len(self.ideas)
            self.showIdea()
        else:self.refreshIdea()
        self.editor.setFocus()

    def applyIdea(self):
        self.guide('ideas')
        key=self.currentIdeaKey()
        if not key or key!=self.ideaKey or not self.ideas:return self.refreshIdea()
        _,_,offset,text=key
        c=self.editor.textCursor()
        c.setPosition(offset)
        c.setPosition(offset+units(text),QTextCursor.KeepAnchor)
        if c.selectedText()!=text:return self.refreshIdea()
        c.beginEditBlock()
        c.insertText(self.ideas[self.ideaIndex].text)
        c.endEditBlock()
        self.paidTimer.stop();self.paidEdit=None
        self.editor.setTextCursor(c)
        self.editor.setFocus()
        self.refreshIdea()

    def askIdea(self,automatic=False):
        source=self.ideaSource.currentIndex()
        if source==BASIC:return
        if source==PAID:return self.askPaidIdea(automatic)
        self.refreshIdea()
        self.pcTimer.stop()
        key=self.ideaKey
        if not key or self.ideaBusy or key!=self.currentIdeaKey():return
        if self.running:
            self.ideaStatus='진행 중인 AI 보조가 끝난 뒤 다시 눌러 주세요.'
            return self.showIdea()
        session=self.ideaSession
        backend=ai.pc_engine(self.settings,self.mode.currentText())
        settings={k:self.settings[k] for k in ('model','exe','cpu','ollama')}
        settings['engine']=backend
        prompt=sentence.prompt_for(key[-1],*self.ideaContext(key))
        self.ideaBusy=True
        self.sendBtn.setEnabled(False)
        self.ideaStatus=''
        self.showIdea()
        def done(idea,error):
            self.ideaBusy=False
            self.sendBtn.setEnabled(not self.running)
            if session!=self.ideaSession or (automatic and not self.ideaAuto.isChecked()):
                self.refreshIdea();return
            if self.currentIdeaKey()!=key or self.ideaKey!=key:
                self.refreshIdea()
                if self.ideaKey and self.ideaAuto.isChecked() and not self.ideas:self.pcTimer.start()
                return
            if error or not idea:
                self.ideaStatus=error or '내 PC AI가 원문과 같은 문장을 돌려줬어요.'
                if self.ideas:
                    self.ideaStatus+=' 기본 추천을 표시합니다.'
                    self.ideaIndex=0
            else:
                self.ideas=idea+[v for v in self.ideas if v.kind!='내 PC AI' and v.text not in [i.text for i in idea]]
                self.ideaIndex=0
                self.ideaStatus=''
            self.showIdea()
        try:self.worker(lambda:ai.local(prompt,settings,sentence_text=key[-1]),done)
        except RuntimeError:done(None,'추천 작업을 시작하지 못했습니다. 다시 눌러 주세요.')

