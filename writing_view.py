"""Page views over one live QTextDocument. Page breaks are layout only."""
from ui import *

MODES=('연속 스크롤','한 쪽 보기','두 쪽 보기')
WIDTHS={'기본':734,'자동':1040,'넓게':1280,'창에 맞춤':0}
SCALES=(80,90,100,110,125,140,150)

class BookPaper(Paper):
    spreadChanged=Signal(int,int,int)
    zoomStep=Signal(int)
    def __init__(self):
        super().__init__()
        self.pages=0
        self.first=0
        self.sheetWidth=self.sheetHeight=1
        self.inset=0
        self.gutter=16
        self.dragAnchor=None
        self.wheelDelta=0
        self._status=None
        self._layingOut=False
        self.blink=QTimer(self)
        self.blink.timeout.connect(self.flash)
        self.caretOn=True
        self.cursorPositionChanged.connect(self.track)
        self.selectionChanged.connect(self.invalidate)
        self.textChanged.connect(self.reflow)
        self.geometryTimer=QTimer(self)
        self.geometryTimer.setSingleShot(True)
        self.geometryTimer.timeout.connect(self.reflow)
    def setPages(self,n):
        if n==self.pages:return
        self.pages=n;self._status=None;self.dragAnchor=None;self.wheelDelta=0
        self.setAcceptDrops(not n)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff if n else Qt.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff if n else Qt.ScrollBarAsNeeded)
        if n:
            self.setLineWrapMode(QTextEdit.FixedPixelWidth)
            self.reflow()
        else:
            self.blink.stop()
            self.setLineWrapMode(QTextEdit.WidgetWidth)
            self.document().setTextWidth(self.viewport().width())
            self.ensureCursorVisible()
        self.viewport().update()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if getattr(self,'pages',0):self.reflow()
    def changeEvent(self,event):
        super().changeEvent(event)
        if getattr(self,'pages',0) and event.type() in (QEvent.FontChange,QEvent.StyleChange):
            self.geometryTimer.start(0)
    def setBody(self,t,pos=0):
        super().setBody(t,pos)
        self.reflow()
    def reflow(self):
        if not self.pages or self._layingOut:return
        self._layingOut=True
        try:
            w=self.viewport().width();h=self.viewport().height()
            self.pageWidth=max(90,(w-(self.pages-1)*self.gutter)//self.pages)
            self.inset=min(42,max(12,self.pageWidth//19),max(8,h//10))
            self.sheetWidth=self.pageWidth-2*self.inset
            self.sheetHeight=max(80,h-24-2*self.inset)
            doc=self.document()
            if self.lineWrapColumnOrWidth()!=self.sheetWidth:self.setLineWrapColumnOrWidth(self.sheetWidth)
            size=QSizeF(self.sheetWidth,self.sheetHeight)
            if doc.pageSize()!=size:doc.setPageSize(size)
        finally:self._layingOut=False
        self.track()
    def absoluteCaret(self):
        return super().cursorRect().translated(self.horizontalScrollBar().value(),self.verticalScrollBar().value())
    def track(self):
        if not self.pages or self._layingOut:return
        total=max(1,self.document().pageCount())
        current=min(total-1,max(0,self.absoluteCaret().center().y()//self.sheetHeight))
        self.first=current//self.pages*self.pages
        status=(self.first,min(total,self.first+self.pages),total)
        if status!=self._status:
            self._status=status;self.spreadChanged.emit(*status)
        self.caretOn=True
        if self.hasFocus() and not self.isReadOnly() and QApplication.cursorFlashTime()>0:
            self.blink.start(max(200,QApplication.cursorFlashTime()//2))
        self.viewport().update()
    def flash(self):
        if not self.hasFocus() or self.isReadOnly() or not self.pages:
            self.blink.stop();return
        self.caretOn=not self.caretOn
        if not self.composing:self.viewport().update(self.visibleCaret().adjusted(-2,-2,2,2))
    def invalidate(self):
        if self.pages:self.viewport().update()
    def setExtraSelections(self,marks):
        super().setExtraSelections(marks);self.invalidate()
    def scrollContentsBy(self,dx,dy):
        if getattr(self,'pages',0):self.viewport().update()
        else:super().scrollContentsBy(dx,dy)
    def visibleCaret(self):
        r=self.absoluteCaret()
        page=r.center().y()//self.sheetHeight
        return r.translated((page-self.first)*(self.pageWidth+self.gutter)+self.inset,self.inset-page*self.sheetHeight)
    def inputMethodQuery(self,query,*args):
        if getattr(self,'pages',0) and query==Qt.ImCursorRectangle:return QRectF(self.visibleCaret())
        return super().inputMethodQuery(query,*args)
    def inputMethodEvent(self,event):
        super().inputMethodEvent(event)
        if self.pages:self.reflow()
    def focusInEvent(self,event):
        super().focusInEvent(event);self.track()
    def focusOutEvent(self,event):
        super().focusOutEvent(event);self.blink.stop();self.invalidate()
    def paintEvent(self,event):
        if not self.pages:return super().paintEvent(event)
        doc=self.document()
        p=QPainter(self.viewport())
        try:
            p.setRenderHint(QPainter.TextAntialiasing)
            p.fillRect(self.viewport().rect(),QColor(tone('#f3f1ed','#191a1d')))
            ctx=QAbstractTextDocumentLayout.PaintContext()
            ctx.palette=self.palette()
            selections=[]
            for mark in self.extraSelections():
                sel=QAbstractTextDocumentLayout.Selection()
                sel.cursor=mark.cursor;sel.format=mark.format
                selections.append(sel)
            c=self.textCursor()
            if c.hasSelection():
                sel=QAbstractTextDocumentLayout.Selection()
                sel.cursor=c
                fmt=QTextCharFormat()
                fmt.setBackground(ctx.palette.highlight());fmt.setForeground(ctx.palette.highlightedText())
                sel.format=fmt;selections.append(sel)
            ctx.selections=selections
            ctx.cursorPosition=-1
            total=doc.pageCount()
            for side in range(self.pages):
                page=self.first+side
                x=side*(self.pageWidth+self.gutter)
                rect=QRect(x,0,self.pageWidth,self.viewport().height())
                p.fillRect(rect,QColor(tone('#fff','#232427')))
                p.setPen(QColor(tone('#dedbd5','#48474b')))
                p.drawRect(rect.adjusted(0,0,-1,-1))
                if page>=total:continue
                y=page*self.sheetHeight
                p.save()
                p.translate(x+self.inset,self.inset-y)
                ctx.clip=QRectF(0,y,self.sheetWidth,self.sheetHeight)
                p.setClipRect(ctx.clip)
                doc.documentLayout().draw(p,ctx)
                if doc.isEmpty() and not self.composing and not page:
                    p.setFont(self.font());p.setPen(ctx.palette.placeholderText().color())
                    m=int(doc.documentMargin())
                    p.drawText(QRect(m,m,self.sheetWidth-2*m,70),Qt.AlignTop|Qt.AlignLeft,self.placeholderText())
                p.restore()
                p.setPen(QColor(tone('#857e73','#aeaaa2')))
                p.setFont(font('Segoe UI',12))
                p.drawText(QRect(x,self.viewport().height()-30,self.pageWidth,22),Qt.AlignCenter,str(page+1))
            if self.hasFocus() and not self.isReadOnly() and (self.caretOn or self.composing):
                p.fillRect(self.visibleCaret(),self.palette().text())
        finally:p.end()
    def pageStart(self,page):
        # Find the actual first cursor position, including wrapped lines, empty
        # paragraphs and UTF-16 surrogate pairs. No text is split or copied.
        d=self.document()
        lo=0;hi=d.characterCount()-1
        c=QTextCursor(d)
        while lo<hi:
            pos=(lo+hi)//2;c.setPosition(pos)
            y=super().cursorRect(c).center().y()+self.verticalScrollBar().value()
            if y<page*self.sheetHeight:lo=pos+1
            else:hi=pos
        return lo
    def cursorForPosition(self,pt):
        if not self.pages:return super().cursorForPosition(pt)
        page=self.first+int(self.pages==2 and pt.x()>=self.pageWidth+self.gutter//2)
        c=self.textCursor()
        if page>=self.document().pageCount():
            c.movePosition(QTextCursor.End);return c
        x=max(1,min(self.sheetWidth-1,pt.x()-self.inset-(page-self.first)*(self.pageWidth+self.gutter)))
        y=max(1,min(self.sheetHeight-1,pt.y()-self.inset))+page*self.sheetHeight
        i=self.document().documentLayout().hitTest(QPointF(x,y),Qt.FuzzyHit)
        c.setPosition(max(0,min(i,self.document().characterCount()-1)))
        target=(super().cursorRect(c).center().y()+self.verticalScrollBar().value())//self.sheetHeight
        if target<page:c.setPosition(self.pageStart(page))
        if target>page:
            c.setPosition(self.pageStart(page+1));c.movePosition(QTextCursor.PreviousCharacter)
        return c
    def mousePressEvent(self,e):
        if not self.pages or e.button()!=Qt.LeftButton:return super().mousePressEvent(e)
        if self.composing:QApplication.inputMethod().commit()
        c=self.textCursor()
        self.dragAnchor=c.anchor() if e.modifiers()&Qt.ShiftModifier else None
        self.pick(e.position().toPoint());self.dragAnchor=self.textCursor().anchor();e.accept()
    def pick(self,pos):
        c=self.cursorForPosition(pos)
        if self.dragAnchor is not None:
            end=c.position();c.setPosition(self.dragAnchor);c.setPosition(end,QTextCursor.KeepAnchor)
        self.setTextCursor(c);self.track()
    def mouseMoveEvent(self,e):
        if not self.pages:return super().mouseMoveEvent(e)
        if self.dragAnchor is not None and e.buttons()&Qt.LeftButton:self.pick(e.position().toPoint())
        e.accept()
    def mouseReleaseEvent(self,e):
        if not self.pages or e.button()!=Qt.LeftButton:return super().mouseReleaseEvent(e)
        self.dragAnchor=None;e.accept()
    def mouseDoubleClickEvent(self,e):
        if not self.pages:return super().mouseDoubleClickEvent(e)
        c=self.cursorForPosition(e.position().toPoint());c.select(QTextCursor.WordUnderCursor)
        self.setTextCursor(c);self.dragAnchor=None;e.accept()
    def turn(self,step,extend=False):
        if not self.pages:return
        if self.composing:
            QApplication.inputMethod().commit()
            if self.composing:return
        target=self.first+step*self.pages
        if target<0 or target>=self.document().pageCount():return
        c=self.textCursor();c.setPosition(self.pageStart(target),QTextCursor.KeepAnchor if extend else QTextCursor.MoveAnchor)
        self.setTextCursor(c);self.setFocus();self.track()
    def keyPressEvent(self,e):
        if self.pages and e.key() in (Qt.Key_PageUp,Qt.Key_PageDown):
            self.turn(1 if e.key()==Qt.Key_PageDown else -1,bool(e.modifiers()&Qt.ShiftModifier))
            e.accept();return
        super().keyPressEvent(e)
    def wheelEvent(self,e):
        zoom=bool(e.modifiers()&Qt.ControlModifier)
        if not self.pages and not zoom:return super().wheelEvent(e)
        self.wheelDelta+=e.angleDelta().y() or e.pixelDelta().y()
        if abs(self.wheelDelta)>=120:
            step=1 if self.wheelDelta>0 else -1
            self.wheelDelta=0
            if zoom:self.zoomStep.emit(step)
            else:self.turn(-step)
        e.accept()

class ViewOptions:
    def initView(self):
        self.uiPercent=self.store.option('uiPercent',100)
        if self.uiPercent not in SCALES:self.uiPercent=100
        self.writingWidth=self.store.option('writingWidth','기본')
        if self.writingWidth not in WIDTHS:self.writingWidth='기본'
        self.pageMode=self.store.option('pageMode',0)
        if self.pageMode not in (0,1,2):self.pageMode=0
        self.viewBtn=btn('보기',role='outline',tip='보기 설정 / 페이지, 집필 폭, 화면 배율과 창 크기')
        self.viewMenu=QMenu(self.viewBtn)
        self.viewBtn.setMenu(self.viewMenu)
        self.viewMenu.aboutToShow.connect(self.fillViewMenu)
        self.pageBack=btn('‹  이전',lambda:self.editor.turn(-1),role='link',tip='이전 화면  Page Up')
        self.pageNext=btn('다음  ›',lambda:self.editor.turn(1),role='link',tip='다음 화면  Page Down')
        self.pageStatus=label('','section')
        self.pageBar=panel(box(1,self.pageBack,self.pageStatus,self.pageNext,1,gap=15))
        self.editor.spreadChanged.connect(self.pageInfo)
        self.editor.zoomStep.connect(self.stepZoom)
        for seq,delta in [('Ctrl++',1),('Ctrl+=',1),('Ctrl+-',-1),('Ctrl+0',0)]:
            shortcut(self,seq,lambda n=delta:self.stepZoom(n))
        shortcut(self,'F8',lambda:self.choosePages((self.pageMode+1)%3))
        self.pageBar.setVisible(bool(self.pageMode))
        self.editor.setPages(self.pageMode)
        self.viewCaption()
    def viewCaption(self):
        mode=('보기','한 쪽 보기','두 쪽 보기')[self.pageMode]
        self.viewBtn.setText(f'{mode}  {self.uiPercent}%')
    def fillViewMenu(self):
        menu=self.viewMenu;menu.clear()
        def option(owner,caption,checked,fn,value):
            act=owner.addAction(caption)
            act.setCheckable(True);act.setChecked(checked)
            act.triggered.connect(lambda _=False:fn(value))
        for i,t in enumerate(MODES):option(menu,t+('\tF8' if i==(self.pageMode+1)%3 else ''),i==self.pageMode,self.choosePages,i)
        menu.addSeparator()
        widths=menu.addMenu('집필 폭    '+self.writingWidth)
        for name in WIDTHS:option(widths,name,name==self.writingWidth,self.chooseWidth,name)
        scales=menu.addMenu('UI 배율    '+str(self.uiPercent)+'%')
        for n in SCALES:option(scales,str(n)+'%',n==self.uiPercent,self.chooseScale,n)
        fonts=menu.addMenu('본문 글꼴')
        for name in self.faceMap:option(fonts,name,name==self.faces.currentText(),self.faces.setCurrentText,name)
        sizes=menu.addMenu('본문 크기')
        for n in sorted({14,15,16,17,18,19,20,22,24,26,28,30,32,34,36,self.textSize.value()}):
            option(sizes,f'{n} px',n==self.textSize.value(),self.textSize.setValue,n)
        windows=menu.addMenu('창 크기')
        for value in ['최대화','1030 × 670','1280 × 720','1440 × 900','1600 × 900','1920 × 1080']:
            act=windows.addAction(value)
            act.triggered.connect(lambda _=False,v=value:self.chooseWindow(v))
        menu.addSeparator()
        menu.addAction('확대\tCtrl + +',lambda:self.stepZoom(1))
        menu.addAction('축소\tCtrl + −',lambda:self.stepZoom(-1))
        menu.addAction('기본 배율\tCtrl + 0',lambda:self.stepZoom(0))
    def chooseWindow(self,value):
        if value=='최대화':self.showMaximized();return
        w,h=map(int,value.split(' × '))
        screen=self.screen().availableGeometry()
        self.showNormal()
        frame=self.windowHandle().frameMargins()
        self.resize(min(w,screen.width()-frame.left()-frame.right()),min(h,screen.height()-frame.top()-frame.bottom()))
        self.move(screen.center()-QPoint(self.frameGeometry().width()//2,self.frameGeometry().height()//2))
    def pageInfo(self,first,last,total):
        shown=str(first+1) if last==first+1 else f'{first+1}–{last}'
        self.pageStatus.setText(f'{shown} / {total}쪽')
        self.pageBack.setEnabled(first>0);self.pageNext.setEnabled(last<total)
    def choosePages(self,mode):
        self.pageMode=mode
        self.store.put('pageMode',mode)
        self.pageBar.setVisible(bool(mode))
        self.editor.setPages(mode)
        self.viewCaption();self.layoutPanes();self.editor.setFocus()
    def chooseWidth(self,width):
        self.writingWidth=width;self.store.put('writingWidth',width);self.layoutPanes()
    def stepZoom(self,step):
        i=SCALES.index(self.uiPercent)
        self.chooseScale(SCALES[min(len(SCALES)-1,max(0,i+step))] if step else 100)
    def chooseScale(self,n):
        if self.uiPercent==n:return
        self.uiPercent=n
        self.store.put('uiPercent',n)
        apply_theme(isDark(),n)
        self.viewCaption();self.scaleControls()
        self.setFontStyle()
        self.layoutPanes()
        self.chapters.doItemsLayout()
        self.editor.reflow()
    def scaleControls(self):
        f=self.uiPercent/100
        left=max(round(212*f),self.brandPane.minimumSizeHint().width())
        right=max(round(282*f),self.actionPane.minimumSizeHint().width())
        self.brandPane.setFixedWidth(left);self.actionPane.setFixedWidth(right)
        self.left.setFixedWidth(left);self.right.setFixedWidth(right)
        self.toolTop.setFixedHeight(max(40,round(45*f)))
        self.stage.setFixedWidth(max(62,round(62*f)))
        self.textSize.setFixedWidth(max(53,round(53*f)))
        self.title.setFixedHeight(max(37,round(41*f)))
        self.bookBtn.setFixedWidth(round(132*f))
        self.ideaSource.setFixedWidth(max(99,round(106*f)))
        self.cloudMode.setFixedHeight(max(25,round(25*f)))
    def fitWritingHeader(self):
        # Reserve the full status and sync button, including the icon and padding.
        # The stage has a fixed width. All other captions can change during editing.
        required=self.episode.sizeHint().width()+1+self.stage.width()+self.viewBtn.sizeHint().width()
        badge=self.cloudBadge
        required+=badge.sizeHint().width()
        sync=not self.cloudNow.isHidden()
        if sync:
            # Reserve room for the normal sync cycle before the first timestamp
            # arrives, so typing and automatic uploads don't move the manuscript.
            fm=badge.fontMetrics()
            reserve=fm.horizontalAdvance('Drive 전송 대기 00:00:00')
            required+=max(0,reserve-fm.horizontalAdvance(badge.text()))+self.cloudNow.sizeHint().width()
        room=self.headerWidth-required
        gap=min(9,room//(5 if sync else 4))
        wrap=gap<5
        self.writingHeader.setDirection(QBoxLayout.TopToBottom if wrap else QBoxLayout.LeftToRight)
        self.writingHeader.setSpacing(3 if wrap else gap)
        self.episodeBar.setSpacing(9 if wrap else gap)
        self.driveBar.setSpacing(9 if wrap else gap)
    def viewLayout(self):
        f=self.uiPercent/100
        left=self.leftOpen and not self.full
        right=self.rightOpen and not self.full
        # At large zoom leave enough space for the editor. Respect the most
        # recently opened pane and restore the other when space returns.
        if left and right and self.width()<round(994*f):
            if getattr(self,'recentPane','right')=='left':right=False
            else:left=False
        self.left.setVisible(left);self.right.setVisible(right)
        width=self.width()-self.left.width()*left-self.right.width()*right
        available=self.width()-self.brandPane.width()-self.actionPane.width()
        compact=available<round(525*f)+max(0,round(148*(1-f)))
        narrow=available<round(655*f)
        for b,t in [(self.previousBtn,'이전 화'),(self.memoBtn,'메모'),(self.findBtn,'찾기'),(self.ideaToggle,'문장 추천')]:
            b.setText('' if compact else t)
        self.faces.setFixedWidth(max(85,round((90 if narrow else 117)*f)))
        self.faces.setVisible(available>=max(370,round(350*f)))
        self.textSize.setVisible(available>=max(303,round(282*f)))
        self.ideaHeading.setVisible(width>=round(630*f))
        if width<round(695*f):self.ideaKind.hide()
        self.excl.setVisible(width>=575*f or not self.editor.textCursor().hasSelection())
        self.bar.setFixedWidth(44 if width<630*f else 78)
        self.bar.setVisible(width>=490*f)
        target=WIDTHS[self.writingWidth]
        if self.pageMode==2 and target:target=1500 if self.writingWidth=='자동' else target*2+16
        space=max(24 if width<620*f else 48,width-round(target*f) if target else 0)
        self.article.setContentsMargins(space//2,15 if self.height()<740 else 22,space-space//2,10)
        self.headerWidth=width-space
        self.fitWritingHeader()
        self.toolbar.setVisible(not self.full)
        self.exitFocus.setVisible(self.full)
