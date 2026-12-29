"""« Télécharger mes données » : demande, suivi et téléchargement de l'archive."""

from __future__ import annotations

from uuid import UUID

from django.http import Http404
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
from apps.core.permissions import IsShopOwner, get_shop

from .data_requests import (
    ArchiveNotFound,
    ExportInProgress,
    StorageUnavailable,
    archive_url,
    latest_export,
    request_export,
)
from .models import DataRequest
from .throttles import DataExportRateThrottle


class DataExportSerializer(serializers.ModelSerializer):
    """Ni clé du bucket, ni identifiant de boutique ou de compte."""

    status = serializers.SerializerMethodField()

    class Meta:
        model = DataRequest
        fields = (
            'id',
            'status',
            'error_code',
            'created_at',
            'finished_at',
            'expires_at',
            'size_bytes',
            'file_count',
            'missing_files',
        )
        read_only_fields = fields

    def get_status(self, request: DataRequest) -> str:
        """« Expirée » dès l'échéance, sans attendre le balayage."""
        ready = request.status == DataRequest.Status.COMPLETED
        if ready and request.expires_at <= timezone.now():
            return DataRequest.Status.EXPIRED
        return request.status


class DataExportView(APIView):
    """GET : dernière demande du propriétaire connecté. POST : nouvelle demande,
    mot de passe redemandé."""

    permission_classes = (IsAuthenticated, IsShopOwner)

    def get_throttles(self) -> list[BaseThrottle]:
        if self.request.method == 'POST':
            return [DataExportRateThrottle()]
        return super().get_throttles()

    def get(self, request: Request) -> Response:
        latest = latest_export(get_shop(request.user).pk, request.user)
        return Response(
            {'request': DataExportSerializer(latest).data if latest else None}
        )

    def post(self, request: Request) -> Response:
        password = PasswordConfirmationSerializer(
            data=request.data, context={'request': request}
        )
        try:
            password.is_valid(raise_exception=True)
        except LoginLocked as locked:
            return login_locked_response(locked)
        try:
            created = request_export(get_shop(request.user).pk, request.user)
        except ExportInProgress:
            return Response(
                {
                    'detail': 'Un export est déjà en cours.',
                    'code': 'export_in_progress',
                },
                status=status.HTTP_409_CONFLICT,
            )
        except StorageUnavailable:
            return Response(
                {
                    'detail': 'Export indisponible pour le moment.',
                    'code': 'storage_unavailable',
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {'request': DataExportSerializer(created).data},
            status=status.HTTP_202_ACCEPTED,
        )


class DataExportDownloadView(APIView):
    """Lien signé de quelques minutes, créé au clic. Archive d'un autre, expirée ou
    inconnue, membre non propriétaire : 404 dans tous les cas."""

    permission_classes = (IsAuthenticated,)

    def post(self, request: Request, pk: UUID) -> Response:
        try:
            url = archive_url(get_shop(request.user).pk, request.user, pk)
        except ArchiveNotFound:
            raise Http404 from None
        return Response({'url': url}, headers={'Cache-Control': 'no-store'})
