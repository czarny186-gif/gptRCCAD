"""Procesy liczące: siatki i sprawdzanie brył w osobnych procesach, a przeliczanie historii bez siatek stanów pośrednich."""
import os, tempfile, unittest
from unittest.mock import patch
import cadquery as cq
from rccad import kernel as k, history as hist, workers
from rccad.document import Body, Document


def plate(i):
    return k.hole(k.box(30, 30, 4), 3, 15, 15).translate((i * 40, 0, 0))


class WorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = patch.dict(os.environ, {'RCCAD_WORKERS': '2'})
        cls.env.start()
        workers.start(wait=True)

    @classmethod
    def tearDownClass(cls):
        workers.shutdown()
        cls.env.stop()

    def test_pool_meshes_like_the_main_process(self):
        self.assertTrue(workers.ready())
        self.assertEqual(workers.size(), 2)
        shapes = [plate(i) for i in range(3)]
        remote = workers.mesh_many([(s, True) for s in shapes])
        for shape, (mesh, error) in zip(shapes, remote):
            self.assertIsNone(error)
            local = k.display_mesh(shape)
            self.assertEqual(len(mesh.triangles), len(local.triangles))
            self.assertEqual(sorted(mesh.edges), sorted(local.edges))
        face = cq.Face.makePlane(10, 10)
        (_, ok), (none, error) = workers.mesh_many([(shapes[0], True), (face, True)])
        self.assertIsNone(ok)
        self.assertIsNone(none)
        self.assertIn('zamkniętej bryły', error)          # komunikat błędu wraca z procesu liczącego

    def test_document_meshes_many_bodies_in_parallel_on_open(self):
        d = Document()
        d.commit([Body(f'P{i}', plate(i)).prepared() for i in range(4)])
        path = os.path.join(tempfile.mkdtemp(), 'p.rccadx')
        d.save(path)
        with patch.object(workers, 'mesh_many', wraps=workers.mesh_many) as spy:
            loaded = Document.load(path)
        self.assertEqual(len(spy.call_args[0][0]), 4)            # cztery bryły jednym wywołaniem (procesy)
        self.assertTrue(all(b.mesh is not None and len(b.mesh.triangles) for b in loaded.bodies))

    def test_history_rebuild_meshes_only_shown_state(self):
        with k.deferred_mesh():
            self.assertIsNone(Body('A', k.box(1, 1, 1)).prepared().mesh)
        self.assertIsNotNone(Body('A', k.box(1, 1, 1)).prepared().mesh)
        d = Document()
        a = Body('A', k.box(10, 10, 10)).prepared()
        d.commit([a])
        for dx in (5, 7, 9):
            recipe = dict(type='transform', id=a.id, mode='move', v=[float(dx), 0.0, 0.0])
            d.commit(hist.run_recipe(d.bodies, recipe), label='Przekształcenie', op=recipe)
        states = d.states()
        edited = [Body('A', k.box(12, 10, 10), id=a.id).prepared()]
        new, failed = hist.recompute(states, 1, edited)
        self.assertEqual(failed, 0)
        self.assertTrue(all(b.mesh is None for b in new[-1][0]))          # bez siatek w trakcie przeliczania
        shown = d.meshed(new[-1][0])
        self.assertTrue(all(b.mesh is not None for b in shown))
        self.assertAlmostEqual(shown[0].shape.Volume(), 1200, 6)

    def test_sheet_corners_trimmed_in_processes_match_local(self):
        from rccad import sheetmetal as shm
        t = 1.0
        base = dict(o=[0, 0, 0], x=[1, 0, 0], y=[0, 1, 0], z=[0, 0, 1], lx=60, ly=40, lz=t)
        edges = [([60, 0, t], [60, 40, t], [1, 0, 0]), ([60, 40, t], [0, 40, t], [0, 1, 0]), ([0, 40, t], [0, 0, t], [-1, 0, 0]), ([0, 0, t], [60, 0, t], [0, -1, 0])]
        flanges = [dict(kind='base', p0=a, p1=b, n=[0, 0, 1], m=m, r=1, angle=90, length=10) for a, b, m in edges]
        flanges += [dict(kind='tip', parent=i, side='in', r=1, angle=90, length=4) for i in range(4)]

        def clear():
            for cache in (shm._BUILD_CACHE, shm._PARTS_CACHE, shm._OPS_CACHE):
                cache.clear()
            for order in (shm._BUILD_ORDER, shm._PARTS_ORDER, shm._OPS_ORDER):
                order.clear()
        for joint in ('parallel', 'sheet'):
            recipe = dict(base=base, t=t, flanges=flanges, rules=dict(gap=.1, relief='none', relief_size=3, joint=joint, miter=True, auto_corners=True, kfactor=.44))
            clear()
            with patch.object(workers, 'ready', return_value=False):
                local = shm.build_sheet(recipe)
            clear()
            with patch.object(workers, 'run_affine', wraps=workers.run_affine) as spy:
                remote = shm.build_sheet(recipe)
            self.assertTrue(spy.call_count >= 2, joint)                   # dwa poziomy kołnierzy, każdy w procesach
            self.assertLess(local.cut(remote).Volume() + remote.cut(local).Volume(), 1e-6, joint)
            self.assertEqual(len(remote.Solids()), 1)

    def test_fast_triangles_match_reference_and_coarse_mesh_is_refined(self):
        import numpy as np
        make = lambda: cq.Workplane().box(60, 60, 5).faces('>Z').workplane().rarray(8, 8, 6, 6).hole(3).edges('|Z').fillet(.4).val()
        big = make()
        self.assertTrue(k.heavy(big))
        fine = k.display_mesh(big)
        vertices, triangles = big.tessellate(.12, k.FINE_ANGLE)
        self.assertEqual(len(fine.triangles), len(triangles))
        tri = fine.vertices[fine.triangles]
        ref = np.array([v.toTuple() for v in vertices])[np.array(triangles)]
        signed = lambda p: float(np.einsum('ij,ij->i', p[:, 0], np.cross(p[:, 1], p[:, 2])).sum() / 6)
        self.assertAlmostEqual(signed(tri), signed(ref), 2)                  # te same trójkąty, ta sama orientacja ścian
        big = make()                                                           # świeży kształt bez siatki
        body = Body('P', big).prepared()
        self.assertFalse(body.mesh.fine)                                       # duża bryła: najpierw zgrubna siatka
        self.assertLess(len(body.mesh.triangles), len(fine.triangles))
        (refined,) = workers.fine_meshes([big])
        self.assertTrue(refined.fine)
        self.assertEqual(sorted(refined.edges), sorted(body.mesh.edges))       # krawędzie do wskazywania bez zmian
        self.assertEqual(len(refined.triangles), len(fine.triangles))

    def test_sheet_operations_run_in_the_sheet_process_and_match_local(self):
        import pickle
        from rccad import sheetedit as she
        t = 1.0
        base = dict(o=[0, 0, 0], x=[1, 0, 0], y=[0, 1, 0], z=[0, 0, 1], lx=60, ly=40, lz=t)
        rules = dict(gap=.1, relief='none', relief_size=3, joint='sheet', miter=True, auto_corners=True, kfactor=.44)
        plate = Body('Blacha', k.box(60, 40, t), meta={'sheet': she.state(dict(base=base, t=t, flanges=[], rules=rules))}).prepared()
        flanges = [dict(kind='base', p0=[60, 0, t], p1=[60, 40, t], n=[0, 0, 1], m=[1, 0, 0], r=1, angle=90, length=10),
                   dict(kind='base', p0=[60, 40, t], p1=[0, 40, t], n=[0, 0, 1], m=[0, 1, 0], r=1, angle=90, length=10)]
        recipe = dict(type='sheetbuild', id=plate.id, base=base, t=t, flanges=flanges, rules=rules)
        with patch.object(workers, 'call_any', wraps=workers.call_any) as spy:
            remote = hist.run_recipe([plate], recipe)[0]
        self.assertGreaterEqual(spy.call_count, 2)                                 # łączenie części i siatka w procesach
        self.assertTrue(remote.mesh is not None and remote.mesh.fine)             # siatka policzona w procesie
        with patch.object(workers, 'ready', return_value=False):
            local = hist.run_recipe([plate], recipe)[0]
        self.assertLess(remote.shape.cut(local.shape).Volume() + local.shape.cut(remote.shape).Volume(), 1e-6)
        self.assertEqual(remote.meta['sheet']['recipe'], local.meta['sheet']['recipe'])
        flat = hist.run_recipe([remote], dict(type='sheetmode', id=plate.id, state=remote.meta['sheet'], flat=True, sync=False))[0]
        self.assertTrue(flat.meta['sheet']['flat'])
        again = pickle.loads(pickle.dumps(flat.shape))                             # przesyłanie kształtów blachy (BREP)
        self.assertAlmostEqual(again.Volume(), flat.shape.Volume(), 6)
        self.assertEqual(len(again.Edges()), len(flat.shape.Edges()))

    def test_fillet_preview_in_process_reuses_the_sent_shape(self):
        shape = cq.Workplane().box(60, 40, 20).faces('>Z').workplane().rarray(15, 15, 3, 2).rect(5, 5).cutBlind(-8).val()
        ids = [i for i, e in enumerate(shape.Edges()) if e.geomType() == 'LINE' and abs(e.tangentAt(0).z) > .99][:6]
        token = ('b', 1)
        first, scope = workers.call_affine(('mod',), hist.mod_preview_job, token, shape, ids, None, 1.0, 'fillet', 4.0)
        self.assertEqual(sorted(scope), sorted(ids))                                           # bez krawędzi stycznych
        again, _scope = workers.call_affine(('mod',), hist.mod_preview_job, token, None, ids, None, 1.5, 'fillet', 6.0)   # bez bryły
        local = hist.mod_preview(shape, set(ids), None, 1.5, 'fillet', 6.0)
        self.assertGreater(len(first.triangles), 0)
        self.assertAlmostEqual(float(again.vertices.min()), float(local.vertices.min()), 3)
        self.assertAlmostEqual(float(again.vertices.max()), float(local.vertices.max()), 3)
        with self.assertRaises(workers.Unavailable) as caught:                                 # inna bryła nie wysłana
            workers.call_affine(('mod',), hist.mod_preview_job, ('c', 2), None, ids, None, 1.0, 'fillet', 4.0)
        self.assertIsInstance(caught.exception.__cause__, LookupError)

    def test_previews_are_computed_in_processes(self):
        from functools import partial
        wire = k.sketch('rectangle', 'XY', 20, 10)
        makers = [partial(k.extrude, wire, 'XY', 15.0, False), partial(k.extrude_dir, wire, [0, 0, 1], -5.0, 0.0)]
        a, b = k.box(20, 20, 20), k.box(10, 10, 40).translate((5, 5, -10))
        with patch.object(k, 'display_mesh', side_effect=AssertionError('liczone w oknie zamiast w procesie')):
            meshes = hist.background(hist.preview_meshes, makers, .3)
            cut = hist.background(hist.mesh_of, k.boolean, ('subtract', a, [b]), .3)
        self.assertEqual(len(meshes), 2)
        self.assertAlmostEqual(float(meshes[0].vertices[:, 2].max()), 15, 3)
        self.assertGreater(len(cut.triangles), 12)

    def test_persistent_boolean_shapes_are_reused_and_match_local(self):
        a=Body('A',k.box(20,20,10)).prepared()
        far=Body('Far',k.box(10,10,10).translate((200,0,0))).prepared()
        tool=k.box(3,24,12).translate((8,-2,-1))
        local=hist.combine([a,far],[tool],'cut')
        with patch.object(workers,'call_affine',wraps=workers.call_affine) as spy:
            first=hist.offloaded(hist.combine,[a,far],[tool],'cut')
            self.assertEqual(spy.call_count,2)
            spy.reset_mock()
            again=hist.offloaded(hist.combine,[a,far],[tool],'cut')
            self.assertEqual(spy.call_count,1)
            self.assertTrue(all(p[2] is None for p in spy.call_args.args[4]))
        self.assertEqual([b.id for b in first],[b.id for b in local])
        for remote in (first,again):
            for x,y in zip(remote,local):
                self.assertLess(x.shape.cut(y.shape).Volume()+y.shape.cut(x.shape).Volume(),1e-6)
        self.assertIs(first[-1],far)

    def test_portable_section_mesh_is_cached_in_worker_and_keeps_chamber_open(self):
        import uuid,numpy as np
        from rccad.sectionmesh import cached_cap_mesh
        mesh=k.display_mesh(k.box(20,20,20).cut(k.box(10,10,10).translate((5,5,5))))
        key=('section-material-test',);token=uuid.uuid4().hex
        status,_=workers.call_affine(key,cached_cap_mesh,token,None,[0,1,0,-10])
        self.assertEqual(status,'missing')
        status,cap=workers.call_affine(key,cached_cap_mesh,token,mesh,[0,1,0,-10])
        self.assertEqual(status,'ready')
        p=cap.vertices[cap.triangles];area=np.linalg.norm(np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]),axis=1).sum()/2
        self.assertAlmostEqual(float(area),300,3)
        status,again=workers.call_affine(key,cached_cap_mesh,token,None,[0,1,0,-11])
        self.assertEqual(status,'ready');self.assertEqual(len(cap.triangles),len(again.triangles))

    def test_bulk_extrusion_builds_exact_tools_in_worker(self):
        from functools import partial
        base=Body('Plate',k.box(60,60,10)).prepared()
        faces=[cq.Face.makeFromWires(cq.Wire.makeCircle(1,cq.Vector(5+i%5*10,5+i//5*10,10),cq.Vector(0,0,1))) for i in range(25)]
        makers=[partial(k.extrude_face,f,(0,0,1),-10) for f in faces]
        with patch.object(k,'valid',side_effect=AssertionError('exact tools built in GUI process')):
            result=hist.offloaded(hist.combine_makers,[base],makers,'cut')
        self.assertEqual(len(result),1);self.assertTrue(result[0].shape.isValid())
        self.assertAlmostEqual(base.shape.Volume()-result[0].shape.Volume(),250*__import__('math').pi,4)

    def test_prefetched_regions_match_complete_pattern_members(self):
        plane=k.Frame((0,0,10),(1,0,0),(0,0,1))
        sketches=[Body(str(i),cq.Wire.makeCircle(1,cq.Vector(5+i%10*5,5+i//10*5,10),cq.Vector(0,0,1)),kind='sketch',plane=plane,group='p').prepared() for i in range(100)]
        data=workers.call_any(hist.prepare_sketch_regions,hist.light(sketches))
        self.assertEqual(len(data),1)
        key,frame,ids,faces,fast=data[0]
        self.assertEqual(len(faces),100);self.assertEqual({item[1] for item in fast},set(ids))


if __name__ == '__main__':
    unittest.main()


class ShutdownTests(unittest.TestCase):
    def test_close_kills_busy_worker_processes(self):
        """Zamknięcie programu kończy siłą także procesy w trakcie liczenia - inaczej blokują folder programu przy podmianie wersji."""
        with patch.dict(os.environ, {'RCCAD_WORKERS': '2'}):
            workers.start(wait=True)
            self.assertTrue(workers.ready())
            procs = [p for pool in (*workers._pools, workers._mesh_pool) for p in (getattr(pool, '_processes', None) or {}).values()]
            self.assertTrue(procs)
            try:
                workers.close()
                for p in procs:
                    p.join(10)
                self.assertTrue(all(not p.is_alive() for p in procs))
                self.assertFalse(workers.start())           # po zamknięciu nic nie startuje od nowa
            finally:
                workers._closing = False
