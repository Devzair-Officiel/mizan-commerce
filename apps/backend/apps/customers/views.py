from uuid import UUID

from django.db import transaction
from django.http import Http404, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils.http import content_disposition_header
from rest_framework import filters, generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.responses import login_locked_response
from apps.accounts.serializers import PasswordConfirmationSerializer
from apps.accounts.services import LoginLocked
from apps.core.pagination import WindowPagination
from apps.core.permissions import HasModulePermission, IsShopAdmin, get_shop
from apps.subscriptions.limits import enforce_customer_limit
from apps.subscriptions.permissions import HasPlanForFeature

HasCustomersModule = HasModulePermission.for_module('customers')
HasExportsPlan = HasPlanForFeature.for_feature('exports')
from . import services  # noqa: E402
from .erasure import CustomerNotFound, erase_customer, plan_customer_erasure  # noqa: E402
from .filters import CustomerOrderingFilter  # noqa: E402
from .models import Customer  # noqa: E402
from .serializers import (  # noqa: E402
    ActivityExportQuerySerializer, CustomerErasurePlanSerializer,
    CustomerListSerializer, CustomerSerializer,
)
from .services import (  # noqa: E402
    ALL_TYPES, CUSTOMER_SEARCH_FIELDS, customer_timeline_sources, customers_with_stats,
)


class CustomerListCreateView(generics.ListCreateAPIView):
    permission_classes = (IsAuthenticated, HasCustomersModule)
    filter_backends = (filters.SearchFilter, CustomerOrderingFilter)
    search_fields = CUSTOMER_SEARCH_FIELDS
    ordering_fields = (
        'name', 'pending_amount', 'paid_amount', 'order_count', 'last_order_at',
        'created_at',
    )
    ordering = ('name',)  # puis le prénom : voir CustomerOrderingFilter

    def get_serializer_class(self):
        return CustomerListSerializer if self.request.method == 'GET' else CustomerSerializer  # noqa: E501

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['shop'] = get_shop(self.request.user)
        return ctx

    def get_queryset(self):
        shop = get_shop(self.request.user)
        return services.filter_customers(
            customers_with_stats(shop), shop, self.request.query_params,
        )

    @transaction.atomic
    def perform_create(self, serializer):
        shop = get_shop(self.request.user)
        enforce_customer_limit(shop)
        serializer.save(shop=shop)


class CustomerSummaryView(APIView):
    """Indicateurs de la page Clients (actifs, à encaisser, nouveaux ce mois-ci)."""
    permission_classes = (IsAuthenticated, HasCustomersModule)

    def get(self, request: Request) -> Response:
        return Response(services.build_customers_summary(get_shop(request.user)))


class CustomerFacetsView(APIView):
    """Nombre de clients par situation, pour le filtre de la liste.

    Reçoit les mêmes paramètres que la liste (recherche comprise).
    """
    permission_classes = (IsAuthenticated, HasCustomersModule)
    search_fields = CUSTOMER_SEARCH_FIELDS

    def get(self, request: Request) -> Response:
        shop = get_shop(request.user)
        qs = filters.SearchFilter().filter_queryset(request, customers_with_stats(shop), self)  # noqa: E501
        return Response(services.build_customer_facets(shop, qs, request.query_params))


class CustomerDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = (IsAuthenticated, HasCustomersModule)
    serializer_class = CustomerSerializer

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['shop'] = get_shop(self.request.user)
        return ctx

    def get_queryset(self):
        return customers_with_stats(get_shop(self.request.user))

    @transaction.atomic
    def perform_update(self, serializer):
        # Réactiver un client reprend un slot de la formule (verrou de la création).
        if serializer.validated_data.get('is_active') and not serializer.instance.is_active:  # noqa: E501
            enforce_customer_limit(get_shop(self.request.user), reactivating=serializer.instance)  # noqa: E501
        serializer.save()

    def perform_destroy(self, instance):
        # Soft delete
        instance.is_active = False
        instance.save(update_fields=['is_active', 'updated_at'])


