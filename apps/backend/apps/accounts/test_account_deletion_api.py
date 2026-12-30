"""Suppression de son compte par l'API : le sien seulement, et rien d'autre
d'ouvert à un membre dont l'accès est suspendu.

Vrais jetons JWT : `force_authenticate` contournerait la suspension.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

from django.core.cache import caches
from django.test import TestCase, override_settings
from django.urls import URLPattern, URLResolver, get_resolver, reverse
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import AccessToken

from apps.core.models import AuditLog
from apps.shops.authentication import ShopMemberJWTAuthentication
from apps.shops.factories import ShopMemberFactory
from apps.shops.models import DataRequest, ShopMember
from apps.shops.services import remove_member
from apps.shops.test_shop_deletion import snapshot
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.test_utils import attach_subscription

from .factories import UserFactory
from .models import User
from .test_account_deletion import AccountMixin

Status = DataRequest.Status
PASSWORD = 'StrongPass123!'
URL = reverse('auth-account-deletion')
CANCEL_URL = reverse('auth-account-deletion-cancel')
METHODS = ('get', 'post', 'put', 'patch', 'delete', 'options')
# Ouvertes à un membre suspendu. Une route de plus ici est une décision.
OWN_ACCOUNT = {'auth-account-deletion', 'auth-account-deletion-cancel'}
# Sans authentification du tout : le jeton n'y est pas lu.
PUBLIC = {'auth-login', 'auth-logout', 'auth-token-refresh', 'public-document-pdf'}


class AccountApiMixin(AccountMixin):
    def setUp(self) -> None:
        super().setUp()
        caches['throttle'].clear()
        for user in (self.user, self.owner):
            user.set_password(PASSWORD)
            user.save()
        attach_subscription(self.shop, plan_code=SubscriptionPlan.CODE_BOUTIQUE)
        self.client = self._client(self.user)

    def _client(self, user: User) -> APIClient:
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(user)}')
        return client

    def _suspend(self) -> None:
        attach_subscription(self.shop, plan_code=SubscriptionPlan.CODE_SOLO)

    def _post(self, client: APIClient | None = None, **body: Any) -> Any:
        body = {'password': PASSWORD, **body}
        return (client or self.client).post(URL, body, format='json')

    def _refused(self, response: Any, code: str) -> None:
        self.assertEqual((response.status_code, response.json()['code']), (409, code))


class AccountDeletionApiTest(AccountApiMixin, TestCase):
    def test_request_then_state_then_cancel(self) -> None:
        empty = {'enabled': True, 'blocked': None, 'deletion': None}
        self.assertEqual(self.client.get(URL).json(), empty)
        self.assertEqual(self._post().status_code, 201)
        state = self.client.get(URL).json()['deletion']
        self.assertEqual(set(state), {'status', 'created_at', 'due_at', 'overdue'})
        self.assertEqual((state['status'], state['overdue']), ('scheduled', False))
        self._refused(self._post(), 'deletion_in_progress')
        self.assertEqual(self.client.post(CANCEL_URL).status_code, 200)
        self.assertEqual(self.client.get(URL).json(), empty)
        self._refused(self.client.post(CANCEL_URL), 'nothing_to_cancel')

    def test_password_is_required(self) -> None:
        for body in ({'password': 'faux'}, {'password': ''}):
            response = self._post(**body)
            self.assertEqual(response.status_code, 400)
            self.assertIn('password', response.json()['errors'])
        self.assertFalse(DataRequest.objects.exists())

    def test_sign_in_is_required(self) -> None:
        anonymous = APIClient()
        self.assertEqual(anonymous.get(URL).status_code, 401)
        self.assertEqual(self._post(anonymous).status_code, 401)
        self.assertEqual(anonymous.post(CANCEL_URL).status_code, 401)

    def test_blocked_accounts(self) -> None:
        loner = UserFactory()
        loner.set_password(PASSWORD)
        loner.save()
        for user, code in ((self.owner, 'owner_account'), (loner, 'no_shop')):
            with self.subTest(code):
                client = self._client(user)
                self.assertEqual(client.get(URL).json()['blocked'], code)
                self._refused(self._post(client), code)
        self.assertFalse(DataRequest.objects.exists())

    def test_switched_off(self) -> None:
        self._post()
        with override_settings(SHOP_DELETION_ENABLED=False):
            self.assertFalse(self.client.get(URL).json()['enabled'])
            self.assertEqual(self.client.post(CANCEL_URL).status_code, 200)
            self._refused(self._post(), 'deletion_disabled')

    def test_another_id_is_ignored_wherever_it_is_sent(self) -> None:
        """Corps, chaîne de requête, en-tête : la demande vise le compte du jeton."""
        target = UserFactory()
        ShopMemberFactory(shop=self.shop, user=target, role=ShopMember.ROLE_STAFF)
        names = ('id', 'user', 'user_id', 'requester_id', 'member', 'email', 'shop_id')
        ids = dict.fromkeys(names, str(target.pk))
        before = _without_logs()
        response = self.client.post(
            f'{URL}?user_id={target.pk}',
            {'password': PASSWORD, **ids},
            format='json',
            HTTP_X_USER_ID=str(target.pk),
        )
        self.assertEqual(response.status_code, 201)
        request = DataRequest.objects.get()
        self.assertEqual(
            (request.requester_id, request.shop_id), (self.user.pk, self.shop.pk)
        )
        # Les autres ne voient ni n'annulent cette demande, propriétaire compris.
        for user in (target, self.owner):
            client = self._client(user)
            self.assertIsNone(client.get(URL).json()['deletion'])
            self._refused(client.post(CANCEL_URL, ids), 'nothing_to_cancel')
        self.assertEqual(self._state(request)[0], Status.SCHEDULED)
        self.assertEqual(_without_logs(), before)

    def test_no_route_takes_an_account_id(self) -> None:
        for name in OWN_ACCOUNT:
            for kwargs in ({'pk': self.user.pk}, {'user_id': self.user.pk}):
                with self.assertRaisesMessage(Exception, 'Reverse for'):
                    reverse(name, kwargs=kwargs)

    def test_owner_may_still_remove_the_member_who_may_still_cancel(self) -> None:
        self._post()
        remove_member(self.member)
        self.assertEqual(self.client.get(URL).json()['blocked'], 'no_shop')
        self.assertIsNotNone(self.client.get(URL).json()['deletion'])
        self.assertEqual(self.client.post(CANCEL_URL).status_code, 200)


def _without_logs() -> dict[str, Any]:
    rows = snapshot()
    rows.pop(AuditLog._meta.label)
    # Mot de passe confirmé : axes et la date de connexion sont hors sujet ici.
    return {label: value for label, value in rows.items() if 'axes' not in label}


class SuspendedMemberTest(AccountApiMixin, TestCase):
    def setUp(self) -> None:
        super().setUp()
        self._suspend()

    def test_suspended_member_deletes_and_cancels(self) -> None:
        self.assertEqual(self.client.get(URL).status_code, 200)
        self.assertEqual(self._post().status_code, 201)
        self.assertEqual(self.client.post(CANCEL_URL).status_code, 200)

    def test_every_other_route_stays_closed(self) -> None:
        """Chaque route de /api/, chaque méthode, avec le jeton d'un suspendu : 403
        `staff_suspended_plan`, sauf son compte et les routes publiques."""
        self.assertGreater(len(list(api_routes())), 100)
        opened, public = set(), set()
        for name, callback, kwargs in api_routes():
            for method in METHODS:
                if self._suspended(callback, method, kwargs):
                    continue
                (opened if callback.cls.authentication_classes else public).add(name)
        self.assertEqual(opened, OWN_ACCOUNT)
        self.assertEqual(public, PUBLIC)

    def _suspended(self, callback: Any, method: str, kwargs: dict[str, Any]) -> bool:
        request = getattr(APIRequestFactory(), method)(
            '/api/', HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(self.user)}'
        )
        response = callback(request, **kwargs)
        data = getattr(response, 'data', None)
        code = data.get('code') if isinstance(data, dict) else None
        return response.status_code == 403 and code == 'staff_suspended_plan'

    def test_only_these_views_skip_the_suspension(self) -> None:
        """Lecture du code : aucune autre vue n'accepte un jeton sans vérifier la
        suspension."""
        skipping = {
            name
            for name, callback, _ in api_routes()
            for auth in callback.cls.authentication_classes
            if not issubclass(auth, ShopMemberJWTAuthentication)
        }
        self.assertEqual(skipping, OWN_ACCOUNT)
        for name in OWN_ACCOUNT:
            view = get_resolver().resolve(reverse(name)).func.cls
            self.assertEqual(view.authentication_classes, (JWTAuthentication,))


def api_routes() -> Iterator[tuple[str, Any, dict[str, Any]]]:
    """Nom, vue et arguments factices de chaque route sous /api/."""
    for entry in get_resolver().url_patterns:
        if isinstance(entry, URLResolver) and str(entry.pattern).startswith('api/'):
            yield from _walk(entry, {})


def _walk(node: Any, names: dict[str, Any]) -> Iterator[tuple[str, Any, Any]]:
    names = {**names, **dict.fromkeys(_arguments(node.pattern), uuid.uuid4())}
    if isinstance(node, URLPattern):
        yield node.name, node.callback, names
        return
    for child in node.url_patterns:
        yield from _walk(child, names)


def _arguments(pattern: Any) -> list[str]:
    return [*pattern.converters, *pattern.regex.groupindex]
