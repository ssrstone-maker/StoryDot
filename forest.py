"""Local library. Stable episode IDs survive reordering. Never write secrets here."""
from pathlib import Path
import os, sqlite3, datetime as dt, json, tempfile, zipfile, uuid
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET
import regex

VERSION='0.7.0'
STUDIO='Small Lizard Studio'
HOME=Path(os.environ.get('MOONFOREST_HOME',Path(os.environ.get('LOCALAPPDATA',Path.home()))/'MoonForest'))
STATES=['초고','퇴고','비축','발행']
KINDS=['인물','장소','세계관','아이템','복선','메모','사건','사전']
def now():return dt.datetime.now().isoformat(' ',timespec='seconds')
def count(text,space=True,newline=False):
    text=text.replace('\r\n','\n').replace('\r','\n').replace('\u2029','\n').replace('\u2028','\n')
    if not newline:text=text.replace('\n','')
    if not space:text=regex.sub(r'[^\S\n]+','',text)
    if regex.search(r'[\u0300-\u036f\u1100-\u11ff\u200d\ufe0f\U00010000-\U0010ffff]|\p{M}',text):
        return len(regex.findall(r'\X',text))
    return len(text)
def atomic(path,data):
    path=Path(path)
    fd,tmp=tempfile.mkstemp(dir=path.parent,suffix='.partial')
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(data);out.flush();os.fsync(out.fileno())
        os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)
def write_docx(path,text):
    import io
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        paras=''.join('<w:p><w:r><w:t xml:space="preserve">'+escape(p).replace('\t','</w:t><w:tab/><w:t xml:space="preserve">')+'</w:t></w:r></w:p>' for p in text.split('\n'))
        z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+paras+'<w:sectPr/></w:body></w:document>')
    atomic(path,data.getvalue())
