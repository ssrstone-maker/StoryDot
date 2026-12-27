import unittest
from pathlib import Path
from unittest.mock import patch
import test_forest
import test_memo_proof
from test_forest import root,QTest
import app as a
import korean as ko

class DictionaryTests(unittest.TestCase):
    setUp=test_forest.Suite.setUp
    launch=test_forest.Suite.launch
    tearDown=test_forest.Suite.tearDown
    runModal=test_memo_proof.NoteProof.runModal

    def checkText(self,w,text):
        w.tabs.setCurrentIndex(1)
        w.editor.setPlainText(text);w.refresh()
        w.slow=ko.deep(text,w.usable,False);w.paintHints()
        root.processEvents()

    def test_name_spacing(self):
        text='내 이름은 강수영. 강수영은 고개를 들었다. 강수영에게 말했다. 몇일 뒤에 봐요.'
        w=self.launch();self.checkText(w,text)
        original=w.slow[:]
        name=next(h for h in w.hints if h.raw=='강수영' and h.fix=='강 수영')
        other=next(h for h in w.hints if h.raw=='몇일')
        row=w.proofRows[other]
        self.assertTrue(w.proofRows[name].never.isVisible())
        self.assertEqual(w.proofRows[name].never.text(),'교정 사전에 저장')
        w.proofRows[name].never.click()
        self.assertIn('강수영 → 강 수영',w.dictionaryNote.text())
        self.assertIn('교정 사전에 저장했습니다',w.dictionaryNote.text())
        w.dictionaryTimer.timeout.emit()
        self.assertIn('모든 회차',w.dictionaryNote.text())
        self.assertEqual(w.editor.toPlainText(),text)
        self.assertIs(row,w.proofRows[other])
        self.assertFalse(any(h.raw.startswith('강수영') for h in w.hints))
        w.slow=original;w.paintHints()  # Simulate an earlier worker finishing late.
        self.assertFalse(any(h.raw.startswith('강수영') for h in w.hints))
        self.assertEqual(len(w.editor.extraSelections()),len(w.hints))
        w.neverSuggest(name)
        self.assertEqual(len([c for c in self.s.cards(w.bid) if c['status']==ko.EXCLUDE]),1)
        eid=w.eid
        w.addEp();self.checkText(w,'강수영이라고 불러 주세요.')
        self.assertFalse(any(h.raw.startswith('강수영') for h in w.hints))
        self.assertEqual(self.s.ep(eid)['body'],text)
        w.close();self.s=test_forest.Library(self.tmp.name)
        w=self.launch();w.openEp(eid);self.checkText(w,text)
        self.assertFalse(any(h.raw.startswith('강수영') for h in w.hints))
        path=Path(self.tmp.name)/'dictionary.zip'
        self.s.backup(path)
        restored=self.s.import_book(path,w.bid)
        self.assertIn(('강수영','강 수영'),ko.exclusions(self.s.cards(self.s.ep(restored)['book'])))
        w.openEp(self.s.newbook('다른 작품'));self.checkText(w,text)
        self.assertIn(name,w.hints)

    def test_unblock(self):
        w=self.launch();w.tabs.setCurrentIndex(1)
        text='몇일 뒤에. 몇일 뒤에. 되요.'
        w.editor.setPlainText(text);w.refresh()
        h=next(h for h in w.hints if h.raw=='몇일')
        w.proofRows[h].never.click()
        self.assertEqual([h.raw for h in w.hints],['되요'])
        self.assertFalse(ko.expand('몇일',w.usable,False))
        self.assertFalse(any('며칠' in i.text for i in test_forest.rec.suggestions(text,'',w.usable,False)))
        def select(d):
            ls=d.findChild(a.QListWidget)
            i=next(i for i in range(ls.count()) if '몇일  →  며칠' in ls.item(i).text())
            ls.setCurrentRow(i)
            restore=next(b for b in d.findChildren(a.QPushButton) if b.text()=='다시 제안')
            self.assertTrue(restore.isVisible());restore.click()
        self.runModal(w.dictionaryBtn,select)
        self.assertEqual([h.raw for h in w.hints],['몇일','몇일','되요'])
        self.assertEqual(w.editor.toPlainText(),text)

    def test_manual_and_temporary(self):
        w=self.launch();w.tabs.setCurrentIndex(1)
        w.editor.setPlainText('몇일 뒤에. 되요.');w.refresh()
        w.ignore(w.hints[0])
        self.assertFalse(ko.exclusions(w.usable))
        def add(d):
            def enter(form):
                mode=next(b for b in form.findChildren(a.QComboBox) if b.findText(ko.EXCLUDE)>=0)
                mode.setCurrentText(ko.EXCLUDE)
                next(e for e in form.findChildren(a.QLineEdit) if e.placeholderText()=='이름 또는 항목 제목').setText('되요')
                next(e for e in form.findChildren(a.QPlainTextEdit) if '다시 제안하지' in e.placeholderText()).setPlainText('돼요')
                form.accept()
            self.runModal(next(b for b in d.findChildren(a.QPushButton) if b.text()=='사전 등록'),enter)
        self.runModal(w.dictionaryBtn,add)
        self.assertFalse(w.hints)
        self.assertEqual(ko.exclusions(w.usable),{('되요','돼요')})
        eid=w.eid;w.addEp();w.openEp(eid)
        self.assertEqual([h.raw for h in w.hints],['몇일'])
        self.assertEqual(w.editor.toPlainText(),'몇일 뒤에. 되요.')

    def test_scope(self):
        cards=[dict(kind='사전',name='강수영은',detail='강 수영은',status=ko.EXCLUDE)]
        def visible(word,fix):
            return bool(ko.allowed_hints([ko.Hint(0,word,fix,'띄어쓰기 후보','')],cards))
        for tail in ('','은','이','도','과','에게','이라고','이야','에게서도'):
            self.assertFalse(visible('강수영'+tail,'강 수영'+tail))
        self.assertTrue(visible('강수영','강수 영'))
        self.assertTrue(visible('강수영','강수연'))
        self.assertTrue(visible('강수영장','강 수영장'))
        self.assertTrue(visible('강수연','강 수연'))
        self.assertNotEqual(ko.suggestion_key('박지은','박 지은'),('박지','박 지'))
        self.assertTrue(ko.hints('되요',cards))

    def test_context_menu(self):
        w=self.launch();w.tabs.setCurrentIndex(0)
        w.editor.setPlainText('몇일 뒤에.');w.refresh();w.select(1,1)
        def choose():
            menu=root.activePopupWidget()
            try:
                action=next(action for action in menu.actions() if '교정 사전에 저장' in action.text())
                menu.setActiveAction(action)
                QTest.keyClick(menu,a.Qt.Key_Return)
            finally:
                if menu and menu.isVisible():menu.close()
        with patch.object(a.QToolTip,'showText') as tip:
            a.QTimer.singleShot(50,choose)
            w.editMenu(w.editor.cursorRect().center())
            tip.assert_called_once()
        self.assertIn(('몇일','며칠'),ko.exclusions(w.usable))
        self.assertEqual(w.editor.toPlainText(),'몇일 뒤에.')

    def test_failed_save_and_stale_action(self):
        w=self.launch();w.tabs.setCurrentIndex(1)
        w.editor.setPlainText('몇일');w.refresh()
        h=w.hints[0]
        with patch.object(self.s,'card',side_effect=OSError('쓰기 오류')),patch.object(a,'msg') as msg:
            w.neverSuggest(h)
            msg.assert_called_once()
        self.assertIn(h,w.hints)
        w.editor.setPlainText('다른 문장');w.neverSuggest(h)
        self.assertFalse(ko.exclusions(self.s.cards(w.bid)))
