from studio_widgets import *
from collections import Counter
import korean as ko

class Review:
    def lookup(self,e=None):
        self.guide('lookup')
        if not self.flush():return
        d,l=dialog(self,'회차 참조',490,460)
        query=field('','회차 번호 또는 제목');ls=QListWidget();pin=tick('다른 화로 이동해도 고정',True)
        l.addWidget(query);l.addWidget(ls);l.addWidget(pin)
        def fill():
            ls.clear();word=query.text().strip()
            for r in self.eps:
                if word and word not in str(r['pos'])+'화 '+r['title']:continue
                it=item(ls,f"{r['pos']}화    {r['title'] or '제목 없음'}",r['id'])
                if r['id']==(e or self.eid):ls.setCurrentItem(it)
            if ls.currentRow()<0:ls.setCurrentRow(0)
        query.textChanged.connect(fill);fill()
        ls.itemDoubleClicked.connect(d.accept);query.returnPressed.connect(d.accept)
        l.addLayout(endrow(d,'옆에서 보기'))
        if d.exec() and data(ls):
            self.pinPreview.setChecked(pin.isChecked());self.preview(data(ls))
    def refBack(self):
        if not self.refStack:return self.tabs.setCurrentIndex(0)
        e,pos,scroll=self.refStack.pop()
        self.preview(e,back=True)
        c=self.pv.textCursor();c.setPosition(min(pos,self.pv.document().characterCount()-1));self.pv.setTextCursor(c)
        self.pv.verticalScrollBar().setValue(scroll)

    def reveal(self,r):
        e=r.get('ep')
        if not e:return
        ep=self.store.ep(e)
        if ep.get('book')!=self.bid:return
        at=sd.locate(ep['body'],r)
        if r.get('quote') and at is None:return msg(self,'원문이 바뀌었거나 후보가 여러 곳입니다. 해당 구절을 다시 선택해 연결하세요.')
        if self.eid==e and at is not None:self.select(at,at+len(r['quote']))
        else:self.preview(e,r.get('quote',''),at)
    def appearances(self,card=None):
        self.guide('appearances')
        if not self.flush():return
        choices={c['name']+' / '+c['kind']+' #'+str(c['id']):c for c in self.usable if c['kind']!='사전'}
        if not choices:return msg(self,'설정과 사전에서 인물이나 아이템을 등록하세요.')
        if not card:
            card=choices.get(pick(self,'등장 기록',list(choices)))
            if not card:return
        d,l=dialog(self,'등장 기록 / '+card['name'][:20],710,560)
        later=tick('이후 회차 포함');ignored=tick('제외한 위치 보기');ls=QListWidget();excerpt=reader(height=78)
        l.addLayout(box(later,ignored,1));l.addWidget(ls,2);l.addWidget(excerpt,1)
        lookup=ko.Names(self.usable)
        positions={}
        def fill():
            positions.clear()
            keep=ls.currentRow();ls.clear()
            tags=[r for r in self.store.records(self.bid,'등장') if r.get('card')==card['id']]
            for ep in self.eps:
                if not later.isChecked() and ep['pos']>self.ep['pos']:break
                s=ep['body'];e=ep['id']
                hits={(x,n):('동명 확인' if amb else '언급 후보') for x,n,amb in lookup.find(s).get(card['id'],[])}
                # Old libraries can contain several tags per occurrence. Newest wins.
                for tag in reversed(tags):
                    if tag['ep']!=e:continue
                    pos=sd.locate(s,tag)
                    if pos is not None:
                        hits[pos,tag['quote']]=tag['role']
                        positions[e,pos,tag['quote']]=tag['id']
                for (i,q),role in sorted(hits.items()):
                    if role=='제외' and not ignored.isChecked():continue
                    excerptText=s[max(0,i-100):i+len(q)+110]
                    item(ls,f"{ep['pos']}화    {role}    {q}    "+s[max(0,i-13):i+39].replace('\n',' '),(e,i,q,excerptText))
            ls.setCurrentRow(min(max(0,keep),ls.count()-1))
            if not ls.count():excerpt.setPlainText('찾은 구절이 없습니다. 본문을 선택하고 직접 연결할 수 있습니다.')
        def tag(role):
            if role=='직접 연결':
                e=self.eid;where=mark(self)
                i=index(self.ep['body'],self.editor.textCursor().selectionStart())
                if not where['quote']:return msg(d,'원고에서 연결할 구절을 먼저 선택하세요.')
            else:
                if not data(ls):return
                e,i,q,_=data(ls);where=sd.anchor(self.store.ep(e)['body'],i,i+len(q))
            existing=positions.get((e,i,where['quote']))
            self.store.record(self.bid,'등장',dict(where,card=card['id'],role=role),e,existing);fill()
        ls.currentRowChanged.connect(lambda *_:excerpt.setPlainText(data(ls)[3] if data(ls) else ''))
        later.toggled.connect(fill);ignored.toggled.connect(fill);ls.itemDoubleClicked.connect(d.accept);fill()
        l.addLayout(endrow(d,'옆에서 보기',*[btn(x,partial(tag,x),role='outline') for x in ['직접 등장','단순 언급','제외','직접 연결']]))
        if d.exec() and data(ls):
            e,i,q,_=data(ls);self.preview(e,q,i)

    def changeNames(self):
        self.guide('changeNames')
        if not self.flush():return
        d,l=dialog(self,'인물 이름 변경',790,545)
        src=field(selected(self),'현재 이름');dst=field('','새 이름')
        ls=QListWidget();note=label('변경 후보를 찾고 원하는 위치만 체크하세요. 제목, 메모, 발행 원고는 유지합니다.','muted',True)
        def undo():
            if ask(d,'마지막 이름 변경 전체를 취소할까요? 변경 이후 다른 수정이 있는 회차는 먼저 확인해야 합니다.'):
                self.store.undoBatch(self.bid);self.loadSaved(self.eid);self.cloud.edited();d.reject()
        def run():
            ls.clear();old,new=src.text().strip(),dst.text().strip()
            if not old or not new or new==old:return
            for c in self.cards:
                if c['kind']!='인물':continue
                if old in ko.aliases(c)[1:]:
                    aliases=''.join(new if x.strip()==old else x for x in regex.split(r'([,\n])',c['aliases']))
                    tableItem(ls,f"별칭 / {c['name']}    {old} → {new}",('card',c['id'],c['aliases'],aliases,'aliases'))
                if c['name']==old:tableItem(ls,f"인물 카드 #{c['id']}    {old} → {new}    {c['detail'][:35]}",('card',c['id'],old,new))
            for ep in self.eps:
                if ep['state']=='발행':continue
                body=ep['body']
                for m in regex.finditer(r'(?<![\p{L}\p{N}_])'+regex.escape(old),body):
                    a,b=m.span()
                    if not ko.TAIL.match(body,b):continue
                    left,right,review=sd.inflect(new,body[b:])
                    start=body[max(0,a-18):a];end=body[b+len(left):b+len(left)+25]
                    tableItem(ls,f"{ep['pos']}화    "+('조사 확인    ' if review else '')+start+old+left+' → '+new+right+end,('body',ep['id'],a,b+len(left),new+right))
            note.setText(f'후보 {ls.count()}개 / 동명이인과 받침을 확인하세요. 별칭은 자동 변경하지 않습니다.')
        src.textChanged.connect(ls.clear);dst.textChanged.connect(ls.clear)
        l.addLayout(box(src,label('→'),dst,btn('후보 찾기',run,'search','outline')))
        l.addWidget(note);l.addWidget(ls)
        def switchAll():
            chosen=not bool(checked(ls))
            for i in range(ls.count()):ls.item(i).setCheckState(Qt.Checked if chosen else Qt.Unchecked)
        l.addLayout(endrow(d,'선택 변경',btn('전체 선택 또는 해제',switchAll),btn('직전 변경 취소',lambda:safe(d,undo))))
        if not d.exec() or not checked(ls):return
        cardEdits=[];changes={}
        for kind,e,*part in checked(ls):
            if kind=='card':cardEdits.append((e,*part))
            else:changes.setdefault(e,[]).append(part)
        edits=[]
        for e,ch in changes.items():
            before=after=self.store.ep(e)['body']
            for a,b,v in sorted(ch,reverse=True):after=after[:a]+v+after[b:]
            edits.append((e,before,after))
        if ask(self,f'선택한 원고 {len(edits)}화와 인물 카드 {len(cardEdits)}개를 변경할까요?'):
            self.store.batch(self.bid,edits,cardEdits);self.loadSaved(self.eid)
            if edits:self.cloud.edited()

    def repeatMap(self):
        self.guide('repeatMap')
        d,l=dialog(self,'반복 표현 지도',800,565)
        scope=combo(['이번 화','이전 화와 함께','작품 전체']);mode=combo(['어절','두 어절','문단 첫머리','직접 찾기'])
        key=field(selected(self),'직접 찾을 표현');speaker=field('','말버릇 예외 인물')
        words=QListWidget();hits=QListWidget();status=label('','muted',True)
        counts={};show=tick('예외 포함',False)
        def render():
            hits.clear()
            exceptions={}
            for r in self.store.records(self.bid,'말버릇'):
                if r['quote']!=data(words):continue
                key=(r['ep'],sd.locate(self.store.ep(r['ep'])['body'],r))
                exceptions.setdefault(key,[]).append(r['who'])
            for ep,start,txt in counts.get(data(words),[]):
                s=ep['body'];where=sd.anchor(s,start,start+len(txt))
                excepted=exceptions.get((ep['id'],start),[])
                if excepted and not show.isChecked():continue
                if hits.count()>=500:break
                item(hits,f"{ep['pos']}화  "+('예외 '+','.join(excepted)+'   ' if excepted else '')+s[max(0,start-16):start+38].replace('\n',' '),dict(where,ep=ep['id']))
        def build():
            words.clear();hits.clear();counts.clear()
            eps=[[self.ep],self.eps[max(0,self.ep['pos']-2):self.ep['pos']],self.eps][scope.currentIndex()]
            pattern=[r'[\p{L}0-9]{2,}',r'\w+ +\w+',r'(?m)^[“「"]?\w+',regex.escape(key.text())][mode.currentIndex()]
            if not pattern:return
            speech=total=0
            for ep in eps:
                s=ep['body'];total+=len(s)
                speech+=sum(len(m[0]) for m in regex.finditer(r'“[^”\n]+”|"[^"\n]+"|「[^」\n]+」',s))
                for m in regex.finditer(pattern,s,overlapped=mode.currentIndex()==1):
                    if mode.currentIndex()==1 and m.start() and s[m.start()-1].isalnum():continue
                    counts.setdefault(m[0],[]).append((ep,m.start(),m[0]))
            for term,v in sorted(counts.items(),key=lambda x:-len(x[1])):
                if len(v)>1 or mode.currentIndex()==3:item(words,f'{len(v)}회    {term}',term)
                if words.count()>=300:break
            status.setText(f'따옴표 대사 약 {speech*100//max(1,total)}% / 빈도순 최대 300개 / 위치 최대 500개 / 말버릇은 해당 위치만 숨깁니다.')
            words.setCurrentRow(0)
        def exempt():
            if not data(hits) or not speaker.text().strip():return msg(d,'표현 위치와 인물 이름을 지정하세요.')
            v=data(hits);e=v.pop('ep');self.store.record(self.bid,'말버릇',dict(v,who=speaker.text().strip()),e);render()
        def custom(*_):mode.setCurrentIndex(3)
        key.textEdited.connect(custom)
        show.toggled.connect(render)
        l.addLayout(box(scope,mode,key,show,btn('분석',build,role='outline')));l.addWidget(status)
        l.addLayout(box((words,2),(hits,5)),1)
        l.addLayout(endrow(d,'위치 열기',speaker,btn('말버릇으로 표시',exempt)))
        words.currentRowChanged.connect(render);hits.itemDoubleClicked.connect(d.accept);build()
        if d.exec() and data(hits):self.reveal(data(hits))
