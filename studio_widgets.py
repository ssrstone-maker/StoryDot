from ui import *
from forest import *
import studio_data as sd
from functools import partial

def reader(text='',height=120):
    w=area(text,height=height);w.setReadOnly(True);return w

def tick(text,checked=False):
    w=QCheckBox(text);w.setChecked(checked);return w

def number(low,high,value):
    w=QSpinBox();w.setObjectName('amount');w.setRange(low,high);w.setValue(value);w.setMinimumWidth(74);return w

def epPicker(eps,current=None,blank=False):
    w=combo([]);w.setMinimumWidth(130)
    if blank:w.addItem('미정',None)
    for r in eps:w.addItem(f"{r['pos']}화  {r['title'][:26]}",r['id'])
    w.setCurrentIndex(max(0,w.findData(current)));return w

def tableItem(ls,title,value,checked=False):
    row=item(ls,title.replace('\n',' ↵ '),value)
    row.setToolTip(Qt.convertFromPlainText(title) if hasattr(Qt,'convertFromPlainText') else html.escape(title))
    row.setCheckState(Qt.Checked if checked else Qt.Unchecked)
    return row

def checked(ls):
    return [ls.item(i).data(Qt.UserRole) for i in range(ls.count()) if ls.item(i).checkState()==Qt.Checked]

def selected(w):return w.editor.textCursor().selectedText().replace('\u2029','\n')
def mark(w):
    body=w.editor.toPlainText();c=w.editor.textCursor()
    return sd.anchor(body,index(body,c.selectionStart()),index(body,c.selectionEnd()))
def pick(w,title,choices):
    value,ok=QInputDialog.getItem(w,title,'선택',choices,0,False)
    return value if ok else None

def finish(d,*actions):
    d.layout().addLayout(box(*actions,1,btn('닫기',d.reject,role='outline')))
    return d.exec()

def readOnly(w):
    if w.readonly:msg(w,'발행한 원고입니다. 퇴고 상태에서 수정하세요.');return True
    return False

def showText(w,title,text):
    d,l=dialog(w,title,570,390);l.addWidget(reader(text))
    finish(d,btn('복사',lambda:QApplication.clipboard().setText(text),'page'))

def updateText(w,text):
    if readOnly(w):return
    c=w.editor.textCursor();c.beginEditBlock();c.select(QTextCursor.Document);c.insertText(text);c.endEditBlock()
    w.editor.setTextCursor(c);w.editor.setFocus();w.flush()

def compare(w,other,title='문단별 비교',apply=None):
    current=w.editor.toPlainText()
    edits=sd.blocks(current,other)
    if not edits:return msg(w,'본문이 같습니다.')
    d,l=dialog(w,title,830,585)
    l.addWidget(label('체크한 부분만 오른쪽 내용으로 교체합니다. 같은 문단이 반복될 때는 미리보기에서 위치를 확인하세요.','muted',True))
    ls=QListWidget();ls.setMaximumHeight(140);l.addWidget(ls)
    for n,(i,j,v) in enumerate(edits):
        tableItem(ls,f"{i+1}번째 줄부터    {j-i}줄 → {len(v)}줄     "+(' '.join(v)[:65] or '삭제'),n)
    a,b,out=reader(height=75),reader(height=75),reader(height=85)
    l.addLayout(box(col(label('현재 본문','section'),a),col(label('비교할 본문','section'),b)))
    l.addWidget(label('선택 결과 미리보기','section'));l.addWidget(out)
    controls=endrow(d,'선택 적용');ok=controls.itemAt(controls.count()-1).widget()
    def preview(*_):
        chosen=checked(ls);ok.setEnabled(bool(chosen) and not w.readonly)
        out.setPlainText(sd.combine(current,[edits[i] for i in chosen]))
        n=data(ls)
        if n is None:return
        i,j,chunk=edits[n]
        a.setPlainText('\n'.join(current.split('\n')[i:j]));b.setPlainText('\n'.join(chunk))
        pos=i+sum(len(edits[m][2])-edits[m][1]+edits[m][0] for m in chosen if m<n)
        c=out.textCursor();c.setPosition(max(0,out.document().findBlockByNumber(pos).position()));out.setTextCursor(c);out.centerCursor()
    ls.itemChanged.connect(preview);ls.currentRowChanged.connect(preview);ls.setCurrentRow(0)
    l.addLayout(controls)
    if d.exec() and checked(ls) and not w.readonly and current==w.editor.toPlainText():
        w.store.snap(w.eid,'문단 교체 직전')
        updateText(w,out.toPlainText())
        if apply:apply()

def safe(w,fn):
    try:return fn()
    except (OSError,ValueError,sqlite3.Error,KeyError,TypeError,zipfile.BadZipFile,ET.ParseError) as ex:
        msg(w,'작업을 완료하지 못했습니다.\n'+str(ex))

def recordsView(w,title,rows,detail,go=None,buttons=(),helptext=''):
    """Rows are (one-line title, stable record). Read the detail before jumping."""
    d,l=dialog(w,title,780,520)
    if helptext:l.addWidget(label(helptext,'muted',True))
    query=field('','목록에서 찾기');ls=QListWidget();body=reader()
    l.addWidget(query);l.addLayout(box((ls,5),(body,6),gap=12),1)
    def fill(*_):
        ls.clear()
        for name,r in rows:
            if query.text().casefold() in name.casefold():item(ls,name.replace('\n',' ')[:180],r)
        ls.setCurrentRow(0)
        if not ls.count():body.setPlainText('표시할 기록이 없습니다.')
    def click(fn):
        r=data(ls)
        if r is not None:d.done(1);safe(w,lambda:fn(r))
    def view(*_):
        if data(ls) is not None:body.setPlainText(detail(data(ls)))
    ls.currentRowChanged.connect(view);query.textChanged.connect(fill);fill()
    if go:ls.itemDoubleClicked.connect(lambda *_:click(go))
    actions=[btn(name,partial(click,fn),role='outline') for name,fn in buttons]
    if go:actions.append(btn('위치 열기',partial(click,go),role='primary'))
    finish(d,*actions)
