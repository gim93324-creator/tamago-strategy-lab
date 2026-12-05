"""Official public filings adapters. No fabricated values; missing facts remain None."""
import os, re, io, json, time, zipfile, urllib.request, urllib.parse, urllib.error, xml.etree.ElementTree as ET, datetime as dt, statistics, threading
from functools import lru_cache
from calendar import monthrange
from html.parser import HTMLParser
FIN=['revenue','operating_profit','cash','debt','inventory','cashflow','capex']
MAC=['gdp','pmi','rate','fx','dram','demand']
DART='https://opendart.fss.or.kr/api/'
SEC='https://data.sec.gov/'
LOCK=threading.Lock(); LAST=0

def get(url, sec=False, limit=100_000_000, timeout=35):
    global LAST
    headers={'User-Agent':'TAMAGO Strategy Lab/2.0'}
    if sec:
        email=os.getenv('SEC_CONTACT_EMAIL','').strip()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email): raise ValueError('서버에 SEC_CONTACT_EMAIL (본인 연락 이메일) 설정 필요')
        headers['User-Agent']='TAMAGO Strategy Lab research '+email
    try:
        with LOCK:
            time.sleep(max(0,.25-(time.monotonic()-LAST))); LAST=time.monotonic()
            with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=timeout) as r: b=r.read(limit+1)
        if len(b)>limit: raise ValueError('공식 응답 용량 제한 초과')
        return b
    except urllib.error.HTTPError as e: raise ValueError(f'공식 데이터 서버 HTTP {e.code}: 권한·호출 제한 확인') from None
    except (urllib.error.URLError,TimeoutError): raise ValueError('공식 데이터 서버 연결 실패: 인터넷 및 방화벽 확인') from None

def dart(path,**params):
    key=os.getenv('DART_API_KEY','').strip()
    if not key: raise ValueError('서버에 DART_API_KEY 설정 필요')
    b=get(DART+path+'?'+urllib.parse.urlencode(dict(crtfc_key=key,**params)))
    if path.endswith('.xml'): return b
    j=json.loads(b); code=j.get('status')
    if code in ('013','014'): return None
    if code!='000': raise ValueError('OpenDART 응답 코드 '+str(code)+' (인증키·요청 한도·서비스 상태 확인)')
    return j

@lru_cache(maxsize=2)
def dart_directory(day):
    b=dart('corpCode.xml')
    if not zipfile.is_zipfile(io.BytesIO(b)): raise ValueError('OpenDART 기업 목록 조회 실패: API 키와 상태 확인')
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        f=next(n for n in z.namelist() if n.lower().endswith('.xml')); root=ET.fromstring(z.read(f))
    return [{'id':x.findtext('corp_code','').strip(),'name':x.findtext('corp_name','').strip(),'ticker':x.findtext('stock_code','').strip(),'market':'KR'} for x in root.findall('list')]

@lru_cache(maxsize=2)
def sec_directory(day):
    j=json.loads(get('https://www.sec.gov/files/company_tickers.json',True)); return [{'id':str(x['cik_str']).zfill(10),'name':x['title'],'ticker':x['ticker'],'market':'US'} for x in j.values()]

@lru_cache(maxsize=1)
def sec_history(day):
    return get('https://www.sec.gov/Archives/edgar/cik-lookup-data.txt',True).decode('latin-1').splitlines()

