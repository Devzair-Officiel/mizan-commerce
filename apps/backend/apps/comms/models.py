import uuid

from django.conf import settings
from django.db import models

from apps.customers.models import Customer
from apps.shops.models import Shop


class PreparedMessage(models.Model):
    """Message WhatsApp préparé côté serveur, jamais envoyé automatiquement.

    URS-031 / URS-066 / URS-067 : le commerçant prépare un message à partir d'un
    contexte (commande, client, produit, libre), peut le modifier, puis ouvre
    WhatsApp via wa.me. L'envoi reste manuel. L'historique sert à garder la trace
    des relances et communications passées.
    """

    class TemplateType(models.TextChoices):
        ORDER_CONFIRMATION = 'order_confirmation', 'Confirmation de commande'
        # Commande prête (retrait sur place) ou remise au livreur (livraison).
        TRACKING = 'tracking', 'Commande prête / remise'
        UNPAID_FOLLOWUP = 'unpaid_followup', 'Relance impayé'
        THANK_YOU = 'thank_you', 'Remerciement'
        PROMO = 'promo', 'Promotion'
        FREE = 'free', 'Libre'

    class ContextType(models.TextChoices):
        ORDER = 'order', 'Commande'
        CUSTOMER = 'customer', 'Client'
        PRODUCT = 'product', 'Produit'
        NONE = 'none', 'Aucun'

    class Status(models.TextChoices):
        PREPARED = 'prepared', 'Préparé'
        SENT_MANUALLY = 'sent_manually', 'Envoyé manuellement'
        ARCHIVED = 'archived', 'Archivé'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='prepared_messages')  # noqa: E501

    template_type = models.CharField(max_length=30, choices=TemplateType.choices)
    context_type = models.CharField(
        max_length=30, choices=ContextType.choices, default=ContextType.NONE,
    )
    # Pas de FK formelle : l'ID polymorphique est résolu côté service selon `context_type`.  # noqa: E501
    context_id = models.UUIDField(null=True, blank=True)

    customer = models.ForeignKey(
        Customer,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='prepared_messages',
    )
    recipient_name = models.CharField(max_length=150, blank=True)
    recipient_phone = models.CharField(max_length=30, blank=True)

    # Contenu final du message — celui que l'utilisateur copiera / ouvrira dans WhatsApp.  # noqa: E501
    message = models.TextField()

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PREPARED)  # noqa: E501
    sent_manually_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'prepared_messages'
        indexes = [
            models.Index(fields=['shop', '-created_at']),
            models.Index(fields=['shop', 'status']),
            models.Index(fields=['shop', 'customer']),
        ]
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.get_template_type_display()} → {self.recipient_name or self.recipient_phone or "?"}'  # noqa: E501


class MessageSettings(models.Model):
    """Ton et textes personnalisés des messages WhatsApp d'une boutique (URS-066).

    Un modèle sans texte personnalisé utilise le texte par défaut du ton choisi
    (`message_texts.DEFAULT_TEXTS`). Les modèles ne servent qu'à préparer le texte :
    rien n'est jamais envoyé automatiquement.
    """

    class Tone(models.TextChoices):
        WARM = 'warm', 'Chaleureux'
        PROFESSIONAL = 'professional', 'Professionnel'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shop = models.OneToOneField(Shop, on_delete=models.CASCADE, related_name='message_settings')  # noqa: E501
    tone = models.CharField(max_length=20, choices=Tone.choices, default=Tone.WARM)
    # {template_type: texte} ; un modèle absent suit le texte du ton choisi.
    custom_texts = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'message_settings'

    def __str__(self) -> str:
        return f'{self.shop} — {self.get_tone_display()}'


class DocumentEmail(models.Model):
    """E-mail d'une facture ou d'un devis émis, PDF en pièce jointe, envoyé par
    une tâche Celery depuis l'adresse de Mizan (`comms.document_email`).

    `document_id` sans clé étrangère, comme `PreparedMessage.context_id` : le
    document est relu par `shop` et `document_kind`. Le corps n'est gardé que
    jusqu'à la fin de l'envoi (vidé une fois `sent` ou `failed`) ; le PDF jamais.
    `sent` veut dire remis au serveur de messagerie, ni reçu ni lu. L'envoi ne
    change aucun statut du document.
    """

    class DocumentKind(models.TextChoices):
        INVOICE = 'invoice', 'Facture'
        QUOTE = 'quote', 'Devis'

    class Status(models.TextChoices):
        QUEUED = 'queued', 'En file'
        SENDING = 'sending', 'Envoi en cours'
        SENT = 'sent', 'Remis à la messagerie'
        FAILED = 'failed', 'Échec'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='document_emails')  # noqa: E501
    document_kind = models.CharField(max_length=10, choices=DocumentKind.choices)
    document_id = models.UUIDField()
    # Copie du numéro, pour l'historique et le journal d'audit.
    document_number = models.CharField(max_length=40)
    sent_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='document_emails',
    )
    to_email = models.EmailField(max_length=254)
    reply_to = models.EmailField(max_length=254)
    copy_to_self = models.BooleanField(default=False)
    subject = models.CharField(max_length=200)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)  # noqa: E501
    attempts = models.PositiveSmallIntegerField(default=0)
    # Code court (`smtp_refused`, `pdf_too_large`…), jamais un message SMTP ni une adresse.  # noqa: E501
    error_code = models.CharField(max_length=40, blank=True)
    idempotency_key = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'document_emails'
        constraints = [
            models.UniqueConstraint(
                fields=['shop', 'idempotency_key'],
                condition=models.Q(idempotency_key__isnull=False),
                name='unique_document_email_idempotency_key',
            ),
        ]
        indexes = [
            models.Index(fields=['shop', '-created_at']),
            models.Index(fields=['shop', 'document_kind', 'document_id', '-created_at']),  # noqa: E501
        ]
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.get_document_kind_display()} {self.document_number} ({self.status})'  # noqa: E501


class DocumentShareLink(models.Model):
    """Lien de partage du PDF d'une facture ou d'un devis émis (lot 11), ouvert
    sans connexion par `/d/<jeton>` (`comms.document_link`).

    Seule l'empreinte SHA-256 du jeton est gardée : le jeton n'est rendu qu'une
    fois, à la création. Aucune trace des ouvertures. `document_id` sans clé
    étrangère, comme `DocumentEmail` : le document est relu par `shop`.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='document_share_links')  # noqa: E501
    document_kind = models.CharField(
        max_length=10, choices=DocumentEmail.DocumentKind.choices
    )
    document_id = models.UUIDField()
    token_hash = models.CharField(max_length=64, unique=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='document_share_links',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'document_share_links'
        indexes = [
            models.Index(fields=['shop', 'document_kind', 'document_id']),
        ]
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.get_document_kind_display()} {self.document_id}'
