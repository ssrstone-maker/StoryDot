"""Local-only notes and revision operations. No panel needs a network client."""
import datetime as dt
import difflib, json, uuid, regex

def stamp():return dt.datetime.now().isoformat(' ',timespec='seconds')

class StudioData:
    def records(self,b,kind=None):
        rows=self.all('select * from desk where book is ? and (? is null or kind=?) order by id desc',b,kind,kind)
        return [dict(json.loads(r.pop('payload')),**r) for r in rows]

    def record(self,b,kind,fields,e=None,i=None):
        if e and self.ep(e).get('book')!=b:raise ValueError('다른 작품의 회차입니다.')
        raw=json.dumps(fields,ensure_ascii=False)
        with self.db:
            if i:
                if not self.db.execute('update desk set payload=?,ep=?,stamp=? where id=? and book is ? and kind=?',
                        (raw,e,stamp(),i,b,kind)).rowcount:raise ValueError('기록을 다시 확인하세요.')
                return i
            return self.db.execute('insert into desk(book,kind,ep,stamp,payload) values(?,?,?,?,?)',(b,kind,e,stamp(),raw)).lastrowid

    def forget(self,b,i):
        with self.db:self.db.execute('delete from desk where book is ? and id=?',(b,i))

    def pref(self,b,k,default=None):
        r=self.one('select payload from desk where book=? and kind=?',b,'@'+k)
        return json.loads(r['payload'])['value'] if r else default

    def config(self,b,k,value):
        i=self.one('select id from desk where book=? and kind=?',b,'@'+k).get('id')
        self.record(b,'@'+k,{'value':value},i=i)

    def importDesk(self,con,b,bid,eps,cards):
        for r in con.execute('select * from desk where book=? order by id',(b,)):
            # Do not restore machine paths, batch undo jobs or device pairing.
            if r['kind'] in ('batch','pair','@external','@sync'):continue
            x=json.loads(r['payload'])
            if not isinstance(x,dict):raise ValueError('작업 기록을 읽을 수 없습니다.')
            for key in ('reveal','learn','dueEpisode'):
                if x.get(key):x[key]=eps[x[key]]
            if x.get('card'):x['card']=cards[x['card']]
            if r['kind']=='@schedule':
                value=x['value']
                value['reviewed']=[str(eps[int(e)]) for e in value.get('reviewed',[]) if int(e) in eps]
            if r['kind']=='@recentRefs':x['value']=[eps[i] for i in x['value'] if i in eps]
            self.db.execute('insert into desk(book,kind,ep,stamp,payload) values(?,?,?,?,?)',
                 (bid,r['kind'],eps[r['ep']] if r['ep'] else None,r['stamp'],json.dumps(x)))

    def batch(self,b,changes,cards=(),undo=None):
        """Compare old values first. Body, snapshots, deltas and card names commit together."""
        tag='이름 변경 취소' if undo else '이름 변경 직전'
        with self.db:
            self.db.execute('begin immediate')
            for e,before,after in changes:
                r=self.ep(e)
                if r.get('book')!=b or r['state']=='발행' or r['body']!=before:
                    raise ValueError('바뀌었거나 발행된 회차가 있어 전체 변경을 취소했습니다.')
                self._snap(r,tag)
                self._save_body(e,before,r['title'],after,r['memo'],r['cursor'])
            for i,old,new,*field in cards:
                column=field[0] if field else 'name'
                if column not in ('name','aliases'):raise ValueError('잘못된 변경 항목입니다.')
                if not self.db.execute(f'update cards set {column}=? where book=? and id=? and {column}=? and trashed=0',(new,b,i,old)).rowcount:
                    raise ValueError('설정이 바뀌어 전체 변경을 취소했습니다.')
            if undo:self.db.execute("delete from desk where book=? and kind='batch' and id=?",(b,undo))
            else:self.db.execute("insert into desk(book,kind,stamp,payload) values(?,'batch',?,?)",
                       (b,stamp(),json.dumps(dict(changes=changes,cards=cards),ensure_ascii=False)))

    def undoBatch(self,b):
        jobs=self.records(b,'batch')
        if not jobs:raise ValueError('취소할 변경이 없습니다.')
        r=jobs[0]
        self.batch(b,[(i,z,a) for i,a,z in r['changes']],[(i,z,a,*f) for i,a,z,*f in r['cards']],r['id'])

def blocks(current,prior):
    a,b=current.split('\n'),prior.split('\n')
    return [(i,j,b[k:l]) for op,i,j,k,l in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes() if op!='equal']

def combine(text,edits):
    lines=text.split('\n')
    for i,j,part in reversed(edits):lines[i:j]=part
    return '\n'.join(lines)

def anchor(body,start,end):
    quote=body[start:end]
    # A single surviving copy is not evidence that the original survived.
    repeated=bool(quote and (body.find(quote)!=start or body.find(quote,start+1)>=0))
    result=dict(quote=quote,left=body[max(0,start-32):start],right=body[end:end+32],repeated=repeated)
    if repeated:
        import hashlib
        result.update(offset=start,revision=hashlib.sha256(body.encode()).hexdigest())
    return result

