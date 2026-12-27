"""Offline, extractive notes for the current book. Suggestions never modify source text."""
import re
import sqlite3
from collections import defaultdict
from ui import *
import korean as ko

# Match explicit headings first. In prose, prefer existing settings and aliases
# over guesses. Keep quoted sentences verbatim so the source can be reopened.
CUES=[
    ('할 일',r'다음\s*화|다음\s*장면|수정할|고칠|확인할|보완|추가할|해야\s*함|회수\s*예정|TODO'),
    ('복선',r'복선|단서|수상한|숨겨진|비밀|정체|흔적|의문|낯익은|미스터리'),
    ('세계관',r'세계관|법칙|규칙|금지|대가를|마법|저주|절대로|해서는 안|할 수 없'),
    ('인물',r'본명|별명|성격|외모|말투|출신|가족|관계|친구|형제|동생|언니|누나|스승|제자'),
    ('아이템',r'열쇠|편지|반지|목걸이|유물|보물|무기|아이템'),
    ('장소',r'도시|마을|왕궁|광장|학교|도서관|정거장|기차역|숲속|던전'),
    ('사건',r'발견|결심|약속|사라졌|사라지|죽었|죽음|잃었|도착|떠났|만났|건넸|받았|알게 됐|깨달|그러나|결국|갑자기'),
    ('시간',r'\d+\s*(?:년|월|일|시|분)|어제|오늘|내일|새벽|한밤|지난밤|그날|다음 날|년 전')]
CUES=[(k,re.compile(p,re.I)) for k,p in CUES]
HEADER=re.compile(r'^\s*(?:[-*•]\s*)?(?:\[([^\]\n]{1,28})\]|([^:\n]{1,24})[：:](?!\d|/))\s*(.+)$')
STOP=re.compile(r'(?<=[.!?。…”」])\s+')
def compact(text):
    return ' '.join(text.split())
def short(text,n=32):
    text=compact(text)
    return text if len(text)<=n else text[:n-1]+'…'

# A duration in a biography is not a story date. Identify profile attributes
# before routing the sentence to the general story categories.
PROFILE=[
    ('경력',r'경력|근속|경험이\s*\d+년|(?:\d+|[일이삼사오육칠팔구십]+)\s*년\s*차|[0-9]+\s*년(?:째|간).{0,14}(?:일하|근무|종사|활동)'),
    ('나이',r'나이|연령|생년월일|(?:\d+|스물\w*|서른\w*|열[한두세네다여일아]\w*)\s*살|\b\d{1,3}\s*세(?!기)'),
    ('직업',r'직업|근무|종사|재직|일하고 있|일했다|로 일하|입사|퇴사|직책|담당자|직장인|(?:회사원|사원|직원|연구원)(?:이|으|인|으?로|이며|이다|$)|(?:운영자|관리자|개발자|기사단장|기사|마법사|용병|교사|의사|형사|간호사|교수|연구원|탐정|사냥꾼|상인|대장장이|학생)(?:[를을](?:\s*하|\s*맡)|(?:였|이며|이다|로서|입니다|인\s|다[.!]|이었|이자))'),
    ('소속',r'소속|출신|일원|단원|길드원|구성원|조직원|동아리 부장|부대장|팀장|직위|계급'),
    ('외모',r'외모|생김새|머리[색칼]|눈동자|눈빛이|머리카락|금발|흑발|은발|적발|장발|단발|체격|체형|키[가는]\s*\d+|흉터'),
    ('성격',r'성격|성향|기질|내성적|외향적|겁쟁이|말투|버릇|습관|과묵|낙천적|무뚝뚝'),
    ('관계',r'가족|관계|친구|형제|동생|언니|누나|스승|제자|남매|자매|부모|아버지|어머니|연인|약혼자|소꿉친구'),
    ('이름',r'본명|별명|가명|호칭|이름[은이]|불리는|(?:이?라고|이라)\s*부[르른를]'),
    ('능력',r'특기|주특기|전투력|고유 능력|특수 능력|전문 분야|약점|재능'),
    ('설정',r'(?:캐릭터|인물)\s*(?:설정|소개|정보|카드|프로필)|^(?:캐릭터|인물)\s*[:：]|주인공|조연|히로인|악역|조력자|프로필|등장인물')]
