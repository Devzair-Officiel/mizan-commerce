"""Réponses HTTP communes aux contrôles de mot de passe."""

from rest_framework import status
from rest_framework.response import Response

from .services import LoginLocked

# Même message que le compte existe ou non : le blocage porte sur ce qui a été saisi.
LOGIN_LOCKED_DETAIL = 'Trop de tentatives, réessayez dans quelques minutes.'


def login_locked_response(locked: LoginLocked) -> Response:
    """429 d'un couple (compte, adresse) bloqué par axes, avec le délai restant."""
    return Response(
        {
            'detail': LOGIN_LOCKED_DETAIL,
            'code': 'too_many_attempts',
            'retry_after': locked.retry_after,
        },
        status=status.HTTP_429_TOO_MANY_REQUESTS,
        headers={'Retry-After': str(locked.retry_after)},
    )
