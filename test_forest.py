import os,sys,unittest,tempfile,time,json
os.environ['QT_QPA_PLATFORM']='offscreen'
import app as a, korean as k, writer_ai as ai
import sentence as rec
from forest import *
from unittest.mock import patch
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from PySide6.QtGui import QInputMethodEvent
root=a.app()
class Suite(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Library(self.tmp.name);self.s.put('kiwi',False)
        self.w=None
    def launch(self):
        self.w=w=a.Window(self.s);w.resize(1320,810);w.show();root.processEvents();return w
    def tearDown(self):
        if self.w:self.w.close()
        else:self.s.db.close()
        root.processEvents();self.tmp.cleanup()
    def test_editor(self):
        w=self.launch();w.addEp()
        w.editor.setFocus()
        ev=QInputMethodEvent('ㅎ',[]);root.sendEvent(w.editor,ev)
        self.assertTrue(w.editor.composing)
        ev=QInputMethodEvent();ev.setCommitString('한글 🤔 안녕하새요. 할수있다.');root.sendEvent(w.editor,ev)
        QTest.qWait(580)
        self.assertEqual(self.s.ep(6)['body'],'한글 🤔 안녕하새요. 할수있다.')
        w.tabs.setCurrentIndex(1);QTest.qWait(50);w.grab().save('cache/proof.png')
        self.assertEqual(len(w.hints),2)
        w.applyHint(w.hints[0]);self.assertIn('안녕하세요',w.editor.toPlainText())
        w.editor.undo();w.manual();self.assertIn('안녕하새요',w.editor.toPlainText())
        w.openEp(5);w.openEp(6);self.assertIn('안녕하새요',w.editor.toPlainText())
        w.stage.setCurrentIndex(3);self.assertTrue(w.editor.isReadOnly())
        w.openEp(5);self.assertFalse(w.editor.isReadOnly())
    def test_auto(self):
        w=self.launch();w.addEp();self.s.card(1,dict(kind='사전',name='바꿈',detail='바뀐 표현',status='자동 교체'));w.reindex()
        w.editor.insertPlainText('바꿈');QTest.keyClick(w.editor,Qt.Key_Space)
        self.assertEqual(w.editor.toPlainText(),'바뀐 표현 ')
        w.editor.undo();self.assertEqual(w.editor.toPlainText(),'바꿈')
    def test_windows(self):
        w=self.launch()
        def reject():
            dialog=root.activeModalWidget()
            if dialog:dialog.reject()
        for fn in [w.bookSettings,w.cardEdit,w.memoDialog,w.history,w.library,w.searchWork,w.settingsAI,w.logAI,w.proofOptions,w.export,lambda:w.cardEdit(kind='사전')]:
            a.QTimer.singleShot(35,reject);fn()
        w.previous();self.assertTrue('열쇠' in w.pv.toPlainText())
        w.tabs.setCurrentIndex(2);w.grab().save('cache/ai.png')
        w.resize(1030,670);root.processEvents();w.grab().save('cache/small.png')
        w.focusMode();w.focusMode();w.moveEp(-1);self.assertEqual(w.ep['pos'],4)
    def test_count(self):
        self.assertEqual((count('하 나\n🙂'),count('하 나\n🙂',False),count('하 나\n🙂',True,True)),(4,3,5))
        self.assertEqual(count('한👨‍👩‍👦'),2)
    def test_detector(self):
        self.s.card(1,dict(kind='인물',name='유리',aliases='하유리'))
        lookup=k.Names(self.s.cards(1));r=lookup.find('서윤은 유리창에 서윤에게 해온과 하유리를 유리가')
        self.assertEqual(len(r[6]),2);self.assertEqual(len(r[1]),2)
        self.s.card(1,dict(kind='인물',name='서윤',aliases='신입'))
        self.assertTrue(k.Names(self.s.cards(1)).find('서윤이')[1][0][2])
    def test_book(self):
        z=self.s.newbook('겨울');self.s.save(z,'제목','본문','메모',1);self.s.snap(z,'저장')
        self.s.save(z,'수정','다른 본문','',2)
        self.assertEqual(self.s.one('select body from history where ep=? order by id desc',z)['body'],'본문')
        self.s.state(z,'발행')
        with self.assertRaises(ValueError):self.s.save(z,'파손','글','',0)
        self.assertEqual(self.s.ep(z)['title'],'수정')
        backup=Path(self.tmp.name)/'restore.sqlite3';self.s.backup(backup)
        con=sqlite3.connect(backup);self.assertEqual(con.execute('select title from episodes where id=?',(z,)).fetchone()[0],'수정');con.close()
        self.assertEqual(self.s.cards(2),[])
        self.s.card(1,dict(kind='인물',name='서윤',since=5,former=1))
        self.assertIn(1,[r['id'] for r in k.active(self.s.cards(1),4)])
        self.assertNotIn(1,[r['id'] for r in k.active(self.s.cards(1),5)])
    def test_kiwi(self):
        self.assertIn('웬일',[h.fix for h in k.deep('왠일인지 모르겠다.',[],False)])
        self.assertIn('학교에 간다',[h.fix for h in k.deep('나는 학교에간다.',[],False)])
        self.assertFalse(k.deep('열두 시',[],False))
    def test_proof(self):
        self.assertEqual([h.fix for h in k.hints('어의없다 할수있다 안녕하새요 되요',[])],['어이없','할 수 있','안녕하세요','돼요'])
        self.assertFalse(k.hints('“안녕하새요.” [안녕하새요]',[],True))
        self.assertFalse(k.hints('어의없', [dict(kind='사전',name='어의없',aliases='',status='보호')]))
    def test_copy_restore(self):
        p=Path(self.tmp.name)/'old.sqlite3';self.s.snap(5,'수동');self.s.backup(p)
        self.assertEqual(self.s.import_book(p)[1],self.s.book(1)['title'])
        last=self.s.import_book(p,1)
        self.assertNotEqual(last,5);self.assertEqual(self.s.ep(5)['body'],self.s.ep(last)['body'])
        self.assertEqual(self.s.cards(2)[0]['source'],6)
        self.assertEqual(len(self.s.all('select * from history where ep=?',last)),1)
    def test_names(self):
        rows=[dict(name='서유진',kind='인물',aliases='',status='')]
        fixes=k.hints('서유빈이 그랬다.',rows)
        self.assertEqual(fixes[0].fix,'서유진')
        self.assertFalse(k.hints('서유빈이 그랬다.',rows+[dict(name='서유빈',kind='인물',aliases='',status='')]))
    def test_docx(self):
        p=Path(self.tmp.name)/'한글.docx';s='🌿 한글 < > &\t세계\n\n“안녕!”\n'
        write_docx(p,s);self.assertEqual(read_file(p),s)
    def test_no_billing(self):
        prompt=ai.context(dict(pos=2,body='문장',title='봄'),'',[],'','','문장 교정')
        data={'status':'completed','usage':{'input_tokens':8000,'output_tokens':1000},'output':[{'content':[{'type':'output_text','text':json.dumps({'result':'예시','evidence':['문장','거짓']})}]}]}
        receipt={}
        with patch.object(ai,'post',return_value=data) as send:
            result=ai.paid(prompt,'dummy','high',2100,receipt)
            self.assertFalse(send.call_args.args[2]['store'])
            self.assertEqual(send.call_count,1)
        self.assertEqual(receipt['cost'],.104);self.assertEqual(result['quotes'],['문장']);self.assertEqual(result['unverified'],1)
        self.assertEqual(ai.protect(ai.protect(b'unit-test'),True),b'unit-test')
    def test_paid_confirmation(self):
        w=self.launch();w.tabs.setCurrentIndex(2);w.mode.setCurrentText(ai.PAID)
        w.aikey='not-a-real-credential';w.facts.setChecked(False)
        def reject():root.activeModalWidget().reject()
        with patch.object(ai,'post',side_effect=AssertionError('network forbidden')) as remote:
            a.QTimer.singleShot(50,reject);w.requestAI()
            self.assertFalse(w.running);self.assertEqual(self.s.all('select * from charges'),[])
            w.settings['budget']=0
            def blocked():
                self.allowed=any('승인' in b.text() for b in root.activeModalWidget().findChildren(a.QPushButton))
                reject()
            a.QTimer.singleShot(50,blocked);w.requestAI()
            self.assertFalse(self.allowed);remote.assert_not_called()
    def test_stale(self):
        w=self.launch();w.addEp();w.editor.setPlainText('처음에 쓴 원고');w.flush()
        w.aiResult=(self.s.ep(w.eid),0,3,'문장 교정','수정')
        w.editor.setPlainText('수정한 뒤의 원고')
        with patch('aid_ui.msg') as msg:
            w.compareAI();msg.assert_called_once()
        self.assertEqual(w.editor.toPlainText(),'수정한 뒤의 원고')
    def test_sentence_boundaries(self):
        line='밤 3.14도. “정말이야?” 다음 문장'
        self.assertEqual(rec.sentence_at(line,5)[1],'밤 3.14도.')
        self.assertEqual(rec.sentence_at(line,line.index('이야'))[1],'“정말이야?”')
        self.assertEqual(rec.sentence_at(line,len(line))[1],'다음 문장')
        self.assertEqual(rec.sentence_at('문장이 끝났다.  ',10)[1],'문장이 끝났다.')
        self.assertEqual(rec.sentence_at('  ',2)[1],'')
    def test_sentence_auto_apply(self):
        w=self.launch();w.addEp()
        line='🌙 밤이었다.  “그는 다시 한 번 더 고개를 아래로 숙였다.” 다음 문장.'
        w.editor.setPlainText(line);w.select(18,18)
        QTest.qWait(430)
        self.assertTrue(w.ideaNext.isVisible())
        self.assertEqual(w.editor.toPlainText(),line)
        self.assertIn('다시 고개',w.ideaView.toPlainText())
        w.ideaNext.click();self.assertIn('고개를 숙였다',w.ideaView.toPlainText())
        w.ideaApply.click()
        self.assertEqual(w.editor.toPlainText(),line.replace('아래로 ',''))
        w.editor.undo();self.assertEqual(w.editor.toPlainText(),line)
        w.ideaToggle.click();self.assertTrue(w.ideaPanel.isHidden())
        self.assertFalse(self.s.option('sentenceBar'))
    def test_sentence_safety(self):
        w=self.launch();w.addEp()
        raw='그는 긴장했다. 나는 슬펐다.'
        w.editor.setPlainText(raw);w.refreshIdea();w.select(11,11)
        w.applyIdea();self.assertEqual(raw,w.editor.toPlainText())
        w.select(0,4);w.refreshIdea();self.assertFalse(w.ideaApply.isEnabled())
        w.select(3,3);w.refreshIdea()
        ev=QInputMethodEvent('ㄱ',[]);root.sendEvent(w.editor,ev)
        w.applyIdea();self.assertEqual(raw,w.editor.toPlainText())
        root.sendEvent(w.editor,QInputMethodEvent())
        w.stage.setCurrentIndex(3);w.refreshIdea();w.applyIdea()
        self.assertFalse(w.ideaApply.isEnabled());self.assertEqual(raw,w.editor.toPlainText())
    def test_sentence_local(self):
        w=self.launch();w.addEp();w.editor.setPlainText('비가 내리고 있었다.')
        w.mode.setCurrentText(ai.PAID)
        w.settings.update(exe=__file__,model=__file__)
        with patch('writer_ai.paid') as paid,patch('writer_ai.local',return_value=[rec.Idea('내 PC AI','비가 내렸다.','속도감')]) as local,patch.object(w,'worker') as job:
            w.askIdea()
            run,finish=job.call_args.args
            result=run()
            self.assertEqual(local.call_args.args[1]['engine'],ai.LOCAL)
            self.assertNotIn('key',local.call_args.args[1])
            w.openEp(5);finish(result,'')
            self.assertNotIn('비가 내렸다.',w.ideaView.toPlainText())
            self.assertFalse(w.ideaBusy)
            paid.assert_not_called()
    def test_sentence_meaning(self):
        t='서윤은 오늘도 도착하지 않은 편지를 기다렸다.'
        data=['서윤은 오늘도 빈손으로 돌아온 우편배달부를 기다렸다.',
              '서윤은 오늘도 편지를 도착하지 않고 기다렸다.',
              '오늘도 서윤은 도착하지 않은 편지를 기다렸다.']
        choices=rec.read_ideas(json.dumps(dict(ideas=[dict(result=x) for x in data])),t)
        self.assertEqual([r.text for r in choices],data[2:])
        self.assertFalse(rec.suggestions('그는 안 슬펐다.'))
        self.assertFalse(rec.suggestions('그는 긴장했다고 했다.'))
        self.assertIn('동작',rec.guidance('나는 열쇠를','')[0])
    def test_compact_workspace(self):
        w=self.launch();w.resize(1030,670);QTest.qWait(60)
        self.assertEqual(w.size(),a.QSize(1030,670))
        self.assertLessEqual(w.toolbar.height(),48)
        self.assertLessEqual(w.chapters.sizeHintForRow(0),36)
        self.assertGreater(w.editor.viewport().height(),350)
        self.assertEqual(w.cardView.horizontalScrollBar().maximum(),0)
        self.assertIn('비축',w.chapters.item(3).toolTip())
        for i in [1,2,0,0]:
            w.tabBtns[i].click()
            root.processEvents()
            self.assertTrue(w.tabBtns[i].isChecked())
            self.assertEqual(w.tabs.currentIndex(),i)
            self.assertEqual(w.width(),1030)
        w.toggleLeft();w.toggleRight()
        self.assertFalse(self.s.option('rightOpen'))
        self.assertFalse(self.s.option('leftOpen'))
        w.previous()
        self.assertTrue(w.right.isVisible())
        self.assertEqual(w.tabs.currentIndex(),3)
        self.assertFalse(w.left.isVisible())
    def test_focus_workspace(self):
        w=self.launch();w.toggleLeft()
        before=w.editor.toPlainText()
        w.focusBtn.click()
        self.assertTrue(w.exitFocus.isVisible())
        self.assertTrue(w.toolbar.isHidden() and w.ideaPanel.isHidden())
        w.exitFocus.click()
        self.assertTrue(w.left.isHidden() and w.right.isVisible())
        self.assertTrue(w.toolbar.isVisible() and w.ideaPanel.isVisible())
        w.toggleRight();w.focusMode()
        w.showPanel(1)
        self.assertFalse(w.full)
        self.assertTrue(w.right.isVisible() and w.tabBtns[1].isChecked())
        self.assertEqual(before,w.editor.toPlainText())
    def test_theme_persistence(self):
        self.s.put('dark',True)
        w=self.launch();w.addEp()
        self.assertTrue(a.isDark())
        w.editor.insertPlainText('달빛')
        dark=w.editor.palette().base().color().lightness()
        w.themeBtn.click();root.processEvents()
        self.assertFalse(self.s.option('dark'))
        self.assertGreater(w.editor.palette().base().color().lightness(),dark)
        # Offscreen Qt can leave no active window after the preceding editor closes.
        # Shortcuts require the target window to be active, even with editor focus.
        w.focusMode();w.activateWindow();w.editor.setFocus()
        self.assertTrue(QTest.qWaitForWindowActive(w,1000))
        root.processEvents()
        QTest.keyClick(w.editor,Qt.Key_D,Qt.ControlModifier|Qt.ShiftModifier)
        self.assertTrue(self.s.option('dark'))
        self.assertEqual(w.editor.toPlainText(),'달빛')
        w.editor.undo()
        self.assertEqual(w.editor.toPlainText(),'')
        w.close();self.s=Library(self.tmp.name)
        w=self.launch();self.assertTrue(a.isDark())
        w.themeBtn.click()
    def test_writing_targets(self):
        w=self.launch();w.openEp(self.s.newbook('목표'))
        self.assertFalse(w.metrics['weekly'][0].isVisible())
        w.editor.insertPlainText('가 나\n다')
        def fill():
            d=root.activeModalWidget()
            if d is None:return
            try:
                for field in d.findChildren(a.QSpinBox):
                    field.setValue({'회차당 목표':3,'하루 목표':5,'주간 목표':12,'작품 전체':20}[field.accessibleName()])
                next(c for c in d.findChildren(a.QCheckBox) if c.text()=='공백 포함').click()
            except Exception:
                d.reject();return
            d.accept()
        a.QTimer.singleShot(30,fill)
        QTest.keyClick(w.editor,Qt.Key_G,Qt.ControlModifier)
        self.assertEqual(self.s.targets(w.bid),dict(daily=5,weekly=12,manuscript=20))
        def bars():return [w.metrics[k][2].value() for k in ('daily','weekly','manuscript')]
        self.assertEqual(bars(),[4,4,3])
        self.assertIn('목표 달성',w.goal.text())
        w.editor.undo();self.assertEqual(bars(),[0,0,0])
        w.editor.redo();self.assertEqual(bars(),[4,4,3])
        w.addEp();w.editor.insertPlainText('추가')
        self.assertEqual(bars(),[5,6,5])
        self.assertIn('달성',w.metrics['daily'][1].text())
        w.flush();self.assertEqual(bars(),[5,6,5])
        def cancel():
            d=root.activeModalWidget()
            d.findChild(a.QSpinBox).setValue(111);d.reject()
        a.QTimer.singleShot(20,cancel);w.goal.click()
        self.assertEqual(self.s.book(w.bid)['goal'],3)
        new=self.s.newbook('다른 작품')
        backup=Path(self.tmp.name)/'goals.sqlite3'
        self.s.backup(backup);restored=self.s.import_book(backup,w.bid)
        w.openEp(new);self.assertFalse(w.metrics['weekly'][0].isVisible())
        self.assertEqual(w.pace['daily'],0)
        w.openEp(restored);self.assertEqual(bars(),[5,6,5])
        self.assertTrue(w.metrics['weekly'][0].isVisible())
    def test_week_boundary(self):
        e=self.s.newbook('월요일');book=self.s.ep(e)['book']
        day=dt.date(2026,1,5)
        with self.s.db:
            self.s.db.executemany('insert into changes values(?,?,?)',
                [((day+dt.timedelta(days=i)).isoformat(),e,n) for i,n in [(-1,50),(0,20),(1,-3),(7,5)]])
        self.assertEqual(self.s.pace(book,day),dict(daily=20,weekly=20))
        self.assertEqual(self.s.pace(book,day+dt.timedelta(days=1)),dict(daily=-3,weekly=17))
        self.assertEqual(self.s.pace(book,day+dt.timedelta(days=7)),dict(daily=5,weekly=5))
    def test_long(self):
        b=self.s.ep(self.s.newbook('장편'))['book']
        passage=('서윤은 해온의 발걸음을 따라 걸었다. 하늘은 쾌청했다.\n\n'*200)[:5000]
        for i in range(300):z=self.s.newep(b,str(i),passage)
        self.s.card(b,dict(kind='인물',name='서윤'))
        w=self.launch();start=time.perf_counter();w.openEp(z);elapsed=time.perf_counter()-start
        start=time.perf_counter()
        for i in range(50):w.editor.insertPlainText('한')
        print('300 episodes x 5000, load %.3f seconds, insert %.2f ms/key'%(elapsed,(time.perf_counter()-start)*20))
        self.assertEqual(w.ep['pos'],301);self.assertEqual(w.before[6][1],300)
if __name__=='__main__':unittest.main(verbosity=2)
