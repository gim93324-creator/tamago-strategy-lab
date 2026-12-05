import unittest
from live import dart_year, sec_extract, DART_TAGS, search
from unittest.mock import patch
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
if __name__=='__main__':unittest.main()
