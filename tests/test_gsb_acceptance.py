"""Regression tests for the two GSB faults and the shift handover acceptance."""
import json
from contextlib import redirect_stdout
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from spilldesk.__main__ import main
from spilldesk.desk import perform
from spilldesk.gsb import run_gsb
from spilldesk.store import TrayStore
from spilldesk.wire import Refusal
from workbench import Workbench

TASK_GRID = [[9, 9, 9, 9, 9], [0, 6, 1, 5, 0], [9, 9, 9, 9, 9]]
WEST_TILE = [[9, 9, 9], [0, 6, 1], [9, 9, 9]]
EAST_TILE = [[9, 9], [5, 0], [9, 9]]
TASK_WELL = {'cell': [1, 2], 'height': 1, 'waterline': 5, 'depth': 4,
             'condition': 'connected'}


class TestFault1CutMethodInvariance(Workbench):
    """The waterline is a property of the merged physical grid, not the scan cut."""

    def register_shift_tray(self):
        self.op('tray-register', rows=3, columns=5, outlets=[[1, 0], [1, 4]],
                wells={'hole': [1, 2]}, floor=0)

    def test_prescribed_west_east_split_now_solves_the_global_minimax(self):
        self.register_shift_tray()
        self.op('scan-upload', scan='west3', probe='west-station',
                origin=[0, 0], rows=WEST_TILE)
        self.op('scan-upload', scan='east2', probe='east-station',
                origin=[0, 3], rows=EAST_TILE)
        self.op('scan-seal', seal='shift-seal')
        self.assertEqual(self.op('profile')['wells']['hole'], TASK_WELL)
        ticket = self.op('permit-issue', permit='cut4-split', well='hole',
                         mode='drain', threshold=4, station='wash')
        self.assertEqual((ticket['status'], ticket['reading']['depth']), ('issued', 4))

    def test_whole_tile_cut_gives_the_same_report_and_ticket(self):
        self.register_shift_tray()
        self.scan(TASK_GRID, scan='whole1')
        self.op('scan-seal', seal='shift-seal')
        self.assertEqual(self.op('profile')['wells']['hole'], TASK_WELL)
        ticket = self.op('permit-issue', permit='cut4-whole', well='hole',
                         mode='drain', threshold=4, station='wash')
        self.assertEqual(ticket['status'], 'issued')

    def test_row_strips_in_reverse_arrival_order_are_invariant(self):
        self.register_shift_tray()
        self.op('scan-upload', scan='row2', probe='strip', origin=[2, 0],
                rows=[[9, 9, 9, 9, 9]])
        self.op('scan-upload', scan='row1', probe='strip', origin=[1, 0],
                rows=[[0, 6, 1, 5, 0]])
        self.op('scan-upload', scan='row0', probe='strip', origin=[0, 0],
                rows=[[9, 9, 9, 9, 9]])
        self.op('scan-seal', seal='shift-seal')
        self.assertEqual(self.op('profile')['wells']['hole'], TASK_WELL)
        self.assertEqual(self.op('scan-coverage')['cells'], 15)

    def test_equal_value_duplicate_counts_once_but_keeps_provenance(self):
        self.register_shift_tray()
        self.op('scan-upload', scan='west3', probe='west', origin=[0, 0], rows=WEST_TILE)
        self.op('scan-upload', scan='east2', probe='east', origin=[0, 3], rows=EAST_TILE)
        self.op('scan-upload', scan='west3-copy', probe='west', origin=[0, 0],
                rows=WEST_TILE)
        self.op('scan-upload', scan='dup-mid', probe='copy', origin=[1, 1],
                rows=[[6, 1], [9, 9]])
        self.op('scan-seal', seal='shift-seal')
        self.assertEqual(self.op('scan-coverage')['cells'], 15)
        sources = self.op('scan-trace', cell=[1, 2])['sources']
        self.assertEqual({row['scan'] for row in sources},
                         {'west3', 'west3-copy', 'dup-mid'})
        self.assertTrue(all(row['height'] == 1 for row in sources))
        self.assertEqual(self.op('profile')['wells']['hole']['depth'], 4)

    def test_conflicting_duplicate_is_still_rejected(self):
        self.register_shift_tray()
        self.scan(TASK_GRID, scan='whole1')
        with self.assertRaisesRegex(Refusal, 'competing measurements at 1,2'):
            self.op('scan-upload', scan='conflict', probe='bad', origin=[1, 2],
                    rows=[[2]])


