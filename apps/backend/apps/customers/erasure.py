"""Effacement RGPD d'un client (bouton de la fiche client et commande `erase_customer`).

Le client reste en base pour ses commandes et sa fiche de fidélité : identité
vidée, nom remplacé par `ERASED_CUSTOMER_NAME`. Factures, avoirs et devis
facturés restent tels quels (obligation comptable), instantané acheteur compris ;
les autres devis perdent leur instantané acheteur.
Le reste de ce qui le désigne est supprimé ou anonymisé ; le détail champ par
champ est dans `docs/exploitation/rgpd.md`.

Un seul point d'entrée par usage : `plan_customer_erasure` (simulation, aucune
écriture) et `erase_customer` (une transaction). Ni l'un ni l'autre ne renvoie
le nom du client : ids et nombres seulement.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from uuid import UUID

from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.comms.models import DocumentEmail, DocumentShareLink, PreparedMessage
from apps.core.audit import log_action
from apps.core.models import AuditLog
from apps.invoices.drafts import BUYER_FIELDS
from apps.invoices.models import Invoice, InvoiceLine
from apps.loyalty.models import LoyaltyTransaction
from apps.notes.models import Note, Reminder
from apps.orders.models import Order
from apps.quotes.models import Quote
from apps.zakat.models import ZakatCalculation

from .models import ERASED_CUSTOMER_NAME, Customer

logger = logging.getLogger(__name__)

# Champs d'identité vidés ; `name` est remplacé, pas vidé (champ obligatoire).
_IDENTITY_FIELDS = (
    'first_name',
    'siren',
    'phone',
    'email',
    'address_line',
    'city',
    'postal_code',
    'country',
    'notes',
)
# Préfixe de la trace d'un brouillon supprimé (`invoices.drafts.delete_draft_invoice`).
_DRAFT_LOG_PREFIX = 'Brouillon'


class CustomerNotFound(Exception):
    """Aucun client de cet id dans cette boutique."""


@dataclass
class ErasurePlan:
    """Ce que l'effacement touche : ids et nombres, jamais un nom."""

    shop_id: UUID
    customer_id: UUID
    already_erased: bool
    counts: dict[str, int] = field(default_factory=dict)
    # Brouillons de facture sans numéro, supprimés avec leurs lignes.
    draft_invoice_ids: list[UUID] = field(default_factory=list)
    # À signaler avant d'agir : factures émises non payées, commandes à encaisser.
    unpaid_invoice_numbers: list[str] = field(default_factory=list)
    unpaid_order_numbers: list[str] = field(default_factory=list)


def _get_customer(shop_id: UUID, customer_id: UUID, *, lock: bool) -> Customer:
    qs = Customer.objects.filter(pk=customer_id, shop_id=shop_id)
    customer = (qs.select_for_update() if lock else qs).first()
    if customer is None:
        raise CustomerNotFound()
    return customer


def _document_ids(customer: Customer) -> dict[str, list[UUID]]:
    """Factures (avoirs compris) et devis du client, par `document_kind`."""
    shop_id = customer.shop_id
    return {
        DocumentEmail.DocumentKind.INVOICE: list(
            Invoice.objects.filter(shop_id=shop_id, customer=customer).values_list(
                'pk', flat=True
            )
        ),
        DocumentEmail.DocumentKind.QUOTE: list(
            Quote.objects.filter(shop_id=shop_id, customer=customer).values_list(
                'pk', flat=True
            )
        ),
    }


def _documents_q(documents: dict[str, list[UUID]]) -> Q:
    query = Q(pk__in=[])
    for kind, ids in documents.items():
        query |= Q(document_kind=kind, document_id__in=ids)
    return query


def _prepared_messages_q(customer: Customer, orders: QuerySet) -> Q:
    """Messages du client, et ceux préparés depuis une de ses commandes ou sa fiche
    sans lui être rattachés."""
    context = PreparedMessage.ContextType
    return (
        Q(customer=customer)
        | Q(context_type=context.ORDER, context_id__in=orders)
        | Q(context_type=context.CUSTOMER, context_id=customer.pk)
    )


