"""Entrées et sorties de `/api/document-emails/` (lot 10)."""

from __future__ import annotations

from rest_framework import serializers

from .models import DocumentEmail

MAX_MESSAGE_LENGTH = 5000


def no_line_break(value: str) -> str:
    """Un saut de ligne dans un en-tête ajouterait des en-têtes (injection)."""
    if '\r' in value or '\n' in value or '\x00' in value:
        raise serializers.ValidationError('Saut de ligne interdit.')
    return value


class DocumentRefSerializer(serializers.Serializer):
    """`?document_kind=&document_id=` de `prepare` et de l'historique."""

    document_kind = serializers.ChoiceField(choices=DocumentEmail.DocumentKind.choices)
    document_id = serializers.UUIDField()


class DocumentEmailCreateSerializer(DocumentRefSerializer):
    """Un seul destinataire ; `reply_to` facultatif, l'e-mail du compte sinon."""

    to = serializers.EmailField(max_length=254, validators=[no_line_break])
    reply_to = serializers.EmailField(
        max_length=254, required=False, validators=[no_line_break]
    )
    subject = serializers.CharField(max_length=200, validators=[no_line_break])
    message = serializers.CharField(
        max_length=MAX_MESSAGE_LENGTH, allow_blank=True, trim_whitespace=False
    )
    copy_to_self = serializers.BooleanField(default=False)


class DocumentEmailSerializer(serializers.ModelSerializer):
    """Historique d'un document. `sent` = remis au serveur de messagerie."""

    to = serializers.EmailField(source='to_email', read_only=True)

    class Meta:
        model = DocumentEmail
        fields = (
            'id',
            'document_kind',
            'document_id',
            'document_number',
            'to',
            'reply_to',
            'copy_to_self',
            'subject',
            'status',
            'attempts',
            'error_code',
            'created_at',
            'sent_at',
        )
        read_only_fields = fields
