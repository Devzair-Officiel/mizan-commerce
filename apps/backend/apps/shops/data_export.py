"""Export des données d'une boutique (`export_shop_data`), droit d'accès et de
portabilité du commerçant.

Archive zip écrite en flux (sortie standard possible, sans fichier temporaire) :
un JSON par modèle (`data/<app>.<Modèle>.json`), les fichiers du bucket sous
`files/<clé>` et un README. Même périmètre que la suppression
(`data_registry.STEPS`), sauf ce qui ne regarde pas le demandeur : empreintes de
mot de passe, jetons, identifiants Stripe internes, zakat et connexions des
autres membres. Les connexions du demandeur (axes) s'y ajoutent.
"""

from __future__ import annotations

import json
import logging
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import IO, Any
from uuid import UUID

from axes.models import AccessLog
from celery.exceptions import SoftTimeLimitExceeded
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection, transaction
from django.db.models import Model, Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import axes_username_q
from apps.core.audit import ZAKAT_LOGS
from apps.core.storage import download_bytes, is_storage_configured

from .data_registry import STEPS, Scope
from .data_removal import stored_file_keys
from .models import ShopMember

logger = logging.getLogger(__name__)

# Comptes : liste blanche (jamais mot de passe, droits d'administration, groupes).
USER_FIELDS = (
    'id',
    'email',
    'full_name',
    'phone',
    'language',
    'theme_mode',
    'primary_color',
    'background_theme',
    'primary_color_custom_hex',
    'background_custom_hex',
    'sales_period',
    'sidebar_collapsed',
    'email_verified_at',
    'trial_consumed_at',
    'created_at',
    'last_login',
)
# Un autre membre : ce que la page Équipe montre déjà au demandeur.
TEAMMATE_FIELDS = ('id', 'email', 'full_name')
# Par modèle : champs jamais exportés (secrets, identifiants internes).
EXCLUDED_FIELDS: dict[str, frozenset[str]] = {
    'subscriptions.Subscription': frozenset(
        {'stripe_subscription_id', 'stripe_customer_id'}
    ),
    'comms.DocumentShareLink': frozenset({'token_hash'}),
    'comms.DocumentEmail': frozenset({'idempotency_key'}),
    'invoices.Invoice': frozenset({'idempotency_key'}),
}
# Données personnelles du membre qui les a saisies (art. 9 RGPD).
ZAKAT_MODELS = frozenset(
    {
        'zakat.ZakatProfile',
        'zakat.ZakatCalculation',
        'zakat.ZakatReceivableFollowUp',
    }
)
# Connexions (axes, identifiant = adresse e-mail) : du demandeur seulement, comme
# la zakat ; l'adresse IP d'un autre membre est une donnée à lui.
ACCESS_LOG_LABEL = 'axes.AccessLog'
ACCESS_LOG_FIELDS = ('attempt_time', 'logout_time', 'ip_address', 'user_agent')


class RequesterNotMember(Exception):
    """Le demandeur n'est pas membre de cette boutique."""


@dataclass
class ExportSummary:
    rows: dict[str, int]
    files: int
    missing_files: int


def resolve_requester(shop_id: UUID, email: str | None) -> User:
    """Le propriétaire par défaut ; sinon le membre de cette adresse."""
    members = ShopMember.objects.filter(shop_id=shop_id).select_related('user')
    if not email:
        member = members.filter(role=ShopMember.ROLE_OWNER).order_by('created_at')
        member = member.first()
    else:
        # L'adresse exacte d'abord ; à la casse près seulement si elle est seule.
        exact = members.filter(user__email=email).first()
        loose = list(members.filter(user__email__iexact=email)[:2])
        member = exact or (loose[0] if len(loose) == 1 else None)
    if member is None:
        raise RequesterNotMember()
    return member.user


def _queryset(label: str, qs: QuerySet, requester: User) -> QuerySet:
    if label in ZAKAT_MODELS:
        return qs.filter(user=requester)
    if label == 'core.AuditLog':
        # Les actions zakat d'un autre membre restent à lui.
        return qs.exclude(ZAKAT_LOGS & ~Q(user=requester))
    return qs


def _row(obj: Model, label: str, requester: User) -> dict[str, Any]:
    if label == 'accounts.User':
        names = USER_FIELDS if obj.pk == requester.pk else TEAMMATE_FIELDS
        return {name: getattr(obj, name) for name in names}
    excluded = EXCLUDED_FIELDS.get(label, frozenset())
    return {
        f.attname: getattr(obj, f.attname)
        for f in obj._meta.concrete_fields
        if f.name not in excluded
    }


def _json_chunks(rows: Iterator[dict[str, Any]]) -> Iterator[str]:
    yield '['
    for index, row in enumerate(rows):
        yield (',\n' if index else '\n') + json.dumps(
            row, cls=DjangoJSONEncoder, ensure_ascii=False
        )
    yield '\n]\n'


def _write_json(
    archive: zipfile.ZipFile, label: str, rows: Iterator[dict[str, Any]]
) -> None:
    # Entrée datée du jour (`open` daterait de 1980), taille inconnue d'avance.
    info = zipfile.ZipInfo(f'data/{label}.json', timezone.localtime().timetuple()[:6])
    info.compress_type = zipfile.ZIP_DEFLATED
    with archive.open(info, 'w', force_zip64=True) as entry:
        for chunk in _json_chunks(rows):
            entry.write(chunk.encode())


