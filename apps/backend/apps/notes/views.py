from uuid import UUID

from django.db import transaction
from django.utils import timezone
from rest_framework import generics, filters, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import HasModulePermission, IsShopAdmin, get_member, get_shop
from apps.customers.services import lock_active_customer
from .models import Note, Reminder
from .serializers import (
    ORDER_CUSTOMER_ERASED, AssigneeSerializer, NoteSerializer, ReminderSerializer,
    ReminderSettingsSerializer,
)
from .services import (
    REMINDER_SCOPES, assignable_members, delete_reminder, filter_reminders,
    get_reminder_settings, reminder_counts, reminders_in_scope,
)

# Rappels : propriétaire et administrateurs, employés à qui le module est accordé.
HasRemindersModule = HasModulePermission.for_module('reminders')


def _linked_customers(serializer) -> set[UUID]:
    """Clients de la ligne, avant et après : directs ou par la commande."""
    instance, data = serializer.instance, serializer.validated_data
    ids = set()
    if (customer := data.get('customer')) is not None:
        ids.add(customer.pk)
    if (order := data.get('order')) is not None:
        ids.add(order.customer_id)
    if instance is not None:
        ids.add(instance.customer_id)
        if instance.order_id:
            ids.add(instance.order.customer_id)
    return ids - {None}


def _save_attached(serializer, **kwargs) -> None:
    """Enregistre une note ou un rappel sous le verrou de ses clients (ancien et
    nouveau, directs ou par la commande), pris avant la ligne comme le fait
    l'effacement. Une ligne supprimée entre-temps répond 404 : `save()` ne la
    recrée jamais. Puis un client effacé entre la validation et l'écriture est
    refusé, direct ou par la commande à laquelle la ligne reste rattachée."""
    instance, data = serializer.instance, serializer.validated_data
    shop_id = instance.shop_id if instance is not None else kwargs['shop'].pk
    customer = data.get('customer', getattr(instance, 'customer', None))
    order = data.get('order', getattr(instance, 'order', None))
    with transaction.atomic():
        erased = {
            customer_id
            for customer_id in sorted(_linked_customers(serializer))
            if not lock_active_customer(customer_id, shop_id)
        }
        if instance is not None:
            rows = type(instance).objects.select_for_update().filter(pk=instance.pk, shop_id=shop_id)  # noqa: E501
            if not rows.values_list('pk', flat=True):
                raise NotFound()
        if customer is not None and customer.pk in erased:
            raise ValidationError({'customer': ['Client introuvable.']})
        if order is not None and order.customer_id in erased:
            raise ValidationError({'order': [ORDER_CUSTOMER_ERASED]})
        serializer.save(**kwargs)


def _locked_reminder(shop_id, pk) -> Reminder | None:
    """Rappel relu sous verrou, dans la transaction de l'appelant ; None s'il a
    disparu entre-temps (effacement du client) : 404, jamais d'écriture."""
    return Reminder.objects.select_for_update().exclude(status='dismissed').filter(pk=pk, shop_id=shop_id).first()  # noqa: E501


