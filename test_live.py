import unittest
from live import dart_year, sec_extract, DART_TAGS, search
from unittest.mock import patch
from datetime import date
from live import BokRateTable, bok_quarters, macro, production_quarters, market_brief
class TestLive(unittest.TestCase):
    @patch('live.dart_directory')
    def test_kr_company_search(self, directory):
        directory.return_value = [
            {'id':'00000001','ticker':'','name':'미래에셋대부'},
            {'id':'00000002','ticker':'006800','name':'미래에셋증권'},
            {'id':'00000003','ticker':'','name':'006800테스트'},
        ]
        self.assertEqual([r['id'] for r in search('KR','미래에셋')], ['00000002','00000001'])
        self.assertEqual([r['id'] for r in search('KR','006800')], ['00000002'])
        self.assertEqual([r['id'] for r in search('KR','미래에셋대부')], ['00000001'])

    def test_dart(self):
        reports={}
        for q in range(1,5):
            items=[]
            for f,(ids,names,sts) in DART_TAGS.items():
                v=(q*10 if f in ('cashflow','capex') else 40 if q==4 and f in ('revenue','operating_profit') else 10)*100_000_000
                items.append(dict(account_id=ids[0],account_nm=names[0],sj_div=sts[0],thstrm_amount=str(v),currency='KRW',rcept_no='20240101000001'))
            reports[q]={'list':items}
        rows=dart_year(reports,2024,'Fixture','CFS')
        self.assertEqual([r['cashflow'] for r in rows],[10]*4)
        self.assertEqual(rows[-1]['revenue'],10)
        del reports[3]
        rows=dart_year(reports,2024,'Fixture','CFS')
        self.assertIsNone(rows[-1]['cashflow']);self.assertIsNone(rows[-1]['revenue'])
    def test_sec(self):
        def obs(start,end,v):return dict(start=start,end=end,val=v,form='10-K' if end.endswith('12-31') else '10-Q',filed='2025-03-01',accn='0000000001-25-000001')
        rev=[obs('2024-01-01','2024-03-31',10e6),obs('2024-04-01','2024-06-30',20e6),obs('2024-07-01','2024-09-30',30e6),obs('2024-01-01','2024-09-30',60e6),obs('2024-01-01','2024-12-31',100e6)]
        cf=[obs('2024-01-01','2024-03-31',5e6),obs('2024-01-01','2024-06-30',11e6),obs('2024-01-01','2024-09-30',18e6),obs('2024-01-01','2024-12-31',26e6)]
        j={'entityName':'Fixture','facts':{'us-gaap':{'Revenues':{'units':{'USD':rev}},'NetCashProvidedByUsedInOperatingActivities':{'units':{'USD':cf}}}}}
        r=sec_extract(j,2024,2024,'0000000001')['rows'];self.assertEqual([x['revenue'] for x in r],[10,20,30,40]);self.assertEqual([x['cashflow'] for x in r],[5,6,7,8]);self.assertIsNone(r[0]['inventory'])
    def test_bok_rates_uses_days_and_skips_open_quarter(self):
        parser=BokRateTable()
        parser.feed('<tr><td>2023</td><td>01월 01일</td><td>3.50</td></tr><tr><td>2024</td><td>02월 01일</td><td>2.50</td></tr>')
        rows=bok_quarters(2024,2024,date(2024,4,1),sorted(parser.changes.items()))
        self.assertEqual(rows,{'2024-Q1':2.8407})

    @patch.dict('os.environ', {'FRED_API_KEY':''})
    @patch('live.bok_history',return_value=[(date(2023,1,1),3.5)])
    def test_bok_available_without_fred_key(self, _):
        result=macro(2024,2024,'KR')
        self.assertEqual(result['rows']['2024-Q4'],{'rate':3.5})
        self.assertIn('bok.or.kr',result['sources']['rate'])
        self.assertTrue(result['warnings'])

    @patch.dict('os.environ', {'FRED_API_KEY':'fixture'})
    @patch('live.get',side_effect=[ValueError('provider failed'),b'{"observations":[{"date":"2024-01-01","value":"5.5"}]}',b'{"observations":[]}'])
    def test_one_fred_series_error_keeps_the_other(self, _):
        result=macro(2024,2024,'US')
        self.assertEqual(result['rows'],{'2024-Q1':{'rate':5.5}})
        self.assertTrue(result['warnings'])

    def test_production_needs_full_quarter_and_uses_same_month(self):
        obs=[{'date':f'{year}-{month:02}-01','value':str(value)} for year,value in [(2023,100),(2024,110)] for month in (1,2,3,4,5)]
        self.assertEqual(production_quarters(obs,date(2024,7,1),True),{'2024-Q1':10.0})
        rate=[{'date':f'2024-{m:02}-01','value':str(v)} for m,v in [(1,1),(2,-2),(3,4)]]
        self.assertEqual(production_quarters(rate,date(2024,4,1),False),{'2024-Q1':1.0})

    @patch('live.dart')
    def test_market_brief_weekend_and_focus(self, fetch):
        def row(number,day,code,ticker,title,market='Y'):
            return dict(rcept_no=number,rcept_dt=day,corp_code=code,stock_code=ticker,report_nm=title,corp_name='공시 테스트',corp_cls=market)
        risk=row('20261204000001','20261204','00000001','005930','회생절차개시신청')
        earnings=row('20261204000002','20261204','00000002','000660','영업(잠정)실적(공정공시)')
        routine=row('20261204000003','20261204','00000003','000001','분기보고서')
        unknown=row('20261205000004','20261205','00000004','000002','단순 첨부자료')
        fetch.side_effect=[{'list':[risk,earnings,routine,unknown,earnings]},ValueError('fixture outage')]
        result=market_brief(date(2026,12,5))
        self.assertEqual(result['latest_date'],'2026-12-04')
        self.assertEqual([r['category'] for r in result['focus']],['위험 공시','실적 변화'])
        self.assertEqual(len(result['headlines']),3)
        self.assertEqual(len(result['earnings']),1)
        self.assertEqual(len(result['warnings']),1)
        self.assertEqual(fetch.call_args_list[0].kwargs['corp_cls'],'Y')

    @patch('live.dart', side_effect=ValueError('fixture outage'))
    def test_market_brief_no_invented_data(self, _):
        with self.assertRaisesRegex(ValueError,'전자공시'):
            market_brief(date(2026,12,5))

if __name__=='__main__':unittest.main()
