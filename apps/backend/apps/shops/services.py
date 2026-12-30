from __future__ import annotations

import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import InMemoryUploadedFile
from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.core.permissions import MODULE_REMINDERS, TOGGLEABLE_MODULES
from apps.core.storage import delete_object, upload_fileobj
from apps.notes.models import Reminder
from apps.subscriptions.limits import enforce_member_limit
from apps.subscriptions.permissions import shop_has_feature
from apps.zakat.services import delete_member_zakat_data

from .deletion_guard import refuse_during_deletion
from .models import Shop, ShopMember

SHOP_LOGO_MAX_SIZE_MB = 5
SHOP_LOGO_ALLOWED_TYPES = {'image/jpeg', 'image/png', 'image/webp'}

COUNTRY_TIMEZONES: dict[str, str] = {
    'FR': 'Europe/Paris',
    'BE': 'Europe/Brussels',
    'GB': 'Europe/London',
    'MA': 'Africa/Casablanca',
    'TN': 'Africa/Tunis',
    'DZ': 'Africa/Algiers',
    'SN': 'Africa/Dakar',
    'CI': 'Africa/Abidjan',
}
DEFAULT_TIMEZONE = 'Europe/Paris'


def timezone_for_country(country: str | None) -> str:
    if not country:
        return DEFAULT_TIMEZONE
    return COUNTRY_TIMEZONES.get(country.upper(), DEFAULT_TIMEZONE)


@transaction.atomic
def upload_shop_logo(shop: Shop, file: InMemoryUploadedFile) -> Shop:
    """Upload un nouveau logo, met à jour ``shop.logo_object_key`` et supprime
    l'ancien fichier S3 (best-effort, sans faire échouer l'upload)."""
    shop = Shop.objects.select_for_update().get(pk=shop.pk)
    max_bytes = SHOP_LOGO_MAX_SIZE_MB * 1024 * 1024
    if file.size > max_bytes:
        raise ValidationError(
            f'Le logo ne doit pas dépasser {SHOP_LOGO_MAX_SIZE_MB} Mo.'
        )  # noqa: E501
    if file.content_type not in SHOP_LOGO_ALLOWED_TYPES:
        raise ValidationError(
            f'Type de fichier non autorisé : {file.content_type}. Formats acceptés : JPEG, PNG, WebP.',  # noqa: E501
        )
    if not settings.AWS_S3_ENDPOINT_URL or not settings.AWS_ACCESS_KEY_ID:
        raise ValidationError(
            "L'upload vers Object Storage n'est pas configuré sur cet environnement."
        )  # noqa: E501

    from apps.invoices.colors import inspect_logo

    color, ext = inspect_logo(file.read(), file.content_type)
    file.seek(0)
    new_key = f'shops/{shop.pk}/logo-{uuid.uuid4()}.{ext}'

    upload_fileobj(file, new_key, file.content_type)

    old_key = shop.logo_object_key
    shop.logo_object_key = new_key
    shop.invoice_auto_color = color
    shop.save(update_fields=['logo_object_key', 'invoice_auto_color', 'updated_at'])
    from apps.public_pages.models import PublicPage

    page_keys = list(
        PublicPage.objects.filter(shop=shop).values_list('logo_object_key', flat=True)
    )
    PublicPage.objects.filter(shop=shop).update(logo_object_key=new_key)
    for key in page_keys:
        delete_unused_logo(shop, key)

    if old_key and old_key != new_key:
        delete_unused_logo(shop, old_key)

    return shop


def delete_unused_logo(shop: Shop, key: str) -> None:
    """Conserve les logos des factures et ceux encore utilisés par la boutique."""
    from apps.invoices.models import Invoice
    from apps.public_pages.models import PublicPage

    if (
        not key
        or Invoice.objects.filter(shop=shop, presentation__logo_object_key=key).exists()
    ):
        return
    if Shop.objects.filter(pk=shop.pk, logo_object_key=key).exists():
        return
    if PublicPage.objects.filter(shop=shop, logo_object_key=key).exists():
        return
    delete_object(key)


@transaction.atomic
def delete_shop_logo(shop: Shop) -> Shop:
    from apps.public_pages.models import PublicPage

    shop = Shop.objects.select_for_update().get(pk=shop.pk)
    old_keys = [
        shop.logo_object_key,
        *PublicPage.objects.filter(shop=shop).values_list('logo_object_key', flat=True),
    ]
    shop.logo_object_key = ''
    shop.invoice_auto_color = ''
    shop.save(update_fields=['logo_object_key', 'invoice_auto_color', 'updated_at'])
    PublicPage.objects.filter(shop=shop).update(logo_object_key='')
    for key in set(old_keys):
        delete_unused_logo(shop, key)
    return shop


