"""Passage d'un article existant au stock commun (lot 5).

Miel : 12 pots de 250 g (vente 6,00, achat 2,10) et 3 seaux de 4 kg (vente
50,00, achat 30,00), comptés à la pièce. Stock commun en kg : 12 × 0,250 +
3 × 4 = 15 kg ; prix d'achat proposé 115,20 / 15 = 7,68 €/kg ; à 14,80 €/kg de
prix de vente de référence, les valeurs ne changent pas (222,00 et 115,20).
"""

import json
from decimal import Decimal
from unittest.mock import patch

from django.db import transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.core.testing import race_on_lock
from apps.shops.models import ShopMember
from apps.stock.errors import StockRuleError
from apps.stock.models import StockMovement
from apps.stock.services import ExitLine, create_exit, create_movement
from apps.subscriptions.test_utils import attach_subscription

from . import conversion
from .conversion import RECEIVED_REASON, TRANSFERRED_REASON, FormatContent
from .models import Product, ProductVariant
from .tests import setup_user_shop


def add_format(
    shop,
    product,
    name,
    *,
    stock='0',
    price='10.00',
    purchase=None,
    unit='piece',
    base='1',
    active=True,
):
    variant = ProductVariant.objects.create(
        shop=shop,
        product=product,
        packaging_name=name,
        unit=unit,
        base_quantity=base,
        selling_price=price,
        purchase_price=purchase,
        low_stock_threshold='2',
        is_active=active,
    )
    if Decimal(stock):
        create_movement(shop, variant, 'adjustment', Decimal(stock))
        variant.refresh_from_db()
    return variant


def honey(shop):
    product = Product.objects.create(shop=shop, name='Miel')
    pot = add_format(
        shop, product, 'Pot 250 g', stock='12', price='6.00', purchase='2.10'
    )  # noqa: E501
    bucket = add_format(
        shop, product, 'Seau 4 kg', stock='3', price='50.00', purchase='30.00'
    )  # noqa: E501
    return product, pot, bucket


def contents(pot, bucket):
    return [
        {'variant_id': str(pot.pk), 'unit': 'g', 'base_quantity': '250'},
        {'variant_id': str(bucket.pk), 'unit': 'kg', 'base_quantity': '4'},
    ]


class _ConversionCase(TestCase):
    email = 'convert@example.com'

    def setUp(self):
        self.user, self.shop = setup_user_shop(self.email)
        attach_subscription(self.shop)
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.product, self.pot, self.bucket = honey(self.shop)

    def url(self, name, product=None):
        return reverse(name, args=[(product or self.product).pk])

    def preview(self, formats=None, unit='kg', product=None):
        return self.client.post(
            self.url('product-conversion-preview', product),
            {'unit': unit, 'formats': formats or contents(self.pot, self.bucket)},
            format='json',
        )

    def confirm(self, formats=None, *, unit='kg', preview=None, product=None, **extra):  # noqa: E501
        formats = formats or contents(self.pot, self.bucket)
        if preview is None:
            preview = self.preview(formats, unit, product).data
        stocks = {
            line['variant_id']: line['stock_quantity'] for line in preview['lines']
        }  # noqa: E501
        payload = {
            'unit': unit,
            'formats': [
                {**f, 'expected_stock': stocks[f['variant_id']]} for f in formats
            ],  # noqa: E501
            'purchase_price': '7.68',
            'selling_price': '14.80',
            'purchase_value_before': preview['purchase_value_before'],
            'sale_value_before': preview['sale_value_before'],
            **extra,
        }
        return self.client.post(
            self.url('product-conversion', product),
            payload,
            format='json',
        )

    def stock(self, variant):
        variant.refresh_from_db()
        return variant.stock_quantity

    def pool(self, product=None):
        return ProductVariant.objects.filter(
            product=product or self.product,
            is_stock_pool=True,
        ).first()

    def errors(self, response):
        return response.data['errors']