def read_file(path):
    if Path(path).suffix.lower()=='.hwpx':return read_hwpx(path)
    if Path(path).suffix.lower()=='.docx':
        with zipfile.ZipFile(path) as z:
            f=z.getinfo('word/document.xml')
            if f.file_size>20000000:raise ValueError('문서가 너무 큽니다.')
            xml=ET.fromstring(z.read(f))
            return '\n'.join(''.join({'t':x.text or '','tab':'\t','br':'\n'}.get(x.tag.split('}')[-1],'') for x in p.iter()) for p in xml.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p'))
    b=Path(path).read_bytes()
    if b.startswith((b'\xff\xfe',b'\xfe\xff')):return b.decode('utf-16')
    try:return b.decode('utf-8-sig')
    except UnicodeError:return b.decode('cp949')

from studio_data import StudioData,read_hwpx

class Library(StudioData):
    def __init__(self,home=HOME):
        self.home=Path(home);self.home.mkdir(parents=True,exist_ok=True)
        self.path=self.home/'library.sqlite3'
        self.db=sqlite3.connect(self.path,timeout=4)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
        PRAGMA foreign_keys=ON;
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS books(id INTEGER PRIMARY KEY,title TEXT NOT NULL,goal INTEGER DEFAULT 5000,days TEXT DEFAULT '01234',include INTEGER DEFAULT 1,nl INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS book_profiles(
            book INTEGER PRIMARY KEY REFERENCES books(id) ON DELETE CASCADE,
            author TEXT NOT NULL, genre TEXT NOT NULL, platform TEXT NOT NULL,
            synopsis TEXT NOT NULL, memo TEXT NOT NULL, cover BLOB);
        CREATE TABLE IF NOT EXISTS episodes(id INTEGER PRIMARY KEY,book INTEGER REFERENCES books(id),pos INTEGER,title TEXT,body TEXT DEFAULT '',state TEXT DEFAULT '초고',memo TEXT DEFAULT '',updated TEXT,rev INTEGER DEFAULT 0,cursor INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS ep_order ON episodes(book,pos);
        CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,ep INTEGER REFERENCES episodes(id),stamp TEXT,label TEXT,title TEXT,body TEXT,memo TEXT);
        CREATE INDEX IF NOT EXISTS ep_history ON history(ep,id);
        CREATE TABLE IF NOT EXISTS cards(id INTEGER PRIMARY KEY,book INTEGER REFERENCES books(id),kind TEXT,name TEXT,aliases TEXT DEFAULT '',detail TEXT DEFAULT '',pin INTEGER DEFAULT 0,source INTEGER REFERENCES episodes(id),quote TEXT DEFAULT '',status TEXT DEFAULT '',due INTEGER REFERENCES episodes(id),folder TEXT DEFAULT '',known TEXT DEFAULT '',since INTEGER REFERENCES episodes(id),former INTEGER REFERENCES cards(id));
        CREATE TABLE IF NOT EXISTS targets(book INTEGER PRIMARY KEY REFERENCES books(id),
            daily INTEGER NOT NULL DEFAULT 0, weekly INTEGER NOT NULL DEFAULT 0, manuscript INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS changes(day TEXT,ep INTEGER REFERENCES episodes(id),delta INTEGER,PRIMARY KEY(day,ep));
        CREATE TABLE IF NOT EXISTS desk(id INTEGER PRIMARY KEY,book INTEGER REFERENCES books(id),ep INTEGER REFERENCES episodes(id),kind TEXT NOT NULL,stamp TEXT,payload TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS desk_index ON desk(book,kind);
        CREATE TABLE IF NOT EXISTS options(name TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS charges(id INTEGER PRIMARY KEY,stamp TEXT,model TEXT,task TEXT,effort TEXT,cost REAL,status TEXT,usage TEXT);
        """)
        if not any(col['name']=='reserved' for col in self.all('pragma table_info(charges)')):
            with self.db:self.db.execute('alter table charges add column reserved REAL')
        if not any(col['name']=='trashed' for col in self.all('pragma table_info(cards)')):
            with self.db:self.db.execute('alter table cards add column trashed INTEGER NOT NULL DEFAULT 0')
        if not self.all('select id from books'):self.example()
    def all(self,sql,*p):return [dict(r) for r in self.db.execute(sql,p)]
    def one(self,sql,*p):
        r=self.db.execute(sql,p).fetchone()
        return dict(r) if r else {}
    def option(self,k,default=None):
        r=self.one('select value from options where name=?',k)
        return json.loads(r['value']) if r else default
    def put(self,k,v):
        with self.db:self.db.execute('insert or replace into options values(?,?)',(k,json.dumps(v)))
    def book(self,b):return self.one('select * from books where id=?',b)
    def profile(self,b):
        return self.one('select author,genre,platform,synopsis,memo,cover from book_profiles where book=?',b) or dict(
            author='',genre='',platform='',synopsis='',memo='',cover=None)
    def _writeProfile(self,b,p):
        values=[p[k] for k in ('author','genre','platform','synopsis','memo')]
        cover=p['cover']
        if not all(isinstance(v,str) for v in values) or (cover is not None and
                (not isinstance(cover,bytes) or len(cover)>12*1024**2)):
            raise ValueError('작품 정보나 표지를 확인하세요.')
        self.db.execute('insert or replace into book_profiles(book,author,genre,platform,synopsis,memo,cover) values(?,?,?,?,?,?,?)',
                        (b,*values,cover))
    def saveProfile(self,b,previous,title,p):
        if not title.strip():raise ValueError('작품 제목을 입력하세요.')
        with self.db:
            updated=self.db.execute('update books set title=? where id=? and title=?',(title.strip(),b,previous))
            if updated.rowcount!=1:raise ValueError('작품 제목이 변경되었습니다. 최신 제목을 확인한 뒤 다시 열어 주세요.')
            self._writeProfile(b,p)
    def targets(self,b):
        return self.one('select daily,weekly,manuscript from targets where book=?',b) or dict(daily=0,weekly=0,manuscript=0)
    def setTargets(self,b,title,goal,include,nl,days,daily,weekly,manuscript):
        if not title.strip() or not 1<=goal<=1000000 or not all(0<=v<=99999999 for v in (daily,weekly,manuscript)):
            raise ValueError('작품명과 목표 분량을 확인하세요.')
        with self.db:
            self.db.execute('update books set title=?,goal=?,include=?,nl=?,days=? where id=?',(title.strip(),goal,include,nl,days,b))
            self.db.execute('insert or replace into targets values(?,?,?,?)',(b,daily,weekly,manuscript))
    def pace(self,b,date):
        start=(date-dt.timedelta(days=date.weekday())).isoformat()
        return self.one("""select coalesce(sum(case when c.day=? then c.delta else 0 end),0) daily,
                coalesce(sum(c.delta),0) weekly from changes c join episodes e on e.id=c.ep
                where e.book=? and c.day between ? and ?""",date.isoformat(),b,start,date.isoformat())
    def newbook(self,title):
        with self.db:
            b=self.db.execute('insert into books(title) values(?)',(title,)).lastrowid
            return self.db.execute('insert into episodes(book,pos,title,updated) values(?,1,?,?)',(b,'',now())).lastrowid
    def episodes(self,b):return self.all('select * from episodes where book=? order by pos',b)
    def ep(self,e):return self.one('select * from episodes where id=?',e)
    def newep(self,b,title='',body=''):
        with self.db:
            return self.db.execute('insert into episodes(book,pos,title,body,updated) select ?,coalesce(max(pos),0)+1,?,?,? from episodes where book=?',(b,title,body,now(),b)).lastrowid
    def move(self,e,d):
        a=self.ep(e);b=self.one('select * from episodes where book=? and pos=?',a['book'],a['pos']+d)
        if b:
            with self.db:self.db.executemany('update episodes set pos=? where id=?',[(a['pos'],b['id']),(b['pos'],e)])
            return True
        return False
    def _snap(self,r,label):
        self.db.execute('insert into history(ep,stamp,label,title,body,memo) values(?,?,?,?,?,?)',(r['id'],now(),label,r['title'],r['body'],r['memo']))
    def snap(self,e,label):
        with self.db:self._snap(self.ep(e),label)
    def save(self,e,title,body,memo,cursor):
        with self.db:
            old=self.ep(e)
            if (title,body,memo)==(old['title'],old['body'],old['memo']):
                if cursor!=old['cursor']:self.db.execute('update episodes set cursor=? where id=?',(cursor,e))
                return
            if old['state']=='발행':raise ValueError('발행본이 잠겨 있습니다. 퇴고로 전환하세요.')
            last=self.one("select stamp from history where ep=? order by id desc limit 1",e)
            if not last or (dt.datetime.now()-dt.datetime.fromisoformat(last['stamp'])).total_seconds()>=180:
                self._snap(old,'자동 기록')
            self._save_body(e,old['body'],title,body,memo,cursor)
    def _save_body(self,e,before,title,body,memo,cursor):
            day=now()[:10]
            self.db.execute('insert into changes values(?,?,?) on conflict(day,ep) do update set delta=delta+excluded.delta',(day,e,count(body)-count(before)))
            self.db.execute('update episodes set title=?,body=?,memo=?,cursor=?,updated=?,rev=rev+1 where id=?',(title,body,memo,cursor,now(),e))
    def state(self,e,status):
        with self.db:
            a=self.ep(e)
            if status=='발행' or a['state']=='발행':self._snap(a,'발행 원고')
            self.db.execute('update episodes set state=? where id=?',(status,e))
    def cards(self,b,trashed=False):
        return self.all('select c.*,s.pos start,f.pos origin,d.pos target from cards c left join episodes s on s.id=c.since left join episodes f on f.id=c.source left join episodes d on d.id=c.due where c.book=? and c.trashed=? order by c.pin desc,c.id',b,int(trashed))
    def moveMemo(self,b,i,restore=False):
        with self.db:
            return bool(self.db.execute("update cards set trashed=? where book=? and id=? and kind='메모' and trashed=?",
                                        (int(not restore),b,i,int(restore))).rowcount)
    def card(self,b,fields,i=None):
        keys='kind name aliases detail pin source quote status due folder known since former'.split()
        data={k:v for k,v in fields.items() if k in keys}
        with self.db:
            if i:
                self.db.execute('update cards set '+','.join(k+'=?' for k in data)+' where id=? and book=?',(*data.values(),i,b));return i
            return self.db.execute('insert into cards(book,'+','.join(data)+') values(?'+',?'*len(data)+')',(b,*data.values())).lastrowid
    def backup(self,target):
        target=Path(target)
        if target.suffix.lower()=='.zip':
            from archives import pack
            return pack(self,target)
        if target.resolve()==self.path.resolve():raise ValueError('현재 작업 파일을 덮어쓸 수 없습니다.')
        target.parent.mkdir(exist_ok=True,parents=True)
        tmp=target.with_name(uuid.uuid4().hex+'.tmp')
        try:
            other=sqlite3.connect(tmp)
            try:
                self.db.backup(other)
                if other.execute('pragma integrity_check').fetchone()[0]!='ok':raise IOError('백업 검증 실패')
                other.execute('pragma journal_mode=DELETE')
            finally:other.close()
            os.replace(tmp,target)
        finally:
            try:tmp.unlink(missing_ok=True)
            except OSError:pass
    def daily(self):
        from archives import daily
        return daily(self,now()[:10])

    def import_book(self,path,book_id=None):
        """Only read data tables. No executable preferences or API logs are imported."""
        from archives import database
        with database(path) as snapshot:return self._import_snapshot(snapshot,book_id)

    def _import_snapshot(self,path,book_id):
        con=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
        con.row_factory=sqlite3.Row
        try:
            con.execute('pragma trusted_schema=off')
            books={r['id']:r['title'] for r in con.execute('select id,title from books')}
            if book_id is None:return books
            old=con.execute('select * from books where id=?',(book_id,)).fetchone()
            eps=list(con.execute('select * from episodes where book=? order by pos',(book_id,)))
            cards=list(con.execute('select * from cards where book=? order by id',(book_id,)))
            if not old or not eps or not 0<old['goal']<=1000000:raise ValueError('읽을 수 없는 작품입니다.')
            with self.db:
                bid=self.db.execute('insert into books(title,goal,days,include,nl) values(?,?,?,?,?)',(old['title']+' (복원본)',old['goal'],''.join(x for x in old['days'] if x in '0123456'),old['include'],old['nl'])).lastrowid
                tables={r[0] for r in con.execute("select name from sqlite_master where type='table'")}
                if 'book_profiles' in tables:
                    profile=con.execute('select author,genre,platform,synopsis,memo,cover from book_profiles where book=?',(book_id,)).fetchone()
                    if profile:self._writeProfile(bid,profile)
                if 'targets' in tables:
                    targets=con.execute('select daily,weekly,manuscript from targets where book=?',(book_id,)).fetchone()
                    if targets and all(type(v)==int and 0<=v<=99999999 for v in targets):
                        self.db.execute('insert into targets values(?,?,?,?)',(bid,*targets))
                mapped={};links={}
                for i,r in enumerate(eps,1):
                    if r['state'] not in STATES:raise ValueError('잘못된 회차 상태')
                    eid=self.db.execute('insert into episodes(book,pos,title,body,memo,state,updated,rev,cursor) values(?,?,?,?,?,?,?,?,?)',(bid,i,r['title'],r['body'],r['memo'],r['state'],r['updated'],r['rev'],r['cursor'])).lastrowid
                    mapped[r['id']]=eid
                    if 'changes' in tables:
                        for rec in con.execute('select day,delta from changes where ep=?',(r['id'],)):
                            self.db.execute('insert into changes values(?,?,?)',(rec['day'],eid,rec['delta']))
                    for h in con.execute('select * from history where ep=? order by id',(r['id'],)):
                        self.db.execute('insert into history(ep,stamp,label,title,body,memo) values(?,?,?,?,?,?)',(eid,h['stamp'],h['label'],h['title'],h['body'],h['memo']))
                for r in cards:
                    if r['kind'] not in KINDS:raise ValueError('알 수 없는 설정 분류')
                    links[r['id']]=self.db.execute('insert into cards(book,kind,name,aliases,detail,pin,source,quote,status,due,folder,known,since) values(?,?,?,?,?,?,?,?,?,?,?,?,?)',(bid,r['kind'],r['name'],r['aliases'],r['detail'],r['pin'],mapped.get(r['source']),r['quote'],'교정' if r['status']=='자동 교체' else r['status'],mapped.get(r['due']),r['folder'],r['known'],mapped.get(r['since']))).lastrowid
                for r in cards:
                    if r['kind']=='메모' and 'trashed' in r.keys() and r['trashed']:
                        self.db.execute('update cards set trashed=1 where id=?',(links[r['id']],))
                    if r['former'] in links:self.db.execute('update cards set former=? where id=?',(links[r['former']],links[r['id']]))
                if 'desk' in tables:self.importDesk(con,book_id,bid,mapped,links)
            return eid
        finally:con.close()

    def example(self):
        e=self.newbook('달을 배달하는 우체국')
        b=self.ep(e)['book']
        stages=[
        ('밤 열두 시의 우편함','도시에서 마지막 전차가 사라지자, 강 건너 우체국에 불이 들어왔다.\n\n서윤은 문 안쪽의 작은 황동 종을 울렸다.'),
        ('반송된 계절','해온은 이곳의 유일한 집배원이었다.\n\n“반송함은 함부로 열면 안 돼. 계절이 새어 나가거든.”'),
        ('사라진 수취인','보낸 사람의 주소는 북쪽 등대였다. 그러나 등대는 십 년 전에 바다에 잠겼다.'),
        ('푸른 밀랍','서윤은 해온에게 북문 열쇠를 건넸다.\n\n“파란 봉인이 찍힌 편지는 절대로 혼자 열지 마.”'),
        ('달이 뜨지 않는 밤','서윤은 오늘도 도착하지 않은 편지를 기다렸다.\n\n열두 시가 지나면 강물 위로 우편열차가 달렸다. 마지막 칸의 창가엔 늘 같은 사람이 앉아 있었다. 얼굴을 가린 채, 무릎에 새하얀 상자를 올려 둔 사람.\n\n“오늘은 역에 나가지 않는 게 좋겠어.”\n\n뒤에서 해온의 목소리가 들렸다. 비에 젖은 그의 손에는 낯익은 북문 열쇠가 들려 있었다.\n\n“왜? 무슨 일 있어?”\n\n해온은 대답 대신 창밖을 가리켰다.\n\n강 위로 기차가 오고 있었다. 그러나 오늘은, 마지막 칸이 맨 앞에 달려 있었다.')]
        ids=[]
        for j,(t,v) in enumerate(stages):
            x=e if j==0 else self.newep(b);ids.append(x)
            self.db.execute('update episodes set title=?,body=?,state=? where id=?',(t,v,['발행','발행','발행','비축','초고'][j],x))
        self.db.commit()
        for kind,n,aliases,desc,j,q in [('인물','서윤','한서윤, 신입','강 건너 우체국의 신입 직원. 사라진 언니의 편지를 기다린다.',0,'서윤은 문 안쪽의 작은 황동 종을 울렸다.'),('인물','해온','집배원','밤길을 맡은 집배원. 서윤에게는 반말을 쓴다.',1,'해온은 이곳의 유일한 집배원이었다.'),('아이템','북문 열쇠','','4화에서 서윤이 해온에게 맡겼다. 낡은 황동 열쇠.',3,'서윤은 해온에게 북문 열쇠를 건넸다.'),('복선','파란 봉인','푸른 밀랍','편지를 혼자 열면 안 되는 이유를 밝혀야 한다.',3,'파란 봉인이 찍힌 편지는 절대로 혼자 열지 마.'),('장소','북쪽 등대','','십 년 전 수몰된 등대.',2,'등대는 십 년 전에 바다에 잠겼다.')]:
            self.card(b,dict(kind=kind,name=n,aliases=aliases,detail=desc,source=ids[j],quote=q,status='진행 중' if kind=='복선' else '',since=ids[j]))
        self.put('last',ids[-1]);self.put('sample',b)
