"""Fast on-edit hints and optional offline morphological suggestions."""
import regex as re, ahocorasick
from functools import lru_cache
from dataclasses import dataclass
from collections import defaultdict

TAIL=re.compile(r'(?:(?:에게서|한테서|으로부터|이라고|이라는|이라면|으로|이랑|밖에|입니다|입니까|이라서|이지만|이든지|이니까|이라며|이라면|이겠(?:다|지|어|죠|습니다)|이었(?:습니다|어요|죠|다|어|던|지|고|으니|는데|지만|을까)?|였(?:습니다|어요|죠|다|어|던|지|고|는데|지만)|인가요|인가|인지|인데|이라도|이란|이야|이다|에서|에게|한테|처럼|같이|까지|부터|보다|하고|조차|마저|뿐|께서|께|은|는|이|가|을|를|의|와|과|도|만|에|로|아|야|라|랑|든|들|인|네|님|씨|요|야말로))*(?![\p{L}\p{N}_])')
def active(cards,pos):
    rows=[r for r in cards if not r.get('start') or r['start']<=pos]
    older={r.get('former') for r in rows}
    return [c for c in rows if c['id'] not in older and c.get('status')!='보관']
def aliases(c):return [c['name']]+[s.strip() for s in re.split('[,\n]',c['aliases']) if s.strip()]
class Names:
    def __init__(self,cards):
        self.all=defaultdict(list)
        self.ac=ahocorasick.Automaton()
        for c in cards:
            if c['kind']=='사전':continue
            for name in set(aliases(c)):
                if name:self.all[name].append(c['id']);self.ac.add_word(name,name)
        if self.all:self.ac.make_automaton()
    def find(self,text):
        if not self.all:return {}
        results=defaultdict(list)
        matches=[]
        for end,word in self.ac.iter(text):
            i=end-len(word)+1
            if i and (text[i-1].isalnum() or text[i-1]=='_'):continue
            if TAIL.match(text,end+1):matches.append((i,-len(word),word))
        used=-1
        for i,_,word in sorted(matches):
            if i<used:continue
            used=i+len(word)
            for k in self.all[word]:results[k].append((i,word,len(self.all[word])>1))
        return results

@dataclass(frozen=True)
class Hint:
    start:int
    raw:str
    fix:str
    kind:str
    reason:str
    @property
    def end(self):return self.start+len(self.raw)
    @property
    def actionable(self):return bool(self.fix and self.fix!=self.raw)
    def after_edit(self,edited):
        if self.end<=edited.start:return self
        if self.start<edited.end:return None
        offset=len(edited.fix)-len(edited.raw)
        return Hint(self.start+offset,self.raw,self.fix,self.kind,self.reason) if offset else self

RULES=[
('어의없','어이없'),('어의 없','어이없'),('안녕하새요','안녕하세요'),('왠일','웬일'),('웬지','왠지'),('몇일','며칠'),('되요','돼요'),('됬','됐'),('되었었었','되었었'),('돼었다','되었다'),('됀','된'),('할께','할게'),('갈께','갈게'),('볼께','볼게'),('할수있','할 수 있'),('할수없','할 수 없'),('할수 있','할 수 있'),('할수 없','할 수 없'),('할 수있','할 수 있'),('할 수없','할 수 없'),('할것 같','할 것 같'),('수 밖에','수밖에'),('안되요','안 돼요'),('오랫만','오랜만'),('어떻해','어떡해'),('뵈요','봬요'),('뵙겠읍','뵙겠습'),('있읍니다','있습니다'),('없읍니다','없습니다'),('알겠읍','알겠습'),('어떡게','어떻게'),('곰곰히','곰곰이'),('깨끗히','깨끗이'),('반듯이 해야','반드시 해야'),('도데체','도대체'),('서슴치','서슴지'),('금새 돌아','금세 돌아'),('설겆이','설거지'),('댓가','대가'),('역활','역할'),('무었','무엇'),('건들이다','건드리다'),('일일히','일일이'),('사겨','사귀어'),('않되','안 되'),('않돼','안 돼'),('아니예요','아니에요'),('뭐에요','뭐예요'),('몇 년전','몇 년 전'),('그럴리가','그럴 리가'),('할때','할 때'),('그때 부터','그때부터'),('되버','돼 버'),('희안','희한'),('않이','아니'),('않된다','안 된다'),('찾아 뵙','찾아뵙')]
RULES.sort(key=lambda x:-len(x[0]))
EXCLUDE='제안 제외'

