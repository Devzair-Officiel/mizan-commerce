from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.db import transaction
from django.test import SimpleTestCase, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.testing import race_on_lock
from apps.shops.models import Shop, ShopMember
from apps.products.models import Product, ProductVariant
from . import services
from .models import StockMovement
from .services import EntryReference, create_movement
from .units import UnitConversionError, content_in_unit, convert, exact_quantity


def setup(email):
    user = User.objects.create_user(email=email, password='Pass123!Strong')
    shop = Shop.objects.create(name=f'Shop {email}')
    ShopMember.objects.create(shop=shop, user=user, role='owner')
    product = Product.objects.create(shop=shop, name='Article')
    variant = ProductVariant.objects.create(
        shop=shop, product=product, packaging_name='Par défaut',
        unit='piece', base_quantity=1, selling_price='5.00',
    )
    return user, shop, product, variant


class StockMovementTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user, self.shop, self.product, self.variant = setup('stock@example.com')
        self.client.force_authenticate(user=self.user)

    def test_stock_in_updates_quantity(self):
        self.client.post(reverse('stock-in'), {'variant': str(self.variant.pk), 'quantity': 10})  # noqa: E501
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 10)

    def test_stock_out_requires_reason(self):
        StockMovement.objects.create(shop=self.shop, variant=self.variant, movement_type='in', quantity=10, created_by=self.user)  # noqa: E501
        response = self.client.post(reverse('stock-out'), {
            'variant': str(self.variant.pk), 'quantity': 3, 'reason': '',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_stock_out_reduces_quantity(self):
        StockMovement.objects.create(shop=self.shop, variant=self.variant, movement_type='in', quantity=10, created_by=self.user)  # noqa: E501
        self.client.post(reverse('stock-out'), {
            'variant': str(self.variant.pk), 'quantity': 3, 'reason': 'Casse',
        })
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 7)

    def test_stock_out_blocked_if_insufficient(self):
        response = self.client.post(reverse('stock-out'), {
            'variant': str(self.variant.pk), 'quantity': 5, 'reason': 'Test',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_history_filtered_by_shop(self):
        _, shop_b, _, variant_b = setup('other@example.com')
        StockMovement.objects.create(shop=shop_b, variant=variant_b, movement_type='in', quantity=5, created_by=self.user)  # noqa: E501
        StockMovement.objects.create(shop=self.shop, variant=self.variant, movement_type='in', quantity=2, created_by=self.user)  # noqa: E501

        response = self.client.get(reverse('stock-movements'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 1)


class StockServiceTest(TestCase):

    def setUp(self):
        self.user, self.shop, self.product, self.variant = setup('svc@example.com')

    def test_create_movement_valid(self):
        m = create_movement(
            self.shop, self.variant, 'in', 5, 'Réassort', created_by=self.user)
        self.assertEqual(m.movement_type, 'in')
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 5)

    def test_create_movement_invalid_type_raises(self):
        with self.assertRaises(ValueError):
            create_movement(self.shop, self.variant, 'unknown', 5)

    def test_create_movement_zero_quantity_raises(self):
        with self.assertRaises(ValueError):
            create_movement(self.shop, self.variant, 'in', 0)

    def test_create_movement_negative_quantity_raises(self):
        with self.assertRaises(ValueError):
            create_movement(self.shop, self.variant, 'in', -1)

    def test_create_movement_service_product_refused(self):
        service_product = Product.objects.create(
            shop=self.shop, name='Service', type='service')
        service_variant = ProductVariant.objects.create(
            shop=self.shop, product=service_product, packaging_name='Par défaut',
            unit='piece', base_quantity=1, selling_price='10.00',
        )
        with self.assertRaises(ValueError):
            create_movement(self.shop, service_variant, 'in', 1)

    def test_create_movement_wrong_shop_refused(self):
        _, other_shop, _, _ = setup('other_svc@example.com')
        with self.assertRaises(ValueError):
            create_movement(other_shop, self.variant, 'in', 1)


# ─── C4 : règles du stock et API ────────────────────────────────────────────


def _variant(shop, name, *, packaging='Unité', price='10.00', purchase=None,
             threshold=None, sku='', barcode='', type_='product'):
    product = Product.objects.create(shop=shop, name=name, type=type_)
    return ProductVariant.objects.create(
        shop=shop, product=product, packaging_name=packaging, unit='piece',
        base_quantity=1, selling_price=price, purchase_price=purchase,
        low_stock_threshold=threshold, sku=sku, barcode=barcode,
    )


class _StockApiCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user, self.shop, self.product, self.variant = setup('c4@example.com')
        self.client.force_authenticate(user=self.user)

    def stock(self, variant):
        variant.refresh_from_db()
        return variant.stock_quantity

    def post(self, name, data):
        return self.client.post(reverse(name), data, format='json')


class NegativeStockTest(_StockApiCase):
    def test_sale_takes_stock_negative_then_entry_regularises(self):
        from apps.orders import services as orders

        create_movement(self.shop, self.variant, 'in', 1, created_by=self.user)
        order = orders.create_order(self.shop, self.user)
        orders.add_item(order, self.variant, 3, user=self.user)
        orders.reserve_stock(order, self.user)
        self.assertEqual(self.stock(self.variant), -2)
        self.assertTrue(self.variant.is_negative_stock)
        self.assertEqual(self.variant.stock_state, 'negative')

        levels = self.client.get(reverse('stock-levels'), {'state': 'negative'}).data
        self.assertEqual([r['id'] for r in levels['results']], [str(self.variant.pk)])
        summary = self.client.get(reverse('stock-levels-summary')).data
        self.assertEqual((summary['negative'], summary['out_of_stock']), (1, 0))

        self.post('stock-entries', {'lines': [
            {'variant': str(self.variant.pk), 'quantity': '5'},
        ]})
        self.assertEqual(self.stock(self.variant), 3)
        summary = self.client.get(reverse('stock-levels-summary')).data
        self.assertEqual(summary['negative'], 0)


class StockExitTest(_StockApiCase):
    def test_exit_beyond_stock_refused_and_nothing_recorded(self):
        other = _variant(self.shop, 'Autre')
        create_movement(self.shop, self.variant, 'in', 5, created_by=self.user)
        create_movement(self.shop, other, 'in', 1, created_by=self.user)
        response = self.post('stock-exits', {'reason': 'breakage', 'lines': [
            {'variant': str(self.variant.pk), 'quantity': '2'},
            {'variant': str(other.pk), 'quantity': '3'},
        ]})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['errors']['lines'][0], {})
        self.assertIn('1 disponible', response.data['errors']['lines'][1]['quantity'][0])  # noqa: E501
        self.assertEqual((self.stock(self.variant), self.stock(other)), (5, 1))

    def test_exit_records_reason_and_note(self):
        create_movement(self.shop, self.variant, 'in', 5, created_by=self.user)
        response = self.post('stock-exits', {
            'reason': 'internal_use', 'note': 'Vitrine',
            'lines': [{'variant': str(self.variant.pk), 'quantity': '2'}],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        [movement] = response.data['movements']
        self.assertEqual(
            (movement['movement_type'], movement['reason'], movement['signed_quantity']),  # noqa: E501
            ('internal_use', 'Vitrine', '-2.000'),
        )
        self.assertEqual(self.stock(self.variant), 3)

    def test_unknown_reason_refused(self):
        response = self.post('stock-exits', {
            'reason': 'reservation',
            'lines': [{'variant': str(self.variant.pk), 'quantity': '1'}],
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class StockAdjustmentTest(_StockApiCase):
    def setUp(self):
        super().setUp()
        create_movement(self.shop, self.variant, 'in', 5, created_by=self.user)

    def adjust(self, *lines):
        return self.post('stock-adjustments', {
            'lines': [
                {'variant': str(variant.pk), 'counted_quantity': counted}
                for variant, counted in lines
            ],
            'note': 'Inventaire',
        })

    def test_positive_gap(self):
        response = self.adjust((self.variant, '8'))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['movements'][0]['signed_quantity'], '3.000')
        self.assertEqual(self.stock(self.variant), 8)

    def test_negative_gap(self):
        response = self.adjust((self.variant, '2'))
        self.assertEqual(response.data['movements'][0]['signed_quantity'], '-3.000')
        self.assertEqual(self.stock(self.variant), 2)

    def test_regularises_negative_stock(self):
        create_movement(self.shop, self.variant, 'reservation', 7, created_by=self.user)
        self.adjust((self.variant, '0'))
        self.assertEqual(self.stock(self.variant), 0)

    def test_zero_gap_records_nothing(self):
        response = self.adjust((self.variant, '5'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['movements'], [])
        self.assertEqual(StockMovement.objects.filter(variant=self.variant).count(), 1)

    def test_several_lines_in_one_request(self):
        other = _variant(self.shop, 'Autre')
        create_movement(self.shop, other, 'in', 4, created_by=self.user)
        response = self.adjust((self.variant, '6'), (other, '4'))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(response.data['movements']), 1)
        self.assertEqual((self.stock(self.variant), self.stock(other)), (6, 4))

    def test_invalid_line_records_nothing(self):
        service = _variant(self.shop, 'Retouche', type_='service')
        response = self.adjust((self.variant, '9'), (service, '1'))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['errors']['lines'][1]['variant'], ['Format introuvable.'])  # noqa: E501
        self.assertEqual(self.stock(self.variant), 5)

    def test_failure_on_a_later_line_rolls_back_the_first(self):
        other = _variant(self.shop, 'Autre')
        real = services.create_movement
        calls = []

        def failing(*args, **kwargs):
            calls.append(args)
            if len(calls) == 2:
                raise RuntimeError('panne')
            return real(*args, **kwargs)

        with patch.object(services, 'create_movement', failing), \
                self.assertRaises(RuntimeError):
            services.adjust_to_counts(self.shop, self.user, [
                services.CountLine(self.variant, Decimal('9')),
                services.CountLine(other, Decimal('2')),
            ])
        self.assertEqual((self.stock(self.variant), self.stock(other)), (5, 0))
        self.assertEqual(StockMovement.objects.filter(variant=self.variant).count(), 1)

    def test_same_format_twice_refused(self):
        response = self.adjust((self.variant, '1'), (self.variant, '2'))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.stock(self.variant), 5)


class StockEntryTest(_StockApiCase):
    def test_multi_line_entry_with_reference_and_purchase_price(self):
        other = _variant(self.shop, 'Autre', purchase='4.00')
        response = self.post('stock-entries', {
            'supplier_name': 'Lin & Co', 'invoice_number': 'F-118',
            'invoice_date': '2026-10-08',
            'lines': [
                {'variant': str(self.variant.pk), 'quantity': '10',
                 'unit_purchase_price': '3.50'},
                {'variant': str(other.pk), 'quantity': '2'},
            ],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual((self.stock(self.variant), self.stock(other)), (10, 2))
        self.assertEqual(str(self.variant.purchase_price), '3.50')
        other.refresh_from_db()
        self.assertEqual(str(other.purchase_price), '4.00')
        movement = response.data['movements'][0]
        self.assertEqual(
            (movement['supplier_name'], movement['invoice_number'],
             movement['unit_purchase_price']),
            ('Lin & Co', 'F-118', '3.50'),
        )

    def test_all_or_nothing(self):
        _, _, _, foreign = setup('foreign-entry@example.com')
        response = self.post('stock-entries', {'lines': [
            {'variant': str(self.variant.pk), 'quantity': '10'},
            {'variant': str(foreign.pk), 'quantity': '2'},
        ]})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data['errors']['lines'][1]['variant'], ['Format introuvable.'],
        )
        self.assertEqual(StockMovement.objects.count(), 0)

    def test_rollback_when_a_later_line_fails(self):
        from unittest import mock

        from . import services

        other = _variant(self.shop, 'Autre')
        real = services.create_movement
        calls = []

        def failing(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise RuntimeError('panne')
            return real(*args, **kwargs)

        with mock.patch.object(services, 'create_movement', side_effect=failing):
            with self.assertRaises(RuntimeError):
                services.create_entry(self.shop, self.user, [
                    services.EntryLine(self.variant, 5, None),
                    services.EntryLine(other, 5, None),
                ], services.EntryReference())
        self.assertEqual(StockMovement.objects.count(), 0)
        self.assertEqual(self.stock(self.variant), 0)

    def test_service_format_refused(self):
        service = _variant(self.shop, 'Retouche', type_='service')
        response = self.post('stock-entries', {'lines': [
            {'variant': str(service.pk), 'quantity': '1'},
        ]})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class StockLevelsTest(_StockApiCase):
    """Niveaux : un format par état, tris, filtres, résumé et facettes cohérents."""

    def setUp(self):
        super().setUp()
        self.variant.delete()
        self.product.delete()
        self.neg = _variant(self.shop, 'Babouches', purchase='5.00', barcode='111')
        self.out = _variant(self.shop, 'Ceinture', purchase='2.00')
        self.low = _variant(self.shop, 'Djellaba', purchase='20.00', threshold=5)
        self.ok = _variant(self.shop, 'Abaya', sku='ABA-1')
        create_movement(self.shop, self.neg, 'reservation', 2, created_by=self.user)
        create_movement(self.shop, self.low, 'in', 3, created_by=self.user)
        create_movement(self.shop, self.ok, 'in', 9, created_by=self.user)
        service = _variant(self.shop, 'Retouche', type_='service')
        inactive = _variant(self.shop, 'Ancien')
        inactive.product.is_active = False
        inactive.product.save()
        self.assertTrue(service and inactive)

    def ids(self, **params):
        data = self.client.get(reverse('stock-levels'), params).data
        return [row['id'] for row in data['results']]

    def test_one_row_per_tracked_format_sorted_by_stock(self):
        self.assertEqual(
            self.ids(),
            [str(v.pk) for v in (self.neg, self.out, self.low, self.ok)],
        )
        self.assertEqual(self.ids(ordering='-stock')[0], str(self.ok.pk))

    def test_other_sorts(self):
        self.assertEqual(self.ids(ordering='name')[0], str(self.ok.pk))
        # Valeur d'achat : 60 (faible), 0 (rupture) ; sans valeur en fin, par nom.
        self.assertEqual(
            self.ids(ordering='-purchase_value'),
            [str(v.pk) for v in (self.low, self.out, self.ok, self.neg)],
        )
        self.assertEqual(self.ids(ordering='-last_movement')[0], str(self.ok.pk))

    def test_state_filter_and_search(self):
        for state, variant in (('negative', self.neg), ('out', self.out),
                               ('low', self.low), ('in', self.ok)):
            self.assertEqual(self.ids(state=state), [str(variant.pk)], state)
        self.assertEqual(self.ids(search='111'), [str(self.neg.pk)])
        self.assertEqual(self.ids(search='aba-1'), [str(self.ok.pk)])
        self.assertEqual(self.ids(variant=str(self.low.pk)), [str(self.low.pk)])

    def test_row_fields(self):
        row = self.client.get(reverse('stock-levels'), {'state': 'low'}).data['results'][0]  # noqa: E501
        self.assertEqual(
            (row['product_name'], row['state'], row['purchase_value']),
            ('Djellaba', 'low', '60.00'),
        )
        neg = self.client.get(reverse('stock-levels'), {'state': 'negative'}).data
        self.assertIsNone(neg['results'][0]['purchase_value'])

    def test_pagination(self):
        data = self.client.get(reverse('stock-levels'), {'page_size': 3}).data
        self.assertEqual((data['count'], len(data['results'])), (4, 3))
        self.assertIsNotNone(data['next'])

    def test_summary_and_facets_match_the_list(self):
        summary = self.client.get(reverse('stock-levels-summary')).data
        self.assertEqual(summary, {
            'levels': 4, 'formats': 4, 'negative': 1, 'out_of_stock': 1, 'low_stock': 1,
            'purchase_value': '60.00',
        })
        facets = self.client.get(reverse('stock-levels-facets'), {'state': 'low'}).data
        self.assertEqual(
            facets['state'], {'all': 4, 'negative': 1, 'out': 1, 'low': 1, 'in': 1},
        )
        for state, count in facets['state'].items():
            params = {} if state == 'all' else {'state': state}
            self.assertEqual(len(self.ids(**params)), count, state)
        searched = self.client.get(reverse('stock-levels-facets'), {'search': 'ceint'})
        self.assertEqual(searched.data['state']['all'], 1)


class StockLevelValueRoundingTest(_StockApiCase):
    """Valeur d'achat au demi-centime : arrondi commercial, liste comme résumé."""

    def test_half_cent_rounds_up_in_list_and_summary(self):
        self.variant.delete()
        self.product.delete()
        product = Product.objects.create(shop=self.shop, name='Safran')
        variant = ProductVariant.objects.create(
            shop=self.shop, product=product, packaging_name='Vrac', unit='kg',
            base_quantity=1, selling_price='25.00', purchase_price='17.00',
        )
        create_movement(
            self.shop, variant, 'in', Decimal('47.765'), created_by=self.user,
        )
        # 47,765 × 17,00 = 812,005 : 812,01, et non 812,00 (arrondi au pair de DRF).
        [row] = self.client.get(reverse('stock-levels')).data['results']
        self.assertEqual(row['purchase_value'], '812.01')
        summary = self.client.get(reverse('stock-levels-summary')).data
        self.assertEqual(summary['purchase_value'], '812.01')


class StockMovementHistoryTest(_StockApiCase):
    def setUp(self):
        super().setUp()
        from apps.orders import services as orders

        create_movement(
            self.shop, self.variant, 'in', 10, created_by=self.user,
            reference=EntryReference('Lin & Co', 'F-118'),
        )
        self.order = orders.create_order(self.shop, self.user)
        orders.add_item(self.order, self.variant, 2, user=self.user)
        orders.reserve_stock(self.order, self.user)
        create_movement(self.shop, self.variant, 'breakage', 1, 'Coutures',
                        created_by=self.user)
        self.other = _variant(self.shop, 'Ceinture')
        create_movement(self.shop, self.other, 'adjustment', 4, 'Inventaire',
                        created_by=self.user)

    def get(self, **params):
        return self.client.get(reverse('stock-movements'), params).data

    def test_type_groups(self):
        types = {
            group: [m['movement_type'] for m in self.get(type=group)['results']]
            for group in ('in', 'out', 'reservation', 'adjustment')
        }
        self.assertEqual(types, {
            'in': ['in'], 'out': ['breakage'], 'reservation': ['reservation'],
            'adjustment': ['adjustment'],
        })

    def test_author_reason_and_references(self):
        rows = {m['movement_type']: m for m in self.get()['results']}
        self.assertEqual(rows['reservation']['order_number'], self.order.order_number)
        self.assertEqual(rows['in']['supplier_name'], 'Lin & Co')
        self.assertEqual(rows['breakage']['reason'], 'Coutures')
        self.assertEqual(rows['in']['author_name'], 'c4')

    def test_filters_product_variant_search_period(self):
        self.assertEqual(self.get(product=str(self.other.product_id))['count'], 1)
        self.assertEqual(self.get(variant=str(self.variant.pk))['count'], 3)
        self.assertEqual(self.get(search='lin & co')['count'], 1)
        self.assertEqual(self.get(period='today')['count'], 4)
        StockMovement.objects.filter(movement_type='in').update(
            created_at=timezone.now() - timedelta(days=40),
        )
        self.assertEqual(self.get(period='30d')['count'], 3)

    def test_sorted_by_date(self):
        newest = [m['movement_type'] for m in self.get()['results']]
        oldest = [m['movement_type'] for m in self.get(ordering='created_at')['results']]  # noqa: E501
        self.assertEqual(newest[0], 'adjustment')
        self.assertEqual(oldest, list(reversed(newest)))

    def test_invalid_variant_filter(self):
        response = self.client.get(reverse('stock-movements'), {'variant': 'abc'})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class StockMultiTenantTest(_StockApiCase):
    """Chaque endpoint ignore ou refuse les formats d'une autre boutique."""

    def setUp(self):
        super().setUp()
        self.other_user, _, _, self.foreign = setup('voisin@example.com')
        create_movement(self.foreign.shop, self.foreign, 'in', 5,
                        created_by=self.other_user)

    def test_reads_are_scoped(self):
        levels = self.client.get(reverse('stock-levels')).data
        self.assertEqual([r['id'] for r in levels['results']], [str(self.variant.pk)])
        self.assertEqual(self.client.get(reverse('stock-levels-summary')).data['formats'], 1)  # noqa: E501
        facets = self.client.get(reverse('stock-levels-facets')).data
        self.assertEqual(facets['state']['all'], 1)
        foreign_level = self.client.get(
            reverse('stock-levels'), {'variant': str(self.foreign.pk)},
        ).data
        self.assertEqual(foreign_level['count'], 0)
        movements = self.client.get(
            reverse('stock-movements'), {'variant': str(self.foreign.pk)},
        ).data
        self.assertEqual(movements['count'], 0)

    def test_writes_refuse_a_foreign_format(self):
        line = {'variant': str(self.foreign.pk), 'quantity': '1'}
        for name, data in (
            ('stock-entries', {'lines': [line]}),
            ('stock-exits', {'lines': [line], 'reason': 'loss'}),
            ('stock-adjustments', {'lines': [{'variant': line['variant'], 'counted_quantity': '0'}]}),  # noqa: E501
            ('stock-in', {**line, 'reason': 'x'}),
            ('stock-out', {**line, 'reason': 'x'}),
        ):
            self.assertEqual(self.post(name, data).status_code, 400, name)
        self.assertEqual(self.stock(self.foreign), 5)


class MarkInitialStockMigrationTest(TestCase):
    """Migration 0011 : le stock initial des formats existants est reconnu au
    premier mouvement, entrée sans commande ni facture, dans la minute du format."""

    def setUp(self):
        self.user, self.shop, self.product, self.variant = setup('initial-mig@example.com')  # noqa: E501

    def other_variant(self, name):
        return ProductVariant.objects.create(
            shop=self.shop, product=self.product, packaging_name=name,
            unit='piece', base_quantity=1, selling_price='5.00',
        )

    def move(self, variant, movement_type='in', *, after=timedelta(0), **fields):
        movement = create_movement(self.shop, variant, movement_type, 2, **fields)
        StockMovement.objects.filter(pk=movement.pk).update(created_at=variant.created_at + after)  # noqa: E501
        return movement

    def test_marks_only_recognisable_initial_stock(self):
        import importlib

        from django.apps import apps

        migration = importlib.import_module('apps.stock.migrations.0011_mark_initial_stock')  # noqa: E501
        first = self.move(self.variant, after=timedelta(seconds=20))
        second = self.move(self.variant, after=timedelta(seconds=30))
        late = self.move(self.other_variant('Tardif'), after=timedelta(minutes=5))
        invoiced = self.move(
            self.other_variant('Facturé'), reference=EntryReference(supplier_name='Grossiste'),  # noqa: E501
        )
        loss_first = self.move(self.other_variant('Perte'), 'adjustment')
        seeded = self.move(self.other_variant('Démo'), after=-timedelta(days=35))
        migration.mark_initial_stock(apps, None)
        marked = set(StockMovement.objects.filter(is_initial=True).values_list('pk', flat=True))  # noqa: E501
        self.assertEqual(marked, {first.pk, seeded.pk})
        self.assertNotIn(second.pk, marked)
        self.assertTrue({late.pk, invoiced.pk, loss_first.pk}.isdisjoint(marked))


# ─── Stock commun ───────────────────────────────────────────────────────────


class UnitConversionTest(SimpleTestCase):
    def test_grams_and_kilograms(self):
        self.assertEqual(str(convert(Decimal('250'), 'g', 'kg')), '0.250')
        self.assertEqual(convert(Decimal('4'), 'kg', 'g'), Decimal('4000'))
        self.assertEqual(convert(Decimal('87.250'), 'kg', 'kg'), Decimal('87.250'))

    def test_millilitres_and_litres(self):
        self.assertEqual(str(convert(Decimal('330'), 'mL', 'L')), '0.330')
        self.assertEqual(convert(Decimal('1.5'), 'L', 'mL'), Decimal('1500'))

    def test_different_families_refused(self):
        pairs = (('kg', 'L'), ('mL', 'g'), ('piece', 'kg'), ('m', 'L'))
        for from_unit, to_unit in pairs:
            with self.subTest(from_unit=from_unit, to_unit=to_unit):
                with self.assertRaises(UnitConversionError):
                    convert(Decimal('1'), from_unit, to_unit)

    def test_more_than_three_decimals_refused_never_rounded(self):
        with self.assertRaises(UnitConversionError):
            convert(Decimal('0.5'), 'g', 'kg')
        with self.assertRaises(UnitConversionError):
            exact_quantity(Decimal('0.0005'))
        self.assertEqual(str(exact_quantity(Decimal('0.75'))), '0.750')

    def test_content_of_a_format(self):
        pot = ProductVariant(unit='g', base_quantity=Decimal('250'))
        self.assertEqual(content_in_unit(pot, 'kg'), Decimal('0.250'))
        for bad in (Decimal('0'), Decimal('-1')):
            with self.subTest(base_quantity=bad):
                with self.assertRaises(UnitConversionError):
                    content_in_unit(ProductVariant(unit='g', base_quantity=bad), 'kg')
        with self.assertRaises(UnitConversionError):
            content_in_unit(ProductVariant(unit='xx', base_quantity=Decimal('1')), 'kg')


def honey(shop, user, stock='87.250'):
    """Miel en stock commun (kg) ; pots de 250 g et seaux de 4 kg y puisent."""
    from apps.products import services as products

    product = Product.objects.create(shop=shop, name='Miel')
    pool = products.create_stock_pool(
        product, 'kg', Decimal('11.50'), user=user, purchase_price=Decimal('8.00'),
        initial_stock=Decimal(stock),
    )
    formats = []
    for name, unit, content in (('Pot 250 g', 'g', '250'), ('Seau 4 kg', 'kg', '4')):
        variant = ProductVariant.objects.create(
            shop=shop, product=product, packaging_name=name, unit=unit,
            base_quantity=Decimal(content), selling_price='50.00',
        )
        products.set_stock_source(variant, pool)
        formats.append(variant)
    return pool, *formats


class _PoolCase(TestCase):
    def setUp(self):
        self.user, self.shop, _, _ = setup('pool@example.com')
        self.pool, self.pot, self.bucket = honey(self.shop, self.user)

    def stock(self, variant):
        variant.refresh_from_db()
        return variant.stock_quantity

    def order(self):
        from apps.orders import services as orders

        order = orders.create_order(self.shop, self.user)
        orders.reserve_stock(order, self.user)
        return order


class StockPoolSaleTest(_PoolCase):
    def test_sale_cancel_and_quantity_change(self):
        from apps.orders import services as orders

        order = orders.create_order(self.shop, self.user)
        item = orders.add_item(order, self.pot, 3, user=self.user)
        orders.reserve_stock(order, self.user)
        self.assertEqual(str(self.stock(self.pool)), '86.500')
        sale = StockMovement.objects.get(order_id=order.id)
        self.assertEqual(
            (sale.variant_id, sale.movement_type, sale.quantity),
            (self.pool.pk, 'reservation', Decimal('0.750')),
        )
        self.assertEqual(
            sale.reason, f'3 × Pot 250 g · Réservation commande {order.order_number}',
        )

        orders.update_item_quantity(order, item, 5, user=self.user)
        self.assertEqual(self.stock(self.pool), Decimal('86.000'))
        orders.update_item_quantity(order, item, 1, user=self.user)
        self.assertEqual(self.stock(self.pool), Decimal('87.000'))
        orders.transition_status(order, 'cancelled', self.user)
        self.assertEqual(self.stock(self.pool), Decimal('87.250'))

    def test_add_and_remove_item_on_a_reserved_order(self):
        from apps.orders import services as orders

        order = self.order()
        item = orders.add_item(order, self.bucket, 2, user=self.user)
        self.assertEqual(self.stock(self.pool), Decimal('79.250'))
        orders.remove_item(order, item, user=self.user)
        self.assertEqual(self.stock(self.pool), Decimal('87.250'))
        reasons = StockMovement.objects.filter(order_id=order.id).values_list(
            'reason', flat=True,
        )
        self.assertTrue(all(r.startswith('2 × Seau 4 kg · ') for r in reasons))

    def test_drawing_format_keeps_zero_stock_and_no_movement(self):
        from apps.orders import services as orders

        order = self.order()
        orders.add_item(order, self.pot, 4, user=self.user)
        orders.add_item(order, self.bucket, 1, user=self.user)
        orders.transition_status(order, 'cancelled', self.user)
        orders.transition_status(order, 'to_prepare', self.user)
        for variant in (self.pot, self.bucket):
            self.assertEqual(self.stock(variant), 0)
            self.assertFalse(StockMovement.objects.filter(variant=variant).exists())
        self.assertEqual(self.stock(self.pool), Decimal('82.250'))

    def test_movement_refreshes_the_cached_pool(self):
        create_movement(self.shop, self.bucket, 'reservation', 1)
        self.assertEqual(self.bucket.stock_source.stock_quantity, Decimal('83.250'))
        self.assertEqual(self.bucket.stock_quantity, 0)

    def test_sale_never_blocked_pool_goes_negative(self):
        create_movement(self.shop, self.bucket, 'reservation', 22)
        self.assertEqual(self.stock(self.pool), Decimal('-0.750'))
        bucket = ProductVariant.objects.select_related('stock_source').get(pk=self.bucket.pk)  # noqa: E501
        self.assertTrue(bucket.is_negative_stock)
        self.assertEqual((bucket.stock_state, bucket.available_quantity), ('negative', -1))  # noqa: E501

    def test_availability_follows_the_pool(self):
        pot = ProductVariant.objects.select_related('stock_source').get(pk=self.pot.pk)
        bucket = ProductVariant.objects.select_related('stock_source').get(pk=self.bucket.pk)  # noqa: E501
        self.assertEqual((pot.available_quantity, bucket.available_quantity), (349, 21))
        self.assertTrue(pot.is_drawing)
        self.assertFalse(self.pool.is_drawing)
        self.assertEqual(self.pool.available_quantity, Decimal('87.250'))

        bucket.stock_source.stock_quantity = Decimal('3.999')
        self.assertTrue(bucket.is_out_of_stock)
        self.assertEqual(bucket.stock_state, 'out')
        pot.stock_source = bucket.stock_source
        self.assertEqual(pot.stock_state, 'in')

        pot.stock_source.low_stock_threshold = Decimal('10')
        bucket.stock_source.stock_quantity = Decimal('5')
        self.assertEqual((pot.stock_state, bucket.stock_state), ('low', 'low'))
        self.assertFalse(bucket.is_negative_stock)


class StockPoolManualMovementTest(_PoolCase):
    def test_manual_movements_on_a_drawing_format_refused(self):
        for movement_type in ('in', 'out', 'loss', 'breakage', 'internal_use'):
            with self.subTest(movement_type=movement_type):
                with self.assertRaisesMessage(ValueError, 'puise dans le stock commun'):  # noqa: E501
                    create_movement(self.shop, self.pot, movement_type, 1)
        with self.assertRaisesMessage(ValueError, 'puise dans le stock commun'):
            create_movement(self.shop, self.pot, 'adjustment', Decimal('-1'))
        self.assertEqual(self.stock(self.pool), Decimal('87.250'))
        self.assertEqual(StockMovement.objects.filter(variant=self.pool).count(), 1)

    def test_entry_exit_and_count_services_refused_on_a_drawing_format(self):
        with self.assertRaises(ValueError):
            services.create_entry(
                self.shop, self.user, [services.EntryLine(self.pot, Decimal('1'))],
                EntryReference(),
            )
        with self.assertRaises(ValueError):
            services.create_exit(
                self.shop, self.user, [services.ExitLine(self.bucket, Decimal('1'))],
                'loss',
            )
        with self.assertRaises(ValueError):
            services.adjust_to_count(self.shop, self.user, self.bucket, Decimal('3'))
        self.assertEqual(self.stock(self.pool), Decimal('87.250'))
        self.assertEqual((self.stock(self.pot), self.stock(self.bucket)), (0, 0))

    def test_writes_on_the_pool_in_content_unit(self):
        services.create_entry(
            self.shop, self.user,
            [services.EntryLine(self.pool, Decimal('10'), Decimal('7.50'))],
            EntryReference(),
        )
        self.assertEqual(self.stock(self.pool), Decimal('97.250'))
        self.assertEqual(self.pool.purchase_price, Decimal('7.50'))
        services.adjust_to_count(self.shop, self.user, self.pool, Decimal('96.5'))
        self.assertEqual(self.stock(self.pool), Decimal('96.500'))

    def test_limit_to_available_applies_to_the_pool(self):
        with self.assertRaises(services.ValidationError):
            services.create_exit(
                self.shop, self.user, [services.ExitLine(self.pool, Decimal('90'))],
                'loss',
            )
        self.assertEqual(self.stock(self.pool), Decimal('87.250'))

    def test_other_shop_refused(self):
        _, other_shop, _, _ = setup('pool-other@example.com')
        with self.assertRaises(ValueError):
            create_movement(other_shop, self.pot, 'reservation', 1)
        with self.assertRaises(ValueError):
            create_movement(other_shop, self.pool, 'in', 1)
        self.assertEqual(self.stock(self.pool), Decimal('87.250'))


class StockPoolConcurrencyTest(TransactionTestCase):
    """Ventes simultanées sur un même stock commun : le verrou du stock commun
    les fait passer l'une après l'autre, sans interblocage ni vente perdue."""

    serialized_rollback = True

    def setUp(self):
        self.user, self.shop, _, _ = setup('pool-race@example.com')
        self.pool, self.pot, self.bucket = honey(self.shop, self.user)

    def sell(self, order_id, variant_ids):
        """Une commande : ses lignes ajoutées dans l'ordre, une transaction."""
        from apps.orders import services as orders
        from apps.orders.models import Order

        with transaction.atomic():
            order = Order.objects.get(pk=order_id)
            for pk in variant_ids:
                variant = ProductVariant.objects.select_related('product').get(pk=pk)
                orders.add_item(order, variant, 1, user=self.user)

    def reserved_order(self):
        from apps.orders import services as orders

        order = orders.create_order(self.shop, self.user)
        orders.reserve_stock(order, self.user)
        return order.pk

    def test_two_formats_sold_at_the_same_time(self):
        first, second = self.reserved_order(), self.reserved_order()
        results = race_on_lock(
            (StockMovement, 'save'),
            lambda: self.sell(first, [self.pot.pk]),
            lambda: self.sell(second, [self.bucket.pk]),
        )
        self.assertEqual([r for r in results.values() if isinstance(r, BaseException)], [])  # noqa: E501
        self.pool.refresh_from_db()
        self.assertEqual(self.pool.stock_quantity, Decimal('83.000'))

    def test_same_formats_in_opposite_order_no_deadlock(self):
        first, second = self.reserved_order(), self.reserved_order()
        results = race_on_lock(
            (StockMovement, 'save'),
            lambda: self.sell(first, [self.pot.pk, self.bucket.pk]),
            lambda: self.sell(second, [self.bucket.pk, self.pot.pk]),
        )
        self.assertEqual([r for r in results.values() if isinstance(r, BaseException)], [])  # noqa: E501
        self.pool.refresh_from_db()
        self.assertEqual(self.pool.stock_quantity, Decimal('78.750'))
        self.assertEqual(
            StockMovement.objects.filter(variant=self.pool, movement_type='reservation').count(),  # noqa: E501
            4,
        )
        for variant in (self.pot, self.bucket):
            variant.refresh_from_db()
            self.assertEqual(variant.stock_quantity, 0)


class StockPoolReadTest(_PoolCase):
    """Lot 2a : le stock commun est une ligne de la page Stock, avec son unité ;
    les formats qui y puisent n'en sont pas, et n'acceptent aucune saisie."""

    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def post(self, name, data):
        return self.client.post(reverse(name), data, format='json')

    def test_levels_list_the_pool_only_with_its_unit(self):
        honey_ids = services.stock_levels(self.shop).filter(
            product=self.pool.product,
        ).values_list('pk', flat=True)
        self.assertEqual(list(honey_ids), [self.pool.pk])
        response = self.client.get(reverse('stock-levels'), {'search': 'miel'})
        [row] = response.data['results']
        self.assertEqual(
            (row['product_name'], row['packaging_name'], row['unit'], row['is_stock_pool']),  # noqa: E501
            ('Miel', '', 'kg', True),
        )
        self.assertEqual(row['purchase_value'], '698.00')
        self.assertNotIn('~stock-commun', response.content.decode())

    def test_summary_counts_the_pool_once(self):
        # Lignes : « Article » de setup() (sans prix d'achat) et le stock commun.
        # Formats suivis : l'article, le pot et le seau ; pas le stock commun.
        summary = self.client.get(reverse('stock-levels-summary')).data
        self.assertEqual(
            (summary['levels'], summary['formats'], summary['purchase_value']),
            (2, 3, '698.00'),
        )

    def test_movements_show_no_internal_name(self):
        create_movement(self.shop, self.pot, 'reservation', 2, created_by=self.user)
        response = self.client.get(reverse('stock-movements'))
        rows = response.data['results']
        self.assertEqual({(m['variant_name'], m['is_stock_pool']) for m in rows}, {('', True)})  # noqa: E501
        self.assertNotIn('~stock-commun', response.content.decode())

    def test_movements_not_found_by_the_internal_name(self):
        create_movement(self.shop, self.pot, 'reservation', 2, created_by=self.user)

        def found(search):
            return self.client.get(reverse('stock-movements'), {'search': search}).data['count']  # noqa: E501

        self.assertEqual(found('miel'), 2)  # stock initial et réservation du pot
        self.assertEqual((found('stock-commun'), found('~')), (0, 0))
        self.assertEqual(found('pot 250'), 1)

    def test_stock_refusals_share_one_error_class(self):
        from .errors import StockRuleError

        for error in (UnitConversionError, services.InsufficientStockError):
            with self.subTest(error=error.__name__):
                self.assertTrue(issubclass(error, StockRuleError))
        self.assertTrue(issubclass(StockRuleError, ValueError))
        with self.assertRaises(StockRuleError):
            create_movement(self.shop, self.pool, 'in', Decimal('0'))

    def test_entry_exit_and_count_refuse_a_drawing_format_with_a_400(self):
        message = services.DRAWING_VARIANT_MESSAGE
        cases = (
            ('stock-entries', {'lines': [{'variant': str(self.pot.pk), 'quantity': '1'}]}),  # noqa: E501
            ('stock-exits', {'reason': 'loss', 'lines': [
                {'variant': str(self.bucket.pk), 'quantity': '1'}]}),
            ('stock-adjustments', {'lines': [
                {'variant': str(self.pot.pk), 'counted_quantity': '3'}]}),
        )
        for name, data in cases:
            with self.subTest(view=name):
                response = self.post(name, data)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data['errors']['lines'][0]['variant'], [message])  # noqa: E501
        self.assertEqual(self.stock(self.pool), Decimal('87.250'))
        self.assertEqual(StockMovement.objects.filter(variant=self.pool).count(), 1)

    def test_entry_exit_and_count_accepted_on_the_pool(self):
        line = {'variant': str(self.pool.pk)}
        response = self.post('stock-entries', {'lines': [{**line, 'quantity': '2.5'}]})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        response = self.post('stock-exits', {
            'reason': 'loss', 'lines': [{**line, 'quantity': '0.750'}],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.stock(self.pool), Decimal('89.000'))
        response = self.post('stock-adjustments', {
            'lines': [{**line, 'counted_quantity': '88.4'}],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.stock(self.pool), Decimal('88.400'))

    def drawing(self, name: str, unit: str, content: str) -> ProductVariant:
        # Rattachement posé directement, comme un contenu modifié après coup.
        variant = ProductVariant.objects.create(
            shop=self.shop, product=self.pool.product, packaging_name=name,
            unit=unit, base_quantity=Decimal(content), selling_price='1.00',
        )
        ProductVariant.objects.filter(pk=variant.pk).update(stock_source=self.pool)
        variant.refresh_from_db()
        return variant

    def test_inexact_quantity_names_the_format(self):
        # 0,5 × 0,125 kg = 0,0625 kg : seul l'arrondi est propre à la vente.
        sachet = self.drawing('Sachet 125 g', 'g', '125')
        with self.assertRaisesMessage(
            UnitConversionError,
            '0.5 × Sachet 125 g ne se retranche pas exactement du stock commun en kg',
        ):
            create_movement(self.shop, sachet, 'reservation', Decimal('0.5'))
        self.assertEqual(self.stock(self.pool), Decimal('87.250'))

    def test_inexact_content_keeps_its_own_message(self):
        # Contenu non convertible : hors du try, refus de la conversion même.
        dose = self.drawing('Dose 0,5 g', 'g', '0.5')
        with self.assertRaisesMessage(
            UnitConversionError, "0.5 g ne s'exprime pas en kg avec 3 décimales",
        ):
            create_movement(self.shop, dose, 'reservation', 2)
        self.assertEqual(self.stock(self.pool), Decimal('87.250'))


class StockPoolLevelSearchTest(_PoolCase):
    """Lot 4a : la ligne du stock commun liste ses formats actifs qui y puisent
    (« environ N ») et se trouve par leur code-barres, référence ou nom (« via
    Seau 4 kg ») ; le nom interne n'est plus cherchable."""

    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        ProductVariant.objects.filter(pk=self.bucket.pk).update(
            barcode='3760000000042', sku='SEAU-4',
        )

    def levels(self, **params):
        response = self.client.get(reverse('stock-levels'), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.data['results']

    def pool_row(self, **params):
        rows = [r for r in self.levels(**params) if r['is_stock_pool']]
        self.assertEqual(len(rows), 1, params)
        return rows[0]

    def test_pool_row_lists_its_active_drawing_formats(self):
        ProductVariant.objects.filter(pk=self.pot.pk).update(position=1)
        ProductVariant.objects.filter(pk=self.bucket.pk).update(position=0)
        row = self.pool_row(search='miel')
        # 87,250 kg : 21 seaux de 4 kg, 349 pots de 250 g.
        self.assertEqual(row['drawing_formats'], [
            {'packaging_name': 'Seau 4 kg', 'available_quantity': '21.000'},
            {'packaging_name': 'Pot 250 g', 'available_quantity': '349.000'},
        ])
        ProductVariant.objects.filter(pk=self.pot.pk).update(is_active=False)
        row = self.pool_row(search='miel')
        self.assertEqual([d['packaging_name'] for d in row['drawing_formats']], ['Seau 4 kg'])  # noqa: E501

    def test_own_stock_row_has_no_drawing_formats(self):
        [row] = [r for r in self.levels() if not r['is_stock_pool']]
        self.assertEqual((row['drawing_formats'], row['via']), ([], None))

    def test_query_count_does_not_grow_with_pools(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from apps.products import services as products

        def count() -> int:
            with CaptureQueriesContext(connection) as queries:
                self.levels()
            return len(queries)

        before = count()
        for index in range(3):
            product = Product.objects.create(shop=self.shop, name=f'Huile {index}')
            pool = products.create_stock_pool(
                product, 'L', Decimal('9.00'), user=self.user, initial_stock=Decimal('10'),  # noqa: E501
            )
            for name in ('Bidon 1 L', 'Bidon 5 L'):
                drawing = ProductVariant.objects.create(
                    shop=self.shop, product=product, packaging_name=name, unit='L',
                    base_quantity=Decimal(name.split()[1]), selling_price='5.00',
                )
                products.set_stock_source(drawing, pool)
        self.assertEqual(len(self.levels()), 5)
        self.assertEqual(count(), before)

    def test_found_by_a_drawing_format_barcode_sku_or_name(self):
        # « miel seau » : « miel » vient de l'article, « seau » d'un format qui puise.
        for search in ('3760000000042', 'seau-4', 'seau', 'miel seau'):
            with self.subTest(search=search):
                row = self.pool_row(search=search)
                self.assertEqual((row['id'], row['via']), (str(self.pool.pk), 'Seau 4 kg'))  # noqa: E501
        self.assertEqual(self.pool_row(search='pot 250')['via'], 'Pot 250 g')

    def test_no_via_when_the_article_matches(self):
        self.assertIsNone(self.pool_row(search='miel')['via'])
        self.assertIsNone(self.pool_row()['via'])

    def test_internal_name_is_not_searchable(self):
        for search in ('stock-commun', '~', 'commun'):
            with self.subTest(search=search):
                self.assertEqual(self.levels(search=search), [])

    def test_inactive_drawing_format_is_not_searchable(self):
        ProductVariant.objects.filter(pk=self.bucket.pk).update(is_active=False)
        self.assertEqual(self.levels(search='3760000000042'), [])
        self.assertEqual(self.pool_row(search='pot')['via'], 'Pot 250 g')

    def test_variant_param_on_a_drawing_format_returns_the_pool_row(self):
        rows = self.levels(variant=str(self.bucket.pk))
        self.assertEqual([(r['id'], r['via']) for r in rows], [(str(self.pool.pk), 'Seau 4 kg')])  # noqa: E501
        rows = self.levels(variant=str(self.pool.pk))
        self.assertEqual([(r['id'], r['via']) for r in rows], [(str(self.pool.pk), None)])  # noqa: E501

    def test_facets_count_what_the_list_shows(self):
        for search in ('3760000000042', 'stock-commun'):
            with self.subTest(search=search):
                facets = self.client.get(reverse('stock-levels-facets'), {'search': search}).data  # noqa: E501
                self.assertEqual(facets['state']['all'], len(self.levels(search=search)))  # noqa: E501

    def test_foreign_drawing_formats_never_surface(self):
        other, foreign_shop, _, _ = setup('voisin-miel@example.com')
        _, _, foreign_bucket = honey(foreign_shop, other)
        ProductVariant.objects.filter(pk=foreign_bucket.pk).update(
            barcode='3760000000099', sku='SEAU-4',
        )
        self.assertEqual(self.levels(search='3760000000099'), [])
        self.assertEqual(self.levels(variant=str(foreign_bucket.pk)), [])
        # Même référence dans les deux boutiques : seule notre ligne, nos formats.
        row = self.pool_row(search='SEAU-4')
        self.assertEqual(row['id'], str(self.pool.pk))
        self.assertEqual(len(self.levels(search='SEAU-4')), 1)
        names = [d['packaging_name'] for d in row['drawing_formats']]
        self.assertEqual(sorted(names), ['Pot 250 g', 'Seau 4 kg'])
