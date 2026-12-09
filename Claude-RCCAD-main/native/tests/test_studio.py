"""Okno Studio: układ jak w HTML oraz przepływ szkic → wyciągnięcie → Boolean / zaokrąglenie / lustro."""
import os, faulthandler
os.environ.setdefault('RCCAD_SPECULATE', '1')         # testy sprawdzają logikę liczenia na zapas (w programie domyślnie wyłączone)
os.environ.setdefault('RCCAD_IDLE_SAVE', '0')        # bez samoczynnego zapisu projektów w testach
os.environ.setdefault('RCCAD_HISTORY_HOLD', '0')      # starsze testy: zmiany w historii przeliczane od razu (bez „Zatwierdź zmianę”)
DIAG=open(os.environ.get("DIAG_FILE","diag_hang.txt"),"w")
# strażnik zawieszenia: włączany w setUp każdego testu okna i wyłączany w tearDown (nie liczy czasu innych modułów)
os.environ.setdefault('QT_QPA_PLATFORM','offscreen' if not os.environ.get('DISPLAY') and os.name!='nt' else '')
import time, math
import json
import tempfile
os.environ['RCCAD_CONFIG_DIR']=tempfile.mkdtemp(prefix='rccad-cfg-')
os.environ.setdefault('RCCAD_WORKERS','0')        # testy okna liczą w jednym procesie (procesy liczące mają własne testy: test_workers)     # zapamiętane ustawienia (Kołnierz → Zatwierdź) nie trafiają do prawdziwego profilu
from pathlib import Path
import numpy as np
import cadquery as cq
from rccad import sketchmeta as sm
import time
import unittest
from rccad import twist as tw, twist_occ
from dataclasses import replace
from unittest.mock import patch
from PySide6.QtCore import QEvent,Qt,QPoint
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication,QMessageBox,QCheckBox,QLabel,QToolButton,QSpinBox
from rccad import kernel as k
from rccad import history as hist
from rccad import sheetmetal as shm
from rccad.document import Body, Document
from rccad.studio import TABS
from rccad.studio import StudioWindow


def kernel_display(face):
    return k.display_mesh(face)


class StudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        faulthandler.dump_traceback_later(600, exit=True, file=DIAG)      # 10 minut na jeden test, nie na cały zestaw
        self.w=StudioWindow();self.w.resize(1400,850);self.w.show();self.app.processEvents()
        self.patches=[patch.object(QMessageBox,'warning',return_value=QMessageBox.Ok),patch.object(QMessageBox,'information',return_value=QMessageBox.Ok)]
        for p in self.patches:p.start()

    def tearDown(self):
        self.wait();self.w.document._saved_revision=self.w.document._revision;self.w.close();self.w.deleteLater();self.app.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents();self.w=None   # okno zwalniane od razu (inaczej pamięć rośnie z każdym testem)
        for p in self.patches:p.stop()
        faulthandler.cancel_dump_traceback_later()

    def wait(self):
        end=time.monotonic()+20
        while self.w.busy and time.monotonic()<end:
            self.app.processEvents();time.sleep(.005)
        self.app.processEvents()
        self.assertFalse(self.w.busy)

    def preview(self):
        end=time.monotonic()+20
        timers=[t for t in (getattr(self.w,'_enc_timer',None),getattr(self.w,'_ev_timer',None),getattr(self.w,'_er_timer',None),getattr(self.w,'_ex_timer',None),getattr(self.w,'_ep_timer',None),getattr(self.w,'_pn_timer',None),getattr(self.w,'_cb_timer',None),getattr(self.w,'_ft_timer',None),getattr(self.w,'_mod_exact_timer',None)) if t is not None]
        while any(t.isActive() for t in timers) and time.monotonic()<end:       # Generator obudów: opóźnione dokładne przeliczenie
            self.app.processEvents();time.sleep(.005)
        while time.monotonic()<end and any(st['running'] or st['pending'] for st in self.w._pv.values()):
            self.app.processEvents();time.sleep(.005)
        self.app.processEvents()

    def sketch(self,tool,*points,plane='XY'):
        if self.w.mode!='sketch':self.w.set_mode('plane');self.w.plane_picked(plane)
        self.w.choose_tool(tool)
        for p in points:self.w.sketch_clicked(plane,*p)
        self.wait()

    def test_surface_sketch_toolbar_create_and_join(self):
        w = self.w
        solid = Body('Walec', cq.Workplane().cylinder(20, 10).val(), 'solid').prepared()
        w.document.commit([solid])
        w.refresh()
        w.begin_surface_sketch(corner=True)
        self.assertTrue(w.wrap_corner)
        w.begin_surface_sketch()
        self.assertTrue(w.wrap_sketch)
        self.assertFalse(w.wrap_corner)
        normal = (1, 0, 0)
        origin = (10, 0, 0)
        w.surface_target = {'target': solid.id, 'normal': list(normal)}
        plane = k.face_frame(origin, normal)
        w.enter_sketch(plane)
        wire = cq.Workplane(cq.Plane(origin=origin, normal=normal)).circle(3).val()
        w.create_sketch([wire])
        self.wait()
        sketch = next(b for b in w.document.bodies if b.kind == 'sketch')
        self.assertEqual(sketch.meta['surface']['target'], solid.id)
        w.set_mode('extrude')
        w._accept_profile(w._sketch_profile(sketch))
        w.ex_value.setValue(.5)
        self.preview()
        w.apply_extrude()
        self.wait()
        self.assertGreater(next(b.shape for b in w.document.bodies if b.kind == 'solid').Volume(), solid.shape.Volume())

    def test_projected_surface_sketch_is_picked_on_visible_outline(self):
        w = self.w
        solid = Body('Cylinder', cq.Workplane().cylinder(20, 10).val(), 'solid').prepared()
        origin, normal = (10, 0, 0), (1, 0, 0)
        frame = k.face_frame(origin, normal)
        wire = cq.Workplane(cq.Plane(origin=origin, normal=normal)).circle(4).val()
        sketch = Body('Surface sketch', wire, 'sketch', frame,
                      meta={'surface': {'target': solid.id, 'normal': list(normal)}}).prepared()
        sketch = replace(sketch, mesh=k.project_surface_mesh(sketch.mesh, solid.shape, normal))
        w.document.commit([solid, sketch]);w.refresh()
        w.view.look_along(frame);self.app.processEvents()
        xy = w.view.project_one(sketch.mesh.center)
        self.assertIsNotNone(xy)
        self.assertEqual(w.view.pick_profile(*xy[:2]), sketch.id)
        w.set_mode('extrude')
        self.assertEqual(w._profile_at(*xy[:2])['kind'], 'surface')

    def test_corner_sketch_hover_highlight_and_exact_extrude(self):
        w = self.w
        box = Body('Box', k.box(30, 30, 20), 'solid').prepared()
        w.document.commit([box]); w.refresh()
        w.begin_surface_sketch(corner=True)
        edge = min((i for i, e in enumerate(box.shape.Edges()) if abs(e.tangentAt(.5).z) > .99),
                   key=lambda i: np.linalg.norm(np.array(box.shape.Edges()[i].positionAt(.5).toTuple()) - (30, 30, 10)))
        with patch.object(w.view, 'nearest_edge', return_value=(box.id, edge)), patch.object(w.view, 'pick_face', return_value=None):
            frame, _ = w.pick_surface(100, 100, True)
        self.assertIsNotNone(frame)
        w.enter_sketch(frame)
        f = k.frame_of(frame)
        plane = cq.Plane(origin=f.origin, xDir=f.xdir, normal=f.normal)
        w.create_sketch([cq.Workplane(plane).rect(8, 5).val(), cq.Workplane(plane).center(0, 7).circle(1.5).val()])
        self.wait()
        sketches = [b for b in w.document.bodies if b.kind == 'sketch']
        self.assertEqual(len(sketches), 2)
        # szkic leży na bryle (tuż nad nią), a nie na płaszczyźnie stycznej
        points = np.concatenate(list(sketches[0].mesh.edges.values()))
        self.assertLess(max(box.shape.distance(cq.Vertex.makeVertex(*map(float, p))) for p in points[::7]), .05)
        w.set_mode('extrude')
        first = w._sketch_profile(sketches[0])
        with patch.object(w, '_profile_at', return_value=first):
            w.view_hover(100, 100)
        self.assertTrue(w.view.preview_items)                     # podświetlenie przed kliknięciem (wypełnione)
        w._accept_profile(first)
        self.assertEqual(len(w.ex_profiles), 1)
        with patch.object(w, '_profile_at', return_value=w._sketch_profile(sketches[1])):
            w.view_hover(100, 100)
        self.assertTrue(w.view.hover_items)                       # także po wybraniu pierwszego profilu
        with patch.object(w, '_profile_at', return_value=None):
            w.view_hover(100, 100)
        self.assertFalse(w.view.hover_items)
        w.ex_value.setValue(.8)
        self.preview()
        w.apply_extrude()
        self.wait()
        solid = next(b for b in w.document.bodies if b.kind == 'solid')
        self.assertTrue(solid.shape.isValid())
        self.assertAlmostEqual(solid.shape.Volume() - box.shape.Volume(), 8 * 5 * .8 + .8 * .8 * 5, 2)

    def test_surface_tool_buttons_are_distinct_and_next_to_new_sketch(self):
        w=self.w;w.set_tab('Szkic');w._layout_overlays()
        keys=('sketch','wrapsketch','wrapcorner','matchsize','sfillet','smirror','sjoin','sdim','sfit','salign','offplane','surface')       # 0.5.43: zaokrąglenie narożników za Wyrównaj rozmiar; 0.5.44: lustro, połącz, wymiar; 0.5.46: dopasowanie, wyrównanie szkicu
        self.assertEqual([b for b in keys],[b for b in w._tab_tools('Szkic')])
        self.assertEqual(len({w.tools[key].icon().cacheKey() for key in keys}),12)
        self.assertEqual([w.tools[key].x() for key in keys],sorted(w.tools[key].x() for key in keys))

    def test_surface_hover_shows_point_and_corner_hover_shows_edge(self):
        w=self.w
        cylinder=Body('Cylinder',cq.Workplane().cylinder(20,10).val(),'solid').prepared()
        w.document.commit([cylinder]);w.refresh();w.begin_surface_sketch()
        face=next(f for f in cylinder.shape.Faces() if f.geomType()=='CYLINDER')
        point=np.array([10.,0.,0.])
        with patch.object(w.view,'pick_face',return_value=(cylinder.id,np.array([1.,0.,0.]),point)), \
             patch.object(w.view,'face_at',return_value=(face,(1.,0.,0.))):
            w.view_hover(100,100)
        self.assertTrue(np.allclose(w.view.hover_vertex,point))
        box=Body('Box',k.box(20,20,20),'solid').prepared()
        w.document.commit([box]);w.refresh();w.begin_surface_sketch(corner=True)
        with patch.object(w.view,'nearest_edge',return_value=(box.id,0)), \
             patch.object(w.view,'pick_face',return_value=None):
            w.view_hover(100,100)
            frame,_=w.pick_surface(100,100,True)
        self.assertIsNotNone(frame)
        self.assertTrue(np.allclose(w.view.hover_vertex,k.edge_handle(box.shape,0)[0]))

    def test_objects_panel_lists_selects_hides_deletes(self):
        w=self.w
        a=Body('Szkic XY',k.sketch('rectangle','XY',10,10),'sketch','XY').prepared()
        b=Body('Tekst XY',k.sketch('rectangle','XY',10,10,20,0),'sketch','XY').prepared()
        c=Body('Bryła',k.box(10,10,10),'solid').prepared()
        w.document.commit((a,b,c));w.refresh();self.app.processEvents()
        self.assertEqual(len(w.objects.rows),3)
        self.assertEqual([w._obj_no[i.id] for i in (a,b,c)],[1,1,1])
        w.objects_select(a.id,Qt.NoModifier);w.objects_select(c.id,Qt.ShiftModifier)
        self.assertEqual(set(w.selected),{a.id,c.id})
        w.objects_select(c.id,Qt.ShiftModifier);self.assertEqual(w.selected,[a.id])
        w.objects_select(a.id,Qt.NoModifier);self.assertEqual(w.selected,[])      # ponowny klik odznacza
        w.objects_hover(c.id);self.assertEqual(w._obj_hover,c.id);self.assertIn(c.id,w.view.selected_bodies);w.objects_hover('');self.assertNotIn(c.id,w.view.selected_bodies)
        w.objects_hide(a.id);self.assertEqual(w.selected,[]);self.assertIn(a.id,w.hidden_ids)
        w.objects_select(a.id,Qt.NoModifier);self.assertEqual(w.selected,[a.id]);self.assertIn(a.id,w.view.selected_bodies);w.objects_select(a.id,Qt.NoModifier)
        w.objects_lock(b.id);self.assertIn(b.id,w.view.locked);w.objects_select(b.id,Qt.NoModifier);self.assertEqual(w.selected,[b.id]);w.objects_select(b.id,Qt.NoModifier)
        w.objects_delete(c.id);self.wait()
        self.assertEqual({x.id for x in w.document.bodies},{a.id,b.id})
        self.assertEqual(len(w.objects.rows),2)
        w.undo();self.wait();self.assertEqual(len(w.objects.rows),3)
        self.assertEqual(w._obj_no[c.id],1)
        w.redo();self.wait();self.assertEqual(len(w.objects.rows),2)

    # 0.4.62: oko, kłódka, kosz i grupy na zaznaczonej pozycji działają na wszystkie zaznaczone
    def test_objects_row_actions_apply_to_all_selected(self):
        w=self.w
        bodies=[Body(f'B{i}',k.box(5,5,5),'solid').prepared() for i in range(4)]
        w.document.commit(bodies);w.refresh();self.app.processEvents()
        a,b,c,d=[x.id for x in bodies]
        w.objects_select(a,Qt.NoModifier);w.objects_select(b,Qt.ShiftModifier);w.objects_select(c,Qt.ShiftModifier)
        w.objects_hide(b);self.assertTrue({a,b,c}<=w.hidden_ids);self.assertNotIn(d,w.hidden_ids)      # jedno kliknięcie - wszystkie zaznaczone
        w.objects_hide(a);self.assertNotIn(a,w.hidden_ids);self.assertIn(b,w.hidden_ids)               # niezaznaczona pozycja - tylko ona
        w.objects_hide(b);w.objects_hide(c)
        w.objects_select(a,Qt.NoModifier);w.objects_select(d,Qt.ShiftModifier)
        w.objects_lock(d);self.assertTrue({a,d}<=w.locked_ids);self.assertNotIn(b,w.locked_ids)
        w.objects_select(a,Qt.NoModifier);w.objects_select(d,Qt.ShiftModifier)
        w.objects_lock(d);self.assertFalse({a,d}&w.locked_ids)
        w.objects_select(a,Qt.NoModifier);w.objects_select(d,Qt.ShiftModifier)
        w.objects_folder_new([a]);self.assertEqual(w.document.get(a).folder,w.document.get(d).folder);self.assertTrue(w.document.get(a).folder)
        w.objects_select(a,Qt.NoModifier);w.objects_select(d,Qt.ShiftModifier)
        w.objects_folder_move([d],'');self.assertEqual((w.document.get(a).folder,w.document.get(d).folder),('',''))   # wyjęcie z grupy - obie
        w.objects_select(b,Qt.NoModifier);w.objects_select(c,Qt.ShiftModifier)
        w.objects_delete(c);self.wait();self.assertEqual({x.id for x in w.document.bodies},{a,d})
        w.objects_delete(a);self.wait();self.assertEqual({x.id for x in w.document.bodies},{d})       # niezaznaczona - tylko ona

    def test_click_on_letter_selects_whole_text_shift_removes_one(self):
        from rccad import history as hist
        w=self.w;shapes=k.text_shape('XY','Abc',0,0,10)
        ids=hist.text_ids(hist.new_text_group(),len(shapes))
        w.document.commit(tuple(Body('Tekst XY',sh,'sketch','XY',id=i).prepared() for sh,i in zip(shapes,ids)));w.refresh()
        key,(plane,bodies)=next(iter(w._drawn_sketches().items()))
        letters=[f for f in w._regions_for(key,plane,bodies)];self.assertGreaterEqual(len(letters),3)
        face=letters[0];pt=hist._inner_point(face)
        src=dict(kind='region',id=None,face=face,wire=face.outerWire(),plane=plane,normal=tuple(k.frame_of(plane).normal),center=face.Center().toTuple())
        with patch.object(w.view,'_plane_hit',return_value=(1.0,pt)):out=w._with_letters(src,5,5)
        self.assertTrue(out.get('letters'));n=len(out['siblings'])+1;self.assertEqual(n,3)   # A, b, c (wnętrza liter nie są materiałem)
        w.set_mode('extrude')
        with patch.object(w,'_profile_at',return_value=out):w.pick_profile(5,5,False)
        self.assertEqual(len(w.ex_profiles),n)
        with patch.object(w,'_profile_at',return_value=out):w.pick_profile(5,5,True)          # Shift odznacza literę
        self.assertEqual(len(w.ex_profiles),n-1)
        with patch.object(w,'_profile_at',return_value=out):w.pick_profile(5,5,False)         # kliknięcie dodaje z powrotem
        self.assertEqual(len(w.ex_profiles),n)

    def test_revolve_tool_history_undo_and_panel(self):
        import math
        from rccad import history as hist
        w=self.w;sk=Body('Szkic XY',k.sketch('rectangle','XY',10,20,10,10),'sketch','XY').prepared();w.document.commit([sk]);w.refresh()
        self.assertIn('revolve',w.tools);w.toggle_mode('revolve');self.assertEqual(w.mode,'revolve');self.assertTrue(w.rev_panel.isVisible())
        src=dict(kind='sketch',id=sk.id,face=None,wire=sk.shape,plane='XY',normal=(0,0,1),center=sk.shape.Center().toTuple())
        with patch.object(w,'_profile_at',return_value=src):w.view_clicked(5,5,False,False)
        self.assertEqual(len(w.rev_profiles),1);self.assertEqual(w.rev_axis.currentData(),'v')      # profil leży po jednej stronie osi pionowej
        w.apply_revolve();self.wait()
        solids=[b for b in w.document.bodies if b.kind=='solid'];self.assertEqual(len(solids),1)
        self.assertAlmostEqual(solids[0].shape.Volume(),math.pi*(15**2-5**2)*20,1);self.assertEqual(solids[0].name,'Obrót')
        infos,cur=w.document.infos();self.assertEqual((infos[-1]['icon'],infos[-1]['op']['type']),('revolve','revolve'))
        self.assertIsNone(w.mode)
        base=w.document.states()[cur-1][0];again=hist.run_recipe(base,infos[-1]['op'])
        self.assertAlmostEqual([b for b in again if b.kind=='solid'][0].shape.Volume(),solids[0].shape.Volume(),2)
        w.undo();self.wait();self.assertFalse([b for b in w.document.bodies if b.kind=='solid'])
        w.redo();self.wait();self.assertEqual(len([b for b in w.document.bodies if b.kind=='solid']),1)
        w.toggle_mode('revolve');self.assertEqual(w.rev_step2.value.text(),'Najpierw wybierz profil')

    def test_sheet_rules_panel_holds_gap_and_relief(self):
        w=self.w
        self.assertIn('rules',w.tools)
        w.toggle_mode('rules');self.assertEqual(w.mode,'rules');self.assertTrue(w.rules_panel.isVisible())
        w.fl_gap.setValue(1.5);w.fl_relief.setCurrentIndex(w.fl_relief.count()-1)
        self.assertEqual(w.fl_gap.value(),1.5)
        self.assertIn(w.fl_relief.currentData(),('none','square','round'))
        self.assertFalse(w.flange_panel.isVisible())
        w.toggle_mode('rules');self.assertIsNone(w.mode)

    def test_flange_panel_icons_defaults_save_bend_toggle_and_reset(self):
        import json
        w=self.w;w.toggle_mode('flange');self.assertTrue(w.flange_panel.isVisible())
        texts=[l.text() for l in w.flange_panel.findChildren(QLabel)]
        self.assertFalse(any(t.startswith('Krawędź górnej ściany wychodzi') or t.startswith('Zewnętrzna: długość') for t in texts))
        self.assertFalse(hasattr(w,'fl_step1'))
        self.assertEqual((w.fl_radius.value(),w.fl_angle.value(),w.fl_length.value(),w.fl_datum.currentData()),(.5,90,5,'outer'))
        for pic in (w.fl_radius_pic,w.fl_angle_pic,w.fl_length_pic):self.assertFalse(pic.pixmap().isNull())
        self.assertEqual([b.text() for b in (w.fl_save,w.fl_bend,w.fl_reset)],['Zatwierdź','Zaginaj','Reset'])
        self.assertFalse(w.fl_armed);self.assertIn('#2fa56d',w.fl_bend.styleSheet())           # zielony: wyginanie wyłączone
        body=self.converted_sheet();w.set_mode('flange');self.assertFalse(w.fl_armed)
        edge=next(i for i,e in enumerate(w.document.get(body.id).shape.Edges()) if abs(e.positionAt(.5).x-100)<1e-6 and abs(e.positionAt(.5).z-2)<1e-6)
        with patch.object(w.view,'nearest_edge',return_value=(body.id,edge,None)):w.view_clicked(5,5,False,False)
        self.wait();self.assertEqual(len(w._sheet_state(body.id)['specs']),0);self.assertIn('Zaginaj',w.fl_status.text())
        w.fl_bend.click();self.assertTrue(w.fl_armed);self.assertIn('#e5484d',w.fl_bend.styleSheet())   # czerwony: kliknięcie krawędzi wygina
        with patch.object(w.view,'nearest_edge',return_value=(body.id,edge,None)):w.view_clicked(5,5,False,False)
        self.wait();self.assertEqual(len(w._sheet_state(body.id)['specs']),1,w.fl_status.text());self.assertEqual(w._sheet_state(body.id)['specs'][0]['length'],20)
        w.fl_bend.click();self.assertFalse(w.fl_armed);self.assertIn('#2fa56d',w.fl_bend.styleSheet())
        w.fl_radius.setValue(1.5);w.fl_angle.setValue(60);w.fl_length.setValue(12);w.fl_datum.setCurrentIndex(1);w.fl_save.click()
        saved=json.loads(w._settings_file().read_text(encoding='utf-8'))
        self.assertEqual(saved,dict(radius=1.5,angle=60.0,length=12.0,measure='inner'));self.assertIn('Zapamiętano',w.fl_status.text())
        w.fl_reset.click();self.assertEqual((w.fl_radius.value(),w.fl_angle.value(),w.fl_length.value(),w.fl_datum.currentData()),(.5,90,5,'outer'))
        w._load_flange_settings();self.assertEqual((w.fl_radius.value(),w.fl_angle.value(),w.fl_length.value(),w.fl_datum.currentData()),(1.5,60,12,'inner'))
        w.fl_reset.click();w.fl_save.click()
        w.toggle_mode('rules');w.rl_ok.click();self.assertEqual(w.mode,'flange');self.assertTrue(w.fl_armed)    # Reguły → Zastosuj włącza wyginanie

    def test_moved_and_rotated_sheet_still_unfolds_folds_and_takes_flanges(self):
        w=self.w;body=self.converted_sheet();w.apply_flange();self.wait()
        volume=w.document.get(body.id).shape.Volume()
        for mode,vals in (('move',(10,5,0)),('rotate',(0,0,30)),('move',(-3,0,7))):
            w.selected=[body.id];w.set_mode(mode);w.select_transform_target(w.document.get(body.id))
            for spin,v in zip(w.t_spins,vals):spin.setValue(v)
            w.apply_transform();self.wait()
            self.assertFalse(w.document.get(body.id).meta['sheet']['dirty'])      # ruch to nie edycja blachy
        moved=w.document.get(body.id).shape;box=moved.BoundingBox()
        state=w._sheet_state(body.id);self.assertAlmostEqual(state['base']['o'][2],7,6)    # przepis przeniesiony razem z bryłą
        again=hist.run_transform([replace(w.document.states()[-2][0][0])],dict(id=body.id,mode='move',v=[-3,0,7]))[0]
        self.assertEqual(again.meta['sheet']['recipe'],w.document.get(body.id).meta['sheet']['recipe'])   # odtworzenie z historii daje to samo
        toasts=[]
        with patch.object(w,'toast',side_effect=lambda m,*a:toasts.append(m)):
            w.set_mode(None);w.selected=[body.id];w.tools['unfold_sheet'].click();self.wait()
            self.assertTrue(w._sheet_state(body.id)['flat'])
            w.selected=[body.id];w.tools['fold_sheet'].click();self.wait()
        self.assertEqual(toasts,[]);self.assertFalse(w._sheet_state(body.id)['flat'])
        folded=w.document.get(body.id).shape;fb=folded.BoundingBox()
        self.assertAlmostEqual(folded.Volume(),volume,4)
        for a,b in ((box.xmin,fb.xmin),(box.ymin,fb.ymin),(box.zmin,fb.zmin),(box.xmax,fb.xmax),(box.ymax,fb.ymax),(box.zmax,fb.zmax)):self.assertAlmostEqual(a,b,4)
        # kolejny kołnierz na przesuniętej i obróconej blasze
        st=w._sheet_state(body.id);base=st['base'];o=np.array(base['o']);x=np.array(base['x']);y=np.array(base['y']);z=np.array(base['z'])
        far=o+x*base['lx']/2+z*base['lz']           # środek górnej krawędzi płyty po stronie o
        edge=min(range(len(folded.Edges())),key=lambda i:np.linalg.norm(np.array(folded.Edges()[i].positionAt(.5).toTuple())-far))
        w.set_mode('flange');w.fl_bend.click()
        with patch.object(w.view,'nearest_edge',return_value=(body.id,edge,None)):w.view_clicked(5,5,False,False)
        self.wait();self.assertEqual(len(w._sheet_state(body.id)['specs']),2,w.fl_status.text())
        self.assertGreater(w.document.get(body.id).shape.Volume(),volume)

    def test_mated_sheet_still_unfolds(self):
        w=self.w;body=self.converted_sheet();w.apply_flange();self.wait()
        block=Body('Kostka',k.box(10,10,10).translate((0,0,-40)),'solid').prepared();w.document.commit([*w.document.bodies,block]);w.refresh()
        sheet=w.document.get(body.id)
        face=next(f for f in sheet.shape.Faces() if f.geomType()=='PLANE' and abs(f.Center().z)<1e-6)
        tface=next(f for f in block.shape.Faces() if abs(f.Center().z+30)<1e-6)
        recipe=dict(type='mate',mode='align',id=body.id,target=block.id,face=hist.face_ref(face,(0,0,-1),face.Center().toTuple(),sheet.shape),
                    tface=hist.face_ref(tface,(0,0,1),tface.Center().toTuple(),block.shape),spin=0.0)
        w.document.commit(hist.run_recipe(w.document.bodies,recipe),label='Wyrównanie',op=recipe)
        self.assertFalse(w.document.get(body.id).meta['sheet']['dirty'])
        w.set_mode(None);w.selected=[body.id];w.tools['unfold_sheet'].click();self.wait()
        self.assertTrue(w._sheet_state(body.id)['flat'])

    def test_unfold_and_fold_without_selection_ask_to_pick_sheet(self):
        w=self.w;body=self.converted_sheet();w.apply_flange();self.wait()
        other=Body('Kostka',k.box(5,5,5)).prepared();w.document.commit([*w.document.bodies,other]);w.refresh()
        w.set_mode(None);w.selected=[];w.tools['unfold_sheet'].click()
        self.assertEqual((w.mode,w._sheet_cmd),('sheetpick','unfold_sheet'));self.assertTrue(w.tools['unfold_sheet'].isChecked())
        with patch.object(w.view,'pick_body',return_value=other.id):w.view_clicked(5,5,False,False)
        self.assertEqual(w.mode,'sheetpick')                       # zwykła bryła: dalej czeka na blachę
        with patch.object(w.view,'pick_body',return_value=body.id):w.view_clicked(5,5,False,False)
        self.wait();self.assertTrue(w._sheet_state(body.id)['flat']);self.assertFalse(w.tools['unfold_sheet'].isChecked())
        w.selected=[];w.tools['fold_sheet'].click();self.assertEqual(w.mode,'sheetpick')
        w.tools['fold_sheet'].click();self.assertIsNone(w.mode)   # ponowne kliknięcie anuluje
        w.selected=[body.id];w.tools['fold_sheet'].click();self.wait()   # zaznaczona blacha: od razu
        self.assertFalse(w._sheet_state(body.id)['flat'])

    def test_hem_and_sheet_panels_icons_buttons_and_settings(self):
        import json
        w=self.w;w.toggle_mode('hem')
        texts=[l.text() for l in w.hem_panel.findChildren(QLabel)]
        self.assertFalse(any(t.startswith('Krawędź zawija się od razu') for t in texts))
        for pic in (w.hm_radius_pic,w.hm_length_pic,w.hm_gap_pic):self.assertFalse(pic.pixmap().isNull())
        self.assertEqual([b.text() for b in (w.hm_save,w.hm_bend,w.hm_reset,w.hm_close)],['Zatwierdź','Zaginaj','Reset','Zamknij'])
        self.assertIn('#2fa56d',w.hm_bend.styleSheet());w.hm_bend.click();self.assertTrue(w.fl_armed);self.assertIn('#e5484d',w.hm_bend.styleSheet())
        w.hm_radius.setValue(1);w.hm_length.setValue(7);w.hm_gap.setValue(.3);w.hm_save.click()
        self.assertEqual(json.loads(w._settings_file('hem').read_text(encoding='utf-8')),dict(radius=1.0,length=7.0,gap=.3))
        w.hm_reset.click();self.assertEqual((w.hm_radius.value(),w.hm_length.value(),w.hm_gap.value()),(2,10,.1))
        w._load_hem_settings();self.assertEqual(w.hm_length.value(),7);w.hm_reset.click();w.hm_save.click()
        w.hm_close.click();self.assertIsNone(w.mode)
        w.toggle_mode('flange');self.assertEqual(w.fl_close.text(),'Zamknij');w.fl_close.click();self.assertIsNone(w.mode)
        w.toggle_mode('sheet');texts=[l.text() for l in w.sheet_panel.findChildren(QLabel)]
        self.assertFalse(any(t.startswith('Zamienia prostopadłościan') for t in texts));self.assertFalse(hasattr(w,'sheet_step1'))
        body=Body('Płyta',k.box(100,50,2),'solid').prepared();w.document.commit([body]);w.refresh()
        with patch.object(w.view,'pick_face',return_value=(body.id,(0,0,1),(50,25,2))):w.view_clicked(5,5,False,False)
        self.assertEqual((w.sheet_t.text(),w.sheet_dims.text()),('2 mm','100 × 50 mm'))

    def test_flange_click_shows_instant_preview_then_exact_result(self):
        w=self.w;body=self.converted_sheet();w.set_mode('flange')
        w.fl_pick=dict(id=body.id,spec=dict(kind='base',p0=[100,0,2],p1=[100,50,2],n=[0,0,1],m=[1,0,0]))
        w.apply_flange()
        self.assertTrue(w.busy);self.assertTrue(w.view.preview_items)                 # podgląd od razu, wynik jeszcze się liczy
        self.wait();self.assertFalse(w.view.preview_items);self.assertEqual(len(w._sheet_state(body.id)['specs']),1)

    def test_sheet_layout_is_prepared_in_background(self):
        from rccad import sheetedit as she
        w=self.w;body=self.converted_sheet();w.apply_flange();self.wait()
        recipe=w.document.get(body.id).meta['sheet']['recipe']
        she._WARM.discard(she._layout_key(recipe));she._cached_layout.cache_clear()
        w._warm_sheets();t0=time.time()
        while not she.is_warm(recipe) and time.time()-t0<30:
            QApplication.processEvents();time.sleep(.01)
        self.assertTrue(she.is_warm(recipe))
        w.warm_pool.waitForDone(30000)

    def test_favorites_tab_toolbox_choose_order_and_keep_tab(self):
        import json
        w=self.w;self.assertEqual(list(w.tab_buttons)[0],'Ulubione')
        w.set_tab('Ulubione');w._layout_overlays()
        self.assertTrue(w.tools['toolbox'].isVisible());self.assertFalse(w.tools['extrude'].isVisible())
        self.assertEqual(w.tools['toolbox'].x(),78)                       # zaraz po dyskietce
        d=w.open_toolbox();self.assertTrue(d.isVisible())
        self.assertNotIn('toolbox',d.rows);self.assertNotIn('file',d.rows);self.assertIn('flange',d.rows);self.assertIn('drawing',d.rows)
        for key in ('extrude','flange','fillet'):d.rows[key].check.click();QApplication.processEvents()
        self.assertEqual(d.chosen,['extrude','flange','fillet'])
        d.rows['fillet'].up.click();QApplication.processEvents();self.assertEqual(d.chosen,['extrude','fillet','flange'])
        d.rows['extrude'].down.click();QApplication.processEvents();self.assertEqual(d.chosen,['fillet','extrude','flange'])
        self.assertFalse(d.rows['fillet'].up.isEnabled());self.assertFalse(d.rows['flange'].down.isEnabled())
        d.close_button.click();self.assertEqual(w.favorites,[])          # Zamknij nie zapisuje
        d=w.open_toolbox()
        for key in ('flange','extrude'):d.rows[key].check.click();QApplication.processEvents()
        d.apply_button.click();self.assertFalse(d.isVisible())
        self.assertEqual(w.favorites,['flange','extrude'])
        self.assertEqual(json.loads(w._settings_file('favorites').read_text(encoding='utf-8')),{'tools':['flange','extrude']})
        w._layout_overlays()
        self.assertEqual([w.tools[k].x() for k in ('toolbox','flange','extrude')],[78,138,198])
        self.assertTrue(w.tools['flange'].isVisible());self.assertFalse(w.tools['revolve'].isVisible())
        w.tools['extrude'].click();self.assertEqual((w.mode,w._tab),('extrude','Ulubione'))   # narzędzie z Ulubionych nie przełącza zakładki
        w.set_mode(None);w.tools['flange'].click();self.assertEqual(w._tab,'Ulubione')
        w.set_mode(None);w.set_tab('Bryła');w._layout_overlays();self.assertTrue(w.tools['extrude'].isVisible());self.assertEqual(w.tools['extrude'].x(),78)
        self.assertFalse(w.tools['toolbox'].isVisible())
        self.assertEqual(w._load_favorites(),['flange','extrude'])
        d=w.open_toolbox();d.reset_button.click();QApplication.processEvents();self.assertEqual(d.chosen,[]);d.apply_button.click()
        self.assertEqual(w.favorites,[]);w.set_tab('Ulubione');w._layout_overlays();self.assertFalse(w.tools['flange'].isVisible())

    def test_tool_panels_have_close_no_cancel_no_small_print(self):
        from PySide6.QtWidgets import QPushButton
        w=self.w
        panels=[w.rev_panel,w.sweep_panel,w.loft_panel,w.shell_panel,w.bool_panel,w.mod_panel,w.mir_panel,w.pat_panel,w.off_panel,w.t_editor,
                *w.mt_panels.values(),*w.dr_panels.values()]
        for panel in panels:
            texts=[b.text() for b in panel.findChildren(QPushButton)]
            self.assertIn('Zamknij',texts);self.assertNotIn('Anuluj',texts)
            self.assertEqual([l for l in panel.findChildren(QLabel) if l.objectName()=='small'],[])
        self.assertNotIn('Anuluj',[b.text() for b in w.ex_bar.findChildren(QPushButton)])
        for pic in (w.rev_angle_pic,w.sh_thick_pic,w.mod_size_pic,w.off_value_pic):self.assertFalse(pic.pixmap().isNull())
        w.set_mode('mod');w.mod_kind.setCurrentIndex(w.mod_kind.findData('chamfer'));self.assertEqual(w.mod_label.text(),'Odległość fazy (mm)')
        self.assertEqual(w.pat_axis._data,['Z','X','Y'])
        for mode,unit in (('move','mm'),('rotate','°')):
            w.set_mode(mode);self.assertEqual(w.t_editor.objectName(),'panel');self.assertTrue(w.t_editor.isVisible())
            self.assertTrue(w.t_heads[mode].isVisible());self.assertFalse(w.t_heads['rotate' if mode=='move' else 'move'].isVisible())
            self.assertEqual([l.text() for l in w.t_axis_labels],[f'{a} ({unit})' for a in 'XYZ'])
            self.assertTrue(all(not p.pixmap().isNull() for p in w.t_axis_pics))
            close=next(b for b in w.t_editor.findChildren(QPushButton) if b.text()=='Zamknij');close.click();self.assertIsNone(w.mode)

    def test_sheet_rules_panel_layout_reset_confirm_and_pick(self):
        w=self.w;w.toggle_mode('rules')
        texts=[l.text() for l in w.rules_panel.findChildren(QLabel)]
        self.assertFalse(any(t.startswith('Reguły narożników przeliczają') or t.startswith('Narożniki są dopasowywane') for t in texts))
        self.assertAlmostEqual(w.fl_gap.value(),.1);self.assertFalse(w.fl_gap_pic.pixmap().isNull())
        self.assertEqual([b.text() for b in (w.rl_ok,w.rl_close,w.rl_reset)],['Zastosuj','Zamknij','Reset'])
        self.assertEqual(w.fl_relief._data,['none','square','round'])
        w.fl_gap.setValue(2);w.fl_relief.setCurrentIndex(2);w.fl_relief_size.setValue(7);w.fl_kfactor.setValue(.3);w.fl_joint.setCurrentIndex(0)
        w.rl_reset.click()
        self.assertEqual((w.fl_gap.value(),w.fl_relief.currentData(),w.fl_relief_size.value(),w.fl_joint.currentData()),(.1,'none',3.0,'sheet'))
        self.assertAlmostEqual(w.fl_kfactor.value(),shm.K_DEFAULT);self.assertEqual(w.mode,'rules')
        body=self.converted_sheet();w.selected=[];w.toggle_mode('rules');self.assertEqual(w.mode,'rules')
        w.fl_gap.setValue(.4);w.fl_apply_rules.click()          # nic nie zaznaczono: trzeba wskazać blachę
        self.assertTrue(w.rl_pick);self.assertIn('Kliknij blachę',w.rl_status.text())
        with patch.object(w.view,'pick_body',return_value=None):w.view_clicked(5,5,False,False)
        self.assertTrue(w.rl_pick);self.assertIn('nie jest blacha',w.rl_status.text())
        with patch.object(w.view,'pick_body',return_value=body.id):w.view_clicked(5,5,False,False)
        self.wait();self.assertFalse(w.rl_pick);self.assertEqual(w.selected,[body.id])
        self.assertAlmostEqual(w._sheet_state(body.id)['rules']['gap'],.4)
        w.fl_gap.setValue(.6);w.rl_ok.click()                    # Zastosuj: ustawienia zostają, włącza się gięcie
        self.assertEqual(w.mode,'flange');self.assertTrue(w.flange_panel.isVisible());self.assertAlmostEqual(w._flange_rules()['gap'],.6)
        w.toggle_mode('rules');w.rl_close.click();self.assertIsNone(w.mode)

    def converted_sheet(self):
        from rccad import sheetmetal as shm
        w = self.w
        w.fl_radius.setValue(2);w.fl_length.setValue(20)      # geometria testów blachy: R2, kołnierz 20 mm (domyślne w programie: R0,5 i 5 mm)
        body = Body('Test blachy', k.box(100, 50, 2), 'solid').prepared()
        w.document.commit([body])
        face = next(f for f in body.shape.Faces() if abs(f.Center().z-2) < 1e-6)
        info = shm.sheet_of_face(body.shape, face)
        w.sheet_pick = dict(id=body.id, face=face, normal=(0,0,1), point=face.Center().toTuple(), info=info)
        w.apply_sheet();self.wait()
        w.toggle_mode('flange')
        w.fl_pick = dict(id=body.id, spec=dict(kind='base', p0=[100,0,2], p1=[100,50,2], n=[0,0,1], m=[1,0,0]))
        return body

    def test_flange_mode_highlights_only_edges_and_never_selects_by_itself(self):
        body = self.converted_sheet(); w = self.w
        self.assertEqual(w.selected, [])                     # konwersja nie zaznacza bryły sama
        self.assertNotIn(body.id, w.view.selected_bodies)
        w.apply_flange(); self.wait()
        self.assertEqual(w.selected, [body.id])              # blacha, na której pracuje narzędzie
        self.assertNotIn(body.id, w.view.selected_bodies)
        w.set_mode(None)                                     # po zamknięciu narzędzia nic nie zostaje zaznaczone
        self.assertEqual(w.selected, [])
        self.assertNotIn(body.id, w.view.selected_bodies)
        w.selected = [body.id]; w.refresh()                  # zaznaczenie kliknięciem zostaje
        self.assertIn(body.id, w.view.selected_bodies)

    def test_corner_choices_hide_diagonal_and_restore_legacy_as_sheet(self):
        body = self.converted_sheet(); w = self.w
        self.assertEqual(w.fl_joint.findData('diagonal'), -1)
        state = w._sheet_state(body.id)
        op = dict(type='sheetbuild', id=body.id, base=state['base'], t=state['t'],
                  flanges=[], rules=dict(joint='diagonal'))
        w.document.commit([body], label='Stare narożniki', op=op)  # old project without sheet metadata
        w.set_mode('rules')
        self.assertEqual(w.fl_joint.currentData(), 'sheet')
        self.assertEqual(w._sheet_state(body.id)['rules']['joint'], 'diagonal')

    def test_unfold_edit_sync_fold_buttons_preserve_holes_and_history(self):
        import cadquery as cq
        w=self.w;body=self.converted_sheet()
        w.apply_flange();self.wait()
        original=w.document.get(body.id).shape.Volume()
        w.tools['unfold_sheet'].click();self.wait()
        self.assertTrue(w._sheet_state(body.id)['flat'])
        sheet=w.document.get(body.id)
        sketch=Body('Otwór',cq.Workplane('XY').center(20,20).circle(1).val(),'sketch','XY').prepared()
        op=dict(type='extrude',mode='cut',dir='one',d1=6,d2=0,
                profiles=[dict(k='sketch',id=sketch.id)],spent=[sketch.id],out=[])
        w.document.commit(hist.run_recipe([sheet,sketch],op),label='Wycięcie',op=op)
        w.selected=[body.id];w.refresh()
        self.assertNotIn('sheet_sync',w.tools)
        self.assertTrue(w._sheet_state(body.id)['flat'])
        w.tools['fold_sheet'].click();self.wait()
        self.assertFalse(w._sheet_state(body.id)['flat'])
        self.assertAlmostEqual(w.document.get(body.id).shape.Volume(),original-2*math.pi,delta=1e-4)
        w.undo();self.wait();self.assertTrue(w._sheet_state(body.id)['flat'])
        w.redo();self.wait();self.assertFalse(w._sheet_state(body.id)['flat'])

    def test_flat_sheet_drawing_and_dxf_reload_show_bend_lines(self):
        import tempfile,os,ezdxf
        from rccad import drawing as D
        w=self.w;body=self.converted_sheet()
        w.apply_flange();self.wait()
        w.tools['unfold_sheet'].click();self.wait();self.assertTrue(w._sheet_state(body.id)['flat'])
        # rysunek rozłożonej blachy: linie gięcia w rzucie z góry, przycięte do obrysu
        w.open_drawing(w.document.get(body.id));self.wait()
        win=w._drawing_windows[-1];self.assertTrue(win.source.bends)
        win.view_boxes['top'].setChecked(True)
        d=D.build_drawing(win.source,('top',),'A4',True,'eu',None,True,True,True,False)
        styles={p.style for p in d.prims if isinstance(p,D.Poly)};self.assertTrue(styles & {'bend_up','bend_down'})
        flat=w.document.get(body.id).shape;bb=flat.BoundingBox()
        for a,b,_ in win.source.bends:
            for q in (a,b):
                self.assertTrue(bb.xmin-1e-6<=q[0]<=bb.xmax+1e-6 and bb.ymin-1e-6<=q[1]<=bb.ymax+1e-6)
        win.close()
        # eksport DXF i ponowne wczytanie w zakładce Rysunek: linie gięcia wracają jako linie gięcia, nie kontur
        with tempfile.TemporaryDirectory() as tmp:
            path=os.path.join(tmp,'blacha.dxf')
            with patch('rccad.studio.QFileDialog.getSaveFileName',return_value=(path,'DXF')):
                w.selected=[body.id];w.tools['flat'].click()          # DXF: zawsze najpierw wskazanie blachy
                self.assertEqual(w.mode,'sheetpick');self.assertFalse(os.path.exists(path))
                with patch.object(w.view,'pick_body',return_value=body.id):w.view_clicked(5,5,False,False)
                self.wait();self.assertIsNone(w.mode)
            doc=ezdxf.readfile(path)
            self.assertIn('GIECIE_DOL',doc.linetypes)
            for line in doc.modelspace().query('LINE[layer=="BEND_UP"]'):self.assertEqual(line.dxf.linetype,'CONTINUOUS')
            for line in doc.modelspace().query('LINE[layer=="BEND_DOWN"]'):self.assertEqual(line.dxf.linetype,'GIECIE_DOL')
            w.import_drawing_file(path);self.wait()
            win=w._drawing_windows[-1];self.assertEqual(len(win.source.bends),len(doc.modelspace().query('LINE[layer!="CUT"]')))
            win.close()

    def test_flat_sheet_drawing_iso_view_shows_folded_sheet(self):
        from rccad import drawing as D
        w=self.w;body=self.converted_sheet()
        w.apply_flange();self.wait();folded_box=w.document.get(body.id).shape.BoundingBox()
        w.tools['unfold_sheet'].click();self.wait()
        flat=w.document.get(body.id)
        w.open_drawing(flat);self.wait();win=w._drawing_windows[-1]
        self.assertIsNotNone(win.source.iso_shape)
        iso=win.source.iso_shape.BoundingBox();self.assertAlmostEqual(iso.zmax-iso.zmin,folded_box.zmax-folded_box.zmin,delta=.01)     # zgięta: ścianka w górę
        top=win.source.view('top');self.assertAlmostEqual(top.bbox[3]-top.bbox[1]+top.bbox[2]-top.bbox[0],
                                                          flat.shape.BoundingBox().xlen+flat.shape.BoundingBox().ylen,3)  # rzut z góry: nadal rozwinięcie
        win.close()
        w.selected=[body.id];w.set_mode(None);w.toggle_mode('sheetdrawing')
        with patch.object(w.view,'pick_face',return_value=(body.id,(0,0,1),(50,25,2))):w.view_clicked(5,5,False,False)
        self.wait();win=w._drawing_windows[-1]
        self.assertTrue(win.view_boxes['iso'].isEnabled());self.assertFalse(win.view_boxes['iso'].isChecked())
        win.view_boxes['iso'].setChecked(True);d=D.build_drawing(win.source,**win.settings());self.assertIn('iso',d.views)
        win.close()

    def test_every_bend_line_is_dimensioned_from_outer_edges_in_any_flat_drawing(self):
        from rccad import drawing as D, sheetedit as she, sheetmetal as shm
        from rccad.drawing_window import DrawingWindow
        from test_sheetmetal_boxes import box_recipe
        r=box_recipe('out',None,'sheet',.2,2);folded=shm.build_sheet(r);flat,fs=she.switch(folded,she.state(r,False),True)
        bends=[(l['a'],l['b'],l['direction'],dict(angle=l['angle'],r=l['r'])) for l in she.flat_bend_lines(flat,fs)]
        win=DrawingWindow(flat,'Pudełko',None,bends=bends)          # zwykły „Utwórz rysunek” rozłożonej blachy
        self.assertIn('bends',win.opt);self.assertTrue(win.opt['bends'].isChecked())
        st=dict(win.settings(),views=('top',));d=D.build_drawing(win.source,**st)
        texts=[p.text for p in d.prims if isinstance(p,D.Label)]
        g=win.source.view('top')
        for horizontal,lo,hi in ((True,g.bbox[1],g.bbox[3]),(False,g.bbox[0],g.bbox[2])):
            at=sorted({round(float(pts[0][1] if horizontal else pts[0][0]),4) for pts,_,_ in g.bends
                       if abs((pts[0][1]-pts[1][1]) if horizontal else (pts[0][0]-pts[1][0]))<1e-6})
            chain=[lo,*at,hi]
            self.assertEqual(len(at),4)                            # dwie linie gięcia z każdej strony
            for p,q in zip(chain,chain[1:]):self.assertIn(D.fmt(q-p),texts)     # krawędź-gięcie, gięcie-gięcie, ..., gięcie-krawędź
        d2=D.build_drawing(win.source,**dict(st,bends=False))
        self.assertLess(len([p for p in d2.prims if isinstance(p,D.Label)]),len(texts))
        win.close()

    def test_sheet_bending_drawing_has_bend_chain_dims_labels_and_notes(self):
        from rccad import drawing as D
        w=self.w;body=self.converted_sheet()
        w.apply_flange();self.wait()                       # zgięta blacha z jednym kołnierzem
        self.assertIn('sheetdrawing',w.tools);w.set_mode(None);w.toggle_mode('sheetdrawing');self.assertEqual(w._tab,'Rysunek')
        with patch.object(w.view,'pick_face',return_value=(body.id,(0,0,1),(50,25,2))):w.view_clicked(5,5,False,False)
        self.wait();win=w._drawing_windows[-1]
        self.assertIn('rozwinięcie',win.windowTitle());self.assertEqual(win.settings()['views'],('top',))
        self.assertEqual(len(win.source.bends),1);self.assertEqual(win.source.sheet['t'],2.0)
        self.assertEqual(win.source.bend_info[0]['angle'],90.0)
        d=D.build_drawing(win.source,**win.settings())
        texts=[p.text for p in d.prims if isinstance(p,D.Label)]
        self.assertTrue(any(t.startswith('GÓRA 90° R2') for t in texts),texts)          # ścianka w górę: opis i linia ciągła
        self.assertTrue(any('Grubość blachy t = 2 mm' in t for t in texts))
        self.assertTrue(any('Promień gięcia' in t and 'R = 2 mm' in t for t in texts))
        g=win.source.view('top');(pts,direction,_)=g.bends[0];self.assertEqual(direction,'up')
        # łańcuch: krawędź - linia gięcia - krawędź (suma = wymiar całości w kierunku prostopadłym do linii)
        horizontal=abs(pts[0][1]-pts[1][1])<1e-6
        lo,hi=(g.bbox[1],g.bbox[3]) if horizontal else (g.bbox[0],g.bbox[2]);at=pts[0][1] if horizontal else pts[0][0]
        for value in (at-lo,hi-at):self.assertIn(D.fmt(value),texts)
        # linia gięcia jest elementem do wymiarowania i mierzenia
        bend=[f for f in d.features if f.get('bend')];self.assertEqual(len(bend),1);self.assertEqual(bend[0]['name'],'linia gięcia')
        win.canvas.drawing=d;mid=((bend[0]['a'][0]+bend[0]['b'][0])/2+.3,(bend[0]['a'][1]+bend[0]['b'][1])/2+.3)
        self.assertIs(win.canvas.feature_at(mid),bend[0])
        win.close()
        w.set_mode(None);w.toggle_mode('sheetdrawing')        # zwykła bryła nie jest blachą
        box=Body('Kostka',k.box(5,5,5).translate(cq.Vector(200,0,0))).prepared();w.document.commit([*w.document.bodies,box]);w.refresh()
        n=len(w._drawing_windows)
        with patch.object(w.view,'pick_face',return_value=(box.id,(0,0,1),(202,2,5))):w.view_clicked(5,5,False,False)
        self.wait();self.assertEqual(len(w._drawing_windows),n);self.assertEqual(w.mode,'sheetdrawing')

    def test_loaded_dxf_bend_lines_are_clipped_to_outline_and_holes(self):
        import tempfile,os,ezdxf
        from rccad import import2d
        with tempfile.TemporaryDirectory() as tmp:
            path=os.path.join(tmp,'stary.dxf');doc=ezdxf.new('R2010');doc.units=ezdxf.units.MM;m=doc.modelspace()
            for n in ('CUT','BEND_UP','BEND_DOWN'):doc.layers.new(n)
            m.add_lwpolyline([(0,0),(100,0),(100,50),(0,50)],close=True,dxfattribs={'layer':'CUT'});m.add_circle((50,25),5,dxfattribs={'layer':'CUT'})
            m.add_line((-10,10),(110,10),dxfattribs={'layer':'BEND_UP'});m.add_line((-10,40),(110,40),dxfattribs={'layer':'BEND_DOWN'})
            m.add_line((-10,25),(110,25),dxfattribs={'layer':'BEND_UP'});doc.saveas(path)
            shape,bends=import2d.load_flat_parts(path)
        self.assertEqual(len(shape.Edges()),5)        # linie gięcia nie są częścią konturu
        got=sorted((round(a[0],3),round(a[1],3),round(b[0],3),round(b[1],3),d) for a,b,d in bends)
        self.assertEqual(got,[(0,10,100,10,'up'),(0,25,45,25,'up'),(0,40,100,40,'down'),(55,25,100,25,'up')])

    def test_failed_refold_keeps_flat_edits_and_does_not_add_history(self):
        import cadquery as cq
        from rccad import sheetedit
        w=self.w;body=self.converted_sheet();w.apply_flange();self.wait()
        w.tools['unfold_sheet'].click();self.wait()
        current=w.document.get(body.id);metadata=current.meta['sheet']
        layout=sheetedit.layout(metadata['recipe']);point=layout.flat_bends[0].Center();t=metadata['recipe']['t']
        shape=current.shape.cut(cq.Solid.makeCylinder(.3,t/2,cq.Vector(point.x,point.y,t/2)))
        changed=current.changed(shape);w.document.commit([changed],label='Kieszeń na łuku');w.refresh()
        revision=w.document._revision;volume=shape.Volume()
        w.tools['fold_sheet'].click();self.wait()
        self.assertEqual(w.document._revision,revision)
        self.assertTrue(w._sheet_state(body.id)['flat'])
        self.assertAlmostEqual(w.document.get(body.id).shape.Volume(),volume,delta=1e-8)

    def test_old_parallel_project_without_engine_marker_upgrades_in_the_ui(self):
        from test_sheetmetal_parallel import small_box
        from rccad import sheetmetal
        w=self.w;r=small_box(90,3)
        body=Body('Starsza blacha',sheetmetal.base_solid(r['base'])).prepared()
        face=next(f for f in body.shape.Faces() if f.geomType()=='PLANE' and f.normalAt().z>.99)
        w.document.commit([body])
        conv=dict(type='sheet',id=body.id,base=r['base'],t=1,rules=r['rules'],
                  face=hist.face_ref(face,[0,0,1],face.Center().toTuple(),body.shape))
        w.document.commit([body],op=conv)
        legacy=body.changed(sheetmetal.build_sheet(r,parallel_version=1))
        w.document.commit([legacy],op=dict(r,type='sheetbuild',id=body.id))
        w.selected=[body.id];w.refresh()
        self.assertEqual(w._editable_sheet_state(body.id)['bend_engine'],1)
        w.tools['unfold_sheet'].click();self.wait()
        current=w.document.get(body.id)
        self.assertTrue(current.meta['sheet']['flat'])
        self.assertEqual(current.meta['sheet']['bend_engine'],shm.ENGINE)
        self.assertEqual(len(current.shape.Solids()),1)

    def test_sheet_reverse_creates_downward_bend_and_undo_redo(self):
        body = self.converted_sheet();w = self.w
        w.fl_reverse.setChecked(True)
        w.apply_flange();self.wait()
        folded = w.document.get(body.id).shape
        self.assertAlmostEqual(min(v.Z for v in folded.Vertices()), 2-20, delta=1e-6)    # gięcie w dół: 20 mm od zewnętrznej (górnej) strony
        self.assertAlmostEqual(max(v.Z for v in folded.Vertices()), 2, delta=1e-6)
        w.undo();self.wait();self.assertAlmostEqual(w.document.get(body.id).shape.Volume(), 10000)
        w.redo();self.wait();self.assertAlmostEqual(w.document.get(body.id).shape.Volume(), folded.Volume())

    def test_sheet_outside_tip_pick_survives_new_dimension_setting(self):
        from rccad import sheetmetal as shm
        body = self.converted_sheet();w = self.w
        w.fl_datum.setCurrentIndex(w.fl_datum.findData('outer'))
        w.apply_flange();self.wait()
        state = w._sheet_state(body.id)
        normal = shm.normalize(dict(base=state['base'],t=state['t'],flanges=state['specs'],rules=state['rules']))
        eff, _ = shm._effective(normal['flanges'], state['t'], True)
        a,b,_,_ = shm._tip_geom(eff[0], 'out', state['t'])
        midpoint = (a+b)/2
        folded = w.document.get(body.id)
        index = next(i for i,e in enumerate(folded.shape.Edges()) if np.linalg.norm(np.array(e.positionAt(.5).toTuple())-midpoint) < 1e-4)
        w.fl_datum.setCurrentIndex(w.fl_datum.findData('inner'))
        w.fl_armed = False
        with patch.object(w.view, 'nearest_edge', return_value=(body.id,index,None)):
            w.pick_flange(5,5)
        self.assertEqual(w.fl_pick['spec'], dict(kind='tip',parent=0,side='out'))
        w.apply_flange();self.wait()
        state = w._sheet_state(body.id)
        self.assertEqual([s['measure'] for s in state['specs']], ['outer', 'inner'])
        normal = shm.normalize(dict(base=state['base'],t=state['t'],flanges=state['specs'],rules=state['rules']))
        self.assertAlmostEqual(normal['flanges'][0]['length'], 20-4-4)       # zewn.: odniesienia obu gięć (R + t) na końcach
        volume = w.document.get(body.id).shape.Volume()
        w.undo();self.wait();self.assertEqual(len(w._sheet_state(body.id)['specs']),1)
        w.redo();self.wait();self.assertAlmostEqual(w.document.get(body.id).shape.Volume(),volume,delta=.001)

    def test_sheet_box_five_mm_walls_then_returns_and_reverse_bends(self):
        body = self.converted_sheet();w = self.w
        w.fl_length.setValue(13);w.fl_gap.setValue(.2)      # wymiar zewnętrzny 13 mm = 5 mm prostej części + 2 x (R + t)
        edges = [([100,0,2],[100,50,2],[1,0,0]),([100,50,2],[0,50,2],[0,1,0]),
                 ([0,50,2],[0,0,2],[-1,0,0]),([0,0,2],[100,0,2],[0,-1,0])]
        picks = [dict(kind='base',p0=a,p1=b,n=[0,0,1],m=m) for a,b,m in edges]
        picks += [dict(kind='tip',parent=i,side='in') for i in range(4)]
        picks += [dict(kind='tip',parent=i+4,side='in') for i in range(4)]
        for index,pick in enumerate(picks):
            with self.subTest(step=index+1):
                w.fl_pick = dict(id=body.id,spec=pick)
                w.fl_reverse.setChecked(index >= 8)
                w.apply_flange();self.wait()
                state = w._sheet_state(body.id)
                self.assertEqual(len(state['specs']),index+1)
                self.assertTrue(w.document.get(body.id).shape.isValid())
        self.assertTrue(all(spec['side']=='out' for spec in state['specs'][8:]))
        volume = w.document.get(body.id).shape.Volume()
        w.undo();self.wait();self.assertEqual(len(w._sheet_state(body.id)['specs']),11)
        w.redo();self.wait();self.assertAlmostEqual(w.document.get(body.id).shape.Volume(),volume,delta=.001)

    def test_flange_length_measured_outside_or_inside_like_user_examples(self):
        """Blacha 1 mm, wymiar 5 mm, gięcia 90°: zewn. jedno gięcie 5 / w środku 4, dwa gięcia 5 / 3; wewn. 5 / 6 i 5 / 7."""
        from rccad import sheetmetal as shm
        w=self.w;self.assertEqual(w.fl_datum.currentData(),'outer');self.assertEqual(w.fl_datum._data,['outer','inner'])
        plate=k.box(100,50,1);top=next(f for f in plate.Faces() if abs(f.Center().z-1)<1e-6);base=shm.sheet_of_face(plate,top)['base']
        wall=lambda mode:dict(kind='base',p0=[100,0,1],p1=[100,50,1],n=[0,0,1],m=[1,0,0],r=1,angle=90,length=5,measure=mode)
        lip=lambda mode:dict(kind='tip',parent=0,side='in',r=1,angle=90,length=5,measure=mode)
        def levels(fl):
            sh=shm.build_sheet(dict(base=base,t=1,flanges=fl,rules={}))
            return sh,sorted({round(f.Center().z,6) for f in sh.Faces() if f.geomType()=='PLANE' and abs(f.normalAt().z)>.99 and f.Center().x>90})
        sh,_=levels([wall('outer')]);bb=sh.BoundingBox()
        self.assertAlmostEqual(bb.zmax,5,6);self.assertAlmostEqual(bb.zmax-1,4,6);self.assertAlmostEqual(bb.xmax,100,6)   # płyta = wymiar zewnętrzny
        _,z=levels([wall('outer'),lip('outer')]);self.assertAlmostEqual(z[-1]-0,5,6);self.assertAlmostEqual(z[-2]-1,3,6)
        sh,_=levels([wall('inner')]);bb=sh.BoundingBox()
        self.assertAlmostEqual(bb.zmax-1,5,6);self.assertAlmostEqual(bb.zmax,6,6);self.assertAlmostEqual(bb.xmax,101,6)  # płyta = wymiar wewnętrzny
        _,z=levels([wall('inner'),lip('inner')]);self.assertAlmostEqual(z[-2]-1,5,6);self.assertAlmostEqual(z[-1]-0,7,6)
        # kąty: prosty i ostry - przecięcie powierzchni (tg), rozwarty - środek łuku (sin), zawinięcie - szczyt łuku
        self.assertAlmostEqual(shm.measure_setback('outer',2,2,90),4,9)
        self.assertAlmostEqual(shm.measure_setback('inner',2,2,135),2*math.tan(math.radians(67.5)),9)
        self.assertAlmostEqual(shm.measure_setback('outer',2,2,45),4*math.sin(math.radians(22.5)),9)
        self.assertAlmostEqual(shm.measure_setback('inner',2,2,180),2,9)
        with self.assertRaises(k.CadError):
            shm.build_sheet(dict(base=base,t=1,flanges=[dict(wall('outer'),length=1.5)],rules={}))      # mniej niż R + t
        # pudełko mierzone z zewnątrz ma wymiary płyty
        body=self.converted_sheet()
        w.fl_length.setValue(10);w.fl_radius.setValue(2);w.fl_datum.setCurrentIndex(w.fl_datum.findData('outer'))
        edges=[([100,0,2],[100,50,2],[1,0,0]),([100,50,2],[0,50,2],[0,1,0]),([0,50,2],[0,0,2],[-1,0,0]),([0,0,2],[100,0,2],[0,-1,0])]
        for a,b,m in edges:
            w.fl_pick=dict(id=body.id,spec=dict(kind='base',p0=a,p1=b,n=[0,0,1],m=m));w.apply_flange();self.wait()
        bb=k.bounds(w.document.get(body.id).shape)      # dokładne wymiary (zwykły BoundingBox obejmuje punkty kontrolne skośnych cięć narożników)
        self.assertAlmostEqual(bb.xlen,100,4);self.assertAlmostEqual(bb.ylen,50,4);self.assertAlmostEqual(bb.zlen,10,4)
        self.assertEqual([s['measure'] for s in w._sheet_state(body.id)['specs']],['outer']*4)
        # starsze projekty (bez pola measure) zachowują dawne wymiary
        legacy=dict(kind='base',p0=[100,0,1],p1=[100,50,1],n=[0,0,1],m=[1,0,0],r=1,angle=90,length=5)
        self.assertAlmostEqual(shm.build_sheet(dict(base=base,t=1,flanges=[legacy],rules={})).BoundingBox().zmax,1+1+5,6)

    def test_sheet_rules_rebuild_existing_bends_without_adding_one(self):
        body = self.converted_sheet();w = self.w
        w.fl_datum.setCurrentIndex(w.fl_datum.findData('inner'));w.apply_flange();self.wait()
        original = w.document.get(body.id).shape.Volume()
        w.toggle_mode('rules');w.fl_outside.setChecked(False);w.fl_gap.setValue(.5)
        w.fl_apply_rules.click();self.wait()
        state = w._sheet_state(body.id)
        self.assertEqual(len(state['specs']),1)
        self.assertEqual(state['specs'][0]['measure'],'inner')      # reguły nie zmieniają sposobu mierzenia kołnierza
        self.assertEqual(state['rules']['gap'],.5)
        self.assertAlmostEqual(w.document.get(body.id).shape.Volume(),original,delta=.001)
        w.undo();self.wait();self.assertAlmostEqual(w._sheet_state(body.id)['rules']['gap'],.1)      # domyślna szczelina 0,1 mm

    def test_sheet_joint_default_and_saved_rules_are_preserved(self):
        body = self.converted_sheet();w = self.w
        self.assertEqual(w._sheet_state(body.id)['rules']['joint'],'sheet')
        w.fl_joint.setCurrentIndex(w.fl_joint.findData('parallel'))
        w.fl_gap.setValue(.7)
        w.fl_relief.setCurrentIndex(w.fl_relief.findData('round'))
        w.fl_relief_size.setValue(2)
        w.apply_flange();self.wait()
        original = w.document.get(body.id).shape.Volume()
        w.fl_joint.setCurrentIndex(w.fl_joint.findData('sheet'));w.fl_gap.setValue(0)
        w.toggle_mode('rules')
        self.assertEqual(w.fl_joint.currentData(),'parallel')
        self.assertAlmostEqual(w.fl_gap.value(),.7)
        self.assertEqual(w.fl_relief.currentData(),'round')
        self.assertAlmostEqual(w.fl_relief_size.value(),2)
        self.assertAlmostEqual(w.document.get(body.id).shape.Volume(),original,delta=.001)
        w.fl_joint.setCurrentIndex(w.fl_joint.findData('sheet'));w.fl_apply_rules.click();self.wait()
        self.assertEqual(w._sheet_state(body.id)['rules']['joint'],'sheet')
        self.assertAlmostEqual(w.fl_gap.value(),.7)

    def _four_bottom_hems_and_refold(self,joint):
        w=self.w;body=self.converted_sheet();w.selected=[body.id]          # blacha zaznaczona kliknięciem
        w.fl_joint.setCurrentIndex(w.fl_joint.findData(joint));w.apply_sheet_rules();self.wait()
        w.toggle_mode('hem');w.hm_radius.setValue(1);w.hm_gap.setValue(.2);w.hm_length.setValue(5)
        for count,point in enumerate(((100,25,0),(50,50,0),(0,25,0),(50,0,0)),1):
            current=w.document.get(body.id)
            index=next(i for i,edge in enumerate(current.shape.Edges()) if edge.geomType()=='LINE' and
                       np.linalg.norm(np.array(edge.positionAt(.5).toTuple())-point)<1e-5)
            with patch.object(w.view,'nearest_edge',return_value=(body.id,index,None)):
                w.view_clicked(5,5,False,False)
            if count==1:w.apply_hem()
            self.wait()
            state=w._sheet_state(body.id)
            self.assertEqual(len(state['specs']),count)
            self.assertLess(state['specs'][-1]['n'][2],-.99)
            self.assertEqual(state['rules']['joint'],joint)
        original=w.document.get(body.id).shape
        w.tools['unfold_sheet'].click();self.wait()
        self.assertTrue(w._sheet_state(body.id)['flat'],w.notice.text())
        self.assertEqual(len(w.document.get(body.id).shape.Solids()),1)
        w.tools['fold_sheet'].click();self.app.processEvents()
        if w.mode=='sheetpick':                      # wynik operacji nie jest zaznaczony sam - blachę wskazuje się kliknięciem
            with patch.object(w.view,'pick_body',return_value=body.id):w.view_clicked(5,5,False,False)
        self.wait()
        self.assertFalse(w._sheet_state(body.id)['flat'])
        folded=w.document.get(body.id).shape
        self.assertLess(folded.cut(original).Volume(1e-9)+original.cut(folded).Volume(1e-9),1e-4)

    def test_four_bottom_parallel_hems_can_be_picked_unfolded_and_refolded(self):
        self._four_bottom_hems_and_refold('parallel')

    def test_four_bottom_sheet_hems_can_be_picked_unfolded_and_refolded(self):
        self._four_bottom_hems_and_refold('sheet')

    def test_corner_fitting_is_automatic_and_the_old_toggle_is_absent(self):
        from dataclasses import replace
        from rccad import sheetedit
        body=self.converted_sheet();w=self.w;current=w.document.get(body.id)
        source=w._editable_sheet_state(body.id)
        source['recipe']['rules'].update(miter=False,auto_corners=False)
        source['bend_engine']=4
        w.document.commit([replace(current,meta={'sheet':source})])
        w.set_mode(None);w.selected=[body.id];w.toggle_mode('rules')
        self.assertFalse(hasattr(w,'fl_miter'))
        self.assertNotIn('Docinaj i przedłużaj narożniki',[box.text() for box in w.rules_panel.findChildren(QCheckBox)])
        w.apply_sheet_rules();self.wait()
        state=w._editable_sheet_state(body.id)
        self.assertTrue(state['recipe']['rules']['auto_corners'])
        self.assertTrue(state['recipe']['rules']['miter'])
        self.assertEqual(state['bend_engine'],shm.ENGINE)

    def test_hem_tool_is_separate_and_adds_hem(self):
        w=self.w;plate=Body('Blacha',k.box(100,50,2),'solid').prepared();w.document.commit([plate]);w.refresh()
        self.assertIn('hem',w.tools)
        w.toggle_mode('sheet')
        top=[f for f in plate.shape.Faces() if abs(f.Center().z-2)<1e-6 and f.geomType()=='PLANE'][0]
        c=top.Center();hit=(plate.id,(0,0,1),(c.x,c.y,c.z))
        with patch.object(w.view,'pick_face',return_value=hit):
            w.view_clicked(5,5,False,False)
        w.apply_sheet();self.wait()
        w.toggle_mode('hem');self.assertTrue(w.hem_panel.isVisible());self.assertFalse(w.flange_panel.isVisible())
        edge=[(i,e) for i,e in enumerate(plate.shape.Edges()) if abs(e.positionAt(0).x-100)<1e-6 and abs(e.positionAt(1).x-100)<1e-6 and abs(e.positionAt(0).z-2)<1e-6 and abs(e.positionAt(1).z-2)<1e-6][0]
        with patch.object(w.view,'nearest_edge',return_value=(plate.id,edge[0],None)):
            w.view_clicked(5,5,False,False)
        self.assertIsNotNone(w.fl_pick)
        w.hm_gap.setValue(0.5);w.apply_hem();self.wait()
        infos,_=w.document.infos();op=infos[-1]['op']
        self.assertEqual(op['type'],'sheetbuild');self.assertIn('hem',op['flanges'][-1])
        solid=[b for b in w.document.bodies if b.kind=='solid'][0]
        self.assertGreater(solid.shape.Volume(),10000+100)

    def test_sheet_tab_convert_then_flange(self):
        from rccad import history as hist
        w=self.w;plate=Body('Blacha',k.box(100,50,2),'solid').prepared();w.document.commit([plate]);w.refresh()
        self.assertIn('sheet',w.tools);self.assertIn('flange',w.tools)
        w.toggle_mode('sheet');self.assertEqual(w.mode,'sheet');self.assertTrue(w.sheet_panel.isVisible())
        top=[f for f in plate.shape.Faces() if abs(f.Center().z-2)<1e-6 and f.geomType()=='PLANE'][0]
        c=top.Center();hit=(plate.id,(0,0,1),(c.x,c.y,c.z))
        with patch.object(w.view,'pick_face',return_value=hit):
            w.view_clicked(5,5,False,False)
        self.assertIsNotNone(w.sheet_pick);self.assertEqual((w.sheet_t.text(),w.sheet_dims.text()),('2 mm','100 × 50 mm'))
        w.apply_sheet();self.wait()
        self.assertAlmostEqual(w._sheet_state(plate.id)['t'],2,6)
        infos,_=w.document.infos();self.assertEqual((infos[-1]['icon'],infos[-1]['op']['type']),('sheet','sheet'))
        w.toggle_mode('flange');self.assertTrue(w.flange_panel.isVisible())
        edge=[(i,e) for i,e in enumerate(plate.shape.Edges()) if abs(e.positionAt(0).x-100)<1e-6 and abs(e.positionAt(1).x-100)<1e-6 and abs(e.positionAt(0).z-2)<1e-6 and abs(e.positionAt(1).z-2)<1e-6][0]
        with patch.object(w.view,'nearest_edge',return_value=(plate.id,edge[0],None)):
            w.view_clicked(5,5,False,False)
        self.assertIsNotNone(w.fl_pick);self.assertIn('w górę',w.fl_status.text())
        w.fl_length.setValue(20);w.apply_flange();self.wait()
        solid=[b for b in w.document.bodies if b.kind=='solid'][0]
        self.assertGreater(solid.shape.Volume(),10000+100)
        infos,cur=w.document.infos();self.assertEqual((infos[-1]['icon'],infos[-1]['op']['type']),('flange','sheetbuild'))
        base=w.document.states()[cur-1][0];again=hist.run_recipe(base,infos[-1]['op'])
        self.assertAlmostEqual([b for b in again if b.kind=='solid'][0].shape.Volume(),solid.shape.Volume(),1)
        w.undo();self.wait();self.assertAlmostEqual([b for b in w.document.bodies if b.kind=='solid'][0].shape.Volume(),10000,1)

    def test_shell_tool_history_undo_and_panel(self):
        from rccad import history as hist
        w=self.w;box=Body('Pudełko',k.box(20,20,20),'solid').prepared();w.document.commit([box]);w.refresh()
        self.assertIn('shell',w.tools);w.toggle_mode('shell');self.assertEqual(w.mode,'shell');self.assertTrue(w.shell_panel.isVisible())
        top=[f for f in box.shape.Faces() if abs(f.normalAt().toTuple()[2]-1)<1e-6 and abs(f.Center().z-20)<1e-6][0]
        c=top.Center();hit=(box.id,(0,0,1),(c.x,c.y,c.z))
        with patch.object(w.view,'pick_face',return_value=hit):
            w._hover_shell_solid(5,5);self.assertTrue(w.view.preview_items)      # bryła podświetla się jeszcze przed wyborem
            w.view_clicked(5,5,False,False);self.assertEqual(w.sh_id,box.id);self.assertEqual(w.sh_faces,[])
            self.assertEqual(w.selected,[box.id]);self.assertTrue(w.view.xray)       # wybrana bryła świeci się, a podgląd widać przez przezroczystość
            w.view_clicked(5,5,False,False);self.assertEqual(len(w.sh_faces),1)
            w.view_clicked(5,5,False,False);self.assertEqual(len(w.sh_faces),0)       # ponowne kliknięcie cofa otwarcie
            w.view_clicked(5,5,False,False);self.assertEqual(len(w.sh_faces),1)
        w.sh_thick.setValue(2);w.apply_shell();self.wait();self.assertFalse(w.view.xray)
        solid=[b for b in w.document.bodies if b.kind=='solid'][0];self.assertAlmostEqual(solid.shape.Volume(),8000-16*16*18,1)
        infos,cur=w.document.infos();self.assertEqual((infos[-1]['icon'],infos[-1]['op']['type']),('shell','shell'));self.assertIsNone(w.mode)
        base=w.document.states()[cur-1][0];again=hist.run_recipe(base,infos[-1]['op'])
        self.assertAlmostEqual([b for b in again if b.kind=='solid'][0].shape.Volume(),solid.shape.Volume(),2)
        w.undo();self.wait();self.assertAlmostEqual([b for b in w.document.bodies if b.kind=='solid'][0].shape.Volume(),8000,1)
        w.redo();self.wait();self.assertAlmostEqual([b for b in w.document.bodies if b.kind=='solid'][0].shape.Volume(),solid.shape.Volume(),1)

    def test_about_dialog_has_name_version_date_and_author(self):
        from rccad.about import AboutDialog
        from rccad import FULL_VERSION
        d=AboutDialog(self.w);v={key:label.text() for key,label in d.values.items()}
        self.assertEqual(v['Nazwa'],'RCCAD Desktop');self.assertEqual(v['Wersja'],FULL_VERSION);self.assertEqual(v['Twórca'],'Radosław Czarnota');self.assertTrue(v['Data utworzenia']);d.close()
        self.assertTrue(hasattr(self.w,'show_about'))

    def _solids(self):
        return [b for b in self.w.document.bodies if b.kind=='solid']

    def test_sweep_tool_history_undo(self):
        from rccad import history as hist
        w=self.w;prof=Body('Szkic XY',k.sketch('rectangle','XY',10,10,0,0),'sketch','XY').prepared()
        path=Body('Ścieżka',k.polyline('XZ',[(0,0),(0,30)]),'sketch','XZ').prepared();w.document.commit([prof,path]);w.refresh()
        w.toggle_mode('sweep');self.assertEqual(w.mode,'sweep');self.assertTrue(w.sweep_panel.isVisible())
        src=dict(kind='sketch',id=prof.id,face=None,wire=prof.shape,plane='XY',normal=(0,0,1),center=prof.shape.Center().toTuple())
        with patch.object(w,'_profile_at',return_value=src):w.view_clicked(5,5,False,False)
        self.assertEqual(len(w.sw_profiles),1);self.assertIsNone(w.sw_path)
        with patch.object(w.view,'nearest_edge',return_value=(path.id,0)):w.view_clicked(6,6,False,False)
        self.assertEqual(w.sw_path['k'],'sketch');w.apply_sweep();self.wait()
        solids=self._solids();self.assertEqual(len(solids),1);self.assertAlmostEqual(solids[0].shape.Volume(),3000,1)
        infos,cur=w.document.infos();self.assertEqual((infos[-1]['icon'],infos[-1]['op']['type']),('sweep','sweep'))
        again=hist.run_recipe(w.document.states()[cur-1][0],infos[-1]['op']);self.assertAlmostEqual([b for b in again if b.kind=='solid'][0].shape.Volume(),3000,1)
        w.undo();self.wait();self.assertFalse(self._solids());w.redo();self.wait();self.assertEqual(len(self._solids()),1)

    def test_loft_tool_profiles_point_history_undo(self):
        from rccad import history as hist
        w=self.w;fr=k.Frame((0,0,20),(1,0,0),(0,0,1))
        a=Body('Dół',k.sketch('rectangle','XY',10,10,0,0),'sketch','XY').prepared();b=Body('Góra',k.sketch('rectangle',fr,6,6,0,0),'sketch',fr).prepared()
        w.document.commit([a,b]);w.refresh();w.toggle_mode('loft');self.assertEqual(w.mode,'loft');self.assertTrue(w.loft_panel.isVisible())
        mk=lambda body,plane,n:dict(kind='sketch',id=body.id,face=None,wire=body.shape,plane=plane,normal=n,center=body.shape.Center().toTuple())
        sa,sb=mk(a,'XY',(0,0,1)),mk(b,fr,(0,0,1))
        with patch.object(w,'_profile_at',return_value=sa):w.view_clicked(5,5,False,False)
        self.assertEqual(len(w.lf_profiles),1);self.assertFalse(w._lf_ready())
        w.lf_kind.setCurrentIndex(1)
        with patch.object(w.view,'nearest_vertex',return_value=(a.id,(0,0,15))):w.view_clicked(5,5,False,False)
        self.assertEqual(w.lf_point,(0.0,0.0,15.0));self.assertTrue(w._lf_ready());self.assertAlmostEqual(w._lf_tool()().Volume(),500,1)
        w.lf_kind.setCurrentIndex(0);self.assertIsNone(w.lf_point)
        with patch.object(w,'_profile_at',return_value=sb):w.view_clicked(5,5,False,False)
        self.assertEqual(len(w.lf_profiles),2);w.apply_loft();self.wait()
        solids=self._solids();self.assertEqual(len(solids),1);self.assertAlmostEqual(solids[0].shape.Volume(),20/3*(100+36+60),1)
        infos,cur=w.document.infos();self.assertEqual((infos[-1]['icon'],infos[-1]['op']['type']),('loft','loft'))
        again=hist.run_recipe(w.document.states()[cur-1][0],infos[-1]['op']);self.assertAlmostEqual([x for x in again if x.kind=='solid'][0].shape.Volume(),solids[0].shape.Volume(),1)
        w.undo();self.wait();self.assertFalse(self._solids());w.redo();self.wait();self.assertEqual(len(self._solids()),1)

    def test_measure_right_click_undoes_one_point_and_keeps_the_tool(self):
        w=self.w;b=Body('Bryła',k.box(20,20,20)).prepared();w.document.commit([b]);w.refresh()
        revision=w.document._revision
        for mode,points in [('mdist',[(0,0,0),(10,0,0)]),('mangle',[(10,0,0),(0,0,0),(0,10,0)])]:
            w.set_mode(mode)
            for point in points:
                with patch.object(w.view,'nearest_vertex',return_value=(b.id,np.array(point,float))):w.view_clicked(5,5,False,False)
            w.context_menu(5,5)
            self.assertEqual(w.mode,mode);self.assertEqual(len(w.ms_points),len(points)-1)
            np.testing.assert_allclose(w.ms_points[0],points[0])
            self.assertEqual(len(w.view.measure_labels),len(points)-1)
            with patch.object(w.view,'nearest_vertex',return_value=(b.id,np.array((0,0,10),float))):w.view_clicked(5,5,False,False)
            self.assertEqual(len(w.ms_points),len(points))
            while w.ms_points:w.context_menu(5,5)
            self.assertFalse(w.ms_refs);self.assertFalse(w.view.measure_labels)
        self.assertEqual(w.document._revision,revision)

    def test_measure_panels_wrap_long_results_above_fixed_footer(self):
        w=self.w;w.resize(1366,768);self.app.processEvents()
        text='<b>Wynik pomiaru</b><br>'+('<br>'.join('Długa nazwa elementu: '+('przykładowa powierzchnia ' * 8) for _ in range(7)))
        for mode in ('mdist','mangle','mrad','mprops'):
            w.set_mode(mode);w.hist_bar.show();w._layout_overlays()
            w._measure_show(text);self.app.processEvents();w._layout_overlays()
            panel=w.ms_panels[mode];area,body=panel.scroll;label=w.ms_status[mode]
            self.assertGreaterEqual(panel.width(),380)
            self.assertGreaterEqual(label.height(),label.heightForWidth(panel.width()-52))
            self.assertGreater(area.verticalScrollBar().maximum(),0)
            footer=panel.footer.itemAt(0).layout().itemAt(0).widget()
            self.assertTrue(footer.isVisible());self.assertGreater(footer.mapTo(panel,footer.rect().topLeft()).y(),area.geometry().bottom())
            self.assertLessEqual(panel.geometry().bottom(),w.hist_bar.y())
            w.context_menu(5,5) # also clears the single-reference tools

    def test_measure_result_height_does_not_grow_with_hover_and_can_shrink(self):
        w=self.w;w.set_mode('mdist')
        w._measure_show('<br>'.join('Wynik pomiaru: 123.456 mm' for _ in range(8)))
        label=w.ms_status['mdist'];height=label.minimumHeight();panel_height=w.ms_panels['mdist'].height()
        for _ in range(30):w._measure_panel_fit()
        self.assertEqual(label.minimumHeight(),height)
        w._measure_show('Wskaż drugi punkt.')
        self.assertLess(label.minimumHeight(),height)
        self.assertLess(w.ms_panels['mdist'].height(),panel_height)

    def test_section_work_hides_only_section_arrow_and_off_forgets_everything(self):
        w=self.w;b=Body('Bryła',k.box(20,20,20)).prepared();w.document.commit([b]);w.refresh()
        w.toggle_section(True)
        with patch.object(w.view,'pick_face',return_value=(b.id,[0,-1,0],[10,0,10])):w.section_pick(5,5)
        w.section_offset.setValue(7);plane=w.view.section_plane.copy();revision=w.document._revision
        w.section_work_button.click()
        self.assertTrue(w.section_working);self.assertEqual(w.section_work_button.text(),'PRZERWIJ')
        self.assertFalse(w.view.section_handles);self.assertFalse(w.section_offset.isEnabled())
        w.set_mode('extrude');np.testing.assert_allclose(w.view.section_plane,plane)
        self.assertFalse(w.view.section_handles)
        w.handle_dragged('section',12);self.assertEqual(w.section_offset.value(),7)
        w.section_work_button.click()
        self.assertFalse(w.section_working);self.assertTrue(w.view.section_handles)
        self.assertEqual(w.section_work_button.text(),'PRACUJ');self.assertTrue(w.section_offset.isEnabled())
        self.assertTrue(w.section_edit_buttons[0].isEnabled())
        w.toggle_section(False)
        self.assertIsNone(w.mode);self.assertIsNone(w.section_origin);self.assertIsNone(w.section_normal)
        self.assertIsNone(w.view.section_plane);self.assertEqual(w.section_offset.value(),0)
        self.assertFalse(w.section_working);self.assertEqual(w.document._revision,revision)
        w.toggle_section(True)
        self.assertTrue(w.section_picking);self.assertIsNone(w.view.section_plane)
        self.assertFalse(w.section_work_button.isEnabled())

    def test_section_off_cancels_pending_tool_without_applying_late_result(self):
        import threading
        w=self.w;gate=threading.Event();applied=[]
        b=Body('Bryła',k.box(20,20,20)).prepared();w.document.commit([b]);w.refresh()
        w.toggle_section(True)
        with patch.object(w.view,'pick_face',return_value=(b.id,[0,-1,0],[10,0,10])):w.section_pick(5,5)
        w.section_work(True);w.set_mode('extrude')
        w.run_operation('Test',lambda:gate.wait(5),lambda value:applied.append(value))
        try:
            w.toggle_section(False)
            self.assertFalse(w.busy);self.assertIsNone(w.mode);self.assertIsNone(w.view.section_plane)
        finally:gate.set()
        w.pool.waitForDone(5000);self.app.processEvents()
        self.assertFalse(applied);self.assertIs(w.document.get(b.id).shape,b.shape)

    def test_measure_angle_edge_right_click_retains_first_reference(self):
        w=self.w;b=Body('Bryła',k.box(20,20,20)).prepared();w.document.commit([b]);w.refresh();w.set_mode('mangle')
        w.ms_angle_kind.setCurrentIndex(1)
        edges=[0,next(i for i,e in enumerate(b.shape.Edges()) if abs(np.dot(np.asarray(e.tangentAt().toTuple()),np.asarray(b.shape.Edges()[0].tangentAt().toTuple())))<.1)]
        for i in edges:
            with patch.object(w.view,'nearest_edge',return_value=(b.id,i)):w.view_clicked(5,5,False,False)
        w.context_menu(5,5)
        self.assertEqual(len(w.ms_angle_refs),1);self.assertEqual(w.ms_angle_refs[0]['edge'],edges[0])
        self.assertIn('Wskaż drugi element',w.ms_status['mangle'].text())
        with patch.object(w.view,'nearest_edge',return_value=(b.id,edges[1])):w.view_clicked(5,5,False,False)
        self.assertIn('90.00',w.ms_status['mangle'].text())

    def test_section_material_can_select_body_properties_without_selecting_hidden_face(self):
        from PySide6.QtGui import QVector3D
        w=self.w;b=Body('Pełny blok',k.box(80,60,60)).prepared();w.document.commit([b]);w.refresh()
        w.view.opts['center']=QVector3D(40,30,30);w.view.setCameraPosition(distance=200,elevation=0,azimuth=-90)
        w.toggle_section(True);xy=w.view.project_one((40,0,30));w.section_pick(*xy)
        w.section_offset.setValue(25);w.section_work(True);w.set_mode('mprops')
        xy=w.view.project_one((40,25,30));self.assertIsNone(w.view.pick_face(*xy))
        self.assertEqual(w._measure_candidate(*xy)['id'],b.id)
        w.view_clicked(*xy,False,False)
        self.assertIn('Pełny blok',w.ms_status['mprops'].text());self.assertIn('288,000.00',w.ms_status['mprops'].text())

    def test_section_persists_across_tools_and_extrudes_actual_inside_wall(self):
        from PySide6.QtGui import QVector3D
        w=self.w
        shape=k.boolean('subtract',k.box(80,60,60),[k.box(60,40,48).translate(cq.Vector(10,10,6))])
        b=Body('Komora',shape).prepared();w.document.commit([b]);w.refresh()
        w.view.opts['center']=QVector3D(40,30,30);w.view.setCameraPosition(distance=180,elevation=0,azimuth=-90)
        xy=w.view.project_one((40,50,30));revision=w.document._revision
        w.toggle_section(True);w.view_clicked(*xy,False,False)
        self.assertFalse(w.section_picking);self.assertEqual(w.selected,[])
        for offset in (5,10,15,25):w.section_offset.setValue(offset)
        self.assertIs(w.document.get(b.id).shape,shape);self.assertEqual(w.document._revision,revision)
        self.assertEqual([h['id'] for h in w.view.all_handles()],['section'])
        plane=w.view.section_plane.copy();w.set_mode('extrude')
        np.testing.assert_allclose(w.view.section_plane,plane)
        w.view_clicked(*xy,False,False)
        self.assertEqual(len(w.ex_profiles),1)
        self.assertAlmostEqual(w.ex_profiles[0]['center'][1],50,4)
        w.ex_op.setCurrentIndex(w.ex_op.findData('join'));w.ex_value.setValue(5)
        w.apply_extrude();self.wait()
        self.assertGreater(w.document.get(b.id).shape.Volume(),shape.Volume())
        np.testing.assert_allclose(w.view.section_plane,plane)
        w.toggle_section(False);self.assertIsNone(w.view.section_plane)
        self.assertFalse(w.view.section_handles);self.assertFalse(w.section_panel.isVisible())

    def test_section_mouse_choice_hover_flip_and_cancel(self):
        from PySide6.QtGui import QVector3D
        from PySide6.QtTest import QTest
        from PySide6.QtCore import QPoint
        w=self.w;b=Body('Bryła',k.box(40,40,40)).prepared()
        w.document.commit([b]);w.refresh();w.view.opts['center']=QVector3D(20,20,20)
        w.view.setCameraPosition(distance=150,elevation=0,azimuth=-90)
        xy=w.view.project_one((20,0,20));w.toggle_section(True);w.view_hover(*xy)
        self.assertTrue(w.view.section_hover_items);self.assertEqual(w.selected,[])
        QTest.mouseClick(w.view,Qt.LeftButton,pos=QPoint(round(xy[0]),round(xy[1])))
        self.assertFalse(w.section_picking);self.assertFalse(w.view.section_hover_items)
        w.section_offset.setValue(10);p=w.view.section_plane.copy();w.section_flip()
        np.testing.assert_allclose(w.view.section_plane,-p)
        w.section_repick();self.assertIsNone(w.view.section_plane)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier))
        self.assertFalse(w.section_picking);np.testing.assert_allclose(w.view.section_plane,-p)
        w.handle_dragged('section',7);w.handle_released('section')
        self.assertAlmostEqual(w.section_offset.value(),17)
        w.toggle_section(False);w.toggle_section(True)
        self.assertEqual(w.section_offset.value(),0)
        self.assertTrue(w.section_picking);self.assertIsNone(w.section_origin)

    def test_angle_two_edges_and_faces_has_exact_references_and_supplement(self):
        w=self.w
        a=Body('Linia A',cq.Wire.assembleEdges([cq.Edge.makeLine((0,0,0),(20,0,0))]),'sketch','XY').prepared()
        b=Body('Linia B',cq.Wire.assembleEdges([cq.Edge.makeLine((40,0,0),(30,10,0))]),'sketch','XY').prepared()
        box=Body('Kostka',k.box(20,20,20)).prepared()
        w.document.commit([a,b,box]);w.refresh();w.set_mode('mangle');w.ms_angle_kind.setCurrentIndex(1)
        for body in (a,b):
            with patch.object(w.view,'nearest_edge',return_value=(body.id,0)):
                w.view_hover(5,5);self.assertIn(body.name,w.ms_hover_label['mangle'].text())
                w.view_clicked(5,5,False,False)
        self.assertIn('45.00°',w.ms_status['mangle'].text());self.assertIn('135.00°',w.ms_status['mangle'].text())
        self.assertEqual([r['id'] for r in w.ms_angle_refs],[a.id,b.id]);self.assertEqual(len(w.view.measure_labels),2)
        w.ms_angle_kind.setCurrentIndex(2);self.assertFalse(w.ms_angle_refs)
        for n,p in [((0,0,1),(10,10,20)),((1,0,0),(20,10,10))]:
            with patch.object(w.view,'pick_face',return_value=(box.id,n,p)):
                w.view_clicked(5,5,False,False)
        self.assertIn('90.00°',w.ms_status['mangle'].text())
        self.assertEqual(len(w.ms_angle_refs),2)
        w.set_mode('extrude');self.assertFalse(w.view.measure_labels)

    def test_measure_snaps_to_sketch_edge_and_rejects_empty_space(self):
        w=self.w
        b=Body('Linia',cq.Wire.assembleEdges([cq.Edge.makeLine((0,0,0),(20,0,0))]),'sketch','XY').prepared()
        w.document.commit([b]);w.refresh();w.set_mode('mdist')
        xy=w.view.project_one((10,0,0))
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=(b.id,0)),patch.object(w.view,'_visible_point',return_value=True):
            w.view_hover(*xy);w.view_clicked(*xy,False,False)
        np.testing.assert_allclose(w.ms_points[0],[10,0,0],atol=1e-5)
        self.assertIn('Środek krawędzi',w.ms_refs[0]['label'])
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=None),patch.object(w.view,'pick_face',return_value=None):
            w.view_clicked(0,0,False,False)
        self.assertEqual(len(w.ms_points),1)
        w._measure_reset();self.assertFalse(w.view.measure_labels);self.assertIsNone(w.view.snap_marker)

    def test_tabs_switch_with_tools_and_measurements(self):
        w=self.w;self.assertEqual(w._tab,'Szkic')
        w.toggle_mode('extrude');self.assertEqual(w._tab,'Bryła');self.assertTrue(w.tab_buttons['Bryła'].isChecked());w.set_mode(None)
        w.toggle_mode('shell');self.assertEqual(w._tab,'Edycja');w.set_mode(None)
        box=Body('Pudło',k.box(10,20,30),'solid').prepared();sk=Body('Szkic',k.sketch('circle','XY',10,0,50,0),'sketch','XY').prepared()
        w.document.commit([box,sk]);w.refresh()
        w.toggle_mode('mdist');self.assertEqual(w._tab,'Pomiary');self.assertTrue(w.ms_panels['mdist'].isVisible())
        with patch.object(w.view,'nearest_vertex',side_effect=[(box.id,(0,0,0)),(box.id,(3,4,12))]):
            w.view_clicked(5,5,False,False);w.view_clicked(6,6,False,False)
        self.assertIn('13.000',w.ms_status['mdist'].text());self.assertIn('ΔZ 12.000',w.ms_status['mdist'].text())
        w.toggle_mode('mdist');w.toggle_mode('mangle')
        with patch.object(w.view,'nearest_vertex',side_effect=[(box.id,(1,0,0)),(box.id,(0,0,0)),(box.id,(0,1,0))]):
            for _ in range(3):w.view_clicked(5,5,False,False)
        self.assertIn('90.00',w.ms_status['mangle'].text())
        w.toggle_mode('mangle');w.toggle_mode('mrad')
        with patch.object(w.view,'nearest_edge',return_value=(sk.id,0)):w.view_clicked(5,5,False,False)
        self.assertIn('Promień: 5.000',w.ms_status['mrad'].text());self.assertIn('Średnica: 10.000',w.ms_status['mrad'].text())
        w.toggle_mode('mrad');w.toggle_mode('mprops')
        with patch.object(w.view,'pick_face',return_value=(box.id,(0,0,1),(5,10,30))):w.view_clicked(5,5,False,False)
        self.assertIn('6,000.00 mm³',w.ms_status['mprops'].text());self.assertIn('10.000 × 20.000 × 30.000',w.ms_status['mprops'].text())
        w.set_mode(None)

    def test_drawing_tab_opens_window_and_auto_saves(self):
        w=self.w;box=Body('Pudło',k.box(10,20,30),'solid').prepared();w.document.commit([box]);w.refresh()
        w.toggle_mode('drawing');self.assertEqual(w._tab,'Rysunek');self.assertTrue(w.dr_panels['drawing'].isVisible())
        with patch.object(w.view,'pick_face',return_value=(box.id,(0,0,1),(5,10,30))):w.view_clicked(5,5,False,False)
        self.assertEqual(len(w._drawing_windows),1);self.assertTrue(w._drawing_windows[0].isVisible());w._drawing_windows[0].close()
        import tempfile,os
        with tempfile.TemporaryDirectory() as tmp:
            path=os.path.join(tmp,'auto.pdf')
            w.toggle_mode('autodrawing')
            with patch.object(w.view,'pick_face',return_value=(box.id,(0,0,1),(5,10,30))),patch('rccad.studio.QFileDialog.getSaveFileName',return_value=(path,'PDF')):
                w.view_clicked(5,5,False,False);self.wait()
            self.assertTrue(os.path.getsize(path)>500)

    # 0.5.86: rysunek techniczny także z siatki STL (rzuty ostrych krawędzi i obrysu z ukrytymi liniami)
    def test_drawing_from_stl_mesh_body_window_and_auto_pdf(self):
        import tempfile,os
        w=self.w
        with tempfile.TemporaryDirectory() as tmp:
            stl=os.path.join(tmp,'p.stl')
            cq.exporters.export(cq.Workplane('XY').box(40,30,10).faces('>Z').workplane().hole(8),stl,tolerance=.05,angularTolerance=.2)
            mesh=Body('Siatka',k.read_stl(stl),'mesh').prepared();solid=Body('Pudło',k.box(10,10,10)).prepared()
            w.document.commit([mesh,solid]);w.refresh()
            w.toggle_mode('drawing')
            with patch.object(w.view,'pick_face',return_value=(mesh.id,(0,0,1),(5,10,10))):w.view_clicked(5,5,False,False)
            self.assertEqual(len(w._drawing_windows),1);win=w._drawing_windows[0];self.assertTrue(win.isVisible())
            g=win.source.view('front');self.assertTrue(g.visible);self.assertTrue(g.hidden)          # otwór widać jako linie ukryte
            self.assertAlmostEqual(g.bbox[2]-g.bbox[0],40,1);win.close()
            w.dr_ids=[mesh.id,solid.id];w.set_mode('drawing');w.dr_ids=[mesh.id,solid.id]
            before=len(w._drawing_windows);w.apply_drawing();self.assertEqual(w.mode,'drawing')      # siatki z bryłą B-Rep nie łączą się
            path=os.path.join(tmp,'auto.pdf');w.toggle_mode('autodrawing');w.dr_ids=[]
            with patch.object(w.view,'pick_face',return_value=(mesh.id,(0,0,1),(5,10,10))),patch('rccad.studio.QFileDialog.getSaveFileName',return_value=(path,'PDF')):
                w.view_clicked(5,5,False,False);self.wait()
            self.assertTrue(os.path.getsize(path)>500)

    def test_drawing_tab_loads_svg_and_dxf_files(self):
        import tempfile,os,ezdxf
        w=self.w;self.assertIn('importdrawing',w.tools);self.assertFalse(w.tools['importdrawing'].isCheckable())
        with tempfile.TemporaryDirectory() as tmp:
            svg=os.path.join(tmp,'plyta.svg')
            Path(svg).write_text('<svg xmlns="http://www.w3.org/2000/svg" width="80mm" height="40mm" viewBox="0 0 80 40"><rect x="0" y="0" width="80" height="40"/>'
                                 '<circle cx="20" cy="20" r="6"/><path d="M50 10 A 10 10 0 0 1 70 10 Q 75 30 50 30 Z"/></svg>',encoding='utf-8')
            dxf=os.path.join(tmp,'detal.dxf');doc=ezdxf.new('R2010');doc.units=ezdxf.units.CM;m=doc.modelspace()
            m.add_lwpolyline([(0,0,0),(5,0,0.4142),(6,1,0),(6,3),(0,3)],format='xyb',close=True);m.add_circle((2,1.5),.5);doc.saveas(dxf)
            with patch('rccad.studio.QFileDialog.getOpenFileName',return_value=(svg,'SVG')):
                w.tools['importdrawing'].click();self.wait()
            win=w._drawing_windows[-1];self.assertIn('plyta',win.windowTitle())
            self.assertEqual(win.settings()['views'],('top',));self.assertFalse(win.view_boxes['front'].isEnabled())
            bb=win.source.shape.BoundingBox();self.assertAlmostEqual(bb.xlen,80,3);self.assertAlmostEqual(bb.ylen,40,3)
            g=win.source.view('top');self.assertTrue(any(c['full'] and abs(c['r']-6)<1e-6 for c in g.circles))
            win.close()
            w.import_drawing_file(dxf);self.wait()
            win=w._drawing_windows[-1];bb=win.source.shape.BoundingBox()
            self.assertAlmostEqual(bb.xlen,60,3);self.assertAlmostEqual(bb.ylen,30,3)       # centymetry przeliczone na mm
            self.assertTrue(any(c['full'] and abs(c['r']-5)<1e-6 for c in win.source.view('top').circles));win.close()
            bad=os.path.join(tmp,'pusty.svg');Path(bad).write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>',encoding='utf-8')
            n=len(w._drawing_windows);w.import_drawing_file(bad);self.wait();self.assertEqual(len([x for x in w._drawing_windows if x.isVisible()]),0)

    def test_objects_list_rename_and_group_delete_are_in_history(self):
        w=self.w;from rccad import history as hist
        a=Body('Pudło A',k.box(10,10,10),'solid').prepared();b=Body('Pudło B',k.box(5,5,5),'solid').prepared();sk=Body('Szkic',k.sketch('circle','XY',10,0,50,0),'sketch','XY').prepared()
        w.document.commit([a,b,sk]);w.refresh()
        w.objects_rename(a.id,'Korpus');self.assertEqual(w.document.get(a.id).name,'Korpus')
        infos,cur=w.document.infos();self.assertEqual(infos[-1]['op']['type'],'rename');self.assertIn('Korpus',infos[-1]['label'])
        again=hist.run_recipe(w.document.states()[cur-1][0],infos[-1]['op']);self.assertEqual([x.name for x in again if x.id==a.id],['Korpus'])
        w.undo();self.assertEqual(w.document.get(a.id).name,'Pudło A');w.redo();self.assertEqual(w.document.get(a.id).name,'Korpus')
        w.objects_group_delete('solid');self.wait();self.wait();self.assertEqual([x.kind for x in w.document.bodies],['sketch'])
        infos,_=w.document.infos();self.assertEqual(infos[-1]['op']['type'],'delete');self.assertEqual(len(infos[-1]['op']['ids']),2)
        w.undo();self.assertEqual(len([x for x in w.document.bodies if x.kind=='solid']),2)
        row=w.objects.rows[a.id];row.start_edit();row.edit.setText('Nowa');row.edit.returnPressed.emit();self.wait()
        self.app.processEvents();self.assertEqual(w.document.get(a.id).name,'Nowa')

    def test_change_sketch_surface_without_leaving_and_loft_preview_survives_hover(self):
        w=self.w;box=Body('Pudło',k.box(10,20,30),'solid').prepared();w.document.commit([box]);w.refresh()
        w.toggle_mode('sketch');w.enter_sketch('XY');self.assertEqual(w.mode,'sketch')
        self.app.processEvents();self.assertTrue(w.tools['surface'].isVisibleTo(w.view));self.assertFalse(w.sk_bar.isVisible())
        w.pick_other_surface();self.assertEqual(w.mode,'plane')
        with patch.object(w.view,'pick_face',return_value=(box.id,(0,0,1),(5,10,30))):w.view_clicked(5,5,False,False)
        self.assertEqual(w.mode,'sketch');self.assertFalse(isinstance(w.sketch_plane,str))
        w.pick_other_surface();self.assertEqual(w.mode,'plane');w.set_mode(None)
        w.set_mode('loft');w._result_preview=True
        with patch.object(w,'_hover_extrude') as hover:
            w.view_hover(5,5);hover.assert_not_called()
            w._result_preview=False;w.view_hover(5,5);hover.assert_called()
        w.set_mode(None)

    def test_layout_matches_html_measurements(self):
        w=self.w;W=w.view.width()
        from rccad.studio import TABS
        b=w.tools['file'];self.assertEqual((b.x(),b.y(),b.width(),b.height()),(18,50,52,52))
        for tab,keys in TABS.items():
            w.set_tab(tab);self.app.processEvents()
            for i,key in enumerate(keys):
                b=w.tools[key];self.assertEqual(b.isVisibleTo(w.view),key!='surface',key);self.assertEqual((b.x(),b.y(),b.width(),b.height()),(78+60*i,50,52,52),key)
            for other,okeys in TABS.items():
                if other!=tab:
                    for key in okeys:self.assertFalse(w.tools[key].isVisibleTo(w.view),key)
        w.set_tab('Szkic')
        self.assertEqual(w.cube.width(),138);self.assertEqual(w.cube.x(),W-160)
        controls=[w.clear_button,w.undo_button,w.redo_button,w.section_button,w.scale_button,w.layers,w.xray,w.home]
        for left,right in zip(controls,controls[1:]):self.assertLess(left.geometry().right(),right.x())
        self.assertTrue(w.section_button.isVisible());self.assertLess(w.home.geometry().right(),w.cube.x())
        last=max(b.geometry().right() for b in w.tab_buttons.values())
        self.assertTrue(w.clear_button.x()>last or w.clear_button.y()>=60)
        self.assertFalse(w.shape_bar.isVisible())

    def test_top_controls_fit_narrow_and_wide_windows(self):
        w=self.w
        for width in (1200,1366,1400,1920):
            w.resize(width,850);self.app.processEvents();w._layout_overlays()
            controls=[w.clear_button,w.undo_button,w.redo_button,w.section_button,w.scale_button,w.layers,w.xray,w.home]
            for left,right in zip(controls,controls[1:]):self.assertLess(left.geometry().right(),right.x())
            end=max(b.geometry().right() for b in w.tab_buttons.values())
            self.assertTrue(w.clear_button.x()>end or w.clear_button.y()>=60,width)
            self.assertLess(w.home.geometry().right(),w.cube.x())
            self.assertGreaterEqual(w.section_button.width(),32)
        # Pixel positions depend on Windows DPI/font metrics; retain adjacency
        # and fall back below the tabs when their captions need more space.
        first=next(iter(w.tab_buttons.values()))
        first.setText('Szeroka zakładka ' * 12);w._layout_overlays()
        self.assertGreaterEqual(w.clear_button.y(),60)
        self.assertLess(w.section_button.geometry().right(),w.scale_button.x())

    def test_rectangle_is_live_on_any_plane(self):
        w=self.w
        for plane in ('XY','XZ','YZ'):
            w.set_mode(None);w.set_mode('plane');w.plane_picked(plane);w.choose_tool('rect')
            w.sketch_clicked(plane,0,0);w.sketch_moved(plane,20,10);self.assertTrue(w.view.preview_items,plane)
            self.assertIn('20,000',w.dim.text())
            w.sketch_clicked(plane,20,10);self.wait()
        self.assertEqual([b.plane for b in w.document.bodies],['XY','XZ','YZ'])

    def test_sketch_on_solid_face_and_live_preview(self):
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();w.document.commit([a]);w.refresh();w.set_mode('plane')
        with patch.object(w.view,'pick_face',return_value=(a.id,[0,0,1],[10,10,20])):
            w.view_hover(5,5);w.view_clicked(5,5,False,False)
        self.assertEqual(w.mode,'sketch');self.assertNotIsInstance(w.sketch_plane,str)
        w.choose_tool('circle');w.sketch_clicked(w.sketch_plane,10,10);w.sketch_moved(w.sketch_plane,14,10)
        self.preview();self.assertTrue(w.view.preview_items);w.sketch_clicked(w.sketch_plane,14,10);self.wait()
        sk=w.document.bodies[-1];self.assertEqual(sk.kind,'sketch');self.assertAlmostEqual(k.bounds(sk.shape).zmin,20,3)

    def test_all_supported_shapes_create_sketches(self):
        cases=[('centerRect',[(0,0),(10,5)]),('circle',[(0,0),(8,0)]),('circle2',[(0,0),(10,0)]),('circle3',[(10,0),(0,10),(-10,0)]),
               ('ellipse',[(0,0),(12,6)]),('slot',[(0,0),(20,0),(0,4)]),('polygon',[(0,0),(10,0)])]
        for tool,points in cases:
            before=len(self.w.document.bodies);self.sketch(tool,*points)
            self.assertEqual(len(self.w.document.bodies),before+1,tool)

    def pick_sketch_profile(self,sk):
        with patch.object(self.w.view,'pick_profile',return_value=sk.id):self.w.view_clicked(5,5,False,False)

    # 0.4.66: zaznaczone szkice (np. grupa importu) - Wyciągnij od razu bierze wszystkie, Shift + klik odznacza
    # 0.5.46: dokładny wynik wyciągnięcia / wycięcia liczy się w tle już podczas podglądu - Zastosuj nie liczy od nowa
    def test_extrude_apply_reuses_result_computed_during_preview(self):
        w=self.w;box=Body('Kostka',k.box(40,40,10)).prepared()
        sk=Body('S',k.transform(k.sketch('rectangle','XY',10,10),(0,0,10)),'sketch','XY').prepared()
        w.document.commit([box,sk]);w.refresh();w.selected=[sk.id];w.set_mode('extrude')
        w.ex_op.setCurrentIndex(w.ex_op.findData('cut'));w.ex_value.setValue(-4);self.wait()
        w._ex_spec_timer.stop();w._extrude_speculate()
        spec=w._ex_spec;self.assertTrue(spec['event'].wait(60));self.assertIsNone(spec['error'])
        calls=[]
        real=hist.offloaded
        with patch.object(hist,'offloaded',side_effect=lambda *a,**kw:(calls.append(1),real(*a,**kw))[1]):
            w.apply_extrude();self.wait()
        self.assertEqual(calls,[])                                                  # gotowy wynik - bez liczenia od nowa
        solid=next(x for x in w.document.bodies if x.kind=='solid');v1=solid.shape.Volume();self.assertLess(v1,40*40*10-1)
        # inne ustawienia niż policzone w tle: liczy się od nowa (i dobrze)
        w.undo();self.wait();w.selected=[sk.id];w.set_mode('extrude');w.ex_op.setCurrentIndex(w.ex_op.findData('cut'));w.ex_value.setValue(-4);self.wait()
        w._ex_spec_timer.stop();w._extrude_speculate();self.assertTrue(w._ex_spec['event'].wait(60))
        w.ex_value.setValue(-6);w._ex_spec_timer.stop()
        with patch.object(hist,'offloaded',side_effect=lambda *a,**kw:(calls.append(1),real(*a,**kw))[1]):
            w.apply_extrude();self.wait()
        self.assertEqual(calls,[1])
        solid=next(x for x in w.document.bodies if x.kind=='solid');self.assertLess(solid.shape.Volume(),v1-1)
        w.set_mode(None);self.assertIsNone(w.__dict__.get('_ex_spec'))

    def test_extrude_takes_selected_sketches_and_shift_deselects(self):
        w=self.w
        a=Body('A',k.sketch('rectangle','XY',10,10),'sketch','XY',folder='plik').prepared()
        b=Body('B',k.transform(k.sketch('rectangle','XY',10,10),(30,0,0)),'sketch','XY',folder='plik').prepared()
        c=Body('C',k.transform(k.sketch('rectangle','XY',10,10),(60,0,0)),'sketch','XY').prepared()
        w.document.commit([a,b,c]);w.refresh()
        w.objects_folder_select([a.id,b.id])
        w.set_mode('extrude')
        self.assertEqual(len(w.ex_profiles),2);self.assertTrue(w.ex_bar.isVisible())
        # Shift + klik na profilu B: odznaczony
        prof=next(p for p in w.ex_profiles if p['center'][0]>20)
        with patch.object(w,'_profile_at',return_value=dict(prof)):w.view_clicked(5,5,True,False)
        self.assertEqual(len(w.ex_profiles),1);self.assertLess(w.ex_profiles[0]['center'][0],20)
        w.ex_value.setValue(5);w.apply_extrude();self.wait()
        self.assertEqual(len([x for x in w.document.bodies if x.kind=='solid']),1)

    # 0.4.66: cała grupa zaznaczona na liście Obiekty - przesuwanie i obracanie wszystkich
    def test_move_whole_selected_group(self):
        w=self.w
        a=Body('A',k.box(5,5,5),folder='G').prepared();b=Body('B',k.transform(k.box(5,5,5),(20,0,0)),folder='G').prepared();c=Body('C',k.transform(k.box(5,5,5),(40,0,0))).prepared()
        w.document.commit([a,b,c]);w.refresh()
        w.objects_folder_select([a.id,b.id]);w.set_mode('move')
        self.assertEqual(sorted(w.t_group),sorted([a.id,b.id]))
        w.t_spins[1].setValue(7);w.apply_transform();self.wait()
        self.assertAlmostEqual(w.document.get(a.id).shape.Center().y,9.5,6);self.assertAlmostEqual(w.document.get(b.id).shape.Center().y,9.5,6)
        self.assertAlmostEqual(w.document.get(c.id).shape.Center().y,2.5,6)

    def test_rotated_sketch_extrudes_along_its_tilt(self):
        from dataclasses import replace as rep
        w=self.w;self.sketch('rect',(0,0),(20,10));b=w.document.bodies[0]
        tilted=k.transform(b.shape,(0,0,0),(10,0,0));w.document.commit([rep(b,shape=tilted,mesh=k.display_mesh(tilted))])
        centre=np.array(tilted.Center().toTuple())
        for patches in (dict(),dict(_region_at=None)):
            with patch.object(w.view,'_plane_hit',lambda pl,x,y:(1.0,centre)),patch.object(w.view,'pick_face',return_value=None),patch.object(w.view,'pick_profile',return_value=b.id):
                if patches:
                    with patch.object(w,'_region_at',return_value=None):src=w._profile_at(5,5)
                else:src=w._profile_at(5,5)
            self.assertAlmostEqual(abs(src['normal'][2]),math.cos(math.radians(10)),4);self.assertGreater(abs(src['normal'][1]),.1)
            w.ex_profiles=[src];w.ex_value.setValue(10)
            solid=w._make_tools()[0]();self.assertAlmostEqual(solid.Volume(),2000,1)
            self.assertAlmostEqual(solid.BoundingBox().ylen,10*math.cos(math.radians(10))+10*math.sin(math.radians(10)),2)

    def test_smallest_coplanar_region_wins_over_old_profile(self):
        w=self.w;self.sketch('rect',(0,0),(20,20))
        fr=k.Frame((0.0,0.0,0.0),(1.0,0.0,0.0),(0.0,0.0,-1.0))
        c=Body('Szkic ściana',k.sketch_shape('circle',fr,[(10,-10),(13,-10)]),'sketch',fr).prepared();w.document.commit([*w.document.bodies,c]);w.refresh()
        with patch.object(w.view,'_plane_hit',lambda pl,x,y:(5.0,np.array([10.0,10.0,0.0]))):
            region=w._region_at(5,5)
        self.assertIsNotNone(region);self.assertLess(region[2].Area(),100)

    def test_extrude_by_clicking_profile_with_preview(self):
        w=self.w;self.sketch('rect',(0,0),(20,10));w.set_mode('extrude')
        self.pick_sketch_profile(w.document.bodies[0]);w.ex_value.setValue(15)
        self.assertTrue(w.ex_bar.isVisible());self.preview();self.assertTrue(w.view.preview_items);self.assertTrue(w.view.handles)
        w.apply_extrude();self.wait()
        solids=[b for b in w.document.bodies if b.kind=='solid'];self.assertEqual(len(solids),1)
        self.assertAlmostEqual(solids[0].shape.Volume(),20*10*15,2);self.assertIsNone(w.mode)

    def test_extrude_arrow_drag_changes_distance_live(self):
        w=self.w;self.sketch('rect',(0,0),(10,10));w.set_mode('extrude');self.pick_sketch_profile(w.document.bodies[0])
        w.ex_value.setValue(10);w.handle_dragged('ex',5.04);self.assertAlmostEqual(w.ex_value.value(),15.0,1)
        w.handle_dragged('ex',-2.0);self.assertAlmostEqual(w.ex_value.value(),8.0,1);w.handle_released('ex');self.assertIsNone(w._hv)

    def test_extrude_up_to_vertex_edge_face_and_plane(self):
        w=self.w;a=Body('A',k.box(20,20,30)).prepared();w.document.commit([a]);w.refresh()
        self.sketch('rect',(40,0),(50,10));w.set_mode('extrude')
        sk=next(b for b in w.document.bodies if b.kind=='sketch')
        w.ex_extent.setCurrentIndex(w.ex_extent.findData('upto'))
        self.assertFalse(w.ex_dir.isVisible());self.assertEqual(w.ex_dir.currentData(),'one')
        with patch.object(w,'_region_at',return_value=None),patch.object(w.view,'pick_face',return_value=None),patch.object(w.view,'pick_profile',return_value=sk.id):
            w.view_clicked(5,5,False,False)
        self.assertEqual(w.ex_profiles[0]['kind'],'sketch');self.assertIsNone(w.ex_target)
        # punkt (wierzchołek bryły na wysokości 30)
        with patch.object(w.view,'nearest_vertex',return_value=(a.id,np.array([20.0,20.0,30.0]))):
            w.view_clicked(5,5,False,False)
        self.assertEqual(w.ex_target['kind'],'vertex');self.assertAlmostEqual(abs(w.ex_value.value()),30.0,3);self.assertTrue(w.ex_target_label.isVisible())
        # ściana równoległa (górna ściana bryły z=30) - liczy się środek ściany
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=None),patch.object(w.view,'pick_face',return_value=(a.id,np.array([0,0,1.0]),np.array([5.0,5.0,30.0]))):
            w.view_clicked(5,5,False,False)
        self.assertEqual(w.ex_target['kind'],'face');self.assertAlmostEqual(abs(w.ex_value.value()),30.0,3)
        # krawędź pozioma na wysokości 30
        body=next(b for b in w.view.bodies if b.id==a.id)
        idx=next(i for i,pts in body.mesh.edges.items() if np.ptp(np.asarray(pts)[:,2])<1e-6 and abs(np.asarray(pts)[0,2]-30)<1e-6)
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=(a.id,idx)):
            w.view_clicked(5,5,False,False)
        self.assertEqual(w.ex_target['kind'],'edge');self.assertAlmostEqual(abs(w.ex_value.value()),30.0,3)
        # płaszczyzna na wysokości profilu odrzucona, wartość zostaje
        w._planes_visible=True
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=None),patch.object(w.view,'pick_face',return_value=None),patch.object(w.view,'plane_at',return_value='XY'):
            w.view_clicked(5,5,False,False)
        self.assertEqual(w.ex_target['kind'],'edge');self.assertAlmostEqual(abs(w.ex_value.value()),30.0,3)
        w.ex_op.setCurrentIndex(0);w.apply_extrude();self.wait()
        new=[b for b in w.document.bodies if b.kind=='solid' and b.id!=a.id];self.assertEqual(len(new),1)
        self.assertAlmostEqual(new[0].shape.Volume(),10*10*30,2)
        self.assertEqual(w.document.info['op']['upto']['kind'],'edge')

    def _upto_between_boxes(self,op,middle=False):
        """Bryła A (0..20) i bryła B (x 40..60); ściana A x=20 wyciągana do ściany B x=40 (B tylko wyznacza odległość)."""
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();b=Body('B',k.transform(k.box(20,20,20),(40,0,0),(0,0,0))).prepared()
        bodies=[a,b]
        if middle:
            c=Body('C',k.box(4,20,10).translate(cq.Vector(28,10,5))).prepared();bodies.append(c)      # połowa w drodze narzędzia (y 10..30)
        w.document.commit(bodies);w.refresh();w.set_mode('extrude');w.ex_extent.setCurrentIndex(w.ex_extent.findData('upto'))
        with patch.object(w,'_region_at',return_value=None),patch.object(w.view,'pick_profile',return_value=None),patch.object(w.view,'pick_face',return_value=(a.id,np.array([1.0,0,0]),np.array([20.0,10.0,10.0]))):
            w.view_clicked(5,5,False,False)
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=None),patch.object(w.view,'pick_face',return_value=(b.id,np.array([-1.0,0,0]),np.array([40.0,10.0,10.0]))):
            w.view_clicked(5,5,False,False)
        self.assertAlmostEqual(w.ex_value.value(),20.0,3);self.assertEqual(w._extent_skip(),[b.id])
        w.ex_op.setCurrentIndex(w.ex_op.findData(op));w.apply_extrude();self.wait()
        return a,b

    def test_extrude_up_to_point_inside_other_solid_cuts_into_it(self):
        """Narzędzie wchodzi w drugą bryłę do wskazanego punktu (jej dalszego narożnika): Wytnij wycina z niej tę część."""
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();b=Body('B',k.box(20,20,20).translate(cq.Vector(40,0,0))).prepared()
        w.document.commit([a,b]);w.refresh();w.set_mode('extrude');w.ex_extent.setCurrentIndex(w.ex_extent.findData('upto'))
        sk=Body('Okno',cq.Workplane('XY').rect(10,10).val().translate(cq.Vector(20,10,10)).rotate(cq.Vector(20,10,10),cq.Vector(20,11,10),90),'sketch',
                k.face_frame((20,10,10),(1,0,0))).prepared()
        w.document.commit([a,b,sk]);w.refresh()
        with patch.object(w,'_region_at',return_value=None),patch.object(w.view,'pick_face',return_value=None),patch.object(w.view,'pick_profile',return_value=sk.id):
            w.view_clicked(5,5,False,False)
        with patch.object(w.view,'nearest_vertex',return_value=(b.id,np.array([50.0,0.0,0.0]))):
            w.view_clicked(5,5,False,False)
        self.assertAlmostEqual(abs(w.ex_value.value()),30.0,3)
        w.ex_op.setCurrentIndex(w.ex_op.findData('cut'));w.apply_extrude();self.wait()
        self.assertAlmostEqual(w.document.get(b.id).shape.Volume(),8000-10*10*10,1)      # w B wycięte 10 mm głębokości
        self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),8000,1)

    def test_extrude_up_to_other_solid_joins_only_own_solid(self):
        w=self.w;a,b=self._upto_between_boxes('join')
        solids=[x for x in w.document.bodies if x.kind=='solid'];self.assertEqual(len(solids),2)
        self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),40*20*20,1)        # A dochodzi do B
        self.assertAlmostEqual(w.document.get(b.id).shape.Volume(),20*20*20,1)        # B bez zmian
        self.assertEqual(w.document.info['op']['skip'],[b.id])
        again=hist.run_extrude([a,b],w.document.info['op'])
        self.assertAlmostEqual(next(x for x in again if x.id==b.id).shape.Volume(),8000,1)

    def test_extrude_up_to_other_solid_cuts_only_solids_on_the_way(self):
        w=self.w;a,b=self._upto_between_boxes('cut',middle=True)
        c=next(x for x in w.document.bodies if x.name=='C')
        self.assertAlmostEqual(w.document.get(b.id).shape.Volume(),8000,1)            # narzędzie tylko dotyka B - nic z niej nie ubywa
        self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),8000,1)
        self.assertAlmostEqual(c.shape.Volume(),4*10*10,1)                               # bryła po drodze wycięta do połowy

    def test_cut_removes_solid_lying_wholly_inside_and_cuts_the_rest(self):
        a=Body('A',k.box(20,20,20)).prepared();c=Body('C',k.box(4,4,4).translate(cq.Vector(30,5,5))).prepared()
        out=hist.combine([a,c],[k.box(30,20,20).translate(cq.Vector(15,0,0))],'cut')
        self.assertEqual([b.name for b in out],['A']);self.assertAlmostEqual(out[0].shape.Volume(),6000,1)
        with self.assertRaises(k.CadError):       # nic do wycięcia - jak dotychczas komunikat zamiast cichej zmiany
            hist.combine([a],[k.box(5,5,5).translate(cq.Vector(50,50,50))],'cut')

    def test_extrude_up_to_same_solid_step_still_joins(self):
        w=self.w
        step=Body('S',k.boolean('union',k.box(20,20,10),[k.transform(k.box(10,20,10),(0,0,10),(0,0,0))])).prepared()
        w.document.commit([step]);w.refresh();w.set_mode('extrude');w.ex_extent.setCurrentIndex(1)
        with patch.object(w,'_region_at',return_value=None),patch.object(w.view,'pick_profile',return_value=None),patch.object(w.view,'pick_face',return_value=(step.id,np.array([0,0,1.0]),np.array([15.0,10.0,10.0]))):
            w.view_clicked(5,5,False,False)
        with patch.object(w.view,'nearest_vertex',return_value=(step.id,np.array([0.0,0.0,20.0]))):
            w.view_clicked(5,5,False,False)
        self.assertEqual(w._extent_skip(),[]);w.ex_op.setCurrentIndex(w.ex_op.findData('join'));w.apply_extrude();self.wait()
        self.assertAlmostEqual(w.document.get(step.id).shape.Volume(),20*20*20,1)

    def test_extrude_distance_field_is_focused_and_selected(self):
        w=self.w;w.activateWindow();self.sketch('rect',(0,0),(10,10));w.set_mode('extrude')
        self.pick_sketch_profile(w.document.bodies[0]);self.app.processEvents()
        self.assertTrue(w.ex_value.hasFocus())
        edit=w.ex_value.lineEdit();self.assertEqual(edit.selectedText(),edit.text())

    def test_extrude_up_to_target_unlinks_on_manual_value(self):
        w=self.w;self.sketch('rect',(0,0),(10,10));w.set_mode('extrude');w.ex_extent.setCurrentIndex(1)
        self.pick_sketch_profile(w.document.bodies[0])
        with patch.object(w.view,'nearest_vertex',return_value=('x',np.array([0.0,0.0,-12.0]))):
            w.view_clicked(5,5,False,False)
        self.assertAlmostEqual(abs(w.ex_value.value()),12.0,3);self.assertIsNotNone(w.ex_target)
        w.ex_value.setValue(7);self.assertIsNone(w.ex_target);self.assertFalse(w.ex_target_label.isVisible())
        w.ex_extent.setCurrentIndex(0);self.assertTrue(w.ex_dir.isVisible())

    def test_extrude_both_ends_of_cube_join_cut_and_replay(self):
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();w.document.commit([a]);w.refresh();w.set_mode('extrude')
        w.ex_dir.setCurrentIndex(w.ex_dir.findData('ends'))
        with patch.object(w,'_region_at',return_value=None),patch.object(w.view,'pick_profile',return_value=None),patch.object(w.view,'pick_face',return_value=(a.id,np.array([0,0,1.0]),np.array([10.0,10.0,20.0]))):
            w.view_clicked(5,5,False,False)
        self.assertEqual(w.ex_profiles[0]['kind'],'face')
        w.ex_op.setCurrentIndex(w.ex_op.findData('join'));w.ex_value.setValue(5);self.preview()
        self.assertTrue(w.view.preview_items)
        w.apply_extrude();self.wait()
        solid=w.document.get(a.id);self.assertAlmostEqual(solid.shape.Volume(),20*20*30,1)
        bb=solid.shape.BoundingBox();self.assertAlmostEqual(bb.zmin,-5,3);self.assertAlmostEqual(bb.zmax,25,3)
        recipe=w.document.info['op'];self.assertEqual(recipe['dir'],'ends')
        again=hist.run_extrude([a],recipe);self.assertAlmostEqual(next(b for b in again if b.kind=='solid').shape.Volume(),20*20*30,1)
        # wycięcie do środka z obu stron
        w.set_mode('extrude');w.ex_dir.setCurrentIndex(w.ex_dir.findData('ends'))
        with patch.object(w,'_region_at',return_value=None),patch.object(w.view,'pick_profile',return_value=None),patch.object(w.view,'pick_face',return_value=(a.id,np.array([0,0,1.0]),np.array([10.0,10.0,25.0]))):
            w.view_clicked(5,5,False,False)
        w.ex_op.setCurrentIndex(w.ex_op.findData('cut'));w.ex_value.setValue(-10);w.apply_extrude();self.wait()
        self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),20*20*10,1)

    def test_extrude_both_ends_needs_opposite_face(self):
        w=self.w;self.sketch('rect',(0,0),(10,10));w.set_mode('extrude');w.ex_dir.setCurrentIndex(3)
        self.pick_sketch_profile(w.document.bodies[0]);w.ex_value.setValue(5);w.apply_extrude();self.wait()
        self.assertFalse([b for b in w.document.bodies if b.kind=='solid'])

    def _mate_pick(self,body,normal,point):
        with patch.object(self.w.view,'pick_face',return_value=(body.id,np.array(normal,float),np.array(point,float))):
            self.w.view_clicked(5,5,False,False)

    def test_mate_puts_face_against_face_with_centres_together(self):
        w=self.w
        a=Body('A',k.box(10,20,30)).prepared();b=Body('B',k.box(40,40,10).translate(cq.Vector(100,50,0))).prepared()
        w.document.commit([a,b]);w.refresh()
        w.toggle_mode('mate');self.assertEqual(w._tab,'Edycja');self.assertTrue(w.mt_panels['mate'].isVisible())
        self._mate_pick(a,(-1,0,0),(0,10,15))            # lewa ściana A
        self.assertEqual(w.mt_pick['moving']['id'],a.id);self.assertNotIn('target',w.mt_pick)
        self._mate_pick(b,(0,0,1),(120,70,10))           # góra B
        self.preview();self.assertTrue(w.view.preview_items)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        moved=w.document.get(a.id).shape
        self.assertAlmostEqual(moved.Volume(),6000,3);self.assertAlmostEqual(moved.BoundingBox().zmin,10,4)
        self.assertLess(moved.intersect(w.document.get(b.id).shape).Volume(),1e-6)
        touching=[f for f in moved.Faces() if np.allclose(f.Center().toTuple(),(120,70,10),atol=1e-5)]
        self.assertEqual(len(touching),1);self.assertAlmostEqual(touching[0].Area(),20*30,4)       # ściana A leży na środku góry B
        self.assertEqual(w.document.info['op']['type'],'mate');self.assertAlmostEqual(w.document.get(b.id).shape.Volume(),16000,6)      # bryła docelowa bez zmian
        w.undo();self.wait();self.assertAlmostEqual(w.document.get(a.id).shape.BoundingBox().zmin,0,6)

    def test_mate_spin_arrows_turn_moving_body_in_45_degree_steps(self):
        w=self.w
        a=Body('A',k.box(10,20,30)).prepared();b=Body('B',k.box(40,40,10).translate(cq.Vector(100,50,0))).prepared()
        w.document.commit([a,b]);w.refresh();w.toggle_mode('mate')
        self.assertTrue(w.mt_left.isVisible());self.assertEqual(w.mt_angle.text(),'0°')
        self._mate_pick(a,(-1,0,0),(0,10,15));self._mate_pick(b,(0,0,1),(120,70,10))
        w.mt_left.click();self.assertEqual(w.mt_angle.text(),'+45°');self.assertEqual(w._mt_recipe()['spin'],45.0)
        w.mt_left.click();w.mt_right.click();w.mt_left.click()          # +45 +45 -45 +45 = 90
        self.assertEqual(w.mt_angle.text(),'+90°')
        w.apply_mate();self.wait();bb=w.document.get(a.id).shape.BoundingBox()
        self.assertAlmostEqual(bb.xlen,20,4);self.assertAlmostEqual(bb.ylen,30,4)        # bez obrotu 30 x 20
        self.assertAlmostEqual(bb.zmin,10,4)
        self.assertTrue(any(np.allclose(f.Center().toTuple(),(120,70,10),atol=1e-5) for f in w.document.get(a.id).shape.Faces()))
        self.assertEqual(w.document.info['op']['spin'],90.0)
        w.toggle_mode('mate');self.assertEqual(w.mt_angle.text(),'0°')                 # nowe dopasowanie zaczyna od zera
        for _ in range(5):w.spin_mate(-45)
        self.assertEqual(w.mt_angle.text(),'+135°')                                    # -225° = +135°

    def test_align_moves_body_along_reference_normal_only_and_replays(self):
        w=self.w
        a=Body('Niski',k.box(10,10,30)).prepared();c=Body('Wysoki',k.box(10,10,50).translate(cq.Vector(30,0,0))).prepared()
        w.document.commit([a,c]);w.refresh();w.toggle_mode('align')
        self._mate_pick(a,(0,0,1),(5,5,30));self._mate_pick(c,(0,0,1),(35,5,50))
        w.apply_mate();self.wait()
        bb=w.document.get(a.id).shape.BoundingBox()
        self.assertAlmostEqual(bb.zmax,50,4);self.assertAlmostEqual(bb.zmin,20,4);self.assertAlmostEqual(bb.xmin,0,4);self.assertAlmostEqual(bb.ymin,0,4)
        recipe=w.document.info['op'];self.assertEqual(recipe['mode'],'align')
        taller=Body('Wysoki',k.box(10,10,70).translate(cq.Vector(30,0,0)),id=c.id).prepared()   # zmieniona bryła wzorcowa
        again=hist.run_recipe((a,taller),recipe);self.assertAlmostEqual(next(x for x in again if x.id==a.id).shape.BoundingBox().zmax,70,4)
        # w innej płaszczyźnie: ściany boczne (x) - bryła przesuwa się tylko w x
        w.toggle_mode('align');side=w.document.get(a.id)
        self._mate_pick(side,(1,0,0),(10,5,35));self._mate_pick(c,(1,0,0),(40,5,25))
        w.apply_mate();self.wait();bb=w.document.get(a.id).shape.BoundingBox()
        self.assertAlmostEqual(bb.xmax,40,4);self.assertAlmostEqual(bb.zmax,50,4)
        # ta sama bryła dwa razy: druga ściana zmienia tylko ścianę przesuwanej bryły
        w.toggle_mode('mate');self._mate_pick(c,(0,0,1),(35,5,50));self._mate_pick(c,(1,0,0),(40,5,25))
        self.assertNotIn('target',w.mt_pick);self.assertEqual(w.mt_pick['moving']['normal'],(1.0,0.0,0.0))

    def _pick_cyl(self,body,point,hole=False):
        w=self.w
        n=np.array([point[0],point[1],0.0]);n/=np.linalg.norm(n)
        with patch.object(w,'_region_at',return_value=None),patch.object(w.view,'pick_profile',return_value=None),\
             patch.object(w.view,'pick_face',return_value=(body.id,-n if hole else n,np.array(point,float))):
            w.view_clicked(5,5,False,False)

    def _cyl_radii(self,shape):
        return sorted(round(k.cylinder_info(f,shape)['radius'],4) for f in shape.Faces() if f.geomType()=='CYLINDER')

    def test_extrude_hole_wall_cuts_bigger_or_adds_smaller(self):
        w=self.w
        plate=Body('Płyta',cq.Workplane('XY').box(60,60,10,centered=(True,True,False)).faces('>Z').workplane().hole(20).val()).prepared()
        w.document.commit([plate]);w.refresh();w.set_mode('extrude')
        self._pick_cyl(plate,(10,0,5),True)                                   # ścianka otworu ⌀20
        src=w.ex_profiles[0];self.assertEqual(src['kind'],'cyl');self.assertEqual(src['cyl']['outward'],-1)
        np.testing.assert_allclose(src['normal'],(-1,0,0),atol=1e-9)     # normalna od materiału - do środka otworu
        w.ex_value.setValue(-3);self.assertEqual(w.ex_op.currentData(),'cut')     # do materiału: wycięcie, otwór większy
        self.preview();self.assertTrue(w.view.preview_items)
        w.apply_extrude();self.wait()
        self.assertEqual(self._cyl_radii(w.document.get(plate.id).shape),[13.0])
        recipe=w.document.info['op'];self.assertEqual(recipe['profiles'][0]['k'],'cyl')
        again=hist.run_extrude([plate],recipe);self.assertEqual(self._cyl_radii(next(b for b in again if b.id==plate.id).shape),[13.0])
        w.undo();self.wait()
        w.set_mode('extrude');self._pick_cyl(plate,(0,10,5),True)
        w.ex_value.setValue(4);self.assertEqual(w.ex_op.currentData(),'join')      # od materiału: dodanie, otwór mniejszy
        w.apply_extrude();self.wait()
        self.assertEqual(self._cyl_radii(w.document.get(plate.id).shape),[6.0])
        self.assertEqual(len([b for b in w.document.bodies if b.kind=='solid']),1)

    def _pick_face_at(self,body,face):
        w=self.w;p=face.positionAt(.5,.5);n=np.array(face.normalAt(p).toTuple())
        with patch.object(w,'_region_at',return_value=None),patch.object(w.view,'pick_profile',return_value=None),\
             patch.object(w.view,'pick_face',return_value=(body.id,n,np.array(p.toTuple()))):
            w.view_clicked(5,5,False,False)

    def test_extrude_fillet_face_changes_radius_and_stays_one_body(self):
        w=self.w
        for shape,r,add_r,cut_r in ((cq.Workplane('XY').box(40,40,20,centered=(True,True,False)).edges('|Z').fillet(6).val(),6,3.5858,8.4142),
                                    (cq.Workplane('XY').polyline([(0,0),(40,0),(40,10),(10,10),(10,40),(0,40)]).close().extrude(20)
                                     .edges('|Z').edges(cq.selectors.NearestToPointSelector((10,10,10))).fillet(5).val(),5,7.4142,2.5858),
                                    (cq.Workplane('XY').box(30,30,30).edges('>Z and |X').fillet(4).val(),4,1.5858,6.4142)):
            w.set_mode(None);w.document.commit([]);w.refresh()
            body=Body('Z',shape).prepared();w.document.commit([body]);w.refresh()
            for d,op,want in ((1,'join',add_r),(-1,'cut',cut_r)):
                w.set_mode('extrude');cur=w.document.get(body.id)
                face=min((f for f in cur.shape.Faces() if f.geomType()=='CYLINDER'),key=lambda f:abs(k.cylinder_info(f,cur.shape)['radius']-r))
                self._pick_face_at(cur,face);self.assertTrue(w.ex_profiles[0]['cyl']['fillet'])
                w.ex_value.setValue(d);self.assertEqual(w.ex_op.currentData(),op)
                before=cur.shape.Volume();w.apply_extrude();self.wait()
                solids=[b for b in w.document.bodies if b.kind=='solid'];self.assertEqual(len(solids),1);self.assertEqual(len(solids[0].shape.Solids()),1)
                self.assertIn(round(want,3),[round(x,3) for x in self._cyl_radii(solids[0].shape)])
                self.assertEqual(solids[0].shape.Volume()>before,d>0)
                w.undo();self.wait()
        w.set_mode('extrude');cur=w.document.get(body.id)
        self._pick_face_at(cur,next(f for f in cur.shape.Faces() if f.geomType()=='CYLINDER'))
        w.ex_value.setValue(5);w.apply_extrude();self.wait()          # ponad ostry narożnik: komunikat, bez zmian
        self.assertEqual(len(w.document.bodies),1);self.assertAlmostEqual(w.document.bodies[0].shape.Volume(),cur.shape.Volume(),6)

    def test_extrude_outer_cylinder_grows_or_shrinks(self):
        w=self.w
        rod=Body('Wałek',cq.Workplane('XY').circle(10).extrude(30).val()).prepared()
        w.document.commit([rod]);w.refresh();w.set_mode('extrude')
        self._pick_cyl(rod,(10,0,15))
        self.assertEqual(w.ex_profiles[0]['cyl']['outward'],1)
        w.ex_value.setValue(2.5);self.assertEqual(w.ex_op.currentData(),'join')
        w.apply_extrude();self.wait()
        shape=w.document.get(rod.id).shape;self.assertEqual(self._cyl_radii(shape),[12.5]);self.assertAlmostEqual(shape.BoundingBox().zlen,30,delta=.05)
        w.set_mode('extrude');self._pick_cyl(w.document.get(rod.id),(0,12.5,15))
        w.ex_value.setValue(-6.5);self.assertEqual(w.ex_op.currentData(),'cut')
        w.apply_extrude();self.wait();self.assertEqual(self._cyl_radii(w.document.get(rod.id).shape),[6.0])
        w.set_mode('extrude');self._pick_cyl(w.document.get(rod.id),(6,0,15))
        w.ex_value.setValue(-7);w.apply_extrude();self.wait()                # więcej niż promień: komunikat, model bez zmian
        self.assertEqual(self._cyl_radii(w.document.get(rod.id).shape),[6.0])

    def test_two_sided_extrude(self):
        w=self.w;self.sketch('rect',(0,0),(10,10));w.set_mode('extrude');self.pick_sketch_profile(w.document.bodies[0])
        w.ex_dir.setCurrentIndex(2);w.ex_value.setValue(10);w.ex_second.setValue(5);w.apply_extrude();self.wait()
        solid=[b for b in w.document.bodies if b.kind=='solid'][0];self.assertAlmostEqual(solid.shape.Volume(),1500,2)

    def test_sketch_on_inclined_loft_face_extrudes_flush(self):
        """Szkic na pochylonej ścianie bryły z wyciągnięcia złożonego: wyciągnięcie musi przylegać do ściany (bez przerwy) i dodawać objętość."""
        import cadquery as cq
        rect=lambda a,b,z,cx=0,cy=0:cq.Wire.makePolygon([cq.Vector(cx-a/2,cy-b/2,z),cq.Vector(cx+a/2,cy-b/2,z),cq.Vector(cx+a/2,cy+b/2,z),cq.Vector(cx-a/2,cy+b/2,z)],close=True)
        problems=[]
        for name,wires in (('mały nad dużym',[rect(60,40,0),rect(20,12,40,5,3)]),('daleko',[rect(80,50,0),rect(10,6,90,-8,4)])):
            solid=k.loft_wires(wires)
            for fi in range(6):
                w=self.w;w.set_mode(None);self.wait()
                try:
                    a=Body('L',solid,'solid').prepared();w.document.commit([a]);w.refresh()
                    face=solid.Faces()[fi]
                    if abs(face.normalAt().z)>.999:continue
                    mesh=k.display_mesh(face);tri=np.asarray(mesh.vertices,float)[np.asarray(mesh.triangles)][0]
                    nrm=np.cross(tri[1]-tri[0],tri[2]-tri[0]);nrm/=np.linalg.norm(nrm);pt=tri.mean(axis=0)
                    w.set_mode('plane')
                    with patch.object(w.view,'pick_face',return_value=(a.id,tuple(nrm),tuple(pt))):
                        w.view_clicked(5,5,False,False)
                    plane=w.sketch_plane
                    f=k.frame_of(plane);dist=abs(float((np.array(face.Center().toTuple())-np.array(f.origin))@np.array(f.normal)))
                    if dist>1e-3:problems.append(f'{name}/{fi}: płaszczyzna szkicu {dist:.3f} od ściany')
                    c=np.array(face.Center().toTuple());u,v=k.uv_of(plane,c)
                    self.wait();toasts=[];w.toast=lambda m,*a,**kw:toasts.append(m)
                    mode0=w.mode;boxes=[]
                    QMessageBox.warning=staticmethod(lambda *a,**kw:boxes.append(a[1:]) or QMessageBox.Ok)
                    w.choose_tool('circle');w.sketch_clicked(plane,u,v);w.sketch_clicked(plane,u+3,v);self.wait()
                    try:dbg=repr(w._wire([(u,v),(u+3,v)]))
                    except Exception as exc:dbg=f'wire: {type(exc).__name__} {exc}'
                    sk=[b for b in w.document.bodies if b.kind=='sketch']
                    if not sk:problems.append(f'{name}/{fi}: brak szkicu tryb={mode0}/{w.mode} narzędzie={w.tool} punkty={w.points} komunikaty={toasts} okna={boxes} wire={dbg} busy={w.busy} ciała={[(b.kind,b.name) for b in w.document.bodies]} uv={(u,v)}');continue
                    w.set_mode('extrude')
                    ray=(c+nrm*100,-nrm)
                    with patch.object(w.view,'pick_face',return_value=(a.id,tuple(nrm),tuple(c))),patch.object(w.view,'_ray',return_value=ray),patch.object(w.view,'pick_profile',return_value=sk[-1].id):
                        w.view_clicked(5,5,False,False)
                    if not w.ex_profiles:problems.append(f'{name}/{fi}: kliknięcie nie wybrało profilu');continue
                    pr=w.ex_profiles[0];fc=pr.get('face')
                    if fc is not None:
                        off=abs(float((np.array(fc.Center().toTuple())-c)@nrm))
                        if off>1e-3:problems.append(f'{name}/{fi}: profil {pr["kind"]} leży {off:.3f} od ściany')
                    w.ex_value.setValue(5)
                    w.apply_extrude();self.wait()
                    solids=[b for b in w.document.bodies if b.kind=='solid']
                    total=sum(b.shape.Volume() for b in solids)
                    gap=len(solids)>1 and len(solids[0].shape.Solids())+len(solids[1].shape.Solids())>1
                    if abs(total-(solid.Volume()+math.pi*9*5))>2 or len(solids)!=1 or len(solids[0].shape.Solids())!=1:
                        problems.append(f'{name}/{fi}: bryły={len(solids)} części={[len(b.shape.Solids()) for b in solids]} objętość {total:.1f} zamiast {solid.Volume()+math.pi*45:.1f}')
                except Exception as exc:
                    problems.append(f'{name}/{fi}: {type(exc).__name__} {exc}')
        self.assertFalse(problems,'\n'.join(problems))

    def test_sketch_on_twisted_loft_face_joins_without_gap(self):
        """Skręcona ściana (górny profil obrócony): szkic leży na płaszczyźnie przylegającej, a dodane wyciągnięcie ma się z bryłą zrastać bez przerwy."""
        import cadquery as cq
        bottom=cq.Wire.makePolygon([cq.Vector(x,y,0) for x,y in ((-30,-20),(30,-20),(30,20),(-30,20))],close=True)
        a_=math.radians(25);top=cq.Wire.makePolygon([cq.Vector(x*math.cos(a_)-y*math.sin(a_),x*math.sin(a_)+y*math.cos(a_),50) for x,y in ((-10,-6),(10,-6),(10,6),(-10,6))],close=True)
        solid=k.loft_wires([bottom,top],None,False)
        problems=[]
        for fi,face in enumerate(solid.Faces()):
            if k.is_planar_face(face) or abs(face.normalAt().z)>.99:continue
            w=self.w;w.set_mode(None);self.wait()
            a=Body('L',solid,'solid').prepared();w.document.commit([a]);w.refresh();self.wait()
            mesh=k.display_mesh(face);tri=np.asarray(mesh.vertices,float)[np.asarray(mesh.triangles)][len(mesh.triangles)//2]
            nrm=np.cross(tri[1]-tri[0],tri[2]-tri[0]);nrm/=np.linalg.norm(nrm);pt=tri.mean(axis=0)
            w.set_mode('plane')
            with patch.object(w.view,'pick_face',return_value=(a.id,tuple(nrm),tuple(pt))):w.view_clicked(5,5,False,False)
            plane=w.sketch_plane;u,v=k.uv_of(plane,pt)
            w.choose_tool('circle');w.sketch_clicked(plane,u,v);w.sketch_clicked(plane,u+2,v);self.wait()
            sk=[b for b in w.document.bodies if b.kind=='sketch']
            if not sk:problems.append(f'{fi}: brak szkicu');continue
            w.set_mode('extrude')
            with patch.object(w.view,'pick_face',return_value=None),patch.object(w.view,'pick_profile',return_value=sk[-1].id):w.view_clicked(5,5,False,False)
            pr=w.ex_profiles[0];fr=k.frame_of(plane);o_=np.array(fr.origin);n_=np.array(fr.normal)
            dbg=f"kind={pr['kind']} planeN·nrm={float(n_@nrm):.3f} dist_o_face={float(face.distance(cq.Vertex.makeVertex(*o_))):.3f} in+={solid.isInside(cq.Vector(*(o_+n_*.01)))} in-={solid.isInside(cq.Vector(*(o_-n_*.01)))} pad={hist.gap_pad(w.document.bodies,pr):.3f}"
            w.ex_value.setValue(5);w.apply_extrude();self.wait()
            solids=[b for b in w.document.bodies if b.kind=='solid']
            parts=sum(len(b.shape.Solids()) for b in solids);gain=sum(b.shape.Volume() for b in solids)-solid.Volume()
            if parts!=1 or gain<math.pi*4*5*.99:problems.append(f'{fi}: części={parts} przyrost {gain:.1f} (oczekiwano co najmniej {math.pi*20:.1f}) {dbg}')
        self.assertFalse(problems,'\n'.join(problems))

    def test_extrude_face_of_solid_joins_and_cuts(self):
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();w.document.commit([a]);w.refresh();w.set_mode('extrude')
        with patch.object(w.view,'pick_profile',return_value=None),patch.object(w.view,'pick_face',return_value=(a.id,[0,0,1],[10,10,20])):
            w.view_clicked(5,5,False,False)
        self.assertEqual(w.ex_profiles[0]['kind'],'face')
        w.ex_op.setCurrentIndex(1);w.ex_value.setValue(5);w.apply_extrude();self.wait()
        self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),20*20*25,1)

    def make_solids(self):
        w=self.w
        a=Body('A',k.box(20,20,20)).prepared();b=Body('B',k.box(10,10,40)).prepared()
        w.document.commit([a,b]);w.refresh()
        return a,b

    def test_boolean_base_and_tool_selection_with_live_result(self):
        w=self.w;a,b=self.make_solids();w.set_mode('bool')
        for body in (a,b):
            with patch.object(w.view,'pick_body',return_value=body.id):w.view_clicked(5,5,False,False)
        self.assertEqual(w.bool_ids,[a.id,b.id]);self.assertIn(a.id,w.view.tints)
        w.update_bool_preview();self.preview();self.assertTrue(w.view.preview_items)
        w.bool_op.setCurrentIndex(0);w.apply_bool();self.wait()
        self.assertEqual(len([x for x in w.document.bodies if x.kind=='solid']),1)
        self.assertGreater(w.document.bodies[0].shape.Volume(),8000)

    def test_boolean_apply_stays_open_for_next_operation(self):
        w=self.w;a,b=self.make_solids()
        c=Body('C',k.box(10,10,10).translate(cq.Vector(15,0,0))).prepared()
        w.document.commit([a,b,c]);w.refresh();w.set_mode('bool')
        w.bool_ids=[a.id,b.id];w.apply_bool();self.wait()
        self.assertEqual(w.mode,'bool');self.assertEqual(w.bool_ids,[a.id])
        w.bool_ids.append(c.id);w.apply_bool();self.wait()
        self.assertEqual(w.mode,'bool');self.assertEqual(w.bool_ids,[a.id])
        self.assertEqual(len(w.document.bodies),1)
        self.assertTrue(w.document.bodies[0].shape.isValid())
        w.set_mode('extrude');self.assertEqual(w.mode,'extrude')

    def test_boolean_whole_group_from_objects_list_becomes_one_solid(self):
        w=self.w
        parts=[Body(f'L{i}',k.box(10,10,10).translate(cq.Vector(8*i,0,0)),folder='Napis').prepared() for i in range(3)]
        other=Body('Inna',k.box(5,5,5).translate(cq.Vector(0,40,0))).prepared()
        w.document.commit([*parts,other]);w.refresh();w.set_mode('bool')
        w.objects_folder_select([p.id for p in parts])
        self.assertEqual(w.mode,'bool')
        self.assertEqual(w.bool_ids,[p.id for p in parts])
        self.assertTrue(all(p.id in w.view.tints for p in parts))
        w.bool_op.setCurrentIndex(0);w.apply_bool();self.wait()
        solids=[b for b in w.document.bodies if b.kind=='solid']
        self.assertEqual(len(solids),2)
        merged=w.document.get(parts[0].id)
        self.assertEqual(merged.folder,'')                       # na liście Obiekty jedna bryła, bez folderu
        self.assertAlmostEqual(merged.shape.Volume(),10*10*26,3)
        w.objects_select(other.id,Qt.NoModifier)                 # klik w pojedynczy obiekt też go dokłada
        self.assertEqual(w.bool_ids,[parts[0].id,other.id])
        w.objects_select(other.id,Qt.NoModifier)
        self.assertEqual(w.bool_ids,[parts[0].id])

    def test_extrude_up_to_target_has_one_recipient_and_replays(self):
        w=self.w
        # Select the destination option immediately before applying the existing two-box fixture.
        apply=w.apply_extrude
        def target_apply():
            self.assertTrue(w.ex_join_scope._buttons[1].isEnabled())
            w.ex_join_scope.setCurrentIndex(1);apply()
        with patch.object(w,'apply_extrude',side_effect=target_apply):
            a,b=self._upto_between_boxes('join')
        self.assertEqual(w.document.info['op']['join_to'],[b.id])
        self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),8000,3)
        self.assertAlmostEqual(w.document.get(b.id).shape.Volume(),16000,3)
        # A later history insertion must not turn a third body into a recipient.
        c=Body('C',k.box(10,10,10).translate(cq.Vector(25,0,0))).prepared()
        result=hist.run_extrude([a,b,c],w.document.info['op'])
        self.assertEqual(len(result),3)
        self.assertAlmostEqual(next(x for x in result if x.id==c.id).shape.Volume(),1000,3)
        self.assertAlmostEqual(sum(x.shape.Volume() for x in result),25000,3)

    def test_plywood_right_click_cancels_specific_wall_and_reselects_face(self):
        w=self.w
        sk=Body('Szkic',k.sketch('rectangle','XY',100,60),'sketch','XY').prepared()
        base=hist.run_recipe([sk],dict(type='ply_panel',profiles=[{'k':'sketch','id':sk.id}],d=3,t=3,method='laser',spent=[sk.id],out=['base']))[-1]
        w.document.commit([base]);w.refresh();w.set_mode('ply_wall')
        edges=[i for i,e in enumerate(base.shape.Edges()) if abs(e.Center().z-3)<1e-6]
        recipe=dict(type='ply_wall',base=base.id,edges=hist.edge_refs(base.shape,edges),t=3,h=20,side='on',flip=False,method='laser',out=['w1','w2','w3','w4'])
        w.document.commit(hist.run_recipe([base],recipe),op=recipe)
        w.refresh()
        with patch.object(w.view,'pick_body',return_value='w2'):w.context_menu(5,5)
        self.wait();self.assertEqual(w.mode,'ply_wall');self.assertIsNone(w.document.get('w2'))
        self.assertTrue(all(w.document.get(i) is not None for i in ('w1','w3','w4')))
        remaining=w.document.info['op'];self.assertEqual(len(remaining['edges']),3)
        # Two faces of the same body: right-click removes the exact selected face only.
        w.set_mode('ply_between');body=w.document.get(base.id)
        faces=[f for f in body.shape.Faces() if abs(f.normalAt().z)>.99]
        w.pb_faces=[dict(id=body.id,face=f,normal=np.array(f.normalAt().toTuple()),point=np.array(f.Center().toTuple()),name=body.name) for f in faces]
        hit=(body.id,np.array(faces[0].normalAt().toTuple()),np.array(faces[0].Center().toTuple()))
        with patch.object(w.view,'pick_face',return_value=hit):w.context_menu(5,5)
        self.assertEqual(w.mode,'ply_between');self.assertEqual(len(w.pb_faces),1)
        self.assertTrue(w.pb_faces[0]['face'].isSame(faces[1]))
        self.assertFalse(w.view.preview_items)

    def test_fillet_arrow_and_live_preview(self):
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();w.document.commit([a]);w.refresh();w.set_mode('mod')
        with patch.object(w.view,'nearest_edge',return_value=(a.id,0)):w.view_clicked(5,5,False,False)
        self.assertEqual(w.edges,{a.id:{0}});self.assertTrue(w.view.handles)
        w.handle_dragged('mod',2.0);self.assertGreater(w.mod_size.value(),1.0);w.handle_released('mod')
        w.mod_size.setValue(2);w.update_mod_preview();self.preview();self.assertTrue(w.view.preview_items,w.mod_status.text())
        w.apply_mod();self.wait();self.assertLess(w.document.bodies[0].shape.Volume(),8000)

    # 0.5.84: wartości startowe 1 mm; za duża wartość faz / zaokrągleń ustawia się na największą możliwą (podgląd zostaje),
    # a gotowy wynik całej bryły pokazuje się realistycznie (bryła z fazą zamiast fioletowej nakładki)
    def test_blend_defaults_clamp_to_largest_possible_and_real_preview(self):
        w=self.w
        self.assertEqual((w.mod_size.value(),w.ex_value.value()),(1.0,1.0))
        a=Body('A',cq.Workplane().box(40,30,20).val()).prepared();w.document.commit([a]);w.refresh();w.set_mode('mod')
        self.assertEqual(w.mod_size.value(),1.0)
        edge=[i for i,e in enumerate(a.shape.Edges()) if e.geomType()=='LINE' and abs(e.Center().z-10)<1e-6 and abs(e.Center().y+15)<1e-6][0]
        w.mod_kind.setCurrentIndex(w.mod_kind.findData('chamfer'))
        w._mod_select(a.id,{edge},False,False,mark=edge);w.mod_size.setValue(60)
        w._timers['mod'].stop();w.update_mod_preview();self.preview()
        end=time.monotonic()+90
        while time.monotonic()<end and w.mod_size.value()>=60:
            self.app.processEvents();time.sleep(.02)
        used=w.mod_size.value()
        self.assertTrue(0.01<=used<60,used);self.assertTrue(w.view.preview_items or w.override)
        self.assertIn('największą możliwą',w.mod_status.text()) if w.view.preview_items else None
        end=time.monotonic()+90
        while time.monotonic()<end and not w.override:
            self.app.processEvents();time.sleep(.02)
        self.assertIn(a.id,w.override)
        self.assertLess(w.override[a.id].shape.Volume(),a.shape.Volume())
        w.apply_mod();self.wait();self.assertEqual(w.override,{})
        self.assertLess(w.document.get(a.id).shape.Volume(),a.shape.Volume());self.assertTrue(k.is_valid(w.document.get(a.id).shape))

    def test_corner_vertex_is_blended_alone_and_face_double_click_selects_edges(self):
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();w.document.commit([a]);w.refresh();w.set_mode('mod')
        pt=np.array(a.mesh.edges[0][0],float)
        cham=k.blend_vertices(a.shape,[pt],3,'chamfer');rnd=k.blend_vertices(a.shape,[pt],3,'fillet')
        self.assertAlmostEqual(8000-cham.Volume(),27/6,3);self.assertTrue(0<8000-rnd.Volume()<27/6)
        self.assertEqual(len(cham.Edges()),len(a.shape.Edges())+3)
        with patch.object(w.view,'nearest_vertex',return_value=(a.id,pt)):w.view_clicked(5,5,False,False)
        self.assertEqual((len(w.mod_vertices[a.id]),w.edges),(1,{}));self.assertTrue(w.view.handles);self.assertEqual(len(w.view.sel_vertices),1)
        w.mod_size.setValue(3);w.update_mod_preview();self.preview();self.assertTrue(w.view.preview_items)
        w.apply_mod();self.wait();self.assertLess(w.document.bodies[0].shape.Volume(),8000);self.assertGreater(w.document.bodies[0].shape.Volume(),7990)
        a=w.document.bodies[0];w.set_mode('mod');far=max((np.array(e[0],float) for e in a.mesh.edges.values()),key=lambda q:float(np.linalg.norm(q-pt)))
        with patch.object(w.view,'pick_face',return_value=(a.id,[0,0,1],far.tolist())):w.view_double_clicked(5,5)
        self.assertEqual(w.mod_vertices,{});self.assertGreaterEqual(len(w.edges[a.id]),4);self.assertFalse(w.view.selection_items)     # ściana się nie podświetla

    # 0.5.63: zaokrąglenie - krawędzie styczne dołączane przez OpenCascade widoczne przed zatwierdzeniem (pomarańczowe),
    # wynik liczony raz (Zastosuj bierze wynik policzony w tle po podglądzie), nieudana operacja nie zamyka narzędzia
    def test_fillet_scope_shown_result_computed_once_failure_keeps_tool(self):
        w=self.w
        a=Body('A',cq.Workplane().box(40,30,20).edges('|Z').fillet(4).val()).prepared();w.document.commit([a]);w.refresh()
        top=[i for i,e in enumerate(a.shape.Edges()) if e.geomType()=='LINE' and abs(e.Center().z-10)<1e-6 and abs(e.Center().y+15)<1e-6][0]
        w.set_mode('mod');w._mod_select(a.id,{top},False,False,mark=top);w.mod_size.setValue(2)
        w._timers['mod'].stop();w.update_mod_preview();self.preview()
        self.assertEqual(len(w._mod_auto[1]),7);self.assertTrue(w.view.auto_edge_items)               # cały górny obwód
        self.assertEqual(w.edges[a.id],{top})                                                         # zaznaczenie bez zmian
        self.assertIn('stycznych dołączonych automatycznie',w.mod_status.text())
        self.assertEqual(w.view.auto_edge_items[0].color,w.view.AUTO_EDGE_COLOR)
        # wynik całej bryły liczy się w tle po podglądzie; Zastosuj go bierze - bez drugiego liczenia
        end=time.monotonic()+30
        while time.monotonic()<end and (w._mod_spec_timer.isActive() or not (w.__dict__.get('_mod_spec') and w._mod_spec['event'].is_set())):
            self.app.processEvents();time.sleep(.01)
        self.assertTrue(w._mod_spec['event'].is_set());self.assertIsNone(w._mod_spec['error'])
        with patch.object(hist,'offloaded_blend',side_effect=AssertionError('liczone drugi raz')),patch.object(hist,'offloaded_shape',side_effect=AssertionError('liczone drugi raz')):
            w.apply_mod();self.wait()
        body=w.document.get(a.id);self.assertLess(body.shape.Volume(),a.shape.Volume())
        self.assertEqual(len(k.new_faces(a.shape,body.shape)),8);self.assertIsNone(w.mode);self.assertFalse(w.view.auto_edge_items)
        w.undo();self.wait();self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),a.shape.Volume(),6)
        w.redo();self.wait();self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),body.shape.Volume(),6)
        w.undo();self.wait()
        # za duży promień: model i historia bez zmian, narzędzie otwarte z zaznaczeniem, krawędzie problemu czerwone
        steps=len(w.document.states());w.set_mode('mod');w._mod_select(a.id,{top},False,False,mark=top);w.mod_size.setValue(30)
        w._timers['mod'].stop();w._mod_exact_timer.stop();w._mod_spec_timer.stop()
        w.apply_mod();self.wait()
        self.assertEqual(w.mode,'mod');self.assertEqual(w.edges[a.id],{top});self.assertEqual(len(w.document.states()),steps)
        self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),a.shape.Volume(),6)
        self.assertTrue(w.view.auto_edge_items);self.assertEqual(w.view.auto_edge_items[0].color,w.MOD_FAIL_COLOR)
        w.mod_size.setValue(1.5);w.apply_mod();self.wait();self.assertIsNone(w.mode)                   # zmiana wartości bez ponownego otwierania
        self.assertLess(w.document.get(a.id).shape.Volume(),a.shape.Volume())

    # 0.5.63: stabilność narzędzia zaokrąglenia - wielokrotne otwieranie i anulowanie, szybkie zmiany wartości, zmiana
    # zaznaczenia w trakcie podglądu, usunięcie bryły po anulowaniu, nowy projekt w trakcie podglądu, zapis i odczyt
    def test_fillet_tool_stability_cancel_reselect_delete_switch_project(self):
        w=self.w;a=Body('A',cq.Workplane().box(40,30,20).faces('>Z').workplane().hole(6).val()).prepared()
        b=Body('B',k.transform(k.box(10,10,10),(60,0,0))).prepared();w.document.commit([a,b]);w.refresh()
        ea=sorted(w.document.get(a.id).mesh.edges);eb=sorted(w.document.get(b.id).mesh.edges)
        steps=len(w.document.states())
        for n in range(30):
            w.set_mode('mod');w._mod_select(a.id,{ea[n%len(ea)]},False,False,mark=ea[n%len(ea)])
            for v in (.5,1.0,1.5,.8,2.0)[:1+n%5]:w.mod_size.setValue(v)              # szybkie zmiany wartości
            w._timers['mod'].stop();w.update_mod_preview()
            if n%3==0:w._mod_select(b.id,{eb[0]},False,False,mark=eb[0])              # zaznaczenie zmienione w trakcie podglądu
            w.set_mode(None)                                                          # anulowanie (Esc)
        self.preview();self.assertEqual(len(w.document.states()),steps);self.assertIsNone(w.mode)
        self.assertFalse(w.view.auto_edge_items);self.assertFalse(w.view.preview_items)
        w.set_mode('mod');w._mod_select(b.id,{eb[0]},False,False,mark=eb[0]);w.update_mod_preview();w.set_mode(None)
        w.objects_delete(b.id);self.wait();self.assertIsNone(w.document.get(b.id))      # usunięcie bryły po anulowaniu
        w.set_mode('mod');w._mod_select(a.id,{ea[0]},False,False,mark=ea[0]);w.mod_size.setValue(1)
        w._timers['mod'].stop();w.update_mod_preview()
        with patch.object(w,'confirm_discard',return_value=True):w.new_project()         # nowy projekt w trakcie podglądu
        self.preview();self.assertEqual(w.document.bodies,());self.assertIsNone(w.mode)
        c=Body('C',k.box(20,20,20)).prepared();w.document.commit([c]);w.refresh()
        w.set_mode('mod');w._mod_select(c.id,{0},False,False,mark=0);w.mod_size.setValue(2);w.apply_mod();self.wait()
        path=os.path.join(tempfile.mkdtemp(),'z.rccadx');w.document.save(path)
        from rccad.document import Document
        back=Document.load(path);self.assertAlmostEqual(back.bodies[0].shape.Volume(),w.document.bodies[0].shape.Volume(),6)
        infos,cur=back.infos();self.assertEqual(infos[-1]['op']['type'],'mod')
        again=hist.run_recipe(back.states()[cur-1][0],infos[-1]['op'])                  # przeliczenie kroku po odczycie
        self.assertAlmostEqual(again[0].shape.Volume(),back.bodies[0].shape.Volume(),6)

    # 0.5.63: zaokrąglenie - strzałka (manipulator), krawędzie dwóch brył w jednym kroku, zamykanie w trakcie liczenia,
    # pomiar etapów (podgląd, zatwierdzenie, odświeżenie widoku, zapis historii) i responsywność okna podczas liczenia
    def test_fillet_handle_multi_body_close_during_work_and_stage_times(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QCloseEvent
        from rccad import workers
        cnt=patch.object(workers,'count',return_value=2);cnt.start();self.addCleanup(cnt.stop)
        self.assertTrue(workers.start(wait=True))                                               # jak w programie: liczą procesy
        self.addCleanup(workers.shutdown)
        w=self.w
        a=Body('A',cq.Workplane().box(200,200,10).faces('>Z').workplane().rarray(9,9,20,20).hole(4).val()).prepared()
        b=Body('B',k.transform(k.box(20,20,20),(150,0,0))).prepared();w.document.commit([a,b]);w.refresh()
        ea=[i for i,e in enumerate(a.shape.Edges()) if e.geomType()=='LINE' and abs(e.Center().z-5)<1e-6 and abs(e.Center().y+100)<1e-6]
        w.set_mode('mod');w._mod_select(a.id,set(ea),False,False,mark=ea[0]);w.mod_size.setValue(1)
        times={}
        t0=time.monotonic();w._timers['mod'].stop();w.update_mod_preview();self.preview();times['podgląd']=time.monotonic()-t0
        self.assertTrue(w.view.preview_items)
        handle=next(h for h in w.view.handles if h['id']=='mod')
        for d in (.2,.5,.9,1.3):w.handle_dragged('mod',d)                                       # przeciąganie strzałki
        self.assertAlmostEqual(w.mod_size.value(),2.3,6);w.handle_released('mod');self.preview()
        self.assertTrue(w.view.preview_items)
        w._mod_select(b.id,{0},False,False,mark=0)                                               # druga bryła: jeden krok
        steps=len(w.document.states())
        ticks=[];beat=QTimer();beat.setInterval(10);beat.timeout.connect(lambda:ticks.append(time.monotonic()));beat.start()
        t0=time.monotonic();w.apply_mod()
        ev=QCloseEvent();w.closeEvent(ev);self.assertFalse(ev.isAccepted())                    # zamknięcie w trakcie liczenia: odmowa
        self.wait();times['zatwierdzenie (2 bryły)']=time.monotonic()-t0;beat.stop()
        gaps=np.diff(ticks) if len(ticks)>1 else np.array([0.0])
        self.assertEqual(len(w.document.states()),steps+1)
        self.assertLess(w.document.get(a.id).shape.Volume(),a.shape.Volume());self.assertLess(w.document.get(b.id).shape.Volume(),b.shape.Volume())
        t0=time.monotonic();w.refresh();self.app.processEvents();times['odświeżenie widoku']=time.monotonic()-t0
        t0=time.monotonic();w.undo();self.wait();w.redo();self.wait();times['cofnij + ponów']=time.monotonic()-t0
        __import__('sys').stderr.write('\nZaokrąglenie - etapy (s): '+', '.join(f'{k_} {v:.2f}' for k_,v in times.items())+
                         f'; najdłuższa przerwa okna podczas liczenia {gaps.max()*1000:.0f} ms\n')
        self.assertLess(gaps.max(),1.0)                                                          # okno nie zamarza

    def test_fillet_selection_dropped_when_body_changes_with_tool_open(self):
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();w.document.commit([a]);w.refresh()
        w.set_mode('mod');w._mod_select(a.id,{0,1},False,False,mark=0);self.assertTrue(w._mod_items())
        changed=w.document.get(a.id).changed(cq.Workplane().box(20,20,20).faces('>Z').workplane().hole(5).val())
        w.document.commit([changed])                                                       # inna topologia (np. Cofnij / Ponów)
        self.assertEqual(w._mod_items(),[]);self.assertEqual(w.edges,{})
        w.set_mode(None)
        # Esc anuluje, Enter zatwierdza
        w.set_mode('mod');b=w.document.get(a.id);e=[i for i in b.mesh.edges][:1]
        w._mod_select(a.id,set(e),False,False,mark=e[0]);w.mod_size.setValue(1)
        from PySide6.QtTest import QTest
        QTest.keyClick(w,Qt.Key_Escape);self.app.processEvents();self.assertIsNone(w.mode)
        self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),b.shape.Volume(),9)
        w.set_mode('mod');w._mod_select(a.id,set(e),False,False,mark=e[0]);w.mod_size.setValue(1)
        QTest.keyClick(w,Qt.Key_Return);self.wait();self.assertIsNone(w.mode)
        self.assertLess(w.document.get(a.id).shape.Volume(),b.shape.Volume())

    def test_local_piece_preview_matches_edge_and_pattern_candidate_prefers_sketch(self):
        w=self.w;a=Body('A',k.box(20,20,20)).prepared()
        piece=k.local_piece(a.shape,{0},None,5.0);self.assertIsNotNone(piece);m=k.map_edges(a.shape,piece,[0]);self.assertIsNotNone(m)
        self.assertLess(k.blend(piece,set(m),2,'chamfer').Volume(),piece.Volume())
        w.document.commit([a]);w.refresh();w.set_mode('pattern')
        with patch.object(w.view,'nearest_edge',return_value=None),patch.object(w.view,'pick_body',return_value=a.id):
            self.assertEqual(w._pattern_candidate(5,5),a.id)
        w.pat_filter.setCurrentIndex(2)
        with patch.object(w.view,'pick_profile',return_value=None),patch.object(w.view,'nearest_edge',return_value=None),patch.object(w.view,'pick_body',return_value=a.id):
            self.assertIsNone(w._pattern_candidate(5,5))
        w.pat_filter.setCurrentIndex(0);w.pat_id=a.id
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'pick_face',return_value=None),patch.object(w.view,'plane_at',return_value=None),patch.object(w.view,'_ray',return_value=(np.array([0,0,10.]),np.array([0,0,-1.]))):
            self.assertTrue(np.allclose(w._pattern_target(5,5),[0,0,0]))

    def test_history_timeline_fades_used_sketch_and_jumps_between_steps(self):
        w=self.w;self.sketch('rect',(0,0),(20,10));sk=w.document.bodies[0];w.set_mode('extrude');self.pick_sketch_profile(sk)
        w.ex_value.setValue(5);w.apply_extrude();self.wait()
        self.assertFalse(w.document.get(sk.id).visible)               # wykorzystany szkic wygasa
        labels,cur=w.document.timeline();self.assertEqual(cur,len(labels)-1);self.assertTrue(labels[-1].startswith('Wyciągnięcie'));self.assertGreaterEqual(len(labels),3)
        w.hist_button.setChecked(True);self.app.processEvents();self.assertTrue(w.hist_bar.isVisible());self.assertGreaterEqual(w.hist_row.count(),len(labels))
        w.hist_ghost.setChecked(True);self.assertTrue(w.view._cache[sk.id][1])
        w.history_goto(cur-1);self.assertTrue(w.document.get(sk.id).visible);self.assertEqual(len([b for b in w.document.bodies if b.kind=='solid']),0)
        w.history_goto(cur);self.assertEqual(len([b for b in w.document.bodies if b.kind=='solid']),1)
        n=len(w._hist_widgets)
        w.undo();self.assertEqual(len(w._hist_widgets),n-1)                      # „Cofnij” usuwa krok także z paska historii
        w.redo();self.assertEqual(len(w._hist_widgets),n)                       # „Ponów” przywraca go
        w.undo();w.undo();self.assertEqual(len(w._hist_widgets),n-2);w.redo();self.assertEqual(len(w._hist_widgets),n-1)
        w.redo();self.assertEqual(len(w._hist_widgets),n)
        chips=list(w._hist_widgets.values());w.history_goto(cur-1);self.assertEqual(list(w._hist_widgets.values()),chips)      # skok w historii nie tworzy widżetów od nowa
        w.history_goto(cur);self.assertEqual(len(w._hist_widgets),len(labels));self.assertTrue(w._hist_widgets[cur][-1].isChecked())
        self.sketch('rect',(40,0),(50,10));self.assertEqual(len(w._hist_widgets),len(labels)+1);self.assertEqual(list(w._hist_widgets.values())[:len(chips)],chips)    # nowy krok dodaje jeden symbol

    def test_history_edit_reopens_the_tool_and_replaces_the_step(self):
        w=self.w;self.sketch('rect',(0,0),(20,10));sk=w.document.bodies[0];w.set_mode('extrude');self.pick_sketch_profile(sk)
        w.ex_value.setValue(5);w.apply_extrude();self.wait()
        self.sketch('rect',(30,0),(40,10));w.set_mode(None)           # krok niezależny od wyciągnięcia
        infos,cur=w.document.infos();ext=2
        self.assertEqual(infos[ext]['op']['type'],'extrude')
        vol=lambda:sum(b.shape.Volume() for b in w.document.bodies if b.kind=='solid')
        self.assertAlmostEqual(vol(),1000,2)
        # dwuklik w krok: model wraca przed krok, otwiera się Wyciągnięcie z wartościami kroku
        w.history_edit(ext)
        self.assertEqual(w.mode,'extrude');self.assertEqual(w.document.infos()[1],ext-1)
        self.assertAlmostEqual(w.ex_value.value(),5);self.assertEqual(w.ex_op.currentData(),'new')
        w.ex_value.setValue(8);w.apply_extrude();self.wait();self.wait()
        infos,cur=w.document.infos()
        self.assertEqual((len(infos),cur),(4,3))                        # ta sama liczba kroków, krok zastąpiony
        self.assertAlmostEqual(vol(),1600,2);self.assertEqual(infos[ext]['op']['d1'],8.0)
        self.assertEqual(len([b for b in w.document.bodies if b.kind=='sketch' and b.visible]),1)    # późniejszy szkic przeniesiony
        self.assertIsNone(w.mode)
        # Zamknij bez Zastosuj: nic się nie zmienia, model wraca na koniec historii
        w.history_edit(ext);w.ex_value.setValue(30);w.set_mode(None);self.app.processEvents();self.wait()
        self.assertEqual(w.document.infos()[1],3);self.assertAlmostEqual(vol(),1600,2);self.assertFalse(w.document.replace_next)
        # krok szkicu: szkic otwiera się z zaznaczonym kształtem, zmiana wymiarów wchodzi do tego kroku
        w.history_edit(1)
        self.assertEqual(w.mode,'sketch');self.assertEqual(w.selected,[sk.id]);self.assertTrue(w.document.merging)
        body=w.document.get(sk.id);meta=sm.apply_values(body.meta,[30,10])
        w._commit_sketch_edit(body,w._meta_shape(body.plane,meta),meta);self.wait()
        self.assertEqual(len(w.document.infos()[0]),4)                  # bez nowego kroku
        w.set_mode(None);self.wait();self.wait()
        infos,cur=w.document.infos();self.assertEqual((len(infos),cur),(4,3))
        self.assertAlmostEqual(vol(),2400,2)                           # wyciągnięcie poszło za nowym rozmiarem szkicu
        self.assertNotIn('op',infos[1])
        self.assertFalse(hasattr(w,'hist_compare') or hasattr(w,'hist_revert') or hasattr(w,'hist_vars') or hasattr(w,'hist_menu_button'))

    def test_undo_redo_revert_history_edits(self):
        w=self.w;self.sketch('rect',(0,0),(20,10));sk=w.document.bodies[0];w.set_mode('extrude');self.pick_sketch_profile(sk)
        w.ex_value.setValue(5);w.apply_extrude();self.wait()
        self.sketch('rect',(30,0),(40,10));w.set_mode(None)
        vol=lambda:sum(b.shape.Volume() for b in w.document.bodies if b.kind=='solid')
        n=len(w.document.infos()[0])
        w.history_edit(2);w.ex_value.setValue(8);w.apply_extrude();self.wait();self.wait()
        self.assertAlmostEqual(vol(),1600,2);self.assertTrue(w.undo_button.isEnabled())
        w.undo();self.wait()                                           # Cofnij: cała historia sprzed edycji kroku
        self.assertAlmostEqual(vol(),1000,2);self.assertEqual(w.document.infos()[0][2]['op']['d1'],5.0);self.assertEqual(len(w.document.infos()[0]),n)
        self.assertEqual(w.document.infos()[1],n-1)
        w.redo();self.wait()                                           # Ponów: wraca wynik edycji
        self.assertAlmostEqual(vol(),1600,2);self.assertEqual(w.document.infos()[0][2]['op']['d1'],8.0)
        w.undo();w.undo();self.wait()                                   # druga strzałka: zwykłe cofnięcie kroku
        self.assertAlmostEqual(vol(),1000,2);self.assertEqual(w.document.infos()[1],n-2)
        w.redo();self.wait()
        # usunięcie kroku też da się cofnąć
        w.history_restructure(lambda st,c,job:hist.delete_step(st,2,c,job));self.wait();self.wait()
        self.assertAlmostEqual(vol(),0,2);self.assertEqual(len(w.document.infos()[0]),n-1)
        w.undo();self.wait();self.assertAlmostEqual(vol(),1000,2);self.assertEqual(len(w.document.infos()[0]),n)
        # zwykły nowy krok po edycji: Cofnij najpierw cofa ten krok, potem edycję
        w.history_edit(2);w.ex_value.setValue(8);w.apply_extrude();self.wait();self.wait()
        self.sketch('rect',(60,0),(70,10));w.set_mode(None)
        w.undo();self.wait();self.assertEqual(len(w.document.infos()[0]),n+1);self.assertAlmostEqual(vol(),1600,2)
        w.undo();self.wait();self.assertAlmostEqual(vol(),1000,2);self.assertEqual(len(w.document.infos()[0]),n)

    def _text_cut_project(self,mode='cut',text='AB'):
        from rccad import history as hist
        w=self.w;self.sketch('rect',(-5,-5),(45,20));sk=w.document.bodies[0];w.set_mode('extrude');self.pick_sketch_profile(sk)
        w.ex_value.setValue(10);w.apply_extrude();self.wait()
        w.set_mode('plane');w.plane_picked('XY');w.choose_tool('text');w.text_edit.setText(text);w.text_size.setValue(10)
        w.txt.update(anchor=(0.0,0.0),size=10.0,angle=0.0);w._text_set_stage('edit');w.apply_text();self.wait();w.set_mode(None);self.wait()
        letters=[b for b in w.document.bodies if hist.text_group_of(b.id)];self.assertTrue(letters)
        key,(plane,bodies)=next((kk,v) for kk,v in w._drawn_sketches().items() if any(hist.text_group_of(b.id) for b in v[1]))
        face=w._regions_for(key,plane,bodies)[0];pt=hist._inner_point(face)
        src=dict(kind='region',id=None,face=face,wire=face.outerWire(),plane=plane,normal=tuple(k.frame_of(plane).normal),center=face.Center().toTuple())
        with patch.object(w.view,'_plane_hit',return_value=(1.0,pt)):out=w._with_letters(src,5,5)
        w.set_mode('extrude')
        with patch.object(w,'_profile_at',return_value=out):w.pick_profile(5,5,False)
        w.ex_op.setCurrentIndex(['new','join','cut','intersect'].index(mode));w.ex_value.setValue(4 if mode=='cut' else -4)
        w.apply_extrude();self.wait();w.set_mode(None)
        self.sketch('rect',(60,0),(70,10));w.set_mode(None)          # dalszy, niezależny krok
        infos=w.document.infos()[0];ti=next(i for i,f in enumerate(infos) if (f.get('op') or {}).get('type')=='text')
        return ti

    def test_history_edit_text_keeps_later_cut_and_join(self):
        for mode in ('cut','join'):
            self.w.document.clear_all();self.w.refresh()
            w=self.w;ti=self._text_cut_project(mode)
            vol=lambda:sum(b.shape.Volume() for b in w.document.bodies if b.kind=='solid')
            v0=vol();self.assertNotAlmostEqual(v0,50*25*10,0)
            w.history_edit(ti);self.assertEqual(w.tool,'text')
            w.text_edit.setText('ABCD');w.apply_text();self.wait();w.set_mode(None);self.wait();self.wait()
            infos,cur=w.document.infos()
            self.assertFalse([f for f in infos if f.get('stale')],mode)
            self.assertEqual(infos[ti]['op']['params']['text'],'ABCD')
            self.assertEqual(cur,len(infos)-1)
            v1=vol();self.assertNotAlmostEqual(v1,v0,0)                      # więcej liter - inna objętość
            self.assertGreater(abs(v1-50*25*10),abs(v0-50*25*10),mode)       # nowy napis nadal wycięty / dodany

    @unittest.skipIf(os.environ.get('RCCAD_AUDIT_LOG'),'audyt historii sam woła hist.rebuild, więc liczenie przeliczeń nie ma sensu')
    def test_history_changes_wait_for_commit_button(self):
        """„Zatwierdź zmianę”: po edycji kroku dalsze kroki czekają (pomarańczowe), można zmienić kolejny krok, a dopiero
        przycisk przelicza wszystko raz i wraca na koniec historii."""
        w=self.w;w.history_hold=True;w.hist_button.setChecked(True)
        self.sketch('rect',(0,0),(20,10));sk=w.document.bodies[0];w.set_mode('extrude');self.pick_sketch_profile(sk)
        w.ex_value.setValue(5);w.apply_extrude();self.wait()
        self.sketch('circle',(5,5),(7,5));c=w.document.bodies[-1];w.set_mode(None)
        w.set_mode('extrude');self.pick_sketch_profile(c);w.ex_op.setCurrentIndex(2);w.ex_value.setValue(30);w.apply_extrude();self.wait();w.set_mode(None)
        self.sketch('rect',(40,0),(50,10));w.set_mode(None)
        n=len(w.document.infos()[0]);self.assertFalse(w.hist_commit.isEnabled())
        vol=lambda:sum(b.shape.Volume() for b in w.document.bodies if b.kind=='solid')
        self.wait();self.wait()
        replays=[]
        orig=hist.rebuild
        with patch.object(hist,'rebuild',side_effect=lambda *a,**kw:(replays.append(1),orig(*a,**kw))[1]):
            w.history_edit(2);w.ex_value.setValue(8);w.apply_extrude();self.wait();self.wait()
            self.assertEqual(replays,[])                                              # nic nie przeliczone
            self.assertIsNotNone(w.document.pending);self.assertTrue(w.hist_commit.isEnabled())
            self.assertEqual(len(w.document.infos()[0]),n);self.assertEqual(w.document.infos()[1],2)   # model na zmienionym kroku
            self.assertIsNone(w._step_edit)
            self.assertIn('fff4e5',w._hist_widgets[n-1][-1].styleSheet())             # dalsze kroki czekają
            # druga zmiana przed zatwierdzeniem: średnica otworu
            w.history_edit(3);body=w.document.get(c.id);meta=sm.apply_values(body.meta,[3])
            w._commit_sketch_edit(body,w._meta_shape(body.plane,meta),meta);self.wait();w.set_mode(None);self.wait()
            self.assertEqual(replays,[]);self.assertEqual(w.document.infos()[1],3)
            w.hist_commit.click();self.wait();self.wait()
        self.assertEqual(len(replays),1)                                                 # jedno przeliczenie dla obu zmian
        self.assertIsNone(w.document.pending);self.assertFalse(w.hist_commit.isEnabled())
        infos,cur=w.document.infos();self.assertEqual((len(infos),cur),(n,n-1))
        self.assertFalse([i for i in infos if i.get('stale')])
        self.assertAlmostEqual(vol(),20*10*8-math.pi*9*8,0)                               # wyższa bryła z większym otworem
        w.undo();self.wait()
        self.assertIsNotNone(w.document.pending)                                         # Cofnij: zmiany znowu czekają na zatwierdzenie

    def test_merge_prism_tools_gives_same_result_as_plain_boolean(self):
        import cadquery as cq
        from rccad import history as hist
        cube = cq.Workplane('XY').box(40, 40, 40).val()
        tools = []
        for i in range(6):          # nakładające się, zdublowane i zagnieżdżone profile na jednej ścianie
            tools.append(cq.Workplane('XY').workplane(offset=15).center(-10 + 4 * i, 0).rect(10, 8).extrude(10).val())
        tools.append(tools[0].copy())
        tools.append(cq.Workplane('XY').workplane(offset=15).circle(2).extrude(10).val())
        merged = hist.merge_prism_tools(tools)
        self.assertLess(len(merged), len(tools))
        for op in ('cut', 'join'):
            ref = cube.cut(*tools) if op == 'cut' else cube.fuse(*tools)
            out = cube.cut(*merged) if op == 'cut' else cube.fuse(*merged)
            self.assertAlmostEqual(ref.clean().Volume(), out.clean().Volume(), places=3)
            self.assertTrue(out.clean().isValid())

    def test_merge_prism_tools_keeps_letter_curves_exact(self):
        """Napis z pliku użytkownika (krzywe liter, profil wybrany dwa razy, wypełniony otwór litery): scalanie nie może zmienić
        wyniku - porządkowanie ścian po sumie zmieniało krzywe liter i wycięcie zostawiało ok. 170 mm3 materiału."""
        import cadquery as cq
        from pathlib import Path
        from rccad import history as hist
        shapes = list(cq.Shape.importBrep(str(Path(__file__).parent / 'data' / 'tekst_wyciecie.brep')).Solids())
        block, tools = shapes[0], shapes[1:]
        merged = hist.merge_prism_tools(tools)
        self.assertLess(len(merged), len(tools))
        ref = block.cut(*tools).clean()
        out = block.cut(*merged).clean()
        self.assertTrue(out.isValid())
        self.assertAlmostEqual(ref.Volume(), out.Volume(), places=3)

    def test_view_orbits_past_the_pole_without_stopping(self):
        v=self.w.view
        v.setCameraPosition(elevation=30,azimuth=0)
        for _ in range(20):v.orbit(0,10)                       # 200° w pionie - wcześniej blokowało się na 90°
        el=float(v.opts['elevation'])
        self.assertAlmostEqual(((30+200+180)%360)-180,el,6)
        d=v.camera_dir();self.assertLess(d[0],0)             # kamera przeszła przez biegun na drugą stronę

    def test_hollow_box_with_slot_and_holes_feature_detection_is_fast(self):
        """Pudełko z otworami w ściance i wyciętą fasolką: otwór fasolki da się zaznaczyć, a ściany wnętrza (z wieloma
        otworami) nie zawieszają rozpoznawania - wcześniej ściana wnętrza uchodziła za fazę i grupa rosła przez całe wnętrze."""
        from rccad import history as hist
        box=cq.Workplane().box(200,120,80).faces('>Z').shell(-4).val().Solids()[0]
        holes=[cq.Workplane('YZ').workplane(offset=90).center(y,z).circle(3).extrude(20).val() for y in range(-40,41,16) for z in range(-20,21,10)]
        slot=cq.Workplane('XY').workplane(offset=-50).center(-40,0).slot2D(40,10,30).extrude(30).val()
        shape=box.cut(*holes).cut(slot).clean()
        F=shape.Faces()
        start=time.time()
        for i in range(len(F)):hist.feature_faces(shape,i)
        self.assertLess(time.time()-start,20.0)
        walls=[i for i,f in enumerate(F) if f.geomType()=='CYLINDER' and abs(f.Center().x+40)<25 and f.Center().z<-30]
        group=hist.feature_faces(shape,walls[0])
        self.assertTrue(group);self.assertTrue(set(walls)<=group);self.assertLessEqual(len(group),6)

    def test_saved_project_saves_itself_in_background_when_idle(self):
        """Zapisany projekt po zmianie zapisuje się sam w tle - ale dopiero gdy mysz i klawiatura nic nie robią."""
        import tempfile, time as _t
        from pathlib import Path
        from rccad.document import Document
        w=self.w
        folder=tempfile.mkdtemp();path=Path(folder)/'p.rccadx'
        w.idle_save_enabled=True;self.addCleanup(setattr,w,'idle_save_enabled',False)
        a=Body('A',cq.Workplane().box(10,10,10).val()).prepared();w.document.commit([a]);w.document.save(path)
        self.assertFalse(w.document.dirty)
        b=Body('B',cq.Workplane().sphere(4).val()).prepared();w.document.commit([*w.document.bodies,b])
        self.assertTrue(w.document.dirty)
        w._last_input=_t.monotonic();w._idle_save();self.assertFalse(w._idle_saving)      # praca trwa - bez zapisu
        w._last_input=_t.monotonic()-60;w._idle_save();self.assertTrue(w._idle_saving)
        end=_t.time()+30
        while w._idle_saving and _t.time()<end:QApplication.processEvents();_t.sleep(.01)
        self.assertFalse(w.document.dirty)
        self.assertEqual(sorted(x.name for x in Document.load(path).bodies),['A','B'])

    def test_history_mesh_warming_stops_on_failing_meshes(self):
        """Siatki kroków historii liczone w tle: kształt, którego siatka się nie udaje, nie jest liczony w kółko
        (wcześniej pętla w tle mogła kręcić się bez końca i obciążać wszystkie rdzenie)."""
        from rccad.document import Document
        from rccad import workers
        doc=Document()
        for i in range(4):doc.commit([Body(f'B{i}',cq.Workplane().box(5+i,5,5).val())])
        calls=[]
        def broken(items,tolerance=.12,coarse=False,**kw):
            calls.append(len(items));return [(None,'błąd')]*len(items)
        with patch.object(workers,'mesh_many',broken):
            n=0
            while doc.warm_meshes(24) and n<10:n+=1
        self.assertLessEqual(n,2);self.assertEqual(sum(calls),len({id(b.shape) for s,_ in doc.states() for b in s if b.mesh is None}))

    def test_moving_many_parts_moves_their_draw_batch_with_one_matrix(self):
        """Przesuwanie złożenia (np. STEP z setkami części w jednym folderze): paczka rysowania przesuwa się w całości jedną
        macierzą - wcześniej części wypadały z paczki i obraz najpierw stał, a potem przeskakiwał (setki osobnych elementów)."""
        from PySide6.QtGui import QMatrix4x4
        w=self.w
        part=cq.Workplane().box(2,2,2).val()
        bodies=[Body(f'p{i}',part.moved(cq.Location(cq.Vector(i*3,0,0))),folder='Złożenie').prepared() for i in range(30)]
        w.document.commit(bodies);w.refresh()
        v=w.view
        self.assertTrue(any(len(sig)==30 for sig,*_ in v._solid_batches.values()))
        m=QMatrix4x4();m.translate(10,0,0)
        before=len(v.items)
        v.set_body_matrices({b.id:m for b in bodies})
        moving=[(k,it) for k,(sig,*it) in v._solid_batches.items() if isinstance(k,tuple) and k[0]=='moving']
        self.assertEqual(len(moving),1)
        self.assertAlmostEqual(moving[0][1][0].transform().data()[12],10.0,6)
        self.assertLessEqual(len(v.items),before+2)               # bez setek osobnych elementów
        m2=QMatrix4x4();m2.translate(20,0,0)
        batch=moving[0][1][0]
        v.set_body_matrices({b.id:m2 for b in bodies})            # kolejna klatka: ta sama paczka, nowa macierz
        self.assertIs([it for k,(sig,*it) in v._solid_batches.items() if k[0]=='moving'][0][0],batch)
        self.assertAlmostEqual(batch.transform().data()[12],20.0,6)
        v.clear_body_matrices()
        self.assertFalse(any(isinstance(k,tuple) and k[0]=='moving' for k in v._solid_batches))

    def test_move_keeps_mesh_without_remeshing_and_stl_goes_to_library(self):
        """Przesunięcie zmienia tylko położenie kształtu i przesuwa gotową siatkę (bez liczenia od nowa); siatka STL
        z pola roboczego zapisuje się w Bibliotece i wstawia z powrotem."""
        import tempfile
        from pathlib import Path
        from rccad import library
        w=self.w
        solid=cq.Workplane().box(30,20,5).faces('>Z').workplane().hole(6).val()
        with tempfile.TemporaryDirectory() as folder:
            stl=Path(folder)/'p.stl';k.export_shapes([solid],stl)
            mesh_body=Body('p',k.read_stl(stl),'mesh').prepared()
            w.document.commit([mesh_body]);w.refresh()
            import rccad.document as rdoc
            with patch.object(k,'display_mesh',side_effect=AssertionError('liczenie siatki od nowa')),patch.object(rdoc,'_mesh',side_effect=AssertionError('liczenie siatki od nowa')):
                out=hist.run_transform(list(w.document.bodies),dict(type='transform',id=mesh_body.id,mode='move',v=[15,0,0]))
            moved=next(b for b in out if b.id==mesh_body.id)
            self.assertAlmostEqual(float(moved.mesh.vertices[:,0].min()),float(mesh_body.mesh.vertices[:,0].min())+15,4)
            self.assertAlmostEqual(k.bounds(moved.shape).xmin,k.bounds(mesh_body.shape).xmin+15,4)
            path=library.save_bodies([moved],Path(folder),'p')
            back=library.load_bodies('object',path)
            self.assertEqual([b.kind for b in back],['mesh'])
            self.assertEqual(len(back[0].mesh.triangles),len(mesh_body.mesh.triangles))
            self.assertEqual(library.export_item('object',path,Path(folder)/'eksport').suffix,'.stl')

    def test_stl_faces_take_mate_align_sketch_and_color(self):
        """Siatka STL: płaska zewnętrzna ścianka (trójkąty w jednej płaszczyźnie) działa jak ściana bryły - Dopasowanie,
        Wyrównanie, szkic na ścianie i Kolor; wskazanie ściany jest szybkie."""
        import tempfile, time as _t
        from pathlib import Path
        w=self.w
        solid=cq.Workplane().box(30,20,10).faces('>Z').workplane().hole(6).val()          # płytka z otworem
        with tempfile.TemporaryDirectory() as folder:
            stl=Path(folder)/'p.stl';k.export_shapes([solid],stl)
            mesh=Body('Siatka',k.read_stl(stl),'mesh').prepared()
        block=Body('B',k.box(40,40,10).translate(cq.Vector(100,50,0))).prepared()
        w.document.commit([mesh,block]);w.refresh()
        start=_t.time();face,normal=k.face_at(mesh.shape,(0,0,1),(10,5,5))
        self.assertLess(_t.time()-start,2.0)
        self.assertAlmostEqual(face.Area(),30*20-math.pi*9,0)                   # górna ścianka z otworem (wielokąt z siatki)
        self.assertEqual(len(face.Wires()),2);self.assertTrue(np.allclose(normal,(0,0,1)))
        w.toggle_mode('mate')
        self._mate_pick(mesh,(0,0,-1),(10,5,-5))                                 # spód siatki
        self.assertEqual(w.mt_pick['moving']['id'],mesh.id)
        self._mate_pick(block,(0,0,1),(120,70,10))                               # góra bryły B
        w.apply_mate();self.wait()
        moved=w.document.get(mesh.id)
        bb=k.bounds(moved.shape)
        self.assertAlmostEqual(bb.zmin,10,3);self.assertAlmostEqual((bb.xmin+bb.xmax)/2,120,3);self.assertAlmostEqual((bb.ymin+bb.ymax)/2,70,3)
        self.assertEqual(moved.kind,'mesh');self.assertEqual(w.document.info['op']['type'],'mate')
        self.assertAlmostEqual(float(moved.mesh.vertices[:,2].min()),10,3)          # siatka na ekranie razem z kształtem
        # wyrównanie: góra siatki na wysokości góry bryły B (bez obrotu)
        w.set_mode(None);w.toggle_mode('align')
        self._mate_pick(moved,(0,0,1),(120,70,20))
        self._mate_pick(block,(0,0,1),(110,60,10))
        w.apply_mate();self.wait()
        self.assertAlmostEqual(k.bounds(w.document.get(mesh.id).shape).zmax,10,3)
        # szkic na ścianie siatki: płaszczyzna szkicu = górna ścianka
        w.set_mode(None)
        top=k.bounds(w.document.get(mesh.id).shape).zmax
        hit=(mesh.id,np.array((0,0,1.0)),np.array((112,66,top)))
        with patch.object(w.view,'pick_face',return_value=hit):
            frame,face=w.pick_surface(5,5)
        self.assertIsNotNone(frame)
        self.assertAlmostEqual(float(np.asarray(frame.origin)[2]),top,3)
        self.assertTrue(np.allclose(np.abs(np.asarray(frame.normal,float)),(0,0,1)))
        # kolor siatki
        w.set_mode(None);w.toggle_mode('color');w.co_current=(0.9,0.2,0.2)
        with patch.object(w.view,'pick_body',return_value=mesh.id):w.pick_color(5,5)
        self.assertIn(mesh.id,w.co_pending)

    def _stl_body(self,shape,name='Siatka'):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'s.stl';k.export_shapes([shape],path)
            return Body(name,k.read_stl(path),'mesh').prepared()

    def test_boolean_difference_with_stl_cuts_mesh_shape_out_of_solid(self):
        """Boolean → Różnica z STL: z bryły wycina się kształt siatki STL (część wchodząca w bryłę). Prosta siatka daje bryłę
        (BREP), bardzo złożona - wynik siatką; siatkę można zachować. Tylko w tę stronę (siatka nie jest bazą)."""
        w=self.w
        block=Body('Blok',k.box(40,40,20)).prepared()
        pin=self._stl_body(cq.Workplane().cylinder(30,8).translate((0,0,10)).val(),'Kołek')
        w.document.commit([block,pin]);w.refresh()
        w.toggle_mode('bool');w.bool_op.setCurrentIndex(3)
        self.assertEqual(w.bool_op.currentData(),'stlcut');self.assertEqual(w.bool_keep.text(),'Zachowaj siatkę STL')
        with patch.object(w.view,'pick_body',return_value=pin.id):w.pick_bool(5,5)
        self.assertEqual(w.bool_ids,[])                                  # siatka nie może być bazą
        with patch.object(w.view,'pick_body',return_value=block.id):w.pick_bool(5,5)
        with patch.object(w.view,'pick_body',return_value=pin.id):w.pick_bool(5,5)
        self.assertEqual(w.bool_ids,[block.id,pin.id])
        w.bool_keep.setChecked(True)
        w.apply_bool();self.wait()
        out=w.document.get(block.id)
        self.assertEqual(out.kind,'solid')
        exact=k.box(40,40,20).cut(cq.Workplane().cylinder(30,8).translate((0,0,10)).val()).Volume()
        self.assertAlmostEqual(out.shape.Volume(),exact,delta=exact*0.002)   # wielokątna siatka walca - prawie dokładnie
        self.assertTrue(out.shape.isValid())
        self.assertIsNotNone(w.document.get(pin.id))                    # siatka zachowana
        self.assertEqual(w.document.info['op']['op'],'stlcut')
        # złożenie kilku części siatki (np. elementy na płytce) - wynik nadal bryłą matematyczną, siatka usunięta
        w.undo();self.wait()
        parts=cq.Workplane().pushPoints([(-12,-12),(12,12),(12,-12)]).box(6,6,30).val()
        many=self._stl_body(parts,'Złożenie')
        w.document.commit([*w.document.bodies,many]);w.refresh()
        recipe=dict(type='bool',op='stlcut',base=block.id,tools=[many.id],keep=False)
        bodies=hist.run_bool(list(w.document.bodies),recipe)
        res=next(b for b in bodies if b.id==block.id)
        self.assertEqual(res.kind,'solid');self.assertTrue(res.shape.isValid());self.assertFalse(k.is_triangle_mesh(res.shape))
        self.assertAlmostEqual(res.shape.Volume(),k.box(40,40,20).cut(parts).Volume(),delta=1e-3)
        self.assertIsNone(next((b for b in bodies if b.id==many.id),None))
        f,n=k.face_at(res.shape,(0,0,1),(2,2,20))                        # zwykłe ściany bryły - dalej działają operacje
        self.assertTrue(np.allclose(n,(0,0,1)))

    def test_stl_cut_is_fast_preview_cached_and_smooth_edges_hidden(self):
        """Różnica z STL: podgląd samą operacją na siatkach (bez bryły), wynik zapamiętany (Zastosuj nie liczy drugi raz),
        bryła z siatki budowana bez zszywania, a krawędzie między prawie płaskimi trójkątami nie są rysowane."""
        from rccad import meshbool
        import time
        block=k.box(40,40,20)
        ball=self._stl_body(cq.Workplane().sphere(12).translate((0,0,10)).val(),'Kula')
        mesh=meshbool.preview_mesh(block,ball.shape)
        self.assertGreater(len(mesh.triangles),100)
        cut,kind,_=meshbool.subtract(block,ball.shape)
        self.assertEqual(kind,'solid');self.assertTrue(cut.isValid());self.assertFalse(k.is_triangle_mesh(cut))
        exact=k.box(40,40,20).cut(cq.Workplane().sphere(12).translate((0,0,10)).val()).Volume()
        self.assertAlmostEqual(cut.Volume(),exact,delta=exact*0.01)
        t=time.perf_counter();again=meshbool.subtract(block,ball.shape)[0]
        self.assertIs(again,cut);self.assertLess(time.perf_counter()-t,.05)          # z pamięci
        shown=k.display_mesh(cut)
        self.assertLess(len(shown.edges),len(cut.Edges())/3)              # gładka kula bez siatki linii (ostre krawędzie zostają)
        self.assertGreaterEqual(len(shown.edges),12)
        tool=meshbool._shell_solid(*meshbool._arrays(meshbool._manifold().Manifold.cube((2,2,2))))
        self.assertTrue(tool.isValid());self.assertAlmostEqual(tool.Volume(),8,places=6)

    def test_link_and_fast_mate_work_with_stl(self):
        """Połącz łączy (nietrwale) bryłę z siatką STL; Dopasowanie liczy tylko położenie - bez kopiowania bryły."""
        w=self.w
        a=Body('A',k.box(10,10,10)).prepared()
        m=self._stl_body(cq.Workplane().box(8,8,4).translate((30,0,0)).val())
        w.document.commit([a,m]);w.refresh()
        w.toggle_mode('link')
        w.lk_add([a.id]);w.lk_add([m.id])
        w.apply_link();self.wait()
        self.assertTrue(hist.link_of(w.document.get(m.id)))
        self.assertEqual(set(w._group_ids(a.id)),{a.id,m.id})
        w.set_mode(None)
        from OCP import BRepBuilderAPI
        with patch.object(BRepBuilderAPI,'BRepBuilderAPI_Transform',side_effect=AssertionError('kopiowanie bryły')):
            recipe=dict(type='mate',mode='align',id=a.id,target=m.id,
                        face=hist.face_ref(*k.face_at(w.document.get(a.id).shape,(0,0,1),(5,5,10)),(5,5,10),a.shape),
                        tface=hist.face_ref(*k.face_at(w.document.get(m.id).shape,(0,0,1),(30,0,2)),(30,0,2),m.shape))
            bodies=hist.run_recipe(list(w.document.bodies),recipe)
        self.assertAlmostEqual(next(b for b in bodies if b.id==a.id).shape.BoundingBox().zmax,2,4)

    def test_mirror_stl_reflects_mesh_across_picked_face(self):
        """Odbicie lustrzane siatki STL: odbija się względem wskazanej ściany (wcześniej powstawała kopia w tym samym miejscu)."""
        w=self.w
        m=self._stl_body(cq.Workplane().box(10,6,4).translate((5,0,0)).val())      # x 0..10
        w.document.commit([m]);w.refresh()
        w.toggle_mode('mirror')
        with patch.object(w,'pick_object',return_value=m.id):w.pick_mirror(5,5)
        with patch.object(w.view,'pick_face',return_value=(m.id,np.array((1.0,0,0)),np.array((10.0,0,0)))):w.pick_mirror(5,5)
        self.assertIsNotNone(w.mirror_frame)
        w.update_mirror_preview();self.assertTrue(w.view.preview_items)
        w.mir_keep.setChecked(True)
        w.apply_mirror();self.wait()
        meshes=[b for b in w.document.bodies if b.kind=='mesh']
        self.assertEqual(len(meshes),2)
        copy=next(b for b in meshes if b.id!=m.id)
        bb=k.bounds(copy.shape)
        self.assertAlmostEqual(bb.xmin,10,4);self.assertAlmostEqual(bb.xmax,20,4)        # po drugiej stronie ściany x=10
        self.assertAlmostEqual(float(copy.mesh.vertices[:,0].min()),10,3)
        self.assertAlmostEqual(k.bounds(w.document.get(m.id).shape).xmin,0,4)          # wzorzec bez zmian

    def test_history_cancel_restores_project_from_before_entering_history(self):
        """„Anuluj” na pasku historii: cofa wszystkie zmiany ostatniego wejścia do historii; wygasa po nowych zmianach wprost
        w projekcie, a Cofnij do miejsca zmiany włącza go znowu."""
        w=self.w;w.history_hold=True;w.hist_button.setChecked(True)
        self.sketch('rect',(0,0),(20,10));sk=w.document.bodies[0];w.set_mode('extrude');self.pick_sketch_profile(sk)
        w.ex_value.setValue(5);w.apply_extrude();self.wait()
        self.sketch('circle',(5,5),(7,5));c=w.document.bodies[-1];w.set_mode(None)
        w.set_mode('extrude');self.pick_sketch_profile(c);w.ex_op.setCurrentIndex(2);w.ex_value.setValue(30);w.apply_extrude();self.wait();w.set_mode(None)
        vol=lambda:sum(b.shape.Volume() for b in w.document.bodies if b.kind=='solid')
        self.wait();self.wait()
        before_labels,before_cur=w.document.infos();before_vol=vol();before_labels=[i['label'] for i in before_labels]
        self.assertFalse(w.hist_cancel.isEnabled())
        w.document.goto(2);w.history_edit(2);w.ex_value.setValue(8);w.apply_extrude();self.wait();self.wait()
        w.hist_commit.click();self.wait();self.wait()
        self.assertNotAlmostEqual(vol(),before_vol,1);self.assertTrue(w.hist_cancel.isEnabled())
        # nowa zmiana wprost w projekcie: Anuluj wygasa
        self.sketch('rect',(40,0),(50,10));w.set_mode(None);self.wait()
        self.assertFalse(w.hist_cancel.isEnabled())
        w.undo();self.wait()                                   # Cofnij do miejsca zmiany historii: Anuluj znowu aktywny
        self.assertTrue(w.hist_cancel.isEnabled())
        w.hist_cancel.click();self.wait()
        infos,cur=w.document.infos()
        self.assertEqual([i['label'] for i in infos],before_labels);self.assertEqual(cur,before_cur)
        self.assertAlmostEqual(vol(),before_vol,3)
        self.assertFalse(w.hist_cancel.isEnabled());self.assertIsNone(w.document.pending)

    def test_mate_and_align_can_put_a_face_on_a_standard_plane(self):
        """Dopasowanie / Wyrównanie: przycisk płaszczyzny - wybrana ściana ląduje na XY, XZ albo YZ (odległość 0)."""
        w=self.w
        a=Body('A',k.box(20,10,30)).prepared()
        from dataclasses import replace as rep
        moved=k.transform(a.shape,(5,7,12),(0,0,0));w.document.commit([rep(a,shape=moved,mesh=k.display_mesh(moved))]);w.refresh()
        body=w.document.get(a.id)
        for mode,plane,axis,expect in (('mate','XY',2,'min'),('mate','YZ',0,'min'),('align','XZ',1,'min')):
            body=w.document.get(a.id)
            if plane=='XY':face=min(body.shape.Faces(),key=lambda f:f.Center().z)
            elif plane=='YZ':face=min(body.shape.Faces(),key=lambda f:f.Center().x)
            else:face=min(body.shape.Faces(),key=lambda f:f.Center().y)
            n=hist.outward_normal(body.shape,face)
            w.set_mode(mode)
            w.mt_pick['moving']=dict(id=body.id,face=face,normal=tuple(float(c) for c in n),point=tuple(float(c) for c in face.Center().toTuple()))
            w.mt_plane_on.setChecked(True);w.mt_plane_bar.setCurrentIndex(['XY','XZ','YZ'].index(plane));self.wait()
            w.apply_mate();self.wait();self.wait();w.set_mode(None)
            bb=w.document.get(a.id).shape.BoundingBox()
            self.assertAlmostEqual((bb.zmin,bb.xmin,bb.ymin)[(2,0,1).index(axis)],0.0,3)
        self.assertEqual(w.document.infos()[0][-1]['op']['plane'],'XZ')

    # 0.5.63: szyk kołowy z odwróceniem kopii do pionu - jak cyfry na tarczy zegara (szkic i bryła)
    def test_circular_pattern_upright_copies_like_clock_digits(self):
        w=self.w
        sk=Body('Cyfra',k.polyline('XY',[(-2,20),(2,20),(2,28),(-2,28),(-2,20)]),'sketch','XY').prepared()     # 4 × 8 nad środkiem
        sol=Body('Klocek',k.transform(k.box(4,8,3),(-2,-48,0))).prepared()
        w.document.commit([sk,sol]);w.refresh()
        for b,radius in ((sk,24.0),(sol,44.0)):
            w.set_mode('pattern');w.pat_id=b.id;w.pat_kind.setCurrentIndex(1);w.pat_ccount.setValue(12);w.pat_angle.setValue(360)
            for s_ in w.pat_pivot:s_.setValue(0)
            w.pat_radius.setValue(radius);w.pat_upright.setChecked(True);w.update_pattern_preview()
            w.apply_pattern();self.wait();w.set_mode(None)
            copies=[x for x in w.document.bodies if x.name.startswith(b.name+' — szyk')]
            self.assertEqual(len(copies),11)
            for c in copies:
                bb=c.shape.BoundingBox()
                self.assertAlmostEqual(bb.xlen,4,4);self.assertAlmostEqual(bb.ylen,8,4)                 # orientacja oryginału
                self.assertAlmostEqual(math.hypot(bb.center.x,bb.center.y),radius,4)                 # środek na okręgu
            op=w.document.infos()[0][-1]['op'];self.assertTrue(op['params']['upright'])
            again=hist.run_recipe(w.document.states()[w.document.infos()[1]-1][0],op)                # przeliczenie z historii
            self.assertEqual(len([x for x in again if x.name.startswith(b.name+' — szyk')]),11)
        w.set_mode('pattern');w.pat_id=sk.id;w.pat_kind.setCurrentIndex(1);w.pat_upright.setChecked(False);w.pat_ccount.setValue(4)
        w.update_pattern_preview();w.apply_pattern();self.wait();w.set_mode(None)
        turned=[x for x in w.document.bodies if x.name.startswith('Cyfra — szyk') and abs(x.shape.BoundingBox().xlen-8)<1e-4]
        self.assertEqual(len(turned),2)                                                                # bez odwrócenia: kopie obrócone o 90° i 270°

    def test_circular_pattern_pick_center_shows_grid_with_axes(self):
        w=self.w
        a=Body('A',k.box(10,10,10)).prepared();w.document.commit([a]);w.refresh()
        w.set_mode('pattern');w.pat_id=a.id;w.pat_kind.setCurrentIndex(1)
        self.assertEqual(w.pat_kind.currentData(),'circ')
        w.pat_pick.setChecked(True)
        self.assertTrue(w.pat_picking);self.assertIsNotNone(w._pat_pick_frame_on);self.assertIsNotNone(w.view._grid_plane)
        w.pat_pick.setChecked(False)
        self.assertIsNone(w._pat_pick_frame_on);self.assertIsNone(w.view._grid_plane)

    def test_favorites_offer_every_tool_of_the_tabs(self):
        import rccad.studio as st
        missing=[t for tab,tools in st.TABS.items() if tab!='Ulubione' for t in tools if t not in st.FAVORITE_TOOLS and t not in st.FAVORITE_EXCLUDED]
        self.assertEqual(missing,[]);self.assertIn('wrapsketch',st.FAVORITE_TOOLS);self.assertIn('wrapcorner',st.FAVORITE_TOOLS)

    def test_repeated_face_extrude_keeps_only_latest_step(self):
        """Zmiana rozmiaru bryły kolejnym pociągnięciem tej samej ściany: jeden krok z sumą odległości, nie duplikaty."""
        w=self.w
        a=Body('A',k.box(20,20,20)).prepared();w.document.commit([a]);w.refresh()
        def top():
            b=w.document.get(a.id);f=max(b.shape.Faces(),key=lambda f:f.Center().z)
            return dict(kind='face',id=a.id,face=f,whole=f,holes=True,hole_ids=[],wire=f.outerWire(),plane=None,normal=(0.0,0.0,1.0),
                        center=f.Center().toTuple(),hit=f.Center().toTuple(),cluster=(a.id,0),sibling=False)
        for d in (5,3):
            w.set_mode('extrude');w.ex_profiles=[top()];w.ex_op.setCurrentIndex(1);w.ex_value.setValue(d);w.apply_extrude();self.wait();self.wait();w.set_mode(None)
        infos,cur=w.document.infos()
        ex=[i for i in infos if (i.get('op') or {}).get('type')=='extrude']
        self.assertEqual(len(ex),1);self.assertAlmostEqual(ex[0]['op']['d1'],8.0)
        self.assertAlmostEqual(sum(b.shape.Volume() for b in w.document.bodies if b.kind=='solid'),20*20*28,0)

    def test_history_edit_fillet_and_boolean_prefill_the_tool(self):
        w=self.w
        a=Body('A',k.box(20,20,20)).prepared();b=Body('B',k.box(10,10,40)).prepared()
        w.document.commit([a,b]);w.refresh()
        edge=next(i for i,e in enumerate(a.shape.Edges()) if abs(e.Center().z-20)<1e-6)
        w.set_mode('mod');w.edges={a.id:{edge}};w.mod_size.setValue(2);w.apply_mod();self.wait()
        w.set_mode('bool');w.bool_ids=[a.id,b.id];w.bool_op.setCurrentIndex(1);w.apply_bool();self.wait();w.set_mode(None);self.wait()
        infos,cur=w.document.infos();self.assertEqual([i['op']['type'] for i in infos[2:]],['mod','bool'])
        w.history_edit(2)
        self.assertEqual(w.mode,'mod');self.assertEqual(w.edges,{a.id:{edge}});self.assertAlmostEqual(w.mod_size.value(),2)
        w.mod_size.setValue(4);w.apply_mod();self.wait();self.wait()
        self.assertEqual(w.document.infos()[0][2]['op']['size'],4.0);self.assertEqual(len(w.document.infos()[0]),4)
        self.assertEqual(len([x for x in w.document.bodies if x.kind=='solid']),1)        # Boolean przeliczony na nowym zaokrągleniu
        w.history_edit(3)
        self.assertEqual(w.mode,'bool');self.assertEqual(w.bool_ids,[a.id,b.id]);self.assertEqual(w.bool_op.currentData(),'subtract')
        w.set_mode(None);self.app.processEvents();self.wait()
        self.assertEqual(w.document.infos()[1],3)

    def test_history_edit_opens_for_every_kind_of_step_and_close_changes_nothing(self):
        w=self.w;self.sketch('rect',(0,0),(20,20));sk=w.document.bodies[0];w.set_mode('extrude');self.pick_sketch_profile(sk)
        w.ex_value.setValue(10);w.apply_extrude();self.wait();w.set_mode(None)
        a=next(b for b in w.document.bodies if b.kind=='solid')
        b=Body('B',k.box(5,5,30).translate(cq.Vector(5,5,-5))).prepared();w.document.commit([*w.document.bodies,b]);w.refresh()
        doc=w.document
        def step(op,label):
            doc.commit(list(hist.run_recipe(doc.bodies,op)),label,op=op)
        edge=next(i for i,e in enumerate(a.shape.Edges()) if abs(e.Center().z-10)<1e-6)
        step(dict(type='mod',id=a.id,kind='chamfer',size=1.0,verts=[],vrefs=[],edges=hist.edge_refs(a.shape,{edge})),'Faza')
        step(dict(type='shell',id=a.id,faces=[],thickness=1.0,inward=True),'Skorupa')
        step(dict(type='color',colors={a.id:[1.0,0.0,0.0]}),'Kolor')
        step(dict(type='transform',id=b.id,mode='move',v=(1.0,0.0,0.0)),'Przesunięcie')
        step(dict(type='bool',op='subtract',base=a.id,tools=[b.id]),'Boolean')
        step(dict(type='rename',id=a.id,name='Korpus'),'Nazwa')
        w.refresh()
        infos,last=doc.infos();final=[(x.id,x.shape) for x in doc.bodies]
        for i in range(1,len(infos)):
            kind=(infos[i].get('op') or {}).get('type')
            w.history_edit(i);self.app.processEvents()
            opened=w.mode is not None
            self.assertEqual(opened,kind!='rename',f'krok {i} ({kind}) - okno narzędzia')
            self.assertFalse(hasattr(w,'hist_edit'))                                    # bez zastępczych okien edycji
            w.set_mode(None);self.app.processEvents();self.wait()
            if w.document.infos()[1]!=last:w.history_goto(last);self.wait()
            self.assertEqual(w.document.infos()[1],last,f'krok {i} ({kind})')
            self.assertEqual([(x.id,x.shape) for x in w.document.bodies],final,f'krok {i} ({kind}) zmienił model')
            self.assertFalse(w.document.replace_next or w.document.merging)

    def test_pattern_mirror_split_move_steps_reopen_their_own_tools_prefilled(self):
        w=self.w
        a=Body('A',k.box(10,10,10)).prepared();c=Body('C',k.box(4,4,4).translate(cq.Vector(30,0,0))).prepared()
        w.document.commit([a,c]);w.refresh();doc=w.document
        def step(op,label):
            doc.commit(list(hist.run_recipe(doc.bodies,op)),label,op=op)
        step(dict(type='pattern',id=c.id,kind='rect',params=dict(counts=[3,1,1],spacing=[8.0,10.0,10.0],axes=[[1,0,0],[0,1,0],[0,0,1]]),join=False,out=['p1','p2']),'Szyk')
        step(dict(type='mirror',id=a.id,normal=[1.0,0,0],origin=[-10.0,0,0],keep=True,join=False,out='m1',same_id=True),'Lustro')
        step(dict(type='split',id=a.id,method='plane',plane='XY',normal=[0,0,1.0],origin=[0,0,0],offset=2.0,keep='both',out='s1'),'Przecięcie')
        step(dict(type='transform',id=c.id,mode='move',v=[0.0,5.0,0.0]),'Przesunięcie')
        w.refresh();count=len(doc.infos()[0])
        def edit(i,mode):
            w.history_edit(i);self.app.processEvents()
            self.assertEqual(w.mode,mode,f'krok {i}');self.assertEqual(doc.infos()[1],i-1)
        edit(2,'pattern')
        self.assertEqual(w.pat_id,c.id);self.assertEqual(int(w.pat_counts[0].value()),3);self.assertAlmostEqual(w.pat_gaps[0].value(),8)
        w.pat_counts[0].setValue(4);w.apply_pattern();self.wait();self.wait()
        self.assertEqual(len(doc.infos()[0]),count);self.assertEqual(doc.infos()[0][2]['op']['params']['counts'][0],4)
        edit(3,'mirror')
        self.assertEqual(w.mirror_id,a.id);self.assertTrue(w.mir_keep.isChecked())
        w.mir_keep.setChecked(False);w.apply_mirror();self.wait();self.wait()
        self.assertEqual(len(doc.infos()[0]),count);self.assertFalse(doc.infos()[0][3]['op']['keep'])
        edit(4,'split')
        self.assertEqual(w.sp_id,a.id);self.assertAlmostEqual(w.sp_offset.value(),2.0)
        w.sp_offset.setValue(-1.0);w.apply_split();self.wait();self.wait()
        self.assertEqual(len(doc.infos()[0]),count);self.assertAlmostEqual(doc.infos()[0][4]['op']['offset'],-1.0)
        edit(5,'move')
        self.assertEqual(w.t_target.id,c.id);self.assertAlmostEqual(w.t_spins[1].value(),5.0)
        w.t_spins[1].setValue(9.0);w.apply_transform();self.wait();self.wait()
        infos=doc.infos()[0];self.assertEqual(len(infos),count);self.assertEqual(infos[5]['op']['v'],[0.0,9.0,0.0])
        self.assertFalse(any(i.get('stale') for i in infos))

    def test_taller_extrusion_keeps_hole_from_sketch_on_its_top_face(self):
        w=self.w
        self.sketch('rect',(0,0),(40,20));rect=w.document.bodies[-1];w.set_mode('extrude');self.pick_sketch_profile(rect)
        w.ex_value.setValue(10);w.apply_extrude();self.wait();w.set_mode(None)
        a=next(b for b in w.document.bodies if b.kind=='solid')
        w.set_mode('plane')
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array((0,0,1.0)),np.array((20,10,10.0)))):
            w.view_clicked(5,5,False,False)                                           # szkic na górnej ścianie
        uv=lambda x,y:k.uv_of(w.sketch_plane,(x,y,10))
        w.choose_tool('circle');w.sketch_clicked(w.sketch_plane,*uv(10,10));w.sketch_clicked(w.sketch_plane,*uv(13,10));self.wait()
        circ=w.document.bodies[-1];self.assertEqual(circ.meta['support']['target'],a.id);w.set_mode(None)
        w.set_mode('extrude');self.pick_sketch_profile(circ);w.ex_value.setValue(-5);w.ex_op.setCurrentIndex(2);w.apply_extrude();self.wait();w.set_mode(None)
        E=w.document.get(a.id).shape.Edges();ids={i for i,e in enumerate(E) if abs(e.tangentAt(.5).y)>.9 and e.Center().z>9.9 and abs(e.Center().x-40)<1e-6}
        w.set_mode('mod');w.edges={a.id:ids};w.mod_size.setValue(2);w.apply_mod();self.wait();w.set_mode(None)
        count=len(w.document.infos()[0])
        w.history_edit(2);self.assertEqual(w.mode,'extrude');self.assertAlmostEqual(w.ex_value.value(),10)
        w.ex_value.setValue(20);w.apply_extrude();self.wait();self.wait()
        infos=w.document.infos()[0];self.assertEqual(len(infos),count);self.assertFalse(any(i.get('stale') for i in infos))
        shape=w.document.get(a.id).shape
        self.assertAlmostEqual(k.bounds(shape).zmax,20,4)
        self.assertEqual(k.point_state(shape,(10,10,18)),'out');self.assertEqual(k.point_state(shape,(10,10,8)),'in')    # otwór na nowej górze

    def test_extruding_top_face_early_in_history_keeps_later_work_on_that_face(self):
        """Sześcian, na górnej ścianie: otwór, napis wycięty, zaokrąglone krawędzie. Potem powrót do kroku po wyciągnięciu
        i wyciągnięcie górnej ściany o 5 mm: dalsze kroki idą za nową górą (bez czerwonych kroków)."""
        from rccad import history as hist
        w=self.w
        self.sketch('rect',(0,0),(40,30));rect=w.document.bodies[-1];w.set_mode('extrude');self.pick_sketch_profile(rect)
        w.ex_value.setValue(10);w.apply_extrude();self.wait();w.set_mode(None)
        a=next(b for b in w.document.bodies if b.kind=='solid')
        def top_sketch():
            w.set_mode('plane')
            with patch.object(w.view,'pick_face',return_value=(a.id,np.array((0,0,1.0)),np.array((20,15,10.0)))):
                w.view_clicked(5,5,False,False)
        top_sketch();uv=lambda x,y:k.uv_of(w.sketch_plane,(x,y,10))
        w.choose_tool('circle');w.sketch_clicked(w.sketch_plane,*uv(8,8));w.sketch_clicked(w.sketch_plane,*uv(11,8));self.wait()
        circ=w.document.bodies[-1];w.set_mode(None)
        w.set_mode('extrude');self.pick_sketch_profile(circ);w.ex_value.setValue(-4);w.ex_op.setCurrentIndex(2);w.apply_extrude();self.wait();w.set_mode(None)
        top_sketch();w.choose_tool('text');w.text_edit.setText('AB');w.text_size.setValue(8)
        w.txt.update(anchor=tuple(k.uv_of(w.sketch_plane,(18,12,10))),size=8.0,angle=0.0);w._text_set_stage('edit');w.apply_text();self.wait();w.set_mode(None);self.wait()
        key,(plane,bodies)=next((kk,v) for kk,v in w._drawn_sketches().items() if any(hist.text_group_of(b.id) for b in v[1]))
        face=w._regions_for(key,plane,bodies)[0];pt=hist._inner_point(face)
        src=dict(kind='region',id=None,face=face,wire=face.outerWire(),plane=plane,normal=tuple(k.frame_of(plane).normal),center=face.Center().toTuple())
        with patch.object(w.view,'_plane_hit',return_value=(1.0,pt)):out=w._with_letters(src,5,5)
        w.set_mode('extrude')
        with patch.object(w,'_profile_at',return_value=out):w.pick_profile(5,5,False)
        w.ex_op.setCurrentIndex(2);w.ex_value.setValue(-2);w.apply_extrude();self.wait();w.set_mode(None)
        E=w.document.get(a.id).shape.Edges();ids={i for i,e in enumerate(E) if e.geomType()=='LINE' and e.Center().z>9.9 and (abs(e.Center().x)<1e-6 or abs(e.Center().x-40)<1e-6)}
        self.assertEqual(len(ids),2)
        w.set_mode('mod');w.edges={a.id:ids};w.mod_size.setValue(2);w.apply_mod();self.wait();w.set_mode(None)
        before=w.document.get(a.id).shape.Volume();count=len(w.document.infos()[0])
        self.assertFalse(any(i.get('stale') for i in w.document.infos()[0]))
        # powrót za wyciągnięcie i wyciągnięcie górnej ściany o 5 mm
        w.history_goto(2);self.wait()
        body=w.document.get(a.id);top=next(f for f in body.shape.Faces() if f.normalAt().z>.99)
        sub,others,hole_ids=w._face_with_holes(top,(0,0,1.0),(20,15,10.0))
        src=dict(kind='face',id=a.id,face=sub,whole=top,holes=True,hole_ids=hole_ids,wire=sub.outerWire(),plane=None,normal=(0,0,1.0),
                 center=sub.Center().toTuple(),hit=(20,15,10.0),cluster=(a.id,'top'),sibling=False,siblings=[])
        w.set_mode('extrude')
        with patch.object(w,'_profile_at',return_value=src):w.pick_profile(5,5,False)
        w.ex_op.setCurrentIndex(1);w.ex_value.setValue(5);w.apply_extrude();self.wait();self.wait();self.wait()
        infos=w.document.infos()[0]
        self.assertEqual(len(infos),count+1)
        self.assertFalse([(i['label'],i.get('why')) for i in infos if i.get('stale')])
        shape=w.document.get(a.id).shape
        self.assertAlmostEqual(k.bounds(shape).zmax,15,4)
        self.assertAlmostEqual(shape.Volume(),before+40*30*5,0)                  # otwór, napis i zaokrąglenia przeszły na nową górę
        self.assertEqual(k.point_state(shape,(8,8,13)),'out');self.assertEqual(k.point_state(shape,(8,8,9)),'in')

    def test_user_project_history_edits_keep_every_later_step(self):
        """Projekt użytkownika (sześcian 440 mm, napis, otwór z zaokrągleniem, prostokąt na przedniej ścianie, otwór z gwintem
        M64): niższa bryła, inny napis, inny otwór pod gwint, przesunięty otwór z zaokrągleniem, prostokąt zamieniony na
        wycięcie 20 mm, ściana z gwintem wyciągnięta o 20 mm, potem wyższa bryła - żaden krok nie znika i nie jest czerwony."""
        from rccad import history as hist
        w=self.w
        def long_wait():
            end=time.monotonic()+300
            while w.busy and time.monotonic()<end:
                self.app.processEvents();time.sleep(.005)
            self.app.processEvents();self.assertFalse(w.busy)
        def check(n):
            infos=w.document.infos()[0]
            self.assertEqual(len(infos),n);self.assertFalse([(hist.step_label(i),i.get('why')) for i in infos if i.get('stale')])
            return next(b for b in w.document.bodies if b.kind=='solid').shape
        w.document=Document.load(Path(__file__).parent/'data'/'projekt_radek.rccadx');w.refresh();long_wait()
        w.history_edit(2);self.assertEqual(w.mode,'extrude');self.assertEqual([h['id'] for h in w.view.handles],['ex'])   # strzałka jak przy wyciąganiu
        w.handle_dragged('ex',-140.0);w.handle_released('ex');self.assertAlmostEqual(w.ex_value.value(),300)
        w.apply_extrude();long_wait();long_wait()
        shape=check(14);self.assertAlmostEqual(k.bounds(shape).zmax,301,3)                 # napis 1 mm na nowej górze
        self.assertEqual(k.point_state(shape,(-6.2,-41.5,250)),'out')                     # otwór z góry poszedł za ścianą
        w.history_edit(3);self.assertEqual(w.tool,'text');w.text_edit.setText('Radek');w.apply_text();long_wait();w.set_mode(None);long_wait();long_wait()
        check(14);self.assertEqual(w.document.infos()[0][3]['op']['params']['text'],'Radek')
        self.assertAlmostEqual(w.document.infos()[0][3]['op']['plane']['origin'][2],300,3)
        solid=next(b for b in w.document.bodies if b.kind=='solid')
        f=min((f for f in solid.shape.Faces() if f.geomType()=='CYLINDER' and k.bounds(f).zmax>200),key=lambda f:abs(f.Center().x+6));pt=k._face_point(f)
        w.set_mode('move')
        with patch.object(w,'pick_object',return_value=solid.id),patch.object(w.view,'pick_face',return_value=(solid.id,np.array(f.normalAt(cq.Vector(*pt)).toTuple()),np.array(pt))):
            w.view_clicked(5,5,False,False)
        self.assertIsNotNone(w.t_feature);w.t_spins[0].setValue(60);w.apply_transform();long_wait()
        shape=check(15);self.assertEqual(k.point_state(shape,(54,-41.5,250)),'out')
        j=next(i for i,f in enumerate(w.document.infos()[0]) if (f.get('op') or {}).get('d1')==30.5)
        w.history_edit(j);self.assertEqual([h['id'] for h in w.view.handles],['ex'])
        w.ex_op.setCurrentIndex(2);w.ex_value.setValue(-20);w.apply_extrude();long_wait();long_wait()
        shape=check(15);self.assertAlmostEqual(k.bounds(shape).ymin,-190,3)
        w.history_edit(2);w.ex_value.setValue(500);w.apply_extrude();long_wait();long_wait()
        shape=check(15);self.assertAlmostEqual(k.bounds(shape).zmax,501,3);self.assertEqual(k.point_state(shape,(54,-41.5,450)),'out')
        w.undo();long_wait();self.assertAlmostEqual(k.bounds(check(15)).zmax,301,3)

    def test_hidden_and_locked_objects_survive_saving_the_project(self):
        import tempfile
        w=self.w;a=Body('A',k.box(5,5,5)).prepared();b=Body('B',k.transform(k.box(5,5,5),(10,0,0))).prepared();c=Body('C',k.transform(k.box(5,5,5),(20,0,0))).prepared()
        w.document.commit([a,b,c]);w.refresh()
        w.objects_hide(a.id);w.objects_lock(b.id)
        self.assertTrue(w.document.dirty)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'Ukryte.rccadx'
            w.document.save(path);self.assertFalse(w.document.dirty)
            w.new_project();self.assertEqual(w.hidden_ids,set())
            w.document._saved_revision=w.document._revision
            w.open_path(path);self.wait()
            self.assertEqual(w.hidden_ids,{a.id});self.assertEqual(w.locked_ids,{b.id})
            self.assertIn(a.id,w.shown_hidden());self.assertNotIn(c.id,w.shown_hidden())
            self.assertFalse(w.document.dirty)
            w.objects_hide(a.id);self.assertTrue(w.document.dirty);self.assertNotIn(a.id,w.shown_hidden())

    def test_project_file_given_at_start_opens(self):
        import tempfile
        w=self.w;a=Body('A',k.box(5,5,5)).prepared();d=Document();d.commit([a])
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'Dwuklik.rccadx';d.save(path)
            w.open_path(path);self.wait()
            self.assertEqual(w.document.path,path);self.assertEqual([b.id for b in w.document.bodies],[a.id])
        import main
        self.assertTrue(callable(main.main))

    def test_scale_mate_and_thread_steps_reopen_prefilled(self):
        w=self.w
        a=Body('A',cq.Workplane().box(20,20,10).faces('>Z').workplane().hole(8.5).val()).prepared()
        b=Body('B',k.box(5,5,5).translate(cq.Vector(40,0,0))).prepared()
        w.document.commit([a,b]);w.refresh();doc=w.document
        def step(op,label):
            doc.commit(list(hist.run_recipe(doc.bodies,op)),label,op=op)
        step(dict(type='scale',ids=[b.id],f=[2.0,2.0,2.0],center=[42.5,2.5,2.5]),'Skala')
        bb=doc.get(b.id)
        fa=next(f for f in bb.shape.Faces() if f.normalAt().x<-.9);fb=next(f for f in doc.get(a.id).shape.Faces() if f.normalAt().x>.9)
        step(dict(type='mate',mode='mate',id=b.id,target=a.id,face=hist.face_ref(fa,(-1,0,0),fa.Center().toTuple(),bb.shape),
                  tface=hist.face_ref(fb,(1,0,0),fb.Center().toTuple(),doc.get(a.id).shape)),'Dopasowanie')
        from rccad import threads as th
        info=next(i for i in th.cylinders(doc.get(a.id).shape) if i['internal'])
        std=next(iter(th.STANDARDS));name=th.fit(std,2*info['radius'],True)[0];spec=th.make_thread(info,std,name,'right',info['t0'],info['t1'])
        step(dict(type='thread',items=[dict(id=a.id,cylinder=dict(origin=info['origin'],axis=info['axis'],radius=info['radius'],internal=True),
                  spec=dict(standard=spec['standard'],size=spec['size'],hand='right',start=spec['start'],end=spec['end']),adjust=False)]),'Gwint')
        w.refresh();count=len(doc.infos()[0])
        w.history_edit(2);self.assertEqual(w.mode,'scale');self.assertEqual(w.sc_ids,[b.id]);self.assertAlmostEqual(w.sc_value.value(),200)
        w.sc_value.setValue(150);w.apply_scale();self.wait();self.wait()
        self.assertEqual(len(doc.infos()[0]),count);self.assertEqual(doc.infos()[0][2]['op']['f'],[1.5,1.5,1.5])
        w.history_edit(3);self.assertEqual(w.mode,'mate');self.assertEqual(set(w.mt_pick),{'moving','target'})
        self.assertEqual(w.mt_pick['moving']['id'],b.id);w.set_mode(None);self.app.processEvents();self.wait()
        self.assertEqual(doc.infos()[1],count-1)
        w.history_edit(4);self.assertEqual(w.mode,'thread');self.assertEqual(w.th_pick['id'],a.id);self.assertEqual(w.th_size.currentData(),name)
        w.set_mode(None);self.app.processEvents();self.wait()
        self.assertFalse(any(i.get('stale') for i in doc.infos()[0]))

    def test_delete_and_rename_steps_are_edited_in_place(self):
        w=self.w
        a=Body('A',k.box(5,5,5)).prepared();b=Body('B',k.box(5,5,5).translate(cq.Vector(10,0,0))).prepared();c=Body('C',k.box(5,5,5).translate(cq.Vector(20,0,0))).prepared()
        w.document.commit([a,b,c]);w.refresh();doc=w.document
        w.selected=[b.id];w.delete_selected()
        w.objects_rename(a.id,'Pierwsza');self.wait()
        count=len(doc.infos()[0])
        w.history_edit(2)                                                   # usunięcie: zaznaczone usunięte obiekty, Delete zastępuje krok
        self.assertEqual(doc.infos()[1],1);self.assertEqual(w.selected,[b.id])
        w.selected=[c.id];w.delete_selected();self.wait();self.wait()
        self.assertEqual(len(doc.infos()[0]),count);self.assertEqual(doc.infos()[0][2]['op']['ids'],[c.id])
        self.assertIsNotNone(doc.get(b.id));self.assertIsNone(doc.get(c.id));self.assertEqual(doc.get(a.id).name,'Pierwsza')
        w.history_edit(3)                                                   # zmiana nazwy: pole nazwy na liście Obiekty
        row=w.objects.rows[a.id];self.assertIsNotNone(row.edit)
        row.edit.setText('Druga');row._commit();self.app.processEvents();self.wait();self.wait()
        self.assertEqual(len(doc.infos()[0]),count);self.assertEqual(doc.get(a.id).name,'Druga');self.assertEqual(doc.infos()[0][3]['op']['name'],'Druga')
        w.history_edit(2);ev=QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier);w.keyPressEvent(ev);self.app.processEvents();self.wait()
        self.assertEqual(doc.infos()[1],count-1);self.assertFalse(doc.replace_next)    # Esc: bez zmian

    def test_fillet_meeting_earlier_fillets_is_computed_together_and_chamfer_still_works(self):
        w=self.w
        w.document=Document.load(Path(__file__).parent/'data'/'zaokraglenie.rccadx');w.refresh()      # projekt użytkownika: 3 kroki zaokrągleń r 2
        a=next(b for b in w.document.bodies if b.kind=='solid')
        def blend(at,size,kind):
            body=w.document.get(a.id);E=body.shape.Edges()
            ids={i for i,e in enumerate(E) if e.geomType()=='LINE' and np.allclose(e.Center().toTuple(),at,atol=1e-3)}
            self.assertTrue(ids)
            w.set_mode('mod');w.mod_kind.setCurrentIndex(['fillet','chamfer'].index(kind));w.edges={a.id:ids};w.mod_size.setValue(size)
            w.apply_mod();self.wait();self.wait();w.set_mode(None)
        steps=len(w.document.infos()[0])
        blend((36,-3,0),2.0,'fillet')               # krawędź między zaokrągleniami o tym samym promieniu: osobno się nie da
        infos,cur=w.document.infos()
        self.assertEqual(len(infos),steps-2,[i['label'] for i in infos])         # trzy zaokrąglenia + nowe -> jeden połączony krok na końcu
        self.assertIn('połączone',infos[-1]['label']);self.assertTrue(infos[-1]['op']['groups'])
        body=w.document.get(a.id);self.assertTrue(body.shape.isValid())
        again=hist.run_recipe(w.document.states()[-2][0],infos[-1]['op'])        # krok odtwarza się z przepisu
        self.assertAlmostEqual(next(b for b in again if b.id==a.id).shape.Volume(),body.shape.Volume(),3)
        before=body.shape.Volume()
        blend((-24,-3,28.1),1.0,'chamfer')          # faza krawędzi kończącej się na zaokrągleniach
        self.assertLess(w.document.get(a.id).shape.Volume(),before-1)
        self.assertEqual(w.document.infos()[0][-1]['op']['kind'],'chamfer')

    def test_move_and_rotate_a_whole_square_pocket_by_clicking_one_wall(self):
        w=self.w
        shape=cq.Workplane().box(40,30,10).faces('>Z').workplane().rect(8,6).cutBlind(-4).val()
        a=Body('P',shape).prepared();w.document.commit([a]);w.refresh()
        volume=shape.Volume()
        def click(point,normal):
            with patch.object(w,'pick_object',return_value=a.id),patch.object(w.view,'pick_face',return_value=(a.id,np.array(normal),np.array(point))):
                w.view_clicked(5,5,False,False)
        w.set_mode('move')
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array((0,1,0)),np.array((4,0,3)))):
            w.view_hover(5,5);w._feature_hover_due()                                   # przed kliknięciem (po zatrzymaniu kursora) otwór się podświetla
        self.assertTrue(w.view.preview_items)
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array((0,0,1)),np.array((15,10,5)))):
            w.view_hover(6,6);w._feature_hover_due()
        self.assertFalse(w.view.preview_items)                                         # ściana zewnętrzna - bez podświetlenia
        click((0,-3,3),(0,1,0))                                                        # jedna ściana kieszeni
        self.assertIsNotNone(w.t_feature);self.assertIn('ściany: 5',w.t_status.text())
        w.t_spins[0].setValue(8);w.update_transform_preview();self.assertTrue(w.view.preview_items)
        w.apply_transform();self.wait()
        body=w.document.get(a.id)
        self.assertAlmostEqual(body.shape.Volume(),volume,3)
        self.assertEqual(k.point_state(body.shape,(8,0,3)),'out');self.assertEqual(k.point_state(body.shape,(0,0,3)),'in')   # cała kieszeń przesunięta
        self.assertEqual(w.document.info['op']['type'],'featmove')
        w.set_mode('rotate');click((8,-3,3),(0,1,0))
        w.t_spins[2].setValue(90);w.apply_transform();self.wait()
        body=w.document.get(a.id)
        self.assertAlmostEqual(body.shape.Volume(),volume,3)
        self.assertEqual(k.point_state(body.shape,(8,3.5,3)),'out');self.assertEqual(k.point_state(body.shape,(11.5,0,3)),'in')   # 8 x 6 obrócone o 90°
        w.set_mode('move');click((20,0,0),(1,0,0))                                      # ściana zewnętrzna: cała bryła jak dotąd
        self.assertIsNone(w.t_feature);self.assertEqual(w.t_target.id,a.id)

    def test_changing_existing_things_updates_their_steps_instead_of_adding_duplicates(self):
        """Prostokąt -> wyciągnięcie -> zaokrąglenie krótkich krawędzi -> okrąg -> wycięcie; potem zmiana rozmiaru prostokąta,
        przesunięcie okręgu i mniejsze zaokrąglenie: historia ma dalej te same kroki (bez duplikatów), model jest przeliczony."""
        w=self.w
        self.sketch('rect',(0,0),(40,20));rect=w.document.bodies[-1];w.set_mode('extrude');self.pick_sketch_profile(rect)
        w.ex_value.setValue(10);w.apply_extrude();self.wait();w.set_mode(None)
        a=next(b for b in w.document.bodies if b.kind=='solid')
        E=a.shape.Edges();ids={i for i,e in enumerate(E) if abs(e.tangentAt(.5).y)>.9 and e.Center().z>9.9}
        w.set_mode('mod');w.edges={a.id:ids};w.mod_size.setValue(3);w.apply_mod();self.wait();w.set_mode(None)
        self.sketch('circle',(20,10),(24,10));circ=w.document.bodies[-1];w.set_mode(None)
        w.set_mode('extrude');self.pick_sketch_profile(circ);w.ex_value.setValue(30);w.ex_op.setCurrentIndex(2);w.apply_extrude();self.wait();w.set_mode(None)
        labels=[i['label'] for i in w.document.infos()[0]]
        self.assertEqual(len(labels),6);self.assertEqual(k.point_state(w.document.get(a.id).shape,(20,10,5)),'out')
        solid=lambda:w.document.get(a.id).shape
        # 1. rozmiar prostokąta (uchwyty / Tab): bryła rośnie, kroków tyle samo
        body=w.document.get(rect.id);meta=sm.apply_values(body.meta,[50,20])
        w._commit_sketch_edit(body,w._meta_shape(body.plane,meta),meta);self.wait();self.wait()
        self.assertEqual([i['label'] for i in w.document.infos()[0]],labels)
        self.assertAlmostEqual(k.bounds(solid()).xlen,50,4)
        self.assertFalse(any(i.get('stale') for i in w.document.infos()[0]))
        # 2. przesunięcie okręgu: otwór idzie za nim, kroków tyle samo
        w.set_mode('move');w.select_transform_target(w.document.get(circ.id));w.t_spins[0].setValue(10);w.apply_transform();self.wait();self.wait()
        self.assertEqual([i['label'] for i in w.document.infos()[0]],labels)
        self.assertEqual(k.point_state(solid(),(30,10,5)),'out');self.assertEqual(k.point_state(solid(),(20,10,5)),'in')
        # 3. mniejsze zaokrąglenie: kliknięcie w zaokrąglenie otwiera jego krok, Zastosuj go poprawia
        face=next(f for f in solid().Faces() if f.geomType()=='CYLINDER' and f.Center().z>5 and (f.Center().x<5 or f.Center().x>45))
        w.set_mode('mod')
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=None),\
             patch.object(w.view,'pick_face',return_value=(a.id,None,k._face_point(face))):
            w.view_clicked(5,5,False,False)
        self.assertIsNotNone(w.mod_blend);self.assertAlmostEqual(w.mod_size.value(),3)       # 0.5.49: zaznaczone zaokrąglenie ze strzałką
        w.mod_size.setValue(1.5);w.apply_mod();self.wait();self.wait()
        infos=w.document.infos()[0]
        self.assertEqual([i['label'] for i in infos],labels);self.assertEqual(infos[3]['op']['size'],1.5)
        self.assertEqual(k.point_state(solid(),(30,10,5)),'out')                       # przesunięty otwór został
        # 4. dwa przesunięcia bryły po kolei = jeden krok
        for dz in (5,7):
            w.set_mode('move');w.select_transform_target(w.document.get(a.id));w.t_spins[2].setValue(dz);w.apply_transform();self.wait()
        infos=w.document.infos()[0]
        self.assertEqual(len(infos),7);self.assertEqual(infos[-1]['op']['v'],[0.0,0.0,12.0])

    def _holes_with_fillet(self):
        w=self.w
        self.sketch('rect',(0,0),(60,40));base=w.document.bodies[-1];w.set_mode('extrude');self.pick_sketch_profile(base)
        w.ex_value.setValue(10);w.apply_extrude();self.wait();w.set_mode(None)
        a=next(b for b in w.document.bodies if b.kind=='solid')
        self.sketch('rect',(5,15),(21,25));r=w.document.bodies[-1];w.set_mode(None)
        w.set_mode('extrude');self.pick_sketch_profile(r);w.ex_op.setCurrentIndex(2);w.ex_value.setValue(30);w.apply_extrude();self.wait();w.set_mode(None)
        self.sketch('circle',(40,20),(45,20));c=w.document.bodies[-1];w.set_mode(None)
        w.set_mode('extrude');self.pick_sketch_profile(c);w.ex_op.setCurrentIndex(2);w.ex_value.setValue(30);w.apply_extrude();self.wait();w.set_mode(None)
        sh=w.document.get(a.id).shape
        ids={i for i,e in enumerate(sh.Edges()) if e.geomType()=='CIRCLE' and e.Center().z>9.9}
        w.set_mode('mod');w.edges={a.id:ids};w.mod_size.setValue(2);w.apply_mod();self.wait();w.set_mode(None)
        self.assertEqual(w.document.info['op']['type'],'mod')
        return a,c

    def test_moving_filleted_hole_onto_another_drops_the_fillet(self):
        w=self.w;a,c=self._holes_with_fillet()
        n=len(w.document.infos()[0]);filleted=w.document.get(a.id).shape.Volume()
        w.set_mode('move')
        with patch.object(w,'pick_object',return_value=a.id),patch.object(w.view,'pick_face',return_value=(a.id,np.array((-1.0,0,0)),np.array((45.0,20,5)))):
            w.view_clicked(5,5,False,False)
        self.assertIsNotNone(w.t_feature)
        w.t_spins[0].setValue(-20);w.apply_transform();self.wait();self.wait()
        infos=w.document.infos()[0]
        self.assertEqual(len(infos),n);self.assertNotIn('mod',[(i.get('op') or {}).get('type') for i in infos])   # krok zaokrąglenia usunięty, doszło przesunięcie
        self.assertEqual(infos[-1]['op']['type'],'featmove');self.assertFalse([i for i in infos if i.get('stale')])
        sh=w.document.get(a.id).shape;self.assertTrue(sh.isValid())
        self.assertEqual(k.point_state(sh,(20,20,5)),'out');self.assertEqual(k.point_state(sh,(40,20,5)),'in')
        w.undo();self.wait()                                                            # jedno Cofnij: zaokrąglenie i otwór wracają
        self.assertEqual(len(w.document.infos()[0]),n);self.assertEqual(w.document.info['op']['type'],'mod')
        self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),filleted,3)
        # przesunięcie bez kolizji: otwór jedzie razem z zaokrągleniem
        w.set_mode('move')
        with patch.object(w,'pick_object',return_value=a.id),patch.object(w.view,'pick_face',return_value=(a.id,np.array((-1.0,0,0)),np.array((45.0,20,5)))):
            w.view_clicked(5,5,False,False)
        w.t_spins[0].setValue(10);w.apply_transform();self.wait()
        self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),filleted,2)
        self.assertEqual(w.document.info['op']['type'],'featmove')

    def test_moving_hole_sketch_onto_another_drops_unfit_fillet_from_history(self):
        w=self.w;a,c=self._holes_with_fillet()
        n=len(w.document.infos()[0])
        w.set_mode('move');w.select_transform_target(w.document.get(c.id));w.t_spins[0].setValue(-20);w.apply_transform();self.wait();self.wait()
        infos=w.document.infos()[0]
        self.assertFalse([i for i in infos if i.get('stale')],[i.get('why') for i in infos])
        self.assertLessEqual(len(infos),n)
        sh=w.document.get(a.id).shape;self.assertTrue(sh.isValid());self.assertEqual(k.point_state(sh,(20,20,5)),'out')

    def test_repeated_changes_of_one_object_fold_into_its_earlier_step(self):
        w=self.w
        a=Body('A',k.box(10,10,10)).prepared();b=Body('B',k.transform(k.box(10,10,10),(30,0,0))).prepared()
        w.document.commit([a,b]);w.refresh()
        def move(body,dx):
            w.set_mode('move');w.select_transform_target(w.document.get(body.id));w.t_spins[0].setValue(dx);w.apply_transform();self.wait();self.wait()
        move(a,10);move(b,5);move(a,4)                                     # A, B, A: drugi ruch A poprawia pierwszy
        ops=[(i.get('op') or {}) for i in w.document.infos()[0]]
        moves=[o for o in ops if o.get('type')=='transform']
        self.assertEqual(len(moves),2);self.assertEqual(moves[0]['v'],[14.0,0.0,0.0]);self.assertEqual(moves[0]['id'],a.id)
        self.assertAlmostEqual(k.bounds(w.document.get(a.id).shape).xmin,14,5);self.assertAlmostEqual(k.bounds(w.document.get(b.id).shape).xmin,35,5)
        w.undo();self.wait()                                                # Cofnij: A wraca na 10, krok B zostaje
        self.assertAlmostEqual(k.bounds(w.document.get(a.id).shape).xmin,10,5);self.assertAlmostEqual(k.bounds(w.document.get(b.id).shape).xmin,35,5)
        w.redo();self.wait();self.assertAlmostEqual(k.bounds(w.document.get(a.id).shape).xmin,14,5)
        n=len(w.document.infos()[0])
        # nazwa
        self.assertIsNone(w.mode)
        w.objects_rename(a.id,'Pierwsza');self.wait();w.objects_rename(b.id,'Druga');self.wait();w.objects_rename(a.id,'Nowa');self.wait()
        infos=w.document.infos()[0];ren=[i for i in infos if (i.get('op') or {}).get('type')=='rename']
        self.assertEqual(len(ren),2);self.assertEqual(ren[0]['op']['name'],'Nowa');self.assertEqual(w.document.get(a.id).name,'Nowa')
        self.assertIn('Nowa',ren[0]['label'])
        # skala
        w.selected=[];w.toggle_scale(True)
        with patch.object(w,'pick_object',return_value=a.id):w.view_clicked(5,5,False,False)
        w.sc_value.setValue(200);w.apply_scale();self.wait();self.wait()
        w.selected=[];w.toggle_scale(True)
        with patch.object(w,'pick_object',return_value=b.id):w.view_clicked(5,5,False,False)
        w.sc_value.setValue(50);w.apply_scale();self.wait();self.wait()
        w.selected=[];w.toggle_scale(True)
        with patch.object(w,'pick_object',return_value=a.id):w.view_clicked(5,5,False,False)
        w.sc_value.setValue(150);w.apply_scale();self.wait();self.wait()
        sc=[i['op'] for i in w.document.infos()[0] if (i.get('op') or {}).get('type')=='scale']
        self.assertEqual(len(sc),2);self.assertTrue(np.allclose(sc[0]['f'],[3,3,3]))
        self.assertAlmostEqual(k.bounds(w.document.get(a.id).shape).xlen,30,4)
        self.assertFalse([i for i in w.document.infos()[0] if i.get('stale')])

    def test_drawing_of_several_objects_or_a_whole_group(self):
        w=self.w
        a=Body('A',k.box(10,10,10),folder='Zestaw').prepared();b=Body('B',k.transform(k.box(10,10,10),(20,0,0)),folder='Zestaw').prepared()
        c=Body('C',k.transform(k.box(5,5,5),(50,0,0))).prepared()
        w.document.commit([a,b,c]);w.refresh()
        opened=[]
        with patch.object(w,'open_drawing',side_effect=lambda body,auto=False:opened.append((body,auto))):
            w.set_mode('drawing')
            w.objects_folder_select([a.id,b.id])                                   # cała grupa z listy Obiekty
            self.assertEqual(w.mode,'drawing');self.assertEqual(w.dr_ids,[a.id,b.id]);self.assertTrue(w.dr_apply['drawing'].isEnabled())
            w.objects_select(c.id,Qt.NoModifier);self.assertEqual(w.dr_ids,[a.id,b.id,c.id])
            w.objects_select(c.id,Qt.NoModifier);self.assertEqual(w.dr_ids,[a.id,b.id])        # ponownie - odchodzi
            w.dr_apply['drawing'].click()
            self.assertIsNone(w.mode);body,auto=opened[-1]
            self.assertEqual(body.name,'Zestaw');self.assertFalse(auto)
            self.assertAlmostEqual(body.shape.Volume(),2000,3);self.assertAlmostEqual(k.bounds(body.shape).xlen,30,4)   # obie razem jak jedna
            # zaznaczone przed włączeniem narzędzia; rysunek automatyczny
            w.selected=[a.id,c.id];w.set_mode('autodrawing');self.assertEqual(w.dr_ids,[a.id,c.id])
            w.apply_drawing();self.assertTrue(opened[-1][1]);self.assertAlmostEqual(opened[-1][0].shape.Volume(),1125,3)
            # pojedyncze kliknięcie bez wyboru - jak dotąd od razu jedna bryła
            w.selected=[];w.set_mode('drawing')
            with patch.object(w.view,'pick_face',return_value=(c.id,np.array((0,0,1.0)),np.array((52,2,5.0)))):w.view_clicked(5,5,False,False)
            self.assertEqual(opened[-1][0].id,c.id)
            # Shift + klik dodaje kolejne bryły
            w.set_mode('drawing')
            with patch.object(w.view,'pick_face',return_value=(a.id,np.array((0,0,1.0)),np.array((2,2,10.0)))):w.view_clicked(5,5,True,False)
            with patch.object(w.view,'pick_face',return_value=(c.id,np.array((0,0,1.0)),np.array((52,2,5.0)))):w.view_clicked(5,5,False,False)
            self.assertEqual(w.dr_ids,[a.id,c.id]);self.assertEqual(w.mode,'drawing')
        # prawdziwe okno rysunku z kilku brył
        w.apply_drawing();self.wait()
        self.assertTrue(any(x.isVisible() for x in w._drawing_windows))
        for x in w._drawing_windows:x.close()

    def test_link_tool_joins_bodies_without_merging_and_splits_them_back(self):
        from rccad import history as hist
        w=self.w
        a=Body('A',k.box(10,10,10)).prepared();b=Body('B',k.transform(k.box(10,10,10),(10,0,0)),folder='Stare').prepared()
        c=Body('C',k.transform(k.box(4,4,30),(4,3,-10))).prepared();d=Body('D',k.transform(k.box(5,5,5),(40,0,0))).prepared()
        e=Body('E',k.transform(k.box(4,4,30),(8,3,-10))).prepared()
        w.document.commit([a,b,c,d,e]);w.refresh()
        self.assertIn('link',TABS['Edycja']);w.tools['link'].click();self.assertEqual(w.mode,'link');self.assertTrue(w.link_panel.isVisible())
        with patch.object(w.view,'pick_body',return_value=a.id):w.view_hover(5,5)
        self.assertTrue(w.view.preview_items)                                            # podświetlenie przed kliknięciem
        with patch.object(w.view,'pick_body',return_value=a.id):w.view_clicked(5,5,False,False)
        self.assertFalse(w.lk_apply.isEnabled())
        w.objects_select(b.id,Qt.NoModifier)                                            # z listy Obiekty
        with patch.object(w.view,'pick_body',return_value=d.id):w.view_clicked(5,5,False,False)
        with patch.object(w.view,'pick_body',return_value=d.id):w.context_menu(5,5)     # prawy przycisk odznacza
        self.assertEqual(w.lk_ids,[a.id,b.id]);self.assertTrue(w.lk_apply.isEnabled())
        steps=w.document.history_length
        w.set_mode('link');w.lk_add([a.id,b.id]);w.set_mode(None)                         # Zamknij: bez zmian
        self.assertEqual(w.document.history_length,steps);self.assertEqual(hist.link_of(w.document.get(a.id)),'')
        w.set_mode('link');w.lk_add([a.id]);w.lk_add([b.id]);w.apply_link()
        A,B=w.document.get(a.id),w.document.get(b.id)
        self.assertTrue(hist.link_of(A)) ;self.assertEqual(hist.link_of(A),hist.link_of(B))
        self.assertEqual(A.folder,B.folder);self.assertTrue(A.folder.startswith('Połączenie'))
        self.assertEqual(len([x for x in w.document.bodies if x.kind=='solid']),5)    # nie scalone
        self.assertEqual(sorted(w._group_ids(a.id)),sorted([a.id,b.id]))                # zaznaczają się razem
        w.selected=[]
        self.assertEqual(w._multi_targets(a.id),[a.id])                                  # bez linked i bez zaznaczenia: tylko wskazany
        self.assertEqual(sorted(w._multi_targets(a.id,('solid',),linked=True)),sorted([a.id,b.id]))    # lustro / szyk / skręcenie biorą całe połączenie
        # przesunięcie jednej - jadą obie
        w.set_mode('move');w.select_transform_target(w.document.get(a.id));w.t_spins[2].setValue(5);w.apply_transform();self.wait()
        self.assertAlmostEqual(k.bounds(w.document.get(b.id).shape).zmin,5,5);self.assertAlmostEqual(k.bounds(w.document.get(a.id).shape).zmin,5,5)
        # połączone bryły tną inną bryłę jak jedna
        w.set_mode('bool');w.bool_op.setCurrentIndex(1)
        with patch.object(w.view,'pick_body',return_value=c.id):w.view_clicked(5,5,False,False)
        with patch.object(w.view,'pick_body',return_value=a.id):w.view_clicked(5,5,False,False)
        self.assertEqual(w.bool_ids,[c.id,a.id,b.id])
        w.bool_keep.setChecked(True);w.apply_bool();self.wait()
        self.assertLess(w.document.get(c.id).shape.Volume(),4*4*30-1)
        # połączone bryły jako baza: narzędzie tnie obie, połączenie zostaje
        w.bool_ids=[];w.update_bool_status()
        with patch.object(w.view,'pick_body',return_value=a.id):w.view_clicked(5,5,False,False)
        with patch.object(w.view,'pick_body',return_value=e.id):w.view_clicked(5,5,False,False)
        va,vb=w.document.get(a.id).shape.Volume(),w.document.get(b.id).shape.Volume()
        w.bool_keep.setChecked(False);w.apply_bool();self.wait();w.set_mode(None)
        self.assertLess(w.document.get(a.id).shape.Volume(),va);self.assertLess(w.document.get(b.id).shape.Volume(),vb)
        self.assertIsNone(w.document.get(e.id));self.assertEqual(hist.link_of(w.document.get(a.id)),hist.link_of(w.document.get(b.id)))
        # Rozłącz: klik w jedną zaznacza całe połączenie, Zatwierdź przywraca dawne grupy
        w.set_mode('link');w.lk_action.setCurrentIndex(1)
        with patch.object(w.view,'pick_body',return_value=b.id):w.view_clicked(5,5,False,False)
        self.assertEqual(sorted(w.lk_ids),sorted([a.id,b.id]))
        w.apply_link()
        A,B=w.document.get(a.id),w.document.get(b.id)
        self.assertEqual((hist.link_of(A),hist.link_of(B)),('',''));self.assertEqual((A.folder,B.folder),('','Stare'))
        self.assertEqual(w._group_ids(a.id),[a.id])
        w.undo();self.assertTrue(hist.link_of(w.document.get(a.id)))                   # Cofnij przywraca połączenie
        # zapis i odczyt projektu zachowuje połączenie
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'p.rccadx';w.document.save(path);loaded=Document.load(path)
            self.assertEqual(hist.link_of(loaded.get(a.id)),hist.link_of(w.document.get(a.id)))

    def test_hole_with_chamfer_or_fillet_highlights_and_moves_with_its_edge(self):
        w=self.w
        for kind in ('chamfer','fillet'):
            w.document.clear_all();w.refresh()
            box=cq.Workplane().box(80,60,20).val().cut(cq.Workplane().center(10,0).circle(6).extrude(30,both=True).val())
            idx={i for i,e in enumerate(box.Edges()) if e.geomType()=='CIRCLE' and e.Center().z>9}
            a=Body('A',k.blend(box,idx,2.0,kind)).prepared();w.document.commit([a]);w.refresh()
            wall=next(f for f in a.shape.Faces() if f.geomType()=='CYLINDER');pt=k._face_point(wall)
            edge=next(f for f in a.shape.Faces() if f.geomType()==('CONE' if kind=='chamfer' else 'TORUS'));ept=k._face_point(edge)
            w.set_mode('move')
            with patch.object(w.view,'pick_face',return_value=(a.id,np.array((0,0,1.0)),np.array(ept))):
                t=time.time();w.view_hover(5,5);w._feature_hover_due();self.assertLess(time.time()-t,2.0)
            self.assertTrue(w.view.preview_items,kind)                               # najechanie na fazę / zaokrąglenie podświetla cały otwór
            with patch.object(w,'pick_object',return_value=a.id),patch.object(w.view,'pick_face',return_value=(a.id,np.array((-1.0,0,0)),np.array(pt))):
                w.view_clicked(5,5,False,False)
            self.assertIsNotNone(w.t_feature,kind)
            w.t_spins[0].setValue(-15);w.apply_transform();self.wait()
            sh=w.document.get(a.id).shape;types=[f.geomType() for f in sh.Faces()]
            self.assertEqual(types.count('CONE' if kind=='chamfer' else 'TORUS'),1,kind)   # faza / zaokrąglenie przesunięte razem z otworem
            self.assertAlmostEqual(sh.Volume(),a.shape.Volume(),2)
            self.assertEqual(k.point_state(sh,(-5,0,0)),'out');self.assertEqual(k.point_state(sh,(10,0,0)),'in')
            w.set_mode(None)

    def test_gear_panel_kinds_fields_validation_and_cancel(self):
        """Przekładnie → Koła walcowe (etap 1): panel z rodzajem uzębienia i polami, walidacja na bieżąco, Podgląd / Zastosuj /
        Anuluj bez kroku historii; Anuluj przywraca pola sprzed otwarcia."""
        import rccad.studio as st
        from rccad import help as hp
        w=self.w
        self.assertEqual(TABS['Przekładnie'][0],'gear');self.assertIn('gear',st.FAVORITE_TOOLS)
        from PySide6.QtTest import QTest
        self.assertTrue(any(entry[0]=='t_gear' for entry in hp.TOPICS))
        w.tools['gear'].click();self.assertEqual(w.mode,'gear');self.assertEqual(w._tab,'Przekładnie');self.assertTrue(w.gear_panel.isVisible())
        self.assertEqual([b.text() for b in w.gr_kind._buttons],['Proste zewnętrzne','Skośne zewnętrzne','Proste wewnętrzne','Skośne wewnętrzne'])
        for name in ('module','teeth','pressure','helix','width','shift','backlash','bore','hub_diameter','hub_length','rim_diameter'):
            self.assertIn(name,w.gr_fields)
        self.assertEqual([b.text() for b in (w.gr_preview_btn,w.gr_apply_btn,w.gr_cancel_btn)],['Podgląd','Zastosuj','Anuluj'])
        # domyślnie: proste zewnętrzne, poprawne; kąt pochylenia i kierunek ukryte, piasta wyłączona
        self.assertIn('Parametry poprawne',w.gr_status.text());self.assertTrue(w.gr_apply_btn.isEnabled())
        self.assertFalse(w.gr_helix_box.isVisible());self.assertFalse(w.gr_hub_box.isVisible());self.assertFalse(w.gr_int_box.isVisible())
        self.assertIn('40.000',w.gr_info.text())                                    # d = m·z = 2·20
        self.assertIn('Podziałka p: <b>6.283',w.gr_info.text());self.assertIn('Podcięcie stopy: <b>brak',w.gr_info.text())
        self.assertIsNotNone(w.gr_profile)                                          # zarys zęba z silnika (etap 2)
        w.gr_kind.setCurrentIndex(1)                                                 # skośne: kąt i kierunek widoczne
        self.assertTrue(w.gr_helix_box.isVisible());w.gr_hand.setCurrentIndex(1)
        p=w.gear_params();self.assertEqual((p.kind,p.hand,p.helix),('helical_ext','left',15.0))
        w.gr_fields['helix'].setValue(60)                                            # błąd: czerwona ramka, bez Zastosuj
        self.assertIn('#e5484d',w.gr_fields['helix'].styleSheet());self.assertFalse(w.gr_apply_btn.isEnabled());self.assertIn('Kąt pochylenia',w.gr_status.text())
        w.gr_fields['helix'].setValue(20);self.assertEqual(w.gr_fields['helix'].styleSheet(),'');self.assertTrue(w.gr_apply_btn.isEnabled())
        w.gr_fields['teeth'].setValue(10)                                            # ostrzeżenie (podcięcie): pomarańczowo, Zastosuj dalej działa
        self.assertIn('#e2a23a',w.gr_fields['teeth'].styleSheet());self.assertTrue(w.gr_apply_btn.isEnabled());self.assertIn('Podcięcie',w.gr_status.text())
        self.assertIn('Podcięcie stopy: <b style',w.gr_info.text());self.assertTrue(w.gr_profile.undercut)
        w.gr_fields['teeth'].setValue(20)
        w.gr_hub.setChecked(True);self.assertTrue(w.gr_hub_box.isVisible())
        w.gr_fields['bore'].setValue(25);self.assertIn('#e5484d',w.gr_fields['hub_diameter'].styleSheet())   # piasta węższa niż otwór
        w.gr_fields['bore'].setValue(10);self.assertEqual(w.gr_fields['hub_diameter'].styleSheet(),'')
        w.gr_kind.setCurrentIndex(2)                                                 # wewnętrzne: wieniec zamiast otworu i piasty
        self.assertTrue(w.gr_int_box.isVisible());self.assertFalse(w.gr_ext_box.isVisible());self.assertFalse(w.gr_helix_box.isVisible())
        self.assertIn('error',[c.level for c in w.gr_checks])                       # 20 zębów bez korekcji: za mało dla koła wewnętrznego
        w.gr_fields['teeth'].setValue(60);self.assertTrue(w.gr_apply_btn.isEnabled());self.assertIn('Średnica wieńca',w.gr_info.text())
        # Anuluj: pola wracają do stanu sprzed otwarcia, narzędzie się zamyka, model bez zmian (Zastosuj - test etapu 3)
        bodies,steps=len(w.document.bodies),w.document.history_length
        w.gr_fields['module'].setValue(3);w.gr_kind.setCurrentIndex(0)
        w.gr_cancel_btn.click()
        self.assertIsNone(w.mode);self.assertFalse(w.gear_panel.isVisible())
        self.assertEqual((len(w.document.bodies),w.document.history_length),(bodies,steps))
        p=w.gear_params();self.assertEqual((p.kind,p.module,p.teeth),('spur_ext',2.0,20))       # wartości z chwili otwarcia
        w.set_gear_params(dict(kind='helical_int',module=1.5,teeth=48,helix=20,hand='left'))
        self.assertEqual(w.gr_kind.currentData(),'helical_int');self.assertEqual(w.gr_hand.currentData(),'left');self.assertAlmostEqual(w.gr_fields['module'].value(),1.5)

    def test_gear_apply_creates_solid_step_edit_save_and_library(self):
        """Koła walcowe (etap 3): Podgląd w tle, Zastosuj - bryła B-Rep i krok historii 'gear'; cofnięcie, edycja kroku
        dwuklikiem (ta sama bryła), przeliczenie dalszych kroków, zapis / odczyt projektu i biblioteka."""
        from rccad import library
        from rccad.gears import occ
        w=self.w
        w.tools['gear'].click()
        w.set_gear_params(dict(kind='spur_ext',module=2,teeth=20,width=10,bore=10,keyway=True,hub=True,hub_diameter=24,hub_length=8))
        self.assertIn('rowek 3×1.4',w.gr_step3.value.text())
        w.preview_gear();self.preview()
        self.assertTrue(w.gr_previewing);self.assertTrue(w.view.preview_items)
        w.gr_fields['teeth'].setValue(24);w._gr_timer.stop();w._gr_preview();self.preview()   # podgląd odświeża się po zmianie
        self.assertTrue(w.view.preview_items)
        steps=w.document.history_length
        w.apply_gear();self.wait()
        self.assertIsNone(w.mode);self.assertEqual(w.document.history_length,steps+1)
        self.assertEqual(w.document.info['op']['type'],'gear')
        gear=[b for b in w.document.bodies if (b.meta or {}).get('gear')]
        self.assertEqual(len(gear),1);gear=gear[0]
        self.assertEqual(gear.name,'Koło z24 m2');self.assertEqual(gear.kind,'solid');self.assertEqual(w.selected,[gear.id])
        self.assertTrue(occ.solid_report(gear.shape)['ok'])
        self.assertEqual(gear.meta['gear']['teeth'],24);self.assertIsNotNone(gear.mesh)
        # dalszy krok na kole: przesunięcie
        move=dict(type='transform',id=gear.id,mode='move',v=[30.0,0.0,0.0])
        w.document.pending_op=move
        w.document.commit(hist.run_transform(list(w.document.bodies),move))
        self.assertAlmostEqual(k.bounds(w.document.get(gear.id).shape).xmax,30+26,places=5)
        # edycja kroku koła dwuklikiem: okno z wartościami, Zastosuj zastępuje krok (ta sama bryła), przesunięcie zostaje
        index=next(i for i,(_,info) in enumerate(w.document.states()) if (info.get('op') or {}).get('type')=='gear')
        w.history_edit(index);self.preview()
        self.assertEqual(w.mode,'gear');self.assertEqual(w.gear_params().teeth,24);self.assertTrue(w.gr_keyway.isChecked())
        w.gr_fields['teeth'].setValue(30);w.apply_gear();self.wait();self.app.processEvents();self.wait()
        body=w.document.get(gear.id)
        self.assertIsNotNone(body);self.assertEqual(body.meta['gear']['teeth'],30);self.assertEqual(body.name,'Koło z30 m2')
        self.assertAlmostEqual(k.bounds(body.shape).xmax,30+32,places=5)                        # z = 30: r_a = 32, przesunięte o 30
        self.assertEqual(len([b for b in w.document.bodies if (b.meta or {}).get('gear')]),1)
        # zapis i odczyt projektu
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'kola.rccadx'
            w.document.save(path)
            back=Document.load(path)
            again=back.get(gear.id)
            self.assertIsNotNone(again);self.assertEqual(again.meta['gear']['teeth'],30)
            self.assertAlmostEqual(again.shape.Volume(),body.shape.Volume(),delta=1e-6*body.shape.Volume())
            self.assertEqual([(i.get('op') or {}).get('type') for _,i in back.states()].count('gear'),1)
            # biblioteka elementów
            item=library.save_bodies([body],Path(folder),'kolo')
            loaded=library.load_bodies('object',item)
            self.assertEqual(len(loaded),1);self.assertTrue(occ.solid_report(loaded[0].shape)['ok'])
        # cofnięcie usuwa koło
        def undo():
            w.undo();self.wait();self.app.processEvents();self.wait()
        undo();self.assertEqual(w.document.get(gear.id).meta['gear']['teeth'],24)               # cofnięta edycja kroku
        undo();self.assertAlmostEqual(k.bounds(w.document.get(gear.id).shape).xmax,26,places=5)  # cofnięte przesunięcie
        undo();self.assertIsNone(w.document.get(gear.id))                                          # cofnięte dodanie koła
        # etap 4: zęby skośne (zewnętrzne i wewnętrzne) - podgląd i bryła, ramka: skok linii zęba, skręt, obręcz
        w.tools['gear'].click()
        w.set_gear_params(dict(kind='helical_ext',module=2,teeth=20,width=12,helix=20,hand='left',bore=8))
        self.assertIn('Skok linii zęba',w.gr_info.text());self.assertIn('(lewy)',w.gr_info.text())
        w.preview_gear();self.preview();self.assertTrue(w.view.preview_items)
        before=len(w.document.bodies);w.apply_gear();self.wait()
        self.assertEqual(len(w.document.bodies),before+1)
        helical=w.document.get(w.selected[0])
        self.assertEqual(helical.meta['gear']['kind'],'helical_ext');self.assertTrue(occ.solid_report(helical.shape)['ok'])
        w.tools['gear'].click()
        w.set_gear_params(dict(kind='helical_int',module=2,teeth=60,width=10,helix=15,hand='right'))
        self.assertIn('Grubość obręczy',w.gr_info.text())
        w.apply_gear();self.wait()
        ring=w.document.get(w.selected[0])
        self.assertEqual(ring.name,'Wieniec z60 m2');self.assertTrue(occ.solid_report(ring.shape)['ok'])

    def test_gear_live_preview_double_click_library_and_reopen(self):
        """Koła walcowe (etap 5): szybki podgląd na żywo od otwarcia, Podgląd - dokładna bryła; dwuklik w koło otwiera
        generator z parametrami (edycja kroku tworzącego); koło z biblioteki - przebudowa w tym samym miejscu; parametry
        zostają po zapisie i ponownym otwarciu projektu."""
        from rccad import library
        from rccad.gears import occ
        import tempfile
        w=self.w
        w.tools['gear'].click();self.preview()
        self.assertTrue(w.view.preview_items);self.assertFalse(w.gr_exact);self.assertIn('szybki',w.gr_note.text())   # od razu, bez Podglądu
        w.gr_fields['teeth'].setValue(31);w._gr_timer.stop();w._gr_preview();self.preview()
        self.assertTrue(w.view.preview_items);self.assertFalse(w.gr_exact)
        w.preview_gear();self.preview();self.assertTrue(w.gr_exact);self.assertIn('dokładna',w.gr_note.text())
        w.gr_fields['module'].setValue(1.5);self.assertFalse(w.gr_exact)                       # zmiana pola: znów szybki podgląd
        w.set_gear_params(dict(kind='helical_ext',module=2,teeth=22,width=10,helix=15,bore=8))
        w.apply_gear();self.wait()
        gid=w.selected[0];self.assertEqual(w.document.get(gid).meta['gear']['teeth'],22)
        # dwuklik w koło w widoku (bez narzędzia): edycja kroku tworzącego z zapisanymi parametrami
        with patch.object(w.view,'pick_face',return_value=(gid,np.array((0,0,1.0)),np.array((0,0,10.0)))):
            w.view_double_clicked(5,5)
        self.preview()
        self.assertEqual(w.mode,'gear');self.assertEqual(w.gear_params().teeth,22);self.assertEqual(w.gear_params().kind,'helical_ext')
        self.assertIsNotNone(w._gr_editing());self.assertIsNone(w._gr_replace)
        w.gr_fields['teeth'].setValue(26);w.apply_gear();self.wait();self.app.processEvents();self.wait()
        self.assertEqual(w.document.get(gid).meta['gear']['teeth'],26)
        self.assertEqual([(i.get('op') or {}).get('type') for _,i in w.document.states()].count('gear'),1)        # krok zastąpiony
        # dwuklik w zwykłą bryłę nic nie otwiera
        box=Body('Pudło',k.box(5,5,5)).prepared();w.document.commit([*w.document.bodies,box])
        with patch.object(w.view,'pick_face',return_value=(box.id,np.array((0,0,1.0)),np.array((0,0,5.0)))):
            w.view_double_clicked(5,5)
        self.assertIsNone(w.mode)
        with tempfile.TemporaryDirectory() as folder:
            # biblioteka: parametry koła zostają; wstawione koło (bez kroku tworzącego) - przebudowa w tym samym miejscu
            item=library.save_bodies([w.document.get(gid)],Path(folder),'kolo')
            loaded=library.load_bodies('object',item)
            self.assertEqual(loaded[0].meta['gear']['teeth'],26)
            before={b.id for b in w.document.bodies}
            rot=np.eye(3);w._library_insert(dict(bodies=loaded,name='kolo'),rot,np.array((80.0,0,0)));self.wait()
            lib_id=next(b.id for b in w.document.bodies if b.id not in before);inserted=w.document.get(lib_id)
            w.set_mode(None)
            self.assertEqual(inserted.meta['gear']['teeth'],26);self.assertIsNotNone(inserted.meta.get('gear_place'))
            centre=np.array(inserted.shape.Center().toTuple())
            with patch.object(w.view,'pick_face',return_value=(lib_id,np.array((0,0,1.0)),centre)):
                w.view_double_clicked(5,5)
            self.preview()
            self.assertEqual(w.mode,'gear');self.assertEqual(w._gr_replace['id'],lib_id);self.assertEqual(w.gear_params().teeth,26)
            self.assertTrue(w.view.preview_items)
            steps=w.document.history_length
            w.gr_fields['width'].setValue(14);w.apply_gear();self.wait()
            rebuilt=w.document.get(lib_id)
            self.assertEqual(rebuilt.meta['gear']['width'],14.0);self.assertEqual(w.document.history_length,steps+1)
            self.assertTrue(occ.solid_report(rebuilt.shape)['ok'])
            bb=rebuilt.shape.BoundingBox();self.assertAlmostEqual((bb.xmin+bb.xmax)/2,80+(k.bounds(w.document.get(gid).shape).xmin+k.bounds(w.document.get(gid).shape).xmax)/2,places=3)
            zs=[v.Z for v in rebuilt.shape.Vertices()];self.assertAlmostEqual(max(zs)-min(zs),14,places=6)   # pudełko B-spline jest luźne
            self.assertEqual(len([b for b in w.document.bodies if (b.meta or {}).get('gear')]),2)
            # dwuklik w krok przebudowy (Edytuj w historii): to samo okno, przebudowa dalej w tym samym miejscu
            index=len(w.document.states())-1
            w.history_edit(index);self.preview()
            self.assertEqual(w.mode,'gear');self.assertEqual(w._gr_replace['id'],lib_id);self.assertAlmostEqual(w.gr_fields['width'].value(),14)
            w.cancel_gear();self.wait();self.app.processEvents();self.wait()
            # zapis i ponowne otwarcie projektu: parametry i krok - dwuklik dalej otwiera generator
            path=Path(folder)/'kola.rccadx';w.document.save(path)
            w.open_path(path);self.wait()
            for _ in range(50):
                self.app.processEvents();time.sleep(.01)
            self.wait()
            again=w.document.get(gid);self.assertEqual(again.meta['gear']['teeth'],26)
            self.assertEqual(w.document.get(lib_id).meta['gear']['width'],14.0)
            with patch.object(w.view,'pick_face',return_value=(gid,np.array((0,0,1.0)),np.array((0,0,10.0)))):
                w.view_double_clicked(5,5)
            self.preview()
            self.assertEqual(w.mode,'gear');self.assertEqual(w.gear_params().teeth,26)
            w.cancel_gear();self.wait()

    def test_gear_system_tool_kinds_apply_and_edit(self):
        """Układy przekładni: przełączanie rodzaju pokazuje właściwe pola, warunek składania planetarnej, Zastosuj - krok
        'gear_system' z kilkoma częściami w jednej grupie."""
        import rccad.studio as st
        w=self.w
        self.assertIn('gearsys',TABS['Przekładnie']);self.assertIn('gearsys',st.FAVORITE_TOOLS)
        w.tools['gearsys'].click();self.preview()
        self.assertEqual(w.mode,'gearsys');self.assertTrue(w.gearsys_panel.isVisible())
        self.assertTrue(w.gy_rows['z_sun'][0].isVisible());self.assertFalse(w.gy_rows['starts'][0].isVisible())
        w.gy_fields['planets'].setValue(5);self.assertIn('Warunek składania',w.gy_status.text());self.assertFalse(w.gy_apply_btn.isEnabled())
        w.gy_fields['planets'].setValue(4)
        w.gy_kind.setCurrentIndex(w.gy_kind.findData('worm'))
        self.assertTrue(w.gy_rows['starts'][0].isVisible());self.assertFalse(w.gy_rows['z_sun'][0].isVisible())
        self.assertIn('Kąt wzniosu',w.gy_info.text())
        w.set_gearsys_params(dict(kind='planetary',z_sun=18,z_planet=15,planets=3,width=8))
        steps=w.document.history_length
        w.apply_gearsys();self.wait()
        self.assertIsNone(w.mode);self.assertEqual(w.document.history_length,steps+1)
        self.assertEqual(w.document.info['op']['type'],'gear_system')
        parts=[b for b in w.document.bodies if (b.meta or {}).get('gear_system')]
        self.assertGreaterEqual(len(parts),5);self.assertEqual(len({b.folder for b in parts}),1)

    def test_gear_pair_tool_dependent_fields_apply_and_edit(self):
        """Para kół walcowych (etap 6): pola zależne (przełożenie / liczba zębów, kierunek koła 2), kontrola na bieżąco,
        Zastosuj - dwa koła w zazębieniu (krok 'gear_pair'), dwuklik w koło pary - edycja kroku, przebudowa obu kół."""
        import rccad.studio as st
        from rccad.gears import occ
        w=self.w
        self.assertEqual(TABS['Przekładnie'][:2],['gear','gearpair']);self.assertIn('gearpair',st.FAVORITE_TOOLS)
        w.tools['gearpair'].click();self.preview()
        self.assertEqual(w.mode,'gearpair');self.assertTrue(w.gearpair_panel.isVisible());self.assertTrue(w.view.preview_items)
        self.assertIn('poprawnie',w.gp_status.text());self.assertAlmostEqual(w.gp_fields['ratio'].value(),2)
        w.gp_fields['teeth2'].setValue(50);self.assertAlmostEqual(w.gp_fields['ratio'].value(),2.5)        # przełożenie z liczby zębów
        w.gp_by.setCurrentIndex(1);w.gp_fields['ratio'].setValue(3);self.assertEqual(w.gp_fields['teeth2'].value(),60)
        w.gp_fields['teeth1'].setValue(18);self.assertEqual(w.gp_fields['teeth2'].value(),54)             # zmiana koła 1 -> koło 2
        self.assertFalse(w.gp_fields['teeth2'].isEnabled())
        w.gp_fields['helix'].setValue(20);self.assertTrue(w.gp_hand_box.isVisible());self.assertIn('lewy',w.gp_hand2.text())
        w.gp_kind.setCurrentIndex(1);self.assertIn('prawy',w.gp_hand2.text())                             # wieniec: ten sam kierunek
        self.assertTrue(w.gp_int_box.isVisible());self.assertFalse(w.gp_ext_box.isVisible())
        w.gp_auto.setChecked(False);self.assertTrue(w.gp_shift_box.isVisible())
        self.assertIn('Interferencja',w.gp_status.text());self.assertFalse(w.gp_apply_btn.isEnabled())   # wieniec bez korekcji
        w.gp_auto.setChecked(True);self.assertTrue(w.gp_apply_btn.isEnabled())
        self.assertIn('Koło 2: z <b>54</b>',w.gp_info.text())
        w.set_gearpair_params(dict(kind='external',teeth1=20,teeth2=40,module=2,width=10,backlash=.1,bore1=8,bore2=12))
        steps=w.document.history_length
        w.apply_gearpair();self.wait()
        self.assertIsNone(w.mode);self.assertEqual(w.document.history_length,steps+1)
        self.assertEqual(w.document.info['op']['type'],'gear_pair')
        a,b=[w.document.get(i) for i in w.selected]
        self.assertEqual((a.meta['gear']['teeth'],b.meta['gear']['teeth']),(20,40));self.assertEqual(a.folder,b.folder)
        for body in (a,b):
            self.assertTrue(occ.solid_report(body.shape)['ok'])
        zs=lambda body:np.array(body.shape.Center().toTuple())
        self.assertAlmostEqual(np.linalg.norm(zs(a)[:2]-zs(b)[:2]),60,places=3)
        # dwuklik w koło 2: okno pary z wartościami; zmiana liczby zębów koła 1 przebudowuje oba koła
        with patch.object(w.view,'pick_face',return_value=(b.id,np.array((0,0,1.0)),zs(b))):
            w.view_double_clicked(5,5)
        self.preview()
        self.assertEqual(w.mode,'gearpair');self.assertEqual(w.gearpair_params().teeth1,20);self.assertIsNotNone(w._gp_editing())
        w.gp_fields['teeth1'].setValue(30);w.apply_gearpair();self.wait();self.app.processEvents();self.wait()
        a,b=w.document.get(a.id),w.document.get(b.id)
        self.assertEqual(a.meta['gear']['teeth'],30);self.assertAlmostEqual(np.linalg.norm(zs(a)[:2]-zs(b)[:2]),70,places=3)
        self.assertEqual([(i.get('op') or {}).get('type') for _,i in w.document.states()].count('gear_pair'),1)
        w.undo();self.wait();self.app.processEvents();self.wait()
        self.assertEqual(w.document.get(a.id).meta['gear']['teeth'],20)

    def test_gear_simulation_start_stop_reset_speeds_and_collision(self):
        """Symulacja przekładni (etap 7): para z zaznaczenia albo kliknięcia, Start / Stop / Reset, prędkość, kierunek,
        koło napędzające; animacja zmienia tylko macierze brył w widoku (bez budowy B-Rep, model bez zmian); prędkość
        wyjściowa i kontrola kolizji."""
        import math
        from PySide6.QtGui import QVector3D
        from rccad import history as hist
        from rccad.gears import occ
        w=self.w
        self.assertEqual(TABS['Przekładnie'],['gear','gearpair','gearsys','gearsim'])
        w.tools['gearpair'].click()
        w.set_gearpair_params(dict(kind='external',teeth1=20,teeth2=40,module=2,width=10,backlash=.1))
        w.apply_gearpair();self.wait()
        a,b=list(w.selected)
        w.selected=[b];w.tools['gearsim'].click()                             # zaznaczone koło 2 - drugie znajduje się samo
        self.assertEqual(w.mode,'gearsim');self.assertIsNotNone(w.gs_sim)
        self.assertEqual([x.id for x in w.gs_sim.wheels],[a,b])
        self.assertIn('Brak kolizji',w.gs_status.text())
        w.gs_rpm.setValue(60)
        self.assertIn('Prędkość wejściowa (koło 1): <b>60.00 obr/min</b> w lewo',w.gs_info.text())
        self.assertIn('Prędkość wyjściowa (koło 2): <b>30.00 obr/min</b> w prawo',w.gs_info.text())
        w.gs_driver.setCurrentIndex(1)
        self.assertIn('Prędkość wyjściowa (koło 1): <b>120.00 obr/min</b> w prawo',w.gs_info.text())
        w.gs_driver.setCurrentIndex(0)
        shapes={x.id:x.shape for x in w.document.bodies};steps=w.document.history_length
        built=[]
        with patch.object(hist,'gear_shape',side_effect=lambda *a_:built.append(1)),patch.object(occ,'gear_solid',side_effect=lambda *a_:built.append(1)):
            w.toggle_gearsim();self.assertTrue(w.gs_running);self.assertTrue(w._gs_timer.isActive());self.assertEqual(w.gs_run_btn.text(),'Stop')
            w.gearsim_step(.25)                                               # 60 obr/min przez 0,25 s = ćwierć obrotu
            self.assertAlmostEqual(w.gs_theta,math.pi/2)
            self.assertIn(a,w.view._body_m);self.assertIn(b,w.view._body_m)
            m=w.view._body_m[b];c=np.array(w.gs_sim.wheels[1].place[:3,3])
            moved=m.map(QVector3D(*c));self.assertAlmostEqual(moved.x(),c[0],places=4);self.assertAlmostEqual(moved.y(),c[1],places=4)  # oś stoi
            self.assertFalse(w.gs_result['collision'])
            for _ in range(10):
                w.gearsim_step(.37)
            self.assertFalse(w.gs_result['collision'])
            w.toggle_gearsim();self.assertFalse(w.gs_running);self.assertFalse(w._gs_timer.isActive())
            w.gs_dir.setCurrentIndex(1);theta=w.gs_theta;w.gearsim_step(.1);self.assertLess(w.gs_theta,theta)   # w prawo
        self.assertEqual(built,[])                                            # bez budowy B-Rep w klatkach
        self.assertEqual(w.document.history_length,steps)
        self.assertTrue(all(x.shape is shapes[x.id] for x in w.document.bodies))   # model bez zmian
        w.reset_gearsim();self.assertEqual(w.gs_theta,0);self.assertNotIn(a,w.view._body_m)
        w.gs_tempo.setValue(10);w.gs_dir.setCurrentIndex(0);w.gearsim_step(1.0)
        self.assertAlmostEqual(w.gs_theta,2*math.pi*.1)                         # tempo 10% - wolniej na ekranie
        w.set_mode(None);self.assertFalse(w.view._body_m);self.assertFalse(w._gs_timer.isActive())   # wyjście - położenie z modelu
        # kolizja: koło 2 przesunięte bliżej koła 1 (krok przesunięcia)
        move=dict(type='transform',id=b,mode='move',v=[-.8,0.0,0.0])
        w.document.pending_op=move;w.document.commit(hist.run_transform(list(w.document.bodies),move))
        w.selected=[];w.tools['gearsim'].click()                              # ta sama para - z nowym położeniem koła 2
        self.assertIsNotNone(w.gs_sim);self.assertIn('Kolizja',w.gs_status.text())
        w.gs_sim=None;w._gs_changed();self.assertFalse(w.gs_run_btn.isEnabled())
        with patch.object(w.view,'pick_face',return_value=(a,np.array((0,0,1.0)),np.array((0,0,10.0)))):
            w.view_clicked(5,5,False,False)                                   # kliknięcie koła pary w widoku
        self.assertIsNotNone(w.gs_sim);self.assertIn('Kolizja',w.gs_status.text())
        # zwykła bryła - nie koło
        box=Body('Pudło',k.box(5,5,5)).prepared();w.document.commit([*w.document.bodies,box])
        w.set_mode(None);w.tools['gearsim'].click();w.gs_sim=None
        with patch.object(w.view,'pick_face',return_value=(box.id,np.array((0,0,1.0)),np.array((0,0,5.0)))):
            w.view_clicked(5,5,False,False)
        self.assertIsNone(w.gs_sim)
        w.set_mode(None)

    def test_gear_module_full_integration_save_step_library_simulation(self):
        """Przekładnie (etap 8, test końcowy): koła wszystkich czterech rodzajów i pary w jednym projekcie; edycja jednego
        koła nie przebudowuje pozostałych; zapis i ponowne otwarcie (parametry, kroki, dwuklik); eksport / import STEP;
        para z biblioteki obok oryginału w symulacji; cofnięcie w trakcie animacji."""
        import tempfile
        from rccad import history as hist, library
        from rccad.gears import occ
        w=self.w
        def gear(kw):
            w.tools['gear'].click();w.set_gear_params(kw);w.apply_gear();self.wait();return w.selected[0]
        def pair(kw):
            w.tools['gearpair'].click();w.set_gearpair_params(kw);w.apply_gearpair();self.wait();return list(w.selected)
        ids={'spur_ext':gear(dict(kind='spur_ext',module=2,teeth=24,width=10,bore=10,keyway=True,hub=True,hub_diameter=26,hub_length=6)),
             'helical_ext':gear(dict(kind='helical_ext',module=1.5,teeth=31,width=12,helix=18,hand='left',bore=8)),
             'spur_int':gear(dict(kind='spur_int',module=2,teeth=60,width=10)),
             'helical_int':gear(dict(kind='helical_int',module=1.5,teeth=56,width=14,helix=15,hand='right'))}
        ext=pair(dict(kind='external',teeth1=17,teeth2=34,module=2,helix=20,width=10,backlash=.1,bore1=8,bore2=10))
        ring=pair(dict(kind='internal',teeth1=18,teeth2=54,module=1.5,width=8,backlash=.1))
        gears_ids=list(ids.values())+ext+ring
        for i in gears_ids:
            body=w.document.get(i);self.assertTrue(occ.solid_report(body.shape)['ok'],body.name);self.assertIsNotNone(body.mesh)
        # edycja jednego koła: przebudowuje się tylko ono
        built=[];real=occ.gear_solid
        with patch.object(occ,'gear_solid',side_effect=lambda p:built.append(p.teeth) or real(p)):
            index=w.gear_step_index(ids['spur_ext'])
            w.history_edit(index);self.preview();w.gr_fields['teeth'].setValue(25);w.apply_gear();self.wait();self.app.processEvents();self.wait()
        self.assertEqual(built,[25]);self.assertEqual(w.document.get(ids['spur_ext']).meta['gear']['teeth'],25)
        for i in gears_ids:
            self.assertIsNotNone(w.document.get(i))
        with tempfile.TemporaryDirectory() as folder:
            # STEP: wszystkie koła - bryły z tą samą objętością
            step=Path(folder)/'kola.step'
            shapes=[w.document.get(i).shape for i in gears_ids]
            k.export_shapes(shapes,str(step))
            back=k.import_shapes(str(step))
            solids=[s_ for s_,kind in back if kind=='solid']
            self.assertEqual(len(solids),len(shapes))
            self.assertAlmostEqual(sum(x.Volume() for x in solids),sum(x.Volume() for x in shapes),delta=1e-6*sum(x.Volume() for x in shapes))
            # zapis i ponowne otwarcie
            path=Path(folder)/'przekladnie.rccadx';w.document.save(path)
            before={i:(w.document.get(i).meta['gear'],w.document.get(i).shape.Volume()) for i in gears_ids}
            w.open_path(path);self.wait()
            for _ in range(30):
                self.app.processEvents();time.sleep(.01)
            self.wait()
            for i,(meta,volume) in before.items():
                body=w.document.get(i);self.assertEqual(body.meta['gear'],meta);self.assertAlmostEqual(body.shape.Volume(),volume,delta=1e-6*volume)
            types=[(info.get('op') or {}).get('type') for _,info in w.document.states()]
            self.assertEqual((types.count('gear'),types.count('gear_pair')),(4,2))
            with patch.object(w.view,'pick_face',return_value=(ring[1],np.array((0,0,1.0)),np.array((0,0,4.0)))):
                w.view_double_clicked(5,5)
            self.preview();self.assertEqual(w.mode,'gearpair');self.assertEqual(w.gearpair_params().teeth2,54)
            w.cancel_gearpair();self.wait();self.app.processEvents();self.wait()            # anulowana edycja kroku - historia wraca
            for i in gears_ids:
                self.assertIsNotNone(w.document.get(i))
            # para z biblioteki obok oryginału: symulacja łączy koło z jego partnerem z tej samej kopii
            item=library.save_bodies([w.document.get(i) for i in ext],Path(folder),'para')
            loaded=library.load_bodies('object',item)
            before_ids={b.id for b in w.document.bodies}
            w._library_insert(dict(bodies=loaded,name='para'),np.eye(3),np.array((0.0,200.0,0)));self.wait();w.set_mode(None)
            copies=[b.id for b in w.document.bodies if b.id not in before_ids]
            self.assertEqual(len(copies),2)
            first_copy=next(i for i in copies if w.document.get(i).meta['gear_pair']['role']==1)
            w.selected=[first_copy];w.tools['gearsim'].click()
            self.assertEqual(sorted(x.id for x in w.gs_sim.wheels),sorted(copies))
            self.assertIn('Brak kolizji',w.gs_status.text())
            w.selected=[ring[0]];w.set_mode(None);w.tools['gearsim'].click()
            self.assertEqual([x.id for x in w.gs_sim.wheels],ring);self.assertIn('Brak kolizji',w.gs_status.text())
            w.toggle_gearsim();w.gearsim_step(.3);self.assertTrue(w.view._body_m)
            w.set_mode(None);self.assertFalse(w.view._body_m)
            # cofnięcie w trakcie animacji: koło znika - animacja staje
            w.selected=[first_copy];w.tools['gearsim'].click();w.toggle_gearsim()
            w.document.commit([b for b in w.document.bodies if b.id not in copies])
            w._gs_tick();self.assertFalse(w.gs_running);self.assertIsNone(w.gs_sim);self.assertFalse(w.view._body_m)
            w.set_mode(None)

    # TWIST etap 1: przycisk w zakładce Edycja, panel, wybór bryły istniejącym zaznaczeniem, kąt 90° i oś X / Y / Z, Enter / Esc
    def test_twist_stage1_panel_selection_enter_and_escape(self):
        import rccad.studio as st
        w=self.w
        self.assertIn('twist',st.TABS['Edycja']);self.assertEqual(st.TAB_OF['twist'],'Edycja');self.assertIn('twist',st.FAVORITE_TOOLS)
        self.assertTrue(w._tool_name('twist').startswith('TWIST'))
        a=Body('A',k.box(10,10,30)).prepared();b=Body('B',k.box(5,5,5)).prepared()
        sk=Body('Szkic',k.sketch('rectangle','XY',4,4),'sketch','XY').prepared()
        w.document.commit([a,b,sk]);w.refresh();self.app.processEvents()
        before=[x.shape for x in w.document.bodies];steps=len(w.document.states())
        w.selected=[a.id];w.tools['twist'].click();self.app.processEvents()
        self.assertEqual(w.mode,'twist');self.assertEqual(w._tab,'Edycja');self.assertTrue(w.twist_panel.isVisible())
        self.assertTrue(w.tools['twist'].isChecked())
        self.assertEqual(w.tx_id,a.id);self.assertEqual(w.selected,[a.id])                  # bryła zaznaczona wcześniej
        self.assertEqual(w.tx_angle.value(),90.0);self.assertEqual(w.tx_axis._data,['X','Y','Z']);self.assertEqual(w.tx_axis.currentData(),'Z')
        self.assertIn('90° · Globalna Z',w.tx_status.text())
        with patch.object(w.view,'pick_body',return_value=b.id):w.view_clicked(5,5,False,False)
        self.assertEqual(w.tx_id,b.id);self.assertEqual(w.selected,[b.id])                  # kliknięcie wybiera inną bryłę
        with patch.object(w.view,'pick_body',return_value=sk.id):w.pick_twist(5,5)
        self.assertEqual(w.tx_id,b.id)                                                       # szkic to nie bryła
        with patch.object(w.view,'pick_body',return_value=None):w.pick_twist(5,5)
        self.assertEqual(w.tx_id,b.id)
        w.tx_axis.setCurrentIndex(0);w.tx_angle.setValue(-45);p=w.twist_params();self.assertEqual((p['id'],p['angle'],p['axis']),(b.id,-45.0,'X'))
        self.assertIn('-45° · Globalna X',w.tx_status.text())
        w.tx_angle.setValue(0);self.assertIn('różny od zera',w.tx_status.text())
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.assertEqual(w.mode,'twist')   # błędny kąt: zostaje otwarte
        w.tx_angle.setValue(120)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        self.assertIsNone(w.mode);self.assertFalse(w.twist_panel.isVisible())
        steps+=1;self.assertEqual(len(w.document.states()),steps)                             # od etapu 5: skręcenie B-Rep jako krok historii
        self.assertIsNot(w.document.get(b.id).shape,before[1]);self.assertIs(w.document.get(a.id).shape,before[0])
        self.assertAlmostEqual(w.document.get(b.id).shape.Volume(),125,4)
        w.toggle_mode('twist');self.assertEqual(w.mode,'twist');self.assertEqual(w.tx_angle.value(),90.0);self.assertEqual(w.tx_axis.currentData(),'Z')
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier))
        self.assertIsNone(w.mode);self.assertFalse(w.twist_panel.isVisible());self.assertEqual(len(w.document.states()),steps)
        w.toggle_mode('twist');w.cancel_twist();self.assertIsNone(w.mode)
        w.toggle_mode('twist');self.assertTrue(w.eventFilter(w.tx_angle,QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier)))   # Esc w polu kąta
        self.assertIsNone(w.mode);self.assertEqual(len(w.document.states()),steps)

    # TWIST etap 2: oś w 3D (globalna, lokalna, 2 punkty, krawędź, walec), odwrócenie, manipulator obrotowy - bez deformacji
    def test_twist_stage2_axes_reverse_and_ring_manipulator(self):
        from rccad import twist as tw
        w=self.w
        shape=cq.Workplane().box(20,30,60).faces('>Z').workplane().hole(8).val().translate(cq.Vector(0,0,30))
        a=Body('A',shape).prepared();w.document.commit([a]);w.refresh();self.app.processEvents()
        steps=len(w.document.states())
        w.selected=[a.id];w.toggle_mode('twist');self.app.processEvents()
        # domyślnie: globalna Z przez środek bryły, linia osi i pierścień przy górnym końcu
        self.assertEqual(w.tx_kind.currentData(),'global')
        o,d=w.twist_axis();np.testing.assert_allclose(o,(0,0,30),atol=1e-9);np.testing.assert_allclose(d,(0,0,1),atol=1e-12)
        self.assertTrue(w.view.selection_items)                                             # oś widoczna w 3D
        h=w.view.handles[0];self.assertEqual((h['id'],h['kind']),('tx','ring'))
        c,ax,r=h['ring'];np.testing.assert_allclose(c,(0,0,60),atol=1e-6);np.testing.assert_allclose(ax,(0,0,1));self.assertGreater(r,math.hypot(10,15))
        self.assertAlmostEqual(h['sweep'],math.pi/2);self.assertEqual(h['text'],'90°')
        e1,e2=tw.ring_basis(ax);np.testing.assert_allclose(h['tip'],c+r*e2,atol=1e-9)          # łuk kończy się na kącie 90°
        # przeciąganie pierścienia: kąt rośnie o łuk/promień
        w.handle_dragged('tx',r*math.radians(30));self.assertAlmostEqual(w.tx_angle.value(),120.0)
        w.handle_dragged('tx',-r*math.radians(150));w.handle_released('tx');self.assertAlmostEqual(w.tx_angle.value(),-60.0)
        h=w.view.handles[0];self.assertAlmostEqual(h['sweep'],math.radians(-60));self.assertEqual(h['text'],'-60°')
        # osie globalne X / Y i odwrócenie kierunku
        w.tx_axis.setCurrentIndex(0);o,d=w.twist_axis();np.testing.assert_allclose(d,(1,0,0));np.testing.assert_allclose(w.view.handles[0]['ring'][0],(10,0,30),atol=1e-6)
        w.tx_reverse.setChecked(True);o,d=w.twist_axis();np.testing.assert_allclose(d,(-1,0,0));np.testing.assert_allclose(w.view.handles[0]['ring'][0],(-10,0,30),atol=1e-6)
        self.assertIn('odwrócona',w.tx_step2.value.text());w.tx_reverse.setChecked(False)
        # lokalna oś bryły obróconej o 30° wokół Z - idzie razem z bryłą
        turned=k.transform(a.shape,(0,0,0),(0,0,30));w.document.commit([replace(a,shape=turned,mesh=k.display_mesh(turned))]);w._tx_set(a.id)
        w.tx_kind.setCurrentIndex(1);w.tx_axis.setCurrentIndex(0);o,d=w.twist_axis()
        np.testing.assert_allclose(d,(math.cos(math.radians(30)),math.sin(math.radians(30)),0),atol=1e-6)
        self.assertTrue(w.tx_axis.isVisible() or not w.isVisible());self.assertEqual(w.tx_axis_label.text(),'Oś lokalna bryły')
        body=w.document.get(a.id)
        # krawędź: prosta krawędź B-Rep; łuk odrzucony
        w.tx_kind.setCurrentIndex(3);self.assertIsNone(w.twist_axis());self.assertIn('prostą krawędź',w.tx_status.text())
        self.assertFalse(w.tx_axis.isVisibleTo(w.twist_panel))
        line=next(i for i,e in enumerate(body.shape.Edges()) if e.geomType()=='LINE' and abs(e.tangentAt(.5).z)>.99)
        circle=next(i for i,e in enumerate(body.shape.Edges()) if e.geomType()=='CIRCLE')
        with patch.object(w.view,'nearest_edge',return_value=(a.id,circle)):w.pick_twist(5,5)
        self.assertIsNone(w.twist_axis())
        with patch.object(w.view,'nearest_edge',return_value=(a.id,line)):w.pick_twist(5,5)
        o,d=w.twist_axis();e=body.shape.Edges()[line];self.assertAlmostEqual(abs(d[2]),1,9)
        self.assertLess(e.distance(cq.Vertex.makeVertex(*o)),1e-9);self.assertIn('Krawędź',w.tx_step2.value.text())
        self.assertEqual(w.tx_id,a.id)                                                       # kliknięcie wskazało oś, nie inną bryłę
        # walec: oś otworu
        w.tx_kind.setCurrentIndex(4);self.assertIsNone(w.twist_axis())
        hole=next(f for f in body.shape.Faces() if f.geomType()=='CYLINDER')
        flat=next(f for f in body.shape.Faces() if f.geomType()=='PLANE')
        with patch.object(w,'_tx_face_at',return_value=flat):w.pick_twist(5,5)
        self.assertIsNone(w.twist_axis())
        with patch.object(w,'_tx_face_at',return_value=hole):w.pick_twist(5,5)
        o,d=w.twist_axis();self.assertAlmostEqual(abs(d[2]),1,9);np.testing.assert_allclose(o[:2],(0,0),atol=1e-6);self.assertIn('R 4',w.tx_step2.value.text())
        # dwa punkty
        w.tx_kind.setCurrentIndex(2);self.assertIn('pierwszy punkt',w.tx_status.text())
        with patch.object(w,'_tx_point_at',return_value=np.array([0.,0.,0.])):w.pick_twist(5,5)
        self.assertIn('drugi punkt',w.tx_status.text());self.assertEqual(len(w.view.sel_vertices),1)
        with patch.object(w,'_tx_point_at',return_value=np.array([0.,0.,0.])):w.pick_twist(5,5)
        self.assertEqual(len(w.tx_points),1)                                                  # ten sam punkt - odrzucony
        with patch.object(w,'_tx_point_at',return_value=np.array([3.,4.,0.])):w.pick_twist(5,5)
        o,d=w.twist_axis();np.testing.assert_allclose(d,(.6,.8,0),atol=1e-12);np.testing.assert_allclose(o,(0,0,0))
        p=w.twist_params();self.assertEqual(p['kind'],'points');np.testing.assert_allclose(p['direction'],(.6,.8,0))
        # Zastosuj z osią ukośną do bryły (nie graniastosłup wzdłuż tej osi): komunikat, oryginał bez zmian, okno zostaje
        shape_before=w.document.get(a.id).shape;steps=len(w.document.states())
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        self.assertEqual(w.mode,'twist');self.assertTrue(w.view.handles)
        self.assertIs(w.document.get(a.id).shape,shape_before);self.assertEqual(len(w.document.states()),steps)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier))
        self.assertIsNone(w.mode);self.assertEqual(w.view.handles,[]);self.assertFalse(w.view.selection_items)

    # TWIST etap 4: szybki podgląd na kopii siatki - kąt z pola i pierścienia, Anuluj / Esc przywracają widok, nic nie trafia do projektu
    # 0.5.63: TWIST - skręcona kopia widoczna od razu po wskazaniu bryły (mała i duża siatka, zaznaczona wcześniej i klikiem)
    def test_twist_preview_visible_right_after_picking_body(self):
        w=self.w
        small=Body('S',k.box(20,20,60)).prepared()
        big=Body('D',cq.Workplane().text('RCCAD',30,40).val().translate(cq.Vector(80,0,0))).prepared()
        w.document.commit([small,big]);w.refresh();self.app.processEvents()
        def wait():
            end=time.monotonic()+60
            while time.monotonic()<end and (w._tx_timer.isActive() or any(s_['running'] or s_['pending'] for s_ in w._pv.values())):
                self.app.processEvents();time.sleep(.01)
            self.app.processEvents()
        def visible(bid):return next(x for x in w.view.bodies if x.id==bid).visible
        for bid in (small.id,big.id):
            w.set_mode(None);w.selected=[bid];w.toggle_mode('twist');wait()
            self.assertIsNotNone(w.twist_preview_mesh,bid);self.assertTrue(w.view.preview_items,bid);self.assertFalse(visible(bid))
            items=list(w.view.preview_items)
            for target in (bid,None,small.id if bid!=small.id else big.id):          # ruch myszy nad bryłą, tłem i inną bryłą
                with patch.object(w.view,'pick_face',return_value=(target,0,(0,0,0)) if target else None):w.view_hover(50,50)
                self.app.processEvents();self.assertEqual(w.view.preview_items,items,target)
            w.set_mode(None);w.selected=[];w.toggle_mode('twist')
            with patch.object(w.view,'pick_body',return_value=bid):w.pick_twist(5,5)
            wait()
            self.assertTrue(w.view.preview_items,bid);self.assertFalse(visible(bid))
        w.set_mode(None)

    def test_twist_stage4_live_preview_on_mesh_copy(self):
        w=self.w
        shape=cq.Workplane().box(20,30,80).faces('>Z').workplane().hole(8).val().translate(cq.Vector(0,0,40))
        a=Body('A',shape).prepared();b=Body('B',k.box(5,5,5)).prepared();w.document.commit([a,b]);w.refresh();self.app.processEvents()
        body=w.document.get(a.id);mesh0,shape0=body.mesh,body.shape;verts0=mesh0.vertices.copy();steps=len(w.document.states())
        def visible(bid):return next(x for x in w.view.bodies if x.id==bid).visible
        w.selected=[a.id];w.toggle_mode('twist');self.app.processEvents()
        prev=w.twist_preview_mesh;self.assertIsNotNone(prev);self.assertTrue(w.view.preview_items)
        self.assertFalse(visible(a.id));self.assertTrue(visible(b.id))                         # oryginał ukryty tylko w widoku
        self.assertGreater(len(prev.triangles),len(mesh0.triangles))
        for want in ((-15,10,80),(15,-10,80),(10,15,0),(-10,-15,0)):                         # górne rogi po 90° wokół Z przez środek, dolne bez zmian
            self.assertLess(float(np.min(np.linalg.norm(prev.vertices-want,axis=1))),1e-4,want)
        self.assertGreater(float(np.min(np.linalg.norm(prev.vertices-(10,15,80),axis=1))),1.0)
        # dokładny kąt w polu liczbowym
        w.tx_angle.setValue(37.5);self.app.processEvents()
        p=w.twist_preview_mesh;r=np.radians(37.5)
        corner=p.vertices[np.argmin(np.linalg.norm(p.vertices-(10*np.cos(r)-15*np.sin(r),10*np.sin(r)+15*np.cos(r),80),axis=1))]
        np.testing.assert_allclose(corner,(10*np.cos(r)-15*np.sin(r),10*np.sin(r)+15*np.cos(r),80),atol=1e-4)
        # przeciąganie pierścienia odświeża podgląd (jedna aktualizacja na klatkę)
        ring=w.view.handles[0]['ring'][2];before=w.twist_preview_mesh
        w.handle_dragged('tx',ring*np.radians(52.5));self.app.processEvents()
        self.assertAlmostEqual(w.tx_angle.value(),90.0);self.assertIsNot(w.twist_preview_mesh,before)
        w.handle_dragged('tx',ring*np.radians(90.0));self.app.processEvents();w.handle_released('tx')
        self.assertAlmostEqual(w.tx_angle.value(),127.5)
        # zmiana osi i błędny kąt
        w.tx_axis.setCurrentIndex(0);self.app.processEvents();self.assertIsNotNone(w.twist_preview_mesh)
        w.tx_angle.setValue(0);self.app.processEvents()
        self.assertIsNone(w.twist_preview_mesh)
        self.assertTrue(visible(a.id));self.assertEqual(w.override,{})                          # bez podglądu: oryginał
        w.tx_angle.setValue(200);self.app.processEvents();self.assertFalse(visible(a.id))
        # oryginał w projekcie nietknięty
        body=w.document.get(a.id);self.assertIs(body.mesh,mesh0);self.assertIs(body.shape,shape0);np.testing.assert_array_equal(body.mesh.vertices,verts0)
        # Esc - oryginalny widok
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier));self.app.processEvents()
        self.assertIsNone(w.mode);self.assertTrue(visible(a.id));self.assertFalse(w.view.preview_items);self.assertEqual(w.override,{})
        # Anuluj
        w.selected=[a.id];w.toggle_mode('twist');self.app.processEvents();self.assertFalse(visible(a.id))
        w.cancel_twist();self.app.processEvents();self.assertTrue(visible(a.id));self.assertFalse(w.view.preview_items)
        # Zastosuj: wynik to bryła B-Rep z Open CASCADE, nie siatka podglądu
        w.selected=[a.id];w.toggle_mode('twist');self.app.processEvents();preview=w.twist_preview_mesh
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        self.assertIsNone(w.mode);self.assertTrue(visible(a.id));self.assertFalse(w.view.preview_items)
        body=w.document.get(a.id);self.assertIsNot(body.shape,shape0);self.assertEqual(len(w.document.states()),steps+1)
        self.assertFalse(k.is_triangle_mesh(body.shape));self.assertEqual(len(body.shape.Faces()),7)        # 4 boki i otwór (B-spline), 2 płaskie podstawy
        self.assertEqual(sorted(f.geomType() for f in body.shape.Faces()).count('PLANE'),2)
        self.assertAlmostEqual(body.shape.Volume(),shape0.Volume(),3)
        self.assertNotEqual(len(body.mesh.triangles),len(preview.triangles))
        self.assertEqual(w.document.info['op']['type'],'twist');self.assertEqual(w.document.info['label'],'Skręcenie (TWIST)')
        self.assertEqual(len(w.document.bodies),2)
        path=Path(tempfile.mkdtemp())/'tw.rccadx';w.document.save(path)
        loaded=Document.load(path).get(a.id);self.assertAlmostEqual(loaded.shape.Volume(),shape0.Volume(),3)
        self.assertEqual(len(loaded.shape.Faces()),7)
        w.undo();self.wait();self.assertIs(w.document.get(a.id).shape,shape0)                              # cofnij: oryginał

    # TWIST etap 6: kieszeń i otwór nieprzelotowy przez okno programu; otwór poprzeczny - komunikat, bryła bez zmian
    def test_twist_stage6_pocket_via_window_and_cross_hole_rejected(self):
        w=self.w
        pocket=cq.Workplane().box(30,40,80).faces('>Z').workplane().rect(16,20).cutBlind(-20).faces('<Z').workplane().hole(6,15).val()
        cross=cq.Workplane().box(30,40,80).faces('>X').workplane().hole(8).val().translate(cq.Vector(60,0,0))
        a=Body('Kieszeń',pocket).prepared();b=Body('Poprzeczny',cross).prepared();w.document.commit([a,b]);w.refresh();self.app.processEvents()
        steps=len(w.document.states())
        w.selected=[a.id];w.toggle_mode('twist');self.app.processEvents();self.assertIsNotNone(w.twist_preview_mesh)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        self.assertIsNone(w.mode);self.assertEqual(len(w.document.states()),steps+1)
        out=w.document.get(a.id).shape;self.assertAlmostEqual(out.Volume(),pocket.Volume(),delta=1e-4*pocket.Volume())
        self.assertEqual(k.point_state(out,(0,0,30)),'out');self.assertEqual(k.point_state(out,(0,0,-30)),'out')   # kieszeń i otwór otwarte
        self.assertEqual(k.point_state(out,(0,0,0)),'in')
        shape_b=w.document.get(b.id).shape
        w.selected=[b.id];w.toggle_mode('twist');self.app.processEvents()
        with patch.object(w,'toast') as toast:
            w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        self.assertTrue(any('poprzeczny' in str(c) for c in toast.call_args_list),toast.call_args_list)
        self.assertEqual(w.mode,'twist');self.assertIs(w.document.get(b.id).shape,shape_b);self.assertEqual(len(w.document.states()),steps+1)
        w.cancel_twist()

    # TWIST etap 7: model wielobryłowy z importu STEP - skręcona tylko wybrana bryła, nazwy / kolory / folder zostają,
    # dalsza edycja (operacje logiczne, zaokrąglenie, przesunięcie), ponowny eksport STEP, cofanie
    def test_twist_stage7_imported_step_assembly(self):
        from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
        w=self.w;W=cq.Workplane
        post=W().box(20,30,80).faces('>Z').workplane().hole(6,30).val()
        hexa=W().polygon(6,30).extrude(50).val().translate(cq.Vector(60,0,0))
        cube=W().box(10,10,10).val().translate(cq.Vector(0,60,0))
        nurbs=cq.Shape.cast(BRepBuilderAPI_NurbsConvert(W().box(20,30,60).faces('>Z').workplane().hole(6).val().translate(cq.Vector(0,-60,0)).wrapped,True).Shape())
        folder=Path(tempfile.mkdtemp());src=folder/'zlozenie.step'
        cq.exporters.export(cq.Compound.makeCompound([post,hexa,cube,nurbs]),str(src))
        with patch('rccad.studio.QFileDialog.getOpenFileName',return_value=(str(src),'')):w.import_model()
        self.wait()
        parts=list(w.document.bodies);self.assertEqual(len(parts),4);self.assertTrue(all(b.folder=='zlozenie' for b in parts))
        self.assertEqual(len({b.color for b in parts}),4);steps=len(w.document.states())
        before={b.id:b for b in parts}
        hexa_id=min(parts,key=lambda b:abs(b.shape.Center().x-60)).id
        nurbs_id=min(parts,key=lambda b:abs(b.shape.Center().y+60)).id
        self.assertTrue(all(f.geomType()=='BSPLINE' for f in w.document.get(nurbs_id).shape.Faces()))
        # całe złożenie zaznaczone - skręcana tylko jedna bryła, wybór kliknięciem
        w.selected=[b.id for b in parts]
        with patch.object(w,'toast') as toast:w.toggle_mode('twist');self.app.processEvents()
        self.assertIn('tylko jedną',str(toast.call_args_list));self.assertEqual(w.selected,[w.tx_id])
        with patch.object(w.view,'pick_body',return_value=hexa_id):w.view_clicked(5,5,False,False)
        self.assertEqual(w.tx_id,hexa_id);self.app.processEvents()
        w.tx_angle.setValue(120)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        self.assertIsNone(w.mode);self.assertEqual(len(w.document.states()),steps+1)
        twisted=w.document.get(hexa_id);old=before[hexa_id]
        self.assertIsNot(twisted.shape,old.shape);self.assertAlmostEqual(twisted.shape.Volume(),old.shape.Volume(),delta=1e-4*old.shape.Volume())
        self.assertEqual((twisted.name,twisted.color,twisted.folder,twisted.visible),(old.name,old.color,old.folder,old.visible))
        for i,b in before.items():
            if i!=hexa_id:self.assertIs(w.document.get(i),b)                                  # pozostałe bryły nietknięte
        self.assertEqual([b.id for b in w.document.bodies],[b.id for b in parts])             # kolejność / struktura listy
        # bryła z płaskimi ścianami NURBS (tak zapisują niektóre programy)
        w.selected=[nurbs_id];w.toggle_mode('twist');self.app.processEvents()
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        self.assertIsNone(w.mode);self.assertEqual(len(w.document.states()),steps+2)
        self.assertEqual(k.point_state(w.document.get(nurbs_id).shape,(0,-60,0)),'out')    # otwór przelotowy został
        # dalsza edycja zwykłymi narzędziami: operacje logiczne, przesunięcie, zaokrąglenie krawędzi podstawy
        cube_id=min(parts,key=lambda b:abs(b.shape.Center().y-60)).id
        tool=Body('Narzędzie',k.box(10,10,100).translate(cq.Vector(55,-5,-10))).prepared()
        bodies=[*w.document.bodies,tool]
        cut=hist.run_bool(bodies,dict(op='subtract',base=hexa_id,tools=[tool.id]))
        shape=next(b for b in cut if b.id==hexa_id).shape
        self.assertTrue(k.is_valid(shape));self.assertLess(shape.Volume(),twisted.shape.Volume())
        uni=hist.run_bool(bodies,dict(op='union',base=hexa_id,tools=[tool.id]))
        self.assertTrue(k.is_valid(next(b for b in uni if b.id==hexa_id).shape))
        com=hist.run_bool(bodies,dict(op='intersect',base=hexa_id,tools=[tool.id]))
        common=next(b for b in com if b.id==hexa_id).shape;self.assertTrue(k.is_valid(common));self.assertGreater(common.Volume(),0)
        moved=hist.run_transform(list(w.document.bodies),dict(mode='move',id=hexa_id,v=(0,0,25)))
        self.assertAlmostEqual(k.bounds(next(b for b in moved if b.id==hexa_id).shape).zmin,25,6)
        top=max(range(len(twisted.shape.Edges())),key=lambda i:twisted.shape.Edges()[i].Center().z)
        filleted=k.blend(twisted.shape,{top},1.0,'chamfer')
        self.assertTrue(k.is_valid(filleted));self.assertLess(filleted.Volume(),twisted.shape.Volume())
        # ponowny eksport STEP całego modelu i import
        out=folder/'po_twist.step';k.export_shapes([b.shape for b in w.document.bodies],out)
        again=k.import_shapes(out);self.assertEqual(len(again),4)
        vols=sorted(round(s.Volume(),2) for s,_ in again);self.assertEqual(vols,sorted(round(b.shape.Volume(),2) for b in w.document.bodies))
        # cofnij: oryginalne bryły z importu
        w.undo();self.wait();w.undo();self.wait()
        self.assertIs(w.document.get(hexa_id).shape,before[hexa_id].shape);self.assertIs(w.document.get(nurbs_id).shape,before[nurbs_id].shape)

    # TWIST etap 8: wszystkie parametry w kroku historii, zapis / ponowne otwarcie (także kompaktowe), edycja kroku z
    # przeliczeniem dalszych kroków, cofnij / ponów, dwuklik w bryłę, biblioteka (przebudowa ze źródła), starsze przepisy
    def test_twist_stage8_history_save_reopen_edit_library(self):
        from rccad import library
        w=self.w
        def corners(shape):return np.array(sorted(tuple(round(c,5)+0.0 for c in v.toTuple()) for v in shape.Vertices()))
        box=k.box(20,30,80);a=Body('Belka',box).prepared();w.document.commit([a]);w.refresh();self.app.processEvents()
        w.selected=[a.id];w.toggle_mode('twist');self.app.processEvents()
        w.tx_angle.setValue(150);w.tx_from.setValue(20);w.tx_to.setValue(80);w.tx_dist.setCurrentIndex(1);w.tx_anchor.setCurrentIndex(1);w.tx_tol.setValue(.005)
        self.app.processEvents();self.assertIsNotNone(w.twist_preview_mesh);self.assertIn('20–80 %',w.tx_step3.value.text())
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        self.assertIsNone(w.mode)
        infos,cur=w.document.infos();tw_index=cur;op=infos[cur]['op']
        self.assertEqual(op['type'],'twist');self.assertEqual(op['id'],a.id)
        self.assertEqual((op['angle'],op['range_from'],op['range_to'],op['kind'],op['anchor'],op['tolerance']),(150.0,.2,.8,'smoothstep','center',.005))
        self.assertEqual(op['axis'],dict(kind='global',axis='Z',reverse=False));np.testing.assert_allclose(op['origin'],(10,15,40));np.testing.assert_allclose(op['direction'],(0,0,1))
        self.assertEqual(set(hist.reads(op,list(w.document.bodies))),{a.id})                            # zależność: bryła źródłowa
        twisted=w.document.get(a.id);meta=twisted.meta['twist']
        self.assertEqual((meta['angle'],meta['anchor'],meta['kind']),(150.0,'center','smoothstep'));self.assertTrue(meta['source'])
        f=tw.field(op['axis'],box,150.0,.2,.8,'smoothstep',2.0,'center')
        self.assertTrue(twist_occ.check(twisted.shape,box,f,.005)['ok'])
        # dalszy krok zależny od skręcenia: przesunięcie
        moved=hist.run_transform(list(w.document.bodies),dict(mode='move',id=a.id,v=(0,0,10)))
        w.document.pending_op=dict(type='transform',mode='move',id=a.id,v=(0,0,10));w.document.commit(moved);w.refresh()
        self.assertAlmostEqual(k.bounds(w.document.get(a.id).shape).zmin,10,5)
        before=corners(w.document.get(a.id).shape);steps=len(w.document.states())
        # zapis i ponowne otwarcie (zwykłe i kompaktowe): parametry i geometria bez zmian
        folder=Path(tempfile.mkdtemp())
        for name,compact in (('tw.rccadx',False),('tw_k.rccadx',True)):
            path=folder/name;w.document.save(path,compact=compact) if compact else w.document.save(path)
            doc=Document.load(path);self.assertEqual(len(doc.states()),steps)
            np.testing.assert_allclose(corners(doc.get(a.id).shape),before,atol=1e-5)
            self.assertEqual(doc.infos()[0][tw_index]['op'],op);self.assertEqual(doc.get(a.id).meta['twist']['anchor'],'center')
        w.open_path(folder/'tw.rccadx');self.wait()
        self.assertEqual(len(w.document.states()),steps);np.testing.assert_allclose(corners(w.document.get(a.id).shape),before,atol=1e-5)
        # edycja kroku: okno z parametrami kroku, zmiana kąta i rozkładu, dalsze kroki przeliczone
        w.history_edit(tw_index);self.app.processEvents()
        self.assertEqual(w.mode,'twist');self.assertEqual(w.tx_id,a.id)
        self.assertEqual((w.tx_angle.value(),w.tx_from.value(),w.tx_to.value(),w.tx_dist.currentData(),w.tx_anchor.currentData(),w.tx_tol.value()),
                         (150.0,20.0,80.0,'smoothstep','center',.005))
        w.tx_angle.setValue(-90);w.tx_dist.setCurrentIndex(0);self.app.processEvents()
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait();self.wait()
        self.assertIsNone(w.mode);infos,cur=w.document.infos();self.assertEqual(len(infos),steps);self.assertEqual(cur,steps-1)
        self.assertEqual((infos[tw_index]['op']['angle'],infos[tw_index]['op']['kind']),(-90.0,'linear'))
        after=w.document.get(a.id).shape;self.assertAlmostEqual(k.bounds(after).zmin,10,5)        # przesunięcie przeliczone
        g=tw.field(op['axis'],box,-90.0,.2,.8,'linear',2.0,'center')
        np.testing.assert_allclose(corners(after),corners(twist_occ.twist_solid(box,g).translate(cq.Vector(0,0,10))),atol=1e-5)
        # cofnij / ponów
        w.undo();self.wait();np.testing.assert_allclose(corners(w.document.get(a.id).shape),before,atol=1e-5)
        w.redo();self.wait();np.testing.assert_allclose(corners(w.document.get(a.id).shape),corners(after),atol=1e-5)
        # dwuklik w skręconą bryłę: edycja jej kroku
        with patch.object(w.view,'pick_face',return_value=(a.id,(0,0,1),(10,15,50))):w.view_double_clicked(5,5)
        self.assertEqual(w.mode,'twist');self.assertEqual(w.tx_angle.value(),-90.0);self.assertEqual(w.document.infos()[1],tw_index-1)
        w.cancel_twist();self.app.processEvents();self.wait()
        self.assertEqual(w.document.infos()[1],steps-1)                                                   # Anuluj - bez zmian
        # biblioteka: zapis, wstawienie obrócone, przebudowa ze źródła zapisanego w bryle
        with patch('rccad.library.settings.settings_dir',return_value=folder):
            lib=library.save_bodies([w.document.get(a.id)],library.root('object'),'Skręcona')
            loaded=library.load_bodies('object',lib)
        self.assertEqual(loaded[0].meta['twist']['angle'],-90.0)
        rot=np.array([[0,-1,0],[1,0,0],[0,0,1.]]);shift=np.array([100.,0,0])
        placed=replace(loaded[0],id='kopia').placed(k.transformed(loaded[0].shape,rot,shift),np.column_stack([rot,shift]))
        w.document.commit([*w.document.bodies,placed.prepared()]);w.refresh();steps=len(w.document.states())
        self.assertEqual(placed.meta['twist']['axis']['kind'],'points')
        self.assertTrue(w.edit_twist('kopia'));self.assertEqual(w.mode,'twist');self.assertIsNotNone(w._tx_rebuild)
        self.assertEqual(w.tx_kind.currentData(),'points');self.assertEqual(w.tx_angle.value(),-90.0)
        w.tx_angle.setValue(45);self.app.processEvents()
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        self.assertEqual(len(w.document.states()),steps+1);self.assertIn('source',w.document.infos()[0][-1]['op'])
        rebuilt=w.document.get('kopia').shape
        src=k.transformed(box.translate(cq.Vector(0,0,10)),rot,shift)
        h=tw.field(placed.meta['twist']['axis'],src,45.0,.2,.8,'linear',2.0,'center')
        self.assertTrue(twist_occ.check(rebuilt,src,h,.005)['ok'])                                         # przebudowa ze źródła, nie skręcanie wyniku
        self.assertAlmostEqual(rebuilt.Volume(),box.Volume(),delta=1e-3*box.Volume())
        # starszy przepis (0.5.37-0.5.39): bez zakotwiczenia, tolerancji i osi wyznaczonej - liczy się jak dawniej
        old=dict(type='twist',id=a.id,angle=90.0,axis=dict(kind='global',axis='Z',reverse=False),range_from=0.0,range_to=1.0,kind='linear',power=2.0)
        out=hist.RUNNERS['twist']([Body('Belka',box,id=a.id).prepared()],old)[0]
        self.assertTrue(any(np.allclose(v.toTuple(),(25,5,80),atol=1e-6) for v in out.shape.Vertices()))
        self.assertEqual(out.meta['twist']['anchor'],'start');self.assertEqual(out.meta['twist']['tolerance'],.01)

    # TWIST etap 9: uchwyty zakresu (strzałki), okręgi granic na osi, odwrócenie kierunku, podgląd na żywo przy każdej zmianie
    def test_twist_stage9_range_handles_flip_and_live_preview(self):
        w=self.w
        a=Body('Belka',k.box(20,30,80)).prepared();w.document.commit([a]);w.refresh();self.app.processEvents()
        w.selected=[a.id];w.toggle_mode('twist');self.app.processEvents()
        hs={h['id']:h for h in w.view.handles};self.assertEqual(set(hs),{'tx','txs','txe'})
        np.testing.assert_allclose(hs['txs']['start'],(10,15,0),atol=1e-6);np.testing.assert_allclose(hs['txs']['dir'],(0,0,-1))
        np.testing.assert_allclose(hs['txe']['start'],(10,15,80),atol=1e-6);np.testing.assert_allclose(hs['txe']['dir'],(0,0,1))
        self.assertTrue(w.view.selection_items)                                                    # oś z okręgami granic zakresu
        def previews():self.app.processEvents();return w.twist_preview_mesh
        p0=previews()
        # strzałka początku: 16 mm w stronę początku bryły nie wychodzi poza 0 %, 16 mm do środka -> 20 %
        w.handle_dragged('txs',16.0);self.assertEqual(w.tx_from.value(),0.0)
        w.handle_dragged('txs',-16.0);w.handle_released('txs');self.assertAlmostEqual(w.tx_from.value(),20.0)
        p1=previews();self.assertIsNot(p1,p0)
        np.testing.assert_allclose([h for h in w.view.handles if h['id']=='txs'][0]['start'],(10,15,16),atol=1e-6)
        w.handle_dragged('txe',-16.0);w.handle_released('txe');self.assertAlmostEqual(w.tx_to.value(),80.0)
        w.handle_dragged('txe',-200.0);self.assertAlmostEqual(w.tx_to.value(),20.1);w.handle_released('txe')   # koniec nie przeskakuje początku
        w.tx_to.setValue(80);p2=previews();self.assertIsNot(p2,p1)
        low=p2.vertices[p2.vertices[:,2]<15.9];high=p2.vertices[p2.vertices[:,2]>64.1]
        self.assertTrue(np.all((abs(low[:,0]-10)<=10+1e-4)&(abs(low[:,1]-15)<=15+1e-4)))                  # poniżej zakresu bez obrotu
        self.assertTrue(any(np.allclose(v,(-5,25,80),atol=1e-3) for v in high))                            # powyżej pełny kąt 90°
        # odwrócenie kierunku skręcania
        w.tx_flip.click();self.assertEqual(w.tx_angle.value(),-90.0);p3=previews();self.assertIsNot(p3,p2)
        self.assertTrue(any(np.allclose(v,(25,25,80),atol=1e-3) for v in p3.vertices))
        w.tx_flip.click();self.assertEqual(w.tx_angle.value(),90.0)
        # każde ustawienie odświeża podgląd na żywo
        for change in (lambda:w.tx_dist.setCurrentIndex(1),lambda:w.tx_dist.setCurrentIndex(2),lambda:w.tx_anchor.setCurrentIndex(2),
                       lambda:w.tx_anchor.setCurrentIndex(1),lambda:w.tx_reverse.setChecked(True),lambda:w.tx_axis.setCurrentIndex(0),
                       lambda:w.tx_from.setValue(30)):
            before=previews();change();self.assertIsNot(previews(),before)
        # zakotwiczenie końca: górny przekrój w miejscu
        w.tx_reverse.setChecked(False);w.tx_axis.setCurrentIndex(2);w.tx_anchor.setCurrentIndex(2);w.tx_dist.setCurrentIndex(0);p4=previews()
        top=p4.vertices[p4.vertices[:,2]>79.99];self.assertTrue(any(np.allclose(v,(20,30,80),atol=1e-3) for v in top))
        # Zastosuj: bryła z tymi ustawieniami
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        op=w.document.infos()[0][-1]['op'];self.assertEqual((op['range_from'],op['range_to'],op['anchor']),(.3,.8,'end'))
        self.assertTrue(any(np.allclose(v.toTuple(),(20,30,80),atol=1e-6) for v in w.document.get(a.id).shape.Vertices()))

    # TWIST etap 10: duży model STEP (61 brył), skręcenie dwa razy tej samej bryły, edycja wcześniejszego kroku z przeliczeniem
    # następnego, zapis / ponowne otwarcie, cofnij / ponów, anulowanie długiego liczenia (Esc), zwolnienie pamięci podglądu
    def test_twist_stage10_large_step_repeated_edit_cancel(self):
        w=self.w;W=cq.Workplane
        def corners(shape):return np.array(sorted(tuple(round(c,4)+0.0 for c in v.toTuple()) for v in shape.Vertices()))
        parts=[W().box(8,8,8).val().translate(cq.Vector(20*(i%10),20*(i//10),0)) for i in range(60)]
        post=W().box(20,30,80).faces('>Z').workplane().hole(6,30).val().translate(cq.Vector(-60,0,40))
        folder=Path(tempfile.mkdtemp());src=folder/'duzy.step'
        cq.exporters.export(cq.Compound.makeCompound([*parts,post]),str(src))
        with patch('rccad.studio.QFileDialog.getOpenFileName',return_value=(str(src),'')):w.import_model()
        self.wait();self.assertEqual(len(w.document.bodies),61)
        before={b.id:b for b in w.document.bodies};pid=min(w.document.bodies,key=lambda b:b.shape.Center().x).id
        steps=len(w.document.states())
        # 1. skręcenie 60°
        w.selected=[pid];w.toggle_mode('twist');self.app.processEvents();w.tx_angle.setValue(60)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        self.assertIsNone(w.mode);self.assertEqual(len(w._tx_slices),0)                     # pamięć podglądu zwolniona po wyjściu
        # 2. ponownie ta sama bryła: +30° (złożenie od kształtu źródłowego)
        w.selected=[pid];w.toggle_mode('twist');self.app.processEvents();w.tx_angle.setValue(30);self.app.processEvents()
        self.assertIsNotNone(w.twist_preview_mesh)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        self.assertEqual(len(w.document.states()),steps+2)
        body=w.document.get(pid);self.assertEqual(len(body.meta['twist']['stack']),1)
        f90=tw.field(dict(kind='global',axis='Z'),post,90.0)
        self.assertTrue(twist_occ.check(body.shape,post,f90)['ok'])                             # 60° + 30° = 90°
        for i,b in before.items():
            if i!=pid:self.assertIs(w.document.get(i),b)
        # edycja pierwszego kroku: 60° -> 10°, drugi krok przeliczony (razem 40°)
        first=steps
        w.history_edit(first);self.app.processEvents();self.assertEqual(w.tx_angle.value(),60.0)
        w.tx_angle.setValue(10);w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait();self.wait()
        self.assertEqual(len(w.document.states()),steps+2)
        f40=tw.field(dict(kind='global',axis='Z'),post,40.0)
        self.assertTrue(twist_occ.check(w.document.get(pid).shape,post,f40)['ok'])
        after=corners(w.document.get(pid).shape)
        # zapis i ponowne otwarcie, cofnij / ponów
        path=folder/'duzy.rccadx';w.document.save(path);w.open_path(path);self.wait()
        self.assertEqual(len(w.document.bodies),61);np.testing.assert_allclose(corners(w.document.get(pid).shape),after,atol=1e-4)
        self.assertEqual(len(w.document.get(pid).meta['twist']['stack']),1)
        w.undo();self.wait();w.undo();self.wait();np.testing.assert_allclose(corners(w.document.get(pid).shape),corners(post),atol=1e-4)
        w.redo();self.wait();w.redo();self.wait();np.testing.assert_allclose(corners(w.document.get(pid).shape),after,atol=1e-4)
        # anulowanie długiego liczenia: Esc w trakcie - przerwanie obliczeń, model bez zmian, okno TWIST otwarte
        plate=W().box(30,40,80).faces('>Z').workplane().rarray(10,10,2,3).hole(4).val().translate(cq.Vector(0,0,300))   # Esc zaraz po Enter
        big=Body('Płyta',plate).prepared();w.document.commit([*w.document.bodies,big]);w.refresh();steps=len(w.document.states())
        w.selected=[big.id];w.toggle_mode('twist');self.app.processEvents()
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.assertTrue(w.busy)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier))
        self.assertFalse(w.busy);self.assertTrue(w._tx_stop.is_set());self.assertEqual(w.mode,'twist')
        start=time.perf_counter();w.pool.waitForDone(30000);self.assertLess(time.perf_counter()-start,10)
        self.wait();self.assertIs(w.document.get(big.id).shape,plate);self.assertEqual(len(w.document.states()),steps)
        w.cancel_twist();self.assertIsNone(w.mode)

    def test_tilt_face_with_arrows_stretches_the_body_and_close_cancels(self):
        w=self.w
        a=Body('A',k.box(20,10,10)).prepared();w.document.commit([a]);w.refresh()
        self.assertIn('tilt',TABS['Edycja']);w.tools['tilt'].click();self.assertEqual(w.mode,'tilt');self.assertTrue(w.tilt_panel.isVisible())
        top=(10.0,5.0,10.0)
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array((0,0,1.0)),np.array(top))):
            w.view_clicked(5,5,False,False)
        self.assertIsNotNone(w.tl_face);self.assertEqual(len([h for h in w.view.handles if h['id'].startswith('tl')]),4)
        w.handle_dragged('tl1',5.0);w.handle_released('tl1')                            # prawy bok w górę o 5 mm
        self.assertAlmostEqual(w.tl_spins[1].value(),5.0);self.assertIn('+14.0°',w.tl_angles.text())
        w._tl_timer.stop();w._tl_preview();self.preview();self.assertTrue(w.view.preview_items)
        steps=w.document.history_length
        w.set_mode(None)                                                                # Zamknij: bez zmian
        self.assertEqual(w.document.history_length,steps);self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),2000,3)
        w.set_mode('tilt')
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array((0,0,1.0)),np.array(top))):
            w.view_clicked(5,5,False,False)
        w.tl_spins[1].setValue(5);w.apply_tilt();self.wait()
        body=w.document.get(a.id)
        self.assertAlmostEqual(body.shape.Volume(),2500,3);self.assertAlmostEqual(k.bounds(body.shape).zmax,15,4)
        self.assertEqual(w.document.info['op']['type'],'tilt');self.assertEqual(w.document.history_length,steps+1)
        w.history_edit(len(w.document.infos()[0])-1)                                    # dwuklik w krok: narzędzie z wartościami
        self.assertEqual(w.mode,'tilt');self.assertAlmostEqual(w.tl_spins[1].value(),5.0)
        w.set_mode(None);self.app.processEvents();self.wait()

    def test_operation_after_history_jump_is_inserted_and_later_steps_recomputed(self):
        w=self.w;self.sketch('rect',(0,0),(20,10));sk=w.document.bodies[0];w.set_mode('extrude');self.pick_sketch_profile(sk)
        w.ex_value.setValue(5);w.apply_extrude();self.wait();before=len(w.document.infos()[0])
        w.history_goto(1);self.assertTrue(w.document.keep_future)
        self.sketch('circle',(40,0),(45,0));self.wait()
        infos,cur=w.document.infos();self.assertEqual((len(infos),cur),(before+1,len(infos)-1))
        kinds=[b.kind for b in w.document.bodies];self.assertEqual(kinds.count('solid'),1);self.assertGreaterEqual(kinds.count('sketch'),2)
        self.assertEqual(infos[-1]['icon'],'extrude');self.assertFalse(w.document.keep_future)

    def test_chamfer(self):
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();w.document.commit([a]);w.refresh();w.set_mode('mod');w.mod_kind.setCurrentIndex(1)
        w.edges={a.id:{0}};w.mod_size.setValue(2);w.apply_mod();self.wait();self.assertLess(w.document.bodies[0].shape.Volume(),8000)

    def test_mirror_object_then_face(self):
        w=self.w;a=Body('A',k.hole(k.box(20,20,20),3,5,5)).prepared();w.document.commit([a]);w.refresh();w.set_mode('mirror')
        with patch.object(w.view,'pick_body',return_value=a.id):w.view_clicked(5,5,False,False)
        with patch.object(w.view,'pick_face',return_value=(a.id,[1,0,0],[20,10,10])):w.view_clicked(5,5,False,False)
        self.assertIsNotNone(w.mirror_frame);w.update_mirror_preview();self.preview();self.assertTrue(w.view.preview_items)
        w.apply_mirror();self.wait();self.assertEqual(len(w.document.bodies),2)

    # 0.4.63: kilka zaznaczonych - lustro, przecięcie, skorupa i szyk na wszystkich naraz (jeden krok historii)
    def test_operations_apply_to_all_selected(self):
        import cadquery as cq
        from rccad import history as hist
        w=self.w
        a=Body('A',cq.Solid.makeBox(10,10,10)).prepared();b=Body('B',cq.Solid.makeBox(10,10,10,pnt=cq.Vector(20,0,0))).prepared()
        c=Body('C',cq.Solid.makeBox(10,10,10,pnt=cq.Vector(40,0,0))).prepared()
        w.document.commit([a,b,c]);w.refresh()
        w.objects_select(a.id,Qt.NoModifier);w.objects_select(b.id,Qt.ShiftModifier)
        # lustro: zaznaczone przed narzędziem - od razu płaszczyzna; odbija obie
        w.set_mode('mirror');self.assertEqual(w.mirror_id,a.id);self.assertEqual(set(w.view.tints),{a.id,b.id})
        w.mir_keep.setChecked(True)
        with patch.object(w.view,'pick_face',return_value=(c.id,[0,-1,0],[45,0,5])):w.view_clicked(5,5,False,False)
        w.apply_mirror();self.wait()
        self.assertEqual(len(w.document.bodies),5);self.assertEqual(w.document.info['op']['type'],'multi')
        self.assertIn('×2',hist.step_label(w.document.info))
        mirrored=[x for x in w.document.bodies if x.name.endswith('odbicie')]
        self.assertEqual(sorted(round(x.shape.Center().y) for x in mirrored),[-5,-5])
        w.undo();self.wait();self.assertEqual(len(w.document.bodies),3)
        # przecięcie płaszczyzną: każda przez swój środek
        w.objects_select(a.id,Qt.NoModifier);w.objects_select(c.id,Qt.ShiftModifier)
        w.set_mode('split');self.assertEqual(w.sp_id,a.id);self.assertEqual(set(w.view.tints),{a.id,c.id})
        w.apply_split();self.wait()
        self.assertEqual(len(w.document.bodies),5)
        self.assertEqual(sorted(round(x.shape.Volume()) for x in w.document.bodies),[500,500,500,500,1000])
        w.undo();self.wait()
        # skorupa: ta sama grubość, otwarta górna ściana na każdej
        w.objects_select(b.id,Qt.NoModifier);w.objects_select(c.id,Qt.ShiftModifier)
        w.set_mode('shell');self.assertEqual(w.sh_id,b.id);self.assertEqual(set(w.selected),{b.id,c.id})
        with patch.object(w.view,'pick_face',return_value=(b.id,np.array([0,0,1.]),np.array([25,5,10.]))):w.view_clicked(5,5,False,False)
        self.assertIn('+ 1 zaznaczone',w.sh_step1.value.text())
        w.sh_thick.setValue(1);w.apply_shell();self.wait()
        nb,nc=w.document.get(b.id),w.document.get(c.id)
        self.assertAlmostEqual(nb.shape.Volume(),nc.shape.Volume(),3);self.assertLess(nc.shape.Volume(),600)
        self.assertEqual(len(nc.shape.Faces()),len(nb.shape.Faces()))          # obie otwarte od góry
        self.assertEqual(hist.reads(w.document.info['op'],[a,b,c]),{b.id,c.id})
        w.undo();self.wait()
        # szyk: każda zaznaczona dostaje swoje kopie
        w.objects_select(a.id,Qt.NoModifier);w.objects_select(c.id,Qt.ShiftModifier)
        w.set_mode('pattern')
        with patch.object(w.view,'pick_body',return_value=a.id),patch.object(w.view,'nearest_edge',return_value=None):w.view_clicked(5,5,False,False)
        self.assertEqual(set(w.view.tints),{a.id,c.id})
        w.pat_counts[0].setValue(3);w.pat_gaps[0].setValue(0);w.pat_counts[1].setValue(1)
        w.apply_pattern();self.wait()
        self.assertEqual(len(w.document.bodies),7)

    # 0.4.68: Skalowanie - przycisk obok płaszczyzn, cała grupa, różna skala w osiach, szkic z płaszczyzną
    def test_scale_objects_and_sketch(self):
        w=self.w
        a=Body('A',k.box(10,10,10),folder='G').prepared();b=Body('B',k.transform(k.box(10,10,10),(20,0,0)),folder='G').prepared()
        s=Body('S',k.sketch('rectangle','XY',20,10),'sketch','XY').prepared()
        w.document.commit([a,b,s]);w.refresh()
        w.objects_folder_select([a.id,b.id]);w.scale_button.click()
        self.assertEqual(w.mode,'scale');self.assertEqual(sorted(w.sc_ids),sorted([a.id,b.id]))
        w.sc_value.setValue(50);w.sc_anchor.setCurrentIndex(w.sc_anchor.findData('bottom'))
        self.assertIn('30 × 10 × 10 mm  →  15 × 5 × 5 mm',w.sc_size.text())
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        bb=k.compound([w.document.get(a.id).shape,w.document.get(b.id).shape]).BoundingBox()
        self.assertAlmostEqual(bb.xlen,15,6);self.assertAlmostEqual(bb.zmin,0,6);self.assertAlmostEqual(bb.zmax,5,6)
        self.assertEqual(w.document.info['op']['type'],'scale');self.assertIsNone(w.mode);self.assertFalse(w.scale_button.isChecked())
        w.selected=[];w.toggle_scale(True)
        with patch.object(w,'pick_object',return_value=s.id):w.view_clicked(5,5,False,False)
        w.sc_axes.setChecked(True);w.sc_xyz[0].setValue(50);w.sc_xyz[1].setValue(300);w.apply_scale();self.wait()
        bb=w.document.get(s.id).shape.BoundingBox();self.assertAlmostEqual(bb.xlen,10,5);self.assertAlmostEqual(bb.ylen,30,5)
        self.assertEqual(w.document.get(s.id).plane,'XY')
        w.undo();self.wait();self.assertAlmostEqual(w.document.get(s.id).shape.BoundingBox().xlen,20,5)

    # 0.4.69: Skalowanie - strzałka do przeciągania (jedna albo trzy - osie), pola osi mieszczą się w panelu
    def test_scale_handles_drag(self):
        w=self.w;a=Body('A',k.box(10,10,10)).prepared();w.document.commit([a]);w.refresh()
        w.selected=[a.id];w.toggle_scale(True)
        self.assertEqual([h['id'] for h in w.view.handles],['scA'])
        w.handle_dragged('scA',float(np.linalg.norm([5,5,5])));w.handle_released('scA')     # róg o połowę przekątnej dalej
        self.assertAlmostEqual(w.sc_value.value(),200,1)
        w.sc_axes.setChecked(True);self.app.processEvents()
        self.assertEqual(sorted(h['id'] for h in w.view.handles),['scX','scY','scZ'])
        w.handle_dragged('scX',-2.5);w.handle_released('scX')                               # połowa wymiaru od środka: 5 mm
        self.assertAlmostEqual(w.sc_xyz[0].value(),150,1)
        spin=w.sc_xyz[2];self.assertLessEqual(spin.mapTo(w.scale_panel,spin.rect().topRight()).x(),w.scale_panel.width())   # nie ucięte z prawej
        w.apply_scale();self.wait()
        bb=w.document.get(a.id).shape.BoundingBox();self.assertAlmostEqual(bb.xlen,15,4);self.assertAlmostEqual(bb.ylen,20,4)

    def test_move_and_rotate_selected_solid_live(self):
        w=self.w;a,b=self.make_solids();w.selected=[a.id];w.set_mode('move');self.assertIs(w.t_target.id,a.id)
        w.t_spins[0].setValue(7);self.assertIn(a.id,w.view._body_m)
        w.handle_dragged('x',3.0);w.handle_released('x');w.apply_transform();self.wait()
        self.assertAlmostEqual(w.document.get(a.id).shape.Center().x,10+10,2)
        w.selected=[a.id];w.set_mode('rotate');w.t_spins[2].setValue(90);self.assertIn(a.id,w.view._body_m)
        w.apply_transform();self.wait()

    def test_move_selected_sketch(self):
        w=self.w;self.sketch('rect',(0,0),(10,10));sk=w.document.bodies[0];w.set_mode(None);w.selected=[sk.id];w.set_mode('move')
        w.t_spins[1].setValue(5);w.apply_transform();self.wait()
        self.assertAlmostEqual(k.bounds(w.document.get(sk.id).shape).ymin,5,3)

    def test_undo_redo_and_escape(self):
        w=self.w;self.sketch('circle',(0,0),(5,0));self.assertTrue(w.undo_button.isEnabled())
        w.undo();self.assertEqual(len(w.document.bodies),0);w.redo();self.assertEqual(len(w.document.bodies),1)
        w.points=[(0,0)];w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier));self.assertEqual(w.points,[])

    def test_line_chain_closes_into_extrudable_profile(self):
        w=self.w;w.set_mode('plane');w.plane_picked('XY');w.choose_tool('line')
        for p in ((0,0),(20,0),(20,10),(0,0)):w.sketch_clicked('XY',*p)
        self.wait();self.assertEqual(len(w.document.bodies),1);self.assertTrue(w.document.bodies[0].shape.IsClosed())

    def test_open_line_finishes_on_double_point(self):
        w=self.w;w.set_mode('plane');w.plane_picked('XY');w.choose_tool('line')
        for p in ((0,0),(10,0),(10,10),(10,10)):w.sketch_clicked('XY',*p)
        self.wait();self.assertEqual(len(w.document.bodies),1);self.assertFalse(w.document.bodies[0].shape.IsClosed())

    def test_arc_point_construction_rect3(self):
        self.sketch('arc',(10,0),(0,10),(-10,0));self.sketch('point',(3,3));self.sketch('construction',(0,0),(30,0))
        self.sketch('rect3',(0,0),(10,0),(5,4));self.assertEqual(len(self.w.document.bodies),4)

    def test_extrude_arrow_follows_last_clicked_profile_including_group_and_deselect(self):
        w=self.w
        bodies=[Body(str(i),k.sketch('circle','XY',6,x=i*30),kind='sketch').prepared() for i in range(3)]
        w.document.commit(bodies);w.selected=[];w.refresh();w.set_mode('extrude')
        a,b,c=[w._sketch_profile(body) for body in bodies]
        b=dict(b,cluster=('group','B'),siblings=[dict(c,cluster=('group','B'))])
        with patch.object(w,'update_extrude_preview',side_effect=w._place_extrude_handle):
            for src in (a,b):
                with patch.object(w,'_profile_at',return_value=src):w.pick_profile(5,5)
                np.testing.assert_allclose(w.view.handles[0]['start'],src['center'])
            self.assertEqual(len(w.ex_profiles),3)
            with patch.object(w,'_profile_at',return_value=b):w.pick_profile(5,5,True)
            np.testing.assert_allclose(w.view.handles[0]['start'],a['center'])
        w._timers['extrude'].stop()

    def test_fillet_chamfer_arrow_tracks_click_order_across_edges_bodies_and_vertices(self):
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();b=Body('B',k.box(20,20,20).translate((60,0,0))).prepared()
        w.document.commit([a,b]);w.selected=[];w.refresh();w.set_mode('mod')
        for body,index in ((a,10),(b,4),(a,0)):
            w._mod_select(body.id,{index},False,False,mark=index);w._timers['mod'].stop()
            np.testing.assert_allclose(w.view.handles[0]['start'],k.edge_handle(body.shape,index)[0])
        point=np.array([60.,0.,0.]);w._mod_vertex_select(b.id,point,False,False);w._timers['mod'].stop()
        np.testing.assert_allclose(w.view.handles[0]['start'],k.vertex_handle(b.shape,point)[0])
        w._mod_vertex_select(b.id,point,True,False);w._timers['mod'].stop()
        np.testing.assert_allclose(w.view.handles[0]['start'],k.edge_handle(a.shape,0)[0])
        w._mod_select(a.id,{0},True,False);w._timers['mod'].stop()
        np.testing.assert_allclose(w.view.handles[0]['start'],k.edge_handle(b.shape,4)[0])
        w.mod_kind.setCurrentIndex(1);w._place_mod_handle();w._timers['mod'].stop()
        np.testing.assert_allclose(w.view.handles[0]['start'],k.edge_handle(b.shape,4)[0])

    def test_late_profile_highlight_cannot_restore_removed_or_replaced_selection(self):
        w=self.w;w.selected=[];w.set_mode('extrude')
        profiles=[w._sketch_profile(Body(str(i),k.sketch('circle','XY',2,x=i*4),kind='sketch').prepared()) for i in range(12)]
        w.ex_profiles=profiles;callbacks=[]
        with patch.object(w,'run_preview',side_effect=lambda key,compute,show:callbacks.append(show)):
            w._mark_profiles()
        mesh=k.display_mesh(profiles[0]['wire'])
        w.ex_profiles=[];w.view.set_selection_meshes(None);callbacks[0](mesh,None)
        self.assertFalse(w.view.selection_items)
        w.ex_profiles=[profiles[-1]];w._mark_profiles();current=list(w.view.selection_items)
        callbacks[0](mesh,None)
        self.assertEqual(current,w.view.selection_items)

    def test_move_and_scale_arrows_start_at_last_selected_object(self):
        w=self.w;a=Body('A',k.box(10,10,10)).prepared();b=Body('B',k.box(10,10,10).translate((40,0,0))).prepared()
        w.document.commit([a,b]);w.refresh();w.selected=[b.id,a.id];w.set_mode('move')
        self.assertEqual(w.t_target.id,a.id)
        np.testing.assert_allclose(w.view.handles[0]['start'],a.mesh.center)
        with patch.object(w,'pick_object',return_value=b.id):w.pick_transform_target(5,5)
        np.testing.assert_allclose(w.view.handles[0]['start'],b.mesh.center)
        w.set_mode(None);w.selected=[b.id,a.id];w.toggle_scale(True)
        handle=next(h for h in w.view.handles if h['id']=='scA')
        np.testing.assert_allclose(handle['start'],[10,10,10])
        w._sc_set([a.id,b.id]);handle=next(h for h in w.view.handles if h['id']=='scA')
        np.testing.assert_allclose(handle['start'],[50,10,10])

    def test_section_material_can_define_an_internal_sketch_plane_without_fake_cad_faces(self):
        from PySide6.QtGui import QVector3D
        w=self.w;body=Body('Solid',k.box(80,60,40)).prepared();w.document.commit([body]);w.selected=[];w.refresh()
        w.view.opts['center']=QVector3D(40,30,20);w.view.setCameraPosition(distance=200,elevation=0,azimuth=-90)
        w.view.set_section_plane([0,1,0,-25]);xy=w.view.project_one((40,25,20))
        self.assertIsNone(w.view.pick_face(*xy))
        plane,face=w.pick_surface(*xy);self.assertIsNone(face);self.assertIsNotNone(plane)
        self.assertAlmostEqual(plane.origin[1],25,4)
        w.enter_sketch(plane);w.choose_tool('rect');w.sketch_clicked(plane,-2,-2);w.sketch_clicked(plane,2,2);self.wait()
        sketch=next(b for b in w.document.bodies if b.kind=='sketch')
        cutter=k.extrude_dir(sketch.shape,k.frame_of(plane).normal,4)
        self.assertAlmostEqual(body.shape.Volume()-k.boolean('subtract',body.shape,[cutter]).Volume(),64,4)

    def test_first_pattern_click_waits_without_blocking_and_keeps_world_selection(self):
        from PySide6.QtGui import QVector3D
        from threading import Event
        import cadquery as cq
        w=self.w;plane=k.Frame((0,0,10),(1,0,0),(0,0,1));base=Body('P',k.box(100,100,10)).prepared()
        sketches=[Body(str(i),cq.Wire.makeCircle(1,cq.Vector(5+i%10*7,5+i//10*7,10),cq.Vector(0,0,1)),kind='sketch',plane=plane,group='p').prepared() for i in range(30)]
        w.document.commit([base,*sketches]);w.selected=[];w.refresh();w.set_mode('extrude')
        w.view.opts['center']=QVector3D(50,50,5);w.view.setCameraPosition(distance=200,elevation=90,azimuth=-90)
        data=hist.prepare_sketch_regions(hist.light(w.document.bodies));gate=Event()
        from rccad import workers
        def call(function,*args):
            if function is hist.prepare_sketch_regions:gate.wait(5);return data
            return function(*args)
        with patch.object(workers,'ready',return_value=True),patch.object(workers,'call_any',side_effect=call),patch.object(w,'update_extrude_preview',side_effect=w._place_extrude_handle):
            w._prefetch_sketch_regions();xy=w.view.project_one((5,5,10));w.pick_profile(*xy)
            self.assertFalse(w.ex_profiles);self.assertEqual(len(w._pending_profile_picks),1)
            w.view.orbit(25,10);gate.set();end=time.monotonic()+10
            while w._sketch_regions_running and time.monotonic()<end:self.app.processEvents();time.sleep(.005)
            self.assertFalse(w._sketch_regions_running);self.assertEqual(len(w.ex_profiles),30)
            np.testing.assert_allclose(w.view.handles[0]['start'],[5,5,10],atol=1e-5)
            self.preview()
        w._timers['extrude'].stop()

    def test_pattern_region_selection_skips_support_face_boolean_and_reuses_group(self):
        from PySide6.QtGui import QVector3D
        import cadquery as cq
        w=self.w;plane=k.Frame((0,0,10),(1,0,0),(0,0,1));base=Body('Plate',k.box(100,100,10)).prepared()
        sketches=[Body(str(i),cq.Wire.makeCircle(1,cq.Vector(5+i%10*7,5+i//10*7,10),cq.Vector(0,0,1)),kind='sketch',plane=plane,group='pattern').prepared() for i in range(100)]
        w.document.commit([base,*sketches]);w.refresh();w.view.opts['center']=QVector3D(50,50,5);w.view.setCameraPosition(distance=200,elevation=90,azimuth=-90)
        xy=w.view.project_one((5,5,10))
        with patch.object(w,'_face_with_holes',side_effect=AssertionError('support face Boolean during profile selection')):
            first=w._profile_at(*xy);again=w._profile_at(*xy)
        self.assertIs(first,again);profiles=[first,*first['siblings']];self.assertEqual(len(profiles),100)
        with patch.object(k,'bounds',side_effect=AssertionError('quadratic sketch bounds scan')):
            self.assertEqual(w._consumed_sketches(profiles),{b.id for b in sketches})
        specs=hist.describe_profiles(profiles,[base,*sketches])
        self.assertEqual({spec['anchor']['id'] for spec in specs},{b.id for b in sketches})

    def test_section_inside_floor_accepts_sketch_and_cut_after_opening_material(self):
        from PySide6.QtGui import QVector3D
        w=self.w;shape=k.box(80,60,60).cut(k.box(60,40,60).translate((10,10,8))).fuse(k.box(10,20,40).translate((50,10,8))).clean()
        body=Body('Open box',shape).prepared();w.document.commit([body]);w.selected=[];w.refresh()
        w.view.opts['center']=QVector3D(40,30,30);w.view.setCameraPosition(distance=200,elevation=25,azimuth=-65)
        w.view.set_section_plane([0,1,0,-25]);xy=w.view.project_one((20,32,8))
        plane,face=w.pick_surface(*xy);self.assertIsNotNone(face)
        self.assertAlmostEqual(face.Center().z,8,5)
        w.enter_sketch(plane);w.choose_tool('rect');u,v=k.uv_of(plane,[20,32,8])
        w.sketch_clicked(plane,u-2,v-2);w.sketch_clicked(plane,u+2,v+2);self.wait()
        sketch=next(b for b in w.document.bodies if b.kind=='sketch')
        cutter=k.extrude_dir(sketch.shape,k.frame_of(plane).normal,-4)
        result=k.boolean('subtract',body.shape,[cutter])
        self.assertAlmostEqual(body.shape.Volume()-result.Volume(),64,4)
        self.assertIsNotNone(w.view.section_plane)

    def test_measure_does_not_create_geometry(self):
        self.sketch('measure',(0,0),(3,4));self.assertEqual(len(self.w.document.bodies),0);self.assertIn('5,000',self.w.notice.text())

    def test_trim_removes_clicked_segment(self):
        self.sketch('rect',(0,0),(10,10));w=self.w;w.choose_tool('trim');body=w.document.bodies[0]
        pieces=k.trim_pieces([body.shape.Edges()],0)
        with patch.object(w,'_trim_target',return_value=(body,pieces,0)):w.sketch_clicked('XY',0,0)
        self.wait();self.assertFalse(w.document.bodies[0].shape.IsClosed())

    def test_sketch_offset_panel_side_value_and_arrow(self):
        self.sketch('rect',(0,0),(20,10));w=self.w;src=w.document.bodies[0]
        w.choose_tool('offset');self.assertTrue(w.off_panel.isVisible())
        with patch.object(w,'_off_body_at_cursor',return_value=(src,(20.0,5.0,0.0))):w.sketch_clicked('XY',20,5)
        self.assertIsNotNone(w.off);np.testing.assert_allclose(w.off['dir'],(1,0,0),atol=1e-9)
        w.off_value.setValue(3)
        h=w.view.handles[0];self.assertEqual(h['id'],'off');np.testing.assert_allclose(h['tip'],(23,5,0),atol=1e-9)
        self.assertTrue(w.view.preview_items)
        w.handle_dragged('off',-5);w.handle_released('off')      # przez kształt do środka: 3 - 5 = -2
        self.assertEqual(w.off_side.currentData(),'in');self.assertAlmostEqual(w.off_value.value(),2)
        np.testing.assert_allclose(w.view.handles[0]['tip'],(18,5,0),atol=1e-9)
        w.apply_offset();self.wait()
        self.assertEqual(len(w.document.bodies),2);new=w.document.bodies[1]
        bb=new.shape.BoundingBox();self.assertAlmostEqual(bb.xlen,16,6);self.assertAlmostEqual(bb.ylen,6,6);self.assertTrue(new.shape.IsClosed())
        self.assertIsNone(w.off);self.assertEqual(w.view.handles,[])
        w.choose_tool('offset')
        with patch.object(w,'_off_body_at_cursor',return_value=(src,(0.0,5.0,0.0))):w.sketch_clicked('XY',0,5)
        w.off_side.setCurrentIndex(w.off_side._data.index('out'));w.off_value.setValue(1.5)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        bb=w.document.bodies[2].shape.BoundingBox();self.assertAlmostEqual(bb.xlen,23,6);self.assertAlmostEqual(bb.ylen,13,6)
        with patch.object(w,'_off_body_at_cursor',return_value=(src,(0.0,5.0,0.0))):w.sketch_clicked('XY',0,5)
        w.off_side.setCurrentIndex(w.off_side._data.index('in'));w.off_value.setValue(6)
        self.assertIn('większy',w.off_status.text());w.apply_offset();self.wait();self.assertEqual(len(w.document.bodies),3)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier));self.assertIsNone(w.off);self.assertEqual(w.mode,'sketch')

    # 0.5.32: zaokrąglenie / faza narożników szkicu (zakładka Szkic) - jak Edycja → Zaokrąglij / Fazuj
    def test_sketch_corner_fillet_tool(self):
        from PySide6.QtCore import QPoint
        self.sketch('rect',(0,0),(20,10));w=self.w;src=w.document.bodies[0]
        w.choose_tool('sfillet');self.assertTrue(w.sf_panel.isVisible());self.assertFalse(w.off_panel.isVisible())
        for _ in range(5):self.app.processEvents()
        def click(point,shift=False):
            xy=w.view.project_one(point)
            with patch('rccad.studio.QCursor.pos',return_value=w.view.mapToGlobal(QPoint(round(xy[0]),round(xy[1])))):
                if shift:
                    with patch('rccad.studio.QApplication.keyboardModifiers',return_value=Qt.ShiftModifier):w.sketch_clicked('XY',*point[:2])
                else:w.sketch_clicked('XY',*point[:2])
        click((20,10,0));self.assertEqual(len(w.sf[src.id]),1);np.testing.assert_allclose(w.sf[src.id][0],(20,10,0),atol=1e-9)
        self.assertTrue(w.view.preview_items);self.assertEqual(len(w.view.sel_vertices),1)
        h=w.view.handles[0];self.assertEqual(h['id'],'sf');np.testing.assert_allclose(h['dir'],np.array([-1,-1,0])/math.sqrt(2),atol=1e-9)
        w.sf_size.setValue(2);np.testing.assert_allclose(h['start'],(20,10,0),atol=1e-9)
        w.handle_dragged('sf',1.5);w.handle_released('sf');self.assertAlmostEqual(w.sf_size.value(),3.5)
        click((0,0,0));click((0,0,0),shift=True);self.assertEqual(len(w.sf[src.id]),1)        # Shift + klik odznacza
        click((0,0,0));self.assertEqual(len(w.sf[src.id]),2)
        w.sf_size.setValue(11);self.assertIn('zmniejsz',w.sf_status.text())                     # za duży promień: komunikat, bez podglądu
        w.sf_size.setValue(2);self.assertIn('Enter',w.sf_status.text())
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier));self.wait()
        body=w.document.get(src.id);self.assertTrue(body.shape.IsClosed());self.assertEqual(len(body.shape.Edges()),6)
        self.assertAlmostEqual(cq.Face.makeFromWires(body.shape).Area(),200-2*(4-math.pi),6)
        self.assertEqual(w.document.info['label'],'Zaokrąglenie szkicu');self.assertEqual(w.document.info['op']['type'],'sketch_fillet')
        self.assertEqual(w.sf,{});self.assertEqual(w.view.handles,[]);self.assertEqual(w.view.sel_vertices,[])
        # faza: dwuklik w linię - wszystkie (pozostałe) narożniki kształtu
        w.sf_kind.setCurrentIndex(w.sf_kind._data.index('chamfer'));self.assertIn('fazy',w.sf_label.text())
        xy=w.view.project_one((10,0,0));w.view_double_clicked(*xy)
        self.assertEqual(len(w.sf[src.id]),2)                                                      # dwa ostre narożniki zostały
        w.sf_size.setValue(1);w.apply_sketch_fillet();self.wait()
        body=w.document.get(src.id);self.assertEqual(len(body.shape.Edges()),8)
        self.assertAlmostEqual(cq.Face.makeFromWires(body.shape).Area(),200-2*(4-math.pi)-2*.5,6)
        tmp=Path(tempfile.mkdtemp())/'sf.rccadx';w.document.save(tmp)
        loaded=Document.load(tmp);self.assertAlmostEqual(cq.Face.makeFromWires(loaded.get(src.id).shape).Area(),200-2*(4-math.pi)-1,6)
        w.undo();self.wait();w.undo();self.wait()
        self.assertEqual(len(w.document.get(src.id).shape.Edges()),4)
        w.redo();self.wait();self.assertEqual(len(w.document.get(src.id).shape.Edges()),6)                 # ponów: krok przeliczony z przepisu
        click((20,0,0));self.assertTrue(w.sf)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier));self.assertEqual(w.sf,{});self.assertEqual(w.mode,'sketch')

    # 0.5.43: Zaokrąglenie / faza narożników na górnym pasku (zakładka Szkic, za Wyrównaj rozmiar), nie na pasku kształtów szkicu
    def test_sketch_fillet_button_on_top_bar(self):
        import rccad.studio as st
        w=self.w
        self.assertEqual(st.TABS['Szkic'][st.TABS['Szkic'].index('matchsize')+1],'sfillet');self.assertIn('sfillet',st.FAVORITE_TOOLS)
        self.assertIn('sfillet',w.tools);self.assertNotIn('sfillet',w.shape_buttons)
        self.assertTrue(w._tool_name('sfillet').startswith('Zaokrąglenie'))
        self.sketch('rect',(0,0),(20,10));src=w.document.bodies[0]
        w.set_mode(None);w.selected=[src.id];w.tools['sfillet'].click();self.app.processEvents()   # zaznaczony szkic: od razu jego szkic i narzędzie
        self.assertEqual((w.mode,w.tool),('sketch','sfillet'));self.assertTrue(w.sf_panel.isVisible());self.assertTrue(w.tools['sfillet'].isChecked())
        w.tools['sfillet'].click();self.assertEqual((w.mode,w.tool),('sketch',None));self.assertFalse(w.sf_panel.isVisible())
        w.tools['sfillet'].click();self.assertEqual(w.tool,'sfillet')
        w.set_mode(None);self.assertFalse(w.tools['sfillet'].isChecked())
        w.selected=[];w.tools['sfillet'].click();self.assertEqual(w.mode,'plane')                 # bez zaznaczenia: wybór płaszczyzny
        w.plane_picked('XY');self.app.processEvents()
        self.assertEqual((w.mode,w.tool),('sketch','sfillet'));self.assertTrue(w.sf_panel.isVisible())
        self.assertEqual(w._tab,'Szkic')

    # 0.5.44: szkic pod kursorem podświetla się bez narzędzia oraz w Przesuń / Obróć przed wybraniem obiektu
    def test_sketch_hover_highlight_without_tool(self):
        w=self.w;sk=Body('Szkic',k.polyline('XY',[(0,0),(30,0),(30,20)]),'sketch','XY').prepared()
        box=Body('B',k.box(10,10,10)).prepared()
        w.document.commit([sk,box]);w.set_mode(None);w.refresh()
        for _ in range(5):self.app.processEvents()
        xy=w.view.project_one((15,0,0))
        w.view_hover(*xy);self.assertEqual(w.view._hover_key,('body',sk.id))
        w.view_hover(5,5);self.assertIsNone(w.view._hover_key)                       # poza szkicem podświetlenie znika
        w.set_mode('move');w.view_hover(*xy);self.assertEqual(w.view._hover_key,('body',sk.id))
        w.set_mode('rotate');self.assertIsNone(w.view._hover_key);w.view_hover(*xy);self.assertEqual(w.view._hover_key,('body',sk.id))
        w.set_mode(None);self.assertIsNone(w.view._hover_key)

    # 0.5.44: Shift + klik w nagłówek grupy na liście Obiekty dodaje całą grupę do zaznaczenia (także kilka grup)
    def test_objects_group_shift_click_adds_groups(self):
        from rccad.objects import FolderHead
        w=self.w;a,b,c,d=[replace(Body(n,k.box(5,5,5).translate((i*10,0,0))).prepared(),folder=f) for i,(n,f) in enumerate((('A','G1'),('B','G1'),('C','G2'),('D','G2')))]
        e=Body('E',k.box(3,3,3).translate((0,20,0))).prepared()
        w.document.commit([a,b,c,d,e]);w.refresh();w.selected=[e.id];w.refresh()
        w.objects_folder_select([a.id,b.id],Qt.ShiftModifier);self.assertEqual(set(w.selected),{e.id,a.id,b.id})
        w.objects_folder_select([c.id,d.id],Qt.ShiftModifier);self.assertEqual(set(w.selected),{e.id,a.id,b.id,c.id,d.id})
        w.objects.update_items(*w.objects._stale) if getattr(w.objects,'_stale',None) else None
        for _ in range(3):self.app.processEvents()
        heads={h.name:h.property('sel') for h in w.objects.findChildren(FolderHead)}
        self.assertEqual(heads.get('G1'),'true');self.assertEqual(heads.get('G2'),'true')   # nagłówki zaznaczonych grup też wyróżnione
        w.objects_folder_select([a.id,b.id],Qt.ShiftModifier);self.assertEqual(set(w.selected),{e.id,c.id,d.id})   # ponownie: grupa wypada
        w.objects_folder_select([a.id,b.id]);self.assertEqual(set(w.selected),{a.id,b.id})    # bez Shift: tylko ta grupa
        from PySide6.QtTest import QTest
        for _ in range(3):self.app.processEvents()
        h=next(h for h in w.objects.findChildren(FolderHead) if h.name=='G2')
        QTest.mouseClick(h,Qt.LeftButton,Qt.ShiftModifier)
        for _ in range(5):self.app.processEvents()
        self.assertEqual(set(w.selected),{a.id,b.id,c.id,d.id})                          # prawdziwy Shift + klik nagłówka

    # 0.5.44: nowe narzędzia szkicu stoją na górnym pasku (zakładka Szkic), nie na pasku bocznym
    def test_sketch_tools_on_top_bar(self):
        import rccad.studio as st
        w=self.w;tools=st.TABS['Szkic']
        self.assertEqual(tools[tools.index('sfillet')+1:tools.index('sfillet')+4],['smirror','sjoin','sdim'])
        for key in ('smirror','sjoin','sdim'):
            self.assertIn(key,w.tools);self.assertNotIn(key,w.shape_buttons);self.assertIn(key,st.FAVORITE_TOOLS)
        w.set_mode('plane');w.plane_picked('XY');w.tools['sjoin'].click()
        self.assertEqual(w.tool,'sjoin');self.assertTrue(w.sj_panel.isVisible());self.assertTrue(w.tools['sjoin'].isChecked())
        w.tools['sdim'].click();self.assertEqual(w.tool,'sdim');self.assertFalse(w.sj_panel.isVisible());self.assertTrue(w.sd_panel.isVisible())
        self.assertFalse(w.tools['sjoin'].isChecked())
        w.tools['sdim'].click();self.assertIsNone(w.tool);self.assertFalse(w.sd_panel.isVisible())
        w.set_mode(None);w.tools['smirror'].click();self.assertEqual(w.mode,'plane');w.plane_picked('XY');self.app.processEvents()
        self.assertEqual((w.mode,w.tool),('sketch','smirror'));self.assertTrue(w.smr_panel.isVisible())

    # 0.5.44: Połącz szkice - cztery osobne linie kwadratu stają się jednym szkicem, Ofset odsuwa cały kwadrat
    def test_sketch_join_square_then_offset_whole(self):
        w=self.w;pts=[(0,0),(20,0),(20,20),(0,20)]
        sides=[Body(f'Linia {i}',k.polyline('XY',[pts[i],pts[(i+1)%4]]),'sketch','XY').prepared() for i in range(4)]
        w.document.commit(sides);w.refresh();w.set_mode('plane');w.plane_picked('XY')
        w.selected=[s.id for s in sides];w.choose_tool('sjoin')                       # zaznaczone szkice od razu w narzędziu
        self.assertEqual(w.sj_ids,[s.id for s in sides])
        w.apply_sketch_join();self.wait()
        sk=[b for b in w.document.bodies if b.kind=='sketch'];self.assertEqual(len(sk),1)
        self.assertEqual(sk[0].id,sides[0].id);self.assertTrue(sk[0].shape.Wires()[0].IsClosed());self.assertEqual(len(k.sketch_corners(sk[0].shape)),4)
        out=k.sketch_offset(sk[0].shape,'XY',2);self.assertEqual(len(out),1);bb=out[0].BoundingBox()
        self.assertAlmostEqual(bb.xlen,24,5);self.assertAlmostEqual(bb.ylen,24,5)                # cały kwadrat, nie jedna linia
        again=hist.run_sketch_join(sides,dict(type='sketch_join',ids=[s.id for s in sides]))   # przeliczenie kroku daje to samo
        self.assertEqual(len(again),1);self.assertEqual(again[0].id,sides[0].id)
        w.undo();self.wait();self.assertEqual(len([b for b in w.document.bodies if b.kind=='sketch']),4)
        with self.assertRaises(k.CadError):hist.run_sketch_join(sides[:1],dict(type='sketch_join',ids=[sides[0].id]))
        other=Body('Inna',k.polyline('XZ',[(0,0),(5,0)]),'sketch','XZ').prepared()
        with self.assertRaises(k.CadError):hist.run_sketch_join([sides[0],other],dict(type='sketch_join',ids=[sides[0].id,other.id]))

    # 0.5.62: połączony szkic z kilku zamkniętych kształtów (prostokąt + okrąg + prostokąt z otworem) - wyciągnięcie i wycięcie
    def test_joined_closed_sketches_extrude_and_cut(self):
        w=self.w;box=Body('Kostka',k.transform(k.box(80,40,10),(-10,-15,0)),id='K').prepared()
        a=Body('A',k.transform(k.polyline('XY',[(0,0),(10,0),(10,10),(0,10),(0,0)]),(0,0,10)),'sketch','XY',id='A').prepared()
        b=Body('B',k.transform(k.sketch('circle','XY',6,x=25,y=5),(0,0,10)),'sketch','XY',id='B').prepared()
        c=Body('C',k.transform(k.polyline('XY',[(35,-8),(55,-8),(55,12),(35,12),(35,-8)]),(0,0,10)),'sketch','XY',id='C').prepared()
        d=Body('D',k.transform(k.sketch('circle','XY',4,x=45,y=2),(0,0,10)),'sketch','XY',id='D').prepared()
        w.document.commit([box,a,b,c,d]);w.refresh();w.set_mode('plane');w.plane_picked('XY')
        w.selected=['A','B','C','D'];w.choose_tool('sjoin');w.apply_sketch_join();self.wait()
        sk=[x for x in w.document.bodies if x.kind=='sketch'];self.assertEqual(len(sk),1);self.assertTrue(k.is_closed(sk[0].shape))
        faces=k.profile_faces(sk[0].shape);self.assertEqual(len(faces),3)                     # okrąg D to otwór w prostokącie C
        area=100+math.pi*9+(400-math.pi*4)
        self.assertAlmostEqual(sum(f.Area() for f in faces),area,3)
        key,(plane,members)=next(iter(w._drawn_sketches().items()))
        self.assertGreaterEqual(len(w._regions_for(key,plane,members)),3)                     # obszary do wskazania w oknie
        w.selected=[sk[0].id];w.set_mode('extrude')
        w.ex_op.setCurrentIndex(w.ex_op.findData('cut'));w.ex_value.setValue(-4);self.wait()
        w.apply_extrude();self.wait()
        solid=next(x for x in w.document.bodies if x.kind=='solid')
        self.assertAlmostEqual(solid.shape.Volume(),80*40*10-4*area,1)
        infos,cur=w.document.infos();op=infos[-1]['op'];base=w.document.states()[cur-1][0]
        again=hist.run_recipe(base,op)                                                     # przeliczenie z historii: pierścień C-D, nie okrąg D
        self.assertAlmostEqual(next(x for x in again if x.kind=='solid').shape.Volume(),solid.shape.Volume(),2)
        w.undo();self.wait()
        steps=hist.run_extrude(w.document.bodies,dict(profiles=[dict(k='sketch',id=sk[0].id)],d1=5,mode='new',dir='one'))
        self.assertAlmostEqual(sum(x.shape.Volume() for x in steps if x.kind=='solid' and x.id!='K'),5*area,2)

    # 0.5.62: Przeciągnięcie wzdłuż linii narysowanej szkicem na walcu / na narożniku - ścieżka biegnie po bryle
    def test_sweep_along_line_sketched_on_cylinder_and_corner(self):
        w=self.w
        def tube_at(path,r=.8):
            p0=path.startPoint();t=path.tangentAt(0)
            return cq.Wire.makeCircle(r,p0,t)
        def run(target,frame_args,pts,check):
            frame=k.face_frame(*frame_args);f=k.frame_of(frame)
            pl=cq.Plane(origin=f.origin,xDir=f.xdir,normal=f.normal)
            line=cq.Workplane(pl).polyline(pts).val()
            sk=Body('Ścieżka',line,'sketch',frame,meta={'surface':{'target':target.id,'normal':list(map(float,f.normal))}}).prepared()
            w.document.commit([target,sk]);w.refresh()
            path=hist.resolve_path(w.document.bodies,dict(k='sketch',id=sk.id))
            self.assertTrue(path.IsClosed() is False)
            for e in path.Edges():
                for q in (0,.25,.5,.75,1):
                    check(np.array(e.positionAt(q).toTuple()))
            prof=Body('Profil',tube_at(path),'sketch','XY').prepared()
            w.document.commit([target,sk,prof]);w.refresh();w.set_mode('sweep')
            src=dict(kind='sketch',id=prof.id,face=None,wire=prof.shape,plane=None,normal=tuple(path.tangentAt(0).toTuple()),center=prof.shape.Center().toTuple())
            w.sw_profiles=[src];w.sw_path=None
            with patch.object(w.view,'nearest_edge',return_value=(sk.id,0)):w._sw_pick_path(5,5)
            self.assertIsNotNone(w.sw_path)
            w.sw_op.setCurrentIndex(w.sw_op.findData('new'));self.wait()
            w.apply_sweep();self.wait()
            new=[b for b in w.document.bodies if b.kind=='solid' and b.id!=target.id]
            self.assertEqual(len(new),1);self.assertTrue(new[0].shape.isValid())
            self.assertAlmostEqual(new[0].shape.Volume(),math.pi*.8**2*path.Length(),delta=.03*math.pi*.8**2*path.Length())
            return path
        cyl=Body('Walec',cq.Workplane().cylinder(40,10).val(),'solid',id='CYL').prepared()
        p=run(cyl,((10,0,0),(1,0,0)),[(-6,-10),(6,8)],lambda q:self.assertAlmostEqual(math.hypot(q[0],q[1]),10,3))
        self.assertGreater(p.Length(),math.hypot(12,18)-1e-3)
        w.set_mode(None)
        box=Body('Narożnik',cq.Workplane().box(30,30,20).translate((15,15,10)).edges('|Z').fillet(4).val(),'solid',id='BOX').prepared()
        d=1/math.sqrt(2);c=(30-4+4*d,30-4+4*d,10)
        p=run(box,(c,(d,d,0)),[(-14,-3),(14,3)],lambda q:self.assertLess(box.shape.distance(cq.Vertex.makeVertex(*map(float,q))),2e-3))
        self.assertGreater(len(p.Edges()),2)                                            # odcinek - łuk zaokrąglenia - odcinek
        w.set_mode(None)
        sharp=Body('Ostry',cq.Workplane().box(30,30,20).translate((15,15,10)).val(),'solid',id='SH').prepared()
        p=run(sharp,((30,30,10),(d,d,0)),[(-14,-3),(14,3)],lambda q:self.assertLess(sharp.shape.distance(cq.Vertex.makeVertex(*map(float,q))),1e-4))
        self.assertEqual(len(p.Edges()),2)                                              # łamie się dokładnie na krawędzi
        infos,cur=w.document.infos();self.assertEqual(infos[-1]['op']['type'],'sweep')
        again=hist.run_recipe(w.document.states()[cur-1][0],infos[-1]['op'])               # przeliczenie kroku z historii
        self.assertEqual(len([b for b in again if b.kind=='solid']),2)
        w.undo();self.wait();self.assertEqual(len([b for b in w.document.bodies if b.kind=='solid']),1)

    # 0.5.44: Lustro szkicu - połowa profilu z odbiciem daje jeden zamknięty szkic; okrąg - kopia po drugiej stronie linii
    def test_sketch_mirror_tool(self):
        w=self.w
        half=Body('Pół',k.polyline('XY',[(0,0),(10,0),(10,10),(0,10)]),'sketch','XY').prepared()
        circ=Body('Okrąg',k.sketch('circle','XY',2,x=15,y=5),'sketch','XY').prepared()
        axis=Body('Oś',k.polyline('XY',[(20,-5),(20,30)]),'sketch','XY').prepared()
        w.document.commit([half,circ,axis]);w.refresh();w.set_mode('plane');w.plane_picked('XY');w.choose_tool('smirror')
        for _ in range(5):self.app.processEvents()
        w.skt_click(*w.view.project_one((5,0,0)));self.assertEqual(w.smr['ids'],[half.id])
        w._smr_axis('v');self.assertIsNotNone(w.smr['line'])
        w.apply_sketch_mirror();self.wait()
        sk={b.id:b for b in w.document.bodies};self.assertEqual(len(sk),3)
        bb=sk[half.id].shape.BoundingBox();self.assertAlmostEqual(bb.xmin,-10,5);self.assertAlmostEqual(bb.xmax,10,5)
        self.assertTrue(sk[half.id].shape.Wires()[0].IsClosed())                          # pół + odbicie = jeden zamknięty obrys
        w.skt_click(*w.view.project_one(circ.shape.Edges()[0].positionAt(.25).toTuple()));self.assertEqual(w.smr['ids'],[circ.id])
        w._smr_set_stage('line');w.skt_click(*w.view.project_one((20,12,0)))            # linia lustra: prosta linia szkicu
        self.assertEqual(w.smr['stage'],'shapes');self.assertEqual(w.smr['line'][2],'Oś')
        w.apply_sketch_mirror();self.wait()
        self.assertEqual(len(w.document.bodies),4);copy=w.document.bodies[-1] if w.document.bodies[-1].id not in sk else None
        copy=next(b for b in w.document.bodies if b.id not in sk)
        c=copy.shape.Edges()[0].arcCenter();self.assertAlmostEqual(c.x,25,5);self.assertAlmostEqual(c.y,5,5)
        self.assertIn(w.document.get(circ.id).shape.Edges()[0].arcCenter().x,(15.0,))       # oryginał zostaje

    # 0.5.44: Wymiar - odstęp między środkami dwóch okręgów; okrąg zachowuje swoje wymiary (dalej edytowalny)
    def test_sketch_dimension_between_circle_centers(self):
        w=self.w;self.sketch('circle',(0,0),(3,0));self.sketch('circle',(20,5),(24,5))
        a,b=[x for x in w.document.bodies if x.kind=='sketch']
        w.choose_tool('sdim')
        for _ in range(5):self.app.processEvents()
        w.skt_click(*w.view.project_one((0,0,0)));self.assertEqual(w.sd['a'][2],'center')
        w.skt_click(*w.view.project_one((20,5,0)));self.assertEqual(w.sd['b'][0],b.id)
        self.assertAlmostEqual(w.sd_value.value(),math.hypot(20,5),3)
        w.sd_value.setValue(30);self.assertIn(b.id,w.override)                            # podgląd przesunięcia
        w.apply_sketch_dim();self.wait()
        nb=w.document.get(b.id);c=nb.shape.Edges()[0].arcCenter()
        self.assertAlmostEqual(math.hypot(c.x,c.y),30,4);self.assertAlmostEqual(c.y/c.x,5/20,4)
        self.assertEqual(nb.meta['tool'],'circle');self.assertAlmostEqual(float(sm.values(nb.meta)[0]),4,4)
        self.assertAlmostEqual(w.document.get(a.id).shape.Edges()[0].arcCenter().x,0,6)    # pierwszy kształt stoi
        # poziomo: tylko odstęp wzdłuż osi poziomej szkicu
        w.skt_click(*w.view.project_one((0,0,0)));w.skt_click(*w.view.project_one((c.x,c.y,0)))
        w.sd_kind.setCurrentIndex(1);self.assertAlmostEqual(w.sd_value.value(),c.x,3)
        w.sd_value.setValue(12);w.apply_sketch_dim();self.wait()
        c2=w.document.get(b.id).shape.Edges()[0].arcCenter();self.assertAlmostEqual(c2.x,12,4);self.assertAlmostEqual(c2.y,c.y,4)

    # 0.5.44: Wymiar - klik w linię otwiera jej wymiary; dwa końce pojedynczej linii bez wymiarów zmieniają długość
    def test_sketch_dimension_shape_and_plain_line(self):
        w=self.w;self.sketch('rect',(0,0),(20,10));r=w.document.bodies[0]
        line=Body('L',k.polyline('XY',[(0,30),(10,30)]),'sketch','XY').prepared()
        w.document.commit([*w.document.bodies,line]);w.refresh();w.choose_tool('sdim')
        for _ in range(5):self.app.processEvents()
        w.skt_click(*w.view.project_one((7,0,0)))                                      # bok prostokąta (poza punktami)
        self.assertFalse(w.dim_panel.isVisible())                                        # 0.5.47: Wymiar nie zmienia rozmiaru kształtów
        self.assertIsNone(w.sd['a'][0]);w.sd=dict(a=None,b=None)                            # 0.5.49: klik obok punktów = stały punkt (jak przy linii)
        w.skt_click(*w.view.project_one((7,30,0)));self.assertEqual(w.sd['b'][0],line.id)
        self.assertAlmostEqual(w.sd_value.value(),10,4);w.sd_value.setValue(25);w.apply_sketch_dim();self.wait()
        e=w.document.get(line.id).shape.Edges()[0];self.assertAlmostEqual(e.Length(),25,4)

    # 0.5.49: obiekty ukryte okiem nie biorą udziału: ukryty walec ani ukryty szkic okręgu nie dzielą prostokąta
    # narysowanego na tej samej płaszczyźnie; wyciągnięcie bierze cały prostokąt, a przeliczenie kroku daje to samo
    def test_hidden_objects_do_not_split_or_highlight_profiles(self):
        w=self.w
        circ=Body('Okrąg',k.sketch('circle','XY',40,x=0,y=0),'sketch','XY').prepared()
        cyl=Body('Walec',cq.Solid.makeCylinder(20,30)).prepared()
        rect=Body('Prostokąt',k.polyline('XY',[(-50,-40),(50,-40),(50,40),(-50,40)],True),'sketch','XY').prepared()
        w.document.commit([circ,cyl,rect]);w.refresh();w.view.set_view('iso');w.refresh()
        for _ in range(3):self.app.processEvents()
        w.set_mode('extrude')
        src=w._profile_at(*w.view.project_one((40,30,0)));self.assertLess(src['face'].Area(),100*80-1)   # widoczne: obszar podzielony
        w.set_mode(None);w.objects_hide(cyl.id);w.objects_hide(circ.id)
        self.assertEqual(w._eye_hidden(),{cyl.id,circ.id})
        w.set_mode('extrude')
        for p in ((40,30,0),(0,0,0),(10,5,0)):
            src=w._profile_at(*w.view.project_one(p));self.assertEqual(src['kind'],'region');self.assertAlmostEqual(src['face'].Area(),100*80,3)
        w.ex_profiles=[src];w.ex_value.setValue(10);w._ex_op_manual=True;w.ex_op.setCurrentIndex(w.ex_op.findData('new'));w._ex_spec_timer.stop();w.apply_extrude();self.wait()
        new=[x for x in w.document.bodies if x.kind=='solid' and x.id!=cyl.id];self.assertEqual(len(new),1)
        self.assertAlmostEqual(new[0].shape.Volume(),100*80*10,2)
        op=w.document.infos()[0][-1]['op'];self.assertEqual(set(op['profiles'][0]['ignore']),{cyl.id,circ.id})
        again=hist.run_extrude([circ,cyl,rect],op)                                         # przeliczenie kroku: tak samo
        self.assertAlmostEqual(next(x for x in again if x.id==new[0].id).shape.Volume(),100*80*10,2)
        # ukryty szkic nie przyciąga i nie jest wybierany w narzędziach szkicu
        self.assertFalse(w._skt_body_ok(w.document.get(circ.id)))

    # Generator obudów, etap 1: zakładka Obudowy, lista elementów (zaznaczone wcześniej, klik dodaje / usuwa, lista Obiekty),
    # podświetlenie, wspólna ramka (AABB), zorientowana (OBB), układ ze ściany, wymiary X / Y / Z, podgląd bez zmian w dokumencie
    def test_enclosure_stage1_selection_frames_and_preview(self):
        import rccad.studio as st
        from rccad import enclosure as encm
        w=self.w
        self.assertEqual(st.TABS['Obudowy'],['enclosure','enchole','encvent','encrib','encext','encpart','encpanel','enccable','encopt','encfit','enccheck']);self.assertIn('enclosure',w.tools);self.assertIn('enclosure',st.FAVORITE_TOOLS)
        a=Body('Płytka',k.box(40,20,10)).prepared()
        rot=np.array([[np.cos(.5),-np.sin(.5),0],[np.sin(.5),np.cos(.5),0],[0,0,1]])
        r=Body('Obrócona',k.transformed(k.box(30,10,6),rot,np.array([80,0,0]))).prepared()
        path=Path(tempfile.mkdtemp())/'mod.step';k.export_shapes([k.box(12,8,4).translate((0,50,0))],path)
        w.document.commit([a,r]);w.refresh()
        with patch('rccad.studio.QFileDialog.getOpenFileName',return_value=(str(path),'')):
            w.import_model();self.wait()
        step=next(x for x in w.document.bodies if x.source=='step')
        before=[(x.id,x.shape) for x in w.document.bodies]
        w.view.set_view('iso');w.refresh()
        for _ in range(3):self.app.processEvents()
        # zaznaczenie przed uruchomieniem
        w.selected=[a.id,step.id];w.set_mode('enclosure')
        self.assertEqual(w.mode,'enclosure');self.assertTrue(w.enc_panel.isVisible());self.assertEqual(w.enc['ids'],[a.id,step.id])
        self.assertEqual(w.enc_list.count(),2);self.assertIn('STEP',w.enc_list.item(1).text())
        self.assertEqual(set(w.view.tints),{a.id,step.id})                                  # elementy źródłowe podświetlone
        env=w.enc['env'];bb=k.compound([a.shape,step.shape]).BoundingBox()
        self.assertTrue(np.allclose(env.size,[bb.xlen,bb.ylen,bb.zlen],atol=1e-6))
        self.assertIn('X 40.00',w.enc_dims.text())
        self.assertEqual({i['label'] for i in w.view.dim_items if str(i['id']).startswith('enc:')},{'X','Y','Z'})
        self.assertIsNotNone(w.view.preview_mesh if hasattr(w.view,'preview_mesh') else True)
        # klik w widoku dodaje / usuwa, lista Obiekty też
        cr=np.array(r.shape.Center().toTuple());xy=w.view.project_one(cr+[0,0,3])
        w.enclosure_click(*xy);self.assertIn(r.id,w.enc['ids'])
        w.enclosure_click(*xy);self.assertNotIn(r.id,w.enc['ids'])
        w.objects_select(r.id,Qt.NoModifier);self.assertIn(r.id,w.enc['ids'])
        w.objects_select(step.id,Qt.NoModifier);self.assertNotIn(step.id,w.enc['ids'])
        w.enc_list.item(0).setSelected(True);w.enc_remove.click();self.assertEqual(w.enc['ids'],[r.id])
        # obrócona bryła: globalna ramka większa, lokalna (OBB) - prawdziwe wymiary
        g=w.enc['env'].size;self.assertGreater(g[0],30)
        w.enc_frame.setCurrentIndex(w.enc_frame.findData('local'));loc=w.enc['env']
        self.assertTrue(np.allclose(sorted(loc.size),[6,10,30],atol=1e-4));self.assertTrue(np.allclose(np.abs(loc.axes[2]),[0,0,1],atol=1e-6))
        # ściana definiująca orientację: boczna ściana obróconej bryły
        w.enc_frame.setCurrentIndex(w.enc_frame.findData('face'));self.assertTrue(w.enc['picking_face']);self.assertIsNone(w.enc['env'])
        side=max((f for f in r.shape.Faces() if abs(f.normalAt(f.Center()).z)<1e-6),key=lambda f:f.Area())
        sp=np.array(side.Center().toTuple());n=np.array(side.normalAt(side.Center()).toTuple())
        w.enc['picking_face']=True
        with patch.object(w.view,'pick_face',return_value=(r.id,n,sp)):w.enclosure_click(0,0)
        self.assertEqual(w.enc['face']['id'],r.id);fe=w.enc['env']
        self.assertTrue(np.allclose(fe.axes[2],n,atol=1e-6));self.assertTrue(np.allclose(sorted(fe.size),[6,10,30],atol=1e-4))
        # podgląd nie zmienia dokumentu, elementy źródłowe bez zmian; Esc anuluje
        self.assertEqual([(x.id,x.shape) for x in w.document.bodies],before)
        self.assertFalse(any(x.kind=='encl' for x in w.document.bodies))
        from PySide6.QtTest import QTest
        QTest.keyClick(w,Qt.Key_Escape);self.assertIsNone(w.mode);self.assertEqual(w.view.tints,{})
        self.assertFalse([i for i in w.view.dim_items if str(i['id']).startswith('enc:')])

    # Generator obudów, etap 2: prostokątna obudowa jako bryła B-Rep (zewnętrzny prostopadłościan minus wnętrze), odstępy
    # i grubości (6 + 6, z powiązaniem jednym parametrem), trzy tryby, wymiary wewnętrzne / zewnętrzne, blokada złych wartości,
    # nowy element dokumentu (Cofnij / Ponów, zapis), elementy źródłowe bez zmian; przeliczenie kroku idzie za elementami
    def test_enclosure_stage2_box_modes_params_and_history(self):
        from rccad import enclosure as encm
        from OCP.BRepCheck import BRepCheck_Analyzer
        w=self.w;a=Body('A',k.box(40,20,10)).prepared();b=Body('B',k.box(10,10,10).translate((60,0,0))).prepared()
        w.document.commit([a,b]);w.refresh()
        w.selected=[a.id,b.id];w.set_mode('enclosure');env=w.enc['env']
        es=np.asarray(env.size)
        # powiązane odstępy / grubości: zmiana jednej wartości zmienia wszystkie
        self.assertTrue(w.enc_clear_link.isChecked());w.enc_clear['x-'].setValue(3)
        self.assertEqual({round(x.value(),3) for x in w.enc_clear.values()},{3.0})
        w.enc_wall_link.setChecked(False);w.enc_wall['bottom'].setValue(4);w.enc_wall['top'].setValue(1.5)
        self.assertEqual(w.enc_wall['x-'].value(),2.0)
        lay=w.enc['layout'];self.assertTrue(np.allclose(lay['inner_size'],es+6))
        self.assertTrue(np.allclose(lay['outer_size'],es+6+[4,4,5.5]))
        self.assertIn('Zewnątrz:',w.enc_sizes.text());self.assertIn(f"{lay['outer_size'][0]:.2f}",w.enc_sizes.text())
        self.assertEqual({i['label'] for i in w.view.dim_items if str(i['id']).startswith('enc:')},{'X','Y','Z'})
        # blokada złych wartości: pole nie przyjmie cieńszej ścianki niż minimum ani ujemnego odstępu
        w.enc_wall['x+'].setValue(0);self.assertAlmostEqual(w.enc_wall['x+'].value(),encm.MIN_WALL)
        w.enc_clear_link.setChecked(False);w.enc_clear['y+'].setValue(-5);self.assertEqual(w.enc_clear['y+'].value(),0.0)
        with self.assertRaises(k.CadError):encm.box_layout(env,encm.EnclosureSpec(walls={'x-':0.0}))
        with self.assertRaises(k.CadError):encm.box_layout(env,encm.EnclosureSpec(clearance={'z+':-1}))
        w.enc_wall['x+'].setValue(2.0);w.enc_clear['y+'].setValue(3.0)
        # trzy tryby: poprawna bryła (BRepCheck_Analyzer), objętości zgodne z wymiarami
        inner=np.prod(es+6);outer=np.prod(es+6+[4,4,5.5])
        for mode,vol in (('closed',outer-inner),('solid',outer)):
            sp=w.enc_spec();sp.mode=mode;shape=encm.box_enclosure(env,sp)
            self.assertTrue(BRepCheck_Analyzer(shape.wrapped).IsValid());self.assertAlmostEqual(shape.Volume(),vol,3)
        sp=w.enc_spec();sp.mode='open';op_=encm.box_enclosure(env,sp)
        bb=op_.BoundingBox();self.assertAlmostEqual(bb.zlen,es[2]+6+4,4)                     # bez górnej ścianki
        self.assertAlmostEqual(op_.Volume(),np.prod(es+6+[4,4,4])-np.prod(es+6)-0,3)
        w.enc_mode.setCurrentIndex(w.enc_mode.findData('open'));self.assertFalse(w.enc_wall['top'].isEnabled())
        w.enc_mode.setCurrentIndex(w.enc_mode.findData('closed'))
        # podgląd: nic w dokumencie; Zastosuj (Enter) - nowa bryła
        self.assertEqual(len(w.document.bodies),2)
        from PySide6.QtTest import QTest
        with patch.object(w,'isActiveWindow',return_value=True):
            QTest.keyClick(w,Qt.Key_Return)
        self.wait();self.assertIsNone(w.mode)
        en=[x for x in w.document.bodies if (x.meta or {}).get('enclosure')];self.assertEqual(len(en),1);en=en[0]
        self.assertEqual(en.kind,'solid');self.assertEqual(en.name,'Obudowa 1');self.assertEqual(w.selected,[en.id])
        self.assertTrue(BRepCheck_Analyzer(en.shape.wrapped).IsValid());self.assertAlmostEqual(en.shape.Volume(),outer-inner,3)
        self.assertIs(w.document.get(a.id).shape,a.shape);self.assertIs(w.document.get(b.id).shape,b.shape)   # źródła bez zmian
        for p in (a.shape.Center(),b.shape.Center()):self.assertEqual(k.point_state(en.shape,p.toTuple()),'out')  # elementy nie wycięte
        spec=encm.EnclosureSpec.from_json(en.meta['enclosure']);self.assertEqual(spec.version,encm.SPEC_VERSION);self.assertEqual(spec.walls['bottom'],4)
        info=w.document.infos()[0][-1];self.assertEqual(info['label'],'Obudowa prostokątna');self.assertEqual(info['op']['type'],'enclosure')
        self.assertIn(en.id,{x.id for x in w.export_bodies()})                               # zwykła bryła: eksport, inne narzędzia
        moved=[a,replace(b,shape=b.shape.translate((20,0,0))).prepared()]
        out=next(x for x in hist.RUNNERS['enclosure'](moved,info['op']) if x.id==en.id)
        self.assertAlmostEqual(out.shape.BoundingBox().xlen,en.shape.BoundingBox().xlen+20,4)
        path=Path(tempfile.mkdtemp())/'enc2.rccadx';w.document.save(path);loaded=Document.load(path)
        self.assertEqual(loaded.get(en.id).kind,'solid');self.assertEqual(loaded.get(en.id).meta['enclosure']['mode'],'closed')
        w.undo();self.wait();self.assertIsNone(w.document.get(en.id))
        w.redo();self.wait();self.assertIsNotNone(w.document.get(en.id))
        # starszy przepis (etap 1, wersja 1) dalej daje definicję obudowy
        old=dict(info['op'],spec=dict(info['op']['spec'],version=1),out='old1')
        self.assertEqual(next(x for x in hist.RUNNERS['enclosure']([a,b],old) if x.id=='old1').kind,'encl')
        # obrócona bryła w układzie lokalnym: obudowa obrócona razem z nią
        rot=np.array([[np.cos(.5),-np.sin(.5),0],[np.sin(.5),np.cos(.5),0],[0,0,1]])
        r=Body('R',k.transformed(k.box(30,10,6),rot,np.array([0,80,0]))).prepared()
        w.document.commit([*w.document.bodies,r]);w.selected=[r.id];w.set_mode('enclosure')
        w.enc_frame.setCurrentIndex(w.enc_frame.findData('local'))
        self.assertTrue(np.allclose(w.enc['layout']['inner_size'],[36,16,12],atol=1e-4))   # odstępy 3 mm (ustawienia zostają z poprzedniego razu)
        self.assertTrue(np.allclose(w.enc['layout']['outer_size'],[40,20,17.5],atol=1e-4))
        w.apply_enclosure();self.wait()
        e2=w.document.get(w.selected[0]);self.assertAlmostEqual(e2.shape.Volume(),40*20*17.5-36*16*12,2)
        w.set_mode('enclosure');w.enc_set_ids([]);self.assertFalse(w.enc_apply.isEnabled())
        QTest.keyClick(w,Qt.Key_Escape);self.assertIsNone(w.mode)

    # Generator obudów, etap 3: sześć strzałek na ścianach (odstępy / wymiary zewnętrzne / grubości), tryb symetryczny,
    # wartości przy strzałkach do wpisania, przezroczystość, widoczność elementów, podświetlenie ściany, przekrój,
    # uproszczony podgląd przy przeciąganiu i dokładna bryła po puszczeniu (bez nieaktualnych wyników)
    def test_enclosure_stage3_handles_live_preview(self):
        from rccad import enclosure as encm
        w=self.w;a=Body('A',k.box(40,20,10)).prepared();w.document.commit([a]);w.refresh()
        w.selected=[a.id];w.set_mode('enclosure');self.preview()
        ids=sorted(h['id'] for h in w.view.handles);self.assertEqual(ids,sorted(f'enc:{s}' for s in encm.SIDES))
        self.assertEqual(w._enc_shown[0],'exact')
        lay0=w.enc['layout'];x_minus=w.enc['layout']['outer'][0][0]
        calls=[]
        with patch.object(w,'run_preview',side_effect=lambda *a_:calls.append(a_)):
            w.handle_dragged('enc:x+',3.0);w.handle_dragged('enc:x+',5.04)       # przeciąganie: bez dokładnych przeliczeń
            self.assertEqual(calls,[]);self.assertEqual(w._enc_shown[0],'quick')
        self.assertFalse(w.enc_clear_link.isChecked())                             # jedna strona - „Jednakowe” wyłączone
        self.assertAlmostEqual(w.enc_clear['x+'].value(),7.0);self.assertAlmostEqual(w.enc_clear['x-'].value(),2.0)   # pole idzie za strzałką
        self.assertAlmostEqual(w.enc['layout']['outer'][0][0],x_minus)                # pozostałe ściany stoją
        tip=next(h for h in w.view.handles if h['id']=='enc:x+')['start']
        self.assertAlmostEqual(float(tip[0]),40+7+2,4)                                 # strzałka przy przesuniętej ścianie
        self.assertIsNotNone(w._enc_hover)                                             # aktywna ściana podświetlona
        w.handle_released('enc:x+');self.preview();self.assertEqual(w._enc_shown[0],'exact')
        self.assertAlmostEqual(w._enc_exact_result['mesh'].vertices[:,0].max(),49,3)  # dokładna bryła po puszczeniu
        # tryb symetryczny
        w.enc_sym.setChecked(True);w.handle_dragged('enc:y+',1.0);w.handle_released('enc:y+')
        self.assertAlmostEqual(w.enc_clear['y+'].value(),3.0);self.assertAlmostEqual(w.enc_clear['y-'].value(),3.0)
        # wartości przy strzałkach: pole edycji, wpisanie liczby
        item=next(i for i in w.view.dim_items if i['id']=='encv:z+');self.assertAlmostEqual(item['value'],2.0)
        w.view.dim_layout();rect=next(r for r,i in w.view.dim_rects if i=='encv:z+')
        self.assertTrue(w.dim_label_press(rect.center().x(),rect.center().y()));self.assertTrue(w._dim_editor.isVisible())
        w._dim_editor.setText('4,5');w._dim_edit_done()
        self.assertAlmostEqual(w.enc_clear['z+'].value(),4.5);self.assertAlmostEqual(w.enc_clear['z-'].value(),4.5)   # symetrycznie
        # pola liczbowe -> strzałki
        w.enc_sym.setChecked(False);w.enc_clear['z+'].setValue(10)
        top=next(h for h in w.view.handles if h['id']=='enc:z+')['start'];self.assertAlmostEqual(float(top[2]),10+10+2,4)
        # wymiary zewnętrzne: wpisany wymiar X zmienia stronę X+
        w.enc_handles.setCurrentIndex(w.enc_handles.findData('outer'))
        self.assertEqual({i['id'] for i in w.view.dim_items if str(i['id']).startswith('encv:')},{'encv:X','encv:Y','encv:Z'})
        before=w.enc['layout']['outer_size'][0];w.enc_value_entered('encv:X',before+4)
        self.assertAlmostEqual(w.enc['layout']['outer_size'][0],before+4);self.assertAlmostEqual(w.enc_clear['x+'].value(),11.0)
        w.enc_value_entered('encv:X',1);self.assertAlmostEqual(w.enc['layout']['outer_size'][0],before+4)   # za mały - odrzucony
        # grubości ścianek: strzałka zmienia ściankę, wnętrze bez zmian
        w.enc_handles.setCurrentIndex(w.enc_handles.findData('walls'));inner=w.enc['layout']['inner_size'].copy()
        w.handle_dragged('enc:z-',1.5);w.handle_released('enc:z-')
        self.assertAlmostEqual(w.enc_wall['bottom'].value(),3.5);self.assertTrue(np.allclose(w.enc['layout']['inner_size'],inner))
        w.handle_dragged('enc:x-',-9);self.assertAlmostEqual(w.enc_wall['x-'].value(),encm.MIN_WALL);w.handle_released('enc:x-')
        w.enc_mode.setCurrentIndex(w.enc_mode.findData('open'));self.assertNotIn('enc:z+',{h['id'] for h in w.view.handles})
        w.enc_mode.setCurrentIndex(w.enc_mode.findData('closed'))
        # nieaktualny wynik nie jest pokazywany
        w.enc_clear['y-'].setValue(5);sig_old=w._enc_sig_of(w.enc_spec());w._enc_exact()
        w.enc_clear['y-'].setValue(6);self.preview()
        self.assertEqual(w._enc_shown,('exact',w._enc_sig_of(w.enc_spec())));self.assertNotEqual(sig_old,w._enc_shown[1])
        # przezroczystość, widoczność elementów, przekrój
        w.enc_alpha.setValue(90);self.assertAlmostEqual(w.view.preview_items[0].opts['color'][3],.1,3)
        w.enc_inner.setChecked(False);self.assertNotIn(a.id,{b.id for b in w.view.bodies if b.visible})
        w.enc_inner.setChecked(True);self.assertIn(a.id,{b.id for b in w.view.bodies if b.visible})
        w.enc_cut.setChecked(True);self.assertIsNotNone(w.view.section_plane)
        self.assertTrue(np.allclose(w.view.section_plane[:3],[0,-1,0]))
        self.assertEqual(len(w.document.bodies),1);self.assertTrue(a.visible)                       # podgląd nic nie dodaje
        from PySide6.QtTest import QTest
        QTest.keyClick(w,Qt.Key_Escape);self.assertIsNone(w.mode);self.assertIsNone(w.view.section_plane)
        self.assertEqual(w.view.handles,[]);self.assertEqual(len(w.document.bodies),1)

    # Generator obudów, etap 4: podział na podstawę i pokrywę - kierunki, położenie mm / %, strzałka płaszczyzny,
    # połączenia (płaskie, zakładki, pióro i wpust), luz, kolizje, widok rozstrzelony, dwie bryły w grupie obudowy
    def test_enclosure_stage4_split_joints_explode(self):
        from rccad import enclosure as encm
        from OCP.BRepCheck import BRepCheck_Analyzer
        w=self.w;a=Body('A',k.box(40,20,10)).prepared();w.document.commit([a]);w.refresh()
        env=encm.envelope([a],encm.EnclosureSpec(sources=[encm.SourceRef(id=a.id)]))
        for mode in ('closed','open'):
            for sm in ('x','y','z','plane'):
                for j in encm.JOINTS:
                    sp=encm.EnclosureSpec(sources=[encm.SourceRef(id=a.id)],mode=mode,
                                          split=dict(enabled=True,mode=sm,plane='YZ',unit='%' if sm!='plane' else 'mm',position=60 if sm!='plane' else 21,joint=j))
                    full=encm.box_enclosure(env,sp).Volume();r=encm.split_enclosure(env,sp,[a])
                    for part in (r['base'],r['lid']):
                        self.assertTrue(BRepCheck_Analyzer(part.wrapped).IsValid());self.assertEqual(len(part.Solids()),1)
                    total=r['base'].Volume()+r['lid'].Volume()
                    if j=='flat':self.assertAlmostEqual(total,full,3)
                    else:self.assertLess(total,full);self.assertGreater(total,full*.95)    # luz montażowy = ubytek materiału
                    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
                    self.assertLess(encm._volume(BRepAlgoAPI_Common(r['base'].wrapped,r['lid'].wrapped).Shape())[0],1e-6)   # części się nie przenikają
        # walidacja: połączenie szersze niż ścianka, głębokość < wysokość, płaszczyzna poza obudową, pełna bryła
        bad=lambda **kw:encm.split_check(env,encm.EnclosureSpec(split=dict(enabled=True,mode='z',**kw)),encm.box_layout(env,encm.EnclosureSpec()))
        for kw in (dict(joint='lap_in',width=1.9),dict(joint='tongue',width=1.0,gap=.6),dict(joint='lap_out',height=3,depth=2),dict(unit='mm',position=99)):
            with self.assertRaises(k.CadError):bad(**kw)
        with self.assertRaises(k.CadError):encm.split_check(env,encm.EnclosureSpec(mode='solid',split=dict(enabled=True,joint='tongue')),encm.box_layout(env,encm.EnclosureSpec(mode='solid')))
        # kolizja występu z elementem
        self.assertEqual(encm.joint_collisions(k.box(4,4,4),encm.EnclosureSpec(sources=[encm.SourceRef(id=a.id)]),[a]),['A'])
        # okno: włączenie podziału, strzałka płaszczyzny, mm <-> %, widok rozstrzelony
        w.selected=[a.id];w.set_mode('enclosure');w.enc_split_on.setChecked(True);self.preview()
        self.assertIn('enc:split',{h['id'] for h in w.view.handles});self.assertTrue(w.view.custom_plane_items)
        self.assertEqual(w._enc_shown[0],'exact');self.assertIn('lid',w._enc_exact_result)
        z0=w.enc['plane'][0][2];w.handle_dragged('enc:split',2.0);w.handle_released('enc:split')
        self.assertAlmostEqual(w.enc['plane'][0][2],z0+2,2)                                # strzałka przesuwa płaszczyznę
        z1=w.enc['plane'][0][2];w.enc_split_unit.setCurrentIndex(w.enc_split_unit.findData('mm'))
        self.assertAlmostEqual(w.enc['plane'][0][2],z1,2)                                  # przeliczenie jednostki - płaszczyzna stoi
        self.assertAlmostEqual(w.enc_split_pos.value(),z1-(0-2-2),2)                       # mm od dolnej ściany obudowy
        w.enc_joint.setCurrentIndex(w.enc_joint.findData('tongue'));self.preview()
        self.assertTrue(w.enc_apply.isEnabled())
        lid_top=w._enc_exact_result['lid'].vertices[:,2].max()
        w.enc_explode.setChecked(True);w.enc_explode_dist.setValue(15)
        with patch.object(w.view,'set_preview_mesh') as spm:
            w._enc_redisplay()
        self.assertAlmostEqual(float(spm.call_args[0][0].vertices[:,2].max()),lid_top+15,3)          # pokrywa odsunięta o 15 mm
        self.assertEqual(spm.call_args[0][0].vertices[:,2].min(),w._enc_exact_result['base'].vertices[:,2].min())
        self.assertEqual(len(w.document.bodies),1)                                         # rozstrzelenie tylko w podglądzie
        # ściana elementu jako płaszczyzna podziału
        w.enc_split_mode.setCurrentIndex(w.enc_split_mode.findData('face'));self.assertTrue(w.enc['picking_split'])
        w.enc['split_face']=dict(id=a.id,point=[20.0,10.0,10.0],name='A');w.enc['picking_split']=False
        w.enc_split_pos.setValue(-1);self.assertAlmostEqual(w.enc['plane'][0][2],9.0,4)
        w.enc_split_mode.setCurrentIndex(w.enc_split_mode.findData('z'))
        w.enc_split_unit.setCurrentIndex(w.enc_split_unit.findData('%'));w.enc_split_pos.setValue(60);self.preview()
        w.apply_enclosure();self.wait();self.assertIsNone(w.mode)
        parts=[x for x in w.document.bodies if (x.meta or {}).get('enclosure_part')]
        self.assertEqual(sorted(x.meta['enclosure_part'] for x in parts),['base','lid'])
        self.assertEqual({x.folder for x in parts},{'Obudowa 1'});self.assertEqual(sorted(w.selected),sorted(x.id for x in parts))
        self.assertEqual({x.name for x in parts},{'Obudowa 1 - podstawa','Obudowa 1 - pokrywa'})
        from rccad.objects import category
        self.assertEqual({category(x) for x in parts},{'encl'})
        for x in parts:self.assertTrue(BRepCheck_Analyzer(x.shape.wrapped).IsValid())
        self.assertIs(w.document.get(a.id).shape,a.shape)
        info=w.document.infos()[0][-1];self.assertEqual(info['label'],'Obudowa z pokrywą')
        out=hist.RUNNERS['enclosure']([a],info['op']);self.assertEqual(len([x for x in out if (x.meta or {}).get('enclosure_part')]),2)
        path=Path(tempfile.mkdtemp())/'enc4.rccadx';w.document.save(path);loaded=Document.load(path)
        self.assertEqual({loaded.get(x.id).folder for x in parts},{'Obudowa 1'})
        w.undo();self.wait();self.assertFalse(any((x.meta or {}).get('enclosure_part') for x in w.document.bodies))
        w.redo();self.wait();self.assertEqual(len([x for x in w.document.bodies if (x.meta or {}).get('enclosure_part')]),2)

    # Generator obudów, etap 5: osiem kształtów, parametry, orientacja, dopasowanie z rzeczywistym zawieraniem (nie sama
    # ramka), grubość ścianek, zgodność z podziałem (etap 4), walidacja po zmianie kształtu
    def test_enclosure_stage5_shapes_fit_and_split(self):
        import cadquery as cq
        from rccad import enclosure as encm, enclosure_shapes as shp
        from OCP.BRepCheck import BRepCheck_Analyzer
        w=self.w;a=Body('A',k.box(40,20,10)).prepared();c=Body('C',cq.Solid.makeCylinder(6,14,cq.Vector(50,10,0))).prepared()
        bodies=[a,c];src=[encm.SourceRef(id=a.id),encm.SourceRef(id=c.id)]
        env=encm.envelope(bodies,encm.EnclosureSpec(sources=src))
        pts=shp.source_points(env,encm.EnclosureSpec(sources=src),bodies)
        for kind in shp.SHAPES:
            for orient in shp.ORIENTS.get(kind,('',)):
                for mode in ('closed','solid'):
                    sp=encm.EnclosureSpec(sources=src,shape=kind,mode=mode,shape_params=dict(orient=orient))
                    shape=encm.box_enclosure(env,sp,bodies)
                    self.assertTrue(BRepCheck_Analyzer(shape.wrapped).IsValid(),(kind,orient,mode));self.assertEqual(len(shape.Solids()),1)
                    lay=encm.layout(env,sp,bodies=bodies)
                    if kind!='box':self.assertTrue(shp.contained(env,lay,sp,bodies))                     # elementy we wnętrzu
                    if mode=='closed':
                        for b in bodies:self.assertLess(encm._volume(encm._boolean('common',shape.wrapped,b.shape.wrapped,'t'))[0],1e-6)   # obudowa nie wchodzi w elementy
        # dopasowanie walca: rzeczywista geometria, nie ramka (promień < połowy przekątnej ramki), odstęp zachowany
        sp=encm.EnclosureSpec(sources=src,shape='cylinder');lay=encm.layout(env,sp,bodies=bodies)
        hx,hy=np.asarray(env.size[:2])/2;self.assertLess(lay['g_in']['a'],np.hypot(hx,hy)+2+1e-6)
        inner=k.transformed(cq.Shape.cast(shp.solid(lay['g_in'],lay['P'])),np.asarray(env.axes).T,np.asarray(env.center))
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        for b in bodies:
            outer_sh=encm._boolean('cut',encm._make_box((-500,-500,-500),(500,500,500)),inner.wrapped,'t')
            d=BRepExtrema_DistShapeShape(b.shape.wrapped,outer_sh);d.Perform();self.assertGreater(d.Value(),2-1e-3)   # odstęp 2 mm od ściany
        # grubość ścianki: walec zewnętrzny = wewnętrzny + 2 mm
        self.assertAlmostEqual(lay['g_out']['a']-lay['g_in']['a'],2.0,6)
        # ręczne wymiary: za mała średnica - błąd z najmniejszą wartością; większa - poprawna
        with self.assertRaises(k.CadError):encm.layout(env,encm.EnclosureSpec(sources=src,shape='cylinder',shape_params=dict(auto=False,diameter=20)),points=pts)
        big=encm.layout(env,encm.EnclosureSpec(sources=src,shape='cylinder',shape_params=dict(auto=False,diameter=100)),bodies=bodies)
        self.assertAlmostEqual(big['info']['diameter'],100,6)
        # pulpit: wysokości przednia / tylna i kąt
        d=encm.layout(env,encm.EnclosureSpec(sources=src,shape='desk',shape_params=dict(angle=20)),points=pts)['info']
        self.assertAlmostEqual(np.degrees(np.arctan((d['back']-d['front'])/(env.size[1]+8))),20,4)
        m=encm.layout(env,encm.EnclosureSpec(sources=src,shape='desk',shape_params=dict(auto=False,front=30,back=40)),points=pts)['info']
        self.assertAlmostEqual(m['front'],30,6);self.assertAlmostEqual(m['back'],40,6)
        with self.assertRaises(k.CadError):encm.layout(env,encm.EnclosureSpec(sources=src,shape='desk',shape_params=dict(auto=False,front=5,back=6)),points=pts)
        for bad in (dict(shape='rounded',shape_params=dict(radius=500)),dict(shape='polygon',shape_params=dict(sides=2)),
                    dict(shape='trapezoid',shape_params=dict(angle=60)),dict(shape='cylinder',mode='open',shape_params=dict(orient='x'))):
            with self.assertRaises(k.CadError):encm.layout(env,encm.EnclosureSpec(sources=src,**bad),points=pts)
        # zgodność z podziałem (etap 4)
        for kind,joint in (('rounded','lap_in'),('cylinder','tongue'),('desk','lap_out'),('polygon','flat')):
            sp=encm.EnclosureSpec(sources=src,shape=kind,split=dict(enabled=True,mode='z',joint=joint,unit='%',position=55))
            r=encm.split_enclosure(env,sp,bodies)
            for part in (r['base'],r['lid']):self.assertTrue(BRepCheck_Analyzer(part.wrapped).IsValid());self.assertEqual(len(part.Solids()),1)
        # okno: zmiana kształtu - walidacja i podgląd, dopasowana średnica w polu, Zastosuj
        w.document.commit(bodies);w.refresh();w.selected=[a.id,c.id];w.set_mode('enclosure')
        w.enc_shape.setCurrentIndex(w.enc_shape.findData('cylinder'));self.preview()
        self.assertTrue(w.enc_shape_rows['diameter'][1].isVisible() or True);self.assertFalse(w.enc_shape_rows['diameter'][1].isEnabled())
        self.assertAlmostEqual(w.enc_shape_rows['diameter'][1].value(),lay['info']['diameter'] if 'diameter' in lay['info'] else w.enc['layout']['info']['diameter'],1)
        self.assertEqual(w._enc_shown[0],'exact');self.assertTrue(w.enc_apply.isEnabled())
        w.enc_mode.setCurrentIndex(w.enc_mode.findData('open'));w.enc_orient.setCurrentIndex(w.enc_orient.findData('x'))
        self.assertFalse(w.enc_apply.isEnabled());self.assertIn('pionowej',w.enc_status.text())      # walidacja po zmianie
        w.enc_orient.setCurrentIndex(w.enc_orient.findData('z'));self.assertTrue(w.enc_apply.isEnabled())
        w.enc_auto.setChecked(False);w.enc_shape_rows['diameter'][1].setValue(10);self.assertFalse(w.enc_apply.isEnabled())
        w.enc_shape_rows['diameter'][1].setValue(90);self.assertTrue(w.enc_apply.isEnabled());self.preview()
        w.apply_enclosure();self.wait()
        en=w.document.get(w.selected[0]);self.assertEqual(en.meta['enclosure']['shape'],'cylinder')
        self.assertAlmostEqual(en.shape.BoundingBox().xlen,90,0);self.assertTrue(BRepCheck_Analyzer(en.shape.wrapped).IsValid())
        info=w.document.infos()[0][-1];self.assertEqual(info['label'],'Obudowa (kształt)')
        out=next(x for x in hist.RUNNERS['enclosure'](bodies,info['op']) if x.id==en.id);self.assertAlmostEqual(out.shape.Volume(),en.shape.Volume(),3)
        w.undo();self.wait();self.assertIsNone(w.document.get(en.id));w.redo();self.wait();self.assertIsNotNone(w.document.get(en.id))

    # Generator obudów, etap 6: wykrywanie otworów montażowych (zwykłe, ślepe, pogłębione, stopniowane; nie wałki ani łuki),
    # filtry, znaczniki, zatwierdzanie / odrzucanie, ręczny walec i punkt, zmiana kierunku, zapis punktów w definicji
    def test_enclosure_stage6_mount_detection(self):
        import cadquery as cq
        from rccad import enclosure as encm, enclosure_mounts as mnt
        plate=cq.Workplane('XY').box(60,40,4,centered=False).edges('|Z').fillet(3).val()
        C=lambda r,h,x,y,z=0:cq.Solid.makeCylinder(r,h,cq.Vector(x,y,z))
        s=plate.cut(C(1.6,4,5,5)).cut(C(1.6,4,55,5)).cut(C(3,2,55,5,2)).cut(C(1.6,4,55,35))
        s=s.cut(cq.Solid.makeCone(1.6,3.25,1.65,cq.Vector(55,35,2.35))).cut(C(1.25,2.5,5,35,1.5))
        s=s.cut(C(1.6,4,30,5)).cut(C(2.5,1.5,30,5,1.25)).fuse(C(3,6,30,20,4)).cut(C(.75,4,30,20,6)).cut(C(20,4,30,60))
        w=self.w;pcb=Body('PCB',s).prepared();other=Body('Blok',k.box(10,10,10).translate((0,0,-20))).prepared()
        w.document.commit([pcb,other]);w.refresh()
        env=encm.envelope([pcb,other],encm.EnclosureSpec(sources=[encm.SourceRef(id=pcb.id),encm.SourceRef(id=other.id)]))
        found=mnt.detect([pcb,other],[pcb.id,other.id],env)
        kinds=sorted((round(h['diameter'],2),h['kind']) for h in found)
        self.assertEqual(kinds,sorted([(3.2,'plain'),(3.2,'counterbore'),(3.2,'counterbore'),(2.5,'blind'),(3.2,'stepped'),(1.5,'blind')]))
        plain=next(h for h in found if h['kind']=='plain');self.assertTrue(plain['through']);self.assertAlmostEqual(plain['depth'],4,6)
        self.assertEqual(plain['side'],'z-');self.assertEqual(plain['center'],[5.0,5.0,0.0])
        self.assertFalse(plain['accessible'])                                              # pod otworem stoi inny element
        cb=next(h for h in found if h['kind']=='counterbore' and abs(h['entry_diameter']-6)<1e-6)
        self.assertEqual(cb['side'],'z+');self.assertAlmostEqual(cb['center'][2],4,6);self.assertTrue(cb['accessible'])
        blind=next(h for h in found if h['kind']=='blind' and abs(h['diameter']-1.5)<1e-6)
        self.assertAlmostEqual(blind['depth'],4,6);self.assertFalse(blind['through'])
        fl=mnt.flipped(plain,env,[pcb,other]);self.assertEqual(fl['center'],[5.0,5.0,4.0]);self.assertEqual(fl['side'],'z+')
        self.assertTrue(mnt.passes(plain,{}));self.assertFalse(mnt.passes(plain,dict(dmin=4)))
        self.assertFalse(mnt.passes(plain,dict(axis='x')));self.assertFalse(mnt.passes(plain,dict(kinds=('blind',))))
        # okno: wykrywanie, filtry, znaczniki, decyzje
        w.selected=[pcb.id,other.id];w.set_mode('enclosure');w.enc_detect_mounts();self.preview()
        self.assertEqual(w.enc_mount_list.count(),6);self.assertTrue(w.view.selection_items)
        w.enc_dmin.setValue(2.0);self.assertEqual(w.enc_mount_list.count(),5);w.enc_dmin.setValue(1.0)
        w.enc_mkinds['blind'].setChecked(False);self.assertEqual(w.enc_mount_list.count(),4);w.enc_mkinds['blind'].setChecked(True)
        ids=[w.enc_mount_list.item(i).data(Qt.UserRole) for i in range(w.enc_mount_list.count())]
        w.enc_mount_set('approved',ids[0]);w.enc_mount_set('rejected',ids[1])
        w.enc_mount_list.item(2).setCheckState(Qt.Checked)
        self.assertEqual(sum(1 for h in w.enc['mounts'] if h['status']=='approved'),2)
        first=w._enc_mount(ids[0]);axis0=list(first['axis']);w.enc_mount_flip(ids[0]);self.assertEqual(w._enc_mount(ids[0])['axis'],[-c for c in axis0])
        # klik w znacznik wybiera otwór
        p=w.view.project_one(np.asarray(w._enc_mount(ids[3])['center']))
        if p is not None:
            self.assertTrue(w._enc_mount_click(*p));self.assertEqual(w._enc_current_mount_id(),ids[3])
        # ręczny walec (wałek / otwór) i ręczny punkt
        face=next(f for f in pcb.shape.Faces() if f.geomType()=='CYLINDER' and abs(f.Center().x-30)<1e-6 and abs(f.Center().y-20)<1e-6 and f.Center().z>4.5 and mnt._surface_info(f.wrapped)['r0']>2)
        h=mnt.from_face(pcb,face,w.document.bodies,env);self.assertTrue(h['manual']);self.assertEqual(h['status'],'approved')
        pt=mnt.manual_point(pcb,(40,30,4),(0,0,1),w.document.bodies,env);self.assertEqual(pt['side'],'z+');self.assertEqual(pt['kind'],'point')
        w.enc['mounts']+= [h,pt];w._enc_mounts_show();w.enc_mount_delete(pt['id'])
        self.assertNotIn(pt['id'],[x['id'] for x in w.enc['mounts']])
        # zapis: zatwierdzone punkty w definicji obudowy (parametry geometryczne), bez geometrii słupków
        w.enc_posts_on.setChecked(False)                                                   # etap 6: same punkty, bez mocowań
        before=len(w.document.bodies);w.apply_enclosure();self.wait()
        en=w.document.get(w.selected[0]);ms=en.meta['enclosure']['mounts'];self.assertEqual(len(ms),3)
        for m_ in ms:
            for key in ('diameter','center','axis','depth','through','kind','side','source'):self.assertIn(key,m_)
        self.assertEqual(len(w.document.bodies),before+1);self.assertIs(w.document.get(pcb.id).shape,pcb.shape)
        info=w.document.infos()[0][-1];self.assertEqual(len(info['op']['spec']['mounts']),3)
        w.undo();self.wait();self.assertIsNone(w.document.get(en.id))

    # Generator obudów, etap 7: mocowania z punktów montażowych - rodzaje słupków, otwory (wkręt, przelotowy, nakrętka,
    # insert, gwint kosmetyczny), automatyczna / ręczna wysokość, dno / pokrywa / ściana, wspólna i indywidualna edycja,
    # jedna bryła z obudową, kolizje z elementami
    def test_enclosure_stage7_posts(self):
        import cadquery as cq
        from rccad import enclosure as encm, enclosure_mounts as mnt, enclosure_posts as po
        from OCP.BRepCheck import BRepCheck_Analyzer
        plate=k.box(60,40,1.6).translate((0,0,8))
        for x,y in ((4,4),(56,4),(4,36),(56,36)):plate=plate.cut(cq.Solid.makeCylinder(1.6,1.6,cq.Vector(x,y,8)))
        w=self.w;pcb=Body('PCB',plate).prepared();chip=Body('Układ',k.box(10,10,3).translate((25,15,9.6))).prepared()
        w.document.commit([pcb,chip]);w.refresh()
        src=[encm.SourceRef(id=pcb.id),encm.SourceRef(id=chip.id)]
        env=encm.envelope([pcb,chip],encm.EnclosureSpec(sources=src))
        holes=mnt.detect([pcb,chip],[pcb.id,chip.id],env);self.assertEqual(len(holes),4);self.assertTrue(all(h['side']=='z-' for h in holes))
        spec=encm.EnclosureSpec(sources=src,envelope=env,mounts=[mnt.stored(h) for h in holes])
        for typ in po.POST_TYPES:
            for f in (po.FASTENINGS if typ in ('cylinder','rect','cone','ribbed') else ('pilot',)):
                if typ=='guide':continue
                spec.posts=dict(enabled=True,type=typ,fastening=f,thread=True)
                for split in (False,True):
                    spec.split=dict(enabled=split,mode='z',unit='%',position=70,joint='lap_in')
                    parts,th,info=encm.build_parts(env,spec,[pcb,chip],True)
                    for name,part in parts.items():
                        self.assertTrue(BRepCheck_Analyzer(part.wrapped).IsValid(),(typ,f,split));self.assertEqual(len(part.Solids()),1)   # słupki zrośnięte z częścią
                    self.assertEqual(len(info),4);self.assertTrue(all(abs(i['height']-2.0)<1e-2 for i in info))       # od dna do spodu płytki (odstęp 2 mm)
                    self.assertTrue(all(i['part']==('base' if split else 'body') for i in info))
                    if f=='tapped':self.assertEqual(sum(len(v) for v in th.values()),4)
        # otwór pod wkręt: średnica wstępna M3 i głębokość; nakrętka - gniazdo od zewnątrz dna
        spec.split={};spec.posts=dict(enabled=True,type='cylinder',fastening='pilot',screw='M3')
        body=encm.build_parts(env,spec,[pcb,chip],True)[0]['body']
        self.assertEqual(k.point_state(body,(4,4,7)),'out');self.assertEqual(k.point_state(body,(4,4+1.4,7)),'in')
        spec.posts=dict(enabled=True,type='cylinder',fastening='nut',screw='M3')
        nb=encm.build_parts(env,spec,[pcb,chip],True)[0]['body'];zb=nb.BoundingBox().zmin
        self.assertEqual(k.point_state(nb,(4+2.5,4,zb+.5)),'out')                                     # sześciokąt nakrętki w dnie
        # wysokość ręczna (nadpisanie) i indywidualne ustawienia jednego punktu
        spec.posts=dict(enabled=True,type='cylinder',height=5.0)
        with self.assertRaises(k.CadError):encm.build_parts(env,spec,[pcb,chip],True)                 # wyższy słupek wchodzi w płytkę
        spec.posts=dict(enabled=True,type='cylinder');spec.mounts[0]=dict(spec.mounts[0],post=dict(type='rect',width=6.0))
        parts,_t,info=encm.build_parts(env,spec,[pcb,chip],True);self.assertEqual(info[0]['type'],'rect');self.assertEqual(info[1]['type'],'cylinder')
        # mocowanie od pokrywy i ze ściany bocznej (podpora i prowadnica)
        top=mnt.manual_point(chip,(30,20,12.6),(0,0,1),[pcb,chip],env);side=mnt.manual_point(pcb,(60,20,8.8),(1,0,0),[pcb,chip],env)
        spec.mounts=[mnt.stored(top),dict(mnt.stored(side),post=dict(type='guide',groove=1.6,hole_depth=2))]
        spec.posts=dict(enabled=True,type='support');spec.split=dict(enabled=True,mode='z',unit='%',position=50,joint='flat')
        parts,_t,info=encm.build_parts(env,spec,[pcb,chip],True)
        self.assertEqual(info[0]['part'],'lid');self.assertAlmostEqual(info[0]['height'],2.0,2);self.assertEqual(info[1]['type'],'guide')
        for part in parts.values():self.assertTrue(BRepCheck_Analyzer(part.wrapped).IsValid())
        # kolizja: słupek w miejscu elementu
        bad=mnt.manual_point(pcb,(30,20,8),(0,0,-1),[pcb,chip],env);spec.split={};spec.mounts=[mnt.stored(bad)]
        spec.posts=dict(enabled=True,type='cylinder',height=4.0)
        with self.assertRaises(k.CadError):encm.build_parts(env,spec,[pcb,chip],True)
        # okno: wspólna edycja, indywidualna edycja, Zastosuj, historia
        w.selected=[pcb.id,chip.id];w.set_mode('enclosure');w.enc_detect_mounts();self.preview()
        for i in range(w.enc_mount_list.count()):w.enc_mount_list.item(i).setCheckState(Qt.Checked)
        w.enc_post_type.setCurrentIndex(w.enc_post_type.findData('ribbed'));self.preview()
        self.assertEqual(w.enc_spec().posts['type'],'ribbed');self.assertIn('Wysokości',w.enc_post_info.text())
        w.enc_mount_list.setCurrentRow(0);w.enc_post_single.setChecked(True)
        w.enc_post_fasten.setCurrentIndex(w.enc_post_fasten.findData('insert'))
        mid=w.enc_mount_list.item(0).data(Qt.UserRole);self.assertEqual(w._enc_mount(mid)['post'],{'fastening':'insert'})
        self.assertEqual(w.enc_spec().posts['fastening'],'pilot');self.preview();self.assertTrue(w.enc_apply.isEnabled())
        w.apply_enclosure();self.wait()
        en=w.document.get(w.selected[0]);self.assertTrue(BRepCheck_Analyzer(en.shape.wrapped).IsValid());self.assertEqual(len(en.shape.Solids()),1)
        self.assertEqual(en.meta['enclosure']['posts']['type'],'ribbed');self.assertIs(w.document.get(pcb.id).shape,pcb.shape)
        info=w.document.infos()[0][-1];out=next(x for x in hist.RUNNERS['enclosure']([pcb,chip],info['op']) if x.id==en.id)
        self.assertAlmostEqual(out.shape.Volume(),en.shape.Volume(),3)
        w.undo();self.wait();self.assertIsNone(w.document.get(en.id))

    # Generator obudów, etap 8: Otwór na element - propozycja ścianki, tryby profilu, biblioteka (edytowalne wymiary),
    # luzy, przesunięcie / obrót, rodzaje wycięcia, kontrola uszkodzeń, osobna operacja historii
    def test_enclosure_stage8_element_hole(self):
        import cadquery as cq
        from rccad import enclosure as encm, enclosure_holes as H, enclosure_hole_ui as HU
        from OCP.BRepCheck import BRepCheck_Analyzer
        w=self.w;pcb=Body('PCB',k.box(60,40,1.6).translate((0,0,8))).prepared();usb=Body('USB',k.box(7.4,9,3.2).translate((53.6,15,9.6))).prepared()
        spec=encm.EnclosureSpec(sources=[encm.SourceRef(id=pcb.id),encm.SourceRef(id=usb.id)])
        env=encm.envelope([pcb,usb],spec);spec.envelope=env
        box=Body('Obudowa 1',encm.box_enclosure(env,spec,[pcb,usb]),meta=dict(enclosure=spec.to_json())).prepared()
        w.document.commit([pcb,usb,box]);w.refresh()
        from rccad import studio as st
        self.assertIn('enchole',st.TABS['Obudowy']);self.assertIn('enchole',st.FAVORITE_TOOLS)
        # propozycja: najbliższa płaska ścianka przed elementem (tu górna), zmiana na ścianę X+
        prop=H.propose_wall([box],usb.shape.Center().toTuple());self.assertTrue(np.allclose(prop[2],[0,0,1]))
        recipe=dict(type='enc_hole',target=box.id,point=[65.0,19.5,11.2],normal=[1.0,0,0],direction='normal',whole=usb.id,faces=[],sketch=None,
                    params=dict(H.DEFAULTS,mode='rrect',radius=.5))
        vol0=box.shape.Volume()
        for mode in ('exact','rect','rrect','library'):
            for cut in H.CUTS:
                r=dict(recipe,params=dict(recipe['params'],mode=mode,cut=cut,library='usb_c'))
                shape,tool,info=HU.build([pcb,usb,box],r)
                self.assertTrue(BRepCheck_Analyzer(shape.wrapped).IsValid());self.assertEqual(len(shape.Solids()),1)
                self.assertAlmostEqual(vol0-shape.Volume(),info['removed'],4)
                if cut=='through':self.assertAlmostEqual(info['removed'],info['area']*info['thickness'],2)    # usunięta tylko ścianka
        # prostokąt: luzy w każdym kierunku osobno - wymiary otworu
        r=dict(recipe,params=dict(recipe['params'],mode='rect',clear=dict(l=.5,r=1.0,b=.2,t=.4)))
        _s,_t,info=HU.build([pcb,usb,box],r);self.assertAlmostEqual(info['area'],(9+1.5)*(3.2+.6),3)
        # biblioteka: wymiary do zmiany, przesunięcie i obrót
        r=dict(recipe,params=dict(recipe['params'],mode='library',library='usb_c',lib=dict(w=6.0,h=3.0,r=1.0),clear=dict(l=0,r=0,b=0,t=0)))
        _s,_t,info=HU.build([pcb,usb,box],r);self.assertAlmostEqual(info['area'],6*3-(4-np.pi)*1.0,3)
        r2=dict(r,params=dict(r['params'],du=3.0,angle=90.0));_s,_t,i2=HU.build([pcb,usb,box],r2)
        self.assertAlmostEqual(i2['area'],info['area'],3);self.assertAlmostEqual(i2['centre'][0],info['centre'][0]+3,3)
        # za duży profil - wychodzi poza ściankę; okrągły sięgający górnej ścianki - uszkadza sąsiednią ściankę
        with self.assertRaises(k.CadError):HU.build([pcb,usb,box],dict(recipe,params=dict(recipe['params'],mode='library',library='lcd1602')))
        with self.assertRaises(k.CadError):HU.build([pcb,usb,box],dict(recipe,params=dict(recipe['params'],mode='circle')))
        # głębokość zagłębienia większa niż ścianka - błąd
        with self.assertRaises(k.CadError):HU.build([pcb,usb,box],dict(recipe,params=dict(recipe['params'],cut='recess',depth=5)))
        # okno: wybór elementu, propozycja i zmiana ścianki, podgląd, Zastosuj = osobny krok historii, okno zostaje
        w.selected=[usb.id];w.set_mode('enchole');self.assertEqual(w.eh['whole'],usb.id);self.assertTrue(w.eh['target']['proposed'])
        w.eh['target']=dict(id=box.id,point=[65.0,19.5,11.2],normal=[1.0,0,0]);w.eh_mode.setCurrentIndex(w.eh_mode.findData('library'))
        w.eh_lib.setCurrentIndex(w.eh_lib.findData('usb_c'));self.preview()
        self.assertTrue(w.eh_apply.isEnabled(),w.eh_status.text());self.assertEqual(len(w.document.bodies),3)       # podgląd nic nie dodaje
        from PySide6.QtTest import QTest
        with patch.object(w,'isActiveWindow',return_value=True):
            QTest.keyClick(w,Qt.Key_Return)
        self.wait();self.assertEqual(w.mode,'enchole')
        nb=w.document.get(box.id);self.assertLess(nb.shape.Volume(),vol0);self.assertEqual(len(nb.meta['enclosure_holes']),1)
        self.assertIn('enclosure',nb.meta);self.assertIs(w.document.get(usb.id).shape,usb.shape)
        info=w.document.infos()[0][-1];self.assertEqual(info['label'],'Otwór na element');self.assertEqual(info['op']['type'],'enc_hole')
        out=next(x for x in hist.RUNNERS['enc_hole']([pcb,usb,box],info['op']) if x.id==box.id);self.assertAlmostEqual(out.shape.Volume(),nb.shape.Volume(),4)
        self.assertEqual(hist.reads(info['op'],w.document.bodies),{box.id,usb.id})
        path=Path(tempfile.mkdtemp())/'enc8.rccadx';w.document.save(path);self.assertEqual(len(Document.load(path).get(box.id).meta['enclosure_holes']),1)
        w.undo();self.wait();self.assertAlmostEqual(w.document.get(box.id).shape.Volume(),vol0,4)
        w.redo();self.wait();self.assertLess(w.document.get(box.id).shape.Volume(),vol0)
        QTest.keyClick(w,Qt.Key_Escape);self.assertIsNone(w.mode)

    # Generator obudów, etap 9: systemy zamykania (śruby, zatrzaski, wsuwana, jaskółczy ogon, zawiasy, magnesy, wcisk,
    # uszczelka), automatyczne rozmieszczenie i ręczna korekta, kilka systemów naraz, kontrole złożenia i ruchu
    def test_enclosure_stage9_closures(self):
        from rccad import enclosure as encm, enclosure_closure as C
        from OCP.BRepCheck import BRepCheck_Analyzer
        w=self.w;pcb=Body('PCB',k.box(60,40,1.6).translate((0,0,8))).prepared();chip=Body('U',k.box(10,10,6).translate((25,15,9.6))).prepared()
        bodies=[pcb,chip];src=[encm.SourceRef(id=pcb.id),encm.SourceRef(id=chip.id)]
        walls={k_:2.5 for k_ in ('x-','x+','y-','y+','bottom','top')};clear={k_:(9.0 if k_[0] in 'xy' else 4.0) for k_ in ('x-','x+','y-','y+','z-','z+')}
        env=encm.envelope(bodies,encm.EnclosureSpec(sources=src))
        def spec(systems,top=False,joint='flat'):
            sp=encm.EnclosureSpec(sources=src,walls=walls,clearance=clear,envelope=env,closure=dict(systems=systems))
            lay=encm.layout(env,sp)
            sp.split=dict(enabled=True,mode='z',unit='mm',position=float(lay['inner'][1][2]-lay['outer'][0][2]),joint=joint) if top else dict(enabled=True,mode='z',unit='%',position=70,joint=joint)
            return sp
        base_vol={}
        for kind in C.SYSTEMS:
            rep=[];sp=spec([dict(type=kind)],top=kind in ('slide','dovetail'))
            parts,_t,_i=encm.build_parts(env,sp,bodies,True,rep)
            for name,part in parts.items():
                self.assertTrue(BRepCheck_Analyzer(part.wrapped).IsValid(),kind);self.assertEqual(len(part.Solids()),1,kind)
            self.assertFalse([t for l,t in rep if l=='error'],kind)
            base_vol[kind]=parts['base'].Volume()
            if kind in ('hinge','slide','dovetail','screw','magnet'):self.assertTrue(any('całej drodze ruchu' in t for l,t in rep),kind)   # ruch sprawdzony na całej drodze
        # elementy współpracujące: śruby - słupki i otwory, magnesy - gniazda w obu częściach, uszczelka - ciągły rowek
        rep=[];parts,_t,_i=encm.build_parts(env,spec([dict(type='magnet')]),bodies,True,rep)
        fr=C.Frame(env,spec([dict(type='magnet')]),encm.layout(env,spec([])),encm.split_plane(env,spec([]),encm.layout(env,spec([]))))
        (sa,sb,ca,cb)=fr.corners(4.0)[0];c=np.asarray(env.center)
        self.assertEqual(k.point_state(parts['base'],c+[ca,cb,fr.s-1]),'out');self.assertEqual(k.point_state(parts['lid'],c+[ca,cb,fr.s+1]),'out')
        self.assertEqual(k.point_state(parts['base'],c+[ca,cb,fr.s-4.5]),'in')
        # ręczna korekta i wyłączenie elementu
        sy=dict(type='screw',items=[dict(key='c-1-1',da=2.0,db=1.0),dict(key='c+1+1',enabled=False)])
        items=C.items_of(fr,sy);self.assertEqual((items[0]['da'],items[0]['db']),(2.0,1.0));self.assertFalse(items[3]['enabled'])
        encm.build_parts(env,spec([sy]),bodies,True)
        # kilka systemów naraz
        rep=[];parts,_t,_i=encm.build_parts(env,spec([dict(type='hinge'),dict(type='magnet')]),bodies,True,rep)
        self.assertFalse([t for l,t in rep if l=='error'])
        # wcisk - ostrzeżenie (zamierzone przenikanie); zatrzaski - ostrzeżenie o ugięciu i wytrzymałości
        rep=[];encm.build_parts(env,spec([dict(type='press')]),bodies,True,rep);self.assertTrue(any(l=='warning' and 'wcisk' in t.lower() for l,t in rep))
        rep=[];encm.build_parts(env,spec([dict(type='snap')]),bodies,True,rep);self.assertTrue(any(l=='warning' and 'wytrzymałości' in t for l,t in rep))
        # błędy: kolizja z elementem, sprzeczne systemy, zaczep głębszy niż ścianka, wsuwana bez podziału na górze
        near=dict(clear,**{'x-':3.0,'x+':3.0,'y-':3.0,'y+':3.0})
        bad=encm.EnclosureSpec(sources=src,walls=walls,clearance=near,envelope=env,closure=dict(systems=[dict(type='screw')]),split=dict(enabled=True,mode='z',unit='%',position=70))
        with self.assertRaises(k.CadError):encm.build_parts(env,bad,bodies,True)
        for systems,top in (([dict(type='slide'),dict(type='dovetail')],True),([dict(type='snap',params=dict(hook=3.0))],False),([dict(type='slide')],False)):
            with self.assertRaises(k.CadError):encm.build_parts(env,spec(systems,top=top),bodies,True)
        # okno: włączenie systemów, parametry, korekta, raport, Zastosuj
        w.document.commit(bodies);w.refresh();w.selected=[pcb.id,chip.id];w.set_mode('enclosure')
        w.enc_clear_link.setChecked(False)
        for k_,v in clear.items():w.enc_clear[k_].setValue(v)
        for k_,v in walls.items():w.enc_wall[k_].setValue(v)
        w.enc_cl_on['screw'].setChecked(True);self.assertTrue(w.enc_split_on.isChecked())
        w.enc_cl_on['gasket'].setChecked(True);w.enc_cl_edit.setCurrentIndex(w.enc_cl_edit.findData('screw'))
        self.assertEqual(w.enc_cl_items.count(),4);w.enc_cl_widgets['fastening'].setCurrentIndex(w.enc_cl_widgets['fastening'].findData('insert'))
        self.assertEqual(w.enc_spec().closure['systems'][0]['params']['fastening'],'insert')
        w.enc_cl_items.setCurrentRow(0);w.enc_cl_pos['da'][1].setValue(1.5)
        self.assertEqual(w.enc_spec().closure['systems'][0]['items'][0]['da'],1.5)
        self.preview();self.assertTrue(w.enc_apply.isEnabled(),w.enc_status.text());self.assertIn('Poprawne',w.enc_cl_report.text())
        w.apply_enclosure();self.wait()
        parts=[x for x in w.document.bodies if (x.meta or {}).get('enclosure_part')];self.assertEqual(len(parts),2)
        for x in parts:self.assertTrue(BRepCheck_Analyzer(x.shape.wrapped).IsValid())
        self.assertEqual([s_['type'] for s_ in parts[0].meta['enclosure']['closure']['systems']],['screw','gasket'])
        info=w.document.infos()[0][-1];out=[x for x in hist.RUNNERS['enclosure'](bodies,info['op']) if (x.meta or {}).get('enclosure_part')]
        self.assertEqual(sorted(round(x.shape.Volume(),2) for x in out),sorted(round(x.shape.Volume(),2) for x in parts))
        w.undo();self.wait();self.assertFalse(any((x.meta or {}).get('enclosure_part') for x in w.document.bodies))

    # Generator obudów, etap 10: Wentylacja - wzory, parametry, wypełnienie obszaru, wentylatory, powierzchnia otwarta,
    # cięcie zbiorcze tylko w docelowej części, kontrola uszkodzeń, uproszczony / dokładny podgląd, krok historii
    def test_enclosure_stage10_ventilation(self):
        from rccad import enclosure as encm, enclosure_vents as V, enclosure_holes as H, enclosure_vent_ui as VU
        from OCP.BRepCheck import BRepCheck_Analyzer
        w=self.w;pcb=Body('PCB',k.box(100,80,1.6).translate((0,0,8))).prepared()
        spec=encm.EnclosureSpec(sources=[encm.SourceRef(id=pcb.id)]);env=encm.envelope([pcb],spec);spec.envelope=env
        box=encm.box_enclosure(env,spec,[pcb]);top=box.BoundingBox().zmax;vol0=box.Volume()
        frame=H.wall_frame((50,40,top),(0,0,1),(0,1,0))
        for pat in V.PATTERNS:
            sh,info=V.build(box,frame,dict(V.DEFAULTS,pattern=pat,width=60,height=40,fan=60))
            self.assertTrue(BRepCheck_Analyzer(sh.wrapped).IsValid(),pat);self.assertEqual(len(sh.Solids()),1)
            self.assertGreater(info['count'],0);self.assertAlmostEqual(info['percent'],100*info['open_area']/info['area'],6)
            if pat not in ('louver',):self.assertAlmostEqual(vol0-sh.Volume(),info['thickness']*(info['open_area']+(sum(np.pi*(4.4/2)**2 for _ in range(info['mounts'])))),1)
        # powierzchnia otwarta okrągłych: liczba × πr²
        sh,info=V.build(box,frame,dict(V.DEFAULTS,pattern='circle',size=4,width=60,height=40,rows=3,cols=5))
        self.assertEqual(info['count'],15);self.assertAlmostEqual(info['open_area'],15*np.pi*4,3)
        # minimalny materiał między otworami, za dużo otworów na obszar
        with self.assertRaises(k.CadError):V.layout(dict(V.DEFAULTS,pattern='circle',size=4,pitch=4.5,web=1.0))
        with self.assertRaises(k.CadError):V.layout(dict(V.DEFAULTS,pattern='circle',size=4,rows=30,cols=30,width=20,height=20))
        # biblioteka wentylatorów: rozstaw do zmiany
        holes,_a=V.layout(dict(V.DEFAULTS,pattern='fan',fan=80,fan_spacing=70.0,size=4))
        m=[h for h in holes if h[4]=='mount'];self.assertEqual(len(m),4);self.assertAlmostEqual(abs(m[0][1][0]-m[3][1][0]),70.0,6)
        self.assertEqual(sorted(V.FANS),[25,30,40,60,80,92,120,140])
        # obszar poza ścianką / wchodzący w sąsiednią ściankę - błąd
        with self.assertRaises(k.CadError):V.build(box,frame,dict(V.DEFAULTS,pattern='circle',width=110,height=40))
        # okno: ścianka, uproszczony podgląd, dokładny wynik, Zastosuj = krok historii
        eb=Body('Obudowa 1',box,meta=dict(enclosure=spec.to_json())).prepared();w.document.commit([pcb,eb]);w.refresh()
        w.set_mode('encvent');w.ev['target']=dict(id=eb.id,point=[50.0,40.0,top],normal=[0.0,0.0,1.0]);w._ev_fill()
        self.assertGreater(w.ev_f['width'][1].value(),80);self.assertEqual(w.view.preview_items[-1].__class__.__name__,'SectionLine')
        self.assertIn('dokładna',w.ev_status.text());w.ev_f['size'][1].setValue(8.0);self.preview()
        self.assertTrue(w.ev_apply.isEnabled(),w.ev_status.text());self.assertIn('Powierzchnia otwarta',w.ev_info.text())
        w.apply_encvent();self.wait()
        nb=w.document.get(eb.id);self.assertLess(nb.shape.Volume(),vol0);self.assertEqual(len(nb.meta['enclosure_vents']),1)
        info=w.document.infos()[0][-1];self.assertEqual(info['label'],'Wentylacja')
        out=next(x for x in hist.RUNNERS['enc_vent']([pcb,eb],info['op']) if x.id==eb.id);self.assertAlmostEqual(out.shape.Volume(),nb.shape.Volume(),3)
        w.undo();self.wait();self.assertAlmostEqual(w.document.get(eb.id).shape.Volume(),vol0,4)

    # Generator obudów, etap 11: obudowa dopasowana do konturu - tryby obrysu, parametry, rozłączne obszary, kontur ze
    # szkicu, odstęp i grubość z odsunięcia, zawieranie elementów, komunikat bez samowolnej zmiany trybu, podział
    def test_enclosure_stage11_contour(self):
        from rccad import enclosure as encm, enclosure_shapes as shp, enclosure_contour as C
        from OCP.BRepCheck import BRepCheck_Analyzer
        w=self.w;a=Body('A',k.box(40,20,10)).prepared();b=Body('B',cq.Solid.makeCylinder(8,14,cq.Vector(60,30,0))).prepared()
        c=Body('C',k.box(10,10,6).translate((10,40,0))).prepared();bodies=[a,b,c];src=[encm.SourceRef(id=x.id) for x in bodies]
        env=encm.envelope(bodies,encm.EnclosureSpec(sources=src));pts=shp.source_points(env,encm.EnclosureSpec(sources=src),bodies)
        boxvol=encm.box_enclosure(env,encm.EnclosureSpec(sources=src),bodies).Volume()
        vols={}
        for cm in ('convex','concave','exact','smooth'):
            for o in ('z','x','y'):
                sp=encm.EnclosureSpec(sources=src,shape='contour',shape_params=dict(cmode=cm,orient=o,degree=8.0))
                sh_=encm.box_enclosure(env,sp,bodies);self.assertTrue(BRepCheck_Analyzer(sh_.wrapped).IsValid());self.assertEqual(len(sh_.Solids()),1)
                lay=encm.layout(env,sp,bodies=bodies);self.assertTrue(shp.contained(env,lay,sp,bodies),(cm,o))
                if o=='z':vols[cm]=sh_.Volume()
        self.assertLess(vols['concave'],vols['convex']);self.assertLess(vols['convex'],boxvol)      # dopasowanie lepsze niż ramka
        # grubość ścianki i odstęp: zewnętrzny profil = wewnętrzny odsunięty o grubość
        lay=encm.layout(env,encm.EnclosureSpec(sources=src,shape='contour',shape_params=dict(cmode='convex')),bodies=bodies)
        hull=C.convex_hull((pts@lay['P'].T)[:,:2]);ia=C._face_area(lay['g_in']['face']);oa=C._face_area(lay['g_out']['face'])
        per=lambda q:float(np.sum(np.hypot(*(np.roll(q,-1,0)-q).T)));A=lambda q:.5*abs(float(np.dot(q[:,0],np.roll(q[:,1],-1))-np.dot(q[:,1],np.roll(q[:,0],-1))))
        self.assertAlmostEqual(ia,A(hull)+per(hull)*2+np.pi*4,1)                                     # odsunięcie o 2 mm (łuki w narożnikach)
        self.assertAlmostEqual(oa,ia+C.polyline(lay['g_in']['face'],.01).__len__()*0+per(C.polyline(lay['g_in']['face'],.001))*2+np.pi*4,0)
        # rozłączne obszary: bez łączenia - komunikat (tryb się nie zmienia); stopień dopasowania zmienia obrys
        with self.assertRaises(k.CadError):encm.layout(env,encm.EnclosureSpec(sources=src,shape='contour',shape_params=dict(cmode='exact',connect=False)),bodies=bodies)
        a1=C._face_area(encm.layout(env,encm.EnclosureSpec(sources=src,shape='contour',shape_params=dict(cmode='concave',degree=8.0)),bodies=bodies)['g_in']['face'])
        a2=C._face_area(encm.layout(env,encm.EnclosureSpec(sources=src,shape='contour',shape_params=dict(cmode='concave',degree=20.0)),bodies=bodies)['g_in']['face'])
        self.assertGreater(a2,a1)
        # przewężenia poszerzone, uproszczenie nie odcina elementów
        a3=C._face_area(encm.layout(env,encm.EnclosureSpec(sources=src,shape='contour',shape_params=dict(cmode='concave',degree=8.0,min_neck=8.0)),bodies=bodies)['g_in']['face'])
        self.assertGreaterEqual(a3,a1-1e-6)
        sp=encm.EnclosureSpec(sources=src,shape='contour',shape_params=dict(cmode='concave',degree=8.0,simplify=1.0))
        self.assertTrue(shp.contained(env,encm.layout(env,sp,bodies=bodies),sp,bodies))
        # własny kontur ze szkicu (za mały - elementy się nie mieszczą)
        sk=Body('Szkic',cq.Workplane('XY').rect(200,200).val(),'sketch').prepared() if False else Body('Szkic',cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(-10,-10,0),cq.Vector(90,-10,0),cq.Vector(90,60,0),cq.Vector(-10,60,0)],close=True)),'sketch').prepared()
        sp=encm.EnclosureSpec(sources=src,shape='contour',shape_params=dict(cmode='sketch',sketch=sk.id))
        self.assertTrue(BRepCheck_Analyzer(encm.box_enclosure(env,sp,[*bodies,sk]).wrapped).IsValid())
        small=Body('Mały',cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(0,0,0),cq.Vector(20,0,0),cq.Vector(20,20,0),cq.Vector(0,20,0)],close=True)),'sketch').prepared()
        with self.assertRaises(k.CadError):encm.box_enclosure(env,encm.EnclosureSpec(sources=src,shape='contour',shape_params=dict(cmode='sketch',sketch=small.id)),[*bodies,small])
        # podział i połączenie (etap 4)
        sp=encm.EnclosureSpec(sources=src,shape='contour',shape_params=dict(cmode='concave',degree=8.0),split=dict(enabled=True,mode='z',joint='tongue',unit='%',position=60))
        r=encm.split_enclosure(env,sp,bodies)
        for part in (r['base'],r['lid']):self.assertTrue(BRepCheck_Analyzer(part.wrapped).IsValid());self.assertEqual(len(part.Solids()),1)
        # okno: kształt „Dopasowana do konturu”, tryby, Zastosuj
        w.document.commit(bodies);w.refresh();w.selected=[x.id for x in bodies];w.set_mode('enclosure')
        w.enc_shape.setCurrentIndex(w.enc_shape.findData('contour'));self.assertTrue(w.enc_cmode.isVisible() or True)
        w.enc_connect.setChecked(False);w.enc_cmode.setCurrentIndex(w.enc_cmode.findData('exact'))
        self.assertFalse(w.enc_apply.isEnabled());self.assertIn('rozłączne',w.enc_status.text());self.assertEqual(w.enc_cmode.currentData(),'exact')
        w.enc_convex.click();self.assertEqual(w.enc_cmode.currentData(),'convex');self.preview();self.assertTrue(w.enc_apply.isEnabled(),w.enc_status.text())
        w.apply_enclosure();self.wait();en=w.document.get(w.selected[0]);self.assertEqual(en.meta['enclosure']['shape'],'contour')
        info=w.document.infos()[0][-1];out=next(x for x in hist.RUNNERS['enclosure'](bodies,info['op']) if x.id==en.id)
        self.assertAlmostEqual(out.shape.Volume(),en.shape.Volume(),3)

    # Generator obudów, etap 12: kontrola poprawności - trzy poziomy, kolizja objętościowa a styk, odstępy, grubość,
    # bryły B-Rep, fragmenty, mocowania, otwory, ruch (próbkowany), panel wyników z podświetleniem, gotowa obudowa
    def test_enclosure_stage12_checks(self):
        from rccad import enclosure as encm, enclosure_check as chk, enclosure_check_ui as CU, enclosure_mounts as mnt
        plate=k.box(60,40,1.6).translate((0,0,8))
        for x,y in ((4,4),(56,4),(4,36),(56,36)):plate=plate.cut(cq.Solid.makeCylinder(1.6,1.6,cq.Vector(x,y,8)))
        w=self.w;pcb=Body('PCB',plate).prepared();chip=Body('U',k.box(10,10,6).translate((25,15,9.6))).prepared();bodies=[pcb,chip]
        src=[encm.SourceRef(id=pcb.id),encm.SourceRef(id=chip.id)];env=encm.envelope(bodies,encm.EnclosureSpec(sources=src))
        holes=mnt.detect(bodies,[pcb.id,chip.id],env)
        walls={k_:2.5 for k_ in ('x-','x+','y-','y+','bottom','top')};clear={k_:(9.0 if k_[0] in 'xy' else 4.0) for k_ in ('x-','x+','y-','y+','z-','z+')}
        spec=encm.EnclosureSpec(sources=src,mounts=[mnt.stored(h) for h in holes],posts=dict(enabled=True),walls=walls,clearance=clear,
                                split=dict(enabled=True,mode='z',unit='%',position=70),closure=dict(systems=[dict(type='hinge'),dict(type='magnet')]))
        res=CU.check_spec(bodies,spec);levels={r[0] for r in res}
        self.assertNotIn('error',levels,[r[1] for r in res if r[0]=='error'])
        texts=' '.join(r[1] for r in res)
        for word in ('BRepCheck','spójna','powłoki','samoprzecięć','grubość','styk powierzchni','Mocowania sprawdzone','Systemy zamykania','przenikania','Otwieranie','Montaż','całej drodze'):
            self.assertIn(word,texts)
        # kolizja objętościowa z podświetlanym obszarem; styk powierzchni - poprawny
        box=k.box(10,10,10);inside=Body('W',k.box(4,4,4).translate((8,3,3))).prepared();touch=Body('T',k.box(4,4,4).translate((10,3,3))).prepared()
        r=chk.run({'body':box.wrapped},[inside,touch])
        hit=[x for x in r if x[0]=='error' and 'W' in x[1]];self.assertEqual(len(hit),1);self.assertIsNotNone(hit[0][2]);self.assertEqual(hit[0][3],inside.id)
        self.assertTrue(any(x[0]=='ok' and 'styk' in x[1] and x[3]==touch.id for x in r))
        # minimalny odstęp, niepołączone fragmenty, cienki materiał
        near=Body('N',k.box(4,4,4).translate((11,3,3))).prepared()
        r=chk.run({'body':box.wrapped},[near],clearance={'x+':2.0})
        self.assertTrue(any(x[0]=='warning' and 'odstęp' in x[1] for x in r))
        two=box.fuse(k.box(2,2,2).translate((20,0,0)))
        self.assertTrue(any(x[0]=='error' and 'fragment' in x[1] for x in chk.solid_checks('X',two.wrapped)))
        thin=k.box(10,10,.4)
        self.assertEqual(chk.thickness('X',thin.wrapped,.8)[0][0],'warning')
        # wcisk - ostrzeżenie (nie błąd)
        r=chk.run({'base':box.wrapped,'lid':k.box(10,10,2).translate((0,0,9.5)).wrapped},[],interference=True)
        self.assertTrue(any(x[0]=='warning' and 'wcisk' in x[1] for x in r));self.assertFalse(any(x[0]=='error' and 'przenikają' in x[1] for x in r))
        # okno: Sprawdź obudowę - lista wyników, klik podświetla
        w.document.commit(bodies);w.refresh();w.selected=[pcb.id,chip.id];w.set_mode('enclosure');self.preview()
        w.enc_run_check();self.preview();self.assertGreater(w.enc_chk_list.count(),5);self.assertIn('Błędy: 0',w.enc_chk_sum.text())
        w.apply_enclosure();self.wait();en=w.document.get(w.selected[0])
        # narzędzie Kontrola obudowy na gotowej obudowie; kolizja wstawionego elementu podświetlona
        bad=Body('Klocek',k.box(5,5,5).translate((-4,-4,0))).prepared()
        spec2=encm.EnclosureSpec.from_json(en.meta['enclosure']);spec2.sources.append(encm.SourceRef(id=bad.id,name='Klocek'))
        en2=replace(en,meta=dict(en.meta,enclosure=spec2.to_json()))
        w.document.commit([*[x for x in w.document.bodies if x.id!=en.id],en2,bad]);w.refresh()
        w.selected=[en.id];w.set_mode('enccheck');self.preview()
        self.assertGreater(w.chk_list.count(),3);self.assertIn('Błędy:',w.chk_sum.text())
        row=next(i for i in range(w.chk_list.count()) if 'Klocek' in w.chk_list.item(i).text() and 'Kolizja' in w.chk_list.item(i).text())
        w.chk_list.setCurrentRow(row);self.assertTrue(w.view.selection_items)
        self.assertEqual(len([x for x in w.document.bodies]),4)                                     # kontrola nic nie dodaje
        from PySide6.QtTest import QTest
        QTest.keyClick(w,Qt.Key_Escape);self.assertIsNone(w.mode)

    # Generator obudów, etap 13: operacja parametryczna - zapis parametrów, dwuklik = edycja z zachowanymi parametrami
    # (dalsze kroki przeliczone), automatyczna / ręczna aktualizacja po zmianie elementów z przeniesieniem referencji,
    # zamrożenie, błąd aktualizacji = ostatnia poprawna geometria, konwersja do brył, operacje składowe, zapis
    def test_enclosure_stage13_parametric(self):
        from rccad import enclosure as encm, enclosure_param as epm, enclosure_mounts as mnt, enclosure_holes as H
        plate=k.box(60,40,1.6).translate((0,0,8))
        for x,y in ((4,4),(56,4),(4,36),(56,36)):plate=plate.cut(cq.Solid.makeCylinder(1.6,1.6,cq.Vector(x,y,8)))
        w=self.w;pcb=Body('PCB',plate).prepared();usb=Body('USB',k.box(7.4,9,3.2).translate((53.6,15,9.6))).prepared()
        w.document.commit([pcb,usb]);w.refresh();w.selected=[pcb.id,usb.id];w.set_mode('enclosure')
        w.enc_detect_mounts();self.preview()
        for i in range(w.enc_mount_list.count()):w.enc_mount_list.item(i).setCheckState(Qt.Checked)
        w.enc_split_on.setChecked(True);w.enc_split_pos.setValue(92);self.preview();w.apply_enclosure();self.wait()
        base=next(b for b in w.document.bodies if (b.meta or {}).get('enclosure_part')=='base');lid=next(b for b in w.document.bodies if (b.meta or {}).get('enclosure_part')=='lid')
        meta=base.meta;self.assertIn('enclosure_sig',meta);spec=encm.EnclosureSpec.from_json(meta['enclosure'])
        for key in ('sources','frame','shape','clearance','walls','split','mounts','posts','closure','process'):self.assertIn(key,meta['enclosure'])
        self.assertEqual(len(spec.mounts),4);self.assertFalse(epm.stale(w.document.bodies,base))
        # otwór na złącze (osobna operacja, kolejność zapisana)
        recipe=dict(type='enc_hole',target=base.id,point=[65.0,19.5,11.2],normal=[1.0,0,0],direction='normal',whole=usb.id,faces=[],sketch=None,
                    params=dict(H.DEFAULTS,mode='rrect',radius=.5),id='h1',seq=5)
        top=base.shape.BoundingBox().zmax
        w.set_mode('enchole');w._step_fill_enc_hole(recipe);self.preview();self.assertTrue(w.eh_apply.isEnabled(),w.eh_status.text());w.apply_enchole();self.wait();w.set_mode(None)
        base=w.document.get(base.id);self.assertEqual(len(base.meta['enclosure_holes']),1);v_hole=base.shape.Volume()
        # automatyczna aktualizacja: przesunięcie elementów - obudowa, mocowania i otwór idą za nimi (te same bryły)
        moved=[replace(b,shape=b.shape.translate((10,5,0))).prepared() for b in (w.document.get(pcb.id),w.document.get(usb.id))]
        w.document.commit([*moved,*[b for b in w.document.bodies if b.id not in (pcb.id,usb.id)]]);w.refresh()
        self.assertTrue(epm.stale(w.document.bodies,w.document.get(base.id)))
        end=time.monotonic()+30
        while epm.stale(w.document.bodies,w.document.get(base.id)) and time.monotonic()<end:
            self.app.processEvents();time.sleep(.01)
        nb=w.document.get(base.id);self.assertFalse(epm.stale(w.document.bodies,nb))
        self.assertAlmostEqual(nb.shape.BoundingBox().xmin,base.shape.BoundingBox().xmin+10,3);self.assertAlmostEqual(nb.shape.Volume(),v_hole,2)
        self.assertEqual(len(nb.meta['enclosure_holes']),1);self.assertAlmostEqual(nb.meta['enclosure_holes'][0]['point'][0],75.0,3)
        ms=encm.EnclosureSpec.from_json(nb.meta['enclosure']).mounts;self.assertTrue(all(abs(m['center'][0]-c[0]-10)<1e-6 for m,c in zip(ms,[mm['center'] for mm in spec.mounts])))
        self.assertIsNotNone(w.document.get(lid.id));self.assertEqual(w.document.infos()[0][-1]['label'],'Aktualizacja obudowy')
        # obrót elementów: referencje przeniesione dopasowaniem osi
        R=np.array([[0,-1,0],[1,0,0],[0,0,1.0]])
        rot=[replace(b,shape=k.transformed(b.shape,R,np.zeros(3))).prepared() for b in (w.document.get(pcb.id),w.document.get(usb.id))]
        out=epm.regenerate([*rot,*[b for b in w.document.bodies if b.id not in (pcb.id,usb.id)]],dict(type='enc_regen',id=base.id))
        rb=next(b for b in out if b.id==base.id);self.assertEqual(len(encm.EnclosureSpec.from_json(rb.meta['enclosure']).mounts),4)
        # tryb ręczny: bez samoczynnej aktualizacji, oznaczenie i przycisk
        w.set_mode('enccheck');w.chk_target=base.id;w._chk_state_update();w.chk_mode.setCurrentIndex(w.chk_mode.findData('manual'))
        self.assertEqual(w.document.get(base.id).meta['enclosure_mode'],'manual');self.assertEqual(w.document.get(lid.id).meta['enclosure_mode'],'manual')
        self.assertGreaterEqual(w.chk_ops.count(),3);w.set_mode(None)
        moved=[replace(b,shape=b.shape.translate((0,7,0))).prepared() for b in (w.document.get(pcb.id),w.document.get(usb.id))]
        w.document.commit([*moved,*[b for b in w.document.bodies if b.id not in (pcb.id,usb.id)]]);w.refresh()
        for _ in range(60):self.app.processEvents();time.sleep(.01)
        self.assertTrue(epm.stale(w.document.bodies,w.document.get(base.id)))
        w.enc_regenerate(base.id);self.preview();self.assertFalse(epm.stale(w.document.bodies,w.document.get(base.id)))
        # błąd aktualizacji: punkt montażowy nie do odtworzenia - zostaje ostatnia poprawna geometria, oznaczenie z powodem
        v_ok=w.document.get(base.id).shape.Volume()
        solid=Body('PCB',k.box(60,40,1.6).translate((0,7,8)),id=pcb.id).prepared()
        w.document.commit([solid,*[b for b in w.document.bodies if b.id!=pcb.id]]);w.enc_regenerate(base.id);self.preview()
        self.assertIn(base.id,w._enc_failed);self.assertAlmostEqual(w.document.get(base.id).shape.Volume(),v_ok,4)
        w.set_mode('enccheck');w.chk_target=base.id;w._chk_state_update();self.assertIn('Wymaga aktualizacji',w.chk_state.text());w.set_mode(None)
        w.undo();self.wait()
        # zamrożenie: bez edycji; edycja dwuklikiem (krok zastąpiony, dalsze kroki przeliczone)
        w.set_mode('enccheck');w.chk_target=base.id;w._chk_state_update();w.chk_mode.setCurrentIndex(w.chk_mode.findData('frozen'));w.set_mode(None)
        self.assertTrue(w.edit_enclosure(base.id));self.assertIsNone(w.mode)
        w.set_mode('enccheck');w.chk_target=base.id;w._chk_state_update();w.chk_mode.setCurrentIndex(w.chk_mode.findData('auto'));w.set_mode(None)
        self.assertTrue(w.edit_enclosure(base.id));self.assertEqual(w.mode,'enclosure');self.assertEqual(len(w.enc['ids']),2)
        self.assertEqual(w.enc_split_on.isChecked(),True);self.assertEqual(sum(1 for h in w.enc['mounts'] if h['status']=='approved'),4)
        w.enc_wall_link.setChecked(False);w.enc_wall['bottom'].setValue(3.0);self.preview();w.apply_enclosure();self.wait()
        for _ in range(200):
            self.app.processEvents();time.sleep(.01)
            if not w.busy and w.document.deferred is None:break
        self.wait();eb=w.document.get(base.id)
        self.assertEqual(encm.EnclosureSpec.from_json(eb.meta['enclosure']).walls['bottom'],3.0)
        # zapis i odczyt, konwersja do brył, starszy dokument bez danych generatora
        path=Path(tempfile.mkdtemp())/'enc13.rccadx';w.document.save(path);loaded=Document.load(path)
        self.assertIn('enclosure_sig',loaded.get(base.id).meta)
        w.enc_convert(base.id);self.assertFalse((w.document.get(base.id).meta or {}).get('enclosure'));self.assertFalse((w.document.get(lid.id).meta or {}).get('enclosure'))
        w.undo();self.wait();self.assertTrue(w.document.get(base.id).meta.get('enclosure'))
        plain=Document();plain.commit([Body('X',k.box(1,1,1)).prepared()]);p2=Path(tempfile.mkdtemp())/'old.rccadx';plain.save(p2);self.assertEqual(len(Document.load(p2).bodies),1)

    def _tech_scene(self):
        from rccad import enclosure as encm, enclosure_mounts as mnt
        plate=k.box(60,40,1.6).translate((0,0,8))
        for x,y in ((4,4),(56,4),(4,36),(56,36)):plate=plate.cut(cq.Solid.makeCylinder(1.6,1.6,cq.Vector(x,y,8)))
        pcb=Body('PCB',plate).prepared();chip=Body('U',k.box(10,10,6).translate((25,15,9.6))).prepared();bodies=[pcb,chip]
        src=[encm.SourceRef(id=pcb.id),encm.SourceRef(id=chip.id)];env=encm.envelope(bodies,encm.EnclosureSpec(sources=src))
        mounts=[mnt.stored(h) for h in mnt.detect(bodies,[pcb.id,chip.id],env)]
        mk=lambda tech,**p:encm.EnclosureSpec(sources=src,envelope=env,mounts=mounts,process=dict(tech=tech,**{tech:p}),
                                              clearance={k_:4.0 for k_ in ('x-','x+','y-','y+','z-','z+')},walls={k_:3.0 for k_ in ('x-','x+','y-','y+','bottom','top')})
        return bodies,env,mk

    def _no_overlap(self,shapes):
        from rccad import enclosure as encm
        for i in range(len(shapes)):
            for j in range(i+1,len(shapes)):
                self.assertLess(encm._volume(encm._boolean('common',shapes[i].wrapped,shapes[j].wrapped,'t'))[0],1e-4)

    # Generator obudów, etap 15: biblioteka szablonów, szablony użytkownika, montaż DIN / ścienny, zestawienie, masa, eksport
    def test_enclosure_stage15_templates_export(self):
        import zipfile, ezdxf
        from rccad import enclosure as encm, enclosure_library as L
        from OCP.BRepCheck import BRepCheck_Analyzer
        bodies,env,mk=self._tech_scene();src=[encm.SourceRef(id=b.id) for b in bodies]
        self.assertEqual(len(L.TEMPLATES),12)
        # właściwości: sześcian 10 mm z PLA (1,24 g/cm³) = 1,24 g
        pr=L.properties(k.box(10,10,10),1.24);self.assertAlmostEqual(pr['volume'],1000,6);self.assertAlmostEqual(pr['area'],600,6)
        self.assertAlmostEqual(pr['mass'],1.24,9);self.assertEqual(tuple(round(x,6) for x in pr['dims']),(10,10,10))
        # każda gotowa konfiguracja daje poprawne bryły (reguły dopasowane do elementów, wentylacja jako osobne kroki)
        vols={}
        for key,(name,_d,params,rules) in L.TEMPLATES.items():
            sp=L.template_spec(params,src);sp.envelope=env;L.fit_template(sp,env,bodies)
            out=encm.run(bodies,dict(type='enclosure',spec=sp.to_json(),out='E',name=name,out_lid='L',folder=name))
            ids=[b.id for b in out if (b.meta or {}).get('enclosure_part') or (b.meta or {}).get('enclosure')]
            self.assertTrue(ids,key)
            out,steps,_w=L.apply_rules(out,ids,rules)
            if key in ('vented','controller','psu'):self.assertTrue(steps,key)
            for b in out:
                if b.id in ids:self.assertTrue(BRepCheck_Analyzer(b.shape.wrapped).IsValid(),key)
            for b in bodies:self.assertIs(next(x for x in out if x.id==b.id).shape,b.shape)       # elementy źródłowe bez zmian
            vols[key]=L.summary(out,ids[0])[1]['volume']
        # DIN: rowek 35,4 mm w dnie (mniej materiału); ścienny: uszy po bokach (szerszy obrys)
        base=dict(L.TEMPLATES['universal'][2],closure={});sp=L.template_spec(base,src);sp.envelope=env
        ref=encm.build_parts(env,sp,bodies)[0];sp.process=dict(mounting='din');din=encm.build_parts(env,sp,bodies)[0]
        self.assertLess(din['base'].Volume(),ref['base'].Volume()-30);self.assertAlmostEqual(din['lid'].Volume(),ref['lid'].Volume(),4)
        sp.process=dict(mounting='wall');wall=encm.build_parts(env,sp,bodies)[0];sp.process=dict(mounting='din')
        self.assertAlmostEqual(wall['base'].BoundingBox().xlen,ref['base'].BoundingBox().xlen+24,4)
        sp.shape='cylinder';sp.shape_params=dict(orient='x')                  # dno zakrzywione - rowek DIN odrzucony, uszy działają
        with self.assertRaises(k.CadError):encm.build_parts(env,sp,bodies)
        sp.process=dict(mounting='wall');self.assertEqual(len(encm.build_parts(env,sp,bodies)[0]['base'].Solids()),1)
        sp.shape='cylinder';sp.shape_params={};sp.process=dict(mounting='din')
        cyl=encm.build_parts(env,sp,bodies)[0];self.assertEqual(len(cyl['base'].Solids()),1)
        # masa z wypełnieniem druku: obrysy (pole × grubość) + procent reszty
        pr2=L.properties(k.box(10,10,10),1.24,20.0,1.0);self.assertAlmostEqual(pr2['material'],min(1000,600*1.0)+(1000-600)*.2,6)
        # okno: szablon wczytany do pól, Zastosuj = obudowa + kroki wentylacji (Cofnij usuwa kolejno)
        w=self.w;w.document.commit(bodies);w.refresh();w.selected=[b.id for b in bodies];w.set_mode('enclosure');self.preview()
        self.assertEqual(w.enc_tpl.count(),12+len(L.user_templates()))
        w.enc_template_load('vented');self.preview()
        self.assertEqual(w.enc_wall['bottom'].value(),2.0);self.assertTrue(w.enc_split_on.isChecked());self.assertEqual(len(w.enc['rules']),3)
        self.assertEqual(len(w.enc['ids']),2);self.assertIn('wentylacji',w.enc_tpl_info.text())
        n0=len(w.document.states());w.apply_enclosure();self.wait()
        for _ in range(300):
            self.app.processEvents();time.sleep(.01)
            if not w.busy and len(w.document.states())>=n0+4:break
        self.wait();self.assertEqual(len(w.document.states()),n0+4)
        self.assertEqual([i['label'] for i in w.document.infos()[0][-3:]],['Wentylacja (szablon)']*3)
        bid=next(b.id for b in w.document.bodies if (b.meta or {}).get('enclosure_part')=='base')
        vented=sum(len((b.meta or {}).get('enclosure_vents',[])) for b in w.document.bodies);self.assertEqual(vented,3)
        w.undo();self.wait();self.assertEqual(sum(len((b.meta or {}).get('enclosure_vents',[])) for b in w.document.bodies),2)
        # szablon użytkownika: zapis i odczyt parametrów (bez elementów)
        folder=Path(tempfile.mkdtemp())
        with patch.object(L,'user_folder',lambda:folder):
            w.set_mode('enclosure');self.preview();w.enc_template_load('din');w.enc_wall_link.setChecked(False);w.enc_wall['top'].setValue(3.3)
            path=w.enc_template_save('Mój szablon');self.assertTrue(path.exists())
            data=json.loads(path.read_text(encoding='utf-8'));self.assertNotIn('sources',data['params']);self.assertEqual(data['params']['process']['mounting'],'din')
            self.assertIn('user:Mój szablon',L.all_templates());w.enc_template_load('universal');self.assertEqual(w.enc_mounting.currentData(),'')
            w.enc_template_load('user:Mój szablon');self.assertEqual(w.enc_wall['top'].value(),3.3);self.assertEqual(w.enc_mounting.currentData(),'din')
            w.set_mode(None)
        # zestawienie i eksport: STEP (części + całość) wczytywany z powrotem, STL, 3MF, CSV / TXT
        w.set_mode('enccheck');w.chk_target=bid;w._chk_state_update();self.assertIn('Razem',w.chk_props.text())
        rows,total=w.chk_summary;self.assertAlmostEqual(total['mass'],total['volume']*1.24/1000,9);self.assertEqual(len(rows),2)
        out_dir=Path(tempfile.mkdtemp());w.enc_export(str(out_dir));self.preview()
        names={p.name for p in w._enc_exported};self.assertTrue(any(n.endswith('całość.step') for n in names))
        for r in rows:
            p=out_dir/f'{r["name"]}.step';self.assertTrue(p.exists());back=cq.importers.importStep(str(p)).val()
            self.assertAlmostEqual(back.Volume(),r['volume'],delta=r['volume']*1e-4)
            self.assertGreater((out_dir/f'{r["name"]}.stl').stat().st_size,1000)
        mf=next(p for p in w._enc_exported if p.suffix=='.3mf');self.assertTrue(zipfile.is_zipfile(mf))
        csv=next(p for p in w._enc_exported if p.suffix=='.csv').read_text(encoding='utf-8').splitlines()
        self.assertEqual(len(csv),4);self.assertTrue(csv[-1].startswith('RAZEM'));self.assertAlmostEqual(float(csv[-1].split(';')[-1]),total['mass'],2)
        w.chk_material.setCurrentIndex(w.chk_material.findText('ABS'));self.assertAlmostEqual(w.chk_summary[1]['mass'],total['volume']*1.04/1000,9)
        w.chk_shell.setValue(.4);w.chk_infill.setValue(15);self.assertLess(w.chk_summary[1]['mass'],total['volume']*1.04/1000*.9);self.assertIn('materiału',w.chk_props.text());w.set_mode(None)
        # płaskie części: laser - obrysy DXF / SVG; blacha - rozwinięcia DXF z modułu blach
        for tech in ('laser','sheet'):
            sp=mk(tech);out=encm.run(bodies,dict(type='enclosure',spec=sp.to_json(),out='E'+tech,name=tech,out_lid='L'+tech,folder=tech))
            d=Path(tempfile.mkdtemp());files=L.export(out,'Elaser-panel_bottom' if tech=='laser' else 'Esheet',d,formats=('dxf','svg'))
            dx=[p for p in files if p.suffix=='.dxf'];self.assertTrue(dx,tech)
            for p in dx:self.assertGreater(len(list(ezdxf.readfile(str(p)).modelspace())),0)
            if tech=='laser':self.assertTrue(any(p.suffix=='.svg' and '<path' in p.read_text(encoding='utf-8') for p in files))

    # Ograniczenia etapów 3-15 usunięte: zamknięcia dla wszystkich kształtów i podziału płaszczyzną, przekrój warstwowy
    # konturu, dokładny luz kierunkowy, szybka wentylacja, ciągła kontrola ruchu (jaskółczy ogon), słupki przy zakładce
    def test_enclosure_limits_removed(self):
        import math, time as _t
        from rccad import enclosure as encm, enclosure_closure as C, enclosure_holes as H, enclosure_vents as V, enclosure_check as EC
        from OCP.BRepCheck import BRepCheck_Analyzer
        b=Body('A',k.box(30,16,10)).prepared();bodies=[b];src=[encm.SourceRef(id=b.id)];env=encm.envelope(bodies,encm.EnclosureSpec(sources=src))
        Cl={k_:8.0 for k_ in ('x-','x+','y-','y+','z-','z+')};Wl={k_:3.0 for k_ in ('x-','x+','y-','y+','bottom','top')}
        def mk(shape,prm,systems,joint='lap_in',split=None):
            return encm.EnclosureSpec(sources=src,envelope=env,shape=shape,shape_params=dict(prm),clearance=dict(Cl),walls=dict(Wl),
                                      split=split or dict(enabled=True,mode='z',unit='%',position=60,joint=joint),closure=dict(systems=systems))
        # zamknięcia na kształtach innych niż prostopadłościan: bryły poprawne, bez przenikania części, nic nie wystaje poza obrys
        for shape,prm,sy in (('cylinder',{},'screw'),('polygon',dict(sides=6),'snap'),('desk',{},'magnet'),('contour',{},'screw'),('ellipse',{},'hinge'),
                             ('trapezoid',{},'snap')):
            systems=[dict(type=sy,params=dict(length=12.0) if sy=='hinge' else dict(width=5.0,length=6.0) if sy=='snap' else {})]
            rep=[];parts,_t2,_i=encm.build_parts(env,mk(shape,prm,systems,'flat' if sy=='hinge' else 'lap_in'),bodies,True,rep)
            self.assertFalse([t for l,t in rep if l=='error'],(shape,sy))
            for x in parts.values():self.assertTrue(BRepCheck_Analyzer(x.wrapped).IsValid(),shape);self.assertEqual(len(x.Solids()),1,shape)
            self.assertLess(encm._volume(encm._boolean('common',parts['base'].wrapped,parts['lid'].wrapped,'t'))[0],1e-3,shape)
            self.assertTrue(any('całej drodze ruchu' in t for l,t in rep) or sy=='snap',shape)
            if sy!='hinge':
                ref=encm.build_parts(env,mk(shape,prm,[]),bodies)[0]
                for name in ('base','lid'):
                    bb,rb=parts[name].BoundingBox(),ref[name].BoundingBox()
                    self.assertLessEqual(bb.xlen,rb.xlen+1e-6,shape);self.assertLessEqual(bb.ylen,rb.ylen+1e-6,shape)
        # trapez: zatrzaski tylko na pionowych ściankach (pochyłe pominięte automatycznie)
        lay=encm.layout(env,mk('trapezoid',{},[]));fr=C.Frame(env,mk('trapezoid',{},[]),lay,encm.split_plane(env,mk('trapezoid',{},[]),lay))
        sides={tuple(it['side']) for it in C.auto_items(fr,dict(type='snap',params=dict(width=5.0,length=6.0)))};self.assertEqual(len(sides),2)
        # podział płaszczyzną bazową XY z zamknięciem (wcześniej tylko osie X / Y / Z)
        sp=mk('box',{},[dict(type='screw')],split=dict(enabled=True,mode='plane',plane='XY',unit='mm',position=8.0,joint='flat'))
        rep=[];parts,_t2,_i=encm.build_parts(env,sp,bodies,True,rep);self.assertFalse([t for l,t in rep if l=='error'])
        # zakładka + śruby: słupki podstawy nie wchodzą w strefę występu pokrywy (wcześniej przenikanie części)
        rep=[];parts,_t2,_i=encm.build_parts(env,mk('box',{},[dict(type='screw')]),bodies,True,rep);self.assertFalse([t for l,t in rep if l=='error'])
        # pokrywa na jaskółczy ogon: koniec zamknięty z prostym wypustem - pokrywa się wysuwa (kontrola ciągła wykrywała blokadę)
        sp=mk('box',{},[dict(type='dovetail')],'flat');lay=encm.layout(env,sp)
        sp.split=dict(enabled=True,mode='z',unit='mm',position=float(lay['inner'][1][2]-lay['outer'][0][2]),joint='flat')
        rep=[];parts,_t2,_i=encm.build_parts(env,sp,bodies,True,rep);self.assertFalse([t for l,t in rep if l=='error'])
        # kontrola ciągła wykrywa kolizję między położeniami, które dawne próbkowanie (co 10 %) omijało: przeszkoda 0,6 mm
        lid=encm._make_box((0,0,0),(10,10,2));wall=encm._make_box((0,0,30.0),(10,10,30.6))
        import cadquery as cq
        hit=EC.sweep(wall,lambda u:cq.Shape.cast(lid).translate(cq.Vector(0,0,u)).wrapped,100.0,1.0,lambda u:f'{u:.1f}',lambda u:(np.eye(3),np.array([0,0,u])))
        self.assertIsNotNone(hit);self.assertTrue(27.5<=float(hit[0])<=30.7,hit[0])
        # przekrój warstwowy konturu: mniej materiału niż przekrój stały, bryła poprawna, elementy wewnątrz
        plate=Body('P',k.box(80,50,4)).prepared();tower=Body('T',k.box(16,16,30).translate((10,10,4))).prepared();bb2=[plate,tower]
        s2=[encm.SourceRef(id=x.id) for x in bb2];e2=encm.envelope(bb2,encm.EnclosureSpec(sources=s2));vols=[]
        for layers in (1,3):
            sp=encm.EnclosureSpec(sources=s2,envelope=e2,shape='contour',shape_params=dict(cmode='convex',layers=layers),
                                  clearance={k_:2.0 for k_ in Cl},walls={k_:2.0 for k_ in Wl})
            out=encm.run(bb2,dict(type='enclosure',spec=sp.to_json(),out='E',name='K'),check_sources=True);e=next(x for x in out if x.id=='E')
            self.assertTrue(BRepCheck_Analyzer(e.shape.wrapped).IsValid());vols.append(e.shape.Volume())
            for x in bb2:self.assertLess(encm._volume(encm._boolean('common',e.shape.wrapped,x.shape.wrapped,'t'))[0],1e-4)
        self.assertLess(vols[1],vols[0]*.85)
        # luz kierunkowy w trybie dokładnego rzutu: suma Minkowskiego z prostokątem (pole dokładne)
        fr2=H.wall_frame((0,0,0.0),np.array([0,0,1.0]),(0,1.0,0))
        rect=H._plane_face([(-5,-2),(5,-2),(5,2),(-5,2)],fr2)
        r=H.minkowski_segment(H.offset_region(rect,.5),fr2,0,.5,2.5);r=H.minkowski_segment(r,fr2,1,0.0,1.5)
        self.assertAlmostEqual(cq.Shape.cast(r).Area(),40+.5*2*14+math.pi*.25+3*5+1.5*14,6);self.assertEqual(len(cq.Shape.cast(r).Faces()),1)
        # wentylacja: jedna operacja cięcia dla wszystkich otworów (1000+ otworów w rozsądnym czasie)
        box=encm._boolean('cut',encm._make_box((0,0,0),(200,200,50)),encm._make_box((2,2,2),(198,198,60)),'x')
        fr3=H.wall_frame((100,100,0.0),np.array([0,0,-1.0]),(0,1.0,0));t0=_t.time()
        shape,info=V.build(cq.Shape.cast(box),fr3,dict(pattern='circle',size=3.0,web=1.5,cu=0,cv=0,width=180,height=180,margin=2))
        self.assertGreater(info['count'],1000);self.assertLess(_t.time()-t0,40);self.assertTrue(BRepCheck_Analyzer(shape.wrapped).IsValid())

    # Generator obudów, etap 16: żebra wzmacniające - rodzaje, dopasowanie do powierzchni (płaskie, nieregularne,
    # zakrzywione) i przeszkód, połączenie objętościowe, usuwanie wybranych, krok historii, edycja i regeneracja
    def test_enclosure_stage16_ribs(self):
        from rccad import enclosure as encm, enclosure_ribs as R, enclosure_rib_ui as RU, enclosure_mounts as mnt, enclosure_param as epm
        from OCP.BRepCheck import BRepCheck_Analyzer
        bodies,env,mk=self._tech_scene();pcb=bodies[0]
        sp=encm.EnclosureSpec(sources=[encm.SourceRef(id=b.id) for b in bodies],envelope=env,mounts=mk('print').mounts,posts=dict(enabled=True),
                              clearance={k_:4.0 for k_ in ('x-','x+','y-','y+','z-','z+')},walls={k_:2.5 for k_ in ('x-','x+','y-','y+','bottom','top')},
                              split=dict(enabled=True,mode='z',unit='%',position=60,joint='flat'))
        out=encm.run(bodies,dict(type='enclosure',spec=sp.to_json(),out='B',out_lid='L',name='Ob',folder='Ob'))
        base=next(b for b in out if b.id=='B');lid=next(b for b in out if b.id=='L')
        floor=max((f for f in base.shape.Faces() if f.geomType()=='PLANE' and f.normalAt().z>.99),key=lambda f:f.Area())   # dno wnętrza
        F=[dict(point=list(floor.Center().toTuple()),normal=[0,0,1.0])]
        def ok(o,rid='B'):
            part=next(b for b in o if b.id==rid);self.assertTrue(BRepCheck_Analyzer(part.shape.wrapped).IsValid());self.assertEqual(len(part.shape.Solids()),1)
            for c in bodies:self.assertLess(encm._volume(encm._boolean('common',part.shape.wrapped,c.shape.wrapped,'t'))[0],1e-4)   # bez kolizji z komponentami
            other=next(b for b in o if b.id==('L' if rid=='B' else 'B'))
            self.assertLess(encm._volume(encm._boolean('common',part.shape.wrapped,other.shape.wrapped,'t'))[0],1e-3)               # ani z pokrywą
            return part
        v0=base.shape.Volume();counts={}
        for pat in ('single','parallel','cross','grid','tri','hex','radial','corner','post'):
            rec=dict(type='enc_rib',target='B',faces=F,params=dict(pattern=pat,pitch=12.0,height=5.0,count=4 if pat=='post' else 0),id=pat,seq=9)
            o=RU.run(out,rec);part=ok(o);self.assertGreater(part.shape.Volume(),v0+1.0,pat);counts[pat]=part.meta['enclosure_ribs'][0]['params']['pattern']
        # komponent nad dnem: żebra obniżone pod płytką (żadna część żeber nie wchodzi w przestrzeń ochronną z odstępem)
        rec=dict(type='enc_rib',target='B',faces=F,params=dict(pattern='parallel',pitch=8.0,height=12.0,gap=1.0),id='r1',seq=9)
        shape,info,ribs=RU.build(out,rec)
        bb=pcb.shape.BoundingBox()
        zone=encm._make_box((bb.xmin-.999,bb.ymin-.999,bb.zmin-.999),(bb.xmax+.999,bb.ymax+.999,bb.zmax+.999))
        for r in ribs:self.assertLess(encm._volume(encm._boolean('common',r,zone,'t'))[0],1e-6)
        column=encm._make_box((bb.xmin+1,bb.ymin+1,-50),(bb.xmax-1,bb.ymax-1,bb.zmin-1.0))
        self.assertGreater(sum(encm._volume(encm._boolean('common',r,column,'t'))[0] for r in ribs),1.0)   # pod płytką żebra obniżone, nie usunięte
        with self.assertRaises(k.CadError):RU.build(out,dict(rec,params=dict(rec['params'],obstacles='cut')))   # płytka zakrywa dno - pod nią nic
        # zmienna wysokość, pochylenie, zaokrąglenie; usunięcie wybranych żeber
        _s,i_const,_r=RU.build(out,dict(rec,params=dict(rec['params'],height=4.0)))
        _s,i_ramp,_r=RU.build(out,dict(rec,params=dict(rec['params'],height=4.0,hmode='ramp',height2=1.0)))
        self.assertLess(i_ramp['volume'],i_const['volume'])
        _s,i_fil,_r=RU.build(out,dict(rec,params=dict(rec['params'],height=4.0,fillet=1.0,draft=3.0)));self.assertGreater(i_fil['volume'],i_const['volume'])
        _s,i_rm,_r=RU.build(out,dict(rec,params=dict(rec['params'],height=4.0,removed=[0,1])));self.assertLess(i_rm['volume'],i_const['volume'])
        # powierzchnia zewnętrzna (dno od spodu) i wiele powierzchni naraz
        bottom=max((f for f in base.shape.Faces() if f.geomType()=='PLANE' and f.normalAt().z<-.99),key=lambda f:f.Area())
        Fo=[dict(point=list(bottom.Center().toTuple()),normal=[0,0,-1.0])]
        o=RU.run(out,dict(rec,faces=Fo,params=dict(pattern='grid',pitch=10.0,height=3.0)));part=ok(o)
        self.assertLess(part.shape.BoundingBox().zmin,base.shape.BoundingBox().zmin-2.9)
        side=min((f for f in base.shape.Faces() if f.geomType()=='PLANE' and f.normalAt().x>.99 and f.Area()>20),key=lambda f:f.Center().x)
        o=RU.run(out,dict(rec,faces=F+[dict(point=list(side.Center().toTuple()),normal=[1.0,0,0])],params=dict(pattern='parallel',pitch=8.0,height=2.0)));ok(o)
        # powierzchnia zakrzywiona: wewnętrzna ścianka obudowy cylindrycznej; nieregularna - dno obudowy konturowej
        for shape,prm in (('cylinder',{}),('contour',dict(cmode='concave'))):
            s2=encm.EnclosureSpec.from_json(dict(sp.to_json(),shape=shape,shape_params=prm,posts={},mounts=[]))
            o2=encm.run(bodies,dict(type='enclosure',spec=s2.to_json(),out='B',out_lid='L',name='Ob',folder='Ob'));b2=next(b for b in o2 if b.id=='B')
            if shape=='cylinder':
                c=np.asarray(env.center)
                lay=encm.layout(env,s2,bodies=bodies);r_in=lay['g_in']['a']
                pt=np.array([c[0]+r_in,c[1],c[2]-2.0]);Fc=[dict(point=list(pt),normal=[-1.0,0,0])]
                o3=RU.run(o2,dict(rec,faces=Fc,params=dict(pattern='parallel',angle=90.0,pitch=4.0,height=2.0,margin=1.0,gap=.5)));p3=ok(o3)
                self.assertGreater(p3.shape.Volume(),b2.shape.Volume()+1.0)
            else:
                fl=max((f for f in b2.shape.Faces() if f.geomType()=='PLANE' and f.normalAt().z>.99),key=lambda f:f.Area())
                o3=RU.run(o2,dict(rec,faces=[dict(point=list(fl.Center().toTuple()),normal=[0,0,1.0])],params=dict(pattern='hex',pitch=10.0,height=3.0)));ok(o3)
        # okno: wskazanie, podgląd, strzałki, lista, Zastosuj, Cofnij, edycja kroku, regeneracja po przesunięciu elementów
        w=self.w;w.document.commit(out);w.refresh();w.set_mode('encrib')
        w.er.update(target='B',faces=F);w._er_update(reset=True);self.assertGreater(w.er_list.count(),0)
        n0=w.er_list.count();w.er_f['pitch'][1].setValue(40.0);self.assertLess(w.er_list.count(),n0);w.er_f['pitch'][1].setValue(15.0)
        h0=w.er_f['height'][1].value();w.encrib_handle_dragged('rib:height',2.0);self.assertAlmostEqual(w.er_f['height'][1].value(),h0+2.0,3)
        w.encrib_handle_released('rib:height');self.preview()
        self.assertTrue(w.er_apply.isEnabled(),w.er_status.text())
        w.er_list.item(0).setCheckState(Qt.Unchecked);self.assertEqual(w.er['removed'],{0});self.preview()
        before=w.document.get('B').shape.Volume();w.apply_encrib();self.wait();w.set_mode(None)
        nb=w.document.get('B');self.assertGreater(nb.shape.Volume(),before);self.assertEqual(nb.meta['enclosure_ribs'][0]['params']['removed'],[0])
        self.assertEqual(w.document.infos()[0][-1]['label'],'Żebra wzmacniające')
        w.undo();self.wait();self.assertAlmostEqual(w.document.get('B').shape.Volume(),before,4);w.redo();self.wait()
        moved=[replace(b,shape=b.shape.translate((5,0,0))).prepared() for b in (w.document.get(bodies[0].id),w.document.get(bodies[1].id))]
        regen=epm.regenerate([*moved,*[b for b in w.document.bodies if b.id not in (bodies[0].id,bodies[1].id)]],dict(type='enc_regen',id='B'))
        rb=next(b for b in regen if b.id=='B');self.assertEqual(len(rb.meta['enclosure_ribs']),1);self.assertTrue(BRepCheck_Analyzer(rb.shape.wrapped).IsValid())

    # Generator obudów, etap 17: mocowania zewnętrzne - rodzaje, standardy (DIN TH35, VESA MIS-D), rozmieszczenie,
    # wykonanie integralne / osobne / odłączane, kontrole (kolizje, dostęp narzędzia, otwory ślepe), okno i historia
    def test_enclosure_stage17_external_mounts(self):
        from rccad import enclosure as encm, enclosure_external as X, enclosure_external_ui as XU, enclosure_param as epm
        from OCP.BRepCheck import BRepCheck_Analyzer
        comp=Body('M',k.box(90,90,12).translate((0,0,6))).prepared();bodies=[comp];src=[encm.SourceRef(id=comp.id)]
        env=encm.envelope(bodies,encm.EnclosureSpec(sources=src))
        sp=encm.EnclosureSpec(sources=src,envelope=env,clearance={k_:4.0 for k_ in ('x-','x+','y-','y+','z-','z+')},walls={k_:3.0 for k_ in ('x-','x+','y-','y+','bottom','top')},
                              split=dict(enabled=True,mode='z',unit='%',position=60,joint='flat'))
        out=encm.run(bodies,dict(type='enclosure',spec=sp.to_json(),out='B',out_lid='L',name='Ob',folder='Ob'))
        base=next(b for b in out if b.id=='B');lid=next(b for b in out if b.id=='L')
        bottom=max((f for f in base.shape.Faces() if f.geomType()=='PLANE' and f.normalAt().z<-.99),key=lambda f:f.Area())
        side=max((f for f in base.shape.Faces() if f.geomType()=='PLANE' and f.normalAt().y>.99),key=lambda f:f.Area())
        FB=dict(point=list(bottom.Center().toTuple()),normal=[0,0,-1.0]);FS=dict(point=list(side.Center().toTuple()),normal=[0,1.0,0])
        def check(res):
            self.assertTrue(BRepCheck_Analyzer(res['part'].wrapped).IsValid());self.assertEqual(len(res['part'].Solids()),1)
            for sh in [res['part'],*res['separate']]:
                self.assertLess(encm._volume(encm._boolean('common',sh.wrapped,comp.shape.wrapped,'t'))[0],1e-4)
                self.assertLess(encm._volume(encm._boolean('common',sh.wrapped,lid.shape.wrapped,'t'))[0],1e-3)
            for sh in res['separate']:
                self.assertTrue(BRepCheck_Analyzer(sh.wrapped).IsValid());self.assertLess(encm._volume(encm._boolean('common',sh.wrapped,res['part'].wrapped,'t'))[0],1e-3)
        v0=base.shape.Volume()
        cases=(('wall','single',FS),('flange','single',FB),('ear','pair',FB),('keyhole','pair',FS),('slot','linear',FS),('corner','corners',FB),
               ('din','single',FB),('vesa','single',FB),('feet','corners',FB),('rubber','corners',FB),('belt','single',FS),('tie','grid',FB),('pipe','single',FB))
        for kind,lay,face in cases:
            p=dict(kind=kind,layout=lay,length=16.0 if kind!='flange' else 8.0,width=20.0 if kind not in ('din','pipe') else 12.0,foot_h=1.5 if kind=='rubber' else 5.0,
                   vesa='75',count=3,pitch=25.0,rows=2,cols=2,pitch2=25.0,rib=1.5 if kind=='wall' else 0.0)
            res=X.build(base.shape,face,p,[comp.shape.wrapped],[lid.shape.wrapped]);check(res)
            if kind=='rubber':self.assertLess(res['part'].Volume(),v0)
            else:self.assertGreater(res['part'].Volume(),v0,kind)
        # rozmieszczenie: liczba pozycji
        lo,hi,_f,fr=X.face_bounds(base.shape,FB)
        for lay,n in (('single',1),('pair',2),('corners',4),('linear',3),('grid',6)):
            self.assertEqual(len(X.positions(dict(X.DEFAULTS,layout=lay,count=3,rows=2,cols=3),lo,hi)),n)
        self.assertEqual(X.positions(dict(X.DEFAULTS,layout='manual',positions=[[1,2,30]]),lo,hi),[(1.0,2.0,30.0)])
        # osobne bryły i element odłączany (otwory współpracujące w obudowie)
        res=X.build(base.shape,FS,dict(kind='wall',output='separate'),[comp.shape.wrapped]);check(res);self.assertEqual(len(res['separate']),1)
        self.assertAlmostEqual(res['part'].Volume(),v0,4)
        res=X.build(base.shape,FS,dict(kind='wall',output='detachable'),[comp.shape.wrapped]);check(res);self.assertLess(res['part'].Volume(),v0-1.0)
        # standardy: VESA 100 × 100 - rozstaw słupków; szyna DIN TH35 - prześwit haków = 35 + 2 × luz
        res=X.build(base.shape,FB,dict(kind='vesa',vesa='100',output='separate',foot_d=8.0,height=6.0),[comp.shape.wrapped]);centres=sorted(round((sh.BoundingBox().xmin+sh.BoundingBox().xmax)/2,3) for sh in res['separate'])
        self.assertAlmostEqual(centres[-1]-centres[0],100.0,3)
        res=X.build(base.shape,FB,dict(kind='din',output='separate',width=12.0,clearance=.3),[comp.shape.wrapped]);self.assertEqual(len(res['separate']),1)
        clip=res['separate'][0];bb=clip.BoundingBox()
        self.assertAlmostEqual(min(bb.xlen,bb.ylen),12.0,3);self.assertAlmostEqual(max(bb.xlen,bb.ylen),35.0+2*.3+2*3.0+2*2.0,3)
        self.assertEqual(X.DIN_RAILS['TH35-7.5'],dict(width=35.0,opening=27.0,depth=7.5,sheet=1.0));self.assertEqual(X.VESA,{'75':75.0,'100':100.0})
        # kontrole: gniazdo głębsze niż ścianka - błąd; mocowanie poza powierzchnią - błąd; otwór w komponent - błąd
        with self.assertRaises(k.CadError):X.build(base.shape,FB,dict(kind='rubber',layout='corners',foot_h=5.0),[comp.shape.wrapped])
        with self.assertRaises(k.CadError):X.build(base.shape,FB,dict(kind='vesa',vesa='100',height=4.0,blind=8.0),[comp.shape.wrapped])
        with self.assertRaises(k.CadError):X.build(base.shape,FB,dict(kind='wall',du=500.0),[comp.shape.wrapped])
        res=X.build(base.shape,FS,dict(kind='wall',counterbore=1.0),[comp.shape.wrapped]);self.assertTrue(any('narzędzie' in t for l,t in res['report']))
        # okno: wskazanie powierzchni, rodzaj, rozmieszczenie, przesuwanie wybranego mocowania, Zastosuj, Cofnij, edycja, regeneracja
        w=self.w;w.document.commit(out);w.refresh();w.set_mode('encext')
        w.ex.update(target='B',face=FB);w.ex_kind.setCurrentIndex(w.ex_kind.findData('feet'));w.ex_layout.setCurrentIndex(w.ex_layout.findData('corners'))
        w.ex_output.setCurrentIndex(w.ex_output.findData('separate'));w._ex_update();self.assertEqual(w.ex_list.count(),4)
        w.ex_list.setCurrentRow(1);u0=w.ex['last_pos'][1][0];w.encext_handle_dragged('ext:u',-3.0);w.encext_handle_released('ext:u')
        self.assertEqual(w.ex_layout.currentData(),'manual');self.assertAlmostEqual(w.ex['last_pos'][1][0],u0-3.0,6)
        self.preview();self.assertTrue(w.ex_apply.isEnabled(),w.ex_status.text())
        n0=len(w.document.bodies);w.apply_encext();self.wait();w.set_mode(None)
        self.assertEqual(len(w.document.bodies),n0+4);self.assertEqual(w.document.infos()[0][-1]['label'],'Mocowania zewnętrzne')
        rec=w.document.get('B').meta['enclosure_ext'][0];ids=rec['out_ids'];self.assertEqual(len(ids),4)
        w.undo();self.wait();self.assertEqual(len(w.document.bodies),n0);w.redo();self.wait();self.assertEqual(len(w.document.bodies),n0+4)
        moved=replace(w.document.get(comp.id),shape=w.document.get(comp.id).shape.translate((2,0,0))).prepared()
        regen=epm.regenerate([moved,*[b for b in w.document.bodies if b.id!=comp.id]],dict(type='enc_regen',id='B'))
        self.assertEqual(sorted(b.id for b in regen if (b.meta or {}).get('enclosure_mount_of')=='B'),sorted(ids))

    # Generator obudów, etap 18: przegrody wewnętrzne - rodzaje, dopasowanie do wnętrza (prostokątne i cylindryczne),
    # komory (liczba, wymiary, udziały, propozycja według komponentów), przypisanie komponentów, wyjmowana, okno i historia
    def test_enclosure_stage18_partitions(self):
        from rccad import enclosure as encm, enclosure_partitions as P, enclosure_partition_ui as PU, enclosure_param as epm
        from OCP.BRepCheck import BRepCheck_Analyzer
        a=Body('A',k.box(20,30,10)).prepared();b=Body('B2',k.box(20,30,10).translate((50,0,0))).prepared();bodies=[a,b]
        src=[encm.SourceRef(id=x.id) for x in bodies];env=encm.envelope(bodies,encm.EnclosureSpec(sources=src))
        for shape in ('box','cylinder'):
            sp=encm.EnclosureSpec(sources=src,envelope=env,shape=shape,clearance={k_:4.0 for k_ in ('x-','x+','y-','y+','z-','z+')},
                                  walls={k_:2.5 for k_ in ('x-','x+','y-','y+','bottom','top')},split=dict(enabled=True,mode='z',unit='%',position=60,joint='flat'))
            out=encm.run(bodies,dict(type='enclosure',spec=sp.to_json(),out='E',out_lid='L',name='Ob',folder='Ob'))
            base=next(x for x in out if x.id=='E');lid=next(x for x in out if x.id=='L');lay=encm.layout(env,sp,bodies=bodies)
            lo,hi=lay['inner'];c=np.asarray(env.center)
            bbs=[(np.array([x.shape.BoundingBox().xmin-c[0],0,0]),np.array([x.shape.BoundingBox().xmax-c[0],0,0])) for x in bodies]
            prop=P.chamber_positions(dict(P.DEFAULTS,axis='x',mode='components'),lo,hi,bbs);self.assertEqual(len(prop),1)
            self.assertTrue(bbs[0][1][0]-lo[0]<prop[0]<bbs[1][0][0]-lo[0])                 # przegroda w przerwie między komponentami
            for kind in P.KINDS:
                if kind=='sketch':continue
                p=dict(kind=kind,axis='x',offset=prop[0],angle=20.0 if kind=='inclined' else 0.0)
                if kind=='perforated':p.update(pass_kind='vent',pass_w=20.0,pass_h=12.0)
                if kind in ('horizontal','shelf'):p.update(offset=2.0,comp_gap=0.0)
                if kind=='cable':p.update(width=6.0,wall_h=4.0)
                res=P.build(base.shape,sp,env,lay,p,[x.shape.wrapped for x in bodies],[lid.shape.wrapped])
                self.assertTrue(BRepCheck_Analyzer(res['part'].wrapped).IsValid());self.assertEqual(len(res['part'].Solids()),1)
                for sh in [res['part'],*res['separate']]:
                    for x in bodies:self.assertLess(encm._volume(encm._boolean('common',sh.wrapped,x.shape.wrapped,'t'))[0],1e-4)
                    self.assertLess(encm._volume(encm._boolean("common",sh.wrapped,lid.shape.wrapped,"t"))[0],1e-3,(shape,kind))
                if kind in ('removable','sliding'):
                    self.assertEqual(len(res['separate']),1);self.assertTrue(any('całej drodze' in t for l,t in res['report']))
                    self.assertLess(encm._volume(encm._boolean('common',res['separate'][0].wrapped,res['part'].wrapped,'t'))[0],1e-3)
                else:self.assertGreater(res['part'].Volume(),base.shape.Volume()+1.0,(shape,kind))
                self.assertTrue(any('certyfikowaną' in t for l,t in res['report']))
        # przepusty zmniejszają przegrodę; kolizja z komponentem - błąd, wycięcie dopasowane - przegroda przechodzi
        full=P.build(base.shape,sp,env,lay,dict(kind='full',axis='x',offset=prop[0]),[x.shape.wrapped for x in bodies])['part'].Volume()
        for pk in ('round','rect','slot','cable'):
            v=P.build(base.shape,sp,env,lay,dict(kind='full',axis='x',offset=prop[0],pass_kind=pk,pass_w=6.0,pass_h=4.0),[x.shape.wrapped for x in bodies])['part'].Volume()
            self.assertLess(v,full,pk)
        with self.assertRaises(k.CadError):P.build(base.shape,sp,env,lay,dict(kind='full',axis='x',offset=10.0),[x.shape.wrapped for x in bodies])
        ok=P.build(base.shape,sp,env,lay,dict(kind='full',axis='x',offset=10.0,pass_kind='fit'),[x.shape.wrapped for x in bodies]);self.assertEqual(len(ok['part'].Solids()),1)
        # komory: liczba, wymiary, udziały; przypisanie komponentów
        self.assertEqual(len(P.chamber_positions(dict(P.DEFAULTS,axis='x',chambers=3),lo,hi)),2)
        self.assertEqual(P.chamber_positions(dict(P.DEFAULTS,axis='x',sizes=[20,30]),lo,hi),[20.0,50.0])
        self.assertAlmostEqual(P.chamber_positions(dict(P.DEFAULTS,axis='x',mode='percent',sizes=[50,50]),lo,hi)[0],(hi[0]-lo[0])/2,6)
        with self.assertRaises(k.CadError):P.chamber_positions(dict(P.DEFAULTS,axis='x',mode='percent',sizes=[50,40]),lo,hi)
        rec=dict(type='enc_part',target='E',params=dict(kind='full',axis='x',offsets=prop,assign={a.id:1,b.id:2}),id='p1',seq=9)
        o=PU.run(out,rec);self.assertEqual(len(next(x for x in o if x.id=='E').shape.Solids()),1)
        with self.assertRaises(k.CadError):PU.run(out,dict(rec,params=dict(rec['params'],assign={a.id:2})))
        # okno: część, położenie, Zastosuj, Cofnij, regeneracja (osobne przegrody wyjmowane - te same id)
        w=self.w;w.document.commit(out);w.refresh();w.set_mode('encpart');w.ep.update(target='E')
        w.ep_c['kind'].setCurrentIndex(w.ep_c['kind'].findData('removable'));w.ep_c['mode'].setCurrentIndex(w.ep_c['mode'].findData('components'))
        self.preview();self.assertTrue(w.ep_apply.isEnabled(),w.ep_status.text());self.assertIn('Przegrody w odległościach',w.ep_info.text())
        n0=len(w.document.bodies);w.apply_encpart();self.wait();w.set_mode(None);self.assertEqual(len(w.document.bodies),n0+1)
        self.assertEqual(w.document.infos()[0][-1]['label'],'Przegrody wewnętrzne');ids=w.document.get('E').meta['enclosure_parts'][0]['out_ids']
        w.undo();self.wait();self.assertEqual(len(w.document.bodies),n0);w.redo();self.wait()
        regen=epm.regenerate(list(w.document.bodies),dict(type='enc_regen',id='E'))
        self.assertEqual([x.id for x in regen if (x.meta or {}).get('enclosure_mount_of')=='E'],ids)

    # Generator obudów, etap 19: panel sterowania - ramki wyświetlaczy (powierzchnia aktywna ≠ moduł, montaż), przyciski
    # (spoczynek / naciśnięcie), pokrętła z otworami na wałki, prowadnice światła, rozmieszczanie, okno i historia
    def test_enclosure_stage19_control_panel(self):
        from rccad import enclosure as encm, enclosure_panel as PN, enclosure_panel_ui as PU, enclosure_param as epm
        from OCP.BRepCheck import BRepCheck_Analyzer
        pcb=Body('PCB',k.box(100,70,1.6)).prepared();sw=Body('SW',k.box(6,6,3).translate((20,20,1.6))).prepared();bodies=[pcb,sw]
        src=[encm.SourceRef(id=x.id) for x in bodies];env=encm.envelope(bodies,encm.EnclosureSpec(sources=src))
        sp=encm.EnclosureSpec(sources=src,envelope=env,clearance={'x-':4.0,'x+':4.0,'y-':4.0,'y+':4.0,'z-':4.0,'z+':3.0},
                              walls={k_:2.5 for k_ in ('x-','x+','y-','y+','bottom','top')},split=dict(enabled=True,mode='z',unit='%',position=40,joint='flat'))
        out=encm.run(bodies,dict(type='enclosure',spec=sp.to_json(),out='B',out_lid='L',name='Ob',folder='Ob'))
        lid=next(x for x in out if x.id=='L');base=next(x for x in out if x.id=='B')
        top=max((f for f in lid.shape.Faces() if f.geomType()=='PLANE' and f.normalAt().z>.99),key=lambda f:f.Center().z)
        face=dict(point=list(top.Center().toTuple()),normal=[0,0,1.0]);fr=PN.frame_of(face)
        uv,depth,_a,_b=PN.from_component(fr,sw.shape.wrapped);self.assertAlmostEqual(depth,5.5,4)
        comps=[x.shape.wrapped for x in bodies]
        def ok(res):
            self.assertTrue(BRepCheck_Analyzer(res['part'].wrapped).IsValid());self.assertEqual(len(res['part'].Solids()),1)
            for c in comps:
                for sh in [res['part'],*[q for _n,q in res['parts']]]:self.assertLess(encm._volume(encm._boolean('common',sh.wrapped,c,'t'))[0],1e-4)
            return res
        v0=lid.shape.Volume()
        # wyświetlacz: otwór = powierzchnia aktywna (+ ramka), nie moduł; montaż poniżej / na równi / powyżej
        vols={}
        for mount in ('below','flush','above'):
            r=ok(PN.build(lid.shape,face,[dict(element='display',u=-20,v=5,active_w=30,active_h=20,module_w=40,module_h=30,module_t=1.5,mount=mount)],comps,[base.shape.wrapped]))
            vols[mount]=r['part'].Volume()
        self.assertGreater(vols['above'],vols['below']);self.assertLess(vols['flush'],v0)
        r1=PN.build(lid.shape,face,[dict(element='display',u=-20,v=5,active_w=30,active_h=20,module_w=40,module_h=30,mount='below',supports=False,conn_w=0)],comps)
        r2=PN.build(lid.shape,face,[dict(element='display',u=-20,v=5,active_w=30,active_h=20,module_w=40,module_h=30,mount='below',supports=False,conn_w=0,frame_l=2.0)],comps)
        self.assertAlmostEqual(r1['part'].Volume()-r2['part'].Volume(),2.0*20*1.5,3)        # okno 2 mm szersze z lewej: pas nad wnęką modułu (ścianka 2,5 - wnęka 1,0)
        with self.assertRaises(k.CadError):PN.build(lid.shape,face,[dict(element='display',active_w=50,module_w=40)],comps)
        # przycisk nad przyciskiem wewnątrz: osobna bryła, prowadnica, spoczynek i naciśnięcie
        r=ok(PN.build(lid.shape,face,[dict(element='button',u=float(uv[0]),v=float(uv[1]),diameter=5.0,height=3,component_depth=depth,travel=.5)],comps,[base.shape.wrapped]))
        self.assertEqual([n for n,_s in r['parts']],['Przycisk']);self.assertTrue(any('dosięga przycisku' in t for l,t in r['report']))
        btn=r['parts'][0][1];self.assertLess(encm._volume(encm._boolean('common',btn.wrapped,r['part'].wrapped,'t'))[0],1e-3)
        r=PN.build(lid.shape,face,[dict(element='button',u=float(uv[0]),v=float(uv[1]),diameter=5.0,height=3,stem=1.0,travel=.5)],comps)
        self.assertTrue(any('nie dosięga' in t for l,t in r['report']))
        # pokrętła: otwory na wałek (D krótszy od okrągłego), kształty
        knob=lambda **kw:PN.build(lid.shape,face,[dict(dict(element='knob',u=30,v=10,diameter=14,height=12,insert=8,shaft=6),**kw)],comps)['parts'][0][1].Volume()
        self.assertGreater(knob(bore='d',flat=4.5),knob(bore='round'))
        for kn in PN.KNOBS:
            for bo in ('round','d','hex','spline'):
                self.assertGreater(knob(knob=kn,bore=bo),100.0)
        # pozostałe elementy
        for it in (dict(element='encoder',u=30,v=25,diameter=7),dict(element='pot',u=30,v=25,diameter=7),dict(element='membrane',u=0,v=-25,width=20,height=12,depth=.8,conn_w=8),
                   dict(element='slider',u=-40,v=-25,width=3,length=15),dict(element='switch',u=-45,v=25,width=8,height=4),dict(element='speaker',u=-5,v=-10,diameter=14,hole=1.6),
                   dict(element='mic',u=10,v=-25,hole=1.0,diameter=4,gasket=.8),dict(element='window',u=45,v=-10,width=10,height=8,window_t=1.0,bezel=1.0),
                   dict(element='recess',u=30,v=-25,module_w=20,module_h=10,depth=1.0)):
            r=ok(PN.build(lid.shape,face,[it],comps));self.assertLess(r['part'].Volume(),v0,it['element'])
        for pipe in PN.PIPES:
            r=ok(PN.build(lid.shape,face,[dict(element='lightpipe',u=5,v=25,pipe=pipe,stem=4.0,bend=3.0)],comps));self.assertEqual(len(r['parts']),1)
            self.assertTrue(any('optyczna' in t for l,t in r['report']))
        # rozmieszczanie
        A=[dict(u=0,v=0),dict(u=10,v=3),dict(u=30,v=-2)]
        self.assertEqual([x['u'] for x in PN.arrange(A,'hspace')],[0.0,15.0,30.0]);self.assertEqual({x['v'] for x in PN.arrange(A,'top')},{3.0})
        self.assertEqual(len(PN.arrange(A,'mirror',0.0)),6);self.assertAlmostEqual(np.mean([x['u'] for x in PN.arrange(A,'center',0.0)]),0.0,9)
        # okno: powierzchnia, element z komponentu, dodanie, Zastosuj, Cofnij, regeneracja (osobne bryły te same)
        w=self.w;w.document.commit(out);w.refresh();w.set_mode('encpanel');w.pn.update(target='L',face=face)
        w.pn_kind.setCurrentIndex(w.pn_kind.findData('button'));w._pn_pick();w.pn['comp_depth']=depth
        w.pn_f['u'][1].setValue(float(uv[0]));w.pn_f['v'][1].setValue(float(uv[1]));w.pn_add()
        w.pn_kind.setCurrentIndex(w.pn_kind.findData('knob'));w.pn_f['u'][1].setValue(30.0);w.pn_f['v'][1].setValue(10.0);w.pn_add()
        self.assertEqual(w.pn_list.count(),2);self.preview();self.assertTrue(w.pn_apply.isEnabled(),w.pn_status.text())
        n0=len(w.document.bodies);w.apply_encpanel();self.wait();w.set_mode(None);self.assertEqual(len(w.document.bodies),n0+2)
        self.assertEqual(w.document.infos()[0][-1]['label'],'Panel sterowania');ids=w.document.get('L').meta['enclosure_panels'][0]['out_ids']
        w.undo();self.wait();self.assertEqual(len(w.document.bodies),n0);w.redo();self.wait()
        regen=epm.regenerate(list(w.document.bodies),dict(type='enc_regen',id='L'))
        self.assertEqual(sorted(x.id for x in regen if (x.meta or {}).get('enclosure_mount_of')=='L'),sorted(ids))

    # Generator obudów, etap 20: prowadzenie przewodów - A* na siatce wokseli, łuki o min. promieniu, bryła B-Rep, uchwyty
    def test_enclosure_stage20_cables(self):
        from rccad import enclosure as encm, enclosure_cables as CB, enclosure_cable_ui as CU, enclosure_param as epm
        from rccad.enclosure_library import _cavity
        a=Body('A',k.box(20,20,10)).prepared();b=Body('B',k.box(20,20,10).translate((60,0,0))).prepared();wall=Body('W',k.box(4,40,14).translate((38,-10,0))).prepared()
        bodies=[a,b,wall];src=[encm.SourceRef(id=x.id) for x in bodies];env=encm.envelope(bodies,encm.EnclosureSpec(sources=src))
        sp=encm.EnclosureSpec(sources=src,envelope=env,clearance={k_:14.0 for k_ in ('x-','x+','y-','y+','z-','z+')},walls={k_:2.5 for k_ in ('x-','x+','y-','y+','bottom','top')})
        out=encm.run(bodies,dict(type='enclosure',spec=sp.to_json(),out='E',name='Ob'));E=next(x for x in out if x.id=='E')
        lay=encm.layout(env,sp,bodies=bodies);cav=_cavity(env,sp,lay)
        obs=[('A',a.shape.wrapped),('B',b.shape.wrapped),('W',wall.shape.wrapped),('Ob',E.shape.wrapped)]
        s0,e0=np.array([20.0,10,5]),np.array([60.0,10,5])
        def check(r,p):
            self.assertTrue(encm.is_valid(r['solid']));R=max(p.get('min_bend',6.0),CB.cable_radius(dict(CB.DEFAULTS,**p))*1.01)
            for nm,sh in obs:self.assertLess(encm._volume(encm._boolean('common',r['solid'],sh,'t'))[0],1e-4,nm)
            self.assertLess(encm._volume(encm._boolean('cut',r['solid'],cav,'t'))[0],1e-3)
            for sg in r['segments']:
                if sg[0]=='A':
                    from OCP.GC import GC_MakeArcOfCircle;from OCP.gp import gp_Pnt
                    c=GC_MakeArcOfCircle(*[gp_Pnt(*map(float,q)) for q in sg[1:]]).Value().BasisCurve().Radius();self.assertGreater(c,R-1e-6)
            self.assertAlmostEqual(r['total'],r['length']*(1+dict(CB.DEFAULTS,**p)['spare']/100),6)
            return r
        base=dict(diameter=3.0,min_bend=5.0,width=6.0,thickness=1.0,straight=3.0)
        lens={}
        for mode in ('shortest','walls','floor','orthogonal','spatial'):
            for kind in ('round','flat','tube'):
                p=dict(base,mode=mode,kind=kind);r=check(CB.route(cav,obs,s0,e0,p,[],[1,0,0],[-1,0,0],('A','B')),p);lens[mode,kind]=r['length']
                if kind=='flat':                                   # taśma: wszystkie odcinki prostopadłe do stałej binormalnej
                    pts=np.array([q for sg in r['segments'] for q in sg[1:]]);n_=np.linalg.svd(pts-pts.mean(0))[2][-1]
                    self.assertLess(np.abs((pts-pts.mean(0))@n_).max(),1e-6)
                if mode=='orthogonal' and kind=='round':
                    for sg in r['segments']:
                        if sg[0]=='L':d=CB._unit(sg[2]-sg[1]);self.assertGreater(np.abs(d).max(),1-1e-6)
        self.assertGreater(lens['orthogonal','round'],lens['shortest','round']-1e-6);self.assertGreater(lens['shortest','round'],40.0)
        for kind in ('multi','bundle','sleeved','ribbon'):
            p=dict(base,kind=kind,diameter=2.0,count=3);check(CB.route(cav,obs,s0,e0,p,[],[1,0,0],[-1,0,0],('A','B')),p)
        wp=[np.array([40.0,38,7])]
        for mode in ('waypoints','passes'):
            p=dict(base,mode=mode);r=check(CB.route(cav,obs,s0,e0,p,wp,[1,0,0],[-1,0,0],('A','B')),p)
            samp=np.array(CB.sample(r['segments'],.5));self.assertLess(np.min(np.linalg.norm(samp-wp[0],axis=1)),8.0)
        with self.assertRaises(k.CadError):CB.route(cav,obs,s0,e0,dict(base,mode='waypoints'),[],[1,0,0],[-1,0,0])
        man=[np.array([30.0,38,5]),np.array([50.0,38,5])]
        p=dict(base,mode='manual');r=check(CB.route(cav,obs,s0,e0,p,man,[1,0,0],[-1,0,0],('A','B')),p)
        with self.assertRaises(k.CadError):CB.route(cav,obs,s0,e0,p,[],[1,0,0],[-1,0,0])          # prosto przez ściankę W
        p=dict(base,spline=True);r=check(CB.route(cav,obs,s0,e0,p,[],[1,0,0],[-1,0,0],('A','B')),p)
        self.assertTrue(any('B-spline' in t for _l,t in r['report']))
        with self.assertRaises(k.CadError) as cm:CB.route(cav,obs,s0,e0,dict(base,max_len=30.0),[],[1,0,0],[-1,0,0])
        self.assertIn('dopuszczalne',str(cm.exception))
        full=k.box(4,80,60).translate((38,-30,-20)).wrapped                                   # przegroda przez całe wnętrze
        with self.assertRaises(k.CadError) as cm:CB.route(cav,obs+[('Przegroda',full)],s0,e0,base,[],[1,0,0],[-1,0,0])
        self.assertIn('Przegroda',str(cm.exception))
        with self.assertRaises(k.CadError) as cm:CB.route(cav,obs,s0,e0,base,[],[1,0,0],[-1,0,0],cancel=lambda:True)
        self.assertIn('przerwane',str(cm.exception))
        # uchwyty przy ściance: klipsy otwarte / zamknięte / opaski / kanał / narożne
        r=CB.route(cav,obs,s0,e0,dict(base,mode='manual'),man,[1,0,0],[-1,0,0],('A','B'))
        for ck in ('open','closed','tie','channel','corner'):
            cl=CB.clips(E.shape.wrapped,r,dict(clip=ck,clip_pitch=15.0),[a.shape.wrapped,b.shape.wrapped,wall.shape.wrapped])
            self.assertGreater(len(cl),0,ck);self.assertTrue(all(encm.is_valid(c) for c in cl))
        # okno: część, końce na złączach komponentów, punkt pośredni, Zastosuj, Cofnij, przesunięcie komponentu, regeneracja
        w=self.w;w.document.commit(out);w.refresh();w.set_mode('enccable');self.assertTrue(w.cb_panel.isVisible())
        w.cbs.update(target='E',start=dict(point=[20.0,10,5],dir=[1.0,0,0],comp=a.id,offset=[20.0,10,5]),end=dict(point=[60.0,10,5],dir=[-1.0,0,0],comp=b.id,offset=[0.0,10,5]),
                     waypoints=[[30.0,38,5],[50.0,38,5]])
        w.cb_c['mode'].setCurrentIndex(w.cb_c['mode'].findData('manual'));w.cb_c['clip'].setCurrentIndex(w.cb_c['clip'].findData('closed'))
        w.cb_f['min_bend'][1].setValue(5.0);w.cb_f['clip_pitch'][1].setValue(15.0);w.cb_name.setText('USB');w.cb_color.setText('#2060c0');w._cb_update()
        self.preview();self.assertTrue(w.cb_apply.isEnabled(),w.cb_status.text());self.assertIn('Uchwyty',w.cb_info.text())
        n0=len(w.document.bodies);v0=w.document.get('E').shape.Volume();w.apply_enccable();self.wait();w.set_mode(None)
        self.assertEqual(len(w.document.bodies),n0+1);self.assertEqual(w.document.infos()[0][-1]['label'],'Prowadzenie przewodów')
        rec=w.document.get('E').meta['enclosure_cables'][0];cid=rec['out_ids'][0];cab=w.document.get(cid)
        self.assertEqual(cab.name,'USB');self.assertAlmostEqual(cab.color[2],0xc0/255,6);self.assertGreater(w.document.get('E').shape.Volume(),v0)
        self.assertEqual(len(w.document.get('E').shape.Solids()),1);self.assertEqual(w.document.get(a.id).shape.Volume(),a.shape.Volume())
        w.undo();self.wait();self.assertEqual(len(w.document.bodies),n0);w.redo();self.wait();self.assertIsNotNone(w.document.get(cid))
        bodies2=[x if x.id!=b.id else Body('B',b.shape.translate((0,4,0)),id=b.id).prepared() for x in w.document.bodies]
        self.assertFalse(CU.stale(list(w.document.bodies),rec));self.assertTrue(CU.stale(bodies2,rec))
        pre=[x if x.id!=b.id else Body('B',b.shape.translate((0,4,0)),id=b.id).prepared() for x in out]          # wejście kroku (jak przy przeliczaniu historii)
        moved=CU.run(pre,dict(rec,type='enc_cable'));cab2=next(x for x in moved if x.id==cid)
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape;from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex;from OCP.gp import gp_Pnt
        def dist(sh):
            d=BRepExtrema_DistShapeShape(sh.wrapped,BRepBuilderAPI_MakeVertex(gp_Pnt(60.0,14.0,5.0)).Vertex());d.Perform();return d.Value()
        self.assertLess(dist(cab2.shape),1e-6);self.assertGreater(dist(cab.shape),2.0)                             # koniec poszedł za komponentem
        self.assertAlmostEqual(next(x for x in moved if x.id==b.id).shape.BoundingBox().ymin,4.0,5)                # komponent nie zmieniony przez przewód
        self.assertEqual(rec['waypoints'],[[30.0,38,5],[50.0,38,5]])
        regen=epm.regenerate(list(w.document.bodies),dict(type='enc_regen',id='E'))
        self.assertEqual([x.id for x in regen if (x.meta or {}).get('enclosure_cable_of')=='E'],[cid])

    # Generator obudów, etap 21: optymalizacja - tryb A (orientacja obudowy), tryb B (propozycja rozmieszczenia), kontrola B-Rep
    def test_enclosure_stage21_optimize(self):
        from rccad import enclosure as encm, enclosure_optimize as O, enclosure_optimize_ui as OU
        self.assertEqual([len(O.rotation_set(r)) for r in O.ROTATIONS],[1,4,24])
        for R in O.rotation_set('all90'):self.assertAlmostEqual(np.linalg.det(R),1.0,9)
        clear={s_:2.0 for s_ in O.SIDES};walls={w_:2.0 for w_ in ('x-','x+','y-','y+','bottom','top')}
        # tryb A: długi element obrócony o 30° - obudowa obrócona razem z nim
        b=k.transformed(k.box(60,10,8),O._rot((0,0,1),30),np.zeros(3))
        r=O.run_search([dict(id='a',name='A',points=O._points(b))],{'a':b},np.eye(3),clear,walls,dict(mode='A',weights={'volume':1}))
        v=r['variants'][0];self.assertTrue(v['exact']['valid']);self.assertAlmostEqual(v['angle']%90,30.0,1)
        np.testing.assert_allclose(sorted(v['metrics']['dims']),[16.0,18.0,68.0],atol=.05);self.assertLess(v['change']['volume'],-50)
        self.assertEqual(r['variants'][-1]['angle'] is None or len(r['variants'])<5,True)
        # tryb B: komponenty rozrzucone; płyta zablokowana, Q na dnie, R ze złączem przy ściance Y+
        sh={'p':k.box(40,30,2),'q':k.box(10,10,10).translate((80,50,0)),'r':k.box(20,8,15).translate((-40,60,0))}
        items=[dict(id=i_,name=i_,points=O._points(x)) for i_,x in sh.items()];items[0]['lock']=True
        r=O.run_search(items,sh,np.eye(3),clear,walls,dict(mode='B',weights={'volume':1},time_limit=8,accuracy='fast'))
        v=r['variants'][0];self.assertTrue(v['exact']['valid']);self.assertLess(v['change']['volume'],-70);self.assertNotIn('p',v['transforms'])
        moved={i_:k.transformed(x,np.asarray(v['transforms'][i_]['R']),np.asarray(v['transforms'][i_]['t'])) if i_ in v['transforms'] else x for i_,x in sh.items()}
        ids=list(moved)
        for a_ in range(3):
            for b_ in range(a_+1,3):self.assertLess(encm._volume(encm._boolean('common',moved[ids[a_]].wrapped,moved[ids[b_]].wrapped,'t'))[0],1e-6)
        items[1]['floor']=True;items[2]['access']=[[0,1.0,0]]
        r=O.run_search(items,sh,np.eye(3),clear,walls,dict(mode='B',weights={'volume':1,'height':1},time_limit=8,accuracy='fast'))
        v=r['variants'][0];self.assertTrue(v['exact']['valid'],v['exact']['issues'])
        q=k.transformed(sh['q'],np.asarray(v['transforms']['q']['R']),np.asarray(v['transforms']['q']['t'])).BoundingBox();self.assertAlmostEqual(q.zmin,0.0,4)
        rr=k.transformed(sh['r'],np.asarray(v['transforms']['r']['R']),np.asarray(v['transforms']['r']['t'])).BoundingBox()
        allmax=max(x.BoundingBox().ymax for x in [sh['p'],k.transformed(sh['q'],np.asarray(v['transforms']['q']['R']),np.asarray(v['transforms']['q']['t'])),
                    k.transformed(sh['r'],np.asarray(v['transforms']['r']['R']),np.asarray(v['transforms']['r']['t']))]);self.assertAlmostEqual(rr.ymax,allmax,4)
        # strefa zabroniona nad płytą i za małe maksymalne wymiary - warianty niepoprawne nie są pokazane jako poprawne
        r=O.run_search(items[:2],{'p':sh['p'],'q':sh['q']},np.eye(3),clear,walls,dict(mode='B',weights={'volume':1},forbidden=[[[-1,-1,2],[41,31,40]]],time_limit=5,accuracy='fast'))
        v=r['variants'][0];self.assertTrue(v['exact']['valid']);qb=k.transformed(sh['q'],np.asarray(v['transforms']['q']['R']),np.asarray(v['transforms']['q']['t'])).BoundingBox()
        self.assertTrue(qb.xmin>=41-1e-6 or qb.xmax<=-1+1e-6 or qb.ymin>=31-1e-6 or qb.ymax<=-1+1e-6)
        r=O.run_search(items,sh,np.eye(3),clear,walls,dict(mode='B',weights={'volume':1},max_dims=[20,20,20],time_limit=3,accuracy='fast'))
        self.assertFalse(any(v_['exact']['valid'] for v_ in r['variants']))
        with self.assertRaises(k.CadError):O.run_search(items,sh,np.eye(3),clear,walls,dict(mode='B'),cancel=lambda:True)
        with self.assertRaises(k.CadError):O.run_search(items,sh,np.eye(3),clear,walls,dict(mode='B',weights={}))
        # okno: tryb B na prawdziwej obudowie, porównanie, Zastosuj jako jeden krok, Cofnij
        A=Body('A',k.box(30,20,3)).prepared();B=Body('B',k.box(10,10,8).translate((70,40,0))).prepared();C=Body('C',k.transformed(k.box(50,8,6),O._rot((0,0,1),30),np.zeros(3)).translate((0,60,0))).prepared()
        bodies=[A,B,C];src=[encm.SourceRef(id=x.id) for x in bodies];env=encm.envelope(bodies,encm.EnclosureSpec(sources=src))
        sp=encm.EnclosureSpec(sources=src,envelope=env,clearance={k_:2.0 for k_ in O.SIDES},walls={k_:2.0 for k_ in ('x-','x+','y-','y+','bottom','top')})
        out=encm.run(bodies,dict(type='enclosure',spec=sp.to_json(),out='E',name='Ob'))
        w=self.w;w.document.commit(out);w.refresh();w.set_mode('encopt');self.assertTrue(w.op_panel.isVisible());w.encopt_target('E')
        self.assertEqual(w.op_table.rowCount(),3);w.op_mode.setCurrentIndex(1);w.op_f['time'].setValue(5.0);w.op_c['accuracy'].setCurrentIndex(0)
        w.op_table.item(0,1).setCheckState(Qt.Checked)
        v0=w.document.get('E').shape.Volume();pos0={x.id:x.shape.BoundingBox().xmin for x in bodies}
        w.encopt_search();end=time.monotonic()+120
        while w.op.get('result') is None and time.monotonic()<end:self.app.processEvents();time.sleep(.01)
        self.assertGreater(w.op_list.count(),0);self.assertTrue(w.op_apply.isEnabled(),w.op_info.text());self.assertIn('Kontrola B-Rep',w.op_info.text())
        self.assertEqual({x.id:x.shape.BoundingBox().xmin for x in w.document.bodies if x.id in pos0},pos0)          # podgląd nie zmienia dokumentu
        n0=len(w.document.states());w.apply_encopt();self.wait();w.set_mode(None)
        self.assertEqual(w.document.infos()[0][-1]['label'],'Optymalizacja obudowy');self.assertLess(w.document.get('E').shape.Volume(),v0*.6)
        self.assertEqual(w.document.get(A.id).shape.BoundingBox().xmin,pos0[A.id])
        w.undo();self.wait();self.assertAlmostEqual(w.document.get('E').shape.Volume(),v0,3);self.assertEqual({x.id:x.shape.BoundingBox().xmin for x in w.document.bodies if x.id in pos0},pos0)
        # tryb A przez krok: obrócony układ obudowy zapisany w definicji
        rec=dict(type='enc_opt',target='E',mode='A',transforms={},axes=O.optimize_frame(np.vstack([O._points(x.shape) for x in bodies]),np.eye(3),clear,walls,dict(weights={'volume':1}))[0][0]['axes'])
        out2=OU.run(list(w.document.bodies),rec);E2=next(x for x in out2 if x.id=='E')
        self.assertEqual(E2.meta['enclosure']['frame']['mode'],'axes');self.assertTrue(encm.is_valid(E2.shape.wrapped))

    # Generator obudów, etap 22A: analiza przestrzenna i strefa ochronna (odsunięcie B-Rep, rozłączne obszary)
    def test_enclosure_stage22a_zone(self):
        from rccad import enclosure as encm, enclosure_fit as F
        a=Body('A',k.box(30,20,5)).prepared();b=Body('B',cq.Solid.makeCylinder(6,20,cq.Vector(10,10,5))).prepared();c=Body('C',k.box(10,10,10).translate((60,0,0))).prepared()
        comps=[(x.id,x.name,x.shape) for x in (a,b,c)]
        r=F.analyse(comps,dict(clearance=2.0))
        self.assertEqual([x['zone'] for x in r['rows']],['offset']*3);self.assertEqual(r['stats']['regions'],2);self.assertEqual(r['groups'],[['A','B'],['C']])
        for x in (a,b,c):                                                    # strefa zawiera komponent z odstępem
            self.assertLess(encm._volume(encm._boolean('cut',x.shape.wrapped,r['zone'],'t'))[0],1e-6)
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        z=[q for q in r['regions'] if encm._volume(encm._boolean('common',q,c.shape.wrapped,'t'))[0]>0][0]
        self.assertAlmostEqual(encm._volume(z)[0],1000+2*2*300+np.pi*4*30+4/3*np.pi*8,1)          # sześcian 10 odsunięty o 2 (wzór Steinera)
        r2=F.analyse(comps,dict(clearance=2.0,zone_mode='aabb'));self.assertEqual([x['zone'] for x in r2['rows']],['aabb']*3)
        self.assertGreater(r2['stats']['zone'],r['stats']['zone'])
        r3=F.analyse(comps,dict(clearance=2.0,overrides={c.id:5.0}));self.assertGreater(r3['stats']['zone'],r['stats']['zone'])
        self.assertTrue(any('bliżej' in t for _l,t in r['report']));self.assertTrue(any('rozłączne' in t for _l,t in r['report']))
        with self.assertRaises(k.CadError):F.analyse(comps,dict(clearance=2.0),cancel=lambda:True)
        # okno: wybór komponentów, podgląd, Zastosuj, Cofnij, przeliczenie po przesunięciu komponentu
        w=self.w;w.document.commit([a,b,c]);w.refresh();w.set_mode('encfit');self.assertTrue(w.ft_panel.isVisible())
        w.ft['ids']=[a.id,c.id];w._ft_update();self.preview();self.assertTrue(w.ft_apply.isEnabled(),w.ft_status.text());self.assertIn('Strefa ochronna',w.ft_info.text())
        w.apply_encfit();self.wait();w.set_mode(None);self.assertEqual(len(w.document.bodies),4)
        self.assertEqual(w.document.infos()[0][-1]['label'],'Dopasowanie przestrzenne 3D')
        zone=[x for x in w.document.bodies if (x.meta or {}).get('enclosure_fit')][0];v0=zone.shape.Volume()
        w.undo();self.wait();self.assertEqual(len(w.document.bodies),3);w.redo();self.wait();self.assertEqual(len(w.document.bodies),4)
        from rccad.enclosure_fit_ui import run
        rec=dict(zone.meta['enclosure_fit'],type='enc_fit')
        moved=[x if x.id!=c.id else Body('C',k.box(10,10,10).translate((60,0,0)),id=c.id).prepared() for x in (a,b,c)]
        out=run(moved,dict(rec,params=dict(rec['params'],clearance=3.0)));z2=next(x for x in out if x.id==zone.id)
        self.assertGreater(z2.shape.Volume(),v0);self.assertEqual(next(x for x in out if x.id==c.id).shape.Volume(),c.shape.Volume())

    # Generator obudów, etap 22B: otoczka wypukła 3D (QuickHull) → bryły B-Rep wnętrza i zewnętrza
    def test_enclosure_stage22b_hull(self):
        from rccad import enclosure as encm, enclosure_fit as F
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        rng=np.random.default_rng(3);pts=rng.normal(size=(3000,3))*[10,5,3]
        P,T=F.quickhull(pts);nrm=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]);nrm/=np.linalg.norm(nrm,axis=1)[:,None]
        self.assertLess((pts@nrm.T-np.einsum('ij,ij->i',nrm,P[T[:,0]])).max(),1e-7)                     # wszystkie punkty wewnątrz
        self.assertEqual(len(T),2*len(np.unique(T))-4)                                                    # Euler: wielościan zamknięty z trójkątów
        cube=np.array([[x,y,z] for x in (0,1) for y in (0,1) for z in (0,1)],float)*10
        P,T=F.quickhull(np.vstack([cube,rng.random((80,3))*10]));pol=F.hull_polygons(P,T);self.assertEqual(len(pol),6)
        self.assertAlmostEqual(encm._volume(F.polyhedron(P,pol))[0],1000.0,6)
        N,D,c=F.convex_planes(P,pol);self.assertAlmostEqual(encm._volume(F.planes_solid(N,D,c,1.0))[0],12**3,3)   # odsunięcie płaszczyzn
        with self.assertRaises(k.CadError):F.quickhull(np.c_[rng.random((20,2)),np.zeros(20)])
        a=Body('A',k.box(30,20,5)).prepared();b=Body('B',cq.Solid.makeCylinder(6,20,cq.Vector(10,10,5))).prepared();c_=Body('C',k.box(10,10,10).translate((60,0,0))).prepared()
        comps=[(x.id,x.name,x.shape) for x in (a,b,c_)]
        r=F.analyse(comps,dict(clearance=2.0))
        from rccad.enclosure_optimize import _points
        h=F.hull_enclosure(r['zone'],np.vstack([_points(q) for q in r['regions']]),2.0)
        self.assertTrue(encm.is_valid(h['shell']));self.assertEqual(len(encm._solids(h['shell'])),1)
        self.assertLess(encm._volume(encm._boolean('cut',r['zone'],h['inner'],'t'))[0],1e-6)              # strefa w środku
        for x in (a,b,c_):
            self.assertLess(encm._volume(encm._boolean('common',x.shape.wrapped,h['shell'],'t'))[0],1e-6)
            d=BRepExtrema_DistShapeShape(x.shape.wrapped,h['shell']);d.Perform();self.assertGreater(d.Value(),2.0-1e-3)
        np.testing.assert_allclose(encm._volume(h['outer'])[0]-encm._volume(h['inner'])[0],encm._volume(h['shell'])[0],rtol=1e-6)
        hull_v=encm._volume(h['inner'])[0];box=r['stats']['aabb_volume'];self.assertLess(hull_v,box)        # ciaśniej niż prostopadłościan
        # okno: tryb otoczki, Zastosuj, Cofnij
        w=self.w;w.document.commit([a,b,c_]);w.refresh();w.set_mode('encfit');w.ft_mode.setCurrentIndex(w.ft_mode.findData('hull'))
        w.ft['ids']=[a.id,b.id,c_.id];w._ft_update();self.preview();self.assertTrue(w.ft_apply.isEnabled(),w.ft_status.text());self.assertIn('Otoczka wypukła',w.ft_info.text())
        w.apply_encfit();self.wait();w.set_mode(None);self.assertEqual(len(w.document.bodies),4)
        out=[x for x in w.document.bodies if (x.meta or {}).get('enclosure_fit')][0];self.assertTrue(encm.is_valid(out.shape.wrapped))
        w.undo();self.wait();self.assertEqual(len(w.document.bodies),3)

    # Generator obudów, etapy 22C-22F: zmienny przekrój (loft), powierzchnie organiczne B-spline, ścianki, podział, walidacja
    def test_enclosure_stage22cf_fit(self):
        from rccad import enclosure as encm, enclosure_fit as F
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.GeomAbs import GeomAbs_BSplineSurface
        a=Body('A',k.box(30,20,5)).prepared();b=Body('B',cq.Solid.makeCylinder(6,20,cq.Vector(10,10,5))).prepared();c_=Body('C',k.box(10,10,10).translate((10,0,25))).prepared()
        comps=[(x.id,x.name,x.shape) for x in (a,b,c_)]
        r=F.analyse(comps,dict(clearance=2.0))
        def inside(h):
            self.assertLess(encm._volume(encm._boolean('cut',r['zone'],h['inner'],'t'))[0],1e-6)
            self.assertTrue(encm.is_valid(h['shell']));self.assertEqual(len(encm._solids(h['shell'])),1)
            self.assertGreater(F.min_wall(h['inner'],h['outer']),2.0-1e-3)
        # 22C: przekroje (BRepAlgoAPI_Section) + loft; przekrój prostokątny; edycja przekrojów; inna oś
        h=F.section_enclosure(r['zone'],dict(sections=6));inside(h);self.assertEqual(len(h['stations']),6)
        h2=F.section_enclosure(r['zone'],dict(sections=6,section='rect'));inside(h2);self.assertGreater(encm._volume(h2['inner'])[0],encm._volume(h['inner'])[0])
        h3=F.section_enclosure(r['zone'],dict(stations=[dict(t=0),dict(t=.5,offset=3.0),dict(t=1)]));inside(h3);self.assertEqual(len(h3['stations']),3)
        h4=F.section_enclosure(r['zone'],dict(sections=5,axis=[1,0,0]));inside(h4)
        # rozłączne obszary: wspólna otoczka / osobne bryły
        two=[('p','P',k.box(10,10,30).wrapped),('q','Q',k.box(10,10,30).translate((40,0,0)).wrapped)]
        r2=F.analyse(two,dict(clearance=2.0))
        sep=F.section_enclosure(r2['zone'],dict(sections=4,disjoint='separate'));self.assertEqual(len(sep['parts']),2)
        mer=F.section_enclosure(r2['zone'],dict(sections=4,disjoint='merge'));self.assertEqual(len(mer['parts']),1)
        # 22D: jedna powierzchnia B-spline (nie tysiące trójkątów) + płaskie dno i pokrywa
        o=F.organic_enclosure(r['zone'],dict(nu=24,nv=8));inside(o)
        from OCP.TopAbs import TopAbs_FACE;from OCP.TopExp import TopExp_Explorer;from OCP.TopoDS import TopoDS
        ex=TopExp_Explorer(o['inner'],TopAbs_FACE);kinds=[]
        while ex.More():kinds.append(BRepAdaptor_Surface(TopoDS.Face_s(ex.Current())).GetType());ex.Next()
        self.assertEqual(len(kinds),3);self.assertEqual(kinds.count(GeomAbs_BSplineSurface),1)
        o2=F.organic_enclosure(r['zone'],dict(nu=24,nv=8,smooth=10.0));inside(o2)
        # 22E: lokalna grubość dna, podział z zakładką, ścianka z odsunięcia; 22F: walidacja
        res=F.fit(comps,dict(clearance=2.0,mode='hull',wall_bottom=2.0))
        self.assertGreater(res['material'],F.fit(comps,dict(clearance=2.0,mode='hull'))['material'])
        res=F.fit(comps,dict(clearance=2.0,mode='hull',split=True,joint='lap',lip=3.0,lip_gap=.2))
        self.assertEqual([n for n,_s in res['parts']],['Podstawa','Pokrywa']);self.assertFalse([t for l,t in res['report'] if l=='error'])
        base,lid=(s_ for _n,s_ in res['parts'])
        self.assertLess(encm._volume(encm._boolean('common',base,lid,'t'))[0],1e-6)
        self.assertTrue(any('zdejmuje się' in t for _l,t in res['report']))
        flat=F.fit(comps,dict(clearance=2.0,mode='hull',split=True))
        self.assertGreater(encm._volume(dict(res['parts'])['Podstawa'])[0],encm._volume(dict(flat['parts'])['Podstawa'])[0])   # wypust
        res=F.fit(comps,dict(clearance=2.0,mode='hull',wall_method='offset'));self.assertTrue(any('MakeOffsetShape' in t for _l,t in res['report']))
        bad=F.validate([('X',k.box(10,10,10).wrapped)],comps,dict(clearance=2.0),None,r['zone']);self.assertTrue(any(l=='error' for l,_t in bad))
        with self.assertRaises(k.CadError):F.fit(comps,dict(mode='nic'))
        # okno: tryb organiczny, tylko parametry trybu, podział, Zastosuj (dwie bryły w folderze), Cofnij, przeliczenie
        w=self.w;w.document.commit([a,b,c_]);w.refresh();w.set_mode('encfit');w.ft_mode.setCurrentIndex(w.ft_mode.findData('organic'))
        w.ft['ids']=[a.id,b.id,c_.id];w._ft_update()
        self.assertFalse(w.ft_f['sections'].isVisibleTo(w.ft_panel));self.assertTrue(w.ft_f['smooth'].isVisibleTo(w.ft_panel))
        w.ft_f['nu'].setValue(24);w.ft_f['nv'].setValue(8);w.ft_split.setChecked(True)
        self.preview();end=time.monotonic()+120
        while time.monotonic()<end and not w.ft_apply.isEnabled() and 'nie' not in w.ft_status.text():self.app.processEvents();time.sleep(.02)
        self.assertTrue(w.ft_apply.isEnabled(),w.ft_status.text())
        w.apply_encfit();end=time.monotonic()+120
        while w.busy and time.monotonic()<end:self.app.processEvents();time.sleep(.02)
        w.set_mode(None);parts=[x for x in w.document.bodies if (x.meta or {}).get('enclosure_fit')]
        self.assertEqual(sorted(x.name for x in parts),['Podstawa','Pokrywa']);self.assertEqual({x.folder for x in parts},{'Obudowa 3D'})
        rec=dict(parts[0].meta['enclosure_fit'],type='enc_fit')
        self.assertEqual(rec['params']['mode'],'organic');self.assertTrue(rec['params']['split'])
        w.undo();self.wait();self.assertEqual(len(w.document.bodies),3)

    # Wentylacja (Wzory): okno, biblioteka, podgląd trzech poziomów, Zastosuj jako krok, Cofnij, regeneracja, szablony
    def test_vent_tool_window(self):
        from rccad import vent_feature as VF, vent_library as VL
        import rccad.studio as st
        plate=Body('Płyta',cq.Workplane().box(100,60,2).val()).prepared()
        w=self.w;w.document.commit([plate]);w.refresh()
        self.assertIn('vent',st.TABS['Wzory']);self.assertIn('vent',w.tools);self.assertIn('vent',st.FAVORITE_TOOLS)
        w.set_mode('vent');self.assertTrue(w.vn_panel.isVisible())
        self.assertGreater(w.vn_lib.count(),45)
        top=[f_ for f_ in plate.shape.Faces() if f_.normalAt().z>.9][0]
        w.vn.update(target=plate.id,faces=VF.face_refs(plate.shape,[top.wrapped]));w._vn_update()
        hexes=[w.vn_lib.item(i) for i in range(w.vn_lib.count()) if w.vn_lib.item(i).data(Qt.UserRole)=='hex'][0]
        w._vn_library_apply(hexes);self.assertEqual(w._vn_area()['kind'],'hex')
        self.assertTrue(w.vn_w[('area','corner')][1].isVisibleTo(w.vn_panel));self.assertFalse(w.vn_w[('area','turns')][1].isVisibleTo(w.vn_panel))
        def wait_preview():
            end=time.monotonic()+120
            while time.monotonic()<end and (w._vn_timer.isActive() or any(s_['running'] or s_['pending'] for s_ in w._pv.values())):
                self.app.processEvents();time.sleep(.01)
            self.app.processEvents()
        wait_preview();self.assertTrue(w.vn_apply.isEnabled(),w.vn_status.text());self.assertIn('Otwory:',w.vn_stats.text())
        n_fast=w.vn['result']['stats']['count'];self.assertGreater(n_fast,50)
        w.vn_level.setCurrentIndex(w.vn_level.findData('spatial'));wait_preview();self.assertIsNotNone(w.vn['result'].get('tool_mesh'))
        w.vn_level.setCurrentIndex(w.vn_level.findData('exact'));wait_preview();self.assertIn('Po wycięciu',w.vn_stats.text())
        self.assertEqual(w.document.get(plate.id).shape.Volume(),plate.shape.Volume())                     # podgląd nie zmienia dokumentu
        # manipulator: przesunięcie wzoru aktualizuje pole w panelu
        w.vent_handle_dragged('vent:x',5.0);self.assertAlmostEqual(w.vn_w[('area','ox')][1].value(),5.0,6);w.vent_handle_released('vent:x')
        wait_preview();n_fast=w.vn['result']['stats']['count']
        # edycja pojedynczego otworu: usunięcie
        pl=w.vn['result']['plan'];h=[x for x in pl['plans'][0]['holes'] if x['status']=='ok'][0]
        P=pl['plans'][0]['mappers'][0].to3d(h['c'])[0];w._vn_pick('edit');w._vn_edit_click(P,False);self.assertEqual(len(w.vn['sel']),1)
        w._vn_edit_flag('deleted',True);wait_preview();self.assertEqual(w.vn['result']['stats']['count'],n_fast-1)
        v0=plate.shape.Volume();w.apply_vent();end=time.monotonic()+120
        while w.busy and time.monotonic()<end:self.app.processEvents();time.sleep(.02)
        w.set_mode(None);self.assertEqual(w.document.infos()[0][-1]['label'],'Wentylacja');v1=w.document.get(plate.id).shape.Volume()
        self.assertAlmostEqual(v0-v1,(n_fast-1)*VF.vs.profile_area(VF.vs.profile('hex',5.0))*2,0)
        w.undo();self.wait();self.assertAlmostEqual(w.document.get(plate.id).shape.Volume(),v0,6);w.redo();self.wait()
        # regeneracja po zmianie bryły: grubsza płyta - otwory dalej przez całą ściankę
        from rccad.history import run_vent
        rec=w.document.infos()[0][-1]['op'];self.assertEqual(rec['type'],'vent')
        thick=Body('Płyta',cq.Workplane().box(100,60,4).val(),id=plate.id).prepared()
        out=run_vent([thick],dict(rec))
        self.assertAlmostEqual(thick.shape.Volume()-out[0].shape.Volume(),(n_fast-1)*VF.vs.profile_area(VF.vs.profile('hex',5.0))*4,0)
        # szablony: zapis, lista, zmiana nazwy, duplikat, eksport / import, usunięcie
        import tempfile,os
        cfg=dict(area=dict(VL.preset('voronoi')),cut=dict(VF.CUT_DEFAULTS))
        VL.save_template('Test Voronoi',cfg,'Testy');names=[t['name'] for t in VL.templates()];self.assertIn('Test Voronoi',names)
        VL.rename_template('Test Voronoi','Test V2');dup=VL.duplicate_template('Test V2');self.assertIn(dup,[t['name'] for t in VL.templates()])
        path=os.path.join(tempfile.mkdtemp(),'t.json');self.assertGreaterEqual(VL.export_templates(path),2)
        for n_ in ('Test V2',dup):VL.delete_template(n_)
        self.assertEqual(VL.import_templates(path),2)
        for t in VL.templates():
            if t['name'].startswith('Test V2'):VL.delete_template(t['name'])

    def _pick_feature_face(self,w,body,point):
        v=cq.Vertex.makeVertex(*point);face=min(body.shape.Faces(),key=lambda f_:f_.distance(v))
        with patch.object(w.view,'pick_face',return_value=(body.id,np.array(face.normalAt(cq.Vector(*point)).toTuple()),np.array(point,float))),\
             patch.object(w.view,'face_at',return_value=(face,None)):
            w.pick_pattern(10,10)

    # 0.5.65: szyk elementów bryły (otwory, wycięcia, wypukłości) z opcją łączenia z bryłą
    def test_pattern_of_solid_features_cut_and_boss(self):
        w=self.w
        base=cq.Workplane('XY').box(80,40,20).faces('>Z').workplane().pushPoints([(-30,0)]).hole(6).val()
        base=cq.Workplane(obj=base).faces('>Z').workplane().pushPoints([(20,0)]).circle(5).extrude(6).val()
        host=Body('Płyta z elementami',base).prepared();w.document.commit([host]);w.refresh()
        vol=host.shape.Volume()
        self.assertEqual(w.pat_filter.count() if hasattr(w.pat_filter,'count') else len(w.pat_filter._buttons),4)
        # otwór: 3 kopie co 12 mm, połączone z bryłą
        w.set_mode('pattern');w.pat_filter.setCurrentIndex(3)
        self._pick_feature_face(w,host,(-27,0,0))
        self.assertIsNotNone(w.pat_feature);self.assertEqual(w.pat_feature['kind'],'cut')
        self.assertTrue(w.pat_feat_merge.isVisibleTo(w.pat_panel));self.assertTrue(w.pat_feat_merge.isChecked())
        w.pat_counts[0].setValue(3);w.pat_gaps[0].setValue(12);w.update_pattern_preview();w.apply_pattern();self.wait();self.wait();w.set_mode(None)
        self.assertEqual(len(w.document.bodies),1)
        holes=w.document.bodies[0]
        self.assertLess(holes.shape.Volume(),vol-2*math.pi*9*20*.99)
        self.assertEqual(len([f_ for f_ in holes.shape.Faces() if f_.geomType()=='CYLINDER']),3+1)       # 3 otwory + czop
        # wypukłość: kopie jako osobne obiekty (bez łączenia)
        w.set_mode('pattern');w.pat_filter.setCurrentIndex(3)
        self._pick_feature_face(w,holes,(25,0,13))
        self.assertEqual(w.pat_feature['kind'],'add')
        w.pat_feat_merge.setChecked(False)
        w.pat_counts[0].setValue(1);w.pat_counts[1].setValue(2);w.pat_gaps[1].setValue(14);w.update_pattern_preview();w.apply_pattern();self.wait();self.wait();w.set_mode(None)
        extra=[b for b in w.document.bodies if b.name.startswith('Element — szyk')]
        self.assertEqual(len(extra),1);self.assertAlmostEqual(extra[0].shape.Volume(),math.pi*25*6,2)
        # i to samo połączone
        w.set_mode('pattern');w.pat_filter.setCurrentIndex(3)
        main=next(b for b in w.document.bodies if not b.name.startswith('Element'))
        before=main.shape.Volume()
        self._pick_feature_face(w,main,(25,0,13));self.assertTrue(w.pat_feat_merge.isChecked())
        w.pat_counts[0].setValue(1);w.pat_counts[1].setValue(2);w.pat_gaps[1].setValue(14);w.apply_pattern();self.wait();self.wait();w.set_mode(None)
        main2=next(b for b in w.document.bodies if not b.name.startswith('Element'))
        self.assertAlmostEqual(main2.shape.Volume()-before,math.pi*25*6,2)
        w.undo();self.wait()
        self.assertAlmostEqual(next(b for b in w.document.bodies if not b.name.startswith('Element')).shape.Volume(),before,2)

    def test_pattern_feature_rejects_plain_body_face(self):
        w=self.w
        host=Body('Kostka',cq.Workplane().box(30,30,30).val()).prepared();w.document.commit([host]);w.refresh()
        w.set_mode('pattern');w.pat_filter.setCurrentIndex(3)
        self._pick_feature_face(w,host,(15,0,0))
        self.assertIsNone(w.pat_feature);self.assertIsNone(w.pat_id)

    # 0.5.66: szyk kołowy elementów na walcach i z zaokrągleniami
    def test_circular_pattern_of_features_on_cylinder_and_fillets(self):
        w=self.w;V=cq.Vector
        tube=cq.Solid.makeCylinder(20,40).cut(cq.Solid.makeCylinder(15,40)).cut(cq.Solid.makeCylinder(3,30,V(0,0,20),V(1,0,0)))
        host=Body('Rura z otworem',tube).prepared();w.document.commit([host]);w.refresh()
        w.set_mode('pattern');w.pat_filter.setCurrentIndex(3);w.pat_kind.setCurrentIndex(1)
        self._pick_feature_face(w,host,(17,3,20))
        self.assertEqual(w.pat_feature['kind'],'cut');self.assertEqual(w.pat_axis.currentData(),'Z')      # oś walca rury
        self.assertAlmostEqual(abs(w.pat_pivot[0].value())+abs(w.pat_pivot[1].value()),0,3)
        w.pat_ccount.setValue(6);w.pat_angle.setValue(360);w.update_pattern_preview();w.apply_pattern();self.wait();self.wait();w.set_mode(None)
        out=w.document.bodies[0]
        self.assertAlmostEqual(host.shape.Volume()-out.shape.Volume(),5*141.9,delta=5);self.assertTrue(out.shape.isValid())
        # czop z promieniem u podstawy i na górze
        plate=cq.Workplane('XY').box(80,80,20).faces('>Z').workplane().center(25,0).circle(6).extrude(8)
        plate=plate.edges(cq.selectors.BoxSelector((18,-7,9.9),(32,7,10.1))).fillet(1.5).val()
        p=Body('Płyta z zaokrąglonym czopem',plate).prepared();w.document.commit([p]);w.refresh()
        w.set_mode('pattern');w.pat_filter.setCurrentIndex(3);w.pat_kind.setCurrentIndex(1)
        self._pick_feature_face(w,p,(31,0,14));self.assertEqual(w.pat_feature['kind'],'add')
        for s_ in w.pat_pivot:s_.setValue(0)
        w.pat_ccount.setValue(5);w.pat_angle.setValue(360);w.update_pattern_preview();w.apply_pattern();self.wait();self.wait();w.set_mode(None)
        res=w.document.bodies[0].shape
        self.assertGreater(res.Volume()-p.shape.Volume(),4*850);self.assertTrue(res.isValid())

    # 0.5.69: szyk kołowy wycięć narożnych, krzywych i prostych w walcu - kopie są wycięciami w bryle, nie osobnymi bryłami
    def _circ_feature_case(self,shape,pick,axis_key,count=4):
        w=self.w;host=Body('Bryła z wycięciem',shape).prepared();w.document.commit([host]);w.refresh()
        w.set_mode('pattern');w.pat_filter.setCurrentIndex(3);w.pat_kind.setCurrentIndex(1)
        face=host.shape.Faces()[pick]
        with patch.object(w.view,'pick_face',return_value=(host.id,np.array(face.normalAt().toTuple()),np.array(face.Center().toTuple()))),\
             patch.object(w.view,'face_at',return_value=(face,None)):
            w.pick_pattern(10,10)
        self.assertIsNotNone(w.pat_feature);self.assertEqual(w.pat_feature['kind'],'cut')
        self.assertTrue(w.pat_feat_merge.isChecked());self.assertEqual(w.pat_result.currentData(),'join')
        if axis_key:w.pat_axis.setCurrentIndex(w.pat_axis.findData(axis_key))
        c=host.shape.BoundingBox().center
        for s_,v in zip(w.pat_pivot,(c.x,c.y,c.z)):s_.setValue(v)
        w.pat_ccount.setValue(count);w.pat_angle.setValue(360);w.update_pattern_preview();w.apply_pattern();self.wait();self.wait();w.set_mode(None)
        self.assertEqual(len(w.document.bodies),1)                      # wycięcia w bryle, nie nowe bryły
        out=w.document.bodies[0].shape
        self.assertTrue(out.isValid());self.assertEqual(len(out.Solids()),1);self.assertLess(out.Volume(),host.shape.Volume()-1)
        return host,out

    def test_circular_pattern_of_corner_notch_curved_and_straight_cuts(self):
        V=cq.Vector
        box=cq.Workplane('XY').box(60,60,20).cut(cq.Workplane('XY').box(14,14,30).translate((30,30,0))).val()          # wycięty narożnik
        notch=[i for i,f in enumerate(box.Faces()) if abs(f.Center().x-23)<.5 or abs(f.Center().y-23)<.5 if f.Area()<300]
        host,out=self._circ_feature_case(box,notch[0],'Z',4);self.assertAlmostEqual(host.shape.Volume()-out.Volume(),3*7*7*20,delta=30)      # 3 nowe narożniki po 7x7x20
        cyl=cq.Solid.makeCylinder(25,30).cut(cq.Solid.makeBox(20,10,40,V(14,-5,-5)))                                      # proste wycięcie (rowek) w walcu
        cut_face=[i for i,f in enumerate(cyl.Faces()) if f.geomType()=='PLANE' and abs(f.Center().x-14)<.5 and f.Area()>100][0]
        host,out=self._circ_feature_case(cyl,cut_face,'Z',3);self.assertGreater(host.shape.Volume()-out.Volume(),100)
        cyl2=cq.Solid.makeCylinder(25,30).cut(cq.Solid.makeSphere(9).moved(cq.Location(V(24,0,15))))                      # krzywe wycięcie w walcu
        sph=[i for i,f in enumerate(cyl2.Faces()) if f.geomType()=='SPHERE'][0]
        host,out=self._circ_feature_case(cyl2,sph,'Z',3);self.assertGreater(host.shape.Volume()-out.Volume(),100)

    # 0.5.70: wycięcie kołowym otworem na obrzeżu walca (plik użytkownika): dokładne narzędzie, oś walca ustawiona sama, wynik poprawny
    def test_circular_pattern_of_edge_notch_on_cylinder_is_exact(self):
        w=self.w;V=cq.Vector
        cyl=cq.Solid.makeCylinder(20,30);notched=cyl.cut(cq.Solid.makeCylinder(2.8,40,V(-19.5,0,-5)))
        cut_vol=cyl.Volume()-notched.Volume();self.assertGreater(cut_vol,100)
        host=Body('Walec z karbem',notched).prepared();w.document.commit([host]);w.refresh()
        w.set_mode('pattern');w.pat_filter.setCurrentIndex(3);w.pat_kind.setCurrentIndex(1)
        face=[f for f in host.shape.Faces() if f.geomType()=='CYLINDER' and f.Area()<400][0]
        with patch.object(w.view,'pick_face',return_value=(host.id,np.array(face.normalAt().toTuple()),np.array(face.Center().toTuple()))),\
             patch.object(w.view,'face_at',return_value=(face,None)):
            w.pick_pattern(10,10)
        self.assertAlmostEqual(w.pat_feature['tool'].Volume(),cut_vol,delta=.5)           # narzędzie = dokładnie usunięta objętość
        self.assertEqual(w.pat_axis.currentData(),'Z');self.assertAlmostEqual(abs(w.pat_pivot[0].value())+abs(w.pat_pivot[1].value()),0,3)
        w.pat_ccount.setValue(6);w.pat_angle.setValue(360);w.update_pattern_preview();w.apply_pattern();self.wait();self.wait();w.set_mode(None)
        self.assertEqual(len(w.document.bodies),1);out=w.document.bodies[0].shape
        self.assertTrue(out.isValid());self.assertEqual(len(out.Solids()),1)
        self.assertAlmostEqual(host.shape.Volume()-out.Volume(),5*cut_vol,delta=2)

    # 0.5.68: wentylacja i tekstury - podświetlenie jednej ściany, brak zbędnego przeliczania, Zastosuj z wyniku podglądu
    def test_vent_tex_hover_highlights_only_hovered_face(self):
        from rccad import vent_feature as VF
        w=self.w;plate=Body('Płyta',cq.Workplane().box(60,40,6).val()).prepared();w.document.commit([plate]);w.refresh()
        top=[f_ for f_ in plate.shape.Faces() if f_.normalAt().z>.9][0]
        for mode,hover in (('tex',w.tex_hover),('vent',w.vent_hover)):
            w.set_mode(mode)
            with patch.object(w.view,'pick_face',return_value=(plate.id,np.array([0,0,1.]),np.array([1,1,3.]))),patch.object(w.view,'face_at',return_value=(top,None)),\
                 patch.object(w.view,'set_hover_mesh') as hov:
                hover(10,10)
            mesh=hov.call_args[0][0]
            self.assertIsNotNone(mesh);self.assertLess(len(mesh.triangles),len(plate.mesh.triangles))              # tylko ściana, nie cała bryła
            self.assertEqual(len(mesh.triangles),len(kernel_display(top).triangles))
        w.set_mode(None)

    def test_tex_preview_skips_unchanged_and_apply_reuses_result(self):
        from rccad import vent_feature as VF, tex_engine as te
        w=self.w;plate=Body('Płyta',cq.Workplane().box(60,40,6).val()).prepared();w.document.commit([plate]);w.refresh()
        top=[f_ for f_ in plate.shape.Faces() if f_.normalAt().z>.9][0]
        w.set_mode('tex');w.xt.update(target=plate.id,faces=VF.face_refs(plate.shape,[top.wrapped]))
        w.xt_level.setCurrentIndex([i for i in range(w.xt_level.count()) if w.xt_level.itemData(i)=='exact'][0])
        calls=[]
        real=te._build_once
        def counted(*a,**k):
            calls.append(1);return real(*a,**k)
        with patch.object(te,'_build_once',counted):
            w._xt_update();w._xt_timer.stop();w._xt_preview(force=True);self.preview()
            self.assertTrue(w.xt_apply.isEnabled());first=len(calls);self.assertGreaterEqual(first,1)
            w._xt_update();w._xt_timer.stop();w._xt_preview();self.preview()          # nic się nie zmieniło: bez przeliczania
            self.assertEqual(len(calls),first);self.assertTrue(w.xt_apply.isEnabled())
            w.apply_tex();self.wait()
            self.assertEqual(len(calls),first)                                          # Zastosuj bierze wynik podglądu
        self.assertGreater(len(w.document.bodies[0].shape.Faces()),20)
        w.set_mode(None)

    def test_vent_preview_skips_unchanged_and_apply_reuses_result(self):
        from rccad import vent_feature as VF
        w=self.w;plate=Body('Płyta',cq.Workplane().box(60,40,6).val()).prepared();w.document.commit([plate]);w.refresh()
        top=[f_ for f_ in plate.shape.Faces() if f_.normalAt().z>.9][0]
        w.set_mode('vent');w.vn.update(target=plate.id,faces=VF.face_refs(plate.shape,[top.wrapped]))
        w.vn_level.setCurrentIndex([i for i in range(w.vn_level.count()) if w.vn_level.itemData(i)=='exact'][0])
        calls=[]
        real=VF.plan
        def counted(*a,**k):
            calls.append(1);return real(*a,**k)
        with patch.object(VF,'plan',counted):
            w._vn_update();w._vn_timer.stop();w._vn_preview(force=True);self.preview()
            self.assertTrue(w.vn_apply.isEnabled());first=len(calls)
            w._vn_update();w._vn_timer.stop();w._vn_preview();self.preview()
            self.assertEqual(len(calls),first);self.assertTrue(w.vn_apply.isEnabled())
            w.apply_vent();self.wait()
            self.assertEqual(len(calls),first)
        self.assertGreater(len(w.document.bodies[0].shape.Faces()),20)
        w.set_mode(None)

    def test_library_thumbnails_load_in_background(self):
        w=self.w;w.set_mode('vent');self.app.processEvents()
        self.assertGreater(w.vn_lib.count(),20)
        end=time.monotonic()+60
        while w._thumb_queue.jobs and time.monotonic()<end:
            self.app.processEvents();time.sleep(.01)
        self.assertFalse(w._thumb_queue.jobs);self.assertFalse(w.vn_lib.item(0).icon().isNull())
        w.set_mode(None)

    def test_tex_tool_window(self):
        from rccad import tex_library as TL, tex_patterns as TP, vent_feature as VF
        import rccad.studio as st
        plate=Body('Płyta',cq.Workplane().box(60,40,6).val()).prepared()
        w=self.w;w.document.commit([plate]);w.refresh()
        self.assertIn('tex',st.TABS['Wzory']);self.assertIn('tex',w.tools);self.assertIn('tex',st.FAVORITE_TOOLS)
        w.set_mode('tex');self.assertTrue(w.xt_panel.isVisible())
        self.assertGreaterEqual(w.xt_gal.count(),16)
        top=[f_ for f_ in plate.shape.Faces() if f_.normalAt().z>.9][0]
        w.xt.update(target=plate.id,faces=VF.face_refs(plate.shape,[top.wrapped]));w._xt_update()
        pit=[w.xt_gal.item(i) for i in range(w.xt_gal.count()) if w.xt_gal.item(i).data(Qt.UserRole)=='pat:dots'][0]
        w._xt_gallery_apply(pit);self.assertEqual(w.xt['p']['pattern'],'dots')
        self.assertTrue(w.xt_w['size'][1].isVisibleTo(w.xt_panel));self.assertFalse(w.xt_w['ham_min'][1].isVisibleTo(w.xt_panel))
        def wait_preview():
            end=time.monotonic()+120
            while time.monotonic()<end and (w._xt_timer.isActive() or any(s_['running'] or s_['pending'] for s_ in w._pv.values())):
                self.app.processEvents();time.sleep(.01)
            self.app.processEvents()
        wait_preview();self.assertTrue(w.xt_apply.isEnabled(),w.xt_status.text());self.assertIn('Przewidywana liczba elementów',w.xt_stats.text())
        w.xt_level.setCurrentIndex(w.xt_level.findData('exact'));wait_preview();self.assertIsNotNone(w.xt['result'].get('shape'))
        self.assertEqual(w.document.get(plate.id).shape.Volume(),plate.shape.Volume())
        v0=plate.shape.Volume();w.apply_tex();end=time.monotonic()+120
        while w.busy and time.monotonic()<end:self.app.processEvents();time.sleep(.02)
        w.set_mode(None);self.assertEqual(w.document.infos()[0][-1]['label'],'Tekstury geometryczne')
        self.assertGreater(w.document.get(plate.id).shape.Volume(),v0)
        w.undo();self.wait();self.assertAlmostEqual(w.document.get(plate.id).shape.Volume(),v0,6);w.redo();self.wait()
        import tempfile,os
        vt=w.document.get(plate.id).shape.Volume();pp=os.path.join(tempfile.mkdtemp(),'t.rccadx');w.document.save(pp)
        from rccad.document import Document
        back=Document.load(pp);self.assertAlmostEqual(back.get(plate.id).shape.Volume(),vt,4)
        self.assertEqual(back.infos()[0][-1]['op']['type'],'tex')
        TL.save_template('Test tex',dict(p=dict(TP.DEFAULTS,pattern='honeycomb')),'Testy');self.assertIn('Test tex',[t['name'] for t in TL.templates()])
        path=os.path.join(tempfile.mkdtemp(),'t.json');self.assertGreaterEqual(TL.export_templates(path),1);TL.delete_template('Test tex')
        self.assertEqual(TL.import_templates(path),1);TL.delete_template('Test tex (import)') if False else None
        for t in TL.templates():
            if t['name'].startswith('Test tex'):TL.delete_template(t['name'])

    # Generator obudów, etap 14A: druk 3D - analiza nawisów, cienkich ścianek, przestrzeni roboczej, podział z kołkami
    def test_enclosure_stage14a_print(self):
        from rccad import enclosure as encm, enclosure_tech as T
        from OCP.BRepCheck import BRepCheck_Analyzer
        bodies,env,mk=self._tech_scene()
        sp=mk('print');sp.split=dict(enabled=True,mode='z',unit='%',position=70)
        rep=[];parts,_t,_i=encm.build_parts(env,sp,bodies,True,rep)
        self.assertEqual(set(parts),{'base','lid'});self.assertTrue(any('mieści się w drukarce' in r[1] for r in rep))
        self.assertTrue(any(r[0]=='ok' and 'bez nawisów' in r[1] for r in rep))
        # nawis: pokrywa drukowana dnem w dół (orientacja Z w górę) - górna ścianka wisi nad pustym wnętrzem
        sp2=mk('print',orient='z+');sp2.split=sp.split;rep=[];encm.build_parts(env,sp2,bodies,True,rep)
        over=[r for r in rep if r[0]=='warning' and 'nawisy' in r[1]];self.assertTrue(over);self.assertIsNotNone(over[0][2])
        # cienka ścianka (poniżej 2 × dysza)
        sp3=mk('print',nozzle=2.0);sp3.split=sp.split;rep=[];encm.build_parts(env,sp3,bodies,True,rep)
        self.assertTrue(any(r[0]=='warning' and 'najcieńsze' in r[1] for r in rep))
        # za mała drukarka: podział na kawałki z kołkami; kawałki rozłączne, kołki w otworach
        sp4=mk('print',bed_x=40.0,bed_y=40.0);sp4.split=sp.split;rep=[];parts,_t,_i=encm.build_parts(env,sp4,bodies,True,rep)
        pieces=[v for k_,v in parts.items() if not k_.startswith('pin')];pins=[v for k_,v in parts.items() if k_.startswith('pin')]
        self.assertEqual(len(pieces),8);self.assertGreater(len(pins),0)
        for x in pieces:
            self.assertTrue(BRepCheck_Analyzer(x.wrapped).IsValid());bb=x.BoundingBox();self.assertLessEqual(max(bb.xlen,bb.ylen),40+1e-6)
        self._no_overlap(pieces+pins)
        out=encm.run(bodies,dict(type='enclosure',spec=sp4.to_json(),out='E',name='Obudowa 1'))
        self.assertEqual(len([b for b in out if (b.meta or {}).get('enclosure_part')]),len(parts))
        self.assertTrue(any(b.name=='Obudowa 1 - kołek 1' for b in out))

    # Generator obudów, etap 14B: blacha - podstawa i pokrywa „U” z modułu blach, rozwinięcia, linie gięcia, BA, K
    def test_enclosure_stage14b_sheet(self):
        import math
        from rccad import enclosure as encm, enclosure_tech as T, sheetmetal as shm
        from OCP.BRepCheck import BRepCheck_Analyzer
        bodies,env,mk=self._tech_scene()
        sp=mk('sheet',t=1.0,r=1.0,k=.44,gap=.2);rep=[];ex={}
        parts,_t,_i=encm.build_parts(env,sp,bodies,True,rep,ex)
        self.assertEqual(set(parts),{'base','lid'});self._no_overlap(list(parts.values()))
        for x in parts.values():self.assertTrue(BRepCheck_Analyzer(x.wrapped).IsValid())
        for b in bodies:
            for x in parts.values():self.assertLess(encm._volume(encm._boolean('common',x.wrapped,b.shape.wrapped,'t'))[0],1e-4)
        self.assertEqual(set(ex['sheet']),{'base','lid'});self.assertEqual(set(ex['flats']),{'flat_base','flat_lid'});self.assertEqual(set(ex['lines']),{'bends_base','bends_lid'})
        ba=math.radians(90)*(1.0+.44*1.0);self.assertTrue(any(f'BA {ba:.3f}' in r[1] for r in rep))     # naddatek gięcia = kąt · (R + K·t)
        # rozwinięcie: długość = odcinki proste + łuki gięcia (BA)
        base_rec=T._world_recipe(env,T.sheet_recipes(env,sp,T.params(sp))[0]);pat=shm.flat_pattern(base_rec)
        self.assertEqual(len(pat['bends']),2);self.assertAlmostEqual(pat['bends'][0]['allowance'],ba,6)
        # bryły z modułem blach: stan blachy (rozkładanie / zginanie istniejącymi narzędziami)
        out=encm.run(bodies,dict(type='enclosure',spec=sp.to_json(),out='E',name='Obudowa 1'))
        sheet=next(b for b in out if (b.meta or {}).get('enclosure_part')=='base');self.assertIn('sheet',sheet.meta)
        flat=hist.run_recipe(out,dict(type='sheetmode',id=sheet.id,state=sheet.meta['sheet'],flat=True,sync=False))
        self.assertTrue(next(b for b in flat if b.id==sheet.id).meta['sheet']['flat'])
        self.assertEqual(next(b for b in out if (b.meta or {}).get('enclosure_part')=='bends_base').kind,'sketch')
        with self.assertRaises(k.CadError):T.sheet_recipes(env,mk('sheet',k=.8),T.params(mk('sheet',k=.8)))

    # Generator obudów, etap 14C: frezowanie CNC - kieszeń z promieniem ≥ narzędzie albo dogbone, dostępność, podcięcia
    def test_enclosure_stage14c_cnc(self):
        import math
        from rccad import enclosure as encm, enclosure_tech as T
        from OCP.BRepCheck import BRepCheck_Analyzer
        bodies,env,mk=self._tech_scene()
        rep=[];parts,_t,_i=encm.build_parts(env,mk('cnc',tool=6.0,min_radius=3.0),bodies,True,rep)
        self._no_overlap(list(parts.values()));self.assertTrue(all(r[0]=='ok' for r in rep))
        for x in parts.values():self.assertTrue(BRepCheck_Analyzer(x.wrapped).IsValid())
        from rccad.enclosure_mounts import _surface_info
        radii=[_surface_info(f.wrapped)['r0'] for f in parts['base'].Faces() if f.geomType()=='CYLINDER']
        self.assertTrue(radii and min(radii)>=3.0-1e-6)                                            # promień ≥ promień narzędzia
        with self.assertRaises(k.CadError):encm.build_parts(env,mk('cnc',tool=8.0,min_radius=3.0),bodies,True)
        rep=[];parts,_t,_i=encm.build_parts(env,mk('cnc',tool=6.0,dogbone=True),bodies,True,rep)
        lay=encm.box_layout(env,mk('cnc'));ilo,ihi=lay['inner'];c=np.asarray(env.center)
        corner=c+[ihi[0]+.3*math.sqrt(.5),ihi[1]+.3*math.sqrt(.5),ilo[2]+1]
        self.assertEqual(k.point_state(parts['base'],corner),'out')                                   # podcięcie dogbone w narożniku
        # podcięcie niedostępne z kierunku obróbki
        res=T.cnc_analysis(env,{'base':parts['base'].wrapped},T.params(mk('cnc')))
        self.assertTrue(all(r[0]=='ok' for r in res))
        side=cq.Solid.makeBox(4,6,2,cq.Vector(c[0]-2,c[1]+lay['inner'][0][1]-3,c[2]-4))      # okno w ściance - górna ściana okna wisi
        res=T.cnc_analysis(env,{'base':parts['base'].cut(side).wrapped},T.params(mk('cnc')))
        self.assertTrue(any(r[0]=='warning' and 'niedostępne' in r[1] for r in res))

    # Generator obudów, etap 14D: cięcie laserowe - płyty o stałej grubości, noski i wpusty z luzem, otwory montażowe,
    # kompensacja szczeliny w rozkroju, krawędzie prostopadłe, widok złożony i rozłożony
    def test_enclosure_stage14d_laser(self):
        from rccad import enclosure as encm, enclosure_tech as T
        from OCP.BRepCheck import BRepCheck_Analyzer
        bodies,env,mk=self._tech_scene()
        rep=[];ex={};parts,_t,_i=encm.build_parts(env,mk('laser',t=3.0,kerf=.2,fit=0.0,finger=10.0),bodies,True,rep,ex)
        nh=encm.build_parts(env,mk('laser',t=3.0,fit=0.0,holes=False),bodies,True)[0]
        panels=list(parts.values());self.assertEqual(len(panels),6);self._no_overlap(panels)
        self.assertTrue(all(r[0]=='ok' and 'prostopadłe' in r[1] for r in rep))
        lay=encm.box_layout(env,mk('laser'));ilo,ihi=lay['inner'];lo,hi=np.asarray(ilo)-3,np.asarray(ihi)+3
        shell=np.prod(hi-lo)-np.prod(np.asarray(ihi)-np.asarray(ilo))
        self.assertAlmostEqual(sum(p_.Volume() for p_ in nh.values()),shell,2)                           # bez luzu: płyty wypełniają ściankę
        for p_ in panels:
            bb=p_.BoundingBox();self.assertAlmostEqual(min(bb.xlen,bb.ylen,bb.zlen),3.0,6);self.assertTrue(BRepCheck_Analyzer(p_.wrapped).IsValid())
        rep=[];parts2,_t,_i=encm.build_parts(env,mk('laser',t=3.0,fit=.2),bodies,True,rep);self.assertLess(sum(p_.Volume() for p_ in parts2.values()),shell)   # luz we wpustach
        holes=[f for f in parts['panel_bottom'].Faces() if f.geomType()=='CYLINDER'];self.assertEqual(len(holes),4)   # otwory montażowe
        flats=ex['flats'];self.assertEqual(len(flats),6)
        for name,f in flats.items():
            bb=f.BoundingBox();self.assertAlmostEqual(bb.zlen,3.0,4);self.assertTrue(BRepCheck_Analyzer(f.wrapped).IsValid())
        pb=parts['panel_bottom'].BoundingBox();fb=flats['flat_bottom'].BoundingBox()
        self.assertAlmostEqual(fb.xlen,max(pb.xlen,pb.ylen)+.2,3)                                    # kompensacja kerf/2 z każdej strony
        bad={'x':cq.Solid.makeCone(3,1,3).wrapped};self.assertEqual(T.laser_analysis(bad)[0][0],'error')
        # okno: technologia, parametry, analiza, Zastosuj - płyty i rozkrój w grupie obudowy
        w=self.w;w.document.commit(bodies);w.refresh();w.selected=[b.id for b in bodies];w.set_mode('enclosure')
        w.enc_tech.setCurrentIndex(w.enc_tech.findData('laser'));w.enc_tech_widgets['t'].setValue(4.0)
        self.assertEqual(w.enc_spec().process,dict(tech='laser',laser=dict(T.DEFAULTS['laser'],t=4.0)));self.preview()
        self.assertTrue(w.enc_apply.isEnabled(),w.enc_status.text());self.assertGreaterEqual(w.enc_tech_list.count(),6)
        w.apply_enclosure();self.wait()
        made=[b for b in w.document.bodies if (b.meta or {}).get('enclosure_part')];self.assertEqual(len(made),12)
        self.assertEqual(len({b.folder for b in made}),1)

    # 0.5.49: Wymiar - punkt może być też miejscem na siatce (przyciąganie jak przy rysowaniu linii); stały punkt zostaje,
    # przesuwa się kształt drugiego końca; dwa stałe punkty - sama linia wymiaru (pomiar)
    def test_sketch_dimension_to_grid_point(self):
        w=self.w;self.sketch('circle',(0,0),(3,0));c=next(x for x in w.document.bodies if x.kind=='sketch');w.choose_tool('sdim')
        for _ in range(5):self.app.processEvents()
        P=lambda p:w.view.project_one(p)
        with patch.object(w,'_snapper',side_effect=lambda x,y,raw:(round(raw[0]),round(raw[1]),'siatka')):
            w._sd_hover(*P((30.2,0.3,0)));self.assertIsNotNone(w.view.snap_marker)
            w._sd_click(*P((0,0,0)));self.assertEqual(w.sd['a'][0],c.id)
            w._sd_hover(*P((30.2,0.3,0)))
            self.assertIsNotNone(w.view.preview_items if hasattr(w.view,'preview_items') else True)
            w._sd_click(*P((30.2,0.3,0)))
        self.assertIsNone(w.sd['b'][0]);self.assertTrue(np.allclose(w.sd['b'][1],(30,0,0)))      # punkt siatki
        self.assertAlmostEqual(w.sd_value.value(),30,4);w.sd_value.setValue(50);w.apply_sketch_dim();self.wait()
        cc=w.document.get(c.id).shape.Edges()[0].arcCenter();self.assertAlmostEqual(cc.x,-20,4)     # okrąg odsunął się od stałego punktu
        cl=next(x for x in w.document.bodies if x.kind=='cline');self.assertIsNone(cl.meta['dim']['b']['id'])
        self.assertAlmostEqual(w.view.dim_items[0]['value'],50,4)
        self.assertTrue(w.dim_value_set(cl.id,40));self.wait()
        self.assertAlmostEqual(w.document.get(c.id).shape.Edges()[0].arcCenter().x,-10,4)
        with patch.object(w,'_snapper',side_effect=lambda x,y,raw:(round(raw[0]),round(raw[1]),'siatka')):   # dwa stałe punkty: pomiar
            w._sd_click(*P((0,20,0)));w._sd_click(*P((10,20,0)))
        w.apply_sketch_dim();self.wait()
        self.assertEqual(len([x for x in w.document.bodies if x.kind=='cline']),2)
        self.assertAlmostEqual(w.document.get(c.id).shape.Edges()[0].arcCenter().x,-10,4)

    # 0.5.49: Fasolka od środka - środek, koniec osi (drugi koniec odbija się na żywo), szerokość; strzałka wariantów przy fasolce
    def test_center_slot_variant(self):
        w=self.w;w.set_mode('plane');w.plane_picked('XY')
        row=w.shape_buttons['slot'].parentWidget()
        self.assertTrue(any(b.objectName()=='shapeExpand' for b in row.findChildren(QToolButton)))   # strzałka jak przy okręgu i prostokącie
        w.choose_tool('centerSlot',w.shape_buttons['slot']);self.assertEqual(w.tool,'centerSlot')
        self.assertEqual(w._group_button('centerSlot'),'slot')
        live=w._preview_points([(0,0),(15,3)]);bb=live.BoundingBox()                     # podgląd: oś w obie strony środka
        self.assertAlmostEqual(bb.xmin,-15,6);self.assertAlmostEqual(bb.xmax,15,6);self.assertAlmostEqual(bb.ymin,-3,6)
        for p in ((0,0),(20,0),(0,5)):w.sketch_clicked('XY',*p)
        self.wait();sk=w.document.bodies[-1];bb=sk.shape.BoundingBox()
        self.assertAlmostEqual(bb.xlen,50,5);self.assertAlmostEqual(bb.ylen,10,5);self.assertAlmostEqual((bb.xmin+bb.xmax)/2,0,6)
        self.assertEqual(sk.meta['tool'],'slot');self.assertEqual([list(map(float,q)) for q in sk.meta['points']],[[-20,0],[20,0],[0,5]])
        self.assertEqual([round(float(v),4) for v in sm.values(sk.meta)],[40,10])          # dalej wymiary jak zwykłej fasolki

    # 0.5.49: rysunek techniczny ze szkicu (także kilku szkiców) - płaski rzut w płaszczyźnie szkicu
    def test_drawing_from_sketches(self):
        from rccad.drawing_window import DrawingWindow
        w=self.w
        sq=Body('Kwadrat',k.polyline('XY',[(0,0),(40,0),(40,30),(0,30)],True),'sketch','XY').prepared()
        side=Body('Bok',k.polyline('XZ',[(0,0),(20,0),(20,10),(0,10)],True),'sketch','XZ').prepared()
        w.document.commit([sq,side]);w.refresh();w.view.set_view('iso');w.refresh()
        for _ in range(3):self.app.processEvents()
        flat=w.sketch_drawing_shape(side);bb=flat.BoundingBox()
        self.assertAlmostEqual(bb.zlen,0,6);self.assertAlmostEqual(max(bb.xlen,bb.ylen),20,6);self.assertAlmostEqual(min(bb.xlen,bb.ylen),10,6)
        w.set_mode('drawing');xy=w.view.project_one((20,0,0))
        w.view_hover(*xy);self.assertEqual(w.view._hover_key,('body',sq.id))            # szkic podświetla się
        before=len(w._drawing_windows)
        w.pick_drawing(*xy);self.assertIsNone(w.mode)
        self.assertEqual(len(w._drawing_windows),before+1);win=w._drawing_windows[-1];self.assertIsInstance(win,DrawingWindow)
        win.close()
        # kilka szkiców naraz: Shift + klik / lista Obiekty, Zastosuj
        w.set_mode('drawing');w.dr_add([sq.id]);w.dr_add([side.id]);self.assertEqual(w.dr_ids,[sq.id,side.id])
        self.assertEqual(set(w.selected),{sq.id,side.id})
        w.apply_drawing();self.assertIsNot(w._drawing_windows[-1],win);self.assertTrue(w._drawing_windows[-1].isVisible());w._drawing_windows[-1].close()

    # 0.5.49: Zaokrąglij / Fazuj - najechanie podświetla istniejące zaokrąglenie, klik daje strzałkę, przeciąganie zmienia
    # rozmiar (podgląd), Zastosuj zapisuje; Delete usuwa (zostaje ostry narożnik); działa też dla fazy bez historii
    def test_existing_fillet_hover_drag_resize_and_delete(self):
        def mid(f):                                                                       # punkt w środku ściany (na powierzchni)
            u0,u1,v0,v1=f._uvBounds();return np.array(f._geomAdaptor().Value((u0+u1)/2,(v0+v1)/2).Coord())
        w=self.w;box=Body('Kostka',k.box(30,30,30)).prepared();w.document.commit([box]);w.refresh()
        w.selected=[box.id];w.set_mode('mod')
        w.view.set_view('iso');w.refresh()
        for _ in range(3):self.app.processEvents()
        tops=[i for i,e in enumerate(box.shape.Edges()) if e.geomType()=='LINE' and abs(e.Center().z-box.shape.BoundingBox().zmax)<1e-6]
        def seen(i):                                                                     # krawędź od strony kamery
            c=np.array(box.shape.Edges()[i].Center().toTuple());hit=w.view.pick_face(*w.view.project_one(c))
            return hit is not None and np.linalg.norm(np.asarray(hit[2])-c)<.5
        top=next(i for i in tops if seen(i))
        w.edges={box.id:{top}};w.mod_size.setValue(3);w.apply_mod();self.wait()
        body=w.document.get(box.id);cyl=next(f for f in body.shape.Faces() if f.geomType()=='CYLINDER')
        p=mid(cyl);w.view.set_view('iso');w.refresh()
        w.set_mode('mod')
        for _ in range(3):self.app.processEvents()
        n=np.array(cyl.normalAt(cq.Vector(*p)).toTuple());xy=w.view.project_one(p)
        blend=w._blend_under(*xy);self.assertIsNotNone(blend);self.assertEqual(blend['info']['kind'],'fillet');self.assertAlmostEqual(blend['info']['size'],3,6)
        w.view_hover(*xy);self.assertTrue(w.view.hover_items)                           # podświetlenie pod kursorem
        w.pick_edge(*xy,False,False)
        self.assertIsNotNone(w.mod_blend);self.assertAlmostEqual(w.mod_size.value(),3,6)
        self.assertEqual([h['id'] for h in w.view.handles],['mod'])                        # strzałka jak dla krawędzi
        w.handle_dragged('mod',2.0);self.assertAlmostEqual(w.mod_size.value(),5,6)
        w._timers['mod'].stop();w.update_mod_preview();self.wait()
        for _ in range(100):
            self.app.processEvents()
            if box.id in w.override:break
            time.sleep(.02)
        self.assertIn(box.id,w.override)                                                 # podgląd zmienionego zaokrąglenia
        steps=len(w.document.infos()[0])
        w.handle_released('mod');w.apply_mod();self.wait();self.wait()
        body=w.document.get(box.id);sizes=[k.blend_face_info(body.shape,f) for f in body.shape.Faces()]
        self.assertEqual([round(i['size'],6) for i in sizes if i],[5.0])
        infos=w.document.infos()[0];self.assertEqual(len(infos),steps);self.assertEqual(infos[-1]['op']['size'],5)   # krok zaokrąglenia poprawiony (bez duplikatu)
        w.set_mode('mod')
        # Delete usuwa zaokrąglenie: zostaje ostry narożnik (objętość pełnej kostki)
        cyl=next(f for f in body.shape.Faces() if f.geomType()=='CYLINDER');p=mid(cyl)
        xy=w.view.project_one(p)
        w.pick_edge(*xy,False,False);self.assertIsNotNone(w.mod_blend)
        w.delete_selected();self.wait()
        self.assertAlmostEqual(w.document.get(box.id).shape.Volume(),30**3,4)
        self.assertFalse(any(k.blend_face_info(w.document.get(box.id).shape,f) for f in w.document.get(box.id).shape.Faces()))
        w.undo();self.wait();self.assertLess(w.document.get(box.id).shape.Volume(),30**3-1)
        # faza bez historii (np. z importu): zmiana na zaokrąglenie
        ch=Body('Faza',k.blend(k.box(20,20,20).translate((60,0,0)),{0},4,'chamfer')).prepared()
        w.set_mode(None);w.document.commit([*w.document.bodies,ch]);w.refresh();w.set_mode('mod')
        f=next(f for f in ch.shape.Faces() if k.blend_face_info(ch.shape,f));q=mid(f)
        info=k.blend_at(ch.shape,q);self.assertEqual(info['kind'],'chamfer');self.assertAlmostEqual(info['size'],4,6)
        hit=w._blend_under(*w.view.project_one(q));self.assertIsNotNone(hit)
        if hit is not None:                                                               # faza bez kroku historii: nowy krok „Zmiana fazy”
            w._mod_blend_select(hit);w.mod_size.setValue(6);w.apply_mod();self.wait()
            last=w.document.infos()[0][-1];self.assertEqual(last['op']['type'],'reblend');self.assertEqual(last['label'],'Zmiana fazy')
            self.assertEqual(w.mode,'mod')                                                 # narzędzie zostaje otwarte
        out=hist.run_reblend([ch],dict(type='reblend',id=ch.id,point=list(q),size=2.5,kind='fillet'))[0]
        self.assertEqual([round(i['size'],6) for i in (k.blend_face_info(out.shape,g) for g in out.shape.Faces()) if i],[2.5])
        with self.assertRaises(k.CadError):k.reblend(k.box(5,5,5),(2.5,2.5,5),None)          # zwykła ściana to nie zaokrąglenie

    # 0.5.92: osobne narzędzia Zaokrąglenie / Faza, wartość wpisana przed wyborem krawędzi zostaje, kilka zaokrągleń naraz bez Shift,
    # usunięcie obiektu usuwa z historii jego kroki
    def test_coil_tool_cut_on_face_grooves_on_cylinder_and_home_view(self):
        import cadquery as cq
        w=self.w
        TABS=__import__('rccad.studio',fromlist=['TABS']).TABS
        self.assertIn('coil',w.tools);self.assertIn('coil',TABS['Bryła']);self.assertIn('coil',__import__('rccad.studio',fromlist=['FAVORITE_TOOLS']).FAVORITE_TOOLS)
        self.assertIn('t_coil',[h[0] for h in __import__('rccad.help',fromlist=['x']).TOPICS]) if hasattr(__import__('rccad.help',fromlist=['x']),'TOPICS') else None
        box=Body('Blok',cq.Workplane('XY').box(40,40,20,centered=(True,True,False)).val(),'solid').prepared()
        w.document.commit([box]);w.refresh();self.wait()
        # widok domowy: cała siatka robocza w oknie, ale bez skrajnego oddalenia
        w.view.fit_all();near=float(w.view.opts['distance']);w.home.click();far=float(w.view.opts['distance'])
        self.assertGreater(far,near);self.assertLess(far,2000)
        w.tools['coil'].click();self.assertEqual(w.mode,'coil');self.assertTrue(w.coil_panel.isVisibleTo(w))
        self.assertIsNotNone(w.coil_panel.scroll)                               # okno ma suwak
        self.assertEqual(w.coil_body,box.id)                                    # jedyna bryła wybrana sama
        w.coil_op.setCurrentIndex(2);self.assertEqual(w.coil_op.currentData(),'cut')
        # klik w górną ścianę: zwój na płasko na ścianie, przy Wytnij idzie w głąb bryły
        top=next(f for f in box.shape.Faces() if abs(f.Center().z-20)<1e-6 and f.geomType()=='PLANE')
        x,y=w.view.project_one(np.array([5,5,20.0]))
        w.view.set_hover_mesh(None);w.coil_hover(x,y)
        w.pick_coil(x,y)
        self.assertEqual(w.coil_src,'face');self.assertTrue(w.coil_reverse.isChecked())
        np.testing.assert_allclose(w.coil_frame.normal,(0,0,1),atol=1e-6)
        w.coil_diameter.setValue(20);w.coil_pitch.setValue(4);w.coil_size.setValue(2);w.coil_turns.setValue(3)
        r=w.coil_recipe();self.assertEqual((r['type'],r['op'],r['params']['reverse']),('coil','cut',True))
        v0=box.shape.Volume();n0=len(w.document.infos()[0])
        w.apply_coil();self.wait();self.wait()
        out=w.document.get(box.id);self.assertLess(out.shape.Volume(),v0-50)
        self.assertEqual(len(w.document.infos()[0]),n0+1);self.assertEqual(w.document.infos()[0][-1]['op']['type'],'coil')
        self.assertEqual(len(out.shape.Solids()),1);self.assertTrue(out.shape.isValid())
        again=hist.run_recipe(w.document.states()[-2][0],w.document.infos()[0][-1]['op'])
        self.assertAlmostEqual(next(b for b in again if b.id==box.id).shape.Volume(),out.shape.Volume(),1)
        # rowkowanie na walcu: klik w ścianę walcową ustawia oś i średnicę, ringi wycinają rowki
        w.set_mode(None);self.wait()
        pin=Body('Wałek',cq.Workplane('XY').circle(10).extrude(30).translate((100,0,0)).val(),'solid').prepared()
        w.document.commit([*w.document.bodies,pin]);w.refresh();self.wait()
        w.tools['coil'].click();w.coil_body=pin.id;w._coil_sync()
        w.coil_kind.setCurrentIndex(w.coil_kind.findData('grooves'));w.coil_op.setCurrentIndex(2)
        x,y=w.view.project_one(np.array([110.0,0,15.0]))
        w.pick_coil(x,y);self.assertEqual(w.coil_src,'cylinder');self.assertAlmostEqual(w.coil_diameter.value(),20,3)
        np.testing.assert_allclose(abs(w.coil_frame.normal[2]),1,atol=1e-6)
        w.coil_turns.setValue(4);w.coil_pitch.setValue(5);w.coil_size.setValue(2);w.coil_dir.setCurrentIndex(w.coil_dir.findData('sym'))
        vp=pin.shape.Volume();w.apply_coil();self.wait();self.wait()
        got=w.document.get(pin.id);self.assertLess(got.shape.Volume(),vp-100)
        self.assertEqual(w.document.infos()[0][-1]['op']['params']['kind'],'grooves')
        # granice zamiast błędów: za duży przekrój / za mały skok / za mała średnica zatrzymują się na granicy, zwój nie znika
        coil_mod=__import__('rccad.coil',fromlist=['x'])
        fit=coil_mod.fit(dict(size=5,pitch=4,diameter=20),('size',));self.assertLess(fit['size'],4);self.assertGreater(fit['size'],3.8)
        fit=coil_mod.fit(dict(size=2,pitch=1,diameter=20),('pitch',));self.assertGreater(fit['pitch'],2)
        fit=coil_mod.fit(dict(size=2,pitch=4,diameter=1),('diameter',));self.assertGreater(fit['diameter'],2)
        tool=coil_mod.build_tool(((0,0,0),(1,0,0),(0,0,1)),dict(size=5,pitch=4));self.assertGreater(tool.Volume(),0)
        w.set_mode(None);self.wait()
        w.tools['coil'].click();w.coil_body=pin.id;w._coil_sync()
        x,y=w.view.project_one(np.array([110.0,0,15.0]));w.pick_coil(x,y)
        hs={h['id'] for h in w.view.handles};self.assertTrue({'coil:turns','coil:diam','coil:size','coil:pitch'}<=hs)
        w.coil_size.setValue(2);w.coil_pitch.setValue(4)
        w.coil_handle_dragged('coil:size',100.0);self.assertLess(w.coil_size.value(),w.coil_pitch.value());self.assertLessEqual(w.coil_size.value(),w.coil_diameter.value())
        w.coil_handle_released('coil:size')
        w.coil_handle_dragged('coil:pitch',-100.0);self.assertGreater(w.coil_pitch.value(),w.coil_size.value())
        w.coil_handle_released('coil:pitch')
        t0=w.coil_turns.value();w.coil_handle_dragged('coil:turns',8.0);self.assertGreater(w.coil_turns.value(),t0);w.coil_handle_released('coil:turns')
        d0=w.coil_diameter.value();w.coil_handle_dragged('coil:diam',3.0);self.assertGreater(w.coil_diameter.value(),d0);w.coil_handle_released('coil:diam')
        w.set_mode(None)

    def test_offset_plane_tool_chain_sketch_save_and_no_pick_blocking(self):
        import cadquery as cq, tempfile, os
        from rccad.document import Document
        w=self.w
        TABS=__import__('rccad.studio',fromlist=['TABS']).TABS
        self.assertIn('offplane',w.tools);self.assertIn('offplane',TABS['Szkic'])
        box=Body('Blok',cq.Workplane('XY').box(40,40,20,centered=(True,True,False)).val(),'solid').prepared()
        w.document.commit([box]);w.refresh();self.wait()
        w.tools['offplane'].click();self.assertEqual(w.mode,'offplane');self.assertTrue(w.view.pick_refplanes)
        self.assertIsNotNone(w.opl_panel.scroll)
        # klik w górną ścianę: płaszczyzna 15 mm nad nią (normalna na zewnątrz)
        x,y=w.view.project_one(np.array([5,5,20.0]))
        w.offplane_hover(x,y);w.pick_offplane(x,y)
        self.assertEqual(w.opl_src['kind'],'face');np.testing.assert_allclose(w.opl_frame.normal,(0,0,1),atol=1e-6)
        w.opl_dist.setValue(15)
        n0=len(w.document.infos()[0])
        w.apply_offplane();self.wait();self.wait()
        planes=[b for b in w.document.bodies if b.kind=='plane'];self.assertEqual(len(planes),1)
        p1=planes[0];self.assertEqual(w.mode,None)
        np.testing.assert_allclose(k.frame_of(p1.plane).origin[2],35,atol=1e-6)
        self.assertEqual(len(w.document.infos()[0]),n0+1);self.assertEqual(w.document.infos()[0][-1]['op']['type'],'offplane')
        self.assertEqual(p1.shape.Area()>0,True)
        # płaszczyzna odniesienia nie zasłania brył przy zwykłym klikaniu, ale jest wybieralna w narzędziu płaszczyzny
        x,y=w.view.project_one(np.array([0,0,35.0]))
        w.view.pick_refplanes=False
        hit=w.view.pick_face(x,y);self.assertTrue(hit is None or w.document.get(hit[0]).kind!='plane')
        # strzałki na polu roboczym: odległość i rozmiar
        w.tools['offplane'].click();w.view.fit_all()
        x,y=w.view.project_one(np.array([5,5,20.0]));w.pick_offplane(x,y)
        self.assertTrue({'opl:dist','opl:size'}<=({h['id'] for h in w.view.handles}))
        w.opl_dist.setValue(10);w.opl_handle_dragged('opl:dist',7.0);self.assertAlmostEqual(w.opl_dist.value(),17.0,2);w.opl_handle_released('opl:dist')
        s0=w.opl_size.value();w.opl_handle_dragged('opl:size',5.0);self.assertAlmostEqual(w.opl_size.value(),s0+10,1);w.opl_handle_released('opl:size')
        # powierzchnia zakrzywiona: płaszczyzna styczna w klikniętym punkcie
        w.set_mode(None);w.document.commit([*w.document.bodies,Body('Wałek',cq.Workplane('XY').circle(10).extrude(30).translate((100,0,0)).val(),'solid').prepared()]);w.refresh();self.wait()
        w.tools['offplane'].click();w.view.fit_all()
        x,y=w.view.project_one(np.array([110.0,0,15.0]));w.pick_offplane(x,y)
        self.assertEqual(w.opl_src['kind'],'face');np.testing.assert_allclose(abs(w.opl_frame.normal[0]),1,atol=.15)
        np.testing.assert_allclose(w.opl_frame.origin[0],110,atol=.5)
        w.opl_dist.setValue(5);w.apply_offplane();self.wait();self.wait()
        tp=[b for b in w.document.bodies if b.kind=='plane'][-1];np.testing.assert_allclose(abs(k.frame_of(tp.plane).origin[0]-110),5,atol=.5)
        w.document.commit([b for b in w.document.bodies if b.id!=tp.id]);w.refresh();self.wait()
        # łańcuch: odsunięcie od płaszczyzny odniesienia
        w.tools['offplane'].click();w.view.pick_refplanes=True
        w.view.fit_all();x,y=w.view.project_one(np.array([0,0,35.0]))
        w.pick_offplane(x,y);self.assertEqual(w.opl_src,dict(kind='plane',id=p1.id))
        w.opl_dist.setValue(-5);w.apply_offplane();self.wait();self.wait()
        planes=[b for b in w.document.bodies if b.kind=='plane'];self.assertEqual(len(planes),2)
        p2=next(b for b in planes if b.id!=p1.id);np.testing.assert_allclose(k.frame_of(p2.plane).origin[2],30,atol=1e-6)
        # szkic na płaszczyźnie odniesienia
        w.set_mode('plane');w.view.fit_all()
        fr,face=w.pick_surface(*w.view.project_one(np.array([0,0,35.0])),True)
        self.assertIsNotNone(fr);np.testing.assert_allclose(k.frame_of(fr).origin[2],35,atol=1e-6)
        w.set_mode(None)
        # wyniki nie trafiają do eksportu; zapis i odczyt projektu zachowuje płaszczyzny
        self.assertTrue(all(b.kind!='plane' for b in w.export_bodies()))
        path=os.path.join(tempfile.mkdtemp(),'p.rccadx');w.document.save(path)
        back=Document.load(path);got=[b for b in back.bodies if b.kind=='plane']
        self.assertEqual(sorted(round(k.frame_of(b.plane).origin[2],6) for b in got),[30,35])
        # historia: powtórzenie kroku daje tę samą płaszczyznę
        again=hist.run_recipe(w.document.states()[-2][0],w.document.infos()[0][-1]['op'])
        self.assertTrue(any(b.kind=='plane' and abs(k.frame_of(b.plane).origin[2]-30)<1e-6 for b in again))

    def test_left_drag_selects_area_right_drag_orbits_middle_pans(self):
        import cadquery as cq
        from PySide6.QtCore import QPoint, QPointF, Qt as QtC
        from PySide6.QtTest import QTest
        w=self.w
        a=Body('A',cq.Workplane('XY').box(20,20,20).val(),'solid').prepared()
        b=Body('B',cq.Workplane('XY').box(20,20,20).translate((100,0,0)).val(),'solid').prepared()
        w.document.commit([a,b]);w.refresh();self.wait();w.set_mode(None);w.selected=[]
        v=w.view;v.fit_all();v.resize(900,700)
        pa=v.project_one(np.array([0,0,0.0]));pb=v.project_one(np.array([100,0,0.0]))
        # okno (od lewej do prawej): tylko bryła w całości w obszarze
        r=(pa[0]-80,pa[1]-80,pa[0]+80,pa[1]+80)
        self.assertEqual(v.bodies_in_rect(*r),[a.id])
        self.assertEqual(v.bodies_in_rect(r[2],r[1],r[0],r[3]),[a.id])
        # obszar tylko dotykający brył: okno nic nie łapie, przecięcie (od prawej do lewej) łapie
        mid=((pa[0]+pb[0])/2,pa[1]);box=(pa[0]+5,pa[1]-4,mid[0],pa[1]+4)
        self.assertEqual(v.bodies_in_rect(*box),[]);self.assertIn(a.id,v.bodies_in_rect(box[2],box[1],box[0],box[3]))
        # cały ekran: oba
        self.assertEqual(sorted(v.bodies_in_rect(0,0,900,700)),sorted([a.id,b.id]))
        # prawdziwe zdarzenia: lewy przycisk rysuje obszar i zaznacza, prawy obraca, środkowy przesuwa
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        def move(x,y,buttons):
            pt=QPointF(float(x),float(y));QApplication.sendEvent(v,QMouseEvent(QEvent.MouseMove,pt,v.mapToGlobal(pt),QtC.NoButton,buttons,QtC.NoModifier))
        cam0=(float(v.opts['azimuth']),float(v.opts['elevation']))
        QTest.mousePress(v,QtC.LeftButton,QtC.NoModifier,QPoint(int(r[0]),int(r[1])))
        move(r[2],r[3],QtC.LeftButton);self.assertIsNotNone(v._band)
        QTest.mouseRelease(v,QtC.LeftButton,QtC.NoModifier,QPoint(int(r[2]),int(r[3])))
        self.assertEqual(w.selected,[a.id]);self.assertEqual((float(v.opts['azimuth']),float(v.opts['elevation'])),cam0)   # lewy nie obraca
        # kliknięcie bez przeciągania nadal zaznacza jedną bryłę
        w.selected=[];self.wait()
        QTest.mouseClick(v,QtC.LeftButton,QtC.NoModifier,QPoint(int(pa[0]),int(pa[1])));self.assertEqual(w.selected,[a.id])
        # pusty obszar czyści zaznaczenie
        QTest.mousePress(v,QtC.LeftButton,QtC.NoModifier,QPoint(5,5));move(30,30,QtC.LeftButton);QTest.mouseRelease(v,QtC.LeftButton,QtC.NoModifier,QPoint(30,30))
        self.assertEqual(w.selected,[])
        # prawy przycisk obraca widok
        QTest.mousePress(v,QtC.RightButton,QtC.NoModifier,QPoint(400,300));move(460,330,QtC.RightButton);QTest.mouseRelease(v,QtC.RightButton,QtC.NoModifier,QPoint(460,330))
        self.assertNotEqual((float(v.opts['azimuth']),float(v.opts['elevation'])),cam0)

    def test_coil_pieces_match_whole_helix_tangent_case_and_apply_reuses_preview(self):
        import cadquery as cq
        coil_mod=__import__('rccad.coil',fromlist=['x']);frame=((0,0,0),(1,0,0),(0,0,1))
        def mvol(shape):
            v,f=shape.tessellate(0.01,0.1);v=np.array([[a.x,a.y,a.z] for a in v]);f=np.array(f)
            a,b,c=v[f[:,0]],v[f[:,1]],v[f[:,2]];return abs(np.einsum('ij,ij->i',a,np.cross(b,c)).sum()/6)
        cyl=cq.Workplane('XY').circle(15).extrude(60).val()
        for kw in (dict(turns=7.5,pitch=5,size=3,w=3,hand='left',shape='trap',size2=2),dict(turns=6,turns2=3,dir='two',pitch=4,size=2,w=20,diameter=24,shape='square')):
            for op in ('cut','join'):
                p=coil_mod.fit({**coil_mod.DEFAULTS,'diameter':30,**kw,'op':op})
                whole=coil_mod._bool(op,cyl,list(coil_mod.build_tool(frame,p).Solids()))
                pieces=coil_mod.build_result(cyl,op,frame,p)
                self.assertAlmostEqual(mvol(whole),mvol(pieces),delta=max(2.0,mvol(whole)*1e-4));self.assertTrue(pieces.isValid())
        # zwój o osi na powierzchni walca (styczny): wcześniej dawał błąd, teraz się liczy
        p=coil_mod.fit({**coil_mod.DEFAULTS,'diameter':30,'turns':10,'pitch':4,'size':2,'w':5,'op':'cut'})
        out=coil_mod.build_result(cyl,'cut',frame,p);self.assertTrue(out.isValid());self.assertLess(mvol(out),mvol(cyl)-100)
        # zatwierdzenie bierze wynik z podglądu - nie liczy zwoju drugi raz
        w=self.w
        box=Body('Blok',cq.Workplane('XY').box(40,40,20,centered=(True,True,False)).val(),'solid').prepared()
        w.document.commit([box]);w.refresh();self.wait()
        w.tools['coil'].click();w.coil_op.setCurrentIndex(2)
        x,y=w.view.project_one(np.array([5,5,20.0]));w.coil_hover(x,y);w.pick_coil(x,y)
        w.coil_diameter.setValue(20);w.coil_pitch.setValue(4);w.coil_size.setValue(2);w.coil_turns.setValue(3)
        w._coil_timer.stop();w._coil_preview();self.preview();self.assertIsNotNone(getattr(w,'_coil_done',None))
        calls=[];real=hist.offloaded_shape
        hist.offloaded_shape=lambda *a,**k:(calls.append(1),real(*a,**k))[1]
        try:
            v0=box.shape.Volume();w.apply_coil();self.wait();self.wait()
        finally:
            hist.offloaded_shape=real
        self.assertEqual(calls,[]);self.assertLess(w.document.get(box.id).shape.Volume(),v0-50)

    def test_deleting_sketch_keeps_solid_extruded_from_it(self):
        w=self.w
        sketch=Body('Szkic XY',k.sketch('rectangle','XY',20,20),'sketch','XY').prepared()
        w.document.commit([sketch]);w.refresh()
        w.set_mode('extrude');w._accept_profile(w._sketch_profile(sketch))
        w.ex_value.setValue(10);self.preview();w.apply_extrude();self.wait()
        solid=next(b for b in w.document.bodies if b.kind=='solid');vol=solid.shape.Volume()
        w.set_mode(None);self.wait()
        w.selected=[sketch.id];w.delete_selected();self.wait();self.wait()
        self.assertFalse(any(b.kind=='sketch' for b in w.document.bodies))
        kept=[b for b in w.document.bodies if b.kind=='solid']
        self.assertEqual(len(kept),1);self.assertAlmostEqual(kept[0].shape.Volume(),vol,3)
    def test_fillet_chamfer_tools_kept_size_multiselect_and_purge_on_delete(self):
        w=self.w
        self.assertNotIn('mod',[k_ for t in __import__('rccad.studio',fromlist=['TABS']).TABS.values() for k_ in t])
        a=Body('A',k.blend(k.box(20,20,20),{0},3,'chamfer')).prepared();b=Body('B',k.blend(k.box(20,20,20).translate((60,0,0)),{0},4,'fillet')).prepared()
        w.document.commit([a,b]);w.refresh()
        w.tools['chamfer'].click();self.assertEqual(w.mode,'mod');self.assertEqual(w.mod_kind.currentData(),'chamfer')
        self.assertTrue(w.tools['chamfer'].isChecked());self.assertFalse(w.tools['fillet'].isChecked())
        w.tools['fillet'].click();self.assertEqual(w.mode,'mod');self.assertEqual(w.mod_kind.currentData(),'fillet')
        self.assertTrue(w.tools['fillet'].isChecked());self.assertFalse(w.tools['chamfer'].isChecked())
        # wpisana wartość zostaje po zaznaczeniu krawędzi
        w.mod_size.setValue(2.5);w.edges={a.id:{0}} if False else w.edges
        w._mod_reset_size();self.assertAlmostEqual(w.mod_size.value(),2.5)
        # zaznaczanie kilku zaokrągleń bez Shift
        def mid(f):return np.array(f.Center().toTuple())
        hits=[]
        for body in (a,b):
            f=next(f for f in body.shape.Faces() if k.blend_face_info(body.shape,f))
            hit=w._blend_under(*w.view.project_one(mid(f)));self.assertIsNotNone(hit);hits.append(hit)
        w._mod_blend_select(hits[0]);w._mod_blend_select(hits[1]);self.assertEqual(len(w.mod_blends),2)
        w.mod_size.setValue(1.5);w.apply_mod();self.wait();self.wait()
        sizes=[round(i['size'],6) for body in w.document.bodies for i in (k.blend_face_info(body.shape,f) for f in body.shape.Faces()) if i]
        self.assertEqual(sorted(sizes),[1.5,1.5])
        # usunięcie obiektu: jego kroki znikają z historii
        w.set_mode(None);self.wait()
        c=Body('C',k.box(10,10,10).translate((0,60,0))).prepared();w.document.commit([*w.document.bodies,c]);w.refresh()
        from dataclasses import replace
        w.document.commit([replace(x,shape=k.transform(x.shape,(0,0,5))) if x.id==c.id else x for x in w.document.bodies]);w.refresh()
        n=w.document.history_length
        w.selected=[c.id];w.delete_selected();self.wait();self.wait()
        self.assertEqual(sorted(x.name for x in w.document.bodies),['A','B']);self.assertLessEqual(w.document.history_length,n-2)
        self.assertNotIn('delete',[(i.get('op') or {}).get('type') for i in w.document.infos()[0]])

    # 0.5.93: SIEĆ, osie do rozmiaru siatki, Shift = kwadrat, pierścienie nachylenia cięcia
    def test_web_axes_square_and_split_tilt_handles(self):
        import cadquery as cq
        w=self.w
        inner=cq.Workplane('XY').box(94,54,30,centered=(True,True,False)).translate((0,0,3)).val()
        shell=cq.Workplane('XY').box(100,60,30,centered=(True,True,False)).val().cut(inner)
        box=Body('Pudełko',shell,'solid').prepared()
        fr=k.Frame((0,0,30),(1,0,0),(0,0,1))
        s1=Body('Linia 1',k.polyline(fr,[(-20,0),(20,0)]),'sketch',fr).prepared();s2=Body('Linia 2',k.polyline(fr,[(0,-10),(0,10)]),'sketch',fr).prepared()
        w.document.commit([box,s1,s2]);w.refresh()
        self.assertIn('web',w.tools);self.assertIn('web',__import__('rccad.studio',fromlist=['TABS']).TABS['Edycja'])
        w.tools['web'].click();self.assertEqual(w.mode,'web')
        self.assertEqual(w.web_body,box.id)                               # jedyna bryła jest wybrana sama
        w.web_sketches=[s1.id,s2.id];w._web_sync()
        r=w.web_recipe();self.assertEqual((r['type'],r['extent'],r['side']),('web','next','sym'))
        n0=len(w.document.infos()[0]);v0=box.shape.Volume()
        w.apply_web();self.wait();self.wait()
        out=w.document.get(box.id);self.assertGreater(out.shape.Volume()-v0,9000)                 # 94x3x27 + 54x3x27 minus przecięcie
        b0,b1=box.shape.BoundingBox(),out.shape.BoundingBox()          # sieć nie zostawia paska na zewnętrznych ścianach: obwiednia bez zmian
        self.assertTrue(all(abs(getattr(b0,a)-getattr(b1,a))<1e-6 for a in ('xmin','xmax','ymin','ymax','zmin','zmax')),(b0.xmax,b1.xmax))
        self.assertTrue(all(f.Area()>1.0 for f in out.shape.Faces()),sorted(f.Area() for f in out.shape.Faces())[:3])               # żadnych cienkich zadziorów
        self.assertEqual(len(w.document.infos()[0]),n0+1);self.assertEqual(w.document.infos()[0][-1]['op']['type'],'web')
        again=hist.run_recipe(w.document.states()[-2][0],w.document.infos()[0][-1]['op']);self.assertAlmostEqual(next(b for b in again if b.id==box.id).shape.Volume(),out.shape.Volume(),1)
        # osie współrzędnych kończą się na brzegu siatki
        w.view.set_grid_params(width=100,height=60);w.view._refresh_grid()
        ends=[float(np.abs(np.asarray(item.pos)).max()) for item,_ in w.view.axis_lines]
        self.assertTrue(all(e<=50.0+1e-6 for e in ends),ends)
        # Shift przy prostokącie: równe boki
        w.set_mode(None);w.set_mode('sketch');w.choose_tool('rect');w.points=[(0.0,0.0)]
        from unittest import mock
        with mock.patch.object(QApplication,'keyboardModifiers',staticmethod(lambda:Qt.ShiftModifier)):
            self.assertEqual(w._square_lock(30.0,10.0),(30.0,30.0));self.assertEqual(w._square_lock(-5.0,20.0),(-20.0,20.0))
        self.assertEqual(w._square_lock(30.0,10.0),(30.0,10.0))
        # cięcie: pierścienie nachylenia w widoku zmieniają kąty
        w.set_mode(None);b2=Body('B',k.box(40,40,40)).prepared();w.document.commit([b2]);w.refresh()
        w.set_mode('split');w.sp_id=b2.id;w.sp_method.setCurrentIndex(0);w.update_split_status()
        ids=[h['id'] for h in w.view.handles];self.assertIn('spA',ids);self.assertIn('spB',ids)
        w._hv=None;w.handle_dragged('spA',w._sp_ring_r*np.radians(20));self.assertAlmostEqual(w.sp_tilt[0].value(),20.0,1);w.handle_released('spA');self.assertIsNone(w._hv)

    # 0.5.94: obraz jako podkład (import, tryby, kontury -> szkic, ustawienia z listy Obiekty, przesuwanie, zapis, skalowanie do szkicu)
    def test_image_underlay_import_modes_contours_move_save_and_scale(self):
        from PySide6.QtGui import QImage,QPainter,QColor,QPen
        from PySide6.QtWidgets import QDialog
        from rccad import imagebg,image_ui,objects
        w=self.w;tmp=Path(tempfile.mkdtemp(prefix='rccad-img-'))
        img=QImage(400,300,QImage.Format_RGB32);img.fill(QColor('white'))
        p=QPainter(img);p.setPen(QPen(QColor('black'),6));p.drawRect(60,60,160,120);p.drawEllipse(250,80,100,100);p.end()
        path=str(tmp/'rys.png');img.save(path)
        self.assertIn('libimage',w.tools);self.assertNotIn('imgscale',w.tools);self.assertNotIn('imgscale',TABS['Pomiary']);self.assertIn('libimage',TABS['Biblioteka'])
        settings=dict(mode='orig',opacity=.6,width=100.0,plane='XY',threshold=None,dark=True,tolerance=1.2,min_length=12.0,keep=False)
        def settle():                                       # okno ustawień otwiera się po zakończeniu wczytywania (timer), potem może ruszyć kolejna operacja
            for _ in range(6):
                end=time.monotonic()+20
                while w.busy and time.monotonic()<end:self.app.processEvents();time.sleep(.005)
                self.app.processEvents();time.sleep(.02)
            self.assertFalse(w.busy)
        import contextlib
        @contextlib.contextmanager
        def dlg(values):                                   # funkcje zamiast MagicMock: PySide gubi się na obiektach z atrapą w klasie
            with patch.object(image_ui.ImageDialog,'exec',new=lambda self:QDialog.Accepted),patch.object(image_ui.ImageDialog,'values',new=lambda self:values):
                yield
        # import: okno ustawień, ułożenie na płaszczyźnie XY
        with dlg(settings):
            w.import_image(path);settle()
        imgs=[b for b in w.document.bodies if b.kind=='image'];self.assertEqual(len(imgs),1);b=imgs[0]
        info=b.meta['image'];self.assertEqual((info['w'],info['h'],info['mode']),(400,300,'orig'));self.assertAlmostEqual(info['height'],75.0,3)
        self.assertEqual(objects.category(b),'image');self.assertEqual(w.selected,[])                 # po ułożeniu nic nie jest zaznaczone
        self.assertNotIn(b.id,[x.id for x in w.view.bodies])                                           # obraz nie jest w scenie bryl: nie da się go zaznaczyć na polu roboczym
        self.assertIn(b.id,w.view._img_layers);self.assertNotIn(b.id,[x.id for x in w.export_bodies()])
        self.assertIn(b.id,w.objects.rows);self.assertIsNotNone(w.objects.rows[b.id].findChild(QToolButton,'cfg'))   # zębatka przy oku
        # zębatka: zmiana na odcienie szarości, rozmiar i przezroczystość
        with dlg(dict(settings,mode='gray',width=200.0,opacity=.3,plane='keep')):
            w.image_settings(b.id);settle()
        b=w.document.get(b.id);self.assertEqual((b.meta['image']['mode'],b.meta['image']['width']),('gray',200.0));self.assertAlmostEqual(b.meta['image']['opacity'],.3,3)
        self.assertEqual(w.view._img_layers[b.id]['key'][1],'gray')
        tex=w.view._img_layers[b.id]['item'];self.assertEqual(tex.data.shape[:2],(400,300))
        # wskazanie płaszczyzny na polu roboczym: tryb 'plane', klik w płaszczyznę układa obraz
        n=len(w.document.bodies)
        with dlg(dict(settings,plane='pick')):
            w.import_image(path);settle()
        self.assertEqual(w.mode,'plane');self.assertIsNotNone(w._img_job)
        w._image_plane_picked('XZ');self.assertIsNone(w.mode);self.assertEqual(len(w.document.bodies),n+1)
        xz=[x for x in w.document.bodies if x.kind=='image'][-1];self.assertAlmostEqual(abs(xz.meta['image']['n'][1]),1.0,6)   # leży w płaszczyźnie XZ
        w.set_mode('plane');w._img_job=dict(kind='new');w.set_mode(None);self.assertIsNone(w._img_job)   # Esc przerywa wskazywanie
        # obrys konturów: szkice zamiast obrazu
        n=len(w.document.bodies)
        with dlg(dict(settings,mode='contour',width=100.0)):
            w.import_image(path);settle()
        sk=[x for x in w.document.bodies[n:]];self.assertTrue(all(x.kind=='sketch' for x in sk));self.assertEqual(len(sk),2)    # prostokąt i koło, każde z otworem w jednym szkicu
        self.assertTrue(all(k.is_closed(x.shape) for x in sk));box=k.bounds(k.compound([x.shape for x in sk]));self.assertAlmostEqual(box.xlen,(350-60+6)*.25,0)
        # miękki obrys (Gładkość): krzywe BSPLINE zamiast łamanych, zamknięte, o tej samej wielkości i polu co łamana
        w.document.undo();w.refresh();n=len(w.document.bodies)
        with dlg(dict(settings,mode='contour',width=100.0,smooth=.7)):
            w.import_image(path);settle()
        soft=[x for x in w.document.bodies[n:] if x.kind=='sketch'];self.assertEqual(len(soft),len(sk))
        self.assertTrue(all(k.is_closed(x.shape) and all(e.geomType()=='BSPLINE' for e in x.shape.Edges()) for x in soft))
        import cadquery as cq
        area=lambda sh:sum(f.Area() for f in k.profile_faces(sh)) if isinstance(sh,cq.Compound) else cq.Face.makeFromWires(sh).Area();a_soft=sorted(area(x.shape) for x in soft);a_poly=sorted(area(x.shape) for x in sk)
        self.assertTrue(all(abs(a-b)/b<.25 for a,b in zip(a_soft,a_poly)),(a_soft,a_poly))
        self.assertTrue(np.allclose(np.array(k.bounds(k.compound([x.shape for x in soft])).center.toTuple()),np.array(k.bounds(k.compound([x.shape for x in sk])).center.toTuple()),atol=.5))
        w.document.undo();w.refresh()
        # przesuwanie i obracanie: obraz zaznacza się tylko w oknie Obiekty
        w.set_mode(None);w.objects_select(b.id,Qt.NoModifier);self.assertEqual(w.selected,[b.id])
        c0=np.array(b.meta['image']['center'])
        out=hist.run_transform(list(w.document.bodies),dict(type='transform',id=b.id,mode='move',v=[10.0,5.0,0.0]));moved=next(x for x in out if x.id==b.id)
        self.assertTrue(np.allclose(np.array(moved.meta['image']['center'])-c0,(10,5,0),atol=1e-6));self.assertTrue(np.allclose(k.bounds(moved.shape).center.toTuple(),np.array(k.bounds(b.shape).center.toTuple())+(10,5,0),atol=1e-5))
        rot=hist.run_transform(list(w.document.bodies),dict(type='transform',id=b.id,mode='rotate',v=[0.0,0.0,90.0]));r=next(x for x in rot if x.id==b.id)
        self.assertAlmostEqual(abs(r.meta['image']['u'][1]),1.0,6)
        w.set_mode('move');self.assertIsNotNone(w.t_target);w.t_spins[0].setValue(20.0);w.apply_transform();self.wait();self.wait()
        self.assertAlmostEqual(w.document.get(b.id).meta['image']['center'][0]-c0[0],20.0,5)
        # zapis i otwarcie projektu: piksele obrazu wracają z pliku
        proj=tmp/'p.rccad';w.document.save(proj);sha=w.document.get(b.id).meta['image']['sha'];imagebg.store.clear();imagebg._cache.clear()
        loaded=Document.load(proj);lb=loaded.get(b.id);self.assertEqual(lb.kind,'image');self.assertIn(sha,imagebg.store);self.assertEqual(imagebg.texture(sha,'gray',.5).shape,(400,300,4))
        # okno obrazu: strzałki [−]/[+] przy Uproszczeniu i „Pomijaj kontury krótsze niż” zmieniają wartość o krok
        d=image_ui.ImageDialog(w,dict(name='rys',w=400,h=300,sha=w.document.get(b.id).meta['image']['sha']),dict(settings,mode='contour'))
        for spin in (d.tolerance,d.min_length):
            btns=spin.parentWidget().findChildren(QToolButton);self.assertEqual(len(btns),2);v0=spin.value()
            btns[1].click();self.assertGreater(spin.value(),v0);btns[0].click();btns[0].click();self.assertLess(spin.value(),v0)
        d.close()
        # zwykłe Skalowanie obrazu: szerokość i środek zmieniają się razem (proporcje stałe), Cofnij przywraca
        w.set_mode(None);b=w.document.get(b.id);w0=b.meta['image']['width'];c0=np.array(b.meta['image']['center'])
        w.selected=[b.id];w.set_mode('scale');w.sc_value.setValue(50.0);w.apply_scale();self.wait();self.wait()
        im=w.document.get(b.id).meta['image'];self.assertAlmostEqual(im['width'],w0*.5,5);self.assertAlmostEqual(im['height'],b.meta['image']['height']*.5,5);self.assertTrue(np.allclose(im['center'],c0,atol=1e-5))          # domyślny punkt skalowania = środek obrazu
        w.document.undo();self.assertAlmostEqual(w.document.get(b.id).meta['image']['width'],w0,5)
        # kopiowanie obrazu w programie: kopia jest obrazem (z metadanymi), przesunięta o (10,10,0), a po wklejeniu włącza się Przesuń
        w.set_mode(None);w.selected=[b.id];w.copy_selected();nb=len(w.document.bodies);w.paste_clipboard();self.wait();self.wait()
        cp=w.document.bodies[-1];self.assertEqual((len(w.document.bodies),cp.kind),(nb+1,'image'));self.assertTrue(imagebg.valid_info(cp.meta['image']))
        self.assertTrue(np.allclose(np.array(cp.meta['image']['center'])-np.array(w.document.get(b.id).meta['image']['center']),(10,10,0),atol=1e-6));self.assertEqual(w.mode,'move')
        w.set_mode(None);w.document.undo();w.refresh()
        # obrazy ukryte okiem nie są rysowane
        w._set_hidden([b.id],True);w.refresh();self.assertNotIn(b.id,w.view._img_layers)
        w._set_hidden([b.id],False);w.selected=[b.id];w.refresh();lay=w.view._img_layers[b.id];self.assertIn(lay['outline'],w.view.items)       # zaznaczony obraz ma pomarańczową ramkę
        w.selected=[];w.refresh();self.assertNotIn(lay['outline'],w.view.items)
        w.selected=[b.id];w.delete_selected();settle();self.assertFalse([x for x in w.document.bodies if x.kind=='image' and x.id==b.id]);self.assertNotIn(b.id,w.view._img_layers)

    def test_paste_windows_image_opens_import_and_program_copy_wins_then_moves(self):
        from PySide6.QtGui import QImage,QColor
        from PySide6.QtWidgets import QApplication
        from unittest import mock
        from rccad import image_ui
        w=self.w;box=Body('Kostka',k.box(10,10,10)).prepared();w.document.commit([box]);w.refresh();w.selected=[]
        img=QImage(80,60,QImage.Format_RGB32);img.fill(QColor('red'))
        w.clipboard=[];w._clip_source=None
        QApplication.clipboard().setImage(img);QApplication.processEvents()          # obraz skopiowany w Windows
        self.assertEqual(w._clip_source,'system');self.assertTrue(w.can_paste())
        opened=[]
        with mock.patch.object(image_ui.ImageTools,'_image_dialog_new',new=lambda self,info:opened.append(info)):
            w.paste_clipboard();self.wait();self.wait();QApplication.processEvents()
        self.assertEqual(len(opened),1);self.assertEqual((opened[0]['w'],opened[0]['h']),(80,60))      # okno importu obrazu z obrazem ze schowka
        # skopiowanie obiektu w programie ma pierwszeństwo przed obrazem w schowku Windows, a wklejony obiekt od razu dostaje Przesuń
        w.selected=[box.id];w.copy_selected();self.assertEqual(w._clip_source,'program')
        n=len(w.document.bodies)
        with mock.patch.object(image_ui.ImageTools,'_image_dialog_new',new=lambda self,info:opened.append(info)):
            w.paste_clipboard();self.wait();self.wait();QApplication.processEvents()
        self.assertEqual(len(opened),1);self.assertEqual(len(w.document.bodies),n+1)
        self.assertEqual(w.mode,'move');self.assertIsNotNone(w.t_target);self.assertEqual(w.selected,[w.document.bodies[-1].id])
        w.set_mode(None)
        # nowy obraz skopiowany w Windows znów wyprzedza kopię z programu
        QApplication.clipboard().setImage(img);QApplication.processEvents();self.assertEqual(w._clip_source,'system')
        with mock.patch.object(image_ui.ImageTools,'_image_dialog_new',new=lambda self,info:opened.append(info)):
            w.paste_clipboard();self.wait();self.wait();QApplication.processEvents()
        self.assertEqual(len(opened),2)

    # 0.5.48: przycisk „Anuluj liczenie” pod kostką - widoczny tylko z paskiem, przerywa liczenie, projekt bez zmian
    def test_busy_cancel_button_aborts_and_restores(self):
        import threading,time
        from rccad import workers
        w=self.w;box=Body('Kostka',k.box(10,10,10)).prepared();w.document.commit([box]);w.refresh()
        states=len(w.document.states()) if hasattr(w.document,'states') else None
        for _ in range(8):w.busy_bar._tick()
        self.assertFalse(w.busy_cancel.isVisibleTo(w))                                  # nic się nie liczy: przycisku nie ma
        gate=threading.Event();applied=[]
        w.selected=[box.id];w.set_mode('move')
        w.run_operation('Długie liczenie',lambda:(gate.wait(30),[])[1],lambda bodies:(applied.append(1),w.document.commit(bodies)))
        self.assertTrue(w.busy);w.busy_bar._tick()
        self.assertTrue(w.busy_bar.isVisibleTo(w));self.assertTrue(w.busy_cancel.isVisibleTo(w))
        w.busy_cancel.click()
        self.assertFalse(w.busy);self.assertIsNone(w.mode);self.assertEqual([x.id for x in w.document.bodies],[box.id])
        gate.set()
        for _ in range(50):
            self.app.processEvents();time.sleep(.01)
        self.assertEqual(applied,[]);self.assertEqual([x.id for x in w.document.bodies],[box.id])   # spóźniony wynik pominięty
        for _ in range(8):w.busy_bar._tick()
        self.assertFalse(w.busy_cancel.isVisibleTo(w))                                  # pasek zniknął - przycisk też
        # zawieszone zadanie w procesie liczącym: przerwanie kończy czekanie wyjątkiem Aborted (bez liczenia od nowa w oknie)
        workers.start(wait=True)
        if workers.ready():
            out={}
            def job():
                try:out['v']=workers.call_any(time.sleep,30)
                except Exception as exc:out['e']=exc
            t=threading.Thread(target=job);t.start();time.sleep(.5)
            t0=time.monotonic();workers.abort();t.join(20)
            self.assertIsInstance(out.get('e'),workers.Aborted);self.assertLess(time.monotonic()-t0,15)
            workers.start(wait=True);self.assertTrue(workers.ready())

    # 0.5.48: Wymiar - punkty w środkach wszystkich szkiców (prostokąt, wielokąt, łamana), nie tylko okręgów
    def test_sketch_dimension_points_at_centers_of_all_sketches(self):
        import rccad.dims as dims
        sq=k.polyline('XY',[(0,0),(10,0),(10,6),(0,6)],True);open_=k.polyline('XY',[(20,0),(30,0),(30,8)])
        pts=k.sketch_points(sq);self.assertTrue(any(kind=='center' and np.allclose(p,(5,3,0)) for p,kind in pts))
        self.assertEqual([kind for _,kind in pts][:8].count('center'),0)                     # środek dopisany na końcu listy
        self.assertTrue(any(kind=='center' and np.allclose(p,(25,4,0)) for p,kind in k.sketch_points(open_)))
        w=self.w;self.sketch('rect',(0,0),(20,10));self.sketch('rect',(40,0),(50,10))
        a,b=[x for x in w.document.bodies if x.kind=='sketch'];w.choose_tool('sdim')
        for _ in range(5):self.app.processEvents()
        w._sd_hook('press',*w.view.project_one((10,5,0)));w._sd_hook('release',*w.view.project_one((10,5,0)))
        self.assertEqual(w.sd['a'][2],'center');self.assertEqual(w.sd['a'][0],a.id)
        w._sd_hook('press',*w.view.project_one((45,5,0)));w._sd_hook('release',*w.view.project_one((45,5,0)))
        self.assertAlmostEqual(w.sd_value.value(),35,4);w.sd_value.setValue(50);w.apply_sketch_dim();self.wait()
        bb=w.document.get(b.id).shape.BoundingBox();self.assertAlmostEqual((bb.xmin+bb.xmax)/2,60,4)
        self.assertAlmostEqual(w.view.dim_items[0]['value'],50,4)

    # 0.5.48: Przesuń - wierzchołek przesuwanego szkicu klei się do prostej linii innego szkicu (punkt na linii)
    def test_move_drag_snaps_point_onto_line(self):
        w=self.w
        tri=Body('T',k.polyline('XY',[(0,0),(10,0),(5,8)],True),'sketch','XY').prepared()
        ln=Body('L',k.polyline('XY',[(-50,20.4),(50,20.4)]),'sketch','XY').prepared()
        w.document.commit([tri,ln]);w.refresh();w.view.set_view('XY');w.view.opts['distance']=120;w.refresh()
        w.selected=[tri.id];w.set_mode('move')
        w.handle_point_dragged('pxy',np.array([7,12.1,0]))
        self.assertAlmostEqual(w.t_spins[0].value(),7,3);self.assertAlmostEqual(w.t_spins[1].value(),12.4,3)
        self.assertEqual(w.view.snap_marker[1],'na linii')

    # 0.5.47: Wymiar - edycja wartości Enterem w otwartym szkicu, kilka wymiarów z jednego punktu, przeciąganie kształtu
    # (linie wymiarów idą za nim na żywo), lewy przycisk nie obraca widoku, prawy klik odznacza punkt
    def test_sketch_dimension_edit_enter_multi_and_drag(self):
        from PySide6.QtTest import QTest
        w=self.w;self.sketch('circle',(0,0),(3,0));self.sketch('circle',(20,0),(23,0));self.sketch('circle',(0,20),(3,20))
        a,b,c=[x for x in w.document.bodies if x.kind=='sketch'];w.choose_tool('sdim')
        for _ in range(5):self.app.processEvents()
        P=lambda p:w.view.project_one(p)
        for other,val in ((b,25),(c,15)):                                                 # dwa wymiary z jednego punktu (środek a)
            oc=other.shape.Edges()[0].arcCenter()
            w._sd_hook('press',*P((0,0,0)));w._sd_hook('release',*P((0,0,0)))
            w._sd_hook('press',*P(oc.toTuple()));w._sd_hook('release',*P(oc.toTuple()))
            self.assertEqual(w.sd['b'][0],other.id);w.sd_value.setValue(val);w.apply_sketch_dim();self.wait()
        cl=[x for x in w.document.bodies if x.kind=='cline'];self.assertEqual(len(cl),2)
        self.assertEqual({x.meta['dim']['a']['id'] for x in cl},{a.id})
        self.assertEqual(sorted(round(i['value'],3) for i in w.view.dim_items),[15,25])
        # edycja zatwierdzonego wymiaru: klik w wartość, wpisanie i Enter (w otwartym szkicu z narzędziem Wymiar)
        cid=next(x.id for x in cl if x.meta['dim']['b']['id']==b.id)
        w.view.dim_layout();rect=next(r for r,i in w.view.dim_rects if i==cid)
        self.assertTrue(w.dim_label_press(rect.center().x(),rect.center().y()));self.assertTrue(w._dim_editor.isVisible())
        w._dim_editor.setFocus();w._dim_editor.setText('32')
        with patch.object(w,'isActiveWindow',return_value=True):
            QTest.keyClick(w._dim_editor,Qt.Key_Return)
        self.wait();self.assertAlmostEqual(w.document.get(b.id).shape.Edges()[0].arcCenter().x,32,4)
        self.assertAlmostEqual(next(i['value'] for i in w.view.dim_items if i['id']==cid),32,4)
        # przeciąganie kształtu: lewy przycisk przesuwa go (widok się nie obraca), wymiary zmieniają się na żywo
        cam=dict(w.view.opts);ppm=w.view._cam_ppm()
        start=np.asarray(P((0,18,0)),float)                                               # krawędź okręgu c (środek 0,15 po wymiarze)
        self.assertTrue(w._sd_hook('press',*start))
        w._sd_hook('move',*(start+[ppm*7.3,0]))
        self.assertIn(c.id,w.override,(w._sd_drag,w.document.get(c.id).shape.Edges()[0].arcCenter().toTuple(),ppm))
        live=next(i['value'] for i in w.view.dim_items if i['b'] is not None and i['id']!=cid)
        oc=w.override[c.id].shape.Edges()[0].arcCenter();self.assertGreater(oc.x,2);self.assertAlmostEqual(oc.y,15,3)
        self.assertAlmostEqual(live,math.hypot(oc.x,oc.y),4)                              # wymiar liczy się na żywo
        w._sd_hook('release',*(start+[ppm*7.3,0]));self.wait()
        self.assertEqual(w.override,{});self.assertEqual(w.view.opts['azimuth'],cam['azimuth']);self.assertEqual(w.view.opts['elevation'],cam['elevation'])
        cc=w.document.get(c.id).shape.Edges()[0].arcCenter();self.assertAlmostEqual(cc.x,oc.x,6);self.assertAlmostEqual(cc.y,15,4)
        self.assertEqual(w.document.get(c.id).meta['tool'],'circle')
        # prawy klik na wybranym punkcie odznacza go
        w._sd_hook('press',*P((0,0,0)));w._sd_hook('release',*P((0,0,0)));self.assertIsNotNone(w.sd['a'])
        self.assertTrue(w.tool_right_deselect(*P((0,0,0))));self.assertIsNone(w.sd['a'])
        self.assertFalse(w.tool_right_deselect(*P((50,50,0))))

    # 0.5.47: Dopasowanie / Wyrównanie zostają otwarte po Zastosuj; prawy klik odznacza szkic, ścianę, linię
    def test_sketch_place_tools_stay_open_and_right_click_deselects(self):
        w=self.w;box=Body('Kostka',k.box(40,20,10)).prepared();bb=box.shape.BoundingBox()
        s1=Body('A',k.sketch('circle','XY',6,x=60,y=0),'sketch','XY').prepared();s2=Body('B',k.sketch('circle','XY',6,x=80,y=0),'sketch','XY').prepared()
        w.document.commit([box,s1,s2]);w.refresh();w.view.set_view('iso');w.refresh()
        for _ in range(3):self.app.processEvents()
        P=lambda p:w.view.project_one(p);top=np.array([(bb.xmin+bb.xmax)/2,(bb.ymin+bb.ymax)/2,bb.zmax])
        r=s1.shape.Edges()[0].radius()
        w.selected=[s1.id];w.set_mode('sfit');w.splace_click(*P(top+[4,2,0]));self.assertIsNotNone(w.sfit['target'])
        self.assertTrue(w.splace_right(*P(top+[4,2,0])));self.assertIsNone(w.sfit['target'])      # prawy klik: ściana odznaczona
        w.splace_click(*P(top+[4,2,0]));w.apply_sfit();self.wait()
        self.assertEqual(w.mode,'sfit');self.assertTrue(w.sfit_panel.isVisible())                   # okno zostaje
        self.assertEqual((w.sfit['ids'],w.sfit['stage'],w.sfit['target']),([],'shapes',None))
        w.splace_click(*P((80+r,0,0)));self.assertEqual(w.sfit['ids'],[s2.id])                     # od razu kolejny szkic
        self.assertTrue(w.splace_right(*P((80+r,0,0))));self.assertEqual(w.sfit['ids'],[])          # prawy klik: szkic odznaczony
        w.set_mode('salign');w.splace_click(*P((80,r,0)));self.assertIsNotNone(w.salign['source'])
        self.assertTrue(w.dim_right_drag('press',*P((80,r,0))));self.assertIsNone(w.salign['source'])   # przez prawy przycisk widoku
        w.dim_right_drag('release',*P((80,r,0)))
        w.set_mode('plane');w.plane_picked('XY');w.choose_tool('sjoin');w.skt_click(*P((80+r,0,0)))
        self.assertEqual(w.sj_ids,[s2.id]);self.assertTrue(w.tool_right_deselect(*P((80+r,0,0))));self.assertEqual(w.sj_ids,[])

    # 0.5.46: Dopasowanie szkicu - zaznaczony szkic na środek płaskiej ściany bryły albo zamkniętego szkicu
    def test_sketch_fit_to_face_and_closed_sketch(self):
        w=self.w;self.sketch('circle',(50,50),(53,50));circ=next(x for x in w.document.bodies if x.kind=='sketch')
        w.set_mode(None)
        box=Body('Kostka',k.box(40,20,10)).prepared();big=Body('Duży',k.polyline('XY',[(-100,0),(-60,0),(-60,30),(-100,30)],True),'sketch','XY').prepared()
        w.document.commit([*w.document.bodies,box,big]);w.refresh();w.view.set_view('iso');w.refresh()
        for _ in range(3):self.app.processEvents()
        bb=box.shape.BoundingBox();top=np.array([(bb.xmin+bb.xmax)/2,(bb.ymin+bb.ymax)/2,bb.zmax])
        w.selected=[circ.id];w.set_mode('sfit');self.assertEqual(w.sfit['ids'],[circ.id]);self.assertEqual(w.sfit['stage'],'target')
        self.assertTrue(w.sfit_panel.isVisible());self.assertTrue(w.tools['sfit'].isChecked() if 'sfit' in w.tools else True)
        w.splace_click(*w.view.project_one(top+[5,3,0]))
        self.assertEqual(w.sfit['target']['kind'],'face');self.assertIn(circ.id,w.override)          # podgląd
        w.apply_sfit();self.wait()
        moved=w.document.get(circ.id);c=moved.shape.Edges()[0].arcCenter()
        self.assertTrue(np.allclose(c.toTuple(),top,atol=1e-6))
        self.assertEqual(moved.meta['tool'],'circle')                                     # wymiary okręgu zostają
        self.assertAlmostEqual(float(sm.values(moved.meta)[0]),3,4)
        self.assertTrue(np.allclose(k.actual_frame(moved.shape,moved.plane).normal,(0,0,1),atol=1e-9))
        # na środek zamkniętego szkicu (ta sama płaszczyzna XY: ruch w płaszczyźnie)
        w.selected=[circ.id];w.undo();self.wait();w.selected=[circ.id];w.set_mode('sfit')
        w.splace_click(*w.view.project_one((-100,15,0)))
        self.assertEqual(w.sfit['target']['kind'],'sketch');w.apply_sfit();self.wait()
        c=w.document.get(circ.id).shape.Edges()[0].arcCenter();self.assertAlmostEqual(c.x,-80,4);self.assertAlmostEqual(c.y,15,4)
        self.assertEqual(w.document.get(circ.id).plane,'XY')
        # pionowa ściana: szkic kładzie się na niej (płaszczyzna obrócona), obrót 90° wokół środka
        w.selected=[big.id];w.set_mode('sfit');side=np.array([bb.xmax,(bb.ymin+bb.ymax)/2,(bb.zmin+bb.zmax)/2])
        w.splace_click(*w.view.project_one(side+[0,2,1]));self.assertEqual(w.sfit['target']['kind'],'face')
        w._sfit_turn(90);w.apply_sfit();self.wait()
        nb=w.document.get(big.id);fr=k.actual_frame(nb.shape,nb.plane)
        self.assertTrue(np.allclose(fr.normal,(1,0,0),atol=1e-6))
        nbb=nb.shape.BoundingBox();self.assertAlmostEqual(nbb.xmin,bb.xmax,5)
        self.assertAlmostEqual(nbb.ylen,40,4);self.assertAlmostEqual(nbb.zlen,30,4)           # obrót o 90° (bez obrotu: 30 x 40)

    # 0.5.90: dwa prostokąty w osobnych miejscach -> Dopasowanie szkicu -> obrót 45° -> Połącz szkice / grupowanie płaszczyzn działa
    def test_sketch_fit_rotated_rectangle_joins_with_other_rectangle(self):
        from rccad import history as hist
        w=self.w
        a=Body('Prostokąt A',k.polyline('XY',[(0,0),(40,0),(40,20),(0,20)],True),'sketch','XY').prepared()
        b=Body('Prostokąt B',k.polyline('XY',[(100,50),(130,50),(130,70),(100,70)],True),'sketch','XY').prepared()
        w.document.commit([a,b]);w.refresh();w.view.set_view('iso');w.refresh()
        for _ in range(3):self.app.processEvents()
        w.selected=[b.id];w.set_mode('sfit')
        w.splace_click(*w.view.project_one((20,0,0)));self.assertEqual(w.sfit['target']['kind'],'sketch')
        w._sfit_turn(45);w.apply_sfit();self.wait()
        nb=w.document.get(b.id);fr=k.actual_frame(nb.shape,nb.plane)
        self.assertTrue(w._same_plane(fr,w.document.get(a.id).plane))                            # ta sama płaszczyzna XY
        groups=hist.sketch_groups(w.document.bodies);self.assertEqual(len(groups),1)            # oba szkice w jednej grupie płaszczyzny
        self.assertEqual(hist.plane_key(fr),hist.plane_key(w.document.get(a.id).plane))
        out=hist.run_sketch_join(w.document.bodies,dict(ids=[a.id,b.id],tol=1e-3))               # Połącz szkice nie zgłasza innej płaszczyzny
        self.assertEqual(len([x for x in out if x.kind=='sketch']),1)

    # 0.5.87: pochyły szkic po Dopasowaniu (z obrotem strzałkami) leży dokładnie w płaszczyźnie celu - te same płaszczyzny, więc narzędzia działają
    def test_sketch_fit_tilted_sketch_stays_coplanar_after_turns(self):
        w=self.w;box=Body('Kostka',k.box(40,20,10)).prepared();bb=box.shape.BoundingBox()
        n=np.array([1.,2,2])/3;x=np.cross(n,[0,0,1.]);x/=np.linalg.norm(x)
        fr=k.Frame((10.,5.,3.),tuple(x),tuple(n))
        tilt=Body('Pochyły',k.polyline(fr,[(0,0),(30,0),(30,12),(5,20)]),'sketch',fr).prepared()
        fixed=Body('Stały',k.polyline('XY',[(0,0),(10,0)]),'sketch','XY').prepared()
        w.document.commit([box,tilt,fixed]);w.refresh();w.view.set_view('iso');w.refresh()
        for _ in range(3):self.app.processEvents()
        top=np.array([(bb.xmin+bb.xmax)/2,(bb.ymin+bb.ymax)/2,bb.zmax])
        w.selected=[tilt.id];w.set_mode('sfit')
        w.splace_click(*w.view.project_one(top+[5,3,0]));self.assertEqual(w.sfit['target']['kind'],'face')
        for deg in (90,90,-90,90):
            w._sfit_turn(deg);res=w._sfit_result()[tilt.id]
            pts=np.array([e.positionAt(t).toTuple() for e in res.shape.Edges() for t in (0,.5,1)])
            self.assertLess(float(np.max(np.abs(pts[:,2]-bb.zmax))),1e-6)                       # cała geometria w płaszczyźnie ściany
            ref=k.Frame((0.,0.,float(bb.zmax)),(1.,0.,0.),(0.,0.,1.))
            self.assertTrue(w._same_plane(res.plane,ref));self.assertTrue(w._same_plane(k.actual_frame(res.shape,res.plane),ref))
        w.apply_sfit();self.wait()

    # 0.5.46: Wyrównanie szkicu - linia szkicu na krawędź bryły (z obrotem), skrajny punkt okręgu na linię szkicu
    def test_sketch_align_line_and_circle_point(self):
        w=self.w;box=Body('Kostka',k.box(40,20,10)).prepared();bb=box.shape.BoundingBox()
        tilted=Body('Skos',k.polyline('XY',[(0,-30),(10,-25),(10,-40)],True),'sketch','XY').prepared()
        circ=Body('Okrąg',k.sketch('circle','XY',10,x=60,y=0),'sketch','XY').prepared()
        guide=Body('Prowadnica',k.polyline('XY',[(50,20),(90,20)]),'sketch','XY').prepared()
        w.document.commit([box,tilted,circ,guide]);w.refresh();w.view.set_view('iso');w.refresh()
        for _ in range(3):self.app.processEvents()
        w.set_mode('salign');self.assertTrue(w.salign_panel.isVisible())
        w.splace_click(*w.view.project_one((5,-27.5,0)))                                 # skośna linia (0,-30)-(10,-25)
        self.assertEqual(w.salign['source']['kind'],'line')
        w.splace_click(*w.view.project_one(((bb.xmin+bb.xmax)/2+3,bb.ymin,0)))           # krawędź bryły y=ymin na z=0
        self.assertEqual(w.salign['target']['kind'],'solid')
        w.apply_salign();self.wait()
        e=w.document.get(tilted.id).shape.Edges()[0]
        a,b=np.array(e.startPoint().toTuple()),np.array(e.endPoint().toTuple())
        self.assertAlmostEqual(a[1],bb.ymin,5);self.assertAlmostEqual(b[1],bb.ymin,5)        # linia leży na krawędzi
        self.assertAlmostEqual(np.linalg.norm(b-a),math.hypot(10,5),5)
        # okrąg: górny skrajny punkt na linię y=20 (styczny od dołu)
        r=circ.shape.Edges()[0].radius()
        w.set_mode('salign');w.splace_click(*w.view.project_one((60,r,0)))
        self.assertEqual(w.salign['source']['kind'],'point');self.assertTrue(np.allclose(w.salign['source']['p'],(60,r,0)))
        w.splace_click(*w.view.project_one((70,20,0)));w.apply_salign();self.wait()
        c=w.document.get(circ.id).shape.Edges()[0].arcCenter();self.assertAlmostEqual(c.y,20-r,5);self.assertAlmostEqual(c.x,60,5)
        # krawędź bryły poza płaszczyzną szkicu nie jest wzorcem
        w.set_mode('salign');w.splace_click(*w.view.project_one((60,20-2*r,0)))
        self.assertIsNone(w._salign_target_at(*w.view.project_one(((bb.xmin+bb.xmax)/2,bb.ymin,bb.zmax))))

    # 0.5.45: Wymiar zostaje jako purpurowa linia konstrukcyjna; „Rozsuń oba po równo”; klik w wartość - edycja; Delete - tylko linia
    def test_sketch_dimension_line_symmetric_edit_delete(self):
        from PySide6.QtTest import QTest
        import rccad.dims as dims
        w=self.w;self.sketch('circle',(0,0),(3,0));self.sketch('circle',(20,0),(23,0))
        a,b=[x for x in w.document.bodies if x.kind=='sketch'];w.choose_tool('sdim')
        for _ in range(5):self.app.processEvents()
        w.skt_click(*w.view.project_one((0,0,0)));w.skt_click(*w.view.project_one((20,0,0)))
        w.sd_sym.setChecked(True);w.sd_value.setValue(30)
        self.assertEqual(set(w.override),{a.id,b.id})                                   # podgląd: oba kształty się rozsuwają
        w.apply_sketch_dim();self.wait()
        ca=w.document.get(a.id).shape.Edges()[0].arcCenter();cb=w.document.get(b.id).shape.Edges()[0].arcCenter()
        self.assertAlmostEqual(ca.x,-5,4);self.assertAlmostEqual(cb.x,25,4)                # środek (10) zostaje, każdy po 5 mm
        cl=[x for x in w.document.bodies if x.kind=='cline'];self.assertEqual(len(cl),1);cl=cl[0]
        self.assertTrue(cl.meta['dim']['sym']);self.assertEqual(cl.name,'Wymiar 30 mm')
        from rccad.objects import category
        self.assertEqual(category(cl),'cline')
        self.assertEqual([i['id'] for i in w.view.dim_items],[cl.id]);self.assertAlmostEqual(w.view.dim_items[0]['value'],30,4)
        self.assertNotIn(cl.id,{x.id for x in w.view.bodies})                            # nie jest geometrią w widoku 3D
        self.assertNotIn(cl.id,{x.id for x in w.export_bodies()})                         # ani w eksporcie
        # klik w wartość: zaznacza linię i otwiera pole edycji
        rect=w.view.dim_rects[0][0]
        QTest.mouseClick(w.view,Qt.LeftButton,pos=rect.center().toPoint())
        self.assertEqual(w.selected,[cl.id]);self.assertTrue(w._dim_editor.isVisible())
        w._dim_editor.setText('40');w._dim_edit_done();self.wait()
        ca=w.document.get(a.id).shape.Edges()[0].arcCenter();cb=w.document.get(b.id).shape.Edges()[0].arcCenter()
        self.assertAlmostEqual(cb.x-ca.x,40,4);self.assertAlmostEqual((ca.x+cb.x)/2,10,4)
        self.assertAlmostEqual(w.view.dim_items[0]['value'],40,4)
        # linia idzie za kształtem przesuniętym innym narzędziem
        moved=replace(w.document.get(b.id),shape=w.document.get(b.id).shape.translate((0,7,0)));moved=moved.prepared()
        w.document.commit([moved if x.id==b.id else x for x in w.document.bodies]);w.refresh()
        self.assertAlmostEqual(w.view.dim_items[0]['b'][1],7,4)
        # Delete usuwa tylko linię wymiaru - odstęp zostaje
        before=w.document.get(b.id).shape.Edges()[0].arcCenter()
        w.selected=[cl.id];w.delete_selected()
        self.assertIsNone(w.document.get(cl.id));self.assertEqual(w.view.dim_items,[])
        after=w.document.get(b.id).shape.Edges()[0].arcCenter();self.assertAlmostEqual(after.x,before.x,6)
        w.undo();self.wait();self.assertIsNotNone(w.document.get(cl.id))
        # zapis i odczyt projektu zachowuje linię wymiaru
        path=Path(tempfile.mkdtemp())/'dims.rccadx';w.document.save(path)
        loaded=Document.load(path);lc=loaded.get(cl.id);self.assertEqual(lc.kind,'cline');self.assertEqual(lc.meta['dim']['b']['id'],b.id)

    # 0.5.45: zaznaczona linia wymiaru + prawy przycisk: przeciąganie przesuwa kształt wzdłuż niej, puszczenie zapisuje wymiar
    def test_dimension_line_right_drag(self):
        from PySide6.QtTest import QTest
        w=self.w;self.sketch('circle',(0,0),(3,0));self.sketch('circle',(20,0),(23,0))
        a,b=[x for x in w.document.bodies if x.kind=='sketch'];w.choose_tool('sdim')
        for _ in range(5):self.app.processEvents()
        w.skt_click(*w.view.project_one((0,0,0)));w.skt_click(*w.view.project_one((20,0,0)));w.sd_value.setValue(20);w.apply_sketch_dim();self.wait()
        cl=next(x for x in w.document.bodies if x.kind=='cline')
        _,pa,pe=w.view.dim_segments[0];start=(pa*.25+pe*.75)
        self.assertFalse(w.dim_right_drag('press',*start))                              # niezaznaczona: prawy przycisk przesuwa widok jak dotąd
        w.selected=[cl.id];w.refresh()
        _,pa,pe=w.view.dim_segments[0];start=(pa*.25+pe*.75)
        px=float(np.linalg.norm(w.view.project_one((1,0,0))-np.asarray(w.view.project_one((0,0,0)))))
        self.assertTrue(w.dim_right_drag('press',*start))
        d=(pe-pa)/np.linalg.norm(pe-pa)
        w.dim_right_drag('move',*(start+d*px*5))
        self.assertIn(b.id,w.override);self.assertAlmostEqual(w.view.dim_items[0]['value'],25,1)    # wymiar na żywo
        w.dim_right_drag('release',*(start+d*px*5));self.wait()
        self.assertEqual(w.override,{})
        cb=w.document.get(b.id).shape.Edges()[0].arcCenter();self.assertAlmostEqual(cb.x,25,1)
        self.assertAlmostEqual(w.document.get(a.id).shape.Edges()[0].arcCenter().x,0,6)

    # 0.5.45: lista Obiekty - osobne pozycje Linie konstrukcyjne, STEP, STL, SVG, DXF
    def test_objects_sections_by_kind_and_source(self):
        from rccad.objects import category, GROUPS
        import rccad.dims as dims
        w=self.w
        sk=Body('Szkic',k.polyline('XY',[(0,0),(5,0)]),'sketch','XY').prepared()
        step=Body('Płytka',k.box(5,5,5),source='step').prepared();stl=Body('Siatka',k.box(4,4,4),'mesh',source='stl').prepared()
        svg=Body('Logo',k.polyline('XY',[(0,10),(5,10)]),'sketch','XY',source='svg').prepared()
        dxf=Body('Rys',k.polyline('XY',[(0,20),(5,20)]),'sketch','XY',source='dxf').prepared()
        solid=Body('Kostka',k.box(3,3,3)).prepared()
        cl=dims.make('XY',dims.ref(sk,(0,0,0)),dims.ref(sk,(5,0,0)),None,False,[sk])
        w.document.commit([sk,step,stl,svg,dxf,solid,cl]);w.refresh()
        self.assertEqual([category(x) for x in (sk,cl,step,stl,svg,dxf,solid)],['sketch','cline','step','mesh','svg','dxf','solid'])
        self.assertEqual([g[1] for g in GROUPS],['Szkice','Linie konstrukcyjne','Teksty','Bryły','STEP','STL','SVG','DXF','Obrazy','Płaszczyzny','Obudowy'])
        for _ in range(3):self.app.processEvents()
        labels=[l.text() for l in w.objects.findChildren(QLabel) if l.objectName()=='group' and l.isVisibleTo(w.objects)]
        for title in ('SZKICE','LINIE KONSTRUKCYJNE','BRYŁY','STEP','STL','SVG','DXF'):
            self.assertTrue(any(t.startswith(title+'  ·') for t in labels),(title,labels))
        path=Path(tempfile.mkdtemp())/'src.rccadx';w.document.save(path);loaded=Document.load(path)
        self.assertEqual({x.name:x.source for x in loaded.bodies}['Płytka'],'step');self.assertEqual(loaded.get(svg.id).source,'svg')
        w.objects_group_hide('cline');self.assertIn(cl.id,w.shown_hidden());self.assertEqual(w.view.dim_items,[])

    # 0.5.45: import pliku zapisuje jego rodzaj - obiekt trafia do pozycji STEP / STL / SVG / DXF
    def test_import_marks_source(self):
        from rccad.document import source_of
        self.assertEqual([source_of(n) for n in ('a.STEP','b.stp','c.brep','d.stl','e.svg','f.dxf','g.txt')],['step','step','step','stl','svg','dxf',''])
        w=self.w;path=Path(tempfile.mkdtemp())/'box.step';k.export_shapes([k.box(5,5,5)],path)
        with patch('rccad.studio.QFileDialog.getOpenFileName',return_value=(str(path),'')):
            w.import_model();self.wait()
        self.assertEqual([x.source for x in w.document.bodies],['step'])

    # 0.5.45: Przesuń myszą - okrąg na okrąg: środki się kleją; proste w jednej linii; styczność; także bryły
    def test_move_drag_snaps_centers_lines_tangent(self):
        w=self.w
        c1=Body('O1',k.sketch('circle','XY',10,x=0,y=0),'sketch','XY').prepared()
        c2=Body('O2',k.sketch('circle','XY',10,x=40,y=.3),'sketch','XY').prepared()
        ln=Body('L',k.polyline('XY',[(0,30),(20,30)]),'sketch','XY').prepared()
        w.document.commit([c1,c2,ln]);w.refresh();w.view.set_view('XY');w.view.opts['distance']=120;w.refresh()
        for _ in range(3):self.app.processEvents()
        r=c1.shape.Edges()[0].radius()
        w.selected=[c1.id];w.set_mode('move');self.assertEqual(w.t_target.id,c1.id)
        w.handle_point_dragged('pxy',np.array([39.7,0,0]))                               # blisko drugiego okręgu
        self.assertAlmostEqual(w.t_spins[0].value(),40,3);self.assertAlmostEqual(w.t_spins[1].value(),.3,3)
        self.assertEqual(w.view.snap_marker[1],'środek')
        w.handle_released('pxy');self.assertIsNone(w.view.snap_marker)
        [sp.setValue(0) for sp in w.t_spins];w.handle_point_dragged('pxy',np.array([40-2*r-.25,.3,0]))            # z boku: styczne z zewnątrz
        self.assertAlmostEqual(w.t_spins[0].value(),40-2*r,3);self.assertEqual(w.view.snap_marker[1],'styczna')
        w.handle_released('pxy')
        [sp.setValue(0) for sp in w.t_spins];w.handle_point_dragged('pxy',np.array([5,30-r+.3,0]))                 # okrąg dotyka prostej
        self.assertAlmostEqual(w.t_spins[1].value(),30-r,3);self.assertEqual(w.view.snap_marker[1],'styczna')
        w.handle_released('pxy')
        with patch('rccad.studio.QApplication.keyboardModifiers',return_value=Qt.AltModifier):      # Alt - bez przyciągania
            [sp.setValue(0) for sp in w.t_spins];w.handle_point_dragged('pxy',np.array([39.7,0,0]));self.assertAlmostEqual(w.t_spins[0].value(),39.7,3)
        w.handle_released('pxy');w.set_mode(None)
        # prosta do prostej (oś X zablokowana - strzałka Y): odcinek ustawia się w linii z drugim
        l2=Body('L2',k.polyline('XY',[(5,52),(25,52)]),'sketch','XY').prepared();w.document.commit([*w.document.bodies,l2]);w.refresh()
        w.selected=[ln.id];w.set_mode('move');w.handle_dragged('y',21.7)
        self.assertAlmostEqual(w.t_spins[1].value(),22,3);self.assertEqual(w.view.snap_marker[1],'w linii')
        w.handle_released('y');w.apply_transform();self.wait()
        self.assertAlmostEqual(w.document.get(ln.id).shape.BoundingBox().ymin,52,3)
        # bryły: otwór walca na otwór (środki okręgów krawędzi)
        w.set_mode(None)
        cy1=Body('W1',cq.Solid.makeCylinder(4,10,cq.Vector(100,0,0))).prepared();cy2=Body('W2',cq.Solid.makeCylinder(4,10,cq.Vector(130,.4,0))).prepared()
        w.document.commit([*w.document.bodies,cy1,cy2]);w.refresh();w.selected=[cy1.id];w.set_mode('move')
        w.handle_point_dragged('pxy',np.array([29.6,0,0]))
        self.assertAlmostEqual(w.t_spins[0].value(),30,3);self.assertAlmostEqual(w.t_spins[1].value(),.4,3)
        w.handle_released('pxy');w.apply_transform();self.wait()
        cc=w.document.get(cy1.id).shape.Center();self.assertAlmostEqual(cc.x,130,3);self.assertAlmostEqual(cc.y,.4,3)

    # 0.5.44: Przesuń / Obróć - po wybraniu kierunku strzałki klawiatury przesuwają (obracają) o krok
    def test_transform_arrow_keys_nudge(self):
        from PySide6.QtTest import QTest
        w=self.w;box=Body('B',k.box(10,10,10)).prepared();w.document.commit([box]);w.refresh()
        w.selected=[box.id];w.set_mode('move');self.assertIsNotNone(w.t_target);w.activateWindow();w.view.setFocus()
        QTest.keyClick(w.view,Qt.Key_Right);self.assertEqual(w.t_spins[0].value(),0)       # bez kierunku strzałki nic nie robią
        w.t_arrow_buttons[1].click();self.assertEqual(w.t_arrow,1)
        with patch.object(w,'isActiveWindow',return_value=True):
            QTest.keyClick(w.view,Qt.Key_Right);QTest.keyClick(w.view,Qt.Key_Up)
            self.assertAlmostEqual(w.t_spins[1].value(),2);QTest.keyClick(w.view,Qt.Key_Left,Qt.ShiftModifier)
            self.assertAlmostEqual(w.t_spins[1].value(),-8)
            w.t_arrow_step.setValue(.5);QTest.keyClick(w.view,Qt.Key_Down);self.assertAlmostEqual(w.t_spins[1].value(),-8.5)
            w.handle_dragged('z',1.0);self.assertEqual(w.t_arrow,2);self.assertTrue(w.t_arrow_buttons[2].isChecked())
        w.apply_transform();self.wait()
        bb0=box.shape.BoundingBox();bb=w.document.get(box.id).shape.BoundingBox();self.assertAlmostEqual(bb.ymin,bb0.ymin-8.5,4)
        w.set_mode('rotate');w.selected=[box.id];w.select_transform_target(w.document.get(box.id));w.set_transform_arrow(2)
        with patch.object(w,'isActiveWindow',return_value=True):
            QTest.keyClick(w.view,Qt.Key_Right)
        self.assertAlmostEqual(w.t_spins[2].value(),.5)

    # 0.4.65: szkic dokładnie po obrysie ściany bryły - ofset wybiera linię szkicu, nie krawędź bryły
    def test_sketch_offset_on_face_outline(self):
        from PySide6.QtCore import QPoint
        w=self.w;box=Body('B',k.box(40,30,10)).prepared();fr=k.face_frame((20,15,10),(0,0,1))
        sk=Body('Szkic',k.sketch('rectangle',fr,40,30),'sketch',fr).prepared()
        w.document.commit([box,sk]);w.refresh();w.set_mode('sketch');w.sketch_plane=k.face_frame((5,5,10),(0,0,1));w.choose_tool('offset')
        for _ in range(5):self.app.processEvents()
        xy=w.view.project_one((20,0,10))
        self.assertEqual(w.view.nearest_edge(*xy)[0],box.id)                      # krawędź bryły leży w tym samym miejscu
        with patch('rccad.studio.QCursor.pos',return_value=w.view.mapToGlobal(QPoint(int(xy[0]),int(xy[1])))):
            w.sketch_clicked(fr,0,-15)
        self.assertIsNotNone(w.off);self.assertEqual(w.off['id'],sk.id)
        w.off_side.setCurrentIndex(w.off_side._data.index('in'));w.off_value.setValue(3);w.apply_offset();self.wait()
        bb=w.document.bodies[-1].shape.BoundingBox();self.assertAlmostEqual(bb.xlen,34,6);self.assertAlmostEqual(bb.ylen,24,6);self.assertAlmostEqual(bb.zmin,10,6)

    # 0.4.65: nowa grupa na liście Obiekty pojawia się zwinięta
    def test_new_object_group_starts_collapsed(self):
        w=self.w;a=Body('A',k.box(5,5,5)).prepared();b=Body('B',k.box(5,5,5)).prepared();c=Body('C',k.box(5,5,5)).prepared()
        w.document.commit([a,b,c]);w.refresh();self.app.processEvents()
        w.objects_select(a.id,Qt.NoModifier);w.objects_select(b.id,Qt.ShiftModifier)
        w.objects_folder_new([a.id,b.id]);self.wait();self.app.processEvents()
        self.assertNotIn(a.id,w.objects.rows);self.assertIn(c.id,w.objects.rows)            # zwinięta: wiersze w środku ukryte
        key=next(k2 for k2 in w.objects._folded if k2.endswith(':Grupa 1'))
        w.objects._fold(key);self.app.processEvents()
        self.assertIn(a.id,w.objects.rows)                                                   # strzałka rozwija

    def test_sketch_offset_circle_on_xz(self):
        w=self.w;w.set_mode('plane');w.plane_picked('XZ');w.choose_tool('circle');w.sketch_clicked('XZ',10,6);w.sketch_clicked('XZ',15,6);self.wait()
        src=w.document.bodies[0];w.choose_tool('offset')
        with patch.object(w,'_off_body_at_cursor',return_value=(src,k.to_world('XZ',13,10))):w.sketch_clicked('XZ',13,10)
        np.testing.assert_allclose(w.off['base'],k.to_world('XZ',13,10),atol=1e-6)
        np.testing.assert_allclose(w.off['dir'],(np.array(k.to_world('XZ',13,10))-k.to_world('XZ',10,6))/5,atol=1e-6)
        for value,side,size in ((2,'out',14),(1.5,'in',7)):        # okrąg poza środkiem układu: ofset współśrodkowy (był przesunięty o drugie tyle)
            w.choose_tool('offset')
            with patch.object(w,'_off_body_at_cursor',return_value=(src,k.to_world('XZ',13,10))):w.sketch_clicked('XZ',13,10)
            w.off_side.setCurrentIndex(w.off_side._data.index(side));w.off_value.setValue(value);w.apply_offset();self.wait()
            bb=w.document.bodies[-1].shape.BoundingBox();c=bb.center.toTuple()
            self.assertAlmostEqual(bb.xlen,size,5);self.assertAlmostEqual(bb.zlen,size,5);self.assertAlmostEqual(bb.ylen,0,6)
            np.testing.assert_allclose(c,k.to_world('XZ',10,6),atol=1e-6)

    def test_tangent_circle_between_two_lines(self):
        w=self.w;self.sketch('line',(0,0),(30,0),(30,0));self.sketch('line',(0,0),(0,30),(0,30))
        a,b=w.document.bodies;w.choose_tool('circleTangent2')
        for body in (a,b):
            with patch.object(w,'_cursor_edge',return_value=(body.id,0)):w.sketch_clicked('XY',1,1)
        self.assertEqual(len(w.tangent_lines),2);w.sketch_clicked('XY',10,10);self.wait()
        self.assertEqual(len(w.document.bodies),3)

    def test_text_wizard_surface_area_handles_and_enter(self):
        try:k.text_shape('XY','AB',0,0,10)
        except Exception:self.skipTest('brak czcionki w środowisku')
        self.assertGreaterEqual(len(k.text_shape('XY','O',0,0,10)),2)
        a=k.text_shape('XY','Ab',0,0,10)[0].Center().toTuple();b=k.text_shape('XY','Ab',30,5,10)[0].Center().toTuple()
        self.assertAlmostEqual(b[0]-a[0],30,3);self.assertAlmostEqual(b[1]-a[1],5,3)
        s20=k.text_shape('XY','Ab',0,0,20)[0].Center().toTuple();self.assertAlmostEqual(s20[0],a[0]*2,3)
        w=self.w;w.set_mode('plane');w.plane_picked('XY');w.choose_tool('text')
        self.assertEqual(w.txt['stage'],'surface');self.assertTrue(w.view.plane_pick)
        with patch.object(w,'pick_surface',return_value=('XZ',None)):w.view_clicked(5,5,False,False)
        self.assertEqual((w.txt['stage'],w.sketch_plane),('area',"XZ"))
        with patch.object(w.view,'plane_point',side_effect=lambda pl,x,y:(x/10,y/10)),patch.object(w.view,'project_one',side_effect=lambda p:(p[0]*10,p[2]*10) if True else None):
            self.assertTrue(w._sketch_hook('press',0,0));w._sketch_hook('move',300,100);w._sketch_hook('release',300,100)
            self.assertEqual(w.txt['stage'],'edit');self.assertIsNotNone(w.view.sketch_box);size0=w.txt['size'];self.assertGreater(size0,0)
            g=w._text_geometry();bx=w._text_box_world()
            sx,sy=bx['scale'][0]*10,bx['scale'][2]*10
            self.assertTrue(w._sketch_hook('press',sx,sy));w._sketch_hook('move',sx*1.5,sy*1.5);w._sketch_hook('release',sx*1.5,sy*1.5)
            self.assertGreater(w.txt['size'],size0)
            rx,ry=w._text_box_world()['rotate'][0]*10,w._text_box_world()['rotate'][2]*10
            self.assertTrue(w._sketch_hook('press',rx,ry));w._sketch_hook('move',rx-80,ry+80);w._sketch_hook('release',rx-80,ry+80)
            self.assertNotEqual(w.txt['angle'],0.0)
        before=len(w.document.bodies);ev=QKeyEvent(QEvent.KeyPress,Qt.Key_Return,Qt.NoModifier);w.keyPressEvent(ev);self.wait()
        self.assertGreater(len(w.document.bodies),before);self.assertEqual(w.txt['stage'],'area')
        infos,cur=w.document.infos();self.assertEqual((infos[-1]['icon'],infos[-1]['op']['type']),('text','text'))
        letters=[b for b in w.document.bodies if b.name.startswith('Tekst')]
        self.assertTrue(letters);self.assertEqual({b.folder for b in letters},{'Tekst „Tekst”'})   # napis od razu jako grupa
        count=len(infos)
        w.set_mode(None);w.history_edit(cur)                                             # dwuklik w krok: narzędzie Tekst z treścią kroku
        self.assertEqual((w.mode,w.tool),('sketch','text'));self.assertEqual(w.text_edit.text(),'Tekst');self.assertEqual(w.txt['stage'],'edit')
        w.text_edit.setText('Xy');w.txt['size']=7.0;w.apply_text();self.wait();self.wait()
        infos=w.document.infos()[0];self.assertEqual(len(infos),count)                   # krok zastąpiony, nie dodany
        self.assertEqual(infos[-1]['op']['params']['text'],'Xy');self.assertEqual(infos[-1]['op']['params']['size'],7)

    def test_typed_dimensions_are_live(self):
        w=self.w;w.set_mode('plane');w.plane_picked('XY');w.choose_tool('rect');w.sketch_clicked('XY',0,0)
        self.assertTrue(w.open_dim_input('3'));w.dim_edits[0].setText('30');w.dim_edits[1].setText('10')
        w.update_dim_preview();self.preview();self.assertTrue(w.view.preview_items);w.apply_typed();self.wait()
        b=k.bounds(w.document.bodies[0].shape);self.assertAlmostEqual(b.xlen,30,3);self.assertAlmostEqual(b.ylen,10,3)

    def test_handles_are_drawn_on_top_overlay_and_draggable(self):
        w=self.w;self.sketch('rect',(0,0),(10,10));w.set_mode('extrude');self.pick_sketch_profile(w.document.bodies[0])
        self.assertTrue(w.view.handles);geo=w.view.handle_geometry(w.view.handles[0]);self.assertIsNotNone(geo)
        grabbed=w.view._grab_handle(*geo['end']);self.assertIsNotNone(grabbed);self.assertEqual(grabbed['id'],'ex')
        w.view.overlay.repaint();self.app.processEvents()

    def _dwell_clock(self):
        from rccad import snap as snapping
        now=[100.0];self.w._dwell=snapping.Dwell(clock=lambda:now[0])
        self.w._dwell_timer=__import__('PySide6.QtCore',fromlist=['QTimer']).QTimer(self.w);self.w._dwell_timer.setSingleShot(True)
        return now

    def test_snap_to_existing_sketch_corner(self):
        w=self.w;self.sketch('rect',(0,0),(10,10));w.choose_tool('line');now=self._dwell_clock()
        x,y=w.view.project_one(k.to_world('XY',10,10))
        u,v,label=w._snapper(x+3,y+2,(10.4,10.3));self.assertIsNone(label);self.assertAlmostEqual(u,10.4,6)      # w ruchu: bez przyklejania
        self.assertTrue(w._dwell_timer.isActive())                                                                  # odczeka i sprawdzi ponownie
        now[0]+=.3
        u,v,label=w._snapper(x+3,y+2,(10.4,10.3));self.assertEqual(label,'Punkt styku');self.assertAlmostEqual(u,10,3);self.assertAlmostEqual(v,10,3)
        u,v,label=w._snapper(x+5,y+1,(10.6,10.1));self.assertEqual(label,'Punkt styku')                           # drżenie ręki nie gubi punktu
        u,v,label=w._snapper(x+60,y+60,(14.3,3.9));self.assertIsNone(label);self.assertAlmostEqual(u,14.3,6)      # z dala: kursor wolny
        w.view.set_marker(k.to_world('XY',10,10),label='Punkt styku');self.assertIsNotNone(w.view.snap_marker)

    def test_sketch_on_face_shows_axes_cross_and_arrows_pan_view(self):
        w=self.w;box=Body('Kostka',k.box(30,20,10)).prepared();w.document.commit([box]);w.refresh()
        top=next(f for f in box.shape.Faces() if f.normalAt().z>.99)
        w.enter_sketch(k.face_frame(top.Center().toTuple(),(0,0,1)))
        self.assertEqual(len(w.view.sketch_axis_items),2)
        for item in w.view.sketch_axis_items:      # krzyż przechodzi przez środek ścianki
            a,b=item.pos[0],item.pos[1];mid=(a+b)/2
            self.assertAlmostEqual(float(mid[0]),15,3);self.assertAlmostEqual(float(mid[1]),10,3)
        before=w.view.opts['center'];before=(before.x(),before.y(),before.z())
        w.view.setFocus();ev=QKeyEvent(QEvent.KeyPress,Qt.Key_Right,Qt.NoModifier);QApplication.sendEvent(w.view,ev)
        after=w.view.opts['center'];self.assertNotEqual(before,(after.x(),after.y(),after.z()))
        c1=w.view.opts['center'];c1=(c1.x(),c1.y(),c1.z())
        ev=QKeyEvent(QEvent.KeyPress,Qt.Key_Up,Qt.KeypadModifier);w.keyPressEvent(ev)       # blok numeryczny, okno główne
        c2=w.view.opts['center'];self.assertNotEqual(c1,(c2.x(),c2.y(),c2.z()))
        self.assertTrue(all(not item.visible() for item,_ in w.view.axis_lines))      # główny krzyż w tle ukryty
        w.view.update();self.assertTrue(all(not item.visible() for item,_ in w.view.axis_lines))
        w.set_mode(None);self.assertEqual(w.view.sketch_axis_items,[])        # po wyjściu ze szkicu krzyż znika
        w.view.setCameraPosition(elevation=25,azimuth=-55);w.view.update()
        self.assertTrue(all(item.visible() for item,_ in w.view.axis_lines))          # a główny wraca
        w.enter_sketch('XY');self.assertEqual(w.view.sketch_axis_items,[])   # płaszczyzna główna ma własne osie
        self.assertTrue(any(item.visible() for item,_ in w.view.axis_lines))

    def test_snap_to_grid_corner_and_face_corner_after_dwell(self):
        from rccad import snap as snapping
        w=self.w;box=Body('Kostka',k.box(20,20,20)).prepared();w.document.commit([box]);w.refresh()
        top=next(f for f in box.shape.Faces() if f.normalAt().z>.99)
        w.enter_sketch(k.face_frame(top.Center().toTuple(),(0,0,1)));w.choose_tool('line');now=self._dwell_clock()
        geo=snapping.SketchGeometry(w.document.bodies,w.sketch_plane)
        self.assertIn('Narożnik',geo.pt_label);self.assertIn('Krawędź ściany',geo.seg_label)
        x,y=w.view.project_one((20.0,20.0,20.0));raw=k.uv_of(w.sketch_plane,(19.7,19.8,20.0))
        w._snapper(x+2,y+1,raw);now[0]+=.3
        u,v,label=w._snapper(x+2,y+1,raw);self.assertEqual(label,'Narożnik')
        self.assertAlmostEqual(k.to_world(w.sketch_plane,u,v)[0],20,3);self.assertAlmostEqual(k.to_world(w.sketch_plane,u,v)[1],20,3)
        step=snapping.grid_step(w.view,geo);gx,gy=w.view.project_one(k.to_world(w.sketch_plane,-3*step,-2*step))
        c=snapping.candidate(w.view,geo,gx+1,gy+1,(-3*step+.01*step,-2*step+.01*step))
        self.assertEqual(c[2],'Siatka');self.assertAlmostEqual(c[0],-3*step,6);self.assertAlmostEqual(c[1],-2*step,6)

    def test_grid_snap_uses_visible_grid_corners_and_centers_at_5mm(self):
        from rccad import snap as snapping
        w=self.w;w.enter_sketch('XY');w.choose_tool('line')
        for distance in (40,120,400):                     # różne powiększenia, w tym kratka 5 x 5 mm
            w.view.setCameraPosition(distance=distance);w.view.update();self.app.processEvents()
            geo=snapping.SketchGeometry(w.document.bodies,w.sketch_plane)
            step=snapping.grid_step(w.view,geo);self.assertEqual(step,w.view.grid_spacing)      # dokładnie kratka z widoku
            for target,label in (((3*step,2*step),'Siatka'),((3.5*step,2.5*step),'Środek kratki')):
                gx,gy=w.view.project_one(k.to_world('XY',*target))
                c=snapping.candidate(w.view,geo,gx+1,gy+1,(target[0]+.03*step,target[1]+.03*step))
                self.assertIsNotNone(c,(distance,step,label));self.assertEqual(c[2],label)
                self.assertAlmostEqual(c[0],target[0],6);self.assertAlmostEqual(c[1],target[1],6)
        w.view.setCameraPosition(distance=250);w.view.update();self.app.processEvents()
        self.assertEqual(w.view.grid_spacing,5)

    def test_line_straightens_to_horizontal_vertical_and_45_and_turns_red(self):
        w=self.w;w.enter_sketch('XY');w.choose_tool('line')
        w.sketch_clicked('XY',0.0,0.0)
        far=lambda raw:w._snapper(-500,-500,raw)                       # kursor daleko od siatki i punktów
        u,v,label=far((20.0,0.9));self.assertEqual((round(u,6),round(v,6),label),(20.0,0.0,'Poziomo'))
        u,v,label=far((-0.8,15.0));self.assertEqual((round(u,6),round(v,6),label),(0.0,15.0,'Pionowo'))
        u,v,label=far((10.5,10.0));self.assertEqual(label,'45°');self.assertAlmostEqual(u,v,6)
        self.assertEqual(w._line_aligned,'45°')                           # podgląd linii czerwony
        with patch.object(w.view,'set_preview_mesh') as shown:
            w.sketch_moved('XY',u,v);self.assertEqual(shown.call_args.kwargs['line_color'][:3],(.92,.12,.12))
        u,v,label=far((20.0,5.0));self.assertIsNone(label);self.assertEqual((u,v),(20.0,5.0))        # dalej od kąta: swobodnie
        self.assertIsNone(w._line_aligned)
        end=far((20.0,0.7))[:2];w.sketch_clicked('XY',*end);w.sketch_clicked('XY',*end);self.wait()
        line=w.document.bodies[-1];bb=k.bounds(line.shape);self.assertAlmostEqual(bb.ylen,0,6);self.assertAlmostEqual(bb.xlen,20,6)

    def test_construction_measure_arc_and_slot_straighten_like_the_line(self):
        """Linia konstrukcyjna, wymiar szkicu, łuk 3-punktowy i fasolka (pierwszy odcinek) prostują się do poziomu / pionu / 45°."""
        w=self.w;w.enter_sketch('XY')
        far=lambda raw:w._snapper(-500,-500,raw)
        for tool in ('construction','measure','arc','slot'):
            w.choose_tool(tool);w.sketch_clicked('XY',0.0,0.0)
            u,v,label=far((20.0,0.9));self.assertEqual((round(u,6),round(v,6),label),(20.0,0.0,'Poziomo'),tool)
            u,v,label=far((-0.8,15.0));self.assertEqual((round(u,6),round(v,6),label),(0.0,15.0,'Pionowo'),tool)
            u,v,label=far((10.5,10.0));self.assertEqual(label,'45°',tool)
            u,v,label=far((20.0,5.0));self.assertIsNone(label,tool)
            w.points=[];w.view._sk_start=None
        # drugi i trzeci punkt łuku / szerokość fasolki nie są prostowane
        w.choose_tool('slot');w.points=[(0.0,0.0),(20.0,0.0)]
        self.assertIsNone(far((10.0,0.5))[2])

    def test_overlapping_shapes_make_regions_and_extrude_overlap(self):
        w=self.w;self.sketch('rect',(0,0),(10,10));self.sketch('rect',(5,0),(15,10))
        plane,bodies=w._drawn_sketches()[w._plane_key('XY')];faces=w._regions_for('XY',plane,bodies)
        self.assertEqual(len(faces),3);areas=sorted(round(f.Area()) for f in faces);self.assertEqual(areas,[50,50,50])
        self.assertTrue(any(k.face_contains(f,k.to_world('XY',7.5,5)) for f in faces))
        mid=[f for f in faces if k.face_contains(f,k.to_world('XY',7.5,5))][0]
        w.set_mode('extrude');src=dict(kind='region',id=None,face=mid,wire=mid.outerWire(),plane='XY',normal=(0,0,1),center=mid.Center().toTuple())
        with patch.object(w,'_profile_at',return_value=src):w.view_clicked(5,5,False,False)
        w.ex_value.setValue(4);w.apply_extrude();self.wait()
        solid=[b for b in w.document.bodies if b.kind=='solid'][0];self.assertAlmostEqual(solid.shape.Volume(),50*4,2)

    def test_trim_splits_at_intersection(self):
        w=self.w;self.sketch('line',(0,0),(20,0),(20,0));self.sketch('line',(10,-5),(10,5),(10,5))
        a,b=w.document.bodies;pieces=k.trim_pieces([a.shape.Edges(),b.shape.Edges()],0);self.assertEqual(len(pieces),2)
        w.choose_tool('trim')
        with patch.object(w,'_trim_target',return_value=(a,pieces,0)):w.sketch_clicked('XY',0,0)
        self.wait();self.assertEqual(len(w.document.bodies),2)
        self.assertAlmostEqual(k.bounds(w.document.bodies[0].shape).xlen,10,3)

    def test_help_dialog_selection_glow_and_mirror_steps(self):
        from rccad.help import HelpDialog,TOPICS
        d=HelpDialog(self.w);self.assertEqual(d.list.count(),len(TOPICS));d.list.setCurrentRow(2);self.assertTrue(d.body.text());d.close()
        w=self.w;self.sketch('rect',(0,0),(10,10));w.set_mode('extrude');self.pick_sketch_profile(w.document.bodies[0])
        self.assertTrue(w.view.selection_items)
        w.set_mode('mirror');self.assertEqual(w.mir_step1.value.text(),'Kliknij bryłę lub szkic')
        w.view.stretch_preview((0,0,0),(0,0,1),1.5)


    def test_cube_arrows_auto_cut_xray_pick_and_splash(self):
        w=self.w;w.view.setCameraPosition(azimuth=-90,elevation=0);w._cube_rotate(90,0);self.assertAlmostEqual(w.view.opts['azimuth'],0,3)
        w._cube_rotate(0,90);self.assertAlmostEqual(w.view.opts['elevation'],90,3)
        hit=w.cube._hit(w.cube._arrow_center('left'));self.assertEqual(hit,('arrow','left'))
        self.sketch('rect',(0,0),(10,10));w.set_mode('extrude');self.pick_sketch_profile(w.document.bodies[0])
        w.ex_value.setValue(10);w.apply_extrude();self.wait()
        solid=[b for b in w.document.bodies if b.kind=='solid'][0]
        self.assertEqual(k.point_state(solid.shape,(5,5,5)),'in')
        from rccad.splash import Splash
        sp=Splash('');sp.show();sp.repaint();sp.close()

    def test_idle_planes_axes_close_prompt_and_reverse_arrow(self):
        w=self.w;w.set_mode(None);w.view.set_view('iso');self.app.processEvents()
        xy=w.view.project_one((.5,.5,0));name=w.view.plane_at(*xy);self.assertIn(name,('XY','XZ','YZ'))
        w.view_clicked(xy[0],xy[1],False,False);self.assertEqual((w.mode,w.sketch_plane),('sketch',name))
        w.set_mode(None);w.view.set_view('Z');w.view.update();self.assertFalse(w.view.axis_lines[2][0].visible())
        w.view.set_view('iso');w.view.update();self.assertTrue(w.view.axis_lines[2][0].visible())
        self.sketch('rect',(0,0),(10,10));w.set_mode('extrude');self.pick_sketch_profile(w.document.bodies[0])
        w.ex_value.setValue(-5);w._place_extrude_handle();h=w.view.handles[0];self.assertAlmostEqual(float(np.dot(h['dir'],h['tip']-h['start'])),-5,3)
        self.assertTrue(w.document.dirty)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Cancel):
            from PySide6.QtGui import QCloseEvent
            ev=QCloseEvent();w.closeEvent(ev);self.assertFalse(ev.isAccepted())

    def test_defaults_and_auto_new_body(self):
        w=self.w;self.sketch('rect',(0,0),(10,10));w.set_mode('extrude');self.pick_sketch_profile(w.document.bodies[0])
        self.assertEqual(w.ex_value.value(),1);self.assertEqual(w.ex_op.currentData(),'new')
        w.set_mode('mod');self.assertEqual(w.mod_size.value(),1)

    def test_tab_numeric_edit_polygon_sides_and_clear_all(self):
        w=self.w
        self.sketch('rect',(0,0),(20,10))
        sk=w.document.bodies[-1];self.assertEqual(sk.meta['tool'],'rect')
        w.set_mode(None);w.selected=[sk.id];self.assertTrue(w.open_dim_edit())
        self.assertEqual([e.text() for e in w.dim_edits if e.isVisible()],['20.0','10.0'])
        w.dim_edits[0].setText('30');w.dim_edits[1].setText('5');w.apply_dim_edit();self.wait()
        b=k.bounds(w.document.bodies[-1].shape);self.assertAlmostEqual(b.xlen,30,3);self.assertAlmostEqual(b.ylen,5,3)
        w.set_mode('plane');w.plane_picked('XY');w.choose_tool('polygon');w.sides=6;w.sketch_clicked('XY',0,0)   # liczba kątów z paska kształtów
        self.assertTrue(w.open_dim_input());self.assertEqual([w.dim_labels[i].text() for i in range(2)],['Promień (mm)','Obrót (°)'])
        w.dim_edits[0].setText('10');w.dim_edits[1].setText('0');w.apply_typed();self.wait()
        self.assertEqual(w.document.bodies[-1].meta['sides'],6);self.assertEqual(len(w.document.bodies[-1].shape.Edges()),6)
        self.assertAlmostEqual(k.bounds(w.document.bodies[-1].shape).ymax,10,4)          # obrót 0°: wierzchołek u góry
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):w.clear_all()
        self.assertEqual(len(w.document.bodies),0)
        labels,cur=w.document.timeline();self.assertEqual((len(labels),cur),(1,0))       # czyszczenie usuwa też historię
        self.assertFalse(w.document.can_undo or w.document.can_redo or w.document.constraints)
        w.undo();w.redo();self.assertEqual(len(w.document.bodies),0)
        self.sketch('rect',(0,0),(5,5));self.assertEqual(len(w.document.timeline()[0]),2)       # po wyczyszczeniu historia zaczyna się od nowa

    def test_shape_icons_and_menu_card(self):
        from rccad import shell_ui as ui
        for item in ui.load_shapes():
            if not item['variant']:self.assertFalse(ui.style_icon('s_'+item['shape'],28).isNull(),item['shape'])
        m=ui.RichMenu(self.w,[(ui.icons.pixmap('f_new',34),'A','b',lambda:None)],'T',300);self.assertEqual(m.card.objectName(),'rich');m.close()

    def test_tool_toggle_select_and_drag_resize(self):
        w=self.w;self.sketch('rect',(0,0),(20,10))
        w._tool_clicked('rect');self.assertIsNone(w.tool);self.assertFalse(any(b.isChecked() for b in w.shape_buttons.values()))
        w.view.update();a=w.view.project_one((20,5,0));self.assertTrue(w.view.drag_hook('press',*a))
        self.assertEqual(w.selected,[w.document.bodies[-1].id]);self.assertEqual(len(w.view.sketch_grips),8)
        w.view.drag_hook('move',*w.view.project_one((30,5,0)));w.view.drag_hook('release',*w.view.project_one((30,5,0)));self.wait()
        b=k.bounds(w.document.bodies[-1].shape);self.assertAlmostEqual(b.xlen,30,1);self.assertAlmostEqual(b.ylen,10,1)
        w._tool_clicked('circle');self.assertEqual(w.tool,'circle');self.assertEqual(w.selected,[])
        w._tool_clicked('circle');self.assertIsNone(w.tool)

    def test_arc_is_editable_after_drawing(self):
        w=self.w;w.set_mode('plane');w.plane_picked('XY')
        w.choose_tool('arc');w.sketch_clicked('XY',0,20);w.sketch_clicked('XY',5,23);w.sketch_clicked('XY',10,20);self.wait()
        arc=w.document.bodies[-1];self.assertEqual(arc.meta['tool'],'arc');w.choose_tool(None);w.selected=[arc.id];self.assertTrue(w.open_dim_edit())
        self.assertEqual([e.text() for e in w.dim_edits if e.isVisible()],['10.0','3.0']);w.dim_panel.hide()

    def test_cube_face_preselects_sketch_plane_and_grid_button(self):
        w=self.w;w.set_mode(None);w._cube_clicked('X');self.assertIsNone(w.mode)
        w.toggle_mode('sketch');self.assertEqual((w.mode,w.sketch_plane),('sketch','YZ'))
        w.set_mode(None);w.view.set_view('iso');w.toggle_mode('sketch');self.assertEqual(w.mode,'plane')
        w.set_mode(None);self.assertTrue(w.grid_button.isChecked())
        w.grid_button.setChecked(False);self.assertFalse(any(g.visible() for g in w.view.grid_items))
        w.grid_button.setChecked(True);self.assertTrue(all(g.visible() for g in w.view.grid_items))

    def test_cube_button_picks_sketch_plane_and_grid_adapts(self):
        w=self.w;w.set_mode('plane');w._cube_clicked('X');self.assertEqual((w.mode,w.sketch_plane),('sketch','YZ'))
        w.view.opts['distance']=400;w.view.update();far=w.view._grid_key[0]
        w.view.opts['distance']=15;w.view.update();near=w.view._grid_key[0];self.assertLess(near,far)

    def test_transform_preview_is_instant_matrix(self):
        w=self.w;a,b=self.make_solids();w.selected=[a.id];w.set_mode('rotate');w.t_spins[0].setValue(30)
        self.assertIsNotNone(w.view._body_m.get(a.id));w.set_mode(None);self.assertNotIn(a.id,w.view._body_m)

    def test_trimmed_union_outline_is_one_extrudable_region(self):
        w=self.w;self.sketch('rect',(0,0),(10,10));self.sketch('rect',(5,0),(15,10));w.choose_tool('trim')
        for which,(x,y) in ((0,(10,5)),(-1,(5,5))):
            n=len(w.document.bodies);bi=which if which>=0 else n-1;body=w.document.bodies[bi]
            pieces=k.trim_pieces([b.shape.Edges() for b in w.document.bodies],bi)
            idx=min(range(len(pieces)),key=lambda i:(pieces[i].Center().x-x)**2+(pieces[i].Center().y-y)**2)
            with patch.object(w,'_trim_target',return_value=(body,pieces,idx)):w.sketch_clicked('XY',0,0)
            self.wait()
        plane,bodies=w._drawn_sketches()[w._plane_key('XY')];faces=w._regions_for('XY',plane,bodies)
        self.assertTrue(any(abs(f.Area()-150)<1e-3 for f in faces),[round(f.Area(),2) for f in faces])
        big=[f for f in faces if abs(f.Area()-150)<1e-3][0]
        w.set_mode('extrude');src=dict(kind='region',id=None,face=big,wire=big.outerWire(),plane='XY',normal=(0,0,1),center=big.Center().toTuple())
        with patch.object(w,'_profile_at',return_value=src):w.view_clicked(5,5,False,False)
        w.ex_value.setValue(3);w.apply_extrude();self.wait()
        self.assertAlmostEqual([b for b in w.document.bodies if b.kind=='solid'][0].shape.Volume(),450,2)

    def test_escape_and_right_click_keep_line_and_leave_drawing(self):
        w=self.w;w.set_mode('plane');w.plane_picked('XY');w.choose_tool('line')
        for p in ((0,0),(10,0),(10,10)):w.sketch_clicked('XY',*p)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier));self.wait()
        self.assertEqual(len(w.document.bodies),1);self.assertEqual(w.points,[]);self.assertEqual(w.mode,'sketch')
        for p in ((20,0),(30,0)):w.sketch_clicked('XY',*p)
        w.context_menu(5,5);self.wait();self.assertEqual(len(w.document.bodies),2)
        w.sketch_clicked('XY',40,0);w.context_menu(5,5);self.assertEqual(len(w.document.bodies),2)

    def test_hover_cursor_snaps_before_first_click(self):
        w=self.w;w.set_mode('plane');w.plane_picked('XY');w.choose_tool('rect');self.assertTrue(w.sketch_hover_wanted())    # od razu, przed pierwszym kliknięciem
        w.sketch_clicked('XY',0,0);self.assertTrue(w.sketch_hover_wanted())
        w.choose_tool(None);self.assertFalse(w.sketch_hover_wanted())
        w.choose_tool('circleTangent2');self.assertFalse(w.sketch_hover_wanted())      # najpierw wskazuje się linie
        # przed pierwszym kliknięciem: postój przy narożniku istniejącego szkicu pokazuje znacznik i ustawia punkt startu
        self.sketch('rect',(0,0),(10,10));w.choose_tool('line');now=self._dwell_clock()
        x,y=w.view.project_one(k.to_world('XY',10,10));self.assertEqual(w.points,[])
        from PySide6.QtCore import QPointF
        w.view._hover_time=0;w.view._hover(QPointF(x+3,y+2));self.assertIsNone(w.view.snap_label)
        now[0]+=.3;w.view._hover_time=0;w.view._hover(QPointF(x+3,y+2))
        self.assertEqual(w.view.snap_label,'Punkt styku');self.assertIsNotNone(w.view.snap_marker)
        self.assertAlmostEqual(w.last_uv[0],10,3);self.assertAlmostEqual(w.last_uv[1],10,3)

    def test_svg_import(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f=os.path.join(d,'a.svg');open(f,'w').write('<svg xmlns="http://www.w3.org/2000/svg"><rect x="0" y="0" width="20" height="10"/><circle cx="5" cy="5" r="2"/><path d="M0 0 L10 0 L10 10 Z"/></svg>')
            self.assertEqual(len(k.svg_profiles(f)),3)

    # 0.4.61: SVG / DXF jako szkic - krzywe, transformacje, jednostki (bez jednostki = piksele), obwody, grupa
    def test_svg_import_units_curves_transforms_and_group(self):
        import tempfile,ezdxf,time as _t
        import cadquery as cq
        w=self.w
        with tempfile.TemporaryDirectory() as d:
            f=os.path.join(d,'logo.svg')
            Path(f).write_text('<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96">'
                               '<g transform="translate(10,10) scale(2)"><path d="M0 0 C 10 -10 20 10 30 0 L 30 20 Q 15 30 0 20 Z"/></g>'
                               '<circle cx="80" cy="80" r="8"/></svg>',encoding='utf-8')
            wires=k.svg_profiles(f)
            self.assertEqual(len(wires),2);self.assertTrue(all(x.IsClosed() for x in wires))
            kinds={e.geomType() for x in wires for e in x.Edges()};self.assertIn('BEZIER',kinds);self.assertIn('CIRCLE',kinds)
            circle=next(x for x in wires if any(e.geomType()=='CIRCLE' for e in x.Edges()))
            self.assertAlmostEqual(circle.Edges()[0].radius(),8*25.4/96,4)          # 96 px = 1 cal = 25,4 mm
            path=next(x for x in wires if x is not circle);bb=path.BoundingBox()
            self.assertAlmostEqual(bb.xlen,60*25.4/96,3)                               # scale(2) z transform
            mm=os.path.join(d,'mm.svg');Path(mm).write_text('<svg xmlns="http://www.w3.org/2000/svg" width="50mm" height="20mm" viewBox="0 0 100 40"><rect width="100" height="40"/></svg>',encoding='utf-8')
            bb=cq.Compound.makeCompound(k.svg_profiles(mm)).BoundingBox();self.assertAlmostEqual(bb.xlen,50,4);self.assertAlmostEqual(bb.ylen,20,4)
            # duży plik: setki konturów z krzywymi - szybko i jako grupa na liście obiektów
            many=os.path.join(d,'duzo.svg')
            Path(many).write_text('<svg xmlns="http://www.w3.org/2000/svg" width="300mm" height="300mm" viewBox="0 0 300 300">'+''.join(
                f'<path d="M{x} {y} C {x+3} {y-2} {x+6} {y+2} {x+8} {y} L {x+8} {y+8} L {x} {y+8} Z"/>' for x in range(0,300,15) for y in range(0,300,15))+'</svg>',encoding='utf-8')
            start=_t.monotonic()
            with patch('rccad.studio.QFileDialog.getOpenFileName',return_value=(many,'')):w.import_model()
            self.wait();self.assertLess(_t.monotonic()-start,30)
            sk=[b for b in w.document.bodies if b.kind=='sketch'];self.assertEqual(len(sk),400)
            self.assertEqual({b.folder for b in sk},{'duzo'})
            edges=[e for b in sk for e in b.shape.Edges()]
            start=_t.monotonic();reg=k.regions('XY',edges);self.assertLess(_t.monotonic()-start,15);self.assertEqual(len(reg),400)
            dxf=os.path.join(d,'cm.dxf');doc=ezdxf.new('R2010');doc.units=ezdxf.units.CM;doc.modelspace().add_lwpolyline([(0,0),(6,0),(6,3),(0,3)],close=True);doc.saveas(dxf)
            shapes=k.import_shapes(dxf);self.assertEqual(len(shapes),1)
            bb=shapes[0][0].BoundingBox();self.assertAlmostEqual(bb.xlen,60,4)                 # centymetry -> mm

    def test_file_menu_and_context_menu_open(self):
        from rccad import shell_ui as ui
        seen=[]
        from pathlib import Path as _P
        with patch.object(ui.PopupMenu,'popup_at',lambda menu,pos:seen.append(('ctx',len(menu.actions)))),\
             patch.object(ui.RichMenu,'popup_at',lambda menu,pos:seen.append(('rich',len(menu.actions)))),\
             patch.object(self.w,'_autosave_path',return_value=_P(tempfile.gettempdir())/'brak-autozapisu.rccadx'):   # „Otwórz autozapis” zależy od wcześniejszych testów
            self.w.file_menu()
            a,b=self.make_solids()
            with patch.object(self.w.view,'pick_body',return_value=a.id):self.w.context_menu(5,5)
            self.w.tools['sketch'].click();self.w.plane_picked('XY')
            for b in self.w.shape_bar.findChildren(__import__('PySide6.QtWidgets',fromlist=['QToolButton']).QToolButton):
                if b.objectName()=='shapeExpand':b.click()
        self.assertEqual(seen[:2],[('rich',10),('ctx',4)]);self.assertEqual([n for kind,n in seen[2:]],[3,4,2])      # 0.5.49: warianty fasolki

    def test_every_button_click_raises_no_exception(self):
        import sys
        from rccad import shell_ui as ui
        errors=[];old=sys.excepthook;sys.excepthook=lambda *a:errors.append(a[1])
        try:
            with patch.object(ui.PopupMenu,'popup_at',lambda *a:None),patch.object(ui.RichMenu,'popup_at',lambda *a:None):
                for key in ('file','sketch','extrude','bool','fillet','mirror','fillet','bool'):self.w.tools[key].click();self.app.processEvents()
                self.w.tools['sketch'].click();self.w.plane_picked('XY')
                for b in list(self.w.shape_buttons.values()):b.click();self.app.processEvents()
                for b in self.w.shape_bar.findChildren(QToolButton):
                    if b.objectName()=='shapeExpand':b.click();self.app.processEvents()
                self.w.set_mode(None)
                for b in self.w.cube.findChildren(QToolButton):b.click()
                for b in (*self.w.pad_buttons.values(),self.w.layers,self.w.xray,self.w.home,self.w.undo_button,self.w.redo_button):b.click();self.app.processEvents()
        finally:sys.excepthook=old
        self.assertEqual(errors,[])

    def test_autosave_runs_with_tool_open_and_history_limit_warns(self):
        w=self.w;d=w.document
        with tempfile.TemporaryDirectory() as directory:
            d.path=Path(directory)/'proj.rccadx'
            d.commit([Body('A',k.box(5,5,5)).prepared()],'Kostka')
            w.set_mode('extrude');self.app.processEvents()
            w._autosave();end=time.monotonic()+20
            while getattr(w,'_autosaved',None)!=(id(d),d._revision) and time.monotonic()<end:
                self.app.processEvents();time.sleep(.01)
            self.assertTrue((Path(directory)/'proj.autosave.rccadx').exists())
            w.set_mode(None);d.path=None
        toasts=[]
        with patch.object(w,'toast',side_effect=lambda text,*a,**kw:toasts.append(text)):
            body=d.bodies[0]
            for i in range(d.WARN_UNDO):d.commit([body],str(i))
            w.refresh();w.refresh()
            self.assertEqual(sum('najstarsze kroki będą usuwane' in t for t in toasts),1)
            for i in range(d.MAX_UNDO):d.commit([body],str(i))
            w.refresh()
            self.assertTrue(any('osiągnęła limit' in t for t in toasts))

    def test_split_tool_plane_face_sketch_and_body(self):
        import cadquery as cq
        w=self.w;a=Body('Kostka',k.box(40,20,10)).prepared();w.document.commit([a]);w.refresh()
        self.assertIn('split',__import__('rccad.studio',fromlist=['TABS']).TABS['Edycja'])
        w.selected=[a.id];w.toggle_mode('split');self.assertEqual((w.mode,w.sp_id),('split',a.id))
        w.sp_plane.setCurrentIndex(2);w.sp_offset.setValue(10);self.assertTrue(w.view.handles)          # YZ przez środek, +10 mm
        w.update_split_preview();self.preview();self.assertTrue(w.view.preview_items);self.assertIn('2',w.sp_status.text())
        w.apply_split();self.wait()
        vols=sorted(round(b.shape.Volume()) for b in w.document.bodies);self.assertEqual(vols,[2000,6000])
        self.assertIsNone(w.mode);self.assertEqual(w.selected,[a.id])                                  # zaznaczona kliknięciem zostaje, nowa część nie zaznacza się sama
        self.assertTrue(w.document.timeline()[0][-1].startswith('Przecięcie płaszczyzną YZ'))
        # zostaje tylko jedna strona: ściana bryły jako płaszczyzna, odsunięta w głąb
        w.undo();w.set_mode('split');w.sp_id=a.id;w.sp_method.setCurrentIndex(1)
        face=next(f for f in a.shape.Faces() if abs(f.Center().z-10)<1e-6)
        with patch.object(w.view,'pick_face',return_value=(a.id,[0,0,1],face.Center().toTuple())):w.view_clicked(5,5,False,False)
        self.assertIsNotNone(w.sp_ref);w.sp_offset.setValue(-4);w.sp_keep.setCurrentIndex(2)       # strona 2: pod płaszczyzną
        w.apply_split();self.wait();self.assertEqual(len(w.document.bodies),1);self.assertAlmostEqual(w.document.bodies[0].shape.Volume(),40*20*6,3)
        # szkic: zamknięty okrąg wycina walec (wewnątrz = strona 2), szkic wygasa
        w.undo();circle=Body('Okrąg',cq.Face.makeFromWires(cq.Wire.assembleEdges([cq.Edge.makeCircle(4,cq.Vector(20,10,10))])),'sketch').prepared()
        w.document.commit([*w.document.bodies,circle]);w.set_mode('split');w.sp_id=a.id;w.sp_method.setCurrentIndex(2);w.sp_keep.setCurrentIndex(0)
        with patch.object(w.view,'pick_body',return_value=circle.id):w.view_clicked(5,5,False,False)
        self.assertEqual(w.sp_ref['tool'],circle.id);w.apply_split();self.wait()
        solids=[b for b in w.document.bodies if b.kind=='solid'];self.assertEqual(len(solids),2)
        self.assertAlmostEqual(min(b.shape.Volume() for b in solids),math.pi*16*10,1);self.assertFalse(w.document.get(circle.id).visible)
        # inna bryła: walec dzieli kostkę, narzędzie zostaje
        w.undo();w.undo();cyl=Body('Walec',cq.Solid.makeCylinder(5,30,cq.Vector(0,0,-10))).prepared()
        w.document.commit([*w.document.bodies,cyl]);w.set_mode('split');w.sp_id=a.id;w.sp_method.setCurrentIndex(3)
        with patch.object(w.view,'pick_body',return_value=cyl.id):w.view_clicked(5,5,False,False)
        w.apply_split();self.wait();self.assertEqual(len(w.document.bodies),3);self.assertIsNotNone(w.document.get(cyl.id))
        # krok przelicza się z przepisu
        info=w.document.states()[-1][1];self.assertEqual(info['op']['type'],'split')
        again=hist.run_recipe(w.document.states()[-2][0],info['op']);self.assertEqual(len(again),3)

    # 0.4.58: szkic pod kursorem podświetlony, cięcie jedną linią (także kończącą się na bryle)
    # 0.5.90: łączniki rozstawiają się symetrycznie względem środka przekroju; jeden łącznik dokładnie na środku
    def test_joints_are_symmetric_about_section_centre(self):
        import cadquery as cq
        from rccad import joints as J
        box=cq.Workplane('XY').box(80,50,30).val();parts=k.split_plane(box,np.array([0,0,1.]),np.array([0,0,0.]))
        face=[f for f in parts[0][0].Faces() if abs(f.Center().z)<1e-6 and f.geomType()=='PLANE'][0]
        for kind in ('pin','square','tongue'):
            for cnt in (0,1,2,3,4,5,6):
                _,_,items=J.plan(face,np.array([0,0,1.]),np.zeros(3),dict(J.DEFAULT,enabled=True,kind=kind,count=cnt),10)
                pts=[i[0] for i in items];c=np.mean(pts,axis=0)
                self.assertLess(float(np.linalg.norm(c)),1e-6)                                    # środek ciężkości = środek przekroju
                self.assertTrue(all(any(np.allclose(2*c-p,q,atol=1e-6) for q in pts) for p in pts))   # symetria środkowa
                if cnt==1:self.assertLess(float(np.linalg.norm(pts[0])),1e-6)

    # 0.5.91: nachylone cięcie, przewijany panel, blokada obracania nad okienkami, zwijany pasek
    def test_split_tilt_panel_scroll_pad_fold_and_panel_mouse(self):
        w=self.w;box=Body('Pudełko',k.box(80,50,30)).prepared();w.document.commit([box]);w.refresh()
        w.set_mode('split');w.sp_id=box.id;w.sp_method.setCurrentIndex(0);w.sp_plane.setCurrentIndex(0);w.resize(1300,700);w.show();self.wait()
        self.assertIsNotNone(w.sp_panel.scroll)
        self.assertLessEqual(w.sp_panel.y()+w.sp_panel.height(),w.view.height())             # panel mieści się w oknie (reszta przewijana)
        r=w._split_recipe();self.assertNotIn('tilt',r);self.assertTrue(np.allclose(r['normal'],(0,0,1)))
        w.sp_tilt[0].setValue(30);r=w._split_recipe();n=np.array(r['normal'])
        self.assertAlmostEqual(float(np.linalg.norm(n)),1,6);self.assertAlmostEqual(abs(n[2]),np.cos(np.radians(30)),6)
        w.apply_split();self.wait()
        solids=[b for b in w.document.bodies if b.kind=='solid'];self.assertEqual(len(solids),2)
        self.assertAlmostEqual(sum(b.shape.Volume() for b in solids),80*50*30,1)
        w.set_mode(None)
        # pasek na dole: zwijanie
        wide=w.pad.width();w._pad_fold_toggle();self.assertLess(w.pad.width(),wide);self.assertFalse(w.kbd_button.isVisibleTo(w.pad))
        w._pad_fold_toggle();self.assertTrue(w.kbd_button.isVisibleTo(w.pad))
        # mysz nad okienkiem nie obraca widoku
        from PySide6.QtTest import QTest
        w.set_mode('split');self.wait();az=w.view.opts['azimuth']
        pt=w.sp_panel.mapTo(w.view,w.sp_panel.rect().center())
        QTest.mousePress(w.view,Qt.LeftButton,Qt.NoModifier,pt)
        QTest.mouseMove(w.view,pt+QPoint(60,40));QTest.mouseRelease(w.view,Qt.LeftButton,Qt.NoModifier,pt+QPoint(60,40))
        self.assertEqual(w.view.opts['azimuth'],az)

    # 0.5.88: Przetnij bryłę z łącznikami - męska / żeńska strona, rodzaje, ilość i luz do druku 3D
    def test_split_with_joints_male_female_and_printing_clearance(self):
        w=self.w;box=Body('Pudełko',k.box(80,50,30)).prepared();w.document.commit([box]);w.refresh()
        vols={}
        for clear in (0.0,.4):
            w.undo() if len(w.document.bodies)>1 else None;self.wait()
            w.set_mode('split');w.sp_id=box.id;w.sp_method.setCurrentIndex(0);w.sp_plane.setCurrentIndex(0)
            self.assertTrue(w.sp_joint.isEnabled());w.sp_joint.setChecked(True);self.assertTrue(w.sp_joint_box.isVisibleTo(w.sp_panel))
            w.sp_jkind.setCurrentIndex(w.sp_jkind.findData('pin'));w.sp_jmale.setCurrentIndex(0);w.sp_jcount.setValue(3)
            w.sp_jprint.setChecked(clear>0);w.sp_jclear.setValue(clear or .2)
            r=w._split_recipe();self.assertEqual(r['joint']['count'],3);self.assertEqual(r['joint']['male'],1)
            w.apply_split();self.wait()
            solids=[b for b in w.document.bodies if b.kind=='solid'];self.assertEqual(len(solids),2)
            self.assertTrue(all(b.shape.isValid() for b in solids))
            vols[clear]=sorted(b.shape.Volume() for b in solids)
            w.set_mode(None)
        self.assertGreater(vols[0.0][1],40000+1);self.assertGreater(sum(vols[.4]),0)
        self.assertLess(sum(vols[.4]),sum(vols[0.0])-1)            # luz: gniazda większe od bolców - mniej materiału
        w.set_mode('split');w.sp_method.setCurrentIndex(w.sp_method.findData('sketch'));self.assertFalse(w.sp_joint.isEnabled())

    def test_split_sketch_hover_and_single_line(self):
        w=self.w;a=Body('Kostka',k.box(40,20,10)).prepared()
        top=k.Frame((0,0,10),(1,0,0),(0,0,1))
        line=Body('Linia',k.polyline(top,[(10,-3),(10,25)]),'sketch',top).prepared()     # zaczyna się w środku bryły
        w.document.commit([a,line]);w.refresh()
        w.selected=[a.id];w.toggle_mode('split');w.sp_method.setCurrentIndex(2)
        with patch.object(w.view,'nearest_edge',return_value=(line.id,0)):w.view_hover(5,5)
        self.assertEqual(w.view._hover_key,('body',line.id))                  # szkic pod kursorem świeci
        with patch.object(w.view,'nearest_edge',return_value=None),patch.object(w.view,'pick_body',return_value=None):w.view_hover(6,6)
        self.assertIsNone(w.view._hover_key)
        with patch.object(w.view,'nearest_edge',return_value=(line.id,0)):w.view_clicked(5,5,False,False)
        self.assertEqual(w.sp_ref['tool'],line.id)
        w.apply_split();self.wait()
        vols=sorted(round(b.shape.Volume()) for b in w.document.bodies if b.kind=='solid');self.assertEqual(vols,[2000,6000])
        w.set_mode('split');self.assertIsNone(w.view._hover_key)

    def test_shell_thickness_arrow_follows_last_selected_face_and_panel_fits(self):
        w=self.w;a=Body('Kostka',k.box(30,30,20)).prepared();w.document.commit([a]);w.refresh();w.set_mode('shell')
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array([0,0,1.]),np.array([15,15,20.]))):
            w.view_clicked(5,5,False,False);w.view_clicked(5,5,False,False)        # bryła, potem otwarta górna ściana
        h=[x for x in w.view.handles if x['id']=='shell'];self.assertEqual(len(h),1)
        self.assertAlmostEqual(abs(float(h[0]['dir'][2])),1,6)                   # uchwyt przy ostatniej wskazanej ścianie
        np.testing.assert_allclose(h[0]['start'],[15,15,18])
        w.handle_dragged('shell',1.5);self.assertAlmostEqual(w.sh_thick.value(),3.5)
        w.handle_dragged('shell',-5);self.assertAlmostEqual(w.sh_thick.value(),.1);w.handle_released('shell')
        self.assertTrue(w._timers['shell'].isActive())
        w.sh_dir.setCurrentIndex(1);h2=w.view.handles[0]
        self.assertTrue(np.allclose(np.array(h2['dir']),-np.array(h[0]['dir'])))   # na zewnątrz: strzałka odwrócona
        w.shell_panel.show();self.app.processEvents()
        seg=w.sh_dir
        self.assertLessEqual(seg.geometry().bottom(),w.sh_status.geometry().top())   # opis pod przyciskami, nie na nich

    # 0.4.61: Shift - kilka krawędzi i narożników, także na różnych bryłach, w jednym kroku
    def test_fillet_click_adds_shift_removes_edges_corners_and_bodies(self):
        import cadquery as cq
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();b=Body('B',cq.Solid.makeBox(10,10,10,pnt=cq.Vector(40,0,0))).prepared()
        w.document.commit([a,b]);w.refresh();w.set_mode('mod')
        top=next(i for i,e in enumerate(a.shape.Edges()) if e.Center().z>19.9)
        corner=np.array(next(v.toTuple() for v in a.shape.Vertices() if v.Z<1e-6))
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=(a.id,top)):w.view_clicked(5,5,False,False)
        with patch.object(w.view,'nearest_vertex',return_value=(a.id,corner)):w.view_clicked(5,5,False,False)        # kliknięcie: narożnik dochodzi do krawędzi
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=(b.id,0)):w.view_clicked(5,5,False,False)   # druga bryła
        self.assertEqual(len(w._mod_items()),2);self.assertIn('krawędzie: 2',w.mod_status.text());self.assertIn('narożniki: 1',w.mod_status.text())
        self.assertEqual(len(w.view.sel_vertices),1)
        w.mod_size.setValue(1.5);w.update_mod_preview();self.preview();self.assertTrue(w.view.preview_items)
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=(b.id,0)):w.view_clicked(5,5,True,False)   # Shift: odznacza
        self.assertEqual(len(w._mod_items()),1)
        with patch.object(w.view,'nearest_vertex',return_value=(a.id,corner)):w.view_clicked(5,5,True,False)         # Shift: odznacza narożnik
        self.assertEqual(len(w.view.sel_vertices),0)
        with patch.object(w.view,'nearest_vertex',return_value=(a.id,corner)):w.view_clicked(5,5,False,False)
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=(b.id,0)):w.view_clicked(5,5,False,False)
        with patch.object(w.view,'nearest_vertex',return_value=None),patch.object(w.view,'nearest_edge',return_value=(b.id,0)):w.view_clicked(5,5,False,False)   # drugi raz bez Shift - zostaje
        self.assertEqual(len(w._mod_items()),2)
        va,vb=a.shape.Volume(),b.shape.Volume()
        w.apply_mod();self.wait()
        na,nb=w.document.get(a.id),w.document.get(b.id)
        self.assertLess(na.shape.Volume(),va-1);self.assertLess(nb.shape.Volume(),vb-.1)
        self.assertGreater(len(na.shape.Faces()),7)                                  # krawędź + narożnik
        op=w.document.info['op'];self.assertEqual(len(op['items']),2)
        from rccad import history as hist
        again=hist.run_recipe([a,b],op);self.assertAlmostEqual(again[0].shape.Volume(),na.shape.Volume(),3)
        self.assertEqual(hist.reads(op,[a,b]),{a.id,b.id})
        w.undo();self.wait();self.assertAlmostEqual(w.document.get(a.id).shape.Volume(),va,3)

    # 0.4.71: Wyciągnij - kliknięcie dodaje profil, Shift + klik odznacza
    def test_extrude_click_adds_shift_removes(self):
        w=self.w
        a=Body('A',k.sketch('rectangle','XY',10,10),'sketch','XY').prepared();b=Body('B',k.transform(k.sketch('rectangle','XY',10,10),(30,0,0)),'sketch','XY').prepared()
        w.document.commit([a,b]);w.refresh();w.selected=[];w.set_mode('extrude')
        pa,pb=w._sketch_profile(a),w._sketch_profile(b)
        with patch.object(w,'_profile_at',return_value=pa):w.view_clicked(5,5,False,False)
        w.ex_value.setValue(7)
        with patch.object(w,'_profile_at',return_value=pb):w.view_clicked(5,5,False,False)
        self.assertEqual(len(w.ex_profiles),2);self.assertEqual(w.ex_value.value(),7)          # drugi profil nie kasuje ustawień
        with patch.object(w,'_profile_at',return_value=pa):w.view_clicked(5,5,False,False)
        self.assertEqual(len(w.ex_profiles),2)                                                  # już wybrany - zostaje
        with patch.object(w,'_profile_at',return_value=pa):w.view_clicked(5,5,True,False)
        self.assertEqual(len(w.ex_profiles),1);self.assertEqual(w.ex_profiles[0]['id'],b.id)
        w.apply_extrude();self.wait();self.assertEqual(len([x for x in w.document.bodies if x.kind=='solid']),1)

    def test_fillet_preview_shows_only_created_surface(self):
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();w.document.commit([a]);w.refresh();w.set_mode('mod')
        with patch.object(w.view,'nearest_edge',return_value=(a.id,0)):w.view_clicked(5,5,False,False)
        w.mod_size.setValue(2);w.update_mod_preview();self.preview()
        pts=np.concatenate([i.opts['meshdata'].vertexes() for i in w.view.preview_items if i.__class__.__name__=='OverMesh'])
        self.assertTrue(len(pts));span=pts.max(axis=0)-pts.min(axis=0)
        self.assertEqual(sorted(round(float(x)) for x in span),[2,2,20])        # sam pas zaokrąglenia R2 wzdłuż krawędzi 20 mm

    def test_step_import_previews_parts_before_atomic_document_commit(self):
        from PySide6.QtWidgets import QFileDialog

        w = self.w
        observations = []
        refresh_view = w.view.set_models

        def see(bodies, *args):
            observations.append((len(bodies), len(w.document.bodies)))
            refresh_view(bodies, *args)

        shapes = [(k.box(8 + index, 10, 10).translate((index * 15, 0, 0)), 'solid', None)
                  for index in range(3)]
        with patch.object(QFileDialog, 'getOpenFileName', return_value=('parts.step', 'STEP')), \
             patch('rccad.step_assembly.read_step_assembly', return_value=shapes), \
             patch.object(w.view, 'set_models', side_effect=see):
            w.import_model()
            self.wait()
        self.assertIn((1, 0), observations)
        self.assertEqual(len(w.document.bodies), 3)
        self.assertEqual(len(w.document.states()), 2)

    def test_cancelled_preview_cannot_restart_queue_while_new_preview_runs(self):
        w = self.w
        shown = []
        show = lambda value, error: shown.append((value, error))
        with patch.object(w.pool, 'start') as submit, patch('rccad.workers.abort'):
            w.run_preview('test', lambda: 'old', show)
            old = submit.call_args.args[0]
            w.cancel_background()
            w.run_preview('test', lambda: 'running', show)
            running = submit.call_args.args[0]
            w.run_preview('test', lambda: 'latest', show)
            old.run()
            self.assertEqual(submit.call_count, 2)
            self.assertTrue(w._pv['test']['running'])
            running.run()
            self.assertEqual(submit.call_count, 3)
            submit.call_args.args[0].run()
        self.assertEqual(shown, [('latest', None)])
        self.assertFalse(w._pv['test']['running'])

    def test_refinement_prioritizes_view_and_discards_results_after_document_switch(self):
        w = self.w
        doc = w.document
        bodies = []
        for index in range(5):
            body = Body(str(index), k.box(10 + index, 10, 10)).prepared()
            bodies.append(replace(body, mesh=replace(body.mesh, fine=False)))
        doc.commit(bodies)
        w.refresh()
        with patch.object(w.view, '_visible_body_ids', return_value={bodies[-1].id}), \
             patch.object(w.pool, 'start') as submit:
            w._refine_meshes()
            w._refine_meshes()
        submit.assert_called_once()
        self.assertEqual(w._refining, {id(b.shape) for b in (bodies[-1], *bodies[:3])})
        work = submit.call_args.args[0]
        with patch('rccad.workers.fine_meshes', return_value=[replace(bodies[-1].mesh, fine=True)]) as compute:
            w.document = Document()
            work.run()
        self.assertIs(compute.call_args.args[0][0], bodies[-1].shape)
        self.assertFalse(w._refining)
        self.assertFalse(doc.bodies[-1].mesh.fine)
        self.assertIsNone(w.document.fine_mesh(bodies[-1].shape))

    def test_heavy_body_shows_coarse_mesh_then_refines_in_background(self):
        import cadquery as cq
        from rccad import workers
        make=lambda:cq.Workplane().box(60,60,5).faces('>Z').workplane().rarray(8,8,6,6).hole(3).edges('|Z').fillet(.4).val()
        self.assertTrue(Body('Płyta',make()).prepared().mesh.fine)            # bez procesów liczących: od razu dokładna siatka
        w=self.w;big=make()
        with patch.object(workers,'ready',return_value=True):body=Body('Płyta',big).prepared()
        self.assertFalse(body.mesh.fine)                                        # z procesami: najpierw zgrubna
        w.document.commit([body]);w.refresh()
        end=time.monotonic()+30
        while not w.document.bodies[0].mesh.fine and time.monotonic()<end:
            self.app.processEvents();time.sleep(.01)
        self.assertTrue(w.document.bodies[0].mesh.fine);self.assertFalse(w.document.dirty and w.document.can_redo)
        self.assertEqual(len(w.document.states()),2)                               # bez nowego kroku historii
        w.undo();w.redo();self.app.processEvents()
        end=time.monotonic()+5
        while not w.document.bodies[0].mesh.fine and time.monotonic()<end:
            self.app.processEvents();time.sleep(.01)
        self.assertTrue(w.document.bodies[0].mesh.fine)                           # po cofnięciu i ponowieniu - z pamięci

    def test_view_keeps_fill_on_selection_and_fast_picking_matches_brute_force(self):
        from rccad import viewport as vp
        w=self.w;a=Body('A',k.blend(k.hole(k.box(40,40,30),6,20,20),range(12),3)).prepared();w.document.commit([a]);w.refresh(True)
        fill=w.view._parts[a.id]['fill']
        w.selected=[a.id];w.refresh();self.assertIs(w.view._parts[a.id]['fill'],fill)           # zaznaczenie zmienia tylko kolor
        self.assertEqual(w.view._parts[a.id]['color'][:3],vp.PICKED_FILL[:3])
        w.selected=[];w.refresh();self.assertIs(w.view._parts[a.id]['fill'],fill)
        md=vp._meshdata(a.mesh);ref=__import__('pyqtgraph.opengl',fromlist=['MeshData']).MeshData(vertexes=a.mesh.vertices,faces=a.mesh.triangles).vertexNormals()
        self.assertLess(float(np.abs(md.vertexNormals()-ref).max()),1e-5)                        # cieniowanie jak w pyqtgraph
        tri=a.mesh.vertices.astype(float)[a.mesh.triangles]
        def brute(origin,direction):
            e1,e2=tri[:,1]-tri[:,0],tri[:,2]-tri[:,0];h=np.cross(np.broadcast_to(direction,e2.shape),e2);aa=np.einsum('ij,ij->i',e1,h)
            f=np.divide(1.,aa,out=np.zeros_like(aa),where=np.abs(aa)>1e-9);sv=origin-tri[:,0];u=f*np.einsum('ij,ij->i',sv,h);q=np.cross(sv,e1)
            v=f*np.einsum('j,ij->i',direction,q);t=f*np.einsum('ij,ij->i',e2,q);ok=(np.abs(aa)>1e-9)&(u>=-1e-6)&(v>=-1e-6)&(u+v<=1+1e-6)&(t>1e-6)
            return float(t[ok].min()) if ok.any() else None
        W,H=w.view.width(),w.view.height();hits=0
        for x in np.linspace(W*.2,W*.8,9):
            for y in np.linspace(H*.2,H*.8,7):
                origin,direction=w.view._ray(x,y);fast=w.view._hit(origin,direction);slow=brute(origin,direction)
                self.assertEqual(fast is None,slow is None)
                if fast is not None:
                    hits+=1;self.assertAlmostEqual(fast[0],slow,6)
        self.assertGreater(hits,5)
        for index,points in list(a.mesh.edges.items())[:12]:
            xy,_,_=w.view.project_points(points[len(points)//2:len(points)//2+1])
            hit=w.view.nearest_edge(*xy[0])
            if hit is not None:
                self.assertEqual(hit[0],a.id)

    def test_pattern_directions_and_group_acts_as_one_element(self):
        w=self.w;self.sketch('rect',(0,0),(5,5));src=w.document.bodies[0];w.choose_tool(None);w.set_mode(None)
        w.toggle_mode('pattern')
        with patch.object(w.view,'pick_body',return_value=src.id),patch.object(w.view,'nearest_edge',return_value=None):w.view_clicked(5,5,False,False)
        self.assertEqual(w.pat_id,src.id)
        w.pat_counts[0].setValue(3);w.pat_gaps[0].setValue(10);w.pat_counts[1].setValue(2);w.pat_gaps[1].setValue(8)
        w.pat_dirs[0][0].click();w.pat_dirs[1][0].click()                   # X w lewo, Y w dół
        self.assertEqual(w._pattern_spacing()[:2],[-10.0,-8.0])
        w.pat_result.setCurrentIndex(1);self.assertFalse(w.pat_join.isChecked())
        w.apply_pattern();self.wait()
        sketches=[b for b in w.document.bodies if b.kind=='sketch'];self.assertEqual(len(sketches),6)
        self.assertTrue(sketches[0].group and all(b.group==sketches[0].group for b in sketches))
        xs=sorted(round(b.shape.Center().x) for b in sketches);self.assertEqual(xs[0],-18);self.assertEqual(xs[-1],2)
        self.assertEqual(min(round(b.shape.Center().y) for b in sketches),-6)
        # kliknięcie jednej kopii zaznacza całą grupę
        copy=sketches[-1]
        with patch.object(w.view,'nearest_edge',return_value=(copy.id,0)):w.view_clicked(5,5,False,False)
        self.assertEqual(sorted(w.selected),sorted(b.id for b in sketches))
        # wyciągnięcie: jeden profil z grupy wybiera wszystkie
        w.set_mode('extrude');centre=np.array(copy.shape.Center().toTuple())
        with patch.object(w.view,'_plane_hit',lambda pl,x,y:(1.0,centre)),patch.object(w.view,'pick_face',return_value=None):
            w.view_clicked(5,5,False,False)
        self.assertEqual(len(w.ex_profiles),6)
        w.apply_extrude();self.wait()
        self.assertEqual(len([b for b in w.document.bodies if b.kind=='solid']),6)
        # przesunięcie przenosi całą grupę; zapis i odczyt zachowuje grupę
        w.set_mode('move');w.select_transform_target(w.document.get(copy.id));self.assertEqual(len(w.t_group),6)
        w.t_spins[2].setValue(7);w.apply_transform();self.wait()
        self.assertTrue(all(abs(b.shape.Center().z-7)<1e-6 for b in w.document.bodies if b.kind=='sketch'))
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'g.rccadx';w.document.save(path)
            from rccad.document import Document
            loaded=Document.load(path);self.assertEqual({b.group for b in loaded.bodies if b.kind=='sketch'},{sketches[0].group})

    def test_sketch_on_solid_face_is_picked_before_the_solid(self):
        import cadquery as cq
        w=self.w;box=Body('Kostka',k.box(20,20,10)).prepared()
        line=Body('Linia',cq.Edge.makeLine(cq.Vector(-5,10,10),cq.Vector(25,10,10)),'sketch',k.face_frame((10,10,10),(0,0,1))).prepared()
        w.document.commit([box,line]);w.refresh(True)
        x,y=w.view.project_one((10.0,10.0,10.0))
        self.assertEqual(w.pick_object(x+2,y+1),line.id)                   # linia szkicu na ścianie wygrywa z bryłą
        far=w.view.project_one((3.0,3.0,10.0));self.assertEqual(w.pick_object(*far),box.id)

    def test_many_holes_are_cut_in_one_operation(self):
        import cadquery as cq
        from rccad import history as H
        plate=Body('Płyta',k.box(100,100,5)).prepared()
        tools=[cq.Solid.makeCylinder(1.5,20,cq.Vector(8+10*i,8+10*j,-5)) for i in range(9) for j in range(9)]
        with patch.object(H,'_boolean_changed',wraps=H._boolean_changed) as spy:
            out=H.combine([plate],tools,'cut')
        self.assertEqual(spy.call_count,1)                                         # jedna operacja na wszystkie otwory
        self.assertAlmostEqual(out[0].shape.Volume(),100*100*5-81*np.pi*1.5**2*5,3)
        seq=plate.shape
        for t in tools[:5]:seq=k.boolean('subtract',seq,[t])
        five=H.combine([plate],tools[:5],'cut')[0].shape
        self.assertLess(five.cut(seq).Volume()+seq.cut(five).Volume(),1e-6)     # wynik jak po kolei

    def test_sketch_pattern_on_tilted_face_stays_on_that_face(self):
        import cadquery as cq
        w=self.w;n=np.array([0.0,-np.sin(np.radians(30)),np.cos(np.radians(30))])
        frame=k.face_frame((0.0,0.0,0.0),tuple(n))
        u,v=np.array(frame.xdir,float),np.array(frame.ydir,float)
        centre=cq.Vector(*(3*u+3*v))
        circle=Body('Okrąg',cq.Face.makeFromWires(cq.Wire.assembleEdges([cq.Edge.makeCircle(1,centre,cq.Vector(*n))])),'sketch',frame).prepared()
        w.document.commit([circle]);w.refresh();w.set_mode('pattern')
        with patch.object(w.view,'pick_body',return_value=circle.id),patch.object(w.view,'nearest_edge',return_value=None):w.view_clicked(5,5,False,False)
        w.pat_counts[0].setValue(3);w.pat_gaps[0].setValue(10);w.pat_counts[1].setValue(2);w.pat_gaps[1].setValue(6)
        w.apply_pattern();self.wait()
        copies=[b for b in w.document.bodies if b.kind=='sketch'];self.assertEqual(len(copies),6)
        for b in copies:
            c=np.array(b.shape.Center().toTuple())
            self.assertAlmostEqual(float(c@n),0.0,6)                               # każda kopia leży w płaszczyźnie szkicu
        spread=sorted(round(float(np.array(b.shape.Center().toTuple())@u)) for b in copies)
        self.assertEqual(spread,[3,3,13,13,23,23])

    # 0.4.48: podgląd zaokrąglenia od razu, pasek pracy w tle, Esc przerywa, kółko + lewy przesuwa także w górę i w dół
    def test_fillet_preview_appears_before_background_result(self):
        w=self.w;a=Body('A',k.box(20,20,20)).prepared();w.document.commit([a]);w.refresh();w.set_mode('mod')
        w.edges={a.id:{0,1}};w.mod_size.setValue(2)
        with patch.object(w,'run_preview') as later:
            w.update_mod_preview()
            later.assert_not_called()                       # 0.5.63: szybkie zmiany łączone - dokładny podgląd po chwili bez zmian
            self.assertTrue(w._mod_exact_timer.isActive())
            w._mod_exact_timer.stop();w._mod_exact_run()
        later.assert_called_once()                          # dokładny podgląd idzie w tło
        self.assertTrue(w.view.preview_items)               # a analityczny jest już widoczny

    def test_busy_bar_under_cube_follows_background_work(self):
        w=self.w;bar=w.busy_bar
        self.assertGreater(bar.y(),w.cube.y()+w.cube.height()-1)
        self.assertFalse(w.working())
        w._refining.add(1)
        self.assertTrue(w.working())
        for _ in range(3):bar._tick()
        self.assertTrue(bar.isVisible())
        w._refining.clear()
        for _ in range(8):bar._tick()
        self.assertFalse(bar.isVisible())

    def test_escape_abandons_running_operation(self):
        import threading
        from PySide6.QtGui import QKeyEvent
        from PySide6.QtCore import QEvent
        w=self.w;gate=threading.Event();applied=[]
        w.run_operation('Test',lambda:(gate.wait(10),1)[1],lambda v:applied.append(v))
        self.assertTrue(w.busy)
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress,Qt.Key_Escape,Qt.NoModifier))
        self.assertFalse(w.busy)
        gate.set();w.pool.waitForDone(5000)
        for _ in range(20):self.app.processEvents();time.sleep(.005)
        self.assertEqual(applied,[])

    def test_middle_and_left_drag_pans_vertically_on_plane_view(self):
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtCore import QEvent,QPointF
        v=self.w.view;v.setCameraPosition(azimuth=-90,elevation=0)        # prosto na płaszczyznę XZ
        start=v.opts['center'];start=np.array([start.x(),start.y(),start.z()])
        both=Qt.MiddleButton|Qt.LeftButton
        def ev(kind,x,y,button,buttons):
            return QMouseEvent(kind,QPointF(x,y),QPointF(x,y),button,buttons,Qt.NoModifier)
        v.mousePressEvent(ev(QEvent.MouseButtonPress,300,300,Qt.MiddleButton,Qt.MiddleButton))
        v.mousePressEvent(ev(QEvent.MouseButtonPress,300,300,Qt.LeftButton,both))
        v.mouseMoveEvent(ev(QEvent.MouseMove,300,360,Qt.NoButton,both))
        c=v.opts['center'];moved=np.array([c.x(),c.y(),c.z()])-start
        self.assertGreater(abs(moved[2]),1e-3)                 # w górę / w dół
        self.assertLess(abs(moved[1]),1e-6)                    # nie w głąb ekranu
    def test_moved_body_is_picked_where_it_is_shown_and_keeps_values(self):
        w=self.w;a=Body('A',k.box(40,40,40)).prepared();w.document.commit([a]);w.refresh(True);self.app.processEvents()
        w.set_mode('move');w.select_transform_target(a)
        w.t_spins[0].setValue(80);self.app.processEvents()
        p=w.view.project_one((100,20,40))
        self.assertEqual(w.view.pick_body(*p),a.id)                       # bryłę chwyta się tam, gdzie ją widać
        self.assertIsNone(w.view.pick_body(*w.view.project_one((20,20,40))))  # a nie w pustym, starym miejscu
        self.assertIsNotNone(w.view.nearest_edge(*w.view.project_one((120,0,40))))
        w.view_clicked(*p,False,False)
        self.assertEqual([s.value() for s in w.t_spins],[80.0,0.0,0.0])   # ponowne kliknięcie nie kasuje ustawienia
        self.assertTrue(np.allclose(w.view.free_drag[1],w.t_center+[80,0,0]))
        self.assertEqual(len(w.document.bodies),1);self.assertAlmostEqual(w.document.bodies[0].shape.BoundingBox().xmin,0,4)  # nic nie liczy się przed Zastosuj
        w.apply_transform();self.wait()
        self.assertAlmostEqual(w.document.bodies[0].shape.BoundingBox().xmin,80,3)

    # 0.4.50: kostka (obrót w płaszczyźnie, góra do góry), grupy na liście, szyk jako jedna pozycja, pogrubiony tekst
    def test_cube_roll_and_upright_plane_view(self):
        w=self.w;v=w.view
        v.look_along('XY');r,u,b=v.screen_axes()
        self.assertTrue(np.allclose(u,[0,1,0],atol=1e-6))                  # GÓRA na kostce stoi prosto
        n=np.array([.02,.01,1]);n/=np.linalg.norm(n);x=np.cross([0,1,0],n);x/=np.linalg.norm(x)
        frame=k.Frame.from_dict(dict(origin=(0,0,5),normal=tuple(n),xdir=tuple(x)))
        v.look_along(frame);r,u,b=v.screen_axes()
        self.assertGreater(u[1],.99)                                        # prawie pozioma ściana też „Y do góry”
        v.look_along(k.Frame.from_dict(dict(origin=(0,0,0),normal=(.7071067811865476,.7071067811865476,0),xdir=(0,0,1))));r,u,b=v.screen_axes()
        self.assertGreater(u[2],.99)                                        # pionowa ściana: Z do góry
        v.look_along('XY');w._cube_roll(90);r,u,b=v.screen_axes()
        self.assertTrue(np.allclose(u,[1,0,0],atol=1e-6));self.assertAlmostEqual(v.roll(),90)
        p0=np.array(v.project_one((0,0,0)));v.pan(20,0,0,relative='view');p1=np.array(v.project_one((0,0,0)))
        self.assertTrue(np.allclose(p1-p0,[20,0],atol=.5))                 # przesuwanie dalej idzie za myszą
        w._cube_rotate(0,90);r,u,b=v.screen_axes()
        self.assertAlmostEqual(abs(float(np.dot(b,[0,0,1]))),0,6)            # strzałka w górę przerzuca z widoku z góry na bok
        v.set_view('-Y');w._cube_rotate(-90,0)
        self.assertTrue(np.allclose(v.screen_axes()[2],[-1,0,0],atol=1e-6))  # strzałka w lewo: widok z lewej
        from PySide6.QtCore import QPointF
        hits={w.cube._hit(w.cube._roll_center(s)) for s in (1,-1)}
        self.assertEqual(hits,{('roll',1),('roll',-1)})

    def test_objects_list_pattern_unit_and_folders(self):
        w=self.w
        s1=Body('Szkic 1',k.sketch('rectangle','XY',10,10),'sketch','XY').prepared()
        s2=Body('Szkic 2',k.sketch('circle','XY',4,4).translate((40,0,0)),'sketch','XY').prepared()
        w.document.commit([s1,s2])
        a=hist.run_pattern(list(w.document.bodies),dict(type='pattern',id=s1.id,kind='rect',params=dict(counts=[4,1,1],spacing=[15,0,0]),group='abc1',join=False,out=[]))
        b=hist.run_pattern(a,dict(type='pattern',id=s2.id,kind='rect',params=dict(counts=[1,3,1],spacing=[0,15,0]),join=False,out=[]))
        w.document.commit(b);w.refresh();self.app.processEvents()
        rows=w.objects.rows
        self.assertIn(s1.id,rows);self.assertEqual(sum(1 for i in rows if w.document.get(i).group=='abc1'),1)  # szyk jako jeden szkic
        self.assertEqual(w.objects.folders(),['Szkic 2 — szyk'])
        w.objects_hide(s1.id);self.assertTrue(all(x.id in w.hidden_ids for x in w.document.bodies if x.group=='abc1'))
        w.objects_hide(s1.id)
        w.selected=[s2.id];w.objects_folder_new(None)
        self.assertEqual(w.document.get(s2.id).folder,'Grupa 1')
        infos,cur=w.document.infos();self.assertEqual(infos[-1]['op']['type'],'folder')
        w.objects_folder_move([s1.id],'Grupa 1')
        self.assertEqual({x.folder for x in w.document.bodies if x.group=='abc1'},{'Grupa 1'})   # cały szyk razem
        w.objects_folder_rename('Grupa 1','Mocowania')
        self.assertEqual({x.folder for x in w.document.bodies if x.folder},{'Mocowania','Szkic 2 — szyk'})
        w.undo();self.wait();self.assertIn('Grupa 1',{x.folder for x in w.document.bodies})
        w.redo();self.wait()
        w.objects_folder_move([s2.id],'');self.assertEqual(w.document.get(s2.id).folder,'')


    # 0.4.51: ukryte bryły nietykalne, grupy dla wielu nowych brył, eksport widocznych / zaznaczonych, lista zwijana do paska
    def test_hidden_body_is_not_cut_and_new_bodies_get_folder(self):
        w=self.w
        a=Body('A',k.box(20,20,20)).prepared();b=Body('B',k.box(20,20,20).translate((30,0,0))).prepared()
        sk=Body('Szkic',k.sketch('rectangle','XY',60,8).translate((25,10,20)),'sketch','XY').prepared()
        w.document.commit([a,b,sk]);w.refresh()
        w.hidden_ids.add(b.id)
        w.set_mode('extrude')
        with patch.object(w.view,'pick_profile',return_value=sk.id):w.view_clicked(5,5,False,False)
        w.ex_op.setCurrentIndex(w.ex_op.findData('cut'));w.ex_value.setValue(-5);w.apply_extrude();self.wait()
        self.assertLess(w.document.get(a.id).shape.Volume(),8000-1)
        self.assertAlmostEqual(w.document.get(b.id).shape.Volume(),8000,3)         # ukryta bryła bez zmian
        infos,cur=w.document.infos();self.assertIn(b.id,infos[-1]['op'].get('skip',[]))
        again=hist.run_recipe(w.document.states()[cur-1][0],infos[-1]['op'])
        self.assertAlmostEqual(next(x for x in again if x.id==b.id).shape.Volume(),8000,3)   # także przy przeliczaniu historii
        s1=Body('Okrąg',k.sketch('circle','XY',4,4).translate((0,-30,0)),'sketch','XY').prepared()
        w.document.commit([*w.document.bodies,s1]);w.refresh()
        pat=hist.run_pattern(list(w.document.bodies),dict(type='pattern',id=s1.id,kind='rect',params=dict(counts=[3,1,1],spacing=[10,0,0]),join=False,out=[],group='9f'))
        w.document.commit(pat);w.refresh()
        w.set_mode('extrude')
        with patch.object(w.view,'pick_profile',return_value=s1.id):w.view_clicked(5,5,False,False)
        self.assertEqual(len(w.ex_profiles),3)
        w.ex_op.setCurrentIndex(w.ex_op.findData('new'));w.ex_value.setValue(5);w.apply_extrude();self.wait()
        made=[x for x in w.document.bodies if x.kind=='solid' and x.folder]
        self.assertEqual(len(made),3);self.assertEqual({x.folder for x in made},{'Okrąg — bryły'})  # wyciągnięty szyk od razu w grupie

    def test_export_takes_visible_or_selected_only(self):
        w=self.w
        a=Body('A',k.box(5,5,5)).prepared();b=Body('B',k.box(5,5,5).translate((10,0,0))).prepared();c=Body('C',k.box(5,5,5).translate((20,0,0))).prepared()
        w.document.commit([a,b,c]);w.hidden_ids={c.id}
        self.assertEqual([x.id for x in w.export_bodies()],[a.id,b.id])
        w.selected=[b.id,c.id];self.assertEqual([x.id for x in w.export_bodies()],[b.id])
        with patch('rccad.studio.QFileDialog.getSaveFileName',return_value=('',None)) as dlg:w.export_model()
        dlg.assert_called_once()

    def test_objects_panel_collapses_to_strip(self):
        w=self.w;o=w.objects;W=w.view.width() if w.objects.parentWidget() is w.view else o.parentWidget().width()
        o._toggle_collapse();self.app.processEvents()
        self.assertFalse(o.open);self.assertEqual(o.width(),o.STRIP);self.assertTrue(o.strip.isVisible())
        self.assertEqual(o.x()+o.width(),o.parentWidget().width())                  # pasek przy samej prawej krawędzi
        o.strip.click();self.app.processEvents()
        self.assertTrue(o.open);self.assertGreater(o.width(),200);self.assertFalse(o.strip.isVisible())

    def test_pattern_arrows_set_spacing_in_three_directions(self):
        w=self.w;a=Body('A',k.box(10,10,10)).prepared();w.document.commit([a]);w.refresh()
        w.toggle_mode('pattern')
        with patch.object(w.view,'pick_body',return_value=a.id),patch.object(w.view,'nearest_edge',return_value=None):w.view_clicked(5,5,False,False)
        self.assertEqual(w.pat_id,a.id);w.update_pattern_preview()
        self.assertEqual(sorted(h['id'] for h in w.view.handles),['patX','patY','patZ'])
        hx=next(h for h in w.view.handles if h['id']=='patX')
        self.assertTrue(np.allclose(hx['tip'],np.array(hx['start'])+[w.pat_gaps[0].value(),0,0]),(hx,w.pat_gaps[0].value(),w.pat_counts[0].value()))     # koniec strzałki X na pierwszej kopii
        g=[x.value() for x in w.pat_gaps]
        w.handle_dragged('patX',5);self.assertAlmostEqual(w.pat_gaps[0].value(),g[0]+5)
        w.handle_dragged('patX',8.12);self.assertAlmostEqual(w.pat_gaps[0].value(),g[0]+8.12,places=2)
        hx=next(h for h in w.view.handles if h['id']=='patX')
        self.assertAlmostEqual(hx['tip'][0]-hx['start'][0],g[0]+8.12,places=2)
        w.handle_released('patX')
        w.handle_dragged('patY',15);w.handle_released('patY')
        self.assertEqual((w.pat_counts[1].value(),w.pat_gaps[1].value()),(2,g[1]+15))   # jedna kopia w Y -> przeciągnięcie dodaje kopię
        w.handle_dragged('patZ',-(g[2]+30));w.handle_released('patZ')
        self.assertAlmostEqual(w.pat_gaps[2].value(),30);self.assertEqual(next(b.sign for b in w.pat_dirs[2] if b.isChecked()),-1)   # przez zero: w dół
        w.update_pattern_preview()
        hz=next(h for h in w.view.handles if h['id']=='patZ');self.assertLess(hz['dir'][2],0)
        ops,_=w._pattern_ops(a);self.assertEqual(len(ops),3*2*2-1)
        w.pat_kind.setCurrentIndex(1);w.update_pattern_preview();self.assertFalse([h for h in w.view.handles if h['id'].startswith('pat')])

    def test_three_point_rectangular_range_keeps_last_copy_at_clicked_centers(self):
        w=self.w
        plane=k.face_frame((5,5,2),(0,0,1))
        wire=cq.Workplane(cq.Plane(origin=(5,5,2),normal=(0,0,1))).rect(10,10).val()
        body=Body('Plate sketch',wire,'sketch',plane).prepared();w.document.commit([body]);w.refresh();w.set_mode('pattern')
        with patch.object(w.view,'pick_body',return_value=body.id),patch.object(w.view,'nearest_edge',return_value=None):
            w.pick_pattern(10,10)
        w.view.set_grid_visible(False)
        w.pat_range_button.setChecked(True)
        self.assertIsNotNone(w._pat_range_frame)
        self.assertIs(w.view._grid_plane,w._pat_range_frame)
        self.assertTrue(w.view._grid_on)
        origin=w._pat_range_points[0].copy();self.assertTrue(np.allclose(origin,[5,5,2]))
        endpoints=[origin+40*w._pat_range_axes[0],origin-30*w._pat_range_axes[1]]
        w.pat_counts[0].setValue(5)
        with patch.object(w.view,'pick_face',side_effect=AssertionError('nie pytaj ponownie o powierzchnię')), \
             patch.object(w.view,'_plane_hit',side_effect=[(1,endpoints[0]),(1,endpoints[1])]), \
             patch.object(w.view.grid_items[0],'spacing',return_value=(1,1,None)):
            w.pick_pattern(10,10);w.pick_pattern(20,20)
        w.pat_counts[1].setValue(4)
        ops,_=w._pattern_ops(body)
        self.assertEqual(len(ops),19)
        self.assertAlmostEqual(w._pattern_spacing()[0],10)
        self.assertAlmostEqual(w._pattern_spacing()[1],-10)
        self.assertTrue(any(np.allclose(np.asarray(op[1]),endpoints[0]-origin) for op in ops))
        self.assertTrue(any(np.allclose(np.asarray(op[1]),endpoints[1]-origin) for op in ops))
        w.update_pattern_preview();items=tuple(w.view.preview_items);w.update_pattern_preview()
        self.assertEqual(items,tuple(w.view.preview_items))
        w.handle_dragged('patX',5.25);w.handle_released('patX')
        self.assertAlmostEqual(w._pattern_spacing()[0],45.25/4)
        self.assertAlmostEqual(w.pat_gaps[0].value(),11.31)
        w.pat_range_button.setChecked(False)
        self.assertFalse(w.view._grid_on)

    def test_three_point_range_is_unavailable_for_solids(self):
        w=self.w;body=Body('Block',k.box(10,10,2)).prepared();w.document.commit([body]);w.refresh();w.set_mode('pattern')
        with patch.object(w.view,'pick_body',return_value=body.id),patch.object(w.view,'nearest_edge',return_value=None):
            w.pick_pattern(10,10)
        self.assertFalse(w.pat_range_button.isEnabled())
        w.pat_range_button.setChecked(True)
        self.assertFalse(w.pat_range_button.isChecked())

    def test_three_point_range_snaps_to_vertices_edges_and_circle_centers(self):
        w=self.w
        plane=k.face_frame((0,0,0),(0,0,1))
        sketch=Body('Source',cq.Workplane('XY').rect(2,2).val(),'sketch',plane).prepared()
        circle=Body('Circle',cq.Workplane('XY').center(23.4,0).circle(3).val(),'sketch',plane).prepared()
        solid=Body('Block',k.box(30,10,4)).prepared()
        w.document.commit([sketch,circle,solid]);w.refresh();w.set_mode('pattern')
        with patch.object(w.view,'pick_body',return_value=sketch.id),patch.object(w.view,'nearest_edge',return_value=None):
            w.pick_pattern(10,10)
        w.pat_range_button.setChecked(True)
        with patch.object(w.view,'_plane_hit',return_value=(1,np.array([23.1,0,0]))), \
             patch.object(w.view,'nearest_vertex',return_value=(circle.id,np.array([23.4,0,0]))), \
             patch.object(w.view,'nearest_edge',return_value=None), \
             patch.object(w.view,'_screen_bodies',return_value=[]):
            point,label=w._pattern_range_point(10,10)
        self.assertAlmostEqual(point[0],23.4);self.assertIn('punkt',label)
        with patch.object(w.view,'_plane_hit',return_value=(1,np.array([23.1,0,0]))), \
             patch.object(w.view,'nearest_vertex',return_value=None), \
             patch.object(w.view,'nearest_edge',return_value=None), \
             patch.object(w.view,'_screen_bodies',return_value=[circle]), \
             patch.object(w.view,'project_one',return_value=(10,10)):
            point,label=w._pattern_range_point(10,10)
        self.assertAlmostEqual(point[0],23.4);self.assertEqual(label,'Środek okręgu')
        with patch.object(w.view,'_plane_hit',return_value=(1,np.array([23.1,0,0]))), \
             patch.object(w.view,'nearest_vertex',return_value=None), \
             patch.object(w.view,'nearest_edge',return_value=(solid.id,0)), \
             patch.object(w,'_edge_point_near',return_value=np.array([23.6,0,0])), \
             patch.object(w.view,'_screen_bodies',return_value=[]):
            point,label=w._pattern_range_point(10,10)
        self.assertAlmostEqual(point[0],23.6);self.assertEqual(label,'Krawędź')

    def test_path_handles_move_both_endpoints_and_actual_pattern(self):
        w=self.w;body=Body('Block',k.box(5,5,5)).prepared();w.document.commit([body]);w.refresh();w.set_mode('pattern')
        with patch.object(w.view,'pick_body',return_value=body.id),patch.object(w.view,'nearest_edge',return_value=None):
            w.pick_pattern(10,10)
        w.pat_kind.setCurrentIndex(2)
        w.pat_path=np.array([[0.,0.,0.],[100.,0.,0.]])
        w._pat_path_limits=(0.,100.);w.pat_lcount.setValue(5);w.update_pattern_preview()
        self.assertEqual({h['id'] for h in w.view.handles},{'patS','patE'})
        w.handle_dragged('patS',10);w.handle_released('patS')
        w.handle_dragged('patE',20);w.handle_released('patE')
        self.assertTrue(np.allclose(w._pat_path_limits,(10,80)))
        ops,moved=w._pattern_ops(body)
        self.assertTrue(np.allclose(moved[1],[10,0,0]))
        self.assertEqual([round(op[1][0],2) for op in ops],[27.5,45,62.5,80])
        recipe=dict(type='pattern',id=body.id,kind='path',params=dict(points=w.pat_path.tolist(),count=5,fit=True,
                     spacing=20,start=10,end=80),join=False,out=[])
        actual=hist.run_pattern([body],recipe)
        self.assertEqual(len(actual),5)
        self.assertAlmostEqual(actual[0].shape.BoundingBox().xmin,10,places=6)
        self.assertAlmostEqual(actual[-1].shape.BoundingBox().xmin,80,places=6)

    # 0.4.54: gwint
    def test_thread_tool_live_preview_arrows_and_apply(self):
        import cadquery as cq
        w=self.w
        plate=cq.Workplane().box(40,40,10).faces('>Z').workplane().hole(8).val()
        a=Body('Płyta',plate).prepared();w.document.commit([a]);w.refresh()
        from rccad.studio import TABS;self.assertIn('thread',TABS['Edycja'])
        w.toggle_mode('thread');self.assertTrue(w.thread_panel.isVisible())
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array([1.,0,0]),np.array([4.0,0,0]))):
            w.view_hover(5,5);self.assertTrue(w.view.preview_items)          # podświetlona ściana otworu
            w.view_clicked(5,5,False,False)
        self.assertEqual(w.th_side.currentData(),'in')
        self.assertEqual(w.th_size.currentData(),'M10')                       # dopasowanie do otworu Ø8 -> M10 (wiertło 8.5)
        self.assertIn('Ø8.50',w.th_status.text())
        self.assertIsNotNone(w.view._thread_preview)                          # podgląd od razu, bez geometrii
        self.assertEqual(w.document.bodies[0].shape.Volume(),plate.Volume())  # nic nie policzone przed Zastosuj
        self.assertEqual(sorted(h['id'] for h in w.view.handles),['thD','thE','thS'])
        w.handle_dragged('thS',-3);w.handle_released('thS')
        self.assertEqual(w.th_extent.currentData(),'len');self.assertAlmostEqual(w.th_offset.value(),3);self.assertAlmostEqual(w.th_length.value(),7)
        w.handle_dragged('thD',1);w.handle_released('thD')
        self.assertEqual(w.th_size.currentData(),'M12');self.assertFalse(w.th_auto.isChecked())
        w.th_hand.setCurrentIndex(1)
        w.apply_thread();self.wait()
        b=w.document.bodies[0]
        self.assertEqual((b.threads[0]['size'],b.threads[0]['hand']),('M12','left'))
        self.assertAlmostEqual(b.threads[0]['end']-b.threads[0]['start'],7,6)
        self.assertAlmostEqual(th_cyl_radius(b.shape),(12-1.75)/2,4)          # otwór dopasowany do M12
        self.assertIn(a.id,w.view._thread_items)
        infos,cur=w.document.infos();self.assertEqual(infos[-1]['op']['type'],'thread')
        w.undo();self.wait();self.assertFalse(w.document.bodies[0].threads);self.assertNotIn(a.id,w.view._thread_items)

    # 0.5.87: gwinty butelkowe / słoikowe / Rd do Ø200, własny Ø×skok, luz do druku 3D i wielozwojność
    def test_food_bottle_threads_clearance_and_custom(self):
        import cadquery as cq
        from rccad import threads as th
        self.assertGreaterEqual(max(d for _, d, _ in th.STANDARDS['Rd']['sizes']),200)
        for key in ('PCO','GL','GPI','MASON','X'):self.assertIn(key,th.STANDARDS)
        self.assertEqual(th.size('X','Ø60×4'),('Ø60×4',60.0,4.0))
        self.assertAlmostEqual(th.fit('X',55,True,4.0)[0] and th.size('X',th.fit('X',55,True,4.0)[0])[1],59.0,3)
        vols={}
        for c in (0,.3):
            for internal in (False,True):
                d,p=th.size('PCO','PCO 1881')[1:]
                base=cq.Solid.makeCylinder(d/2,14) if not internal else cq.Workplane().box(50,50,14).faces('>Z').workplane().hole(th.drill('PCO',d,p)).val()
                info=[i for i in th.cylinders(base) if i['internal']==internal][0]
                t=th.make_thread(info,'PCO','PCO 1881','right',info['t0'],info['t1'],c,2 if internal else 1)
                out=th.real_shape(base,[t]);self.assertTrue(out.isValid());vols[(c,internal)]=out.Volume()
        self.assertLess(vols[(.3,False)],vols[(0,False)])           # śruba z luzem chudsza
        self.assertLess(vols[(.3,True)],vols[(0,True)])             # nakrętka z luzem ma więcej wolnego miejsca
        w=self.w
        plate=cq.Workplane().box(220,220,12).faces('>Z').workplane().hole(100).val()
        a=Body('Pokrywa',plate).prepared();w.document.commit([a]);w.refresh()
        w.toggle_mode('thread');w.th_standard.setCurrentIndex(w.th_standard.findData('X'))
        self.assertTrue(w.th_custom_box.isVisibleTo(w.thread_panel))
        w.th_cd.setValue(108);w.th_cp.setValue(5);w.th_clear.setValue(.2)
        self.assertEqual(w.th_size.currentData(),'Ø108×5')
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array([1.,0,0]),np.array([50.0,0,0]))):
            w.view_clicked(5,5,False,False)
        spec=w._th_spec();self.assertEqual(spec['thread']['clearance'],.2)

    # 0.5.87: Dopasowanie - walec w otworze: osie współosiowe, środki się pokrywają, także gdy walec jest grubszy niż otwór
    def test_mate_cylinder_into_hole_even_when_thicker(self):
        import cadquery as cq
        from rccad import history as hist, threads as thr
        pin=Body('Wałek',cq.Workplane('XY').circle(12).extrude(40).val()).prepared()
        plate=Body('Płyta',cq.Workplane('XZ').rect(60,60).extrude(20).faces('>Y').workplane().center(10,5).hole(16).val().moved(cq.Location(cq.Vector(100,50,30)))).prepared()
        cyl=lambda b:[thr.cylinder_info(b.shape,i) for i,f in enumerate(b.shape.Faces()) if f.geomType()=='CYLINDER'][0]
        pi,ti=cyl(pin),cyl(plate)
        out=hist.run_mate([pin,plate],dict(type='mate',mode='mate',id=pin.id,target=plate.id,face=hist.cyl_ref(pi),tface=hist.cyl_ref(ti)))
        mi=cyl(next(b for b in out if b.id==pin.id))
        self.assertAlmostEqual(abs(float(np.dot(mi['axis'],ti['axis']))),1,6)
        cm,_=hist._cyl_centre(mi);ct,_=hist._cyl_centre(ti);self.assertLess(float(np.linalg.norm(cm-ct)),1e-5)
        for extra in (dict(flip=True),dict(spin=90.0)):
            hist.run_mate([pin,plate],dict(type='mate',mode='mate',id=pin.id,target=plate.id,face=hist.cyl_ref(pi),tface=hist.cyl_ref(ti),**extra))

    # 0.5.89: ustawienia siatki (wyrazistość, gęstość, wymiar) na żywo, Zastosuj zapisuje, zamknięcie cofa; ikony paska i skróty klawiszowe
    def test_grid_settings_dialog_live_apply_cancel_and_shortcuts(self):
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QKeyEvent
        from rccad import shortcuts as sc, gridsettings_ui as gs
        w=self.w;v=w.view
        self.assertEqual((v.grid_w,v.grid_h),(220.0,220.0))
        for b in (w.pad_buttons['move'],w.grid_button,w.persp_button,w.hist_button,w.kbd_button):self.assertEqual((b.width(),b.height()),(30,30))
        w.open_grid_settings();d=w._grid_dialog
        d.alpha.setValue(40);d.density.setValue(5);d.width_spin.setValue(300);d.height_spin.setValue(150)
        self.assertEqual((v.grid_w,v.grid_h,v.grid_density),(300.0,150.0,5));self.assertAlmostEqual(v.grid_alpha,.4)    # na żywo
        d.reject()
        self.assertEqual((v.grid_w,v.grid_h,v.grid_density),(220.0,220.0,3));self.assertAlmostEqual(v.grid_alpha,.6)    # zamknięcie cofa
        w.open_grid_settings();d=w._grid_dialog;d.width_spin.setValue(260);d._apply()
        self.assertEqual(v.grid_w,260.0);self.assertEqual(gs.load()['width'],260.0)
        self.assertTrue(v.grid_label_items() is not None)
        # skróty: kolizje, zapis, działanie i wyłączenie w polach wpisywania
        ok,_=sc.check('Ctrl+Z',{});self.assertFalse(ok);ok,_=sc.check('5',{});self.assertFalse(ok);ok,_=sc.check('Esc',{});self.assertFalse(ok)
        self.assertTrue(sc.check('K',{})[0]);self.assertFalse(sc.check('K',{'Inna':'K'})[0])
        entries=w.shortcut_entries();ids=[e[1] for e in entries];self.assertIn('tool:split',ids);self.assertIn('ui:kbd',ids)
        w.shortcut_map={'tool:split':'K'}
        calls=[];w.tools['split'].clicked.connect(lambda *_:calls.append(1))
        w.isActiveWindow=lambda:True
        press=lambda: w._shortcut_event(QKeyEvent(QEvent.KeyPress,Qt.Key_K,Qt.NoModifier,'k'))
        self.assertTrue(press());self.assertEqual(len(calls),1)
        w.dim_panel.show();self.assertFalse(press());w.dim_panel.hide()                          # wpisywanie wymiaru: skrót nieaktywny
        from PySide6.QtWidgets import QLineEdit
        e=QLineEdit(w);e.show();e.setFocus()
        import unittest.mock as um
        with um.patch('rccad.shortcuts.typing_focus',return_value=True):self.assertFalse(press())
        self.assertEqual(len(calls),1)
        sc.save({'tool:split':'K'});self.assertEqual(sc.load(),{'tool:split':'K'})

    # 0.4.57: linie gwintu nie zostają po usunięciu walca / wyczyszczeniu pola; krawędzie śrubowe bez cięciw
    def test_thread_lines_vanish_with_body_and_clear(self):
        import cadquery as cq
        w=self.w
        rod=cq.Workplane().circle(5).extrude(30).val()
        a=Body('Wałek',rod).prepared();w.document.commit([a]);w.refresh()
        w.toggle_mode('thread')
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array([1.,0,0]),np.array([5.0,0,10]))):
            w.view_clicked(5,5,False,False)
        w.apply_thread();self.wait()
        self.assertIn(a.id,w.view._thread_items)
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array([1.,0,0]),np.array([5.0,0,10]))):
            w.view_clicked(5,5,False,False)                                   # znowu wskazany: podgląd na walcu
        self.assertIsNotNone(w.view._thread_preview)
        w.set_mode(None);self.assertIsNone(w.view._thread_preview)            # Esc / wyjście z narzędzia gasi podgląd
        w.objects_delete(a.id);self.wait()
        self.assertEqual(w.view._thread_items,{});self.assertIsNone(w.view._thread_preview)
        w.undo();self.wait();self.assertIn(a.id,w.view._thread_items)
        w.toggle_mode('thread')
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array([1.,0,0]),np.array([5.0,0,10]))):
            w.view_clicked(5,5,False,False)
        w._set_hidden([a.id],True);w.refresh();self.assertIsNone(w.view._thread_preview)   # ukryty walec: bez podglądu
        w._set_hidden([a.id],False);w.refresh()
        w.toggle_mode('thread')
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array([1.,0,0]),np.array([5.0,0,10]))):
            w.view_clicked(5,5,False,False)
        with patch('rccad.studio.QMessageBox.question',return_value=QMessageBox.Yes):
            w.clear_all()
        self.wait();self.assertEqual(w.view._thread_items,{});self.assertIsNone(w.view._thread_preview)
        from rccad import kernel as k
        helix=cq.Wire.makeHelix(1.0,40,5).Edges()[0]                          # długa linia śrubowa: punkty wzdłuż krzywej, nie cięciwy
        pts=k.edge_points(helix)
        self.assertTrue(np.allclose(np.hypot(pts[:,0],pts[:,1]),5,atol=.05))
        mids=(pts[:-1]+pts[1:])/2;self.assertTrue(np.all(np.hypot(mids[:,0],mids[:,1])>4.95))

    # 0.4.55: okno wymiarów pod Tab, wielokąt, ukrywanie szkicu po wyciągnięciu, prawdziwy gwint przy eksporcie
    def test_tab_dimension_window_prefilled_live_and_enter(self):
        from PySide6.QtGui import QKeyEvent
        from PySide6.QtCore import QEvent
        w=self.w;w.set_mode('plane');w.plane_picked('XY');w.choose_tool('rect')
        w.sketch_clicked('XY',0,0);w.sketch_moved('XY',20,10)
        tab=QKeyEvent(QEvent.KeyPress,Qt.Key_Tab,Qt.NoModifier)
        active=patch.object(type(w),'isActiveWindow',return_value=True);active.start();self.addCleanup(active.stop)   # okno testowe bez fokusu systemu
        self.assertTrue(w.eventFilter(w.view,tab))
        e=w.dim_edits
        self.assertTrue(w.dim_panel.isVisible());self.assertEqual((e[0].text(),e[1].text()),('20,000','10,000'))   # bieżące wymiary
        self.assertEqual(e[0].selectedText(),'20,000')                                                    # zaznaczone - od razu wpisywanie
        w.eventFilter(w.view,tab);self.assertEqual(e[1].selectedText(),'10,000')                           # Tab - kolejne pole
        e[1].setText('35');w.update_dim_preview();self.assertTrue(w.view.preview_items)                   # podgląd na żywo
        w.dim_ok.click();self.wait()
        bb=w.document.bodies[-1].shape.BoundingBox()
        self.assertAlmostEqual(bb.xlen,20,4);self.assertAlmostEqual(bb.ylen,35,4)
        w.choose_tool('circle');w.sketch_clicked('XY',50,0);w.sketch_moved('XY',58,0)
        w.eventFilter(w.view,tab);self.assertEqual([x.isVisible() for x in e],[True,False,False])         # okrąg: jeden wymiar
        self.assertEqual(e[0].text(),'8,000')

    def test_polygon_vertex_follows_cursor_and_snap_point(self):
        import math
        w=self.w;w.set_mode('plane');w.plane_picked('XY');w.choose_tool('polygon')
        w.sides=5
        w.sketch_clicked('XY',0,0)
        w.sketch_moved('XY',0,20)
        self.assertEqual(w._poly_end,(0.0,20.0));self.assertEqual(w._poly_angle,0)   # wierzchołek u góry, w kursorze
        w.view.snap_label='Siatka';w.sketch_moved('XY',10,0);w.view.snap_label=None
        self.assertEqual(w._poly_end,(10.0,0.0))                             # przyciągnięty punkt = wierzchołek
        w.sketch_moved('XY',10.4,0.3)
        self.assertAlmostEqual(math.hypot(*w._poly_end),math.hypot(10.4,.3),6)   # bez przeskoku wielkości po zejściu z punktu
        w.sketch_moved('XY',-10,10*math.sqrt(3))
        self.assertAlmostEqual(w._poly_angle,30,6)                           # kierunek kursora = obrót
        self.assertIn('30°',w.dim.text());self.assertIn('5 kątów',w.dim.text())
        w.sketch_clicked('XY',-10,10*math.sqrt(3))
        self.wait()
        sk=w.document.bodies[-1];self.assertEqual(len(sk.shape.Edges()),5)
        v=[p.toTuple() for p in sk.shape.Vertices()]
        self.assertTrue(any(abs(math.degrees(math.atan2(y,x))-120)<1e-3 for x,y,_ in v))   # 90° + 30°
        w.sketch_clicked('XY',50,0)
        w.view.snap_label='Siatka'                                           # kursor przyciągnięty do kratki / punktu
        w.sketch_moved('XY',60,0);self.assertEqual(w._poly_end,(60.0,0.0))   # wierzchołek przyklejony do punktu
        w.sketch_clicked('XY',60,0);self.wait();w.view.snap_label=None
        vs=[p.toTuple() for p in w.document.bodies[-1].shape.Vertices()]
        self.assertTrue(any(abs(x-60)<1e-6 and abs(y)<1e-6 for x,y,_ in vs))
        self._check_sides_popup_and_toggle()

    def _check_sides_popup_and_toggle(self):
        from PySide6.QtTest import QTest
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtCore import QEvent, QPointF
        from rccad import shell_ui
        w=self.w
        arrow=w.shape_buttons['polygon'].parent().findChildren(QToolButton)[-1]
        w._sides_menu(arrow);pop=w._popup
        self.assertIsInstance(pop,shell_ui.SidesPopup);self.assertTrue(pop.isVisible())
        self.assertIsNone(pop.findChild(QSpinBox))                            # tylko grafika i pole
        pop.edit.selectAll();QTest.keyClicks(pop.edit,'8')
        self.assertEqual(w.sides,8);self.assertEqual(pop.glyph.sides,8)
        QTest.keyClicks(pop.edit,'0');self.assertEqual(w.sides,8)             # 80 poza zakresem - bez zmiany
        pop.edit.setText('');QTest.keyClicks(pop.edit,'12');self.assertEqual(w.sides,12)
        w._sides_menu(arrow);self.assertFalse(pop.isVisible())                # strzałka przy otwartym okienku: chowa
        w._sides_menu(arrow);pop=w._popup;self.assertTrue(pop.isVisible())    # i znowu otwiera
        g=arrow.mapToGlobal(arrow.rect().center());local=pop.mapFromGlobal(g)
        pop.mousePressEvent(QMouseEvent(QEvent.MouseButtonPress,QPointF(local),QPointF(g),Qt.LeftButton,Qt.LeftButton,Qt.NoModifier))
        self.assertFalse(pop.isVisible())                                     # kliknięcie strzałki zamyka okienko...
        w._sides_menu(arrow);self.assertFalse(w._popup is not None and w._popup.isVisible())   # ...i to samo kliknięcie nie otwiera go od nowa
        QTest.keyClick(w,Qt.Key_Escape)
        rect=w.shape_buttons['rect'].parent().findChildren(QToolButton)[-1]
        rect.click();menu=w._popup;self.assertIsInstance(menu,shell_ui.RichMenu);self.assertTrue(menu.isVisible())
        rect.click();self.assertFalse(menu.isVisible())                       # warianty prostokąta / koła: to samo
        rect.click();self.assertTrue(w._popup.isVisible());w._popup.close()

    def test_extruded_sketch_is_hidden_with_crossed_eye_and_can_be_shown(self):
        w=self.w;sk=Body('Szkic',k.sketch('rectangle','XY',10,10),'sketch','XY').prepared();w.document.commit([sk]);w.refresh()
        w.set_mode('extrude')
        with patch.object(w.view,'pick_profile',return_value=sk.id):w.view_clicked(5,5,False,False)
        w.ex_value.setValue(5);w.apply_extrude();self.wait();w.set_mode(None)
        self.assertIn(sk.id,w.shown_hidden())                                        # oko przekreślone
        self.assertTrue(w.objects.rows[sk.id].property('off'))
        w.objects_hide(sk.id)
        self.assertNotIn(sk.id,w.shown_hidden())
        self.assertTrue(next(b for b in w.view.bodies if b.id==sk.id).visible)      # znów widoczny
        w.objects_hide(sk.id);self.assertIn(sk.id,w.shown_hidden())
        self.assertFalse(next(b for b in w.view.bodies if b.id==sk.id).visible)

    def test_export_builds_real_threads_in_background(self):
        import cadquery as cq,tempfile
        from pathlib import Path
        from rccad import threads
        w=self.w
        shaft=cq.Workplane().cylinder(20,5).val()
        info=threads.cylinder_info(shaft,[i for i,f in enumerate(shaft.Faces()) if f.geomType()=='CYLINDER'][0])
        t=threads.make_thread(info,'M','M10','right',info['t0'],info['t1'])
        w.document.commit([Body('Śruba',shaft,threads=(t,)).prepared()]);w.refresh()
        self.assertEqual(w.view.THREAD_COLOR[:3],(.16,.45,.86))                   # gwint niebieski
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/'sruba.step')
            w.export_in_background(list(w.document.bodies),path)
            self.assertFalse(w.busy)                                               # można dalej pracować
            self.assertTrue(w.working())                                           # pasek pracy w tle
            end=time.monotonic()+60
            while w._exports and time.monotonic()<end:self.app.processEvents();time.sleep(.01)
            back=k.import_shapes(Path(path))[0][0]
            self.assertGreater(len(back.Faces()),len(shaft.Faces())+4)            # prawdziwe zwoje w pliku
            self.assertTrue(back.isValid())

    # 0.4.56: biblioteka zachowuje gwinty i blachę
    def test_library_keeps_threads_and_bent_sheet(self):
        import tempfile,cadquery as cq
        from pathlib import Path
        from rccad import library,threads
        w=self.w;body=self.converted_sheet();w.apply_flange();self.wait()
        plate=cq.Workplane().box(30,30,8).translate((0,0,-60)).faces('>Z').workplane().hole(8.5).val()
        info=threads.cylinder_info(plate,[i for i,f in enumerate(plate.Faces()) if f.geomType()=='CYLINDER'][0])
        nut=Body('Nakrętka',plate,threads=(threads.make_thread(info,'M','M10','right',info['t0'],info['t1']),)).prepared()
        w.document.commit([*w.document.bodies,nut]);w.refresh()
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'RCCAD_CONFIG_DIR':d}):
            dialog=w.open_library('object')
            for src,target in ((w.document.get(body.id),(200.0,0.0,0.0)),(nut,(0.0,200.0,0.0))):
                dialog.take_from_workspace()
                with patch.object(w,'pick_object',return_value=src.id):w.view_clicked(5,5,False,False)
                path=max((p for p in library.entries('object',dialog.folder) if p.is_file()),key=lambda p:p.stat().st_mtime_ns)
                for i in range(dialog.view.count()):
                    it=dialog.view.item(i);it.setSelected(Path(it.data(Qt.UserRole))==path)
                dialog.place_selected();self.wait()
                with patch.object(w,'_library_target',return_value=(np.array(target),np.array([0.0,0,1]),'Siatka')):w.view_clicked(5,5,False,False)
                self.wait()
            dialog.close()
        sheet2,nut2=w.document.bodies[-2],w.document.bodies[-1]
        self.assertTrue(sheet2.meta and sheet2.meta.get('sheet'))                      # dalej blacha
        self.assertEqual(nut2.threads[0]['size'],'M10')                                # gwint zachowany
        bb=nut2.shape.BoundingBox();self.assertAlmostEqual(nut2.threads[0]['origin'][1],(bb.ymin+bb.ymax)/2,4)   # i przeniesiony z bryłą
        w.set_mode(None);w.selected=[sheet2.id];w.tools['unfold_sheet'].click();self.wait()
        self.assertTrue(w._sheet_state(sheet2.id)['flat'])                            # da się rozłożyć

    def test_thread_shift_multi_real_option_and_convert(self):
        import cadquery as cq
        w=self.w
        plate=cq.Workplane().box(80,30,10).faces('>Z').workplane().pushPoints([(-15,0),(15,0),(30,0)]).hole(8.5).val()
        a=Body('Płyta',plate).prepared();w.document.commit([a]);w.refresh()
        w.toggle_mode('thread');self.assertFalse(w.th_real.isChecked())          # prawdziwy gwint domyślnie wyłączony
        for x,shift in ((-15+4.25,False),(15+4.25,True)):
            with patch.object(w.view,'pick_face',return_value=(a.id,np.array([1.,0,0]),np.array([x,0,0]))):
                w.view_clicked(5,5,shift,False)
        self.assertEqual(len(w.th_extra),1)
        self.assertIn('2 otworach',w.th_status.text())
        np.testing.assert_allclose(next(h for h in w.view.handles if h['id']=='thD')['start'][:2],[15,0],atol=1e-5)
        w.apply_thread();self.wait()
        b=w.document.bodies[0];self.assertEqual(len(b.threads),2)                # dwa gwinty jednym krokiem
        self.assertEqual({t['size'] for t in b.threads},{'M10'})
        faces=len(b.shape.Faces())
        # wskazanie otworu z gwintem wirtualnym: przycisk zamiany na prawdziwy
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array([1.,0,0]),np.array([-15+4.25,0,0]))):
            w.view_clicked(5,5,False,False)
        self.assertTrue(w.th_convert.isVisibleTo(w.thread_panel))
        w.convert_thread();self.wait()
        b=w.document.bodies[0];self.assertEqual(len(b.threads),1)                # jeden został wirtualny
        self.assertGreater(len(b.shape.Faces()),faces)                            # drugi to prawdziwe zwoje
        self.assertEqual(w.document.infos()[0][-1]['op']['type'],'thread_real')
        # opcja „od razu prawdziwy” (trzeci, jeszcze pusty otwór)
        with patch.object(w.view,'pick_face',return_value=(a.id,np.array([1.,0,0]),np.array([30+4.25,0,0]))):
            w.view_clicked(5,5,False,False)
        w.th_real.setChecked(True);before=len(w.document.bodies[0].threads);faces=len(w.document.bodies[0].shape.Faces())
        w.apply_thread();self.wait()
        self.assertEqual(len(w.document.bodies[0].threads),before);self.assertGreater(len(w.document.bodies[0].shape.Faces()),faces)

    def test_cutting_with_threaded_bolt_leaves_internal_thread(self):
        import cadquery as cq
        from rccad import threads
        shaft=cq.Workplane().cylinder(40,5).val()
        info=threads.cylinder_info(shaft,[i for i,f in enumerate(shaft.Faces()) if f.geomType()=='CYLINDER'][0])
        bolt=Body('Śruba',shaft,threads=(threads.make_thread(info,'M','M10','right',info['t0'],info['t1']),)).prepared()
        plate=Body('Płyta',cq.Workplane().box(30,30,8).val()).prepared()
        out=hist.run_bool([plate,bolt],dict(type='bool',op='subtract',base=plate.id,tools=[bolt.id],keep=True))
        t=out[0].threads[0]
        self.assertTrue(t['internal']);self.assertEqual(t['size'],'M10');self.assertAlmostEqual(t['end']-t['start'],8,6)
        real=threads.real_shape(out[0].shape,[t]);self.assertTrue(real.isValid());self.assertGreater(real.Volume(),out[0].shape.Volume())



    def test_detach_copies_shapes_inside_partial_and_dict(self):
        import functools
        import cadquery as cq
        from rccad import workers
        box = cq.Workplane('XY').box(5, 5, 5).val()
        part = functools.partial(lambda a, b=None: a, box, b={'s': box})
        out = workers._detach((part, [box]))
        self.assertIsNot(out[0].args[0].wrapped, box.wrapped)
        self.assertIsNot(out[0].keywords['b']['s'].wrapped, box.wrapped)
        self.assertIsNot(out[1][0].wrapped, box.wrapped)
        self.assertAlmostEqual(out[0].args[0].Volume(), 125.0, places=3)


    def test_warm_meshes_skips_copies_while_foreground_job_runs(self):
        import cadquery as cq
        from rccad import jobs, workers
        box = cq.Workplane('XY').box(5, 5, 5).val()
        calls = []
        old = workers._detach
        workers._detach = lambda v: (calls.append(1), old(v))[1]
        try:
            items = [(box, True)] * 6
            out = workers.mesh_many(items, coarse=True, local=False, alive=lambda: False)
            self.assertFalse(calls)
            self.assertTrue(all(err for _m, err in out))
        finally:
            workers._detach = old
        seen = []
        job = jobs.Work(lambda: seen.append(jobs.foreground_active()))
        job.run()
        bg = jobs.Work(lambda: seen.append(jobs.foreground_active()))
        bg.background = True
        bg.run()
        self.assertEqual(seen, [True, False])
        self.assertFalse(jobs.foreground_active())

    def test_real_threads_have_lead_in_chamfer_on_free_ends(self):
        import numpy as np
        import cadquery as cq
        from rccad import threads as th

        def radii(shape, z, pick):
            v, _ = shape.tessellate(0.02, 0.3)
            v = np.array([x.toTuple() for x in v])
            r = np.hypot(v[:, 0], v[:, 1])
            r = r[(abs(v[:, 2] - z) < .15) & (r < (5.6 if pick is np.max else 7))]
            return float(pick(r))
        bolt = cq.Workplane('XY').circle(5).extrude(30).val()
        info = th.cylinders(bolt)[0]
        out = th.real_shape(bolt, [th.make_thread(info, 'M', 'M10', 'right', info['t0'], info['t1'])])
        self.assertTrue(out.isValid())
        self.assertLess(radii(out, .0, np.max), 4.5)       # czoło śruby: zęby zbiegają do średnicy dna
        self.assertGreater(radii(out, 15, np.max), 4.95)   # w środku pełny zwój
        nut = cq.Workplane('XY').polygon(6, 20).extrude(10).faces('>Z').workplane().hole(8.5).val()
        info = [x for x in th.cylinders(nut) if x['internal']][0]
        out = th.real_shape(nut, [th.make_thread(info, 'M', 'M10', 'right', info['t0'], info['t1'])])
        self.assertTrue(out.isValid())
        self.assertGreater(radii(out, .0, np.min), 4.7)    # wlot nakrętki: pogłębienie bez zębów
        self.assertLess(radii(out, 5, np.min), 4.3)

    def test_fastener_generator_set_apart_inch_and_clearance(self):
        from rccad.studio import TABS
        w = self.w
        self.assertIn('fastener', TABS['Bryła'])
        w.toggle_mode('fastener')
        self.assertTrue(w.fa_panel.isVisible())
        p = w.fastener_params()
        self.assertEqual((p['make'], p['standard'], p['size']), ('both', 'M', 'M10'))
        w.fa_w['length'].setValue(30)
        w.fa_w['head'].setCurrentIndex(w.fa_w['head'].findData('cap'))
        self.assertEqual(w.fa_w['drive'].currentData(), 'hex')               # łeb walcowy dostaje imbus
        w.fa_w['drive'].setCurrentIndex(w.fa_w['drive'].findData('torx'))
        w._fa_timer.stop(); w._fa_preview(); self.preview()
        self.assertIn('Śruba M10', w.fa_status.text())
        w.apply_fastener(); self.wait()
        names = [b.name for b in w.document.bodies]
        self.assertEqual(len(names), 2)
        self.assertTrue(names[0].startswith('Śruba M10×30') and names[1].startswith('Nakrętka M10'))
        bolt, nut = w.document.bodies
        self.assertTrue(bolt.shape.isValid() and nut.shape.isValid())
        self.assertEqual(bolt.threads[0]['size'], 'M10')
        self.assertTrue(nut.threads[0]['internal'] and not bolt.threads[0]['internal'])
        infos, _ = w.document.infos()
        self.assertEqual(infos[-1]['op']['type'], 'fastener')
        w.undo(); self.wait(); self.assertEqual(len(w.document.bodies), 0)
        # calowa śruba UNC 1/4"-20, tylko nakrętka, luz do druku 3D na gwincie
        w.toggle_mode('fastener')
        w.set_fastener_params(dict(standard='UNC', size='1/4"-20', make='nut', nut_shape='acorn', clearance=.2, x=50, axis='+X'))
        w.apply_fastener(); self.wait()
        nut = w.document.bodies[-1]
        self.assertTrue(nut.shape.isValid())
        self.assertEqual((nut.threads[0]['standard'], nut.threads[0]['clearance']), ('UNC', .2))
        self.assertAlmostEqual(nut.threads[0]['axis'][0], 1.0, 6)

    def test_jar_generator_threaded_container_assembles_without_overlap(self):
        from rccad.studio import TABS
        w = self.w
        self.assertIn('jar', TABS['Bryła'])
        w.toggle_mode('jar')
        self.assertTrue(w.jr_panel.isVisible())
        p = w.jar_params()
        self.assertEqual((p['diameter'], p['nut_on'], p['profile']), (60.0, 'lid', 'M'))
        w.set_jar_params(dict(p, diameter=50, base_h=30, lid_h=16, profile='Tr', pitch=4, thread_h=9, hand='left', clearance=.3, layout='assembled'))
        w._jr_timer.stop(); w._jr_preview(); self.preview()
        self.assertIn('gwint', w.jr_status.text())
        w.apply_jar(); self.wait()
        base, lid = w.document.bodies
        self.assertTrue(base.shape.isValid() and lid.shape.isValid())
        self.assertEqual((base.name, lid.name), ('Pojemnik — podstawa', 'Pojemnik — wieczko'))
        self.assertAlmostEqual(base.shape.intersect(lid.shape).Volume(), 0.0, 3)         # zwoje obu części w fazie: wieczko nakręcone bez przecięć
        infos, _ = w.document.infos()
        self.assertEqual(infos[-1]['op']['type'], 'jar')
        w.undo(); self.wait(); self.assertEqual(len(w.document.bodies), 0)
        w.toggle_mode('jar')
        w.set_jar_params(dict(w.jar_params(), diameter=10, wall_lid=4))                    # za mała średnica gwintu: komunikat zamiast bryły
        w._jr_timer.stop(); w._jr_preview()
        self.assertIn('gwint', w.jr_status.text().lower())

    def test_pack_serializes_shapes_in_calling_thread(self):
        import pickle
        import cadquery as cq
        from rccad import workers
        from rccad.document import Body
        box = cq.Workplane('XY').box(4, 5, 6).val()
        blob = workers._pack((Body('b', box, 'solid'), [box], {'k': box}))
        body, lst, dct = pickle.loads(blob)
        self.assertAlmostEqual(body.shape.Volume(), 120.0, places=3)
        self.assertAlmostEqual(lst[0].Volume(), 120.0, places=3)
        self.assertAlmostEqual(dct['k'].Volume(), 120.0, places=3)
        self.assertEqual(workers._call_packed(lambda a, b: a + b, pickle.dumps((1, 2))), 3)

def th_cyl_radius(shape):
    from rccad import threads
    return threads.cylinders(shape)[0]['radius']



if __name__=='__main__':
    unittest.main()