PROFILE=[(topic,re.compile(pattern)) for topic,pattern in PROFILE]
SELF_NAME=re.compile(r'(?:^|[\s“"])(?:내|제|나의|저의)\s*(?:이름|본명)은\s*([가-힣A-Za-z]{2,12}?)(?:이다|입니다|야|이야|이라(?:고)?|라고)?(?=[.!,?。…\s]|$)')
SELF=re.compile(r'(?:^|[\s“"])(?:나[는도가의를]|내[가게]|저[는도가를]|제가|나의|저의|내 |제 )')
def narrator(text):
    names=set(SELF_NAME.findall(text))
    return names.pop() if len(names)==1 else ''
def attribute(sentence):
    return next((topic for topic,pattern in PROFILE if pattern.search(sentence)),'')
def profile_name(sentence,speaker='',intro=False):
    own=SELF_NAME.search(sentence)
    if own:return own[1]
    if speaker and (SELF.search(sentence) or intro):return speaker
    m=re.match(r'^([가-힣]{2,5}|[A-Z][a-z]{1,12})(?:은|는|의|가|이)\s',sentence)
    if m and m[1] not in ('그녀','그들','오늘','우리','이름','직업','나이','지금','사람','성격','세상','여기','직장','회사','본명','주인공','그것','이것','당시','작년','올해','경력','캐릭터','친구','문제','사실','그날','어제'):
        return m[1]
    return ''
def headline(sentence,folder,person='',topic=''):
    if folder=='인물' and topic:
        if topic=='이름':
            alias=re.search(r'([A-Za-z가-힣]{2,12}?)이?라고\s*부르',sentence)
            if alias:return short('호칭 / '+alias[1],14)
            if person:return short(person+' 소개',14)
        return short((person+'의 ' if person else '인물 ')+topic,14)
    match=next((m for k,p in CUES if k==folder and (m:=p.search(sentence))),None)
    if match:
        key=match[0]
        if folder=='사건':
            for token,label in [('죽','사망'),('사라','실종'),('만났','만남'),('떠났','출발'),('받았','수령'),('건넸','전달'),('잃었','분실')]:
                if key.startswith(token):key=label;break
        if person:return short(person+' / '+key,14)
    words=[]
    for token in re.findall(r'[가-힣A-Za-z0-9]+',sentence):
        if token in ('나는','내가','우리는','그는','그녀는','그들이','그것은','그러나','그리고','그래서','결국','갑자기','어느','아주','조금','그런','이런','너무','정말','있는','없는','하는','하고','한다','했다','있다','없다','것이다'):continue
        word=re.sub(r'(?<=..)(?:에서|에게|으로|[은는이가을를])$','',token)
        if len(word)>1:words.append(word)
        if len(words)==3:break
    if match and folder=='사건':
        obj=re.search(r'([가-힣A-Za-z0-9]{2,})(?:을|를)\s*$',sentence[:match.start()])
        if obj:return short(obj[1]+' '+key,14)
    if match and folder in ('사건','복선','아이템','세계관','장소') and key not in ('그러나','결국','갑자기'):
        return short((words[0]+' ' if words and key not in words[0] and len(words)>1 and words[0] not in ('다음','오늘','어제','새벽에','바로') else '')+key,14)
    return short(' '.join(words) or sentence.strip(' .,!?"“”') or folder,14)