class TestFault2AbsoluteDestination(Workbench):
    """destination is an absolute elevation; the machine must not subtract it."""

    def prepared_shift(self):
        self.op('tray-register', rows=3, columns=5, outlets=[[1, 0], [1, 4]],
                wells={'hole': [1, 2]}, floor=0)
        self.scan(TASK_GRID, scan='whole1')
        self.op('scan-seal', seal='shift-seal')
        self.op('profile-certify', report='ref')

    def test_west_target_2_reads_back_2_and_threshold_one_ticket_issues(self):
        self.prepared_shift()
        order = self.op('order-issue', order='W-CUT-2', report='ref', author='mill',
                        method='cut', cell=[1, 1], destination=2, max_removal=5)
        self.assertEqual((order['baseline'], order['travel']), (6, 4))
        clearance = self.op('order-clearance', order='W-CUT-2')
        self.assertEqual(clearance['difference'], 4)
        self.assertEqual(clearance['margin'], 2)
        self.op('order-approve', order='W-CUT-2', supervisor='foreman')
        receipt = self.op('fixture-apply', order='W-CUT-2', operator='mill')
        # Pre-fix code produced readback 4 (6 - destination 2).
        self.assertEqual((receipt['nominal'], receipt['before'], receipt['readback'],
                          receipt['removal']), (2, 6, 2, 4))
        self.assertEqual(self.op('height-read', cell=[1, 1], state='live')['height'], 2)
        self.assertEqual(self.op('height-read', cell=[1, 1], state='reference')['height'], 6)
        profile = self.op('profile', state='live')
        self.assertEqual(profile['wells']['hole'],
                         {'cell': [1, 2], 'height': 1, 'waterline': 2, 'depth': 1,
                          'condition': 'connected'})
        ticket = self.op('permit-issue', permit='drain1', well='hole', mode='drain',
                         threshold=1, station='wash')
        self.assertEqual((ticket['status'], ticket['reason']), ('issued', None))

    def test_insert_open_target_2_is_absolute_and_closed_restores_5(self):
        self.prepared_shift()
        self.op('order-issue', order='E-PLUG', report='ref', author='wei', method='insert',
                cell=[1, 3], destination=2, max_removal=4)
        self.op('order-approve', order='E-PLUG', supervisor='foreman')
        receipt = self.op('fixture-apply', order='E-PLUG', operator='wei')
        self.assertEqual((receipt['nominal'], receipt['readback'], receipt['removal']),
                         (2, 2, 3))
        self.assertEqual(self.op('height-read', cell=[1, 3])['height'], 5)
        self.op('fixture-gate', movement='open', order='E-PLUG', operator='wei',
                position='open')
        self.assertEqual(self.op('height-read', cell=[1, 3])['height'], 2)
        self.assertEqual(self.op('profile')['wells']['hole']['depth'], 1)
        self.op('fixture-gate', movement='close', order='E-PLUG', operator='wei',
                position='closed')
        self.assertEqual(self.op('profile')['wells']['hole']['depth'], 4)


class TestGsbAcceptanceRun(TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.store = TrayStore(self.path)
        self.report = run_gsb(self.store)

    def test_full_walkthrough_report(self):
        report = self.report
        self.assertTrue(report['ok'])
        summary = report['summary']
        self.assertTrue(summary['fault1_cut_invariant'])
        self.assertTrue(summary['fault2_absolute_target_readback'])
        self.assertTrue(summary['manned_drain_signed'])
        self.assertTrue(summary['handover_cap4_started_and_signed'])
        self.assertTrue(summary['previous_receipt_preserved'])
        self.assertEqual(summary['modes_on_west_tray'], {
            'manned_drain': 'completed-and-signed',
            'unmanned_overnight': 'issued',
            'immersion_soak': 'refused'})
        handover = report['handover']
        self.assertFalse(handover['pending_tickets']['GSB-H-CAP1']['start_allowed'])
        cap4 = handover['pending_tickets']['GSB-H-CAP4']
        self.assertTrue(cap4['start_allowed'])
        self.assertTrue(cap4['restart_audit']['matches'])
        self.assertEqual(cap4['restart_audit']['recomputed']['depth'], 4)

    def test_persisted_journals_survive_a_fresh_store_and_audit(self):
        entries = set(self.store.entries())
        self.assertTrue({'gsb-west', 'gsb-handover', 'gsb-cut-whole',
                        'gsb-cut-strips', 'gsb-cut-copy'} <= entries)
        restarted = TrayStore(self.path)
        for delivery, depth in (('GSB-H-D1', 1), ('GSB-H-D2', 4), ('GSB-MAIN-D1', 1)):
            tray = 'gsb-handover' if delivery.startswith('GSB-H') else 'gsb-west'
            audit = perform(restarted, 'handoff-audit',
                            {'tray': tray, 'request': {'delivery': delivery}})
            self.assertTrue(audit['verified'], delivery)
            self.assertTrue(audit['start_basis']['matches'], delivery)
            self.assertEqual(audit['start_basis']['recomputed']['depth'], depth, delivery)
        d1 = perform(restarted, 'handoff-read',
                     {'tray': 'gsb-handover', 'request': {'delivery': 'GSB-H-D1'}})
        self.assertEqual(d1['acknowledgement'], 'STAMP-H1')
        self.assertEqual(d1['document']['start_predicted'], 1)
        d2 = perform(restarted, 'handoff-read',
                     {'tray': 'gsb-handover', 'request': {'delivery': 'GSB-H-D2'}})
        self.assertEqual(d2['acknowledgement'], 'STAMP-H2')
        self.assertEqual(d2['document']['start_predicted'], 4)

    def test_cli_gsb_entry_is_rerunnable_with_reset(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(('--yard', str(self.path), 'gsb', '--reset')), 0)
        report = json.loads(stdout.getvalue())
        self.assertTrue(report['ok'])
        self.assertEqual(report['summary']['modes_on_west_tray']
                         ['immersion_soak'], 'refused')
