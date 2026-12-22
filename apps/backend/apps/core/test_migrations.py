"""Migration de données 0019 : nom du client retiré des anciennes lignes
« brouillon supprimé » du journal.

Le test repart de la 0018, insère des lignes avec le modèle historique, puis migre
jusqu'à la 0019 ; `tearDown` ramène la base à la dernière migration.
"""

import uuid

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [('core', '0018_alter_auditlog_action')]
AFTER = [('core', '0019_anonymize_invoice_draft_deleted_logs')]


def _executor() -> MigrationExecutor:
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    return executor


def _migrate_to(target: list[tuple[str, str]]):  # noqa: ANN202
    """Migre vers la cible et renvoie les modèles historiques de l'état obtenu."""
    return _executor().migrate(target).apps


class DraftDeletionLogMigrationTest(TransactionTestCase):
    serialized_rollback = True

    def setUp(self) -> None:
        self.old = _migrate_to(BEFORE)

    def tearDown(self) -> None:
        executor = _executor()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def _log(self, action: str, object_repr: str):  # noqa: ANN202
        return self.old.get_model('core', 'AuditLog').objects.create(
            shop_id=uuid.uuid4(),
            action=action,
            model_name='Invoice',
            object_id=str(uuid.uuid4()),
            object_repr=object_repr,
            changes={'total_ttc': '120.00'},
        )

    def test_only_draft_deletions_lose_the_name(self) -> None:
        old = self._log('invoice_draft_deleted', 'Nadia Benali')
        other = self._log('invoice_issued', 'Nadia Benali')

        AuditLog = _migrate_to(AFTER).get_model('core', 'AuditLog')

        old = AuditLog.objects.get(pk=old.pk)
        self.assertEqual(old.object_repr, 'Brouillon')
        self.assertEqual(old.changes, {'total_ttc': '120.00'})
        self.assertEqual(AuditLog.objects.get(pk=other.pk).object_repr, 'Nadia Benali')