class ConversionPreviewTest(_ConversionCase):
    def test_contents_in_grams_and_kilograms_sum_exactly(self):
        response = self.preview()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        data = response.data
        self.assertEqual(
            (data['unit'], data['quantity'], data['counted_quantity']),
            ('kg', '15.000', '15.000'),
        )
        self.assertEqual(
            (data['purchase_value_before'], data['sale_value_before']),
            ('115.20', '222.00'),
        )
        self.assertEqual(data['proposed_purchase_price'], '7.68')
        self.assertEqual(
            [
                (line['content'], line['quantity'], line['unit_selling_price'])
                for line in data['lines']
            ],  # noqa: E501
            [('0.250', '3.000', '24.00'), ('4.000', '12.000', '12.50')],
        )
        self.assertEqual(data['unpriced_ids'], [])

    def test_preview_writes_nothing(self):
        self.preview()
        self.assertIsNone(self.pool())
        self.assertEqual(
            StockMovement.objects.filter(reason=TRANSFERRED_REASON).count(), 0
        )  # noqa: E501

    def test_formats_without_purchase_price_are_listed(self):
        ProductVariant.objects.filter(pk=self.pot.pk).update(purchase_price=None)
        data = self.preview().data
        self.assertEqual(data['unpriced_ids'], [str(self.pot.pk)])
        # Seul le seau a un prix : 90,00 / 12 kg.
        self.assertEqual(data['proposed_purchase_price'], '7.50')
        self.assertEqual(data['purchase_value_before'], '90.00')

    def test_no_priced_stock_proposes_no_price(self):
        ProductVariant.objects.filter(product=self.product).update(purchase_price=None)
        self.assertIsNone(self.preview().data['proposed_purchase_price'])