class CustomerErasureView(APIView):
    """Effacement RGPD d'un client : aperçu (GET), puis effacement immédiat (POST,
    mot de passe redemandé). Propriétaire et administrateurs ; un employé garde la
    désactivation. Client d'une autre boutique : 404, comme un id inconnu."""

    permission_classes = (IsAuthenticated, IsShopAdmin)

    def get(self, request: Request, pk: UUID) -> Response:
        try:
            plan = plan_customer_erasure(get_shop(request.user).pk, pk)
        except CustomerNotFound:
            raise Http404 from None
        if plan.already_erased:
            raise Http404
        return Response(CustomerErasurePlanSerializer(plan).data)

    def post(self, request: Request, pk: UUID) -> Response:
        password = PasswordConfirmationSerializer(
            data=request.data, context={'request': request},
        )
        try:
            password.is_valid(raise_exception=True)
        except LoginLocked as locked:
            return login_locked_response(locked)
        try:
            # Déjà effacé (double envoi) : même réponse, aucune écriture.
            erase_customer(get_shop(request.user).pk, pk, actor=request.user)
        except CustomerNotFound:
            raise Http404 from None
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomerActivityView(APIView):
    permission_classes = (IsAuthenticated, HasCustomersModule)

    def get(self, request: Request, pk) -> Response:
        shop = get_shop(request.user)
        try:
            customer = Customer.objects.get(pk=pk, shop=shop, erased_at__isnull=True)
        except Customer.DoesNotExist:
            return Response({'detail': 'Client introuvable.'}, status=status.HTTP_404_NOT_FOUND)  # noqa: E501

        raw_types = request.query_params.get('types')
        if raw_types:
            requested = {t.strip() for t in raw_types.split(',') if t.strip()}
            unknown = requested - ALL_TYPES
            if unknown:
                return Response(
                    {'detail': f'Types inconnus: {", ".join(sorted(unknown))}.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            types: list[str] | None = list(requested)
        else:
            types = None
        pending_only = request.query_params.get('pending') == 'true'
        # Fenêtre `limit`/`offset` : seuls les événements affichés sont lus.
        paginator = WindowPagination()
        page = paginator.paginate_timeline(
            customer_timeline_sources(customer, types=types, pending_only=pending_only),
            request,
        )
        for it in page:
            it['occurred_at'] = it['occurred_at'].isoformat()
        return paginator.get_paginated_response(page)


def _export_filters(request: Request, pk) -> tuple[Customer, dict]:
    """Client de la boutique (404 sinon) et filtres validés de l'export (400 sinon)."""
    customer = get_object_or_404(
        Customer, pk=pk, shop=get_shop(request.user), erased_at__isnull=True,
    )
    query = ActivityExportQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    return customer, query.validated_data


class CustomerActivityExportView(APIView):
    """Export CSV de l'activité, en flux : mêmes filtres et droits que la timeline."""

    permission_classes = (IsAuthenticated, HasExportsPlan, HasCustomersModule)

    def get(self, request: Request, pk) -> StreamingHttpResponse:
        customer, params = _export_filters(request, pk)
        export = services.export_customer_activity(
            customer, user=request.user, types=params.get('types'),
            date_from=params.get('date_from'), date_to=params.get('date_to'),
            pending_only=params['pending'], lang=params.get('lang'),
        )
        response = StreamingHttpResponse(export.rows, content_type='text/csv; charset=utf-8')  # noqa: E501
        response['Content-Disposition'] = content_disposition_header(True, export.filename)  # noqa: E501
        return response


class CustomerActivityExportSummaryView(APIView):
    """Nombre de lignes de l'export par type, avant le téléchargement."""

    permission_classes = (IsAuthenticated, HasExportsPlan, HasCustomersModule)

    def get(self, request: Request, pk) -> Response:
        customer, params = _export_filters(request, pk)
        period = services.local_period(
            customer.shop, params.get('date_from'), params.get('date_to'),
        )
        return Response({
            'counts': services.activity_counts(customer, period, params['pending']),
        })
