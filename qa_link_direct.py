"""Off-screen Qt window and the local HTTPS phone server. Never binds to the LAN."""
import time,tempfile,queue,threading,sys,json
from unittest.mock import patch
from test_forest import root,Library,a
import phone_ui
from phone_server import LocalServer
q=queue.Queue()
def read():
    for line in sys.stdin:q.put(json.loads(line))
    q.put({'op':'quit'})
def send(status):print(json.dumps(status),flush=True)
with tempfile.TemporaryDirectory() as tmp:
    db=Library(tmp);db.put('kiwi',False);db.put('firstUse',dict(enabled=False,seen=[]))
    w=a.Window(db);w.resize(1200,810);w.show()
    w.editor.setPlainText('같은 네트워크 시험');assert w.flush()
    with patch.object(phone_ui,'LocalServer',lambda addr:LocalServer('127.0.0.1',0)):
        panel=w.phoneLink=phone_ui.PhoneLink(w,[('127.0.0.1','QA')])
    assert panel.server and panel.pair
    panel.show();root.processEvents();send({'url':panel.url})
    threading.Thread(target=read,daemon=True).start()
    try:
        until=time.monotonic()+60
        while time.monotonic()<until:
            root.processEvents();time.sleep(.02)
            if q.empty():continue
            x=q.get()
            if x['op']=='quit':break
            if x['op']=='approve':
                assert panel.pair.code and panel.pair.code==x['code']
                panel.acceptPhone.click()
            if x['op']=='write':
                w.editor.setPlainText(x['body']);assert w.flush()
            send({'paired':bool(panel.pair.device),'body':db.ep(w.eid)['body'],'visible':w.editor.toPlainText()})
    finally:panel.reject();w.close();root.processEvents()
