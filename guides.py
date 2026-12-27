"""First-use help is stored per library. It never runs from automatic save or sync."""
from ui import *
from forest import STUDIO
from sqlite3 import Error as DatabaseError

PAGES={
 'proofOptions':('교정 설정','오타와 띄어쓰기 검사, 대화문 제외, 반복 어미 표시를 선택하세요. 작가가 사전에 직접 등록한 자동 교체는 별도로 동작합니다.',
                 '교정 목록에서 ‘교정 사전에 저장’을 누르면 이 작품 전체에서 해당 수정안을 제외합니다. 되돌리려면 ‘교정 사전’에서 해당 항목을 선택하고 ‘다시 제안’을 누르세요.'),
 'compareAI':('AI 수정안 비교','왼쪽 원문과 오른쪽 제안을 대조하고 오른쪽에서 문장을 더 고칠 수 있습니다. 교체할 범위를 확인한 뒤 적용하세요.'),
 'logAI':('API 사용 기록','이 서재에서 보낸 유료 요청을 날짜별로 확인하세요. 사용량을 받지 못한 요청은 당일 예산에서 따로 확보합니다. 실제 결제 금액은 서비스에서 확인하세요.'),
 'theme':('화면 밝기','달 또는 해 모양을 누르면 다크 모드와 라이트 모드가 전환됩니다. Ctrl+Shift+D로도 바꿀 수 있습니다.'),
 'moveEp':('회차 순서 변경','선택한 회차를 옆 회차와 맞바꿉니다. 회차 번호가 달라지므로 제목에 직접 적은 숫자도 확인하세요.'),
 'welcome':('작가를 위한 웹소설 집필실, 스토리닷','왼쪽에서 ‘새 소설 쓰기’를 누르고 제목을 입력하면 빈 1화가 열립니다.',
            '먼저 둘러보고 싶다면 왼쪽 위 ‘내 서재’에서 예시 소설을 열어 보세요.'),
 'booksMenu':('작품 목록','열고 싶은 작품을 누르거나 새 작품을 시작하세요. 작품마다 회차, 인물, 목표를 따로 관리합니다.'),
 'newBook':('새 작품','제목을 정하면 첫 회차가 열립니다. 왼쪽 표지를 눌러 작품 정보를 입력하세요. Ctrl+G에서 목표 분량과 연재 요일을 정할 수 있습니다.'),
 'bookProfile':('작품 정보','표지와 작가명, 장르, 연재처, 작품 소개와 메모를 작품마다 따로 관리합니다. 저장하면 표지 사본을 PC 서재에 보관합니다.',
                '연결한 작품의 제목은 Drive와 동기화됩니다. 나머지 정보는 PC 백업으로 옮기세요.'),
 'addEp':('새 회차','Ctrl+N으로 회차를 추가합니다. 제목을 바꾸고 왼쪽 회차 목록에서 우클릭하면 순서를 조정할 수 있습니다.'),
 'bookSettings':('집필 목표와 연재 설정','회차당 글자 수와 오늘 쓸 분량을 따로 정하세요. 공백과 줄바꿈 포함 여부를 바꾸면 표시 분량도 달라집니다.'),
 'focusMode':('집중 모드','양쪽 패널을 접고 원고에 집중합니다. F11을 다시 누르면 기존 배치로 돌아옵니다.'),
 'memoDialog':('이번 화 메모','다음 장면이나 고칠 점을 남기세요. 작품 설정 탭에서 다시 확인할 수 있습니다.'),
 'manual':('판본 저장','입력한 내용은 자동으로 저장됩니다. 중요한 수정 전에는 Ctrl+S를 누르고 왼쪽 원고 기록에서 이전 원고를 확인하세요.'),
 'lock':('회차 잠금','발행한 원고를 실수로 바꾸지 않도록 잠급니다. 다시 수정하려면 잠금을 해제하세요.'),
 'history':('이전 원고와 복원','보관된 판본을 골라 현재 원고와 비교하세요. 전체 복원 전에는 현재 원고도 별도 판본으로 남습니다.'),
 'searchWork':('작품 전체 찾기','인물 이름이나 구절을 입력하고 결과에서 회차와 앞뒤 문장을 확인하세요. Ctrl+F로 다시 엽니다.'),
 'library':('설정과 사전','인물, 장소, 복선과 표기를 등록하세요. 원고 속 단어를 선택한 뒤 오른쪽 클릭으로도 등록할 수 있습니다.'),
 'cardEdit':('설정 카드','이름과 설명을 적으세요. 별칭이 있다면 함께 등록해야 다른 호칭으로 부를 때도 찾기 쉽습니다.'),
 'memory':('작품 설정','메모 추가로 직접 기록하거나 메모 자동 정리로 이번 화 원고와 메모에서 필요한 내용을 골라 저장하세요. 원고의 일부만 정리하려면 먼저 구절을 선택하세요. 이름이 언급된 것만으로 실제 등장 여부가 확정되지는 않습니다.'),
 'proof':('교정','F7로 목록을 엽니다. 표현이나 위치 아이콘을 누르면 원고에서 해당 부분을 선택합니다.',
          '화살표 오른쪽이 수정안입니다. 문맥에 맞을 때만 적용하세요. 직접 확인 항목은 원고에서 직접 고칠 수 있습니다.',
          '이번 화에서만 무시하거나 교정 사전에 저장해 작품 전체에서 해당 제안을 숨길 수 있습니다.'),
 'allHints':('일괄 검토','수정 후보와 원문을 먼저 비교하세요. 남길 표현은 선택에서 빼고 반영하세요.'),
 'ideas':('문장 추천','커서를 놓은 문장의 제안을 읽고 다른 표현을 눌러 비교하세요. 적용 후에는 Ctrl+Z로 되돌릴 수 있습니다.',
          '기본 추천, 내 PC AI, 유료 API 중 선택하세요. 유료 자동 추천은 승인 후 입력한 문장과 주변 문맥을 OpenAI로 보냅니다. 톱니바퀴에서 요청 간격과 비용 한도를 설정하세요.'),
 'assist':('AI 보조','원고에서 다듬을 부분을 선택하고 할 일을 고르세요. 선택하지 않으면 현재 회차가 대상입니다.',
           '처음에는 PC AI 간편 설치로 예문을 시험하세요. OpenAI는 유료이며 전송 전에 원고 범위와 비용을 확인할 수 있습니다.'),
 'settingsAI':('AI 설정','내 PC에서는 Ollama 또는 직접 준비한 GGUF 파일을 사용합니다. 유료 기능만 OpenAI 키가 필요합니다.',
               '기본 서재와 연습 서재에서 저장한 키를 공유할 수 있습니다. 하루 상한과 사용 기록은 서재마다 따로 계산합니다.'),
 'paid':('유료 요청 전 확인','선택한 원고와 참조 설정, 체크한 직전 화 내용 등이 OpenAI로 전송될 수 있습니다. 전송 화면에서 실제 내용을 확인하세요.',
         '표시 금액은 추정치이며 이 서재에서만 한도를 계산합니다. 승인하지 않으면 보내지 않습니다.'),
 'backup':('모든 작품 백업','다른 드라이브에서 본인만 열 수 있는 위치를 고르세요. 원고와 설정이 든 백업은 암호화되지 않습니다.'),
 'restoreCopy':('백업에서 사본 복원','날짜별 ZIP이나 기존 sqlite3 백업을 선택하세요. 압축을 미리 풀 필요가 없습니다. 기존 작품은 그대로 두고 사본으로 복원합니다.'),
 'importText':('원고 가져오기','TXT, DOCX, HWPX, MD 파일에서 본문을 가져옵니다. 서식이나 이미지가 중요한 경우 원본 파일을 따로 보관하세요.'),
 'export':('내보내기','원고를 전달할 파일 형식을 고르고 미리 확인하세요. 설정과 기록까지 보존하려면 모든 작품 백업을 이용하세요.'),
 'toolbox':('작가 도구','왼쪽에서 분류를 고르거나 검색창에 기능 이름을 적으세요. Ctrl+J로 언제든 다시 엽니다.'),
 'drive':('외부 집필','PC에서 Google로 로그인한 뒤 연결할 작품을 고르세요. 휴대폰으로 이 서재의 QR을 찍고 같은 계정으로 로그인하세요.',
          '계정 권한이 만료되면 다시 로그인하고 전송 완료를 확인하세요. 로그인 없이 같은 Wi-Fi로도 연결할 수 있습니다.',
          '로그아웃 후에도 기기 사본은 남습니다. 개인 기기에서만 사용하세요. 기존 테스트 서재는 이전 주소를 계속 사용합니다.'),
 'phoneConnect':('같은 Wi-Fi로 휴대폰 연결','같은 신뢰할 수 있는 네트워크에서 QR을 스캔하고 PC에서 기기를 확인하세요. Google 로그인은 필요 없습니다.',
                 'PC와 연결창을 열어 두세요. 휴대폰에 PC 저장 완료가 표시된 뒤 종료하세요. 외부 네트워크에서는 연결되지 않습니다.'),
}
RECORDS={'메모':'구절 메모','수첩':'아이디어 수첩','단축어':'단축어','복선 단서':'복선 단서','사실':'인물과 독자의 정보',
         '사건':'사건표','호칭':'호칭과 말투','상태':'소지품과 능력','장면':'장면 기획','장면 서랍':'장면 서랍','관계':'인물 관계와 자료',
         '제보':'제보와 편집 의견','AI 기록':'이전 의견'}

