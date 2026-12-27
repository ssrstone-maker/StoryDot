'use strict';
const el=id=>document.getElementById(id);
const body=el('body'), title=el('title'), diff=el('diff');
const rand=n=>Array.from(crypto.getRandomValues(new Uint8Array(n)),v=>v.toString(16).padStart(2,'0')).join('');
let token=location.hash.slice(1);
history.replaceState(null,'','/');
let key=rand(32), scope='', base, info, sending=false, composing=false, stopped=false, displaced=false;
let inFlight=null, localOK=true, conflict=null, action=null, when=0, savedAt='', edited=0, lastRecord=null;
const id='storydot:';
try {
  if(!token)key=sessionStorage.getItem(id+'key')||key;
  sessionStorage.setItem(id+'key',key);
} catch {}
const doc=()=>({title:title.value,body:body.value});
const equal=(a,b)=>a.title===b.title && a.body===b.body;
const dirty=()=>!!base&&!equal(doc(),base);
const show=(s,warn=false)=>{el('status').textContent=s;el('status').className=warn?'warn':''};
function file(d){
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob(['\ufeff',d.title,'\r\n\r\n',d.body],{type:'text/plain;charset=utf-8'}));
  a.download='스토리닷-'+Date.now()+'.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),20000);
}
function stored(k){
  try{return JSON.parse(localStorage.getItem(id+k))}catch{return null}
}
function backup(d){
  if(!d || !scope)return;
  try{localStorage.setItem(id+scope+':prior',JSON.stringify(d))}catch{}
}
function guard(){
  el('warning').textContent=!localOK?'기기 저장 불가. 탭을 닫지 말고 TXT로 보관하세요.':
      info?.locked?'발행본 잠금 / PC에서 퇴고로 전환하세요.':
      stopped?'PC 연결 종료 / 휴대폰 초안을 TXT로 보관한 뒤 같은 회차에서 다시 연결하세요.':'';
}
function persist(){
  if(!scope||displaced)return;
  try{
    const k=id+scope;
    if(localStorage.getItem(k)!==lastRecord){
      stopped=displaced=true;
      throw new Error('another tab');
    }
    const value=dirty()||action?JSON.stringify({base,doc:doc(),action}):null;
    if(value===null)localStorage.removeItem(k);else localStorage.setItem(k,value);
    lastRecord=value;localOK=true;
  }catch{localOK=false}
  guard();
}
function rescue(){
  try{
    const files=Object.keys(localStorage).filter(k=>k.startsWith(id)&&!k.endsWith(':prior'));
    el('rescue').hidden=!files.length;
    el('rescue').onclick=()=>{
      for(const k of files){
        let d=JSON.parse(localStorage.getItem(k));
        if(d?.doc&&confirm('미전송 초안 저장\n'+d.doc.title+'\n'+d.doc.body.slice(0,80)))file(d.doc);
      }
    };
  }catch{}
}
const segment=typeof Intl.Segmenter==='function'?new Intl.Segmenter('ko',{granularity:'grapheme'}):null;
let counter;
function counts(){
  if(!info)return;
  let text=body.value;
  if(!info.nl)text=text.replace(/\n/g,'');
  if(!info.spaces)text=text.replace(/[^\S\n]/gu,'');
  let n=text.length;
  if(segment&&/[\p{M}\u1100-\u11ff\u200d\u{10000}-\u{10ffff}]/u.test(text)){
    n=0;for(const _ of segment.segment(text))n++;
  }
  el('count').textContent=n.toLocaleString()+' / '+info.goal.toLocaleString()+'자';
}
function lock(){
  title.readOnly=body.readOnly=!!(info.locked||conflict||action?.op==='new');
  el('save').textContent=conflict?'비교하기':'지금 저장';
}
function update(d){
  const caret=body.selectionStart,top=body.scrollTop;
  if(title.value!==d.title)title.value=d.title;
  if(body.value!==d.body){
    body.value=d.body;body.setSelectionRange(caret,caret);body.scrollTop=top;
  }
  counts();
}
function input(){
  // Undo may bring the text back to its old base before the previous write is acknowledged.
  // Retain it as an explicit edit even if that acknowledgement is lost.
  if(inFlight&&!dirty()&&!equal(inFlight,base))base=inFlight;
  edited++;when=Date.now();persist();clearTimeout(counter);counter=setTimeout(counts,130);
  show(localOK?'휴대폰에 임시 저장':'저장 대기',!localOK);
}
for(const field of [title,body]){
  field.addEventListener('input',e=>{if(e.isComposing)composing=true;input()});
  field.addEventListener('compositionstart',()=>{composing=true});
  field.addEventListener('compositionend',()=>{composing=false;input()});
  field.addEventListener('blur',()=>{if(composing){composing=false;input()}});

}
function opened(r){
  scope=r.scope;info=r;base=r.doc;
  el('pair').hidden=true;el('page').hidden=false;
  try{lastRecord=localStorage.getItem(id+scope)}catch{localOK=false}
  let old=stored(scope);
  action=old?.action||null;
  if(old?.base&&old.doc){
    if(action?.op==='note')el('memo').value=action.note;
    base=old.base;update(old.doc);show('미전송 초안 대조 중');
  }else {update(r.doc);show('PC 연결됨')}
  lock();guard();
}
function compare(r){
  conflict=r;
  el('why').textContent=(r.locked?'발행본입니다. PC에서 잠금을 푼 뒤 다시 연결하세요. ':'')+'두 판본 모두 PC의 이전 원고에 보관했습니다. 적용할 원고를 선택하세요.';
  el('takePhone').disabled=r.locked;
  el('pc').textContent=r.doc.title+'\n'+r.doc.body;
  el('phone').textContent=title.value+'\n'+body.value;
  lock();show('판본 선택 필요',true);
  if(!diff.open)diff.showModal();
}
function resolve(which){
  if(sending||!conflict||!confirm('선택한 판본으로 양쪽 원고를 맞출까요?'))return;
  sync(which);
}
function end(){
  stopped=true;show('재연결 필요',true);guard();el('save').textContent='TXT 보관';
  el('hello').textContent='PC에서 QR을 다시 열어 주세요';
  el('hint').textContent='같은 회차를 열고 휴대폰 연결을 선택한 뒤 새 QR을 스캔하세요.';
  el('code').textContent='';rescue();
}
async function sync(resolve=''){
  if(sending||stopped||composing||(conflict&&!resolve))return;
  sending=true;
  const seq=edited, sent=doc(), task=action;
  const payload=task?{...task,scope}:dirty()||resolve?
      {op:'write',scope,base,doc:sent,resolve,rev:conflict?.rev}:{op:'read'};
  inFlight=payload.op==='write'?sent:null;
  const ac=new AbortController(), timeout=setTimeout(()=>ac.abort(),9000);
  try{
    const resp=await fetch('/sync',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({...payload,key,token}),signal:ac.signal,redirect:'error'});
    if(resp.status===413){show('원고가 큽니다. TXT로 보관하세요',true);return}
    if(!resp.ok)throw Error();
    const r=await resp.json();
    if(r.state==='expired'||r.state==='changed'){end();return}
    if(r.state==='wait'){
      token='';el('hello').textContent='PC에서 번호를 확인해 주세요';el('code').textContent=r.code;
      el('hint').textContent='PC와 번호가 같으면 PC에서 연결을 승인하세요.';show('승인 대기');return;
    }
    if(r.state==='busy'){show('PC 편집 중 / 대기');return}
    if(!r.doc){show(r.state==='invalid'?'입력 확인 필요 / TXT로 보관':'PC 저장 실패 / 재시도 중',true);return}
    token='';
    if(stopped)return;
    if(scope&&r.scope!==scope&&task?.op!=='new'){end();return}
    el('book').textContent=r.work+'   /   제'+r.pos+'화';
    if(!scope){opened(r);return}
    if(r.state==='stale'){
      action=null;persist();lock();show('PC 변경됨 / 다시 확인',true);
      if(task?.op==='note')alert('PC 원고가 변경되어 메모를 보내지 않았습니다. 메모를 복사하고 위치를 다시 확인하세요.');
      return;
    }
    if(task){
      action=null;persist();lock();
      if(task.op==='new'){
        opened(r);show('새 회차 추가됨');return;
      }
      if(task.op==='note'){el('notes').close();el('memo').value='';show('메모 저장 완료');return}
    }
    // Never replace a newer edit or an in-progress keyboard composition with a late reply.
    if(seq!==edited||composing){
      if(payload.op==='write'&&r.state==='ok'){base=sent;persist()}
      return;
    }
    info=r;
    if(r.state==='conflict'){compare(r);return}
    if(conflict){conflict=null;diff.close()}
    if(!equal(sent,r.doc))backup(sent);
    base=r.doc;update(r.doc);persist();lock();
    savedAt=new Date().toLocaleTimeString('ko-KR',{hour:'2-digit',minute:'2-digit',hour12:false});
    show('PC 저장 완료  '+savedAt);
  }catch{show(scope?(localOK?'연결 끊김 / 기기 보관 중':'연결 끊김 / TXT 보관 필요'):'연결 재시도 중',true)}
  finally{inFlight=null;sending=false;clearTimeout(timeout)}
}
el('takePC').onclick=()=>resolve('pc');el('takePhone').onclick=()=>resolve('phone');
el('save').onclick=()=>stopped?file(doc()):conflict?compare(conflict):sync();
el('more').onclick=()=>{
  el('previous').disabled=!stored(scope+':prior');
  el('tools').showModal();
};
el('previous').onclick=()=>file(stored(scope+':prior'));
el('back').onclick=()=>el('tools').close();
el('export').onclick=el('copy').onclick=()=>file(doc());
function ready(){
  if(sending||dirty()||conflict||stopped||action||!localOK){alert('먼저 PC 저장 완료를 확인해 주세요.');return false}
  return true;
}
el('new').onclick=()=>{
  if(!ready()||!confirm('같은 작품 끝에 새 회차를 만들고 연결을 옮길까요?'))return;
  el('tools').close();action={op:'new',rev:info.rev,id:rand(16)};
  lock();persist();sync();
};
let noteIndex,noteRev;
el('addnote').onclick=()=>{
  if(!ready())return;
  noteIndex=body.value.slice(0,body.selectionStart).split('\n').length-1;
  noteRev=info.rev;
  el('quote').textContent=(noteIndex+1)+'문단   '+body.value.split('\n')[noteIndex];
  el('tools').close();el('notes').showModal();
};
el('cancel').onclick=()=>el('notes').close();
el('send').onclick=()=>{
  if(!ready()||!el('memo').value.trim())return;
  action={op:'note',rev:noteRev,index:noteIndex,note:el('memo').value,id:rand(16)};
  persist();sync();
};
window.addEventListener('beforeunload',e=>{if(dirty()||action){e.preventDefault();e.returnValue=''}});
window.addEventListener('storage',e=>{
  if(scope&&e.key===id+scope&&e.newValue!==lastRecord){
    stopped=displaced=true;localOK=false;show('다른 탭에서 변경됨',true);el('warning').textContent='이 탭은 동기화를 중단했습니다. TXT로 보관하세요.';
  }
});
document.addEventListener('visibilitychange',()=>{
  if(document.hidden){if(scope)persist()}else sync();
});
window.addEventListener('online',()=>sync());
let last=0;
setInterval(()=>{
  const now=Date.now();
  if(!document.hidden&&now-when>750&&now-last>(dirty()||!scope||action?950:2200)){
    last=now;sync();
  }
},300);
sync();