@lru_cache(maxsize=1024)
def suggestion_key(raw,fix):
    # Kiwi attaches particles to the suggested word. Keep the split itself
    # significant, and never remove a syllable from a three-syllable name.
    if ' ' in fix and fix.replace(' ','')==raw and re.fullmatch('[가-힣]+',raw):
        limit=min(len(raw)-3,len(fix)-fix.rfind(' ')-2,10)
        for n in range(limit,0,-1):
            if TAIL.fullmatch(raw[-n:]):
                return raw[:-n],fix[:-n]
    return raw,fix

def exclusions(cards):
    return {suggestion_key(c['name'],c['detail']) for c in cards
            if c['kind']=='사전' and c.get('status')==EXCLUDE and c.get('detail')}

def allowed_hints(rows,cards):
    blocked=exclusions(cards)
    if not blocked:return rows
    return [h for h in rows if not h.actionable or suggestion_key(h.raw,h.fix) not in blocked]

def protected(text,cards,dialog=False):
    spans=[]
    for c in cards:
        if c['kind']=='메모':continue  # Extracted sentences are not dictionary entries.
        if c['kind']=='사전' and c['status']!='보호':continue
        for w in aliases(c):
            if w:spans.extend(m.span() for m in re.finditer(re.escape(w),text))
    patterns=[r'\[[^\]\n]*\]',r'https?://\S+',r'([가-힣])(?:[,.… ]*\1){2,}']
    if dialog:patterns.append(r'“[^”\n]*”?|"[^"\n]*"?|「[^」\n]*」?')
    for pat in patterns:spans.extend(m.span() for m in re.finditer(pat,text))
    return spans
def hints(text,cards,dialog=False,style=True):
    taken=protected(text,cards,dialog);out=[];blocked=exclusions(cards)
    def add(start,word,fix,kind,why):
        if blocked and fix and suggestion_key(word,fix) in blocked:return
        end=start+len(word)
        if any(x<end and start<y for x,y in taken):return
        out.append(Hint(start,word,fix,kind,why));taken.append((start,end))
    for c in cards:
        if c['kind']=='사전' and c['status'] in ('교정','자동 교체') and c['detail']:
            for m in re.finditer(re.escape(c['name']),text):add(m.start(),m[0],c['detail'],'작품 사전','등록한 표기')

    # Compare whole Korean proper names with a shared prefix. A suggestion
    # never becomes an identity link. Skip known aliases and ambiguous ties.
    names=defaultdict(set);registered=set()
    for c in cards:
        if c['kind']=='사전':continue
        for n in aliases(c):
            registered.add(n)
            if c['kind'] in ('인물','아이템','장소','세계관') and re.fullmatch('[가-힣]{3,12}',n):
                names[n[:2]].add(n)
    for m in re.finditer(r'(?<![\w])[가-힣]{3,18}(?![\w])',text):
        t=m[0]
        choices=[]
        for n in names.get(t[:2],()):
            u=t[:len(n)]
            if len(u)!=len(n) or u in registered or not TAIL.fullmatch(t[len(n):]):continue
            if sum(x!=y for x,y in zip(n,u))!=1:continue
            choices.append((u,n))
        if len(choices)==1:
            u,n=choices[0];add(m.start(),u,n,'고유명사','등록된 이름과 한 글자가 다릅니다')
    for a,b in RULES:
        for m in re.finditer(re.escape(a),text):
            kind='띄어쓰기' if a.replace(' ','')==b.replace(' ','') else '맞춤법'
            add(m.start(),a,b,kind,'표기 확인')
    for m in re.finditer(r'(?<=\S) {2,}(?=\S)',text):add(m.start(),m[0],' ','띄어쓰기','연속된 공백')
    for m in re.finditer(r'(?<!\S)다시 또 다시',text):add(m.start(),m[0],'다시','중복','의도한 강조인지 확인')
    for m in re.finditer(r'(?<![가-힣])([가-힣]{2,}) +\1(?![가-힣])',text):add(m.start(),m[0],m[1],'중복','같은 단어의 연속 사용')
    for m in re.finditer(r'([가-힣]{2,})([은는이가을를과와])(?=\s|[.,?!])',text):
        last=m[1][-1];pair=next(p for p in ['은는','이가','을를','과와'] if m[2] in p)
        if m[1].endswith(('하','보','있','없','되','아','같','있었','않','싶','내','나','지','리','니','어','네','기')):continue
        alt=pair[0 if (ord(last)-44032)%28 else 1]
        if m[2]!=alt and any(m[1] in aliases(c) for c in cards if c['kind']!='사전'):add(m.end()-1,m[2],alt,'조사',m[1]+' 뒤의 조사 확인')
    for op,cl in [('“','”'),('‘','’'),('「','」'),('(',')'),('[',']'),('"','"')]:
        stack=[]
        for m in re.finditer('['+re.escape(op+cl)+']',text):
            if m[0]==cl and stack:stack.pop()
            elif m[0]==op:stack.append(m.start())
            else:out.append(Hint(m.start(),cl,'','문장부호',f'{cl} 앞에 여는 기호({op})가 있는지 확인하세요.'))
        for i in stack:out.append(Hint(i,op,'','문장부호',f'{op} 뒤에 닫는 기호({cl})가 있는지 확인하세요.'))
    if style:
        for m in re.finditer(r'[^.!?。\n]{100,}',text):add(m.start(),m[0][:14],'','문장 길이','100자 이상 이어진 문장')
        window=defaultdict(list)
        for m in re.finditer(r'(?<!\w)[가-힣]{2,8}(?!\w)',text):
            key=m[0]
            if key in ('나는','그는','내가','그녀는','것은','있다','했다','있었다','것이다','없는','있는'):continue
            last=window[key];last.append(m.start())
            if len(last)>=4 and last[-1]-last[-4]<220:
                add(m.start(),key,'','어휘 반복','220자 안에 같은 표현이 네 번 이상 나옵니다')
        ends=list(re.finditer(r'(습니다|했다|었다|였다|한다|이다|했다가|겠지)[.!?]',text))
        for a,b,c in zip(ends,ends[1:],ends[2:]):
            if a[1]==b[1]==c[1] and not re.search(r'[.!?]',text[a.end():b.start()]+text[b.end():c.start()]):add(c.start(),c[0],'','어미 반복','같은 종결 표현이 세 번 이어집니다')
    return sorted(out,key=lambda q:q.start)