class NoteListCreateView(generics.ListCreateAPIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = NoteSerializer
    filter_backends = (filters.OrderingFilter,)
    # `-id` départage les notes de même date : fenêtres `offset` stables.
    ordering = ('-created_at', '-id')

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['shop'] = get_shop(self.request.user)
        return ctx

    def get_queryset(self):
        shop = get_shop(self.request.user)
        qs = Note.objects.filter(shop=shop).select_related('author', 'customer', 'order')  # noqa: E501
        if customer_id := self.request.query_params.get('customer'):
            qs = qs.filter(customer_id=customer_id)
        if order_id := self.request.query_params.get('order'):
            qs = qs.filter(order_id=order_id)
        return qs

    def perform_create(self, serializer):
        _save_attached(serializer, shop=get_shop(self.request.user), author=self.request.user)  # noqa: E501


class NoteDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = NoteSerializer

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['shop'] = get_shop(self.request.user)
        return ctx

    def get_queryset(self):
        return Note.objects.filter(shop=get_shop(self.request.user))

    def perform_update(self, serializer):
        _save_attached(serializer)


class ReminderListCreateView(generics.ListCreateAPIView):
    permission_classes = (IsAuthenticated, HasRemindersModule)
    serializer_class = ReminderSerializer
    filter_backends = (filters.OrderingFilter,)
    ordering_fields = ('due_at', 'done_at')
    # `id` départage les rappels de même échéance : pages « Voir plus » stables.
    ordering = ('due_at', 'id')

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['shop'] = get_shop(self.request.user)
        return ctx

    def get_queryset(self):
        """`scope` : todo | upcoming | done (sans : tous ceux en attente).
        `customer`, `order` et `category` : rappels d'une fiche, relance existante.
        `for` : me | team | identifiant d'un membre. `search` : titre ou client."""
        params = self.request.query_params
        scope = params.get('scope')
        if scope and scope not in REMINDER_SCOPES:
            raise ValidationError({'scope': 'Onglet inconnu.'})
        member = get_member(self.request.user)
        qs = filter_reminders(reminders_in_scope(member.shop, scope), params, member)
        return qs.select_related('author', 'customer', 'order', 'assigned_to__user')

    def perform_create(self, serializer):
        _save_attached(serializer, shop=get_shop(self.request.user), author=self.request.user)  # noqa: E501


class ReminderSummaryView(APIView):
    """Compteurs de la page Rappels (onglets, en-tête, groupes à venir), avec les
    mêmes filtres que la liste."""
    permission_classes = (IsAuthenticated, HasRemindersModule)

    def get(self, request):
        member = get_member(request.user)
        qs = Reminder.objects.filter(shop=member.shop).exclude(status='dismissed')
        qs = filter_reminders(qs, request.query_params, member)
        return Response(reminder_counts(qs, member.shop))


class ReminderDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = (IsAuthenticated, HasRemindersModule)
    serializer_class = ReminderSerializer

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['shop'] = get_shop(self.request.user)
        return ctx

    def get_queryset(self):
        # Un rappel automatique supprimé reste en base (`dismissed`) : introuvable.
        return Reminder.objects.filter(shop=get_shop(self.request.user)).exclude(status='dismissed')  # noqa: E501

    def perform_update(self, serializer):
        _save_attached(serializer)

    @transaction.atomic
    def perform_destroy(self, instance):
        if (reminder := _locked_reminder(instance.shop_id, instance.pk)) is None:
            raise NotFound()
        delete_reminder(reminder)


class ReminderDoneView(APIView):
    """Marque un rappel comme terminé."""
    permission_classes = (IsAuthenticated, HasRemindersModule)

    @transaction.atomic
    def post(self, request, pk):
        shop = get_shop(request.user)
        if (reminder := _locked_reminder(shop.pk, pk)) is None:
            return Response({'detail': 'Rappel introuvable.'}, status=status.HTTP_404_NOT_FOUND)  # noqa: E501
        reminder.status = 'done'
        reminder.done_at = timezone.now()
        reminder.save(update_fields=['status', 'done_at', 'updated_at'])
        return Response(ReminderSerializer(reminder, context={'shop': shop}).data)


class ReminderReopenView(APIView):
    """Remet un rappel en attente."""
    permission_classes = (IsAuthenticated, HasRemindersModule)

    @transaction.atomic
    def post(self, request, pk):
        shop = get_shop(request.user)
        if (reminder := _locked_reminder(shop.pk, pk)) is None:
            return Response({'detail': 'Rappel introuvable.'}, status=status.HTTP_404_NOT_FOUND)  # noqa: E501
        reminder.status = 'pending'
        reminder.done_at = None
        reminder.save(update_fields=['status', 'done_at', 'updated_at'])
        return Response(ReminderSerializer(reminder, context={'shop': shop}).data)


class ReminderAssigneeListView(generics.ListAPIView):
    """Membres à qui attribuer un rappel : ceux qui ont accès aux rappels."""
    permission_classes = (IsAuthenticated, HasRemindersModule)
    serializer_class = AssigneeSerializer
    pagination_class = None

    def get_queryset(self):
        return assignable_members(get_shop(self.request.user))


class IsShopAdminOrReadOnly(IsShopAdmin):
    def has_permission(self, request, view) -> bool:
        return request.method in SAFE_METHODS or super().has_permission(request, view)


class ReminderSettingsView(generics.RetrieveUpdateAPIView):
    """Rappels automatiques : lus par les membres qui ont les rappels, modifiés par
    le propriétaire et les administrateurs."""
    permission_classes = (IsAuthenticated, HasRemindersModule, IsShopAdminOrReadOnly)
    serializer_class = ReminderSettingsSerializer
    http_method_names = ('get', 'patch')

    def get_object(self):
        return get_reminder_settings(get_shop(self.request.user))
