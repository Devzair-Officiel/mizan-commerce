from decimal import Decimal
from typing import TYPE_CHECKING

from rest_framework import serializers
from .models import Product, ProductImage, ProductVariant

if TYPE_CHECKING:
    from .conversion import ConversionPlan


class ProductImageSerializer(serializers.ModelSerializer):
    # URL signée (1 h) ; None si le bucket n'est pas configuré.
    url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ('id', 'url', 'is_primary', 'position', 'created_at')
        read_only_fields = ('id', 'created_at')

    def get_url(self, obj: ProductImage) -> str | None:
        from apps.core.storage import get_signed_url, is_storage_configured
        return get_signed_url(obj.object_key) if is_storage_configured() else None


class ProductImagePrimarySerializer(serializers.Serializer):
    """PATCH d'une photo : seule la désignation de la photo principale est possible."""  # noqa: E501
    is_primary = serializers.BooleanField()

    def validate_is_primary(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError(
                'Choisissez une autre photo principale plutôt que de retirer celle-ci.',  # noqa: E501
            )
        return value


class ProductVariantSerializer(serializers.ModelSerializer):
    # Stock propre du format ; pour un format qui puise, nombre de formats
    # entiers que contient le stock commun (son stock en base reste à 0).
    stock_quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, source='available_quantity', read_only=True,
    )
    available_quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, read_only=True,
    )
    stock_source = serializers.PrimaryKeyRelatedField(read_only=True)
    is_low_stock = serializers.BooleanField(read_only=True)
    is_out_of_stock = serializers.BooleanField(read_only=True)
    is_negative_stock = serializers.BooleanField(read_only=True)
    stock_state = serializers.CharField(read_only=True)
    # Jamais servi (ni commande, ni mouvement autre que le stock initial) : supprimable.
    can_delete = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = (
            'id', 'packaging_name', 'unit', 'unit_label', 'base_quantity',
            'selling_price', 'purchase_price',
            'stock_quantity', 'low_stock_threshold',
            'sku', 'barcode', 'position', 'is_active',
            'is_low_stock', 'is_out_of_stock', 'is_negative_stock', 'stock_state',
            'is_stock_pool', 'stock_source', 'available_quantity',
            'can_delete', 'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'is_stock_pool', 'created_at', 'updated_at')

    def to_representation(self, instance: ProductVariant) -> dict:
        data = super().to_representation(instance)
        # Nom interne du stock commun : jamais en sortie.
        data['packaging_name'] = instance.display_packaging_name
        return data

    def get_can_delete(self, obj: ProductVariant) -> bool:
        # Calculé une fois par article : les formats de la fiche partagent leur produit.
        from .services import served_variant_ids
        product = obj.product
        served = getattr(product, '_served_variant_ids', None)
        if served is None:
            served = product._served_variant_ids = served_variant_ids(product)
        return obj.pk not in served

    def validate_packaging_name(self, value: str) -> str:
        # Unicité du packaging au sein d'un produit (excepté l'instance courante en édition).  # noqa: E501
        product = self.context.get('product')
        if product is None and self.instance is not None:
            product = self.instance.product
        if product is None:
            return value
        qs = ProductVariant.objects.filter(product=product, packaging_name__iexact=value)  # noqa: E501
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Ce nom de conditionnement existe déjà pour ce produit.')  # noqa: E501
        return value

    def validate_sku(self, value: str) -> str:
        # Référence unique dans la boutique (contrainte en base, hors référence vide).
        product = self.context.get('product') or getattr(self.instance, 'product', None)
        if not value or product is None:
            return value
        qs = ProductVariant.objects.filter(shop_id=product.shop_id, sku=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Cette référence est déjà utilisée par un autre format.')  # noqa: E501
        return value

    def validate_is_active(self, value: bool) -> bool:
        from .services import LAST_ACTIVE_VARIANT_MESSAGE, is_last_active_variant
        if not value and self.instance is not None and is_last_active_variant(self.instance):  # noqa: E501
            raise serializers.ValidationError(LAST_ACTIVE_VARIANT_MESSAGE)
        return value

    def validate_base_quantity(self, value):
        if value <= Decimal('0'):
            raise serializers.ValidationError('La quantité de base doit être strictement positive.')  # noqa: E501
        return value

    def validate_selling_price(self, value):
        if value < Decimal('0'):
            raise serializers.ValidationError('Le prix de vente ne peut pas être négatif.')  # noqa: E501
        return value


class ProductVariantCreateSerializer(ProductVariantSerializer):
    """Nouveau format d'un article existant, avec son stock initial."""
    initial_stock = serializers.DecimalField(
        max_digits=16, decimal_places=3, min_value=Decimal('0'),
        write_only=True, required=False, allow_null=True,
    )

    def validate(self, attrs: dict) -> dict:
        if 'uses_common_stock' in self.initial_data:
            raise serializers.ValidationError({'uses_common_stock': [
                "Un format qui puise dans le stock commun s'ajoute depuis la fiche article.",  # noqa: E501
            ]})
        product = self.context.get('product')
        if attrs.get('initial_stock') and product is not None and product.type == 'service':  # noqa: E501
            raise serializers.ValidationError(
                {'initial_stock': ["Un service n'a pas de stock."]},
            )
        return attrs

    class Meta(ProductVariantSerializer.Meta):
        fields = (*ProductVariantSerializer.Meta.fields, 'initial_stock')


VARIANT_ROWS_MAX = 50


class VariantRowSerializer(serializers.Serializer):
    """Ligne du tableau des formats (formulaire article).

    Sans `id` : nouveau format, avec son stock initial ; avec `id` : format
    existant de l'article, modifié (son stock ne change que par des mouvements).
    """
    id = serializers.UUIDField(required=False, allow_null=True)
    packaging_name = serializers.CharField(max_length=120)
    unit = serializers.ChoiceField(choices=Product.UNIT_CHOICES, required=False)
    base_quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, min_value=Decimal('0.001'), required=False,
    )
    selling_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal('0'),
    )
    purchase_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal('0'),
        required=False, allow_null=True,
    )
    low_stock_threshold = serializers.DecimalField(
        max_digits=14, decimal_places=3, min_value=Decimal('0'),
        required=False, allow_null=True,
    )
    sku = serializers.CharField(max_length=64, required=False, allow_blank=True)
    barcode = serializers.CharField(max_length=64, required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)
    initial_stock = serializers.DecimalField(
        max_digits=16, decimal_places=3, min_value=Decimal('0'),
        required=False, allow_null=True,
    )
    # Nouveau format : puise dans le stock commun de l'article (sans stock
    # propre). Format existant : son rattachement ne change pas ici.
    uses_common_stock = serializers.BooleanField(required=False)