def norm(s): return re.sub(r'[^\w]','',str(s).casefold())
def search(market,q,history=False):
    q=str(q).strip(); n=norm(q)
    if len(n)<2: raise ValueError('기업명 또는 종목코드를 2자 이상 입력하세요')
    day=dt.date.today().isoformat()
    if market=='KR':
        if re.fullmatch(r'\d{8}',q): return [{'id':q,'name':'DART '+q,'ticker':'','market':'KR'}]
        source=dart_directory(day)
        if re.fullmatch(r'\d{6}',q):
            return [r for r in source if r['ticker']==q]
    elif market=='US':
        if re.fullmatch(r'\d{1,10}',q): return [{'id':q.zfill(10),'name':'CIK '+q.zfill(10),'ticker':'','market':'US'}]
        source=sec_directory(day)
        if history:
            more=[]
            for line in sec_history(day):
                p=line.rstrip(':').rsplit(':',1)
                if len(p)==2 and p[1].isdigit() and n in norm(p[0]): more.append({'id':p[1].zfill(10),'name':p[0],'ticker':'','market':'US'})
            source=source+more
    else: raise ValueError('시장 오류')
    matches=[]
    for r in source:
        name,ticker=norm(r['name']),norm(r['ticker'])
        if n in name or n==ticker or q==r['id']:
            score=0 if n in (name,ticker) or q==r['id'] else 1 if name.startswith(n) else 2
            unlisted=market=='KR' and not ticker
            matches.append((score,unlisted,len(name),r))
    out=[]; seen=set()
    for _,__,___,r in sorted(matches,key=lambda t:(t[0],t[1],t[2],t[3]['name'])):
        if r['id'] not in seen: out.append(r);seen.add(r['id'])
        if len(out)>=50:break
    return out

# debt = total liabilities, not interest-bearing debt; capex = purchase of PPE only.
DART_TAGS={
'revenue':(['ifrs-full_Revenue','ifrs_Revenue'],['매출액','매출','영업수익','수익(매출액)'],('IS','CIS')),
'operating_profit':(['dart_OperatingIncomeLoss','ifrs-full_ProfitLossFromOperatingActivities'],['영업이익','영업이익(손실)','영업손익'],('IS','CIS')),
'cash':(['ifrs-full_CashAndCashEquivalents','ifrs_CashAndCashEquivalents'],['현금및현금성자산'],('BS',)),
'debt':(['ifrs-full_Liabilities','ifrs_Liabilities'],['부채총계'],('BS',)),
'inventory':(['ifrs-full_Inventories','ifrs_Inventories'],['재고자산'],('BS',)),
'cashflow':(['ifrs-full_CashFlowsFromUsedInOperatingActivities','ifrs_CashFlowsFromUsedInOperatingActivities'],['영업활동현금흐름','영업활동으로인한현금흐름'],('CF',)),
'capex':(['ifrs-full_PurchaseOfPropertyPlantAndEquipment','ifrs_PurchaseOfPropertyPlantAndEquipment'],['유형자산의취득','유형자산취득','유형자산의증가'],('CF',))}

def number(x):
    try:
        s=str(x).replace(',','').strip(); s='-'+s[1:-1] if s.startswith('(') and s.endswith(')') else s
        v=float(s); return v if abs(v)<float('inf') else None
    except (ValueError,TypeError): return None

def dart_extract(items):
    out={}; tags={}
    for f,(ids,names,statements) in DART_TAGS.items():
        candidates=[x for x in items if x.get('sj_div') in statements and x.get('currency')=='KRW']
        row=next((x for id in ids for x in candidates if x.get('account_id')==id),None)
        if row is None: row=next((x for name in names for x in candidates if norm(x.get('account_nm'))==norm(name)),None)
        v=number(row.get('thstrm_amount')) if row else None
        if f=='capex' and v is not None:v=abs(v)
        out[f]=v/1e8 if v is not None else None
        if row: tags[f]=row.get('account_nm','')
    return out,tags

def dart_year(reports,year,name,scope):
    out=[]
    for q in range(1,5):
        j=reports.get(q)
        if not j:continue
        vals,tags=dart_extract(j['list']); orig=dict(vals)
        for f in ('cashflow','capex'):
            if q>1:
                prev=dart_extract(reports[q-1]['list'])[0].get(f) if reports.get(q-1) else None
                vals[f]=orig[f]-prev if orig[f] is not None and prev is not None else None
        if q==4:
            for f in ('revenue','operating_profit'):
                earlier=[dart_extract(reports[i]['list'])[0][f] if reports.get(i) else None for i in (1,2,3)]
                vals[f]=orig[f]-sum(earlier) if orig[f] is not None and all(v is not None for v in earlier) else None
        if vals['capex'] is not None and vals['capex']<0:vals['capex']=None
        receipts=list(dict.fromkeys(x.get('rcept_no','') for x in j['list'] if re.fullmatch(r'\d{14}',x.get('rcept_no',''))))
        src='https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+receipts[0] if receipts else ''
        out.append({'company':name,'quarter':f'{year}-Q{q}',**vals,'source':src,'basis':scope,'tags':tags})
    return out

