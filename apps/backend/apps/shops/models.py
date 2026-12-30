import uuid
from django.conf import settings
from django.db import models


class Shop(models.Model):
    CATALOG_PRODUCTS = 'products'
    CATALOG_SERVICES = 'services'
    CATALOG_BOTH = 'both'
    CATALOG_KIND_CHOICES = [
        (CATALOG_PRODUCTS, 'Produits'),
        (CATALOG_SERVICES, 'Services'),
        (CATALOG_BOTH, 'Les deux'),
    ]

    FULFILLMENT_ON_SITE = 'on_site'
    FULFILLMENT_DELIVERY = 'delivery'
    FULFILLMENT_BOTH = 'both'
    FULFILLMENT_MODE_CHOICES = [
        (FULFILLMENT_ON_SITE, 'Sur place'),
        (FULFILLMENT_DELIVERY, 'En livraison'),
        (FULFILLMENT_BOTH, 'Les deux'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    currency = models.CharField(max_length=3, default='EUR')
    country = models.CharField(max_length=2, blank=True)
    timezone = models.CharField(max_length=50, default='Europe/Paris')
    logo_object_key = models.CharField(max_length=500, blank=True)

    # ── Facturation ─────────────────────────────────────────────────────────
    # Champs libres : chaque commerçant remplit selon sa juridiction (FR/MA/TN/US…).
    # `tax_id` accepte SIRET, n° TVA intracom, NIF, EIN, etc. — pas de format imposé.
    # `legal_mentions` est imprimé en pied de facture, libre au commerçant d'y mettre
    # ses mentions légales locales (auto-liquidation, franchise en base, n° RCS…).
    legal_address = models.TextField(blank=True)
    tax_id = models.CharField(max_length=64, blank=True)
    legal_mentions = models.TextField(blank=True)
    # Taux par défaut appliqué à la création d'une facture (0 si non assujetti).
    default_tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
    )
    default_payment_terms_days = models.PositiveSmallIntegerField(default=30)

    # Réglages factures (URS-094 à URS-099) ; les mentions libres restent réutilisées.
    invoice_color_mode = models.CharField(
        max_length=9,
        default='automatic',
        choices=[
            ('automatic', 'Automatique'),
            ('custom', 'Au choix'),
            ('neutral', 'Neutre'),
        ],
    )
    invoice_color = models.CharField(max_length=7, default='#367762')
    invoice_auto_color = models.CharField(max_length=7, blank=True)
    invoice_vat_regime = models.CharField(
        max_length=10,
        default='exempt',
        choices=[('exempt', 'Franchise en base'), ('applicable', 'TVA applicable')],
    )
    siret = models.CharField(max_length=14, blank=True)
    vat_number = models.CharField(max_length=32, blank=True)
    invoice_payment_methods = models.JSONField(default=list, blank=True)
    invoice_iban = models.CharField(max_length=34, blank=True)
    invoice_bic = models.CharField(max_length=11, blank=True)
    invoice_show_account_summary = models.BooleanField(default=False)
    invoice_show_order = models.BooleanField(default=True)

    # ── Onboarding ──────────────────────────────────────────────────────────
    # Choix saisis dans le wizard 1er login, modifiables ensuite depuis les
    # réglages. `onboarding_completed_at` non null = wizard validé (ou skippé).
    catalog_kind = models.CharField(
        max_length=10,
        choices=CATALOG_KIND_CHOICES,
        default=CATALOG_BOTH,
    )
    fulfillment_mode = models.CharField(
        max_length=10,
        choices=FULFILLMENT_MODE_CHOICES,
        null=True,
        blank=True,
    )
    onboarding_completed_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'shops'

    def save(self, *args, **kwargs):
        from .services import timezone_for_country

        self.timezone = timezone_for_country(self.country)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    @property
    def effective_plan(self):
        """Renvoie le `SubscriptionPlan` réellement applicable maintenant.

        Si l'essai 14j est dépassé mais que la tâche Celery `expire_trials` n'a
        pas encore tourné, on rebascule sur Découverte côté lecture pour gater
        immédiatement les fonctionnalités. La DB sera réconciliée par le run
        quotidien (et par `services.expire_trial()` au prochain accès écrivain).

        Renvoie le formule Découverte pour toute boutique sans souscription (cas
        ancien stock, tests, ou migration en cours).
        """
        # Import local pour éviter la dépendance circulaire shops ↔ subscriptions
        # (subscriptions référence shops via string-FK, shops lit subscriptions ici).
        from apps.subscriptions.models import Subscription, SubscriptionPlan

        sub = getattr(self, 'subscription', None)
        # Abonnement actif sans lien Stripe : `current_period_end` y est la fin
        # d'une formule attribuée par l'admin Mizan (vide = sans fin). Dépassée,
        # la boutique retombe sur Découverte avant même le passage d'`expire_trials`.
        if sub is None or sub.is_trial_expired or sub.is_assignment_expired:
            return SubscriptionPlan.objects.get(code=SubscriptionPlan.CODE_FREE)
        if sub.status in (Subscription.STATUS_CANCELLED, Subscription.STATUS_PAUSED):
            return SubscriptionPlan.objects.get(code=SubscriptionPlan.CODE_FREE)
        return sub.plan


class ShopMember(models.Model):
    ROLE_OWNER = 'owner'
    ROLE_ADMIN = 'admin'
    ROLE_STAFF = 'staff'
    ROLE_CHOICES = [
        (ROLE_OWNER, 'Owner'),
        (ROLE_ADMIN, 'Admin'),
        (ROLE_STAFF, 'Staff'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='members')
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='shop_memberships',
    )  # noqa: E501
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_OWNER)
    permissions = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'shop_members'
        unique_together = ('shop', 'user')

    def __str__(self):
        return f'{self.user} — {self.shop} ({self.role})'

    @property
    def is_admin(self) -> bool:
        return self.role in (self.ROLE_OWNER, self.ROLE_ADMIN)

    def has_module(self, module: str) -> bool:
        if self.is_admin:
            return True
        return module in (self.permissions or [])