TOOL_TIPS={
 'resumePage':'시작할 때 지난 메모를 읽고 작업을 마칠 때 다음 장면의 첫 행동을 한 줄 남겨 보세요.',
 'lookup':'번호나 제목으로 검색하세요. 비교할 회차를 고정하면 다른 화로 이동해도 참조 원고가 유지됩니다.',
 'session':'집중할 시간을 정한 뒤 시작하고, 끝나면 이번에 쓴 분량을 확인하세요.',
 'appearances':'인물을 골라 회차별 원문을 읽으세요. 실제 등장과 대화 속 언급은 문맥으로 구별하세요.',
 'clues':'복선 카드에 회수 예정 화를 정한 뒤 단서를 연결하세요. 실제로 회수한 시점에 카드 상태를 바꾸세요.',
 'compareFile':'편집자의 파일을 고른 뒤 바뀐 문단을 대조하고 원하는 부분만 원고에 가져오세요.',
 'changeNames':'이전 이름과 새 이름을 지정하고, 다른 인물이나 지명까지 바뀌지 않는지 결과를 먼저 확인하세요.',
 'repeatMap':'반복된 표현을 골라 원문을 읽고 의도한 반복과 고쳐 쓸 부분을 구분하세요.',
 'listen':'Windows에 한국어 음성이 준비돼 있어야 합니다. 어색하게 들리는 문장은 구절 메모로 남기세요.',
 'lexicon':'검색할 표현을 선택하고 작품 안의 쓰임을 먼저 보세요. 온라인 사전으로 찾을 때는 검색어가 외부로 전달됩니다.',
 'publication':'연재처에 맞는 설정을 고르고 줄바꿈을 확인한 뒤 복사합니다. 연재 사이트에 글을 올리는 단계는 직접 진행하세요.',
 'deliveries':'전달했던 판본과 지금 원고의 차이를 확인한 뒤 다음 수정본을 준비하세요.',
 'rangeExport':'시작 화와 마지막 화를 고르고 한 파일로 묶을지 나눌지 정하세요. 저장한 파일에서 첫 화와 마지막 화를 확인하세요.',
 'calendarView':'목표 설정에서 연재 요일을 먼저 정하고 예외 날짜에 휴재나 추가 연재를 표시하세요.',
 'evidence':'이름이나 별칭을 찾고 작가, 독자 또는 인물의 관점을 고르세요. 질문에 필요한 구절만 선택하세요.',
 'transition':'이전 회차가 있는 화에서 여세요. 마지막 장면과 지금 화의 첫 장면을 살펴본 뒤 도움을 요청하세요.',
 'privacy':'공개 전 작품은 전송 차단을 켜 두세요. 의견을 보관하면 요청 당시 원고도 이 PC와 백업에 남습니다.',
 'archives':'다른 드라이브에 본인만 쓰는 폴더를 선택하세요. 저장 후 백업을 눌러 검증 결과를 확인하세요.',
 'mobile':'저장한 HTML에는 원고가 들어 있습니다. 휴대폰에서 검토한 뒤 메모 파일을 받아 PC로 옮기세요.',
 'readMobile':'검토했던 회차를 연 상태에서 휴대폰에서 저장한 메모 파일을 고르세요. 원고 본문과 메모는 따로 보관됩니다.',
 'transfer':'먼저 한 PC에서 교환 파일을 내보내세요. 다른 PC에서는 빈 회차에서 처음 연결하고, 충돌이 나면 두 원고를 비교하세요.'
}

