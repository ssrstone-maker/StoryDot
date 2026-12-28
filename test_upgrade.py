"""Check first-open protection independently of the published Windows packages."""
import os,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
import archives
from forest import Library,VERSION

class Upgrade(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.path=self.home/archives.ENTRY

    def test_new_shelf(self):
        self.assertIsNone(archives.before_update(self.home,VERSION))
        self.assertFalse(self.path.exists())

    def test_missing_library_with_evidence(self):
        for part in ['library.sqlite3-wal','library.sqlite3-shm','library.sqlite3-journal',
                     'backups/2026.zip','backups/old.sqlite3','drive.dpapi','key.dpapi','drive-folders']:
            target=self.home/part;target.parent.mkdir(exist_ok=True);target.touch()
            with self.assertRaises(ValueError):archives.before_update(self.home,VERSION)
            self.assertFalse(self.path.exists())
            target.unlink()

    def test_empty_or_corrupt_library_is_not_replaced(self):
        for evidence in (b'',b'damaged'):
            self.path.write_bytes(evidence)
            with self.assertRaises((ValueError,sqlite3.Error)):archives.before_update(self.home,VERSION)
            self.assertEqual(self.path.read_bytes(),evidence)
        self.path.unlink()
        with closing(sqlite3.connect(self.path)) as db:db.execute('create table books(id integer)')
        with self.assertRaises(ValueError):archives.before_update(self.home,VERSION)

    def test_dirty_wal_included_and_same_day_backup_preserved(self):
        s=Library(self.home);self.addCleanup(s.db.close)
        old=s.daily();raw=old.read_bytes()
        s.db.execute('pragma wal_autocheckpoint=0')
        e=s.newbook('수정');s.save(e,'최신','당일 백업 이후 작성','메모',2)
        s.put('libraryRelease','previous')
        self.assertGreater((self.home/'library.sqlite3-wal').stat().st_size,0)
        zipped=archives.before_update(self.home,VERSION)
        self.assertEqual(old.read_bytes(),raw)
        self.assertNotEqual(zipped,old)
        with archives.database(zipped) as tmp,closing(sqlite3.connect(tmp)) as db:
            self.assertEqual(db.execute('select body,memo,cursor from episodes where id=?',(e,)).fetchone(),('당일 백업 이후 작성','메모',2))
        s.put('libraryRelease',VERSION)
        self.assertIsNone(archives.before_update(self.home,VERSION))
        self.assertEqual(len(list((self.home/'backups').glob('*.zip'))),2)

    def test_no_schema_change_when_archive_cannot_be_written(self):
        import app
        s=Library(self.home);s.put('dark',True);s.db.close()
        before=self.path.read_bytes()
        with patch('archives.pack',side_effect=OSError('disk full')),patch('app.Library') as ctor:
            with self.assertRaises(OSError):app.openWorkspace(self.home)
            ctor.assert_not_called()
        self.assertEqual(before,self.path.read_bytes())
        self.assertTrue(archives.before_update(self.home,VERSION).exists())

    def test_rollback_after_failed_ui_does_not_suppress_next_backup(self):
        import app
        s=Library(self.home);s.put('libraryRelease','old');s.db.close()
        with patch('app.Window',side_effect=RuntimeError('window')):
            with self.assertRaises(RuntimeError):app.openWorkspace(self.home)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("select value from options where name='libraryRelease'").fetchone()[0],'"old"')
        self.assertTrue(archives.before_update(self.home,VERSION).exists())
