from studio_widgets import *
import hashlib
import difflib

def digest(text):return hashlib.sha256(text.encode('utf8')).hexdigest()

def reviewRevision(ep):
    # Bind the review to stable local IDs, never to mutable titles or chapter numbers.
    return digest(json.dumps([ep['shelf'],ep['book'],ep['id'],ep['body']],ensure_ascii=False))

def reviewPage(ep):
    title=html.escape(str(ep['pos'])+'화 '+ep['title'])
    rows=''.join(f'<section><div>{i+1}</div><p>{html.escape(s)}</p><textarea data-i="{i}" rows="2" placeholder="문단 메모"></textarea></section>' for i,s in enumerate(ep['body'].split('\n')))
    return ("""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>스토리닷 검토 사본</title><style>body{max-width:620px;margin:auto;padding:18px 16px 95px;color:#352f2b;background:#fcfaf6;font:17px/1.85 sans-serif}p{white-space:pre-wrap;overflow-wrap:anywhere;margin:5px 0}section{border-top:1px solid #ded8cd;padding:15px 0}div{color:#975440;font-size:13px}textarea{font:15px sans-serif;padding:8px;background:#fff;border:1px solid #ded8cd;width:96%}button{position:fixed;bottom:18px;right:20px;background:#332c26;color:white;padding:12px;border:0;border-radius:6px}</style>
<h3>"""+title+"""</h3>이 화면을 닫기 전에 메모를 저장하세요. 원고와 메모는 인터넷으로 보내지 않습니다.<br>PC에서 같은 회차를 열고 ‘휴대폰 메모 가져오기’를 선택하세요."""+rows+"""
<button onclick="save()">메모 파일 저장</button>
<script>function save(){
let notes=Array.from(document.querySelectorAll('textarea')).filter(t=>t.value.trim()).map(t=>[Number(t.dataset.i),t.value]);
if(!notes.length){alert('저장할 메모가 없습니다.');return}
let file=new Blob([JSON.stringify({version:1,revision:'"""+reviewRevision(ep)+"""',notes})],{type:'application/json'});
let a=document.createElement('a');a.href=URL.createObjectURL(file);a.download='storydot-notes.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000)}
</script></html>""").encode('utf8')

def loadPacket(path):
    if Path(path).stat().st_size>16000000:raise ValueError('파일이 너무 큽니다.')
    r=json.loads(Path(path).read_text('utf-8-sig'))
    if not isinstance(r,dict) or r.get('version')!=1:raise ValueError('다른 형식의 파일입니다.')
    return r

def mobileNotes(ep,packet):
    if packet.get('revision')!=reviewRevision(ep):
        raise ValueError('작품, 회차 또는 본문이 다르거나 이전 버전에서 만든 사본입니다.\n원래 회차를 확인하세요. 이전 사본은 새로 내보내야 합니다. 기존 메모 파일은 그대로 남습니다.')
    lines=ep['body'].split('\n');notes=[]
    offsets=[];pos=0
    for s in lines:offsets.append(pos);pos+=len(s)+1
    if not isinstance(packet.get('notes'),list):raise ValueError('메모 목록이 없습니다.')
    for i,text in packet['notes']:
        if type(i)!=int or not 0<=i<len(lines) or not isinstance(text,str) or len(text)>30000:raise ValueError('잘못된 메모입니다.')
        notes.append(dict(sd.anchor(ep['body'],offsets[i],offsets[i]+len(lines[i])),name=f'휴대폰 {i+1}문단',body=text,state='할 일'))
    return notes

def mergeVersions(base,local,other):
    if base==local or other==local:return other
    if base==other:return local
    ours=sd.blocks(base,local);theirs=sd.blocks(base,other)
    for i,j,t in theirs:
        if (i,j,t) in ours:continue
        for x,y,_ in ours:
            if max(i,x)<min(j,y) or i==x or (i==j and x<=i<=y) or (x==y and i<=x<=j):return None
    return sd.combine(base,sorted(ours+[h for h in theirs if h not in ours]))

