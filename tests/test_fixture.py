from spilldesk.wire import Refusal
from workbench import Workbench


class TestFixture(Workbench):
    def setUp(self):
        super().setUp()
        self.prepared()

    def fitting(self,method='cut'):
        self.order(method=method)
        return self.op('fixture-apply',order='tool',operator='fitter')

    def move(self,label='gate',position='open',operator='fitter'):
        return self.op('fixture-gate',movement=label,order='tool',operator=operator,position=position)

    def test_applied_card_is_retry_safe_when_original_operator_reopens(self):
        result=self.fitting()
        replay=self.op('fixture-apply',order='tool',operator='fitter')
        self.assertEqual(result,replay)
        self.assertEqual(self.op('fixture-receipt',order='tool'),result)
        self.assertEqual(self.op('fixture-read')['revision'],1)
        self.assertEqual(self.op('height-read',cell=[1,1])['height'],3)
        self.assertEqual(self.op('height-read',cell=[1,1],state='reference')['height'],6)

    def test_unapproved_and_wrong_technician_leave_fixture_unmodified(self):
        self.order(approve=False)
        with self.assertRaisesRegex(Refusal,'not approved'):
            self.op('fixture-apply',order='tool',operator='fitter')
        self.op('order-approve',order='tool',supervisor='lead')
        with self.assertRaisesRegex(Refusal,'assigned technician'):
            self.op('fixture-apply',order='tool',operator='other')
        self.assertEqual(self.op('fixture-log')['work'],[])
        self.assertEqual(self.op('fixture-read')['revision'],0)

    def test_reversible_insert_keeps_closed_profile_and_movement_history(self):
        self.fitting('insert')
        self.assertEqual(self.op('height-read',cell=[1,1])['height'],6)
        opening=self.move()
        self.assertEqual(self.op('height-read',cell=[1,1])['height'],3)
        self.assertEqual(self.op('height-read',cell=[1,1],state='closed')['height'],6)
        self.move(label='close',position='closed')
        self.assertEqual(self.move(),opening)
        self.assertEqual(self.op('fixture-read')['insert']['position'],'closed')
        self.assertEqual(len(self.op('fixture-log',operator='fitter')['movements']),2)

    def test_gate_reposition_refused_during_running_operation(self):
        self.fitting('insert')
        self.move()
        self.issue(threshold=2)
        self.op('permit-start',permit='run',station='wash',operator='hands')
        self.assertFalse(self.op('fixture-maintenance')['can_service'])
        with self.assertRaisesRegex(Refusal,'occupied'):
            self.move(label='close',position='closed')
        self.assertEqual(self.op('fixture-read')['insert']['position'],'open')
        self.assertEqual(self.op('fixture-occupancy')['operations'][0]['permit'],'run')

    def test_insert_can_be_withdrawn_only_in_its_closed_position(self):
        self.fitting('insert')
        self.move()
        request=dict(operation='service',order='tool',operator='fitter')
        with self.assertRaisesRegex(Refusal,'closed position'):
            self.op('fixture-detach',**request)
        self.move(label='close',position='closed')
        result=self.op('fixture-detach',**request)
        self.assertIsNone(self.op('fixture-read')['insert'])
        self.assertEqual(self.op('fixture-detach',**request),result)
        self.assertEqual(self.op('fixture-detachments',order='tool')['detachments'],[result])
        self.assertEqual(self.op('height-read',cell=[1,1])['height'],6)

    def test_permanent_coordinates_cannot_be_cut_twice(self):
        self.fitting()
        self.order('repeat')
        with self.assertRaisesRegex(Refusal,'already been permanently cut'):
            self.op('fixture-apply',order='repeat',operator='fitter')
        self.assertEqual(self.op('fixture-read')['cuts'],{'1,1':3})
        self.assertEqual(self.op('fixture-maintenance')['permanent_positions'],['1,1'])