ALIAS_CUE=re.compile(r'별명|가명|호칭|불리는|(?:이?라고|이라)\s*부[르른를]')
BIO_CONTINUATION=re.compile(r'^(?:즉\s|다시 말해|일명|별명|가명|호칭|본명|직업|경력|소속|나이|성격|외모|특기|키[가는]|그(?:녀)?[는의가]\s)')
DIALOGUE=re.compile(r'^[“"「『]')
def profile_owner(sentence,topic,hits,lore,indexer,speaker,nearby,gap):
    """Use one unambiguous subject. Never resolve a homonym by list order."""
    names={k for k in hits if lore[k]['kind']=='인물'}
    if len(names)>1 or any(hits[k][0][2] for k in names):return ''
    intro=SELF_NAME.search(sentence)
    if intro:
        matches=indexer.all.get(intro[1],[])
        if len(matches)>1:return ''
        return lore[matches[0]]['name'] if matches and lore[matches[0]]['kind']=='인물' else intro[1]
    if DIALOGUE.match(sentence) and SELF.search(sentence):return ''
    if topic=='호칭' and re.search(r'(?:^|\s)(?:나를|저를|날|절)\s',sentence):return speaker
    if sentence.startswith(('사람들은 ','사람들이 ')) and topic=='호칭' and not names:
        return nearby if gap<=3 else ''
    if names:
        person=next(iter(names))
        # A named object of a first-person sentence need not be its subject.
        if SELF.match(sentence) and hits[person][0][0]>0:return ''
        return lore[person]['name']
    if SELF.match(sentence):return speaker
    if BIO_CONTINUATION.match(sentence):
        return nearby if gap<=3 else ''
    named=profile_name(sentence)
    if named:return named
    if SELF.search(sentence):return speaker
    if nearby and gap==1 and not DIALOGUE.match(sentence) and topic in ('직업','소속','외모','나이','성격','경력','능력'):
        return nearby
    return ''

def profile_note(person,entries):
    # Keep every distinct fact, including multiple ones about the same attribute.
    facts=defaultdict(list)
    for _,_,sentence,topic in entries:
        facts[topic].append(sentence)
    lines=[f'[{topic}] '+ '\n'.join(sentences) for topic,sentences in facts.items()]
    sources=[s for sentences in facts.values() for s in sentences]
    return dict(name=short(person+' 설정',14),folder='인물',detail='\n'.join(lines),
                quote=sources[0],sources=sources)

def proposals(text,cards,prose=True):
    """Group notes by subject, keeping one exact source per group."""
    lore={c['id']:c for c in cards if c['kind'] not in ('사전','메모')}
    indexer=ko.Names(list(lore.values()))
    subjects={alias:c['kind'] for c in lore.values() for alias in ko.aliases(c)}
    buckets=defaultdict(list)
    headings={}
    speaker=nearby=''
    gap=0
    seen=set()
    for line in text.splitlines():
        if not line.strip():nearby=''
        for part in STOP.split(line) if prose else (line,):
            sentence=part.strip()
            if not sentence:continue
            hits=indexer.find(sentence)
            known=sorted((p[0][0],k) for k,p in hits.items() if not p[0][2])
            tags=[kind for kind,pat in CUES if pat.search(sentence)]
            heading=HEADER.match(sentence) if not prose else None
            topic=attribute(sentence)
            if topic=='이름' and ALIAS_CUE.search(sentence):topic='호칭'
            gap+=1
            person=profile_owner(sentence,topic,hits,lore,indexer,speaker,nearby,gap)
            if prose:
                if SELF_NAME.search(sentence) and not DIALOGUE.match(sentence):speaker=person
                if DIALOGUE.match(sentence) or any(lore[k]['kind']=='인물' for k in hits) or (profile_name(sentence) and not sentence.startswith(('사람들은 ','사람들이 '))):
                    nearby=''
                if topic and person and not DIALOGUE.match(sentence):
                    nearby=person;gap=0
            fingerprint=(person if prose and topic else '',compact(sentence))
            if fingerprint in seen:continue
            seen.add(fingerprint)
            score=2*len(known)+len(tags)+int(len(sentence)>=12)
            if heading:
                name=(heading[1] or heading[2]).strip()
                group=subjects.get(name)
                folder=headings.setdefault(name,group or (name if name in KINDS_FOR_NOTES else '인물' if topic or name in ('캐릭터','등장인물','프로필') else (tags or ['기타'])[0]))
            elif prose and '사건' in tags and (known and not topic or topic=='관계') and '할 일' not in tags and '복선' not in tags:
                folder='사건'
                name=headline(sentence,folder,person)
            elif topic and not (tags and tags[0]=='할 일'):
                folder='인물'
                if person and prose:
                    buckets[folder,person,None].append((score,len(seen),sentence,topic))
                    continue
                name=headline(sentence,folder,person,topic)
                score+=3
            elif known:
                # Favour specific objects and clues over a recurring narrator.
                card=min((lore[k] for _,k in known),key=lambda c:c['kind'] not in ('복선','아이템','장소'))
                folder,name=card['kind'],card['name']
                if tags and tags[0] in ('할 일','복선'):folder=tags[0]
                elif prose and folder=='인물' and not topic:
                    # A passing mention is not another character profile.
                    folder=tags[0] if tags else '기타'
                    name=''
            else:
                folder=(tags or ['기타'])[0]
                name=''
            key=(folder,name,'' if heading or (prose and not topic) else sentence)
            buckets[key].append((score,len(seen),sentence))
    result=[]
    for (folder,name,scope),lines in buckets.items():
        if scope is None:
            result.append(profile_note(name,lines))
            continue
        best=sorted(lines,key=lambda x:(-x[0],x[1]))
        if prose and folder=='기타' and not name and len(buckets)>1:continue
        chosen=sorted(best[:3],key=lambda x:x[1]) if prose else lines
        quote=best[0][2] if prose else ''
        title=name or headline(best[0][2],folder)
        if title in subjects:title+=' 관련 기록'
        title=short(title,14)
        detail='\n'.join(x[2] for x in chosen)
        result.append(dict(name=title,detail=detail,folder=folder,quote=quote))
    return result

