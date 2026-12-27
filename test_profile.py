"""Local-only tests. No credentials, external AI calls or real library."""
from test_forest import Suite as Base,root,Qt,patch
from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog,QPushButton,QFileDialog,QLineEdit,QPlainTextEdit
import unittest,os,sqlite3
from pathlib import Path
from library_ui import coverCopy
import writer_ai as ai

class ProfileTests(unittest.TestCase):
    setUp=Base.setUp
    tearDown=Base.tearDown
    launch=Base.launch

    def modal(self,open_fn,inspect):
        errors=[]
        def run():
            d=root.activeModalWidget()
            try:
                self.assertIsInstance(d,QDialog)
                inspect(d)
            except BaseException as e:errors.append(e)
            finally:
                if d and d.isVisible():d.reject()
        QTimer.singleShot(60,run)
        open_fn()
        if errors:raise errors[0]

    def button(self,d,text):
        return next(b for b in d.findChildren(QPushButton) if b.text()==text)

    def shot(self,w,name):
        if 'STORY_PROFILE_QA' in os.environ:
            root.processEvents()
            w.grab().save(str(Path(os.environ['STORY_PROFILE_QA'])/(name+'.png')))

    def test_profiles(self):
        w=self.launch()
        first=w.bid
        old=self.s.ep(w.eid)
        path=Path(self.tmp.name)/'임시 표지.png'
        img=QImage(1600,2400,QImage.Format_RGB32);img.fill(Qt.darkCyan)
        self.assertTrue(img.save(str(path)))
        def populate(d):
            self.shot(d,'profile')
            d.findChild(QLineEdit,'profileTitle').setText('별이 머무는 역')
            d.findChild(QLineEdit,'profile_author').setText('하늘')
            d.findChild(QLineEdit,'profile_genre').setText('판타지')
            d.findChild(QLineEdit,'profile_platform').setText('연재 플랫폼, 개인 홈페이지')
            d.findChild(QPlainTextEdit,'profile_memo').setPlainText('메모 🌙\n일요일에 발행')
            d.findChild(QPlainTextEdit,'profile_synopsis').setPlainText('여름날 기차역에서 벌어지는 이야기')
            with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')):
                self.button(d,'표지 선택').click()
            self.button(d,'저장').click()
        self.modal(w.coverBtn.click,populate)
        path.unlink()
        profile=self.s.profile(first)
        self.assertEqual(profile['memo'],'메모 🌙\n일요일에 발행')
        self.assertEqual(profile['author'],'하늘')
        self.assertEqual(QImage.fromData(profile['cover']).height(),1440)
        self.assertEqual(w.book['title'],'별이 머무는 역')
        self.assertEqual(w.platform.toolTip(),profile['platform'])
        self.assertEqual(self.s.ep(old['id'])['body'],old['body'])
        self.shot(w,'library')
        def cancel(d):
            self.button(d,'기본 표지로').click()
            self.button(d,'취소').click()
        self.modal(w.bookProfile,cancel)
        self.assertEqual(self.s.profile(first),profile)
        w.openEp(self.s.newbook('다른 작품'))
        self.assertFalse(w.platform.isVisible())
        self.assertIsNone(self.s.profile(w.bid)['cover'])
        w.openEp(old['id'])
        self.assertTrue(w.platform.isVisible())
        file=Path(self.tmp.name)/'backup.zip'
        self.s.backup(file)
        new=self.s.import_book(file,first)
        self.assertEqual(self.s.profile(self.s.ep(new)['book']),profile)
        def reset(d):
            self.button(d,'기본 표지로').click()
            self.button(d,'저장').click()
        self.modal(w.bookProfile,reset)
        self.assertIsNone(self.s.profile(first)['cover'])
        self.assertEqual(self.s.profile(self.s.ep(new)['book']),profile)

    def test_legacy_and_rollback(self):
        file=Path(self.tmp.name)/'old.sqlite3'
        self.s.backup(file)
        db=sqlite3.connect(file)
        db.execute('drop table book_profiles');db.close()
        ep=self.s.import_book(file,1)
        book=self.s.ep(ep)['book']
        profile=self.s.profile(book)
        self.assertIsNone(profile['cover'])
        title=self.s.book(book)['title']
        with self.assertRaises(ValueError):
            self.s.saveProfile(book,title,'바뀐 제목',dict(profile,cover='not bytes'))
        self.assertEqual(self.s.book(book)['title'],title)
        with self.assertRaises(ValueError):self.s.saveProfile(book,'이전 제목','제목',profile)
        with self.assertRaises(ValueError):coverCopy(str(file))

    def test_task_list(self):
        w=self.launch()
        self.assertEqual([w.task.itemText(i) for i in range(w.task.count())],
                         ['문장 교정','문체 다듬기','설정 충돌 검사','회차 요약','인물과 복선 추출','전개 아이디어','직접 요청','설정 근거 질의','회차 전환부 검토'])
        self.assertEqual(ai.EDIT_TASKS,{'문장 교정','문체 다듬기'})
        with self.assertRaises(ValueError):ai.context(w.ep,'',[],'','','invalid')
