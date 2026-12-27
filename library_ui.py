from ui import *
from studio_widgets import compare
from forest import *
import korean as ko

def coverCopy(path):
    # Decode only raster formats. Keep an independent, bounded copy without file metadata.
    reader=QImageReader(path)
    reader.setAutoTransform(True)
    size=reader.size()
    if bytes(reader.format()).lower() not in (b'jpg',b'jpeg',b'png',b'webp') or size.isEmpty():
        raise ValueError('JPG, PNG 또는 WebP 이미지를 선택하세요.')
    if size.width()*size.height()>40000000 or max(size.width(),size.height())>20000:
        raise ValueError('표지 크기를 4천만 화소 이하, 긴 변 20,000픽셀 이하로 줄여 주세요.')
    if max(size.width(),size.height())>1440:
        reader.setScaledSize(size.scaled(1440,1440,Qt.KeepAspectRatio))
    image=reader.read()
    if image.isNull():raise ValueError('이미지를 읽을 수 없습니다. 다른 파일을 선택하세요.')
    clean=QImage(image.size(),QImage.Format_RGBA8888)
    clean.fill(Qt.transparent)
    painter=QPainter(clean);painter.drawImage(0,0,image);painter.end()
    buffer=QBuffer();buffer.open(QIODevice.WriteOnly)
    if not clean.save(buffer,'PNG'):raise ValueError('표지 사본을 만들지 못했습니다.')
    return bytes(buffer.data())

def profilePixmap(data):
    if not data:return bookCover()
    pm=QPixmap()
    if pm.loadFromData(data,'PNG'):return pm
    return bookCover()

