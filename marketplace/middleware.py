from django.utils.cache import patch_cache_control

from .models import Identity

COOKIE = 'tga_key'
MAX_AGE = 60 * 60 * 24 * 365 * 10  # 10 años


class IdentityMiddleware:
    """Lee la llave de la cookie y la deja en request.identity (o None)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        key = request.COOKIES.get(COOKIE)
        request.identity = Identity.objects.filter(key=key).first() if key else None
        request._set_key = None
        request._forget_key = False
        response = self.get_response(request)
        if request._forget_key:
            response.delete_cookie(COOKIE)
        else:
            # Se renueva en cada visita (ventana deslizante de 10 años) y no solo al crearla.
            key = request._set_key or (request.identity.key if request.identity else None)
            if key:
                response.set_cookie(COOKIE, key, max_age=MAX_AGE, samesite='Lax', httponly=True,
                                    secure=request.is_secure())
                patch_cache_control(response, private=True)   # las páginas que llevan la llave no se cachean en común
        return response


def ensure_identity(request, name=''):
    """Crea la identidad (y su cookie) la primera vez; completa el nombre si falta."""
    ident = request.identity
    if ident is None:
        ident = request.identity = Identity.objects.create(name=name)
        request._set_key = ident.key
    elif name and not ident.has_profile:
        ident.name = name
        ident.save(update_fields=['name'])
    return ident

def use_key(request, identity):
    request.identity = identity
    request._set_key = identity.key