def _querysets(customer: Customer) -> dict[str, QuerySet]:
    """Lignes touchées, par libellé du rapport ; toutes scopées à la boutique."""
    shop_id = customer.shop_id
    documents = _document_ids(customer)
    emails = DocumentEmail.objects.filter(shop_id=shop_id).filter(
        _documents_q(documents)
        | (Q(to_email__iexact=customer.email) if customer.email else Q(pk__in=[]))
    )
    orders = Order.objects.filter(shop_id=shop_id, customer=customer).values('pk')
    # Notes et rappels du client, et ceux d'une de ses commandes sans client.
    attached = Q(customer=customer) | Q(customer__isnull=True, order__in=orders)
    return {
        'notes': Note.objects.filter(attached, shop_id=shop_id),
        'reminders': Reminder.objects.filter(attached, shop_id=shop_id),
        'prepared_messages': PreparedMessage.objects.filter(shop_id=shop_id).filter(
            _prepared_messages_q(customer, orders)
        ),
        'document_emails': emails,
        'share_links_revoked': DocumentShareLink.objects.filter(
            shop_id=shop_id, revoked_at__isnull=True
        ).filter(_documents_q(documents)),
        'loyalty_notes': LoyaltyTransaction.objects.filter(
            shop_id=shop_id, card__customer=customer
        ).exclude(note=''),
        'draft_invoices': Invoice.objects.filter(
            shop_id=shop_id,
            customer=customer,
            status=Invoice.STATUS_DRAFT,
            number='',
        ),
        # Devis non facturés (ou par un brouillon, supprimé avec le client) :
        # instantané acheteur et nom d'acceptation vidés. `presentation` ne
        # porte que des données du vendeur : intacte.
        'quotes_anonymized': Quote.objects.filter(
            Q(invoice__isnull=True)
            | Q(invoice__status=Invoice.STATUS_DRAFT, invoice__number=''),
            shop_id=shop_id,
            customer=customer,
        ),
        'audit_rows': AuditLog.objects.filter(
            shop_id=shop_id, model_name='Customer', object_id=str(customer.pk)
        ),
    }


def _order_ids(customer: Customer) -> set[str]:
    return {
        str(pk)
        for pk in Order.objects.filter(
            shop_id=customer.shop_id, customer=customer
        ).values_list('pk', flat=True)
    }


def _zakat_calculations(
    customer: Customer, order_ids: set[str], *, lock: bool = False
) -> list[ZakatCalculation]:
    """Fiches dont une créance vient d'une commande du client (libellé = son nom).

    `lock` : toutes les fiches de la boutique, verrouillées par id avant d'être
    lues ; une écriture conditionnelle d'un membre (`zakat.services`) attend la
    fin de l'effacement, puis ne trouve plus sa version (409). Ce verrou de
    version suffit pour les modifications, sans verrou du client : la fiche
    relue après le 409 porte « Client supprimé ». Il ne couvre pas une création
    (aucune ligne à verrouiller) : voir la limite dans docs/exploitation/rgpd.md.
    """
    calculations = ZakatCalculation.objects.filter(shop_id=customer.shop_id)
    if lock:
        calculations = calculations.select_for_update().order_by('pk')
    return [
        calc
        for calc in calculations
        if any(str(item.get('order_id')) in order_ids for item in calc.receivable_items)
    ]


def _draft_logs(customer: Customer) -> QuerySet:
    """Traces de brouillons supprimés qui portent le nom du client.

    Lignes écrites avant le lot 12b seulement : `delete_draft_invoice` écrit
    désormais « Brouillon » seul, et la migration `core.0019` a nettoyé les
    anciennes. Filet par le nom, faute de mieux : la ligne ne porte que l'id du
    brouillon, jamais celui du client.
    """
    return AuditLog.objects.filter(
        shop_id=customer.shop_id,
        action='invoice_draft_deleted',
        object_repr__iexact=f'{_DRAFT_LOG_PREFIX} {customer.display_name}',
    )


