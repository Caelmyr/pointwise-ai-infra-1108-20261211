from spilldesk.wire import Refusal
from workbench import Workbench


class TestWorkOrder(Workbench):
    def setUp(self):
        super().setUp()
        self.prepared()

    def test_clearance_is_reference_based_and_inspectable(self):
        waiting=self.order(approve=False)
        self.assertEqual((waiting['status'],waiting['baseline'],waiting['travel']),('waiting',6,3))
        clearance=self.op('order-clearance',order='tool')
        self.assertEqual(clearance,{'order':'tool','difference':3,'margin':3,'remaining_stock_allowance':2})
        self.assertTrue(self.op('order-check',order='tool')['certificate_matches'])

    def test_high_destination_and_stock_excess_refuse_before_archiving(self):
        with self.assertRaisesRegex(Refusal,'below the certified'):
            self.order(destination=6)
        with self.assertRaisesRegex(Refusal,'stock allowance'):
            self.order(destination=0,max_removal=2)
        self.assertEqual(self.op('order-ledger')['orders'],[])

    def test_tooling_cannot_modify_outlets_or_witnesses(self):
        for cell in ([1,0],[1,2]):
            with self.subTest(cell=cell):
                with self.assertRaisesRegex(Refusal,'not an approved tooling position'):
                    self.order(cell=cell,destination=0)
        self.assertEqual(self.op('order-ledger')['orders'],[])

    def test_approval_requires_foreman_and_is_immutable(self):
        self.order(approve=False)
        with self.assertRaisesRegex(Refusal,'distinct'):
            self.op('order-approve',order='tool',supervisor='fitter')
        approved=self.op('order-approve',order='tool',supervisor='foreman')
        self.assertEqual(approved['status'],'approved')
        with self.assertRaisesRegex(Refusal,'already approved'):
            self.op('order-approve',order='tool',supervisor='next')
        self.assertEqual(self.op('order-supervisor',supervisor='foreman')['orders'][0]['order'],'tool')

    def test_cancellation_freezes_reason_and_removes_approval_eligibility(self):
        self.order()
        self.op('order-cancel',order='tool',reason='bad-seat')
        with self.assertRaisesRegex(Refusal,'different|already has'):
            self.op('order-cancel',order='tool',reason='change')
        with self.assertRaisesRegex(Refusal,'not approved'):
            self.op('fixture-apply',order='tool',operator='fitter')
        self.assertEqual(self.op('order-queue',operator='fitter')['orders']['cancelled'],['tool'])

    def test_conflict_sheet_identifies_competing_orders_without_fitting(self):
        first=self.order('first')
        second=self.order('second',method='insert')
        comparison=self.op('order-compare',first='first',second='second')
        self.assertTrue(comparison['shares_certificate'])
        self.assertEqual(comparison['permanent_orders'],['first'])
        self.assertEqual(self.op('order-conflicts')['positions'],[{'cell':[1,1],'orders':['first','second']}])
        self.assertEqual(self.op('order-stock',report='reference',method='insert')['orders'][0]['order'],'second')
        self.assertEqual(first['status'],second['status'])
