"""Optional private workspace behind Google OIDC and a persistent PostgreSQL database."""
from contextlib import contextmanager
from hashlib import sha256
from http.cookies import SimpleCookie, CookieError
from urllib.parse import parse_qs, urlencode
from urllib.request import Request, urlopen
import base64, hmac, json, logging, math, os, re, secrets, threading, time

from workspace_csv import csv_run

SCHEMA=(
    'CREATE TABLE IF NOT EXISTS firam_ws_flows (state TEXT PRIMARY KEY, nonce TEXT NOT NULL, verifier TEXT NOT NULL, expires BIGINT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS firam_ws_sessions (token TEXT PRIMARY KEY, owner TEXT NOT NULL, display TEXT NOT NULL, expires BIGINT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS firam_ws_entries (owner TEXT NOT NULL, kind TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL, updated BIGINT NOT NULL, PRIMARY KEY (owner,kind,id))',
    'CREATE INDEX IF NOT EXISTS firam_ws_owner_recent ON firam_ws_entries (owner,kind,updated DESC)',
)
TTL=7*86400
STATES={'계획','진행 중','완료'}
COOKIE='__Host-firam-workspace'
FLOW='__Host-firam-workspace-flow'
_LOCK=threading.Lock()
_READY=set()

def config(home):
    if not home or not re.fullmatch(r'https://[a-z0-9.-]+/',home): return None
    vals=tuple(os.getenv(x,'').strip() for x in ('FIRAM_DATABASE_URL','GOOGLE_CLIENT_ID','GOOGLE_CLIENT_SECRET'))
    if not all(vals) or not vals[0].startswith(('postgres://','postgresql://')) or not vals[1].endswith('.apps.googleusercontent.com'):
        return None
    return (*vals,home.rstrip('/'))

@contextmanager
def connect(dsn):
    import psycopg
    with psycopg.connect(dsn,connect_timeout=5,options='-c statement_timeout=5000') as c:
        yield c.execute

def storage(dsn):
    key=sha256(dsn.encode()).digest()
    with _LOCK:
        if key not in _READY:
            with connect(dsn) as sql:
                for stmt in SCHEMA: sql(stmt)
            _READY.add(key)

def digest(x): return sha256(x.encode()).hexdigest()

def cookies(env):
    c=SimpleCookie()
    try: c.load(env.get('HTTP_COOKIE',''))
    except CookieError: pass
    return c

def getcookie(env,k):
    v=cookies(env).get(k)
    return v.value if v else ''

def cookie(name,value,age):
    return ('Set-Cookie',f'{name}={value}; Path=/; Max-Age={age}; Secure; HttpOnly; SameSite=Lax')

def safe_claim(v,n): return v.strip()[:n] if isinstance(v,str) else ''

