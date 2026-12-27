from studio_widgets import *

# Fields describe editable author data. Internal links always store episode IDs.
SCHEMAS={
'메모':[('state','진행',['할 일','완료','보류'])],
'제보':[('state','처리',['접수','반영','보류','의도된 표현']),('fromwho','제보자 또는 편집자','선택 입력'),('fix','수정 제안','수정할 내용')],
'장면 서랍':[('variant','구분','대안 결말 A, 삭제한 대사 등')],
'수첩':[('link','자료 위치','파일 경로나 링크')],
'재개':[('next','다음에 쓸 한 줄','다음 장면의 첫 행동이나 대사')],
'사실':[('who','인지 인물','여러 명은 쉼표로 구분'),('learn','인지 시점','ep'),('reveal','독자 공개','ep'),('state','분류',['확정','추측','의도한 거짓말','회상'])],
'사건':[('when','작중 시각','예시  003일 14시 / 사흘 뒤 / 미정'),('who','인물','여러 명은 쉼표로 구분'),('place','장소','발생 장소'),('age','당시 나이','인물과 나이'),('state','서술',['현재','회상','동시 진행'])],
'호칭':[('who','화자','말하는 인물'),('to','청자','듣는 인물'),('tone','호칭과 말투','스승님 / 존댓말'),('avoid','확인할 표현','여러 개는 쉼표로 구분')],
'상태':[('who','대상 인물','보유자'),('op','변화',['확정','획득','소모','미상']),('amount','수량','int'),('unit','단위','개, 골드, 레벨 등')],
'장면':[('order','기획 순서','int'),('who','시점 인물','여러 명은 쉼표로 구분'),('place','장소','장면의 무대'),('aim','목적','인물이 원하는 것'),('tension','갈등과 전환','장애물과 전환점'),('end','예정 결말','계획한 마지막 한 줄'),('actual','실제 요약','원고에서 달라진 내용'),('link','자료 위치','파일 경로나 링크')],
'관계':[('who','인물','시작 인물'),('to','연결 대상','상대 인물이나 자료명'),('link','파일 또는 주소','자료 위치만 저장합니다.')],
'복선 단서':[('card','복선','card'),('state','역할',['처음 심기','중간 단서','회수 근거','의도적 보류'])],
'단축어':[],
'AI 기록':[],
'말버릇':[('who','인물','이름')]
}
INFO={
'메모':'원고에서 문장을 먼저 선택하면 해당 위치에 메모가 연결됩니다. 본문과 별도로 보관합니다.',
'제보':'원문을 선택한 후 제보와 수정 제안을 기록하세요. 같은 구절의 제보는 모아서 표시합니다.',
'장면 서랍':'선택한 부분을 복사해 보관합니다. 꺼내 쓰기는 현재 선택 영역을 바꾸거나 커서에 삽입합니다.',
'수첩':'어느 작품에도 속하지 않는 개인 메모입니다. 작품으로 복사하면 장면 서랍에도 남습니다.',
'사실':'발생 회차를 고르고 독자와 등장인물이 언제 알게 됐는지 따로 적습니다. 인지 시점이 다르면 기록을 나누세요.',
'사건':'작중 시각은 글자 순서로 정렬됩니다. 알려진 날짜는 같은 형식으로 적으세요. 상대 시간은 직접 확인합니다.',
'상태':'제목에 소지품 또는 능력치 이름을 적으세요. 첫 수치가 없으면 미상으로 유지합니다. 이전은 소모와 획득을 각각 기록합니다.',
'장면':'기획 순서를 바꿔도 원고 순서는 바뀌지 않습니다. 제목만으로도 시작할 수 있습니다.',
'관계':'검색란에 이름을 입력하면 해당 인물과 직접 연결된 관계와 자료만 남습니다. 외부 링크는 자동으로 열지 않습니다.',
'단축어':'제목에는 단축어를, 본문에는 삽입할 틀을 넣으세요. {선택}은 선택 영역, {}는 Tab으로 이동할 빈칸입니다.',
'호칭':'원고에서 대사를 선택하고 관계를 고른 뒤 대사 점검을 누르세요. 해당 화까지 등록한 규칙만 비교합니다.',
'AI 기록':'요청 당시의 본문과 의견입니다. 수정한 원고에 자동으로 반영되지 않습니다.',
'복선 단서':'원고에서 단서를 선택한 뒤 기존 복선과 연결하세요. 회수 상태 변경은 작가가 직접 결정합니다.'
}
def description(r,positions):
    text=[]
    if not r.get('ep'):text.append(r.get('created',r['stamp']))
    if r.get('ep'):text.append(str(positions.get(r['ep'],'?'))+'화    /    '+r['stamp'])
    for key,title,mode in SCHEMAS.get(r['kind'],[]):
        if mode=='card':continue
        v=r.get(key,'')
        if mode=='ep':v=str(positions[v])+'화' if v in positions else '미정'
        if v!='':text.append(f'{title}    {v}')
    if r.get('quote'):text.append('\n원문\n'+r['quote'])
    text.append('\n'+r.get('body',''))
    return '\n'.join(text)

