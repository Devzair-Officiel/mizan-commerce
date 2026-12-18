"""Endpoints des brouillons de devis (URS-111) : création, enregistrement,
suppression, vérification et envoi. Suggestions de lignes : celles des factures
(`/api/invoices/line-suggestions/`)."""

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import get_shop
from apps.invoices.draft_views import (
    STALE_DRAFT,
    PreviewThrottled,
    compliance_issues,
    compliance_response,
    preview_response,
)
from apps.invoices.drafts import ComplianceError, DraftConflictError
from apps.invoices.views import HasInvoicesModule
from apps.subscriptions.permissions import HasPlanForFeature

from . import services
from .compliance import check_quote
from .models import Quote
from .preview import preview_quote
from .serializers import (
    DraftQuoteSerializer,
    DraftQuoteUpdateSerializer,
    QuoteSendSerializer,
    QuoteSerializer,
)

# Lecture libre (devis existants consultables en Découverte), écriture dès Solo.
HasQuotesPlan = HasPlanForFeature.for_feature('quotes', writes_only=True)
PERMISSIONS = (IsAuthenticated, HasQuotesPlan, HasInvoicesModule)

NOT_DRAFT = {
    'detail': 'Ce devis est envoyé : il ne se modifie ni ne se supprime.',
    'code': 'not_draft',
}


def shop_quote(request: Request, pk: object) -> Quote:
    """Devis de la boutique du membre courant ; 404 pour toute autre boutique."""
    quote = (
        Quote.objects.filter(pk=pk, shop=get_shop(request.user))
        .select_related('shop', 'customer', 'invoice')
        .first()
    )
    if quote is None:
        raise NotFound('Devis introuvable.')
    return quote


class DraftQuoteCreateView(APIView):
    """POST — crée un brouillon, sans numéro ni date d'envoi."""

    permission_classes = PERMISSIONS

    def post(self, request: Request) -> Response:
        payload = DraftQuoteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        quote = services.create_draft_quote(
            get_shop(request.user), payload.validated_data
        )
        return Response(QuoteSerializer(quote).data, status=status.HTTP_201_CREATED)


class DraftQuoteView(APIView):
    """PATCH — enregistre un brouillon (concurrence optimiste). DELETE — le supprime."""

    permission_classes = PERMISSIONS

    def patch(self, request: Request, pk: object) -> Response:
        quote = shop_quote(request, pk)
        # Champs tous facultatifs (PATCH partiel), sauf `updated_at`.
        payload = DraftQuoteUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        expected = data.pop('updated_at')
        try:
            quote = services.update_draft_quote(quote, data, expected)
        except DraftConflictError:
            return Response(STALE_DRAFT, status=status.HTTP_409_CONFLICT)
        except services.QuoteStateError:
            return Response(NOT_DRAFT, status=status.HTTP_409_CONFLICT)
        return Response(QuoteSerializer(quote).data)

    def delete(self, request: Request, pk: object) -> Response:
        quote = shop_quote(request, pk)
        try:
            services.delete_draft_quote(quote)
        except services.QuoteStateError:
            return Response(NOT_DRAFT, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


class QuoteComplianceView(APIView):
    """GET — points bloquants et recommandés, sans rien écrire."""

    permission_classes = PERMISSIONS

    def get(self, request: Request, pk: object) -> Response:
        quote = shop_quote(request, pk)
        if quote.status != Quote.STATUS_DRAFT:
            return Response(NOT_DRAFT, status=status.HTTP_409_CONFLICT)
        return Response({'issues': compliance_issues(check_quote(quote))})


class QuotePreviewView(PreviewThrottled, APIView):
    """GET — aperçu du PDF d'envoi d'un brouillon, sans numéro ni écriture."""

    permission_classes = PERMISSIONS

    def get(self, request: Request, pk: object) -> Response:
        quote = shop_quote(request, pk)
        try:
            pages = preview_quote(quote, request.user.language)
        except services.QuoteStateError:
            return Response(NOT_DRAFT, status=status.HTTP_409_CONFLICT)
        return preview_response(pages)


class QuoteSendView(APIView):
    """POST — envoie un brouillon : numéro, validité et instantanés figés."""

    permission_classes = PERMISSIONS

    def post(self, request: Request, pk: object) -> Response:
        quote = shop_quote(request, pk)
        payload = QuoteSendSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            quote = services.send_quote(
                quote,
                request.user,
                acknowledged_warnings=payload.validated_data.get(
                    'acknowledged_warnings', []
                ),
                language=request.user.language,
            )
        except services.QuoteStateError:
            return Response(NOT_DRAFT, status=status.HTTP_409_CONFLICT)
        except ComplianceError as exc:
            return compliance_response(exc, 'Vérifiez le devis avant de l’envoyer.')
        return Response(QuoteSerializer(quote).data)
