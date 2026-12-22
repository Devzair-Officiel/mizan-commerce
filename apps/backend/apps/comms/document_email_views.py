"""Envoi d'une facture ou d'un devis par e-mail depuis Mizan (lot 10).

`GET prepare/` : valeurs proposées et quotas ; `GET` : historique d'un
document ; `POST` : met l'envoi en file (202), `Idempotency-Key` facultatif.
Formule vérifiée par le service selon le type de document.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import get_shop
from apps.invoices.credit_note_views import INVALID_KEY, idempotency_key
from apps.invoices.views import HasInvoicesModule

from . import document_email as service
from .document_email_serializers import (
    DocumentEmailCreateSerializer,
    DocumentEmailSerializer,
    DocumentRefSerializer,
)
from .throttles import DocumentEmailRateThrottle

PERMISSIONS = (IsAuthenticated, HasInvoicesModule)
CONFLICTS = ('not_issued', 'customer_erased', 'idempotency_key_reused')


def refusal(error: service.DocumentEmailError) -> Response:
    """409 (état, clé réutilisée) ou 429 (quotas, avec `limit` et `resets_at`)."""
    body: dict[str, object] = {'detail': service.ERRORS[error.code], 'code': error.code}
    if error.code in CONFLICTS:
        return Response(body, status=status.HTTP_409_CONFLICT)
    body.update(limit=error.limit, resets_at=error.resets_at)
    return Response(body, status=status.HTTP_429_TOO_MANY_REQUESTS)


def document_ref(request: Request) -> tuple[str, object]:
    params = DocumentRefSerializer(data=request.query_params)
    params.is_valid(raise_exception=True)
    return params.validated_data['document_kind'], params.validated_data['document_id']


class DocumentEmailPrepareView(APIView):
    """GET — destinataire, Reply-To, objet et message proposés ; quotas."""

    permission_classes = PERMISSIONS

    def get(self, request: Request) -> Response:
        shop = get_shop(request.user)
        kind, document_id = document_ref(request)
        service.check_plan(shop, kind, writing=False)
        try:
            data = service.prepare(shop, request.user, kind, document_id)
        except service.DocumentEmailError as error:
            return refusal(error)
        return Response(data)


class DocumentEmailListCreateView(APIView):
    """GET — historique des envois d'un document. POST — envoi (202)."""

    permission_classes = PERMISSIONS

    def get_throttles(self) -> list:
        throttles = super().get_throttles()
        if self.request.method == 'POST':
            throttles.append(DocumentEmailRateThrottle())
        return throttles

    def get(self, request: Request) -> Response:
        shop = get_shop(request.user)
        kind, document_id = document_ref(request)
        service.check_plan(shop, kind, writing=False)
        emails = service.history(shop, kind, document_id)
        return Response(DocumentEmailSerializer(emails, many=True).data)

    def post(self, request: Request) -> Response:
        shop = get_shop(request.user)
        try:
            key = idempotency_key(request)
        except ValueError:
            return Response(INVALID_KEY, status=status.HTTP_400_BAD_REQUEST)
        payload = DocumentEmailCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        service.check_plan(shop, data['document_kind'], writing=True)
        email_request: service.EmailRequest = {
            'document_kind': data['document_kind'],
            'document_id': data['document_id'],
            'to': data['to'],
            'reply_to': data.get('reply_to') or request.user.email,
            'subject': data['subject'],
            'message': data['message'],
            'copy_to_self': data['copy_to_self'],
        }
        try:
            email = service.queue_email(shop, request.user, email_request, key)
        except service.DocumentEmailError as error:
            return refusal(error)
        data = DocumentEmailSerializer(email).data
        return Response(data, status=status.HTTP_202_ACCEPTED)
