import os
from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv, dotenv_values

BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env (with fallback to root folder or .env.txt on Windows)
_env_candidates = [
    BASE_DIR / '.env',
    BASE_DIR / '.env.txt',
    BASE_DIR.parent / '.env',
    BASE_DIR.parent / '.env.txt',
]
for _env_path in _env_candidates:
    if _env_path.is_file():
        load_dotenv(_env_path, encoding='utf-8-sig', override=False)

# If backend/.env had an empty GEMINI_API_KEY, pull it from any non-empty candidate
if not os.environ.get('GEMINI_API_KEY', '').strip():
    for _env_path in _env_candidates:
        if _env_path.is_file():
            _vals = dotenv_values(_env_path, encoding='utf-8-sig')
            _key = (_vals.get('GEMINI_API_KEY') or '').strip().strip('"').strip("'")
            if _key:
                os.environ['GEMINI_API_KEY'] = _key
                break

SECRET_KEY = (os.environ.get('SECRET_KEY') or '').strip().strip('"').strip("'")
if not SECRET_KEY or SECRET_KEY.startswith('django-insecure'):
    # Never sign tokens with a value that is published in the repository.
    # start.ps1 writes a unique SECRET_KEY into backend/.env so it stays stable between runs.
    import secrets as _secrets
    SECRET_KEY = _secrets.token_urlsafe(64)
    print('[Astol] SECRET_KEY is missing or still the default placeholder. A random key was generated for this process. Run start.ps1 once to store a unique key in backend/.env.')

DEBUG = os.environ.get('DEBUG', 'True') == 'True'

# Allowed hosts: local development plus the Cloudflare quick-tunnel domain used by start.ps1.
# Override with a comma separated ALLOWED_HOSTS variable in .env when needed.
_env_allowed_hosts = (os.environ.get('ALLOWED_HOSTS') or '').strip()
if _env_allowed_hosts:
    ALLOWED_HOSTS = [h.strip() for h in _env_allowed_hosts.split(',') if h.strip()]
else:
    ALLOWED_HOSTS = ['localhost', '127.0.0.1', '[::1]', '.trycloudflare.com']

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third-party
    'corsheaders',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    # Astol Apps
    'core.apps.CoreConfig',
    'accounts.apps.AccountsConfig',
    'vehicles.apps.VehiclesConfig',
    'drivers.apps.DriversConfig',
    'work_permits.apps.WorkPermitsConfig',
    'parts.apps.PartsConfig',
    'maintenance.apps.MaintenanceConfig',
    'fuel.apps.FuelConfig',
    'notifications.apps.NotificationsConfig',
    'audit.apps.AuditConfig',
    'reports.apps.ReportsConfig',
    'ai_assistant.apps.AiAssistantConfig',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'core.middleware.APICSRFExemptMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'audit.middleware.AuditMiddleware',
]

ROOT_URLCONF = 'astol_project.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'astol_project.wsgi.application'

# Database Configuration: PostgreSQL (Primary Enterprise Database)
USE_POSTGRESQL = os.environ.get('USE_POSTGRESQL', os.environ.get('USE_POSTGRES', 'True')).lower() in ('true', '1', 'yes')

DB_NAME = os.environ.get('DB_NAME', 'astol_fleet_db')
DB_USER = os.environ.get('DB_USER', 'postgres')
DB_PASSWORD = os.environ.get('DB_PASSWORD', 'postgres')
DB_HOST = os.environ.get('DB_HOST', '127.0.0.1')
DB_PORT = os.environ.get('DB_PORT', '5432')

def _is_postgres_available(host, port):
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.5)
        s.connect((host, int(port)))
        s.close()
        return True
    except Exception:
        return False

if USE_POSTGRESQL and _is_postgres_available(DB_HOST, DB_PORT):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': DB_NAME,
            'USER': DB_USER,
            'PASSWORD': DB_PASSWORD,
            'HOST': DB_HOST,
            'PORT': DB_PORT,
            'CONN_MAX_AGE': 60,
        }
    }
else:
    if USE_POSTGRESQL:
        print(f"[Astol DB Notification] PostgreSQL service at {DB_HOST}:{DB_PORT} is not currently listening. Operating in seamless local dev mode (db.sqlite3). To connect to active PostgreSQL, start the service and run 'python init_postgres.py'.")
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

AUTH_USER_MODEL = 'accounts.User'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 6}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'ar'
TIME_ZONE = 'Asia/Riyadh'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# REST Framework Configuration
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_PAGINATION_CLASS': 'core.pagination.StandardResultsSetPagination',
    'PAGE_SIZE': 20,
    'EXCEPTION_HANDLER': 'core.exceptions.custom_exception_handler',
    'DATETIME_FORMAT': '%Y-%m-%d %H:%M:%S',
    'DATE_FORMAT': '%Y-%m-%d',
}

# SimpleJWT Configuration
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(days=1),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': False,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': SECRET_KEY,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
    'AUTH_TOKEN_CLASSES': ('rest_framework_simplejwt.tokens.AccessToken',),
    'TOKEN_TYPE_CLAIM': 'token_type',
}

# CORS Configuration
CORS_ALLOWED_ORIGINS = [
    'http://localhost:4200',
    'http://127.0.0.1:4200',
    'http://localhost:8000',
    'http://127.0.0.1:8000',
]
CORS_ALLOW_ALL_ORIGINS = os.environ.get('CORS_ALLOW_ALL_ORIGINS', 'False').lower() in ('true', '1', 'yes')
CORS_ALLOWED_ORIGIN_REGEXES = [
    r'^https://[a-z0-9-]+\.trycloudflare\.com$',
]
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_METHODS = [
    'DELETE',
    'GET',
    'OPTIONS',
    'PATCH',
    'POST',
    'PUT',
]
CORS_ALLOW_HEADERS = [
    'accept',
    'accept-encoding',
    'authorization',
    'content-type',
    'dnt',
    'origin',
    'user-agent',
    'x-csrftoken',
    'x-requested-with',
]

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
CSRF_TRUSTED_ORIGINS = [
    'https://*.trycloudflare.com',
    'http://localhost:4200',
    'http://127.0.0.1:4200',
    'http://localhost:8000',
    'http://127.0.0.1:8000',
]

