"""Contrôles avant la suppression différée d'une boutique : aucun n'écrit.

Chacun passe, reporte (`DeletionPostponed`, à refaire au passage suivant) ou
refuse pour de bon (`DeletionRefused`). Le code court est gardé dans la demande.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

from apps.accounts.models import User
from apps.core.storage import StorageListError, is_storage_configured, list_object_keys
from apps.core.wal_archiving import ArchiverState, archiver_state

from .data_registry import Scope
from .data_removal import (
    ShopFiles,
    ShopRemovalRefused,
    build_scope,
    file_prefixes,
    known_files,
)
from .data_requests import current_owner
from .models import DataRequest, Shop

# Au-delà, le témoin prouverait que l'archivage marchait, pas qu'il marche.
WITNESS_MAX_AGE = timedelta(hours=1)


class DeletionPostponed(Exception):
    """Suppression impossible maintenant : nouvel essai au passage suivant."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class DeletionRefused(Exception):
    """Suppression refusée pour de bon : une nouvelle demande est nécessaire."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def check_owner(shop_id: UUID, requester_id: UUID) -> User:
    """Le demandeur, toujours propriétaire de cette boutique."""
    owner = current_owner(shop_id, requester_id)
    if owner is not None:
        return owner
    found = Shop.objects.filter(pk=shop_id).exists()
    raise DeletionRefused('not_owner' if found else 'shop_missing')


def check_no_export(shop_id: UUID) -> None:
    """Un export en cours se termine avant la suppression."""
    if DataRequest.objects.filter(
        kind=DataRequest.Kind.EXPORT, shop_id=shop_id, status__in=DataRequest.ACTIVE
    ).exists():
        raise DeletionPostponed('export_running')


def check_accounts(shop_id: UUID) -> Scope:
    """Comptes supprimés avec la boutique ; refuse un compte de l'équipe Mizan."""
    try:
        return build_scope(shop_id)
    except ShopRemovalRefused as exc:
        raise DeletionRefused(exc.code) from exc


def check_file_keys(shop_id: UUID) -> ShopFiles:
    """Tout fichier connu est rangé sous un préfixe de la boutique : ailleurs, il
    pourrait appartenir à une autre, ou resterait dans le bucket."""
    files = known_files(shop_id)
    if any(not key.startswith(tuple(files.prefixes)) for key in files.keys):
        raise DeletionRefused('foreign_file')
    return files


def check_bucket(shop_id: UUID, pages: list[UUID]) -> int:
    """Le bucket se liste, sans quoi la fin du nettoyage ne serait pas vérifiable ;
    renvoie le nombre de fichiers."""
    if not is_storage_configured():
        raise DeletionPostponed('storage_unavailable')
    try:
        return sum(
            len(list_object_keys(prefix)) for prefix in file_prefixes(shop_id, pages)
        )
    except StorageListError as exc:
        raise DeletionPostponed('storage_unavailable') from exc


def check_archiving(
    witness: str, witness_at: datetime | None, now: datetime
) -> ArchiverState:
    """Le fichier WAL noté à un passage précédent est maintenant archivé : la base
    pourra être ramenée juste avant la suppression."""
    state = archiver_state()
    if not state.enabled:
        raise DeletionPostponed('archiving_disabled')
    if witness_expired(state, witness, witness_at, now):
        raise DeletionPostponed('archiving_unproven')
    if not state.has_archived(witness):
        raise DeletionPostponed('archiving_late')
    return state


def witness_expired(
    state: ArchiverState, witness: str, witness_at: datetime | None, now: datetime
) -> bool:
    """Témoin absent, trop vieux ou d'avant une restauration."""
    return (
        witness_at is None
        or now - witness_at > WITNESS_MAX_AGE
        or state.current_wal[:8] != witness[:8]
    )
