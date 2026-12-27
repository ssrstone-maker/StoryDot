"""Editable page views tested against a disposable library and the actual Qt editor."""
import unittest
import test_forest
from test_forest import QTest,root
from writing_view import *

class ViewTests(unittest.TestCase):
    setUp=test_forest.Suite.setUp
    launch=test_forest.Suite.launch
    tearDown=test_forest.Suite.tearDown
    def draft(self):
        w=self.launch()
        w.style=False
        text=''.join(f'{i}번째 문장에는 긴 쉼표가 있었다. 별빛이 걸린 창가에 멈춰 서서 숨을 골랐다.\n\n' for i in range(1,60))
        w.editor.setBody(text)
        w.editor.setFocus();QTest.qWait(40)
        return w,w.editor
    def test_default_width(self):
        w=self.launch()
        self.assertEqual(w.writingWidth,'기본')
        w.resize(1900,850);QTest.qWait(40)
        self.assertEqual(w.editor.width(),734)
        w.chooseWidth('자동');w.close();self.s=test_forest.Library(self.tmp.name)
        w=self.launch()
        self.assertEqual(w.writingWidth,'자동')
    def test_layout_does_not_edit(self):
        w,e=self.draft()
        old=e.toPlainText()
        e.insertPlainText('시작 🌙')
        w.flush()
        rev=self.s.ep(w.eid)['rev']
        events=[]
        e.textChanged.connect(lambda:events.append(True))
        for mode in [1,2,0,2,1,0]:
            w.choosePages(mode);w.resize(1150+mode*120,810);QTest.qWait(30)
            self.assertEqual(e.document().availableUndoSteps(),1)
            self.assertEqual(e.textCursor().position(),units('시작 🌙'))
        self.assertEqual(events,[])
        self.assertEqual(e.toPlainText(),'시작 🌙'+old)
        w.flush();self.assertEqual(rev,self.s.ep(w.eid)['rev'])
        e.undo();self.assertEqual(e.toPlainText(),old)
        e.redo();self.assertEqual(e.toPlainText(),'시작 🌙'+old)
    def test_trigger_and_turn(self):
        w,e=self.draft()
        QTest.keyClick(e,Qt.Key_F8)
        QTest.qWait(50)
        self.assertEqual(e.pages,1)
        self.assertFalse(e.verticalScrollBar().isVisible())
        QTest.keyClick(e,Qt.Key_PageDown)
        self.assertEqual(e.first,1)
        self.assertEqual(e.textCursor().position(),e.pageStart(1))
        QTest.keyClick(e,Qt.Key_PageUp)
        self.assertEqual(e.first,0)
        w.fillViewMenu()
        next(a for a in w.viewMenu.actions() if a.text().startswith('두 쪽 보기')).trigger()
        QTest.qWait(60)
        self.assertEqual(e.pages,2)
        self.assertTrue(w.pageNext.isEnabled())
        w.pageNext.click();self.assertEqual(e.first,2)
        w.pageBack.click();self.assertEqual(e.first,0)
        wheel=QWheelEvent(QPointF(20,40),QPointF(20,40),QPoint(),QPoint(0,-120),Qt.NoButton,Qt.NoModifier,Qt.ScrollUpdate,False)
        root.sendEvent(e.viewport(),wheel)
        self.assertEqual(e.first,2)
        e.moveCursor(QTextCursor.End);QTest.qWait(40)
        self.assertFalse(w.pageNext.isEnabled())
        self.assertLess(e.first,e.document().pageCount())
        self.assertTrue(e.viewport().rect().contains(e.visibleCaret().center()))
        QTest.keyClick(e,Qt.Key_F8)
        self.assertEqual(e.pages,0)
        QTest.qWait(40)
        self.assertTrue(e.verticalScrollBar().isVisible())
    def test_click_compose_select(self):
        w,e=self.draft();w.choosePages(2);QTest.qWait(40)
        start=e.pageStart(1);old=e.toPlainText()
        point=QPoint(e.pageWidth+e.gutter+e.inset+1,e.inset+8)
        QTest.mouseClick(e.viewport(),Qt.LeftButton,Qt.NoModifier,point)
        self.assertEqual(e.textCursor().position(),start)
        root.sendEvent(e,QInputMethodEvent('한',[]))
        self.assertTrue(e.composing)
        self.assertGreater(e.inputMethodQuery(Qt.ImCursorRectangle).x(),e.pageWidth)
        ev=QInputMethodEvent();ev.setCommitString('한글🌙');root.sendEvent(e,ev)
        self.assertEqual(e.toPlainText(),old[:start]+'한글🌙'+old[start:])
        self.assertFalse(e.composing)
        e.undo();self.assertEqual(e.toPlainText(),old)
        QTest.mouseClick(e.viewport(),Qt.LeftButton,Qt.NoModifier,QPoint(e.inset+1,e.inset+10))
        QTest.mouseClick(e.viewport(),Qt.LeftButton,Qt.ShiftModifier,point)
        self.assertEqual(e.textCursor().selectedText().replace('\u2029','\n'),old[:start])
        w.choosePages(1);w.choosePages(0)
        self.assertEqual(e.textCursor().selectionEnd(),start)
    def test_auto_turn_and_lock(self):
        w,e=self.draft();w.choosePages(2)
        e.setBody('');QTest.qWait(50)
        self.assertEqual(e.first,0)
        self.assertFalse(w.pageNext.isEnabled())
        for i in range(100):
            e.insertPlainText('안녕하세요 🌙\n')
            if e.first==2:break
        self.assertEqual(e.first,2)
        self.assertTrue(e.viewport().rect().contains(e.visibleCaret().center()))
        w.flush();body=e.toPlainText();self.assertEqual(self.s.ep(w.eid)['body'],body)
        w.stage.setCurrentIndex(3)
        e.turn(-1);QTest.keyClick(e,Qt.Key_A);self.assertEqual(e.toPlainText(),body)
        self.assertTrue(e.isReadOnly())
    def test_drive_controls_fit_and_remain_stable(self):
        from unittest.mock import patch
        w,e=self.draft();c=w.cloud;c.timer.stop()
        w.stage.setCurrentText('발행')
        c.a.cfg={'owner':'test'}
        c.s.link(w.bid,'test')
        before=e.toPlainText()
        def verify():
            c.paint();QTest.qWait(25)
            for b in (w.cloudBadge,w.cloudNow,w.viewBtn,w.episode):
                self.assertTrue(b.isVisible())
                self.assertGreaterEqual(b.width(),b.sizeHint().width(),(w.width(),w.uiPercent,b.text()))
                self.assertTrue(w.main.rect().contains(b.geometry()),b.text())
            self.assertFalse(w.cloudBadge.geometry().intersects(w.viewBtn.geometry()))
            self.assertFalse(w.cloudBadge.geometry().intersects(w.cloudNow.geometry()))
            self.assertLess(w.cloudNow.geometry().bottom(),w.title.geometry().top())
        for width,zoom,mode in ((1030,100,0),(1030,100,2),(1140,100,0),(1320,125,1),
                                (1030,150,2),(1536,150,2),(1920,150,0),(1320,100,0)):
            w.resize(width,810);w.chooseScale(zoom);w.choosePages(mode)
            c.last_ok.clear();c.phase[w.bid]='대기';verify()
            y=e.y()
            c.last_ok[w.bid]='18:08:59'
            for phase in ('확인','전송 대기','동기화 중'):
                c.phase[w.bid]=phase;verify()
                self.assertIn(phase,w.cloudBadge.text())
                self.assertIn('18:08:59',w.cloudBadge.text())
                self.assertEqual(e.y(),y,(width,zoom,mode,phase))
        self.assertEqual(w.writingHeader.direction(),QBoxLayout.LeftToRight)
        w.resize(1030,710)
        c.phase[w.bid]='로그인 확인';c.issues[w.bid]=[(w.eid,[])]
        verify();self.assertIn('충돌',w.cloudBadge.text())
        self.assertEqual(e.toPlainText(),before)
        with patch.object(c,'syncNow') as sync:
            w.cloudNow.click();sync.assert_called_once_with()

    def test_scale_and_persistence(self):
        w,e=self.draft()
        w.resize(2170,980);QTest.qWait(70)
        default=e.width();w.chooseWidth('창에 맞춤');QTest.qWait(40)
        self.assertGreater(e.width(),default)
        w.chooseWidth('기본');QTest.qWait(40);self.assertEqual(e.width(),734)
        w.choosePages(2)
        # Closing the previous offscreen window can leave Qt without a shortcut target.
        w.activateWindow();e.setFocus()
        self.assertTrue(QTest.qWaitForWindowActive(w,1000))
        self.assertTrue(e.hasFocus())
        QTest.keyClick(e,Qt.Key_Equal,Qt.ControlModifier)
        self.assertEqual(w.uiPercent,110)
        QTest.keyClick(e,Qt.Key_0,Qt.ControlModifier)
        self.assertEqual(w.uiPercent,100)
        w.chooseScale(125);QTest.qWait(80)
        self.assertEqual(e.font().pixelSize(),21)
        self.assertGreater(w.viewBtn.font().pixelSize(),12)
        w.switchTheme();QTest.qWait(40)
        self.assertGreater(w.viewBtn.font().pixelSize(),12)
        w.resize(1610,915);w.chooseWidth('창에 맞춤');QTest.qWait(110)
        w.grab().save('cache/ui-book-dark.png')
        w.switchTheme()
        w.close();self.s=test_forest.Library(self.tmp.name)
        w=self.launch()
        self.assertEqual((w.editor.pages,w.uiPercent,w.writingWidth),(2,125,'창에 맞춤'))
    def test_wrap_and_resize(self):
        w,e=self.draft();w.choosePages(2)
        e.setBody('긴 문장을 이어 가며, 안녕 🌙 한국어와 영어를 함께 쓴다. '*110)
        for width,height in [(1030,670),(1540,900),(1980,1000)]:
            w.resize(width,height);QTest.qWait(60)
            self.assertEqual(e.document().pageSize(),QSizeF(e.sheetWidth,e.sheetHeight))
            prev=-1
            for page in range(e.document().pageCount()):
                pos=e.pageStart(page)
                self.assertGreater(pos,prev);prev=pos
                c=e.textCursor();c.setPosition(pos);e.setTextCursor(c)
                self.assertEqual(e.first,page//2*2)
                self.assertEqual(e.cursorForPosition(e.visibleCaret().center()).position(),pos)
    def test_preview(self):
        w,e=self.draft();w.choosePages(2)
        w.resize(1670,930);w.chooseWidth('창에 맞춤');QTest.qWait(150)
        w.grab().save('cache/ui-spread.png')
        w.choosePages(1);QTest.qWait(80)
        w.grab().save('cache/ui-page.png')
        w.chooseWindow('1280 × 720');QTest.qWait(50)
        self.assertLessEqual(w.size().width(),1280)
        for pct in SCALES:
            w.chooseScale(pct);QTest.qWait(40)
            self.assertTrue(w.viewBtn.isVisible())
            for group in [w.brandPane,w.actionPane,w.tools]:
                self.assertGreaterEqual(group.width(),group.minimumSizeHint().width())
            self.assertTrue(e.viewport().rect().contains(e.visibleCaret().center()))
        w.chooseScale(100)
    def test_proof_across_spread(self):
        w,e=self.draft()
        text='🌙 긴 문장이다.\n'*36+'할수있다. 안녕하새요.'
        e.setBody(text);w.refresh();w.choosePages(2)
        w.tabs.setCurrentIndex(1);QTest.qWait(80)
        changes=[h for h in w.hints if h.actionable]
        self.assertEqual(len(changes),2)
        w.select(changes[0].start,changes[0].end)
        self.assertTrue(e.viewport().rect().contains(e.visibleCaret().center()))
        w.applyHint(changes[0]);QTest.qWait(40)
        self.assertEqual(e.toPlainText(),text.replace('할수있','할 수 있'))
        self.assertEqual(len(w.proofRows),1)
        e.undo();w.flush();self.assertEqual(self.s.ep(w.eid)['body'],text)
    def test_view_scale_menu(self):
        w,e=self.draft()
        w.resize(1030,670)
        w.fillViewMenu()
        w.viewMenu.popup(QPoint(0,0));QTest.qWait(30)
        w.viewMenu.grab().save('cache/ui-viewmenu.png');w.viewMenu.close()
        for pct in SCALES:
            w.chooseScale(pct);QTest.qWait(35)
            for group in [w.brandPane,w.actionPane,w.tools]:
                self.assertGreaterEqual(group.width(),group.minimumSizeHint().width())
        w.chooseScale(100)
        wheel=QWheelEvent(QPointF(20,40),QPointF(20,40),QPoint(),QPoint(0,120),Qt.NoButton,Qt.ControlModifier,Qt.ScrollUpdate,False)
        root.sendEvent(e.viewport(),wheel)
        self.assertEqual(w.uiPercent,110)
        w.chooseScale(100)
