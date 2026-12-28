import * as drive from './drive.js';
const $=id=>document.getElementById(id),title=$('title'),body=$('body'),modal=$('modal');
const uid=()=>crypto.randomUUID().replaceAll('-',''), valid=id=>typeof id==='string'&&/^[a-f0-9]{32}$/.test(id);
// Legacy QR links are navigation only. Never trust login configuration from links.
if(location.hash||location.search)history.replaceState(null,'',location.pathname);
let db,books=new Map(),nodes=new Map(),active=null,view='shelf',seq=0,dirty=false,compose=false;
let ready=false,loggingIn=false,timer,saving=null,network=false,lastError='',lastSync=0,blocked=false;
let ownsLock=false,transfer=false,creating=false,resolving=false;
const available=()=>ready&&ownsLock&&!blocked;
let device=uid().slice(0,12),muted='',peerScope='',peerProps=null,peerAt=0,peerBusy=false,sentEdit=0,peerEdit={};
try{
 const saved=localStorage.getItem('storydot.device');
 if(saved&&/^[0-9a-f]{12}$/.test(saved))device=saved;
 else localStorage.setItem('storydot.device',device);
 muted=localStorage.getItem('storydot.muteDay')
}catch{}
const peerKey='sdLive'+device,localDay=()=>{const t=new Date();return [t.getFullYear(),t.getMonth()+1,t.getDate()].join('-')};
$('peerHide').onclick=()=>{muted=localDay();try{localStorage.setItem('storydot.muteDay',muted)}catch{}pulse()};
async function pulse(){
 const b=available()&&view==='editor'&&active&&books.get(active.book),auth=drive.signed();
 const now=Math.floor(Date.now()/1000),linked=b&&!b.local;
 const scope=linked&&!document.hidden&&navigator.onLine&&auth&&auth.owner===b.owner?b.id+'/'+active.ep:'';
 if(!scope||peerScope!==scope){peerScope=scope;peerAt=sentEdit=0;peerProps=null}
 const msg=!linked?'':!peerProps||now<peerAt||now-peerAt>45?'다른 기기 상태 미확인':drive.peerState(peerProps,peerKey,active.ep,now);
 const alert=msg.endsWith('편집 중')&&muted!==localDay();
 const text=msg+(alert?' / 이어 쓰기 전 지금 동기화하세요.':'');
 if($('peerText').textContent!==text)$('peerText').textContent=text;
 $('peer').hidden=!msg;$('peerHide').hidden=!alert;
 if(!scope||peerBusy||network||loggingIn)return;
 const edit=peerEdit.scope===scope&&now>=peerEdit.at&&now-peerEdit.at<=35?peerEdit.at:0;
 if(now>=peerAt&&now-peerAt<(edit&&!sentEdit?3:15))return;
 peerBusy=true;peerAt=now;sentEdit=edit;
 let props=null;
 try{props=await drive.presence(auth,b,peerKey,active.ep,edit)}catch{}
 finally{peerBusy=false;if(peerScope===scope&&peerAt===now&&auth===drive.signed())peerProps=props}
}
function requireLibrary(){
 if(!available())throw Error('서재가 준비되지 않았습니다. 먼저 연 탭에서 저장 상태를 확인하세요.')
}
const date=t=>new Date(t).toLocaleString('ko-KR',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
const say=(s,bad=false)=>{$('state').textContent=s;$('state').classList.toggle('bad',bad)};
const warn=s=>{$('notice').textContent=s;$('notice').hidden=!s};
function saveError(e){
 return e?.name==='QuotaExceededError'?'기기 저장 공간이 부족합니다. 탭을 닫기 전에 TXT로 원고를 보관하고 공간을 확보한 뒤 다시 저장하세요.':e?.message||'저장 상태를 확인하세요. 먼저 TXT로 보관하세요.'
}
function fail(e){
 say('확인 필요',true);
 warn(saveError(e))
}
function initDB(){
 return new Promise((ok,no)=>{
  const r=indexedDB.open('storydot-library',1);
  r.onupgradeneeded=()=>['books','nodes','meta'].forEach(s=>r.result.createObjectStore(s,{keyPath:'id'}));
  r.onsuccess=()=>{db=r.result;db.onversionchange=()=>{
    db.close();lockout('저장소 변경','저장소가 변경됐습니다. 편집 중인 원고는 TXT로 먼저 보관한 뒤 새로고침하세요.')
  };ok()};
  r.onerror=()=>no(r.error)
 })
}
function all(name){return new Promise((ok,no)=>{
 const r=db.transaction(name).objectStore(name).getAll();r.onsuccess=()=>ok(r.result);r.onerror=()=>no(r.error)
})}
function write(data,insertOnly=false){
 if(!ownsLock||blocked)throw Error('현재 탭의 저장 권한을 확인하세요.');
 return new Promise((ok,no)=>{
  const tx=db.transaction(Object.keys(data),'readwrite',{durability:'strict'});
  tx.oncomplete=ok;tx.onabort=()=>no(Error(tx.error?.name==='QuotaExceededError'?saveError(tx.error):'기기 저장 실패. 탭을 닫기 전에 TXT로 원고를 보관하고 다시 저장하세요.'));
  try{for(const [k,list] of Object.entries(data)){
    const store=tx.objectStore(k);
    for(const x of list)insertOnly?store.add(x):store.put(x)
  }}
  catch(e){try{tx.abort()}catch{}no(Error(saveError(e)))}
 })
}
function decode(x){
 const n=JSON.parse(x.raw);
 if(n.schema!==1||![n.book,n.ep,n.id].every(valid)||!Array.isArray(n.prev)||!n.prev.every(valid)||n.prev.includes(n.id)||
    typeof n.work!=='string'||typeof n.title!=='string'||typeof n.body!=='string'||n.title.length>1000||/[\r\n\u0000\u2028\u2029]/.test(n.title)||/[\r\u0000\u2028\u2029]/.test(n.body)||Array.from(n.body).length>400000||
    typeof n.locked!=='boolean'||!Number.isSafeInteger(n.pos)||n.pos<1||!Number.isSafeInteger(n.at))throw Error('회차 파일을 확인하세요.');
 return {...x,id:n.id,n}
}
async function row(n){const raw=JSON.stringify(n);return decode({raw,name:await drive.filename(raw),sent:false})}
let indexedSize=-1,byBook=new Map();
function indexOfBook(book){
 if(indexedSize!==nodes.size){
   byBook=new Map();
   for(const {n} of nodes.values()){
     if(!byBook.has(n.book))byBook.set(n.book,new Map());
     const groups=byBook.get(n.book);
     if(!groups.has(n.ep))groups.set(n.ep,[]);
     groups.get(n.ep).push(n)
   }
   for(const groups of byBook.values())for(const list of groups.values())list.sort((a,b)=>b.at-a.at);
   indexedSize=nodes.size
 }
 return byBook.get(book)||new Map()
}
function versions(book,ep,source=nodes){
 if(source===nodes)return indexOfBook(book).get(ep)||[];
 return [...source.values()].filter(x=>x.n.book===book&&x.n.ep===ep).map(x=>x.n).sort((a,b)=>b.at-a.at)
}
function heads(book,ep,source=nodes){
 const g=versions(book,ep,source),used=new Set(g.flatMap(n=>n.prev));
 if([...used].some(k=>source.get(k)?.n.ep!==ep||source.get(k)?.n.book!==book))throw Error('이전 판본이 누락됐습니다. 기기 원고를 유지합니다.');
 const h=g.filter(n=>!used.has(n.id));if(g.length&&!h.length)throw Error('판본 순서를 확인하세요.');return h
}
function episodes(book){
 const eps=indexOfBook(book).keys();
 return [...eps].map(ep=>heads(book,ep)[0]).sort((a,b)=>a.pos-b.pos||(a.ep<b.ep?-1:a.ep>b.ep?1:0))
}
function numberOf(n,list=episodes(n.book)){
 const i=list.findIndex(x=>x.ep===n.ep);
 return i<0?n.pos:i+1
}
function documentOf(work,book,ep=uid(),pos=1){
 return {schema:1,id:uid(),book,ep,work,pos,prev:[],at:Date.now(),goal:5000,locked:false,title:'',body:''}
}
async function create(work,sample=false){
 const b={id:uid(),work,local:true},n=documentOf(work,b.id);
 if(sample){n.title='밤의 편지';n.body='새벽 두 시, 오래된 역에 편지 한 통이 도착했다.\n\n수신인에는 십 년 전의 내 이름이 적혀 있었다.'}
 const x=await row(n);await write({books:[b],nodes:[x]},true);books.set(b.id,b);nodes.set(x.id,x);
 if(!sample)open(n)
}
function button(main,sub,action,label='열기'){
 const b=document.createElement('button');b.className='item';
 const text=document.createElement('span'),h=document.createElement('b'),d=document.createElement('small'),r=document.createElement('span');
 h.textContent=main;d.textContent=sub;r.textContent=label;text.append(h,d);b.append(text,r);b.onclick=action;return b
}
function screen(next){
 requireLibrary();
 view=next;
 pulse();
 for(const name of ['shelf','editor','chapters'])$(name).hidden=next!==name;
 window.scrollTo(0,0)
}
// Count unresolved episodes across visible books, including restored local copies.
function conflicts(visible){
 const used=new Set(),first=new Map(),multiple=new Map();
 for(const {n} of nodes.values())for(const id of n.prev)used.add(id);
 for(const {n} of nodes.values()){
   if(used.has(n.id)||!visible.has(n.book))continue;
   const key=n.book+'/'+n.ep;
   if(first.has(key))multiple.set(key,n);
   else first.set(key,n)
 }
 return multiple
}
let choiceScope='',localChoice=new Set();
function expiryNotice(){
 const u=drive.signed(),box=$('expiry'),seconds=u?Math.ceil((u.until-Date.now())/1000):0;
 box.hidden=!u||seconds>300;
 if(!box.hidden)box.textContent='Google 연결 만료까지 약 '+Math.max(1,Math.ceil(seconds/60))+'분 / 원고를 저장하고 서재에서 다시 로그인하세요.'
}
function render(){
 if(!available())return;
 const u=drive.signed(),remote=[...books.values()].filter(b=>!b.local);
 const linked=remote.filter(b=>b.owner===u?.owner);
 $('account').textContent=u?(u.email||'Google 연결됨')+' / '+(linked.length?linked.length+'개 작품 연결':'PC에서 ‘이 작품 연결’을 누르면 자동으로 가져옵니다.'):
  'PC와 같은 계정으로 로그인하면 연결한 작품을 자동으로 불러옵니다.';
 $('login').textContent=loggingIn?'로그인 중…':u?'계정 변경':'Google로 로그인';
 if(u?.memoryOnly)$('account').textContent+=' / 이 브라우저에서는 새로고침 후 다시 로그인해야 합니다.';
 $('login').disabled=!ready||loggingIn||network||transfer;
 expiryNotice();
 if(choiceScope!==(u?.owner||'')){choiceScope=u?.owner||'';localChoice.clear()}
 const choices=$('localChoices');choices.hidden=!u;
 if(view==='shelf'&&u){
    choices.replaceChildren('함께 내보낼 기기 전용 작품');
    for(const book of books.values())if(book.local){
      const row=document.createElement('label'),cb=document.createElement('input');
      cb.type='checkbox';cb.checked=localChoice.has(book.id);
      cb.onchange=()=>cb.checked?localChoice.add(book.id):localChoice.delete(book.id);
      row.append(cb,book.work);choices.append(row)
    }
 }
 $('backup').textContent=u?'선택 범위 내보내기':'전체 서재 내보내기';
 drawRescue(u);
 const b=active&&books.get(active.book);
 const local=view!=='shelf'&&b?.local;
 const visible=[...books.values()].filter(book=>book.local||!!u&&book.owner===u.owner);
 if(!u&&remote.length)$('account').textContent+=' Drive 사본은 원래 계정으로 로그인하면 다시 표시됩니다.';
 const issues=conflicts(new Set(visible.map(book=>book.id)));
 const current=view==='editor'&&issues.has(active.book+'/'+active.ep);
 const target=current?active:([...issues.values()].find(n=>view==='chapters'&&n.book===b?.id)||issues.values().next().value);
 $('conflict').hidden=!target;
 if(target){
   $('conflictText').textContent=current?'수정본이 겹쳐 읽기 전용입니다. 두 판본을 비교하세요.':
     '수정본 충돌 '+issues.size+'건 / '+books.get(target.book).work.slice(0,28)+' '+numberOf(target)+'화';
   $('review').onclick=async()=>{
     try{
       requireLibrary();await flush();
       const tips=heads(target.book,target.ep);
       if(tips.length>1)open(tips[0]);else render()
     }catch(e){fail(e)}
   }
 }
 // A competing version may arrive while a dialog or an IME composition is active.
 // Finish saving any in-progress draft before freezing this editor.
 if(current&&!compose&&!dirty&&!saving)title.readOnly=body.readOnly=true;
 $('save').disabled=!!current&&!dirty;
 $('history').textContent=current?'충돌 비교 목록':'이전 판본';
 $('backup').disabled=$('import').disabled=transfer||loggingIn;
 const refresh=$('refresh');
 refresh.hidden=!u||local||(view!=='shelf'&&b?.owner!==u.owner);
 refresh.disabled=!ready||network||!u||loggingIn||!navigator.onLine;
 refresh.setAttribute('aria-busy',String(network));
 $('logout').hidden=!u;$('logout').disabled=loggingIn||transfer;
 if(!dirty&&!saving){
  const unsent=!!u&&[...nodes.values()].some(x=>!x.sent&&!books.get(x.n.book)?.local&&books.get(x.n.book)?.owner===u.owner);
  if(issues.size)say('충돌 '+issues.size+'건',true);
  else if(local)say('이 기기에 저장됨');
  else if(u&&!navigator.onLine)say(unsent?'오프라인 / 전송 대기':'오프라인 / 기기 저장');
  else if(lastError)say('동기화 보류',true);
  else if(network)say('Drive 동기화 중');
  else if(unsent)say('기기 저장 / 전송 대기');
  else if(view==='editor'&&heads(active.book,active.ep)[0]?.id!==active.id)say('새 판본 반영 대기');
  else if(linked.length&&lastSync&&(view==='shelf'||b?.owner===u.owner))say('Drive 확인 '+new Date(lastSync).toTimeString().slice(0,8));
  else if(u&&!linked.length)say("Google 연결됨");
  else if(remote.length)say('기기 저장 / 연결 필요');
  else say('이 기기에 저장됨')
 }
 if(view==='editor')return;
 if(view==='shelf'){
  const shelf=$('books');shelf.replaceChildren();
  for(const b of visible.sort((a,b)=>Number(!!a.local)-Number(!!b.local))){
    const list=episodes(b.id),latest=list.slice().sort((a,b)=>b.at-a.at)[0];
    if(!latest)continue;
    const notes=(b.local?'이 기기 전용':'Drive')+' / 총 '+list.length+'화';
    shelf.append(button(b.work,notes,()=>chapters(b.id),'목록'));
    shelf.append(button(numberOf(latest,list)+'화  '+(latest.title||'제목 없음'),date(latest.at),()=>open(latest),issues.has(b.id+'/'+latest.ep)?'충돌 확인':'집필하기'))
  }
 }else if(view==='chapters'&&b){
  $('work').textContent=b.work;$('source').textContent=b.local?'이 기기 전용':'Google Drive';
  $('list').replaceChildren(...episodes(b.id).map((n,i)=>button((i+1)+'화  '+(n.title||'제목 없음'),date(n.at),()=>open(n),heads(n.book,n.ep).length>1?'충돌 확인':n.locked?'발행본':'집필')))
 }
}
function chapters(id){active=episodes(id)[0];screen('chapters');render()}
const segmenter=Intl.Segmenter?new Intl.Segmenter('ko',{granularity:'grapheme'}):null;
function charCount(value){
 const text=value.replace(/\r?\n/g,'');
 if(!/[\p{M}\u1100-\u11ff\u200d\u{10000}-\u{10ffff}]/u.test(text))return text.length;
 if(!segmenter)return Array.from(text).length;
 let len=0;for(const _ of segmenter.segment(text))len++;
 return len
}
function count(){
 $('count').textContent=charCount(body.value).toLocaleString('ko-KR')+' / '+(Number(books.get(active.book)?.goal||active.goal)||5000).toLocaleString('ko-KR')+'자'
}
function open(n){
 const book=books.get(n.book);
 if(!book.local&&book.owner!==drive.signed()?.owner){screen('shelf');render();return}
 const h=heads(n.book,n.ep);
 active=n;screen('editor');$('chapter').textContent=books.get(n.book).work+' / '+numberOf(n)+'화';
 title.value=n.title;body.value=n.body;body.scrollTop=0;
 title.readOnly=body.readOnly=n.locked||h.length>1;
 $('split').hidden=true;dirty=false;count();render();
 if(h.length>1){warn(lastError);compare()}
 else if(n.locked)warn('발행본입니다. PC에서 잠금을 풀어 주세요.');else warn(lastError)
}
const journal='storydot.mobile.draft';
function journalKey(n){
 let key=journal+'.'+n.book+'.'+n.ep;
 // Preserve a failed recovery even when IndexedDB has no space for a rescue copy.
 while([...rescued.values()].some(r=>r.key===key))key+='.new';
 return key
}
const normalizeText=s=>s.replace(/\r\n?|\u2028|\u2029/g,'\n');
const tooLong=s=>s.length>400000&&Array.from(s).length>400000;
function normalizeEditor(){
 if(/[\u2028\u2029]/.test(title.value))title.value=title.value.replace(/[\u2028\u2029]/g,' ');
 const v=body.value;
 if(!/[\r\u2028\u2029]/.test(v))return;
 const a=body.selectionStart,b=body.selectionEnd;
 body.value=normalizeText(v);body.setSelectionRange(a,b)
}
function input(){
 if(!available()||!active||body.readOnly)return;
 peerEdit={scope:active.book+'/'+active.ep,at:Math.floor(Date.now()/1000)};
 if(!compose)normalizeEditor();
 seq++;dirty=true;say('기기 저장 중');
 const draft={...active,title:title.value,body:body.value};
 try{localStorage.setItem(journalKey(active),JSON.stringify(draft))}catch{warn('임시 저장 공간이 부족합니다. 기기 저장 완료를 확인하세요.')}
 $('split').hidden=!tooLong(draft.body);
 if(!$('split').hidden)warn('회차당 40만 자를 초과했습니다. TXT로 원문을 보관하거나 나눠 보관하세요.');
 clearTimeout(timer);if(!compose)timer=setTimeout(()=>flush().catch(fail),800);
 if(body.value.length<15000)count()
}
for(const f of [body,title]){
 f.addEventListener('input',input);
 f.addEventListener('compositionstart',()=>{compose=true;clearTimeout(timer)});
 f.addEventListener('compositionend',()=>{compose=false;input()});
 f.addEventListener('blur',()=>{if(compose){compose=false;input()}})
}
async function commit(){
 normalizeEditor();
 if(tooLong(body.value))throw Error('회차당 40만 자까지 저장할 수 있습니다. TXT 보관 또는 나눠 보관을 선택하세요.');
 const v=seq,old=active;
 if(old.body!==body.value||old.title!==title.value){
  const n={...old,id:uid(),prev:[old.id],at:Date.now(),title:title.value,body:body.value};
  const x=await row(n);await write({nodes:[x]},true);
  nodes.set(x.id,x);active=n;
 }
 if(seq===v){
  dirty=false;
  try{localStorage.removeItem(journalKey(old))}catch{}
 }else try{localStorage.setItem(journalKey(active),JSON.stringify({...active,title:title.value,body:body.value}))}catch{}
}
async function flush(){
 requireLibrary();
 while(dirty||saving){
   if(compose)throw Error('입력 중인 글자를 확정한 후 다시 저장하세요. 임시 원고는 기기에 유지합니다.');
   if(!saving)saving=commit().finally(()=>{saving=null});
   await saving;
 }
 if(view==='editor')count();
 render()
}
const rescued=new Map();
async function recover(){
 let keys;
 try{keys=Object.keys(localStorage).filter(k=>k===journal||k.startsWith(journal+'.'))}
 catch{warn('임시 저장소를 읽지 못했습니다. 기존 서재를 유지합니다.');return}
 for(const key of keys){
  let raw,x;
  try{
   raw=localStorage.getItem(key);if(!raw)continue;
   x=JSON.parse(raw);
   const base=nodes.get(x.id)?.n;
   if(!base||base.book!==x.book||base.ep!==x.ep||typeof x.title!=='string'||typeof x.body!=='string')throw Error();
   x.title=x.title.replace(/[\u2028\u2029]/g,' ');
   const text=normalizeText(x.body),tips=heads(base.book,base.ep);
   if(!tips.some(t=>t.body===text&&t.title===x.title)){
     if(tips.some(t=>t.locked)||tooLong(text))throw Error();
     const y=await row({...base,title:x.title,body:text,at:Date.now(),id:uid(),prev:[base.id]});
     await write({nodes:[y]},true);nodes.set(y.id,y);warn('마지막 미저장 문장을 복구했습니다. 판본을 확인하세요.')
   }
   localStorage.removeItem(key)
  }catch{
   // Keep unrecoverable drafts out of the next autosave's slot.
   if(!raw)continue;
   const id='rescue-'+uid(),record={id,book:typeof x?.book==='string'?x.book:null,raw};
   try{
     await write({meta:[record]},true);rescued.set(id,record);localStorage.removeItem(key)
   }catch{
     if(!rescued.has(id))rescued.set(id,{...record,key})
   }
  }
 }
}
async function splitCopy(x){
 requireLibrary();
 const work=String(x.work||'임시 원고').slice(0,200)+' (복구)',b={id:uid(),local:true,work};
 const chars=Array.from(normalizeText(x.body)),rows=[];
 for(let i=0;i<chars.length||i===0;i+=400000){
   const n=documentOf(work,b.id,uid(),rows.length+1);
   n.title=x.title;n.body=chars.slice(i,i+400000).join('');
   rows.push(await row(n))
 }
 await write({books:[b],nodes:rows},true);
 books.set(b.id,b);for(const x of rows)nodes.set(x.id,x);
 return b
}
function drawRescue(u){
 const panel=$('rescue'),container=$('rescueRows');
 panel.hidden=true;container.replaceChildren();
 if(view!=='shelf')return;
 for(const r of rescued.values()){
   const b=books.get(r.book);
   if(!b||(!b.local&&(!u||b.owner!==u.owner)))continue;
   panel.hidden=false;
   let x;try{x=JSON.parse(r.raw)}catch{}
   const line=document.createElement('div'),save=document.createElement('button');
   save.textContent='임시 원문 TXT';
   save.onclick=()=>{
    if(!b.local&&b.owner!==drive.signed()?.owner){render();return}
    download('\ufeff'+(typeof x?.body==='string'?String(x.title||'')+'\r\n\r\n'+x.body:r.raw),'스토리닷-임시-'+Date.now()+'.txt')
   };
   line.append(b.work,save);
   if(typeof x?.body==='string'){
    const copy=document.createElement('button');copy.textContent='기기 전용으로 복구';
    copy.onclick=async()=>{
     if(copy.disabled)return;copy.disabled=true;
     try{
       if(!b.local&&b.owner!==drive.signed()?.owner)throw Error('다시 로그인하세요.');
       const restored=await splitCopy(x);
       if(r.key){if(localStorage.getItem(r.key)===r.raw)localStorage.removeItem(r.key)}
       else await new Promise((ok,no)=>{
          const tx=db.transaction('meta','readwrite');tx.objectStore('meta').delete(r.id);tx.oncomplete=ok;tx.onabort=no
       });
       rescued.delete(r.id);chapters(restored.id);warn('별도 작품으로 복구했습니다. 원본도 남아 있습니다.')
     }catch(e){copy.disabled=false;fail(e)}
    };
    line.append(copy)
   }
   container.append(line)
 }
}
function download(value,name,type='text/plain'){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([value],{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
function compare(){
 requireLibrary();
 const tips=heads(active.book,active.ep),conflict=tips.length>1;
 $('heading').textContent=conflict?'수정본이 겹칩니다':'이전 판본';
 const box=$('choices');box.replaceChildren();
 const list=conflict?tips:versions(active.book,active.ep);
 for(const n of list){
   const b=button(n.title||'제목 없음',date(n.at)+' / '+charCount(n.body).toLocaleString('ko-KR')+'자',()=>{
     const pre=document.createElement('pre');pre.textContent=n.title+'\n\n'+n.body;
     const use=document.createElement('button');use.className='solid';use.textContent=conflict?'이 판본 선택':'이 판본 복원';
     use.disabled=!!tips.find(t=>t.locked);
     const actions=document.createElement('div');actions.className='bar';
     const apply=document.createElement('button');apply.className='solid';apply.textContent='새 판본으로 저장';
     apply.onclick=async()=>{
       if(resolving)return;
       resolving=true;apply.disabled=$('dismiss').disabled=true;
       try{
        requireLibrary();
        const live=heads(active.book,active.ep);
        if(live.length!==tips.length||live.some(t=>t.locked||!tips.some(p=>p.id===t.id)))throw Error('판본이 변경됐습니다. 다시 비교하세요.');
        const v={...active,title:n.title,body:n.body,prev:tips.map(t=>t.id),id:uid(),at:Date.now()};
        const x=await row(v);await write({nodes:[x]},true);nodes.set(x.id,x);modal.close();open(v)
       }catch(e){note.textContent=e.message;fail(e)}
       finally{resolving=false;apply.disabled=$('dismiss').disabled=false}
     };
     const note=document.createElement('p');
     const back=document.createElement('button');back.textContent='목록으로';back.onclick=()=>{if(!resolving)compare()};
     use.onclick=()=>{
       note.textContent='선택한 내용으로 새 판본을 저장합니다. 이전 판본도 모두 남습니다.';
       actions.className='confirm';actions.replaceChildren(note,back,apply);apply.focus()
     };
     const copy=document.createElement('button');copy.textContent='TXT 보관';copy.onclick=()=>download('\ufeff'+pre.textContent,'스토리닷-판본.txt');
     actions.append(back,copy,use);box.replaceChildren(pre,actions)
   },'비교');
   box.append(b)
 }
 if(!modal.open)modal.showModal()
}
function refreshCurrent(){
 if(!ready||blocked||view!=='editor'||!active||dirty||saving||compose||modal.open||resolving)return;
 const b=books.get(active.book);
 if(!b||b.local||b.owner!==drive.signed()?.owner)return;
 const tips=heads(b.id,active.ep);
 if(!tips.length)return;
 if(tips[0].id!==active.id||body.readOnly!==(tips.length>1||tips[0].locked))open(tips[0]);
 else{$('chapter').textContent=b.work+' / '+numberOf(active)+'화';count()}
}
modal.addEventListener('close',refreshCurrent);
async function sync(){
 if(!ready||blocked)return;
 if(network||loggingIn||!drive.signed()||compose||modal.open||!navigator.onLine){render();return}
 network=true;lastError='';render();
 try{
  const auth=drive.signed();
  await flush();
  if(!auth||auth!==drive.signed())return;
  const directory=await drive.catalogue(auth);
  const items=new Map([...books.values()].filter(b=>!b.local&&b.owner===auth.owner).map(b=>[b.id,b]));
  const warnings=[];
  for(const [key,d] of directory){
    if(!d){warnings.push('공유 중이거나 중복된 폴더가 있어 해당 작품을 건너뛰었습니다.');continue}
    if(books.has(key)&&!items.has(key)){warnings.push('소유자가 다른 작품은 가져오지 않았습니다.');continue}
    if(!items.has(key))items.set(key,d)
  }
  for(const b of items.values()){
   if(auth!==drive.signed())throw Error('다시 로그인하세요.');
   try{
    const rows=[...nodes.values()].filter(x=>x.n.book===b.id);
    const batch=await drive.exchange(auth,b,rows,directory,received=>{
      const all=new Map(rows.map(x=>[x.id,x]));
      for(const x of received){
        const z=decode(x);
        if(z.n.book!==b.id||(nodes.has(z.id)&&nodes.get(z.id).raw!==z.raw))
          throw Error('판본이 다른 작품이나 기존 기록과 일치하지 않아 전송을 보류합니다.');
        if(all.has(z.id)&&all.get(z.id).raw!==z.raw)throw Error('중복된 판본 번호입니다.');
        all.set(z.id,z)
      }
      validateShelf([b],[...all.values()])
    });
    if(auth!==drive.signed())throw Error('다시 로그인하세요.');
    if(!batch.length&&!rows.length)throw Error('PC에서 첫 판본을 저장한 뒤 다시 동기화하세요.');
    if(!batch.length){if(active?.book===b.id)refreshCurrent();continue}
    const g=new Map(nodes),incoming=[];
    for(const x of batch){
      const z=decode(x);
      if(z.n.book!==b.id||(g.has(z.id)&&g.get(z.id).raw!==z.raw))throw Error('다른 판본과 일치하지 않습니다.');
      g.set(z.id,z);incoming.push(z)
    }
    const latest=incoming.map(x=>x.n).sort((a,b)=>b.at-a.at)[0];
    const updated={...b};
    for(const {n} of incoming){
      if(Number.isSafeInteger(n.workRevision)&&n.workRevision>(updated.workRevision||0)){
        updated.workRevision=n.workRevision;updated.work=n.work;updated.goal=n.goal;
      }
    }
    if(!updated.workRevision)updated.work=latest?.work||b.work;
    // New folders only get their work title from the first received version.
    // Validate the resulting shelf, including disconnected cycles, before writing.
    validateShelf([updated],[...g.values()].filter(x=>x.n.book===b.id));
    await write({nodes:incoming,books:[updated]});
    books.set(b.id,updated);for(const x of incoming)nodes.set(x.id,x);
    if(active?.book===b.id)refreshCurrent();
   }catch(e){
     if(auth!==drive.signed()||e.name==='TypeError')throw e;
     warnings.push(e.message||'작품 동기화 보류')
   }
  }
  lastError=warnings[0]||'';
  if(!lastError)lastSync=Date.now();
  if(!dirty&&(view!=='editor'||!body.readOnly))warn(lastError)

 }catch(e){lastError=e.name==='TypeError'?'Drive 연결을 확인하세요. 기기 사본을 유지합니다.':e.message;warn(lastError)}
 finally{network=false;render()}
}
function bind(id,fn){
 $(id).onclick=async()=>{
   if(id!=='txt'&&!available())return;
   try{await fn()}catch(e){fail(e)}
 }
}
bind('home',async()=>{await flush();screen('shelf');render()});
bind('state',async()=>{if(view!=='shelf'){await flush();screen('shelf');render()}else await sync()});
const newWork=$('newWork'),newTitle=$('newTitle'),newHint=$('newHint');
const hintDefault=newHint.textContent;
bind('create',()=>{
 newTitle.value='';newHint.textContent=hintDefault;newWork.showModal();newTitle.focus()
});
bind('cancelNew',()=>{if(!creating)newWork.close()});
newWork.oncancel=e=>{if(creating)e.preventDefault()};
modal.oncancel=e=>{if(resolving)e.preventDefault()};
$('newForm').onsubmit=async e=>{
 e.preventDefault();
 if(!available()||creating||!newWork.open||e.isComposing)return;
 const t=newTitle.value.trim();
 if(!t){newHint.textContent='공백 외에 제목을 입력하세요.';newTitle.focus();return}
 creating=true;newTitle.readOnly=$('cancelNew').disabled=$('submitNew').disabled=true;
 try{await create(t);newWork.close();title.focus()}
 catch(err){newHint.textContent=err.message||'작품을 저장하지 못했습니다.'}
 finally{creating=false;newTitle.readOnly=$('cancelNew').disabled=$('submitNew').disabled=false}
};
bind('add',async()=>{
 if(view!=='chapters'||$('add').disabled)return;
 $('add').disabled=true;
 try{
   const b=books.get(active.book),list=episodes(b.id),pos=Math.max(list.length,...list.map(n=>n.pos))+1;
   const n=documentOf(b.work,b.id,uid(),pos);n.goal=b.goal||active.goal;n.workRevision=b.workRevision||0;
   const x=await row(n);await write({nodes:[x]},true);nodes.set(x.id,x);
   if(view==='chapters'&&active.book===b.id){open(n);title.focus()}else render()
 }finally{$('add').disabled=false}
});
bind('chapter',async()=>{
 await flush();
 const b=books.get(active.book);
 if(!b.local&&b.owner!==drive.signed()?.owner){screen('shelf');render();return}
 chapters(active.book)
});
bind('save',async()=>{await flush();if(!books.get(active.book).local)await sync()});
bind('history',async()=>{await flush();compare()});
bind('dismiss',()=>{if(!resolving)modal.close()});
bind('txt',()=>download('\ufeff'+title.value+'\r\n\r\n'+body.value,'스토리닷-'+Date.now()+'.txt'));
bind('split',async()=>{
 if(!dirty||saving||compose||!tooLong(body.value))return;
 const x={...active,title:title.value,body:body.value};
 clearTimeout(timer);$('split').disabled=title.readOnly=body.readOnly=true;
 try{
   const restored=await splitCopy(x);
   dirty=false;try{localStorage.removeItem(journalKey(x))}catch{}
   chapters(restored.id);warn('기기 전용 새 작품에 나눠 보관했습니다. 원래 작품은 이전 저장본을 유지합니다.')
 }finally{$('split').disabled=title.readOnly=body.readOnly=false}
});
const maxBackup=256*1024*1024;
function checkSize(bytes,max=maxBackup){
 if(bytes>max)throw Error('백업 한도 '+max/1048576+'MiB를 넘었습니다. 기기 데이터를 유지하고 중요한 회차는 TXT로도 보관하세요.')
}
function validateShelf(list,rows){
 const invalid=()=>{throw Error('불완전한 서재입니다. 원고나 기존 백업을 지우지 마세요.')};
 const ids=new Set(),used=new Set(),g=new Map(),owners=new Map();
 if(!list.length||!rows.length)invalid();
 for(const b of list){
   if(!valid(b.id)||ids.has(b.id)||typeof b.work!=='string')invalid();
   ids.add(b.id)
 }
 for(const {n} of rows){
   if(!ids.has(n.book)||g.has(n.id)||(owners.has(n.ep)&&owners.get(n.ep)!==n.book))invalid();
   owners.set(n.ep,n.book);used.add(n.book);g.set(n.id,n)
 }
 if(used.size!==ids.size)invalid();
 // Check all ancestors, even disconnected cycles, without recursive stack limits.
 const done=new Set(),visiting=new Set();
 for(const key of g.keys()){
   const stack=[key];
   while(stack.length){
     const k=stack.pop();if(done.has(k))continue;
     if(visiting.has(k)){visiting.delete(k);done.add(k);continue}
     visiting.add(k);stack.push(k);
     const n=g.get(k);
     for(const parent of n.prev){
       if(g.get(parent)?.ep!==n.ep||visiting.has(parent))invalid();
       if(!done.has(parent))stack.push(parent)
     }
   }
 }
}
async function archive(auth=drive.signed(),selected=new Set()){
 const list=[...books.values()].filter(b=>b.local?(!auth||selected.has(b.id)):!!auth&&b.owner===auth.owner).map(b=>({id:b.id,work:b.work}));
 const allowed=new Set(list.map(b=>b.id)),rows=[...nodes.values()].filter(x=>allowed.has(x.n.book));
 if(!list.length)throw Error('내보낼 작품이 없습니다. 기기 전용 작품을 선택하거나 연결 계정을 확인하세요.');
 validateShelf(list,rows);
 const header={schema:2,books:list,count:rows.length};
 const parts=[JSON.stringify(header)+'\n'];
 let size=0;
 for(const x of rows){
   if(x.id!==x.n.id||x.name!==await drive.filename(x.raw))throw Error('판본 확인값이 다릅니다. 이전 백업을 보관하세요.');
   const line=JSON.stringify(decode(x).n)+'\n';
   size+=new TextEncoder().encode(line).length;checkSize(size);parts.push(line)
 }
 const blob=new Blob(parts,{type:'application/x-ndjson'});parts.length=0;checkSize(blob.size);
 if(typeof CompressionStream==='undefined'||typeof DecompressionStream==='undefined')return [blob,'.jsonl',blob.type];
 const compressed=await new Response(blob.stream().pipeThrough(new CompressionStream('gzip'))).blob();
 const reader=compressed.stream().pipeThrough(new DecompressionStream('gzip')).getReader();
 let offset=0;
 try{
   for(;;){
     const {done,value}=await reader.read();if(done)break;
     const expected=new Uint8Array(await blob.slice(offset,offset+value.length).arrayBuffer());
     if(expected.length!==value.length||value.some((byte,i)=>byte!==expected[i]))throw Error('압축한 내용이 원고와 일치하지 않습니다.');
     offset+=value.length
   }
   if(offset!==blob.size)throw Error('압축 백업 검증에 실패했습니다.')
 }finally{await reader.cancel().catch(()=>{})}
 return [compressed,'.jsonl.gz','application/gzip']
}
bind('backup',async()=>{
 if(transfer)return;
 transfer=true;render();
 try{
  await flush();requireLibrary();
  const auth=drive.signed();
  const [blob,ext,type]=await archive(auth,new Set(localChoice));
  if(auth!==drive.signed())throw Error('로그인 상태가 변경됐습니다. 범위를 다시 확인해 주세요.');
  requireLibrary();download(blob,'스토리닷-'+Date.now()+ext,type)
 }finally{transfer=false;render()}
});
bind('import',()=>$('file').click());
async function restoreShelf(file){
 checkSize(file.size,maxBackup+1048576);
 const remap=new Map(),id=k=>{if(!remap.has(k))remap.set(k,uid());return remap.get(k)};
 const bs=[],rows=[],bookIds=new Set(),g=new Map(),owners=new Map(),used=new Set();
 const invalid=()=>{throw Error('불완전한 백업입니다. 기존 서재를 유지합니다.')};
 function index(list){
   if(!Array.isArray(list)||!list.length)invalid();
   for(const b of list){
     if(!valid(b.id)||bookIds.has(b.id)||typeof b.work!=='string')invalid();
     bookIds.add(b.id);bs.push({id:id(b.id),work:b.work+' (복구)',local:true})
   }
 }
 async function version(raw){
   const {n}=decode({raw});
   if(!bookIds.has(n.book)||g.has(n.id)||(owners.has(n.ep)&&owners.get(n.ep)!==n.book))invalid();
   owners.set(n.ep,n.book);used.add(n.book);
   g.set(n.id,{ep:n.ep,prev:n.prev});
   rows.push(await row({...n,id:id(n.id),ep:id(n.ep),book:id(n.book),prev:n.prev.map(id)}))
 }
 const sig=new Uint8Array(await file.slice(0,2).arrayBuffer());
 const gzip=sig[0]===31&&sig[1]===139;
 if(!gzip&&!file.name.toLowerCase().endsWith('.jsonl')){
   checkSize(file.size,maxBackup/2);
   const d=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()));
   if(d.schema!==1||!Array.isArray(d.versions))invalid();
   index(d.books);
   for(const raw of d.versions)await version(raw)
 }else{
   if(gzip&&typeof DecompressionStream==='undefined')throw Error('Chrome을 업데이트한 뒤 다시 시도하세요.');
   const stream=gzip?file.stream().pipeThrough(new DecompressionStream('gzip')):file.stream();
   const reader=stream.getReader(),decoder=new TextDecoder('utf-8',{fatal:true});
   let size=0,tail='',header;
   try{
     for(;;){
       const {done,value}=await reader.read();if(done)break;
       size+=value.length;checkSize(size);
       const lines=(tail+decoder.decode(value,{stream:true})).split('\n');tail=lines.pop();
       for(const line of lines){
         if(!header){header=JSON.parse(line);if(header.schema!==2)invalid();index(header.books)}
         else await version(line)
       }
     }
     if(tail||decoder.decode()||!header||header.count!==rows.length)invalid()
   }finally{await reader.cancel().catch(()=>{})}
 }
 if(used.size!==bs.length)invalid();
 validateShelf(bs,rows);
 await write({books:bs,nodes:rows},true);
 for(const b of bs)books.set(b.id,b);for(const x of rows)nodes.set(x.id,x);
}
$('file').onchange=async e=>{
 if(!available()||transfer||!e.target.files.length)return;
 transfer=true;render();
 try{
  const file=e.target.files[0];if(!file)return;
  await flush();await restoreShelf(file);
  render();warn('기존 원고를 유지하고 별도 사본을 복구했습니다.')
 }catch(e){fail(e instanceof TypeError||e instanceof SyntaxError?Error('백업 파일을 읽지 못했습니다. 기존 서재를 유지합니다.'):e)}
 finally{transfer=false;$('file').value='';$('backup').disabled=$('import').disabled=!available()}
};
bind('login',async()=>{
 if(network||loggingIn)return;
 loggingIn=true;render();warn('');
 try{
   if(!window.google?.accounts?.oauth2)await drive.loadGoogle();
   drive.forget();lastSync=0;lastError='';
   await drive.login()
 }finally{loggingIn=false;render()}
 await sync()
});
bind('refresh',async()=>{
 if(network||loggingIn||blocked)return;
 if(compose){document.activeElement?.blur()}
 await flush();
 if(!drive.signed()){warn('기기에 저장했습니다. 서재에서 같은 계정으로 다시 로그인하세요.');return}
 await sync()
});
bind('logout',()=>{drive.forget();lastSync=0;lastError='';render();warn('Google 연결을 닫았습니다. 기기에 저장된 사본은 남습니다.')});
window.addEventListener('offline',()=>{if(ready)render()});
window.addEventListener('online',()=>{drive.loadGoogle().catch(()=>{});sync()});
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
document.addEventListener('visibilitychange',()=>{if(!available())return;if(document.hidden)flush().catch(fail);else sync()});
async function start(){
 await initDB();
 for(const b of await all('books'))books.set(b.id,b);
 for(const x of await all('nodes'))nodes.set(x.id,decode(x));
 for(const x of await all('meta'))if(String(x.id).startsWith('rescue-'))rescued.set(x.id,x);
 if(!books.size&&!nodes.size)await create('달을 배달하는 우체국',true);
 validateShelf([...books.values()],[...nodes.values()]);
 await drive.restore(db);await recover();
 if(blocked||!ownsLock)return;
 ready=true;screen('shelf');render();$('home').disabled=$('state').disabled=false;
 if(navigator.onLine){
  drive.loadGoogle().catch(()=>{});
  if(drive.signed())sync()
 }
 setInterval(()=>{if(!document.hidden)sync()},18000);
 setInterval(pulse,1000);
 for(const event of ['online','offline','visibilitychange'])window.addEventListener(event,pulse);
 setInterval(()=>{if(available()&&!document.hidden){expiryNotice();if(choiceScope&&!drive.signed())render()}},15000);
 $('offline').textContent='오프라인 준비 중';
 try{
   if(!navigator.serviceWorker)throw Error('이 브라우저에서 오프라인 설치를 지원하지 않습니다.');
   const reg=await navigator.serviceWorker.register('./sw.js');

   await Promise.race([navigator.serviceWorker.ready,new Promise((_,reject)=>setTimeout(()=>reject(Error('필요한 파일을 저장하지 못했습니다.')),20000))]);
   $('offline').textContent='오프라인 편집기 준비됨 / 이 브라우저에서 다시 여세요.';
   navigator.storage.persist?.().catch(()=>{})
 }catch(e){
   const reason=e?.name==='SecurityError'?'브라우저 또는 사이트에서 오프라인 설치를 차단했습니다.':
      e?.name==='TypeError'?'오프라인 설치를 시작할 수 없습니다.':e?.message;
   $('offline').textContent='오프라인 준비 실패 / '+(reason||'연결을 확인하세요.')+' 인터넷을 연결한 상태에서 다시 여세요. 기기 저장 원고는 아래에서 내보낼 수 있습니다.'
 }
}
function lockout(status='다른 탭 사용 중',message='먼저 열어 둔 스토리닷 탭에서 저장을 확인하고 그 탭을 닫은 뒤 새로고침하세요.'){
 blocked=true;ready=false;ownsLock=false;clearTimeout(timer);
 for(const d of [modal,newWork])if(d.open)d.close();
 for(const id of ['shelf','chapters','refresh','conflict'])$(id).hidden=true;
 for(const b of document.querySelectorAll('button,input,textarea'))if(b.id!=='txt')b.disabled=true;
 say(status,true);warn(message)
}
if(!navigator.locks?.request)lockout('잠금 사용 불가','원고 보호를 위해 편집과 백업을 중지했습니다. 최신 Chrome에서 같은 주소를 열어 주세요.');
else navigator.locks.request('storydot-editor',{ifAvailable:true},async lock=>{
 if(!lock)return lockout();
 ownsLock=true;
 await start();
 return new Promise(()=>{})
}).catch(e=>lockout('서재 확인 필요',e.message||'사이트 데이터를 지우지 말고 저장 공간과 권한을 확인하세요.'));