class StockPoolSerializer(serializers.Serializer):
    """Stock commun de l'article, en `unit` : lu avec son état, écrit depuis
    le formulaire. Prix de vente de référence et prix d'achat par unité."""
    id = serializers.UUIDField(read_only=True)
    unit = serializers.ChoiceField(choices=Product.UNIT_CHOICES, required=False)
    selling_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal('0'), required=False,
    )
    purchase_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal('0'),
        required=False, allow_null=True,
    )
    low_stock_threshold = serializers.DecimalField(
        max_digits=14, decimal_places=3, min_value=Decimal('0'),
        required=False, allow_null=True,
    )
    stock_quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, read_only=True,
    )
    stock_state = serializers.CharField(read_only=True)
    # Création de l'article seulement : ensuite, entrée ou inventaire.
    initial_stock = serializers.DecimalField(
        max_digits=16, decimal_places=3, min_value=Decimal('0'),
        write_only=True, required=False, allow_null=True,
    )


def _duplicate_row_errors(rows: list[dict]) -> dict[int, dict[str, list[str]]]:
    """Noms (sans tenir compte de la casse) et références en double, par ligne."""
    errors: dict[int, dict[str, list[str]]] = {}
    names: set[str] = set()
    skus: set[str] = set()
    for index, row in enumerate(rows):
        name = row['packaging_name'].casefold()
        if name in names:
            errors.setdefault(index, {})['packaging_name'] = [
                'Ce nom de format est déjà utilisé dans cet article.',
            ]
        names.add(name)
        sku = row.get('sku', '')
        if sku and sku in skus:
            errors.setdefault(index, {})['sku'] = [
                'Cette référence est déjà utilisée par un autre format.',
            ]
        skus.add(sku)
    return errors


