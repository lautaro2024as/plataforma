# Integración del frontend Stitch con Django

## Pantallas integradas
- Acceso y registro: login por correo y contraseña; alta de jugador o desarrollador. Los roles de administración y Modo Dios no se pueden autoseleccionar desde el navegador.
- Tienda: catálogo obtenido de `Juego`, con búsqueda, filtros y orden.
- Detalle de juego: datos reales del catálogo y formulario POST para añadir al carrito.
- Carrito: persistencia en `CarritoItem`, eliminación y checkout local de demostración.
- Biblioteca: claves digitales de `LicenciaCompra` pertenecientes a la sesión autenticada.
- Desarrollador: estadísticas, publicación de ZIP en cuarentena y actualización de precio.
- Administración: moderación de usuarios y revisión/retirada de juegos con permisos del servidor.
- Consola Modo Dios: gestión de administradores y permisos, claves de cortesía y métricas.
- Soporte: formulario conectado al backend de correo configurado.

## Límites de producción
1. **Pagos reales:** no se integró Mercado Pago ni ninguna pasarela. El checkout de desarrollo está bloqueado cuando `DEBUG=False`.
2. **Builds:** los ZIP se almacenan y quedan en cuarentena. No se habilitan descargas públicas; hace falta autorización por licencia y almacenamiento privado.
3. **Antimalware:** la cuarentena es una revisión manual, no un escáner automático.
4. **Correo:** el backend local de consola imprime los correos en terminal. Configurá SMTP y `ARG_GAMES_SUPPORT_EMAIL` para envío real.
5. **Roles:** Modo Dios depende de `DiosCuenta` en base de datos. Admin depende de `AdministradorEspecial` y sus permisos. Ningún rol privilegiado se asigna desde el formulario público.
6. **Funciones no incluidas:** reseñas, chat comunitario y sincronización en nube no se muestran como implementadas porque el modelo actual no las soporta.

## Archivos principales
- `templates/plataforma/`: pantallas del marketplace.
- `templates/dios/dashboard.html`: consola maestra.
- `static/js/arg-games-new.js`: interacción de interfaz, filtros y utilidades.
- `administrador/frontend_views.py`, `desarrollador/frontend_views.py`, `dios/frontend_views.py`: vistas de enlace a los modelos Django.
