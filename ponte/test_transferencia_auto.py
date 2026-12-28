"""Somente mídias artificiais em pasta temporária. Sem acesso à biblioteca."""
from contextlib import ExitStack
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / ".deps"), str(HERE), str(HERE.parent)]

import cv2 as cv
import numpy as np
from PIL import Image
import transferencia_auto as tr
import neural_atores as na


class Tomada(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="teste-guia-")
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name).resolve()
        sem_pesos = patch.dict(os.environ, {"TRAVESSIA_MODELS": str(self.pasta/"modelos")})
        sem_pesos.start()
        self.addCleanup(sem_pesos.stop)
        self.resultado = self.pasta / "saidas"
        self.guia = self.pasta/"guia.mp4"
        self.fotos = [self.pasta/"a.png", self.pasta/"b.jpg"]
        for i, p in enumerate(self.fotos):
            pic = np.zeros((90, 48, 4), np.uint8)
            if i:
                pic[:] = 245
            cv.circle(pic, (24, 17), 11, (180, 140, 90, 255), -1)
            cv.rectangle(pic, (10, 26), (38, 84), (120, 60+i*140, 33, 255), -1)
            Image.fromarray(pic if not i else pic[:, :, :3]).save(p)

    def criar(self, dois=True, corte=None, sumir=None, fps=16, n=24):
        with ExitStack() as st:
            out = tr._gravar(st, self.guia, 160, 96, fps)
            for j in range(n):
                pic = np.zeros((96, 160, 3), np.uint8)
                if corte is not None and j >= corte:
                    pic[:] = 240
                cv.rectangle(pic, (12+j, 16), (44+j, 85), (22, 62, 225), -1)
                if dois and j != sumir:
                    cv.rectangle(pic, (113-j, 12), (138-j, 85), (216, 34, 40), -1)
                out.send(pic)

    def test_cor_por_ator_e_sincronia(self):
        self.criar()
        r = tr.preparar(self.guia, self.fotos, self.resultado, .25, 1.)
        self.assertEqual(set(r), set(tr._NOMES))
        for k, p in r.items():
            self.assertEqual(p.name, tr._NOMES[k])
            self.assertTrue(p.is_file())
        with Image.open(r["mascara_referencia"]) as img:
            self.assertGreater(img.getpixel((40, 50))[2], 230)
            self.assertGreater(img.getpixel((120, 50))[0], 230)
            self.assertGreater(min(img.getpixel((4, 4))), 230)
        for key in ["video", "mascara_video"]:
            frames = list(tr.captura._video(r[key], 16, 0., 2., 32, lambda: False))
            self.assertEqual(len(frames), 16)
            self.assertLess(frames[0][40, 6].max(), 24)
            self.assertGreater(frames[0][40, 25, 2], 200)
            self.assertLess(frames[-1][40, 25].max(), 30)
            self.assertGreater(frames[-1][40, 100, 0], 200)

    def test_troca_de_lados_e_corte_ambiguo(self):
        for mesmo in (False, True):
            with ExitStack() as st:
                out = tr._gravar(st, self.guia, 160, 96, 16)
                for i in range(12):
                    p=np.zeros((96,160,3),np.uint8)
                    a,b=(224,65,35),(22,62,225)
                    if mesmo:b=a
                    if i>=6:a,b=b,a
                    cv.rectangle(p,(16,14),(48,85),a,-1)
                    cv.rectangle(p,(111,12),(140,85),b,-1)
                    out.send(p)
            if mesmo:
                self.assertRaisesRegex(ValueError,'ambíguas',tr.ordem_entre_planos,self.guia,[0,.375])
            else:
                self.assertEqual(tr.ordem_entre_planos(self.guia,[0,.375]),[(0,1),(1,0)])

    def test_um_ator(self):
        self.criar(False)
        r = tr.preparar(self.guia, self.fotos[:1], self.resultado, 0., 17/16)
        self.assertEqual(tr.dividir(r["video"], 0, 17/16)[0]["quadros"], 17)

    def test_controle_usa_ultimo_quadro_da_tomada(self):
        self.criar(n=16)
        fontes = tr.preparar(self.guia, self.fotos, self.resultado, 0., 1., quadros_saida=13)
        for chave in ("video", "mascara_video"):
            quadros = list(tr.captura._video(fontes[chave], 16, 0., 2., 32, lambda: False))
            self.assertEqual(len(quadros), 13)
            self.assertGreater(quadros[0][40, 14, 2], 180)
            self.assertLess(quadros[-1][40, 24, 2], 75)
            self.assertGreater(quadros[-1][40, 57, 2], 180)
        for n in range(5, 82):
            k = 1 + 4*((n-1)//4)
            frames = sorted(tr._amostras_controle(n, k))
            self.assertEqual((len(frames), frames[0], frames[-1]), (k, 0, n-1))
            self.assertLessEqual(max(np.diff(frames)), 2)
        for ruim in [0, 1, 13.0, 14, 17, True]:
            with self.assertRaises(ValueError):
                tr._amostras_controle(16, ruim)

    def test_converte_fps_e_preserva_intervalo(self):
        self.criar(fps=24, n=36)
        r = tr.preparar(self.guia, self.fotos, self.resultado, .125, 17/16)
        for key in ("video", "mascara_video"):
            frames = list(tr.captura._video(r[key], 16, 0., 2., 32, lambda: False))
            self.assertEqual(len(frames), 17)
            self.assertGreater(frames[0][40, 20, 2], 190)
            self.assertLess(frames[-1][40, 20].max(), 35)

    def test_foto_com_dois_atores(self):
        self.criar()
        pic = np.zeros((64, 96, 4), np.uint8)
        pic[8:53, 18:35] = 255
        pic[8:53, 58:73] = 255
        Image.fromarray(pic).save(self.fotos[0])
        with self.assertRaisesRegex(ValueError, "Duas silhuetas"):
            tr.preparar(self.guia, self.fotos, self.resultado, 0, 1.)
        self.assertFalse(list(self.resultado.iterdir()))

    def test_separa_caixas_em_fundo_complexo(self):
        seg = tr._Segmentador()
        seg.tem_pose = True
        seg.tem_recorte = True
        pic = np.random.default_rng(12).integers(0, 90, (96, 160, 3), dtype=np.uint8)
        pic[9:77, 19:39] = 255
        pic[7:80, 101:132] = 255
        with patch.object(seg, "dw") as dw, patch.object(seg, "recorte",
                                                       side_effect=lambda a: a[:, :, 0] > 220):
            dw.return_value.caixas.return_value = [(101, 7, 31, 73), (19, 9, 20, 68)]
            masks = seg.mascaras(pic, 2)
        tr._validar_ms(masks, 2)
        saida, _ = tr._associar(pic, masks, [])
        self.assertTrue(saida[0][40, 33])
        self.assertTrue(saida[1][55, 120])

    def test_corte_e_sugestao(self):
        self.criar(corte=9)
        tom = tr.dividir(self.guia, 0., 1.5)
        self.assertEqual([t["quadros"] for t in tom], [9, 15])
        self.assertEqual(tom[1]["inicio"], 9/16)
        with self.assertRaisesRegex(ValueError, r"Corte em 0\.5625s.+início"):
            tr.preparar(self.guia, self.fotos, self.resultado, 0., 1.5)
        self.assertFalse(list(self.resultado.iterdir()))
        tr.preparar(self.guia, self.fotos, self.resultado, tom[1]["inicio"], tom[1]["duracao"])

    def test_perda_de_ator_bloqueia_antes_da_publicacao(self):
        self.criar(sumir=3)
        with self.assertRaisesRegex(ValueError, r"Guia em 0\.1875s"):
            tr.preparar(self.guia, self.fotos, self.resultado, 0., 1.)
        self.assertFalse(list(self.resultado.iterdir()))

    def test_associacao_apos_cruzar(self):
        def pares(x, y):
            img = np.zeros((96, 160, 3), np.uint8)
            img[12:35, x:x+20] = (120, 255, 63)
            img[59:80, y:y+20] = (190, 23, 62)
            ms = [img[:, :, 1] == 255, img[:, :, 0] == 190]
            return img, ms
        prev = []
        for x in (20, 41, 58, 72, 96, 124):
            pic, ms = pares(x, 140-x)
            saida, prev = tr._associar(pic, ms[::-1], prev)
            self.assertTrue(np.array_equal(saida[0], ms[0]))

    def test_repara_apenas_o_ator_ainda_visivel(self):
        # The detector drops most of the right actor on a kick and reverses
        # its output order. Its original crop is still visible in the RGB.
        pic = np.random.default_rng(23).integers(0, 45, (96, 160, 3), np.uint8)
        a, b = np.zeros((2, 96, 160), bool)
        a[9:89, 13:49], b[7:88, 105:151] = True, True
        pic[a], pic[b] = [205, 90, 32], [40, 160, 245]
        parcial = b.copy()
        parcial[24:] = False
        _, prev = tr._associar(pic, [a, b], [])
        with self.assertRaisesRegex(ValueError, "Área"):
            tr._associar(pic, [parcial, a], prev)
        saida = tr._recuperar_mascaras([a, b], [parcial, a], pic, pic.copy())
        tr._validar_ms(saida, 2)
        atual, _ = tr._associar(pic, saida, prev)
        self.assertTrue(np.array_equal(atual[0], a))
        self.assertTrue(np.array_equal(atual[1], b))
        self.assertFalse(parcial[50, 125])

        # The current frame really lost that region. Do not paint it back.
        agora = pic.copy()
        agora[b & ~parcial] = 0
        saida = tr._recuperar_mascaras([a, b], [a, parcial], pic, agora)
        self.assertFalse(saida[1][50, 125])
        with self.assertRaisesRegex(ValueError, "Área"):
            tr._associar(agora, saida, prev)
        self.assertEqual(len(tr._recuperar_mascaras([a, b], [a], pic, agora)), 1)

    def test_ambiguidade_de_movimento_nao_redistribui_pixels(self):
        pic = np.zeros((96, 160, 3), np.uint8)
        a, b = np.zeros((2, 96, 160), bool)
        a[8:80, 10:35], b[8:80, 95:135] = True, True
        dupla = a | b
        novas = [dupla, b.copy()]
        self.assertIs(tr._recuperar_mascaras([a, b], novas, pic, pic), novas)
        with self.assertRaisesRegex(ValueError, 'Oclusão'):
            tr._validar_ms(novas, 2)

    def test_ambiguidades(self):
        m = np.zeros((96, 96), bool)
        m[:50, :30] = True
        with self.assertRaisesRegex(ValueError, "Oclusão"):
            tr._validar_ms([m, m], 2)
        with self.assertRaisesRegex(ValueError, "ambígua"):
            tr._associar(np.zeros((96, 96, 3), np.uint8), [m, m], [])

    def test_entradas_recusadas(self):
        self.criar()
        for fotos, ini, dur in [([],0,1), (self.fotos*2,0,1), (self.fotos[:1]*2,0,1),
                                (self.fotos,-1,1), (self.fotos,0,2),
                                (self.fotos,0,float("nan"))]:
            with self.subTest(fotos=fotos, ini=ini, dur=dur), self.assertRaises(ValueError):
                tr.preparar(self.guia, fotos, self.resultado, ini, dur)

    def test_preserva_saida_existente(self):
        self.criar()
        self.resultado.mkdir()
        p = self.resultado/"ref_mask.jpg"
        p.write_bytes(b"anterior")
        with self.assertRaises(FileExistsError):
            tr.preparar(self.guia, self.fotos, self.resultado, 0., 1.)
        self.assertEqual(p.read_bytes(), b"anterior")
        self.assertEqual(list(self.resultado.iterdir()), [p])

    def test_gpu_ausente_e_cancelamento(self):
        with patch.object(na, "_perfil", return_value=dict(disponivel=False, ausentes=["GPU"])):
            with self.assertRaisesRegex(ValueError, "GPU"):
                tr.executar_gpu("scail-2", self.guia, self.fotos, self.resultado, 0, 17, "Teste")
        with self.assertRaises(InterruptedError):
            tr.executar_gpu("scail-2", self.guia, self.fotos, self.resultado, 0, 17,
                            "Teste", cancelar=lambda: True)
        self.assertFalse(self.resultado.exists())

    def test_preparo_gpu_e_contrato_sem_pesos(self):
        def corpo(_, caixa, completo):
            x, y, w, h = caixa
            pontos = np.ones((18, 3))
            pontos[:, 0] = (x+w*np.linspace(.2, .8, 18))/160
            pontos[:, 1] = (y+h*np.linspace(.15, .8, 18))/96
            return pontos, pontos.copy()
        for motor, fps in (("scail-2", 16), ("multianimate", 15)):
            self.criar(fps=fps)
            def fake(raiz, cfg, pasta, cancel, prazo):
                self.assertEqual(cfg["fps"], fps)
                self.assertEqual(len(cfg["mascaras"]), 1 if motor == "scail-2" else 2)
                controle = "mascara_referencia" if motor == "scail-2" else "pose_referencia"
                self.assertTrue(Path(cfg[controle]).is_file())
                shutil.copyfile(cfg["guia"], cfg["saida"])
                return 0
            with patch.object(na, "_perfil", return_value=dict(disponivel=True, ausentes=[])), \
                    patch.object(na, "_raiz", return_value=self.pasta), \
                    patch.object(na, "_processo", side_effect=fake), \
                    patch.object(tr.captura, "diagnostico", return_value={"disponivel": True}), \
                    patch.object(tr._Segmentador, "dw") as dw:
                dw.return_value.corpo.side_effect = corpo
                result = tr.executar_gpu(motor, self.guia, self.fotos, self.resultado/motor,
                                         0., 17, "Duas pessoas se aproximam.")
            self.assertTrue(result.is_file())


if __name__ == "__main__":
    unittest.main()