def locate(body,rec,*,editing=False):
    q=rec.get('quote','')
    if not q:return None
    left,right=rec.get('left',''),rec.get('right','')
    if rec.get('revision'):
        import hashlib
        i=rec.get('offset')
        if isinstance(i,int) and body.startswith(q,i) and hashlib.sha256(body.encode()).hexdigest()==rec['revision']:
            return i
    first=body.find(q)
    if first<0:return None
    unique=body.find(q,first+1)<0
    if unique and rec.get('repeated'):return None
    # Plain, legacy quotes used for looking up a clue can lack context.
    if 'left' not in rec and 'right' not in rec:
        return first if unique and not editing else None
    if not left and not right:
        return first if unique and (not editing or body==q) else None
    context=left+q+right
    start=body.find(context)
    if start>=0 and body.find(context,start+1)<0:return start+len(left)
    # Only navigate loosely to an originally unique note. Writes need both sides.
    if unique and not editing and rec.get('repeated') is False:
        if (left and body[:first].endswith(left)) or (right and body.startswith(right,first+len(q))):
            return first
    return None

def inflect(name,tail):
    # Only decide on a known final Hangul syllable. Leave readings of foreign names to the writer.
    pairs=[('으로','로'),('은','는'),('이','가'),('을','를'),('과','와'),('아','야')]
    h=ord(name[-1])-0xac00
    for consonant,vowel in pairs:
        for particle in (consonant,vowel):
            if not tail.startswith(particle):continue
            rest=tail[len(particle):]
            if rest and rest[0].isalnum() and not (consonant=='으로' and rest.startswith(('부터','서','써','만','도','는'))):continue
            if not 0<=h<11172:return particle,particle,True
            return particle,(consonant if h%28 and not(consonant=='으로' and h%28==8) else vowel),False
    return '','',bool(tail and tail[0].isalnum())

def schedule(episodes,days,overrides,start,n=42):
    queue=[e for e in episodes if e['state']!='발행']
    k=0;blocked=False
    for off in range(n):
        day=start+dt.timedelta(days=off)
        slots=overrides.get(day.isoformat(),int(str(day.weekday()) in days))
        names=[]
        for _ in range(slots):
            ep=queue[k] if k<len(queue) else None
            if not ep or ep['state']!='비축':blocked=True
            names.append((str(ep['pos'])+'화 '+ep['state'] if ep else '미작성')+(' / 확인' if blocked else ''))
            k+=1
        yield day,slots,names

def clashes(entries):
    places={}
    for r in entries:
        if r.get('when','').strip() not in ('','미정','불명','?','미상') and r.get('place') and r.get('who'):
            for name in r['who'].split(','):
                if not name.strip():continue
                places.setdefault((r['when'],name.strip()),set()).add(r['place'])
    return [f'{d} / {who} / '+', '.join(sorted(values)) for (d,who),values in places.items() if len(values)>1]

def assets(entries):
    out={}
    for r in entries:
        key=(r['who'],r['name']+(' ('+r['unit']+')' if r.get('unit') else ''))
        if r['op']=='미상':out[key]=None
        elif r['op']=='확정':out[key]=r['amount']
        elif out.get(key) is not None:out[key]+=r['amount']*(1 if r['op']=='획득' else -1)
        else:out[key]=None
    return out

def visible(r,positions,at,pov):
    if positions.get(r['ep'],10**9)>at:return False
    if pov=='작가':return True
    if pov=='독자':return positions.get(r.get('reveal'),10**9)<=at
    return pov in [x.strip() for x in r.get('who','').split(',')] and positions.get(r.get('learn'),10**9)<=at

def clean(text,spaces=False,blank=False):
    if spaces:text=regex.sub(r'[\u200b\ufeff]','',text).replace('\t','    ').replace('\xa0',' ')
    return regex.sub(r'\n(?:[ \t]*\n){2,}','\n\n',text) if blank else text

def flags(body,previous):
    old={line.strip() for line in previous.splitlines() if len(line.strip())>=22}
    for i,line in enumerate(body.split('\n')):
        issues=[]
        if regex.search(r'TODO|FIXME|@@|▢|\[(?:메모|미완|수정|확인|작업중)',line,regex.I):issues.append('미완성 표시')
        if regex.search(r'[\u200b\ufeff\xa0\t]| +$',line):issues.append('숨은 공백')
        if regex.search(r'[”」][ \t]*[“「]',line):issues.append('붙은 대사')
        if line.strip() in old:issues.append('이전 화와 동일')
        if len(line)>220:issues.append('긴 문단')
        if issues:yield i,' / '.join(issues)

def read_hwpx(path):
    import zipfile
    from xml.etree import ElementTree as ET
    with zipfile.ZipFile(path) as z:
        parts=sorted([x for x in z.infolist() if regex.fullmatch('Contents/section[0-9]+[.]xml',x.filename)],
                     key=lambda x:int(regex.search('[0-9]+',x.filename)[0]))
        if not parts or sum(x.file_size for x in parts)>20000000:raise ValueError('본문을 확인할 수 없거나 너무 큽니다.')
        lines=[]
        for part in parts:
            xml=z.read(part)
            if b'<!DOCTYPE' in xml.upper():raise ValueError('외부 문서 형식을 지원하지 않습니다.')
            for paragraph in ET.fromstring(xml):
                if paragraph.tag.split('}')[-1]!='p':continue
                lines.append(''.join({'t':e.text or '','tab':'\t','lineBreak':'\n'}.get(e.tag.split('}')[-1],'')+(e.tail or '' if e.tag.split('}')[-1] in ('tab','lineBreak') else '') for e in paragraph.iter()))
        if not any(lines):raise ValueError('읽을 수 있는 HWPX 문단이 없습니다.')
        return '\n'.join(lines)
