"""A non-modal, cursor-linked suggestion strip for the manuscript editor."""
from ui import *
from pathlib import Path
import sentence
import writer_ai as ai

class SentenceBar:
    def buildSentence(self):
        self.ideaKey=None
        self.ideas=[]
        self.ideaIndex=0
        self.ideaBusy=False
        self.ideaStatus=''
        self.ideaTimer=QTimer(self)
        self.ideaTimer.setSingleShot(True)
        self.ideaTimer.setInterval(360)
        self.ideaTimer.timeout.connect(self.refreshIdea)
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
        self.ideaAsk=btn('내 PC AI',self.askIdea,role='flat',tip='내 PC 모델로 이 문장과 앞뒤 문맥만 검토합니다. 유료 API는 사용하지 않습니다.')
        self.ideaApply=btn('적용',self.applyIdea,role='link',tip='현재 문장만 교체  /  Ctrl+Z로 되돌리기')
        self.ideaView=QTextBrowser()
        self.ideaView.setAccessibleName('추천 문장과 추천 이유')
        self.ideaView.setObjectName('ideaText')
        self.ideaView.document().setDocumentMargin(0)
        self.ideaView.setFixedHeight(52)
        self.ideaView.document().documentLayout().documentSizeChanged.connect(self.fitIdea)
        self.ideaView.setFocusPolicy(Qt.NoFocus)
        header=box(iconlabel('editline',14,RUST),label('문장 추천','accent'),self.ideaKind,1,self.ideaNext,self.ideaAsk,self.ideaApply,btn('',self.ideaToggle.toggle,'close',tip='문장 추천 접기  Ctrl+Shift+R'),gap=5)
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
        self.store.put('sentenceBarFocus' if self.full else 'sentenceBar',enabled)
        self.ideaPanel.setVisible(enabled)
        self.refreshIdea()
        self.editor.setFocus()

    def scheduleIdea(self):
        if self.loading or not self.ideaToggle.isChecked():return
        self.ideaApply.setEnabled(False)
        self.ideaTimer.start()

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
            self.ideaKey=key
            self.ideaIndex=0
            self.ideaStatus=''
            self.ideas=[]
            if key:
                before,_=self.ideaContext(key)
                self.ideas=sentence.suggestions(key[-1],before.strip(),self.usable,self.skipdialog)
                self.ideaGuide=sentence.guidance(key[-1],before.strip())
        self.showIdea()

    def showIdea(self):
        active=self.ideaKey is not None
        idea=self.ideas[self.ideaIndex] if self.ideas else None
        self.ideaKind.setVisible(bool(idea))
        self.ideaNext.setVisible(len(self.ideas)>1)
        self.ideaNext.setText(f'다른 표현  {self.ideaIndex+1}/{len(self.ideas)}')
        if self.ideaPanel.width()<490 and len(self.ideas)>1:self.ideaNext.setText(f'다음 {self.ideaIndex+1}/{len(self.ideas)}')
        self.ideaAsk.setEnabled(active and not self.ideaBusy)
        self.ideaAsk.setText('분석 중…' if self.ideaBusy else '내 PC AI')
        self.ideaApply.setEnabled(bool(active and idea))
        if idea:
            self.ideaKind.setText(idea.kind)
            main=idea.text
            note=self.ideaStatus or idea.why
        else:
            if active:main,note=self.ideaGuide
            else:
                main='원고에 문장을 입력하면 이곳에 다른 표현을 제안해요.'
                note='추천은 이 PC에서 처리하며 원문은 직접 적용할 때만 바뀝니다.'
                if self.readonly:main='발행한 원고는 잠겨 있어요.'
                elif self.editor.textCursor().hasSelection():main='다듬고 싶은 문장 안에 커서를 놓아 주세요.'
                elif self.editor.textCursor().block().text().strip():main='한 번에 400자 이내의 문장을 추천해요.'
            if self.ideaStatus:main=self.ideaStatus;note=''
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
        self.editor.setTextCursor(c)
        self.editor.setFocus()
        self.refreshIdea()

    def askIdea(self):
        self.refreshIdea()
        key=self.ideaKey
        if not key or self.ideaBusy or key!=self.currentIdeaKey():return
        if self.running:
            self.ideaStatus='진행 중인 AI 보조가 끝난 뒤 다시 눌러 주세요.'
            return self.showIdea()
        # Explicit allowlist: even with the paid tab selected, never send this to a cloud model.
        backend=ai.OLLAMA if self.mode.currentText()==ai.OLLAMA else ai.LOCAL
        settings={k:self.settings[k] for k in ('model','exe','cpu','ollama')}
        settings['engine']=backend
        if backend==ai.LOCAL and not all(Path(settings[x]).is_file() for x in ('exe','model')):
            self.ideaStatus='AI 설정에서 내 PC 모델을 지정하거나 AI 보조에서 Ollama를 선택하세요.'
            self.showIdea()
            return self.setupLocal()
        prompt=sentence.prompt_for(key[-1],*self.ideaContext(key))
        self.ideaBusy=True
        self.sendBtn.setEnabled(False)
        self.ideaStatus=''
        self.showIdea()
        def done(idea,error):
            self.ideaBusy=False
            self.sendBtn.setEnabled(not self.running)
            if self.currentIdeaKey()!=key or self.ideaKey!=key:
                self.refreshIdea()
                return
            if error or not idea:self.ideaStatus=error or '내 PC AI가 원문과 같은 문장을 돌려줬어요.'
            else:
                self.ideas=idea+[v for v in self.ideas if v.kind!='내 PC AI' and v.text not in [i.text for i in idea]]
                self.ideaIndex=0
                self.ideaStatus=''
            self.showIdea()
        self.worker(lambda:ai.local(prompt,settings,sentence_text=key[-1]),done)

