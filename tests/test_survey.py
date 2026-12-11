from spilldesk.wire import Refusal
from workbench import Workbench


class TestSurvey(Workbench):
    def test_partial_tail_is_known_as_missing_until_real_sample_arrives(self):
        self.plan()
        self.scan([[8,8],[0,6],[8,8]],scan='major')
        coverage=self.op('scan-coverage')
        self.assertEqual(coverage['gaps'],[[0,2],[1,2],[2,2]])
        with self.assertRaisesRegex(Refusal,'3 unsampled'):
            self.op('scan-seal',seal='pending')
        self.scan([[8],[1],[8]],origin=(0,2),scan='tail')
        sealed=self.op('scan-seal',seal='pending')
        self.assertEqual(sealed['cells'],9)
        self.assertTrue(self.op('scan-check')['matches'])

    def test_void_unknown_and_zero_have_distinct_coverage(self):
        self.plan(voids=[[0,1]])
        self.scan([[None,None,8],[0,6,1],[8,8,8]])
        row=self.op('scan-strip',row=0)['positions']
        self.assertEqual([item['condition'] for item in row],['unmeasured','void','measured'])
        self.assertEqual(self.op('scan-coverage')['gaps'],[[0,0]])
        self.assertEqual(self.op('scan-trace',cell=[1,0])['sources'][0]['height'],0)

    def test_overlap_same_observation_preserves_provenance_and_count(self):
        self.plan()
        self.scan(probe='first')
        self.scan([[6,1]],origin=(1,1),scan='copy',probe='second')
        inventory=self.op('scan-probes')['probes']
        self.assertEqual(inventory['second'],{'uploads':1,'positions':2})
        provenance=self.op('scan-trace',cell=[1,2])
        self.assertEqual(len(provenance['sources']),2)
        self.assertEqual(self.op('scan-coverage')['cells'],9)
        self.assertEqual(self.op('scan-compare',first='whole',second='copy')['overlap'],{'1':['1,1','1,2']})

    def test_conflict_keeps_original_scan_unchanged(self):
        self.plan()
        self.scan()
        with self.assertRaisesRegex(Refusal,'competing measurements at 1,1'):
            self.scan([[7,1]],origin=(1,1),scan='bad')
        self.assertEqual(self.op('scan-coverage')['scans'][0]['scan'],'whole')
        self.assertEqual(len(self.book['scans']),1)
        self.assertEqual(self.op('scan-trace',cell=[1,1])['sources'][0]['height'],6)

    def test_sealed_profile_allows_exact_retry_and_rejects_edited_scans(self):
        self.prepared()
        self.assertTrue(self.scan()['replayed'])
        with self.assertRaisesRegex(Refusal,'sealed'):
            self.scan([[1]],origin=(1,2),scan='late-copy')
        with self.assertRaisesRegex(Refusal,'different fragment'):
            self.scan([[1]],origin=(1,2),scan='whole')
        with self.assertRaisesRegex(Refusal,'different seal'):
            self.op('scan-seal',seal='updated')

    def test_wrong_height_over_void_and_jagged_rows_are_refused(self):
        self.plan(voids=[[0,1]])
        with self.assertRaisesRegex(Refusal,'blueprint void'):
            self.scan()
        with self.assertRaisesRegex(Refusal,'rectangle'):
            self.scan([[0],[1,2]])
        self.assertEqual(self.op('scan-coverage')['scans'],[])
