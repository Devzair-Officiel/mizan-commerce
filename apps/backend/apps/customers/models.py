import uuid
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from apps.shops.models import Shop

# Nom d'un client effacé (`erase_customer`) et de sa trace dans le journal ;
# l'interface affiche un libellé traduit d'après `is_erased`.
ERASED_CUSTOMER_NAME = 'Client supprimé'


def format_display_name(first_name: str, name: str) -> str:
    """Nom complet affiché : « prénom nom », espaces réduits ; le nom seul sans prénom."""  # noqa: E501
    return ' '.join(f'{first_name or ""} {name or ""}'.split())


class Customer(models.Model):
    TYPE_CHOICES = (
        ('individual', 'Particulier'),
        ('business', 'Professionnel'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='customers')
    name = models.CharField(max_length=150)
    first_name = models.CharField(max_length=100, blank=True)
    customer_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='individual')  # noqa: E501
    # SIREN d'un professionnel : 9 chiffres, forme seule (pas de clé de Luhn).
    siren = models.CharField(max_length=9, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(max_length=254, blank=True)
    address_line = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=2, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    # Effacement RGPD (`erase_customer`) : identité vidée, nom remplacé ; le client
    # reste pour ses commandes et sa fiche de fidélité, hors listes et recherche.
    erased_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'customers'
        indexes = [
            models.Index(fields=['shop', 'name']),
            models.Index(fields=['shop', 'phone']),
        ]
        constraints = [
            # Les clients effacés portent tous le même nom : hors contrainte.
            models.UniqueConstraint(
                Lower('name'), 'shop', condition=Q(erased_at__isnull=True),
                name='unique_customer_name_per_shop',
            ),
        ]
        ordering = ['name', 'first_name']

    def __str__(self):
        return f'{self.display_name} ({self.shop})'

    @property
    def is_erased(self) -> bool:
        return self.erased_at is not None

    @property
    def display_name(self) -> str:
        return format_display_name(self.first_name, self.name)
