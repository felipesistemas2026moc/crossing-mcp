"""Tomadas COCO18 em memória, sem arquivos, vídeo, modelos ou rede."""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]

import numpy as np
import gesto2d
from leitura2d import converter
from pauta2d import Encenacao, Partitura
from tempo_gesto import Movimento


def tomada(n=24, dupla=False):
    # 600 pixels por altura do ator, piso em y=750 e câmera 16:9.
    p = np.zeros((18, 3))
    p[:, 2] = .9
    p[8, :2], p[11, :2] = [480, 450], [520, 450]
    ang, rosto = np.radians([30, -12])
    peito = [500, 450] + 600 * .262 * np.array([np.sin(ang), -np.cos(ang)])
    p[1, :2] = peito
    p[0, :2] = peito + 72 * np.array([np.sin(rosto), -np.cos(rosto)])
    p[2, :2], p[5, :2] = peito - [20, 0], peito + [20, 0]
    p[4, :2], p[7, :2] = peito + [90, -60], peito + [-60, 120]
    p[10, :2], p[13, :2] = [560, 720], [428, 666]
    for j in (2, 5, 8, 11):
        p[j+1, :2] = (p[j, :2] + p[j+2, :2]) / 2
    p[14:] = 0
    p[:, :2] /= [1600, 900]
    atores = [p]
    if dupla:
        outro = p[[0, 1, 5, 6, 7, 2, 3, 4, 11, 12, 13, 8, 9, 10, 15, 14, 17, 16]]
        outro[:14, 0] = 1 - outro[:14, 0]
        atores.append(outro)
    return np.repeat(np.array(atores)[None], n, axis=0)


