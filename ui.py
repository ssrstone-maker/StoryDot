import sys,os,html
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *
from PySide6.QtSvg import QSvgRenderer
from forest import VERSION
PATHS={
'sync':'M20 10A8.2 8.2 0 0 0 6 6L3 9M3 4V9H8M4 14A8.2 8.2 0 0 0 18 18L21 15M21 20V15H16',
'moon':'M20.5 14.3A9 9 0 0 1 9.7 3.5A8.8 8.8 0 1 0 20.5 14.3Z',
'sun':'M17 12A5 5 0 1 1 7 12A5 5 0 1 1 17 12M12 1V3M12 21V23M1 12H3M21 12H23M4 4L5.5 5.5M18.5 18.5L20 20M4 20L5.5 18.5M18.5 5.5L20 4',
'target':'M21 12A9 9 0 1 1 12 3M17 12A5 5 0 1 1 12 7M12 12L21 3M17 3V7H21',
'leftpanel':'M3 4H21V20H3ZM9 4V20','rightpanel':'M3 4H21V20H3ZM15 4V20',
'editline':'M5 15L4 19L8 18L20 6L17 3ZM14 6L17 9M12 20H21',
'leaf':'M5 19C4 9 8 5 21 3C20 12 16 19 5 19ZM3 21L14 10',
'box':'M3 7L12 2L21 7V17L12 22L3 17ZM3 7L12 12L21 7M12 12V22M7.5 4.5L16.5 9.5',
'sliders':'M4 8H11M17 8H20M4 16H7M13 16H20M11 8A3 3 0 1 0 17 8A3 3 0 1 0 11 8M7 16A3 3 0 1 0 13 16A3 3 0 1 0 7 16',
'undoText':'M3 7H21M3 12H17M3 17H13','memo':'M4 3H20V15L14 21H4ZM14 21V15H20M8 8H16M8 12H12',
'book':'M12 6Q7 3 2 5V19Q7 17 12 20Q17 17 22 19V5Q17 3 12 6V20',
'plus':'M12 5V19M5 12H19','search':'M17 17L22 22 M18 10.5A7.5 7.5 0 1 1 3 10.5A7.5 7.5 0 1 1 18 10.5',
'down':'M6 9L12 15L18 9','right':'M9 6L15 12L9 18','back':'M19 12H4L11 5M4 12L11 19',
'undo':'M4 5V11H10M4 11C11 1 23 10 18 17Q15 21 9 19','redo':'M20 5V11H14M20 11C13 1 1 10 6 17Q9 21 15 19',
'split':'M3 4H21V20H3ZM12 4V20','check':'M4 12L9 17L20 6',
'clock':'M3 11A9 9 0 1 1 5 18M3 5V11H9M12 7V12L15 14',
'export':'M12 3V16M7 11L12 16L17 11M4 16V21H20V16','focus':'M3 9V4H9M15 4H21V9M21 15V20H15M9 20H3V15',
'pen':'M4 16L16 4Q20 1 21 7L9 19L3 21ZM14 6L19 11',
'more':'M4 12H5M11.5 12H12.5M19 12H20','page':'M5 3H14L19 8V21H5ZM14 3V8H19M9 12H15M9 16H14',
'person':'M16 8A4 4 0 1 1 8 8A4 4 0 1 1 16 8M4 21C4 12 20 12 20 21',
'pin':'M8 3H16L15 10L19 15H5L9 10ZM12 15V22','star':'M10 4Q10 12 2 13Q10 14 10 22Q11 14 18 13Q11 12 10 4M19 2V8M16 5H22',
'settings':'M3 7H8M12 7H21M3 17H13M17 17H21M12 7A2 2 0 1 1 8 7A2 2 0 1 1 12 7M17 17A2 2 0 1 1 13 17A2 2 0 1 1 17 17',
'flag':'M5 22V4C10 0 14 8 20 4V15C13 19 11 11 5 15',
'copy':'M8 8H20V21H8ZM4 16V3H16','close':'M6 6L18 18M6 18L18 6',
'folder':'M2 5H10L12 8H22V20H2Z','list':'M4 6H5M9 6H21M4 12H5M9 12H21M4 18H5M9 18H21',
'mark':'M6 3H18V21L12 17L6 21Z'}
PATHS['locate']='M20 10C20 15 12 22 12 22S4 15 4 10A8 8 0 0 1 20 10ZM15 10A3 3 0 1 1 9 10A3 3 0 1 1 15 10'
def svg(s,size):
    pm=QPixmap(size*2,size*2);pm.fill(Qt.transparent)
    r=QSvgRenderer(s.encode());p=QPainter(pm);r.render(p);p.end();pm.setDevicePixelRatio(2);return pm