class Records:
    def editRecord(self,kind,old=None,seed=None):
        self.guide(self.recordGuides.get(kind))
        d,l=dialog(self,kind+(' 수정' if old else ' 추가'),550,reusable=True)
        try:return self._editRecord(d,l,kind,old,seed)
        finally:d.deleteLater()

    def _editRecord(self,d,l,kind,old,seed):
        old=old or {};value=old or seed or {}
        scope=None if kind=='수첩' else self.bid
        anchored=kind in ('메모','제보','복선 단서','장면 서랍','사건','사실','장면','상태','호칭')
        fixed=kind in ('수첩','단축어')
        f=QFormLayout();f.setHorizontalSpacing(18);f.setVerticalSpacing(8)
        name=field(value.get('name',''),'항목 이름' if kind!='상태' else '예시  치유 물약');f.addRow('제목',name)
        if not fixed:
            ep=epPicker(self.eps,value.get('ep',self.eid));f.addRow('발생 회차' if kind=='사실' else '회차',ep)
        controls={};widgets={}
        for key,cap,mode in SCHEMAS[kind]:
            v=value.get(key)
            if mode=='ep':w=epPicker(self.eps,v,True);read=w.currentData
            elif mode=='card':
                w=combo([])
                for c in self.cards:
                    if c['kind']=='복선':w.addItem(c['name'],c['id'])
                if not w.count():return msg(self,'먼저 설정과 사전에서 복선을 하나 등록하세요.')
                w.setCurrentIndex(max(0,w.findData(v)));read=w.currentData
            elif mode=='int':w=number(0,999999999,v or 0);read=w.value
            elif isinstance(mode,list):w=combo(mode);choose(w,v or mode[0]);read=w.currentText
            else:w=field(v or '',mode);read=w.text
            f.addRow(cap,w);controls[key]=read;widgets[key]=w
        l.addLayout(f)
        where={k:value.get(k,'') for k in ('quote','left','right')}
        where.update({k:value[k] for k in ('repeated','revision','offset') if k in value})
        attached=value.get('ep',self.eid)
        if anchored:
            if not old and selected(self):where=mark(self)
            quote=label(where['quote'][:80] or '연결한 구절 없음','muted',True)
            def attach():
                nonlocal attached
                attached=self.eid
                where.clear();where.update(mark(self));ep.setCurrentIndex(ep.findData(self.eid))
                quote.setText(where['quote'][:80] or '구절 연결 해제')
            l.addLayout(box((quote,1),btn('선택 구절로 연결' if selected(self) else '연결 해제',attach,role='outline')))
        default=selected(self) if kind in ('장면 서랍','수첩','단축어') else ''
        body=area(value.get('body',default),'내용이나 참고할 예문을 적으세요.',75);body.setMaximumHeight(145);l.addWidget(body)
        if kind in ('수첩','관계','장면'):
            def browse():
                p,_=QFileDialog.getOpenFileName(d,'자료 파일 선택')
                if p:widgets['link'].setText(p)
            l.addWidget(btn('자료 위치 찾기',browse,role='outline'))
        l.addLayout(endrow(d,'저장'))
        while d.exec():
            fields={k:read() for k,read in controls.items()}
            title=name.text().strip() or body.toPlainText().strip()[:32] or where['quote'][:32]
            if not title or (kind=='단축어' and (not body.toPlainText() or not name.text().strip())):
                msg(self,'제목을 적어 주세요. 단축어는 삽입할 내용도 필요합니다.');continue
            e=None if fixed else ep.currentData()
            if where['quote'] and e!=attached:
                if not ask(self,'회차가 달라 연결한 문장을 해제할까요?'):continue
                where={'left':'','quote':'','right':''}
            if kind=='수첩':fields['created']=old.get('created') or old.get('stamp') or sd.stamp()
            fields.update(name=title,body=body.toPlainText(),**where)
            if kind=='관계' and not fields['link'] and not fields['to']:msg(self,'연결 대상 또는 자료를 적으세요.');continue
            self.store.record(scope,kind,fields,e,old.get('id'))
            return True
        return False

    def board(self,kind):
        self.guide(self.recordGuides.get(kind))
        if not self.flush():return
        scope=None if kind=='수첩' else self.bid
        d,l=dialog(self,kind+'  /  '+('개인 보관함' if scope is None else self.book['title'][:24]),850,595)
        if kind in INFO:l.addWidget(label(INFO[kind],'muted',True))
        pos={r['id']:r['pos'] for r in self.eps};eps={r['id']:r for r in self.eps}
        at=self.ep['pos'];q=field('','제목과 내용 검색' if kind!='관계' else '인물 또는 연결 대상 이름')
        ls=QListWidget();body=reader();status=label('','muted',True)
        future=tick('이후 회차 포함',kind in ('장면','사건','메모','제보','재개','장면 서랍','복선 단서'))
        future.setVisible(kind not in ('수첩','단축어'))
        settings={'사실':['작가','독자'],'사건':['서술 순서','작중 시각'],'메모':['전체','할 일','보류','완료'],'장면':['기획 순서','회차 순서'],'제보':['전체','접수','반영','의도된 표현','보류']}
        pickmode=combo(settings.get(kind,['전체']));pickmode.setVisible(kind in settings)
        if kind=='사실':pickmode.setEditable(True)
        pickmode.setMinimumWidth(125)
        l.addLayout(box(q,pickmode,future));l.addLayout(box((ls,5),(body,6),gap=12),1);l.addWidget(status)
        def update(*_):
            r=data(ls)
            if r is None:return body.setPlainText('아직 표시할 기록이 없습니다.')
            text=description(r,pos)
            if r.get('quote') and sd.locate(eps[r['ep']]['body'],r,editing=kind=='제보') is None:text='[원문 대조 필요]\n'+text
            if kind=='AI 기록':
                changes=sd.blocks(r['sourceText'],eps[r['ep']]['body'])
                details='\n\n바뀐 문단\n'+'\n'.join(f"{i+1}번째부터 {j-i}줄 → {len(v)}줄" for i,j,v in changes) if changes else ''
                text=('본문 변경됨' if eps[r['ep']]['body']!=r['sourceText'] else '요청 당시 본문과 같음')+'\n'+text+details+'\n\n요청 당시 원고\n'+r['sourceText']+'\n\n작가 판단\n'+r.get('feedback','미기록')
            if kind=='제보' and r.get('quote'):
                count=sum(z['ep']==r['ep'] and z.get('quote')==r['quote'] for z in self.store.records(scope,kind))
                if count>1:text=f'같은 구절에 접수된 의견 {count}개\n'+text
            if kind in ('관계','장면','수첩') and r.get('link'):
                p=Path(r['link'])
                if p.is_absolute() and not str(p).startswith('\\\\') and not p.exists():text+='\n파일 위치 확인 필요'
            body.setPlainText(text)
        def fill(*_):
            rows=self.store.records(scope,kind);mode=pickmode.currentText()
            if kind=='사실':
                names=sorted({x.strip() for r in rows for x in r['who'].split(',') if x.strip()})
                with QSignalBlocker(pickmode):
                    for name in names:
                        if pickmode.findText(name)<0:pickmode.addItem(name)
            if not future.isChecked():rows=[r for r in rows if pos.get(r['ep'],0)<=at]
            if kind=='사실':rows=[r for r in rows if sd.visible(r,pos,len(pos) if future.isChecked() else at,mode)]
            if kind in ('메모','제보') and mode!='전체':rows=[r for r in rows if r['state']==mode]
            query=q.text().casefold().strip()
            def matches(r):
                if not query:return True
                if kind=='관계':return query in (r['who']+' '+r['to']).casefold()
                return query in (r.get('name','')+' '+description(r,pos)).casefold()
            rows=[r for r in rows if matches(r)]
            if kind in ('사건','장면','상태','제보','복선 단서'):
                rows.sort(key=lambda r:(pos[r['ep']],r['id']))
            if mode=='작중 시각':rows.sort(key=lambda r:r['when'] or '힣')
            if mode=='기획 순서':rows.sort(key=lambda r:r['order'])
            if kind=='제보':rows.sort(key=lambda r:(r['ep'],r.get('quote','')))
            ls.clear()
            for r in rows:
                name=r['name']
                if kind=='사건':name=r['when']+'   '+name
                if kind=='장면':name=str(r['order'])+'   '+name
                if kind=='관계':name=r['who']+' → '+r['to']+'   '+name
                if kind=='복선 단서':name=next((c['name'] for c in self.cards if c['id']==r['card']),'')+' / '+name
                if kind=='제보':name=r.get('quote','')[:13]+'   '+name
                if kind=='상태':name=f"{r['who']}  {name}  {r['op']} {r['amount']}{r['unit']}"
                prefix=f"{pos[r['ep']]}화  " if r['ep'] else ''
                item(ls,prefix+r.get('state','')+'   '+name.replace('\n',' ')[:95],r)
            ls.setCurrentRow(0);update()
            status.setText(f'{len(rows)}건')
            if kind=='사건':status.setText('같은 시각 다른 장소 확인    '+' / '.join(sd.clashes(rows)[:3]) if sd.clashes(rows) else '일치하는 작중 시각과 인물의 장소를 비교합니다.')
            if kind=='상태':status.setText('누적    '+'    /    '.join(f"{k[0]} {k[1]}  {v if v is not None else '미상'}" for k,v in sd.assets(rows).items())[:185])
        ls.currentRowChanged.connect(update);q.textChanged.connect(fill);future.toggled.connect(fill);pickmode.currentTextChanged.connect(fill)
        def edit(new):
            if new or data(ls):
                if self.editRecord(kind,None if new else data(ls)):fill()
        def delete():
            if data(ls) and ask(d,'선택한 기록을 삭제할까요? 원고는 유지됩니다.'):
                self.store.forget(scope,data(ls)['id']);fill()
        def act(fn):
            r=data(ls)
            if r:d.reject();fn(r)
        buttons=[]
        if kind!='AI 기록':buttons.extend([btn('추가',partial(edit,True),role='primary'),btn('수정',partial(edit,False),role='outline')])
        buttons.append(btn('삭제',delete))
        if kind not in ('수첩','단축어','AI 기록'):buttons.append(btn('위치',lambda:act(self.reveal)))
        if kind in ('단축어','장면 서랍'):
            buttons.append(btn('꺼내 쓰기',lambda:act(lambda r:self.insertTemplate(r['body'],kind=='단축어'))))
        if kind=='장면 서랍':
            def alternatives():
                one=data(ls)
                if not one:return
                refs={f"{ls.item(j).text()}  #{j+1}":ls.item(j).data(Qt.UserRole) for j in range(ls.count()) if j!=ls.currentRow()}
                if not refs:return msg(d,'비교하려면 두 가지 이상의 장면이 필요합니다.')
                two=refs.get(pick(d,'함께 볼 장면',list(refs)))
                if not two:return
                window,row=dialog(d,'두 장면 비교',760,460)
                row.addLayout(box(*(col(label(r['name'][:24],'bold'),reader(r['body'])) for r in (one,two))),1)
                finish(window)
            buttons.append(btn('두 안 비교',alternatives))
        if kind=='장면':
            def comparePlans():
                rows=[ls.item(j).data(Qt.UserRole) for j in range(ls.count())]
                changes=[r for r in rows if r['end'].strip()!=r['actual'].strip()]
                if not changes:return msg(d,'표시할 차이가 없습니다.')
                window,row=dialog(d,'계획과 실제가 다른 장면',720,480)
                def side(field):return reader('\n\n'.join(r['name']+'\n'+(r[field] or '미작성') for r in changes))
                row.addLayout(box(col(label('예정 결말','bold'),side('end')),col(label('실제 요약','bold'),side('actual'))),1)
                finish(window)
            buttons.append(btn('차이 보기',comparePlans))
        if kind=='수첩':
            def copy():
                r=data(ls)
                if r:
                    self.store.record(self.bid,'장면 서랍',dict(name=r['name'],body=r['body']+'\n'+r.get('link',''),variant='수첩'),self.eid)
                    status.setText('현재 작품의 장면 서랍에 복사했습니다.')
            buttons.append(btn('작품으로 복사',copy))
        if kind=='호칭':
            def check():
                r=data(ls)
                if not r or not selected(self):return msg(d,'먼저 본문에서 대사를 선택하세요.')
                if pos[r['ep']]>at:return msg(d,'현재 화보다 뒤의 규칙입니다.')
                bad=[x.strip() for x in r['avoid'].split(',') if x.strip() and x.strip() in selected(self)]
                showText(d,'화자와 청자 확인',r['who']+' → '+r['to']+'\n'+r['tone']+'\n'+r['body']+'\n\n'+selected(self)+'\n\n확인할 표현    '+(', '.join(bad) or '없음'))
            buttons.append(btn('대사 점검',check))
        if kind in ('관계','장면','수첩'):
            def image():
                path=Path((data(ls) or {}).get('link',''))
                if not path.is_absolute() or str(path).startswith('\\\\') or path.suffix.lower() not in ('.jpg','.png','.jpeg','.bmp') or not path.is_file():
                    return msg(d,'이 PC에 저장된 PNG, JPG 또는 BMP 그림을 선택하세요.')
                source=QImageReader(str(path));source.setAutoTransform(True);dims=source.size()
                if not dims.isValid() or dims.width()*dims.height()>45000000:return msg(d,'그림 크기를 확인하세요.')
                dims.scale(720,470,Qt.KeepAspectRatio);source.setScaledSize(dims)
                pic=source.read()
                if pic.isNull():return msg(d,'그림을 열 수 없습니다.')
                window,row=dialog(d,'자료 그림',500)
                view=QLabel();view.setAlignment(Qt.AlignCenter);view.setPixmap(QPixmap.fromImage(pic).scaled(720,470,Qt.KeepAspectRatio,Qt.SmoothTransformation));row.addWidget(view)
                finish(window)
            buttons.append(btn('그림 보기',image))
        if kind=='관계':
            def graph():
                r=data(ls)
                if not r:return
                name=r['who'];edges=[x for x in self.store.records(self.bid,kind) if name in (x['who'],x['to']) and (future.isChecked() or pos[x['ep']]<=at)]
                showText(d,name+'의 관계','\n'.join(('├─ ' if i<len(edges)-1 else '└─ ')+x['who']+' → '+x['to']+'   /   '+x['name'] for i,x in enumerate(edges)))
            buttons.append(btn('관계 펼치기',graph))
        if kind=='AI 기록':
            def annotate():
                r=data(ls)
                if not r:return
                note,ok=QInputDialog.getMultiLineText(d,'작가 판단','채택하거나 보류한 이유',r.get('feedback',''))
                if ok:
                    fields={k:v for k,v in r.items() if k not in ('id','ep','book','kind','stamp')}
                    fields['feedback']=note
                    at=ls.currentRow()
                    self.store.record(scope,kind,fields,r['ep'],r['id']);fill();ls.setCurrentRow(at)
            buttons.append(btn('판단 기록',annotate))
        if kind=='제보':
            def fix(r):
                if r['ep']!=self.eid or not r.get('fix') or readOnly(self):return msg(self,'같은 회차에서 수정 제안과 연결한 원문을 확인하세요.')
                body=self.editor.toPlainText()
                i=sd.locate(body,r,editing=True)
                if i is None:return msg(self,'현재 원문을 확인하고 다시 연결하세요.')
                line=body.count('\n',0,i)+1
                around=body[max(0,i-30):i]+'【'+r['quote']+'】'+body[i+len(r['quote']):i+len(r['quote'])+30]
                if ask(self,f"{self.ep['pos']}화 {line}문단\n{around}\n\n→ "+r['fix']+'\n이 위치를 수정할까요?'):
                    if self.eid!=r['ep'] or self.readonly or body!=self.editor.toPlainText():
                        return msg(self,'원고가 변경됐습니다. 수정 위치를 다시 확인하세요.')
                    self.store.snap(self.eid,'제보 반영 직전')
                    self.select(i,i+len(r['quote']));self.editor.insertPlainText(r['fix'])
                    if self.flush():self.store.record(self.bid,kind,dict(name=r['name'],quote=r['quote'],body=r['body'],fromwho=r['fromwho'],fix=r['fix'],state='반영'),self.eid,r['id'])
            buttons.append(btn('수정안 반영',lambda:act(fix)))
        if kind=='재개':
            buttons.append(btn('이 화로 이동',lambda:act(lambda r:self.openEp(r['ep']))))
        fill();finish(d,*buttons)
    def insertTemplate(self,template,expand=True):
        if readOnly(self):return
        c=self.editor.textCursor()
        if expand:
            start=c.selectionStart()
            if template in ('“{선택}”','「{선택}」','‘{선택}’','"{선택}"') and selected(self).startswith(template[0]) and selected(self).endswith(template[-1]):return
            text=template.replace('{}','▢').replace('{선택}',selected(self))
        else:text=template
        c.beginEditBlock();c.insertText(text);c.endEditBlock();self.editor.setTextCursor(c)
        if expand and '▢' in text:
            c.setPosition(start);self.editor.setTextCursor(c);self.nextField()
        self.editor.setFocus()
    def nextField(self):
        c=self.editor.document().find('▢',self.editor.textCursor().selectionEnd())
        if not c.isNull():self.editor.setTextCursor(c);return True
        return False
    def clues(self):
        self.guide('clues')
        pos={e['id']:e['pos'] for e in self.eps};episodes={e['id']:e for e in self.eps}
        records=self.store.records(self.bid,'복선 단서');items=[]
        for c in self.cards:
            if c['kind']!='복선':continue
            status=c['status'];due=c['target']
            if status=='진행 중' and due and due<self.ep['pos']:status='예정 초과'
            points=[r for r in records if r.get('card')==c['id']]
            if c['source'] and c['quote']:points.append(dict(ep=c['source'],state='원문',quote=c['quote']))
            lines=[c['detail']]
            for r in sorted(points,key=lambda r:pos[r['ep']]):
                changed=sd.locate(episodes[r['ep']]['body'],r) is None
                lines.append(f"{pos[r['ep']]}화 {r['state']}  "+('구절 확인 필요' if changed else '')+'\n'+r['quote'])
            items.append((f"{status}   {str(due)+'화' if due else '미정'}    "+c['name'],(c,'\n\n'.join(lines))))
        recordsView(self,'복선 회수 목록',items,lambda row:row[1],buttons=[('설정과 회수 상태',lambda row:self.cardEdit(row[0])),('단서 추가',lambda row:self.editRecord('복선 단서',seed={'card':row[0]['id']}))],helptext='회수 예정은 회차를 옮기면 함께 바뀝니다. 단서 기록과 회수 확정은 별도입니다.')
