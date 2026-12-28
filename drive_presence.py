"""Advisory only. Presence must never lock an episode or consume a revision."""
import re,secrets,time
from drive_api import is_trial

FIELDS='id,appProperties,shared,trashed,ownedByMe,owners(permissionId),mimeType'

def state(props,key,ep,now):
    status=''
    for k,v in props.items():
        if k==key or not re.fullmatch(r'sdLive[a-f0-9]{12}',k):continue
        parts=str(v).split('|')
        if len(parts)!=4 or parts[0]!=ep or parts[1] not in ('P','W'):continue
        try:seen,edited=map(int,parts[2:])
        except ValueError:continue
        if not -10<=now-seen<=65:continue
        device='다른 PC' if parts[1]=='P' else '웹'
        if 0<edited<=seen and -10<=now-edited<=35:return device+'에서 편집 중'
        status=device+'에서 열어 둠'
    return status

def send(d,scope,key,edited):
    owner,book,folder,ep=scope
    if not re.fullmatch(r'[-\w]+',folder) or not re.fullmatch('[0-9a-f]{32}',ep):raise ValueError()
    path='files/'+folder
    f=d.call(path,fields=FIELDS)
    props=f.get('appProperties',{})
    if (is_trial(f) or f.get('shared') is not False or f.get('trashed') is not False or
        not f.get('ownedByMe') or f.get('owners',[{}])[0].get('permissionId')!=owner or
        f.get('mimeType')!='application/vnd.google-apps.folder' or props.get('storydot')!=book):raise ValueError()
    stamp=int(time.time())
    value=f'{ep}|P|{stamp}|{edited}'
    return d.call(path,'PATCH',obj={'appProperties':{key:value}},fields='appProperties')['appProperties']

class Presence:
    def __init__(self,desk):
        self.d=desk
        device=desk.a.path.with_name('drive-device.txt')
        try:
            if not device.exists():device.write_text(secrets.token_hex(6),encoding='ascii')
            token=device.read_text(encoding='ascii')
            if not re.fullmatch('[0-9a-f]{12}',token):raise ValueError()
        except (OSError,ValueError):token=secrets.token_hex(6)
        self.key='sdLive'+token
        self.scope=None;self.change=None;self.running=False
        self.muted=desk.w.store.option('driveMuteDay')
        desk.w.peerHide.clicked.connect(self.mute)
    def mute(self):
        self.muted=time.strftime('%Y-%m-%d')
        self.d.w.store.put('driveMuteDay',self.muted)
        self.d.w.peerHide.hide()
        self.tick()
    def tick(self):
        d=self.d;w=d.w;c=d.a.cfg;b=w.bid
        info=d.s.info(b)
        linked=bool(info.get('active') and info.get('folder'))
        ep=w.store.one('select ep from sd_map where e=? and b=?',w.eid,b).get('ep') if linked else None
        scope=(info['owner'],info['book'],info['folder'],ep) if ep and c.get('owner')==info['owner'] else None
        now=int(time.time())
        online=bool(scope and not w.isMinimized() and w.isVisible() and c.get('expires_at',float('inf'))>now)
        if not online or scope!=self.scope:
            self.scope=scope if online else None
            self.props=None;self.last=0;self.sent=0
        msg=''
        if linked:
            if self.props is None or not 0<=now-self.last<=45:msg='다른 기기 상태 미확인'
            else:msg=state(self.props,self.key,ep,now)
        alert=msg.endswith('편집 중') and self.muted!=time.strftime('%Y-%m-%d')
        w.peerText.setText(msg+('  /  같은 회차입니다. 이어 쓰기 전 지금 동기화하세요.' if alert else ''))
        w.peerHide.setVisible(alert)
        w.peerBar.setVisible(bool(msg))
        if not online or self.running or d.busy or d.a.cancel.is_set():return
        edited=self.change[2] if self.change and self.change[:2]==(b,w.eid) else 0
        if not 0<=now-edited<=35:edited=0
        if 0<=now-self.last<(3 if edited and not self.sent else 15):return
        # Only the sync worker may rotate credentials.
        if 'expires_at' not in c and time.monotonic()+2>=d.a.until:return
        try:client=d.a.client()
        except (ValueError,KeyError):return
        self.running=True;self.last=now;self.sent=edited
        def done(result,error):
            self.running=False
            if scope==self.scope and self.last==now:self.props=None if error else result
        w.worker(lambda:send(client,scope,self.key,edited),done)
