"""État de l'archivage continu de PostgreSQL (WAL), lu par le rôle de l'application.

La date du dernier fichier archivé ne prouve rien : elle est ancienne sur une base
calme, récente juste avant une panne. On note donc le fichier en cours (témoin),
puis on vérifie plus tard qu'il a bien été archivé.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from django.db import connection

# Fichier WAL ordinaire : ligne de temps (8), journal (8), segment (8). Écarte les
# `.history`, `.backup` et `.partial`, que `last_archived_wal` peut aussi citer.
_WAL_NAME = re.compile(r'[0-9A-F]{24}')

_STATE_SQL = """
SELECT current_setting('archive_mode') <> 'off',
       pg_walfile_name(pg_current_wal_lsn()),
       COALESCE(last_archived_wal, ''),
       COALESCE(last_failed_time > COALESCE(last_archived_time, '-infinity'), FALSE)
FROM pg_stat_archiver
"""


@dataclass(frozen=True)
class ArchiverState:
    enabled: bool
    current_wal: str
    last_archived: str
    # Dernier essai en échec, sans succès depuis.
    failing: bool

    def has_archived(self, wal: str) -> bool:
        """Le fichier témoin `wal` est archivé, sur la même ligne de temps, et
        l'archivage n'est pas en échec."""
        if not self.enabled or self.failing:
            return False
        if not (_WAL_NAME.fullmatch(wal) and _WAL_NAME.fullmatch(self.last_archived)):
            return False
        return self.same_timeline(wal) and self.last_archived >= wal

    def same_timeline(self, wal: str) -> bool:
        return self.current_wal[:8] == wal[:8] == self.last_archived[:8]


def archiver_state() -> ArchiverState:
    with connection.cursor() as cursor:
        cursor.execute(_STATE_SQL)
        return ArchiverState(*cursor.fetchone())
