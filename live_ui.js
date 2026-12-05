(()=>{
'use strict';
const box=document.getElementById('livePanel'), e=id=>document.getElementById(id), fin=F.slice(0,7), mac=F.slice(7), fields=[...fin,...mac,'strategy','strategy_source','macro_source'];
let companies=[], live=null, busy=false, pendingChoice=null;
const display=x=>x===null||x===undefined||x===''?'—':typeof x==='number'?x.toLocaleString('ko-KR',{maximumFractionDigits:2}):String(x);
const safeLink=(url,label)=>/^https:\/\//.test(url||'')?`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`:esc(label);
async function api(action,p={}){if(!location.protocol.startsWith('http'))throw Error('START_WINDOWS.bat로 로컬 서버를 먼저 실행하세요.');const res=await fetch('/api/live/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});const j=await res.json();if(!res.ok)throw Error(j.error||'공식 데이터 연결 실패');return j;}
function status(s,err=false){e('liveStatus').textContent=s;e('liveStatus').className=err?'err':'caption';}
async function work(fn){if(busy)return;busy=true;box.querySelectorAll('button').forEach(b=>b.disabled=true);try{await fn()}catch(err){status(err.message,true)}finally{busy=false;box.querySelectorAll('button').forEach(b=>b.disabled=false);e('liveImport').disabled=!live||live.rows.filter(complete).length<6;}}
function query(){return {market:e('liveMarket').value,start:+e('liveStart').value,end:+e('liveEnd').value,scope:e('liveScope').value};}
function clearFinancials(){live=null;e('quickBody').innerHTML='<div class="card"><p>기업을 검색하면 이곳에 공시 기반 간편 리포트가 열려요.</p></div>';e('liveDetail').hidden=true;e('liveEdit').hidden=true;e('liveImport').disabled=true;}
function clearChoices(){clearFinancials();companies=[];pendingChoice=null;e('liveChoices').replaceChildren(new Option('검색 결과를 선택하세요',''));}
e('liveMarket').onchange=()=>{clearChoices();e('liveScope').disabled=e('liveMarket').value==='US';e('liveQuery').placeholder=e('liveMarket').value==='KR'?'삼성전자 / 005930 / DART 고유번호':'Apple / AAPL / CIK';};
const normalized=s=>String(s??'').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
async function findCompanies(q,term){
  status('공식 기업 목록 검색 중…');
  const j=await api('search',{market:q.market,query:term,history:e('liveHistory').checked});
  companies=j.companies;
  e('liveChoices').replaceChildren(...(companies.length?companies.map((c,i)=>new Option(`${c.name} · ${c.ticker||'종목코드 미표시'} · ${c.id}`,String(i))):[new Option('검색 결과 없음','')]));
}
function selectedCompany(){
  const v=e('liveChoices').value;
  return v===''?null:companies[Number(v)];
}
async function loadFinancials(q,c){
  clearFinancials();pendingChoice=null;
  status('공식 분기 재무제표 조회 중… 조회 기간에 따라 시간이 걸릴 수 있습니다.');
  const j=await api('financials',{...q,id:c.id});
  if(!j.rows.length){
    const label=q.market==='KR'?(q.scope==='CFS'?'연결재무제표':'별도재무제표'):'분기 재무제표';
    const fallback=q.market==='KR'&&q.scope==='CFS'?' 재무제표 범위를 ‘별도’로 바꿔 다시 조회해 보세요.':'';
    status(`${j.name}: ${q.start}~${q.end}년 ${label} 조회 결과가 없습니다.${fallback} 종목코드와 조회 기간도 확인해 주세요.`,true);
    return false;
  }
  live=j;live.period=q;live.company=c;live.officialRows=j.rows.map(r=>({...r}));live.autoSources={};live.autoLabels={};live.autoWarnings=[];
  live.rows.forEach(r=>{mac.forEach(f=>r[f]=null);r.strategy='';r.strategy_source='';r.macro_source='';});
  render();
  status(`${j.name}: 공식 재무자료 ${j.rows.length}개 분기 조회. 누락은 —로 표시합니다.`);
  return true;
}
const macroStatus=(count,warnings)=>`경제지표 ${count}개 추가. 확인되지 않은 값은 비워뒀습니다.${warnings.length?' '+warnings.join(' '):''}`;
async function fillMacro(){
  if(!live)throw Error('기업을 먼저 조회하세요');
  status('FRED와 한국은행에서 사용 가능한 경제지표를 확인 중…');
  let j;
  try {j=await api('macro',live.period);}
  catch(err){live.autoWarnings=[`경제지표 조회를 마치지 못했습니다: ${err.message}`];status(macroStatus(0,live.autoWarnings),true);return;}
  let count=0;
  live.autoSources=j.sources||{};live.autoLabels=j.labels||{};
  live.autoWarnings=Array.isArray(j.warnings)?j.warnings:[];
  for(const r of live.officialRows){
    const values=j.rows[r.quarter]||{};
    for(const f of mac)if(Number.isFinite(values[f])&&live.autoSources[f])r[f]=values[f];
  }
  for(const r of live.rows){
    const values=j.rows[r.quarter]||{};
    for(const f of mac){
      if(r[f]!==null||!Number.isFinite(values[f])||!live.autoSources[f])continue;
      r[f]=values[f];count++;
      r.macro_source+=(r.macro_source?' / ':'')+live.autoSources[f]+' (분기 평균)';
    }
  }
  render();
  status(macroStatus(count,live.autoWarnings));
}
function financialPairs(rows){
  const sorted=rows.slice().filter(r=>/^\d{4}-Q[1-4]$/.test(r.quarter)).sort((a,b)=>a.quarter.localeCompare(b.quarter));
  const last=sorted.at(-1);
  const prev=last?sorted.find(r=>r.quarter===(Number(last.quarter.slice(0,4))-1)+last.quarter.slice(4)):null;
  return {sorted,last,prev};
}
const margin=r=>r&&r.revenue>0&&Number.isFinite(r.operating_profit)?100*r.operating_profit/r.revenue:null;
const difference=(a,b,percent)=>Number.isFinite(a)&&Number.isFinite(b)&&(!percent||b>0)?(percent?100*(a/b-1):a-b):null;
const signed=(v,unit)=>Number.isFinite(v)?(v>0?'+':'')+display(v)+unit:'비교 자료 없음';
const toPercent=v=>Number.isFinite(v)?display(v)+'%':'—';
function quickReport(){
  if(!live||!live.rows.length)throw Error('공식 재무제표를 먼저 불러오세요');
  const {sorted,last,prev}=financialPairs(live.officialRows);
  if(!last)throw Error('표시할 분기 자료가 없습니다');
  const revenueChange=difference(last.revenue,prev?.revenue,true);
  const marginChange=difference(margin(last),margin(prev),false);
  const unit=esc(live.unit);
  const scope=live.period.market==='KR'?(live.period.scope==='CFS'?'연결재무제표':'별도재무제표'):'SEC 공시';
  const badges=`${esc(last.quarter)} · ${scope} · ${unit}`;
  const fmtMacro=(x,f)=>Number.isFinite(x[f])?display(x[f])+(f==='fx'?'원/USD':'%'):'—';
  const sourceLinks=Object.entries(live.autoSources).map(([f,url])=>safeLink(url,live.autoLabels[f]||f)).join(' · ');
  const rateLabel=live.period.market==='KR'?'한국 기준금리':'미국 기준금리 상단';
  const notes=live.autoWarnings.map(esc).join(' ');
  e('quickBody').innerHTML=`<div class="card quick-summary"><div class="eyebrow">${badges}</div><h2>${esc(live.name)}</h2><div class="statgrid"><div class="stat"><small>최근 분기 매출</small><strong>${esc(display(last.revenue))}</strong><small>전년 같은 분기: ${esc(signed(revenueChange,'%'))}</small></div><div class="stat"><small>영업이익률</small><strong>${esc(toPercent(margin(last)))}</strong><small>전년 같은 분기: ${esc(signed(marginChange,'%p'))}</small></div><div class="stat"><small>영업현금흐름</small><strong>${esc(display(last.cashflow))}</strong><small>${unit}</small></div></div><p class="caption">전년 같은 분기와 직접 비교합니다. 임의로 0을 넣거나 빠진 분기를 추정하지 않습니다.</p></div><div class="card"><h2>분기별 추세</h2><p class="caption">재무: ${unit} · 경제지표: 확보한 분기 평균만 표시. —는 자료 없음입니다.</p><div class="scroll"><table class="quick-trend"><thead><tr><th scope="col">분기</th><th scope="col">매출</th><th scope="col">영업이익</th><th scope="col">영업이익률</th><th scope="col">영업현금흐름</th><th scope="col">원/달러 환율</th><th scope="col">${rateLabel}</th><th scope="col">원문</th></tr></thead><tbody>${sorted.map(r=>`<tr><td>${esc(r.quarter)}</td><td>${esc(display(r.revenue))}</td><td>${esc(display(r.operating_profit))}</td><td>${esc(toPercent(margin(r)))}</td><td>${esc(display(r.cashflow))}</td><td>${esc(fmtMacro(r,'fx'))}</td><td>${esc(fmtMacro(r,'rate'))}</td><td>${r.source?safeLink(r.source,'재무 공시'):'—'}</td></tr>`).join('')}</tbody></table></div><p class="caption">${sourceLinks?'경제지표 출처: '+sourceLinks:'자동으로 확보한 경제지표 출처가 없습니다.'} ${notes}</p><p class="caption">PMI·DRAM 등 확인되지 않은 지표는 이 리포트에 넣지 않습니다. 세부 공시와 수동 편집은 기업 검색 화면에서 열 수 있습니다.</p></div>`;
  window.dispatchEvent(new CustomEvent('tamago:quick-report'));
}
e('liveMarket').onchange=()=>{clearChoices();e('liveScope').disabled=e('liveMarket').value==='US';e('liveQuery').placeholder=e('liveMarket').value==='KR'?'삼성전자 / 005930 / DART 고유번호':'Tesla / TSLA / CIK';};
e('liveSearch').onclick=()=>work(async()=>{
  clearChoices();await findCompanies(query(),e('liveQuery').value.trim());
  status(`${companies.length}개 검색 결과 · 종목코드 미표시는 상장폐지 확정이 아닙니다.`);
});
e('liveChoices').onchange=clearFinancials;
e('liveQuery').onkeydown=ev=>{if(ev.key==='Enter'&&!ev.isComposing){ev.preventDefault();e('liveQuick').click();}};
e('liveLoad').onclick=()=>work(async()=>{
  const c=selectedCompany();if(!c)throw Error('검색 결과에서 기업을 선택하세요');
  await loadFinancials(query(),c);
});
e('liveQuick').onclick=()=>work(async()=>{
  const q=query(),term=e('liveQuery').value.trim(),key=JSON.stringify([q.market,term,e('liveHistory').checked]);
  if(!term)throw Error('기업명이나 종목코드를 입력하세요.');
  let c;
  if(pendingChoice===key&&selectedCompany())c=selectedCompany();
  else{
    clearChoices();await findCompanies(q,term);
    if(!companies.length){status('검색 결과가 없습니다. 미국 기업은 영문 기업명이나 종목코드를 사용해 보세요.',true);return;}
    const n=normalized(term), exact=companies.filter(x=>[x.id,x.ticker,x.name].some(v=>normalized(v)===n));
    c=exact.length===1?exact[0]:companies.length===1?companies[0]:null;
    if(!c){pendingChoice=key;e('liveChoices').prepend(new Option('기업을 선택하세요',''));e('liveChoices').value='';e('liveChoices').focus();status('검색 결과가 여러 개입니다. 기업을 선택하고 간편 리포트 버튼을 다시 눌러주세요.');return;}
    e('liveChoices').value=String(companies.indexOf(c));
  }
  if(await loadFinancials(q,c)){await fillMacro();quickReport();}
});
e('liveQuickOpen').onclick=()=>{try{quickReport()}catch(err){status(err.message,true)}};
function render(){const r=live.rows;const n=r.length;const filled=r.reduce((s,x)=>s+fin.filter(f=>Number.isFinite(x[f])).length,0);const comp=r.filter(complete).length;e('liveDetail').hidden=false;e('liveName').textContent=live.name+' · '+live.unit;e('liveSummary').innerHTML=`<div class="statgrid"><div class="stat"><small>조회 분기</small><strong>${n}</strong></div><div class="stat"><small>재무 항목 확보율</small><strong>${n?Math.round(100*filled/(n*7)):0}%</strong></div><div class="stat"><small>KNN 입력 완성 분기</small><strong>${comp}</strong></div></div><p class="caption">${live.notes.map(esc).join(' / ')} · ${safeLink(live.profile,'공식 공시 사이트')}</p>`;e('liveRows').innerHTML=r.map((x,i)=>`<tr><td><button data-row="${i}">${esc(x.quarter)}</button></td>${fin.map(f=>`<td class="num">${esc(display(x[f]))}</td>`).join('')}<td class="num">${x.revenue>0&&Number.isFinite(x.operating_profit)?(100*x.operating_profit/x.revenue).toFixed(2)+'%':'—'}</td><td>${mac.filter(f=>Number.isFinite(x[f])).length}/6</td><td>${esc(x.strategy||'미분류')}</td><td>${safeLink(x.source,'재무 공시')}</td></tr>`).join('');e('liveRows').querySelectorAll('[data-row]').forEach(b=>b.onclick=()=>edit(+b.dataset.row));e('liveEdit').hidden=true;e('liveImport').disabled=comp<6;}
function complete(r){return F.every(f=>Number.isFinite(r[f]))&&r.revenue>0&&r.fx>0&&r.pmi>=0&&r.pmi<=100&&['cash','debt','inventory','capex'].every(f=>r[f]>=0)&&r.strategy.trim()&&r.strategy_source.trim()&&r.macro_source.trim();}
function edit(i){const r=live.rows[i];e('liveEdit').hidden=false;e('liveEditTitle').textContent=r.quarter+' · 지표 / 전략 검증';e('liveEditFields').replaceChildren();fields.forEach(f=>{let d=document.createElement('div');d.className='field';let label=document.createElement('label');label.textContent=f==='strategy'?'실행한 경영전략':f==='strategy_source'?'전략 근거 (공시 URL 또는 문서명·페이지)':f==='macro_source'?'경제 지표 출처 및 정의':L[F.indexOf(f)];let input=document.createElement('input');input.type=F.includes(f)?'number':'text';input.step='any';input.value=r[f]??'';input.id='edit_'+f;d.append(label,input);e('liveEditFields').append(d)});e('liveSave').onclick=()=>{fields.forEach(f=>{let v=e('edit_'+f).value.trim();r[f]=F.includes(f)?(v===''?null:Number(v)):v;});r.user_reviewed=true;render();status('분기 편집 저장. 입력값은 사용자 검토 자료로 표시됩니다.');};e('liveEdit').scrollIntoView({block:'nearest'});}
e('liveMacro').onclick=()=>work(fillMacro);
e('liveCsv').onclick=()=>{if(!live||!live.rows.length){status('저장할 데이터가 없습니다.',true);return}download('tamago_official_financials.csv',toCSV(live.rows.map(({tags,...r})=>({...r,unit:live.unit,account_tags:JSON.stringify(tags)}))),'text/csv;charset=utf-8');};
e('liveImport').onclick=()=>{try{if(!live)throw Error('기업 조회 필요');let a=live.rows.filter(complete).map(r=>({...r,source:[r.source,'전략: '+r.strategy_source,'경제: '+r.macro_source,r.user_reviewed?'사용자 검토·수정':''].filter(Boolean).join(' | '),unit:live.unit}));let data=prepare(a), k=+$('k').value;if(data.filter(r=>r.delta!==null).length<k)throw Error(`다음 분기 성과까지 확인된 연속 사례 ${k}개 이상 필요. 빈 지표·전략·출처를 검토하세요.`);dataset(a,false);e('mode').textContent='공식 공시 + 사용자 검토 데이터';e('dataInfo').textContent=`${a.length}개 완성 분기 · ${live.unit} · 전략 및 경제지표는 사용자 검토`;e('financialUnit').textContent=live.unit+' · 분기';status('KNN 분석에 연결했습니다. 불완전 분기는 제외됩니다.');e('company').scrollIntoView({block:'center'});}catch(err){status(err.message,true)}};
e('reset').addEventListener('click',()=>{e('financialUnit').textContent='억원 · 분기'});
e('file').addEventListener('change',()=>{e('financialUnit').textContent='업로드 단위 확인'});
const lastYear=new Date().getUTCFullYear()-1;
e('liveStart').value=String(lastYear-1);e('liveEnd').value=String(lastYear);
api('status').then(j=>!busy&&!live&&status(`공식 API 설정: OpenDART ${j.dart?'설정됨':'키 필요'} · SEC ${j.sec?'연락 이메일 설정됨':'이메일 필요'} · FRED ${j.fred?'설정됨':'선택 키 필요'}`)).catch(err=>status(err.message,true));
})();
