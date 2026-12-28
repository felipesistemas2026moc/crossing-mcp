"""Synthetic cadence checks. Real FFmpeg and DIS, optional local RIFE."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import cadencia_adaptativa as cad
import autonomia as au


def moving(i):
    b = np.full((180,320,3), (44,19,22), np.uint8)
    for x in range(0,320,20):
        cv.line(b,(x,0),(x,179),(63,38,37))
    u = 46+round(6*i)
    cv.circle(b,(u,90),33,(55,202,255),-1,cv.LINE_AA)
    cv.circle(b,(u,90),27,(150,245,252),2,cv.LINE_AA)
    cv.circle(b,(u+9,82),5,(5,10,25),-1,cv.LINE_AA)
    return b


def centroid(frame):
    return float(np.where(frame[:,:,2]>150)[1].mean())


class Model:
    meio = False
    def quadro(self,a,b,u):
        return cv.addWeighted(a,1-u,b,u,0)


class Cadencia(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='crossing-cadencia-test-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve(strict=True)
        self.out = self.root/'converted.mp4'

    def write(self, frames, rate=16):
        path = self.root/'original.mp4'
        enc = cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'mp4v'),rate,(320,180))
        self.assertTrue(enc.isOpened())
        try:
            for frame in frames:
                enc.write(frame)
        finally:
            enc.release()
        return path

    def read(self, rate, n, audio=False):
        self.assertEqual(cad.midia.sondar(self.out)['audio'],audio)
        cap = cv.VideoCapture(str(self.out))
        try:
            self.assertEqual(cap.get(cv.CAP_PROP_FPS),rate)
            out = []
            while True:
                ok,frame = cap.read()
                if not ok:
                    break
                out.append(frame)
            self.assertEqual(len(out),n)
            return out
        finally:
            cap.release()

    def convert(self,path,n=24,rate=24,q='previa',**kw):
        result = cad.converter(path,self.out,n,rate,q,lambda:False,**kw)
        self.assertNotIn(str(self.root),json.dumps(result,allow_nan=False))
        if result['usado']:
            self.assertEqual(sum(result[k] for k in ('originais','rife','dis','preservados')),n)
        return result

    def test_wan_16_to_24(self):
        src = self.write(map(moving,range(33)))
        with patch.object(cad,'_rede',side_effect=AssertionError) as load:
            report = self.convert(src,n=48,terminal=True)
            load.assert_not_called()
        self.assertEqual((report['dis'],report['originais']),(32,16))
        self.assertTrue(report['ancora_terminal'])
        points = list(map(centroid,self.read(24,48)))
        self.assertLess(max(abs(np.diff(points)-4)),1.5)
        self.assertLess(points[-1],centroid(moving(32))-2)

    def test_ordinary_15_to_30_with_last_pose(self):
        report = self.convert(self.write(map(moving,range(15)),15),30,30)
        self.assertFalse(report['ancora_terminal'])
        pts = list(map(centroid,self.read(30,30)))
        self.assertLess(abs(pts[-1]-centroid(moving(14))),.5)
        self.assertGreater(min(np.diff(pts)),.5)

    def test_inferred_extra_endpoint(self):
        report = self.convert(self.write(map(moving,range(17))))
        self.assertTrue(report['ancora_terminal'])
        self.assertEqual(report['dis'],16)

    def test_native_rate_no_file(self):
        report = self.convert(self.write(map(moving,range(24)),24))
        self.assertFalse(report['usado'])
        self.assertFalse(self.out.exists())

    def test_comfyui_8_to_24_real_encoded_motion(self):
        # Match a two-second ToonCrafter clip's clock, without a GPU or weights.
        src = self.root/'testsrc.mp4'
        subprocess.run(cad.midia.BASE+['-f','lavfi','-i','testsrc2=size=512x320:rate=8',
            '-frames:v','16','-c:v','libx264','-crf','16','-pix_fmt','yuv420p',
            '-threads','2',str(src)],check=True,timeout=25,creationflags=cad.midia.FLAGS)
        results = []
        for kind in ('baseline','comfyui'):
            path = self.root/(kind+'.mp4')
            reports = []
            with patch.object(cad,'_rede',side_effect=AssertionError) as load:
                au._join([(src,2,kind)],path,512,320,2,None,0,lambda:False,
                         qualidade='previa',relatorio=reports)
                load.assert_not_called()
            review = au._review(path,lambda:False)
            self.assertEqual((review['quadros'],review['fps']),(48,24))
            results.append(review['repeticoes_quase_exatas_pct'])
        report, = reports
        self.assertEqual((report['plano'],report['metodo'],report['ancora_terminal']),(1,'dis',False))
        self.assertGreater(report['dis'],24)
        self.assertGreater(results[0],50)
        self.assertLess(results[1],15)

    def test_comfyui_endpoints_and_two_cuts(self):
        parts = []
        for hz,level in ((6,34),(16,120),(24,204)):
            frames = [moving(i) for i in range(hz+1)]
            for im in frames:
                im[:28] = level
            frames[-1][:28] = 250  # This endpoint belongs outside each one-second shot.
            src = self.write(frames,hz).rename(self.root/f'shot-{hz}.mp4')
            parts.append((src,1,'comfyui'))
        reports = []
        au._join(parts,self.out,320,180,3,None,0,lambda:False,qualidade='previa',relatorio=reports)
        self.assertEqual([r['metodo'] for r in reports],['dis','dis','nativo'])
        self.assertTrue(all(r['ancora_terminal'] for r in reports))
        levels = [im[:20].mean() for im in self.read(24,72,audio=True)]
        np.testing.assert_allclose(levels,np.repeat([34,120,204],24),atol=10)

    def test_comfyui_preserves_clip_audio(self):
        src = self.write(map(moving,range(8)),8)
        sound = self.root/'tone.mp4'
        subprocess.run(cad.midia.BASE+cad.midia.entrada(src)+['-f','lavfi','-i',
            'sine=frequency=440:duration=1','-c:v','copy','-c:a','aac',str(sound)],
            check=True,timeout=25,creationflags=cad.midia.FLAGS)
        au._join([(sound,1,'comfyui')],self.out,320,180,1,None,0,lambda:False,qualidade='previa')
        decoded = subprocess.run(cad.midia.BASE+cad.midia.entrada(self.out)+['-vn','-ar','48000',
            '-ac','1','-f','s16le','pipe:1'],stdout=subprocess.PIPE,check=True,timeout=25,
            creationflags=cad.midia.FLAGS).stdout
        samples = np.frombuffer(decoded,dtype='<i2')
        self.assertGreaterEqual(len(samples),47000)
        self.assertGreater(np.std(samples),500)

    def test_unsupported_rate_reports_ffmpeg(self):
        report = self.convert(self.write(map(moving,range(12)),12))
        self.assertFalse(report['usado'])
        self.assertEqual(report['metodo'],'ffmpeg')
        self.assertTrue(report['revisar'])
        self.assertIn('FFmpeg',report['avisos'][0])
        self.assertFalse(self.out.exists())

    def test_two_internal_cuts_keep_their_timestamps(self):
        panels = [np.full_like(moving(0),v) for v in (18,150,74)]
        src = self.write([panels[0]]*4+[panels[1]]*8+[panels[2]]*4,8)
        report = self.convert(src,n=48)
        self.assertEqual(report['protecoes']['flash'],2)
        levels = [im.mean() for im in self.read(24,48)]
        np.testing.assert_allclose(levels,np.repeat([18,150,74],[12,24,12]),atol=10)

    def test_protected_hold_cut_flash_occlusion(self):
        self.assertEqual(cad._par(moving(0),moving(1),True,'alta')[1],'impacto')
        self.assertEqual(cad._par(moving(0),moving(0),False,'alta')[1],'pausa')
        self.assertEqual(cad._par(moving(0),np.full_like(moving(0),254),False,'alta')[1],'flash')
        red = np.full_like(moving(0),(5,5,240))
        green = np.full_like(red,(5,125,5))
        self.assertEqual(cad._par(red,green,False,'alta')[1],'corte')
        self.assertIn(cad._par(moving(0),moving(32),False,'alta')[1],('oclusao','distorcao'))
        with patch.object(cad.post,'risco_distorcao',return_value=(.33,.5)):
            self.assertEqual(cad._par(moving(0),moving(1),False,'alta')[1],'distorcao')

    def test_never_blend_across_flash(self):
        black = np.full_like(moving(0),18)
        white = np.full_like(black,245)
        report = self.convert(self.write([black]*5+[white]+[black]*10))
        self.assertEqual(report['metodo'],'protegido')
        self.assertEqual(report['protecoes']['flash'],2)
        values = [x.mean() for x in self.read(24,24)]
        self.assertGreater(max(values),230)
        self.assertFalse(any(40<x<215 for x in values))

    def test_manual_impact_hold(self):
        src = self.write(map(moving,range(17)))
        r = self.convert(src,preservar=[8])
        self.assertEqual(r['protecoes']['impacto'],2)
        self.assertGreaterEqual(r['preservados'],2)

    def test_rife_recycled_and_middle_only(self):
        src = self.write(map(moving,range(9)))
        model = Model()
        model.meio = True
        with patch.object(cad,'_rede',return_value=model) as load:
            r = self.convert(src,12,q='alta')
            load.assert_called_once()
        self.assertEqual(r['rife'],0)
        self.assertEqual(r['metodo'],'dis')
        self.assertTrue(r['avisos'])

    def test_optional_rife_arbitrary_time(self):
        src = self.write(map(moving,range(9)))
        with patch.object(cad,'_rede',return_value=Model()):
            r = self.convert(src,12,q='alta')
        self.assertGreater(r['rife'],0)
        self.assertFalse(r['avisos'])
        self.read(24,12)

    def test_missing_model_degrades_explicitly(self):
        src = self.write(map(moving,range(9)))
        with patch.object(cad,'_rede',side_effect=ValueError('private path')) as load:
            r = self.convert(src,12,q='alta')
            load.assert_called_once()
        self.assertEqual(r['metodo'],'dis')
        self.assertIn('RIFE',r['avisos'][0])
        self.assertNotIn('private',r['avisos'][0])

    def test_session_cache_key_tracks_weights(self):
        weights = self.root/'fake.onnx'
        weights.write_bytes(b'1')
        with patch.object(cad,'_session',None), patch.object(cad,'_key',None), \
             patch.object(cad.rife3d,'_path',return_value=(weights,'a'*64)), \
             patch.object(cad.rife3d,'carregar',side_effect=[Model(),Model()]) as load:
            first = cad._rede(lambda:False)
            self.assertIs(first,cad._rede(lambda:False))
            load.assert_called_once()
            weights.write_bytes(b'22')
            self.assertIsNot(first,cad._rede(lambda:False))
            self.assertEqual(load.call_count,2)

    def test_cancellation_and_existing_target(self):
        src = self.write(map(moving,range(17)))
        checks = iter([False]*10)
        with self.assertRaises(InterruptedError):
            cad.converter(src,self.out,24,24,'previa',lambda:next(checks,True))
        self.assertFalse(self.out.exists())
        with self.assertRaisesRegex(ValueError,'IMPACTO'):
            self.convert(src,preservar=[17])
        self.out.write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError,'DESTINO'):
            self.convert(src)
        self.assertEqual(self.out.read_bytes(),b'keep')

    @unittest.skipUnless(cad.rife3d.estado()['configurado'],'RIFE opcional, sem baixar pesos.')
    def test_rife_local(self):
        model = cad._rede(lambda:False)
        src = self.write(map(moving,range(9)))
        report = self.convert(src,12,q='alta')
        if not model.meio:
            self.assertGreater(report['rife'],0)
        self.read(24,12)


if __name__ == '__main__':
    unittest.main()
