// Keep the old origin available for its offline drafts. Publish only these static files.
import {readFileSync as read,writeFileSync as write,mkdirSync,readdirSync,lstatSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
process.chdir(fileURLToPath(new URL('.',import.meta.url)));
const out='public/', src='../storydot-mobile/dist/';
const names=['index.html','reader.css','mark.svg','app.webmanifest','drive.js','desk.js','sw.js','privacy.html'];
mkdirSync(out,{recursive:true});
assert(!lstatSync(out).isSymbolicLink());
for(const f of readdirSync(out))assert(names.includes(f)&&lstatSync(out+f).isFile(),'Unknown public file: '+f);
const files=Object.fromEntries(names.map(n=>[n,read((n==='privacy.html'?'':src)+n,'utf8')]));
const replace=(name,key,value)=>{
  assert.equal(files[name].split(key).length,2,key);
  files[name]=files[name].replace(key,()=>value);
};
replace('index.html','<p id="offline"></p>',`<p id="offline"></p>
<p class="intro">스토리닷은 작가가 직접 웹소설을 쓰고 회차와 설정을 관리하는 집필 도구입니다. AI가 소설을 자동으로 쓰지 않습니다. 로그인 없이도 이 기기에서 새 작품을 쓸 수 있습니다.</p>
<p class="studio">제작  <strong>Small Lizard Studio</strong></p>
<a class="privacy" href="privacy.html">개인정보 처리방침</a>`);
replace('index.html','<summary>저장과 복구 안내</summary>',`<summary>저장과 복구 안내 / 이전 주소에서 원고 옮기기</summary>
<h2>이전 집필실에서 집필하려면</h2>
<p>기존 테스트용 집필실과 이 주소는 별개입니다. 기존 작품은 해당 PC 서재에 표시된 QR을 사용하세요. 같은 계정이라도 이전 프로젝트의 파일은 자동 이전되지 않습니다. 이전 주소에 ‘전송 대기’가 표시되면 먼저 그곳에서 동기화하세요.</p>
<p>기기에만 저장한 작품은 이전 집필실의 ‘저장과 복구 안내’에서 ‘전체 서재 내보내기’를 누른 뒤 여기서 ‘백업 불러오기’를 선택하세요. 가져온 작품은 ‘(복구)’가 붙은 별도 사본입니다. 원고가 모두 있는지 확인할 때까지 이전 사이트 데이터를 지우지 마세요.</p>`);
files['reader.css']+='\n.privacy{font-size:.9rem;color:var(--ok);text-underline-offset:4px}.intro{margin:1.5rem 0 .4rem}\n';
files['reader.css']+='\n.studio{font-size:.88rem;margin:.4rem 0;color:var(--ok)}\n';
replace('sw.js',"'app.webmanifest','mark.svg'","'app.webmanifest','mark.svg','privacy.html'");
const hash=createHash('sha256').update(JSON.stringify(files)).digest('hex').slice(0,12);
files['sw.js']=files['sw.js'].replace(/^const VERSION=.*;/,"const VERSION='storydot-"+hash+"';");
for(const [name,data] of Object.entries(files)){
  assert(!/client_secret|refresh_token|BEGIN PRIVATE KEY|ya29\.|chatgpt\.site|[\w.+-]+@[\w.-]+\.[a-z]{2,}/i.test(data),name);
  write(out+name,data);
}
console.log(hash,names);