KINDS_FOR_NOTES={k for k,_ in CUES}

def save_notes(store,book,eid,rows):
    """Recheck provenance and duplicates in the same transaction as all inserts."""
    with store.db:
        store.db.execute('begin immediate')
        ep=store.ep(eid)
        if ep.get('book')!=book:raise ValueError('원래 회차를 다시 확인하세요.')
        existing={compact(c['detail']) for c in store.cards(book) if c['kind']=='메모'}
        count=0
        for row in rows:
            name=row['name'].strip();detail=row['detail'].strip()
            if not name or not detail:raise ValueError('선택한 메모의 제목과 내용을 모두 입력하세요.')
            if any(s and s not in ep['body'] for s in row.get('sources',[row['quote']])):
                raise ValueError('근거 문장이 변경됐습니다. 다시 정리해 주세요.')
            if compact(detail) in existing:continue
            store.db.execute("""insert into cards(book,kind,name,detail,folder,source,quote,since,status)
                              values(?,'메모',?,?,?,?,?,?,'사용')""",
                             (book,name,detail,row['folder'].strip(),eid,row['quote'],eid))
            existing.add(compact(detail));count+=1
        return count

SAVED='저장한 메모 정리'

def existing_notes(cards,eid,text):
    """Propose metadata changes without replacing any note, quotation or link."""
    result=[]
    speaker=narrator(text)
    for c in cards:
        if c['kind']!='메모' or not c['detail'].strip():continue
        detail=c['detail']
        source=c['quote'] if c['quote'] and c['quote'] in detail else detail.splitlines()[0]
        candidate=proposals(source,cards,False)[0] if source.strip() else proposals(detail,cards,False)[0]
        topic=attribute(source)
        if topic and candidate['folder']=='인물' and not HEADER.match(source):
            context=speaker if c.get('source')==eid and source in text else ''
            person=profile_name(source,context,bool(context and topic in ('직업','소속') and text.find(source)<200))
            if person:candidate['name']=headline(source,'인물',person,topic)
        # Handwritten titles and custom folders stay intact unless edited explicitly.
        generated=bool(c['quote'] and c['name']==short(c['quote']))
        title=candidate['name'] if generated or c['name']==short(detail) or not c['name'].strip() else c['name']
        folder=candidate['folder'] if not c['folder'] or c['folder']=='기타' or (generated and c['folder'] in KINDS_FOR_NOTES) else c['folder']
        if folder=='기타' and c['folder']:folder=c['folder']
        result.append(dict(name=title,folder=folder,detail=detail,quote=c['quote'],original=c,checked=False))
    return sorted(result,key=lambda r:(r['name']==r['original']['name'] and r['folder']==r['original']['folder'],r['original']['source']!=eid))

