from spilldesk.wire import Refusal
from workbench import Workbench


class TestPermit(Workbench):
    def setUp(self):
        super().setUp()
        self.prepared()

    def test_boundary_depth_is_inclusive_and_rejections_never_issue(self):
        accepted=self.issue(threshold=5)
        rejected=self.issue(label='below',threshold=4)
        self.assertEqual((accepted['reading']['depth'],accepted['status']),(5,'issued'))
        self.assertEqual(rejected['reason'],'standing-liquid')
        with self.assertRaisesRegex(Refusal,'unknown permit'):
            self.op('permit-read',permit='below')
        self.assertEqual(self.op('permit-ledger')['counts']['issued'],1)

    def test_issuing_again_checks_original_scope(self):
        original=self.issue()
        retry=self.issue()
        self.assertEqual(retry['surface'],original['surface'])
        with self.assertRaisesRegex(Refusal,'different application'):
            self.issue(threshold=8)
        self.assertEqual(self.op('permit-read',permit='run')['threshold'],5)

    def test_fixture_drift_is_rechecked_against_the_ticket_conditions_at_start(self):
        # Ticket issued against the untouched 3x3 surface (cup depth 5, cap 5).
        self.issue()
        self.order()
        self.op('fixture-apply',order='tool',operator='fitter')
        # The cut lowers the cup residual to 2; the frozen cap 5 still holds,
        # so the original ticket number remains startable on field readback.
        ready=self.op('permit-ready',permit='run',station='wash')
        self.assertTrue(ready['ready'])
        self.assertEqual(ready['blockers'],[])
        self.assertTrue(ready['revision_changed'])
        self.assertEqual(ready['start_check']['reading']['depth'],2)
        ticket=self.op('permit-start',permit='run',station='wash',operator='hands')
        self.assertEqual(ticket['status'],'running')
        self.assertEqual(ticket['start_basis']['revision'],1)
        self.assertEqual(ticket['start_basis']['reading']['depth'],2)
        self.assertEqual(self.op('permit-capacity',station='wash')['permits']['in_progress'],1)

    def test_drift_that_violates_the_frozen_limit_blocks_the_original_ticket(self):
        # Open insert gives cup depth 2 and lets a cap-2 ticket issue;
        # closing the gate restores depth 5, which breaks the cap.
        self.order(method='insert',destination=3)
        self.op('fixture-apply',order='tool',operator='fitter')
        self.op('fixture-gate',movement='open',order='tool',operator='fitter',position='open')
        self.issue(label='strict',threshold=2)
        self.op('fixture-gate',movement='close',order='tool',operator='fitter',position='closed')
        ready=self.op('permit-ready',permit='strict',station='wash')
        self.assertFalse(ready['ready'])
        self.assertEqual(ready['blockers'],['condition-standing-liquid'])
        self.assertEqual(ready['start_check']['reading']['depth'],5)
        with self.assertRaisesRegex(Refusal,'cannot start on the current field readback'):
            self.op('permit-start',permit='strict',station='wash',operator='hands')
        ticket=self.op('permit-read',permit='strict')
        self.assertEqual((ticket['status'],ticket['began']),('issued',None))
        self.assertNotIn('start_basis',ticket)

    def test_open_insert_can_drain_but_forbids_both_night_and_soak(self):
        self.order(method='insert')
        self.op('fixture-apply',order='tool',operator='fitter')
        self.op('fixture-gate',movement='open',order='tool',operator='fitter',position='open')
        drain=self.issue('day','drain',2)
        night=self.issue('night','overnight',2)
        soak=self.issue('soak','soak',1)
        self.assertEqual(drain['status'],'issued')
        self.assertEqual(night['reason'],'requires-attended-insert')
        self.assertEqual(soak['reason'],'gate-not-closed')
        self.assertEqual(list(self.book['permits']),['day'])

    def test_running_permit_binds_operator_and_blocks_another_start(self):
        self.issue('first')
        self.issue('second')
        self.op('permit-start',permit='first',station='wash',operator='hands')
        with self.assertRaisesRegex(Refusal,'already occupies'):
            self.op('permit-start',permit='second',station='wash',operator='other')
        with self.assertRaisesRegex(Refusal,'starting operator'):
            self.op('permit-finish',permit='first',station='wash',operator='other',observed=5)
        count=self.op('permit-capacity',station='wash')['permits']
        self.assertEqual((count['in_progress'],count['available']),(1,1))

    def test_completion_is_repeatable_and_slippage_is_observable(self):
        done=self.complete(observed=6)
        retry=self.op('permit-finish',permit='run',station='wash',operator='hands',observed=6)
        self.assertEqual(retry,done)
        with self.assertRaisesRegex(Refusal,'another observation'):
            self.op('permit-finish',permit='run',station='wash',operator='hands',observed=5)
        margin=self.op('permit-margin',permit='run')
        self.assertEqual((margin['predicted_margin'],margin['observed_margin']),(0,-1))
        self.assertEqual(self.op('permit-operator',operator='hands')['operations'][0]['observation'],6)
