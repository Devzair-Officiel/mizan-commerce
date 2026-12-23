"""Consentement explicite (RGPD art. 9.2.a, lot 12e) : `/zakat/consent/`, refus de
toute route zakat sans accord, retrait qui efface tout, profils d'avant l'accord et
leur purge (`purge_unconsented_zakat`)."""

from datetime import date, timedelta
from io import StringIO
from uuid import uuid4

from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.models import AuditLog
from apps.shops.models import Shop, ShopMember
from apps.shops.services import remove_member, update_member_permissions
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.test_utils import attach_subscription
from . import services
from .factories import (
    ZakatCalculationFactory,
    ZakatProfileFactory,
    ZakatReceivableFollowUpFactory,
)
from .models import ZakatCalculation, ZakatProfile, ZakatReceivableFollowUp
from .test_api import _client

CONSENT_URL = reverse('zakat-consent')
REQUIRED = 'zakat_consent_required'


def _shop(email: str) -> tuple[Shop, User]:
    """Boutique dont le propriétaire n'a pas encore donné son accord."""
    user = User.objects.create_user(email=email, password='Pass123!Strong')
    shop = Shop.objects.create(name=f'Shop {email}', currency='EUR')
    ShopMember.objects.create(shop=shop, user=user, role='owner')
    attach_subscription(shop, plan_code=SubscriptionPlan.CODE_BOUTIQUE)
    return shop, user


def _admin(shop: Shop, email: str, role: str = 'admin') -> User:
    user = User.objects.create_user(email=email, password='Pass123!Strong')
    ShopMember.objects.create(shop=shop, user=user, role=role)
    return user


def _zakat_data(shop: Shop, user: User, **profile) -> ZakatCalculation:
    """Profil, fiche, suivi et ligne de journal zakat ; plus une ligne hors zakat."""
    ZakatProfileFactory(shop=shop, user=user, **profile)
    calc = ZakatCalculationFactory(shop=shop, user=user)
    ZakatReceivableFollowUpFactory(calculation=calc)
    for action, model_name in (
        ('zakat_created', 'ZakatCalculation'),
        ('order_created', 'Order'),
    ):  # noqa: E501
        AuditLog.objects.create(
            shop_id=shop.pk,
            user=user,
            action=action,
            model_name=model_name,
            object_id=str(calc.pk),
            object_repr='',
        )
    return calc


def _has_zakat_data(shop: Shop, user: User) -> bool:
    scope = {'shop': shop, 'user': user}
    return any(
        (
            ZakatProfile.objects.filter(**scope).exists(),
            ZakatCalculation.objects.filter(**scope).exists(),
            ZakatReceivableFollowUp.objects.filter(**scope).exists(),
            AuditLog.objects.filter(
                shop_id=shop.pk, user=user, action__startswith='zakat_'
            ).exists(),  # noqa: E501
        )
    )


