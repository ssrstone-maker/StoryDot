import unittest
from unittest.mock import patch
from pathlib import Path
import test_memo_proof
from test_forest import root,Qt
import app as a
from memo_organizer import proposals,short,existing_notes,revise_notes,SAVED

class Manage(unittest.TestCase):
    setUp=test_memo_proof.NoteProof.setUp
    launch=test_memo_proof.NoteProof.launch
    tearDown=test_memo_proof.NoteProof.tearDown
    runModal=test_memo_proof.NoteProof.runModal
    job='북부 항만에서 근무하는 운송팀 사원이며, 멀리서 도착한 운송장을 확인한다.'
    experience='나도 올해로 12년차여서 누구보다 빠르게 물건을 찾아낼 수 있었다.'
    intro='내 이름은 이가은. '
    def seed(self):
        self.text=self.intro+self.job+'\n'+self.experience
        self.s.save(5,'항구',self.text,'별도 메모',0)
        for sentence,folder in [(self.job,'기타'),(self.experience,'시간')]:
            self.s.card(1,dict(kind='메모',name=short(sentence),folder=folder,detail=sentence,quote=sentence,source=5,since=5,status='사용'))
        self.s.card(1,dict(kind='메모',name='작가가 직접 붙인 길고 중요한 제목은 보존해야 한다',folder='직접 분류',detail='회차 구성 메모',source=5))
        return self.s.cards(1)
    def test_profile_cues(self):
        cards=self.seed()
        result=proposals(self.text,cards)
        self.assertEqual([(r['name'],r['folder']) for r in result],[('이가은 설정','인물')])
        self.assertIn('[직업] '+self.job,result[0]['detail'])
        self.assertIn('[경력] '+self.experience,result[0]['detail'])
        for example in ['키는 170cm다.','예린은 27세다.','나는 은발에 검은 눈동자를 가졌다.','나는 약초상 길드 소속이다.','제 직업은 검사입니다.','캐릭터: 민하','과묵한 성격이다.']:
            self.assertEqual(proposals(example,[])[0]['folder'],'인물',example)
        for example in ['오늘 새벽에 만났다.','7년 전 여름이었다.','이 게임에서는 여러 캐릭터들을 조종할 수 있다.']:
            self.assertNotEqual(proposals(example,[])[0]['folder'],'인물',example)
        self.assertTrue(all(0<len(p['name'])<=14 for p in result))
    def test_group_profiles(self):
        facts=['내 이름은 윤하.','나는 연구원이다.','다들 나를 루나라고 부른다.',
               '나는 올해로 6년 차다.','나는 검은 눈동자를 가졌다.','나는 과묵하다.']
        result=proposals(' '.join(facts)+'\n죽었지만.',[])
        self.assertEqual([c['folder'] for c in result],['인물','사건'])
        self.assertEqual(result[0]['sources'],facts)
        for s in facts:self.assertIn(s,result[0]['detail'])
        self.assertNotIn('죽었지만.',result[0]['detail'])
    def test_multiple_characters(self):
        cards=[dict(kind='인물',id=1,name='서윤',aliases='유니'),dict(kind='인물',id=2,name='리아',aliases='리리')]
        rows=proposals('서윤은 과묵했다. 리아는 은발이다. 유니는 3년 차였다. 서윤은 웃었다. 리리는 교사였다. 서윤은 죽었다.',cards)
        self.assertEqual([c['folder'] for c in rows],['인물','인물','사건'])
        self.assertEqual(rows[0]['sources'],['서윤은 과묵했다.','유니는 3년 차였다.'])
        self.assertEqual(rows[1]['sources'],['리아는 은발이다.','리리는 교사였다.'])
        self.assertNotIn('서윤은 죽었다.',rows[0]['detail'])
        cards[1]['aliases']='유니'
        ambiguous=proposals('서윤은 과묵했다. 유니는 3년 차다.',cards)
        self.assertNotIn('유니',ambiguous[0]['detail'])
        pair=proposals('내 이름은 서아. 나는 교사다. 내 이름은 유빈. 나는 교사다.',[])
        self.assertEqual([c['name'] for c in pair],['서아 설정','유빈 설정'])
        self.assertTrue(all('나는 교사다.' in c['detail'] for c in pair))
    def test_merged_preview(self):
        w=self.launch()
        manuscript='내 이름은 한수빈. 북쪽 관측소에서 근무하고 있다. 그렇다. 사람들은 탐사대를 그렇게 부른다. 즉 별빛이라고 부르는 사람이다.\n\n작은 언덕이 보였다. 나도 올해로 5년차다.\n낡은 지도를 발견했다.'
        w.editor.setPlainText(manuscript)
        def preview(d):
            ls=d.findChild(a.QListWidget)
            self.assertEqual(ls.count(),2)
            self.assertIn('한수빈 설정',ls.item(0).text())
            text=next(x for x in d.findChildren(a.QPlainTextEdit) if x.accessibleName()=='메모 내용').toPlainText()
            for k in ['이름','직업','호칭','경력']:self.assertIn('['+k+']',text)
            root.processEvents()
            d.grab().save('cache/ui-profile-group.png')
            ls.item(1).setCheckState(Qt.Unchecked)
            next(b for b in d.findChildren(a.QPushButton) if b.text()=='1개 저장').click()
        self.runModal(w.organizeBtn,preview)
        notes=[c for c in w.cards if c['kind']=='메모' and c['name']=='한수빈 설정']
        self.assertEqual(len(notes),1)
        self.assertEqual(self.s.ep(w.eid)['body'],manuscript)
        self.assertEqual(notes[0]['quote'],'내 이름은 한수빈.')
    def test_saved_preview(self):
        before=self.seed()
        w=self.launch()
        def correct(d):
            d.findChild(a.QComboBox).setCurrentText(SAVED)
            ls=d.findChild(a.QListWidget)
            self.assertEqual(ls.count(),3)
            self.assertTrue(all(ls.item(i).checkState()==Qt.Unchecked for i in range(3)))
            self.assertTrue(next(x for x in d.findChildren(a.QPlainTextEdit) if x.accessibleName()=='메모 내용').isReadOnly())
            for i in range(2):ls.item(i).setCheckState(Qt.Checked)
            root.processEvents()
            d.grab().save('cache/ui-revise.png')
            next(b for b in d.findChildren(a.QPushButton) if b.text()=='2개 변경').click()
        self.runModal(w.organizeBtn,correct)
        self.assertEqual([c['name'] for c in w.cards[-3:-1]],['이가은의 직업','이가은의 경력'])
        self.assertEqual(w.cards[-1],before[-1])
        for key in ('id','detail','quote','source','since'):
            self.assertEqual([r[key] for r in before],[r[key] for r in w.cards])
        self.assertEqual(self.s.ep(5)['body'],self.text)
        w.resize(1030,670);root.processEvents();w.grab().save('cache/ui-notes.png')
    def test_conflict(self):
        cards=self.seed()
        rows=existing_notes(cards,5,self.text)
        self.s.card(1,dict(detail='다른 내용'),cards[-2]['id'])
        with self.assertRaises(ValueError):revise_notes(self.s,1,rows[:2])
        self.assertEqual(self.s.cards(1)[-3],cards[-3])
    def test_trash_ui(self):
        cards=self.seed()
        w=self.launch()
        def delete():
            return next(b for b in w.cardPane.findChildren(a.QPushButton) if b.isVisible() and b.text()=='삭제').click()
        with patch('library_ui.ask',return_value=False):delete()
        self.assertEqual(w.cards,cards)
        with patch('library_ui.ask',return_value=True):delete()
        self.assertEqual(len(w.cards),len(cards)-1)
        self.assertEqual(len(self.s.cards(1,True)),1)
        def restore(d):
            d.findChild(a.QComboBox).setCurrentText('삭제한 메모')
            ls=d.findChild(a.QListWidget)
            self.assertEqual(ls.count(),1)
            ls.setCurrentRow(0)
            next(b for b in d.findChildren(a.QPushButton) if b.text()=='복원').click()
            self.assertEqual(ls.count(),0)
        self.runModal(w.allToggle,restore)
        self.assertEqual(w.cards,cards)
        self.assertEqual(self.s.ep(5)['body'],self.text)
        self.assertEqual(self.s.ep(5)['memo'],'별도 메모')
    def test_trash_backup(self):
        cards=self.seed()
        self.assertFalse(self.s.moveMemo(1,cards[0]['id']))
        self.assertFalse(self.s.moveMemo(999,cards[-1]['id']))
        self.assertTrue(self.s.moveMemo(1,cards[-1]['id']))
        target=Path(self.tmp.name)/'test.zip'
        self.s.backup(target)
        b=self.s.ep(self.s.import_book(target,1))['book']
        self.assertEqual(len(self.s.cards(b)),len(cards)-1)
        old=self.s.cards(b,True)[0]
        self.assertEqual(old['detail'],cards[-1]['detail'])
        self.assertTrue(self.s.moveMemo(b,old['id'],True))
        self.assertEqual(len(self.s.cards(1,True)),1)
        self.assertEqual(len(self.s.cards(b)),len(cards))