def dart_fin(id,start,end,scope):
    if not re.fullmatch(r'\d{8}',id):raise ValueError('DART 고유번호 오류')
    if scope not in ('CFS','OFS'):raise ValueError('재무제표 범위 오류')
    info=dart('company.json',corp_code=id) or {}; name=info.get('corp_name') or id; rows=[]
    if info.get('acc_mt') and str(info['acc_mt']).zfill(2)!='12': raise ValueError('현재 국내 자동 분기 변환은 12월 결산 기업만 지원합니다')
    for y in range(max(start,2015),end+1):
        reports={q:dart('fnlttSinglAcntAll.json',corp_code=id,bsns_year=y,reprt_code=code,fs_div=scope) for q,code in enumerate(('11013','11012','11014','11011'),1)}
        rows+=dart_year(reports,y,name,scope)
    return {'name':name,'unit':'억원 (KRW)','rows':rows,'profile':'https://dart.fss.or.kr/dsab007/main.do','notes':['2015년 이후 정형 재무제표만 조회. 12월 결산 기업 기준 분기 변환.','부채는 부채총계, 설비투자는 유형자산 취득 지출. 연결/별도는 섞지 않음.','상장폐지 여부는 종목코드 유무만으로 판단하지 않음.']}

SEC_TAGS={'revenue':['RevenueFromContractWithCustomerExcludingAssessedTax','Revenues','SalesRevenueNet','RevenueFromContractWithCustomerIncludingAssessedTax'],'operating_profit':['OperatingIncomeLoss'],'cash':['CashAndCashEquivalentsAtCarryingValue'],'debt':['Liabilities'],'inventory':['InventoryNet'],'cashflow':['NetCashProvidedByUsedInOperatingActivities'],'capex':['PaymentsToAcquirePropertyPlantAndEquipment']}

def sec_extract(j,start,end,id):
    concepts=j.get('facts',{}).get('us-gaap',{}); name=j.get('entityName',id); allfacts={}; ends=set()
    for f,tags in SEC_TAGS.items():
        a=[]
        for tag in tags:
            for x in concepts.get(tag,{}).get('units',{}).get('USD',[]):
                if x.get('form') not in ('10-K','10-Q','10-K/A','10-Q/A') or not x.get('end') or not x.get('filed'):continue
                try: d=dt.date.fromisoformat(x['end']); st=dt.date.fromisoformat(x['start']) if x.get('start') else None; v=number(x['val'])
                except (ValueError,KeyError):continue
                if v is None:continue
                a.append({**x,'d':d,'s':st,'tag':tag,'v':v})
                if f=='revenue' and st and (70<=(d-st).days<=110 or 345<=(d-st).days<=380) and start<=d.year<=end:ends.add(d)
        allfacts[f]=a
    def latest(a):return sorted(a,key=lambda x:(x['filed'],x.get('accn','')),reverse=True)[0] if a else None
    def pick(f,d):
        a=allfacts[f]
        for tag in SEC_TAGS[f]:
            matches=[x for x in a if x['d']==d and x['tag']==tag]
            if f in ('cash','debt','inventory'):
                x=latest([x for x in matches if not x['s']]);
                if x:return x['v'],x
                continue
            x=latest([x for x in matches if x['s'] and 70<=(d-x['s']).days<=110])
            if x:return x['v'],x
            y=latest([x for x in matches if x['s'] and 145<=(d-x['s']).days<=380])
            if y:
                prev=latest([x for x in a if x['tag']==tag and x['s']==y['s'] and 70<=(d-x['d']).days<=110])
                if prev:return y['v']-prev['v'],y
        return None,None
    rows=[]
    for d in sorted(ends):
        vals={}; used={}; ref=None
        for f in FIN:
            v,x=pick(f,d); vals[f]=v/1e6 if v is not None else None
            if x:used[f]=x['tag']; ref=ref or x.get('accn')
        if vals['capex'] is not None and vals['capex']<0:vals['capex']=None
        # Label by actual period end; reject multiple competing dates for same calendar quarter.
        q=(d.month-1)//3+1; src=f'https://www.sec.gov/Archives/edgar/data/{int(id)}/{ref.replace("-","")}/{ref}-index.htm' if ref and re.fullmatch(r'\d{10}-\d{2}-\d{6}',ref) else f'https://www.sec.gov/edgar/browse/?CIK={int(id)}'
        rows.append({'company':name,'quarter':f'{d.year}-Q{q}','period_end':d.isoformat(),**vals,'source':src,'basis':'US-GAAP USD','tags':used})
    grouped={}
    for r in rows:grouped.setdefault(r['quarter'],[]).append(r)
    return {'name':name,'unit':'백만 USD','rows':[v[0] for v in grouped.values() if len(v)==1],'profile':f'https://www.sec.gov/edgar/browse/?CIK={int(id)}','notes':['US-GAAP USD 10-K/10-Q 공시 기반. 회계기간 말일이 속한 달력 분기로 표시.','분기 값이 없으면 동일 계정·동일 회계연도 시작일의 누적값 차감. 복수 기간 충돌 분기는 제외.','IFRS 해외 발행사, 과거 비정형 공시, 태그 변경 등은 지원 제한. 최신 수정 공시 반영 가능.']}

