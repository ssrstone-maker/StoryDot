"""Opt-in downloads through the local Ollama service. Never send library content."""
from ui import *
from threading import Event
import http.client,json,socket
import writer_ai as ai
import ctypes,shutil
from pathlib import Path

def diagnosis(model):
    ram=ctypes.c_ulonglong()
    try:
        if not ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(ram)):ram.value=0
    except (AttributeError,OSError):ram.value=0
    if not ram.value:
        try:
            class Memory(ctypes.Structure):
                _fields_=[('length',ctypes.c_uint32),('load',ctypes.c_uint32),('total',ctypes.c_uint64),('rest',ctypes.c_uint64*6)]
            stats=Memory();stats.length=ctypes.sizeof(stats)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stats)):ram.value=stats.total//1024
        except (AttributeError,OSError):pass
    gb=ram.value/1048576
    path=Path(os.environ.get('OLLAMA_MODELS') or Path.home()/'.ollama'/'models').expanduser()
    exe=shutil.which('ollama') or (Path(os.environ.get('LOCALAPPDATA',''))/'Programs/Ollama/ollama.exe').is_file()
    result=['Ollama 설치 경로 '+('확인' if exe else '미확인'),f'메모리 {gb:.1f} GB' if gb else '메모리 확인 필요']
    try:
        free=shutil.disk_usage(next(x for x in (path,*path.parents) if x.exists())).free/1073741824
        result.append(f'저장 여유 {free:.1f} GB')
        if free<{'qwen3:1.7b':2,'qwen3:4b':4,'qwen3:8b':7}[model]:result.append('받기 전 추가 공간 확보 권장')
    except (StopIteration,OSError):result.append('저장 공간 확인 필요')
    if gb and gb<({'qwen3:1.7b':6,'qwen3:4b':8,'qwen3:8b':16}[model]-.2):result.append('여유 메모리 확인 후 가벼운 모델 권장')
    return ' / '.join(result)

MODELS={'qwen3:4b':'기본형   /   4B   /   약 2.5 GB',
        'qwen3:1.7b':'가벼운 모델   /   1.7B   /   약 1.4 GB',
        'qwen3:8b':'큰 모델   /   8B   /   약 5.2 GB'}
SAMPLE='새벽이 밝아 오자 작은 새가 창가에 내려앉았다.'
INSTALL='https://ollama.com/download/windows'

