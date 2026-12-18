"""Endpoints de la facture libre (URS-110) : brouillons, vérification, émission."""

from dataclasses import asdict

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import get_shop

from . import drafts
from .compliance import ComplianceIssue, check_invoice
from .draft_preview import preview_invoice
from .models import Invoice
from .onboarding import invoice_onboarding
from .serializers import (
    DraftInvoiceSerializer,
    DraftInvoiceUpdateSerializer,
    InvoiceIssueDraftSerializer,
    InvoiceSerializer,
)
from .throttles import DocumentPreviewRateThrottle
from .views import HasInvoicesModule, HasInvoicesPlan

PERMISSIONS = (IsAuthenticated, HasInvoicesPlan, HasInvoicesModule)
NOT_DRAFT = {
    'detail': 'Cette facture est émise : elle ne se modifie ni ne se supprime.',
    'code': 'not_draft',
}
STALE_DRAFT = {
    'detail': 'Ce brouillon a été modifié ailleurs : rechargez-le.',
    'code': 'draft_conflict',
}


def shop_invoice(request, pk) -> Invoice:
    """Facture de la boutique du membre courant ; 404 pour toute autre boutique."""
    invoice = (
        Invoice.objects.filter(pk=pk, shop=get_shop(request.user))
        .select_related('shop', 'customer')
        .first()
    )
    if invoice is None:
        raise NotFound('Facture introuvable.')
    return invoice


def compliance_issues(issues: list[ComplianceIssue]) -> list[dict[str, str]]:
    return [asdict(issue) for issue in issues]


def compliance_response(exc: drafts.ComplianceError, detail: str) -> Response:
    """Refus de conformité d'un document (facture, devis, avoir) : 400 si un point
    bloque, 409 si des recommandations restent à accepter."""
    return Response(
        {
            'detail': detail,
            'code': 'compliance_blocking' if exc.blocking else 'compliance_warnings',
            'issues': compliance_issues(exc.issues),
        },
        status=(
            status.HTTP_400_BAD_REQUEST if exc.blocking else status.HTTP_409_CONFLICT
        ),
    )


class DraftInvoiceCreateView(APIView):
    """POST — crée un brouillon, sans numéro ni date d'émission."""

    permission_classes = PERMISSIONS

    def post(self, request) -> Response:
        payload = DraftInvoiceSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        invoice = drafts.create_draft_invoice(
            get_shop(request.user), payload.validated_data
        )
        return Response(InvoiceSerializer(invoice).data, status=status.HTTP_201_CREATED)


class DraftInvoiceView(APIView):
    """PATCH — enregistre un brouillon (concurrence optimiste). DELETE — le supprime."""

    permission_classes = PERMISSIONS

    def patch(self, request, pk) -> Response:
        invoice = shop_invoice(request, pk)
        # Champs tous facultatifs (PATCH partiel), sauf `updated_at`.
        payload = DraftInvoiceUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        expected = data.pop('updated_at')
        try:
            invoice = drafts.update_draft_invoice(invoice, data, expected)
        except drafts.DraftConflictError:
            return Response(STALE_DRAFT, status=status.HTTP_409_CONFLICT)
        except drafts.NotDraftError:
            return Response(NOT_DRAFT, status=status.HTTP_409_CONFLICT)
        return Response(InvoiceSerializer(invoice).data)

    def delete(self, request, pk) -> Response:
        invoice = shop_invoice(request, pk)
        try:
            drafts.delete_draft_invoice(invoice, request.user)
        except drafts.NotDraftError:
            return Response(NOT_DRAFT, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvoiceComplianceView(APIView):
    """GET — points bloquants et recommandés, sans rien écrire."""

    permission_classes = PERMISSIONS

    def get(self, request, pk) -> Response:
        invoice = shop_invoice(request, pk)
        if invoice.status != Invoice.STATUS_DRAFT:
            return Response(NOT_DRAFT, status=status.HTTP_409_CONFLICT)
        return Response({'issues': compliance_issues(check_invoice(invoice))})


def preview_response(pages: dict) -> Response:
    """Pages d'aperçu d'un brouillon : propres au membre, jamais mises en cache."""
    response = Response(pages)
    response['Cache-Control'] = 'private, no-store'
    return response


class PreviewThrottled:
    """Aperçu limité par utilisateur, en plus du débit général."""

    def get_throttles(self) -> list:
        return [*super().get_throttles(), DocumentPreviewRateThrottle()]


class InvoicePreviewView(PreviewThrottled, APIView):
    """GET — aperçu du PDF d'émission d'un brouillon, sans numéro ni écriture."""

    permission_classes = PERMISSIONS

    def get(self, request, pk) -> Response:
        invoice = shop_invoice(request, pk)
        try:
            pages = preview_invoice(invoice, request.user.language)
        except drafts.NotDraftError:
            return Response(NOT_DRAFT, status=status.HTTP_409_CONFLICT)
        return preview_response(pages)


class InvoiceIssueDraftView(APIView):
    """POST — émet un brouillon : numéro, date et instantanés figés."""

    permission_classes = PERMISSIONS

    def post(self, request, pk) -> Response:
        invoice = shop_invoice(request, pk)
        payload = InvoiceIssueDraftSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            invoice = drafts.issue_invoice(
                invoice,
                request.user,
                acknowledged_warnings=payload.validated_data.get(
                    'acknowledged_warnings', []
                ),
                language=request.user.language,
            )
        except drafts.NotDraftError:
            return Response(NOT_DRAFT, status=status.HTTP_409_CONFLICT)
        except drafts.ComplianceError as exc:
            return compliance_response(exc, 'Vérifiez la facture avant de l’émettre.')
        return Response(InvoiceSerializer(invoice).data)


class InvoiceOnboardingView(APIView):
    """GET — carte de première facture : facture émise, informations à compléter."""

    permission_classes = PERMISSIONS

    def get(self, request) -> Response:
        return Response(invoice_onboarding(get_shop(request.user)))


class LineSuggestionsView(APIView):
    """GET ?q= — catalogue puis lignes déjà facturées de la boutique."""

    permission_classes = PERMISSIONS

    def get(self, request) -> Response:
        query = request.query_params.get('q', '')[:100]
        return Response(drafts.line_suggestions(get_shop(request.user), query))
