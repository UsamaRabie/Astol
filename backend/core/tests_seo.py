import pathlib
import tempfile
from unittest import mock

from django.test import TestCase, override_settings


class SeoEndpointsTests(TestCase):
    """robots.txt و sitemap.xml بيتولدوا من Django بنفس الهوست اللي النظام مفتوح عليه."""

    def test_robots_txt(self):
        res = self.client.get('/robots.txt')
        self.assertEqual(res.status_code, 200)
        self.assertIn('text/plain', res['Content-Type'])
        body = res.content.decode('utf-8')
        self.assertIn('User-agent: *', body)
        self.assertIn('Disallow: /api/', body)
        self.assertIn('Disallow: /admin/', body)
        self.assertIn('Sitemap: http://testserver/sitemap.xml', body)

    def test_sitemap_xml(self):
        res = self.client.get('/sitemap.xml')
        self.assertEqual(res.status_code, 200)
        self.assertIn('xml', res['Content-Type'])
        body = res.content.decode('utf-8')
        self.assertIn('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">', body)
        self.assertIn('<loc>http://testserver/login</loc>', body)
        self.assertIn('<loc>http://testserver/dashboard</loc>', body)
        # الشاشات الخاصة بالأدمن مش في الخريطة
        self.assertNotIn('/settings', body)
        self.assertNotIn('/audit-logs', body)

    @override_settings(ALLOWED_HOSTS=['astol.example.com', 'testserver'])
    def test_sitemap_uses_request_host(self):
        res = self.client.get('/sitemap.xml', HTTP_HOST='astol.example.com')
        self.assertIn('http://astol.example.com/dashboard', res.content.decode('utf-8'))

    def test_frontend_index_is_served(self):
        res = self.client.get('/')
        self.assertEqual(res.status_code, 200)
        self.assertIn('text/html', res['Content-Type'])
        html = res.content.decode('utf-8')
        self.assertIn('<app-root>', html)
        # مفيش توكن عنوان فاضل في أي صفحة
        self.assertNotIn('__SITE_URL__', html)

    @override_settings(ALLOWED_HOSTS=['astol.example.com', 'testserver'])
    def test_site_url_token_uses_request_host(self):
        from astol_project import urls as project_urls

        with tempfile.TemporaryDirectory() as tmp:
            index = pathlib.Path(tmp) / 'index.html'
            index.write_text(
                '<!doctype html><html><head><link rel="canonical" href="__SITE_URL__">'
                '<meta property="og:url" content="__SITE_URL__">'
                '<meta property="og:image" content="__SITE_ORIGIN__og-image.png"></head>'
                '<body><app-root></app-root></body></html>',
                encoding='utf-8',
            )
            with mock.patch.object(project_urls, 'FRONTEND_DIR', pathlib.Path(tmp)):
                res = self.client.get('/', HTTP_HOST='astol.example.com')
                deep = self.client.get('/vehicles', HTTP_HOST='astol.example.com')

        home = res.content.decode('utf-8')
        self.assertNotIn('__SITE_URL__', home)
        self.assertNotIn('__SITE_ORIGIN__', home)
        self.assertIn('href="http://astol.example.com/"', home)
        self.assertIn('content="http://astol.example.com/"', home)
        self.assertIn('content="http://astol.example.com/og-image.png"', home)

        # a deep link keeps its own canonical address
        deep_html = deep.content.decode('utf-8')
        self.assertIn('href="http://astol.example.com/vehicles"', deep_html)
        self.assertIn('content="http://astol.example.com/vehicles"', deep_html)
        self.assertIn('content="http://astol.example.com/og-image.png"', deep_html)

    def test_spa_deep_link_returns_index(self):
        res = self.client.get('/vehicles')
        self.assertEqual(res.status_code, 200)
        self.assertIn('<app-root>', res.content.decode('utf-8'))