def expand(text,cards,dialog):
    rules=[c for c in cards if c['kind']=='사전' and c['status']=='자동 교체' and c['detail']]
    for c in sorted(rules,key=lambda r:-len(r['name'])):
        if text.endswith(c['name']) and not any(b>len(text)-len(c['name']) for a,b in protected(text,cards,dialog)):
            return c['name'],c['detail']
@lru_cache(1)
def engine():
    from kiwipiepy import Kiwi
    return Kiwi(num_workers=1)
@lru_cache(1000)
def segment(line):
    k=engine();found=[]
    for t in k.tokenize(line,typos='basic'):
        a=t.start;b=t.start+t.len
        if t.typo_cost>0 and t.tag.startswith('N') and len(t.form)>1 and t.form!=line[a:b]:
            found.append((a,line[a:b],t.form,'오타 후보'))
    spaced=k.space(line)
    if spaced!=line and spaced.replace(' ','')==line.replace(' ',''):
        newspace={len(spaced[:m.start()].replace(' ','')) for m in re.finditer(' ',spaced)}
        for m in re.finditer(r'[가-힣]{2,}',line):
            if re.fullmatch(r'(?:열|스물|서른|마흔|쉰|예순|일흔|여든|아흔)(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|하나|둘|셋|넷)',m[0]):continue
            off=len(line[:m.start()].replace(' ',''))
            new=''.join((' ' if j and off+j in newspace else '')+ch for j,ch in enumerate(m[0]))
            if new!=m[0]:found.append((m.start(),m[0],new,'띄어쓰기 후보'))
    return found
def deep(text,cards,dialog):
    skip=protected(text,cards,dialog);out=[]
    for m in re.finditer(r'[^\n]{1,650}',text):
        if not re.search('[가-힣]',m[0]):continue
        for start,old,new,typ in segment(m[0]):
            i=m.start()+start
            if not any(a<i+len(old) and i<b for a,b in skip):
                out.append(Hint(i,old,new,typ,'Kiwi 분석 결과를 문맥과 대조하세요'))
    return allowed_hints(out,cards)
def merge(fast,slow):
    out=list(fast)
    for h in slow:
        if not any(x.start<h.end and h.start<x.end for x in out):out.append(h)
    return sorted(out,key=lambda x:x.start)