class LocalRequest:
    def __init__(self):
        self.stopped=Event()
        self.progress=(0,0,'Ollama를 찾고 있습니다.')
        self.connection=None

    def cancel(self):
        self.stopped.set()
        sock=getattr(self.connection,'sock',None)
        if sock:
            try:sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass

    def connect(self,timeout):
        self.connection=http.client.HTTPConnection('127.0.0.1',11434,timeout=timeout)
        if self.stopped.is_set():raise InterruptedError()
        return self.connection

    def installed(self,name):
        try:return ai.installed_ollama(name,self.connect(5))
        except (OSError,http.client.HTTPException,ValueError,KeyError,TypeError):
            raise ValueError('Ollama에 연결되지 않습니다. 설치를 마친 뒤 Windows 시작 메뉴에서 Ollama를 실행하고 다시 확인하세요.')

    def download(self,name):
        conn=self.connect(90)
        try:
            self.progress=(0,0,'모델 정보를 받고 있습니다.')
            conn.request('POST','/api/pull',json.dumps(dict(model=name,stream=True)),{'Content-Type':'application/json'})
            reply=conn.getresponse()
            if reply.status!=200:raise ValueError('다운로드 요청을 받지 못했습니다. Ollama 버전과 인터넷 연결을 확인하세요.')
            while not self.stopped.is_set():
                line=reply.readline(65536)
                if not line:break
                item=json.loads(line)
                if item.get('error'):break
                if item.get('status')=='success':return
                total=int(item.get('total',0));done=int(item.get('completed',0))
                self.progress=(done,total,'파일 받는 중' if total else '모델 파일을 준비하고 확인하는 중입니다.')
            raise ValueError('받기가 중단됐습니다. 인터넷 연결과 디스크 여유 공간을 확인하고 다시 시도하세요.')
        except (OSError,http.client.HTTPException,json.JSONDecodeError):
            raise ValueError('모델을 받는 도중 연결이 끊겼습니다. 인터넷과 디스크 공간을 확인하세요.')
        finally:conn.close()

    def run(self,name,action):
        if action=='list':
            try:return ai.ollama_models(self.connect(5))
            except (OSError,http.client.HTTPException,ValueError,KeyError,TypeError):
                raise ValueError('Ollama에 연결할 수 없습니다. 설치한 경우 시작 메뉴에서 Ollama를 실행한 뒤 다시 확인하세요.')
        if name not in MODELS:raise ValueError('목록에서 모델을 선택하세요.')
        if not self.installed(name):
            if action!='pull':return None
            self.download(name)
            if not self.installed(name):raise ValueError('내 PC에서 모델을 확인하지 못했습니다. Ollama를 다시 실행해 보세요.')
        if action!='test':return ''
        self.progress=(0,0,'예문을 읽고 있습니다. 첫 실행은 몇 분이 걸릴 수 있습니다.')
        prompt=ai.context(dict(pos=1,title='연결 확인',body=SAMPLE),'',[],'','한 문장으로 답해 주세요.','문장 교정')
        try:
            return ai.local(prompt,dict(engine=ai.OLLAMA,ollama=name),connection=self.connect)['text']
        except (OSError,http.client.HTTPException,ValueError,KeyError,TypeError):
            raise ValueError('예문 답변을 확인하지 못했습니다. 다른 앱을 닫거나 가벼운 모델을 선택해 다시 시도하세요. 기존 AI 설정은 유지됩니다.')

