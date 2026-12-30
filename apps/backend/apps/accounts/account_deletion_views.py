"""Suppression de son propre compte (« Mon profil ») : état, demande, annulation.

Seules routes ouvertes à un membre dont l'accès est suspendu : JWT standard au lieu
de `ShopMemberJWTAuthentication`. Le compte visé est toujours `request.user` ; rien
dans l'URL ni dans le corps n'en désigne un autre.
"""

from __future__ import annotations

from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.shops.models import DataRequest
from apps.shops.shop_deletion import DeletionDisabled, DeletionInProgress, is_enabled
from apps.shops.throttles import ShopDeletionRateThrottle

from .account_deletion import (
    AccountDeletionBlocked,
    active_account_deletion,
    blocked_reason,
    cancel_account_deletion,
    request_account_deletion,
)
from .responses import login_locked_response
from .serializers import PasswordConfirmationSerializer
from .services import LoginLocked

REFUSALS = {
    'deletion_disabled': "La suppression n'est pas encore ouverte ici.",
    'deletion_in_progress': 'La suppression de votre compte est déjà programmée.',
    'owner_account': 'Propriétaire : supprimez votre boutique depuis les Paramètres.',
    'staff_account': "Ce compte a des droits d'administration : écrivez au support.",
    'no_shop': "Ce compte n'est rattaché à aucune boutique : écrivez au support.",
    'nothing_to_cancel': 'Aucune suppression ne peut plus être annulée.',
}


class AccountDeletionSerializer(serializers.ModelSerializer):
    """Ni code interne ni boutique."""

    overdue = serializers.SerializerMethodField()

    class Meta:
        model = DataRequest
        fields = ('status', 'created_at', 'due_at', 'overdue')
        read_only_fields = fields

    def get_overdue(self, request: DataRequest) -> bool:
        """Échue mais reportée : la suppression peut avoir lieu à tout moment."""
        return request.due_at <= timezone.now()


class AccountDeletionView(APIView):
    """GET : état. POST : demande, mot de passe redemandé."""

    authentication_classes = (JWTAuthentication,)
    permission_classes = (IsAuthenticated,)

    def get_throttles(self) -> list[BaseThrottle]:
        if self.request.method == 'POST':
            return [ShopDeletionRateThrottle()]
        return super().get_throttles()

    def get(self, request: Request) -> Response:
        active = active_account_deletion(request.user)
        return Response(
            {
                'enabled': is_enabled(),
                'blocked': blocked_reason(request.user) or None,
                'deletion': AccountDeletionSerializer(active).data if active else None,
            }
        )

    def post(self, request: Request) -> Response:
        if not is_enabled():
            return _refusal('deletion_disabled')
        form = PasswordConfirmationSerializer(
            data=request.data, context={'request': request}
        )
        try:
            form.is_valid(raise_exception=True)
        except LoginLocked as locked:
            return login_locked_response(locked)
        try:
            created = request_account_deletion(request.user)
        except DeletionDisabled:
            return _refusal('deletion_disabled')
        except AccountDeletionBlocked as exc:
            return _refusal(exc.code)
        except DeletionInProgress:
            return _refusal('deletion_in_progress')
        return Response(
            {'deletion': AccountDeletionSerializer(created).data},
            status=status.HTTP_201_CREATED,
        )


class AccountDeletionCancelView(APIView):
    """Sans mot de passe : l'annulation ne détruit rien."""

    authentication_classes = (JWTAuthentication,)
    permission_classes = (IsAuthenticated,)

    def post(self, request: Request) -> Response:
        if cancel_account_deletion(request.user) is None:
            return _refusal('nothing_to_cancel')
        return Response({'deletion': None})


def _refusal(code: str) -> Response:
    return Response(
        {'detail': REFUSALS[code], 'code': code}, status=status.HTTP_409_CONFLICT
    )