def financials(market,id,start,end,scope='CFS'):
    start,end=int(start),int(end); now=dt.date.today().year
    if not 1990<=start<=end<=now or end-start>15:raise ValueError('조회 기간은 1990년 이후, 최대 16개 연도')
    if market=='KR':return dart_fin(id,start,end,scope)
    if market=='US' and re.fullmatch(r'\d{10}',id):return sec_extract(json.loads(get(SEC+'api/xbrl/companyfacts/CIK'+id+'.json',True)),start,end,id)
    raise ValueError('기업 ID 오류')

BOK_RATE='https://www.bok.or.kr/portal/singl/baseRate/list.do?menuNo=200643'

class BokRateTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells=None
        self.changes={}
    def handle_starttag(self, tag, attrs):
        if tag=='tr': self.cells=[]
        if tag=='td' and self.cells is not None: self.cells.append('')
    def handle_data(self, data):
        if self.cells: self.cells[-1]+=data
    def handle_endtag(self, tag):
        if tag!='tr' or self.cells is None: return
        cells=[s.strip() for s in self.cells]
        self.cells=None
        if len(cells)!=3 or not re.fullmatch(r'\d{4}',cells[0]): return
        date=re.fullmatch(r'(\d{1,2})월\s*(\d{1,2})일',cells[1]); value=number(cells[2])
        if date and value is not None and 0<=value<=50:
            self.changes[dt.date(int(cells[0]),*map(int,date.groups()))]=value

@lru_cache(maxsize=2)
def bok_history(day):
    parser=BokRateTable()
    parser.feed(get(BOK_RATE,limit=2_000_000,timeout=8).decode('utf-8'))
    if not parser.changes:raise ValueError('한국은행 기준금리 자료를 확인할 수 없습니다')
    return sorted(parser.changes.items())

def bok_quarters(start,end,today,changes):
    out={}
    current=None
    i=0
    for year in range(start,end+1):
        for q in range(1,5):
            month=3*q
            first=dt.date(year,month-2,1)
            last=dt.date(year,month,monthrange(year,month)[1])
            if last>=today: continue
            values=[]
            for day in range((last-first).days+1):
                date=first+dt.timedelta(days=day)
                while i<len(changes) and changes[i][0]<=date:
                    current=changes[i][1];i+=1
                if current is None: break
                values.append(current)
            if len(values)==(last-first).days+1:out[f'{year}-Q{q}']=round(statistics.mean(values),4)
    return out

FRED_PRODUCTION={
    'KR':('KORPRMNTO01GYSAM','한국 제조업 생산 증가율 (OECD / FRED)'),
    'US':('IPMAN','미국 제조업 생산 증가율 (연준 / FRED)'),
}

