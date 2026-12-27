import hashlib,subprocess,tempfile,os
from pathlib import Path
from forest import VERSION
archive=Path('dist')/f'StoryDot-{VERSION}-Windows-x64.zip'
out=archive.with_name(f'StoryDot-{VERSION}-Setup-x64.exe')
csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
with tempfile.TemporaryDirectory(dir='cache') as temp:
    src=Path(temp)/'Setup.cs'
    src.write_text(Path('installer/Setup.cs').read_text('utf8').replace('@VERSION@',VERSION).replace('@SHA256@',hashlib.sha256(archive.read_bytes()).hexdigest()),'utf-8-sig')
    subprocess.run([str(csc),'/nologo','/target:winexe','/platform:x64','/optimize+','/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/r:Microsoft.CSharp.dll',f'/resource:{archive},Payload',f'/out:{out}',str(src)],check=True)
    print(out,hashlib.sha256(out.read_bytes()).hexdigest())
    print('verification',subprocess.run([str(out.resolve()),'--verify'],check=True,timeout=190).returncode)