def setup(w):
    if w.running or w.ideaBusy:return w.note('AI 작업을 마친 뒤 설치를 열어 주세요.')
    d,l=dialog(w,'PC AI 간편 설치',536)
    l.addWidget(label('선택 기능입니다. 기본 집필과 교정은 설치 없이 가능합니다.','muted',True))
    def website():
        if not QDesktopServices.openUrl(QUrl(INSTALL)):msg(d,'브라우저에서 '+INSTALL+' 을 여세요.')
    installer=panel(col(box(label('Ollama 설치','accent'),1,btn('공식 다운로드 열기',website,role='outline')),
        label('처음 설치한다면 Windows용 OllamaSetup.exe를 기본 위치에 설치하세요.','',True)))
    l.addWidget(installer);installer.hide()
    l.addWidget(sep())
    l.addWidget(label('내 PC 모델','accent'))
    names=list(MODELS);pick=combo(list(MODELS.values()))
    saved=w.settings['ollama']
    preferred=w.settings.get('pcEngine')==ai.OLLAMA or w.mode.currentText()==ai.OLLAMA
    if preferred and saved in names:pick.setCurrentIndex(names.index(saved))
    l.addWidget(pick)
    info=label(diagnosis(names[pick.currentIndex()]),'muted',True)
    pick.currentIndexChanged.connect(lambda i:info.setText(diagnosis(names[i])))
    l.addWidget(info)
    state=label('설치된 모델을 확인하고 있습니다.','bold',True)
    bar=QProgressBar();bar.setFixedHeight(6);bar.setTextVisible(False);bar.hide()
    l.addWidget(state);l.addWidget(bar)
    check=btn('설치 확인',lambda:start('list'),role='outline')
    pull=btn('모델 받기',lambda:start('pull'),role='outline')
    cancel=btn('작업 중지',lambda:cancelJob(),role='outline');cancel.hide()
    l.addLayout(box(check,pull,1,cancel))
    l.addWidget(sep())
    explanation=label('“'+SAMPLE+'”\n이 예문만 PC에서 처리합니다. 성공하면 AI 보조와 문장 추천에서 이 모델을 사용합니다. 원고와 유료 키는 사용하지 않습니다.','',True)
    l.addWidget(explanation)
    test=btn('예문 확인 후 사용',lambda:start('test'),role='primary')
    close=btn('닫기',d.reject,role='outline')
    actions=box(close,1,test)
    l.addLayout(actions)
    current=None
    installed=None
    initial=True
    def display(*_):
        name=names[pick.currentIndex()]
        present=installed is not None and name in installed
        applied=present and w.settings.get('pcEngine')==ai.OLLAMA and name==w.settings['ollama']
        pull.setVisible(installed is not None and not present)
        pull.setEnabled(installed is not None and not present)
        test.setVisible(present and not applied)
        explanation.setVisible(present and not applied)
        reuse.setVisible(applied and w.mode.currentText()!=ai.OLLAMA)
        close.setText('완료' if applied else '닫기')
        if applied:
            where='AI 보조와 문장 추천' if w.mode.currentText()==ai.OLLAMA else '문장 추천'
            state.setText(name+' 설치 완료  /  '+where+'에 적용 중입니다.')
        elif present:state.setText(name+' 설치 완료  /  예문 확인 후 사용할 수 있습니다.')
        elif installed is not None:state.setText('이 모델은 설치되어 있지 않습니다. 필요한 경우에만 모델 받기를 누르세요.')
    def useSaved():
        w.rememberPC(ai.OLLAMA)
        if w.settings['engine']==ai.OLLAMA:w.mode.setCurrentText(ai.OLLAMA)
        display()
    reuse=btn('AI 보조에서도 사용',useSaved,role='primary')
    actions.addWidget(reuse)
    timer=QTimer(d);timer.setInterval(200)
    def stop(*_):
        nonlocal current
        if current:current.cancel()
        current=None
        timer.stop()
    def tick():
        if not current:return
        done,total,caption=current.progress
        bar.setRange(0,100 if total else 0)
        if total:
            bar.setValue(min(100,int(100*done/total)))
            caption+=f'   {done/1e6:.1f} / {total/1e6:.1f} MB'
        state.setText(caption)
    def busy(on):
        for item in (pick,check,pull,test,reuse):item.setEnabled(not on)
        bar.setVisible(on);cancel.setVisible(on)
    def cancelJob():
        stop();busy(False);display();state.setText('요청을 중지했습니다. 설치 확인을 누르면 최신 목록을 불러옵니다.')
    def start(action):
        nonlocal current
        if current:return
        name=names[pick.currentIndex()]
        if action=='pull' and (installed is None or name in installed):return
        req=current=LocalRequest()
        def finish(result,error):
            nonlocal current,installed,initial
            if current is not req:return
            current=None;timer.stop();busy(False)
            if error:
                if action=='list':installed=None;installer.show()
                display();state.setText(error);return
            if action=='list':
                installed=result
                installer.hide()
                if initial and not preferred:
                    found=[n for n in names if n in installed]
                    if found:pick.setCurrentIndex(names.index(saved if saved in found else found[0]))
                initial=False
                display()
            elif result is None:
                installed.discard(name);display()
            elif action=='pull':
                installed.add(name);display()
            else:
                settings=dict(w.settings,engine=ai.OLLAMA,pcEngine=ai.OLLAMA,ollama=name)
                try:w.store.put('ai',settings)
                except Exception:
                    state.setText('예문은 확인했지만 설정을 저장하지 못했습니다. 서재의 쓰기 권한을 확인하세요.');return
                w.settings=settings
                w.mode.setCurrentText(ai.OLLAMA)
                w.modelChanged();display()
                state.setText('사용 준비 완료   /   '+name+'\n응답   '+result.strip()[:90])
                close.setText('완료')
        busy(True);tick();timer.start()
        try:w.worker(lambda:req.run(name,action),finish)
        except RuntimeError:finish(None,'실행하지 못했습니다. 잠시 후 다시 시도하세요.')
    pick.currentIndexChanged.connect(display)
    d.finished.connect(stop)
    display();start('list')
    d.exec()
