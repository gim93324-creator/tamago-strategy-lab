import json
import os
import re
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from app import application

def get(path, **headers):
    status=[]
    body=b''.join(application({'REQUEST_METHOD':'GET','PATH_INFO':path,**headers},
                              lambda code, fields: status.extend([code,dict(fields)])))
    return status[0], status[1], body.decode('utf-8')

class SearchDiscovery(unittest.TestCase):
    @patch.dict(os.environ,{'RENDER_EXTERNAL_HOSTNAME':'demo-firam.onrender.com'},clear=True)
    def test_metadata_uses_configured_site_not_request_header(self):
        code, _, page=get('/',HTTP_HOST='other.example')
        self.assertEqual(code,'200 OK')
        self.assertIn('<title>피램 FIRAM | 기업 재무·공시 분석</title>',page)
        self.assertIn('rel="canonical" href="https://demo-firam.onrender.com/"',page)
        self.assertNotIn('other.example',page)
        info=json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',page)[1])
        self.assertEqual((info['@type'],info['url']),('WebSite','https://demo-firam.onrender.com/'))
        self.assertIn('FIRAM',info['alternateName'])

    @patch.dict(os.environ,{'RENDER_EXTERNAL_HOSTNAME':'demo-firam.onrender.com'},clear=True)
    def test_crawl_endpoints(self):
        code, headers, body=get('/robots.txt')
        self.assertEqual((code,headers['Content-Type']),('200 OK','text/plain; charset=utf-8'))
        self.assertIn('Sitemap: https://demo-firam.onrender.com/sitemap.xml',body)
        code, headers, body=get('/sitemap.xml')
        self.assertEqual((code,headers['Content-Type']),('200 OK','application/xml; charset=utf-8'))
        links=ElementTree.fromstring(body).findall('.//{http://www.sitemaps.org/schemas/sitemap/0.9}loc')
        self.assertEqual([e.text for e in links],['https://demo-firam.onrender.com/'])
        self.assertEqual(get('/firam-icon.svg')[1]['Content-Type'],'image/svg+xml')

    @patch.dict(os.environ,{'RENDER_EXTERNAL_HOSTNAME':'unsafe.example/<bad>',
                           'GOOGLE_SITE_VERIFICATION':'valid_Example-1',
                           'NAVER_SITE_VERIFICATION':'invalid"><script>'},clear=True)
    def test_optional_site_verification_and_no_fabricated_canonical(self):
        page=get('/')[2]
        self.assertIn('name="google-site-verification" content="valid_Example-1"',page)
        self.assertNotIn('naver-site-verification',page)
        self.assertNotIn('rel="canonical"',page)
        self.assertEqual(get('/sitemap.xml')[0],'404 Not Found')
