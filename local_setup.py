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
    l.addLayout(box(label('1    Ollama 설치','accent'),1,btn('공식 다운로드 열기',website,role='outline')))
    l.addWidget(label('Windows용 OllamaSetup.exe를 받아 기본 위치에 설치하세요. 설치한 분은 시작 메뉴에서 Ollama를 실행한 뒤 이 창으로 돌아오세요.','',True))
    l.addWidget(sep())
    l.addWidget(label('2    내 PC에 둘 모델 한 개 선택','accent'))
    names=list(MODELS);pick=combo(list(MODELS.values()))
    if w.mode.currentText()==ai.OLLAMA and w.settings['ollama'] in names:pick.setCurrentIndex(names.index(w.settings['ollama']))
    l.addWidget(pick)
    info=label(diagnosis(names[pick.currentIndex()]),'muted',True)
    pick.currentIndexChanged.connect(lambda i:info.setText(diagnosis(names[i])))
    l.addWidget(info)
    state=label('먼저 설치 확인을 누르세요.','bold',True)
    bar=QProgressBar();bar.setFixedHeight(6);bar.setTextVisible(False);bar.hide()
    l.addWidget(state);l.addWidget(bar)
    check=btn('설치 확인',lambda:start('check'),role='outline')
    pull=btn('모델 받기',lambda:start('pull'),role='outline')
    cancel=btn('작업 중지',lambda:cancelJob(),role='outline');cancel.hide()
    l.addLayout(box(check,pull,1,cancel))
    l.addWidget(sep());l.addWidget(label('3    예문으로 확인한 뒤 사용','accent'))
    l.addWidget(label('“'+SAMPLE+'”\n위 예문만 내 PC에서 처리합니다. 성공하면 AI 보조와 문장 추천에서 이 모델을 사용합니다. 원고와 유료 키는 사용하지 않습니다.','',True))
    test=btn('예문 확인 후 사용',lambda:start('test'),role='primary')
    close=btn('닫기',d.reject,role='outline')
    l.addLayout(box(close,1,test))
    current=None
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
        for item in (pick,check,pull,test):item.setEnabled(not on)
        bar.setVisible(on);cancel.setVisible(on)
    def cancelJob():
        stop();busy(False);state.setText('요청을 중지했습니다. 이미 받은 파일은 Ollama에 남을 수 있습니다.')
    def start(action):
        nonlocal current
        if current:return
        name=names[pick.currentIndex()]
        req=current=LocalRequest()
        def finish(result,error):
            nonlocal current
            if current is not req:return
            current=None;timer.stop();busy(False)
            if error:state.setText(error)
            elif result is None:state.setText('Ollama 실행 중 / 이 모델은 아직 없습니다. 모델 받기를 누르세요.')
            elif action!='test':state.setText('설치 확인 완료 / 예문 확인 후 사용을 누르세요.')
            else:
                settings=dict(w.settings,engine=ai.OLLAMA,ollama=name)
                try:w.store.put('ai',settings)
                except Exception:
                    state.setText('예문은 확인했지만 설정을 저장하지 못했습니다. 서재의 쓰기 권한을 확인하세요.');return
                w.settings=settings
                w.mode.setCurrentText(ai.OLLAMA)
                state.setText('사용 준비 완료   /   '+name+'\n응답   '+result.strip()[:90])
                close.setText('완료')
        busy(True);tick();timer.start()
        try:w.worker(lambda:req.run(name,action),finish)
        except RuntimeError:finish(None,'실행하지 못했습니다. 잠시 후 다시 시도하세요.')
    pick.currentIndexChanged.connect(lambda *_:state.setText('선택한 모델의 설치 여부를 확인하세요.'))
    d.finished.connect(stop)
    d.exec()
