import io,queue,socket,time,ipaddress
from PySide6.QtNetwork import QNetworkInterface
from ui import *
from phone_server import LocalServer,Pair
from phone_sync import Session

def networks():
    preferred=''
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        try:s.connect(('192.168.0.1',9));preferred=s.getsockname()[0]
        except OSError:pass
    nets=[]
    for it in QNetworkInterface.allInterfaces():
        if not it.flags() & QNetworkInterface.IsRunning:continue
        for entry in it.addressEntries():
            a=entry.ip().toString()
            if entry.ip().toIPv4Address() and any(ipaddress.ip_address(a) in ipaddress.ip_network(x) for x in ('192.168.0.0/16','10.0.0.0/8','172.16.0.0/12')):
                nets.append((a,it.humanReadableName()+'   /   '+a))
    return sorted(nets,key=lambda r:r[0]!=preferred)

def qr(url):
    import segno
    code=segno.make_qr(url,error='m')
    buf=io.BytesIO()
    code.save(buf,kind='png',scale=max(3,270//code.symbol_size()[0]),border=4)
    return buf.getvalue()

class PhoneLink(QDialog):
    def __init__(self,w,interfaces):
        super().__init__(w)
        self.w=w;self.server=None;self.pair=None;self.busy=False
        self.setWindowTitle('스토리닷  /  휴대폰 연결')
        self.setFixedWidth(476)
        self.session=Session(w.store,w.eid,w.reviewEpisode()['shelf'])
        self.interfaces=interfaces
        self.net=combo([t for a,t in interfaces])
        self.image=label();self.image.setAlignment(Qt.AlignCenter)
        self.status=label('','heading',True)
        self.scope=label('','',True)
        self.guide=label('','muted',True)
        self.cert=label('','muted',True)
        self.cert.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.acceptPhone=btn('번호 확인 후 연결',self.approve,role='primary')
        self.start=btn('QR 다시 만들기',self.begin,role='outline')
        self.minimize=btn('접어 두기',self.hide,role='outline')
        self.setLayout(col(self.scope,self.net,self.image,self.status,self.guide,self.cert,
            box(self.start,self.acceptPhone,1,self.minimize,btn('연결 종료',self.close,role='outline')),pad=20,gap=12))
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick)
        self.finished.connect(self.shutdown)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.net.currentIndexChanged.connect(self.begin)
        self.begin()
    def showLink(self):
        self.showNormal();self.raise_();self.activateWindow()
    def shutdown(self,*args):
        self.stop()
        self.w.phoneLink=None
    def stop(self):
        self.timer.stop()
        if self.server:
            self.server.stop();self.server=None
        self.w.phoneAction.setText('휴대폰 연결    Ctrl+Shift+L')
        self.indicator('')
    def indicator(self,text):
        w=self.w
        w.phoneBadge.setText(text)
        w.phoneBadge.setVisible(bool(text))
    def episode(self):
        r=self.session.view()
        self.scope.setText(f"{r['work'][:40]}   /   {r['pos']}화   {r['doc']['title'][:50] or '제목 없음'}")
    def begin(self,*a):
        self.stop()
        self.pair=None
        self.episode()
        self.image.clear();self.cert.clear();self.cert.show()
        self.acceptPhone.hide();self.minimize.hide();self.start.show()
        try:
            self.server=LocalServer(self.interfaces[self.net.currentIndex()][0])
            self.pair=Pair()
            self.url=self.server.url+'/#'+self.pair.secret
            img=QPixmap();img.loadFromData(qr(self.url))
            self.image.setPixmap(img);self.image.show()
            fp=self.server.fingerprint
            self.cert.setText('인증서 SHA-256\n'+fp[:32]+'\n'+fp[32:])
            self.guide.setText('같은 Wi-Fi에서 카메라로 스캔하세요. 개인용 인증서 경고가 뜨면 주소와 인증서 지문을 확인하세요. 확인할 수 없다면 진행하지 마세요.\n'+self.server.url+'\n이 회차의 제목, 본문 편집과 같은 작품에 새 회차 추가를 허용합니다.')
            self.status.setText('휴대폰으로 QR을 스캔하세요')
            self.timer.start(90)
        except Exception as ex:
            self.stop()
            self.status.setText('연결을 시작할 수 없습니다')
            self.guide.setText('다른 Wi-Fi 주소를 선택하거나 다른 스토리닷의 연결을 종료한 뒤 다시 시도하세요.\n'+str(ex))
        QTimer.singleShot(0,self.adjustSize)
    def approve(self):
        self.pair.approve()
        if not self.pair.device:return
        self.net.setEnabled(False);self.start.hide();self.acceptPhone.hide();self.minimize.show()
        self.status.setText('휴대폰 연결됨')
        self.guide.setText('접어 두면 계속 동기화됩니다. 연결창을 다시 열려면 Ctrl+Shift+L을 누르세요.\n휴대폰에서 PC 저장 완료를 확인한 뒤 연결을 종료하세요.')
        self.w.phoneAction.setText('휴대폰 연결 관리    Ctrl+Shift+L')
        self.indicator('휴대폰 연결됨')
        self.adjustSize()
    def tick(self):
        if self.busy or not self.server:return
        if time.monotonic()>self.pair.expires:
            self.stop();self.pair=None;self.image.hide();self.cert.hide();self.status.setText('연결 시간이 만료됐습니다')
            self.guide.setText('QR을 다시 만들고 휴대폰에서 재연결하세요.')
            if not self.isVisible():self.reject();return
            self.net.setEnabled(True);self.acceptPhone.hide();self.start.show();self.minimize.hide();return
        if self.pair.secret:self.status.setText('QR 스캔 대기   /   '+str(int(self.pair.expires-time.monotonic()))+'초')
        try:end,p,addr,res=self.server.calls.get_nowait()
        except queue.Empty:return
        if time.monotonic()>end:return
        self.busy=True
        try:
            state=self.pair.check(p,addr)
            if state=='wait':
                if not self.acceptPhone.isVisible():
                    self.image.hide();self.cert.hide();self.acceptPhone.show()
                    self.status.setText('연결 번호   '+self.pair.code)
                    self.guide.setText(addr+'에서 연결을 요청했습니다.\n휴대폰에 표시된 번호가 같을 때만 승인하세요. 모르는 요청이면 연결을 종료하세요.')
                    self.start.setText('거절 후 새 QR');self.showLink();self.adjustSize()
                res.put(dict(state='wait',code=self.pair.code))
            elif state!='ok':res.put(dict(state=state))
            else:res.put(self.handle(p))
        except (ValueError,TypeError,KeyError):res.put(dict(state='invalid'))
        except Exception as ex:
            self.status.setText('동기화 보류 / '+type(ex).__name__)
            res.put(dict(state='error'))
        finally:self.busy=False
    def handle(self,p):
        w=self.w;s=self.session
        # Don't interrupt composition, modal actions or a pending desktop save.
        if QApplication.activeModalWidget() or w.loading or w.editor.composing or w.auto.isActive() or not w.isEnabled():
            return dict(state='busy')
        before=w.store.ep(s.eid)
        if w.eid==s.eid and (w.ep['rev']!=before['rev'] or w.editor.toPlainText()!=before['body']
                    or w.title.text()!=before['title'] or w.ep['memo']!=before['memo']):
            return dict(state='busy')
        ans=s.run(p)
        if ans['state']=='changed':return ans
        new=s.eid!=before['id']
        if new or ans['rev']!=before['rev']:
            if w.bid==s.book:w.cloud.edited()
            self.episode()
            if w.eid==before['id']:
                w.loadSaved(s.eid)
                w.note('휴대폰 동기화됨')
            elif w.bid==s.book:
                r=w.store.ep(s.eid)
                if new:
                    w.eps.append(r)
                    it=item(w.chapters,'',s.eid)
                    w.info.setText(f'총 {len(w.eps)}화')
                else:
                    w.eps[r['pos']-1]=r
                    it=w.chapters.item(r['pos']-1)
                w.updateItem(it,r)
                if w.refId==s.eid:w.syncReference(r)
                w.stats()
        if ans['state']=='conflict':
            self.indicator('휴대폰 충돌')
            self.status.setText('양쪽 판본 보관 완료')
            self.guide.setText('휴대폰에서 두 원고를 비교하세요. PC의 이전 원고에서도 양쪽 판본을 확인할 수 있습니다.')
        elif p.get('op') in ('write','note','new'):
            self.indicator('휴대폰 연결됨')
            self.status.setText('휴대폰 연결됨   /   '+time.strftime('%H:%M:%S'))
            self.guide.setText('휴대폰에서 PC 저장 완료를 확인한 뒤 연결을 종료하세요.')
        return ans

def open_phone(w):
    if getattr(w,'phoneLink',None):return w.phoneLink.showLink()
    nets=networks()
    if not nets:return msg(w,'연결 가능한 개인 네트워크가 없습니다. PC와 휴대폰을 같은 Wi-Fi에 연결하세요.')
    if not w.flush():return
    w.phoneLink=PhoneLink(w,nets)
    w.phoneLink.showLink()

