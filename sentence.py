"""Sentence-level suggestions. Offsets in this module are Unicode code points."""
import re
import json
from dataclasses import dataclass
import korean as ko

@dataclass(frozen=True)
class Idea:
    kind: str
    text: str
    why: str

# Leave e.g. 3.14, addresses and an attribution after a quotation intact.
END = re.compile(r"""(?:[?!？！。]+|(?<!\.)\.(?!\.)|\.{2,}|…+)[!?….”’」』"')\]]*(?=\s|$|[“「『])""")
def sentence_at(line, pos):
    start = 0
    for match in END.finditer(line):
        end = match.end()
        if pos <= end:
            break
        start = end
    else:
        end = len(line)
    # A space after the last stop is still adjacent to the preceding sentence.
    if start and not line[start:].strip():
        return sentence_at(line[:start],start)
    text = line[start:end]
    start += len(text)-len(text.lstrip())
    return start,text.strip()

# Each transformation is optional. Avoid silently recasting an entire paragraph.
RULES = [
    (r'(?<!\w)계속해서 (?=\S)', '계속 ', '간결하게', '같은 뜻을 짧게 전해 다음 동작으로 바로 넘어가요.'),
    (r'(?<!\w)그제서야(?= |$)', '그제야', '맞춤법', '뒤늦게 일이 일어났다는 뜻의 표준 표현이에요.'),
    (r'(?<!\w)(할|될|갈|올|볼|들을|있을|없을) 것 같았다(?=[.!?… ”」"]|$)', r'\1 듯했다', '간결하게', '추측을 짧게 표현하면 서술이 한결 담담해져요.'),
    (r'(?<!\w)(어쩔|할) 수가 없었다(?=[.!?… ”」"]|$)', r'\1 수 없었다', '간결하게', '강조를 덜고 담담하게 읽는 표현이에요.'),
    (r'할 수밖에 없는 상황이었다', '할 수밖에 없었다', '간결하게', '상황 설명을 줄이고 선택의 여지가 없었다는 점을 살렸어요.'),
    (r'다는 사실을 (알았다|깨달았다|알아챘다)', r'다는 걸 \1', '자연스럽게', '딱딱한 설명을 덜어 인물의 생각에 가깝게 읽혀요.'),
    (r'(?<!\w)(?:천천히 한 걸음씩|한 걸음씩 천천히)(?= )', '한 걸음씩', '간결하게', '걸음의 속도는 한 번만 짚어도 전달돼요.'),
    (r'(?<!\w)(?:다시 한 번 더|다시 한번 더|또 다시|재차 다시)(?= )', '다시', '간결하게', '반복을 뜻하는 말을 하나만 남겼어요.'),
    (r'(?<!\w)(?:그 순간 갑자기|갑자기 그 순간)(?= )', '그 순간', '간결하게', '전환을 한 번만 알려 뒤의 동작에 힘을 실었어요.'),
    (r'(?<!\w)(?:매우|무척|아주|정말) (?:매우|무척|아주|정말)(?= )', '정말', '간결하게', '강조하는 말을 하나로 줄였어요.'),
    (r'(?<!\w)그 이유는 (.{2,60}?)기 때문이었다', r'\1기 때문이었다', '간결하게', '끝에서 이유를 밝히므로 첫머리의 설명을 덜었어요.'),
    (r'(?<!\w)(결심|대답|질문|생각|시작|선택|결정)(?:을|를) 했다(?=[.!?… ”」"]|$)', r'\1했다', '동작 중심', '행동을 하나의 동사로 묶어 속도를 냈어요.'),
    (r'(?<!\w)눈물을 흘리기 시작했다', '눈물을 흘렸다', '장면 중심', '행동의 시작보다 눈에 보이는 변화에 초점을 둬요.'),
    (r'(?<!\w)고개를 아래로 숙였다', '고개를 숙였다', '간결하게', '동작에서 이미 드러나는 방향을 덜어 냈어요.'),
    (r'(?<!\w)(?:앞으로 전진했다|뒤로 후퇴했다)', lambda m:'전진했다' if m[0].startswith('앞') else '후퇴했다', '간결하게', '동사에 담긴 방향을 반복하지 않아도 돼요.'),
    (r'(?<!\w)(?:아주 |너무 |몹시 |정말 )?(?:무서웠다|두려웠다)', '등골이 서늘해졌다', '감각으로', '두려움을 몸의 반응으로 표현한 예시예요. 인물과 어울리는지 살펴보세요.'),
    (r'(?<!\w)(?:아주 |너무 |몹시 |정말 )?긴장했다', '마른침을 삼켰다', '행동으로', '긴장을 작은 몸짓으로 바꾼 예시예요. 장면과 맞을 때만 사용하세요.'),
    (r'(?<!\w)(?:아주 |너무 |몹시 |정말 )?화가 났다', '주먹을 꽉 쥐었다', '행동으로', '분노가 드러나는 행동을 보여 주는 예시예요.'),
    (r'(?<!\w)(?:아주 |너무 |몹시 |정말 )?슬펐다', '목이 메었다', '감각으로', '감정 대신 인물이 느끼는 변화를 앞세운 예시예요.'),
    (r'(?<!\w)조용히 말했다', '목소리를 낮췄다', '동작 중심', '말하는 소리의 변화에 초점을 둔 표현이에요.'),
    (r'(?<!\w)작은 목소리로 말했다', '속삭였다', '간결하게', '소리의 크기와 행동을 한 단어로 표현했어요.'),
    (r'(?<!\w)빠른 속도로 달렸다', '내달렸다', '속도감', '짧은 동사로 달리는 속도를 살렸어요.'),
    (r'(?<!\w)천천히 걸었다', '느릿느릿 걸었다', '리듬', '반복되는 소리로 발걸음의 느린 박자를 표현해요.'),
    (r'(?<!\w)아무 말도 하지 않았다', '입을 다물었다', '동작 중심', '침묵을 동작으로 바꾸면 인물의 의지가 더 강해져요.'),
    (r'(?<!\w)(가|오|걷|기다리|내리|떨리|울리|서성거리|웃|울|흐르|달리|바라보)고 있었다(?=[.!?… ”」"]|$)',
     lambda m:dict(zip('가 오 걷 기다리 내리 떨리 울리 서성거리 웃 울 흐르 달리 바라보'.split(),
                        '갔다 왔다 걸었다 기다렸다 내렸다 떨렸다 울렸다 서성거렸다 웃었다 울었다 흘렀다 달렸다 바라봤다'.split()))[m[1]],
     '속도감','진행 중인 느낌을 줄이고 사건을 빠르게 넘기는 방식이에요.'),
]

