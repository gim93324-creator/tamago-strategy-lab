"""Small public-beta WSGI gateway. One worker; shared process-local quotas/cache."""
import json, os, time, threading, logging, re
from collections import deque, OrderedDict
from pathlib import Path
from live import dispatch
from model import analyze
from workspace import route as workspace_route
ROOT = Path(__file__).resolve().parent
STATIC = {'/':('index.html','text/html; charset=utf-8'), '/index.html':('index.html','text/html; charset=utf-8'), '/live_ui.js':('live_ui.js','text/javascript; charset=utf-8'), '/stock_ui.js':('stock_ui.js','text/javascript; charset=utf-8'), '/demo.csv':('demo.csv','text/csv; charset=utf-8'), '/firam-icon.svg':('firam-icon.svg','image/svg+xml'), '/workspace_ui.js':('workspace_ui.js','text/javascript; charset=utf-8'), '/workspace_sample.csv':('workspace_sample.csv','text/csv; charset=utf-8')}
LIVE = {'/api/live/status','/api/live/search','/api/live/financials','/api/live/macro','/api/live/brief'}
LOCK = threading.Lock(); SLOTS = threading.BoundedSemaphore(2); CACHE = OrderedDict(); EVENTS = {'general':deque(),'financials':deque(),'live':deque(),'workspace':deque()}
LIMITS = {'general':(180,60), 'financials':(12,3600), 'live':(100,3600), 'workspace':(180,60)}

SITE_NAME = '피램 FIRAM'
VERIFICATION_TAGS = {'GOOGLE_SITE_VERIFICATION':'google-site-verification',
                     'NAVER_SITE_VERIFICATION':'naver-site-verification'}
DNS_LABEL = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'

def public_home():
    # Render supplies the deployed host; a proxy or client Host must not set the canonical URL.
    host = os.getenv('RENDER_EXTERNAL_HOSTNAME','').strip().lower()
    return f'https://{host}/' if len(host)<=253 and re.fullmatch(rf'{DNS_LABEL}(?:\.{DNS_LABEL})+',host) else ''

def search_metadata(home):
    tags=[]
    if home:
        website={'@context':'https://schema.org','@type':'WebSite','url':home,'name':SITE_NAME,
                 'alternateName':['피램','FIRAM','Financial Indicator Recommendation and Management']}
        tags.extend((f'<link rel="canonical" href="{home}">',f'<meta property="og:url" content="{home}">',
                     f'<script type="application/ld+json">{json.dumps(website,ensure_ascii=False)}</script>'))
    for key, name in VERIFICATION_TAGS.items():
        token=os.getenv(key,'').strip()
        if re.fullmatch(r'[A-Za-z0-9_-]{1,256}',token):
            tags.append(f'<meta name="{name}" content="{token}">')
    return ''.join(tags).encode('utf-8')

def take(kind):
    with LOCK:
        q=EVENTS[kind]; cap,period=LIMITS[kind]; now=time.monotonic()
        while q and q[0]<=now-period: q.popleft()
        if len(q)>=cap: return False
        q.append(now); return True

def response(start,status,data,typ='application/json; charset=utf-8',extra=()):
    if not isinstance(data,bytes): data=json.dumps(data,ensure_ascii=False,allow_nan=False).encode('utf-8')
    start(status,[('Content-Type',typ),('Content-Length',str(len(data))),('X-Content-Type-Options','nosniff'),('Referrer-Policy','no-referrer'),('X-Frame-Options','DENY'),('Cache-Control','no-store'),*extra]); return [data]

