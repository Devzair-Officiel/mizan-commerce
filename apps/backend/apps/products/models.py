import uuid
from decimal import ROUND_FLOOR, Decimal

from django.db import models
from django.db.models.functions import Lower
from apps.shops.models import Shop


class Product(models.Model):
    TYPE_CHOICES = (
        ('product', 'Produit'),
        ('service', 'Service'),
    )

    # Unités de vente : portées par chaque ProductVariant (pas par le Product).
    UNIT_CHOICES = (
        ('piece', 'Pièce'),
        ('g',    'Gramme'),
        ('kg',   'Kilogramme'),
        ('mL',   'Millilitre'),
        ('L',    'Litre'),
        ('m',    'Mètre'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='products')
    name = models.CharField(max_length=200)
    type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='product')
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products'
        indexes = [
            models.Index(fields=['shop', 'is_active']),
            models.Index(fields=['shop', 'name']),
        ]
        constraints = [
            models.UniqueConstraint(Lower('name'), 'shop', name='unique_product_name_per_shop'),  # noqa: E501
        ]

    def __str__(self):
        return f'{self.name} ({self.shop})'

    @property
    def stock_pool(self) -> 'ProductVariant | None':
        """Stock commun de l'article, lu parmi les formats (préchargés en liste)."""
        return next((v for v in self.variants.all() if v.is_stock_pool), None)


class ProductVariantQuerySet(models.QuerySet):
    def own_stock(self) -> 'ProductVariantQuerySet':
        """Formats qui portent leur propre stock, stock commun compris.

        Un format qui puise dans le stock commun en est exclu : son stock en base
        reste à 0, le compter le ferait passer en rupture ou doublerait les valeurs.
        """
        return self.filter(stock_source__isnull=True)


