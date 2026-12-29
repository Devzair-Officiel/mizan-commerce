"""Verrou consultatif PostgreSQL : une tâche à la fois, sur tous les workers.

Il est tenu par la connexion : un worker tué le libère aussitôt. Une ligne encore
« en cours » quand le verrou est libre a donc perdu sa tâche.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from django.db import Error, connection


@contextmanager
def session_lock(key: int) -> Iterator[bool]:
    """Verrou de session `key`, sans attente ; vrai s'il est obtenu."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_try_advisory_lock(%s)', [key])
        acquired = bool(cursor.fetchone()[0])
    try:
        yield acquired
    finally:
        if acquired:
            try:
                with connection.cursor() as cursor:
                    cursor.execute('SELECT pg_advisory_unlock(%s)', [key])
            except Error:
                # Connexion perdue : fermée, elle ne tient plus aucun verrou.
                connection.close()
