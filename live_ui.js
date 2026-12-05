(()=>{
'use strict';
const box=document.getElementById('livePanel'), e=id=>document.getElementById(id), fin=F.slice(0,7), mac=F.slice(7), fields=[...fin,...mac,'strategy','strategy_source','macro_source'];
let companies=[], live=null, busy=false, pendingChoice=null;
const autoFields=[...mac,'production_yoy'];
const display=x=>x===null||x===undefined||x===''?'—':typeof x==='number'?x.toLocaleString('ko-KR',{maximumFractionDigits:2}):String(x);
const safeLink=(url,label)=>/^https:\/\//.test(url||'')?`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`:esc(label);
async function api(action,p={}){if(!location.protocol.startsWith('http'))throw Error('START_WINDOWS.bat로 로컬 서버를 먼저 실행하세요.');const res=await fetch('/api/live/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});const j=await res.json();if(!res.ok)throw Error(j.error||'공식 데이터 연결 실패');return j;}
function status(s,err=false){e('liveStatus').textContent=s;e('liveStatus').className=err?'err':'caption';}
async function work(fn){if(busy)return;busy=true;e('quickAutoKnn').disabled=true;box.querySelectorAll('button').forEach(b=>b.disabled=true);try{await fn()}catch(err){status(err.message,true)}finally{busy=false;box.querySelectorAll('button').forEach(b=>b.disabled=false);e('liveImport').disabled=!live||live.rows.filter(complete).length<6;e('quickAutoKnn').disabled=!live;}}
function query(){return {market:e('liveMarket').value,start:+e('liveStart').value,end:+e('liveEnd').value,scope:e('liveScope').value};}
function clearFinancials(){live=null;e('quickTools').hidden=true;e('quickLinkBox').hidden=true;e('quickLinkValue').value='';e('quickToolStatus').textContent='';e('quickAutoKnn').disabled=true;e('quickBody').innerHTML='<div class="card"><p>기업을 검색하면 이곳에 공시 기반 간편 리포트가 열려요.</p></div>';e('liveDetail').hidden=true;e('liveEdit').hidden=true;e('liveImport').disabled=true;}
function clearChoices(){clearFinancials();companies=[];pendingChoice=null;e('liveChoices').replaceChildren(new Option('검색 결과를 선택하세요',''));}
e('quickWorkspaceSave').onclick=()=>{
 if(!live)return;
 const pair=financialPairs(live.officialRows),last=pair.last;
 const url=makeReportLink(location.origin,live,new Date().getUTCFullYear());
 if(!last||!url){e('quickToolStatus').textContent='저장할 공시 리포트가 아직 없어요.';return;}
 const u=new URL(url), neighbors=autoNeighbors(pair.sorted,last,live.autoLabels);
 window.dispatchEvent(new CustomEvent('firam:workspace-report',{detail:{path:'api',company:live.name,code:u.searchParams.get('company'),market:live.period.market,from:Number(u.searchParams.get('from')),to:Number(u.searchParams.get('to')),scope:live.period.scope,reference:last.quarter,margin:margin(last),revenue:last.revenue,unit:live.unit,cases:(neighbors.matches||[]).map(x=>({quarter:x.r.quarter,next:x.next.quarter,delta:x.delta}))}}));
};
e('liveMarket').onchange=()=>{clearChoices();e('liveScope').disabled=e('liveMarket').value==='US';e('liveQuery').placeholder=e('liveMarket').value==='KR'?'삼성전자 / 005930 / DART 고유번호':'Apple / AAPL / CIK';};
function publicPreset(params,year){
  const market=params.get('market'), company=(params.get('company')||'').toUpperCase(), scope=params.get('scope');
  const y1=params.get('from')||'',y2=params.get('to')||'';
  if(!/^\d{4}$/.test(y1)||!/^\d{4}$/.test(y2))return null;
  if(market==='KR'&&!/^\d{6}$|^\d{8}$/.test(company))return null;
  if(market==='US'&&!/^(?:\d{1,10}|[A-Z][A-Z0-9.-]{0,11})$/.test(company))return null;
  if(!['KR','US'].includes(market)||Number(y1)<1990||Number(y2)>year||Number(y2)<Number(y1)||Number(y2)-Number(y1)+1>(market==='KR'?6:16))return null;
  if(market==='KR'&&!['CFS','OFS'].includes(scope))return null;
  return {market,company,start:y1,end:y2,scope:market==='KR'?scope:'CFS'};
}
function makeReportLink(origin,data,year){
  if(!data?.period||!data?.company)return '';
  const q=data.period,c=data.company;
  const preferred=q.market==='KR'&&(c.ticker||'').match(/^\d{6}$/)?c.ticker:c.id||c.ticker;
  const params=new URLSearchParams({company:preferred||'',market:q.market,from:String(q.start),to:String(q.end),scope:q.scope||'CFS'});
  if(!publicPreset(params,year))return '';
  return new URL('/?'+params.toString()+'#search',origin).href;
}
function applySharedPreset(){
  if(location.hash!=='#search')return false;
  const q=publicPreset(new URLSearchParams(location.search),new Date().getUTCFullYear());
  if(!q)return false;
  e('liveMarket').value=q.market;
  e('liveMarket').onchange();
  e('liveQuery').value=q.company;
  e('liveStart').value=q.start;e('liveEnd').value=q.end;e('liveScope').value=q.scope;
  e('reportPresetNotice').textContent=`공유된 조회 조건: ${q.company} · ${q.start}~${q.end}년. ‘기업 검색하고 간편 리포트 보기’를 누르면 다시 조회해요.`;
  e('reportPresetNotice').hidden=false;
  return true;
}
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
  live=j;live.period=q;live.company=c;live.officialRows=j.rows.map(r=>({...r}));live.autoSources={};live.autoLabels={};live.autoWarnings=[];live.autoAttempted=false;
  live.rows.forEach(r=>{autoFields.forEach(f=>r[f]=null);r.strategy='';r.strategy_source='';r.macro_source='';});
  render();
  status(`${j.name}: 공식 재무자료 ${j.rows.length}개 분기 조회. 누락은 —로 표시합니다.`);
  return true;
}
const macroStatus=(count,warnings)=>`경제지표 ${count}개 추가. 확인되지 않은 값은 비워뒀습니다.${warnings.length?' '+warnings.join(' '):''}`;
async function fillMacro(){
  if(!live)throw Error('기업을 먼저 조회하세요');
  live.autoAttempted=true;
  status('FRED와 한국은행에서 사용 가능한 경제지표를 확인 중…');
  let j;
  try {j=await api('macro',live.period);}
  catch(err){live.autoWarnings=[`경제지표 조회를 마치지 못했습니다: ${err.message}`];status(macroStatus(0,live.autoWarnings),true);return;}
  let count=0;
  Object.assign(live.autoSources,j.sources||{});Object.assign(live.autoLabels,j.labels||{});
  live.autoWarnings=Array.isArray(j.warnings)?j.warnings:[];
  for(const r of live.officialRows){
    const values=j.rows[r.quarter]||{};
    for(const f of autoFields)if(Number.isFinite(values[f])&&live.autoSources[f])r[f]=values[f];
  }
  for(const r of live.rows){
    const values=j.rows[r.quarter]||{};
    for(const f of autoFields){
      if(r[f]!==null||!Number.isFinite(values[f])||!live.autoSources[f])continue;
      r[f]=values[f];count++;
      if(f!=='production_yoy')r.macro_source+=(r.macro_source?' / ':'')+live.autoSources[f]+' (분기 평균)';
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
function quarterIndex(q){
  const m=/^(\d{4})-Q([1-4])$/.exec(q);
  return m?Number(m[1])*4+Number(m[2])-1:NaN;
}
function autoNeighbors(sorted,reference,labels){
  if(!reference||margin(reference)===null)return {reason:'최근 분기의 매출과 영업이익률이 필요합니다.'};
  const refId=quarterIndex(reference.quarter);
  const byQ=new Map(sorted.map(r=>[quarterIndex(r.quarter),r]));
  const pool=sorted.map(r=>({r,next:byQ.get(quarterIndex(r.quarter)+1)})).filter(x=>x.next&&quarterIndex(x.next.quarter)<refId&&margin(x.r)!==null&&margin(x.next)!==null);
  if(pool.length<3)return {reason:`다음 분기 실적까지 확인된 과거 사례가 ${pool.length}개예요. 최소 3개가 필요하니 검색 화면에서 시작 연도를 앞당겨 보세요.`};
  const cashRatio=r=>Number.isFinite(r.cashflow)&&r.revenue>0?100*r.cashflow/r.revenue:null;
  const candidates=[
    ['매출(로그)',r=>Math.log(r.revenue)],['영업이익률',margin],['영업현금흐름률',cashRatio],
    [labels.fx||'원/달러 환율',r=>r.fx],
    [labels.rate||'정책금리',r=>r.rate],
    [labels.production_yoy||'제조업 생산 증가율',r=>r.production_yoy],
  ];
  const metrics=candidates.flatMap(([label,value])=>{
    const ref=value(reference), raw=pool.map(x=>value(x.r));
    if(!Number.isFinite(ref)||!raw.every(Number.isFinite))return [];
    const mean=raw.reduce((a,b)=>a+b,0)/raw.length;
    const sd=Math.sqrt(raw.reduce((a,x)=>a+(x-mean)**2,0)/raw.length);
    return sd>1e-9?[{label,value,sd}]:[];
  });
  if(!metrics.length)return {reason:'공통으로 확보된 지표에 변화가 없어 유사도를 비교할 수 없습니다.'};
  const ranked=pool.map(({r,next})=>({r,next,distance:Math.hypot(...metrics.map(m=>(m.value(r)-m.value(reference))/m.sd)),delta:margin(next)-margin(r)})).sort((a,b)=>a.distance-b.distance||b.r.quarter.localeCompare(a.r.quarter));
  const matches=ranked.slice(0,5);
  const average=matches.reduce((sum,r)=>sum+r.delta,0)/matches.length;
  return {metrics,matches,ranked,average,total:pool.length};
}
const vizPaths={sales:'M4 18V5m0 13h16M7 14l4-4 4 2 5-6',margin:'M4 19h16M7 16v-5m5 5V8m5 8V5',cash:'M4 6h16v12H4zM8 12h8',compare:'M12 4v16M5 8h7m0 4h7m-11 4h4'};
const chartIcon=key=>`<span class="q-icon" aria-hidden="true"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${vizPaths[key]}"/></svg></span>`;
function trendChart(rows,title,value,unit,kind){
  const span=rows.slice(-12), first=quarterIndex(span[0]?.quarter||''), last=quarterIndex(span.at(-1)?.quarter||'');
  if(!Number.isFinite(first)||!Number.isFinite(last)||last-first>64)return '';
  const map=new Map(span.map(r=>[quarterIndex(r.quarter),r]));
  const points=Array.from({length:last-first+1},(_,i)=>{
    const q=first+i,r=map.get(q);
    return {label:Math.floor(q/4)+'-Q'+(q%4+1),v:r?value(r):null};
  });
  const values=points.map(p=>p.v).filter(Number.isFinite);
  const titleMarkup=`<figcaption>${chartIcon(kind)}<strong>${esc(title)}</strong><small>${esc(unit)}</small></figcaption>`;
  if(!values.length)return `<figure class="q-viz">${titleMarkup}<p class="caption">표시할 자료가 없어요.</p></figure>`;
  const min=Math.min(...values), max=Math.max(...values), pad=(max-min)*.13||Math.max(Math.abs(max)*.05,.1);
  const x=i=>72+(points.length===1?184:i*368/(points.length-1));
  const y=v=>14+(max+pad-v)*134/(max-min+2*pad);
  const ys=[...new Set([max,(min+max)/2,min])];
  const compact=new Intl.NumberFormat('ko-KR',{notation:'compact',maximumFractionDigits:1});
  const shown=v=>kind==='margin'?display(v)+'%':compact.format(v);
  const axis=ys.map(v=>`<line class="q-gridline" x1="72" x2="440" y1="${y(v)}" y2="${y(v)}"/><text x="64" y="${y(v)+4}" text-anchor="end">${esc(shown(v))}</text>`).join('');
  const xs=new Set([0,Math.round((points.length-1)/2),points.length-1]);
  const ticks=points.map((p,i)=>xs.has(i)?`<text x="${x(i)}" y="171" text-anchor="${points.length===1?'middle':i===0?'start':i===points.length-1?'end':'middle'}">${esc(p.label)}</text>`:'').join('');
  const segments=points.map((p,i)=>Number.isFinite(p.v)&&Number.isFinite(points[i-1]?.v)?`<line class="q-line" x1="${x(i-1)}" x2="${x(i)}" y1="${y(points[i-1].v)}" y2="${y(p.v)}"/>`:'').join('');
  const dots=points.map((p,i)=>Number.isFinite(p.v)?`<circle class="q-dot" cx="${x(i)}" cy="${y(p.v)}" r="${i===points.length-1?5:3.5}"><title>${esc(p.label+' · '+display(p.v)+' '+unit)}</title></circle>`:'').join('');
  const summary=points.map(p=>p.label+' '+(Number.isFinite(p.v)?display(p.v)+' '+unit:'자료 없음')).join(', ');
  return `<figure class="q-viz q-${kind}">${titleMarkup}<svg viewBox="0 0 460 186" role="img" aria-label="${esc(title+' : '+summary)}" class="q-chart">${axis}${ticks}${segments}${dots}</svg><p class="caption">최근 최대 12개 공시 분기 · 빈 분기는 연결하지 않아요.</p></figure>`;
}
function comparisonBars(cases){
  if(!cases?.length)return '';
  const max=Math.max(.01,...cases.map(c=>Math.abs(c.delta)));
  return `<figure class="q-viz q-comparison"><figcaption>${chartIcon('compare')}<strong>유사 분기의 다음 분기 영업이익률 변화</strong></figcaption><div class="q-bar-key" aria-hidden="true"><span>감소 ←</span><span>0</span><span>→ 증가</span></div><ul class="q-bar-list">${cases.map(c=>`<li><span>${esc(c.r.quarter)}</span><div class="q-bar-track" aria-hidden="true"><i class="${c.delta<0?'q-down':'q-up'}" style="--q-length:${(Math.abs(c.delta)/max*50).toFixed(2)}%"></i></div><strong>${esc(signed(c.delta,'%p'))}</strong></li>`).join('')}</ul></figure>`;
}
function growthSnapshot(cases){
  const rates=(cases||[]).map(c=>difference(c.next.revenue,c.r.revenue,true)).filter(Number.isFinite);
  if(!rates.length)return '';
  const average=rates.reduce((a,b)=>a+b,0)/rates.length;
  return `<aside class="q-growth"><div class="q-growth-label">${chartIcon('sales')}<strong>유사 사례의 다음 분기 매출 성장률</strong></div><p><strong>${esc(signed(average,'%'))}</strong> <span>평균 · ${rates.length}건</span></p><p class="caption">과거 관측 범위 ${esc(signed(Math.min(...rates),'%'))} ~ ${esc(signed(Math.max(...rates),'%'))} · 각 사례의 직전 분기 대비. 미래 예상치가 아니에요.</p></aside>`;
}
const qTable=(columns,rows)=>`<div class="scroll"><table><thead><tr>${columns.map(c=>`<th scope="col">${esc(c)}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>`;
const qRow=(...cells)=>`<tr>${cells.map(c=>`<td>${esc(c)}</td>`).join('')}</tr>`;
const qCard=(id,num,title,body)=>`<section class="card" id="${id}"><div class="eyebrow">${num} / 자동 KNN</div><h2>${title}</h2>${body}</section>`;
function strategyCards(result){
  if(!result.ranked)return {html:'<p>과거 사례가 부족해 점수를 산출하지 않았어요.</p>',scored:[]};
  const supplied=new Map(live.rows.map(r=>[r.quarter,r]));
  const grouped=new Map();
  for(const c of result.ranked){
    const m=supplied.get(c.r.quarter);
    const name=m?.strategy?.trim(), source=m?.strategy_source?.trim();
    if(!name||!source||!m.user_reviewed)continue;
    if(!grouped.has(name))grouped.set(name,[]);
    grouped.get(name).push({...c,source});
  }
  const scored=[...grouped.entries()].map(([name,cases])=>{
    const score=cases.length>=3?Math.round(100*cases.filter(c=>c.delta>0).length/cases.length):null;
    return {name,cases,score};
  }).sort((a,b)=>(b.score??-1)-(a.score??-1)||b.cases.length-a.cases.length||a.name.localeCompare(b.name));
  if(!scored.length)return {html:'<p><strong>점수 미산출</strong> · 공식 재무제표만으로는 그 분기에 어떤 전략을 실행했는지 확인할 수 없어요.</p><p class="caption">전문가 입력에서 실제 전략명과 근거를 저장하면 비교할 수 있어요. 전략당 다음 분기 공시가 확인된 사례가 최소 3개 필요합니다.</p>',scored:[]};
  return {html:qTable(['실행 전략','공시가 있는 사례','관측 점수','근거'],scored.map(s=>qRow(s.name,s.cases.length,s.score===null?'보류 · 표본 부족':s.score+'/100',s.cases.slice(0,3).map(c=>c.r.quarter+' '+c.source).join(' / '))).join(''))+'<p class="caption">사용자 입력 전략과 근거를 독립 검증하지 않았습니다. 점수는 해당 전략의 사례 중 다음 분기 영업이익률이 개선된 비율이며, 성공 확률이나 전략의 인과효과가 아닙니다. 전문가 리포트의 추천 점수와 산식이 다릅니다.</p>',scored};
}
function scenarioCards(sorted,last,base){
  if(!base.matches)return '<p>기준 비교를 계산할 수 없어 가정 비교도 표시하지 않았어요.</p>';
  const labels=live.autoLabels, enabled=new Set(base.metrics.map(x=>x.label));
  const cases=[['기준 · 실제 값',last]];
  if(enabled.has(labels.fx||'원/달러 환율'))cases.push(['원/달러 환율 +5%',{...last,fx:last.fx*1.05}]);
  if(enabled.has(labels.rate||'정책금리'))cases.push(['기준금리 +0.5%p',{...last,rate:last.rate+0.5}]);
  if(cases.length===1)return '<p>환율이나 금리의 공통 자료가 부족해 가정 비교를 계산하지 않았어요.</p>';
  return qTable(['가정','선택된 과거 분기','해당 사례의 다음 분기 이익률 변화 평균'],cases.map(([name,input])=>{
    const x=input===last?base:autoNeighbors(sorted,input,labels);
    return qRow(name,x.matches?.map(m=>m.r.quarter).join(', ')||'—',signed(x.average,'%p'));
  }).join(''))+'<p class="caption">나머지 입력은 실제 값으로 고정하고 비교 대상만 다시 골랐어요. 환율이나 금리의 인과효과, 미래 예측이 아닙니다.</p>';
}
function walkForward(sorted,labels){
  const byQ=new Map(sorted.map(r=>[quarterIndex(r.quarter),r]));
  const checks=[];
  for(const reference of sorted){
    const next=byQ.get(quarterIndex(reference.quarter)+1);
    if(!next||margin(reference)===null||margin(next)===null)continue;
    const result=autoNeighbors(sorted,reference,labels);
    if(!result.matches)continue;
    const actual=margin(next)-margin(reference);
    checks.push({reference,next,estimate:result.average,actual,k:result.matches.length});
  }
  const mae=checks.length?checks.reduce((s,c)=>s+Math.abs(c.estimate-c.actual),0)/checks.length:null;
  const naive=checks.length?checks.reduce((s,c)=>s+Math.abs(c.actual),0)/checks.length:null;
  return {checks,mae,naive};
}
function validationCards(v){
  if(!v.checks.length)return '<p>시간순 검증에 필요한 사례가 부족해요. 시작 연도를 앞당기면 검증 가능한 구간이 늘어날 수 있어요.</p>';
  return `<p><strong>${v.checks.length}회 비교</strong> · 평균 절대오차 <strong>${esc(display(v.mae))}%p</strong> · 변화 없음 기준 ${esc(display(v.naive))}%p. 낮을수록 실제 변화에 가까웠어요.</p>`+qTable(['기준 분기','사례 수','비교값','실제 변화','절대오차'],v.checks.map(c=>qRow(c.reference.quarter,c.k,signed(c.estimate,'%p'),signed(c.actual,'%p'),display(Math.abs(c.estimate-c.actual))+'%p')).join(''))+'<p class="caption">각 기준 분기보다 앞선 실적만으로 비교값을 만들고, 그다음 분기 실제 변화와 대조했어요. 현재 확보한 수정 공표치 기준이며, 과거 당시의 데이터 공개 시점까지 재현한 검증은 아닙니다. 표본이 적으면 오차 비교는 참고만 하세요.</p>';
}
function neighborMarkup(sorted,last){
  const result=autoNeighbors(sorted,last,live.autoLabels);
  const strategy=strategyCards(result);
  const validation=walkForward(sorted,live.autoLabels);
  const summary=result.reason?'<p>'+esc(result.reason)+'</p>':`<p><strong>${esc(last.quarter)}</strong>와 비슷한 과거 ${result.matches.length}개 분기에서 그다음 분기 영업이익률이 평균 <strong>${esc(signed(result.average,'%p'))}</strong> 변했어요.</p><p class="caption">확인된 과거 실적의 관측값입니다. 예측이나 투자·전략 추천은 아닙니다.</p>`;
  const rows=result.matches?.map(({r,next,delta})=>`<tr><td>${esc(r.quarter)}</td><td>${esc(next.quarter)}</td><td>${esc(toPercent(margin(r)))}</td><td>${esc(toPercent(margin(next)))}</td><td>${esc(signed(delta,'%p'))}</td><td>${next.source?safeLink(next.source,'실적 공시'):'—'}</td></tr>`).join('')||'';
  const similar=result.matches?comparisonBars(result.matches)+qTable(['유사 분기','다음 분기','당시 영업이익률','다음 영업이익률','변화','근거'],rows)+`<p class="caption">비교 후보 ${result.total}개. 사용 지표: ${result.metrics.map(x=>esc(x.label)).join(' · ')}. 모든 후보와 기준 분기에 공통으로 확인된 값만 사용했어요.</p>`:'<p>'+esc(result.reason)+'</p>';
  const strategyCount=strategy.scored.filter(s=>s.score!==null).length;
  const memo=`<p><strong>검토 안건:</strong> ${esc(live.name)}의 ${esc(last.quarter)} 재무 흐름과 과거 사례를 검토합니다.</p><ul><li><strong>관측:</strong> ${result.matches?esc(`유사 ${result.matches.length}개 사례의 후속 영업이익률 변화 평균 ${signed(result.average,'%p')}.`):'비교 표본 부족.'}</li><li><strong>검증:</strong> ${validation.checks.length?esc(`시간순 ${validation.checks.length}회, 절대오차 평균 ${display(validation.mae)}%p (변화 없음 기준 ${display(validation.naive)}%p).`):'시간순 검증 자료 부족.'}</li><li class="q-exclude-print"><strong>판단 보류:</strong> ${strategyCount?'점수와 근거는 참고 자료입니다. 실제 전략의 효과는 따로 확인하세요.':'전략명과 근거가 입력된 사례가 충분하지 않아 점수를 매기지 않았습니다.'}</li><li><strong>확인할 것:</strong> 회사 공시에서 수익성 변화가 일회성인지 확인하고, 중요한 결정은 현금흐름과 공급·수요 가정을 따로 점검하세요.</li></ul>`;
  return `<div id="quickNeighbors" tabindex="-1"><nav class="quick-report-nav" aria-label="자동 KNN 리포트 목차"><button type="button" data-quick-section="quickStrategy">전략 리포트</button><button type="button" data-quick-section="quickScores">추천 점수</button><button type="button" data-quick-section="quickSimilar">유사 분기</button><button type="button" data-quick-section="quickScenarios">가정 비교</button><button type="button" data-quick-section="quickValidation">시간순 검증</button><button type="button" data-quick-section="quickMemo">검토 메모</button></nav>${qCard('quickStrategy','01','전략 리포트',summary+growthSnapshot(result.matches))}${qCard('quickScores','02','전략별 추천 점수',strategy.html)}${qCard('quickSimilar','03','유사 분기',similar)}${qCard('quickScenarios','04','가정 비교',scenarioCards(sorted,last,result))}${qCard('quickValidation','05','시간순 검증',validationCards(validation))}${qCard('quickMemo','06','이사회 검토 메모',memo)}</div>`;
}
function quickReport(showNeighbors=false,jump=false){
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
  const neighbors=showNeighbors?neighborMarkup(sorted,last):'';
  e('quickBody').innerHTML=`<div class="card quick-summary"><div class="eyebrow">${badges}</div><h2>${esc(live.name)}</h2><div class="statgrid"><div class="stat">${chartIcon('sales')}<small>최근 분기 매출</small><strong>${esc(display(last.revenue))}</strong><small>전년 같은 분기: ${esc(signed(revenueChange,'%'))}</small></div><div class="stat">${chartIcon('margin')}<small>영업이익률</small><strong>${esc(toPercent(margin(last)))}</strong><small>전년 같은 분기: ${esc(signed(marginChange,'%p'))}</small></div><div class="stat">${chartIcon('cash')}<small>영업현금흐름</small><strong>${esc(display(last.cashflow))}</strong><small>${unit}</small></div></div><p class="caption">전년 같은 분기와 직접 비교합니다. 임의로 0을 넣거나 빠진 분기를 추정하지 않습니다.</p><p class="caption q-print-only">FIRAM (피램) · 공시 기준 ${badges} · 수동 입력 전략과 점수는 인쇄본에 포함되지 않습니다.</p></div><div class="q-trends">${trendChart(sorted,'분기 매출',r=>r.revenue,live.unit,'sales')}${trendChart(sorted,'영업이익률',margin,'%','margin')}</div>${neighbors}<div class="card"><h2>분기별 추세</h2><p class="caption">재무: ${unit} · 경제지표: 확보한 분기 평균만 표시. —는 자료 없음입니다.</p><div class="scroll"><table class="quick-trend"><thead><tr><th scope="col">분기</th><th scope="col">매출</th><th scope="col">영업이익</th><th scope="col">영업이익률</th><th scope="col">영업현금흐름</th><th scope="col">원/달러 환율</th><th scope="col">${rateLabel}</th><th scope="col">제조업 생산 증가율</th><th scope="col">원문</th></tr></thead><tbody>${sorted.map(r=>`<tr><td>${esc(r.quarter)}</td><td>${esc(display(r.revenue))}</td><td>${esc(display(r.operating_profit))}</td><td>${esc(toPercent(margin(r)))}</td><td>${esc(display(r.cashflow))}</td><td>${esc(fmtMacro(r,'fx'))}</td><td>${esc(fmtMacro(r,'rate'))}</td><td>${esc(fmtMacro(r,'production_yoy'))}</td><td>${r.source?safeLink(r.source,'재무 공시'):'—'}</td></tr>`).join('')}</tbody></table></div><p class="caption">${sourceLinks?'경제지표 출처: '+sourceLinks:'자동으로 확보한 경제지표 출처가 없습니다.'} ${notes}</p><p class="caption">PMI·DRAM 등 확인되지 않은 지표는 이 리포트에 넣지 않습니다. 제조업 생산은 전년 같은 달 대비 증가율의 분기 평균입니다. 세부 공시와 수동 편집은 기업 검색 화면에서 열 수 있습니다.</p></div>`;
  e('quickTools').hidden=false;
  e('quickShare').disabled=!makeReportLink(location.origin,live,new Date().getUTCFullYear());
  e('quickBody').querySelectorAll('[data-quick-section]').forEach(button=>{button.onclick=()=>{const section=e(button.dataset.quickSection);section.setAttribute('tabindex','-1');section.focus({preventScroll:true});section.scrollIntoView({block:'start'});};});
  window.dispatchEvent(new CustomEvent('tamago:quick-report'));
  if(jump){e('quickNeighbors').focus({preventScroll:true});e('quickNeighbors').scrollIntoView({block:'start'});}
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
  if(await loadFinancials(q,c)){await fillMacro();quickReport(true);}
});
e('liveQuickOpen').onclick=()=>{try{quickReport()}catch(err){status(err.message,true)}};
function render(){const r=live.rows;const n=r.length;const filled=r.reduce((s,x)=>s+fin.filter(f=>Number.isFinite(x[f])).length,0);const comp=r.filter(complete).length;e('liveDetail').hidden=false;e('liveName').textContent=live.name+' · '+live.unit;e('liveSummary').innerHTML=`<div class="statgrid"><div class="stat"><small>조회 분기</small><strong>${n}</strong></div><div class="stat"><small>재무 항목 확보율</small><strong>${n?Math.round(100*filled/(n*7)):0}%</strong></div><div class="stat"><small>KNN 입력 완성 분기</small><strong>${comp}</strong></div></div><p class="caption">${live.notes.map(esc).join(' / ')} · ${safeLink(live.profile,'공식 공시 사이트')}</p>`;e('liveRows').innerHTML=r.map((x,i)=>`<tr><td><button data-row="${i}">${esc(x.quarter)}</button></td>${fin.map(f=>`<td class="num">${esc(display(x[f]))}</td>`).join('')}<td class="num">${x.revenue>0&&Number.isFinite(x.operating_profit)?(100*x.operating_profit/x.revenue).toFixed(2)+'%':'—'}</td><td>${mac.filter(f=>Number.isFinite(x[f])).length}/6</td><td>${esc(x.strategy||'미분류')}</td><td>${safeLink(x.source,'재무 공시')}</td></tr>`).join('');e('liveRows').querySelectorAll('[data-row]').forEach(b=>b.onclick=()=>edit(+b.dataset.row));e('liveEdit').hidden=true;e('liveImport').disabled=comp<6;}
function complete(r){return F.every(f=>Number.isFinite(r[f]))&&r.revenue>0&&r.fx>0&&r.pmi>=0&&r.pmi<=100&&['cash','debt','inventory','capex'].every(f=>r[f]>=0)&&r.strategy.trim()&&r.strategy_source.trim()&&r.macro_source.trim();}
function edit(i){const r=live.rows[i];e('liveEdit').hidden=false;e('liveEditTitle').textContent=r.quarter+' · 지표 / 전략 검증';e('liveEditFields').replaceChildren();fields.forEach(f=>{let d=document.createElement('div');d.className='field';let label=document.createElement('label');label.textContent=f==='strategy'?'실행한 경영전략':f==='strategy_source'?'전략 근거 (공시 URL 또는 문서명·페이지)':f==='macro_source'?'경제 지표 출처 및 정의':L[F.indexOf(f)];let input=document.createElement('input');input.type=F.includes(f)?'number':'text';input.step='any';input.value=r[f]??'';input.id='edit_'+f;d.append(label,input);e('liveEditFields').append(d)});e('liveSave').onclick=()=>{fields.forEach(f=>{let v=e('edit_'+f).value.trim();r[f]=F.includes(f)?(v===''?null:Number(v)):v;});r.user_reviewed=true;render();status('분기 편집 저장. 입력값은 사용자 검토 자료로 표시됩니다.');};e('liveEdit').scrollIntoView({block:'nearest'});}
const analyzeOfficial=()=>work(async()=>{
  if(!live)throw Error('공식 재무제표를 먼저 불러오세요');
  if(!live.autoAttempted)await fillMacro();
  quickReport(true,true);
});
e('liveAutoKnn').onclick=analyzeOfficial;
e('quickAutoKnn').onclick=analyzeOfficial;
e('liveMacro').onclick=()=>work(fillMacro);
e('liveCsv').onclick=()=>{if(!live||!live.rows.length){status('저장할 데이터가 없습니다.',true);return}download('firam_official_financials.csv',toCSV(live.rows.map(({tags,...r})=>({...r,unit:live.unit,account_tags:JSON.stringify(tags)}))),'text/csv;charset=utf-8');};
e('liveImport').onclick=()=>{try{if(!live)throw Error('기업 조회 필요');let a=live.rows.filter(complete).map(r=>({...r,source:[r.source,'전략: '+r.strategy_source,'경제: '+r.macro_source,r.user_reviewed?'사용자 검토·수정':''].filter(Boolean).join(' | '),unit:live.unit}));let data=prepare(a), k=+$('k').value;if(data.filter(r=>r.delta!==null).length<k)throw Error(`다음 분기 성과까지 확인된 연속 사례 ${k}개 이상 필요. 빈 지표·전략·출처를 검토하세요.`);dataset(a,false);e('mode').textContent='공식 공시 + 사용자 검토 데이터';e('dataInfo').textContent=`${a.length}개 완성 분기 · ${live.unit} · 전략 및 경제지표는 사용자 검토`;e('financialUnit').textContent=live.unit+' · 분기';status('KNN 분석에 연결했습니다. 불완전 분기는 제외됩니다.');e('company').scrollIntoView({block:'center'});}catch(err){status(err.message,true)}};
e('reset').addEventListener('click',()=>{e('financialUnit').textContent='억원 · 분기'});
e('file').addEventListener('change',()=>{e('financialUnit').textContent='업로드 단위 확인'});
e('quickShare').onclick=async()=>{
  const link=makeReportLink(location.origin,live,new Date().getUTCFullYear());
  if(!link)return;
  const msg=e('quickToolStatus');
  try{
    await navigator.clipboard.writeText(link);
    e('quickLinkBox').hidden=true;msg.textContent='조회 조건 링크를 복사했어요.';
  }catch{
    const field=e('quickLinkValue');
    e('quickLinkBox').hidden=false;field.value=link;field.focus();field.select();
    msg.textContent='자동 복사가 안 되어 링크를 표시했어요. 선택된 주소를 복사하세요.';
  }
};
e('quickPrint').onclick=()=>{
  if(!live)return;
  const body=document.body;
  body.classList.add('q-report-print');
  window.addEventListener('afterprint',()=>body.classList.remove('q-report-print'),{once:true});
  window.print();
};
const lastYear=new Date().getUTCFullYear()-1;
e('liveStart').value=String(lastYear-1);e('liveEnd').value=String(lastYear);
applySharedPreset();
api('status').then(j=>!busy&&!live&&status(`공식 API 설정: OpenDART ${j.dart?'설정됨':'키 필요'} · SEC ${j.sec?'연락 이메일 설정됨':'이메일 필요'} · FRED ${j.fred?'설정됨':'선택 키 필요'}`)).catch(err=>status(err.message,true));
})();
