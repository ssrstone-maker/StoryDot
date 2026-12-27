"""Local, single-device HTTPS transport. Only the GUI thread accesses the library."""
from pathlib import Path
import socket, datetime as dt, ipaddress, ssl, tempfile, secrets, threading, queue, time, json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT=47831
def tls(addr):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes,serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ec
    key=ec.generate_private_key(ec.SECP256R1())
    name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,'StoryDot LAN')])
    now=dt.datetime.now(dt.timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name)
          .public_key(key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now-dt.timedelta(minutes=5)).not_valid_after(now+dt.timedelta(days=2))
          .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(addr))]),False)
          .sign(key,hashes.SHA256()))
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    with tempfile.TemporaryDirectory() as tmp:
        file=Path(tmp)/'lan.pem'
        password=secrets.token_urlsafe()
        file.write_bytes(cert.public_bytes(ser.Encoding.PEM)+key.private_bytes(
            ser.Encoding.PEM,ser.PrivateFormat.PKCS8,ser.BestAvailableEncryption(password.encode())))
        ctx.load_cert_chain(file,password=password)
    return ctx,cert.fingerprint(hashes.SHA256()).hex().upper()

class LocalServer(ThreadingHTTPServer):
    allow_reuse_address=False
    def __init__(self,addr,port=PORT):
        self.tls,self.fingerprint=tls(addr)
        self.page=Path(__file__).with_name('phone.html').read_bytes()
        self.script=Path(__file__).with_name('phone.js').read_bytes()
        self.slots=threading.BoundedSemaphore(8)
        self.calls=queue.Queue(8)
        super().__init__((addr,port),Request)
        self.host=addr+':'+str(self.server_port)
        self.url='https://'+self.host
        threading.Thread(target=self.serve_forever,args=(.08,),daemon=True).start()
    def process_request(self,s,addr):
        if self.slots.acquire(False):super().process_request(s,addr)
        else:s.close()
    def process_request_thread(self,s,addr):
        try:
            s.settimeout(6)
            with self.tls.wrap_socket(s,server_side=True) as stream:
                self.finish_request(stream,addr)
                stream.shutdown(socket.SHUT_WR)
        except (OSError,ValueError):pass
        finally:s.close();self.slots.release()
    def stop(self):
        self.shutdown();self.server_close()

class Request(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,code,body,mime='application/json'):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if self.headers.get('Host')!=self.server.host:return self.reply(403,{})
        if self.path=='/':return self.reply(200,self.server.page,'text/html')
        if self.path=='/phone.js':return self.reply(200,self.server.script,'text/javascript')
        self.reply(404,{})
    def do_POST(self):
        try:
            size=int(self.headers['Content-Length'] or '0')
            if not 0<size<=4_000_000:return self.reply(413,{})
            raw=self.rfile.read(size)
        except ValueError:return self.reply(400,{})
        if (self.path!='/sync' or self.headers.get('Host')!=self.server.host or
            self.headers.get('Origin')!=self.server.url or self.headers.get_content_type()!='application/json'
            or 'Transfer-Encoding' in self.headers):return self.reply(403,{})
        try:
            data=json.loads(raw.decode('utf8'))
            if not isinstance(data,dict):raise ValueError()
        except (ValueError,RecursionError):return self.reply(400,{})
        result=queue.Queue(1)
        try:
            self.server.calls.put_nowait((time.monotonic()+5,data,self.client_address[0],result))
            self.reply(200,result.get(timeout=6))
        except (queue.Empty,queue.Full):self.reply(503,{})

class Pair:
    def __init__(self):
        self.secret=secrets.token_urlsafe(24)
        self.expires=time.monotonic()+600
        self.device=None
        self.pending=None
        self.code=''
    def check(self,data,address):
        now=time.monotonic()
        key=data.get('key')
        if now>=self.expires or not isinstance(key,str) or len(key)!=64 or not key.isascii():return 'expired'
        if self.device:
            if not secrets.compare_digest(key,self.device):return 'expired'
            self.expires=now+3600
            return 'ok'
        if self.pending:
            return 'wait' if self.pending[0]==key else 'expired'
        token=data.get('token')
        if not isinstance(token,str) or not token.isascii() or not secrets.compare_digest(self.secret,token):return 'expired'
        self.pending=(key,address)
        self.expires=now+100
        self.code=f'{secrets.randbelow(1000000):06}'
        self.secret=''
        return 'wait'
    def approve(self):
        if self.pending and self.expires>time.monotonic():
            self.device=self.pending[0];self.pending=None
            self.expires=time.monotonic()+3600

