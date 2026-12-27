"""Prepare a Windows x64 development runtime from pinned upstream archives."""
from pathlib import Path
from zipfile import ZipFile
from urllib.request import urlopen
from urllib.parse import urlparse
import hashlib, shutil, tarfile, json, re

cache=Path('cache')
cache.mkdir(exist_ok=True)
lock=json.loads(Path('distribution.json').read_text(encoding='utf-8'))
def acquire(name,digest):
    path=cache/name
    if not path.is_file():
        if name.endswith('.zip'):
            url=f'https://www.python.org/ftp/python/{name.split("-")[1]}/{name}'
        else:
            project,version=name.removesuffix('.tar.gz').split('-')[:2]
            with urlopen(f'https://pypi.org/pypi/{project}/{version}/json',timeout=40) as r:
                data=json.load(r)
            url=next(f['url'] for f in data['urls'] if f['filename']==name)
            if urlparse(url).scheme!='https' or urlparse(url).hostname!='files.pythonhosted.org':
                raise ValueError('Unknown file host')
        print('Downloading',name,flush=True)
        tmp=path.with_suffix(path.suffix+'.partial')
        with urlopen(url,timeout=120) as r,tmp.open('wb') as out:
            shutil.copyfileobj(r,out)
        if hashlib.sha256(tmp.read_bytes()).hexdigest()!=digest:
            raise ValueError('Invalid download: '+name)
        tmp.replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
        raise ValueError('Invalid archive: '+name)
    return path

archives=[acquire(n,digest) for n,digest in lock.items()]
files=[p for p in archives if p.suffix=='.whl']
model=next(p for p in archives if p.name.endswith('.tar.gz'))
with ZipFile(next(p for p in archives if p.suffix=='.zip')) as z:
    z.extractall('runtime')
Path('runtime/python312._pth').write_text('python312.zip\n.\npackages\n..\n',encoding='ascii')
dest=Path('runtime/packages')
dest.mkdir(exist_ok=True)
licenses=Path('licenses')
licenses.mkdir(exist_ok=True)
for f in files:
    with ZipFile(f) as z:
        for name in z.namelist():
            if name.endswith(('/','.pyc','.pth')):continue
            if name.startswith('PySide6/'):
                leaf=name[8:]
                if leaf.startswith('plugins/'):
                    if not leaf.startswith(('plugins/platforms/','plugins/styles/','plugins/iconengines/','plugins/imageformats/')) or 'pdf' in leaf:continue
                elif '/' in leaf:
                    if not leaf.startswith('support/'):continue
                elif not (re.fullmatch(r'Qt6?(Core|Gui|Widgets|Svg|Test|OpenGL|Network|PrintSupport)\.(dll|pyd)',leaf) or leaf.endswith('.py') or leaf.startswith(('concrt','msvcp','vcruntime','vcomp','pyside6.abi3.dll'))):continue
            z.extract(name,dest)
            if name.startswith('shiboken6/') and Path(name).name.startswith(('msvcp140','concrt140')):
                shutil.copy(dest/name,'runtime')
with tarfile.open(model) as tar:
    for member in tar:
        if not member.isfile():continue
        name=member.name.split('/',1)[1]
        if name.startswith('kiwipiepy_model/') and '..' not in name:
            to=dest/name
        elif name in ('LICENSE.txt','NOTICE'):to=licenses/('Kiwi-'+name)
        else:continue
        to.parent.mkdir(exist_ok=True)
        with to.open('wb') as out:shutil.copyfileobj(tar.extractfile(member),out)
print('Verified',len(archives),'archives and prepared runtime')
