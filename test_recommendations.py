"""No network, no personal library. Verify the Qt actions down to a fake HTTP response."""
import json,unittest,time
from unittest.mock import patch
import test_forest
from test_forest import root,QTest,Qt,ai
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLineEdit,QPushButton,QSpinBox,QDoubleSpinBox
from sentence_ui import BASIC,PC,PAID

class Checks(unittest.TestCase):
    tearDown=test_forest.Suite.tearDown
    launch=test_forest.Suite.launch

    def setUp(self):
        test_forest.Suite.setUp(self)
        self.post=self.enterContext(patch.object(ai,'post',return_value=self.response()))
        self.enterContext(patch.object(ai,'read_key',return_value=''))
        self.enterContext(patch.object(ai,'local',side_effect=AssertionError('local fallback')))
        w=self.launch()
        w.aikey='unit-test-placeholder'
        w.editor.setPlainText('열차가 멈췄다.')
        w.ideaSource.setCurrentIndex(PAID)
        w.editor.setFocus()
        root.processEvents()

    def response(self):
        return dict(status='completed',usage=dict(input_tokens=800,output_tokens=200),
            output=[dict(content=[dict(type='output_text',text=json.dumps(
                {'ideas':[{'result':'열차가 정차했다.','reason':'동사 변경'}]}))])])

    def dialog(self,start,inspect):
        errors=[]
        def run():
            d=root.activeModalWidget()
            try:inspect(d)
            except Exception as e:errors.append(e)
            finally:
                if d and d.isVisible():d.reject()
        QTimer.singleShot(40,run)
        start()
        if errors:raise errors[0]

    def wait(self):
        for i in range(1500):
            if not self.w.ideaBusy:return
            time.sleep(.02)
            root.processEvents()
        self.fail('busy')

    def manual(self):
        self.dialog(self.w.ideaAsk.click,lambda d:d.accept())
        self.wait()

    def auto(self):
        w=self.w
        self.dialog(w.ideaAuto.click,lambda d:d.accept())
        QTest.qWait(50)
        self.assertTrue(w.ideaAuto.isChecked())
        w.activateWindow();w.editor.setFocus();root.processEvents()

    def test_manual(self):
        w=self.w
        self.dialog(w.ideaAsk.click,lambda d:d.reject())
        self.post.assert_not_called()
        self.manual()
        self.post.assert_called_once()
        data=self.post.call_args.args[2]
        self.assertFalse(data['store'])
        self.assertEqual(data['text']['format']['name'],'sentence_review')
        self.assertEqual(w.editor.toPlainText(),'열차가 멈췄다.')
        self.assertEqual(w.ideas[0].kind,'유료 API')
        self.assertEqual(w.ideas[0].text,'열차가 정차했다.')
        self.assertAlmostEqual(ai.idea_spend(self.s),ai.price(800,200))
        log=str(self.s.all('select * from charges'))
        self.assertNotIn('열차',log);self.assertNotIn(w.aikey,log)
        w.ideaApply.click()
        self.assertEqual(w.editor.toPlainText(),'열차가 정차했다.')
        w.editor.undo()
        self.assertEqual(w.editor.toPlainText(),'열차가 멈췄다.')

    def test_locked_no_key_and_cancel(self):
        w=self.w
        self.dialog(w.ideaAuto.click,lambda d:d.reject())
        self.assertFalse(w.ideaAuto.isChecked())
        self.s.config(w.bid,'locked',True)
        w.ideaAuto.click();w.ideaAsk.click()
        self.assertFalse(w.ideaAuto.isChecked())
        self.s.config(w.bid,'locked',False);w.aikey=''
        w.ideaAuto.click()
        self.assertFalse(w.ideaAuto.isChecked())
        self.post.assert_not_called()

    def test_automatic(self):
        w=self.w;self.auto()
        w.select(0,0);w.refreshIdea();w.autoPaidIdea()
        self.post.assert_not_called()
        w.editor.setPlainText('열차가 멈췄다.')
        QTest.qWait(2300);self.wait()
        self.post.assert_called_once()
        self.assertEqual(self.s.one('select task from charges')['task'],ai.IDEA_TASKS[1])
        w.editor.insertPlainText('다시 ');w.refreshIdea();w.autoPaidIdea()
        self.assertTrue(w.paidTimer.isActive())
        self.post.assert_called_once()
        w.openEp(self.s.newbook('전환'))
        self.assertFalse(w.ideaAuto.isChecked() or w.paidTimer.isActive())
        self.assertIsNone(w.paidConsent)

    def test_options_and_mode(self):
        w=self.w
        def adjust(d):
            d.findChild(QSpinBox).setValue(120)
            d.findChild(QDoubleSpinBox).setValue(.5)
            d.accept()
        self.dialog(w.ideaSettings,adjust)
        self.assertEqual(self.s.option('ideaOptions'),{'cap':.5,'interval':120})
        self.auto()
        w.ideaSource.setCurrentIndex(BASIC)
        self.assertFalse(w.ideaAuto.isChecked())
        self.assertTrue(w.ideaAsk.isHidden())
        w.askIdea();w.ideaSource.setCurrentIndex(PC);w.ideaSource.setCurrentIndex(PAID)
        self.assertFalse(w.ideaAuto.isChecked())
        self.post.assert_not_called()

    def test_caps(self):
        w=self.w
        w.ideaOptions['cap']=.01
        self.manual()
        w.ideaOptions['cap']=2;w.settings['budget']=.01
        self.manual()
        self.post.assert_not_called()
        self.assertFalse(self.s.all('select * from charges'))

    def test_failure(self):
        w=self.w
        self.post.side_effect=TimeoutError()
        self.manual()
        self.assertGreater(ai.idea_spend(self.s),0)
        self.assertEqual(ai.allowance(self.s)['unknown'],1)
        self.post.assert_called_once()
        self.assertFalse(w.ideaBusy)

    def test_late_response(self):
        w=self.w
        with patch.object(w,'worker') as job:
            self.dialog(w.ideaAsk.click,lambda d:d.accept())
            run,done=job.call_args.args
            w.openEp(self.s.newbook('다른 작품'))
            done(run(),'')
        self.assertFalse(w.ideas)
        self.assertEqual(w.editor.toPlainText(),'')
        self.assertGreater(ai.idea_spend(self.s),0)

    def test_welcome(self):
        w=self.w
        sample=w.eid
        def create(d):
            d.findChild(QLineEdit).setText('첫 소설')
            next(b for b in d.findChildren(QPushButton) if b.text()=='새 소설 쓰기').click()
        self.dialog(w.startGuides,create)
        self.assertEqual(w.book['title'],'첫 소설')
        self.assertEqual(len(w.eps),1);self.assertFalse(w.editor.toPlainText())
        self.assertIn('welcome',w.guidePrefs()['seen'])
        self.assertEqual(self.s.ep(sample)['body'],'열차가 멈췄다.')
        self.dialog(w.newNovel.click,lambda d:d.reject())
        self.assertEqual(len(self.s.all('select id from books')),2)
        self.post.assert_not_called()