def application(env,start):
    def send(status,data,typ='application/json; charset=utf-8',extra=()): return response(start,status,data,typ,extra)
    path=env.get('PATH_INFO',''); method=env.get('REQUEST_METHOD','GET')
    if path.startswith('/api/workspace/') or path in ('/workspace/google/start','/workspace/google/callback'):
        return workspace_route(env,start,response,public_home(),take)
    if method=='GET':
        if path=='/healthz':return send('200 OK',{'ok':True})
        if path=='/robots.txt':
            home=public_home()
            body='User-agent: *\nAllow: /\n'+(f'Sitemap: {home}sitemap.xml\n' if home else '')
            return send('200 OK',body.encode('utf-8'),'text/plain; charset=utf-8')
        if path=='/sitemap.xml' and (home:=public_home()):
            body=('<?xml version="1.0" encoding="UTF-8"?>\n'
                  '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                  f'<url><loc>{home}</loc></url></urlset>\n')
            return send('200 OK',body.encode('utf-8'),'application/xml; charset=utf-8')
        if path in STATIC:
            f,t=STATIC[path]; body=(ROOT/f).read_bytes()
            if f=='index.html':
                body=body.replace(b'<!-- FIRAM_PUBLIC_METADATA -->',search_metadata(public_home()),1)
            return send('200 OK',body,t)
        return send('404 Not Found',{'error':'페이지 없음'})
    if method!='POST' or path not in LIVE|{'/api/analyze','/api/brief'}:return send('404 Not Found',{'error':'지원하지 않는 요청'})
    host=os.environ.get('RENDER_EXTERNAL_HOSTNAME') or env.get('HTTP_HOST',''); origin=env.get('HTTP_ORIGIN')
    if origin and origin not in ('https://'+host,'http://'+host):return send('403 Forbidden',{'error':'다른 사이트에서의 API 호출은 허용하지 않습니다'})
    if path=='/api/brief':return send('403 Forbidden',{'error':'공개 베타에서는 유료 생성형 AI 호출을 비활성화했습니다.'})
    if not take('general'):return send('429 Too Many Requests',{'error':'서버 요청 한도 초과. 잠시 후 다시 시도하세요.'},extra=[('Retry-After','60')])
    try:
        n=int(env.get('CONTENT_LENGTH') or 0)
        if n<1 or n>2_000_000:return send('413 Payload Too Large',{'error':'요청 용량 제한 (2 MB)'})
        if not env.get('CONTENT_TYPE','').startswith('application/json'):return send('415 Unsupported Media Type',{'error':'JSON 요청 필요'})
        p=json.loads(env['wsgi.input'].read(n));
        if not isinstance(p,dict):raise ValueError('입력 오류')
        if path=='/api/live/status':return send('200 OK',dispatch(path,{}))
        if path=='/api/analyze':
            if not isinstance(p.get('rows'),list) or len(p['rows'])>2000 or not 1<=int(p.get('k',5))<=30:raise ValueError('분석 입력 제한: 2000행, K 1~30')
            return send('200 OK',analyze(p['rows'],p['scenario'],p['company'],p.get('k',5),p.get('cutoff')))
        market=p.get('market');
        if path.endswith('/brief'):p={}
        elif market not in ('KR','US'):raise ValueError('시장 오류')
        elif path.endswith('/search'):
            q=p.get('query');
            if not isinstance(q,str) or not 2<=len(q.strip())<=100:raise ValueError('기업명 또는 코드 2~100자')
            p={'market':market,'query':q.strip(),'history':bool(p.get('history'))}
        else:
            y1,y2=int(p['start']),int(p['end']); maxyears=6 if market=='KR' else 16
            if not 1990<=y1<=y2<=time.gmtime().tm_year or y2-y1+1>maxyears:raise ValueError(f'조회 기간은 최대 {maxyears}년입니다. 기간을 나눠 조회하세요.')
            p={'market':market,'start':y1,'end':y2,**({'id':str(p['id']),'scope':p.get('scope','CFS')} if path.endswith('/financials') else {})}
        key=(path,json.dumps(p,sort_keys=True,ensure_ascii=False)); now=time.monotonic()
        with LOCK:
            old=CACHE.get(key)
            if old and old[0]>now:
                CACHE.move_to_end(key);return send('200 OK',old[1])
        if not SLOTS.acquire(blocking=False):return send('503 Service Unavailable',{'error':'공시 조회가 혼잡합니다. 잠시 후 다시 시도하세요.'},extra=[('Retry-After','15')])
        try:
            if not take('live') or (path.endswith('/financials') and not take('financials')):return send('429 Too Many Requests',{'error':'공개 베타 공시 조회 한도 초과. 나중에 다시 시도하세요.'},extra=[('Retry-After','3600')])
            result=dispatch(path,p); data=json.dumps(result,ensure_ascii=False,allow_nan=False).encode()
            if len(data)<=2_000_000:
                with LOCK:
                    ttl=120 if result.get('warnings') else 600 if path.endswith('/brief') else 1800
                    CACHE[key]=(time.monotonic()+ttl,data);CACHE.move_to_end(key)
                    while len(CACHE)>32: CACHE.popitem(last=False)
            return send('200 OK',data)
        finally:SLOTS.release()
    except (ValueError,KeyError,TypeError,OverflowError) as e:
        # Avoid echoing secrets or external provider URLs in public errors.
        msg=str(e)
        if not isinstance(e,ValueError) or 'http' in msg.lower() or 'api_key=' in msg.lower() or 'crtfc_key=' in msg.lower():msg='입력값 또는 외부 데이터 응답 오류'
        return send('400 Bad Request',{'error':msg[:240]})
    except Exception:
        logging.warning('Request failed: %s',path)
        return send('502 Bad Gateway',{'error':'외부 공시 서비스 연결 또는 처리 실패'})