class ConversionTest(_ConversionCase):
    def test_stock_moves_to_the_pool_and_history_is_kept(self):
        response = self.confirm()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        pool = self.pool()
        self.assertEqual(response.data['stock_pool_id'], str(pool.pk))
        self.assertEqual(
            (pool.unit, pool.base_quantity, pool.stock_quantity),
            ('kg', Decimal('1.000'), Decimal('15.000')),
        )
        self.assertEqual(
            (pool.selling_price, pool.purchase_price),
            (Decimal('14.80'), Decimal('7.68')),
        )  # noqa: E501
        self.assertEqual(
            list(
                pool.stock_movements.values_list('movement_type', 'quantity', 'reason')
            ),
            [('adjustment', Decimal('15.000'), RECEIVED_REASON)],
        )
        for variant, stock in ((self.pot, '-12.000'), (self.bucket, '-3.000')):
            moves = list(
                variant.stock_movements.order_by('created_at').values_list(
                    'quantity', 'reason'
                )
            )  # noqa: E501
            self.assertEqual(len(moves), 2)  # historique d'avant conservé
            self.assertEqual(moves[-1], (Decimal(stock), TRANSFERRED_REASON))
            self.assertEqual(self.stock(variant), 0)

    def test_formats_draw_from_the_pool_with_their_content(self):
        self.confirm()
        pool = self.pool()
        self.pot.refresh_from_db()
        self.assertEqual(
            (self.pot.stock_source_id, self.pot.unit, self.pot.base_quantity),
            (pool.pk, 'g', Decimal('250.000')),
        )
        self.assertEqual(
            (self.pot.purchase_price, self.pot.low_stock_threshold), (None, None)
        )  # noqa: E501
        with self.assertRaises(StockRuleError):
            create_movement(self.shop, self.pot, 'in', 1)
        create_movement(self.shop, self.pot, 'reservation', 2)
        self.assertEqual(self.stock(pool), Decimal('14.500'))

    def test_negative_stock_counts_and_is_neutralised(self):
        create_movement(self.shop, self.bucket, 'adjustment', Decimal('-4'))
        preview = self.preview().data
        # 3 kg de pots, −1 seau = −4 kg : −1 kg. La valeur de vente ne compte
        # que les pots (stock > 0) ; après, un stock négatif ne vaut rien.
        self.assertEqual(
            (preview['quantity'], preview['counted_quantity']), ('-1.000', '0.000')
        )  # noqa: E501
        self.assertEqual(preview['sale_value_before'], '72.00')
        response = self.confirm(preview=preview, gap_acknowledged=True)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(self.stock(self.pool()), Decimal('-1.000'))
        self.assertEqual(
            self.bucket.stock_movements.order_by('-created_at').values_list(
                'quantity', flat=True
            )[0],  # noqa: E501
            Decimal('1.000'),
        )

    def test_zero_sum_writes_no_pool_movement(self):
        create_movement(self.shop, self.pot, 'adjustment', Decimal('-12'))
        create_movement(self.shop, self.bucket, 'adjustment', Decimal('-3'))
        response = self.confirm(purchase_price=None)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertFalse(self.pool().stock_movements.exists())
        self.assertFalse(
            StockMovement.objects.filter(reason=TRANSFERRED_REASON).exists()
        )  # noqa: E501

    def test_unchosen_format_keeps_its_own_stock(self):
        jar = add_format(self.shop, self.product, 'Pot 1 kg', stock='2', active=False)
        response = self.confirm()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        jar.refresh_from_db()
        self.assertEqual(
            (jar.stock_source_id, jar.stock_quantity), (None, Decimal('2.000'))
        )  # noqa: E501

    def test_chosen_inactive_format_enters_the_values(self):
        jar = add_format(
            self.shop, self.product, 'Pot 1 kg', stock='2', price='20.00', active=False
        )  # noqa: E501
        formats = [
            *contents(self.pot, self.bucket),
            {'variant_id': str(jar.pk), 'unit': 'kg', 'base_quantity': '1'},
        ]  # noqa: E501
        preview = self.preview(formats).data
        # Inactif : hors des valeurs avant ; ses 2 kg comptent après.
        self.assertEqual(
            (preview['quantity'], preview['sale_value_before']), ('17.000', '222.00')
        )  # noqa: E501
        self.assertEqual(
            self.confirm(formats, preview=preview).status_code,
            status.HTTP_400_BAD_REQUEST,
        )  # noqa: E501
        response = self.confirm(formats, preview=preview, gap_acknowledged=True)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_audit_log_has_no_amount(self):
        self.confirm()
        log = AuditLog.objects.get(action='stock_pool_converted')
        self.assertEqual(log.changes['unit'], 'kg')
        self.assertEqual(
            [(f['unit'], f['base_quantity']) for f in log.changes['formats']],
            [('g', '250'), ('kg', '4')],
        )
        dumped = json.dumps(log.changes)
        for word in ('price', 'value', '7.68', '14.8'):
            self.assertNotIn(word, dumped)

    def test_all_or_nothing(self):
        before = StockMovement.objects.count()
        error = ValidationError({'variants': ['refus']})
        with patch('apps.products.conversion.check_stock_pools', side_effect=error):
            response = self.confirm()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIsNone(self.pool())
        self.assertEqual(StockMovement.objects.count(), before)
        self.pot.refresh_from_db()
        self.assertEqual(
            (self.pot.unit, self.pot.stock_source_id, self.pot.stock_quantity),
            ('piece', None, Decimal('12.000')),
        )
        self.assertFalse(
            AuditLog.objects.filter(action='stock_pool_converted').exists()
        )  # noqa: E501

    def test_pieces_preview_then_confirm(self):
        """Œufs à la pièce, en boîte de 6 et de 12 (10, 4 et 3 en stock) : stock
        commun en pièces 10 + 24 + 36 = 70 ; achat 0,30 (21,00) et vente estimée
        0,44 la pièce (30,80), sans écart. Une boîte de 12 vendue en retire 12."""
        product = Product.objects.create(shop=self.shop, name='Œufs')
        formats = [
            add_format(
                self.shop, product, name, stock=stock, price=price, purchase=purchase
            )
            for name, stock, price, purchase in (
                ('Pièce', '10', '0.50', '0.30'),
                ('Boîte de 6', '4', '2.70', '1.80'),
                ('Boîte de 12', '3', '5.00', '3.60'),
            )
        ]
        rows = [
            {'variant_id': str(v.pk), 'unit': 'piece', 'base_quantity': content}
            for v, content in zip(formats, ('1', '6', '12'), strict=True)
        ]
        preview = self.preview(rows, 'piece', product)
        self.assertEqual(preview.status_code, status.HTTP_200_OK, preview.data)
        data = preview.data
        self.assertEqual((data['unit'], data['quantity']), ('piece', '70.000'))
        self.assertEqual(
            [(line['quantity'], line['unit_selling_price']) for line in data['lines']],
            [('10.000', '0.50'), ('24.000', '0.45'), ('36.000', '0.42')],
        )
        self.assertEqual(
            (
                data['purchase_value_before'],
                data['sale_value_before'],
                data['proposed_purchase_price'],
            ),
            ('21.00', '30.80', '0.30'),
        )
        response = self.confirm(
            rows,
            unit='piece',
            preview=data,
            product=product,
            purchase_price='0.30',
            selling_price='0.44',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        pool = self.pool(product)
        self.assertEqual(
            (pool.unit, pool.stock_quantity), ('piece', Decimal('70.000'))
        )
        box = formats[2]
        box.refresh_from_db()
        self.assertEqual(
            (box.stock_source_id, box.unit, box.base_quantity),
            (pool.pk, 'piece', Decimal('12.000')),
        )
        create_movement(self.shop, box, 'reservation', 1)
        self.assertEqual(self.stock(pool), Decimal('58.000'))


class ConversionValuesTest(_ConversionCase):
    """Les valeurs « après » de l'aperçu sont celles de la zakat et de la page Stock."""

    def values(self):
        from apps.zakat.services import compute_stock_values

        return compute_stock_values(self.shop)

    def test_no_gap_keeps_zakat_values(self):
        before = self.values()
        self.assertEqual(self.confirm().status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.values(), before)
        self.assertEqual(
            (before.sale, before.purchase), (Decimal('222.00'), Decimal('115.20'))
        )  # noqa: E501

    def test_gap_requires_acknowledgment(self):
        response = self.confirm(selling_price='15.00')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('gap_acknowledged', self.errors(response))
        self.assertIsNone(self.pool())
        response = self.confirm(selling_price='15.00', gap_acknowledged=True)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        # 15 kg × 15,00 = 225,00 : la valeur après de l'aperçu.
        self.assertEqual(self.values().sale, Decimal('225.00'))

    def test_seven_kilo_bucket_rounds_the_unit_price(self):
        # Un seau de 7 kg à 80,00 € : 11,43 €/kg × 7 = 80,01 € (écart +0,01).
        product = Product.objects.create(shop=self.shop, name='Huile')
        bucket = add_format(
            self.shop, product, 'Seau 7 kg', stock='1', price='90.00', purchase='80.00'
        )  # noqa: E501
        other = add_format(self.shop, product, 'Bidon 1 kg', price='15.00')
        formats = [
            {'variant_id': str(bucket.pk), 'unit': 'kg', 'base_quantity': '7'},
            {'variant_id': str(other.pk), 'unit': 'kg', 'base_quantity': '1'},
        ]
        preview = self.preview(formats, product=product).data
        self.assertEqual(preview['proposed_purchase_price'], '11.43')
        response = self.confirm(
            formats,
            preview=preview,
            product=product,
            purchase_price='11.43',
            selling_price='12.86',
        )
        self.assertIn('gap_acknowledged', self.errors(response))


class ConversionRefusalTest(_ConversionCase):
    def assert_refused(self, response, key='formats'):
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )  # noqa: E501
        self.assertIn(key, self.errors(response))
        self.assertIsNone(self.pool())
        return self.errors(response)[key]

    def test_content_beyond_three_decimals(self):
        formats = contents(self.pot, self.bucket)
        formats[0]['base_quantity'] = '0.5'  # 0,5 g = 0,0005 kg
        errors = self.assert_refused(self.preview(formats))
        self.assertIn('3 décimales', str(errors[0]['base_quantity'][0]))
        self.assertEqual(errors[1], {})

    def test_stock_times_content_beyond_three_decimals_names_the_format(self):
        create_movement(self.shop, self.pot, 'adjustment', Decimal('0.005'))
        errors = self.assert_refused(self.preview())
        self.assertIn('« Pot 250 g »', str(errors[0]['base_quantity'][0]))

    def test_other_unit_family(self):
        formats = contents(self.pot, self.bucket)
        formats[0]['unit'] = 'mL'
        errors = self.assert_refused(self.preview(formats))
        self.assertIn('mL', str(errors[0]['base_quantity'][0]))

    def test_measured_format_keeps_its_content_and_family(self):
        product = Product.objects.create(shop=self.shop, name='Riz')
        bulk = add_format(
            self.shop, product, 'Vrac', unit='kg', stock='2.5', price='3.00'
        )  # noqa: E501
        bag = add_format(self.shop, product, 'Sac 5 kg', stock='2', price='14.00')
        bag_row = {'variant_id': str(bag.pk), 'unit': 'kg', 'base_quantity': '5'}

        def preview(row, unit='kg'):
            return self.preview(
                [{'variant_id': str(bulk.pk), **row}, bag_row], unit, product
            )  # noqa: E501

        same = preview({'unit': 'g', 'base_quantity': '1000'})
        self.assertEqual(same.status_code, status.HTTP_200_OK, same.data)
        self.assertEqual(same.data['quantity'], '12.500')
        changed = preview({'unit': 'kg', 'base_quantity': '2'})
        self.assertIn('ne change pas', str(self.errors(changed)['formats'][0]))
        other = preview({'unit': 'kg', 'base_quantity': '1'}, unit='L')
        self.assertIn('se vend en kg', str(self.errors(other)['formats'][0]))

    def test_single_format_product(self):
        product = Product.objects.create(shop=self.shop, name='Savon')
        soap = add_format(self.shop, product, 'Pain', stock='4')
        response = self.preview(
            [{'variant_id': str(soap.pk), 'unit': 'piece', 'base_quantity': '1'}],
            'piece',
            product,
        )
        self.assertIn('un seul format', str(self.errors(response)['product']))

    def test_product_with_a_pool(self):
        self.assertEqual(self.confirm().status_code, status.HTTP_201_CREATED)
        response = self.preview()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_service(self):
        Product.objects.filter(pk=self.product.pk).update(type='service')
        self.assert_refused(self.preview(), 'product')

    def test_only_inactive_formats(self):
        ProductVariant.objects.filter(product=self.product).update(is_active=False)
        errors = self.assert_refused(self.preview(), 'product')
        self.assertIn('en vente', str(errors))

    def test_duplicate_and_foreign_formats(self):
        formats = contents(self.pot, self.bucket)
        self.assert_refused(self.preview([formats[0], formats[0]]))
        other = Product.objects.create(shop=self.shop, name='Autre')
        stranger = add_format(self.shop, other, 'Unité')
        formats[1]['variant_id'] = str(stranger.pk)
        self.assert_refused(self.preview(formats))

    def test_stale_stock_or_values(self):
        preview = self.preview().data
        create_movement(self.shop, self.pot, 'adjustment', Decimal('1'))
        response = self.confirm(preview=preview)
        self.assertEqual((response.status_code, response.data['code']), (409, 'stale'))
        preview = self.preview().data
        ProductVariant.objects.filter(pk=self.bucket.pk).update(purchase_price='31.00')
        response = self.confirm(preview=preview)
        self.assertEqual((response.status_code, response.data['code']), (409, 'stale'))
        self.assertIsNone(self.pool())