def suggestions(text, previous='', cards=(), skip_dialog=False):
    if not text or len(text)>400:return []
    ideas=[]
    protected=ko.protected(text,cards)
    def offer(kind,s,why):
        if kind in ('감각으로','행동으로','동작 중심','장면 중심') and re.search(r'(?<!\w)(안|못|않\w*)\s',text):return
        if any(text.count(text[a:b])!=s.count(text[a:b]) for a,b in protected):return
        if s and s!=text and not any(x.text==s for x in ideas):
            ideas.append(Idea(kind,s,why))
    for hint in ko.hints(text,cards,skip_dialog,False):
        if hint.actionable and hint.kind in ('중복','띄어쓰기','맞춤법','작품 사전','조사'):
            offer(hint.kind,text[:hint.start]+hint.fix+text[hint.end:],f'‘{hint.raw}’ 대신 ‘{hint.fix}’로 쓰는 안이에요.')
            break
    for pattern,sub,kind,why in RULES:
        m=re.search(pattern,text)
        if not m or any(i<m.end() and m.start()<j for i,j in protected):continue
        if m[0].endswith('다') and text[m.end():m.end()+1].isalpha():continue
        offer(kind,text[:m.start()]+(sub(m) if callable(sub) else m.expand(sub))+text[m.end():],why)
    # Only elide pronouns, never a named character or a negation.
    subj=re.match(r'(나는|그는|그녀는|우리는) (.{4,})',text)
    if subj and re.search(r'(?:^|[.!?]\s+)'+subj[1]+r' [^.!?]*[.!?]?\s*$',previous):
        offer('반복 줄이기',subj[2],'앞 문장과 주어가 같아요. 시점이 이어지면 한 번 생략해 보세요.')
    m=re.match(r'(.{3,}?(?:았|었|였|했|졌|됐))지만,? (.{4,})',text)
    if m and not re.search(r'[“”"「」]',text):
        offer('대비 살리기',m[1]+'다. 하지만 '+m[2],'반전 직전에 한 박자 쉬면 뒤의 내용이 더 눈에 들어와요.')
    m=re.match(r'(.{3,}?(?:았|었|였|했|졌|됐))고,? (.{4,})',text)
    if m and not re.search(r'[“”"「」]',text):
        offer('호흡 나누기',m[1]+'다. '+m[2],'앞의 사건을 마침표로 닫고 다음 장면을 따로 보여 줘요.')
    m=re.match(r'([“"「‘]?)([가-힣]{1,8}(?:은|는) )((?:오늘도|그제야|한참 뒤에야|그때서야|마침내|어느새|그날 밤|뒤늦게|그날도|오늘 아침) )(.{3,})',text)
    if m:offer('강조점 바꾸기',m[1]+m[3]+m[2]+m[4],'언제 일어난 일인지 먼저 짚은 뒤 인물에게 시선을 옮겨요.')
    m=re.match(r'([“"「‘]?(?:그 순간|바로 그때|그제야|마침내|잠시 후|하지만|그러나|그날 밤|그런데|결국|그때|그리고|그래도|어쩌면|설마|아니|왜|정말|혹시)) (.{3,})',text)
    if m:offer('호흡 조절',m[1]+', '+m[2],'첫마디에 짧은 쉼을 두어 다음 말에 힘을 실어요.')
    return ideas[:5]