def revise_notes(store,book,rows):
    count=0
    with store.db:
        store.db.execute('begin immediate')
        for r in rows:
            c=r['original']
            title,folder=r['name'].strip(),r['folder'].strip()
            if not title:raise ValueError('메모 제목을 입력하세요.')
            if (title,folder)==(c['name'],c['folder']):continue
            changed=store.db.execute("""update cards set name=?,folder=? where id=? and book=? and kind='메모'
                                     and trashed=0 and name=? and folder=? and detail=? and quote=?""",
                                     (title,folder,c['id'],book,c['name'],c['folder'],c['detail'],c['quote']))
            if not changed.rowcount:raise ValueError('메모가 변경되어 저장하지 않았습니다. 다시 열어 주세요.')
            count+=1
    return count

def organize(w):
    if not w.flush():return
    book,eid=w.bid,w.eid
    selected=w.editor.textCursor().selectedText().replace('\u2029','\n')
    sources={'이번 화 원고':w.editor.toPlainText(),'이번 화 메모':w.ep['memo'],'직접 입력':''}
    if any(c['kind']=='메모' for c in w.cards):sources[SAVED]=''
    if selected.strip():sources={'선택한 구절':selected,**sources}
    d,l=dialog(w,'메모 자동 정리',720,506)
    source=combo(list(sources));source.setMinimumWidth(172)
    source.setAccessibleName('정리할 자료')
    privacy=label('이 PC에서만 처리합니다. 원고와 메모 본문은 바뀌지 않습니다.','muted')
    l.addLayout(box(source,1,privacy))
    draft=area('','한 줄에 한 가지씩 적으세요. 같은 제목으로 시작한 줄은 함께 정리됩니다. 예) 서윤: 북문 열쇠를 보관 중',72)
    draft.setMaximumHeight(100)
    l.addWidget(draft)
    count=label('','muted',True)
    listing=QListWidget();listing.setMinimumWidth(235);listing.setAccessibleName('메모 후보')
    title=field('','메모 제목');title.setAccessibleName('메모 제목')
    folder=field('','분류 폴더');folder.setAccessibleName('분류 폴더')
    body=area('','메모 내용');body.setAccessibleName('메모 내용')
    evidence=label('','muted',True)
    form=panel(col(label('제목','section'),title,label('분류 폴더','section'),folder,
                   label('내용','section'),(body,1),evidence,gap=5))
    controls=box(gap=8)
    l.addLayout(controls)
    l.addLayout(box((listing,2),(form,3),gap=16),1)
    status=label('','accent',True)
    save=btn('선택 저장',role='primary')
    l.addLayout(box((status,1),btn('취소',d.reject,role='outline'),save))
    cache={}
    current=[]
    loading=False
    existing={compact(c['detail']) for c in w.cards if c['kind']=='메모'}
    def update(*_):
        checked=sum(r['checked'] for r in current)
        count.setText(f'후보 {listing.count()}개  /  선택 {checked}개')
        save.setEnabled(checked>0)
        save.setText((f'{checked}개 변경' if source.currentText()==SAVED else f'{checked}개 저장') if checked else '선택 저장')
    def load(i):
        nonlocal loading
        loading=True
        form.setEnabled(i>=0)
        r=current[i] if i>=0 else {}
        title.setText(r.get('name',''));folder.setText(r.get('folder',''));body.setPlainText(r.get('detail',''))
        sources=r.get('sources',[])
        evidence.setToolTip('\n'.join(sources))
        evidence.setText(f'원문 근거 {len(sources)}개  /  마우스를 올리면 모두 볼 수 있습니다.' if len(sources)>1 else
                         '근거  '+short(r['quote'],68) if r.get('quote') else '')
        if 'original' in r:
            c=r['original']
            evidence.setText('변경 전  '+(c['folder'] or '미분류')+' / '+short(c['name'],46))
        evidence.setVisible(bool(r.get('quote') or 'original' in r))
        loading=False
    def edit(*_):
        i=listing.currentRow()
        if loading or i<0:return
        r=current[i];r.update(name=title.text(),folder=folder.text())
        if 'original' not in r:r['detail']=body.toPlainText()
        listing.item(i).setText(short(r['folder'],14)+'\n'+short(r['name'],22))
        status.setText('')
    def checked(it):
        if loading:return
        current[listing.row(it)]['checked']=it.checkState()==Qt.Checked
        update()
    def render(*_):
        nonlocal current,loading
        key=source.currentText();free=key=='직접 입력'
        body.setReadOnly(key==SAVED)
        draft.setVisible(free);run.setVisible(free)
        text=draft.toPlainText() if free else sources[key]
        if key not in cache:
            cache[key]=existing_notes(w.cards,eid,sources['이번 화 원고']) if key==SAVED else proposals(text,w.usable,key in ('이번 화 원고','선택한 구절'))
        loading=True
        listing.clear();current=cache[key]
        for r in current:
            it=QListWidgetItem(short(r['folder'],14)+'\n'+short(r['name'],22))
            it.setCheckState(Qt.Checked if r.setdefault('checked',compact(r['detail']) not in existing) else Qt.Unchecked)
            listing.addItem(it)
        loading=False
        listing.setCurrentRow(0 if current else -1)
        if not current:load(-1)
        status.setText('중복 메모는 건너뜁니다.' if current else '내용을 입력하고 정리하기를 누르세요.' if free else '정리할 내용이 없습니다. 다른 자료를 선택하세요.')
        if key==SAVED:status.setText('체크한 메모의 제목과 분류만 변경합니다.' if current else '정리할 메모가 없습니다.')
        run.setEnabled(bool(text.strip()))
        update()
    def invalidate():
        cache.pop('직접 입력',None)
        run.setEnabled(bool(draft.toPlainText().strip()))
        listing.clear();current.clear();load(-1);update()
        status.setText('정리하기를 누르면 새 후보를 만듭니다.')
    def selectAll(on):
        with QSignalBlocker(listing):
            for i,r in enumerate(current):
                r['checked']=on
                listing.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)
        update()
    def commit():
        if w.bid!=book or w.eid!=eid:return msg(d,'작품이 바뀌어 저장하지 않았습니다.')
        rows=[r for r in current if r['checked']]
        revise=source.currentText()==SAVED
        try:n=revise_notes(w.store,book,rows) if revise else save_notes(w.store,book,eid,rows)
        except ValueError as e:return msg(d,str(e))
        except sqlite3.Error:return msg(d,'저장하지 못했습니다. 서재 저장 상태를 확인하고 다시 시도하세요.')
        if not n:
            status.setText('변경할 제목이나 분류가 없습니다.' if revise else '같은 내용의 메모가 이미 있습니다.');return
        d.accept();w.reindex()
        w.note(f'메모 {n}개 변경' if revise else f'메모 {n}개 저장'+(f' / 중복 {len(rows)-n}개 제외' if n<len(rows) else ''))
    run=btn('정리하기',render,role='outline')
    controls.addWidget(run);controls.addWidget(count);controls.addStretch()
    controls.addWidget(btn('전체 선택',lambda:selectAll(True),role='link'))
    controls.addWidget(btn('전체 해제',lambda:selectAll(False),role='link'))
    source.currentIndexChanged.connect(render);draft.textChanged.connect(invalidate)
    listing.currentRowChanged.connect(load);listing.itemChanged.connect(checked)
    title.textChanged.connect(edit);folder.textChanged.connect(edit);body.textChanged.connect(edit)
    save.clicked.connect(commit)
    render();d.exec()
