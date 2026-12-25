import os
import mimetypes
from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from django.http import HttpResponse
from core.seo import robots_txt, sitemap_xml

FRONTEND_DIR = (settings.BASE_DIR.parent / 'frontend' / 'dist' / 'astol-frontend' / 'browser').resolve()

# The built index.html carries this token in its SEO tags (canonical, Open Graph,
# Twitter card, structured data). It is replaced with the real address the app is
# being opened on, so the tags are correct on localhost, on the Cloudflare tunnel
# link and on any other host without editing the build.
SITE_URL_TOKEN = '__SITE_URL__'
SITE_ORIGIN_TOKEN = '__SITE_ORIGIN__'


def _safe_frontend_file(path):
    """
    Resolves a requested static file inside the built SPA folder only.
    Blocks path traversal attempts such as ../../backend/.env or db.sqlite3.
    """
    if not path:
        return None
    try:
        candidate = (FRONTEND_DIR / path).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    if candidate == FRONTEND_DIR or FRONTEND_DIR not in candidate.parents:
        return None
    return candidate if candidate.is_file() else None


def _render_index(request):
    """Serves index.html with the SEO address token filled in for this host."""
    index_file = FRONTEND_DIR / 'index.html'
    if not index_file.is_file():
        return None
    html = index_file.read_text(encoding='utf-8')
    if SITE_ORIGIN_TOKEN in html:
        html = html.replace(SITE_ORIGIN_TOKEN, request.build_absolute_uri('/'))
    if SITE_URL_TOKEN in html:
        # The canonical address of the page the visitor asked for, so a deep
        # link is not reported to crawlers as a copy of the home page.
        html = html.replace(SITE_URL_TOKEN, request.build_absolute_uri(request.path))
    return HttpResponse(html, content_type='text/html; charset=utf-8')


def serve_spa(request, path=''):
    file_path = _safe_frontend_file(path)
    if file_path is not None and file_path.name == 'index.html':
        rendered = _render_index(request)
        if rendered is not None:
            return rendered
    if file_path is not None:
        if path.endswith('.js'):
            mime_type = 'application/javascript'
        elif path.endswith('.css'):
            mime_type = 'text/css'
        elif path.endswith('.ico'):
            mime_type = 'image/x-icon'
        elif path.endswith('.json'):
            mime_type = 'application/json'
        else:
            mime_type, _ = mimetypes.guess_type(str(file_path))
        with open(file_path, 'rb') as f:
            return HttpResponse(f.read(), content_type=mime_type or 'application/octet-stream')

    rendered = _render_index(request)
    if rendered is not None:
        return rendered

    return HttpResponse("Frontend build not found. Run 'npm run build' inside frontend directory.", status=404)

urlpatterns = [
    path('robots.txt', robots_txt, name='robots_txt'),
    path('sitemap.xml', sitemap_xml, name='sitemap_xml'),
    path('admin/', admin.site.urls),
    path('api/', include('accounts.urls')),
    path('api/', include('vehicles.urls')),
    path('api/', include('drivers.urls')),
    path('api/', include('work_permits.urls')),
    path('api/', include('parts.urls')),
    path('api/', include('maintenance.urls')),
    path('api/', include('fuel.urls')),
    path('api/', include('notifications.urls')),
    path('api/', include('audit.urls')),
    path('api/', include('reports.urls')),
    path('api/ai-assistant/', include('ai_assistant.urls')),
    path('api/', include('core.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

urlpatterns += [
    re_path(r'^(?P<path>.*)$', serve_spa),
]