def plan_customer_erasure(shop_id: UUID, customer_id: UUID) -> ErasurePlan:
    """Simulation : ce que `erase_customer` ferait, sans rien écrire."""
    customer = _get_customer(shop_id, customer_id, lock=False)
    plan = ErasurePlan(
        shop_id=customer.shop_id,
        customer_id=customer.pk,
        already_erased=customer.is_erased,
    )
    if customer.is_erased:
        return plan
    querysets = _querysets(customer)
    plan.counts = {label: qs.count() for label, qs in querysets.items()}
    plan.counts['zakat_calculations'] = len(
        _zakat_calculations(customer, _order_ids(customer))
    )
    plan.counts['draft_logs'] = _draft_logs(customer).count()
    plan.draft_invoice_ids = list(
        querysets['draft_invoices'].values_list('pk', flat=True)
    )
    plan.unpaid_invoice_numbers = list(
        Invoice.objects.filter(
            shop_id=customer.shop_id,
            customer=customer,
            kind=Invoice.KIND_INVOICE,
            status=Invoice.STATUS_ISSUED,
        ).values_list('number', flat=True)
    )
    plan.unpaid_order_numbers = list(
        Order.objects.filter(shop_id=customer.shop_id, customer=customer)
        .exclude(payment_status='paid')
        .exclude(status='cancelled')
        .values_list('order_number', flat=True)
    )
    return plan


def _anonymize_zakat(customer: Customer, order_ids: set[str]) -> None:
    for calc in _zakat_calculations(customer, order_ids, lock=True):
        for item in calc.receivable_items:
            if str(item.get('order_id')) in order_ids:
                item['label'] = ERASED_CUSTOMER_NAME
        # Version incrémentée sous verrou : une fiche ouverte avant l'effacement
        # ne réécrit pas l'ancien libellé (409 au prochain enregistrement).
        calc.version += 1
        calc.save(update_fields=['receivable_items', 'version', 'updated_at'])


def _anonymize_audit(customer: Customer, rows: QuerySet) -> None:
    # Les lignes récentes ne portent plus le nom (voir `test_audit_privacy`) :
    # ce nettoyage vise les lignes écrites avant le lot 12b.
    for row in rows:
        row.object_repr = ERASED_CUSTOMER_NAME
        row.changes.pop('name', None)
        row.save(update_fields=['object_repr', 'changes'])
    _draft_logs(customer).update(object_repr=_DRAFT_LOG_PREFIX)


@transaction.atomic
def erase_customer(
    shop_id: UUID, customer_id: UUID, *, actor: User | None = None
) -> ErasurePlan:
    """Efface un client de la boutique `shop_id`. Sans effet s'il l'est déjà.

    `actor` : membre à l'origine de l'effacement, pour le journal ; aucun depuis
    la commande `erase_customer`.
    """
    customer = _get_customer(shop_id, customer_id, lock=True)
    plan = plan_customer_erasure(shop_id, customer_id)
    if plan.already_erased:
        return plan
    now = timezone.now()
    order_ids = _order_ids(customer)
    querysets = _querysets(customer)
    # Le nom d'abord : les traces du journal se retrouvent par l'ancien nom.
    _anonymize_audit(customer, querysets['audit_rows'])
    querysets['notes'].delete()
    querysets['reminders'].delete()
    querysets['prepared_messages'].delete()
    querysets['document_emails'].delete()
    querysets['share_links_revoked'].update(revoked_at=now)
    querysets['loyalty_notes'].update(note='')
    drafts = list(querysets['draft_invoices'].select_for_update())
    InvoiceLine.objects.filter(invoice__in=drafts).delete()
    # Un devis facturé par ce brouillon redevient « accepté » (`reopen_quote`) :
    # il est anonymisé juste après, comme les autres. `updated_at` change : un
    # brouillon de devis ouvert ailleurs est périmé (409 à l'enregistrement).
    Invoice.objects.filter(pk__in=[draft.pk for draft in drafts]).delete()
    querysets['quotes_anonymized'].update(
        **{**dict.fromkeys(BUYER_FIELDS, ''), 'buyer_name': ERASED_CUSTOMER_NAME},
        accepted_name='',
        updated_at=now,
    )
    _anonymize_zakat(customer, order_ids)
    for name in _IDENTITY_FIELDS:
        setattr(customer, name, '')
    customer.name = ERASED_CUSTOMER_NAME
    customer.is_active = False
    customer.erased_at = now
    customer.save()
    # Après l'anonymisation des anciennes lignes : celle-ci n'a jamais porté le nom.
    log_action(
        shop_id=shop_id,
        user=actor,
        action='customer_erased',
        model_name='Customer',
        obj_id=customer.pk,
        obj_repr=ERASED_CUSTOMER_NAME,
    )
    logger.info(
        'Client effacé : boutique %s, client %s, %s',
        shop_id,
        customer_id,
        ', '.join(f'{label}={count}' for label, count in sorted(plan.counts.items())),
    )
    return plan
