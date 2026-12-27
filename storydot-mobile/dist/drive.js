// Keep a sealed copy only for this tab. Never request a long-lived credential.
const scope='https://www.googleapis.com/auth/drive.file';
let session=null,pending,db,unverified=false;
const api='https://www.googleapis.com';
const slot='storydot-drive-tab-v1',about='/drive/v3/about?fields=user(permissionId,emailAddress)';
// The editor holds the exclusive storydot-editor lock. A fresh login replaces
// the non-exportable key, so an old tab copy cannot restore the previous account.
function keyStore(mode,operation){
 return new Promise((ok,no)=>{
  const tx=db.transaction('meta',mode),request=operation(tx.objectStore('meta'));
  tx.oncomplete=()=>ok(request.result);tx.onabort=()=>no(tx.error)
 })
}
export function forget(){
 session=null;unverified=false;
 try{sessionStorage.removeItem(slot)}catch{}
 if(db)keyStore('readwrite',s=>s.delete(slot)).catch(()=>{})
}
export function signed(){
 if(session&&!(session.until>Date.now()))forget();
 return session
}
async function remember(auth){
 const key=await crypto.subtle.generateKey({name:'AES-GCM',length:256},false,['encrypt','decrypt']);
 const iv=crypto.getRandomValues(new Uint8Array(12));
 const data=await crypto.subtle.encrypt({name:'AES-GCM',iv},key,new TextEncoder().encode(JSON.stringify(auth)));
 if(auth!==signed())return;
 await keyStore('readwrite',s=>s.put({id:slot,key,until:auth.until}));
 if(auth===signed())sessionStorage.setItem(slot,JSON.stringify({iv:[...iv],data:[...new Uint8Array(data)]}))
}
export async function restore(library){
 db=library;
 try{
  const cached=sessionStorage.getItem(slot);
  const rec=await keyStore('readonly',s=>s.get(slot));
  if(!rec||!(rec.until>Date.now())){if(rec||cached)forget();return}
  if(!cached)return;
  const {iv,data}=JSON.parse(cached);
  const plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:new Uint8Array(iv)},rec.key,new Uint8Array(data));
  const auth=JSON.parse(new TextDecoder().decode(plain));
  if(!auth.owner||!auth.key||auth.until!==rec.until||auth.until<=Date.now())throw Error();
  session=auth;unverified=true
 }catch{
  // A malformed or stale tab must not remove a newer account's key.
  try{sessionStorage.removeItem(slot)}catch{}
 }
}
const client='238995239625-2dlo5p5s6eq8b5to5bknpc76svokegsv.apps.googleusercontent.com';
export function loadGoogle(){
 if(!pending)pending=new Promise((ok,no)=>{
  const script=document.createElement('script');script.src='https://accounts.google.com/gsi/client';
  script.onload=()=>{if(window.google?.accounts?.oauth2)ok();else script.onerror()};script.onerror=()=>{pending=null;no(Error('Google 로그인 화면을 불러올 수 없습니다.'))};
  document.head.append(script);
 });
 return pending;
}
async function call(auth,path,opts={},binary=false){
 if(!auth||auth!==signed())throw Error('Drive에 다시 연결하세요.');
 const r=await fetch(api+path,{...opts,signal:AbortSignal.timeout(25000),cache:'no-store',credentials:'omit',
  redirect:'error',headers:{...opts.headers,Authorization:'Bearer '+auth.key}});
 if(r.status===401){if(session===auth)forget();throw Error('Google 로그인을 다시 확인하세요.')}
 if(!r.ok)throw Error('Drive 연결, 권한과 저장 공간을 확인하세요.');
 if(+r.headers.get('Content-Length')>6000000)throw Error('판본 크기 확인 필요');
 return binary?await r.text():await r.json();
}
export function login(){
 return new Promise((ok,no)=>{
  const fail=()=>{forget();no(Error('로그인이 중단됐습니다. 기기 원고는 유지됩니다.'))};
  google.accounts.oauth2.initTokenClient({client_id:client,scope,include_granted_scopes:false,error_callback:fail,
    callback:async r=>{
      if(r.error||!r.access_token||!google.accounts.oauth2.hasGrantedAllScopes(r,scope))return fail();
      try{
        session={key:r.access_token,until:Date.now()+(Number(r.expires_in)-35)*1000};
        const u=(await call(session,about)).user;
        if(!u.permissionId)return fail();
        session.owner=u.permissionId;session.email=u.emailAddress;
        try{await remember(session)}catch{if(session)session.memoryOnly=true}
        if(!signed())return fail();
        ok(session);
      }catch{fail()}
    }}).requestAccessToken({prompt:'select_account'})
 })
}
async function list(auth,q){
 const rows=[];let token;
 do{
  const args=new URLSearchParams({q:"trashed=false and 'me' in owners and "+q,spaces:'drive',fields:'nextPageToken,incompleteSearch,files(id,name,appProperties,shared)',pageSize:1000});
  if(token)args.set('pageToken',token);
  const data=await call(auth,'/drive/v3/files?'+args);
  if(data.incompleteSearch)throw Error('Drive 목록 확인 필요');
  rows.push(...(data.files||[]));token=data.nextPageToken;
 }while(token);
 return rows
}
export async function catalogue(auth){
 if(unverified){
   const user=(await call(auth,about)).user;
   if(auth!==signed())throw Error('Google 연결이 종료됐습니다.');
   if(!user?.permissionId||user.permissionId!==auth.owner){
     forget();throw Error('연결된 계정을 확인할 수 없습니다. 다시 로그인하세요.')
   }
   unverified=false
 }
 const found=new Map();
 const dirs=await list(auth,"mimeType='application/vnd.google-apps.folder'");
 for(const d of dirs){
   const id=d.appProperties?.storydot;
   if(!/^[a-f0-9]{32}$/.test(id)||!/^[-a-zA-Z0-9_]+$/.test(d.id))continue;
   if(found.has(id)||d.shared){found.set(id,null);continue}
   found.set(id,{id,folder:d.id,owner:auth.owner})
 }
 return found
}
export async function filename(raw){
 const d=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw));
 return 'sd1-'+Array.from(new Uint8Array(d),v=>v.toString(16).padStart(2,'0')).join('')+'.json'
}
async function download(auth,id,n){
 if(!/^[\w-]+$/.test(id))throw Error('판본 주소 확인 필요');
 const raw=await call(auth,'/drive/v3/files/'+id+'?alt=media',{},true);
 if(await filename(raw)!==n)throw Error('판본 확인값이 다릅니다. 동기화를 보류합니다.');
 return raw
}
export async function exchange(auth,b,rows,directory){
 if(!auth||auth.owner!==b.owner)throw Error('작품을 연결한 계정을 선택하세요.');
 const dir=directory?.get(b.id)?.folder;
 if(dir!==b.folder)throw Error('Drive 폴더가 변경됐습니다.');
 const files=new Map((await list(auth,"'"+dir+"' in parents")).filter(f=>/^sd1-[0-9a-f]{64}\.json$/.test(f.name)).map(f=>[f.name,f.id]));
 const incoming=[],sent=[],known=new Set(rows.filter(x=>x.sent).map(x=>x.name));
 for(const n of known)if(!files.has(n))throw Error('일부 판본을 찾지 못했습니다. 휴지통을 확인하세요.');
 const missing=[...files].filter(([n])=>!known.has(n));
 for(let i=0;i<missing.length;i+=3){
   if(auth!==signed())throw Error('연결이 종료됐습니다.');
   incoming.push(...await Promise.all(missing.slice(i,i+3).map(async([name,id])=>({name,raw:await download(auth,id,name),sent:true}))))
 }
 for(const x of rows.filter(x=>!x.sent)){
   const n=x.name;
   if(!files.has(n)){
     const part='sd'+crypto.randomUUID().replaceAll('-','');
     const meta=JSON.stringify({name:n,parents:[dir],mimeType:'application/json'});
     const body=[meta,x.raw].map(text=>'--'+part+'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'+text+'\r\n').join('')+'--'+part+'--\r\n';
     const data=await call(auth,'/upload/drive/v3/files?uploadType=multipart&fields=id',{method:'POST',body,headers:{'Content-Type':'multipart/related; boundary='+part}});
     await download(auth,data.id,n);
   }else await download(auth,files.get(n),n);
   sent.push({...x,sent:true});
 }
 return incoming.concat(sent)
}