NO_RULE=('기본 추천에 맞는 표현이 없어요.', '내 PC AI로 한 번 검토하거나 AI 자동을 켜세요.')
def guidance(text,previous):
    """An editorial question, never an insertable sentence."""
    if re.search(r'[가-힣](을|를)$',text):
        last=text.split()[-1]
        return f'‘{last}’ 뒤에 동작을 붙여 보세요.', '동작의 속도나 힘이 드러나는 동사를 고르면 부사를 줄일 수 있어요.'
    if re.search(r'[가-힣](은|는)$',text):
        return f'‘{text.split()[-1]}’ 다음에 무엇이 달라지나요?', '인물이 지금 보고 듣는 것, 또는 가장 먼저 하는 행동으로 이어 보세요.'
    if text.startswith(('“','「','"','‘')):
        return '이 대사에서 상대가 꼭 들어야 할 말은 무엇인가요?', '핵심을 먼저 말하면 단호하게, 한 박자 늦추면 망설이는 말투로 읽혀요.'
    ending=re.search(r'([가-힣]{2})[.!?…]$',text)
    if ending and previous.rstrip().endswith(ending[0]):
        return f'앞 문장도 ‘{ending[0]}’로 끝나요.', '두 문장을 나란히 읽어 보세요. 같은 박자가 의도한 강조인지 확인해 보세요.'
    if len(text)>60:
        return f'{len(text)}자 문장이에요. 한 번 끊어 읽어 보세요.', '행동의 주체가 바뀌거나 시간이 넘어가는 지점을 찾아보세요.'
    if text.endswith('?'):
        return '이 질문에 바로 답이 필요한가요?', '대답 전에 짧은 침묵이나 시선을 넣으면 긴장감을 늦게 풀 수 있어요.'
    if len(text)<=32 and re.search(r'[가-힣]다[.!]?$',text):
        if re.search(r'[가-힣][을를] ',text):
            return '행동을 짧게 보여 주는 문장이에요.', '속도감을 살리려면 그대로 두고, 동작을 강조하려면 마지막 동사에 힘을 실어 보세요.'
        return '짧은 문장으로 장면을 끊었어요.', '여운을 주려면 여기서 단락을 나누고, 흐름을 잇고 싶다면 다음 문장과 함께 읽어 보세요.'
    return NO_RULE

