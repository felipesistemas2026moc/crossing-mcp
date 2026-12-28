"""Regression tests for reusable scores, over the same server API as production."""
from math import dist
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]
import numpy as np
from PIL import Image, ImageDraw
import captura
import filme as f
from palco_gesto import Palco
from pauta2d import Encenacao, Partitura, Perfil
from repertorio2d import criar
import servidor as s
from tempo_gesto import Curva, Movimento


class TestePalco(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = patch.object(f, 'HOME', Path(tmp.name))
        home.start()
        self.addCleanup(home.stop)

    def test_transferencia_independente_da_arte(self):
        a = s.animar_coreografia(modelo='confronto', internos=['hana','vesper'])
        elenco = ['vesper','hana']
        b = s.animar_coreografia(reutilizar_projeto=a['projeto'], internos=elenco,
                                perfis=[Perfil(braco=.8, perna=.9), Perfil(braco=1.2)])
        self.assertNotEqual(a['projeto'], b['projeto'])
        self.assertEqual(b['atores'], elenco)
        self.assertEqual(a['quadros'], 180)
        self.assertEqual(a['planos'], 9)
        self.assertEqual([c['t'] for c in b['contatos']], [1., 2.5, 5.])
        self.assertEqual(a['contatos'], b['contatos'])
        self.assertTrue(all(c['distancia'] < 1e-6 for c in b['contatos']))
        ca, cb = (f.abrir(v['projeto'])[0].cenas[0] for v in (a,b))
        self.assertEqual(ca.gesto.partitura, cb.gesto.partitura)
        self.assertNotEqual(ca.gesto.internos, cb.gesto.internos)
        self.assertNotEqual(s.previa(a['projeto'], .3).data, s.previa(b['projeto'], .3).data)

    def test_recusar_antes_de_salvar(self):
        for args in [dict(modelo='confronto'),dict(modelo='impulso', internos=['hana','vesper']),
                     dict(modelo='confronto',internos=['hana'],poses='gerados/p.json')]:
            with self.assertRaisesRegex(ValueError,'GESTO_'):
                s.animar_coreografia(**args)
        for tipo in ('alcance','apoio','tempo'):
            a = criar('confronto')
            if tipo == 'alcance':
                for p in a['atores'][0]:
                    p['x'] -= 1.5
            if tipo == 'apoio':
                for p in a['atores'][0]:
                    p['pe'][1] = p['pe2'][1] = .35
            if tipo == 'tempo':
                a['atores'][0][1]['t'] = 0
            with self.assertRaisesRegex(ValueError,'GESTO_'+tipo.upper()):
                s.animar_coreografia(partitura=Partitura.model_validate(a), internos=['hana','vesper'])
        self.assertFalse(any(f.HOME.rglob('*.json')))

    def test_apoios_e_dobras(self):
        for perfis in [[{},{}],[dict(braco=.8,perna=.9),dict(braco=1.2)]]:
            m = Movimento(Encenacao(partitura=criar('confronto'), perfis=perfis))
            passos = 0
            anterior = None
            for n in range(180):
                atual = m.guias(n/30)
                if anterior:
                    for a,b in zip(anterior,atual):
                        for suf in ('','2'):
                            k = 'apoio'+suf
                            if all(abs(p[k][1]+.05)<1e-7 for p in [a,b]):
                                self.assertLess(dist(a[k],b[k]),1e-5)
                                passos += 1
                            for i,j in [('ombro','cotovelo'),('cotovelo','mao')]:
                                va,vb = [np.subtract(p[j+suf],p[i+suf]) for p in (a,b)]
                                self.assertGreater(np.dot(va,vb),0.)
                anterior = atual
            self.assertGreater(passos, 350)

    def test_sem_interpolacao_atraves_do_corte(self):
        curva = Curva([0,1,2,3],[[0.],[1.],[-5.],[-2.]],[2])
        self.assertEqual(curva.ler(1.99)[0], 1.)
        self.assertEqual(curva.ler(2)[0], -5.)
        self.assertAlmostEqual(curva.ler(2.5)[0], -3.5)

    def test_busca_independente(self):
        a = s.animar_coreografia(modelo='impulso', internos=['vesper'])
        self.assertEqual(a['quadros'], 120)
        palco = Palco(480,270,f.abrir(a['projeto'])[0].cenas[0])
        carga = palco.quadro(3.)
        self.assertFalse(np.array_equal(carga,palco.quadro(1.)))
        self.assertTrue(np.array_equal(carga,palco.quadro(3.)))

    def test_rig_externo_e_punho_do_efeito(self):
        juntas = [(.5,.1),(.5,.25),(.38,.25),(.26,.4),(.14,.51),(.62,.25),(.74,.4),(.86,.51),
                  (.43,.5),(.39,.69),(.35,.91),(.57,.5),(.61,.69),(.65,.91)]+[(.5,.1)]*4
        im = Image.new('RGBA',(240,320))
        d = ImageDraw.Draw(im)
        for seq in [[0,1,2,3,4],[1,5,6,7],[1,8,9,10],[1,11,12,13],[8,11]]:
            d.line([(int(juntas[j][0]*240),int(juntas[j][1]*320)) for j in seq],fill='#18babb',width=26)
        im.save(f.pasta('midia')/'a.png')
        for lado in (False,True):
            arte = f.Lutador(nome='A', imagem='midia/a.png', juntas=juntas, espelhar=lado, espada=False)
            r = s.animar_coreografia(modelo='impulso', personagens=[arte])
            c = f.abrir(r['projeto'])[0].cenas[0]
            palco = Palco(480,270,c)
            for j,e in enumerate(c.gesto.partitura.eventos):
                if e.tipo == 'disparo':
                    guia = palco.m.guias(e.t)[0]
                    rig = palco.artes[0].rig
                    q = palco.artes[0].adaptar(guia)[0]
                    v = (q[7 if lado else 4]-rig.p[18])*[-1 if lado else 1,1]/rig.alt
                    self.assertLess(dist(palco.origens[j], v+guia['quadril']),1e-6)
            self.assertEqual(palco.quadro(3.).shape,(270,480,3))
        with self.assertRaisesRegex(ValueError,'GESTO_RIG'):
            s.animar_coreografia(modelo='impulso',personagens=[arte.model_copy(update={'grade':(3,3),'juntas':[]})])

    def test_recortes_sem_fundir_outro_ator(self):
        for regiao,atores in [([0,0,1,1],2),([0,.3,.4,.9],1),([0,0,.001,.6],1)]:
            with self.assertRaises(ValueError):
                captura.validar_regiao(regiao,atores)
        p=np.tile([.5,.5,.9],(18,1))
        modelo=Mock()
        modelo.corpo.return_value=p.copy()
        p[7]=0
        rgb=np.zeros((100,120,3),np.uint8)
        modelo.corpo.return_value[:,0]=.1
        captura._completar_regiao(modelo,rgb,(30,10,60,80),p,lambda:False)
        self.assertFalse(p[7].any())
        modelo.corpo.return_value[:,0]=.5
        captura._completar_regiao(modelo,rgb,(30,10,60,80),p,lambda:False)
        self.assertAlmostEqual(p[7,2],.9)


if __name__ == '__main__':
    unittest.main()
