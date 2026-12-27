from test_forest import Suite as Base,root,a,k,QTest,patch,Qt
from forest import *
import unittest,tempfile
import library_ui

class StudioTests(unittest.TestCase):
    setUp=Base.setUp
    launch=Base.launch
    tearDown=Base.tearDown
    def test_recover(self):
        w=self.launch();w.addEp()
        w.title.setText('과거');w.ep['memo']='과거';w.editor.insertPlainText('A');w.manual()
        w.title.setText('현재');w.ep['memo']='현재';w.editor.setPlainText('B');w.flush()
        def pick():
            d=root.activeModalWidget();ls=d.findChild(a.QListWidget)
            for i in range(ls.count()):
                ls.setCurrentRow(i)
                if ls.currentItem().data(Qt.UserRole)['body']=='A':d.accept();return
            d.reject()
        with patch.object(library_ui,'ask',return_value=True):
            a.QTimer.singleShot(30,pick);w.history()
        self.assertEqual(w.editor.toPlainText(),'A')
        eid=w.eid;w.close();self.s=Library(self.tmp.name);w=self.launch()
        self.assertEqual([w.ep[x] for x in ('title','body','memo')],['과거','A','과거'])
        self.assertEqual(self.s.one("select body from history where ep=? and label='복원 직전'",eid)['body'],'B')
    def test_search_undo(self):
        w=self.launch();w.addEp();w.editor.insertPlainText('달이 밝다.')
        a.QTimer.singleShot(30,lambda:root.activeModalWidget().accept())
        w.searchWork('달이 밝다.')
        self.assertEqual(w.editor.textCursor().selectedText(),'달이 밝다.')
        w.editor.undo();self.assertEqual(w.editor.toPlainText(),'')
        w.editor.redo();self.assertEqual(w.editor.toPlainText(),'달이 밝다.')
    def test_name_tails(self):
        lookup=k.Names([dict(id=1,kind='인물',name='서윤',aliases='')])
        for tail in '은 에게서는 이었다 입니다 인데 이지만 이었어 이었습니다 밖에 이라서 이라고'.split():
            self.assertTrue(lookup.find('서윤'+tail+'.'),tail)
        for word in ('박서윤','서윤아파트','서윤역','서윤이야기'):
            self.assertFalse(lookup.find(word))
    def test_diff_and_anchors(self):
        import studio_data as sd
        for one,two in [('앞\n\n반복\n반복\n끝','반복\n앞\n\n끝\n'),('하나\n둘','하나둘'),('','시작\n끝'),('새\n원고','')]:
            self.assertEqual(sd.combine(one,sd.blocks(one,two)),two)
        mark=sd.anchor('앞 등장 끝',2,4)
        self.assertEqual(sd.locate('삽입 앞 등장 끝 등장',mark),5)
        self.assertIsNone(sd.locate('앞 등장 끝 앞 등장 끝',mark))
        self.assertIsNone(sd.locate('다른 내용',mark))
    def test_compare_and_undo(self):
        import studio_widgets as sw
        w=self.launch();w.addEp();w.editor.setPlainText('앞\n중간\n끝')
        def pick():
            d=root.activeModalWidget();ls=d.findChild(a.QListWidget)
            ls.item(0).setCheckState(Qt.Checked);ls.item(1).setCheckState(Qt.Unchecked);d.accept()
        a.QTimer.singleShot(25,pick)
        sw.compare(w,'처음\n중간\n마지막')
        self.assertEqual(w.editor.toPlainText(),'처음\n중간\n끝')
        w.editor.undo();self.assertEqual(w.editor.toPlainText(),'앞\n중간\n끝')
    def test_refs_and_tab(self):
        w=self.launch();w.addEp();w.editor.insertPlainText('초안');w.editor.selectAll()
        w.preview(1);w.pinPreview.setChecked(True);w.preview(2);w.refBack()
        self.assertEqual(w.refId,1);self.assertEqual(w.editor.textCursor().selectedText(),'초안')
        w.insertTemplate('“{선택}” {} / {}')
        self.assertEqual(w.editor.textCursor().selectedText(),'▢')
        w.editor.insertPlainText('하나');QTest.keyClick(w.editor,Qt.Key_Tab);w.editor.insertPlainText('둘')
        self.assertEqual(w.editor.toPlainText(),'“초안” 하나 / 둘')
        w.openEp(5);self.assertEqual(w.refId,1);self.assertEqual(w.pv.toPlainText(),self.s.ep(1)['body'])
    def test_batch_rollback(self):
        import studio_data as sd
        self.assertEqual(sd.inflect('하늘','으로 '),('으로','로',False))
        self.assertEqual(sd.inflect('미아','은 '),('은','는',False))
        s=self.s;e=s.newbook('실험');b=s.ep(e)['book'];s.save(e,'','서윤은','',0)
        c=s.card(b,dict(kind='인물',name='주인공',aliases='서윤'))
        with self.assertRaises(ValueError):s.batch(b,[(e,'서윤은','미아는'),(e,'어긋남','x')])
        self.assertEqual(s.ep(e)['body'],'서윤은')
        s.batch(b,[(e,'서윤은','미아는')],[(c,'서윤','미아','aliases')])
        self.assertEqual(s.cards(b)[0]['aliases'],'미아')
        s.undoBatch(b);self.assertEqual(s.ep(e)['body'],'서윤은');self.assertEqual(s.cards(b)[0]['aliases'],'서윤')
    def test_backup_and_remap(self):
        import studio_publish as pub
        s=self.s;b=1;folder=Path(self.tmp.name)
        s.config(b,'locked',True);s.config(b,'recentRefs',[2,4]);s.config(b,'schedule',{'reviewed':['1']})
        s.record(b,'사실',dict(name='비밀',learn=4,reveal=2,card=s.cards(b)[0]['id']),1)
        s.snap(5,'이전')
        with self.assertRaises(OSError):pub.backupCopy(s,folder/'missing',True)
        path=pub.backupCopy(s,folder,True)
        self.assertTrue((path.parent/'book-1.txt').exists())
        other=Library(folder/'새 환경')
        try:
            restored=other.import_book(path,b);new=other.ep(restored)['book'];eps=other.episodes(new)
            self.assertTrue(other.pref(new,'locked'));r=other.records(new,'사실')[0]
            self.assertEqual(r['learn'],eps[3]['id']);self.assertIn(r['card'],[x['id'] for x in other.cards(new)])
            self.assertEqual(other.pref(new,'recentRefs'),[eps[i]['id'] for i in (1,3)])
            self.assertEqual(other.pref(new,'schedule')['reviewed'],[str(eps[0]['id'])])
            self.assertEqual(other.ep(eps[4]['id'])['body'],s.ep(5)['body'])
            self.assertTrue(other.one('select id from history where ep=?',eps[4]['id']))
        finally:other.db.close()
    def test_knowledge_time_and_assets(self):
        import studio_data as sd
        f=dict(ep=1,who='서윤',learn=12,reveal=7);p={i:i for i in (1,7,12)}
        self.assertTrue(sd.visible(f,p,10,'독자'));self.assertFalse(sd.visible(f,p,10,'서윤'))
        self.assertTrue(sd.visible(f,p,12,'서윤'));self.assertFalse(sd.visible(f,p,12,'해온'))
        v=dict(who='해온',name='금화',amount=5,op='획득');key=('해온','금화')
        self.assertIsNone(sd.assets([v])[key]);self.assertEqual(sd.assets([dict(v,op='확정'),v,dict(v,op='소비')])[key],5)
        x=dict(when='1일',place='서재',who='해온')
        self.assertTrue(sd.clashes([x,dict(x,place='바다')]))
        self.assertFalse(sd.clashes([x,dict(x,place='바다',when='')]))
    def test_plan(self):
        import studio_data as sd
        episodes=[dict(state=x,pos=i+1) for i,x in enumerate(['발행','비축','초고','비축'])]
        day=sd.dt.date(2026,12,5)
        grid=list(sd.schedule(episodes,'0123456',{'2026-12-05':2,'2026-12-06':0},day,3))
        self.assertEqual([x[1] for x in grid],[2,0,1]);self.assertIn('확인',grid[0][2][1]);self.assertIn('확인',grid[2][2][0])
        self.assertEqual(episodes[1]['state'],'비축')
    def test_publish_checks(self):
        import studio_data as sd
        body='초안\u200b\n\n\n***\n\n▢'
        self.assertEqual(sd.clean(body),body);self.assertEqual(sd.clean(body,True,True),'초안\n\n***\n\n▢')
        self.assertEqual([i for i,x in sd.flags(body,'')],[0,5])
    def test_hwpx(self):
        import studio_data as sd,zipfile
        p=Path(self.tmp.name)/'외부.hwpx'
        with zipfile.ZipFile(p,'w') as z:
            for i in [10,2]:z.writestr(f'Contents/section{i}.xml',f'<s><p><run><t>본문{i}</t></run></p></s>')
        self.assertEqual(sd.read_hwpx(p),'본문2\n본문10')
    def test_mobile_review_privacy(self):
        import studio_publish as pub
        ep=dict(body='대사\n</script>',memo='비공개',title='<h1>',pos=3,shelf='독립 서재',book=1,id=3)
        page=pub.reviewPage(ep).decode()
        self.assertNotIn('비공개',page);self.assertIn('&lt;/script&gt;',page)
        packet=dict(revision=pub.reviewRevision(ep),notes=[[1,'수정 요망']])
        self.assertEqual(pub.mobileNotes(ep,packet)[0]['quote'],'</script>')
        with self.assertRaises(ValueError):pub.mobileNotes(dict(ep,body='수정'),packet)
    def test_conflict(self):
        from studio_publish import mergeVersions as merge
        self.assertEqual(merge('a\nb','A\nb','a\nB'),'A\nB')
        self.assertIsNone(merge('a','b','c'))
        self.assertEqual(merge('a','b','b'),'b')
    def test_block_paid(self):
        import writer_ai as ai
        w=self.launch();self.s.config(w.bid,'locked',True);w.aikey='dummy';w.mode.setCurrentText(ai.PAID)
        with patch('aid_ui.msg'),patch.object(w,'worker') as job:
            w.requestAI();job.assert_not_called()
        self.assertFalse(self.s.all('select * from charges'))
    def test_local_scope_and_history(self):
        import writer_ai as ai
        w=self.launch();self.s.config(w.bid,'keep',True);w.mode.setCurrentText(ai.OLLAMA)
        w.stageEvidence('설정 근거 질의',[dict(ep=1,text='직접 고른 문구')],'내 질문','독자')
        prompts=[]
        def confirm():
            d=root.activeModalWidget();prompts.append(d.findChild(a.QPlainTextEdit).toPlainText());d.accept()
        with patch.object(w,'worker',side_effect=lambda fn,done:done(dict(text='응답',quotes=[],unverified=0),None)):
            a.QTimer.singleShot(25,confirm);w.requestAI()
        self.assertIn('직접 고른 문구',prompts[0]);self.assertNotIn(w.ep['body'],prompts[0])
        self.assertEqual(self.s.records(w.bid,'AI 기록')[0]['body'],'응답')
    def test_forms_roundtrip(self):
        import studio_records as sr
        w=self.launch();sizes={}
        def fill():
            d=root.activeModalWidget()
            sizes[kind]=d.height()
            for x in d.findChildren(a.QLineEdit):
                if not x.objectName().startswith('qt_'):x.setText('입력')
            for x in d.findChildren(a.QPlainTextEdit):x.setPlainText('작업 내용')
            d.accept()
        for kind in sr.SCHEMAS:
            if kind=='AI 기록':continue
            a.QTimer.singleShot(20,fill)
            self.assertTrue(w.editRecord(kind))
            row=self.s.records(None if kind=='수첩' else w.bid,kind)[0]
            self.assertEqual(row['body'],'작업 내용')
            self.assertIn('작업 내용',sr.description(row,{5:5}))
            a.QTimer.singleShot(25,lambda:root.activeModalWidget().reject());w.board(kind)
        self.assertFalse(self.s.records(w.bid,'수첩'))
        self.assertLessEqual(max(sizes.values()),700,sizes)
    def test_stale_fact(self):
        import writer_ai as ai
        w=self.launch();w.mode.setCurrentText(ai.OLLAMA)
        record=dict(name='돌',state='확정',body='파랑',reveal=1)
        i=self.s.record(w.bid,'사실',record,1)
        w.stageEvidence('설정 근거 질의',[dict(ep=1,text='돌  파랑',fact=i)],'질문','독자')
        self.s.record(w.bid,'사실',dict(record,reveal=None),1,i)
        with patch('aid_ui.msg') as warning,patch.object(w,'worker') as job:
            w.requestAI();warning.assert_called_once();job.assert_not_called()
    def test_transfer_pair(self):
        import studio_publish as pub
        w=self.launch();w.addEp();w.editor.setPlainText('가\n나');w.flush();first=w.eid
        path=str(Path(self.tmp.name)/'교환.storydot')
        def run(n):
            a.QTimer.singleShot(20,lambda:root.activeModalWidget().done(n))
            with patch.object(pub.QFileDialog,'getSaveFileName',return_value=(path,'')),patch.object(pub.QFileDialog,'getOpenFileName',return_value=(path,'')),patch('studio_publish.ask',return_value=True),patch('studio_publish.msg') as m:
                w.transfer()
                return m
        run(2);w.addEp();run(1)
        self.assertEqual(w.editor.toPlainText(),'가\n나')
        self.assertIn('이미',run(1).call_args.args[1])
        w.editor.setPlainText('가\n둘');w.flush();run(2);w.openEp(first)
        w.editor.setPlainText('하나\n나');w.flush();run(1)
        self.assertEqual(w.editor.toPlainText(),'하나\n둘')
    def test_calendar_risk_and_session(self):
        w=self.launch()
        today=dt.date.today()
        slots={today.isoformat():50}
        self.s.config(w.bid,'schedule',dict(days=slots));w.stats()
        self.assertIn(f'{today.month}월 {today.day}일 부족',w.day.text())
        now=dt.datetime.now()
        w.sessionStarted=w.bid,w.eid,now-dt.timedelta(seconds=68)
        w.clockEnd=now-dt.timedelta(seconds=8)
        w.tickClock();self.assertFalse(w.timer.isActive());self.assertIsNone(w.clockEnd)
        self.assertEqual(self.s.records(w.bid,'집필 시간')[0]['seconds'],60)
    def test_search_ambiguous(self):
        cards=[dict(id=x,kind='인물',name='서윤',aliases='') for x in [1,2]]
        hits=k.Names(cards).find('서윤이었다.')
        self.assertTrue(all(hits[x][0][2] for x in (1,2)))
    def test_no_double_wrap(self):
        w=self.launch();w.addEp();w.editor.setPlainText('“좋아.”')
        w.editor.selectAll();w.insertTemplate('“{선택}”')
        self.assertEqual(w.editor.toPlainText(),'“좋아.”')
    def test_sample_dialog_navigation(self):
        w=self.launch();opened=[]
        def choose():
            d=root.activeModalWidget();q=d.findChild(a.QLineEdit);q.setText('게시 전 점검')
            a.QTimer.singleShot(60,close);d.accept()
        def close():
            d=root.activeModalWidget()
            if d:opened.append(d.windowTitle());d.reject()
        a.QTimer.singleShot(40,choose);w.toolbox()
        self.assertIn('게시 전 점검',opened[0])
