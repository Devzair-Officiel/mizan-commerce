"""Lien de partage d'une facture ou d'un devis émis (lot 11).

Commerçant : `GET` nombre de liens actifs, `POST` création (201), `POST
revoke/` désactivation. Seule la création dépend de la formule (`check_plan`) :
une boutique repassée en Découverte voit et coupe encore ses liens.
Public : `GET`/`HEAD` du PDF par jeton, sans authentification ; toute
impossibilité donne la même 404.
"""

from __future__ import annotations

from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import get_shop
from apps.invoices.views import HasInvoicesModule

from . import document_link as service
from .document_email import check_plan
from .document_email_serializers import DocumentRefSerializer
from .document_email_views import document_ref
from .document_link_serializers import (
    DocumentLinkCountSerializer,
    DocumentLinkCreatedSerializer,
    DocumentLinkRevokedSerializer,
)
from .throttles import DocumentLinkRateThrottle, PublicDocumentRateThrottle

PERMISSIONS = (IsAuthenticated, HasInvoicesModule)
NOT_FOUND = {'detail': 'Document introuvable.'}
# Ni cache, ni indexation, ni adresse transmise par un lien du PDF.
PRIVATE_HEADERS = {
    'Cache-Control': 'private, no-store',
    'X-Robots-Tag': 'noindex, nofollow',
    'Referrer-Policy': 'no-referrer',
    'X-Content-Type-Options': 'nosniff',
}


def refusal(error: service.DocumentLinkError) -> Response:
    body = {'detail': service.ERRORS[error.code], 'code': error.code}
    return Response(body, status=status.HTTP_409_CONFLICT)


def document_body(request: Request) -> tuple[str, object]:
    payload = DocumentRefSerializer(data=request.data)
    payload.is_valid(raise_exception=True)
    return payload.validated_data['document_kind'], payload.validated_data[
        'document_id'
    ]


class DocumentLinkListCreateView(APIView):
    """GET — nombre de liens actifs d'un document. POST — nouveau lien (201)."""

    permission_classes = PERMISSIONS

    def get_throttles(self) -> list:
        throttles = super().get_throttles()
        if self.request.method == 'POST':
            throttles.append(DocumentLinkRateThrottle())
        return throttles

    def get(self, request: Request) -> Response:
        shop = get_shop(request.user)
        kind, document_id = document_ref(request)
        count = service.active_count(shop, kind, document_id)
        return Response(DocumentLinkCountSerializer({'active_count': count}).data)

    def post(self, request: Request) -> Response:
        shop = get_shop(request.user)
        kind, document_id = document_body(request)
        check_plan(shop, kind, writing=True)
        try:
            link = service.create_link(shop, request.user, kind, document_id)
        except service.DocumentLinkError as error:
            return refusal(error)
        data = DocumentLinkCreatedSerializer(link).data
        return Response(data, status=status.HTTP_201_CREATED)


class DocumentLinkRevokeView(APIView):
    """POST — désactive tous les liens actifs d'un document, quelle que soit
    la formule."""

    permission_classes = PERMISSIONS

    def post(self, request: Request) -> Response:
        shop = get_shop(request.user)
        kind, document_id = document_body(request)
        revoked = service.revoke_links(shop, request.user, kind, document_id)
        return Response(DocumentLinkRevokedSerializer({'revoked': revoked}).data)


class PublicDocumentPdfView(APIView):
    """GET, HEAD — PDF d'un lien valide, sans session ni cookie."""

    authentication_classes = ()
    permission_classes = (AllowAny,)
    renderer_classes = (JSONRenderer,)
    http_method_names = ['get', 'head']

    def get_throttles(self) -> list:
        return [*super().get_throttles(), PublicDocumentRateThrottle()]

    def get(self, request: Request, token: str) -> HttpResponse | Response:
        attachment = service.shared_pdf(token)
        if attachment is None:
            return Response(
                NOT_FOUND, status=status.HTTP_404_NOT_FOUND, headers=PRIVATE_HEADERS
            )
        response = HttpResponse(
            attachment.pdf, content_type='application/pdf', headers=PRIVATE_HEADERS
        )
        response['Content-Disposition'] = f'inline; filename="{attachment.filename}"'
        return response