class ConversionOrdersTest(_ConversionCase):
    def order(self, variant, quantity=1):
        from apps.orders import services as orders

        order = orders.create_order(self.shop, self.user)
        orders.add_item(order, variant, quantity, user=self.user)
        orders.reserve_stock(order, self.user)
        return order

    def test_open_orders_block_and_five_are_listed(self):
        orders = [self.order(self.pot) for _ in range(6)]
        response = self.confirm()
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(
            (
                response.data['code'],
                response.data['count'],
                response.data['order_numbers'],
            ),  # noqa: E501
            ('open_orders', 6, [o.order_number for o in orders[:5]]),
        )
        self.assertIsNone(self.pool())

    def open_orders(self):
        response = self.preview()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response.data['open_orders']

    def test_preview_reports_open_orders_without_refusing(self):
        self.assertEqual(self.open_orders(), {'numbers': [], 'count': 0})
        first = self.order(self.bucket)
        self.assertEqual(
            self.open_orders(), {'numbers': [first.order_number], 'count': 1},
        )
        orders = [first] + [self.order(self.pot) for _ in range(5)]
        self.assertEqual(
            self.open_orders(),
            {'numbers': [o.order_number for o in orders[:5]], 'count': 6},
        )

    def test_preview_ignores_shipped_orders(self):
        from apps.orders import services as orders

        self.shop.fulfillment_mode = 'delivery'  # « préparée » existe en livraison
        self.shop.save(update_fields=['fulfillment_mode'])
        orders.advance_order_to(self.order(self.pot), 'shipped', self.user)
        prepared = self.order(self.bucket)
        orders.advance_order_to(prepared, 'prepared', self.user)
        self.assertEqual(
            self.open_orders(), {'numbers': [prepared.order_number], 'count': 1},
        )

    def test_shipped_order_cancelled_after_conversion_credits_the_pool(self):
        from apps.orders import services as orders

        order = self.order(self.pot, 2)
        orders.advance_order_to(order, 'shipped', self.user)
        response = self.confirm(gap_acknowledged=True)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        pool = self.pool()
        self.assertEqual(self.stock(pool), Decimal('14.500'))  # 10 pots + 3 seaux
        order.refresh_from_db()
        orders.transition_status(order, orders.allowed_transitions(order)[0], self.user)
        orders.transition_status(order, 'cancelled', self.user)
        # Libération de 2 pots : 2 × 0,250 kg sur le stock commun.
        self.assertEqual(self.stock(pool), Decimal('15.000'))
        release = pool.stock_movements.get(movement_type='release')
        self.assertEqual(release.quantity, Decimal('0.500'))


