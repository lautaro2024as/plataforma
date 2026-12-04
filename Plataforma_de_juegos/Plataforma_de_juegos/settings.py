"""
Django settings for Plataforma_de_juegos project.
"""

import io
import os
import tarfile
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# Instala el frontend Stitch una sola vez. Tras el primer arranque, los archivos
# quedan en sus carpetas normales y se editan directamente desde Visual Studio Code.
_FRONTEND_PARTS_DIR = BASE_DIR / "frontend_bundle_parts"
_FRONTEND_MARKER = BASE_DIR / ".arg_games_stitch_frontend_installed"
_FRONTEND_ROOTS = {"templates", "administrador", "desarrollador", "dios", "static"}
_FRONTEND_PARTS = sorted(_FRONTEND_PARTS_DIR.glob("chunk-*.bin"))
if _FRONTEND_PARTS and not _FRONTEND_MARKER.exists():
    _bundle_bytes = b"".join(part.read_bytes() for part in _FRONTEND_PARTS)
    with tarfile.open(fileobj=io.BytesIO(_bundle_bytes), mode="r:xz") as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            relative = Path(member.name)
            if relative.is_absolute() or ".." in relative.parts or not relative.parts:
                raise ImproperlyConfigured("El paquete del frontend contiene una ruta no permitida.")
            if relative.parts[0] not in _FRONTEND_ROOTS:
                raise ImproperlyConfigured("El paquete del frontend intenta escribir fuera de sus carpetas permitidas.")
            destination = (BASE_DIR / relative).resolve()
            if BASE_DIR.resolve() not in destination.parents:
                raise ImproperlyConfigured("Ruta de extracción del frontend no permitida.")
            source = archive.extractfile(member)
            if source is None:
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with source, destination.open("wb") as target:
                target.write(source.read())
    _FRONTEND_MARKER.touch()

DEBUG = os.environ.get("DJANGO_DEBUG", "true").strip().lower() in {"1", "true", "yes", "on"}
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Definí DJANGO_SECRET_KEY en el entorno antes de ejecutar en producción.")
    SECRET_KEY = "dev-only-not-for-production-change-me"
ALLOWED_HOSTS = [host.strip() for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if host.strip()]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'administrador',
    'clientes',
    'desarrollador',
    'dios',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'Plataforma_de_juegos.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'dios.context_processors.account_roles',
            ],
        },
    },
]

WSGI_APPLICATION = 'Plataforma_de_juegos.wsgi.application'

if os.environ.get("DJANGO_USE_SQLITE", "").strip().lower() in {"1", "true", "yes", "on"}:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "HOST": os.environ.get("DB_HOST", "localhost"),
            "PORT": os.environ.get("DB_PORT", "3306"),
            "USER": os.environ.get("DB_USER", "root"),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "NAME": os.environ.get("DB_NAME", "Plataforma_juegos"),
            "OPTIONS": {
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'es-ar'
TIME_ZONE = 'America/Argentina/Buenos_Aires'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

DATA_UPLOAD_MAX_MEMORY_SIZE = 600 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# Soporte: consola local por defecto; SMTP solo cuando se configura explícitamente.
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "true").strip().lower() in {"1", "true", "yes", "on"}
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "no-reply@arggames.local")
ARG_GAMES_SUPPORT_EMAIL = os.environ.get("ARG_GAMES_SUPPORT_EMAIL", "")
ARG_GAMES_DEMO_CHECKOUT_ENABLED = os.environ.get(
    "ARG_GAMES_DEMO_CHECKOUT_ENABLED", "true" if DEBUG else "false"
).strip().lower() in {"1", "true", "yes", "on"}
STATIC_ROOT = BASE_DIR / "staticfiles"
