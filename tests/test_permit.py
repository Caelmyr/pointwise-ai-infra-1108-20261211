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

    def test_changed_fixture_disqualifies_issued_permit_before_start(self):
        self.issue()
        self.order()
        self.op('fixture-apply',order='tool',operator='fitter')
        ready=self.op('permit-ready',permit='run',station='wash')
        self.assertFalse(ready['ready'])
        self.assertEqual(ready['blockers'],['fixture-changed'])
        self.assertEqual(self.op('permit-capacity',station='wash')['permits']['expired'],1)
        with self.assertRaisesRegex(Refusal,'changed after'):
            self.op('permit-start',permit='run',station='wash',operator='hands')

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