class ProductVariant(models.Model):
    """
    Une variante = un packaging concret d'un produit (ex. "Pot 250g", "Seau 5kg").
    Porte le prix, le stock, le sku/code-barres. Un produit a au moins une variante.

    Sémantique stock : `stock_quantity` compte des FORMATS (nb de pots, de sacs, etc.),
    pas le contenu cumulé. Pour le vrac, on modélise une variante de base_quantity = 1
    en unité (kg, L, m) → le format vaut une unité, donc stock = quantité physique.
    Le contenu total disponible est dérivé à la volée : `stock_quantity * base_quantity`.
    """  # noqa: E501

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='product_variants')  # noqa: E501
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants')  # noqa: E501
    packaging_name = models.CharField(max_length=120)
    unit = models.CharField(
        max_length=8, choices=Product.UNIT_CHOICES, default='piece',
        help_text='Unité de mesure du contenu (g, kg, mL…). Descriptif uniquement, sert au prix au litre/kilo.',  # noqa: E501
    )
    # Unité facturée, libre (« trajet », « nuit ») : facture libre (URS-110).
    unit_label = models.CharField(max_length=30, blank=True)
    base_quantity = models.DecimalField(
        max_digits=14, decimal_places=3, default=1,
        help_text='Quantité contenue par format (ex. 250 pour "Bouteille 250 mL").',
    )
    selling_price = models.DecimalField(max_digits=12, decimal_places=2)
    purchase_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)  # noqa: E501
    stock_quantity = models.DecimalField(
        max_digits=14, decimal_places=3, default=0,
        help_text='Nombre de formats en stock (ex. 50 bouteilles), pas le contenu cumulé.',  # noqa: E501
    )
    low_stock_threshold = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)  # noqa: E501
    sku = models.CharField(max_length=64, blank=True)
    barcode = models.CharField(max_length=64, blank=True)
    position = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    # Stock commun de l'article (vrac) : son stock est en unité de contenu.
    is_stock_pool = models.BooleanField(default=False)
    # Format qui puise dans le stock commun : il n'a jamais de mouvement propre.
    # DO_NOTHING, pas RESTRICT : RESTRICT ferait dépendre ProductVariant de
    # lui-même, le collecteur renoncerait à trier et supprimerait la boutique
    # avant ses articles. Les services refusent la suppression d'un stock commun
    # dans lequel des formats puisent (StockPoolInUseError) ; la clé étrangère,
    # vérifiée au commit, rattrape une suppression directe.
    stock_source = models.ForeignKey(
        'self', on_delete=models.DO_NOTHING, null=True, blank=True,
        related_name='drawing_variants',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProductVariantQuerySet.as_manager()

    class Meta:
        db_table = 'product_variants'
        ordering = ['position', 'created_at']
        indexes = [
            models.Index(fields=['shop', 'product']),
            models.Index(fields=['shop', 'sku']),
            models.Index(fields=['shop', 'barcode']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['product', 'packaging_name'],
                name='unique_variant_packaging_per_product',
            ),
            models.UniqueConstraint(
                fields=['shop', 'sku'],
                condition=~models.Q(sku=''),
                name='unique_variant_sku_per_shop',
            ),
            models.CheckConstraint(
                condition=~models.Q(is_stock_pool=True, stock_source__isnull=False),
                name='stock_pool_has_no_source',
            ),
            models.UniqueConstraint(
                fields=['product'],
                condition=models.Q(is_stock_pool=True),
                name='unique_stock_pool_per_product',
            ),
        ]

    def __str__(self):
        return f'{self.product.name} — {self.packaging_name}'

    @property
    def display_packaging_name(self) -> str:
        """Nom du format pour une sortie ; vide pour le stock commun, dont le nom
        est interne : l'interface et les exports le nomment (`is_stock_pool`)."""
        return '' if self.is_stock_pool else self.packaging_name

    @property
    def is_drawing(self) -> bool:
        """Format qui puise dans le stock commun de l'article."""
        return self.stock_source_id is not None

    def content_in_pool(self) -> Decimal:
        """Contenu du format exprimé dans l'unité de son stock commun."""
        from apps.stock.units import content_in_unit
        return content_in_unit(self, self.stock_source.unit)

    @property
    def available_quantity(self) -> Decimal:
        """Formats disponibles. Pour un format qui puise : nombre de formats
        entiers que contient le stock commun (indicatif, jamais calculé dessus)."""
        if not self.is_drawing:
            return self.stock_quantity
        ratio = self.stock_source.stock_quantity / self.content_in_pool()
        return ratio.to_integral_value(rounding=ROUND_FLOOR)

    @property
    def is_low_stock(self):
        from decimal import Decimal
        if self.is_drawing:
            return not self.is_out_of_stock and self.stock_source.is_low_stock
        return (
            self.low_stock_threshold is not None
            and self.stock_quantity <= self.low_stock_threshold
            and self.stock_quantity > Decimal('0')
        )

    @property
    def is_out_of_stock(self):
        """Rien à vendre (zéro ou négatif) : la page publique l'affiche indisponible.

        Format qui puise : le stock commun ne contient pas un format entier."""
        from decimal import Decimal
        if self.is_drawing:
            return self.stock_source.stock_quantity < self.content_in_pool()
        return self.stock_quantity <= Decimal('0')

    @property
    def is_negative_stock(self) -> bool:
        """Stock passé sous zéro par une vente : à régulariser par une entrée."""
        from decimal import Decimal
        if self.is_drawing:
            return self.stock_source.is_negative_stock
        return self.stock_quantity < Decimal('0')

    @property
    def stock_state(self) -> str:
        """État exclusif : `negative`, `out` (zéro), `low` (sous le seuil) ou `in`."""
        if self.is_negative_stock:
            return 'negative'
        if self.is_out_of_stock:
            return 'out'
        return 'low' if self.is_low_stock else 'in'


class ProductImage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='product_images')  # noqa: E501
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')  # noqa: E501
    object_key = models.CharField(max_length=500)
    is_primary = models.BooleanField(default=False)
    position = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'product_images'
        ordering = ['position']

    def __str__(self):
        return f'Image de {self.product.name} (pos {self.position})'
