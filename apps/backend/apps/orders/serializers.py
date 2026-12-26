from decimal import Decimal

from rest_framework import serializers

from apps.customers.models import Customer

from .models import Order, OrderItem

CUSTOMER_NOT_FOUND = 'Client introuvable.'


class OrderItemSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(source='variant.product_id', read_only=True)
    unit = serializers.CharField(source='variant.unit', read_only=True, default='')

    class Meta:
        model = OrderItem
        fields = (
            'id', 'variant', 'product_id', 'product_name', 'variant_name', 'unit',
            'unit_price', 'quantity', 'line_total', 'created_at',
        )
        read_only_fields = ('id', 'product_name', 'variant_name', 'line_total', 'created_at')  # noqa: E501


class OrderItemCreateSerializer(serializers.Serializer):
    variant = serializers.UUIDField(required=False, allow_null=True)
    product_name = serializers.CharField(max_length=200, required=False, allow_blank=False)  # noqa: E501
    quantity = serializers.IntegerField(min_value=1)
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)  # noqa: E501

    def validate(self, attrs: dict) -> dict:
        if not attrs.get('variant'):
            if not attrs.get('product_name'):
                raise serializers.ValidationError({
                    'product_name': 'Le nom est requis pour une ligne libre.',
                })
            if attrs.get('unit_price') is None:
                raise serializers.ValidationError({
                    'unit_price': 'Le prix est requis pour une ligne libre.',
                })
        return attrs


class OrderInvoiceSummarySerializer(serializers.Serializer):
    """Résumé léger de la facture liée — exposé sur Order pour éviter un second roundtrip."""  # noqa: E501

    id = serializers.UUIDField(read_only=True)
    number = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    customer_name = serializers.CharField(source='customer.display_name', read_only=True)  # noqa: E501
    customer_first_name = serializers.CharField(source='customer.first_name', read_only=True)  # noqa: E501
    customer_phone = serializers.CharField(source='customer.phone', read_only=True)
    customer_city = serializers.CharField(source='customer.city', read_only=True)
    customer_is_erased = serializers.BooleanField(source='customer.is_erased', read_only=True)  # noqa: E501
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    payment_status_display = serializers.CharField(source='get_payment_status_display', read_only=True)  # noqa: E501
    invoice = OrderInvoiceSummarySerializer(read_only=True)
    created_by_name = serializers.SerializerMethodField()
    updated_by_name = serializers.SerializerMethodField()

    def validate_customer(self, customer: Customer | None) -> Customer | None:
        # Modification seulement (la création passe par la vue) : un client de
        # cette boutique, jamais un client effacé.
        if customer is not None and (
            self.instance is None
            or customer.shop_id != self.instance.shop_id
            or customer.is_erased
        ):
            raise serializers.ValidationError(CUSTOMER_NOT_FOUND)
        return customer

    def get_created_by_name(self, obj: Order) -> str | None:
        if obj.created_by_id is None:
            return None
        return obj.created_by.full_name or obj.created_by.email

    def get_updated_by_name(self, obj: Order) -> str | None:
        if obj.updated_by_id is None:
            return None
        return obj.updated_by.full_name or obj.updated_by.email

    class Meta:
        model = Order
        fields = (
            'id', 'order_number', 'status', 'status_display',
            'payment_status', 'payment_status_display',
            'customer', 'customer_name', 'customer_first_name', 'customer_phone', 'customer_city',  # noqa: E501
            'customer_is_erased',
            'subtotal', 'discount_amount', 'shipping_amount', 'total_amount', 'amount_paid',  # noqa: E501
            'stock_reserved', 'created_by_name', 'updated_by_name',
            'items', 'invoice', 'created_at', 'updated_at', 'cancelled_at',
        )
        read_only_fields = (
            'id', 'order_number', 'subtotal', 'total_amount',
            'stock_reserved', 'created_by_name', 'updated_by_name',
            'created_at', 'updated_at', 'cancelled_at',
        )
        # Même message pour un id inconnu que pour le client d'une autre boutique.
        extra_kwargs = {
            'customer': {'error_messages': {'does_not_exist': CUSTOMER_NOT_FOUND}},
            'discount_amount': {'min_value': Decimal('0')},
            'shipping_amount': {'min_value': Decimal('0')},
        }


class OrderListSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source='customer.display_name', read_only=True)  # noqa: E501
    customer_is_erased = serializers.BooleanField(source='customer.is_erased', read_only=True)  # noqa: E501
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    payment_status_display = serializers.CharField(source='get_payment_status_display', read_only=True)  # noqa: E501
    item_count = serializers.SerializerMethodField()
    items_preview = serializers.SerializerMethodField()

    def get_item_count(self, obj: Order) -> int:
        return len(obj.items.all())

    def get_items_preview(self, obj: Order) -> list:
        return [
            {'name': item.product_name, 'quantity': item.quantity}
            for item in list(obj.items.all())[:3]
        ]

    class Meta:
        model = Order
        fields = (
            'id', 'order_number', 'status', 'status_display',
            'payment_status', 'payment_status_display',
            'customer', 'customer_name', 'customer_is_erased',
            'total_amount', 'amount_paid',
            'item_count', 'items_preview', 'created_at',
        )


class OrderCreateSerializer(serializers.Serializer):
    customer = serializers.UUIDField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, default='', allow_blank=True)
    discount_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, default=0, min_value=Decimal('0'),  # noqa: E501
    )
    shipping_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, default=0, min_value=Decimal('0'),  # noqa: E501
    )
    items = OrderItemCreateSerializer(many=True, required=True)
    status = serializers.ChoiceField(
        choices=['to_prepare', 'shipped'], required=False, default='to_prepare',
    )
    payment_status = serializers.ChoiceField(
        choices=['unpaid', 'partial', 'paid'], required=False, default='unpaid',
    )
    amount_paid = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, default=Decimal('0'), min_value=Decimal('0'),  # noqa: E501
    )

    def validate_items(self, value: list) -> list:
        if not value:
            raise serializers.ValidationError('La commande doit contenir au moins un article.')  # noqa: E501
        return value

    def validate(self, attrs: dict) -> dict:
        if attrs.get('payment_status') == 'partial' and attrs.get('amount_paid', Decimal('0')) <= 0:  # noqa: E501
            raise serializers.ValidationError({
                'amount_paid': 'Le montant reçu doit être supérieur à 0 pour un paiement partiel.',  # noqa: E501
            })
        return attrs


class OrderItemQuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)


class StatusTransitionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=['to_prepare', 'prepared', 'shipped', 'cancelled'])  # noqa: E501


class PaymentUpdateSerializer(serializers.Serializer):
    amount_paid = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
