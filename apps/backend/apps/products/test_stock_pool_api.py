"""Stock commun par l'API des articles (lot 2b) : lecture, écriture, refus.

Le stock commun se lit dans `stock_pool`, jamais parmi les formats ; un
nouveau format y puise par `uses_common_stock`, sans stock propre ; le nom
interne du stock commun ne sort jamais.
"""

from decimal import Decimal

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.stock.models import StockMovement
from apps.subscriptions.test_utils import attach_subscription

from . import services
from .models import Product, ProductVariant
from .tests import format_row, setup_user_shop

POOL_NAME = '~stock-commun'
POOL = {
    'unit': 'kg',
    'selling_price': '11.50',
    'purchase_price': '8.00',
    'low_stock_threshold': '10',
    'initial_stock': '100',
}


def drawing_row(name: str, content: str, unit: str = 'kg', **extra) -> dict:
    return format_row(
        name,
        '50.00',
        unit=unit,
        base_quantity=content,
        uses_common_stock=True,
        **extra,
    )


class _ApiCase(TestCase):
    email = 'pool-api@example.com'

    def setUp(self):
        self.user, self.shop = setup_user_shop(self.email)
        attach_subscription(self.shop)
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def create(self, rows, stock_pool=POOL, **data):
        payload = {'name': 'Miel', 'type': 'product', 'variants': rows, **data}
        if stock_pool is not None:
            payload['stock_pool'] = stock_pool
        return self.client.post(reverse('product-list'), payload, format='json')

    def honey(self) -> dict:
        response = self.create(
            [
                drawing_row('Seau 4 kg', '4'),
                drawing_row('Seau 7 kg', '7'),
                drawing_row('Seau 23 kg', '23'),
            ]
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response.data

    def patch(self, product_id, data):
        url = reverse('product-detail', args=[product_id])
        return self.client.patch(url, data, format='json')

    def pool_of(self, product_id) -> ProductVariant:
        return ProductVariant.objects.get(product_id=product_id, is_stock_pool=True)

    def errors(self, response) -> dict:
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        return response.json()['errors']


class StockPoolCreateApiTest(_ApiCase):
    def test_pool_and_three_formats_created_together(self):
        data = self.honey()
        pool = self.pool_of(data['id'])
        self.assertEqual(
            (pool.unit, pool.stock_quantity, pool.purchase_price),
            ('kg', Decimal('100.000'), Decimal('8.00')),
        )
        movement = StockMovement.objects.get(variant=pool)
        self.assertEqual(
            (movement.is_initial, movement.unit_purchase_price),
            (True, Decimal('8.00')),
        )
        formats = ProductVariant.objects.filter(
            product_id=data['id'], is_stock_pool=False
        )  # noqa: E501
        self.assertEqual({v.stock_source_id for v in formats}, {pool.pk})
        self.assertEqual({v.stock_quantity for v in formats}, {Decimal('0')})
        self.assertFalse(
            StockMovement.objects.exclude(variant=pool)
            .filter(
                variant__product_id=data['id'],
            )
            .exists()
        )

    def test_sale_of_two_buckets_then_cancellation(self):
        data = self.honey()
        bucket = next(v for v in data['variants'] if v['packaging_name'] == 'Seau 4 kg')
        response = self.client.post(
            reverse('order-list'),
            {
                'items': [{'variant': bucket['id'], 'quantity': 2}],
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        pool = self.pool_of(data['id'])
        self.assertEqual(pool.stock_quantity, Decimal('92.000'))
        response = self.client.post(
            reverse('order-status', args=[response.data['id']]),
            {'status': 'cancelled'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        pool.refresh_from_db()
        self.assertEqual(pool.stock_quantity, Decimal('100.000'))

    def test_drawing_row_with_initial_stock_creates_nothing(self):
        response = self.create([drawing_row('Seau 4 kg', '4', initial_stock='3')])
        errors = self.errors(response)
        self.assertIn('initial_stock', errors['variants']['0'])
        self.assertFalse(Product.objects.filter(shop=self.shop).exists())
        self.assertFalse(StockMovement.objects.filter(shop=self.shop).exists())
        self.assertFalse(AuditLog.objects.filter(shop_id=self.shop.pk).exists())

    def test_drawing_row_with_its_own_price_or_threshold_refused(self):
        for field in ('purchase_price', 'low_stock_threshold'):
            with self.subTest(field=field):
                row = drawing_row('Seau 4 kg', '4', **{field: '2'})
                self.assertIn(field, self.errors(self.create([row]))['variants']['0'])  # noqa: E501
        self.assertFalse(Product.objects.filter(shop=self.shop).exists())

    def test_drawing_row_needs_a_convertible_content(self):
        row = format_row('Seau', '50.00', uses_common_stock=True)
        errors = self.errors(self.create([row]))['variants']['0']
        self.assertEqual(set(errors), {'unit', 'base_quantity'})
        errors = self.errors(self.create([drawing_row('Lot', '3', unit='piece')]))
        self.assertIn('base_quantity', errors['variants']['0'])
        self.assertFalse(Product.objects.filter(shop=self.shop).exists())

    def test_drawing_row_without_pool_refused(self):
        response = self.create([drawing_row('Seau 4 kg', '4')], stock_pool=None)
        self.assertEqual(
            self.errors(response)['variants']['0']['uses_common_stock'],
            ["Créez d'abord le stock commun de l'article."],
        )

    def test_invalid_pool_creates_nothing(self):
        response = self.create(
            [drawing_row('Seau 4 kg', '4')],
            stock_pool={**POOL, 'selling_price': '0'},
        )
        self.assertIn('selling_price', self.errors(response)['stock_pool'])
        response = self.create([format_row('Pot')], stock_pool={'selling_price': '2'})
        self.assertIn('unit', self.errors(response)['stock_pool'])
        self.assertFalse(Product.objects.filter(shop=self.shop).exists())

    def test_service_has_no_pool(self):
        response = self.create([format_row('Une heure')], type='service')
        self.assertIn('product', self.errors(response)['stock_pool'])
        self.assertFalse(Product.objects.filter(shop=self.shop).exists())

    def test_pool_with_single_variant_call_refused(self):
        response = self.client.post(
            reverse('product-list'),
            {
                'name': 'Miel',
                'type': 'product',
                'stock_pool': POOL,
                'variant': format_row('Pot'),
            },
            format='json',
        )
        self.assertIn('stock_pool', self.errors(response))
        self.assertFalse(Product.objects.filter(shop=self.shop).exists())

    def test_audit_records_unit_and_formats_without_amount(self):
        data = self.honey()
        logs = AuditLog.objects.filter(shop_id=self.shop.pk)
        created = logs.get(action='stock_pool_created')
        self.assertEqual(created.changes, {'product_id': data['id'], 'unit': 'kg'})
        attached = logs.filter(action='variant_stock_source_set').order_by(
            'object_repr'
        )
        self.assertEqual(
            [
                (log.object_repr, log.changes['base_quantity'], log.changes['unit'])
                for log in attached
            ],  # noqa: E501
            [
                ('Seau 23 kg', '23', 'kg'),
                ('Seau 4 kg', '4', 'kg'),
                ('Seau 7 kg', '7', 'kg'),
            ],  # noqa: E501
        )
        for log in (created, *attached):
            self.assertEqual(log.user, self.user)
            self.assertFalse(
                {'selling_price', 'purchase_price', 'amount'} & set(log.changes)
            )  # noqa: E501
            self.assertNotIn(POOL_NAME, log.object_repr)


class StockPoolReadApiTest(_ApiCase):
    def setUp(self):
        super().setUp()
        self.data = self.honey()
        self.product_id = self.data['id']

    def test_pool_read_apart_from_the_formats(self):
        pool = self.data['stock_pool']
        self.assertEqual(
            {key: pool[key] for key in ('unit', 'selling_price', 'purchase_price')},
            {'unit': 'kg', 'selling_price': '11.50', 'purchase_price': '8.00'},
        )
        self.assertEqual(
            (pool['stock_quantity'], pool['low_stock_threshold'], pool['stock_state']),
            ('100.000', '10.000', 'in'),
        )
        self.assertNotIn('initial_stock', pool)
        self.assertEqual(
            [v['packaging_name'] for v in self.data['variants']],
            ['Seau 4 kg', 'Seau 7 kg', 'Seau 23 kg'],
        )
        self.assertEqual(self.data['variant_count'], 3)
        self.assertEqual(
            (self.data['min_selling_price'], self.data['max_selling_price']),
            ('50.00', '50.00'),
        )

    def test_drawing_format_shows_what_the_pool_holds(self):
        by_name = {v['packaging_name']: v for v in self.data['variants']}
        pool_id = self.data['stock_pool']['id']
        expected = {'Seau 4 kg': '25.000', 'Seau 7 kg': '14.000', 'Seau 23 kg': '4.000'}
        for name, quantity in expected.items():
            with self.subTest(name=name):
                row = by_name[name]
                self.assertEqual(
                    (row['stock_quantity'], row['available_quantity']),
                    (quantity, quantity),
                )
                self.assertEqual(
                    (row['is_stock_pool'], str(row['stock_source'])),
                    (False, pool_id),
                )

    def test_product_without_pool_reads_null(self):
        response = self.create([format_row('Taille S')], stock_pool=None, name='Lin')
        self.assertIsNone(response.data['stock_pool'])
        self.assertIsNone(response.data['variants'][0]['stock_source'])

    def test_internal_name_never_in_the_responses(self):
        pool = self.pool_of(self.product_id)
        urls = (
            reverse('product-list'),
            reverse('product-detail', args=[self.product_id]),
            reverse('product-variant-list', args=[self.product_id]),
            reverse('product-variant-detail', args=[self.product_id, pool.pk]),
        )
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertNotIn(POOL_NAME, response.content.decode())

    def test_list_reads_the_pool_stock_in_its_unit(self):
        self.create([format_row('Taille S')], stock_pool=None, name='Lin')
        rows = self.client.get(reverse('product-list')).data['results']
        by_name = {row['name']: row for row in rows}
        self.assertEqual(
            (by_name['Miel']['total_stock'], by_name['Miel']['stock_unit']),
            ('100.000', 'kg'),
        )
        self.assertIsNone(by_name['Lin']['stock_unit'])

    def test_list_never_adds_pieces_to_the_pool(self):
        # Format au stock propre dans un article à stock commun (API seulement) :
        # la liste ne lit que le stock commun, jamais 100 kg + 3 pièces.
        product = Product.objects.get(pk=self.product_id)
        ProductVariant.objects.create(
            product=product, shop=self.shop, packaging_name='Pot', unit='kg',
            base_quantity=Decimal('1'),
            selling_price=Decimal('5.00'), stock_quantity=Decimal('3'),
        )
        row = self.client.get(reverse('product-list')).data['results'][0]
        self.assertEqual((row['total_stock'], row['stock_unit']), ('100.000', 'kg'))

    def test_variants_endpoint_lists_the_sellable_formats_only(self):
        url = reverse('product-variant-list', args=[self.product_id])
        rows = self.client.get(url).data
        rows = rows['results'] if isinstance(rows, dict) else rows
        self.assertEqual(len(rows), 3)
        self.assertFalse(any(row['is_stock_pool'] for row in rows))

    def test_list_queries_do_not_grow_with_the_formats(self):
        def count() -> int:
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(reverse('product-list'))
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            return len(queries)

        before = count()
        for index in range(3):
            self.create(
                [drawing_row('Seau 4 kg', '4'), drawing_row('Pot 250 g', '250', 'g')],
                name=f'Miel {index}',
            )
        self.assertEqual(count(), before)


class StockPoolUpdateApiTest(_ApiCase):
    def setUp(self):
        super().setUp()
        self.data = self.honey()
        self.product_id = self.data['id']
        self.pool = self.pool_of(self.product_id)

    def rows(self, **changes) -> list[dict]:
        keys = ('id', 'packaging_name', 'selling_price')
        rows = [{key: v[key] for key in keys} for v in self.data['variants']]
        rows[0].update(changes)
        return rows

    def unchanged(self):
        self.pool.refresh_from_db()
        self.assertEqual(
            (self.pool.unit, self.pool.selling_price, self.pool.stock_quantity),
            ('kg', Decimal('11.50'), Decimal('100.000')),
        )

    def test_prices_and_threshold_change(self):
        response = self.patch(
            self.product_id,
            {
                'stock_pool': {
                    'selling_price': '12.00',
                    'purchase_price': '8.50',
                    'low_stock_threshold': '5',
                }
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data['stock_pool']['selling_price'], '12.00')
        self.pool.refresh_from_db()
        self.assertEqual(
            (self.pool.purchase_price, self.pool.low_stock_threshold),
            (Decimal('8.50'), Decimal('5.000')),
        )

    def test_absent_key_changes_nothing(self):
        response = self.patch(self.product_id, {'description': 'Miel de fleurs'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['stock_pool']['id'], str(self.pool.pk))
        self.unchanged()

    def test_unit_initial_stock_and_removal_refused(self):
        cases = (
            ({'unit': 'L'}, 'unit'),
            ({'initial_stock': '5'}, 'initial_stock'),
            ({'selling_price': '0'}, 'selling_price'),
        )
        for data, field in cases:
            with self.subTest(field=field):
                errors = self.errors(self.patch(self.product_id, {'stock_pool': data}))
                self.assertIn(field, errors['stock_pool'])
        errors = self.errors(self.patch(self.product_id, {'stock_pool': None}))
        self.assertEqual(errors['stock_pool'], ['Le stock commun ne se supprime pas.'])
        self.unchanged()
        self.assertEqual(StockMovement.objects.filter(variant=self.pool).count(), 1)

    def test_new_drawing_format_added_on_update(self):
        rows = [*self.rows(), drawing_row('Pot 250 g', '250', 'g')]
        response = self.patch(self.product_id, {'variants': rows})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        pot = next(
            v for v in response.data['variants'] if v['packaging_name'] == 'Pot 250 g'
        )  # noqa: E501
        self.assertEqual(
            (str(pot['stock_source']), pot['available_quantity']),
            (str(self.pool.pk), '400.000'),
        )

    def test_existing_format_neither_attached_nor_detached(self):
        lin = self.create(
            [format_row('Taille S'), drawing_row('Coupon 4 kg', '4')], name='Lin'
        ).data
        own = {'id': lin['variants'][0]['id'], **format_row('Taille S')}
        cases = (
            (
                lin['id'],
                [{**own, 'uses_common_stock': True}],
                services.EXISTING_TO_POOL_MESSAGE,
            ),  # noqa: E501
            (
                self.product_id,
                self.rows(uses_common_stock=False),
                services.DETACH_FROM_POOL_MESSAGE,
            ),  # noqa: E501
        )
        for product_id, rows, message in cases:
            with self.subTest(message=message):
                errors = self.errors(self.patch(product_id, {'variants': rows}))
                self.assertEqual(
                    errors['variants']['0']['uses_common_stock'], [message]
                )
        self.assertIsNone(ProductVariant.objects.get(pk=own['id']).stock_source_id)
        drawing = ProductVariant.objects.get(pk=self.data['variants'][0]['id'])
        self.assertEqual(drawing.stock_source_id, self.pool.pk)

    def test_pool_added_to_an_existing_product_starts_at_zero(self):
        lin = self.create([format_row('Taille S')], stock_pool=None, name='Lin').data
        response = self.patch(
            lin['id'],
            {
                'stock_pool': {'unit': 'm', 'selling_price': '9.00'},
                'variants': [
                    {'id': lin['variants'][0]['id'], **format_row('Taille S')},
                    drawing_row('Coupon 2 m', '2', 'm'),
                ],
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            (
                response.data['stock_pool']['unit'],
                response.data['stock_pool']['stock_quantity'],
            ),  # noqa: E501
            ('m', '0.000'),
        )
        self.assertEqual(len(response.data['variants']), 2)

    def test_invalid_row_leaves_the_pool_unchanged(self):
        response = self.patch(
            self.product_id,
            {
                'stock_pool': {'selling_price': '20.00'},
                'variants': [
                    *self.rows(),
                    drawing_row('Pot', '250', 'g', initial_stock='1'),
                ],
            },
        )
        self.assertIn('initial_stock', self.errors(response)['variants']['3'])
        self.unchanged()
        self.assertEqual(
            ProductVariant.objects.filter(product_id=self.product_id).count(), 4
        )  # noqa: E501

    def test_variants_endpoint_refuses_uses_common_stock(self):
        url = reverse('product-variant-list', args=[self.product_id])
        response = self.client.post(
            url, drawing_row('Pot 250 g', '250', 'g'), format='json'
        )  # noqa: E501
        self.assertIn('uses_common_stock', self.errors(response))
        self.assertEqual(
            ProductVariant.objects.filter(product_id=self.product_id).count(), 4
        )  # noqa: E501


class StockPoolWithoutFormatApiTest(_ApiCase):
    """Un stock commun sans format en vente qui y puise ne sert à rien : refusé
    à la création comme en modification (lot 3, correctif b)."""

    def assert_refused(self, response):
        self.assertEqual(
            self.errors(response)['variants'], [services.POOL_WITHOUT_FORMAT_MESSAGE]
        )

    def test_pool_with_no_format_refused(self):
        self.assertIn('variants', self.errors(self.create([])))
        with self.assertRaises(ValidationError) as caught:
            services.create_product(
                self.shop,
                self.user,
                {'name': 'Miel', 'type': 'product'},
                [],
                {'unit': 'kg', 'selling_price': Decimal('11.50')},
            )
        self.assertEqual(
            caught.exception.detail['variants'], [services.POOL_WITHOUT_FORMAT_MESSAGE]
        )
        self.assertFalse(Product.objects.filter(shop=self.shop).exists())

    def test_pool_without_drawing_format_refused(self):
        self.assert_refused(self.create([format_row('Pot'), format_row('Seau')]))
        self.assertFalse(Product.objects.filter(shop=self.shop).exists())

    def test_pool_added_alone_on_update_refused(self):
        lin = self.create([format_row('Taille S')], stock_pool=None, name='Lin').data
        response = self.patch(
            lin['id'], {'stock_pool': {'unit': 'm', 'selling_price': '9.00'}}
        )
        self.assert_refused(response)
        self.assertFalse(
            ProductVariant.objects.filter(
                product_id=lin['id'], is_stock_pool=True
            ).exists()  # noqa: E501
        )

    def test_last_drawing_format_stays_on_sale(self):
        lin = self.create([format_row('Taille S')], stock_pool=None, name='Lin').data
        own = {'id': lin['variants'][0]['id'], **format_row('Taille S')}
        response = self.patch(
            lin['id'],
            {
                'stock_pool': {'unit': 'm', 'selling_price': '9.00'},
                'variants': [own, drawing_row('Coupon 2 m', '2', 'm')],
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        coupon = next(v for v in response.data['variants'] if v['stock_source'])
        rows = [
            own,
            {
                'id': coupon['id'],
                **format_row('Coupon 2 m', '50.00'),
                'is_active': False,
            },
        ]  # noqa: E501
        self.assert_refused(self.patch(lin['id'], {'variants': rows}))
        url = reverse('product-variant-detail', args=[lin['id'], coupon['id']])
        response = self.client.patch(url, {'is_active': False}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(ProductVariant.objects.get(pk=coupon['id']).is_active)


class DrawingRowWithoutPoolServiceTest(_ApiCase):
    def test_refused_as_a_validation_error(self):
        """Sans stock commun, une ligne qui puise est refusée (400), jamais un
        `assert` (désactivé par `python -O`)."""
        product = Product.objects.create(shop=self.shop, name='Miel', type='product')
        with self.assertRaises(ValidationError) as caught:
            services._create_variant_row(
                product, self.user, drawing_row('Seau 4 kg', '4'), 2, None
            )
        self.assertEqual(
            caught.exception.detail['variants'][2]['uses_common_stock'],
            [services.POOL_MISSING_MESSAGE],
        )
        self.assertFalse(ProductVariant.objects.filter(product=product).exists())


class StockPoolIsolationApiTest(_ApiCase):
    email = 'pool-api-a@example.com'

    def test_other_shop_pool_neither_read_nor_written(self):
        self.honey()
        intruder, other_shop = setup_user_shop('pool-api-b@example.com')
        product = Product.objects.get(shop=self.shop)
        pool = self.pool_of(product.pk)
        client = APIClient()
        client.force_authenticate(user=intruder)
        self.assertEqual(client.get(reverse('product-list')).data['count'], 0)
        urls = (
            reverse('product-detail', args=[product.pk]),
            reverse('product-variant-detail', args=[product.pk, pool.pk]),
        )
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(client.get(url).status_code, status.HTTP_404_NOT_FOUND)
        response = client.patch(
            urls[0],
            {'stock_pool': {'selling_price': '1.00'}},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        pool.refresh_from_db()
        self.assertEqual(pool.selling_price, Decimal('11.50'))
        self.assertFalse(AuditLog.objects.filter(shop_id=other_shop.pk).exists())
