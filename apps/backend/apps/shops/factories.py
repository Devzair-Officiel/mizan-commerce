import uuid
from datetime import timedelta

import factory
from django.utils import timezone
from factory.django import DjangoModelFactory

from apps.accounts.factories import UserFactory
from apps.shops.models import DataRequest, Shop, ShopMember


class ShopFactory(DjangoModelFactory):
    class Meta:
        model = Shop
        django_get_or_create = ('name',)

    name = factory.Faker('company', locale='fr_FR')
    currency = 'EUR'
    country = 'FR'
    timezone = 'Europe/Paris'


class ShopMemberFactory(DjangoModelFactory):
    class Meta:
        model = ShopMember
        django_get_or_create = ('shop', 'user')

    shop = factory.SubFactory(ShopFactory)
    user = factory.SubFactory(UserFactory)
    role = 'owner'
    permissions = factory.LazyFunction(list)


class DataRequestFactory(DjangoModelFactory):
    """Export prêt par défaut ; passer `shop_id` et `requester_id` réels."""

    class Meta:
        model = DataRequest

    id = factory.LazyFunction(uuid.uuid4)
    kind = DataRequest.Kind.EXPORT
    shop_id = factory.LazyFunction(uuid.uuid4)
    requester_id = factory.LazyFunction(uuid.uuid4)
    status = DataRequest.Status.COMPLETED
    finished_at = factory.LazyFunction(timezone.now)
    expires_at = factory.LazyFunction(lambda: timezone.now() + timedelta(hours=48))
    size_bytes = 1024
    object_key = factory.LazyAttribute(lambda o: f'exports/{o.shop_id}/{o.id}.zip')


class ShopDeletionFactory(DjangoModelFactory):
    """Suppression programmée, échéance passée ; passer `shop_id` et
    `requester_id` réels."""

    class Meta:
        model = DataRequest

    id = factory.LazyFunction(uuid.uuid4)
    kind = DataRequest.Kind.SHOP_DELETION
    shop_id = factory.LazyFunction(uuid.uuid4)
    requester_id = factory.LazyFunction(uuid.uuid4)
    status = DataRequest.Status.SCHEDULED
    due_at = factory.LazyFunction(lambda: timezone.now() - timedelta(minutes=1))
