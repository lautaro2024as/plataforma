from administrador.models import ConsultaSoporte, PerfilUsuario
from .authz import get_admin_especial, is_admin_especial, is_dios


def account_roles(request):
    admin = get_admin_especial(request.user)
    profile = None
    if getattr(request.user, "is_authenticated", False):
        try:
            profile = request.user.perfilusuario
        except PerfilUsuario.DoesNotExist:
            profile = None
    god = is_dios(request.user)
    return {
        "perfil": profile,
        "es_dios": god,
        "is_dios": god,
        "is_admin_especial": is_admin_especial(request.user),
        "admin_permissions": admin,
        "consultas_no_leidas": (
            ConsultaSoporte.objects.filter(leida=False).count() if god else 0
        ),
    }
