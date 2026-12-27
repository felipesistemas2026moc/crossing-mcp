"""Testes de contrato e FFmpeg. Nenhum modelo, rede ou GPU são necessários."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / ".deps"), str(HERE), str(HERE.parent)]

from PIL import Image, ImageDraw
import filme as f
import midia
import neural
import neural_atores as an
import worker_elenco as worker


class Elenco(unittest.TestCase):
    def test_scail_visual_in_preflight_and_download(self):
        import preparar_elenco_gpu as installer
        name = "models_clip_open-clip-xlm-roberta-large-vit-huge-14-onlyvisual.pth"
        self.assertIn(worker.SC + "/" + name, worker.REQUISITOS["scail-2"])
        [(repo, dest, files)] = installer.manifesto("scail-2")
        self.assertEqual((repo, dest), (installer.SCAIL, worker.SC))
        self.assertEqual(files.count(name), 1)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="crossing-test-elenco-")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        home = self.dir / "biblioteca"
        for p in (patch.object(f, "HOME", home), patch.object(midia, "HOME", home),
                  patch.dict(os.environ, {v: "" for v in an.AMBIENTES.values()})):
            p.start()
            self.addCleanup(p.stop)
        self.m = f.pasta("midia")
        pic = Image.new("RGB", (96, 54), "black")
        ImageDraw.Draw(pic).ellipse((15, 8, 44, 46), fill="white")
        pic.save(self.m/"mascara.png")
        ImageDraw.Draw(pic).ellipse((19, 10, 44, 30), fill="blue")
        pic.save(self.m/"ref.png")
        self.op = dict(motor="scail-2", referencia="midia/ref.png", mascara_referencia="midia/mascara.png",
                       guia="midia/guia.mp4", mascaras=["midia/a.mp4"], texto="Dois artistas em cena",
                       quadros=17)

    def video(self, nome="guia.mp4", x=15, fps=16):
        src = f"color=black:size=96x54:rate={fps},drawbox=x={x}:y=9:w=25:h=31:c=white:t=fill"
        subprocess.run(midia.BASE+["-f", "lavfi", "-i", src, "-frames:v", "17", "-an",
                        "-threads", "1", "-c:v", "libx264", "-preset", "ultrafast", str(self.m/nome)],
                       check=True, creationflags=midia.FLAGS, timeout=20)

    def test_diagnostico_nao_downloada_ou_inventa_disponibilidade(self):
        with patch.object(an, "_processo") as proc:
            estados = an.diagnosticar_elenco_neural()["motores"]
        self.assertEqual(len(estados), 2)
        self.assertTrue(all(not a["disponivel"] and a["ausentes"] for a in estados))
        proc.assert_not_called()

    def test_recusa_worker_na_biblioteca(self):
        with patch.dict(os.environ, {"CROSSING_SCAIL2":str(self.m)}):
            self.assertFalse(an._perfil("scail-2")["disponivel"])
            with self.assertRaises(ValueError):
                an._raiz("scail-2")

    def test_perfil_ausencia_de_gpu(self):
        root = self.dir/"scail"
        root.mkdir(mode=0o700)
        for path in [an._python(root)] + [root / n for n in worker.REQUISITOS["scail-2"]]:
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(b"arquivo do teste")
            path.chmod(0o600)
        with patch.dict(os.environ, {"CROSSING_SCAIL2":str(root)}), patch.object(an, "_processo", return_value=11):
            st = an._perfil("scail-2")
            self.assertFalse(st["disponivel"])
            self.assertIn("GPU via PyTorch", st["ausentes"])

    def test_recusa_entradas_invalidas(self):
        for dif in ({"motor":"inventado"}, {"guia":"../art.mp4"}, {"lora":"../bad"},
                    {"texto":"https://externo/teste"}, {"vistas":["midia/ref.png"]},
                    {"mascaras":[]}, {"referencia":"@1"}, {"pose_referencia":"midia/ref.png"},
                    {"forca_lora":1.3}, {"quadros":25.5}, {"quadros":74},
                    {"motor":"multianimate"}, {"semente":-1}):
            with self.subTest(dif=dif), self.assertRaises(ValueError):
                an.animar_elenco_neural(**(self.op|dif))

    def test_bloqueia_sem_ambiente_antes_da_fila(self):
        self.video()
        self.video("a.mp4")
        r = an.animar_elenco_neural(**self.op)
        self.assertFalse(r["executado"] or r["disponivel"])
        with self.assertRaisesRegex(ValueError, "Sem inferência"):
            an.animar_elenco_neural(**self.op, validar_apenas=False)
        self.assertFalse((f.HOME / "tarefas").exists())

    def test_mascara_assincrona_ou_guia_curto(self):
        self.video()
        self.video("a.mp4",fps=13)
        with self.assertRaisesRegex(ValueError, "duração"):
            an.animar_elenco_neural(**self.op)
        with self.assertRaisesRegex(ValueError, "curto"):
            an.animar_elenco_neural(**(self.op|{"quadros":49}))

    def test_configuracao_scail(self):
        cfg = dict(self.op, mascaras_vistas=["mv1"], vistas=["a"], lora="luz", forca_lora=.71,
                   semente=22, substituir=True, largura=896, altura=512, saida="destino")
        args = worker.argumentos_scail(cfg)
        self.assertIn("--replace_flag", args)
        self.assertEqual(args[args.index("--additional_ref_mask_image")+1], "mv1")
        self.assertEqual(args[args.index("--lora_path")+1], "loras/luz.safetensors")
        self.assertIn("--prompt=" + cfg["texto"], args)

    def test_sem_segredos_no_worker(self):
        with patch.dict(os.environ, {"HF_TOKEN":"teste", "CROSSING_SEGREDO":"teste", "PYTHONPATH":"teste"}):
            env = an._ambiente()
        self.assertEqual(env["HF_HUB_OFFLINE"], "1")
        self.assertFalse(set(env) & {"HF_TOKEN","CROSSING_SEGREDO","PYTHONPATH"})

    def test_duas_mascaras_iguais_sao_recusadas(self):
        self.video("a.mp4")
        with self.assertRaisesRegex(ValueError, "duplicadas"):
            an._validar_mascaras([self.m/"a.mp4"]*2, 17, self.dir, lambda: False)

    def test_execucao_scail_e_multi_sem_pesos(self):
        for sc in (True, False):
            with self.subTest(scail=sc):
                fps = 16 if sc else 15
                for nome,x in (("a",10),("b",58),("guia",33)):
                    self.video(f"{nome}{fps}.mp4", x=x, fps=fps)
                op = dict(self.op, mascara_referencia=self.op["mascara_referencia"] if sc else None,
                          motor="scail-2" if sc else "multianimate", pose_referencia=None if sc else "midia/mascara.png",
                          guia=f"midia/guia{fps}.mp4", mascaras=[f"midia/a{fps}.mp4"])
                if not sc:
                    op["mascaras"].append(f"midia/b{fps}.mp4")
                def mock_worker(base, cfg, pasta, cancel, segundos):
                    self.assertEqual(len(cfg["mascaras"]),1 if sc else 2)
                    self.assertEqual(cfg["fps"], fps)
                    self.assertTrue(Path(cfg["guia"]).is_relative_to(pasta))
                    shutil.copyfile(cfg["guia"], cfg["saida"])
                    return 0
                with patch.object(an, "_perfil", return_value=dict(disponivel=True, ausentes=[])), \
                        patch.object(an, "_raiz", return_value=self.dir), \
                        patch.object(an, "_processo", side_effect=mock_worker), \
                        patch("tarefas.iniciar", side_effect=lambda tipo, dados:dados):
                    job = an.animar_elenco_neural(**op, validar_apenas=False)
                    result = neural.executar(job, lambda *_: None, lambda: False)
                    self.assertTrue(f.recurso(result["fonte"]).is_file())
                    self.assertEqual(result["quadros"], 17)
                    self.assertFalse(result["audio"])

    def test_cancelamento_nao_executa(self):
        with self.assertRaises(InterruptedError):
            neural.executar({"elenco_neural": self.op}, lambda *_:None, lambda:True)


if __name__ == "__main__":
    unittest.main()