class VariantRowsField(serializers.ListField):
    """`variants` de l'article : ses formats en lecture, le tableau du formulaire
    en écriture (création, ou synchronisation en modification)."""
    child = VariantRowSerializer()

    def __init__(self, **kwargs) -> None:
        super().__init__(
            min_length=1, max_length=VARIANT_ROWS_MAX, required=False, **kwargs,
        )

    def to_representation(self, value) -> list:
        # Formats vendables : le stock commun a son propre objet (`stock_pool`).
        variants = [v for v in value.all() if not v.is_stock_pool]
        return ProductVariantSerializer(variants, many=True, context=self.context).data  # noqa: E501

    def to_internal_value(self, data) -> list[dict]:
        rows = super().to_internal_value(data)
        errors = _duplicate_row_errors(rows)
        if errors:
            raise serializers.ValidationError(errors)
        return rows


def _primary_image_url(product: Product) -> str | None:
    """URL signée de l'image principale (ou première image disponible). None si pas d'image
    ou si le bucket S3 n'est pas configuré."""  # noqa: E501
    from django.conf import settings
    from apps.core.storage import get_signed_url

    img = next((i for i in product.images.all() if i.is_primary), None)
    if img is None:
        img = next(iter(product.images.all()), None)
    if img is None:
        return None
    if not getattr(settings, 'AWS_S3_ENDPOINT_URL', None):
        return None
    return get_signed_url(img.object_key)


def _variant_aggregates(product: Product) -> dict:
    """Agrégats min/max/flags à partir des variantes actives vendables (hors
    stock commun ; un format qui puise prend l'état du stock commun).

    Volontairement pas de `total_stock` : depuis que le stock est compté en formats,
    sommer 50 bouteilles + 10 sacs n'a aucun sens commercial. Le front affiche
    `variant_count` + le détail par variante (voir VariantsManager).
    """
    variants = [
        v for v in product.variants.all() if v.is_active and not v.is_stock_pool
    ]
    if not variants:
        return {
            'min_selling_price': None,
            'max_selling_price': None,
            'variant_count': 0,
            'is_low_stock_any': False,
            'is_out_of_stock_all': True,
            'is_negative_any': False,
            'stock_state': None if product.type == 'service' else 'out',
        }
    prices = [v.selling_price for v in variants]
    return {
        'min_selling_price': min(prices),
        'max_selling_price': max(prices),
        'variant_count': len(variants),
        'is_low_stock_any': any(v.is_low_stock for v in variants),
        'is_out_of_stock_all': all(v.is_out_of_stock for v in variants),
        'is_negative_any': any(v.is_negative_stock for v in variants),
        'stock_state': _product_stock_state(product, variants),
    }


def _product_stock_state(
    product: Product, variants: list[ProductVariant],
) -> str | None:
    """État exclusif d'un article (voir `STOCK_LEVELS`) ; `None` pour un service."""
    if product.type == 'service':
        return None
    if any(v.is_negative_stock for v in variants):
        return 'negative'
    if all(v.is_out_of_stock for v in variants):
        return 'out'
    return 'low' if any(v.is_low_stock for v in variants) else 'in'


