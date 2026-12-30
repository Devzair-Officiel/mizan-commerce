"""Verrou consultatif PostgreSQL : une tâche à la fois, sur tous les workers.

Il est tenu par la connexion : un worker tué le libère aussitôt. Une ligne encore
« en cours » quand le verrou est libre a donc perdu sa tâche.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import blake2b
from uuid import UUID

from django.db import Error, connection


_SESSION = {
    False: ('SELECT pg_try_advisory_lock(%s)', 'SELECT pg_advisory_unlock(%s)'),
    True: (
        'SELECT pg_try_advisory_lock_shared(%s)',
        'SELECT pg_advisory_unlock_shared(%s)',
    ),
}
_TRANSACTION = {
    False: 'SELECT pg_try_advisory_xact_lock(%s)',
    True: 'SELECT pg_try_advisory_xact_lock_shared(%s)',
}


def advisory_key(usage: str, pk: UUID) -> int:
    """Clé de verrou propre à un usage et à un objet (entier signé de 64 bits)."""
    digest = blake2b(f'{usage}:{pk}'.encode(), digest_size=8).digest()
    return int.from_bytes(digest, signed=True)


def transaction_lock(key: int, *, shared: bool = False) -> bool:
    """Verrou `key` tenu jusqu'à la fin de la transaction, sans attente ; vrai s'il
    est obtenu."""
    with connection.cursor() as cursor:
        cursor.execute(_TRANSACTION[shared], [key])
        return bool(cursor.fetchone()[0])


@contextmanager
def session_lock(key: int, *, shared: bool = False) -> Iterator[bool]:
    """Verrou de session `key`, sans attente ; vrai s'il est obtenu. Partagé :
    plusieurs à la fois, mais jamais avec un verrou exclusif."""
    take, release = _SESSION[shared]
    with connection.cursor() as cursor:
        cursor.execute(take, [key])
        acquired = bool(cursor.fetchone()[0])
    try:
        yield acquired
    finally:
        if acquired:
            try:
                with connection.cursor() as cursor:
                    cursor.execute(release, [key])
            except Error:
                # Connexion perdue : fermée, elle ne tient plus aucun verrou.
                connection.close()
