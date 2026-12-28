// Test only. Real local service worker and IndexedDB, isolated Drive responses.
const {chromium}=require('playwright'),fs=require('node:fs'),http=require('node:http'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const out='cache/link-qa/';fs.mkdirSync(out,{recursive:true});
const hash=s=>'sd1-'+crypto.createHash('sha256').update(s).digest('hex')+'.json';
const uid=()=>crypto.randomUUID().replaceAll('-','');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const results=[],errors=[];
const types={js:'text/javascript',css:'text/css',html:'text/html',svg:'image/svg+xml',webmanifest:'application/manifest+json'};
const server=http.createServer((r,res)=>{
 const file=r.url==='/'?'index.html':r.url.slice(1),ext=file.split('.').at(-1);
 if(!/^[a-z.\-]+$/.test(file)||!types[ext]||!fs.existsSync('firebase-hosting/public/'+file))return res.writeHead(404).end();
 res.writeHead(200,{'content-type':types[ext]+'; charset=utf-8'});res.end(fs.readFileSync('firebase-hosting/public/'+file))
});
let browser,local;
const note=(label,ok,detail='')=>{results.push({label,ok,detail});console.log(ok?'PASS':'ISSUE',label,detail);fs.writeFileSync(out+'results.json',JSON.stringify({results,errors},null,2))};
const base={schema:1,work:'가상 장편',workRevision:1,goal:5000,book:'a'.repeat(32),ep:'b'.repeat(32),id:'c'.repeat(32),title:'집필 시험',body:'첫 문단\n\n마지막 문단',prev:[],locked:false,at:Date.now()-60000,pos:1};
const next=(old,text,fields={})=>({...old,prev:[old.id],id:uid(),at:Date.now(),body:text,...fields});
const ready=async p=>{
 await p.waitForFunction(()=>!document.querySelector('#state').innerText.includes('저장 중'));
 await p.waitForSelector('#refresh[aria-busy=false]:not([disabled])')
};
async function fixture(width=384,height=810,quotaProbe=false){
 const opts={isMobile:true,hasTouch:true,viewport:{width,height},locale:'ko-KR',timezoneId:'Asia/Seoul',acceptDownloads:true};
 const ctx=quotaProbe?await chromium.launchPersistentContext('',{channel:'chrome',headless:true,...opts}):await browser.newContext(opts);
 const p=await ctx.newPage();p.setDefaultTimeout(5500);
 p.on('pageerror',err=>errors.push(err.message));
 const f={p,ctx,raw:[JSON.stringify(base)],owner:'owner',writes:[],mode:'',async close(){await ctx.close()}};
 const headers={'access-control-allow-origin':'*','access-control-allow-headers':'*','access-control-allow-methods':'GET,POST,PATCH,OPTIONS'};
 const folder={id:'folder',name:'가상 장편',ownedByMe:true,shared:false,trashed:false,owners:[{permissionId:'owner'}],mimeType:'application/vnd.google-apps.folder',appProperties:{storydot:base.book}};
 f.folder=folder;
 await ctx.route('**/*',async route=>{
   const req=route.request(),u=new URL(req.url()),id=u.pathname.split('/').at(-1);
   if(u.origin===local)return route.continue();
   if(u.host==='accounts.google.com')return route.fulfill({contentType:'text/javascript',body:"window.google={accounts:{oauth2:{initTokenClient:x=>({requestAccessToken:()=>x.callback({access_token:'FAKE',expires_in:window.expiryTime||3600})}),hasGrantedAllScopes:()=>true}}}"});
   if(u.host!=='www.googleapis.com')return route.abort();
   if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
   const send=json=>route.fulfill({json,headers});
   if(id==='about')return send({user:{permissionId:f.owner,emailAddress:f.owner+'@example.invalid'}});
   if(id==='folder'){
     if(f.mode==='pulse401')return route.fulfill({status:401,headers});
     if(req.method()==='PATCH')Object.assign(folder.appProperties,req.postDataJSON().appProperties);
     return send(folder)
   }
   if(f.mode==='401')return route.fulfill({status:401,headers});
   if(req.method()==='POST'){
     const raw=req.postData().split('\r\n\r\n')[2].split('\r\n')[0];JSON.parse(raw);
     f.writes.push({owner:f.owner,raw,shared:folder.shared});f.raw.push(raw);
     if(f.mode==='post-shared')folder.shared=true;
     if(f.mode==='lost'){f.mode='';return route.abort()}
     return send({id:'node'+(f.raw.length-1)})
   }
   if(id==='files'){
     if(u.searchParams.get('q').includes('mimeType'))return send({files:f.owner!=='owner'?[]:f.mode==='dup'?[folder,{...folder,id:'dupe'}]:[folder],incompleteSearch:f.mode==='partial'});
     const files=f.raw.map((s,i)=>({id:'node'+i,name:hash(s),shared:f.mode==='shared-file'}));
     if(f.mode==='missing')files.shift();
     if(f.mode==='duplicate-revision')files.push({...files[0],id:'node77'});
     if(f.mode==='pause'){f.paused=true;await new Promise(r=>f.release=r)}
     return send({files})
   }
   if(id.startsWith('node'))return route.fulfill({body:f.mode==='bad'?'broken':f.raw[+id.slice(4)],contentType:'application/json',headers});
   return route.abort()
 });
 f.enter=async()=>{await p.locator('#books button').filter({hasText:base.title}).first().click();await p.waitForSelector('#body')};
 f.manual=async()=>{await p.click('#refresh');await ready(p)};
 f.save=async text=>{await p.fill('#body',text);await p.click('#save');await ready(p)};
 f.state=()=>p.innerText('#state');
 f.value=()=>p.inputValue('#body');
 f.banner=()=>p.innerText('#notice');
 f.shot=async id=>p.screenshot({path:out+id+'.png'});
 await p.goto(local);await p.waitForFunction(async()=>Boolean((await navigator.serviceWorker.getRegistration())?.active),null,{timeout:20000});
 await p.click('#login');await ready(p);await f.enter();assert.equal(await f.value(),base.body);
 return f
}
async function scenario(label,fn,w,h){
 let f;
 try{f=await fixture(w,h,label==='real quota');await fn(f)}catch(e){note(label+' / inspection',false,e.message.slice(0,220));if(f)await f.shot('error'+results.length).catch(()=>{})}
 finally{if(f)await f.close()}
}
async function run(){
 await scenario('browser backup',async f=>{
  const {p}=f;
  await f.save('백업에서 확인할 문장');await p.click('#home');await p.click('summary');
  const dl=p.waitForEvent('download');await p.click('#backup');const download=await dl;
  const path=await download.path();const unzipped=require('node:zlib').gunzipSync(fs.readFileSync(path)).toString('utf8');
  note('browser backup scoped to signed-in work',unzipped.includes('백업에서 확인할 문장')&&!unzipped.includes('달을 배달')&&!unzipped.includes('@example.invalid')&&!unzipped.includes('FAKE'));
  await p.locator('#file').setInputFiles({name:'archive.jsonl.gz',mimeType:'application/gzip',buffer:fs.readFileSync(path)});
  await p.locator('#books button').filter({hasText:'복구'}).first().waitFor();
  note('restored copy is separate',await p.locator('#books button').filter({hasText:'가상 장편'}).count()===2&&f.writes.length===1);
 });
 await scenario('real quota',async f=>{
  const {p}=f,cdp=await p.context().newCDPSession(p);
  await cdp.send('Storage.overrideQuotaForOrigin',{origin:local,quotaSize:1024});
  await p.reload({waitUntil:'domcontentloaded'});await f.enter();
  // Allow Chrome's cached write allowance from opening the library to expire.
  await sleep(36000);
  const probe='기기 용량 시험'+crypto.randomBytes(230000).toString('base64');
  await p.fill('#body',probe);await p.click('#save');await sleep(1400);
  const actual=await cdp.send('Storage.getUsageAndQuota',{origin:local});
  if(f.writes.length)console.log('SKIP: browser quota not triggered',actual.usage,actual.quota);
  else note('Chrome limited quota recovery message',/공간.*TXT.*다시 저장/.test(await f.banner())&&await f.value()===probe,await f.banner());
  await cdp.send('Storage.overrideQuotaForOrigin',{origin:local});
  await p.reload({waitUntil:'domcontentloaded'});await f.enter();
  note('large chapter restored after quota probe',await f.value()===probe,String((await f.value()).length));
 });
 await scenario('tab recovery',async f=>{
  const {ctx,p}=f;await ctx.setOffline(true);
  await p.fill('#body','탭 종료 직전 쓴 글');await p.close({runBeforeUnload:false});await ctx.setOffline(false);
  const second=await ctx.newPage();second.setDefaultTimeout(6000);await second.goto(local);
  await second.click('#login');await ready(second);await second.locator('#books button').filter({hasText:base.title}).click();
  note('tab closed before autosave, re-login',await second.inputValue('#body')==='탭 종료 직전 쓴 글'&&f.writes.length===1)
 });
 await scenario('remote while history',async f=>{
  const {p}=f;
  f.raw.push(JSON.stringify(next(base,'PC에서 바꾼 마지막 줄')));
  f.mode='pause';await p.click('#refresh');for(let i=0;!f.paused&&i<120;i++)await sleep(40);assert(f.paused);
  await p.click('#history');await p.waitForSelector('#modal');
  f.mode='';f.release();await p.waitForSelector('#refresh[aria-busy=false]',{state:'attached'});
  await p.click('#dismiss');await f.manual();
  note('current version after history overlay',await f.value()==='PC에서 바꾼 마지막 줄',(await f.state())+' / '+(await f.value()));await f.shot('overlay');
  await f.save('현재 화면에서 계속 작성');
  note('no false conflict from stale editor',!(await p.isVisible('#conflict')),await f.state());
 });
 await scenario('permission change',async f=>{
  const {p}=f;
  f.mode='pause';await p.fill('#body','공유 전환 도중 저장');await p.click('#save');for(let i=0;!f.paused&&i<120;i++)await sleep(40);assert(f.paused);
  f.folder.shared=true;f.mode='';f.release();await ready(p);
  note('sharing changed during sync prevents upload',!f.writes.some(x=>x.shared),await f.state());
 });
 await scenario('missing parent at upload',async f=>{
  f.raw.push(JSON.stringify({...base,id:uid(),prev:[uid()]}));
  await f.save('이전 판본 복구 대기');
  note('missing parent holds upload',!f.writes.length&&await f.value()==='이전 판본 복구 대기',await f.state());
  f.raw.pop();await f.manual();
  note('repaired chain sends once',f.writes.length===1&&JSON.parse(f.writes[0].raw).body==='이전 판본 복구 대기',await f.state())
 });
 await scenario('shared after upload',async f=>{
  f.mode='post-shared';await f.save('전송 확인 대기');
  note('post-upload privacy changed',f.writes.length===1&&(await f.state()).includes('보류')&&await f.value()==='전송 확인 대기',await f.state());
  f.mode='';f.folder.shared=false;await f.manual();
  note('no duplicate after confirmation failed',f.writes.length===1&&!(await f.state()).includes('보류'),await f.state())
 });
 await scenario('other device stale',async f=>{
  const {p}=f;
  const fake='sdLive222222222222';
  const peer=(ep,seconds,edit)=>{let now=Math.floor(Date.now()/1000)-seconds;f.folder.appProperties[fake]=[ep,'P',now,edit?now:0].join('|')};
  const reopen=async()=>{await p.click('#home');await f.enter();await sleep(1300)};
  peer(base.ep,0,false);await reopen();
  note('other device reading without warning',(await p.innerText('#peerText')).includes('열어 둠')&&!(await p.isVisible('#peerHide')));
  peer(uid(),0,true);await reopen();
  note('other chapter no false positive',!(await p.isVisible('#peer')));
  peer(base.ep,100,true);await reopen();
  note('stale heartbeat ignored',!(await p.isVisible('#peer')));
  peer(base.ep,0,true);await reopen();note('active peer warning visible',await p.isVisible('#peerHide'));await f.shot('peer');
 });
 await scenario('raw duplicate',async f=>{
  f.mode='duplicate-revision';await f.manual();
  note('duplicate file with same name exposed',(await f.state()).includes('보류'),await f.state())
 });
 await scenario('multi-device simultaneous new episodes',async f=>{
  const {p}=f;await p.click('#chapter');await p.click('#add');await p.fill('#title','웹의 새 회차');
  f.raw.push(JSON.stringify({...base,ep:'0'.repeat(32),id:uid(),pos:2,title:'PC의 새 회차',body:'추가 내용'}));
  await f.save('웹의 내용');await p.click('#chapter');
  const text=await p.innerText('#list');
  note('parallel additions retained',text.includes('웹의 새 회차')&&text.includes('PC의 새 회차'));
  note('parallel additions uniquely numbered',text.includes('3화'),text);
  note('same order as PC',/2화\s*PC의 새 회차/.test(text)&&/3화\s*웹의 새 회차/.test(text),text);
  await f.shot('parallel-add')
 });
 await scenario('large and limit',async f=>{
  const {p}=f;
  const large='원고가나다'.repeat(80000);
  const set=async v=>p.locator('#body').evaluate((b,t)=>{b.value=t;b.dispatchEvent(new InputEvent('input',{bubbles:true}))},v);
  await set(large);await p.click('#save');await ready(p);
  note('400000 Hangul accepted',JSON.parse(f.raw.at(-1)).body===large);
  await set(large+'끝');await p.click('#save');await p.waitForSelector('#split');
  note('400001 limit retained',await f.value()===large+'끝'&&f.writes.length===1);
  await p.click('#split');await p.waitForSelector('#list');
  note('over-limit split as two local episodes',await p.locator('#list button').count()===2&&f.writes.length===1,await p.innerText('#list'))
 });
 await scenario('failed storage message',async f=>{
  const {p}=f;
  await p.evaluate(()=>{const real=IDBObjectStore.prototype.add;IDBObjectStore.prototype.add=function(...args){if(this.name==='nodes')throw new DOMException('full','QuotaExceededError');return real.apply(this,args)}});
  await p.fill('#body','로컬 저장 실패');await p.click('#save');await p.waitForSelector('#notice');
  note('Korean storage guidance',/공간|저장|TXT/.test(await f.banner()),await f.banner());
 });
 await scenario('account change',async f=>{
  const {p}=f;
  f.mode='401';await p.fill('#body','계정 A 전송 대기');await p.click('#save');
  await p.waitForSelector('#refresh',{state:'hidden'});
  note('expired account keeps edit',await f.value()==='계정 A 전송 대기'&&f.writes.length===0,await f.state());
  await p.click('#home');f.owner='B';f.mode='';await p.click('#login');await ready(p);
  note('different account excludes A',!(await p.innerText('#books')).includes(base.title)&&!f.writes.length,await f.state());
  await p.click('#logout');await p.reload();await p.waitForSelector('#login:enabled');
  note('logout and reload',!await p.isVisible('#logout')&&!(await p.innerText('#books')).includes(base.title));
  f.owner='owner';await p.click('#login');await ready(p);await f.enter();
  note('A returns and receives draft only once',f.writes.length===1&&f.writes[0].owner==='owner'&&await f.value()==='계정 A 전송 대기');
 });
 await scenario('storage quota',async f=>{
  const {p}=f;
  await p.evaluate(()=>{
   const real=IDBObjectStore.prototype.add;
   IDBObjectStore.prototype.add=function(...args){if(this.name==='nodes')throw new DOMException('full','QuotaExceededError');return real.apply(this,args)}
  });
  await p.fill('#body','저장 공간 부족 시 임시 복구');await p.click('#save');await p.waitForSelector('#notice');
  note('write failure surfaces',!f.writes.length&&await f.value()==='저장 공간 부족 시 임시 복구'&&/공간.*TXT.*다시 저장/.test(await f.banner()),await f.banner());
  await p.reload();await f.enter();note('quota journal restores text',await f.value()==='저장 공간 부족 시 임시 복구');
 });
 await scenario('aborted transaction',async f=>{
  const {p}=f;
  await p.evaluate(()=>{
   const real=IDBObjectStore.prototype.add;
   IDBObjectStore.prototype.add=function(...args){
    const r=real.apply(this,args);
    if(this.name==='nodes')r.addEventListener('success',()=>this.transaction.abort());
    return r
   }
  });
  await p.fill('#body','저장 중단 직전 문장');await p.click('#save');await p.waitForSelector('#notice');
  note('async abort keeps draft and guidance',!f.writes.length&&await f.value()==='저장 중단 직전 문장'&&/저장 실패.*TXT.*다시 저장/.test(await f.banner()),await f.banner());
  await p.reload();await f.enter();note('async abort recovered after reload',await f.value()==='저장 중단 직전 문장');
 });
 await scenario('repeated button',async f=>{
  const {p}=f;await p.click('#chapter');
  await p.evaluate(()=>{const add=document.querySelector('#add');add.click();add.click()});
  await p.waitForSelector('#body');await p.click('#chapter');
  const count=await p.locator('#list button').count();
  note('rapid new-episode click creates one',count===2,await p.innerText('#list'));await f.shot('double');
 });
 await scenario('lock',async f=>{
  const {p}=f;f.raw.push(JSON.stringify(next(base,'발행본',{locked:true})));
  await f.manual();note('published read-only',await f.value()==='발행본'&&await p.locator('#body').evaluate(b=>b.readOnly));
  await p.click('#history');await p.locator('#choices button').last().click();
  note('old revision cannot replace lock',await p.locator('#choices button.solid').isDisabled());
 });
 await scenario('IME',async f=>{
  const {p}=f;const client=await p.context().newCDPSession(p);await p.focus('#body');
  await p.locator('#body').evaluate(el=>el.setSelectionRange(el.value.length,el.value.length));
  await client.send('Input.imeSetComposition',{text:'ㅎ',selectionStart:1,selectionEnd:1});
  await sleep(1100);
  const during=await f.state();await client.send('Input.imeSetComposition',{text:'한',selectionStart:1,selectionEnd:1});
  await client.send('Input.insertText',{text:'한글'});await p.click('#save');await ready(p);
  note('IME trailing characters',JSON.parse(f.raw.at(-1)).body===base.body+'한글',JSON.parse(f.raw.at(-1)).body);
  note('IME no incomplete intermediate version',!f.raw.slice(1).some(x=>JSON.parse(x).body.endsWith('ㅎ')),during)
 });
 await scenario('known corruption',async f=>{
  f.mode='bad';await f.manual();
  note('unchanged filename altered contents detected',(await f.state()).includes('보류'),await f.state());
 });
 await scenario('small phone',async f=>{
  const {p}=f;
  for(const [w,h] of [[320,568],[360,740],[384,810],[412,915],[740,360],[384,370]]){
   await p.setViewportSize({width:w,height:h});
   await p.evaluate(()=>document.querySelector('#body').focus());await sleep(120);
   const m=await p.evaluate(()=>{const r=id=>document.querySelector('#'+id).getBoundingClientRect();
    return [document.documentElement.scrollWidth-innerWidth,Math.round(r('body').height),Math.round(r('save').bottom-innerHeight),Math.round(r('state').right-r('refresh').left)]});
   note('viewport '+w+'x'+h,m[0]<=1&&m[1]>=78&&m[2]<=0&&m[3]<=0,m.join('/'));
   await f.shot('viewport-'+w+'-'+h)
  }
 });
 await scenario('offline',async f=>{
  const {p,ctx}=f;
  await ctx.setOffline(true);await p.fill('#body','기기 단독 작성 🌙\n새 문단');await p.click('#save');
  await p.waitForSelector('#state:text("전송 대기")');
  note('offline status',(await f.state()).includes('전송 대기'),await f.state());
  await p.reload();await f.enter();note('offline reload + auth',await f.value()==='기기 단독 작성 🌙\n새 문단',await f.state());
  await ctx.setOffline(false);await ready(p);await p.waitForTimeout(300);
  note('single reconnect upload',f.writes.length===1&&JSON.parse(f.writes[0].raw).body===await f.value());
  await p.evaluate(()=>{let b=document.querySelector('#body');b.value='마지막 0.8초';b.dispatchEvent(new InputEvent('input',{bubbles:true}));location.reload()});
  await p.waitForLoadState('domcontentloaded');await f.enter();note('reload before 800ms autosave',await f.value()==='마지막 0.8초',await f.value());
  const other=await ctx.newPage();await other.goto(local);await other.waitForSelector('#state:text("다른 탭")',{timeout:3000}).catch(()=>{});
  note('second tab lock',await other.isDisabled('#create')&&(await other.innerText('#state')).includes('다른 탭'),await other.innerText('#state'))
 });
 await scenario('network',async f=>{
  const {p}=f;
  f.mode='lost';await f.save('업로드 직후 응답 없음');
  note('lost upload response visible',f.writes.length===1&&(await f.state()).includes('보류'),await f.state());
  await f.manual();note('retry idempotent',f.writes.length===1&&(await f.state()).includes('확인'));
  for(const [mode,desc] of [['partial','incomplete listing'],['dup','duplicate work folder'],['missing','lost ancestor']]){
   f.mode=mode;await f.save('저장 보류 '+mode);note(desc,f.writes.length===1&&(await f.state()).includes('보류'),await f.banner())
  }
  f.mode='';f.folder.shared=true;await f.save('공유 폴더');note('shared folder blocks upload',f.writes.length===1&&(await f.state()).includes('보류'));
  f.folder.shared=false;await f.manual();note('after recovery all queued versions sent',f.writes.length===5&&new Set(f.raw).size===f.raw.length);
  f.raw.push(JSON.stringify(next(JSON.parse(f.raw.at(-1)),'외부 수정')));
  f.mode='bad';await f.manual();note('bad checksum',await f.value()==='공유 폴더'&&(await f.state()).includes('보류'),await f.banner());
  f.mode='';await f.manual();note('checksum retry',await f.value()==='외부 수정');
  f.mode='shared-file';await f.save('이전 파일 공유 확인');note('individual shared revision signalled',(await f.state()).includes('보류'),await f.state())
 });
 await scenario('typing',async f=>{
  const {p}=f;
  f.mode='pause';await p.click('#refresh');for(let i=0;!f.paused&&i<120;i++)await sleep(40);assert(f.paused);
  await p.fill('#body','동기화 중 입력');f.mode='';f.release();await ready(p);await sleep(950);
  note('in-flight typing preserved',await f.value()==='동기화 중 입력'&&(await f.state()).includes('대기'),await f.state());
  await f.manual();note('next sync receives in-flight edit',JSON.parse(f.raw.at(-1)).body==='동기화 중 입력');
  f.raw.push(JSON.stringify(next(JSON.parse(f.raw.at(-1)),'다른 기기 마지막 문장')));
  await f.save('이 기기 마지막 문장');await p.waitForSelector('#conflict');
  note('concurrent edits show both versions',await p.locator('#choices button').count()===2&&await p.locator('#body').evaluate(b=>b.readOnly));
  await f.shot('conflict');
  await p.locator('#choices button').first().click();const chosen=await p.innerText('#choices pre');
  await p.getByText('이 판본 선택',{exact:true}).click();await p.getByText('새 판본으로 저장',{exact:true}).click();
  await p.waitForSelector('#modal',{state:'hidden'});await f.manual();
  note('explicit resolution and reopen',JSON.parse(f.raw.at(-1)).prev.length===2&&chosen.endsWith(await f.value())&&!await p.isVisible('#conflict'))
 });
}
server.listen(0,'127.0.0.1',async()=>{
 local='http://127.0.0.1:'+server.address().port;
 try{browser=await chromium.launch({channel:'chrome',headless:true});await run();note('uncaught browser exceptions',errors.length===0,errors.join(', '))}
 finally{await browser?.close();server.close()}
 if(results.some(x=>!x.ok))process.exitCode=1
});