class Leitura2D(unittest.TestCase):
    def test_perfil_de_cabeca_sem_inclinar_pelo_nariz(self):
        p = tomada()
        p[:,0,0,0] = p[:,0,1,0] + 60/1600
        p[:,0,14] = [.4, .2, .85]
        p[:,0,16] = [.375, .2, .84]
        trilha = converter(1600,900,24,p)['atores'][0]
        self.assertAlmostEqual(trilha[0]['rosto'], 0.)

    def test_unidades_espelho_e_contrato(self):
        frames = tomada(dupla=True)
        antes = frames.copy()
        r = converter(1600, 900, 24, frames)
        np.testing.assert_array_equal(frames, antes)
        self.assertEqual(json.loads(json.dumps(r, allow_nan=False)), r)
        Partitura.model_validate(r)
        self.assertEqual(set(r), {'duracao', 'atores', 'camera', 'eventos'})
        self.assertEqual(r['duracao'], 1.)
        self.assertEqual(r['eventos'], [])
        self.assertEqual(len(r['atores']), 2)
        for lado, trilha in enumerate(r['atores']):
            self.assertEqual([p['t'] for p in trilha], [i/24 for i in range(25)])
            p = trilha[0]
            self.assertEqual(set(p), {'t', 'x', 'altura', 'inclinacao', 'rosto',
                                      'mao', 'mao2', 'pe', 'pe2'})
            self.assertAlmostEqual(p['x'], lado-.5)
            self.assertAlmostEqual(p['altura'], .5)
            self.assertAlmostEqual(p['inclinacao'], 30)
            self.assertAlmostEqual(p['rosto'], -12)
            np.testing.assert_allclose(p['mao'], [.15, -.10])
            np.testing.assert_allclose(p['mao2'], [-.10, .20])
            np.testing.assert_allclose(p['pe'], [.10, .05])
            np.testing.assert_allclose(p['pe2'], [-.12, .14])
        self.assertEqual([c['t'] for c in r['camera']], [0., 1.])
        for c in r['camera']:
            self.assertEqual(set(c), {'t', 'x', 'y', 'zoom', 'corte'})
            self.assertIs(c['corte'], False)
            np.testing.assert_allclose([c['x'], c['y'], c['zoom']], [0, .5, 1])

    def test_piso_salto_e_ultimo_quadro(self):
        frames = tomada(12)
        frames[5, 0, :14, 1] -= 120 / 900
        frames[-1, 0, :14, 0] += 60 / 1600
        r = converter(1600, 900, 24, frames)
        self.assertEqual(r['duracao'], .5)
        t = r['atores'][0]
        self.assertAlmostEqual(t[5]['altura'], .7)
        self.assertAlmostEqual(t[5]['pe'][1], .25)
        self.assertAlmostEqual(t[6]['pe'][1], .05)
        self.assertAlmostEqual(t[-2]['x'], -.4)
        self.assertEqual(t[-1], dict(t[-2], t=.5))
        self.assertIsNot(t[-1]['mao'], t[-2]['mao'])

    def test_apoios_preservados_ao_mudar_peso_e_escala(self):
        frames = tomada(dupla=True)
        base = np.array([1100/1600, 750/900])
        frames[:, 1, :14, :2] = base + .70 * (frames[:, 1, :14, :2]-base)
        # Por um quadro a perna do primeiro ultrapassa o alcance do desenho.
        # O segundo desloca o quadril para frente. Ambos mantêm os pés fixos.
        frames[12, 0, [0, 1, 2, 3, 4, 5, 6, 7, 8, 11], 1] -= .05
        frames[12, 1, [0, 1, 2, 3, 4, 5, 6, 7, 8, 11], 0] -= .025
        r = converter(1600, 900, 24, frames)
        for lado, trilha in zip((1, -1), r['atores']):
            x = lado*trilha[0]['x'] + trilha[0]['pe'][0]
            for i in (11, 12, 13):
                pose = gesto2d.resolver(trilha[i], {}, lado)
                np.testing.assert_allclose(pose['tornozelo'], [x, -.05])

    def test_punho_e_pescoco_recuperaveis(self):
        frames = tomada()
        frames[:, 0, 1] = 0
        frames[:, 0, 4, 0] += np.arange(24) / 1600
        frames[4:6, 0, 4] = [.1, .1, .19]
        antes = frames.copy()
        t = converter(1600, 900, 24, frames)['atores'][0]
        self.assertAlmostEqual(t[4]['inclinacao'], 30)
        self.assertAlmostEqual(t[5]['mao'][0], .15 + 5/600)
        np.testing.assert_array_equal(frames, antes)

    def test_lacunas_inaceitaveis(self):
        for perda in (slice(0, 1), slice(-1, None), slice(20, 24), slice(1, 99, 6)):
            with self.subTest(perda=perda):
                frames = tomada(100, dupla=True)
                frames[perda, 1, 10, 2] = .05
                with self.assertRaisesRegex(ValueError, 'Ator 2, tornozelo direito'):
                    converter(1600, 900, 24, frames)
        frames = tomada()
        frames[3, 0, 4] = 0
        frames[4, 0, 4, 0] += .2
        with self.assertRaisesRegex(ValueError, 'salto durante'):
            converter(1600, 900, 24, frames)

    def test_corte_ou_escala_invalida(self):
        frames = tomada()
        frames[10:, 0, :14, 0] += .32
        with self.assertRaisesRegex(ValueError, 'corte'):
            converter(1600, 900, 24, frames)
        frames = tomada()
        frames[:, 0, 1, :2] = [500/1600, 450/900]
        with self.assertRaisesRegex(ValueError, 'tronco'):
            converter(1600, 900, 24, frames)

    def test_maximo_preserva_instante_de_uma_acao_rapida(self):
        frames = tomada(3600, dupla=True)
        frames[:, 0, 4, 1] += .004 * np.sin(np.arange(3600))
        frames[1777, 0, 4, 1] -= .05
        frames[2321, 1, 7, 1] += .09
        r = converter(1600, 900, 120, frames)
        Partitura.model_validate(r)
        self.assertEqual(r['duracao'], 30)
        for trilha, i in zip(r['atores'], (1777, 2321)):
            tempos = [p['t'] for p in trilha]
            self.assertLessEqual(len(tempos), 600)
            self.assertEqual(tempos, sorted(set(tempos)))
            self.assertEqual((tempos[0], tempos[-1]), (0., 30.))
            self.assertIn(i / 120, tempos)

    def test_rampa_longa_nao_desacelera_antes_da_pausa_final(self):
        frames = tomada(3600)
        frames[:, 0, :14, 0] += np.linspace(0, 600/1600, len(frames))[:, None]
        r = converter(1600, 900, 120, frames)
        mov = Movimento(Encenacao(partitura=r, perfis=[{}], internos=['hana']))
        for i in (3, 1800, 3597, 3599, 3600):
            x = mov.guias(i/120)[0]['quadril'][0]
            self.assertAlmostEqual(x, -.5 + min(1, i/3599))

    def test_limites(self):
        frames = tomada()
        for fps, entrada in ((24, frames[:11]), (1, tomada(31)), (121, frames),
                             (float('nan'), frames), (True, frames), (24, frames[:, 0]),
                             (24, frames[:, :, :17]), (24, np.repeat(frames, 3, axis=1)),
                             (24, frames * 2), (24, frames * np.nan)):
            with self.assertRaises(ValueError):
                converter(1600, 900, fps, entrada)


if __name__ == '__main__':
    unittest.main(verbosity=2)
