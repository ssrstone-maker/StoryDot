from studio_widgets import *
from studio_records import Records
from studio_publish import Publishing
from studio_review import Review
import korean as ko
import writer_ai as ai
import math

class ToolRow(QStyledItemDelegate):
    def paint(self,p,opt,idx):
        p.save();rect=opt.rect.adjusted(3,2,-3,-2)
        p.setClipRect(rect)
        active=opt.state & QStyle.State_Selected
        if active or opt.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen);p.setBrush(QColor(tone('#f6ede5','#48342c') if active else tone('#f8f7f4','#303136')));p.drawRoundedRect(rect,5,5)
        title,note=idx.data().split('\n',1)
        for n,(text,size,hue) in enumerate([(title,13,tone('#292621','#fff3e6')),(note,12,tone('#6b665f','#c4bfb9'))]):
            f=QFont(opt.font);f.setPixelSize(size);f.setBold(not n);p.setFont(f);p.setPen(QColor(hue))
            p.drawText(rect.adjusted(12,4+n*20,-6,-24+n*20),Qt.AlignLeft|Qt.AlignVCenter,QFontMetrics(f).elidedText(text,Qt.ElideRight,rect.width()-20))
        p.restore()

class Studio(Records,Publishing,Review):
    def initStudio(self):
        self.refSelections=[];self.audience='작가'
        self.clockEnd=None;self.sessionStarted=None;self.timer=QTimer(self);self.timer.setInterval(1000);self.timer.timeout.connect(self.tickClock)
        self.editor.placeholderTab=self.nextField
        shortcut(self,'Ctrl+J',self.toolbox)
        shortcut(self,'Ctrl+Shift+F',self.lookup)
        shortcut(self,'Ctrl+Shift+I',lambda:self.editRecord('수첩'))
        shortcut(self,'Ctrl+Shift+T',lambda:self.board('단축어'))
        shortcut(self,'Ctrl+Shift+P',lambda:self.launchTool(self.publication))
        shortcut(self,'Ctrl+Alt+M',lambda:self.editRecord('메모'))
        self.toolboxGroups=[
        ('집필',[
            ('집필 이어가기','다음에 쓸 한 줄과 최근 참조를 확인합니다.',self.resumePage),
            ('회차 참조','원고를 유지하고 다른 화를 옆에 엽니다.  Ctrl+Shift+F',self.lookup),
            ('구절 메모','고칠 위치와 할 일을 관리합니다.  Ctrl+Alt+M',lambda:self.board('메모')),
            ('아이디어 수첩','어느 작품에서나 새 메모를 적습니다.  Ctrl+Shift+I',lambda:self.board('수첩')),
            ('단축어','대사와 자주 쓰는 서식 틀을 꺼냅니다.  Ctrl+Shift+T',lambda:self.board('단축어')),
            ('집중 시간','알림과 개인 진척 공유 문구를 만듭니다.',self.session)]),
        ('기획과 설정',[
            ('등장 기록','이름과 별칭이 나온 모든 위치를 살펴봅니다.',self.appearances),
            ('복선 회수 목록','예정 화와 원문 근거를 대조합니다.',self.clues),
            ('복선 단서','처음 심은 문장, 중간 단서와 회수 근거를 잇습니다.',lambda:self.board('복선 단서')),
            ('인물과 독자의 정보','누가 언제 알게 됐는지 기록합니다.',lambda:self.board('사실')),
            ('사건표','시간순과 서술 순서를 바꿔 봅니다.',lambda:self.board('사건')),
            ('호칭과 말투','화자와 상대에 따라 대사를 점검합니다.',lambda:self.board('호칭')),
            ('소지품과 능력','수치와 변화를 장면에 연결합니다.',lambda:self.board('상태')),
            ('장면 기획','목적과 갈등, 계획과 실제 결말을 비교합니다.',lambda:self.board('장면')),
            ('장면 서랍','대안 전개와 잘라 낸 구절을 별도로 보관합니다.',lambda:self.board('장면 서랍')),
            ('인물 관계와 자료','인물별 관계와 자료 위치를 묶습니다.',lambda:self.board('관계'))]),
        ('퇴고',[
            ('문단별 비교','이전 원고에서 원하는 문단만 가져옵니다.',self.history),
            ('교정본 대조','DOCX, HWPX, TXT, MD 원고를 비교합니다.',self.compareFile),
            ('이름 변경','조사와 동명이인을 확인한 뒤 바꿉니다.',self.changeNames),
            ('반복 표현 지도','같은 어절과 문단 첫머리가 반복된 곳을 봅니다.',self.repeatMap),
            ('소리 내어 읽기','설치된 한국어 음성으로 문장별로 듣습니다.',self.listen),
            ('단어와 용례','자신의 원고와 사전에서 용례를 찾습니다.',self.lexicon),
            ('제보와 편집 의견','보류와 반영을 구분하고 제안을 검토합니다.',lambda:self.board('제보'))]),
        ('연재',[
            ('게시 전 점검','휴대폰 미리보기, 서식 정리와 복사.  Ctrl+Shift+P',self.publication),
            ('전달 기록','이전에 보낸 판본을 현재 원고와 대조합니다.',self.deliveries),
            ('회차 묶음 내보내기','원하는 범위를 TXT나 DOCX로 묶거나 나눕니다.',self.rangeExport),
            ('연재 달력과 마감','휴재, 연참, 비축분과 남은 분량을 계산합니다.',self.calendarView)]),
        ('AI와 근거',[
            ('설정 근거 찾기','관련 발췌를 직접 고르고 설정을 질문합니다.',self.evidence),
            ('회차 전환부 검토','앞 화의 마지막과 이번 화의 시작을 비교합니다.',self.transition),
            ('이전 의견','원고가 바뀐 뒤에도 저장한 AI 의견을 읽습니다.',lambda:self.board('AI 기록')),
            ('작품별 전송 설정','외부 전송 차단과 의견 보관 여부를 정합니다.',self.privacy)]),
        ('보관과 이동',[
            ('외부 자동 백업','다른 위치에 검증한 사본을 보관합니다.',self.archives),
            ('사본으로 복원','원래 작품을 유지한 채 백업에서 복원합니다.',self.restoreCopy),
            ('휴대폰 연결','QR로 현재 회차를 열고 양쪽에서 편집합니다.  Ctrl+Shift+L',self.phoneConnect),
            ('휴대폰 검토 사본','이번 화와 문단별 메모 입력란을 HTML로 저장합니다.',self.mobile),
            ('휴대폰 메모 가져오기','검토 사본에서 저장한 메모 파일을 가져옵니다.',self.readMobile),
            ('기기 간 회차 동기화','두 PC의 본문을 교환 파일로 병합합니다.',self.transfer)])]
    def launchTool(self,fn):
        if self.flush():safe(self,fn)
    def toolbox(self):
        self.guide('toolbox')
        d,l=dialog(self,'작가 도구',710,555)
        categories=QListWidget();categories.setFixedWidth(155)
        query=field('','도구 찾기    예시  복선, 백업, 휴대폰');tools=QListWidget()
        tools.setSpacing(2);tools.setWordWrap(True)
        for group,_ in self.toolboxGroups:item(categories,group,group)
        categories.setCurrentRow(self.store.option('toolPage',0))
        tools.setItemDelegate(ToolRow(tools))
        l.addWidget(query);l.addLayout(box(categories,(tools,1),gap=12),1)
        actions=[]
        def fill(*_):
            tools.clear();actions.clear();word=query.text().strip().lower()
            for category,entries in self.toolboxGroups:
                if not word and category!=data(categories):continue
                for name,note,fn in entries:
                    if word not in (category+name+note).lower():continue
                    it=item(tools,name+'\n'+note,len(actions));it.setSizeHint(QSize(0,54));actions.append(fn)
            tools.setCurrentRow(0)
        def select(*_):query.clear();fill()
        categories.currentRowChanged.connect(select);query.textChanged.connect(fill);fill()
        tools.itemDoubleClicked.connect(d.accept);query.returnPressed.connect(d.accept)
        l.addLayout(endrow(d,'열기',label('Ctrl+J 로 언제든지 열 수 있습니다.','muted')))
        if d.exec() and data(tools) is not None:
            self.store.put('toolPage',categories.currentRow());self.launchTool(actions[data(tools)])
    def resumePage(self):
        self.guide('resumePage')
        d,l=dialog(self,'집필 이어가기',605,505)
        eps=self.eps;notes=[r for r in self.store.records(self.bid,'메모') if r.get('state')=='할 일']
        last=self.store.records(self.bid,'재개')
        latest=next((r for r in last if r['ep']==self.eid),{})
        nextline=field(latest.get('next',''),'다음 장면에서 쓸 한 줄')
        excerpt=regex.split(r'(?<=[.!?。])\s+|\n+',self.ep['body'].strip())[-3:]
        l.addWidget(label(self.book['title'][:45]+'   /   '+str(self.ep['pos'])+'화','bold'))
        l.addWidget(reader('\n'.join(excerpt),60));l.addWidget(nextline)
        l.addWidget(label('최근 작업과 미해결 메모','section'))
        ls=QListWidget()
        for r in sorted(eps,key=lambda x:x['updated'],reverse=True)[:6]:
            line=next((a['next'] for a in last if a['ep']==r['id']),'')
            item(ls,f"{r['pos']}화   {r['title']}   {line}",('ep',r['id']))
        for n in notes:item(ls,'할 일   '+n['name'],('note',n))
        for e in self.store.pref(self.bid,'recentRefs',[]):
            r=self.store.ep(e)
            if r.get('book')==self.bid:item(ls,f"최근 참조   {r['pos']}화   {r['title']}",('ref',e))
        l.addWidget(ls);ls.itemDoubleClicked.connect(lambda *_:d.done(2))
        l.addLayout(endrow(d,'한 줄 저장',btn('선택한 위치 열기',lambda:d.done(2))))
        result=d.exec()
        if result and nextline.isModified():self.store.record(self.bid,'재개',dict(next=nextline.text(),name=self.ep['title']),self.eid,latest.get('id'))
        if result==2 and data(ls):
            key,r=data(ls)
            if key=='ep':self.openEp(r)
            elif key=='ref':self.preview(r)
            else:self.reveal(r)
    def privacy(self):
        self.guide('privacy')
        d,l=dialog(self,'작품별 전송 설정',480)
        lock=tick('이 작품의 유료 API와 외부 사전 검색 차단',self.store.pref(self.bid,'locked',False))
        keep=tick('AI 의견과 요청 당시 원고를 이 PC에 보관',self.store.pref(self.bid,'keep',False))
        l.addWidget(lock);l.addWidget(keep)
        l.addWidget(label('차단해도 기본 교정과 내 PC 모델을 사용할 수 있습니다. 이미 보낸 요청은 취소되지 않습니다. 보관한 의견은 백업에도 포함됩니다.','muted',True))
        l.addLayout(endrow(d))
        if d.exec():
            self.store.config(self.bid,'locked',lock.isChecked());self.store.config(self.bid,'keep',keep.isChecked());self.modelChanged()
    def evidence(self):
        self.guide('evidence')
        d,l=dialog(self,'설정 근거 찾기',770,610)
        query=field(selected(self)[:64],'인물 이름, 별칭 또는 단어')
        pov=combo(['작가','독자']+[r['name'] for r in self.usable if r['kind']=='인물']);pov.setMinimumWidth(145)
        hits=QListWidget();view=reader(height=65);question=field('','설정에 대해 확인할 질문')
        pos={e['id']:e['pos'] for e in self.eps}
        def run(*_):
            hits.clear();term=query.text().strip()
            if not term:return
            names={term}
            for c in self.usable:
                if term in ko.aliases(c):names.update(ko.aliases(c))
            pat=regex.compile('|'.join(regex.escape(t) for t in sorted(names,key=len,reverse=True)),regex.I)
            for fact in self.store.records(self.bid,'사실'):
                if fact.get('state')!='확정' or not sd.visible(fact,pos,self.ep['pos'],pov.currentText()):continue
                s=fact['name']+'  '+fact['body']
                if pat.search(s):tableItem(hits,'확정 설정   '+s[:75],dict(ep=fact['ep'],text=s,quote=fact.get('quote',''),fact=fact['id']))
            if pov.currentText()=='작가':
                for e in reversed(self.eps[:self.ep['pos']]):
                    for m in pat.finditer(e['body']):
                        start=max(0,m.start()-85);end=min(len(e['body']),m.end()+95);text=e['body'][start:end]
                        tableItem(hits,f"{e['pos']}화   "+text[:105],dict(ep=e['id'],text=text,quote=m[0],start=m.start()))
                        if hits.count()>=500:break
                    if hits.count()>=500:break
            hits.setCurrentRow(0)
            if not hits.count():view.setPlainText('근거 미확인 / 다른 이름으로 찾아보세요.')
        def look():
            r=data(hits)
            if r and r.get('quote'):
                d.reject();self.preview(r['ep'],r['quote'],r.get('start'))
        l.addLayout(box(query,pov,btn('검색',run,role='outline')))
        l.addWidget(label('작가는 현재 화까지 검색합니다. 인물과 독자는 해당 시점에 아는 확정 설정만 봅니다. 체크한 기록만 질문에 넣습니다.','muted',True))
        l.addWidget(hits,2);l.addWidget(view,1);l.addWidget(question)
        hits.currentRowChanged.connect(lambda *_:view.setPlainText((data(hits) or {}).get('text','')))
        query.returnPressed.connect(run);query.textEdited.connect(hits.clear);pov.currentTextChanged.connect(run)
        def contrast():
            refs=checked(hits)
            if len(refs)!=2:return msg(d,'두 근거를 체크하세요.')
            window,row=dialog(d,'선택한 근거 비교',710,395)
            row.addLayout(box(*(col(label(str(pos[r['ep']])+'화','bold'),reader(r['text'])) for r in refs)),1)
            finish(window)
        run();l.addLayout(endrow(d,'AI 검토로 이동',btn('원문 열기',look),btn('두 근거 비교',contrast)))
        if d.exec():
            refs=checked(hits)
            if not refs:return msg(self,'질문에 참고할 기록을 체크하세요.')
            self.stageEvidence('설정 근거 질의',refs,question.text() or '선택한 기록만 바탕으로 확인된 설정을 정리해 줘.',pov.currentText())
    def stageEvidence(self,task,refs,text,pov='작가'):
        self.refSelections=[(self.store.ep(r['ep'])['pos'],r['text'],r['ep'],self.store.ep(r['ep'])['rev']) for r in refs]
        self.evidenceIds={r['fact']:r['text'] for r in refs if r.get('fact')}
        self.audience=pov;self.evidenceEp=self.eid;self.evidenceTask=task
        self.task.setCurrentText(task);self.query.setPlainText(text)
        self.showPanel(2)
    def transition(self):
        self.guide('transition')
        if self.ep['pos']<2:return msg(self,'직전 화가 없습니다.')
        a=self.eps[self.ep['pos']-2];b=self.ep;end=a['body'][-800:];start=b['body'][:800]
        d,l=dialog(self,'회차 전환부 검토',750,525)
        l.addLayout(box(col(label('직전 화 끝','bold'),reader(end)),col(label('이번 화 시작','bold'),reader(start))),1)
        repeat=set(x.strip() for x in end.splitlines() if len(x.strip())>=10)&set(x.strip() for x in start.splitlines())
        l.addWidget(label('반복 문장  '+(' / '.join(sorted(repeat))[:190] or '없음')+'\n직전 화 물음표  '+str(end.count('?')+end.count('？'))+'개 / 의도한 전환인지 확인하세요.','muted',True))
        l.addLayout(endrow(d,'두 구간만 AI 검토로 이동'))
        if d.exec():self.stageEvidence('회차 전환부 검토',[dict(ep=a['id'],text=end),dict(ep=b['id'],text=start)],'독자가 놓치기 쉬운 연결을 알려 줘.')
    def lexicon(self):
        self.guide('lexicon')
        d,l=dialog(self,'단어와 용례',680,475)
        q=field(selected(self)[:48],'찾을 단어');ls=QListWidget()
        def run():
            ls.clear();word=q.text().strip()
            if not word:return
            for c in self.usable:
                if c['kind']=='사전' and word in c['name']+c['detail']:item(ls,c['name']+'  /  '+c['detail'],None)
            for r in self.eps:
                for m in regex.finditer(regex.escape(word),r['body']):
                    item(ls,f"{r['pos']}화   "+r['body'][max(0,m.start()-25):m.end()+38].replace('\n',' '),(r['id'],m.start(),word))
                    if ls.count()>=300:return
        def online():
            term=q.text().strip()
            if self.store.pref(self.bid,'locked',False):return msg(d,'이 작품은 외부 검색이 차단되어 있습니다.')
            if not term or len(term)>48:return msg(d,'48자 이내의 단어를 입력하세요.')
            if ask(d,'검색어를 복사하고 국립국어원 한국어기초사전을 열까요? 사이트 검색란에 붙여넣으세요.\n'+term):
                QApplication.clipboard().setText(term)
                QDesktopServices.openUrl(QUrl('https://krdict.korean.go.kr/'))
        l.addLayout(box(q,btn('작품에서 찾기',run)));l.addWidget(ls);q.returnPressed.connect(run);q.textChanged.connect(ls.clear)
        ls.itemDoubleClicked.connect(d.accept);run()
        l.addLayout(endrow(d,'옆에서 보기',btn('한국어기초사전 열기',online)))
        if d.exec() and data(ls):
            e,i,word=data(ls);self.preview(e,word,i)
    def calendarView(self):
        self.guide('calendarView')
        d,l=dialog(self,'연재 달력과 마감',810,600)
        plan=self.store.pref(self.bid,'schedule',{});exceptions=dict(plan.get('days',{}))
        grid=QCalendarWidget();grid.setDateRange(QDate.currentDate().addYears(-5),QDate.currentDate().addYears(10));grid.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        grid.setFirstDayOfWeek(Qt.Monday);grid.setGridVisible(False)
        special=QTextCharFormat();special.setForeground(QColor(tone('#ad482e','#ffb397')))
        for day in (Qt.Saturday,Qt.Sunday):grid.setWeekdayTextFormat(day,special)
        grid.setStyleSheet("QToolButton{color:"+tone('#383831','#eeeae3')+";padding:5px} QWidget#qt_calendar_navigationbar{background:"+tone('#f5f3ef','#303135')+"}")
        for obj,arrow in [('qt_calendar_prevmonth','‹'),('qt_calendar_nextmonth','›')]:
            nav=grid.findChild(QToolButton,obj)
            if nav:
                nav.setIcon(QIcon());nav.setText(arrow);nav.setToolButtonStyle(Qt.ToolButtonTextOnly)
                nav.setStyleSheet('font-size:20px;font-weight:bold;padding:0 10px;')
        listdays=QListWidget();listdays.setMinimumWidth(275)
        slots=number(0,50,1);rest=tick('집필 쉬는 날');off=set(plan.get('rest',[]))
        deadline=QDateEdit();deadline.setCalendarPopup(True)
        deadline.setDate(QDate.fromString(plan.get('due',QDate.currentDate().addDays(30).toString(Qt.ISODate)),Qt.ISODate))
        timed=sum(r['seconds'] for r in self.store.records(self.bid,'집필 시간') if r['stamp'][:10]==sd.stamp()[:10])
        estimate=label('','muted',True);review=tick('이번 화 퇴고 완료',str(self.eid) in plan.get('reviewed',[]))
        checkedEps=set(plan.get('reviewed',[]))
        def current():return grid.selectedDate().toString(Qt.ISODate)
        def rebuild(*_):
            today=dt.date.today();listdays.clear()
            start=dt.date(grid.yearShown(),grid.monthShown(),1);end=(start+dt.timedelta(days=32)).replace(day=1)
            slots.setValue(exceptions.get(current(),int(str(grid.selectedDate().dayOfWeek()-1) in self.book['days'])))
            rest.setChecked(current() in off)
            if end<=today: listdays.addItem('오늘부터의 예상 일정만 표시합니다.')
            upcoming=0;shortage=None;sequence=0
            for r in self.eps:
                if r['state']=='발행':continue
                if r['state']!='비축':break
                sequence+=1
            for day,n,names in sd.schedule(self.eps,self.book['days'],exceptions,today,max(366,(end-today).days)):
                upcoming+=n
                if shortage is None and upcoming>sequence:shortage=day
                if start<=day<end and (n or day.isoformat() in exceptions):
                    item(listdays,day.strftime('%m/%d')+'    '+(', '.join(names) or '휴재'),day.isoformat())
            due=deadline.date().toPython()
            working=max(0,(due-today).days+1)-sum(today.isoformat()<=day<=due.isoformat() for day in off)
            remaining=self.targets['manuscript']-sum(count(r['body'],self.book['include'],self.book['nl']) for r in self.eps)
            pace=('작품 전체 목표를 먼저 설정하세요.' if not self.targets['manuscript'] else '목표 달성' if remaining<=0 else f'{working}일간 하루 {math.ceil(remaining/working):,}자' if working else '남은 집필일 없음')
            done=sum(r.get('state')=='완료' for r in self.store.records(self.bid,'메모'))
            n=len(checkedEps-{str(self.eid)})+int(review.isChecked())
            estimate.setText(f'오늘부터 연속 비축 {sequence}화    /    첫 부족일 {shortage or "계산 기간 내 없음"}    /    퇴고 {n}화    /    해결 메모 {done}건\n마감 역산    {pace}    (쉬는 날 제외)    /    오늘 기록 {timed//60}분')
        def setDay():
            exceptions[current()]=slots.value()
            if rest.isChecked():off.add(current())
            else:off.discard(current())
            rebuild()
        def resetDay():
            exceptions.pop(current(),None);off.discard(current());rebuild()
        grid.currentPageChanged.connect(rebuild);grid.selectionChanged.connect(rebuild);deadline.dateChanged.connect(rebuild);review.toggled.connect(rebuild)
        l.addWidget(label('오늘부터 계산합니다. 발행 0편은 휴재입니다. 날짜별 적용 후 저장하세요. 실제 발행 상태는 바뀌지 않습니다.','muted',True))
        l.addLayout(box((grid,5),(listdays,4)),1)
        l.addLayout(box(label('선택일 발행 편수'),slots,rest,btn('날짜에 적용',setDay,role='outline'),btn('기본 일정 복귀',resetDay),1))
        l.addWidget(sep());l.addLayout(box(label('마감일'),deadline,1,review));l.addWidget(estimate);l.addLayout(endrow(d));rebuild()
        if d.exec():
            if review.isChecked():checkedEps.add(str(self.eid))
            else:checkedEps.discard(str(self.eid))
            self.store.config(self.bid,'schedule',dict(days=exceptions,rest=list(off),reviewed=list(checkedEps),due=deadline.date().toString(Qt.ISODate)))
            self.stats()
    def session(self):
        self.guide('session')
        d,l=dialog(self,'집중 시간',455)
        minutes=number(1,480,self.store.option('minutes',25));running=label('','bold')
        def refresh():
            sec=self.remaining()
            running.setText(f'{sec//60:02}:{sec%60:02} 남음' if sec else '입력을 막지 않고 종료 시 표시합니다.')
        log=tick('이 작품에 경과 시간 기록',self.store.pref(self.bid,'timed',False))
        today=sum(r['seconds'] for r in self.store.records(self.bid,'집필 시간') if r['stamp'][:10]==sd.stamp()[:10])
        l.addLayout(box(log,1,label(f'오늘 기록 {today//60}분','muted')))
        def start():
            self.finishSession()
            self.store.config(self.bid,'timed',log.isChecked())
            if log.isChecked():self.sessionStarted=(self.bid,self.eid,dt.datetime.now())
            self.store.put('minutes',minutes.value());self.clockEnd=dt.datetime.now()+dt.timedelta(minutes=minutes.value())
            self.timer.start();self.tickClock();d.accept()
        def stop():
            self.finishSession();refresh()
        daily=tick('오늘 순증가',True);weekly=tick('이번 주 순증가');done=tick('퇴고 회차 수')
        text=reader(height=50)
        def report():
            parts=[]
            if daily.isChecked():parts.append(f"오늘 {self.pace['daily']:+,}자")
            if weekly.isChecked():parts.append(f"이번 주 {self.pace['weekly']:+,}자")
            if done.isChecked():parts.append('퇴고 완료 '+str(len(self.store.pref(self.bid,'schedule',{}).get('reviewed',[])))+'화')
            text.setPlainText(' / '.join(parts))
        l.addLayout(box(minutes,label('분'),btn('시작',start,role='primary'),btn('중단',stop),1));l.addWidget(running);l.addWidget(sep())
        l.addWidget(label('진척 공유 문구','bold'));l.addLayout(box(daily,weekly,done));l.addWidget(text)
        for x in (daily,weekly,done):x.toggled.connect(report)
        local=QTimer(d);local.timeout.connect(refresh);local.start(1000);refresh();report()
        finish(d,btn('문구 복사',lambda:QApplication.clipboard().setText(text.toPlainText())));local.stop()
    def finishSession(self):
        if self.sessionStarted:
            b,e,start=self.sessionStarted
            seconds=int((min(self.clockEnd,dt.datetime.now())-start).total_seconds())
            if seconds>0:self.store.record(b,'집필 시간',dict(seconds=seconds),e)
            self.sessionStarted=None
        self.clockEnd=None;self.timer.stop();self.focusBtn.setText('집중')
    def remaining(self):
        return max(0,math.ceil((self.clockEnd-dt.datetime.now()).total_seconds())) if self.clockEnd else 0
    def tickClock(self):
        sec=self.remaining()
        if sec:self.focusBtn.setText(f'{math.ceil(sec/60)}분')
        else:
            self.finishSession()
            self.note('집중 시간 종료');QApplication.alert(self,6000)
            QToolTip.showText(self.editor.mapToGlobal(QPoint(20,24)),'집중 시간이 끝났습니다.',self.editor)
    def listen(self):
        self.guide('listen')
        body=self.editor.toPlainText();start=index(body,self.editor.textCursor().selectionStart())
        parts=[m for m in regex.finditer(r'[^\n.!?。]+[.!?。]*[”」"]?',body) if m[0].strip()]
        if not parts:return msg(self,'읽을 원고가 없습니다.')
        d,l=dialog(self,'소리 내어 읽기',680,485)
        ls=QListWidget();state=label('Windows에 설치된 한국어 음성을 사용합니다.','muted',True)
        speed=combo(['0.7','0.85','1.0','1.2','1.5','1.8'],2)
        for m in parts:item(ls,m[0],(m.start(),m.end()))
        ls.setCurrentRow(next((i for i,m in enumerate(parts) if m.end()>start),0))
        proc=QProcess(d)
        command=Path(__file__).with_name('narrate.ps1').read_text('utf8')
        def stop():
            if proc.state()!=QProcess.NotRunning:proc.kill();proc.waitForFinished(1200)
            state.setText('멈춤')
        def say():
            if proc.state()==QProcess.NotRunning:
                proc.start(str(Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'),['-NoProfile','-NonInteractive','-Command',command])
                if not proc.waitForStarted(2500):return state.setText('Windows 음성 기능을 열 수 없습니다.')
            a,b=data(ls);state.setText(f'{ls.currentRow()+1} / {len(parts)}    읽는 중')
            proc.write((json.dumps(dict(text=body[a:b],speed=float(speed.currentText()),play=True))+'\n').encode())
        def play(offset=0):
            stop();ls.setCurrentRow(max(0,ls.currentRow()+offset));say()
        def output():
            while proc.canReadLine():
                line=bytes(proc.readLine())
                if line.startswith(b'NO_VOICE'):state.setText('Windows 설정의 시간 및 언어에서 한국어 음성을 설치하세요.')
                if line.startswith(b'DONE'):
                    if ls.currentRow()+1>=ls.count():stop();state.setText('끝까지 읽었습니다.');return
                    ls.setCurrentRow(ls.currentRow()+1);say()
        def annotate():
            stop();a,b=data(ls);self.select(a,b);self.editRecord('메모')
        proc.readyReadStandardOutput.connect(output)
        proc.readyReadStandardError.connect(lambda:state.setText('한국어 음성과 Windows 음성 설정을 확인하세요.'))
        ls.itemClicked.connect(lambda *_:stop());ls.itemDoubleClicked.connect(lambda *_:play())
        l.addWidget(ls);l.addWidget(state);l.addLayout(box(label('배속'),speed,btn('이전',lambda:play(-1)),btn('재생',play,role='primary'),btn('정지',stop),btn('메모',annotate),1,btn('닫기',d.reject)))
        try:d.exec()
        finally:stop()