def backupCopy(store,folder,plain):
    target=Path(folder)
    if not target.is_dir():raise OSError('백업 위치에 접근할 수 없습니다.')
    dest=target/('StoryDot-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6])
    dest.mkdir()
    from archives import database
    from contextlib import closing
    path=dest/'library.zip';store.backup(path)
    with database(path) as copy, closing(sqlite3.connect(copy.as_uri()+'?mode=ro',uri=True)) as db:
        for tab in ('episodes','cards','history','desk'):
            if db.execute('select count(*) from '+tab).fetchone()[0]!=store.one('select count(*) n from '+tab)['n']:raise IOError('백업 대조 실패')
    if plain:
        for b in store.all('select * from books'):
            body='\n\n'.join(f"{r['pos']}화 {r['title']}\n{r['body']}" for r in store.episodes(b['id']))
            atomic(dest/f"book-{b['id']}.txt",body.encode('utf-8-sig'))
    return path

class Publishing:
    def publication(self):
        self.guide('publication')
        d,l=dialog(self,'게시 전 점검',880,634)
        profiles=self.store.pref(self.bid,'profiles',{})
        platform=combo(list(profiles) or ['기본']);platform.setEditable(True);platform.setMinimumWidth(125)
        width=combo(['320','360','390','430'],1)
        size=number(12,28,17);face=combo(['맑은 고딕','바탕','돋움']);face.setMinimumWidth(106)
        title=tick('제목 포함');pos=tick('화수 포함');spaces=tick('공백 포함',True);nl=tick('줄바꿈 포함')
        tidy=tick('숨은 공백 정리');empty=tick('빈 줄 하나로');marks=tick('줄바꿈 표시')
        def load():
            values=profiles.get(platform.currentText(),[False,True,False,False,False,False])
            if len(values)==5:values=values+[values[0]]
            for w,v in zip((title,spaces,nl,tidy,empty,pos),values):w.setChecked(v)
        load()
        l.addLayout(box(label('게시처','section'),platform,title,pos,spaces,nl,1,width,label('px'),face,size))
        phone=reader();phone.setObjectName('phone')
        notices=QListWidget();summary=label('','bold',True);hint=label('','muted',True)
        last=reader(height=90)
        l.addLayout(box(col(box(phone,1)),col(summary,hint,notices,label('마지막 복사본과 달라진 줄','section'),last)),1)
        l.addLayout(box(tidy,empty,marks,1,label('폭별 예상 화면입니다. 발행은 직접 확인하세요.','muted')))
        body=self.ep['body'];prev=self.eps[self.ep['pos']-2]['body'] if self.ep['pos']>1 else ''
        history=[r for r in self.store.records(self.bid,'전달') if r['ep']==self.eid]
        def doc():
            heading=((str(self.ep['pos'])+'화 ' if pos.isChecked() else '')+(self.ep['title'] if title.isChecked() else '')).strip()
            return (heading+'\n\n' if heading else '')+sd.clean(body,tidy.isChecked(),empty.isChecked())
        def refresh(*_):
            t=doc()
            phone.setFixedWidth(int(width.currentText()));phone.setStyleSheet("QPlainTextEdit#phone{font-family:'"+self.faceMap.get(face.currentText(),face.currentText())+"';font-size:"+str(size.value())+"px;padding:12px;}")
            phone.setPlainText(t.replace('\n','↵\n') if marks.isChecked() else t)
            summary.setText(f"{self.ep['pos']}화  {self.ep['title'][:30]}    /    {count(t,spaces.isChecked(),nl.isChecked()):,}자")
            notices.clear()
            for i,reason in sd.flags(body,prev):item(notices,f'{i+1}문단   {reason}',i)
            for r in self.store.records(self.bid,'메모'):
                if r['ep']==self.eid and r['state']=='할 일':item(notices,'미해결 메모   '+r['name'],r)
            if not self.ep['title'].strip():item(notices,'회차 제목 없음',None)
            hint.setText(f'확인할 곳 {notices.count()}개 / 표시는 원문 기준입니다.\n내용을 누르면 해당 문단을 원고에서 엽니다.')
            old=next((r for r in history if r['name']==platform.currentText().strip()),None)
            last.setPlainText((''.join([old['stamp'],'\n', '\n'.join(difflib.unified_diff(old['body'].split('\n'),t.split('\n'),n=1,lineterm='')) or '변경 없음'])) if old else '이 게시처에 복사한 기록이 없습니다.')
        def jump(*_):
            i=data(notices)
            if isinstance(i,dict):
                d.reject();return self.reveal(i)
            if i is None:
                if data(notices) is None and notices.currentItem() and notices.currentItem().text()=='회차 제목 없음':
                    d.reject();self.title.setFocus()
                return
            a=sum(len(x)+1 for x in body.split('\n')[:i]);d.reject();self.select(a,a+len(body.split('\n')[i]))
        notices.itemClicked.connect(jump)
        for x in (title,spaces,nl,tidy,empty,marks,pos):x.toggled.connect(refresh)
        platform.currentIndexChanged.connect(load)
        for x in (width,face,platform):x.currentTextChanged.connect(refresh)
        size.valueChanged.connect(refresh)
        def keep():
            name=platform.currentText().strip() or '기본'
            profiles[name]=[x.isChecked() for x in (title,spaces,nl,tidy,empty,pos)];self.store.config(self.bid,'profiles',profiles)
            if platform.findText(name)<0:platform.addItem(name)
            hint.setText('게시처 기준을 저장했습니다.')
        def diff():
            showText(d,'공백 정리 전후', '\n'.join(difflib.unified_diff(body.split('\n'),sd.clean(body,tidy.isChecked(),empty.isChecked()).split('\n'),n=1,lineterm='')) or '본문 변경 없음')
        refresh()
        l.addLayout(endrow(d,'복사하고 사본 보관',btn('기준 저장',keep),btn('정리 전후',diff),btn('전달 기록',self.deliveries)))
        if d.exec():
            if '▢' in body and not ask(self,'아직 채우지 않은 단축어 빈칸이 있습니다. 그대로 복사할까요?'):return
            keep();text=doc();self.store.record(self.bid,'전달',dict(name=platform.currentText().strip() or '기본',body=text),self.eid)
            QApplication.clipboard().setText(text);self.note('복사본 저장됨')
    def deliveries(self):
        self.guide('deliveries')
        recordsView(self,'전달 기록',[(r['stamp']+'   '+r['name'],r) for r in self.store.records(self.bid,'전달') if r['ep']==self.eid],lambda r:r['body'],buttons=[('현재 본문과 비교',lambda r:compare(self,r['body']))])
    def rangeExport(self):
        self.guide('rangeExport')
        d,l=dialog(self,'회차 묶음 내보내기',530)
        low=number(1,len(self.eps),1);high=number(1,len(self.eps),len(self.eps));fmt=combo(['TXT','DOCX'])
        separate=tick('회차별로 파일 분리',True);heading=tick('제목 포함',True);info=label('','muted',True)
        def status():
            rows=self.eps[low.value()-1:high.value()]
            missing=[str(r['pos']) for r in rows if not r['body'].strip()]
            info.setText(f'총 {len(rows)}화 / 비어 있는 회차 '+(', '.join(missing) or '없음')+'\n새 폴더에 회차 번호를 붙여 저장합니다.')
        low.valueChanged.connect(status);high.valueChanged.connect(status);status()
        l.addLayout(box(low,label('화부터'),high,label('화까지'),fmt));l.addLayout(box(separate,heading,1));l.addWidget(info)
        l.addLayout(endrow(d,'폴더 선택'))
        if not d.exec():return
        rows=self.eps[low.value()-1:high.value()]
        if not rows:return msg(self,'회차 범위를 확인하세요.')
        folder=QFileDialog.getExistingDirectory(self,'내보낼 위치')
        if not folder:return
        root=Path(folder)/('StoryDot-'+uuid.uuid4().hex[:8]);root.mkdir()
        docs=[(f"{r['pos']}화 {r['title']}\n\n" if heading.isChecked() else '')+r['body'] for r in rows]
        ext=fmt.currentText().lower()
        for i,text in enumerate(docs if separate.isChecked() else ['\n\n'.join(docs)]):
            name=f"{rows[i]['pos']:04}화" if separate.isChecked() else f'{low.value()}-{high.value()}화'
            path=root/(name+'.'+ext)
            if ext=='docx':write_docx(path,text)
            else:atomic(path,text.encode('utf-8-sig'))
        for r,text in zip(rows,docs):self.store.record(self.bid,'전달',dict(name='파일 / '+root.name,body=text),r['id'])
        msg(self,'저장 완료\n'+str(root))
    def compareFile(self):
        self.guide('compareFile')
        path,_=QFileDialog.getOpenFileName(self,'교정본 선택','','문서 (*.hwpx *.docx *.txt *.md)')
        if not path:return
        if not ask(self,'본문만 대조합니다. 표, 각주, 변경 추적과 서식은 누락되거나 섞일 수 있습니다. 원본 파일은 유지합니다. 계속할까요?'):return
        compare(self,read_file(path).replace('\r\n','\n').replace('\r','\n'),'교정본 대조')
    def archiveNow(self,force=False):
        folder=self.store.option('external','')
        if not folder or not force and self.store.option('copiedDay')==sd.stamp()[:10]:return
        try:
            path=backupCopy(self.store,folder,self.store.option('plainBackup',False))
            self.store.put('copiedDay',sd.stamp()[:10]);self.store.put('copyStatus',sd.stamp()+'  검증 완료\n'+str(path))
            if force:msg(self,'백업과 검증 완료\n'+str(path))
        except Exception as ex:
            self.store.put('copyStatus',sd.stamp()+'  실패\n'+str(ex));self.note('외부 백업 실패')
            msg(self,'외부 백업 실패 / 원고는 PC에 남아 있습니다.\n'+str(ex))
    def archives(self):
        self.guide('archives')
        d,l=dialog(self,'외부 자동 백업',565)
        folder=field(self.store.option('external',''),'폴더를 고르거나 비워서 끄세요.')
        def browse():
            path=QFileDialog.getExistingDirectory(d,'다른 드라이브의 백업 폴더 선택')
            if path:folder.setText(path)
        plain=tick('작품별 TXT도 함께 저장',self.store.option('plainBackup',False))
        l.addLayout(box(folder,btn('폴더 선택',browse)));l.addWidget(plain)
        l.addWidget(label('매일 처음 실행할 때 모든 작품과 기록을 ZIP 하나에 담습니다. 한 날짜의 파일만 있어도 복원할 수 있습니다. 암호화하거나 자동 삭제하지 않습니다. 여유 공간을 확인하세요.','muted',True))
        l.addWidget(label(self.store.option('copyStatus','백업 이력 없음'),'section',True))
        l.addLayout(endrow(d,'저장 후 백업'))
        if not d.exec():return
        self.store.put('external',folder.text().strip());self.store.put('plainBackup',plain.isChecked());self.archiveNow(True)
    def reviewEpisode(self):
        shelf=self.store.option('reviewShelf')
        if not shelf:
            shelf=uuid.uuid4().hex
            self.store.put('reviewShelf',shelf)
        return dict(self.ep,shelf=shelf)
    def mobile(self):
        self.guide('mobile')
        path,_=QFileDialog.getSaveFileName(self,'검토 사본 저장',str(self.ep['pos'])+'화-검토.html','HTML (*.html)')
        if path:atomic(path,reviewPage(self.reviewEpisode()));msg(self,'이 파일에 현재 화 원고가 들어 있습니다. 휴대폰 브라우저에서 열고 메모 파일을 저장한 뒤 PC에서 가져오세요.')
    def readMobile(self):
        self.guide('readMobile')
        path,_=QFileDialog.getOpenFileName(self,'휴대폰 메모 선택','','메모 (*.json)')
        if not path:return
        try:notes=mobileNotes(self.reviewEpisode(),loadPacket(path))
        except ValueError as err:return msg(self,str(err))
        if not ask(self,f"현재 화에 메모 {len(notes)}개를 추가할까요?"):return
        existing={(x['name'],x['body'],x.get('quote')) for x in self.store.records(self.bid,'메모') if x['ep']==self.eid}
        for x in notes:
            if (x['name'],x['body'],x['quote']) not in existing:self.store.record(self.bid,'메모',x,self.eid)
        self.board('메모')
    def transfer(self):
        self.guide('transfer')
        d,l=dialog(self,'기기 간 회차 동기화',545)
        pairs=[r for r in self.store.records(self.bid,'pair') if r['ep']==self.eid]
        pair=pairs[0] if pairs else None
        l.addWidget(label('두 PC 사이에 이번 화의 본문 파일만 주고받습니다. 먼저 원본에서 파일을 만들고 다른 PC의 빈 회차에서 가져오세요. 이후에는 양쪽에서 번갈아 파일을 내보내고 받습니다.','',True))
        l.addWidget(label('본문과 이전 판본이 평문으로 들어 있습니다. 직접 전달한 파일만 사용하세요. 제목, 메모, 설정, 발행 상태는 옮기지 않습니다.','muted',True))
        l.addWidget(label('마지막 교환  '+pair['stamp'] if pair else '아직 연결되지 않은 회차입니다.','section'))
        l.addLayout(box(1,btn('닫기',d.reject),btn('교환 파일 받기',d.accept,role='outline'),btn('파일 만들기',lambda:d.done(2),role='primary')))
        action=d.exec()
        if not action:return
        local=self.ep['body']
        if action==2:
            path,_=QFileDialog.getSaveFileName(self,'회차 교환 파일',str(self.ep['pos'])+'화-'+sd.stamp()[11:].replace(':','')+'.storydot','회차 (*.storydot)')
            if not path:return
            ident=pair['key'] if pair else uuid.uuid4().hex
            base=pair['base'] if pair else local
            packet=dict(version=1,key=ident,base=base,body=local,revision=digest(local),previous=digest(base))
            atomic(path,json.dumps(packet,ensure_ascii=False).encode('utf8'))
            self.store.record(self.bid,'pair',dict(key=ident,base=base,sent=local),self.eid,pair['id'] if pair else None)
            return self.note('교환 파일 저장')
        if readOnly(self):return
        path,_=QFileDialog.getOpenFileName(self,'받은 회차 파일','','회차 (*.storydot)')
        if not path:return
        r=loadPacket(path)
        if not isinstance(r['key'],str) or not all(isinstance(r[k],str) for k in ('body','base')) or digest(r['body'])!=r['revision'] or digest(r['base'])!=r['previous']:
            return msg(self,'파일이 손상되었습니다.')
        if pair and pair['key']!=r['key']:return msg(self,'다른 회차와 연결된 파일입니다.')
        incoming=r['body']
        if not pair and local and local!=incoming:return msg(self,'처음에는 새 빈 회차에서 연결하세요.')
        if pair and r['revision'] in (pair.get('received'),pair.get('sent')):return msg(self,'이미 확인한 판본입니다.')
        # Only merge automatically against a baseline known on this machine.
        base=r['base']
        known=pair and base in (pair['base'],pair.get('sent'))
        proposed=mergeVersions(base,local,incoming) if known else incoming if not pair or local==incoming else None
        if proposed is None:
            self.store.record(self.bid,'장면 서랍',dict(name='동기화 충돌 / 받은 판본',body=incoming),self.eid)
            self.store.snap(self.eid,'동기화 충돌 / 현재 판본')
            msg(self,'같은 구간이 바뀌었거나 공통 판본이 없습니다. 두 사본을 보관했습니다. 적용할 문단을 직접 고르세요.')
            compare(self,incoming,'동기화 충돌')
            if not ask(self,'현재 원고를 유지하고 받은 버전을 확인한 것으로 표시할까요?'):return
        else:
            if not ask(self,f"이번 화 {count(local):,}자에서 {count(proposed):,}자로 동기화할까요? 직전 원고도 보관합니다."):return
            if proposed!=local:
                self.store.snap(self.eid,'동기화 직전');updateText(self,proposed)
        if not self.flush():return
        self.store.record(self.bid,'pair',dict(key=r['key'],base=incoming,received=r['revision']),self.eid,pair['id'] if pair else None)
        self.note('동기화 확인됨')