INK='#585651'
RUST='#ae462d'
def isDark():
    return bool(QApplication.instance().property('night'))
def tone(day,night):
    return night if isDark() else day
def ico(key,size=16,color=INK):
    if isDark():
        color={INK:'#cdc9c1',RUST:'#ffa880','#ffffff':'#282422','#96948e':'#aba69c',
               '#477382':'#8cc2d6','#b45833':'#f6a47e','#728154':'#b4ce8b',
               '#846793':'#c5a3dc','#877244':'#e7bf84','#506b9b':'#99bde9',
               '#89847b':'#aba89f'}.get(color,color)
    if key=='logo':
        return svg('<svg viewBox="0 0 32 32" xmlns="http://www.w3.org/2000/svg"><path d="M1 30L6 10L20 3L28 11L21 25L3 31L13 20A3.7 3.7 0 1 0 11.5 18.5Z" fill="#262420"/><circle cx="26" cy="26" r="4.4" fill="#de5936"/></svg>'.replace('#262420',tone('#262420','#ede9e2')),size)
    return svg(f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="{PATHS[key]}" fill="none" stroke="{color}" stroke-width="{3 if key=="more" else 1.65}" stroke-linecap="round" stroke-linejoin="round"/></svg>',size)
def bookCover(scale=2):
    # A small clothbound spine and an original moonlit seascape.
    pm=QPixmap(38*scale,50*scale);pm.fill(Qt.transparent)
    s="""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 38 50">
    <defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
    <stop stop-color="#242938"/><stop offset="1" stop-color="#827484"/></linearGradient></defs>
    <rect width="38" height="50" fill="url(#sky)" rx="2"/>
    <circle cx="24" cy="17" r="8.8" fill="#ffd0a4"/>
    <path d="M0 24L7 21L13 24L20 20L28 25L38 19V49H0" fill="#565568"/>
    <path d="M0 24L13 29L28 24L38 26V49H0" fill="#33374a"/>
    <path d="M0 31L17 29L31 32L38 30V49H0" fill="#222638"/>
    <path d="M20 28H28L21 30H26L19 33H25L20 36L23 37L15 40L21 37L17 36L22 34H16L23 31H18L25 29Z" fill="#eeb78d"/>
    <path d="M6 47H37" stroke="#aaa59d"/><path d="M3 0V50" stroke="#ffffff" opacity=".25"/>
    <circle cx="11" cy="10" r=".8" fill="white"/><circle cx="32" cy="5" r=".6" fill="white"/></svg>"""
    p=QPainter(pm);QSvgRenderer(s.encode()).render(p);p.end();pm.setDevicePixelRatio(scale)
    return pm
def label(s='',role='',wrap=False):
    l=QLabel(s);l.setTextFormat(Qt.PlainText);l.setWordWrap(wrap);l.setObjectName(role);return l
def proofWord(word):
    if word and not word.strip():return f'공백 {len(word)}칸'
    return word

def proofMarkup(word):
    import regex
    # Qt's rich text label clips long, unbroken tokens. Add wrap opportunities
    # only to the preview, never to the underlying edit or its cursor offsets.
    def formatRun(m):
        chars=regex.findall(r'\X',m[0])
        return html.escape('\u200b'.join(chars) if len(chars)>=9 else m[0])
    return regex.sub(r'\S+',formatRun,proofWord(word)).replace('\n','<br>')

class ProofPair(QLabel):
    """Show the actual edit, including invisible changes, without interpreting manuscript markup."""
    locate=Signal()
    def __init__(self,h):
        super().__init__()
        self.setObjectName('proofPair')
        self.setWordWrap(True)
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.setTextFormat(Qt.RichText)
        self.setCursor(Qt.PointingHandCursor)
        self.original=proofMarkup(h.raw if h.actionable else h.kind)
        self.suggestion=proofMarkup(h.fix) if h.actionable else ''
        self.words=(proofWord(h.raw),proofWord(h.fix))
        self.setAccessibleName(self.words[0]+'에서 '+self.words[1]+' 제안' if h.actionable else h.kind)
        self.updatePair()
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.locate.emit();event.accept()
        else:super().mouseReleaseEvent(event)
    def updatePair(self):
        if not self.suggestion:
            self.setText('<b>'+self.original+'</b>');return
        arrow=tone('#86847e','#a6a5a0')
        fix=tone('#116952','#84dbc0')
        bold=QFont(self.font());bold.setBold(True)
        needed=self.fontMetrics().horizontalAdvance(self.words[0]+'  →  ')+QFontMetrics(bold).horizontalAdvance(self.words[1])
        gap='<br>' if needed>self.width() else '&nbsp; '
        self.setText(f'{self.original}{gap}<span style="color:{arrow}">→</span>&nbsp; <b style="color:{fix}">{self.suggestion}</b>')
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if event.size().width()!=event.oldSize().width():self.updatePair()
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.StyleChange and hasattr(self,'original'):self.updatePair()
def iconlabel(key,n=16,color=INK):
    l=label();l.iconSpec=(key,n,color);l.setPixmap(ico(*l.iconSpec));return l
def btn(t='',fn=None,key=None,role='flat',tip=None):
    b=QPushButton(t);b.setObjectName(role);b.setCursor(Qt.PointingHandCursor);b.setAutoDefault(False)
    if fn:b.clicked.connect(lambda checked=False:fn())
    if key:
        b.iconSpec=(key,17 if role=='sync' else 15,'#ffffff' if role in ('primary','sync') else INK)
        b.setIcon(QIcon(ico(*b.iconSpec)));b.setIconSize(QSize(b.iconSpec[1],b.iconSpec[1]))
    if tip:b.setToolTip(tip);b.setAccessibleName(tip)
    if not t:b.setFixedWidth(27)
    return b
def frame(name=''):
    f=QFrame();f.setObjectName(name);return f
def box(*items,v=False,pad=0,gap=6):
    l=QVBoxLayout() if v else QHBoxLayout();l.setSpacing(gap)
    l.setContentsMargins(*((pad,)*4 if isinstance(pad,int) else pad))
    for w in items:
        if isinstance(w,QLayout):l.addLayout(w)
        elif isinstance(w,int):l.addStretch(w)
        elif type(w)==tuple:l.addWidget(*w)
        else:l.addWidget(w)
    return l
def col(*items,**kw):return box(*items,v=True,**kw)
def panel(layout,name=''):
    p=frame(name);p.setLayout(layout);return p
def sep(v=False):
    s=frame('line')
    if v:s.setFixedSize(1,20)
    else:s.setFixedHeight(1)
    return s
def clear(layout):
    while layout.count():
        w=layout.takeAt(0)
        if w.widget():w.widget().hide();w.widget().deleteLater()
        elif w.layout():clear(w.layout())
def combo(items,index=0):
    b=QComboBox();b.addItems(items);b.setCurrentIndex(index);b.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon);b.setMinimumContentsLength(3);return b
