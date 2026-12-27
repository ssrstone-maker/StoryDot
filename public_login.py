"""Google Identity Services browser sign-in. No project secret or hosted token relay."""
import json,secrets,time,webbrowser
from http.server import HTTPServer,BaseHTTPRequestHandler
from drive_api import SCOPE,Drive

CLIENT='238995239625-2dlo5p5s6eq8b5to5bknpc76svokegsv.apps.googleusercontent.com'
SITE='https://storydot-writing.web.app'
PORT=48951
ORIGIN=f'http://127.0.0.1:{PORT}'
PAGE="""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>스토리닷 로그인</title>
<style>body{font:16px/1.75 system-ui;background:#faf9f6;color:#2e2927;margin:12vh auto;padding:25px;max-width:500px}
h1{font-size:26px}button{background:#362e2b;color:white;border:0;padding:14px 24px;border-radius:9px;font:inherit;cursor:pointer}button:disabled{opacity:.55}p{white-space:pre-wrap}</style>
<main><strong>스토리닷 / 외부 집필</strong><h1>집필할 Google 계정을 선택하세요</h1>
<p>내 PC와 휴대폰에서 같은 계정을 사용하세요. 스토리닷에서 사용하는 Drive 파일에만 접근합니다.</p>
<p>처음 로그인하면 PC에서 직접 연결한 작품만 동기화합니다. 기존에 연결한 작품은 다시 로그인하면 동기화가 재개됩니다.</p>
<button id="login" disabled>Google로 로그인</button><p id="status" role="status">로그인을 준비하는 중입니다.</p></main>
<script nonce="NONCE">
const button=document.getElementById('login'),info=document.getElementById('status');
async function finish(data){
 button.disabled=true;
 try{
  const r=await fetch('/done',{method:'POST',headers:{'Content-Type':'application/json','X-StoryDot':'NONCE'},body:JSON.stringify(data),credentials:'omit',redirect:'error'});
  if(!r.ok)throw Error();
  info.textContent=data.error?'로그인을 중단했습니다. PC에서 다시 시도하세요.':'인증 응답을 받았습니다. 창을 닫고 스토리닷에서 연결 결과를 확인하세요.'
 }catch{info.textContent='PC 로그인 대기 시간이 지났습니다. 스토리닷에서 다시 시작하세요.'}
}
function ready(){
 const client=google.accounts.oauth2.initTokenClient({client_id:'CLIENTID',scope:'PERMISSION',include_granted_scopes:false,
 callback:r=>r.error||!r.access_token||!google.accounts.oauth2.hasGrantedAllScopes(r,'PERMISSION')?finish({error:true}):finish({token:r.access_token,seconds:r.expires_in}),
 error_callback:()=>finish({error:true})});
 button.disabled=false;info.textContent='로그인 창이 열리지 않으면 팝업 허용 여부를 확인하세요.';
 button.onclick=()=>{button.disabled=true;client.requestAccessToken({prompt:'select_account'})}
}
const script=document.createElement('script');script.src='https://accounts.google.com/gsi/client';script.onload=ready;
script.onerror=()=>info.textContent='Google에 연결하지 못했습니다. 네트워크를 확인하고 다시 로그인하세요.';document.head.append(script)
</script></html>"""

def authorize(cancel):
    nonce=secrets.token_urlsafe(32)
    route='/'+secrets.token_urlsafe(32)
    page=PAGE.replace('NONCE',nonce).replace('CLIENTID',CLIENT).replace('PERMISSION',SCOPE).encode()
    reply={}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def setup(self):
            self.request.settimeout(3)
            super().setup()
        def valid_host(self):
            return self.headers.get('Host')==ORIGIN.split('//')[1]
        def do_GET(self):
            if not self.valid_host() or self.path!=route:return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Cross-Origin-Opener-Policy','same-origin-allow-popups')
            self.send_header('Referrer-Policy','strict-origin-when-cross-origin')
            self.send_header('Content-Security-Policy',"default-src 'none'; frame-ancestors 'none'; base-uri 'none'; script-src 'nonce-"+nonce+"' https://accounts.google.com/gsi/client; connect-src 'self' https://accounts.google.com/gsi/; frame-src https://accounts.google.com/gsi/; style-src 'unsafe-inline' https://accounts.google.com/gsi/style")
            self.end_headers();self.wfile.write(page)
        def do_POST(self):
            if (not self.valid_host() or self.path!='/done' or self.headers.get('Origin')!=ORIGIN
                or self.headers.get('X-StoryDot')!=nonce or self.headers.get('Content-Type')!='application/json'):
                return self.send_error(403)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 1<=size<=16384:raise ValueError()
                data=json.loads(self.rfile.read(size))
                if not isinstance(data,dict):raise ValueError()
                if data.get('error'):reply['error']=True
                else:
                    token=data.get('token')
                    if not isinstance(token,str) or not token.isascii() or not token.isprintable() or not token:raise ValueError()
                    seconds=min(3600,int(data.get('seconds',0)))
                    if seconds<60:raise ValueError()
                    reply.update(access_token=token,expires_at=time.time()+seconds-40)
            except (ValueError,TypeError,OverflowError):
                return self.send_error(400)
            self.send_response(204);self.end_headers()
    try:server=HTTPServer(('127.0.0.1',PORT),Handler)
    except OSError:raise ValueError('PC 로그인 창이 이미 열려 있거나 포트를 사용할 수 없습니다. 잠시 후 다시 시도하세요.')
    with server:
        server.timeout=.4
        if not webbrowser.open(ORIGIN+route):raise ValueError('브라우저를 열 수 없습니다.')
        deadline=time.monotonic()+180
        while not reply and not cancel.is_set() and time.monotonic()<deadline:server.handle_request()
    if not reply.get('access_token') or cancel.is_set():raise ValueError('로그인이 취소되거나 만료됐습니다. 다시 로그인하세요.')
    user=Drive(reply['access_token']).user()
    if not user.get('permissionId'):raise ValueError('Drive 사용자 확인에 실패했습니다.')
    return dict(reply,client_id=CLIENT,web=CLIENT,email=user.get('emailAddress',''),owner=user['permissionId'])
