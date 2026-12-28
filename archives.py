"""One complete database per ZIP. Never modify an archive to create the next one."""
import datetime,hashlib,json,os,shutil,sqlite3,tempfile,uuid,zipfile,zlib
from contextlib import contextmanager,closing
from pathlib import Path

ENTRY='library.sqlite3'
BLOCK=1024*1024

def validate(db):
    db.execute('pragma trusted_schema=off')
    if db.execute('pragma integrity_check').fetchall()!=[('ok',)]:
        raise ValueError('백업 데이터 검증에 실패했습니다.')
    return tuple(db.execute('select count(*) from '+t).fetchone()[0] for t in ('books','episodes','cards','history'))

def verify(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        return validate(db)

def digest(file):
    h=hashlib.sha256()
    for block in iter(lambda:file.read(BLOCK),b''):h.update(block)
    return h.digest()

@contextmanager
def database(path):
    path=Path(path)
    if path.suffix.lower()!='.zip':
        yield path
        return
    with tempfile.TemporaryDirectory(prefix='StoryDot-check-') as temp:
        copy=Path(temp)/ENTRY
        try:
            with zipfile.ZipFile(path) as archive:
                items=archive.infolist()
                if len(items)!=1 or items[0].filename!=ENTRY or items[0].flag_bits & 1:
                    raise ValueError('스토리닷 전체 백업 ZIP을 선택하세요.')
                if items[0].file_size+32*BLOCK>shutil.disk_usage(temp).free:
                    raise OSError('복원에 필요한 임시 공간이 부족합니다.')
                with archive.open(items[0]) as src,copy.open('xb') as dst:
                    shutil.copyfileobj(src,dst,BLOCK)
                if copy.stat().st_size!=items[0].file_size:raise ValueError('불완전한 백업입니다.')
        except (zipfile.BadZipFile,EOFError,zlib.error,RuntimeError) as e:
            raise ValueError('백업 압축 파일이 손상됐습니다. 다른 날짜의 백업을 확인하세요.') from e
        verify(copy)
        yield copy

def pack(store,target):
    target=Path(target)
    if target.suffix.lower()!='.zip':raise ValueError('ZIP 백업 파일명을 확인하세요.')
    target.parent.mkdir(parents=True,exist_ok=True)
    # Keep the raw working copy off the destination (possibly a shared folder).
    with tempfile.TemporaryDirectory(prefix='StoryDot-copy-') as folder:
        snapshot=Path(folder)/ENTRY
        if isinstance(store,sqlite3.Connection):
            # A read-only pre-upgrade connection includes committed WAL pages.
            with closing(sqlite3.connect(snapshot)) as dest:
                store.backup(dest)
                dest.execute('pragma journal_mode=DELETE')
                validate(dest)
        else:store.backup(snapshot)
        with snapshot.open('rb') as f:expected=digest(f)
        with tempfile.NamedTemporaryFile(dir=target.parent,suffix='.part',delete=False) as f:
            tmp=Path(f.name)
        try:
            with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=4) as archive:
                archive.write(snapshot,ENTRY)
            with tmp.open('rb+') as f:os.fsync(f.fileno())
            try:
                with zipfile.ZipFile(tmp) as archive, archive.open(ENTRY) as src:
                    if digest(src)!=expected:raise ValueError('압축 후 원본과 일치하지 않습니다.')
            except (zipfile.BadZipFile,zlib.error,EOFError) as exc:
                raise ValueError('압축한 백업을 검증하지 못했습니다.') from exc
            # On Windows rename fails if a file appeared while we were copying.
            if target.exists():raise FileExistsError('기존 백업은 그대로 보관합니다. 다른 이름을 선택하세요.')
            tmp.rename(target)
        finally:
            tmp.unlink(missing_ok=True)
    return target

def before_update(home,version):
    """Called under library.lock, before any schema writes or example creation."""
    home=Path(home)
    path=home/ENTRY
    backups=home/'backups'
    if not path.exists():
        if (any((home/(ENTRY+ext)).exists() for ext in ('-wal','-shm','-journal')) or
                (home/'drive.dpapi').exists() or (home/'key.dpapi').exists() or (home/'drive-folders').exists() or
                any(backups.glob('*.zip')) or any(backups.glob('*.sqlite3'))):
            raise ValueError('이전 서재의 흔적이 있지만 library.sqlite3 파일이 없습니다. 빈 서재를 만들지 않았습니다. 기존 서재 폴더와 백업을 확인하세요.')
        return
    if not path.is_file() or not path.stat().st_size:
        raise ValueError('서재 파일이 비어 있거나 열 수 없습니다. 원본을 보관하고 백업을 확인하세요.')
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=4)) as db:
        db.execute('pragma trusted_schema=off')
        if not db.execute('select 1 from books limit 1').fetchone() or not db.execute('select 1 from episodes limit 1').fetchone():
            raise ValueError('기존 서재에서 작품 또는 회차를 찾지 못했습니다. 예시 작품을 추가하지 않았습니다.')
        row=db.execute("select value from options where name='libraryRelease'").fetchone()
        if row and row[0]==json.dumps(version):return
        stamp=datetime.date.today().isoformat()
        target=backups/(stamp+'-update-'+version+'-'+uuid.uuid4().hex[:10]+'.zip')
        return pack(db,target)

def daily(store,day):
    folder=store.home/'backups'
    candidate=folder/(day+'.zip')
    # An unreadable backup must neither suppress today's copy nor be overwritten.
    for path in sorted(folder.glob(day+'*.zip'),reverse=True):
        try:
            with database(path):return path
        except (ValueError,OSError,sqlite3.Error):continue
    if candidate.exists():
        from uuid import uuid4
        candidate=folder/(day+'-'+uuid4().hex[:8]+'.zip')
    return pack(store,candidate)