class Guides:
    guidesActive=False
    recordGuides=RECORDS
    def startGuides(self):
        from studio_records import INFO
        tips={**TOOL_TIPS,**{key:INFO[kind] for kind,key in RECORDS.items() if kind in INFO}}
        self.guidePages={'welcome':PAGES['welcome'],**PAGES}
        for group,tools in self.toolboxGroups:
            for name,hint,fn in tools:
                key=fn.__name__ if fn.__name__!='<lambda>' else name
                self.guidePages.setdefault(key,(name,tips.get(key,hint),'다시 열려면 Ctrl+J에서 ‘'+group+'’을 선택하거나 ‘'+name+'’을 검색하세요.'))
        self.guidesActive=True
        self.guide('welcome')

    def guidePrefs(self):
        return self.store.option('firstUse',dict(enabled=True,seen=[]))

    def writeGuidePrefs(self,prefs):
        try:self.store.put('firstUse',prefs)
        except (OSError,DatabaseError):
            self.note('튜토리얼 설정을 저장하지 못했습니다.')

    def guide(self,key):
        if not self.guidesActive or key not in self.guidePages:return
        prefs=self.guidePrefs()
        if not prefs['enabled'] or key in prefs['seen']:return
        if key=='welcome':
            if self.startNovel(True):prefs['enabled']=False
            prefs['seen'].append(key)
            self.writeGuidePrefs(prefs)
            return
        title,*steps=self.guidePages[key]
        d,l=dialog(QApplication.activeModalWidget() or self,title,464)
        d.setObjectName('firstUse')
        l.addWidget(label('처음 사용 안내','accent'))
        for n,line in enumerate(steps,1):
            paragraph=label(line,'',True)
            paragraph.ensurePolished()
            paragraph.setMinimumHeight(paragraph.heightForWidth(380))
            l.addLayout(box(label('%02d'%n,'accent'),(paragraph,1),gap=12))
        l.addWidget(sep())
        tip=label('오른쪽 위 더보기 → 튜토리얼 설정에서 다시 볼 수 있습니다.','muted',True)
        tip.ensurePolished();tip.setMinimumHeight(tip.heightForWidth(415));l.addWidget(tip)
        ok=btn('확인',d.accept,role='primary');ok.setDefault(True)
        l.addLayout(box(btn('모든 안내 끄기',lambda:d.done(2),role='outline'),1,ok))
        result=d.exec()
        prefs['seen'].append(key)
        if result==2:prefs['enabled']=False
        self.writeGuidePrefs(prefs)

    def tutorialSettings(self):
        prefs=self.guidePrefs()
        d,l=dialog(self,'튜토리얼 설정',490)
        enabled=QCheckBox('기능을 처음 사용할 때 팝업으로 안내');enabled.setChecked(prefs['enabled'])
        l.addWidget(enabled)
        l.addWidget(label('다시 켜면 아직 보지 않은 기능부터 안내합니다. 아래 목록에서는 언제든 내용을 읽을 수 있습니다.','muted',True))
        pages=getattr(self,'guidePages',PAGES)
        select=combo([v[0] for v in pages.values()])
        text=area();text.setReadOnly(True);text.setFixedHeight(154)
        def read(i):text.setPlainText('\n\n'.join(list(pages.values())[i][1:]))
        select.currentIndexChanged.connect(read);read(0)
        l.addWidget(select);l.addWidget(text)
        l.addLayout(box(btn('처음부터 다시 보기',lambda:d.done(2),role='outline'),1,btn('취소',d.reject),btn('저장',d.accept,role='primary')))
        result=d.exec()
        if result==2:
            self.writeGuidePrefs(dict(enabled=True,seen=[]));self.startGuides()
        elif result:self.writeGuidePrefs(dict(enabled=enabled.isChecked(),seen=prefs['seen']))
