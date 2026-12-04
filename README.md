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

## Funciones conectadas
- Catálogo y detalle desde la base de datos.
- Registro e inicio de sesión con perfiles de jugador o desarrollador; roles administrativos protegidos en el servidor.
- Carrito persistente, historial de pedidos y biblioteca de claves.
- Publicación de builds ZIP en cuarentena hasta su aprobación.
- Paneles de desarrollador, administración, consola Modo Dios y formulario de soporte.
- Formularios POST protegidos con CSRF y control de permisos en las vistas.

## Límites que deben conocerse
- El checkout local es una simulación para desarrollo, controlada por `ARG_GAMES_DEMO_CHECKOUT_ENABLED`. En producción debe estar en `false` (valor predeterminado cuando `DJANGO_DEBUG=false`): no existe todavía integración real de Mercado Pago ni confirmación por webhook.
- La revisión en cuarentena no sustituye un análisis antimalware. No habilites descargas públicas de ejecutables hasta implementar escaneo y descarga autorizada.
- El correo usa consola en desarrollo; configurar SMTP y `ARG_GAMES_SUPPORT_EMAIL` para enviar soporte.
- Para producción faltan proveedor de pagos/webhooks, almacenamiento y descargas seguras, HTTPS, secretos, base de datos de producción, correo y análisis antimalware.
- La integración se incorporó en una rama separada y no fue posible ejecutar las pruebas Django en este entorno sin instalar dependencias. Ejecutá `python manage.py check` y `python manage.py test` localmente después de instalar requirements.

Ver también `docs/FRONTEND_DJANGO_INTEGRATION.md` y `docs/ARG_GAMES_DESIGN_SYSTEM.md`.
