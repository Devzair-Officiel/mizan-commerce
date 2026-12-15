"""Stock commun dans la zakat (lot 2a) : compté une fois, à son prix par unité,
avec son unité dans les lignes ; jamais le nom interne en sortie."""

from datetime import timedelta
from decimal import Decimal

from rest_framework import status

from apps.products.models import ProductVariant
from apps.stock.models import StockMovement
from apps.stock.services import adjust_to_count, create_movement
from apps.stock.tests import honey

from . import services
from .models import ZakatCalculation
from .pdf import build_zakat_pdf
from .serializers import _FormatWithoutPriceSerializer, _StockLineSerializer
from .test_api import (
    PROFILE_URL,
    SOURCES_URL,
    ZakatAPITestCase,
    _detail,
    _shop_with_owner,
    _variant,
)
from .test_pdf import CHOICES, _flat

POOL_NAME = '~stock-commun'


class StockPoolZakatTest(ZakatAPITestCase):
    """A : stock commun de 87,250 kg, vente 11,50, achat 8,00 ; B : 10 pots,
    vente 30,00, achat 12,00. Vente : 1 003,375 + 300 = 1 303,375 → 1 303,38 ;
    achat : 698 + 120 = 818,00. Un seul arrondi, sur la somme."""

    def setUp(self):
        super().setUp()
        self.pool, self.pot, self.bucket = honey(self.shop, self.owner)
        self.jam = _variant(self.shop, 'Confiture', '30.00', '12.00', 10)

    def values(self) -> tuple[Decimal, Decimal]:
        values = services.compute_stock_values(self.shop)
        return values.sale, values.purchase

    def sources(self):
        response = self.client.get(SOURCES_URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn(POOL_NAME, response.content.decode())
        return response.data

    def test_sale_and_purchase_values(self):
        self.assertEqual(self.values(), (Decimal('1303.38'), Decimal('818.00')))
        data = self.sources()
        self.assertEqual(
            (Decimal(data['stock_sale_value']), Decimal(data['stock_purchase_value'])),
            (Decimal('1303.38'), Decimal('818.00')),
        )
        self.assertEqual(data['active_formats_count'], 2)

    def test_drawing_format_never_adds_value(self):
        # Même un stock propre resté sur un format qui puise (donnée ancienne)
        # n'est pas compté : seul le stock commun l'est.
        ProductVariant.objects.filter(pk=self.pot.pk).update(stock_quantity=5)
        self.assertEqual(self.values(), (Decimal('1303.38'), Decimal('818.00')))
        ids = {line['variant_id'] for line in self.sources()['top_stock_lines']['sale']}
        self.assertEqual(ids, {str(self.pool.pk), str(self.jam.pk)})

    def test_pool_at_zero_or_negative_excluded(self):
        adjust_to_count(self.shop, self.owner, self.pool, Decimal('0'))
        self.assertEqual(self.values(), (Decimal('300.00'), Decimal('120.00')))
        create_movement(self.shop, self.bucket, 'reservation', 1)
        self.pool.refresh_from_db()
        self.assertEqual(self.pool.stock_quantity, Decimal('-4.000'))
        self.assertEqual(self.values(), (Decimal('300.00'), Decimal('120.00')))
        data = self.sources()
        self.assertEqual(data['active_formats_count'], 1)
        self.assertEqual(
            [line['variant_id'] for line in data['top_stock_lines']['sale']],
            [str(self.jam.pk)],
        )

    def test_pool_without_purchase_price_flagged_with_its_unit(self):
        ProductVariant.objects.filter(pk=self.pool.pk).update(purchase_price=None)
        self.assertEqual(self.values(), (Decimal('1303.38'), Decimal('120.00')))
        [line] = self.sources()['formats_without_purchase_price']
        self.assertEqual(line['variant_id'], str(self.pool.pk))
        self.assertEqual(
            (
                line['product_name'],
                line['packaging_name'],
                line['unit'],
                line['is_stock_pool'],
            ),
            ('Miel', '', 'kg', True),
        )

    def test_top_stock_lines_carry_the_unit(self):
        top = self.sources()['top_stock_lines']
        pool_line = top['sale'][0]
        self.assertEqual(
            (
                pool_line['variant_id'],
                pool_line['packaging_name'],
                pool_line['unit'],
                pool_line['is_stock_pool'],
                Decimal(pool_line['quantity']),
            ),
            (str(self.pool.pk), '', 'kg', True, Decimal('87.250')),
        )
        self.assertEqual(Decimal(pool_line['sale_value']), Decimal('1003.38'))
        self.assertEqual(
            Decimal(top['purchase'][0]['purchase_value']), Decimal('698.00')
        )
        jam_line = top['sale'][1]
        self.assertEqual(
            (jam_line['unit'], jam_line['is_stock_pool']), ('piece', False)
        )

    def test_other_shop_pool_not_counted(self):
        other_shop, other_owner = _shop_with_owner('pool-other@example.com')
        honey(other_shop, other_owner, stock='500')
        self.assertEqual(self.values(), (Decimal('1303.38'), Decimal('818.00')))
        ids = {line['variant_id'] for line in self.sources()['top_stock_lines']['sale']}
        self.assertEqual(ids, {str(self.pool.pk), str(self.jam.pk)})

    def test_frozen_sheet_and_refresh_stock(self):
        calc_id = self._create(reference_date='2025-03-01').data['id']
        create_movement(self.shop, self.pool, 'in', Decimal('10'))
        response = self.client.patch(
            _detail(calc_id),
            {'cash_amount': '1', 'version': 1},
            format='json',
        )
        self.assertEqual(Decimal(response.data['stock_sale_value']), Decimal('1303.38'))
        response = self.client.patch(
            _detail(calc_id),
            {'refresh_stock': True, 'version': 2},
            format='json',
        )
        # + 10 kg × 11,50 = 115 ; + 10 kg × 8,00 = 80.
        self.assertEqual(Decimal(response.data['stock_sale_value']), Decimal('1418.38'))
        self.assertEqual(
            Decimal(response.data['stock_purchase_value']),
            Decimal('898.00'),
        )

    def test_live_sheet_follows_the_pool(self):
        future = (services.shop_today(self.shop) + timedelta(days=10)).isoformat()
        calc_id = self._create(reference_date=future).data['id']
        create_movement(self.shop, self.pot, 'reservation', 4)  # 1 kg retranché
        response = self.client.patch(
            _detail(calc_id),
            {'cash_amount': '1', 'version': 1},
            format='json',
        )
        # 86,250 × 11,50 = 991,875 ; + 300 = 1 291,875 → 1 291,88.
        self.assertEqual(Decimal(response.data['stock_sale_value']), Decimal('1291.88'))
        self.assertEqual(
            StockMovement.objects.filter(variant=self.pot).count(),
            0,
        )


class StockPoolZakatPdfTest(ZakatAPITestCase):
    """Le PDF reprend les totaux de l'API ; il ne détaille pas les lignes du
    stock (seul le total figure sur le justificatif)."""

    def setUp(self):
        super().setUp()
        honey(self.shop, self.owner)
        _variant(self.shop, 'Confiture', '30.00', '12.00', 10)
        self.client.patch(
            PROFILE_URL,
            {
                'calendar': 'hijri',
                'nisab_method': 'gold',
                'nisab_unit_price': '50.00',
                'stock_valuation': 'sale',
                'receivables_mode': 'yearly',
                'debts_mode': 'all',
            },
            format='json',
        )

    def pdf_text(self, calc: ZakatCalculation) -> str:
        calc.refresh_from_db()
        return _flat(build_zakat_pdf(calc))

    def test_pdf_totals_equal_the_api(self):
        api = self.client.get(SOURCES_URL).data
        calc = ZakatCalculation.objects.get(pk=self._create().data['id'])
        self.assertEqual(
            (calc.stock_sale_value, calc.stock_purchase_value),
            (Decimal(api['stock_sale_value']), Decimal(api['stock_purchase_value'])),
        )
        text = self.pdf_text(calc)
        self.assertIn('Stock au prix de vente au jour J 1 303,38 €', text)
        self.assertNotIn(POOL_NAME, text)

        calc.choices_snapshot = {**calc.choices_snapshot, 'stock_valuation': 'purchase'}
        calc.save(update_fields=['choices_snapshot'])
        text = self.pdf_text(calc)
        self.assertIn('818,00 €', text)
        self.assertNotIn('1 303,38 €', text)
        self.assertNotIn(POOL_NAME, text)


class OldStockLineTest(ZakatAPITestCase):
    """Lignes et fiches d'avant le stock commun : `unit` et `is_stock_pool`
    absents, valeurs par défaut à la lecture."""

    def test_old_lines_serialize_with_defaults(self):
        old_line = {
            'variant_id': '7b0c3e7e-6a51-4b3a-9a43-1d6f0a3c2b11',
            'product_id': '0f4b1c2d-3e4f-4a5b-8c6d-7e8f9a0b1c2d',
            'product_name': 'Chemise',
            'packaging_name': 'Par défaut',
            'quantity': Decimal('10'),
            'sale_price': Decimal('30.00'),
            'purchase_price': Decimal('12.00'),
            'sale_value': Decimal('300.00'),
            'purchase_value': Decimal('120.00'),
        }
        data = _StockLineSerializer(old_line).data
        self.assertEqual((data['unit'], data['is_stock_pool']), ('piece', False))
        old_format = {
            key: old_line[key]
            for key in (
                'variant_id',
                'product_id',
                'product_name',
                'packaging_name',
            )
        }
        data = _FormatWithoutPriceSerializer(old_format).data
        self.assertEqual((data['unit'], data['is_stock_pool']), ('piece', False))

    def test_old_sheet_reads_and_prints(self):
        calc = ZakatCalculation.objects.create(
            shop=self.shop,
            user=self.owner,
            reference_date='2025-03-01',
            hawl_calendar='hijri',
            hawl_year=1446,
            currency='EUR',
            cash_amount=Decimal('6000.00'),
            stock_sale_value=Decimal('5000.00'),
            stock_purchase_value=Decimal('3000.00'),
            choices_snapshot=dict(CHOICES),
        )
        response = self.client.get(_detail(calc.pk))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        calc.refresh_from_db()
        self.assertIn('5 000,00 €', _flat(build_zakat_pdf(calc)))
