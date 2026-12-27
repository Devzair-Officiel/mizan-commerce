from decimal import Decimal

from django.db import transaction
from rest_framework import generics, filters, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.pagination import WindowPagination
from apps.core.permissions import HasModulePermission, get_shop
from apps.subscriptions.permissions import HasPlanForFeature

HasOrdersModule = HasModulePermission.for_module('orders')
HasOrdersPlan = HasPlanForFeature.for_feature('orders')
from apps.customers.models import Customer  # noqa: E402
from apps.products.models import ProductVariant  # noqa: E402
from apps.stock.errors import StockRuleError  # noqa: E402
from apps.notes.models import Note  # noqa: E402
from . import services  # noqa: E402
from .errors import OrderTotalError  # noqa: E402
from .filters import ORDER_SEARCH_FIELDS, OrderOrderingFilter, annotate_ranks  # noqa: E402
from .models import Order, OrderItem  # noqa: E402
from .serializers import (  # noqa: E402
    OrderSerializer, OrderListSerializer, OrderCreateSerializer,
    OrderItemSerializer, OrderItemCreateSerializer,
    OrderItemQuantitySerializer, StatusTransitionSerializer, PaymentUpdateSerializer,
)


class OrderListCreateView(generics.ListAPIView):
    permission_classes = (IsAuthenticated, HasOrdersPlan, HasOrdersModule)
    filter_backends = (filters.SearchFilter, OrderOrderingFilter)
    search_fields = ORDER_SEARCH_FIELDS
    ordering_fields = (
        'order_number', 'customer__name', 'created_at', 'total_amount',
        'status', 'payment_status',
    )
    ordering = ('-created_at',)

    def get_serializer_class(self):
        return OrderListSerializer

    def get_queryset(self):
        shop = get_shop(self.request.user)
        qs = annotate_ranks(
            Order.objects.filter(shop=shop).select_related('customer').prefetch_related('items'),  # noqa: E501
        )
        return services.filter_orders(qs, shop, self.request.query_params)

    def post(self, request, *args, **kwargs):
        shop = get_shop(request.user)
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        customer = None
        if d.get('customer'):
            try:
                customer = Customer.objects.get(
                    pk=d['customer'], shop=shop, erased_at__isnull=True
                )
            except Customer.DoesNotExist:
                return Response({'customer': 'Client introuvable.'}, status=status.HTTP_400_BAD_REQUEST)  # noqa: E501

        # Le try enveloppe la transaction : sur un refus du stock (stock commun vendu
        # directement, ou qui ne se retranche pas exactement) ou d'un total négatif,
        # tout est annulé avant la 400. Toute autre ValueError reste une 500.
        try:
            order = self._create(shop, request.user, customer, d)
        except (StockRuleError, OrderTotalError) as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        order.refresh_from_db()
        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)

    @staticmethod
    def _create(shop, user, customer, d: dict) -> Order:
        """Commande, lignes, paiement, réservation et statut, en une transaction."""
        with transaction.atomic():
            order = services.create_order(
                shop=shop, user=user, customer=customer,
                discount=d['discount_amount'], shipping=d['shipping_amount'],
            )

            for item_data in d.get('items', []):
                variant = None
                if item_data.get('variant'):
                    try:
                        variant = (
                            ProductVariant.objects
                            .select_related('product')
                            .get(pk=item_data['variant'], shop=shop, is_active=True, product__is_active=True)  # noqa: E501
                        )
                    except ProductVariant.DoesNotExist:
                        raise ValidationError({'items': f"Variante {item_data['variant']} introuvable."})  # noqa: E501
                services.add_item(
                    order,
                    variant=variant,
                    quantity=item_data['quantity'],
                    unit_price=item_data.get('unit_price'),
                    product_name=item_data.get('product_name'),
                )

            order.refresh_from_db()
            services.check_total(order)

            payment_status = d.get('payment_status', 'unpaid')
            if payment_status == 'paid':
                services.update_payment(order, order.total_amount, user=user)
            elif payment_status == 'partial':
                amount_paid = d.get('amount_paid', Decimal('0'))
                if amount_paid > order.total_amount:
                    raise ValidationError({
                        'amount_paid': 'Le montant reçu ne peut pas dépasser le total.',
                    })
                services.update_payment(order, amount_paid, user=user)

            # Réserve le stock (ordre déjà en to_prepare par défaut)
            services.reserve_stock(order, user)

            target_status = d.get('status', 'to_prepare')
            if target_status == 'shipped':
                if shop.fulfillment_mode == 'delivery':
                    services.transition_status(order, 'prepared', user)
                services.transition_status(order, 'shipped', user)

            initial_note = (d.get('notes') or '').strip()
            if initial_note:
                Note.objects.create(
                    shop=shop, order=order, author=user, content=initial_note,
                )
        return order