def _validate_permissions(perms: list[str]) -> list[str]:
    cleaned = list(dict.fromkeys(perms or []))
    invalid = [p for p in cleaned if p not in TOGGLEABLE_MODULES]
    if invalid:
        raise ValidationError(
            {'permissions': f'Modules inconnus : {", ".join(invalid)}'},
        )
    return cleaned


@transaction.atomic
def create_staff_member(
    *,
    shop: Shop,
    email: str,
    full_name: str,
    phone: str,
    password: str,
    permissions: list[str],
) -> ShopMember:
    """Crée un nouvel utilisateur `staff` et son `ShopMember` sur la boutique courante.

    Raises ``ValidationError`` si l'email est déjà utilisé sur la boutique, si
    les permissions contiennent des modules inconnus ou si la formule n'admet
    plus de membre ; ``ShopDeletionPending`` si la suppression de la boutique est
    programmée.
    """
    User = get_user_model()
    perms = _validate_permissions(permissions)
    refuse_during_deletion(shop.pk)
    enforce_member_limit(shop)

    user, created = User.objects.get_or_create(
        email=email,
        defaults={'full_name': full_name, 'phone': phone},
    )
    if created:
        user.set_password(password)
        user.save()
    else:
        # Un user existant ne peut pas être réutilisé s'il est déjà membre de
        # cette boutique. S'il n'a aucune boutique on lui rattache, sinon erreur.
        if ShopMember.objects.filter(shop=shop, user=user).exists():
            raise ValidationError(
                {'email': 'Cet utilisateur est déjà membre de la boutique.'}
            )  # noqa: E501
        if ShopMember.objects.filter(user=user).exists():
            raise ValidationError(
                {'email': 'Cet email est déjà associé à une autre boutique.'}
            )  # noqa: E501

    return ShopMember.objects.create(
        shop=shop,
        user=user,
        role=ShopMember.ROLE_STAFF,
        permissions=perms,
    )


@transaction.atomic
def update_member_permissions(
    *,
    member: ShopMember,
    role: str | None = None,
    permissions: list[str] | None = None,
) -> ShopMember:
    """Met à jour le rôle et/ou les permissions d'un membre.

    On ne peut **pas** modifier le rôle d'un `owner`. Les permissions sont
    ignorées pour les admins (toujours accès total). Un employé qui perd les
    rappels rend ceux qui lui étaient attribués à toute l'équipe.

    Un admin passé employé perd la zakat, réservée aux admins, et ne pourrait plus
    retirer son accord : son profil, ses fiches et ses lignes zakat du journal dans
    cette boutique sont effacés, dans la même transaction (comme `remove_member`).
    """
    if (
        member.role == ShopMember.ROLE_OWNER
        and role is not None
        and role != ShopMember.ROLE_OWNER
    ):  # noqa: E501
        raise ValidationError({'role': 'Impossible de retirer le rôle owner.'})

    fields = []
    if role is not None and role != member.role:
        if role not in {ShopMember.ROLE_ADMIN, ShopMember.ROLE_STAFF}:
            raise ValidationError({'role': 'Rôle invalide pour cette opération.'})
        if member.role == ShopMember.ROLE_ADMIN and role == ShopMember.ROLE_STAFF:
            delete_member_zakat_data(member.shop, member.user)
        member.role = role
        fields.append('role')
    if permissions is not None:
        member.permissions = _validate_permissions(permissions)
        fields.append('permissions')
    if fields:
        member.save(update_fields=fields)
    if not member.has_module(MODULE_REMINDERS):
        # Sans les rappels, ceux qui lui étaient attribués reviennent à toute
        # l'équipe : sinon ils ne seraient plus dans le badge de personne.
        Reminder.objects.filter(
            shop=member.shop, assigned_to=member, status='pending'
        ).update(assigned_to=None)  # noqa: E501
    return member


def remove_member(member: ShopMember) -> None:
    """Supprime un membre de la boutique. Un `owner` ne peut pas être supprimé.

    Son profil, ses fiches zakat (données personnelles) et ses lignes zakat du
    journal dans cette boutique partent avec lui, dans la même transaction.
    """
    if member.role == ShopMember.ROLE_OWNER:
        raise ValidationError('Impossible de retirer le propriétaire de la boutique.')
    with transaction.atomic():
        delete_member_zakat_data(member.shop, member.user)
        member.delete()


def is_member_suspended(member: ShopMember) -> bool:
    """Un employé ou un admin perd l'accès tant que la boutique n'a pas Boutique.

    Le propriétaire n'est jamais suspendu. Les comptes et les droits sont conservés :
    l'accès revient dès que la formule inclut de nouveau `multi_user`.
    """
    if member.role == ShopMember.ROLE_OWNER:
        return False
    return not shop_has_feature(member.shop, 'multi_user')