def production_quarters(observations,today,needs_yoy):
    monthly={}
    for r in observations:
        d=dt.date.fromisoformat(r['date']); v=number(r['value'])
        if v is not None:monthly[d.year,d.month]=v
    groups={}
    for (y,m),v in sorted(monthly.items()):
        q=(m-1)//3+1
        if dt.date(y,q*3,monthrange(y,q*3)[1])>=today:continue
        if needs_yoy:
            prev=monthly.get((y-1,m))
            if prev is None or prev<=0:continue
            v=100*(v/prev-1)
        groups.setdefault(f'{y}-Q{q}',[]).append(v)
    return {q:round(statistics.mean(values),4) for q,values in groups.items() if len(values)==3}

def macro(start,end,market):
    start,end=int(start),int(end); today=dt.date.today()
    if not 1990<=start<=end<=today.year or end-start>15 or market not in ('KR','US'):raise ValueError('기간 또는 시장 오류')
    key=os.getenv('FRED_API_KEY','').strip()
    series={'fx':('DEXKOUS','원/달러 환율')}
    if market=='US':series['rate']=('DFEDTARU','미국 기준금리 목표 범위 상단')
    out={}; sources={}; labels={}; warnings=[]
    if not key:warnings.append('FRED 키가 설정되지 않아 FRED 지표를 건너뛰었습니다.')
    for f,(s,label) in series.items():
        if not key:continue
        try:
            url='https://api.stlouisfed.org/fred/series/observations?'+urllib.parse.urlencode({'series_id':s,'api_key':key,'file_type':'json','observation_start':f'{start}-01-01','observation_end':f'{end}-12-31','frequency':'q','aggregation_method':'avg'})
            payload=json.loads(get(url,limit=3_000_000,timeout=8))
            for r in payload['observations']:
                d=dt.date.fromisoformat(r['date'])
                m=((d.month-1)//3+1)*3
                v=number(r['value'])
                if v is not None and dt.date(d.year,m,monthrange(d.year,m)[1])<today:
                    out.setdefault(f'{d.year}-Q{m//3}',{})[f]=v
            sources[f]='https://fred.stlouisfed.org/series/'+s
            labels[f]=label
        except (ValueError, KeyError, TypeError, OSError):
            warnings.append(f'FRED {label} 자료를 가져오지 못했습니다.')
    if key:
        s,label=FRED_PRODUCTION[market]
        try:
            url='https://api.stlouisfed.org/fred/series/observations?'+urllib.parse.urlencode({'series_id':s,'api_key':key,'file_type':'json','observation_start':f'{start-1 if market=="US" else start}-01-01','observation_end':f'{end}-12-31'})
            payload=json.loads(get(url,limit=3_000_000,timeout=8))
            data=production_quarters(payload['observations'],today,market=='US')
            for quarter,v in data.items():
                if start<=int(quarter[:4])<=end:out.setdefault(quarter,{})['production_yoy']=v
            if data:
                sources['production_yoy']='https://fred.stlouisfed.org/series/'+s
                labels['production_yoy']=label
            else:warnings.append(f'{label}의 완결된 분기 수치가 없습니다.')
        except (ValueError, KeyError, TypeError, OSError):
            warnings.append(f'{label} 자료를 가져오지 못했습니다.')
    if market=='KR':
        try:
            for quarter,v in bok_quarters(start,end,today,bok_history(today.isoformat())).items():
                out.setdefault(quarter,{})['rate']=v
            sources['rate']=BOK_RATE
            labels['rate']='한국은행 기준금리'
        except (ValueError, TypeError, OSError):
            warnings.append('한국은행 기준금리 자료를 가져오지 못했습니다.')
    return {'rows':out,'sources':sources,'labels':labels,'warnings':warnings}

MARKET_KST=dt.timezone(dt.timedelta(hours=9))
HEADLINE_TYPES=[
    ('위험 공시',100,('회생절차','거래정지','감사의견','상장폐지','부도','횡령','배임','영업정지')),
    ('실적 변화',85,('손익구조','실적','영업잠정','매출액','손익변동')),
    ('주요 계약·투자',75,('판매공급계약','공급계약','신규시설투자','시설투자','영업양수','영업양도','합병','분할')),
    ('자본·주주환원',70,('유상증자','무상증자','전환사채','자기주식','현금현물배당','주주환원')),
    ('정기 보고',35,('분기보고서','반기보고서','사업보고서')),
]

def market_items(pages,today):
    items=[]; seen=set()
    for data in pages:
        for r in (data or {}).get('list',[]):
            filing=str(r.get('rcept_no','')); company=str(r.get('corp_code',''))
            ticker=str(r.get('stock_code','')).strip(); market=r.get('corp_cls')
            date=str(r.get('rcept_dt','')); title=str(r.get('report_nm') or '').strip()[:180]
            name=str(r.get('corp_name') or '').strip()[:90]
            if filing in seen or not re.fullmatch(r'\d{14}',filing) or not re.fullmatch(r'\d{8}',company) or market not in ('Y','K') or not title or not name:continue
            try: day=dt.datetime.strptime(date,'%Y%m%d').date()
            except ValueError: continue
            if not today-dt.timedelta(days=8)<=day<=today:continue
            seen.add(filing); words=re.sub(r'[^가-힣A-Za-z0-9]','',title)
            label, priority=next(((label,score) for label,score,terms in HEADLINE_TYPES if any(t in words for t in terms)),('기타 공시',0))
            items.append(dict(filing=filing,corp_code=company,ticker=ticker if re.fullmatch(r'\d{6}',ticker) else '',name=name,title=title,market='KOSPI' if market=='Y' else 'KOSDAQ',date=day.isoformat(),category=label,priority=priority))
    return items

def market_brief(today=None):
    now=dt.datetime.now(MARKET_KST)
    today=today or now.date()
    params=dict(bgn_de=(today-dt.timedelta(days=8)).strftime('%Y%m%d'),end_de=today.strftime('%Y%m%d'),last_reprt_at='Y',sort='date',sort_mth='desc',page_count=100)
    pages=[]; warnings=[]
    for cls,label in [('Y','코스피'),('K','코스닥')]:
        try: pages.append(dart('list.json',corp_cls=cls,**params))
        except (ValueError, OSError):warnings.append(label+' 공시를 가져오지 못했습니다.')
    if not pages:raise ValueError('전자공시를 가져오지 못했습니다. 잠시 후 다시 시도하세요.')
    items=market_items(pages,today)
    latest=max((r['date'] for r in items if r['priority']>0),default=None)
    daily=sorted((r for r in items if r['date']==latest and r['priority']>0),key=lambda r:(r['priority'],r['filing']),reverse=True)
    headlines=sorted(daily,key=lambda r:r['filing'],reverse=True)[:10]
    focus=[]; picked=set()
    for row in daily:
        if row['priority']<70 or row['corp_code'] in picked:continue
        picked.add(row['corp_code']);focus.append(row)
        if len(focus)==6:break
    earnings=sorted((r for r in items if r['category']=='실적 변화'),key=lambda r:(r['date'],r['filing']),reverse=True)
    rising=[]; seen=set()
    for row in earnings:
        if row['corp_code'] in seen:continue
        seen.add(row['corp_code']);rising.append(row)
        if len(rising)==8:break
    watch_updates=sorted((r for r in items if r['ticker'] and r['priority']>=70),key=lambda r:(r['date'],r['filing']),reverse=True)
    return {'today':today.isoformat(),'latest_date':latest,'checked_at':now.isoformat(timespec='minutes'),'focus':focus,'headlines':headlines,'earnings':rising,'watch_updates':watch_updates,'warnings':warnings}

def dispatch(path,p):
    if path=='/api/live/brief':return market_brief()
    if path=='/api/live/status':return {'dart':bool(os.getenv('DART_API_KEY')),'sec':bool(os.getenv('SEC_CONTACT_EMAIL')),'fred':bool(os.getenv('FRED_API_KEY'))}
    if path=='/api/live/search':return {'companies':search(p['market'],p['query'],bool(p.get('history')))}
    if path=='/api/live/financials':return financials(p['market'],str(p['id']),p['start'],p['end'],p.get('scope','CFS'))
    if path=='/api/live/macro':return macro(p['start'],p['end'],p['market'])
    raise ValueError('지원하지 않는 요청')
