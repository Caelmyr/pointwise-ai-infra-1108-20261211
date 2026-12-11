from spilldesk.wire import Refusal
from workbench import Workbench


class TestTray(Workbench):
    def test_repeated_blueprint_reorders_coords_without_changing_imprint(self):
        first=self.plan(protected=[[0,0],[0,1]],voids=[[2,2],[2,1]])
        second=self.plan(protected=[[0,1],[0,0]],voids=[[2,1],[2,2]])
        self.assertEqual(first,second)
        self.assertEqual(first['material_cells'],7)
        self.assertEqual(self.op('tray-read'),second)

    def test_existing_plan_cannot_rebind_well_geometry(self):
        original=self.plan()
        with self.assertRaisesRegex(Refusal,'cannot be changed'):
            self.plan(wells={'cup':[0,1]})
        self.assertEqual(self.op('tray-read'),original)
        self.assertEqual(self.op('well-read',well='cup')['cell'],[1,2])

    def test_outlets_cannot_belong_to_voids_or_extend_off_tray(self):
        with self.assertRaisesRegex(Refusal,'voids'):
            self.plan(voids=[[1,0]])
        with self.assertRaisesRegex(Refusal,'outside'):
            self.plan(outlets=[[3,0]])
        self.assertIsNone(self.book['blueprint'])

    def test_tooling_controls_do_not_treat_drilled_outlet_as_perimeter(self):
        self.plan(outlets=[[0,0],[1,1]])
        outlets=self.op('tray-controls')['outlets']
        self.assertEqual(outlets[0],{'outlet':[0,0],'edge_seats':['north','west'],'drill_through':False})
        self.assertEqual(outlets[1],{'outlet':[1,1],'edge_seats':[],'drill_through':True})

    def test_intervals_break_around_apertures_and_protected_positions(self):
        self.plan(columns=5,voids=[[0,1]],protected=[[0,3]])
        result=self.op('tray-tooling',**{'from':[0,0],'to':[0,4]})
        self.assertEqual(result['usable_columns'],{'0':[[0,0],[2,2],[4,4]]})
        section=self.op('tray-section',axis='row',index=0)
        self.assertEqual(section['material'],['0,0','0,2','0,3','0,4'])

    def test_duplicate_witness_points_and_boolean_dimensions_are_refused(self):
        with self.assertRaisesRegex(Refusal,'distinct'):
            self.plan(wells={'near':[1,2],'far':[1,2]})
        with self.assertRaisesRegex(Refusal,'rows'):
            self.plan(rows=True)
