"""Entrées et sorties de `/api/document-links/` (lot 11)."""

from __future__ import annotations

from rest_framework import serializers


class DocumentLinkCreatedSerializer(serializers.Serializer):
    """Lien créé : l'adresse (jeton compris) n'est rendue qu'ici, une fois.
    `phone` : numéro de l'acheteur en E.164, vide s'il est inconnu."""

    url = serializers.URLField(read_only=True)
    expires_at = serializers.DateTimeField(read_only=True)
    message = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)


class DocumentLinkCountSerializer(serializers.Serializer):
    active_count = serializers.IntegerField(read_only=True)


class DocumentLinkRevokedSerializer(serializers.Serializer):
    revoked = serializers.IntegerField(read_only=True)