def scroll():
    a=QScrollArea();a.setWidgetResizable(True);a.setFrameShape(QFrame.NoFrame);a.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    layout=col(gap=0,pad=(16,0,16,14));layout.setAlignment(Qt.AlignTop)
    a.setWidget(panel(layout,'side'));return a,layout
def msg(w,text,title='스토리닷'):QMessageBox.information(w,title,text)
def ask(w,text):return QMessageBox.question(w,'스토리닷',text,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes
def field(value='',hint=''):
    w=QLineEdit(value);w.setPlaceholderText(hint);w.setClearButtonEnabled(True);return w
def area(value='',hint='',height=95):
    w=QPlainTextEdit(value);w.setPlaceholderText(hint);w.setMinimumHeight(height);return w
def dialog(w,title,width=510,height=0,*,reusable=False):
    d=QDialog(w);d.setWindowTitle(title);d.setMinimumWidth(width)
    # Allow the caller to read fields immediately after exec() returns.
    # Reusable editors own their lifetime across input validation retries.
    if not reusable:d.finished.connect(d.deleteLater)
    if height:d.resize(width,height)
    d.setLayout(col(label(title,'heading'),gap=11,pad=20));return d,d.layout()
def endrow(d,ok='저장',*extra):
    return box(*extra,1,btn('취소',d.reject,role='outline'),btn(ok,d.accept,role='primary'))
def choose(b,val):
    i=b.findText(val);b.setCurrentIndex(i if i>=0 else 0)
def item(lst,text,data):
    i=QListWidgetItem(text);i.setData(Qt.UserRole,data);lst.addItem(i);return i
def data(lst):return lst.currentItem().data(Qt.UserRole) if lst.currentItem() else None
def shortcut(w,keys,fn):
    s=QShortcut(QKeySequence(keys),w);s.activated.connect(fn);return s
def units(s):return len(s.encode('utf-16-le'))//2
def index(s,n):return len(s.encode('utf-16-le')[:2*n].decode('utf-16-le','ignore'))
def cursor(w,i,j):
    s=w.toPlainText()
    c=w.textCursor();c.setPosition(units(s[:i]));c.setPosition(units(s[:j]),QTextCursor.KeepAnchor);return c
def font(name,size,b=False):
    f=QFont(name);f.setPixelSize(size);f.setBold(b);return f

def displayScale():
    return (QApplication.instance().property('viewPercent') or 100)/100
class ChapterPaint(QStyledItemDelegate):
    def sizeHint(self,o,i):return QSize(110,round(35*displayScale()))
    def paint(self,p,o,i):
        p.save()
        r=o.rect.adjusted(0,1,0,-1)
        on=bool(o.state & QStyle.State_Selected)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if on or o.state & QStyle.State_MouseOver:
            p.setBrush(QColor(tone('#f2e5dc','#49332b') if on else tone('#edece9','#303033')))
            p.drawRoundedRect(r,5,5)
        num,title,state,count=i.data(Qt.UserRole+1)
        p.setPen(QColor(tone(RUST,'#ffad87') if on else tone('#827f7a','#a29f99')))
        p.setFont(font('Segoe UI',round(12*displayScale()),on))
        number=f'{num:02d}'
        indent=max(32,p.fontMetrics().horizontalAdvance(number)+19)
        align=Qt.AlignLeft|Qt.AlignVCenter
        p.drawText(r.adjusted(9,0,0,0),align,number)
        p.setFont(font(QApplication.font().family(),round(13*displayScale()),on))
        p.setPen(QColor(tone('#913821','#ffc3a2') if on else tone('#393733','#dbd8d2')))
        bounds=r.adjusted(indent,0,-21,0)
        p.drawText(bounds,align,p.fontMetrics().elidedText(title or '제목 없음',Qt.ElideRight,bounds.width()))
        status={'초고':'#d37d40','퇴고':'#8975b4','비축':'#4c9290','발행':'#96948e'}[state]
        cx,cy=r.right()-11,r.center().y()
        if state=='발행':
            p.drawPixmap(cx-6,cy-6,ico('check',12,status))
        else:
            p.setBrush(QColor(status).lighter(125 if isDark() else 100));p.setPen(Qt.NoPen)
            p.drawEllipse(QPoint(cx,cy),3,3)
        p.restore()

class Paper(QTextEdit):
    changed=Signal()
    def __init__(self):
        super().__init__();self.setObjectName('paper');self.setAcceptRichText(False)
        self.setFrameShape(QFrame.NoFrame);self.document().setDocumentMargin(1)
        self.composing=False;self.replaceRule=None
    def inputMethodEvent(self,e):
        self.composing=True
        super().inputMethodEvent(e)
        self.composing=bool(e.preeditString())
        if not self.composing:self.changed.emit()
    def keyPressEvent(self,e):
        if not self.composing and e.key()==Qt.Key_Tab and not e.modifiers() and getattr(self,'placeholderTab',None) and self.placeholderTab():return
        if not self.composing and not self.isReadOnly() and self.replaceRule and e.key() in (Qt.Key_Space,Qt.Key_Return,Qt.Key_Enter) and not self.textCursor().hasSelection():
            c=self.textCursor();r=self.replaceRule(c.block().text()[:index(c.block().text(),c.positionInBlock())])
            if r:
                c.beginEditBlock();c.setPosition(c.position()-units(r[0]),QTextCursor.KeepAnchor);c.insertText(r[1]);self.setTextCursor(c)
                super().keyPressEvent(e);c.endEditBlock();return
        super().keyPressEvent(e)
    def setBody(self,t,pos=0):
        self.setPlainText(t)
        self.document().setUndoRedoEnabled(False)
        c=self.textCursor();c.select(QTextCursor.Document)
        fmt=QTextBlockFormat();fmt.setLineHeight(140,QTextBlockFormat.ProportionalHeight.value);c.setBlockFormat(fmt)
        c.setPosition(min(pos,self.document().characterCount()-1));self.setTextCursor(c)
        self.document().setUndoRedoEnabled(True);self.ensureCursorVisible()

STYLE="""
QWidget {color:#2c2b29;font-family:"Noto Sans KR","Malgun Gothic";font-size:13px}
QMainWindow,QDialog,QFrame#main,QFrame#top,QFrame#foot,QMessageBox,QFrame#tool{background:#fff}
QFrame#side,QFrame#right,QScrollArea{background:#fbfaf8}
QFrame#left,QListWidget#chapters,QFrame#bg{background:#f6f5f2}
QFrame#left{border-right:1px solid #e7e5df}
QFrame#right{border-left:1px solid #e7e5df}
QFrame#card{background:transparent;border-bottom:1px solid #e8e6e1}
QFrame#line{background:#e8e6e1}
QLabel{background:transparent}
QLabel#brand{font-size:16px;font-weight:700;color:#24211e}
QLabel#heading{font-size:17px;font-weight:bold}
QLabel#bold{font-size:13px;font-weight:bold}
QLabel#muted,QLabel#hint{font-size:12px;color:#74716a}
QLabel#section{font-size:12px;color:#706e68;font-weight:600}
QLabel#detail{font-size:13px;color:#48453f}
QLabel#accent{font-size:12px;font-weight:600;color:#a54026}
QLabel#badge{color:#486b74;font-size:11px;font-weight:500}
QLabel#proofPair{color:#42403c;font-size:15px}
QLabel#proofSummary{color:#585550;font-size:12px;font-weight:600}
QPushButton#proofMinor{color:#635f59;font-size:12px;font-weight:400;padding:3px 3px}
QPushButton#proofMinor:hover{color:#25231f;background:#ebe9e4}
QPushButton#proofLocate{color:#746f68;font-size:11px;font-weight:400;padding:2px 3px}
QPushButton#proofLocate:hover{background:#ebe9e4;color:#25231f}
QPushButton#proofApply{color:#105e49;background:#e0f1ea;font-size:12px;font-weight:600;border-radius:5px;padding:4px 10px}
QPushButton#proofApply:hover{color:#fff;background:#176c55}
QPushButton#proofApply:pressed{background:#0f503e;color:#fff}
QPushButton#proofApply:disabled{color:#817f7b;background:#ecebe7}
QLabel#cloudOn,QLabel#cloudHold{font-size:12px;font-weight:600;border-radius:12px;padding:0 9px}
QLabel#cloudOn{background:#e1f4ed;color:#10634d}
QLabel#cloudHold{background:#fff0d7;color:#854407}
QLabel#amber{color:#aa562b;font-size:11px;font-weight:500}
QLabel#num{font-size:18px;color:#a54026;font-weight:700}
QPushButton{border:none;background:transparent;color:#4c4944;border-radius:4px;padding:4px 7px;min-height:18px;font-size:12px;font-weight:500}
QPushButton:hover{background:#eeede9;color:#211f1c}
QPushButton:checked{background:#f6eae2;color:#9b4129}
QPushButton:pressed{background:#e6e2dc}
QPushButton#outline{border:1px solid #dedbd6;background:#fff}
QPushButton#outline:hover{background:#f3f1ed}
QPushButton#primary{background:#302f2c;color:white;padding:5px 11px}
QPushButton#primary:hover{background:#514c44}
QPushButton#create{background:#a64024;color:white;font-weight:600;padding:7px 12px;border-radius:6px;min-height:20px}
QPushButton#create:hover{background:#8c331d}
QPushButton#create:disabled{background:#e9e5df;color:#817b73}
QPushButton#sync{background:#12664f;color:white;font-size:13px;font-weight:700;border-radius:7px;padding:6px 12px;min-height:20px}
QPushButton#sync:hover{background:#0b523f;color:white}
QPushButton#sync:pressed{background:#083d31}
QPushButton#sync:disabled{background:#dcebe6;color:#335e51}
QPushButton#link{color:#9d4228;padding:2px 4px;font-size:12px}
QPushButton#ref{color:#68655d;padding:1px 2px;font-size:11px}
QPushButton#ref:hover{color:#983e26;background:#f2ebe5}
QPushButton#tab{border-radius:0;border-bottom:2px solid transparent;color:#736f67;padding:9px 3px;font-size:13px}
QPushButton#tab:checked{color:#2b2823;border-bottom:2px solid #c55532;background:transparent;font-weight:bold}
QPushButton#book{font-size:13px;font-weight:bold;color:#24211e;text-align:left;padding:1px 0}
QPushButton:disabled,QPushButton#primary:disabled{color:#a4a29d;background:#f1efec}
QPushButton::menu-indicator{image:none}
QPushButton:focus{border:1px solid #c4a08d}
QComboBox,QLineEdit,QPlainTextEdit,QListWidget,QSpinBox,QDoubleSpinBox,QTextBrowser{background:white;border:1px solid #dedcd6;border-radius:4px;padding:4px 6px;selection-background-color:#f1d7c3;selection-color:#24211e}
QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox{min-height:19px}
QLineEdit:focus,QPlainTextEdit:focus{border-color:#bc8069}
QFrame#tool QComboBox,QFrame#tool QSpinBox,QComboBox#stage{border:1px solid transparent;padding:2px 5px;background:transparent;font-size:12px;color:#54514c}
QFrame#tool QComboBox:hover,QFrame#tool QSpinBox:hover,QComboBox#stage:hover,QFrame#tool QSpinBox:focus{border-color:#dfdcd6;background:#f7f6f4}
QLineEdit#title{font-family:"Noto Serif KR","Batang";font-size:23px;font-weight:700;color:#262421;padding:0;border:none;background:transparent}
QTextEdit#paper{border:none;background:#fff;color:#262421;selection-color:#25221f;selection-background-color:#f8dfc8}
QComboBox::drop-down{width:18px;border:0px} QComboBox::down-arrow{image:url("@drop@");width:10px;height:10px}
QSpinBox::up-button,QSpinBox::down-button{width:0px}
QListWidget#chapters{border:none;outline:none;padding:0}
QListWidget::item{padding:5px}QListWidget::item:selected{background:#f3e4d9;color:#73331e}
QMenu{border:1px solid #dfdcd6;background:white;padding:4px}
QMenu::item{padding:6px 17px;border-radius:3px}
QMenu::item:selected{background:#f4ece6;color:#8a361b}
QToolTip{color:#fff;background:#35322f;padding:5px}
QScrollBar:vertical{background:transparent;width:6px;margin:0}
QScrollBar::handle:vertical{background:#d9d6d0;border-radius:3px;min-height:30px}
QScrollBar::handle:vertical:hover{background:#b2ada6}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
QProgressBar{background:#ece9e5;border:0;border-radius:2px;max-height:4px}
QProgressBar::chunk{background:#c65534;border-radius:2px}
"""

STYLE+="""
QTextEdit#preview{background:#fff;border:none;padding:10px;font-size:16px}
QTextBrowser#ideaText{background:transparent;border:0;padding:0;font-size:14px;color:#34312e}
QFrame#suggest{background:#fff;border-top:1px solid #e7e3dd}
QPushButton#goal{color:#a54026;font-size:12px;font-weight:600;padding:1px 3px}
QPushButton#goalEdit{text-align:left;padding:3px 2px}
QLabel#stat{font-size:12px;color:#635f5b}
QSpinBox#amount{min-height:23px;font-size:14px;font-weight:600;padding-right:8px}
QSpinBox#amount::up-button,QSpinBox#amount::down-button{width:16px}
"""
NIGHT="""
QWidget{color:#e3e1dc}
QMainWindow,QDialog,QFrame#main,QFrame#top,QFrame#foot,QMessageBox,QFrame#tool,QFrame#suggest{background:#232427}
QFrame#side,QFrame#right,QScrollArea{background:#1f2023}
QFrame#left,QListWidget#chapters,QFrame#bg{background:#1b1c1f}
QFrame#left{border-right-color:#35363a}
QFrame#right{border-left-color:#35363a}
QFrame#card{border-bottom-color:#393a3d}
QFrame#suggest{border-top-color:#404145}
QFrame#line{background:#3a3b40}
QLabel#brand,QLabel#heading,QLabel#bold,QPushButton#book{color:#f2efe9}
QLabel#muted,QLabel#hint,QLabel#section,QLabel#stat,QPushButton#ref{color:#b3b1ad}
QLabel#detail,QTextBrowser#ideaText{color:#e0ddd7}
QLabel#accent,QLabel#num,QLabel#amber,QPushButton#goal,QPushButton#link{color:#ffab87}
QLabel#badge{color:#97c6d2}
QLabel#proofPair{color:#e3e1dc}
QLabel#proofSummary{color:#d3d0c9}
QPushButton#proofMinor{color:#c2bfb8}
QPushButton#proofMinor:hover{background:#393a3e;color:#fff}
QPushButton#proofLocate{color:#b5b2ac}
QPushButton#proofLocate:hover{background:#393a3e;color:#fff}
QPushButton#proofApply{color:#9ae4ca;background:#20443c}
QPushButton#proofApply:hover{background:#9ae4ca;color:#173f34}
QPushButton#proofApply:pressed{background:#6dbfa4;color:#102d27}
QPushButton#proofApply:disabled{color:#a4a29d;background:#35363a}
QLabel#cloudOn{background:#203f38;color:#9ae2cc}
QLabel#cloudHold{background:#4b3520;color:#ffcd8b}
QPushButton{color:#d4d1cb}
QPushButton:hover,QPushButton#outline:hover,QPushButton#ref:hover{background:#36373b;color:#fcf8ef}
QPushButton:pressed{background:#414247}
QPushButton:checked{background:#49332b;color:#ffb696}
QPushButton#outline{background:#292a2e;border-color:#494a50}
QPushButton#primary{background:#eeeae3;color:#282422}
QPushButton#primary:hover{background:#fff7ee}
QPushButton#create{background:#f4ac8e;color:#321c13}
QPushButton#create:hover{background:#ffc4aa}
QPushButton#create:disabled{background:#3e3836;color:#b4a39d}
QPushButton#sync{background:#97d9c7;color:#192622}
QPushButton#sync:hover{background:#b4ecdc;color:#192622}
QPushButton#sync:pressed{background:#79bda9}
QPushButton#sync:disabled{background:#32463f;color:#bdd9cf}
QPushButton#tab{color:#b3afa9}
QPushButton#tab:checked{color:#fff5eb;border-bottom-color:#f0916e;background:transparent}
QPushButton:disabled,QPushButton#primary:disabled{color:#98979a;background:#2a2b2e}
QComboBox,QLineEdit,QPlainTextEdit,QListWidget,QSpinBox,QDoubleSpinBox,QTextBrowser,QTextEdit,QAbstractItemView{
    background:#191a1d;color:#e6e3df;border-color:#43444a;selection-color:#fff1e3;selection-background-color:#754631}
QLineEdit:focus,QPlainTextEdit:focus{border-color:#bc8069}
QFrame#tool QComboBox,QFrame#tool QSpinBox,QComboBox#stage{color:#e4dfdb;background:transparent}
QFrame#tool QComboBox:hover,QFrame#tool QSpinBox:hover,QComboBox#stage:hover,QFrame#tool QSpinBox:focus{border-color:#49494b;background:#323337}
QLineEdit#title{background:transparent;color:#fff4e6}
QTextEdit#paper,QTextEdit#preview{background:#232427;color:#eae7e2;selection-color:#fff6ee;selection-background-color:#794d3b}
QListWidget::item:selected,QMenu::item:selected{background:#49332b;color:#ffc3a2}
QMenu{border-color:#49494b;background:#28292d}
QScrollBar::handle:vertical{background:#505156}
QScrollBar::handle:vertical:hover{background:#78797d}
QCheckBox::indicator:unchecked{background:#1a1b1e;border:1px solid #77777b;border-radius:2px;width:12px;height:12px}
QProgressBar{background:#414246}
QProgressBar::chunk{background:#f49771}
"""
def apply_theme(dark,percent=None):
    from pathlib import Path
    import re
    app=QApplication.instance()
    if percent is not None:app.setProperty('viewPercent',percent)
    app.setProperty('night',dark)
    palette=app.style().standardPalette()
    if dark:
        roles={'Window':'#232427','WindowText':'#e3e1dc','Base':'#191a1d',
               'AlternateBase':'#2c2d31','Text':'#e6e3df','Button':'#303136',
               'ButtonText':'#e3e1dc','Highlight':'#754631','HighlightedText':'#fff3e8',
               'PlaceholderText':'#a19e9a','Light':'#525359','Dark':'#111215',
               'ToolTipBase':'#36373b','ToolTipText':'#faf8f5','Link':'#ffb290'}
        for role,value in roles.items():palette.setColor(getattr(QPalette.ColorRole,role),QColor(value))
    app.setPalette(palette)
    drop=Path(__file__).resolve().with_name('drop-dark.svg' if dark else 'drop.svg')
    scale=displayScale()
    sheet=re.sub(r'(font-size:|min-height:)(\d+)px',lambda m:m[1]+str(max(10,round(int(m[2])*scale)))+'px',STYLE+(NIGHT if dark else ''))
    app.setStyleSheet(sheet.replace('@drop@',drop.as_posix()))
    for widget in app.allWidgets():
        if not hasattr(widget,'iconSpec'):continue
        pix=ico(*widget.iconSpec)
        if isinstance(widget,QLabel):widget.setPixmap(pix)
        elif isinstance(widget,QPushButton):widget.setIcon(QIcon(pix))