def prompt_for(text, before, after):
    return ('한국어 소설 퇴고 작업. 대상 문장에 대한 서로 다른 대안 세 개를 제안해. '
            '1. 서술어를 문맥에 맞는 유의어로 바꾸기 2. 부사나 수식어의 위치 조정 3. 덜어내거나 풀어 쓰기. '
            '같은 사건과 인물, 주어와 목적어 순서, 조사, 숫자, 부정, 시제와 마지막 어미를 유지해. '
            '앞뒤 문장은 참고만 해. 대상에 없는 사실이나 감정을 덧붙이지 마. '
            '원문과 똑같은 후보는 빼고 {"ideas":[{"result":"수정한 문장"}]} 형태로 답해.\n'
            +json.dumps({'앞':before[-350:],'뒤':after[:170],'대상':text},ensure_ascii=False))

def ending(tokens):
    # Inspect the final predicate, ignoring closing quotes, punctuation and emoji.
    i=len(tokens)-1
    while i>=0 and tokens[i].tag in ('SF','SP','SS','SSO','SSC','SE','SO','SW','W_EMOJI'):i-=1
    if i<0:return 'empty',()
    tag=tokens[i].tag.partition('-')[0]
    if tag!='EF':return tag,()
    j=i
    while j>0 and tokens[j-1].tag=='EP':j-=1
    return tag,tuple(t.form for t in tokens[j:i+1])

def anchors(s):
    tokens=ko.engine().tokenize(s)
    # Keep named entities, case-marked arguments, numerical facts and negation.
    fixed=[];roles=[]
    for n,t in enumerate(tokens):
        if t.form=='지' and t.tag=='VX' and n>=2 and tokens[n-1].form=='어' and tokens[n-2].tag.startswith('VV'):
            roles.append('passive')
        if t.tag in ('NNP','SN','SL','SH') or t.form in ('안','못','않','없','아니','말'):
            fixed.append(t.form)
        if n and t.tag in ('JKO','JKS','JX') and t.form in ('을','를','이','가','은','는'):
            fixed.append(tokens[n-1].form+t.form)
            if tokens[n-1].tag.startswith('N'):roles.append('object' if t.tag=='JKO' else 'subject')
    for m in re.finditer(r'[가-힣]+지\s+(?:않|못하)(?:은|는|던|ㄴ|을|았던|았을)\s+[가-힣]+',s):
        fixed.append(m[0])
    return sorted(fixed),re.findall('[“”「」『』"]',s),ending(tokens),roles

def read_ideas(content, original):
    try:
        obj=json.loads(content)
        rows=obj.get('ideas',[obj])
        if not isinstance(rows,list):raise ValueError()
    except (AttributeError,TypeError,ValueError):
        raise ValueError('AI 응답 형식을 읽을 수 없어요.')
    result=[]
    keep=anchors(original)
    for row in rows[:3]:
        try:idea=read_idea(row,original,keep)
        except ValueError:continue
        if idea and idea.text not in [i.text for i in result]:result.append(idea)
    if not result:
        if not rows or all(isinstance(r,dict) and str(r.get('result','')).strip()==original for r in rows):
            raise ValueError('PC AI가 원문과 다른 표현을 제안하지 않았어요.')
        raise ValueError('원문의 의미나 어순을 지킨 PC AI 후보가 없어요.')
    return result

def read_idea(data, original, keep):
    try:
        text=data['result'].strip()
        why=data.get('reason','').strip()
        if not text or '\n' in text or len(text)>max(80,len(original)*2) or len(why)>180:raise ValueError()
        if text==original:return None
    except (TypeError,ValueError,KeyError,AttributeError):
        raise ValueError('추천 문장을 읽지 못했어요. 원문은 그대로입니다.')
    candidate=anchors(text)
    if candidate[2][0] in ('EP','VV','VA','VX','VCP','VCN','XSV','XSA','empty'):
        raise ValueError('서술어가 끝나지 않은 후보입니다.')
    if keep[2][0]=='EF' and candidate[2]!=keep[2]:
        raise ValueError('원문의 시제 또는 종결어미가 유지되지 않았습니다.')
    if keep[:2]!=candidate[:2] or keep[3]!=candidate[3]:
        raise ValueError('이름이나 대상, 수치, 부정 표현 등이 달라질 수 있어 AI 제안을 제외했어요.')
    return Idea('내 PC AI',text,why or '앞뒤 문맥을 참고한 대안이에요. 뜻과 말투를 확인해 주세요.')