class DataRequest(models.Model):
    """Demande RGPD faite depuis les Paramètres : export des données
    (`data_requests`), suppression de la boutique (`shop_deletion`) ; ou depuis « Mon
    profil » : suppression de son compte (`accounts.account_deletion`).

    `shop_id` et `requester_id` sans clé étrangère : la ligne survit à la
    suppression de la boutique et du compte, preuve de ce qui a été demandé et
    fait. Ni nom ni contenu ; une adresse, celle du demandeur à prévenir, le temps
    de l'envoi (`contact_email`). Supprimée après 5 ans
    (`data_requests.purge`).
    """

    class Kind(models.TextChoices):
        EXPORT = 'export', 'Export des données'
        SHOP_DELETION = 'shop_deletion', 'Suppression de la boutique'
        ACCOUNT_DELETION = 'account_deletion', "Suppression d'un compte"

    class Status(models.TextChoices):
        PENDING = 'pending', 'En attente'
        RUNNING = 'running', 'En cours'
        COMPLETED = 'completed', 'Terminée'
        FAILED = 'failed', 'Échec'
        # Export seulement : archive supprimée (48 h écoulées ou remplacée).
        EXPIRED = 'expired', 'Expirée'
        # Suppression seulement. `running` : boutique ou compte encore intact ;
        # `cleaning` (boutique) : lignes supprimées, fichiers en cours.
        SCHEDULED = 'scheduled', 'Programmée'
        CLEANING = 'cleaning', 'Fichiers en cours de suppression'
        CANCELLED = 'cancelled', 'Annulée'

    class Notice(models.TextChoices):
        REQUESTED = 'requested', 'Demande enregistrée'
        REMINDER = 'reminder', 'Rappel de la veille'
        CANCELLED = 'cancelled', 'Demande annulée'
        # Compte supprimé : au propriétaire de la boutique, une fois.
        OWNER = 'owner', 'Fin, au propriétaire'

    ACTIVE = (Status.PENDING, Status.RUNNING)
    DELETION_ACTIVE = (Status.SCHEDULED, Status.RUNNING, Status.CLEANING)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    shop_id = models.UUIDField()
    requester_id = models.UUIDField()
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    # Code court (`timeout`, `interrupted`…), jamais un message d'exception.
    error_code = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    # ── Export ──────────────────────────────────────────────────────────────
    expires_at = models.DateTimeField(null=True, blank=True)
    row_count = models.PositiveIntegerField(default=0)
    file_count = models.PositiveIntegerField(default=0)
    missing_files = models.PositiveIntegerField(default=0)
    size_bytes = models.PositiveBigIntegerField(default=0)
    # Restes à supprimer du bucket, vidés une fois supprimés : l'archive et les
    # parties d'un envoi interrompu.
    object_key = models.CharField(max_length=200, blank=True)
    upload_id = models.TextField(blank=True)

    # ── Suppression (boutique ou compte) ────────────────────────────────────
    due_at = models.DateTimeField(null=True, blank=True)
    # Renonciation au temps déjà payé : quand, et jusqu'à quelle fin de période.
    waived_at = models.DateTimeField(null=True, blank=True)
    waived_until = models.DateTimeField(null=True, blank=True)
    # Abonnement Stripe arrêté par la suppression, avant la fin de sa période.
    subscription_stopped_at = models.DateTimeField(null=True, blank=True)
    # Fichier WAL qui doit être archivé avant d'agir, et quand il a été noté.
    wal_witness = models.CharField(max_length=24, blank=True)
    wal_witness_at = models.DateTimeField(null=True, blank=True)
    # Premier report d'une série : au bout de 24 h, le support est prévenu.
    postponed_since = models.DateTimeField(null=True, blank=True)
    support_alerted_at = models.DateTimeField(null=True, blank=True)
    # E-mail à envoyer au demandeur avant l'échéance, ou au propriétaire de la
    # boutique après la suppression d'un compte ; vidé à l'envoi.
    notice_due = models.CharField(max_length=10, choices=Notice.choices, blank=True)
    reminded_at = models.DateTimeField(null=True, blank=True)
    # Heure de PostgreSQL juste avant la première suppression : point de
    # restauration.
    deleted_at = models.DateTimeField(null=True, blank=True)
    # Pages publiques supprimées : seul moyen de retrouver leurs fichiers.
    page_ids = models.JSONField(default=list, blank=True)
    # Demandeur à prévenir, son compte pouvant avoir disparu : vidés dès
    # l'envoi, au plus tard après 7 jours.
    contact_email = models.EmailField(blank=True)
    contact_language = models.CharField(max_length=10, blank=True)
    support_report_due = models.BooleanField(default=False)

    class Meta:
        db_table = 'data_requests'
        constraints = [
            # Double clic, deux onglets : une seule demande en cours par boutique.
            models.UniqueConstraint(
                fields=['shop_id'],
                condition=models.Q(kind='export', status__in=('pending', 'running')),
                name='unique_active_export_per_shop',
            ),
            models.UniqueConstraint(
                fields=['shop_id'],
                condition=models.Q(
                    kind='shop_deletion',
                    status__in=('scheduled', 'running', 'cleaning'),
                ),
                name='unique_active_deletion_per_shop',
            ),
            models.UniqueConstraint(
                fields=['requester_id'],
                condition=models.Q(
                    kind='account_deletion',
                    status__in=('scheduled', 'running', 'cleaning'),
                ),
                name='unique_active_account_deletion',
            ),
        ]
        indexes = [
            models.Index(fields=['shop_id', 'kind', '-created_at']),
            models.Index(fields=['kind', 'status', 'created_at']),
        ]
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.get_kind_display()} {self.pk} ({self.status})'
