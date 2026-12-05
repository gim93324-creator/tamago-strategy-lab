"""CSV analysis for the private workspace. No raw file is written."""
import csv, io, math, re, statistics

def qnum(q):
    m=re.fullmatch(r'(20[0-9]{2})-Q([1-4])',str(q))
    if not m: raise ValueError('분기는 2025-Q4 형식으로 입력해 주세요.')
    return int(m[1])*4+int(m[2])-1

def number(v):
    if v is None or str(v).strip()=='': return None
    try: x=float(v)
    except (ValueError,TypeError): raise ValueError('매출·영업이익·현금흐름은 숫자여야 해요.')
    if not math.isfinite(x) or abs(x)>1e15: raise ValueError('입력 숫자의 범위를 확인해 주세요.')
    return x

def analyze(rows):
    if len(rows)>200: raise ValueError('실험판은 최대 200개 분기 행을 읽을 수 있어요.')
    by_q={}
    for row in rows:
        idx=qnum(row['quarter'])
        if idx in by_q: raise ValueError('같은 분기가 두 번 있어요. 기업별 CSV를 따로 올려주세요.')
        revenue,profit,cash=map(number,(row.get('revenue'),row.get('operating_profit'),row.get('cashflow')))
        if revenue is not None and revenue>0 and profit is not None:
            ratio=100*profit/revenue
            cash_ratio=100*cash/revenue if cash is not None else None
            if not math.isfinite(ratio) or abs(ratio)>1e10 or (cash_ratio is not None and (not math.isfinite(cash_ratio) or abs(cash_ratio)>1e10)):
                raise ValueError('매출 대비 이익 또는 현금흐름 값의 범위를 확인해 주세요.')
            by_q[idx]=(row['quarter'],math.log(revenue),ratio,cash_ratio)
        else: by_q[idx]=None
    complete={i:r for i,r in by_q.items() if r is not None}
    if not complete: raise ValueError('매출과 영업이익이 있는 분기가 없어요.')
    ref_idx=max(complete)
    ref=complete[ref_idx]
    past=[(r,complete[i+1]) for i,r in sorted(complete.items()) if i+1<ref_idx and i+1 in complete]
    if len(past)<3: raise ValueError('기준 분기 이전에 다음 분기까지 확인된 사례가 3건 이상 필요해요.')
    metrics=[]
    for pos,label in ((1,'로그 매출'),(2,'영업이익률'),(3,'영업현금흐름률')):
        col=[r[pos] for r,_ in past]
        if ref[pos] is None or any(x is None for x in col): continue
        scale=statistics.pstdev(col)
        if scale>1e-9: metrics.append((pos,label,scale))
    if not metrics: raise ValueError('서로 비교할 수 있는 공통 지표에 변화가 없어요.')
    cases=[]
    for r,nxt in past:
        d=math.hypot(*[(r[i]-ref[i])/scale for i,_,scale in metrics])
        cases.append({'quarter':r[0],'next':nxt[0],'score':round(d,2),'delta':round(nxt[2]-r[2],2)})
    cases=sorted(cases,key=lambda x:x['score'])[:5]
    return {'reference':ref[0],'cases':cases,'metrics':[name for _,name,_ in metrics],
            'average': round(statistics.mean(x['delta'] for x in cases),2),'eligible':len(past)}

def csv_run(payload):
    content=str(payload.get('csv',''))
    if not content or len(content.encode())>250000: raise ValueError('250KB 이하 CSV를 선택해 주세요.')
    reader=csv.DictReader(io.StringIO(content.lstrip('\ufeff'),newline=''))
    if not {'quarter','revenue','operating_profit'}.issubset(reader.fieldnames or []):
        raise ValueError('필수 열: quarter, revenue, operating_profit. 샘플 CSV를 확인해 주세요.')
    rows=list(reader)
    names={str(r.get('company') or '').strip()[:80] for r in rows}-{''}
    if len(names)>1: raise ValueError('이 실험판은 한 파일에 기업 하나씩 분석할 수 있어요.')
    return {**analyze(rows),'company':next(iter(names),'내 CSV'),'label':'CSV 업로드','path':'file','note':'파일을 서버에서 분석한 후 원본은 저장하지 않고 결과만 저장할 수 있어요.'}