class OrderSummaryView(APIView):
    """Indicateurs de la page Commandes (à traiter, à encaisser, mois en cours)."""
    permission_classes = (IsAuthenticated, HasOrdersPlan, HasOrdersModule)

    def get(self, request):
        return Response(services.build_orders_summary(get_shop(request.user)))


class OrderFacetsView(APIView):
    """Nombre de commandes par statut et par paiement, pour les menus de filtre.

    Reçoit les mêmes paramètres que la liste (recherche comprise).
    """
    permission_classes = (IsAuthenticated, HasOrdersPlan, HasOrdersModule)
    search_fields = ORDER_SEARCH_FIELDS

    def get(self, request):
        shop = get_shop(request.user)
        qs = filters.SearchFilter().filter_queryset(request, Order.objects.filter(shop=shop), self)  # noqa: E501
        return Response(services.build_order_facets(shop, qs, request.query_params))


class OrderDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = (IsAuthenticated, HasOrdersPlan, HasOrdersModule)
    serializer_class = OrderSerializer

    def get_queryset(self):
        shop = get_shop(self.request.user)
        return (
            Order.objects.filter(shop=shop)
            .select_related('customer', 'created_by', 'updated_by')
            .prefetch_related('items')
        )

    def perform_destroy(self, instance):
        raise Exception("Suppression interdite. Utilisez l'annulation.")

    def update(self, request, *args, **kwargs):
        # Seuls discount, shipping et customer sont modifiables directement
        order = self.get_object()
        allowed_fields = {'discount_amount', 'shipping_amount', 'customer'}
        data = {k: v for k, v in request.data.items() if k in allowed_fields}
        serializer = self.get_serializer(order, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            order = services.update_order_details(order, serializer.validated_data)
        except ValueError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(OrderSerializer(order).data)


class OrderStatusView(APIView):
    """Change le statut d'une commande avec toutes les règles métier associées."""
    permission_classes = (IsAuthenticated, HasOrdersPlan, HasOrdersModule)

    def post(self, request, pk):
        shop = get_shop(request.user)
        try:
            order = Order.objects.get(pk=pk, shop=shop)
        except Order.DoesNotExist:
            return Response({'detail': 'Commande introuvable.'}, status=status.HTTP_404_NOT_FOUND)  # noqa: E501

        serializer = StatusTransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            order = services.transition_status(order, serializer.validated_data['status'], request.user)  # noqa: E501
        except ValueError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(OrderSerializer(order).data)


class OrderPaymentView(APIView):
    """Met à jour le montant payé et le statut de paiement."""
    permission_classes = (IsAuthenticated, HasOrdersPlan, HasOrdersModule)

    def post(self, request, pk):
        shop = get_shop(request.user)
        try:
            order = Order.objects.get(pk=pk, shop=shop)
        except Order.DoesNotExist:
            return Response({'detail': 'Commande introuvable.'}, status=status.HTTP_404_NOT_FOUND)  # noqa: E501

        if order.status == 'cancelled':
            return Response({'detail': "Impossible de modifier le paiement d'une commande annulée."}, status=status.HTTP_400_BAD_REQUEST)  # noqa: E501

        serializer = PaymentUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = services.update_payment(
            order, serializer.validated_data['amount_paid'], user=request.user,
        )
        return Response(OrderSerializer(order).data)


class OrderActivityView(APIView):
    """Retourne la timeline d'activité d'une commande (création, statuts, paiements, notes)."""  # noqa: E501
    permission_classes = (IsAuthenticated, HasOrdersPlan, HasOrdersModule)

    def get(self, request, pk):
        shop = get_shop(request.user)
        try:
            order = Order.objects.get(pk=pk, shop=shop)
        except Order.DoesNotExist:
            return Response({'detail': 'Commande introuvable.'}, status=status.HTTP_404_NOT_FOUND)  # noqa: E501

        raw_types = request.query_params.get('types')
        types: set[str] | None = None
        if raw_types:
            types = {t.strip() for t in raw_types.split(',') if t.strip()}
            unknown = types - services.ORDER_EVENT_TYPES
            if unknown:
                return Response(
                    {'detail': f'Types inconnus: {", ".join(sorted(unknown))}.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        # Fenêtre `limit`/`offset` : seuls les événements affichés sont lus.
        paginator = WindowPagination()
        page = paginator.paginate_timeline(services.order_timeline_sources(order, types), request)  # noqa: E501
        return paginator.get_paginated_response(page)


class OrderItemCreateView(APIView):
    """Ajoute un article à une commande en brouillon."""
    permission_classes = (IsAuthenticated, HasOrdersPlan, HasOrdersModule)

    def post(self, request, pk):
        shop = get_shop(request.user)
        try:
            order = Order.objects.get(pk=pk, shop=shop)
        except Order.DoesNotExist:
            return Response({'detail': 'Commande introuvable.'}, status=status.HTTP_404_NOT_FOUND)  # noqa: E501

        serializer = OrderItemCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        variant = None
        if d.get('variant'):
            try:
                variant = (
                    ProductVariant.objects
                    .select_related('product')
                    .get(pk=d['variant'], shop=shop, is_active=True, product__is_active=True)  # noqa: E501
                )
            except ProductVariant.DoesNotExist:
                return Response({'detail': 'Variante introuvable.'}, status=status.HTTP_404_NOT_FOUND)  # noqa: E501

        try:
            item = services.add_item(
                order,
                variant=variant,
                quantity=d['quantity'],
                unit_price=d.get('unit_price'),
                product_name=d.get('product_name'),
                user=request.user,
            )
        except ValueError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(OrderItemSerializer(item).data, status=status.HTTP_201_CREATED)


class OrderItemUpdateView(APIView):
    """PATCH → met à jour la quantité / DELETE → retire l'article (commande en brouillon)."""  # noqa: E501
    permission_classes = (IsAuthenticated, HasOrdersPlan, HasOrdersModule)

    def _get_objects(self, request, pk, item_pk):
        shop = get_shop(request.user)
        try:
            order = Order.objects.get(pk=pk, shop=shop)
            item = OrderItem.objects.get(pk=item_pk, order=order)
        except (Order.DoesNotExist, OrderItem.DoesNotExist):
            return None, None
        return order, item

    def patch(self, request, pk, item_pk):
        order, item = self._get_objects(request, pk, item_pk)
        if order is None:
            return Response({'detail': 'Introuvable.'}, status=status.HTTP_404_NOT_FOUND)  # noqa: E501
        serializer = OrderItemQuantitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item = services.update_item_quantity(order, item, serializer.validated_data['quantity'], user=request.user)  # noqa: E501
        except ValueError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(OrderItemSerializer(item).data)

    def delete(self, request, pk, item_pk):
        order, item = self._get_objects(request, pk, item_pk)
        if order is None:
            return Response({'detail': 'Introuvable.'}, status=status.HTTP_404_NOT_FOUND)  # noqa: E501
        try:
            services.remove_item(order, item, user=request.user)
        except ValueError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)
