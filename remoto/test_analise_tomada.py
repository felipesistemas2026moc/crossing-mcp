"""Temporary, synthetic motion and audio fixtures. No uploads, accounts or local media."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import cv2 as cv
import numpy as np
import imageio_ffmpeg

sys.path.insert(0,str(Path(__file__).resolve().parent))
from analise_tomada import analisar


class TestShot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix="CrossingShot-")
        cls.addClassCleanup(cls.tmp.cleanup)
        root=Path(cls.tmp.name).resolve()
        cls.video=root/"base.mp4"
        cls.sound=root/"fx.mp4"
        cls.pan=root/"pan.mp4"
        rng=np.random.default_rng(16)
        pattern=rng.integers(0,255,(192,340,3),dtype=np.uint8)
        pattern=cv.GaussianBlur(pattern,(5,5),.8)
        for path in [cls.video,cls.pan]:
            writer=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*"mp4v"),24,(320,180))
            if not writer.isOpened():
                raise RuntimeError("Test MP4 encoder unavailable")
            try:
                for i in range(72):
                    if path==cls.pan:
                        image=np.roll(pattern,2*i,axis=1)[:180,:320]
                    else:
                        image=(pattern[:180,:320]//3).copy()
                        start=52+min(90,i//2*6)
                        image[48:130,start:start+68]=pattern[20:102,20:88]
                        if i>=48:
                            image[:]=218
                    writer.write(image)
            finally:
                writer.release()
        data=np.zeros(48000,np.int16)
        for start in [16000,35200]:
            data[start:start+350]=rng.integers(-22000,22000,350,dtype=np.int16)
        audio=root/"events.wav"
        with wave.open(str(audio),"wb") as f:
            f.setparams((1,2,16000,0,"NONE","none"))
            f.writeframes(data.tobytes())
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-i",str(cls.video),
                        "-i",str(audio),"-c:v","copy","-c:a","aac",str(cls.sound)],check=True,timeout=20)

    def test_hold_and_cut(self):
        report,images=analisar(self.video)
        encoded=json.dumps(report,allow_nan=False)
        self.assertNotIn(self.tmp.name,encoded)
        self.assertEqual(report["quadros"],72)
        self.assertIn(2.,report["cortes_s"])
        self.assertGreater(report["exposicoes"]["dois"],8)
        self.assertIn([2.,3.],report["exposicoes"]["pausas_s"])
        self.assertEqual(report["audio"]["estado"],"sem faixa")
        self.assertEqual(len(report["amostras_s"]),24)
        self.assertEqual(len(images),4)
        for data in images:
            self.assertIsNotNone(cv.imdecode(np.frombuffer(data,dtype=np.uint8),cv.IMREAD_COLOR))

    def test_camera(self):
        pan=analisar(self.pan)[0]["movimento"]
        actor=analisar(self.video)[0]["movimento"]
        self.assertGreater(pan["camera_p90_px"],1.5)
        self.assertLess(pan["centro_relativo_p90_px"],.5)
        self.assertGreater(actor["centro_relativo_p90_px"],4)
        self.assertGreater(pan["pares_movimento_global"],30)

    def test_audio(self):
        data,_=analisar(self.sound,eventos=[1.,dict(segundo=2.)])
        json.dumps(data,allow_nan=False)
        audio=data["audio"]
        self.assertEqual(audio["estado"],"medido")
        self.assertEqual(len(audio["envelope_dbfs"]),16)
        self.assertLessEqual(abs(audio["sincronia"][0]["desvio_ms"]),20)
        self.assertEqual(audio["sincronia"][1]["estado"],"rever")
        self.assertAlmostEqual(audio["sincronia"][1]["desvio_ms"],200,delta=20)

    def test_window(self):
        data,_=analisar(self.sound,segundos=[2.2],eventos=[1.,2.2])
        self.assertTrue(data["parcial"])
        self.assertGreater(data["inicio_s"],1.5)
        self.assertLess(min(abs(2.2-s) for s in data["amostras_s"]),.022)
        sync=data["audio"]["sincronia"]
        self.assertEqual(sync[0]["estado"],"fora da janela")
        self.assertLessEqual(abs(sync[1]["desvio_ms"]),20)

    def test_full_context_and_distinct_drawings(self):
        data,_=analisar(self.sound,segundos=[2.2],eventos=[1.,2.2],foco=False)
        self.assertFalse(data["parcial"])
        self.assertEqual(data["amostras_s"][0],0.)
        self.assertAlmostEqual(data["amostras_s"][-1],71/24,places=3)
        self.assertLess(min(abs(2.2-s) for s in data["amostras_s"]),.022)
        self.assertGreaterEqual(data["exposicoes_amostradas"],16)
        self.assertEqual(data["audio"]["sincronia"][0]["estado"],"próximo")
        self.assertEqual(data["audio"]["sha256_pcm"],analisar(self.sound)[0]["audio"]["sha256_pcm"])

    def test_guardrails(self):
        invalid=Path(self.tmp.name)/"invalid.mp4"
        invalid.write_bytes(b"not an mp4 file")
        with self.assertRaises(ValueError):
            analisar(invalid)
        for kwargs in (dict(segundos=[3.2]),dict(segundos=[-1]),dict(eventos=[{}]),
                       dict(segundos=[float("nan")]),dict(eventos=[True]),dict(eventos=[1]*13)):
            with self.assertRaises(ValueError):
                analisar(self.video,**kwargs)


if __name__=="__main__":
    unittest.main()
