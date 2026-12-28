"""Google desktop OAuth with PKCE. Tokens are protected outside the manuscript DB."""
import os, base64, hashlib, hmac, http.client, json, re, secrets, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler,HTTPServer
from urllib.parse import parse_qs,urlsplit,urlencode
from pathlib import Path
from forest import atomic
from writer_ai import protect

CLIENT=r'[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com'
SCOPE='https://www.googleapis.com/auth/drive.file'
API='www.googleapis.com'
def unpack(raw):
    return json.loads(raw.decode('utf-8-sig'))
def encoded(x):
    return base64.urlsafe_b64encode(x).rstrip(b'=').decode()
def request(host,method,path,headers,data=None):
    c=http.client.HTTPSConnection(host,timeout=18)
    try:
        c.request(method,path,data,headers)
        r=c.getresponse();result=r.read(6_000_001)
        if host=='oauth2.googleapis.com' and r.status in (400,401) and (b'client_secret' in result or b'invalid_client' in result):
            raise ValueError('이 PC에 스토리닷 Google 로그인 등록이 필요합니다. 등록 전에는 같은 Wi-Fi에서 휴대폰 연결(Ctrl+Shift+L)을 이용하세요.')
        if r.status==401 or (host=='oauth2.googleapis.com' and r.status==400):
            raise ValueError('Google 로그인을 다시 확인하세요.')
        if r.status in (403,404):raise ValueError('Drive 권한, 저장 공간과 폴더를 확인하세요.')
        if r.status//100!=2 or len(result)>6_000_000:raise ValueError('Google 응답을 확인할 수 없습니다. 원고는 PC에 남아 있습니다.')
        return result
    except (OSError,http.client.HTTPException):raise ValueError('인터넷 연결을 확인하세요. 다음에 다시 시도합니다.') from None
    finally:c.close()

def token(params):
    r=unpack(request('oauth2.googleapis.com','POST','/token',{'Content-Type':'application/x-www-form-urlencoded'},urlencode(params).encode()))
    if not r.get('access_token') or SCOPE not in r.get('scope',SCOPE).split():
        raise ValueError('스토리닷 파일 접근 권한이 필요합니다.')
    return r

DESKTOP_ID='19092778909-urhmfp4hqup9vv1tsi3ciic6es31d06v.apps.googleusercontent.com'
WEB_ID='19092778909-h1i5ulcjo3mnblhjp5db2cv2tb5oiaqn.apps.googleusercontent.com'
def client_path():
    return Path(os.environ['LOCALAPPDATA'])/'StoryDot'/'oauth-windows.dpapi'

def client_settings():
    cfg=dict(client_id=DESKTOP_ID,web=WEB_ID)
    p=client_path()
    if p.is_file():
        try:
            d=unpack(protect(p.read_bytes(),True))
            if d['client_id']==DESKTOP_ID and d.get('client_secret'):
                cfg['client_secret']=d['client_secret']
        except Exception:raise ValueError('이 Windows 계정에서 Google 연결 정보를 열 수 없습니다.') from None
    return cfg

def client_fields(cfg):
    d=dict(client_id=cfg['client_id'])
    if cfg.get('client_secret'):d['client_secret']=cfg['client_secret']
    return d

