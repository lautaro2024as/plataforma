# ARG Games — plataforma Django

## Repositorio y ramas
- Rama de trabajo de la integración: `feature/arg-games-integracion-funcional`
- La rama `main` se conserva sin cambios.
- Respaldo de main: `backup/main-antes-integracion-2026-12-04`

## Frontend Stitch
El paquete `Plataforma_de_juegos/ARG_Games_Stitch_Frontend_Bundle.tar.xz` se extrae automáticamente una sola vez al iniciar Django. Los templates, vistas, rutas, JavaScript y recursos quedan disponibles en sus carpetas habituales para editarlos desde Visual Studio Code. La marca de instalación es `.arg_games_stitch_frontend_installed`.

## Ejecutar en Windows / PowerShell
```powershell
cd Plataforma_de_juegos
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:DJANGO_USE_SQLITE = "1"
$env:DJANGO_DEBUG = "true"
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Abrí `http://127.0.0.1:8000/`.

## Preparar producción
1. Definí `DJANGO_DEBUG=false`, un `DJANGO_SECRET_KEY` aleatorio y los hosts reales.
2. Configurá `DJANGO_USE_SQLITE=0` y las variables `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` y `DB_PORT`.
3. Mantené `ARG_GAMES_DEMO_CHECKOUT_ENABLED=false` hasta integrar una pasarela real con pagos confirmados por webhook.
4. Configurá SMTP, `ARG_GAMES_SUPPORT_EMAIL`, HTTPS y un reverso proxy que envíe `X-Forwarded-Proto`.
5. Ejecutá `python manage.py migrate`, `python manage.py collectstatic --noinput` y las pruebas antes de iniciar el servidor.

## Configurar el soporte por Gmail
1. En la cuenta de Gmail que quieras usar para soporte, activá la verificación en dos pasos.
2. Generá una contraseña de aplicación en la configuración de seguridad de Google.
3. Copiá `.env.example` a `.env` y reemplazá `replace-with-your-gmail-app-password`.
4. Usá `EMAIL_HOST=smtp.gmail.com`, puerto `587`, `EMAIL_USE_TLS=true` y configurá tu dirección privada en `ARG_GAMES_SUPPORT_EMAIL`.
5. No subas el archivo `.env` ni la contraseña de aplicación al repositorio.

## Funciones conectadas
- Catálogo y detalle desde la base de datos.
- Registro e inicio de sesión con perfiles visuales por rol (jugador, desarrollador, administrador y Dios), con estilo gamer inspirado en tiendas como Steam.
- Carrito persistente, historial de pedidos y biblioteca con descargas protegidas por licencia.
- Publicación de builds ZIP en cuarentena hasta su aprobación.
- Paneles de desarrollador, administración y consola Modo Dios; las consultas de soporte quedan guardadas y tienen una bandeja privada para Dios, además del aviso por Gmail.
- Formulario de contacto con consentimiento de privacidad, registro de mensajes, notificación HTML al equipo y acuse automático al remitente; el personal `is_staff` puede revisar mensajes paginados de a cinco.
- Páginas de privacidad y términos, enlazadas desde el footer, más un mapa de Google Maps a un punto de referencia comercial en CABA (no es una sucursal de ARG Games).
- Favicon ICO del proyecto en `static/administrador/img/favicon.ico`.
- Formularios POST protegidos con CSRF y control de permisos en las vistas.

## Límites que deben conocerse
- El checkout local es una simulación para desarrollo, controlada por `ARG_GAMES_DEMO_CHECKOUT_ENABLED`. En producción debe estar en `false` (valor predeterminado cuando `DJANGO_DEBUG=false`): no existe todavía integración real de Mercado Pago ni confirmación por webhook.
- La compra requiere una build ZIP subida y aprobada; la descarga está protegida y solo está disponible para cuentas con licencia. La cuarentena no sustituye un análisis antimalware.
- El juego de demostración no incluye una build descargable: hay que subir y aprobar un ZIP desde una cuenta desarrolladora para habilitar compras y descargas.
- El correo usa consola en desarrollo; configurar SMTP y `ARG_GAMES_SUPPORT_EMAIL` para enviar soporte.
- Para publicar en internet aún se requiere: proveedor de pagos y webhooks reales, almacenamiento de archivos externo, escaneo antimalware, HTTPS, DNS y un servidor WSGI o ASGI.
- Ejecutá `python manage.py check` y `python manage.py test` antes de cada despliegue.

Ver también `docs/FRONTEND_DJANGO_INTEGRATION.md` y `docs/ARG_GAMES_DESIGN_SYSTEM.md`.