class ConversionAccessTest(_ConversionCase):
    def test_other_shop_product_is_not_found(self):
        other_user, other_shop = setup_user_shop('convert-other@example.com')
        attach_subscription(other_shop)
        self.client.force_authenticate(user=other_user)
        self.assertEqual(self.preview().status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            self.client.post(
                self.url('product-conversion'), {}, format='json'
            ).status_code,
            404,
        )  # noqa: E501

    def test_same_roles_as_stock_adjustment(self):
        member = ShopMember.objects.get(user=self.user)
        member.role, member.permissions = 'staff', ['products']
        member.save()
        self.assertEqual(self.preview().status_code, status.HTTP_403_FORBIDDEN)
        member.permissions = ['stock']
        member.save()
        self.assertEqual(self.preview().status_code, status.HTTP_200_OK)


class ConversionConcurrencyTest(TransactionTestCase):
    """Conversion, ventes et sorties en même temps : jamais d'interblocage, ni
    de stock perdu. Ordre des verrous : l'article, puis les formats par id."""

    serialized_rollback = True

    def setUp(self):
        self.user, self.shop = setup_user_shop('convert-race@example.com')
        self.product, pot, bucket = honey(self.shop)
        self.a, self.b = sorted((pot, bucket), key=lambda v: v.pk)
        self.items = [
            FormatContent(v.pk, 'piece', Decimal('1')) for v in (self.a, self.b)
        ]

    def convert(self):
        plan = conversion.preview_conversion(self.product, 'piece', self.items)
        items = [
            FormatContent(
                i.variant_id, i.unit, i.base_quantity, line.variant.stock_quantity
            )  # noqa: E501
            for i, line in zip(self.items, plan.lines, strict=True)
        ]
        return lambda: conversion.convert_to_common_stock(
            self.product,
            self.user,
            unit='piece',
            items=items,
            purchase_price=None,
            selling_price=Decimal('10.00'),
            values_before=(plan.purchase_value_before, plan.sale_value_before),
            gap_acknowledged=True,
        )

    def order(self, variants):
        """Commande aux lignes saisies dans cet ordre, sans réservation."""
        from apps.orders import services as orders

        order = orders.create_order(self.shop, self.user)
        for variant in variants:
            orders.add_item(order, variant, 1, user=self.user)
        return order.pk

    def reserve(self, order_id):
        from apps.orders import services as orders
        from apps.orders.models import Order

        def run():
            with transaction.atomic():
                orders.reserve_stock(Order.objects.get(pk=order_id), self.user)

        return run

    def failures(self, results):
        return {k: v for k, v in results.items() if isinstance(v, BaseException)}

    def pools(self):
        return ProductVariant.objects.filter(product=self.product, is_stock_pool=True)

    def test_two_orders_with_formats_in_opposite_order(self):
        # Lignes saisies b puis a, et a puis b : sans le tri, chacune tiendrait
        # son premier format et attendrait celui de l'autre.
        first, second = self.order([self.b, self.a]), self.order([self.a, self.b])
        results = race_on_lock(
            (StockMovement, 'save'),
            self.reserve(first),
            self.reserve(second),
        )
        self.assertEqual(self.failures(results), {})
        for variant in (self.a, self.b):
            stock = variant.stock_quantity
            variant.refresh_from_db()
            self.assertEqual(variant.stock_quantity, stock - 2)

    def test_order_reserving_in_opposite_order_against_a_conversion(self):
        # Lignes saisies b puis a : sans le tri, la commande tiendrait b et
        # attendrait a, tenu par la conversion qui attendrait b.
        order = self.order([self.b, self.a])
        results = race_on_lock(
            (StockMovement, 'save'), self.reserve(order), self.convert()
        )  # noqa: E501
        self.assertIsNone(results['save'])
        self.assertIsInstance(results['issue'], conversion.OpenOrdersError)
        self.assertFalse(self.pools().exists())

    def test_order_after_conversion_is_refused(self):
        order = self.order([self.a])
        results = race_on_lock(
            (StockMovement, 'save'), self.convert(), self.reserve(order)
        )  # noqa: E501
        self.assertIsInstance(results['save'], ProductVariant)
        self.assertIsInstance(results['issue'], StockRuleError)
        self.assertEqual(self.pools().get().stock_quantity, Decimal('15.000'))

    def test_exit_during_conversion_makes_it_stale(self):
        def exit_one():
            create_exit(self.shop, self.user, [ExitLine(self.a, Decimal('1'))], 'loss')

        results = race_on_lock((StockMovement, 'save'), exit_one, self.convert())
        self.assertNotIsInstance(results['save'], BaseException)
        self.assertIsInstance(results['issue'], conversion.ConversionStaleError)
        self.assertFalse(self.pools().exists())

    def test_two_conversions_create_one_pool(self):
        results = race_on_lock((StockMovement, 'save'), self.convert(), self.convert())
        self.assertIsInstance(results['save'], ProductVariant)
        self.assertIsInstance(results['issue'], ValidationError)
        self.assertEqual(self.pools().count(), 1)