def _write_models(
    archive: zipfile.ZipFile, scope: Scope, requester: User
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for step in STEPS:
        if not step.export:
            continue
        qs = _queryset(step.label, step.queryset(scope), requester).order_by('pk')
        counts[step.label] = 0

        def rows(
            qs: QuerySet = qs, label: str = step.label
        ) -> Iterator[dict[str, Any]]:
            for obj in qs.iterator(chunk_size=500):
                counts[label] += 1
                yield _row(obj, label, requester)

        _write_json(archive, step.label, rows())
    return counts


def _write_access_log(archive: zipfile.ZipFile, requester: User) -> int:
    """Connexions du demandeur : date, adresse IP et navigateur."""
    qs = AccessLog.objects.filter(axes_username_q(requester.email)).order_by(
        'attempt_time', 'pk'
    )
    count = 0

    def rows() -> Iterator[dict[str, Any]]:
        nonlocal count
        for row in qs.values(*ACCESS_LOG_FIELDS).iterator(chunk_size=500):
            count += 1
            yield row

    _write_json(archive, ACCESS_LOG_LABEL, rows())
    return count


def hit_time_limit(exc: BaseException | None) -> bool:
    """Limite de temps de la tâche Celery ? Levée pendant un appel au bucket,
    botocore l'enveloppe dans sa propre erreur : la chaîne est remontée."""
    while exc is not None:
        if isinstance(exc, SoftTimeLimitExceeded):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def _write_files(archive: zipfile.ZipFile, keys: set[str]) -> tuple[int, int]:
    """Fichiers connus de la base ; un fichier illisible est journalisé (clé seule)."""
    if not is_storage_configured():
        return 0, 0
    written = missing = 0
    for key in sorted(keys):
        try:
            data = download_bytes(key)
        except Exception as exc:
            if hit_time_limit(exc):
                raise
            logger.exception("Fichier %s illisible pour l'export", key)
            missing += 1
            continue
        archive.writestr(f'files/{key}', data)
        written += 1
    return written, missing


README = """Export des données Mizan
========================

Boutique : {shop_id}
Demandeur : compte {requester_id}
Date : {date}

data/<app>.<Modèle>.json : une liste d'objets par modèle, champs tels qu'en base
(montants en texte, dates ISO 8601, `<champ>_id` pour un lien vers un autre objet).
files/ : logos, photos d'articles, factures fournisseurs importées, sous leur clé
de stockage.

Lignes par modèle :
{rows}
Fichiers : {files}{missing}

data/axes.AccessLog.json : vos connexions (date, adresse IP, navigateur).

Non exportés : mots de passe (empreintes), jetons de connexion et de partage,
identifiants Stripe internes, calculs de zakat et connexions des autres membres,
tentatives de connexion échouées.
"""


@contextmanager
def _snapshot() -> Iterator[None]:
    """Une seule image de la base pour toutes les lignes (REPEATABLE READ, lecture
    seule) : une commande validée pendant l'export n'apparaît pas à moitié (ses
    lignes sans sa facture). Dans une transaction déjà ouverte, celle-ci sert."""
    if connection.in_atomic_block:
        yield
        return
    with transaction.atomic():
        with connection.cursor() as cursor:
            # Première instruction de la transaction, comme l'exige PostgreSQL.
            cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        yield


def write_shop_export(shop_id: UUID, requester: User, out: IO[bytes]) -> ExportSummary:
    """Écrit l'archive dans `out` (flux non positionnable accepté)."""
    rows, files, missing = _write_archive(shop_id, requester, out)
    logger.info(
        'Export de la boutique %s le %s : %s lignes, %s fichiers, %s illisibles',
        shop_id,
        timezone.now().isoformat(),
        sum(rows.values()),
        files,
        missing,
    )
    return ExportSummary(rows=rows, files=files, missing_files=missing)


def _scope(shop_id: UUID) -> Scope:
    members = ShopMember.objects.filter(shop_id=shop_id)
    return Scope(
        shop_id=shop_id,
        user_ids=tuple(members.values_list('user_id', flat=True)),
        emails=(),
    )


def _write_archive(
    shop_id: UUID, requester: User, out: IO[bytes]
) -> tuple[dict[str, int], int, int]:
    with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        with _snapshot():
            rows = _write_models(archive, _scope(shop_id), requester)
            rows[ACCESS_LOG_LABEL] = _write_access_log(archive, requester)
            keys = stored_file_keys(shop_id)
        # Hors de la transaction : des milliers de photos la garderaient ouverte
        # plusieurs minutes, et une migration attendrait qu'elle se termine.
        files, missing = _write_files(archive, keys)
        archive.writestr(
            'README.txt',
            README.format(
                shop_id=shop_id,
                requester_id=requester.pk,
                date=timezone.now().isoformat(),
                rows=''.join(f'  {label} : {count}\n' for label, count in rows.items()),
                files=files,
                missing=f' ({missing} illisibles, non inclus)' if missing else '',
            ),
        )
    return rows, files, missing
