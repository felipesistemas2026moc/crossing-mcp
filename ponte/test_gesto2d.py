"""Geometria de poses livres, sem arquivos de mídia, câmera ou renderizador."""
from math import dist, radians
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE)]
import numpy as np
from gesto2d import resolver


POSE = dict(x=.10, altura=.44, inclinacao=0., rosto=5.,
            mao=[.21, -.08], mao2=[-.13, .14], pe=[.14, .05], pe2=[-.19, .05])


class Gesto2D(unittest.TestCase):
    def conferir_ossos(self, p, perfil):
        s = p['s']
        self.assertAlmostEqual(dist(p['quadril'], p['peito']), .262*s*perfil.get('tronco', 1))
        for suf in ('', '2'):
            self.assertLessEqual(p['ponta'+suf][1], 0)
            self.assertLessEqual(p['joelho'+suf][1], 1e-10)
            for a, b, c, tamanho, sinal in (
                ('quadril', 'joelho', 'tornozelo', .245*perfil.get('perna', 1), 1),
                ('ombro'+suf, 'cotovelo', 'mao', .16*perfil.get('braco', 1), -1)):
                u, v, w = [np.asarray(p[k]) for k in (a, b+suf, c+suf)]
                self.assertAlmostEqual(dist(u, v), tamanho*s)
                self.assertAlmostEqual(dist(v, w), tamanho*s)
                self.assertGreaterEqual(sinal*np.linalg.det([v-u, w-u]), -1e-10)

    def test_proporcoes_e_coordenadas(self):
        perfil = dict(escala=1.2, braco=1.1, perna=.94, tronco=.97)
        p = resolver(dict(POSE, inclinacao=25, pe2=[-.19, .18]), perfil, -1)
        self.conferir_ossos(p, perfil)
        self.assertEqual(p['erro_contato'], 0)
        self.assertEqual(p['piso'], 0)
        self.assertEqual(p['angulo'], radians(25))
        self.assertEqual(p['rosto'], radians(5))
        np.testing.assert_allclose(p['quadril'], [-.1, -.44*1.2])
        np.testing.assert_allclose(p['tornozelo2'], [-.1-.19*1.2, -.18*1.2])
        np.testing.assert_allclose(np.subtract(p['mao'], p['peito']), np.multiply(POSE['mao'], 1.2))

    def test_contato_e_espelho(self):
        alvo = (.47, -.665)
        inicial = resolver(POSE, {}, 1)
        for peso in np.linspace(0., 1., 21):
            p = resolver(POSE, {}, 1, alvo, peso)
            self.conferir_ossos(p, {})
            outro = resolver(dict(POSE, x=-.1), {}, -1, (-alvo[0], alvo[1]), peso)
            self.assertEqual(p, outro)
            for k in ('tornozelo', 'tornozelo2'):
                np.testing.assert_allclose(p[k], inicial[k])
            self.assertAlmostEqual(p['erro_contato'], (1-peso)*dist(inicial['mao'], alvo))
        self.assertGreater(p['quadril'][0], inicial['quadril'][0])
        np.testing.assert_allclose(p['mao'], alvo)

    def test_contato_exige_baixar_o_quadril_sem_mover_os_pes(self):
        pose = dict(POSE, altura=.49, pe2=[-.20, .05])
        inicial = resolver(pose, {}, 1)
        alvo = (.45, -.717)
        p = resolver(pose, {}, 1, alvo, 1.)
        self.conferir_ossos(p, {})
        np.testing.assert_allclose(p['mao'], alvo)
        self.assertGreater(p['quadril'][1], inicial['quadril'][1])
        for k in ('tornozelo', 'tornozelo2'):
            np.testing.assert_allclose(p[k], inicial[k])

    def test_alvo_distante_nao_estica_nem_arrasta(self):
        perfil = dict(escala=.78, braco=.9)
        inicial = resolver(POSE, perfil, 1)
        alvo = (2., -.7)
        p = resolver(POSE, perfil, 1, alvo, 1.)
        self.conferir_ossos(p, perfil)
        self.assertLessEqual(dist(inicial['quadril'], p['quadril']), .10*p['s']+1e-10)
        self.assertAlmostEqual(p['erro_contato'], dist(p['mao'], alvo))
        self.assertLess(p['erro_contato'], dist(inicial['mao'], alvo))
        for k in ('tornozelo', 'tornozelo2'):
            np.testing.assert_allclose(p[k], inicial[k])

    def test_quadril_alto_e_passada_impossivel(self):
        for dx in (.23, .83):
            p = resolver(dict(POSE, altura=.65, pe=[dx, 0], pe2=[-dx, .05]), {}, 1)
            self.conferir_ossos(p, {})
            self.assertGreater(p['quadril'][1], -.65)
            for suf in ('', '2'):
                self.assertAlmostEqual(p['tornozelo'+suf][1], -.05)
            if dx == .23:
                self.assertAlmostEqual(p['tornozelo'][0], .10+dx)

    def test_coincidencia_e_salto(self):
        p = resolver(dict(POSE, altura=.86, pe=[0., .86], pe2=[-.12, .48],
                          mao=[-.033, .035], mao2=[.033, .007]), {}, 1)
        self.conferir_ossos(p, {})
        self.assertAlmostEqual(p['quadril'][1], -.86)
        self.assertAlmostEqual(dist(p['mao'], p['ombro']), 0.)
        self.assertLess(p['ponta2'][1], -.3)

    def test_perfil_invalido(self):
        for k, v in [('escala', 0.), ('braco', -1.), ('perna', float('nan'))]:
            with self.assertRaises(ValueError):
                resolver(POSE, {k: v}, 1)


if __name__ == '__main__':
    unittest.main()
