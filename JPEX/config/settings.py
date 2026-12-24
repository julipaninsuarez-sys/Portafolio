"""
Configuración de JPEX Store.

Los secretos y lo que cambia según la máquina se leen de variables de entorno,
cargadas desde el archivo .env. Ver .env.example.
"""
import os
from pathlib import Path

from django.contrib.messages import constants as messages
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Carpeta de los datos (base, fotos y archivos privados). La demo usa la suya: .demo/
DATOS_DIR = Path(os.environ.get("DJANGO_DATOS") or BASE_DIR)

# Con corchetes: si falta la clave, el proyecto no arranca.
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG", "False") == "True"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

# Cada app importa solo de las que están arriba suyo (lo controla un test).
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "products",
    "laboratory",
    "pedidos",
    "oficina",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "oficina.historial.RecordarUsuarioMiddleware",  # quién hace cada cambio
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.context_processors.tienda",
                "pedidos.context_processors.pendientes",
                "oficina.context_processors.empleado_actual",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATOS_DIR / "db.sqlite3",
        # La transacción toma la base al empezar: dos ventas de la última prenda se atienden de a una.
        "OPTIONS": {"transaction_mode": "IMMEDIATE"},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es-ar"
TIME_ZONE = "America/Argentina/Buenos_Aires"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Fotos de las prendas: públicas.
MEDIA_URL = "media/"
MEDIA_ROOT = DATOS_DIR / "media"

# Fotos de las personas que usan el Lab: privadas. Ninguna URL publica esta carpeta.
PRIVADO_ROOT = DATOS_DIR / "privado"

DEFAULT_AUTO_FIELD = "django.db.models.AutoField"
MESSAGE_TAGS = {messages.ERROR: "danger"}  # Bootstrap no tiene alert-error

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "pedidos:hoy"
LOGOUT_REDIRECT_URL = "products:home"
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Solo con el sitio publicado (DEBUG apagado) las cookies viajan únicamente por HTTPS.
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG

# La tienda. Los valores por defecto son de ejemplo; los reales van en el .env.
JPEX_WHATSAPP = os.environ.get("JPEX_WHATSAPP") or "5491100000000"
PAGO_ALIAS = os.environ.get("PAGO_ALIAS") or "jpex.store"
DESCUENTO_TRANSFERENCIA = 15  # el "15% OFF" de la barra de arriba
STOCK_BAJO = 2  # con esta cantidad o menos, "Hoy" avisa

# JPEX LAB
HF_TOKEN = os.environ.get("HF_TOKEN") or None
LAB_IA_ACTIVA = os.environ.get("LAB_IA_ACTIVA", "True") == "True"  # los tests la apagan
LAB_ESPERA_SEGUNDOS = 90  # lo máximo que se espera a cada motor de IA
LAB_PRUEBAS_POR_HORA = 10
LAB_DIAS_FOTOS = 7  # después se borran las fotos de la persona

DEMO_CLAVE = os.environ.get("DEMO_CLAVE", "")
