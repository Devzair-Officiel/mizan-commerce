"""Suppression de la boutique depuis les Paramètres : état, demande, annulation."""

from __future__ import annotations

import unicodedata
from datetime import datetime
from typing import Any
from uuid import UUID

from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView

from apps.accounts.responses import login_locked_response
from apps.accounts.serializers import PasswordConfirmationSerializer
from apps.accounts.services import LoginLocked
from apps.core.permissions import IsShopOwner, get_member, get_shop
from apps.subscriptions.stripe_closure import (
    ClosureRefused,
    ClosureUnavailable,
    period_to_waive,
)

from .deletion_guard import active_deletion
from .models import DataRequest, Shop, ShopMember
from .shop_deletion import (
    GRACE_PERIOD,
    DeletionDisabled,
    DeletionInProgress,
    WaiverRequired,
    cancel_shop_deletion,
    is_enabled,
    request_shop_deletion,
    stopped_at,
)
from .throttles import ShopDeletionRateThrottle


class ShopDeletionSerializer(serializers.ModelSerializer):
    """Vu de tous les membres : ni demandeur, ni code interne."""

    subscription_stopped = serializers.SerializerMethodField()
    overdue = serializers.SerializerMethodField()

    class Meta:
        model = DataRequest
        fields = ('status', 'created_at', 'due_at', 'overdue', 'subscription_stopped')
        read_only_fields = fields

    def get_subscription_stopped(self, request: DataRequest) -> bool:
        return stopped_at(request) is not None

    def get_overdue(self, request: DataRequest) -> bool:
        """Échue mais reportée : la suppression peut avoir lieu à tout moment."""
        return request.due_at <= timezone.now()


class ShopDeletionRequestSerializer(PasswordConfirmationSerializer):
    """Nom exact, renonciation à la date affichée, mot de passe."""

    shop_name = serializers.CharField(max_length=200)
    waived_until = serializers.DateTimeField(allow_null=True, default=None)

    def validate_shop_name(self, value: str) -> str:
        if _plain(value) != _plain(self.context['shop'].name):
            raise serializers.ValidationError(
                'Ce nom ne correspond pas à celui de la boutique.', code='name_mismatch'
            )
        return value


def _plain(name: str) -> str:
    """Casse, espaces et forme Unicode ignorés : la saisie se fait au clavier d'un
    téléphone."""
    return ' '.join(unicodedata.normalize('NFKC', name).casefold().split())


class ShopDeletionView(APIView):
    """GET : état, pour tous les membres (bandeau). POST : demande du propriétaire,
    nom de la boutique et mot de passe redemandés."""

    def get_permissions(self) -> list[Any]:
        if self.request.method == 'POST':
            return [IsAuthenticated(), IsShopOwner()]
        return [IsAuthenticated()]

    def get_throttles(self) -> list[BaseThrottle]:
        if self.request.method == 'POST':
            return [ShopDeletionRateThrottle()]
        return super().get_throttles()

    def get(self, request: Request) -> Response:
        member = get_member(request.user)
        active = active_deletion(member.shop_id)
        owner = member.role == ShopMember.ROLE_OWNER
        return Response(
            {
                'enabled': is_enabled(),
                'deletion': ShopDeletionSerializer(active).data if active else None,
                'subscription': (
                    _subscription_state(member.shop_id)
                    if owner and active is None
                    else None
                ),
            }
        )

    def post(self, request: Request) -> Response:
        if not is_enabled():
            return _refusal('deletion_disabled')
        shop = get_shop(request.user)
        form = ShopDeletionRequestSerializer(
            data=request.data, context={'request': request, 'shop': shop}
        )
        try:
            form.is_valid(raise_exception=True)
        except LoginLocked as locked:
            return login_locked_response(locked)
        return self._create(request, shop, form.validated_data['waived_until'])

    def _create(
        self, request: Request, shop: Shop, waived_until: datetime | None
    ) -> Response:
        try:
            created = request_shop_deletion(
                shop.pk, request.user, waived_until=waived_until
            )
        except DeletionDisabled:
            return _refusal('deletion_disabled')
        except DeletionInProgress:
            return _refusal('deletion_in_progress')
        except ClosureRefused:
            return _refusal('subscription_active')
        except WaiverRequired as exc:
            return _refusal('waiver_required', paid_until=exc.paid_until)
        except ClosureUnavailable:
            return _refusal('payment_unavailable', status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(
            {'deletion': ShopDeletionSerializer(created).data},
            status=status.HTTP_201_CREATED,
        )


class ShopDeletionCancelView(APIView):
    """Propriétaire seul, sans mot de passe : l'annulation ne détruit rien."""

    permission_classes = (IsAuthenticated, IsShopOwner)

    def post(self, request: Request) -> Response:
        cancelled = cancel_shop_deletion(get_shop(request.user).pk, request.user)
        if cancelled is None:
            return _refusal('nothing_to_cancel')
        return Response(
            {'subscription_stopped': cancelled.subscription_stopped_at is not None}
        )


REFUSALS = {
    'deletion_disabled': "La suppression n'est pas encore ouverte ici.",
    'deletion_in_progress': 'Une suppression est déjà programmée.',
    'subscription_active': "Résiliez d'abord votre abonnement.",
    'waiver_required': 'Du temps déjà payé serait perdu : votre accord est requis.',
    'payment_unavailable': 'Le service de paiement ne répond pas.',
    'nothing_to_cancel': 'Aucune suppression ne peut plus être annulée.',
}


def _refusal(
    code: str, http_status: int = status.HTTP_409_CONFLICT, **extra: Any
) -> Response:
    return Response(
        {'detail': REFUSALS[code], 'code': code, **extra}, status=http_status
    )


def _subscription_state(shop_id: UUID) -> dict[str, Any]:
    """Ce qui bloque la demande, ou le temps payé auquel elle ferait renoncer."""
    try:
        paid_until = period_to_waive(shop_id, timezone.now() + GRACE_PERIOD)
    except ClosureRefused:
        return {'blocked': True, 'paid_until': None}
    return {'blocked': False, 'paid_until': paid_until}