class ProductSerializer(serializers.ModelSerializer):
    images = ProductImageSerializer(many=True, read_only=True)
    variants = VariantRowsField()
    stock_pool = StockPoolSerializer(required=False, allow_null=True)
    # Agrégats calculés à partir des variantes (source de vérité depuis la migration v2).  # noqa: E501
    min_selling_price = serializers.SerializerMethodField()
    max_selling_price = serializers.SerializerMethodField()
    variant_count = serializers.SerializerMethodField()
    is_low_stock = serializers.SerializerMethodField()
    is_out_of_stock = serializers.SerializerMethodField()
    is_negative_stock = serializers.SerializerMethodField()
    stock_state = serializers.SerializerMethodField()
    primary_image = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()
    # Fiche article : stock total, valeur d'achat et ventes récentes.
    stock_total = serializers.SerializerMethodField()
    purchase_value = serializers.SerializerMethodField()
    sales_30d = serializers.SerializerMethodField()
    # Création seulement : format unique et stock initial (ancien appel ; `variants`
    # porte le tableau des formats, en création comme en modification).
    variant = ProductVariantSerializer(write_only=True, required=False)
    initial_stock = serializers.DecimalField(
        max_digits=16, decimal_places=3, min_value=Decimal('0'),
        write_only=True, required=False, allow_null=True,
    )

    def validate(self, attrs: dict) -> dict:
        creation_only = 'variant' in attrs or 'initial_stock' in attrs
        if self.instance is not None and creation_only:
            raise serializers.ValidationError(
                {'variant': ['Modifiez les formats depuis leur propre adresse.']},
            )
        if 'variant' in attrs and 'variants' in attrs:
            raise serializers.ValidationError(
                {'variants': ['Envoyez soit un format, soit le tableau des formats.']},
            )
        if 'stock_pool' in attrs and 'variant' in attrs:
            raise serializers.ValidationError(
                {'stock_pool': ['Le stock commun demande le tableau des formats.']},
            )
        if attrs.get('initial_stock') and 'variant' not in attrs:
            raise serializers.ValidationError(
                {'initial_stock': ['Le stock initial demande un format.']},
            )
        kind = attrs.get('type', self.instance.type if self.instance else 'product')
        if attrs.get('initial_stock') and kind == 'service':
            raise serializers.ValidationError(
                {'initial_stock': ["Un service n'a pas de stock."]},
            )
        self._validate_rows(attrs.get('variants', []), kind)
        return attrs

    def _validate_rows(self, rows: list[dict], kind: str) -> None:
        """Stock initial : article seulement ; identifiants : modification seulement."""
        errors: dict[int, dict[str, list[str]]] = {}
        for index, row in enumerate(rows):
            if row.get('initial_stock') and kind == 'service':
                errors[index] = {'initial_stock': ["Un service n'a pas de stock."]}
            elif row.get('id') and self.instance is None:
                errors[index] = {'id': ["Un nouvel article n'a pas encore de format."]}
        if errors:
            raise serializers.ValidationError({'variants': errors})

    def validate_name(self, value: str) -> str:
        shop = self.context.get('shop')
        if shop is None:
            # Pas de scope (ex: introspection schema) → on n'a rien à valider.
            return value
        qs = Product.objects.filter(shop=shop, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Un produit avec ce nom existe déjà.')
        return value

    def _agg(self, obj):
        cached = getattr(obj, '_variant_agg_cache', None)
        if cached is None:
            cached = _variant_aggregates(obj)
            obj._variant_agg_cache = cached
        return cached

    def get_min_selling_price(self, obj):
        v = self._agg(obj)['min_selling_price']
        return str(v) if v is not None else None

    def get_max_selling_price(self, obj):
        v = self._agg(obj)['max_selling_price']
        return str(v) if v is not None else None

    def get_variant_count(self, obj):
        return self._agg(obj)['variant_count']

    def get_is_low_stock(self, obj):
        return self._agg(obj)['is_low_stock_any']

    def get_is_out_of_stock(self, obj):
        return self._agg(obj)['is_out_of_stock_all']

    def get_is_negative_stock(self, obj):
        return self._agg(obj)['is_negative_any']

    def get_stock_state(self, obj):
        return self._agg(obj)['stock_state']

    def get_primary_image(self, obj):
        return _primary_image_url(obj)

    def get_can_delete(self, obj: Product) -> bool:
        from .services import product_has_served
        return not product_has_served(obj)

    def _stock_totals(self, obj: Product) -> dict:
        cached = getattr(obj, '_stock_totals_cache', None)
        if cached is None:
            from .services import product_stock_totals
            cached = obj._stock_totals_cache = product_stock_totals(obj)
        return cached

    def get_stock_total(self, obj: Product) -> str | None:
        quantity = self._stock_totals(obj)['quantity']
        return str(quantity) if quantity is not None else None

    def get_purchase_value(self, obj: Product) -> str | None:
        value = self._stock_totals(obj)['purchase_value']
        return str(value) if value is not None else None

    def get_sales_30d(self, obj: Product) -> dict:
        from .services import product_sales
        sales = product_sales(obj)
        return {'quantity': sales['quantity'], 'amount': str(sales['amount'])}

    class Meta:
        model = Product
        fields = (
            'id', 'name', 'type', 'description',
            'is_active', 'is_low_stock', 'is_out_of_stock', 'is_negative_stock',
            'stock_state', 'min_selling_price', 'max_selling_price', 'variant_count',
            'variants', 'stock_pool', 'images', 'primary_image', 'can_delete',
            'stock_total', 'purchase_value', 'sales_30d',
            'variant', 'initial_stock',
            'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')


class ProductListSerializer(serializers.ModelSerializer):
    """Version allégée pour les listes — expose les agrégats variantes."""
    primary_image = serializers.SerializerMethodField()
    min_selling_price = serializers.SerializerMethodField()
    max_selling_price = serializers.SerializerMethodField()
    variant_count = serializers.SerializerMethodField()
    is_low_stock = serializers.SerializerMethodField()
    is_out_of_stock = serializers.SerializerMethodField()
    is_negative_stock = serializers.SerializerMethodField()
    stock_state = serializers.SerializerMethodField()
    # Annoté par `products_with_stats` : stock total des formats actifs (None pour un service).  # noqa: E501
    total_stock = serializers.DecimalField(
        max_digits=16, decimal_places=3, read_only=True, allow_null=True, default=None,
    )
    # Annoté aussi : unité du stock commun (« kg »), `None` sans stock commun.
    stock_unit = serializers.CharField(read_only=True, allow_null=True, default=None)

    class Meta:
        model = Product
        fields = (
            'id', 'name', 'type',
            'is_active', 'is_low_stock', 'is_out_of_stock', 'is_negative_stock',
            'stock_state',
            'min_selling_price', 'max_selling_price', 'variant_count', 'total_stock',
            'stock_unit', 'primary_image', 'updated_at',
        )

    def _agg(self, obj):
        cached = getattr(obj, '_variant_agg_cache', None)
        if cached is None:
            cached = _variant_aggregates(obj)
            obj._variant_agg_cache = cached
        return cached

    def get_min_selling_price(self, obj):
        v = self._agg(obj)['min_selling_price']
        return str(v) if v is not None else None

    def get_max_selling_price(self, obj):
        v = self._agg(obj)['max_selling_price']
        return str(v) if v is not None else None

    def get_variant_count(self, obj):
        return self._agg(obj)['variant_count']

    def get_is_low_stock(self, obj):
        return self._agg(obj)['is_low_stock_any']

    def get_is_out_of_stock(self, obj):
        return self._agg(obj)['is_out_of_stock_all']

    def get_primary_image(self, obj):
        return _primary_image_url(obj)

    def get_is_negative_stock(self, obj):
        return self._agg(obj)['is_negative_any']

    def get_stock_state(self, obj):
        return self._agg(obj)['stock_state']


class ServiceFromInvoiceLineSerializer(serializers.Serializer):
    """Ligne de facture libre enregistrée comme service du catalogue (URS-110)."""

    name = serializers.CharField(max_length=200)
    unit_label = serializers.CharField(required=False, allow_blank=True, max_length=30)
    unit_price_ht = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal('0'),
    )


