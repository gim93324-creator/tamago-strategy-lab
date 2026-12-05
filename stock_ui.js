(()=>{
'use strict';
const e=id=>document.getElementById(id);
const kinds={focus:'핵심 공시가 없습니다.',headlines:'표시할 주요 공시가 없습니다.',earnings:'최근 조회 구간에서 실적 변화 공시를 찾지 못했습니다.'};
const WATCH='firam-stock-watch-v1';
const clean=(s,n=180)=>String(s??'').slice(0,n);
const esc=s=>clean(s,300).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const valid=r=>r&&/^\d{8}$/.test(r.corp_code)&&['KOSPI','KOSDAQ'].includes(r.market)&&typeof r.name==='string';
const validFiling=r=>valid(r)&&/^\d{14}$/.test(r.filing)&&/^\d{4}-\d{2}-\d{2}$/.test(r.date);
const readWatch=()=>{try{const rows=JSON.parse(localStorage.getItem(WATCH)||'[]');return Array.isArray(rows)?rows.filter(valid).slice(0,12):[];}catch{return [];}};
let data=null, busy=false, loadedAt=0, watch=readWatch();
const byCode=new Map();
const note=text=>{e('homeMarketDate').textContent=text;e('stockDate').textContent=text;};
function analysisLink(r){
 const year=new Date().getUTCFullYear(),code=/^\d{6}$/.test(r.ticker)?r.ticker:r.corp_code;
 return '/?'+new URLSearchParams({company:code,market:'KR',from:String(year-2),to:String(year-1),scope:'CFS'}).toString()+'#search';
}
const filingLink=r=>'https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+r.filing;
const tradeLink=r=>/^\d{6}$/.test(r.ticker)?'https://www.tradingview.com/symbols/KRX-'+r.ticker+'/':'';
const action=(r,canRemove=false)=>{
 const saved=watch.some(x=>x.corp_code===r.corp_code);
 return '<div class="stock-actions"><a class="stock-out" href="'+esc(analysisLink(r))+'">피램 리포트</a>'+(tradeLink(r)?'<a class="stock-out" href="'+esc(tradeLink(r))+'" target="_blank" rel="noopener noreferrer">주가 차트 ↗</a>':'')+'<button type="button" data-stock-code="'+esc(r.corp_code)+'" aria-pressed="'+saved+'">'+(canRemove?'목록에서 삭제':saved?'관심 해제':'관심 저장')+'</button></div>';
};
function cards(rows,kind){
 if(!rows.length)return '<p class="caption">'+esc(kinds[kind])+'</p>';
 return '<div class="stock-cards">'+rows.map(r=>'<article class="stock-card"><span class="stock-chip">'+esc(r.category)+'</span><h3>'+esc(r.name)+'</h3><p class="caption">'+esc(r.market)+(r.ticker?' · '+esc(r.ticker):'')+' · '+esc(r.date)+'</p><a class="stock-out" href="'+esc(filingLink(r))+'" target="_blank" rel="noopener noreferrer">'+esc(r.title)+'</a>'+action(r)+'</article>').join('')+'</div>';
}
function headlines(rows){
 if(!rows.length)return '<p class="caption">'+kinds.headlines+'</p>';
 return '<ul class="stock-headlines">'+rows.map(r=>'<li><a href="'+esc(filingLink(r))+'" target="_blank" rel="noopener noreferrer">'+esc(r.title)+'</a><small>'+esc(r.name)+' · '+esc(r.date)+' · '+esc(r.category)+'</small></li>').join('')+'</ul>';
}
function paintWatch(){
 e('stockWatch').innerHTML=watch.length?'<div class="stock-cards">'+watch.map(r=>'<article class="stock-card"><h3>'+esc(r.name)+'</h3><p class="caption">'+esc(r.market)+(r.ticker?' · '+esc(r.ticker):'')+'</p>'+action(r,true)+'</article>').join('')+'</div>':'<p class="caption">기업 카드에서 ‘관심 저장’을 누르면 여기에서 다시 볼 수 있어요.</p>';
}
function paint(){
 if(data){
  e('homeStockFocus').innerHTML=cards(data.focus.slice(0,2),'focus');
  e('homeStockNews').innerHTML=headlines(data.headlines.slice(0,4));
  e('stockFocus').innerHTML=cards(data.focus,'focus');
  e('stockNews').innerHTML=headlines(data.headlines);
  e('stockEarnings').innerHTML=cards(data.earnings,'earnings');
 }
 paintWatch();
}
async function load(force=false){
 if(busy||(!force&&data&&Date.now()-loadedAt<600000))return;
 busy=true;e('stockReload').disabled=true;
 note('전자공시 확인 중…');
 try{
  const res=await fetch('/api/live/brief',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  const j=await res.json();
  if(!res.ok)throw Error('일시적으로 공시를 불러오지 못했습니다.');
  const arr=k=>Array.isArray(j[k])?j[k].filter(validFiling):[];
  data={focus:arr('focus'),headlines:arr('headlines'),earnings:arr('earnings')};
  loadedAt=Date.now();
  for(const row of [...data.earnings,...data.headlines,...data.focus])byCode.set(row.corp_code,row);
  const date=j.latest_date?('공시 기준 '+clean(j.latest_date,10)+(j.latest_date!==j.today?' · 오늘 주요 공시 없음, 최신 자료 표시':'')):'최근 조회 기간에 표시할 주요 공시 없음';
  note(date+(Array.isArray(j.warnings)&&j.warnings.length?' · '+j.warnings.map(x=>clean(x,80)).join(' '):'')+' · 한국시간 · 출처: OpenDART');
  paint();
 }catch{
  note('공시를 불러오지 못했어요. 주식 탭에서 다시 불러오거나 DART 원문을 확인하세요.');
  if(!data){
   const link='<a class="stock-out" href="https://dart.fss.or.kr/" target="_blank" rel="noopener noreferrer">DART 공시 원문 ↗</a>';
   for(const id of ['homeStockFocus','homeStockNews','stockFocus','stockNews','stockEarnings'])e(id).innerHTML=link;
  }
 }finally{busy=false;e('stockReload').disabled=false;}
}
function ifVisible(){
 if(!e('hero').hidden||!e('stockTitle').closest('.view').hidden)load();
}
e('stockReload').onclick=()=>load(true);
document.addEventListener('click',ev=>{
 const button=ev.target.closest('[data-stock-code]');
 if(button){
  const code=button.dataset.stockCode;
  const current=watch.find(x=>x.corp_code===code);
  const row=byCode.get(code);
  if(current)watch=watch.filter(x=>x.corp_code!==code);
  else if(valid(row)&&watch.length<12)watch.push({corp_code:row.corp_code,ticker:row.ticker,name:row.name,market:row.market});
  else if(watch.length>=12){note('관심 목록에는 최대 12개 기업을 저장할 수 있어요.');return;}
  try{localStorage.setItem(WATCH,JSON.stringify(watch));}catch{note('이 브라우저에서는 관심 목록을 이번 방문 동안만 유지할 수 있어요.');}
  const card=button.closest('section');const id=card?.getAttribute('aria-labelledby');
  paint();
  const section=id?document.querySelector('section[aria-labelledby="'+id+'"]'):null;
  const renewed=(section||document).querySelector('[data-stock-code="'+code+'"]');
  renewed?.focus({preventScroll:true});
  return;
 }
 if(ev.target.closest('[data-go="stocks"],[data-go="home"]'))ifVisible();
});
window.addEventListener('hashchange',ifVisible);window.addEventListener('popstate',ifVisible);
paintWatch();ifVisible();
})();