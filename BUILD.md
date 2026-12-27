# 소스에서 실행하기

집필만 하려면 [공개 베타 배포 페이지](https://github.com/ssrstone-maker/StoryDot/releases/tag/v0.7.0)의 설치판 또는 Windows ZIP을 사용하세요.

## Windows PC

Windows x64, Python 3.12와 PowerShell이 필요합니다. 새 작업 폴더에서 실행하세요.

```powershell
py -3.12 -B -X utf8 prepare.py
.\runtime\python.exe -B -X utf8 app.py
```

첫 명령은 [Python 공식 배포 서버](https://www.python.org/downloads/release/python-31210/)와 [PyPI](https://pypi.org/)에서 필요한 파일을 받아 [distribution.json](distribution.json)의 SHA-256과 대조합니다. 이미 받은 원본 파일을 `cache`에 넣어 두면 먼저 사용합니다. 준비한 파일은 `runtime`에 설치됩니다.

기본 실행 시 설치판과 같은 서재를 사용합니다. 시험할 때는 앱을 열기 **전에** 아래와 같이 별도 서재를 지정하세요.

```powershell
$env:MOONFOREST_HOME = (New-Item -ItemType Directory -Force .\cache\demo).FullName
.\runtime\python.exe -B -X utf8 -m unittest test_forest test_studio.StudioTests test_phone test_drive
```

## 배포 파일 만들기

Windows의 .NET Framework 64비트 C# 컴파일러가 필요합니다. 변경된 파일이나 개인 자료가 없는 새 작업 폴더에서 위 준비 단계를 마친 후 실행하세요.

```powershell
.\runtime\python.exe -B -X utf8 package.py
.\runtime\python.exe -B -X utf8 installer\build.py
Get-FileHash .\dist\StoryDot-* -Algorithm SHA256
```

ZIP과 설치판이 `dist`에 생깁니다. 빌드 시간 등으로 인해 직접 만든 파일의 해시는 공식 배포본과 다를 수 있습니다.

## 웹 집필실

Node.js에서 `node firebase-hosting/build.mjs`를 실행하면 `storydot-mobile/dist`의 편집기와 개인정보 안내를 합쳐 `firebase-hosting/public`에 정적 파일을 만듭니다. 이 명령은 서버에 게시하지 않습니다. 별도 사이트에서 Google 로그인을 사용하려면 본인 프로젝트의 OAuth 클라이언트와 허용 주소를 설정해야 합니다. 사용자 토큰이나 비밀 키를 공개 파일에 넣지 마세요.
