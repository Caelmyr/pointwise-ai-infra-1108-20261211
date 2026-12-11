from spilldesk.wire import Refusal
from workbench import Workbench


class TestHandover(Workbench):
    def setUp(self):
        super().setUp()
        self.prepared()

    def ack(self, label, result, **changes):
        request=dict(delivery=label,receiver='desk',digest=result['digest'],ack='stamp')
        return self.op('handoff-ack',**{**request,**changes})

    def test_pending_and_received_are_distinct_shift_states(self):
        pending=self.delivery()
        self.assertEqual(pending['status'],'awaiting-receiver')
        status=self.op('handoff-pending')
        self.assertEqual(status,{'ready_to_deliver':[],'awaiting_receiver':['run']})
        self.assertEqual(self.ack('run',pending)['status'],'acknowledged')
        self.assertEqual(self.op('handoff-receiving',receiver='desk'),{'receiver':'desk','waiting':[],'signed':1})
        self.assertEqual(self.op('handoff-shift',shift='day')['stations']['wash']['received'],['run'])

    def test_handoff_requires_finished_work_from_a_different_receiver(self):
        self.issue()
        args=dict(delivery='run',permit='run',receiver='hands',shift='day')
        with self.assertRaisesRegex(Refusal,'completed'):
            self.op('handoff-file',**args)
        self.complete()
        with self.assertRaisesRegex(Refusal,'cannot also receive'):
            self.op('handoff-file',**args)
        self.assertEqual(self.op('handoff-pending')['ready_to_deliver'],['run'])

    def test_actual_receiver_requires_original_digest_and_single_ack(self):
        pending=self.delivery()
        with self.assertRaisesRegex(Refusal,'different receiver'):
            self.ack('run',pending,receiver='intruder')
        with self.assertRaisesRegex(Refusal,'digest disagrees'):
            self.ack('run',pending,digest='changed')
        first=self.ack('run',pending)
        self.assertEqual(self.ack('run',pending),first)
        with self.assertRaisesRegex(Refusal,'different acknowledgement'):
            self.ack('run',pending,ack='other')
        self.assertEqual(self.op('handoff-read',delivery='run'),first)

    def test_a_completed_permit_cannot_be_filed_twice(self):
        self.delivery()
        with self.assertRaisesRegex(Refusal,'already been handed off'):
            self.op('handoff-file',delivery='copy',permit='run',receiver='desk',shift='day')
        self.assertEqual(len(self.op('handoff-ledger')['deliveries']),1)

    def test_receipts_reopen_with_original_witness_and_observation(self):
        first=self.delivery('one')
        second=self.delivery('two',shift='night')
        self.ack('one',first)
        reopened=self.op('handoff-reopen',deliveries=['two','one'])
        self.assertTrue(reopened['all_verified'])
        self.assertEqual([(item['digest'],item['status']) for item in reopened['receipts']],
                         [(second['digest'],'awaiting-receiver'),(first['digest'],'acknowledged')])
        self.assertEqual(self.op('handoff-well',well='cup',shift='night')['readings'][0]['depth'],5)

    def test_deviation_sheet_covers_measured_difference_signed(self):
        self.complete(observed=3)
        self.op('handoff-file',delivery='low',permit='run',receiver='desk',shift='day')
        self.assertEqual(self.op('handoff-deviations',shift='day',minimum=3)['deviations'],[])
        findings=self.op('handoff-deviations',shift='day',minimum=2)['deviations']
        self.assertEqual(findings,[{'delivery':'low','well':'cup','difference':-2,
                                    'mode':'drain','status':'awaiting-receiver'}])
        self.assertEqual(self.op('handoff-ledger',shift='day')['summary']['signed_deviation'],-2)
