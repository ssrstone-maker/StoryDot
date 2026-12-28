const {chromium}=require('playwright'),fs=require('fs'),assert=require('assert/strict'),crypto=require('crypto');
const pc=(mode,raw='')=>JSON.parse(require('child_process').execFileSync('runtime/python.exe',['-B','-X','utf8','-c',String.raw`
import sys,time,json
from test_drive_update import Update
import drive_presence as live
q=Update();q.setUp()
b=q.new();t=q.task(b);ep=t['episodes'][0]['ep']
live.send(q.d,('owner',t['book'],t['folder'],ep),'sdLive0123456789ab',int(time.time()))
if sys.argv[1]=='move':
    old,raw=json.loads(sys.stdin.buffer.read())
    # Same fixture on a fresh PC: import both the original and web revision.
    from drive_api import name
    from drive_sync import Shelf
    from drive_folders import move
    d=q.d;d.data.clear();d.folders.clear();d.folders[old['id']]=old
    for text in raw:d.upload(old['id'],text.encode())
    b,e,issues=q.s.import_remote(old['appProperties']['storydot'],old['id'],'owner',[v[1] for v in d.data.values()])
    assert not issues and q.db.ep(e)['body']=='웹 수정'
    assert '편집 중' in live.state(old['appProperties'],'sdLive0123456789ab',json.loads(raw[0])['ep'],int(time.time()))
    q.move(b)
    q.db.save(e,'첫 회','PC에서 다시 수정','',0)
    q.sync(b)
print(json.dumps([list(q.d.folders.values()),[x[1].decode() for x in q.d.data.values()]]))
q.doCleanups()
`,mode],{input:raw}).toString())
const [folders,raws]=pc('init');
const name=s=>'sd1-'+crypto.createHash('sha256').update(s).digest('hex')+'.json';
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
 const ctx=await browser.newContext({serviceWorkers:'block',viewport:{width:384,height:810}});
 const p=await ctx.newPage();p.setDefaultTimeout(9000);
 const errors=[];p.on('pageerror',e=>errors.push(e.message));
 await ctx.route('**/*',async route=>{
   const req=route.request(),u=new URL(req.url()),id=u.pathname.split('/').at(-1);
   const send=json=>route.fulfill({json,headers:{'access-control-allow-origin':'*'}});
   if(u.host==='localhost')return route.fulfill({path:'firebase-hosting/public/'+(id||'index.html')});
   if(u.host==='accounts.google.com')return route.fulfill({contentType:'text/javascript',body:"window.google={accounts:{oauth2:{initTokenClient:x=>({requestAccessToken:()=>x.callback({access_token:'FAKE',expires_in:3600})}),hasGrantedAllScopes:()=>true}}}"});
   if(u.host!=='www.googleapis.com')return route.abort();
   if(id==='about')return send({user:{permissionId:'owner',emailAddress:'fake@example.invalid'}});
   if(req.method()==='POST'){
    const raw=req.postData().split('\r\n\r\n')[2].split('\r\n')[0];JSON.parse(raw);raws.push(raw);return send({id:'node'+(raws.length-1)})
   }
   if(id==='files')return send({files:u.searchParams.get('q').includes('mimeType')?folders:raws.map((s,i)=>({name:name(s),id:'node'+i,shared:false,sha256Checksum:name(s).slice(4,-5)}))});
   if(id.startsWith('node'))return route.fulfill({body:raws[+id.slice(4)],contentType:'application/json',headers:{'access-control-allow-origin':'*'}});
   if(req.method()==='PATCH')Object.assign(folders[0].appProperties,req.postDataJSON().appProperties);
   return send(folders[0])
 });
 await p.goto('https://localhost/');
 await p.click('#login');
 const enter=async()=>{await p.locator('#books button').filter({hasText:'첫 회'}).first().click();await p.waitForSelector('#peerText:text("PC에서 편집 중")')};
 await enter();assert.equal(await p.inputValue('#body'),'가상 원고입니다.');
 await p.click('#peerHide');await p.reload();await enter();
 assert.equal(await p.isVisible('#peerHide'),false);
 await p.evaluate(()=>localStorage.setItem('storydot.muteDay','2000-1-1'));
 await p.reload();await enter();await p.waitForSelector('#peerHide');
 await p.click('#peerHide');
 await p.fill('#body','웹 수정');await p.click('#refresh');
 await p.waitForTimeout(4700);
 assert.equal(raws.length,2);
 const [moved,changed]=pc('move',JSON.stringify([folders[0],raws]));
 assert.notEqual(moved[0].parents[0],folders[0].parents[0]);folders.splice(0,1,...moved);raws.push(changed[2]);
 await p.click('#refresh');await p.waitForFunction(()=>document.querySelector('#body').value==='PC에서 다시 수정');
 assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
 await ctx.setOffline(true);await p.waitForSelector('#peerText:text("미확인")');
 await p.fill('#body','오프라인 작성');await p.waitForTimeout(1600);
 await ctx.setOffline(false);await p.waitForTimeout(1500);
 assert.equal(JSON.parse(raws.at(-1)).body,'오프라인 작성');
 const v=JSON.parse(changed[2]);
 raws.push(JSON.stringify({...v,id:crypto.randomUUID().replaceAll('-',''),prev:[v.id],body:'별도 PC 입력'}));
 await p.click('#refresh');
 await p.waitForSelector('#conflict');
 assert.equal(await p.isVisible('#peerHide'),false);
 assert.equal(await p.isVisible('#conflict'),true);
 assert(raws.map(x=>JSON.parse(x).body).includes('오프라인 작성'));
 assert(raws.map(x=>JSON.parse(x).body).includes('별도 PC 입력'));
 assert.deepEqual(errors,[]);console.log('PASS PC > Web > PC > moved while open > Web > offline edit and reconnect. Alert, mute, reload, 384px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