class ConsentAPITest(TestCase):
    def setUp(self):
        self.shop, self.owner = _shop('owner@example.com')
        self.client = _client(self.owner)

    def test_get_creates_nothing(self):
        response = self.client.get(CONSENT_URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {'consented_at': None, 'pending': False})
        self.assertFalse(ZakatProfile.objects.exists())

    def test_accept_is_required(self):
        for data in ({}, {'accept': False}, {'reminder_email_enabled': True}):
            response = self.client.post(CONSENT_URL, data, format='json')
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, data)
        self.assertFalse(ZakatProfile.objects.exists())

    def test_server_dates_consent_once_and_reminder_off_by_default(self):
        sent = {'accept': True, 'consented_at': '2020-01-01T00:00:00Z'}
        response = self.client.post(CONSENT_URL, sent, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        profile = ZakatProfile.objects.get(shop=self.shop, user=self.owner)
        self.assertGreater(profile.consented_at, timezone.now() - timedelta(minutes=1))
        self.assertIs(profile.reminder_email_enabled, False)
        self.assertEqual(response.data['pending'], False)
        # Deuxième accord : date d'origine et rappel inchangés.
        again = {'accept': True, 'reminder_email_enabled': True}
        response = self.client.post(CONSENT_URL, again, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        profile.refresh_from_db()
        self.assertEqual(
            response.data['consented_at'],
            profile.consented_at.isoformat().replace('+00:00', 'Z'),
        )  # noqa: E501
        self.assertIs(profile.reminder_email_enabled, False)

    def test_reminder_chosen_at_consent(self):
        self.client.post(
            CONSENT_URL, {'accept': True, 'reminder_email_enabled': True}, format='json'
        )  # noqa: E501
        self.assertIs(ZakatProfile.objects.get().reminder_email_enabled, True)

    def test_consent_is_not_logged(self):
        self.client.post(CONSENT_URL, {'accept': True}, format='json')
        self.client.delete(CONSENT_URL)
        self.assertFalse(AuditLog.objects.exists())

    def test_staff_refused_before_consent(self):
        staff = _client(_admin(self.shop, 'staff@example.com', role='staff'))
        for method in ('get', 'post', 'delete'):
            response = getattr(staff, method)(
                CONSENT_URL, {'accept': True}, format='json'
            )  # noqa: E501
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, method)
            self.assertNotEqual(response.data.get('code'), REQUIRED)
        self.assertFalse(ZakatProfile.objects.exists())

    def test_anonymous_refused(self):
        self.assertEqual(
            APIClient().get(CONSENT_URL).status_code, status.HTTP_401_UNAUTHORIZED
        )  # noqa: E501


class ConsentRequiredTest(TestCase):
    """Chaque route zakat, hors `/zakat/consent/`, répond 403 sans accord."""

    def setUp(self):
        self.shop, self.owner = _shop('owner@example.com')
        self.client = _client(self.owner)

    def _routes(self, calc_id, line_id) -> list[tuple[str, str]]:
        pk = {'pk': calc_id}
        return [
            ('get', reverse('zakat-profile')),
            ('patch', reverse('zakat-profile')),
            ('get', reverse('zakat-sources')),
            ('get', reverse('zakat-calculation-list')),
            ('post', reverse('zakat-calculation-list')),
            ('get', reverse('zakat-calculation-detail', kwargs=pk)),
            ('patch', reverse('zakat-calculation-detail', kwargs=pk)),
            ('delete', reverse('zakat-calculation-detail', kwargs=pk)),
            ('get', reverse('zakat-calculation-pdf', kwargs=pk)),
            ('put', reverse('zakat-calculation-payment', kwargs=pk)),
            ('delete', reverse('zakat-calculation-payment', kwargs=pk)),
            ('get', reverse('zakat-calculation-followups', kwargs=pk)),
            (
                'post',
                reverse('zakat-followup-action', kwargs={**pk, 'line_id': line_id}),
            ),  # noqa: E501
            ('get', reverse('zakat-followups')),
        ]

    def _assert_refused(self, calc_id=None) -> None:
        for method, url in self._routes(calc_id or uuid4(), uuid4()):
            response = getattr(self.client, method)(url, {}, format='json')
            self.assertEqual(
                response.status_code, status.HTTP_403_FORBIDDEN, (method, url)
            )  # noqa: E501
            self.assertEqual(response.data['code'], REQUIRED, (method, url))

    def test_every_route_refused_without_profile(self):
        self._assert_refused()
        self.assertFalse(ZakatProfile.objects.exists())
        self.assertFalse(AuditLog.objects.exists())

    def test_pending_profile_refused_and_untouched(self):
        calc = _zakat_data(self.shop, self.owner, consented_at=None, calendar='hijri')
        before = ZakatCalculation.objects.get(pk=calc.pk).updated_at
        self._assert_refused(calc.pk)
        self.assertEqual(ZakatCalculation.objects.get(pk=calc.pk).updated_at, before)
        self.assertEqual(
            AuditLog.objects.filter(action__startswith='zakat_').count(), 1
        )  # noqa: E501

    def test_services_refuse_without_consent(self):
        with self.assertRaises(services.ZakatConsentRequired):
            services.create_calculation(
                self.shop, self.owner, {'reference_date': date(2025, 3, 1)}
            )  # noqa: E501
        calc = _zakat_data(self.shop, self.owner, consented_at=None)
        with self.assertRaises(services.ZakatConsentRequired):
            services.delete_calculation(calc, self.owner)
        self.assertTrue(ZakatCalculation.objects.filter(pk=calc.pk).exists())


class PendingProfileTest(TestCase):
    """Profil d'avant l'accord : accepter garde les données, effacer les supprime."""

    def setUp(self):
        self.shop, self.owner = _shop('owner@example.com')
        self.client = _client(self.owner)
        self.calc = _zakat_data(
            self.shop, self.owner, consented_at=None, calendar='hijri'
        )  # noqa: E501

    def test_state_is_pending(self):
        self.assertEqual(
            self.client.get(CONSENT_URL).data, {'consented_at': None, 'pending': True}
        )  # noqa: E501

    def test_accepting_keeps_data(self):
        response = self.client.post(CONSENT_URL, {'accept': True}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        profile = ZakatProfile.objects.get()
        self.assertIsNotNone(profile.consented_at)
        self.assertEqual(profile.calendar, 'hijri')
        self.assertIs(profile.reminder_email_enabled, False)
        detail = reverse('zakat-calculation-detail', kwargs={'pk': self.calc.pk})
        self.assertEqual(self.client.get(detail).status_code, status.HTTP_200_OK)

    def test_erasing_deletes_data(self):
        self.assertEqual(
            self.client.delete(CONSENT_URL).status_code, status.HTTP_204_NO_CONTENT
        )  # noqa: E501
        self.assertFalse(_has_zakat_data(self.shop, self.owner))


class WithdrawalTest(TestCase):
    """Retrait : profil, fiches, suivi et journal zakat de la personne, dans cette
    boutique seulement ; le journal hors zakat reste."""

    def setUp(self):
        self.shop, self.owner = _shop('owner@example.com')
        self.admin = _admin(self.shop, 'admin@example.com')
        self.other_shop, self.other_owner = _shop('other@example.com')
        ShopMember.objects.create(shop=self.other_shop, user=self.admin, role='admin')
        for shop, user in (
            (self.shop, self.owner),
            (self.shop, self.admin),
            (self.other_shop, self.admin),  # noqa: E501
        ):
            _zakat_data(shop, user)

    def test_withdrawal_erases_own_data_in_this_shop_only(self):
        response = _client(self.owner).delete(CONSENT_URL)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(_has_zakat_data(self.shop, self.owner))
        self.assertTrue(_has_zakat_data(self.shop, self.admin))
        self.assertTrue(_has_zakat_data(self.other_shop, self.admin))
        self.assertTrue(
            AuditLog.objects.filter(user=self.owner, action='order_created').exists()
        )  # noqa: E501
        # Plus rien d'accessible ensuite ; un nouvel accord repart de zéro.
        self.assertEqual(
            _client(self.owner).get(reverse('zakat-profile')).data['code'], REQUIRED
        )  # noqa: E501
        self.assertEqual(
            _client(self.owner).delete(CONSENT_URL).status_code,
            status.HTTP_204_NO_CONTENT,
        )  # noqa: E501

    def test_member_removal_erases_zakat_data_and_logs(self):
        remove_member(ShopMember.objects.get(shop=self.shop, user=self.admin))
        self.assertFalse(_has_zakat_data(self.shop, self.admin))
        self.assertTrue(_has_zakat_data(self.shop, self.owner))
        self.assertTrue(_has_zakat_data(self.other_shop, self.admin))
        self.assertTrue(
            AuditLog.objects.filter(user=self.admin, action='order_created').exists()
        )  # noqa: E501

    def test_demotion_to_staff_erases_zakat_data_in_this_shop_only(self):
        # Employé : plus d'accès à la zakat, donc plus de retrait possible.
        member = ShopMember.objects.get(shop=self.shop, user=self.admin)
        update_member_permissions(member=member, role='staff')
        self.assertFalse(_has_zakat_data(self.shop, self.admin))
        self.assertTrue(_has_zakat_data(self.shop, self.owner))
        self.assertTrue(_has_zakat_data(self.other_shop, self.admin))
        self.assertTrue(
            AuditLog.objects.filter(user=self.admin, action='order_created').exists()
        )  # noqa: E501

    def test_other_changes_keep_zakat_data(self):
        member = ShopMember.objects.get(shop=self.shop, user=self.admin)
        update_member_permissions(member=member, role='admin', permissions=[])
        self.assertTrue(_has_zakat_data(self.shop, self.admin))
        staff = _admin(self.shop, 'staff@example.com', role='staff')
        update_member_permissions(
            member=ShopMember.objects.get(shop=self.shop, user=staff), role='admin'
        )  # noqa: E501
        self.assertTrue(_has_zakat_data(self.shop, self.admin))


class PurgeCommandTest(TestCase):
    def setUp(self):
        self.shop, self.owner = _shop('owner@example.com')
        self.pending_admin = _admin(self.shop, 'pending@example.com')
        _zakat_data(self.shop, self.owner)
        _zakat_data(self.shop, self.pending_admin, consented_at=None)
        self.deployed_on = timezone.localdate() - timedelta(
            days=services.PURGE_DELAY_DAYS
        )  # noqa: E501

    def _purge(self, deployed_on: date, *args: str) -> str:
        out = StringIO()
        call_command(
            'purge_unconsented_zakat',
            f'--deployed-on={deployed_on.isoformat()}',
            *args,
            stdout=out,
        )  # noqa: E501
        return out.getvalue()

    def test_refused_before_delay(self):
        with self.assertRaisesMessage(CommandError, 'purge possible'):
            self._purge(self.deployed_on + timedelta(days=1), '--execute')
        self.assertTrue(_has_zakat_data(self.shop, self.pending_admin))

    def test_deployed_on_is_required(self):
        with self.assertRaises(CommandError):
            call_command('purge_unconsented_zakat', '--execute', stdout=StringIO())

    def test_deployed_on_must_be_yyyy_mm_dd(self):
        for value in ('23/12/2026', '20261223', '2026-W52-3', '2026-02-30', 'hier'):
            with (
                self.subTest(value=value),
                self.assertRaisesMessage(CommandError, 'format AAAA-MM-JJ'),
            ):
                call_command(
                    'purge_unconsented_zakat',
                    f'--deployed-on={value}',
                    '--execute',
                    stdout=StringIO(),
                )
        self.assertTrue(_has_zakat_data(self.shop, self.pending_admin))

    def test_future_deployed_on_refused(self):
        tomorrow = timezone.localdate() + timedelta(days=1)
        with self.assertRaisesMessage(CommandError, 'date dans le futur'):
            self._purge(tomorrow, '--execute')
        self.assertTrue(_has_zakat_data(self.shop, self.pending_admin))

    def test_simulation_touches_nothing_and_shows_ids_only(self):
        output = self._purge(self.deployed_on)
        self.assertIn('Simulation', output)
        self.assertIn(str(self.pending_admin.pk), output)
        self.assertIn('zakat.ZakatCalculation=1', output)
        self.assertNotIn('pending@example.com', output)
        self.assertNotIn(str(self.owner.pk), output)
        self.assertTrue(_has_zakat_data(self.shop, self.pending_admin))

    def test_execution_erases_unconsented_profiles_only(self):
        output = self._purge(self.deployed_on, '--execute')
        self.assertIn('1 profil(s) sans accord effacé(s).', output)
        self.assertFalse(_has_zakat_data(self.shop, self.pending_admin))
        self.assertTrue(_has_zakat_data(self.shop, self.owner))
        self.assertIsNotNone(ZakatProfile.objects.get(user=self.owner).consented_at)

    def _orphan_logs(self) -> tuple[User, User]:
        """Journal zakat sans profil : membre retiré et compte supprimé avant le lot."""
        former = _admin(self.shop, 'former@example.com')
        deleted = _admin(self.shop, 'deleted@example.com')
        for user in (former, deleted):
            for action, model_name in (
                ('zakat_deleted', 'ZakatCalculation'),
                ('order_created', 'Order'),
            ):  # noqa: E501
                AuditLog.objects.create(
                    shop_id=self.shop.pk, user=user, action=action,
                    model_name=model_name, object_id='1', object_repr='',
                )
        ShopMember.objects.filter(user=former).delete()
        deleted_pk = deleted.pk
        deleted.delete()
        return former, deleted_pk

    def test_orphan_logs_listed_in_simulation_then_erased(self):
        former, _ = self._orphan_logs()
        output = self._purge(self.deployed_on)
        self.assertIn(f'compte {former.pk} : core.AuditLog (zakat)=1', output)
        self.assertIn('compte supprimé : core.AuditLog (zakat)=1', output)
        self.assertIn('2 ligne(s) zakat du journal sans profil.', output)
        self.assertNotIn('former@example.com', output)
        self.assertEqual(services.orphan_zakat_logs().count(), 2)

        output = self._purge(self.deployed_on, '--execute')
        self.assertIn('2 ligne(s) zakat du journal sans profil effacée(s).', output)
        self.assertFalse(services.orphan_zakat_logs().exists())
        self.assertEqual(AuditLog.objects.filter(action='order_created').count(), 4)
        # Journal zakat d'un profil avec accord : intact.
        self.assertTrue(_has_zakat_data(self.shop, self.owner))

    def test_orphan_logs_refused_before_delay(self):
        self._orphan_logs()
        with self.assertRaisesMessage(CommandError, 'purge possible'):
            self._purge(self.deployed_on + timedelta(days=1), '--execute')
        self.assertEqual(services.orphan_zakat_logs().count(), 2)

    def test_profile_accepted_meanwhile_is_kept(self):
        profile = ZakatProfile.objects.get(user=self.pending_admin)
        services.give_consent(
            self.shop, self.pending_admin, reminder_email_enabled=False
        )  # noqa: E501
        self.assertFalse(services.purge_unconsented_profile(profile.pk))
        self.assertTrue(_has_zakat_data(self.shop, self.pending_admin))
