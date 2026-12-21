import secrets

import factory
from django.utils import timezone
from factory.django import DjangoModelFactory

from apps.customers.factories import CustomerFactory
from apps.invoices.factories import InvoiceFactory
from apps.shops.factories import ShopFactory

from .document_link import VALIDITY, hash_token
from .models import DocumentEmail, DocumentShareLink, MessageSettings, PreparedMessage


class PreparedMessageFactory(DjangoModelFactory):
    class Meta:
        model = PreparedMessage

    shop = factory.SubFactory(ShopFactory)
    customer = factory.SubFactory(CustomerFactory, shop=factory.SelfAttribute('..shop'))
    template_type = PreparedMessage.TemplateType.ORDER_CONFIRMATION
    context_type = PreparedMessage.ContextType.NONE
    context_id = None
    recipient_name = factory.LazyAttribute(lambda o: o.customer.name if o.customer else '')  # noqa: E501
    recipient_phone = factory.LazyAttribute(lambda o: o.customer.phone if o.customer else '')  # noqa: E501
    message = factory.Faker('paragraph', nb_sentences=3, locale='fr_FR')
    status = PreparedMessage.Status.PREPARED


class MessageSettingsFactory(DjangoModelFactory):
    class Meta:
        model = MessageSettings
        django_get_or_create = ('shop',)

    shop = factory.SubFactory(ShopFactory)
    tone = MessageSettings.Tone.WARM
    custom_texts = factory.LazyFunction(dict)


class DocumentEmailFactory(DjangoModelFactory):
    """Envoi remis d'une facture émise de la même boutique ; message déjà vidé."""

    class Meta:
        model = DocumentEmail

    class Params:
        document = factory.SubFactory(
            InvoiceFactory, shop=factory.SelfAttribute('..shop'), issued=True
        )

    shop = factory.SubFactory(ShopFactory)
    document_kind = DocumentEmail.DocumentKind.INVOICE
    document_id = factory.SelfAttribute('document.pk')
    document_number = factory.SelfAttribute('document.number')
    sent_by = None
    to_email = factory.Faker('email')
    reply_to = factory.Faker('email')
    subject = factory.LazyAttribute(lambda o: f'Facture {o.document_number}')
    message = ''
    status = DocumentEmail.Status.SENT
    attempts = 1
    sent_at = factory.LazyFunction(timezone.now)


class DocumentShareLinkFactory(DjangoModelFactory):
    """Lien actif vers une facture émise de la même boutique ; `token` (paramètre)
    est le jeton en clair, seule son empreinte est enregistrée."""

    class Meta:
        model = DocumentShareLink

    class Params:
        document = factory.SubFactory(
            InvoiceFactory, shop=factory.SelfAttribute('..shop'), issued=True
        )
        token = factory.LazyFunction(lambda: secrets.token_urlsafe(32))

    shop = factory.SubFactory(ShopFactory)
    document_kind = DocumentEmail.DocumentKind.INVOICE
    document_id = factory.SelfAttribute('document.pk')
    token_hash = factory.LazyAttribute(lambda o: hash_token(o.token))
    created_by = None
    expires_at = factory.LazyFunction(lambda: timezone.now() + VALIDITY)
