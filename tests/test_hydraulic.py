from spilldesk.hydraulic.flood import from_outlets
from spilldesk.wire import Refusal
from workbench import Workbench


class TestHydraulic(Workbench):
    def test_waterline_uses_lowest_barrier_from_registered_outlets(self):
        self.plan(columns=5,outlets=[[1,0],[1,4]],wells={'cup':[1,2]})
        self.scan([[9]*5,[0,6,1,5,0],[9]*5])
        self.op('scan-seal',seal='reference')
        cup=self.op('profile')['wells']['cup']
        self.assertEqual((cup['height'],cup['waterline'],cup['depth']),(1,5,4))
        area=self.op('profile-contour',**{'from':[1,0],'to':[1,4],'minimum':1})
        self.assertEqual(area['points'],[{'cell':[1,2],'depth':4,'waterline':5}])

    def test_diagonal_adjacency_cannot_bridge_material_gap(self):
        self.plan(rows=2,columns=2,outlets=[[0,0]],wells={'cup':[1,1]},voids=[[0,1],[1,0]])
        self.scan([[0,None],[None,1]])
        self.op('scan-seal',seal='complete')
        profile=self.op('profile')
        self.assertIsNone(profile['wells']['cup']['depth'])
        self.assertEqual(profile['wells']['cup']['condition'],'isolated')
        self.assertEqual(profile['basin']['unserved_positions'],1)

    def test_signed_waterline_remains_signed_and_depth_is_nonnegative(self):
        self.plan(rows=1,columns=3,outlets=[[0,0]],wells={'cup':[0,2]},floor=-20)
        self.scan([[-10,-5,-14]])
        self.op('scan-seal',seal='signed')
        self.assertEqual(self.op('profile')['wells']['cup']['waterline'],-5)
        self.assertEqual(self.op('profile')['wells']['cup']['depth'],9)
        self.assertEqual(self.op('outlet-readback')['outlets'],[{'cell':[0,0],'height':-10}])

    def test_outlet_height_is_a_nonzero_boundary_condition(self):
        heights={'0,0':5,'0,1':1,'0,2':-1}
        self.assertEqual(from_outlets(heights,{'0,0'}),dict.fromkeys(heights,5))
        self.assertEqual(from_outlets(heights,{'9,9'}),{})

    def test_historical_report_remains_comparable_after_machining(self):
        before=self.prepared()
        self.order()
        self.op('fixture-apply',order='tool',operator='fitter')
        change=self.op('profile-trend',report='reference')
        self.assertEqual(change['wells']['cup'],{'before':5,'after':2,'difference':-3})
        self.assertEqual(self.op('profile-read',report='reference'),before)
        self.assertEqual(self.op('profile-changes')['changes'],[{'coordinate':'1,1','before':6,'after':3,'delta':-3}])

    def test_report_replay_requires_same_named_physical_state(self):
        self.prepared()
        report=self.op('profile-certify',report='live-capture',state='live')
        self.order()
        self.op('fixture-apply',order='tool',operator='fitter')
        best=self.op('profile-check',report=report['report'])
        self.assertFalse(best['same_surface'])
        self.assertEqual(best['changed_wells'],['cup'])
        with self.assertRaisesRegex(Refusal,'different details'):
            self.op('profile-certify',report=report['report'],state='live')
