const VERSION='storydot-047-drive-folders';
const pages=['./','reader.css','desk.js','drive.js','app.webmanifest','mark.svg'];
const urls=pages.map(p=>new URL(p,self.registration.scope).href);
self.addEventListener('install',e=>e.waitUntil((async()=>{
 const cache=await caches.open(VERSION);
 for(const url of urls){
   const response=await fetch(url,{cache:'reload',credentials:'same-origin'});
   if(!response.ok||response.redirected){
      if(url.endsWith('.webmanifest')||url.endsWith('.svg'))continue;
      throw Error('오프라인 준비 실패')
   }
   if(url.endsWith('/')){
     if(!(await response.clone().text()).includes('id="editor"'))throw Error('편집기 확인 필요');
   }
   await cache.put(url,response);
 }
 await self.skipWaiting()
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
 for(const key of await caches.keys())if(key.startsWith('storydot-')&&key!==VERSION)await caches.delete(key);
 await self.clients.claim()
})()));
self.addEventListener('fetch',e=>{
 const url=new URL(e.request.url);url.hash='';
 if(e.request.method==='GET'&&urls.includes(url.href))
   e.respondWith(caches.open(VERSION).then(async c=>(await c.match(url.href))||fetch(e.request)));
});
