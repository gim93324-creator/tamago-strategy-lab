"""Pure Python, no dependencies. All financial amounts in KRW 100 million."""
import math, statistics
FEATURES=['revenue','operating_profit','cash','debt','inventory','cashflow','capex','gdp','pmi','rate','fx','dram','demand']
def qid(q):
    y,n=q.split('-Q'); y,n=int(y),int(n)
    if not 1<=n<=4: raise ValueError('quarter 형식: 2024-Q1')
    return y*4+n-1

def prepare(rows):
    if not rows: raise ValueError('데이터 없음')
    data=[]; seen=set()
    for r in rows:
        a=dict(r); a['company']=str(r.get('company','')).strip(); a['quarter']=str(r['quarter']).strip(); a['q']=qid(a['quarter']); a['strategy']=str(r.get('strategy','')).strip()
        if not a['company'] or not a['strategy']: raise ValueError('company/strategy 필수')
        key=(a['company'],a['q'])
        if key in seen: raise ValueError('기업·분기 중복')
        seen.add(key)
        for f in FEATURES:
            a[f]=float(r[f]);
            if not math.isfinite(a[f]): raise ValueError('숫자 오류: '+f)
        if a['revenue']<=0: raise ValueError('매출은 양수여야 합니다')
        if any(a[f]<0 for f in ['cash','debt','inventory','capex']) or not 0<=a['pmi']<=100 or a['fx']<=0: raise ValueError('지표 범위 오류')
        a['margin']=100*a['operating_profit']/a['revenue']; data.append(a)
    lookup={(r['company'],r['q']):r for r in data}
    for r in data:
        nxt=lookup.get((r['company'],r['q']+1)); r['delta']=nxt['margin']-r['margin'] if nxt else None
    return data

def analyze(rows, scenario, company, k=5, cutoff=None):
    k=int(k)
    if k<1: raise ValueError('k must be positive')
    data=prepare(rows); x={f:float(scenario[f]) for f in FEATURES}
    if not all(math.isfinite(v) for v in x.values()): raise ValueError('시나리오 숫자 오류')
    if x['revenue']<=0 or x['fx']<=0 or not 0<=x['pmi']<=100 or any(x[f]<0 for f in ['cash','debt','inventory','capex']): raise ValueError('시나리오 범위 오류')
    train=[r for r in data if r['company']==company and r['delta'] is not None and (cutoff is None or r['q']+1<cutoff)]
    if len(train)<k: raise ValueError(f'성과가 확인된 과거 분기가 {k}개 이상 필요합니다')
    mu={f:statistics.mean(r[f] for r in train) for f in FEATURES}; sd={f:statistics.pstdev(r[f] for r in train) for f in FEATURES}; active=[f for f in FEATURES if sd[f]>1e-12]
    if not active: raise ValueError('변동 지표 없음')
    cases=[]
    for r in train:
        d=math.sqrt(sum(((r[f]-x[f])/sd[f])**2 for f in active)); cases.append({**r,'distance':d,'raw_weight':1/(1+d)})
    cases.sort(key=lambda r:(r['distance'],r['q'])); cases=cases[:k]; total=sum(r['raw_weight'] for r in cases)
    groups={}
    for r in cases:
        r['weight']=r['raw_weight']/total; r['factor']=max(.25,min(2,1+r['delta']/10)); r['points']=100*r['weight']*r['factor']; g=groups.setdefault(r['strategy'],{'strategy':r['strategy'],'score':0,'weight':0,'weighted_delta':0,'count':0,'worst':r['delta']}); g['score']+=r['points']; g['weight']+=r['weight']; g['weighted_delta']+=r['weight']*r['delta']; g['count']+=1; g['worst']=min(g['worst'],r['delta'])
    ranks=sorted(groups.values(),key=lambda g:-g['score'])
    for g in ranks: g['avg_delta']=g['weighted_delta']/g['weight']
    gap=statistics.mean(r['distance'] for r in cases)/math.sqrt(len(active)); out=[f for f in FEATURES if x[f]<min(r[f] for r in train) or x[f]>max(r[f] for r in train)]
    warnings=[]
    if gap>1.5 or len(out)>=3: warnings.append('과거 범위와 괴리: 추천 보류 권고')
    if ranks[0]['count']<2: warnings.append('최상위 전략 근거가 1건뿐임')
    if ranks[0]['avg_delta']<=0: warnings.append('최상위 전략의 평균 성과가 0 이하')
    if len(train)<20: warnings.append('성과 확인 표본 20개 미만')
    if len(active)<13: warnings.append('분산 0인 지표 제외')
    return {'cases':cases,'ranks':ranks,'gap':gap,'outside':out,'warnings':warnings,'n':len(train),'active':len(active),'estimate':sum(r['weight']*r['delta'] for r in cases),'baseline':statistics.mean(r['delta'] for r in train)}
