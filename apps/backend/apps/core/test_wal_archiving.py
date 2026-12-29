"""État de l'archivage : requête réelle, puis règle « le témoin est archivé »."""

from __future__ import annotations

from dataclasses import replace

from django.test import SimpleTestCase, TestCase

from apps.core.wal_archiving import ArchiverState, archiver_state

WAL = '0000000100000000000000{:02X}'


class ArchiverQueryTest(TestCase):
    def test_reads_the_real_view(self) -> None:
        state = archiver_state()
        self.assertIsInstance(state.enabled, bool)
        self.assertIsInstance(state.failing, bool)
        self.assertRegex(state.current_wal, r'^[0-9A-F]{24}$')
        self.assertIsInstance(state.last_archived, str)


class HasArchivedTest(SimpleTestCase):
    state = ArchiverState(True, WAL.format(7), WAL.format(6), False)

    def test_witness_must_be_archived(self) -> None:
        self.assertTrue(self.state.has_archived(WAL.format(5)))
        self.assertTrue(self.state.has_archived(WAL.format(6)))
        self.assertFalse(self.state.has_archived(WAL.format(7)))
        self.assertFalse(self.state.has_archived(''))

    def test_off_or_failing_proves_nothing(self) -> None:
        for changes in ({'enabled': False}, {'failing': True}):
            with self.subTest(changes):
                state = replace(self.state, **changes)
                self.assertFalse(state.has_archived(WAL.format(5)))

    def test_only_ordinary_files_of_the_same_timeline_count(self) -> None:
        for last in ('', '00000002.history', WAL.format(6) + '.partial'):
            with self.subTest(last):
                state = replace(self.state, last_archived=last)
                self.assertFalse(state.has_archived(WAL.format(5)))
        restored = replace(self.state, current_wal='00000002' + WAL.format(7)[8:])
        self.assertFalse(restored.has_archived(WAL.format(5)))
