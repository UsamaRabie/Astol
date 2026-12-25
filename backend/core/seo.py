"""
SEO endpoints for the single-page frontend.

The Angular app is served by Django (serve_spa), so robots.txt and sitemap.xml
are generated here: they always point at the host the app is actually opened
on (localhost during a demo, the Cloudflare tunnel link when it is shared)
instead of a hard-coded domain.
"""

from django.http import HttpResponse
from django.views.decorators.http import require_GET

# (path, changefreq, priority) — the pages a crawler can usefully index.
# Admin-only screens (settings, audit log, lookups) are deliberately left out.
PUBLIC_PAGES = [
    ('/', 'daily', '1.0'),
    ('/login', 'monthly', '0.9'),
    ('/dashboard', 'daily', '0.9'),
    ('/vehicles', 'daily', '0.8'),
    ('/work-permits', 'daily', '0.8'),
    ('/maintenance', 'daily', '0.8'),
    ('/parts', 'weekly', '0.7'),
    ('/fuel', 'daily', '0.7'),
    ('/drivers', 'weekly', '0.7'),
    ('/reports', 'weekly', '0.7'),
    ('/forecast', 'weekly', '0.6'),
    ('/ai-assistant', 'monthly', '0.5'),
    ('/notifications', 'daily', '0.4'),
]


@require_GET
def robots_txt(request):
    sitemap_url = request.build_absolute_uri('/sitemap.xml')
    lines = [
        'User-agent: *',
        'Allow: /',
        '',
        '# The API, the Django admin and the admin-only screens are not for crawlers.',
        'Disallow: /api/',
        'Disallow: /admin/',
        'Disallow: /settings',
        'Disallow: /audit-logs',
        'Disallow: /lookups',
        '',
        f'Sitemap: {sitemap_url}',
        '',
    ]
    return HttpResponse('\n'.join(lines), content_type='text/plain; charset=utf-8')


@require_GET
def sitemap_xml(request):
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for path, changefreq, priority in PUBLIC_PAGES:
        parts.append('  <url>')
        parts.append(f'    <loc>{request.build_absolute_uri(path)}</loc>')
        parts.append(f'    <changefreq>{changefreq}</changefreq>')
        parts.append(f'    <priority>{priority}</priority>')
        parts.append('  </url>')
    parts.append('</urlset>')
    parts.append('')
    return HttpResponse('\n'.join(parts), content_type='application/xml; charset=utf-8')
