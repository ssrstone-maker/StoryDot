import unittest
import test_forest
from test_forest import root, QTest, Qt
import app as a
import korean as ko
from memo_organizer import proposals,save_notes

class NoteProof(unittest.TestCase):
    setUp=test_forest.Suite.setUp
    launch=test_forest.Suite.launch
    tearDown=test_forest.Suite.tearDown
    def runModal(self,button,interact):
        errors=[]
        def run():
            d=root.activeModalWidget()
            try:interact(d)
            except Exception as e:errors.append(e)
            finally:
                if d and d.isVisible():d.reject()
        a.QTimer.singleShot(70,run)
        button.click()
        if errors:raise errors[0]
    def test_extraction_and_rollback(self):
        rows=proposals('서윤: 첫 만남\n서윤: 연못에서 재회\n서윤: 첫 만남\n[복선] 불타는 책',self.s.cards(1),False)
        self.assertEqual([r['folder'] for r in rows],['인물','복선'])
        self.assertEqual(rows[0]['detail'],'서윤: 첫 만남\n서윤: 연못에서 재회')
        before=self.s.cards(1)
        with self.assertRaises(ValueError):
            save_notes(self.s,1,5,[rows[0],dict(rows[1],quote='이미 삭제된 구절')])
        self.assertEqual(before,self.s.cards(1))
        self.assertEqual(save_notes(self.s,1,5,rows),2)
        self.assertEqual(save_notes(self.s,1,5,rows),0)
        self.assertFalse(ko.Names(self.s.cards(1)).find('서윤이')[1][0][2])
        self.assertTrue(ko.hints('할수있다.',[dict(name='할수있다.',kind='메모',aliases='')]))
    def test_preview(self):
        w=self.launch()
        t='서윤은 동생과 겨울 바다에 갔다.\n새벽에 낯익은 흔적을 발견했다.\n마법을 쓰면 반드시 대가를 치른다.'
        w.editor.setPlainText(t);w.refresh()
        w.resize(1030,670);root.processEvents()
        w.grab().save('cache/ui-workspace.png')
        def preview(d):
            ls=d.findChild(a.QListWidget)
            self.assertEqual(ls.count(),3)
            def button(name):return next(x for x in d.findChildren(a.QPushButton) if x.text()==name)
            def title():return next(x for x in d.findChildren(a.QLineEdit) if x.accessibleName()=='메모 제목')
            d.grab().save('cache/ui-memo.png')
            button('전체 해제').click()
            ls.item(1).setCheckState(Qt.Checked);ls.setCurrentRow(1)
            title().setText('바닷가의 단서')
            src=d.findChild(a.QComboBox)
            src.setCurrentText('직접 입력')
            draft=next(x for x in d.findChildren(a.QPlainTextEdit) if not x.accessibleName())
            draft.setPlainText('장소: 별빛 다리\n장소: 남쪽 끝\n복선: 검은 편지')
            button('정리하기').click()
            self.assertEqual(ls.count(),2)
            src.setCurrentText('이번 화 원고');ls.setCurrentRow(1)
            self.assertEqual(title().text(),'바닷가의 단서')
            button('1개 저장').click()
        self.runModal(w.organizeBtn,preview)
        card=next(c for c in w.cards if c['name']=='바닷가의 단서')
        self.assertEqual((card['source'],card['quote'],card['folder']),(w.eid,t.splitlines()[1],'복선'))
        self.assertEqual(self.s.ep(w.eid)['body'],t)
        before=w.cards.copy()
        w.select(0,t.index('\n'))
        def selection(d):
            self.assertEqual(d.findChild(a.QComboBox).currentText(),'선택한 구절')
            self.assertEqual(d.findChild(a.QListWidget).count(),1)
        self.runModal(w.organizeBtn,selection)
        self.assertEqual(before,self.s.cards(w.bid))
    def test_manual(self):
        w=self.launch()
        def write(d):
            self.assertEqual(d.windowTitle(),'메모 추가')
            next(x for x in d.findChildren(a.QPlainTextEdit) if '메모를 적으세요' in x.placeholderText()).setPlainText('다음 화에서 재회할 장소 정하기')
            d.accept()
        self.runModal(w.addMemoBtn,write)
        self.assertTrue(any(c['kind']=='메모' and c['detail']=='다음 화에서 재회할 장소 정하기' and c['folder']=='할 일' and 0<len(c['name'])<=14 for c in w.cards))
    def test_episode_memos(self):
        w=self.launch()
        notes='나래: 남동생과 재회\n나래: 기차역에서 발견\n[복선] 낡은 지갑'
        w.ep['memo']=notes
        def choose(d):
            d.findChild(a.QComboBox).setCurrentText('이번 화 메모')
            self.assertEqual(d.findChild(a.QListWidget).count(),2)
            next(b for b in d.findChildren(a.QPushButton) if b.text()=='2개 저장').click()
        self.runModal(w.organizeBtn,choose)
        self.assertEqual(self.s.ep(w.eid)['memo'],notes)
        self.assertTrue(any(c['name']=='나래' and c['detail']==notes.rsplit('\n',1)[0] for c in w.cards))
    def test_batch_and_guard(self):
        w=self.launch();w.tabs.setCurrentIndex(1)
        text='🌙 할수있다. 몇일 뒤에 할수있다.\n나는 학교에간다.'
        w.editor.setPlainText(text);w.refresh()
        w.slow=ko.deep(text,[],False);w.paintHints()
        old=dict(w.proofRows)
        changes=[h for h in w.hints if h.raw=='할수있']
        w.applyCorrections(changes,batch=True)
        self.assertEqual(self.s.ep(w.eid)['body'],text.replace('할수있','할 수 있'))
        for h,row in old.items():
            if h not in changes:self.assertIs(w.proofRows[row.hint],row)
        w.editor.undo();self.assertEqual(w.editor.toPlainText(),text)
        w.editor.setPlainText('다른 원고');w.applyHint(changes[0])
        self.assertEqual(w.editor.toPlainText(),'다른 원고')
    def test_apply_keeps_other_widgets(self):
        w=self.launch();w.tabs.setCurrentIndex(1)
        t='🌙 할수있다. 나는 학교에간다.\n몇일 뒤에 봐요. 되요.'
        w.editor.setPlainText(t);w.refresh()
        w.slow=ko.deep(t,[],False);w.paintHints();root.processEvents()
        old=dict(w.proofRows)
        slow=next(h for h in w.hints if h.fix=='학교에 간다')
        first=w.hints[0]
        self.assertEqual(first.raw,'할수있')
        old[first].apply.click();root.processEvents()
        self.assertEqual(len(w.proofRows),len(old)-1)
        for h,row in old.items():
            if h!=first:self.assertIs(w.proofRows[h.after_edit(first)],row)
        w.slow=ko.deep(w.editor.toPlainText(),[],False);w.paintHints()
        self.assertIs(w.proofRows[slow.after_edit(first)],old[slow])
        old[slow].apply.click()
        self.assertEqual(w.editor.toPlainText(),t.replace('할수있','할 수 있').replace('학교에간다','학교에 간다'))
        w.editor.undo()
        self.assertEqual(w.editor.toPlainText(),t.replace('할수있','할 수 있'))
    def test_proof_lock_updates_in_place(self):
        from unittest.mock import patch
        w=self.launch();w.tabs.setCurrentIndex(1)
        text='몇일 뒤에 만나자. “밤이다.'
        w.editor.setPlainText(text);w.recheck.stop();w.refresh()
        edit,notice=[w.proofRows[h] for h in w.hints]
        def check(locked):
            self.assertEqual(w.readonly,locked)
            self.assertEqual(w.batchProofBtn.isEnabled(),not locked)
            self.assertEqual(edit.apply.isEnabled(),not locked)
            self.assertFalse(notice.apply.isEnabled())
            self.assertIs(w.proofRows[w.hints[0]],edit)
        check(False)
        w.stage.setCurrentText('발행');check(True)
        edit.apply.click()
        self.assertEqual(w.editor.toPlainText(),text)
        self.assertEqual(self.s.ep(w.eid)['body'],text)
        with patch('app.ask',return_value=False):w.stage.setCurrentText('퇴고')
        check(True)
        with patch('app.ask',return_value=True):w.stage.setCurrentText('퇴고')
        check(False)
        edit.apply.click()
        self.assertEqual(w.editor.toPlainText(),text.replace('몇일','며칠'))

    def test_proof_actions_and_spaces(self):
        w=self.launch();w.tabs.setCurrentIndex(1)
        w.editor.setPlainText('🌙 몇일 뒤에  만났다. “밤이다.');w.refresh();root.processEvents()
        self.assertIn('수정안 2개',w.proofStatus.text())
        self.assertIn('직접 확인 1개',w.proofStatus.text())
        word,spaces,quote=[w.proofRows[h] for h in w.hints]
        self.assertTrue(quote.apply.isHidden())
        self.assertTrue(spaces.never.isHidden())
        self.assertIn('공백 2칸',spaces.pair.text())
        self.assertIn('공백 1칸',spaces.pair.text())
        QTest.mouseClick(word.pair,Qt.LeftButton)
        self.assertEqual(w.editor.textCursor().selectedText(),'몇일')
        spaces.apply.click()
        self.assertEqual(w.editor.toPlainText(),'🌙 몇일 뒤에 만났다. “밤이다.')
        quote.locate.click()
        self.assertEqual(w.editor.textCursor().selectedText(),'“')
        quote.ignore.click()
        self.assertNotIn('직접 확인',w.proofStatus.text())
        self.assertIs(w.proofRows[w.hints[0]],word)

    def test_proof_width_and_literal_text(self):
        w=self.launch();w.resize(1710,900);w.tabs.setCurrentIndex(1)
        fix='<b>표현</b> & '+'비밀편지'*8
        self.s.card(w.bid,dict(kind='사전',name='원문',detail=fix,status='교정'))
        w.editor.setPlainText('원문');w.reindex();root.processEvents()
        row=w.proofRows[w.hints[0]]
        self.assertIn('&lt;',row.pair.text())
        self.assertNotIn('<b>표현</b>',row.pair.text())
        for n in a.SCALES:
            w.chooseScale(n);QTest.qWait(60)
            self.assertEqual(w.proofView.horizontalScrollBar().maximum(),0)
            self.assertGreaterEqual(row.pair.height(),row.pair.heightForWidth(row.pair.width()))
            for button in (row.apply,row.never,row.ignore,row.locate):
                self.assertGreaterEqual(button.width(),button.sizeHint().width())
        light=row.pair.text()
        w.switchTheme();root.processEvents()
        self.assertNotEqual(row.pair.text(),light)
        row.apply.click()
        self.assertEqual(w.editor.toPlainText(),fix)
    def test_repeat_and_scroll(self):
        w=self.launch();w.tabs.setCurrentIndex(1)
        w.editor.setPlainText('할수있다.\n'*25);w.refresh();QTest.qWait(80)
        bar=w.proofView.verticalScrollBar()
        self.assertGreater(bar.maximum(),700)
        bar.setValue(680);QTest.qWait(50)
        first=w.hints[5];second=w.hints[6]
        row=w.proofRows[second];w.proofRows[first].apply.click()
        QTest.qWait(300)
        self.assertEqual(bar.value(),680)
        self.assertEqual(len(w.proofRows),24)
        self.assertIs(w.proofRows[second.after_edit(first)],row)
        row.apply.click()
        self.assertEqual(w.editor.toPlainText().splitlines()[5:7],['할 수 있다.']*2)
        self.assertEqual(len(w.proofRows),23)
        w.grab().save('cache/ui-proof.png')
