(()=>{
'use strict';
const e=id=>document.getElementById(id);
const q=s=>document.querySelector(s);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const none=x=>'<p class="caption">'+esc(x)+'</p>';
let current=null,epoch=0, data=null, draft=null, loginCheck=null, watchNews=null;
const pendingKey='firam-workspace-pending-public';
function note(m,b=false){e('wsStatus').textContent=m;e('wsStatus').classList.toggle('ws-inline-error',b);}
async function request(path,p){
 const opt=p===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)};
 const r=await fetch('/api/workspace/'+path,opt);const j=await r.json();
 if(!r.ok){const err=Error(j.error||'작업을 완료하지 못했어요.');err.status=r.status;throw err;}
 return j;
}
function gotoWorkspace(){q('button[data-go="workspace"]').click();}
function nav(tab){
 for(const k of ['home','api','file'])e('ws'+k[0].toUpperCase()+k.slice(1)).hidden=tab!==k;
 document.querySelectorAll('[data-wstab]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.wstab===tab)));
}
function unlink(){
 epoch++;current=null;data=null;draft=null;watchNews=null;
 for(const id of ['wsItems','wsReports','wsWatch','wsNews','wsSavedResult','wsFileResult'])e(id).replaceChildren();
 for(const id of ['wsItemName','wsTicker','wsWatchName','wsFileInput'])e(id).value='';
 e('wsBody').hidden=true;
}
function gate(message,showButton=false){
 e('wsGate').hidden=false;e('wsSignIn').hidden=!showButton;e('wsGateMessage').textContent=message;
}
function shareUrl(r){
 if(!r.code||!r.market)return '';
 return '/?'+new URLSearchParams({company:r.code,market:r.market,from:String(r.from),to:String(r.to),scope:r.scope||'CFS'}).toString()+'#search';
}
function stockUrl(t){
 const y=new Date().getFullYear();
 return shareUrl({code:t,market:'KR',from:y-2,to:y-1});
}
function button(label,attrs=''){return '<button type="button" class="ws-quiet" '+attrs+'>'+esc(label)+'</button>';}
function removable(kind,id){return button('삭제','data-wsremove="'+esc(kind)+'" data-id="'+esc(id)+'"');}
function niceNum(v){return v==null?'미확인':new Intl.NumberFormat('ko-KR',{maximumFractionDigits:2}).format(v);}
function displayReport(r,withSave=false){
 const tag=r.path==='api'?'공시 API':'내 CSV';
 const vals=r.revenue!=null?'<p class="caption">기준 분기 매출 '+esc(niceNum(r.revenue))+' '+esc(r.unit)+' · 영업이익률 '+esc(niceNum(r.margin))+(r.margin==null?'':'%')+'</p>':'';
 const candidates=r.cases?.length?'<div class="scroll"><table class="ws-table"><thead><tr><th scope="col">유사 분기</th><th scope="col">다음 분기</th><th scope="col">영업이익률 변화</th></tr></thead><tbody>'+r.cases.map(x=>'<tr><td>'+esc(x.quarter)+'</td><td>'+esc(x.next)+'</td><td>'+esc(niceNum(x.delta))+'%p</td></tr>').join('')+'</tbody></table></div>':none('저장된 유사 분기가 없어요.');
 const info=r.metrics?.length?none('비교에 쓴 지표: '+r.metrics.join(', ')):'';
 const link=shareUrl(r);
 return '<div class="card"><div class="ws-cardhead"><h3>'+esc(r.company)+' · '+esc(r.reference)+'</h3><span class="caption">'+tag+'</span></div>'+vals+candidates+info+none('과거 유사 분기 실적 비교이며 미래 예측이 아니에요.')+'<div class="btns">'+(link?'<a class="ws-link" href="'+esc(link)+'">기존 조회 조건 다시 열기</a>':'')+(withSave?button('내 작업공간에 분석 저장','data-ws-draft'):'')+'</div></div>';
}
function render(){
 const {items,reports,watch}=data;
 e('wsActive').textContent=items.filter(i=>i.status==='진행 중').length;
 e('wsReportCount').textContent=reports.length;e('wsWatchCount').textContent=watch.length;
 const statuses=['계획','진행 중','완료'];
 const sorted=[...items].sort((a,b)=>(b.status==='진행 중')-(a.status==='진행 중')+(a.status==='완료')-(b.status==='완료'));
 e('wsItems').innerHTML=sorted.length?'<ul class="ws-list">'+sorted.map(i=>'<li><div><strong>'+esc(i.title)+'</strong></div><div class="btns"><select data-wsstatus="'+esc(i.id)+'" aria-label="'+esc(i.title+' 진행 상태')+'">'+statuses.map(x=>'<option'+(i.status===x?' selected':'')+'>'+x+'</option>').join('')+'</select>'+removable('item',i.id)+'</div></li>').join('')+'</ul>':none('아직 만든 항목이 없어요.');
 e('wsReports').innerHTML=reports.length?'<ul class="ws-list">'+reports.map(r=>'<li><div><strong>'+esc(r.company)+'</strong><small class="caption">'+(r.path==='api'?'공시 API':'내 CSV')+' · '+esc(r.reference)+'</small></div><div class="btns">'+button('다시 보기','data-wsreport="'+esc(r.id)+'"')+removable('report',r.id)+'</div></li>').join('')+'</ul>':none('아직 저장한 분석이 없어요.');
 e('wsWatch').innerHTML=watch.length?'<ul class="ws-list">'+watch.map(r=>'<li><div><strong>'+esc(r.name)+'</strong><small class="caption">'+esc(r.ticker)+'</small></div><div class="btns"><a class="ws-link" href="'+esc(stockUrl(r.ticker))+'">기업 리포트</a>'+removable('watch',r.id)+'</div></li>').join('')+'</ul>':none('관심종목을 추가하면 여기에 보입니다.');
}
async function recent(){
 const v=epoch;
 const tickets=new Set(data.watch.map(x=>x.ticker));
 if(!tickets.size){e('wsNews').innerHTML=none('관심종목을 먼저 추가해 주세요. 다른 종목 소식은 표시하지 않아요.');return;}
 if(watchNews&&Date.now()-watchNews.time>300000)watchNews=null;
 e('wsNews').innerHTML=none('관심종목의 최근 공시를 확인하고 있어요.');
 try{
  if(!watchNews){
   const r=await fetch('/api/live/brief',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
   const list=await r.json();
   if(!r.ok||!Array.isArray(list.watch_updates))throw Error('공시 확인 불가');
   if(v!==epoch)return;
   watchNews={time:Date.now(),rows:list.watch_updates,warn:list.warnings?.length};
  }
  if(v!==epoch)return;
  const here=new Set(data.watch.map(x=>x.ticker));
  const found=watchNews.rows.filter(r=>here.has(r.ticker)&&/^\d{14}$/.test(r.filing)&&/^\d{4}-\d{2}-\d{2}$/.test(r.date)).slice(0,8);
  e('wsNews').innerHTML=(found.length?'<ul class="ws-list">'+found.map(r=>'<li><div><a href="https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+r.filing+'" target="_blank" rel="noopener noreferrer">'+esc(r.title)+'</a><small class="caption">'+esc(r.name+' · '+r.date+' · '+r.category)+'</small></div><a class="ws-link" href="'+esc(stockUrl(r.ticker))+'">피램 리포트</a></li>').join('')+'</ul>':none('최근 수집한 공시에서 관심종목의 주요 업데이트를 찾지 못했어요.'))+(watchNews.warn?none('일부 시장의 공시는 잠시 확인하지 못했어요.'):'');
 }catch{if(v===epoch)e('wsNews').innerHTML=none('공시 수집 서비스에 연결하지 못했어요. 잠시 후 다시 열어 주세요.');}
}
async function refresh(){
 const v=epoch;
 const x=await request('home');
 if(v!==epoch)return;
 data=x;render();void recent();
}
async function open(){
 if(loginCheck)return loginCheck;
 loginCheck=(async()=>{
  try{
   const ready=await request('session');
   q('button[data-go="workspace"]').setAttribute('aria-current','page');
   if(!ready.enabled){unlink();gate('개인 작업공간 준비 중이에요. 기존 공시 조회와 분석은 계속 이용할 수 있어요.');return;}
   const u=new URL(location.href);const didFail=u.searchParams.get('workspace_login')==='failed';
   if(didFail){u.searchParams.delete('workspace_login');history.replaceState(null,'',u.pathname+u.search+u.hash);}
   if(!ready.user){unlink();gate(didFail?'로그인을 완료하지 못했어요. 다시 시도해 주세요.':'개인 항목과 분석을 저장하려면 로그인해 주세요. 기존 메뉴는 로그인 없이 이용할 수 있어요.',true);return;}
   current=ready.user;e('wsOwner').textContent=current+'님의 작업공간';e('wsGate').hidden=true;e('wsBody').hidden=false;
   await refresh();
   let pend=null;try{pend=JSON.parse(sessionStorage.getItem(pendingKey)||'null');}catch{}
   if(pend&&Date.now()-pend.time<600000){
    try{await request('save',pend.report);sessionStorage.removeItem(pendingKey);await refresh();note('공시 리포트를 저장했어요.');}
    catch{note('이전 공시 리포트를 저장하지 못했어요. 기업검색에서 다시 시도해 주세요.',true);}
   }
  }catch{unlink();gate('개인 작업공간에 잠시 연결하지 못했어요. 기존 피램 메뉴는 계속 이용할 수 있어요.');}
 })();
 try{await loginCheck;}finally{loginCheck=null;}
}
function actionNotice(err){note(err.message,true);if(err.status===401){unlink();gate('로그인이 만료됐어요. 작업을 저장하려면 다시 로그인해 주세요.',true);}}
window.addEventListener('firam:workspace-open',open);
const mark=()=>{if(location.hash!=='#workspace')q('button[data-go="workspace"]').removeAttribute('aria-current');};
window.addEventListener('hashchange',mark);window.addEventListener('popstate',mark);
document.addEventListener('click',ev=>{const b=ev.target.closest('[data-go]');if(b&&b.dataset.go!=='workspace')mark();});
if(location.hash==='#workspace')void open();
window.addEventListener('firam:workspace-report',async ev=>{
 try{
  const ready=await request('session');
  if(!ready.enabled){e('quickToolStatus').textContent='개인 작업공간 준비 중이에요. 현재 리포트는 계속 볼 수 있어요.';return;}
  if(!ready.user){try{sessionStorage.setItem(pendingKey,JSON.stringify({time:Date.now(),report:ev.detail}));}catch{}gotoWorkspace();return;}
  await request('save',ev.detail);e('quickToolStatus').textContent='내 작업공간에 공시 분석을 저장했어요.';
 }catch(err){e('quickToolStatus').textContent=err.message;}
});
e('wsLogout').onclick=async()=>{
 try{await request('logout',{});try{sessionStorage.removeItem(pendingKey);}catch{}unlink();nav('home');gate('로그아웃했어요. 기존 메뉴는 계속 이용할 수 있어요.',true);}
 catch(err){actionNotice(err);}
};
document.querySelector('[data-view=workspace]').addEventListener('click',async ev=>{
 const b=ev.target.closest('button');if(!b)return;
 try{
  if(b.dataset.wstab){nav(b.dataset.wstab);note('');return;}
  if(b.dataset.wsreport){const r=data?.reports.find(x=>x.id===b.dataset.wsreport);if(r)e('wsSavedResult').innerHTML=displayReport(r);return;}
  if(b.dataset.wsremove){
   if(!confirm('이 항목을 내 작업공간에서 삭제할까요?'))return;
   await request('remove',{kind:b.dataset.wsremove,id:b.dataset.id});e('wsSavedResult').replaceChildren();await refresh();note('삭제했어요.');return;
  }
  if(b.hasAttribute('data-ws-draft')&&draft){
   const id=draft.id;b.disabled=true;try{await request('save',{path:'file',draft:id});b.textContent='내 작업공간에 저장 완료';note('파일 분석 결과를 저장했어요.');}
   catch(err){b.disabled=false;throw err;}
   return;
  }
  if(b.id==='wsCopyWatch'){
   let list=[];try{list=JSON.parse(localStorage.getItem('firam-stock-watch-v1')||'[]');}catch{}
   list=Array.isArray(list)?list.filter(r=>/^\d{6}$/.test(r.ticker)).slice(0,12):[];
   if(!list.length){note('이 브라우저에 가져올 국내 관심종목이 없어요.');return;}
   if(!confirm('이 브라우저의 관심종목을 현재 계정에 복사할까요?'))return;
   let count=0;
   for(const r of list){try{await request('watch',{ticker:r.ticker,name:r.name});count++;}catch{break;}}
   await refresh();note(count+'개를 현재 계정으로 가져왔어요.');return;
  }
 }catch(err){actionNotice(err);}
});
e('wsItems').addEventListener('change',async ev=>{
 const t=ev.target;
 if(!t.dataset.wsstatus)return;
 const item=data?.items.find(r=>r.id===t.dataset.wsstatus);if(!item)return;
 try{await request('item',{id:item.id,title:item.title,status:t.value});await refresh();note('진행 상태를 저장했어요.');}
 catch(err){t.value=item.status;actionNotice(err);}
});
for(const [id,op,body] of [['wsItemForm','item',()=>({title:e('wsItemName').value})],['wsWatchForm','watch',()=>({ticker:e('wsTicker').value.trim(),name:e('wsWatchName').value})]]){
 e(id).onsubmit=async ev=>{
  ev.preventDefault();const b=ev.submitter;b.disabled=true;
  try{await request(op,body());e(id).reset();await refresh();note(op==='item'?'진행 항목을 저장했어요.':'관심종목에 추가했어요.');}
  catch(err){actionNotice(err);}finally{b.disabled=false;}
 };
}
e('wsFileForm').onsubmit=async ev=>{
 ev.preventDefault();const b=ev.submitter,v=epoch;b.disabled=true;e('wsFileResult').replaceChildren();draft=null;
 try{
  const f=e('wsFileInput').files[0];if(!f||f.size>250000)throw Error('250KB 이하 CSV를 골라 주세요.');
  note('파일의 분기별 자료를 비교하고 있어요.');const csv=await f.text();if(v!==epoch)return;
  const result=await request('csv',{csv});if(v!==epoch)return;
  draft=result;e('wsFileResult').innerHTML=displayReport(result,true);note('유사 분기를 찾았어요.');
 }catch(err){if(v===epoch)actionNotice(err);}finally{b.disabled=false;}
};
})();