class LibraryUI:
    def refreshProfile(self,reload=True):
        prefix='예시 / ' if self.bid==self.store.option('sample') else '총 '
        self.info.setText(f'{prefix}{len(self.eps)}화')
        if not reload:return
        profile=self.store.profile(self.bid)
        self.coverBtn.setIcon(QIcon(profilePixmap(profile['cover'])))
        site=profile['platform']
        self.platform.setText(self.platform.fontMetrics().elidedText(site,Qt.ElideRight,130))
        self.platform.setToolTip(html.escape(site));self.platform.setVisible(bool(site))

    def bookProfile(self):
        if not self.flush():return
        self.guide('bookProfile')
        bid=self.bid
        original=self.store.book(bid)['title']
        p=self.store.profile(bid)
        d,l=dialog(self,'작품 정보',620,536)
        preview=label();preview.setFixedSize(152,200);preview.setAlignment(Qt.AlignCenter)
        preview.setObjectName('coverPreview')
        def paintCover():
            pm=profilePixmap(p['cover']) if p['cover'] else bookCover(4)
            pm.setDevicePixelRatio(1)
            preview.setPixmap(pm.scaled(preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
            remove.setEnabled(bool(p['cover']))
            change.setText('표지 변경' if p['cover'] else '표지 선택')
        def selectCover():
            path,_=QFileDialog.getOpenFileName(d,'작품 표지 선택','','표지 이미지 (*.jpg *.jpeg *.png *.webp)')
            if not path:return
            try:p['cover']=coverCopy(path)
            except (ValueError,OSError) as ex:return msg(d,str(ex))
            paintCover()
        def resetCover():
            p['cover']=None;paintCover()
        change=btn('표지 선택',selectCover,role='outline');change.setFixedWidth(152)
        remove=btn('기본 표지로',resetCover,role='link')
        paintCover()
        coverColumn=col(preview,change,remove,label('JPG, PNG, WebP','muted'),1,gap=8)
        title=field(original,'작품 제목');title.setObjectName('profileTitle')
        author=field(p['author'],'필명');genre=field(p['genre'],'예시  현대 판타지')
        platform=field(p['platform'],'여러 곳은 쉼표로 구분하세요')
        synopsis=area(p['synopsis'],'작품의 줄거리나 소개 문구',72)
        memo=area(p['memo'],'연재 일정, 계약 관련 메모 등',85)
        inputs=dict(author=author,genre=genre,platform=platform,synopsis=synopsis,memo=memo)
        for key,widget in inputs.items():widget.setObjectName('profile_'+key)
        def group(name,widget):
            widget.setAccessibleName(name)
            return col(label(name,'section'),widget,gap=4)
        form=col(group('작품 제목',title),box(group('작가명',author),group('장르',genre),gap=10),
                 group('연재처',platform),group('작품 소개',synopsis),group('작가 메모',memo),gap=10)
        l.addLayout(box(coverColumn,form,gap=20),1)
        l.addWidget(sep())
        def save():
            if self.bid!=bid:return msg(d,'현재 작품이 바뀌어 저장하지 않았습니다.')
            if not self.flush():return
            for key,widget in inputs.items():
                p[key]=widget.text().strip() if isinstance(widget,QLineEdit) else widget.toPlainText()
            try:self.store.saveProfile(bid,original,title.text(),p)
            except ValueError as ex:return msg(d,str(ex))
            except (sqlite3.Error,OSError):return msg(d,'저장하지 못했습니다. 디스크 공간과 서재 권한을 확인하세요.')
            self.book=self.store.book(bid)
            self.loadGoals();self.refreshProfile()
            if original!=self.book['title']:self.cloud.edited()
            d.accept()
        l.addLayout(box(label('제목 외 정보는 PC 서재와 백업에만 저장됩니다.','muted'),1,
                        btn('취소',d.reject,role='outline'),btn('저장',save,role='primary')))
        d.exec()

    def newBook(self):
        self.startNovel(False)
    def startNovel(self,welcome):
        d,l=dialog(self,'작가를 위한 웹소설 집필실' if welcome else '새 소설 쓰기',474)
        if welcome:
            d.setObjectName('firstUse')
            l.itemAt(0).widget().hide()
            l.addLayout(box(iconlabel('logo',30),label('스토리닷','heading'),1,label(STUDIO,'muted')))
            l.addWidget(label('어떤 소설을 쓰시겠어요?','brand'))
            l.addWidget(label('회차별로 원고를 쓰고, 등장인물과 복선을 한곳에서 관리하세요.','',True))
            l.addWidget(sep())
        title=field('','소설 제목을 입력하세요')
        title.setAccessibleName('소설 제목');title.setMinimumHeight(32)
        l.addWidget(label('소설 제목','bold'))
        l.addWidget(title)
        hint=label('제목을 입력하면 빈 1화로 시작합니다. 제목은 나중에 바꿀 수 있습니다.','muted',True)
        l.addWidget(hint)
        create=btn('새 소설 쓰기',role='create')
        create.setDefault(True)
        def save():
            name=title.text().strip()
            if not name:
                hint.setText('소설 제목을 먼저 입력해 주세요.');title.setFocus();return
            if not self.flush():return
            try:ep=self.store.newbook(name)
            except (OSError,sqlite3.Error):
                msg(d,'새 소설을 만들지 못했습니다. 저장 공간과 서재 쓰기 권한을 확인하세요.');return
            d.accept();self.loadSaved(ep);self.editor.setFocus()
        create.clicked.connect(save)
        if welcome:
            l.addWidget(create)
            l.addWidget(btn('예시 소설 둘러보기' if self.bid==self.store.option('sample') else '현재 작품으로 돌아가기',d.reject,role='outline'))
            l.addWidget(sep())
            disable=QCheckBox('첫 사용 안내 끄기')
            l.addLayout(box(disable,1,label('더보기에서 다시 켤 수 있습니다.','muted')))
        else:l.addLayout(box(1,btn('취소',d.reject,role='outline'),create))
        title.setFocus()
        # The dialog is deleted after exec, so capture the preference on close.
        disabled=[]
        if welcome:d.finished.connect(lambda *_:disabled.append(disable.isChecked()))
        d.exec()
        return bool(disabled and disabled[0])
    def booksMenu(self):
        self.guide('booksMenu')
        m=QMenu(self)
        for b in self.store.all('select * from books order by id desc'):
            a=m.addAction(b['title'].replace('&','&&'));a.setCheckable(True);a.setChecked(b['id']==self.bid)
            a.triggered.connect(lambda _,i=b['id']:self.resume(i))
        m.addSeparator();m.addAction('새 소설 쓰기    Ctrl+Shift+N',self.newBook);m.addAction('작품 정보',self.bookProfile);m.addAction('집필 목표와 연재 설정',self.bookSettings)
        anchor=self.sender() if isinstance(self.sender(),QPushButton) else self.bookBtn
        if not anchor.isVisible():anchor=self.leftSwitch
        m.exec(anchor.mapToGlobal(QPoint(0,anchor.height())))
    def resume(self,b):
        ep=self.store.option('resume'+str(b))
        if not ep:ep=self.store.episodes(b)[-1]['id']
        self.openEp(ep)
    def moveEp(self,delta):
        self.guide('moveEp')
        if not self.flush():return
        if self.store.move(self.eid,delta):
            self.cloud.edited()
            self.openEp(self.eid)
    def bookSettings(self):
        self.guide('bookSettings')
        if not self.flush():return
        b=self.book
        d,l=dialog(self,'집필 목표와 연재 설정',500)
        title=field(b['title'],'작품 제목')
        l.addLayout(box(label('작품 제목','section'),(title,1),gap=14))
        l.addWidget(sep())
        fields={};progress={}
        def addGoal(key,name,value,maximum,step):
            control=QSpinBox();control.setObjectName('amount')
            control.setRange(1 if key=='episode' else 0,maximum)
            control.setGroupSeparatorShown(True);control.setSingleStep(step)
            control.setAlignment(Qt.AlignRight);control.setFixedWidth(148)
            control.setSuffix(' 자');control.setValue(value);control.setAccessibleName(name)
            if key!='episode':control.setSpecialValueText('사용 안 함')
            fields[key]=control;progress[key]=label('','muted')
            l.addLayout(box(label(name,'bold'),1,progress[key],control,gap=12))
        addGoal('episode','회차당 목표',b['goal'],1000000,100)
        addGoal('manuscript','작품 전체',self.targets['manuscript'],99999999,10000)
        spaces=QCheckBox('공백 포함');spaces.setChecked(b['include'])
        lines=QCheckBox('줄바꿈 포함');lines.setChecked(b['nl'])
        l.addLayout(box(label('회차와 전체 분량 기준','section'),1,spaces,lines,gap=12))
        l.addWidget(sep())
        addGoal('daily','하루 목표',self.targets['daily'],99999999,100)
        addGoal('weekly','주간 목표',self.targets['weekly'],99999999,1000)
        l.addWidget(label('하루와 주간은 이 작품에서 늘어난 본문 글자 수로 계산합니다.\n공백 포함, 줄바꿈 제외이며 매주 월요일에 새로 시작합니다.','muted',True))
        l.addWidget(label('회차당 목표 외에는 0을 입력하면 목표를 끕니다.','muted'))
        l.addWidget(sep())
        l.addWidget(label('연재 요일    /    비축분 소진일 계산에 사용','section'))
        days=[QCheckBox(x) for x in '월화수목금토일']
        for i,ch in enumerate(days):ch.setChecked(str(i) in b['days'])
        l.addLayout(box(*days))
        controls=endrow(d,'저장');l.addLayout(controls)
        ok=controls.itemAt(controls.count()-1).widget()
        title.textChanged.connect(lambda s:ok.setEnabled(bool(s.strip())))
        values=dict(self.pace)
        def preview():
            for key,widget in fields.items():
                value=values[key];total=widget.value()
                state='  /  '+('달성' if value>=total else f'{max(0,value)*100//total}%') if total else ''
                progress[key].setText(f'{value:,}자'+state)
        def recount():
            lines.setEnabled(spaces.isChecked())
            def size(ep):return count(ep['body'],spaces.isChecked(),lines.isChecked())
            values.update(episode=size(self.ep),manuscript=sum(size(r) for r in self.eps))
            preview()
        spaces.toggled.connect(recount);lines.toggled.connect(recount)
        for widget in fields.values():widget.valueChanged.connect(preview)
        recount()
        if not d.exec() or not title.text().strip() or not self.flush():return
        selected=''.join(str(i) for i,c in enumerate(days) if c.isChecked())
        self.store.setTargets(self.bid,title.text(),fields['episode'].value(),spaces.isChecked(),lines.isChecked(),
                              selected,fields['daily'].value(),fields['weekly'].value(),fields['manuscript'].value())
        # Refresh metadata in place so changing a goal never resets the editor's undo stack.
        self.book=self.store.book(self.bid)
        if any(self.book[k]!=b[k] for k in ('title','goal')):self.cloud.edited()
        self.loadGoals()
        for row,r in enumerate(self.eps):self.updateItem(self.chapters.item(row),r)
        self.stats();self.counts();self.caretChanged()
        self.editor.setFocus()
    def addEp(self):
        self.guide('addEp')
        if self.flush():
            ep=self.store.newep(self.bid)
            self.cloud.edited()
            self.openEp(ep);self.title.setFocus()
    def importText(self):
        self.guide('importText')
        paths,_=QFileDialog.getOpenFileNames(self,'파일마다 새 회차로 가져오기','','원고 (*.txt *.md *.docx *.hwpx)')
        if not paths or not self.flush():return
        if any(Path(f).suffix.lower()=='.hwpx' for f in paths) and not ask(self,'HWPX 본문만 가져옵니다. 표, 그림, 각주, 변경 추적과 서식은 누락되거나 섞일 수 있습니다. 계속할까요?'):return
        try:
            docs=[(Path(f).stem,read_file(f)) for f in paths]
            for t,v in docs:
                x=self.store.newep(self.bid,t,v)
                self.cloud.edited()
            self.openEp(x)
        except Exception as e:msg(self,'가져오기 실패\n'+str(e))
    def export(self):
        self.guide('export')
        if not self.flush():return
        d,l=dialog(self,'원고 내보내기',610,585)
        scope=combo(['현재 회차','작품 전체']);scope.setMinimumWidth(123)
        head=QCheckBox('화수와 제목 포함')
        fmt=combo(['TXT','DOCX','클립보드']);fmt.setMinimumWidth(118)
        l.addLayout(box(scope,head,1,fmt))
        view=area();view.setReadOnly(True);hint=label('','muted',True)
        l.addWidget(view);l.addWidget(hint)
        def refresh(*a):
            eps=self.store.episodes(self.bid) if scope.currentIndex() else [self.store.ep(self.eid)]
            doc='\n\n'.join((str(e['pos'])+'화 '+e['title']+'\n\n' if head.isChecked() else '')+e['body'] for e in eps)
            view.setPlainText(doc)
            hint.setText(f"미리보기    {count(doc,True,self.book['nl']):,}자    공백 제외 {count(doc,False,self.book['nl']):,}자    /    작가 메모와 설정은 제외됩니다.")
        scope.currentIndexChanged.connect(refresh);head.toggled.connect(refresh);refresh()
        l.addLayout(endrow(d,'내보내기',btn('게시 전 점검',lambda:self.launchTool(self.publication)),btn('묶음 내보내기',lambda:self.launchTool(self.rangeExport))))
        if not d.exec():return
        text=view.toPlainText()
        if fmt.currentIndex()==2:QApplication.clipboard().setText(text);return self.note('원고를 복사했습니다.')
        ext=fmt.currentText().lower()
        name=regex.sub(r'[/\\:*?"<>|]','_',self.book['title'])+('' if scope.currentIndex() else '-'+str(self.ep['pos'])+'화')
        path,_=QFileDialog.getSaveFileName(self,'원고 내보내기',name+'.'+ext,f'{ext.upper()} (*.{ext})')
        if path:
            try:
                if ext=='docx':write_docx(path,text)
                else:atomic(path,text.encode('utf-8-sig'))
                self.note('원고를 내보냈습니다.')
            except Exception as e:msg(self,str(e))

    def restoreCopy(self):
        self.guide('restoreCopy')
        if not self.flush():return
        path,_=QFileDialog.getOpenFileName(self,'백업에서 작품을 사본으로 복원',str(self.store.home/'backups'),'스토리닷 백업 (*.zip *.sqlite3)')
        if not path:return
        try:
            options=self.store.import_book(path)
            choices={f"{i}   {v}":i for i,v in options.items()}
            pick,ok=QInputDialog.getItem(self,'복원할 작품 선택','새 작품으로 복원합니다. 자동 교체 규칙은 검토용으로 가져옵니다.',list(choices),0,False)
            if ok:self.openEp(self.store.import_book(path,choices[pick]))
        except Exception as e:msg(self,'백업에서 작품을 가져오지 못했습니다.\n'+str(e))
    def copyLore(self):
        books={f"{b['id']}   {b['title']}":b['id'] for b in self.store.all('select id,title from books where id<>?',self.bid)}
        if not books:return msg(self,'다른 작품에 설정을 등록한 뒤 이용하세요.')
        pick,ok=QInputDialog.getItem(self,'다른 작품에서 설정 가져오기','설정을 가져올 작품',list(books),0,False)
        if not ok:return
        d,l=dialog(self,'기록을 선택해 복사',530,470)
        l.addWidget(label('원작의 회차와는 연결되지 않습니다. 적용 시점과 근거는 이 작품에서 다시 정하세요.','muted',True))
        ls=QListWidget();l.addWidget(ls)
        for c in self.store.cards(books[pick]):
            if c['kind']=='사전' or c['status']=='보관':continue
            line=item(ls,f"{c['kind']}   {c['name']}   /   {c['detail'][:24]}",c);line.setCheckState(Qt.Unchecked)
        l.addLayout(endrow(d,'선택 복사'))
        if d.exec():
            for i in range(ls.count()):
                if ls.item(i).checkState()==Qt.Checked:
                    c=ls.item(i).data(Qt.UserRole)
                    self.store.card(self.bid,{k:c[k] for k in ['kind','name','aliases','detail','status','folder','known']})
            self.reindex()

    def history(self):
        self.guide('history')
        if not self.flush():return
        d,l=dialog(self,'이전 원고',820,575);ls=QListWidget();ls.setFixedWidth(235)
        content=area();content.setReadOnly(True)
        def fill():
            ls.clear()
            for r in self.store.all('select * from history where ep=? order by id desc',self.eid):
                item(ls,r['stamp']+'\n'+r['label']+f"   /   {count(r['body']):,}자",r)
            ls.setCurrentRow(0)
        def snap():
            if self.flush():self.store.snap(self.eid,'직접 저장');fill()
        ls.currentRowChanged.connect(lambda *_:content.setPlainText((data(ls) or {}).get('body','아직 이전 원고가 없습니다.')))
        fill();l.addLayout(box(ls,content));l.addLayout(endrow(d,'이 판본 복원',btn('현재 판본 저장',snap,'clock'),btn('문단 비교',lambda:compare(self,data(ls)['body'],apply=d.reject) if data(ls) else None,role='outline')))
        if d.exec() and data(ls):
            if self.readonly:return msg(self,'발행본을 퇴고 상태로 전환한 뒤 복원하세요.')
            if not ask(self,'현재 원고를 별도로 보관하고 선택한 원고와 메모를 복원할까요?'):return
            r=data(ls)
            if not self.flush():return
            self.store.snap(self.eid,'복원 직전')
            changed=any(self.ep[k]!=r[k] for k in ('title','body'))
            try:self.store.save(self.eid,r['title'],r['body'],r['memo'],0)
            except Exception as ex:return msg(self,'복원 실패\n'+str(ex))
            self.loadSaved(self.eid)
            if changed:self.cloud.edited()
            if any(self.ep[k]!=r[k] for k in ('title','body','memo')):msg(self,'복원한 내용이 일치하지 않습니다. 이전 원고를 확인하세요.')
    def backup(self):
        self.guide('backup')
        if not self.flush():return
        path,fmt=QFileDialog.getSaveFileName(self,'모든 작품과 설정 백업','스토리닷-'+now()[:19].replace(':','-'),'압축 백업 (*.zip);;기존 형식 (*.sqlite3)')
        if not path:return
        if not Path(path).suffix:path+='.sqlite3' if 'sqlite3' in fmt else '.zip'
        if Path(path).suffix.lower() not in ('.sqlite3','.zip'):return msg(self,'파일 이름 끝에 .zip 또는 .sqlite3를 사용하세요.')
        if Path(path).exists():return msg(self,'기존 백업은 보존합니다. 다른 파일 이름으로 다시 저장하세요.')
        try:self.store.backup(path);msg(self,'백업 검증을 마쳤습니다. 원고와 설정이 포함된 파일이므로 안전하게 보관하세요.')
        except Exception as exc:msg(self,str(exc))
    def searchWork(self,initial=''):
        self.guide('searchWork')
        if not self.flush():return
        d,l=dialog(self,'작품 전체 찾기',760,550);query=field(initial,'원고, 제목, 메모, 인물과 설정 검색');res=QListWidget()
        l.addWidget(query);l.addWidget(res)
        eps=self.store.episodes(self.bid)
        def run(*a):
            res.clear();s=query.text().strip()
            if not s:return
            for r in eps:
                for key in ('title','body','memo'):
                    for m in regex.finditer(regex.escape(s),r[key],regex.I):
                        excerpt=r[key][max(0,m.start()-22):m.end()+45].replace('\n',' ')
                        item(res,f"{r['pos']}화   {r['title']}   /   {excerpt}",(r['id'],key,m.start(),m.end()))
            for r in self.cards:
                if s.lower() in ' '.join(str(v) for v in r.values()).lower():item(res,r['kind']+'    '+r['name'],(r,'card',0,0))
            res.setCurrentRow(0)
        query.textChanged.connect(run);res.itemDoubleClicked.connect(lambda *a:d.accept());query.returnPressed.connect(d.accept);run()
        def side():
            entry=data(res)
            if entry and entry[1] in ('body','title'):
                d.reject();e,key,i,j=entry;self.pinPreview.setChecked(True)
                self.preview(e,self.store.ep(e)['body'][i:j] if key=='body' else '',i)
            else:msg(d,'회차 본문이나 제목을 선택하세요.')
        l.addLayout(endrow(d,'결과 열기',btn('옆에 고정',side,role='outline')));query.setFocus()
        if d.exec() and data(res):
            e,key,i,j=data(res)
            if key=='card':return self.cardEdit(e)
            if e!=self.eid:self.openEp(e)
            if e!=self.eid:return
            if key=='body':self.select(i,j)
            if key=='memo':self.memoDialog()
    def memoDialog(self):
        self.guide('memoDialog')
        d,l=dialog(self,'이번 화 메모',490,360)
        t=area(self.ep['memo'],'다음 장면의 아이디어나 잊지 말아야 할 내용을 적어 두세요.')
        t.setReadOnly(self.readonly);l.addWidget(t);l.addLayout(endrow(d,'닫기' if self.readonly else '저장'))
        if d.exec() and not self.readonly:self.ep['memo']=t.toPlainText();self.flush();self.drawCards()
    def moveMemo(self,c,restore=False):
        if not c or c['kind']!='메모' or c['book']!=self.bid:return False
        if not restore and not ask(self,f"‘{c['name']}’ 메모를 삭제할까요?\n작품 설정 → 전체 → 삭제한 메모에서 복원할 수 있습니다."):return False
        try:changed=self.store.moveMemo(self.bid,c['id'],restore)
        except sqlite3.Error:
            msg(self,'메모를 변경하지 못했습니다. 서재 저장 상태를 확인하세요.');return False
        self.reindex()
        self.note(('메모 복원됨' if restore else '메모 삭제됨 / 전체에서 복원 가능') if changed else '메모 목록을 새로 고쳤습니다.')
        return changed
    def organizeMemos(self):
        from memo_organizer import organize
        organize(self)
    def cardEdit(self,c=None,kind='인물',name='',detail='',change=False):
        self.guide('cardEdit')
        if not self.flush():return
        c=c or {};quote=self.editor.textCursor().selectedText().replace('\u2029','\n')
        d,l=dialog(self,'설정 변경 기록' if change else '설정 편집' if c else '메모 추가' if kind=='메모' else '새 기록',565)
        form=QFormLayout();form.setHorizontalSpacing(16);form.setVerticalSpacing(9);l.addLayout(form)
        types=combo(KINDS);choose(types,c.get('kind',kind))
        title=field(c.get('name',name),'이름 또는 항목 제목');form.addRow('분류',types);form.addRow('이름',title)
        alias=field(c.get('aliases',''),'쉼표로 구분합니다');form.addRow('별칭과 호칭',alias)
        folder=field(c.get('folder',''),'예시   왕국 / 수도 / 상인 길드');form.addRow('폴더',folder)
        body=area(c.get('detail',detail),'외모, 관계, 말투, 주의할 설정 등을 기록하세요.',90);body.setMaximumHeight(155);form.addRow('내용',body)
        known=field(c.get('known',''),'알고 있는 인물 또는 공개 조건');form.addRow('공개 범위',known)
        eps=self.store.episodes(self.bid);opts=['지정 안 함']+[f"{x['pos']}화  {x['title']}" for x in eps];ids=[None]+[x['id'] for x in eps]
        since=combo(opts,ids.index(self.eid if change else c.get('since')));form.addRow('적용 시작',since)
        source=combo(opts,ids.index(self.eid if change or not c else c.get('source')));form.addRow('근거 회차',source)
        q=area(quote if change else c.get('quote',quote),'원고에서 문장을 선택한 채 기록을 추가하면 자동으로 채워집니다.',55);q.setMaximumHeight(76);form.addRow('근거 문장',q)
        status=combo([]);due=combo(opts,ids.index(c.get('due')));form.addRow('상태',status);form.addRow('회수 예정',due)
        pin=QCheckBox('집필 화면에 고정');pin.setChecked(bool(c.get('pin')));l.addWidget(pin)
        def refresh(*a):
            k=types.currentText();dic=k=='사전'
            status.clear();status.addItems(['보호','교정','자동 교체',ko.EXCLUDE] if dic else ['진행 중','회수','의도적 미회수','보관'] if k=='복선' else ['사용','보관'])
            choose(status,c.get('status',''))
            for w in (alias,folder,known,since,source,q):form.setRowVisible(w,not dic)
            form.setRowVisible(due,k=='복선')
            form.setRowVisible(status,True);pin.setVisible(not dic)
            form.labelForField(title).setText('등록 표현' if dic else '제목' if k=='메모' else '이름')
            if dic:return dictionaryLabels()
            form.labelForField(body).setText('내용')
            body.setPlaceholderText('설정과 기억해야 할 내용을 적어 두세요.')
            if k=='메모' and not c:body.setPlaceholderText('메모를 적으세요. 비워 둔 제목과 폴더는 저장할 때 내용에 맞춰 채웁니다.')
        def dictionaryLabels(*_):
            if types.currentText()!='사전':return
            excluded=status.currentText()==ko.EXCLUDE
            form.labelForField(body).setText('제외할 제안' if excluded else '바꿀 표현')
            body.setPlaceholderText('이 작품에서 다시 제안하지 않을 수정안을 입력하세요. 원고는 바뀌지 않습니다.' if excluded else
                                    '보호할 때는 비워 두세요. 자동 교체는 공백이나 Enter를 누를 때 적용됩니다.')
        refresh();types.currentIndexChanged.connect(refresh)
        status.currentTextChanged.connect(dictionaryLabels)
        if change:types.setEnabled(False)
        more=[]
        if c and not change and c['kind']!='사전':
            more.append(btn('변경 이력 추가',lambda:d.done(3),'clock'))
        if c and not change and c['kind']=='사전':more.append(btn('등록 해제',lambda:d.done(4)))
        l.addLayout(endrow(d,'저장',*more))
        result=d.exec()
        if result==3:return self.cardEdit(c,change=True)
        if result==4:
            if ask(self,'이 사전 등록을 해제할까요?'):
                with self.store.db:self.store.db.execute('delete from cards where id=?',(c['id'],))
                self.reindex()
            return
        if not result:return
        k=types.currentText();dic=k=='사전';word=title.text().strip();desc=body.toPlainText().strip()
        if k=='메모' and desc and not c and (not word or not folder.text().strip()):
            from memo_organizer import proposals
            first=proposals(desc,self.usable,False)[0]
            word=word or first['name']
            if not folder.text().strip():folder.setText(first['folder'])
        if not word or (dic and status.currentIndex() and (not desc or desc==word)):
            msg(self,'이름과 교체할 표현을 확인하세요.');return
        if dic and status.currentText()==ko.EXCLUDE:
            others=[r for r in self.cards if r['id']!=c.get('id')]
            if ko.suggestion_key(word,desc) in ko.exclusions(others):
                msg(self,'이 수정안은 이미 교정 사전에서 제외했습니다.');return
        row=dict(kind=k,name=word,detail=desc,aliases=alias.text() if not dic else '',pin=pin.isChecked() and not dic,folder=folder.text(),known=known.text(),
                 source=None if dic else ids[source.currentIndex()],quote='' if dic else q.toPlainText(),due=ids[due.currentIndex()] if k=='복선' else None,
                 since=None if dic else ids[since.currentIndex()],status=status.currentText(),former=c.get('id') if change else c.get('former'))
        self.store.card(self.bid,row,None if change else c.get('id'));self.reindex()
    def library(self,initial='모두'):
        dictionary=initial=='사전'
        if not dictionary:self.guide('library')
        d,l=dialog(self,'교정 사전' if dictionary else '작품 설정과 사전',680,555)
        trash='삭제한 메모'
        query=field('','이름, 분류 폴더, 별칭, 내용 검색');kind=combo(['모두']+KINDS+[trash]);kind.setMinimumWidth(134)
        if dictionary:
            choose(kind,'사전');query.setPlaceholderText('등록 표현이나 제안 검색')
            l.addWidget(label('이 작품의 모든 회차에 적용됩니다. 보호는 표현 전체를, 제안 제외는 선택한 수정안만 검사에서 뺍니다.','muted',True))
        ls=QListWidget()
        def selected(*_):
            c=data(ls)
            remove.setVisible(bool(c and c['kind']=='메모' and kind.currentText()!=trash))
            restore.setVisible(bool(c and c['kind']=='사전' and c['status']==ko.EXCLUDE))
            editBtn.setEnabled(bool(c))
        def fill(*args):
            deleted=kind.currentText()==trash
            editBtn.setText('복원' if deleted else '편집')
            addBtn.setVisible(not deleted)
            ls.clear()
            records=self.store.cards(self.bid,True) if deleted else self.cards
            for c in sorted(records,key=lambda x:(x['folder'],x['kind'],x['name'])):
                if not deleted and kind.currentIndex() and c['kind']!=kind.currentText():continue
                if query.text().lower() not in ' '.join(str(v) for v in c.values()).lower():continue
                desc=(c['folder']+'   /   ' if c['folder'] else '')+c['name']
                if c['kind']=='사전' and c['status']!='보호':desc+='  →  '+c['detail']
                state=(f"  {c['start']}화부터" if c['start'] else '')+'    '+c['status']
                it=item(ls,f"{c['status']}    {desc}" if dictionary else f"{c['kind']}    {desc}    {state}",c)
                if c['kind']=='메모':it.setToolTip(c['detail'][:320])
            selected()
        def edit(*args):
            if not data(ls):return
            if kind.currentText()==trash:self.moveMemo(data(ls),True)
            else:self.cardEdit(data(ls))
            fill()
        def add():
            self.cardEdit(kind=kind.currentText() if kind.currentIndex() else '인물');fill()
        def allowAgain():
            c=data(ls)
            if not c or c['kind']!='사전' or c['status']!=ko.EXCLUDE:return
            try:
                with self.store.db:
                    self.store.db.execute('delete from cards where book=? and id=? and kind=? and status=?',
                                          (self.bid,c['id'],'사전',ko.EXCLUDE))
            except Exception as exc:
                msg(d,'제안 제외를 해제하지 못했습니다.\n'+str(exc));return
            self.reindex();fill()
        ls.currentItemChanged.connect(selected)
        kind.currentIndexChanged.connect(fill);query.textChanged.connect(fill);ls.itemDoubleClicked.connect(edit)
        def copy():self.copyLore();fill()
        addBtn=btn('사전 등록' if dictionary else '새 기록',add,'plus','outline')
        editBtn=btn('편집',edit,role='outline')
        remove=btn('메모 삭제',lambda:self.moveMemo(data(ls)) and fill(),role='link')
        restore=btn('다시 제안',allowAgain,role='link',tip='선택한 제안 제외를 해제합니다.')
        if dictionary:l.addWidget(query)
        else:l.addLayout(box(query,kind,btn('메모 자동 정리',lambda:(self.organizeMemos(),fill()),role='outline')))
        l.addWidget(ls)
        extra=[] if dictionary else [btn('다른 작품에서 복사',copy,'copy')]
        l.addLayout(box(*extra,addBtn,editBtn,remove,restore,1,btn('닫기',d.accept,role='primary')))
        fill();d.exec()