def begin(cfg,go):
    dsn,client,_,base=cfg
    verifier=secrets.token_urlsafe(48)
    challenge=base64.urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    state,nonce=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
    now=int(time.time())
    with connect(dsn) as sql:
        sql('DELETE FROM firam_ws_flows WHERE expires<=%s',(now,))
        sql('INSERT INTO firam_ws_flows VALUES (%s,%s,%s,%s)',(digest(state),nonce,verifier,now+600))
    args={'client_id':client,'response_type':'code','scope':'openid profile','redirect_uri':base+'/workspace/google/callback',
          'state':state,'nonce':nonce,'code_challenge':challenge,'code_challenge_method':'S256','prompt':'select_account'}
    return go('https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(args),cookie(FLOW,state,600))

def google_identity(cfg,code,verifier):
    _,client,secret,base=cfg
    from google.oauth2 import id_token
    from google.auth.transport.requests import Request as GoogleRequest
    data=urlencode({'code':code,'code_verifier':verifier,'client_id':client,'client_secret':secret,
                    'redirect_uri':base+'/workspace/google/callback','grant_type':'authorization_code'}).encode()
    req=Request('https://oauth2.googleapis.com/token',data=data,headers={'Content-Type':'application/x-www-form-urlencoded'})
    with urlopen(req,timeout=10) as resp: token=json.load(resp)['id_token']
    class BoundedRequest(GoogleRequest):
        def __call__(self,url,method='GET',body=None,headers=None,timeout=8,**kw):
            return super().__call__(url,method,body,headers,min(timeout,8),**kw)
    return id_token.verify_oauth2_token(token,BoundedRequest(),client,clock_skew_in_seconds=20)

def finish(cfg,env,go):
    dsn,_,_,_=cfg
    p=parse_qs(env.get('QUERY_STRING','')[:16000],max_num_fields=12)
    state=p.get('state',[''])[0]
    original=getcookie(env,FLOW)
    error=lambda:go('/?workspace_login=failed#workspace',cookie(FLOW,'',0))
    if not state or not state.isascii() or len(state)>128 or not hmac.compare_digest(state,original): return error()
    with connect(dsn) as sql:
        flow=sql('DELETE FROM firam_ws_flows WHERE state=%s AND expires>%s RETURNING nonce,verifier',(digest(state),int(time.time()))).fetchone()
    code=p.get('code',[''])[0]
    if not flow or not code or len(code)>8000: return error()
    try:
        claims=google_identity(cfg,code,flow[1])
        # Google library verifies signature, issuer, audience, timestamps.
        if claims.get('nonce')!=flow[0] or not re.fullmatch(r'[A-Za-z0-9._-]{1,128}',str(claims.get('sub',''))): return error()
        owner='google:'+claims['sub']
    except Exception:
        logging.warning('Workspace Google sign-in did not complete')
        return error()
    display=safe_claim(claims.get('given_name') or claims.get('name'),50) or '내 작업공간'
    token=secrets.token_urlsafe(40); now=int(time.time())
    with connect(dsn) as sql:
        old=getcookie(env,COOKIE)
        sql('DELETE FROM firam_ws_sessions WHERE expires<=%s OR token=%s',(now,digest(old)))
        sql('INSERT INTO firam_ws_sessions VALUES (%s,%s,%s,%s)',(digest(token),owner,display,now+TTL))
    return go('/#workspace',cookie(FLOW,'',0),cookie(COOKIE,token,TTL))

def identify(sql,env):
    token=getcookie(env,COOKIE)
    if not token or len(token)>120:return None
    return sql('SELECT owner,display FROM firam_ws_sessions WHERE token=%s AND expires>%s',(digest(token),int(time.time()))).fetchone()

def payload(env):
    n=int(env.get('CONTENT_LENGTH') or 0)
    if not 1<=n<=300000: raise ValueError('파일은 250KB 이하 CSV만 지원해요.')
    data=json.loads(env['wsgi.input'].read(n))
    if not isinstance(data,dict): raise ValueError('잘못된 요청이에요.')
    return data

def quarter(value):
    s=safe_claim(value,20)
    if not re.fullmatch(r'(19[9][0-9]|20[0-9]{2})-Q[1-4]',s): raise ValueError('분기 형식이 올바르지 않아요.')
    return s

def num(v,maximum=1e15):
    if v is None:return None
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or abs(v)>maximum: raise ValueError('분석 값의 범위를 확인해 주세요.')
    return round(v,4)

def report(p):
    market=p.get('market')
    code=safe_claim(p.get('code'),24)
    if market not in ('KR','US') or not re.fullmatch(r'[A-Za-z0-9.-]{1,20}',code):raise ValueError('지원하는 기업 코드가 필요해요.')
    start,end=p.get('from'),p.get('to')
    if type(start) is not int or type(end) is not int or not 1990<=start<=end<=time.gmtime().tm_year or end-start+1>(6 if market=='KR' else 16):raise ValueError('조회 기간을 확인해 주세요.')
    cases=p.get('cases',[])
    if not isinstance(cases,list) or len(cases)>5:raise ValueError('유사 분기 개수를 확인해 주세요.')
    ref=quarter(p.get('reference'))
    name=safe_claim(p.get('company'),90)
    if not name:raise ValueError('기업 이름이 필요해요.')
    fields=dict(path='api',company=name,market=market,code=code,**{'from':start,'to':end},scope='OFS' if p.get('scope')=='OFS' else 'CFS',
                reference=ref,margin=num(p.get('margin'),1e7),revenue=num(p.get('revenue')),unit=safe_claim(p.get('unit'),40))
    fields['cases']=[dict(quarter=quarter(x.get('quarter')),next=quarter(x.get('next')),delta=num(x.get('delta'),1e7)) for x in cases if isinstance(x,dict)]
    return fields

def list_entries(sql,owner,kind,limit=40):
    rows=sql('SELECT id,payload FROM firam_ws_entries WHERE owner=%s AND kind=%s ORDER BY updated DESC,id LIMIT %s',(owner,kind,limit)).fetchall()
    return [{'id':ident,**json.loads(data)} for ident,data in rows]

def put(sql,owner,kind,ident,data):
    sql('INSERT INTO firam_ws_entries VALUES (%s,%s,%s,%s,%s) ON CONFLICT(owner,kind,id) DO UPDATE SET payload=excluded.payload,updated=excluded.updated',
        (owner,kind,ident,json.dumps(data,ensure_ascii=False,allow_nan=False),time.time_ns()))

def limit_count(sql,owner,kind,limit):
    if sql('SELECT count(*) FROM firam_ws_entries WHERE owner=%s AND kind=%s',(owner,kind)).fetchone()[0]>=limit:
        raise ValueError(f'이 종류는 최대 {limit}개까지 저장할 수 있어요.')

def action(sql,owner,op,p):
    ident=safe_claim(p.get('id'),48)
    if op=='item':
        title=safe_claim(p.get('title'),80)
        if not title:raise ValueError('항목 이름을 입력해 주세요.')
        if ident:
            if p.get('status') not in STATES:raise ValueError('진행 상태를 확인해 주세요.')
            row=sql('SELECT payload FROM firam_ws_entries WHERE owner=%s AND kind=%s AND id=%s',(owner,'item',ident)).fetchone()
            if row is None:return None
            data=json.loads(row[0]);data['status']=p['status']
        else:
            limit_count(sql,owner,'item',80);ident=secrets.token_hex(12);data={'title':title,'status':'계획'}
        put(sql,owner,'item',ident,data)
    elif op=='watch':
        ticker=safe_claim(p.get('ticker'),6)
        if not re.fullmatch(r'[0-9]{6}',ticker):raise ValueError('국내 종목코드 6자리를 입력해 주세요.')
        name=safe_claim(p.get('name'),90)
        if not sql('SELECT 1 FROM firam_ws_entries WHERE owner=%s AND kind=%s AND id=%s',(owner,'watch',ticker)).fetchone():
            limit_count(sql,owner,'watch',24)
        put(sql,owner,'watch',ticker,{'ticker':ticker,'name':name or ticker})
    elif op=='save':
        limit_count(sql,owner,'report',80)
        if p.get('path')=='api': out=report(p)
        elif p.get('path')=='file':
            rid=safe_claim(p.get('draft'),48)
            row=sql('DELETE FROM firam_ws_entries WHERE owner=%s AND kind=%s AND id=%s RETURNING payload',(owner,'draft',rid)).fetchone()
            if row is None:return None
            out=json.loads(row[0])
        else:raise ValueError('분석 유형을 확인해 주세요.')
        ident=secrets.token_hex(12)
        put(sql,owner,'report',ident,out)
    elif op=='remove':
        kind=p.get('kind')
        if kind not in ('item','watch','report'):raise ValueError('항목 유형을 확인해 주세요.')
        row=sql('DELETE FROM firam_ws_entries WHERE owner=%s AND kind=%s AND id=%s RETURNING id',(owner,kind,ident)).fetchone()
        if row is None:return None
    else:return None
    return {'ok':True,'id':ident}

def route(env,start,response,home,take):
    path=env.get('PATH_INFO','')
    method=env.get('REQUEST_METHOD','')
    cfg=config(home)
    send=lambda status,obj,extra=():response(start,status,obj,extra=extra)
    def go(location,*extras):
        return send('303 See Other',{},(('Location',location),*extras))
    if path=='/api/workspace/session' and method=='GET' and not cfg:
        return send('200 OK',{'enabled':False,'user':None})
    if not cfg:return send('503 Service Unavailable',{'error':'개인 작업공간은 로그인과 저장소 연결이 끝난 뒤 열려요.'})
    if not take('workspace'):
        return send('429 Too Many Requests',{'error':'요청이 많습니다. 잠시 후 다시 시도해 주세요.'})
    if method=='POST' and (env.get('HTTP_ORIGIN')!=cfg[3] or env.get('CONTENT_TYPE','').partition(';')[0].strip().lower()!='application/json'):
        return send('403 Forbidden',{'error':'피램 화면에서 다시 시도해 주세요.'})
    try:
        storage(cfg[0])
        if path=='/workspace/google/start' and method=='GET':return begin(cfg,go)
        if path=='/workspace/google/callback' and method=='GET':return finish(cfg,env,go)
        if method not in ('GET','POST'):return send('405 Method Not Allowed',{'error':'요청 형식이 맞지 않아요.'})
        with connect(cfg[0]) as sql:
            account=identify(sql,env)
            status, obj, extras='404 Not Found', {'error':'내 항목을 찾을 수 없어요.'}, ()
            if path=='/api/workspace/session' and method=='GET':
                status,obj='200 OK',{'enabled':True,'user':account[1] if account else None}
            elif not account:
                status,obj='401 Unauthorized',{'error':'내 작업공간에 먼저 로그인해 주세요.'}
            else:
                owner,_=account
                if path=='/api/workspace/home' and method=='GET':
                    status,obj='200 OK',{'items':list_entries(sql,owner,'item',80),'reports':list_entries(sql,owner,'report',80),'watch':list_entries(sql,owner,'watch',24)}
                elif method=='POST':
                    p=payload(env);op=path.rsplit('/',1)[-1]
                    if op=='logout':
                        sql('DELETE FROM firam_ws_sessions WHERE token=%s',(digest(getcookie(env,COOKIE)),))
                        status,obj,extras='200 OK',{'ok':True},(cookie(COOKIE,'',0),)
                    elif op=='csv':
                        out=csv_run(p);ident=secrets.token_hex(12)
                        # Keep only the latest unsaved result for this owner, never the file itself.
                        sql('DELETE FROM firam_ws_entries WHERE owner=%s AND kind=%s',(owner,'draft'))
                        put(sql,owner,'draft',ident,out)
                        status,obj='200 OK',{'id':ident,**out}
                    else:
                        result=action(sql,owner,op,p)
                        if result:status,obj='200 OK',result
        return send(status,obj,extras)
    except (ValueError,TypeError,KeyError,AttributeError) as exc:
        if path.startswith('/workspace/'):return go('/?workspace_login=failed#workspace',cookie(FLOW,'',0))
        return send('400 Bad Request',{'error':str(exc) if type(exc) is ValueError else '입력 형식을 확인해 주세요.'})
    except Exception:
        logging.warning('Workspace request unavailable: %s',path)
        if path.startswith('/workspace/'):return go('/?workspace_login=failed#workspace',cookie(FLOW,'',0))
        return send('503 Service Unavailable',{'error':'개인 저장소가 잠시 응답하지 않아요.'})