def authorize(settings,cancel):
    verifier=secrets.token_urlsafe(48);state=secrets.token_urlsafe(32)
    reply={}
    class Callback(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(3);super().setup()
        def log_message(self,*a):pass
        def do_GET(self):
            url=urlsplit(self.path);q=parse_qs(url.query)
            if url.path!='/' or self.headers.get('Host')!=host or q.get('state')!=[state]:
                return self.send_error(400)
            reply['code']=q.get('code',[''])[0]
            self.send_response(200)
            self.send_header('Content-Type','text/plain; charset=utf-8')
            self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer')
            self.end_headers()
            self.wfile.write('스토리닷으로 돌아가 연결 상태를 확인하세요. 이 창은 닫아도 됩니다.'.encode())
    with HTTPServer(('127.0.0.1',0),Callback) as server:
        host=f'127.0.0.1:{server.server_port}';uri='http://'+host+'/'
        qs=dict(client_id=settings['client_id'],redirect_uri=uri,response_type='code',scope=SCOPE,
                access_type='offline',state=state,prompt='select_account consent',include_granted_scopes='false',
                code_challenge_method='S256',code_challenge=encoded(hashlib.sha256(verifier.encode()).digest()))
        server.timeout=.4
        if not webbrowser.open('https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(qs)):
            raise ValueError('기본 브라우저에서 로그인 화면을 열 수 없습니다.')
        end=time.monotonic()+180
        while not reply and time.monotonic()<end and not cancel.is_set():server.handle_request()
    if not reply.get('code') or cancel.is_set():raise ValueError('로그인이 취소되거나 만료됐습니다.')
    t=token(dict(**client_fields(settings),code=reply['code'],
          code_verifier=verifier,redirect_uri=uri,grant_type='authorization_code'))
    user=Drive(t['access_token']).user()
    if not t.get('refresh_token'):raise ValueError('Google 연결을 다시 승인하세요.')
    return dict(settings,refresh_token=t['refresh_token'],owner=user['permissionId'],email=user.get('emailAddress',''))

class Account:
    def __init__(self,home):
        self.path=Path(home)/'drive.dpapi'
        self.access=None;self.until=0;self.cancel=threading.Event()
        self.cfg={}
        if self.path.is_file():
            try:self.cfg=unpack(protect(self.path.read_bytes(),True))
            except Exception:pass
    def store(self,settings):
        atomic(self.path,protect(json.dumps(settings).encode()))
        self.cfg=settings;self.until=0;self.access=None
    def client(self):
        c=self.cfg
        if 'expires_at' in c:
            if time.time()>=c['expires_at']:raise ValueError('Google 로그인이 만료됐습니다. 다시 로그인하세요.')
            return Drive(c['access_token'])
        if time.monotonic()>=self.until:
            t=token(dict(**client_fields(c),refresh_token=c['refresh_token'],grant_type='refresh_token'))
            self.access=t['access_token'];self.until=time.monotonic()+max(0,int(t.get('expires_in',3600))-120)
            if t.get('refresh_token'):self.store(dict(c,refresh_token=t['refresh_token']));return Drive(t['access_token'])
        return Drive(self.access)

def name(raw):
    return 'sd1-'+hashlib.sha256(raw).hexdigest()+'.json'

def is_trial(row):
    props=row.get('appProperties') or {}
    return 'sdTestRun' in props or 'sdTestRoot' in props

class Drive:
    def __init__(self,key):self.key=key
    def call(self,path,method='GET',obj=None,raw=False,**args):
        headers={'Authorization':'Bearer '+self.key}
        data=None
        if raw and obj is not None:
            sep=secrets.token_hex(24)
            headers['Content-Type']='multipart/related; boundary='+sep
            data=b''.join(('--'+sep+'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n').encode()+v+b'\r\n' for v in obj)+('--'+sep+'--\r\n').encode()
        elif obj is not None:
            headers['Content-Type']='application/json';data=json.dumps(obj).encode()
        result=request(API,method,('/upload' if data and raw else '')+'/drive/v3/'+path+'?'+urlencode(args),headers,data)
        return result if raw and not data else unpack(result)
    def user(self):return self.call('about',fields='user(permissionId,emailAddress)')['user']
    def list(self,q,*,details=False,all_visible=False):
        items=[];page=''
        while True:
            fields='id,name,appProperties,shared,sha256Checksum'
            if details:fields+=',parents,mimeType,trashed,driveId,ownedByMe,owners(permissionId),capabilities(canAddChildren,canMoveItemWithinDrive)'
            restriction="" if all_visible else "'me' in owners and "
            r=self.call('files',q=("" if details else "trashed=false and ")+restriction+q,spaces='drive',fields='nextPageToken,incompleteSearch,files('+fields+')',pageSize=1000,**({'pageToken':page} if page else {}))
            if r.get('incompleteSearch'):raise ValueError('Drive 목록이 완전하지 않습니다.')
            items.extend(r.get('files',[]));page=r.get('nextPageToken')
            if not page:return items
    def folder(self,book,prior):
        if not re.fullmatch('[a-f0-9]{32}',book):raise ValueError()
        items=self.list("mimeType='application/vnd.google-apps.folder' and appProperties has { key='storydot' and value='"+book+"' }")
        items=[x for x in items if not is_trial(x)]
        if len(items)>1 or prior and (not items or items[0]['id']!=prior):raise ValueError('기존 Drive 폴더를 찾을 수 없거나 중복됩니다. 동기화를 보류합니다.')
        if items and items[0].get('shared') is not False:raise ValueError('폴더의 비공개 상태를 확인할 수 없습니다. 공유 설정을 확인하세요.')
        if items:return items[0]['id']
        raise ValueError('새 작품 저장 위치를 확인하세요.')
    def files(self,folder,*,known=(),move_owner=None):
        if not re.fullmatch(r'[\w-]+',folder):raise ValueError()
        files={};unchecked=[]
        query="'"+folder+"' in parents"
        # During a folder move, inspect every visible child, including non-owned items.
        rows=self.list(query+' and trashed=false',details=True,all_visible=True) if move_owner else self.list(query)
        ids=set()
        for row in rows:
            n=row['name']
            if move_owner:
                if (not re.fullmatch(r'sd1-[a-f0-9]{64}\.json',n) or not re.fullmatch(r'[-\w]+',row.get('id',''))
                    or row['id'] in ids or row['id']==folder or row.get('parents')!=[folder]
                    or not row.get('mimeType') or row['mimeType'].startswith('application/vnd.google-apps.')
                    or row.get('ownedByMe') is not True or row.get('trashed') is not False or row.get('driveId')
                    or [o.get('permissionId') for o in row.get('owners',[])]!=[move_owner] or is_trial(row)):
                    raise ValueError('원고 외의 항목이 있거나 소유자와 위치를 확인할 수 없습니다. 폴더 내용을 확인하세요.')
                ids.add(row['id'])
            if not re.fullmatch(r'sd1-[a-f0-9]{64}\.json',n):continue
            if n in files:raise ValueError('같은 이름의 판본이 여러 개입니다. 파일을 삭제하지 말고 중복을 확인하세요.')
            if row.get('shared') is not False:raise ValueError('공유된 판본이 있거나 공유 상태가 불분명합니다. 작품 폴더 안의 파일 공유 설정을 확인하세요.')
            digest=row.get('sha256Checksum')
            if digest and digest!=n[4:-5]:raise ValueError('Drive 판본의 내용이 바뀌었습니다. 기기 원고를 유지했습니다.')
            files[n]=row['id']
            if not digest and n in known:unchecked.append(n)
        for n in unchecked:self.read(files[n],n)
        return files
    def read(self,fid,filename):
        if not re.fullmatch(r'[\w-]+',fid):raise ValueError()
        data=self.call('files/'+fid,raw=True,alt='media')
        if name(data)!=filename:raise ValueError('판본 확인값이 다릅니다. 원고를 유지했습니다.')
        return data
    def upload(self,folder,raw):
        n=name(raw)
        meta=json.dumps(dict(name=n,parents=[folder],mimeType='application/json')).encode()
        fid=self.call('files','POST',raw=True,obj=(meta,raw),uploadType='multipart',fields='id')['id']
        self.read(fid,n)