# ─── Passage au stock commun (lot 5) ────────────────────────────────────────

_CONTENT = {'max_digits': 14, 'decimal_places': 3, 'min_value': Decimal('0.001')}
_STOCK = {'max_digits': 16, 'decimal_places': 3}
_VALUE = {'max_digits': 18, 'decimal_places': 2}


class ConversionFormatSerializer(serializers.Serializer):
    """Format choisi et son contenu (unité de la famille du stock commun)."""

    variant_id = serializers.UUIDField()
    unit = serializers.ChoiceField(choices=Product.UNIT_CHOICES)
    base_quantity = serializers.DecimalField(**_CONTENT)


class ConversionConfirmFormatSerializer(ConversionFormatSerializer):
    """À la confirmation : le stock du format vu à l'aperçu."""

    expected_stock = serializers.DecimalField(**_STOCK)


class ConversionPreviewSerializer(serializers.Serializer):
    unit = serializers.ChoiceField(choices=Product.UNIT_CHOICES)
    formats = ConversionFormatSerializer(many=True, max_length=VARIANT_ROWS_MAX)


class ConversionSerializer(ConversionPreviewSerializer):
    """Confirmation : stocks et valeurs « avant » vus à l'aperçu, prix par unité
    du stock commun, et l'écart de valeur reconnu s'il n'est pas nul."""

    formats = ConversionConfirmFormatSerializer(many=True, max_length=VARIANT_ROWS_MAX)
    purchase_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal('0'),
        required=False, allow_null=True,
    )
    selling_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal('0.01'),
    )
    purchase_value_before = serializers.DecimalField(**_VALUE)
    sale_value_before = serializers.DecimalField(**_VALUE)
    gap_acknowledged = serializers.BooleanField(default=False)


