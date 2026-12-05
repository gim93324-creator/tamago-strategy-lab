"""Official public filings adapters. No fabricated values; missing facts remain None."""
import os, re, io, json, time, zipfile, urllib.request, urllib.parse, urllib.error, xml.etree.ElementTree as ET, datetime as dt, statistics, threading
from functools import lru_cache
FIN=['revenue','operating_profit','cash','debt','inventory','cashflow','capex']
MAC=['gdp','pmi','rate','fx','dram','demand']
DART='https://opendart.fss.or.kr/api/'
SEC='https://data.sec.gov/'
LOCK=threading.Lock(); LAST=0

def get(url, sec=False, limit=100_000_000):
    global LAST
    headers={'User-Agent':'TAMAGO Strategy Lab/2.0'}
    if sec:
        email=os.getenv('SEC_CONTACT_EMAIL','').strip()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email): raise ValueError('서버에 SEC_CONTACT_EMAIL (본인 연락 이메일) 설정 필요')
        headers['User-Agent']='TAMAGO Strategy Lab research '+email
    try:
        with LOCK:
            time.sleep(max(0,.25-(time.monotonic()-LAST))); LAST=time.monotonic()
            with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=35) as r: b=r.read(limit+1)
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

def macro(start,end,market):
    key=os.getenv('FRED_API_KEY','').strip()
    if not key:raise ValueError('서버에 FRED_API_KEY 설정 필요')
    start,end=int(start),int(end)
    if not 1990<=start<=end<=dt.date.today().year or end-start>15:raise ValueError('기간 오류')
    # US target range upper limit is a policy target, not effective federal funds rate.
    series={'fx':'DEXKOUS'}
    if market=='US':series['rate']='DFEDTARU'
    out={}
    for f,s in series.items():
        url='https://api.stlouisfed.org/fred/series/observations?'+urllib.parse.urlencode({'series_id':s,'api_key':key,'file_type':'json','observation_start':f'{start}-01-01','observation_end':f'{end}-12-31','frequency':'q','aggregation_method':'avg'})
        payload=json.loads(get(url))
        if 'observations' not in payload: raise ValueError('FRED API 응답 오류')
        for r in payload['observations']:
            d=dt.date.fromisoformat(r['date']); q=f'{d.year}-Q{(d.month-1)//3+1}'; v=number(r['value'])
            if v is not None:out.setdefault(q,{})[f]=v
    return {'rows':out,'sources':{f:'https://fred.stlouisfed.org/series/'+s for f,s in series.items()}}

def dispatch(path,p):
    if path=='/api/live/status':return {'dart':bool(os.getenv('DART_API_KEY')),'sec':bool(os.getenv('SEC_CONTACT_EMAIL')),'fred':bool(os.getenv('FRED_API_KEY'))}
    if path=='/api/live/search':return {'companies':search(p['market'],p['query'],bool(p.get('history')))}
    if path=='/api/live/financials':return financials(p['market'],str(p['id']),p['start'],p['end'],p.get('scope','CFS'))
    if path=='/api/live/macro':return macro(p['start'],p['end'],p['market'])
    raise ValueError('지원하지 않는 요청')
