import json, os, time, unittest
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from unittest.mock import patch

from app import application
import workspace as ws
from workspace_csv import csv_run

ORIGIN='https://example.onrender.com'
DSN=os.getenv('FIRAM_TEST_DSN')
COOKIE_A='fixture-session-A'
COOKIE_B='fixture-session-B'
class WorkspaceStatic(unittest.TestCase):
    @patch.dict(os.environ,{},clear=True)
    def test_disabled_workspace_does_not_affect_public_views(self):
        st,_,body=call('/api/workspace/session')
        self.assertEqual((st,body),(200,{'enabled':False,'user':None}))
        self.assertEqual(call('/api/workspace/home')[0],503)
        st,_,html=call('/')
        self.assertEqual(st,200)
        for name in ('home','search','quick','stocks','analysis','report','guide','settings','workspace'):
            self.assertIn(f'data-view="{name}"',html)
        self.assertIn('id="quickWorkspaceSave"',html)
        self.assertEqual(call('/robots.txt')[0],200)

    def test_csv_sample_and_reject_missing_data(self):
        out=csv_run({'csv':Path('workspace_sample.csv').read_text()})
        self.assertEqual((out['company'],out['reference'],len(out['cases'])),('가상 제조팀','2025-Q4',5))
        for f in ('', 'quarter,other\n2025-Q1,2', 'quarter,revenue,operating_profit\n2025-Q1,4,1'):
            with self.assertRaises(ValueError):csv_run({'csv':f})

def call(path,data=None,token=None,origin=ORIGIN,query='',flow=None):
    code=[]; headers={}
    args={'REQUEST_METHOD':'GET' if data is None else 'POST','PATH_INFO':path,'QUERY_STRING':query}
    if token:args['HTTP_COOKIE']=ws.COOKIE+'='+token
    if flow:args['HTTP_COOKIE']=ws.FLOW+'='+flow
    if data is not None:
        b=json.dumps(data).encode()
        args.update({'HTTP_ORIGIN':origin,'CONTENT_TYPE':'application/json','CONTENT_LENGTH':str(len(b)),'wsgi.input':BytesIO(b)})
    def start(c,h):
        code.append(int(c.split()[0]))
        for k,v in h:headers.setdefault(k,[]).append(v)
    out=b''.join(application(args,start)).decode()
    try:out=json.loads(out)
    except json.JSONDecodeError:pass
    return code[0],headers,out

@unittest.skipUnless(DSN,'Set FIRAM_TEST_DSN to a disposable PostgreSQL database to run integration tests')
class WorkspacePostgres(unittest.TestCase):
    def setUp(self):
        p=patch.dict(os.environ,{'RENDER_EXTERNAL_HOSTNAME':'example.onrender.com','FIRAM_DATABASE_URL':DSN,
                                'GOOGLE_CLIENT_ID':'example.apps.googleusercontent.com','GOOGLE_CLIENT_SECRET':'fixture-not-a-real-secret'})
        self.addCleanup(p.stop);p.start()
        ws.storage(DSN)
        with ws.connect(DSN) as sql:
            for table in ('firam_ws_flows','firam_ws_sessions','firam_ws_entries'):sql('DELETE FROM '+table)
            for token,name in ((COOKIE_A,'A'),(COOKIE_B,'B')):
                sql('INSERT INTO firam_ws_sessions VALUES (%s,%s,%s,%s)',(ws.digest(token),'google:'+name,name,int(time.time())+1200))
    def test_isolation_for_items_reports_drafts_watchlist_and_logout(self):
        self.assertEqual(call('/api/workspace/home')[0],401)
        self.assertEqual(call('/api/workspace/item',{'title':'A'},COOKIE_A,'https://another.example')[0],403)
        st,_,it=call('/api/workspace/item',{'title':'A의 항목'},COOKIE_A)
        self.assertEqual(st,200)
        self.assertEqual(call('/api/workspace/item',{'id':it['id'],'status':'완료','title':'x'},COOKIE_B)[0],404)
        self.assertEqual(call('/api/workspace/item',{'id':it['id'],'status':'진행 중','title':'x'},COOKIE_A)[0],200)
        _,_,f=call('/api/workspace/csv',{'csv':Path('workspace_sample.csv').read_text()},COOKIE_A)
        self.assertEqual(len(f['cases']),5)
        self.assertEqual(call('/api/workspace/save',{'path':'file','draft':f['id']},COOKIE_B)[0],404)
        self.assertEqual(call('/api/workspace/save',{'path':'file','draft':f['id']},COOKIE_A)[0],200)
        r={'path':'api','company':'삼성전자','code':'005930','market':'KR','from':2024,'to':2025,'reference':'2025-Q4','revenue':123,'margin':7,'cases':[]}
        self.assertEqual(call('/api/workspace/save',r,COOKIE_A)[0],200)
        self.assertEqual(call('/api/workspace/watch',{'ticker':'005930','name':'삼성전자'},COOKIE_A)[0],200)
        _,_,ha=call('/api/workspace/home',token=COOKIE_A)
        _,_,hb=call('/api/workspace/home',token=COOKIE_B)
        self.assertEqual(ha['items'][0]['status'],'진행 중')
        self.assertEqual(set(r['path'] for r in ha['reports']),{'api','file'})
        self.assertEqual(ha['watch'][0]['ticker'],'005930')
        self.assertEqual(hb,{'items':[],'reports':[],'watch':[]})
        self.assertEqual(call('/api/workspace/logout',{},COOKIE_A)[0],200)
        self.assertEqual(call('/api/workspace/home',token=COOKIE_A)[0],401)
        self.assertEqual(call('/api/workspace/home',token=COOKIE_B)[0],200)

    def test_login_state_nonce_and_expiration(self):
        st,heads,_=call('/workspace/google/start')
        self.assertEqual(st,303)
        args=parse_qs(urlsplit(heads['Location'][0]).query)
        self.assertEqual(args['code_challenge_method'],['S256'])
        self.assertEqual(args['redirect_uri'],[ORIGIN+'/workspace/google/callback'])
        self.assertNotIn('fixture-not-a-real-secret',heads['Location'][0])
        state=args['state'][0]
        self.assertIn('HttpOnly',heads['Set-Cookie'][0])
        self.assertEqual(call('/workspace/google/callback',query='code=fixture&state='+state,flow='wrong')[1]['Location'],['/?workspace_login=failed#workspace'])
        with patch('workspace.google_identity',return_value={'sub':'integration-test','given_name':'검증','nonce':args['nonce'][0]}):
            st,heads,_=call('/workspace/google/callback',query='code=fixture&state='+state,flow=state)
            self.assertEqual((st,heads['Location']),(303,['/#workspace']))
            session=next(x.split(';',1)[0].split('=',1)[1] for x in heads['Set-Cookie'] if x.startswith(ws.COOKIE+'='))
            self.assertEqual(call('/api/workspace/session',token=session)[2],{'enabled':True,'user':'검증'})
            self.assertEqual(call('/workspace/google/callback',query='code=fixture&state='+state,flow=state)[1]['Location'],['/?workspace_login=failed#workspace'])
