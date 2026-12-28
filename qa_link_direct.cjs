const {chromium}=require('playwright'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 const child=require('child_process').spawn('runtime/python.exe',['-B','-u','-X','utf8','qa_link_direct.py'],{stdio:['pipe','pipe','inherit'],windowsHide:true});
 const lines=require('readline').createInterface({input:child.stdout})[Symbol.asyncIterator]();
 const ask=async x=>{if(x)child.stdin.write(JSON.stringify(x)+'\n');return JSON.parse((await lines.next()).value)};
 try{
  const {url}=await ask();assert.equal(new URL(url).hostname,'127.0.0.1');
  const ctx=await browser.newContext({ignoreHTTPSErrors:true,viewport:{width:384,height:810},isMobile:true,hasTouch:true});
  const p=await ctx.newPage();p.setDefaultTimeout(7500);
  await p.goto(url);await p.waitForFunction(()=>document.querySelector('#code').textContent.trim().length>0);
  assert(!await p.isVisible('#body'));assert(!p.url().includes('#'));
  assert((await ask({op:'approve',code:(await p.innerText('#code')).trim()})).paired);
  await p.waitForSelector('#body');assert.equal(await p.inputValue('#body'),'같은 네트워크 시험');console.log('PASS pairing confirmation and PC -> mobile');
  await p.fill('#body','직접 연결 수정');await p.click('#save');
  await p.waitForSelector('#status:text("PC 저장 완료")');
  const saved=await ask({op:'check'});assert.equal(saved.body,'직접 연결 수정');assert.equal(saved.visible,saved.body);
  await p.reload();await p.waitForSelector('#body');assert.equal(await p.inputValue('#body'),saved.body);
  console.log('PASS mobile -> real Qt editor + SQLite + reload');
  await ctx.setOffline(true);await p.fill('#body','모바일 최종본');await p.click('#save');
  await p.waitForSelector('#status:text("연결 끊김")');
  await ask({op:'write',body:'PC 최종본'});await ctx.setOffline(false);
  await p.waitForSelector('#diff');assert.match(await p.innerText('#phone'),/모바일 최종본/);assert.match(await p.innerText('#pc'),/PC 최종본/);
  p.on('dialog',d=>d.accept());await p.click('#takePhone');await p.waitForSelector('#diff',{state:'hidden'});
  const end=await ask({op:'check'});assert.equal(end.visible,'모바일 최종본');assert.equal(end.body,end.visible);
  console.log('PASS offline conflict and selected resolution -> Qt');
 }finally{await browser.close();child.stdin.end()}
})().catch(e=>{console.error(e.message.split('\n')[0].replace(/#.*/,'#...'));process.exitCode=1})