class ConversionLineSerializer(serializers.Serializer):
    """Ligne de l'aperçu : stock du format, contenu et quantité transférée."""

    variant_id = serializers.UUIDField(source='variant.pk')
    packaging_name = serializers.CharField(source='variant.packaging_name')
    stock_quantity = serializers.DecimalField(source='variant.stock_quantity', **_STOCK)
    content = serializers.DecimalField(**_STOCK)
    quantity = serializers.DecimalField(**_STOCK)
    unit_selling_price = serializers.DecimalField(**_VALUE)


class ConversionOpenOrdersSerializer(serializers.Serializer):
    numbers = serializers.ListField(child=serializers.CharField())
    count = serializers.IntegerField()


class ConversionPlanSerializer(serializers.Serializer):
    """Aperçu : quantité du stock commun, valeurs avant, prix d'achat proposé,
    formats sans prix d'achat (leur stock sera valorisé au prix proposé) et
    commandes ouvertes qui bloqueraient la confirmation (5 numéros au plus)."""

    unit = serializers.CharField()
    lines = ConversionLineSerializer(many=True)
    quantity = serializers.DecimalField(**_STOCK)
    counted_quantity = serializers.DecimalField(**_STOCK)
    purchase_value_before = serializers.DecimalField(**_VALUE)
    sale_value_before = serializers.DecimalField(**_VALUE)
    proposed_purchase_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, allow_null=True,
    )
    unpriced_ids = serializers.SerializerMethodField()
    open_orders = ConversionOpenOrdersSerializer()

    def get_unpriced_ids(self, obj: 'ConversionPlan') -> list[str]:
        return [str(v.pk) for v in obj.unpriced]
