"""Temporal coverage tests. Synthetic actors and empty private model store."""
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path[:0] = [str(_here / '.deps'), str(_here), str(_here.parent)]

import unittest
from unittest.mock import patch
import numpy as np
import diretor_auto as d
import producao_dirigida as prod
import montagem_anime as m
import test_cortes_auto as fixtures

class Montagem(unittest.TestCase):
    def test_lateral_com_camera_continua(self):
        for side in (-1,1):
            poses=[dict(segundo=i/24,centro=(.3,.6+.01*(i%3)),celula=i//2+1)
                   for i in (0,2,4,6,8,10,12)]
            keys=[dict(segundo=i/24,centro=(.5,.5),zoom=1.65) for i in (0,5,12)]
            before=[(p['centro'][1],p['celula']) for p in poses]
            m.acompanhar_corrida(poses,keys,side)
            def xs(seq):
                return np.interp(np.arange(13)/24,[p['segundo'] for p in seq],
                                 [p['centro'][0] for p in seq])
            np.testing.assert_allclose(.5+1.65*(xs(poses)-xs(keys)),.5-side*.043)
            self.assertTrue(np.all(np.diff(xs(keys))*side>0))
            self.assertTrue(all(k['continuidade'] for k in keys))
            self.assertEqual(before,[(p['centro'][1],p['celula']) for p in poses])
            keys[1]['corte']=True
            with self.assertRaisesRegex(ValueError,'CORRIDA'):
                m.acompanhar_corrida(poses,keys,side)

    def setUp(self):
        f=fixtures.Cortes()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.fx=f.fx
        self.text=f.text

    def incluir(self):
        self.fx.sheet('Vento','Guarda',(3,1),['ator:Vento','multiangulo:guarda',
            'vista:1:frente:neutro','vista:2:tres_quartos:direita','vista:3:perfil:esquerda'])
        self.fx.sheet('Lia','Gesto',(2,1),['ator:Lia','multiangulo:selo',
            'vista:1:frente:neutro','vista:2:detalhe:neutro','mao:1:0.51:0.5','mao:2:0.53:0.4'])

    def test_vista_nao_simulada(self):
        with self.assertRaisesRegex(ValueError,'DIRECAO_VISTAS'):
            d.planejar(self.text+' em três ângulos',7,'16:9',42)
        before=d._catalog()[1]
        self.incluir()
        self.assertEqual(before,d._catalog()[1])

    def test_investida_ligada_a_tecnica(self):
        self.fx.sheet('Lia','Anel',(3,1),['ator:Lia','multiangulo:investida',
            'tecnica:anel lunar','pico:3','mao:1:0.5:0.5','mao:2:0.68:0.4','mao:3:0.82:0.36'])
        raw=prod.preparar(self.text,7,'16:9',42,True)
        shots={t['fase']:p for t,p in zip(raw['tomadas'],raw['_direcao'][0])}
        lunge=shots['lancamento'].camadas[0]
        self.assertEqual([x.celula for x in lunge.poses],[1,1,2,2,3,3,3,3,3])
        contact={c.nome:c.imagem for c in shots['choque'].camadas}
        self.assertEqual(lunge.imagem,contact['Lia'])
        self.assertNotEqual(lunge.imagem,contact['Vento'])
        self.assertNotEqual(lunge.imagem,shots['carga'].camadas[0].imagem)

    def test_continuidade(self):
        self.incluir()
        for fmt in ('16:9','9:16','1:1'):
            plan=prod.preparar(self.text+' com três ângulos',7,fmt,42,True)
            self.assertEqual(sum(t['quadros'] for t in plan['tomadas']),168)
            self.assertGreaterEqual(plan['enquadramentos'],len(plan['tomadas'])+3)
            multi,hand=[t for t in plan['tomadas'] if t['vistas']]
            self.assertEqual([v['vista'] for v in multi['vistas']],['frente','tres_quartos','perfil'])
            self.assertEqual(hand['ator'],'Lia')
            self.assertEqual(hand['fase'],'carga')
            p=plan['_direcao'][0][multi['plano']-1]
            self.assertEqual([k.inverter_vista for k in p.camadas[0].poses[::2]],[False,True,False])
            self.assertTrue(multi['desenhos']['Vento']['exposicoes'][0]['sustentada'])
            self.assertTrue(all(v['sustentada'] for v in hand['desenhos']['Lia']['exposicoes']))
            for t in plan['tomadas']:
                for counts in t['desenhos'].values():
                    self.assertEqual(counts['quadros_ativos'],sum(e['quadros'] for e in counts['exposicoes']))
            self.assertFalse(any(t['vistas'] for t in prod.preparar(self.text+' em plano aberto',7,fmt,42)['tomadas']))

    def test_licao_em_outro_elenco(self):
        self.incluir()
        p=prod.preparar(self.text,7,'16:9',42)
        shots=p['tomadas']
        self.assertEqual((p['fps'],p['quadros']),(24,168))
        cuts=[c for t in shots for c in t['decupagem']]
        self.assertEqual(len(cuts),p['enquadramentos'])
        self.assertEqual([i for c in cuts for i in range(c['inicio'],c['fim_exclusivo'])],list(range(168)))
        for t in shots:
            if t['fase'] in ('carga','lancamento','reacao','choque'):
                self.assertEqual(t['licao']['exemplo'],'investida_defesa')
                self.assertTrue(t['licao']['objetivo'])

    def test_licao_por_papel_e_orcamento(self):
        l=m.licoes_anime
        self.assertEqual(sum(s.duracao for steps in l.EXEMPLOS.values() for s in steps),168)
        for role in (0,1):
            seq=[d._Beat('tecnica',role,'',fase='lancamento'),d._Beat('guarda',1-role,'',fase='reacao')]
            lessons=l.exemplos(seq)
            self.assertTrue(all(lessons))
            self.assertEqual(l.ajustar([0,16,28],[16,12],lessons),[0,16,28])
            self.assertGreater(l.ajustar([0,16,40],[16,12],lessons)[1],16)
            seq[1]=d._Beat('guarda',role,'',fase='reacao')
            self.assertEqual(l.exemplos(seq),[None,None])

    def test_cortes_e_movimento_objetivo(self):
        self.incluir()
        raw=prod.preparar(self.text,7,'16:9',42,True)
        shot=next(t for t in raw['tomadas'] if t['fase']=='guarda_multi')
        p=raw['_direcao'][0][shot['plano']-1]
        stage=prod.p2.Palco(p,320,180)
        last=shot['cortes_internos'][0]-1
        def at(i):return stage.grafo.estados(i/24)[0]['Vento']
        self.assertTrue(np.allclose(at(0).m,at(last).m))
        self.assertFalse(np.allclose(prod._camera(stage,0),prod._camera(stage,last/24)))
        self.assertNotEqual(at(last).desenho.celula,at(last+1).desenho.celula)
        p.camera=[]
        self.assertFalse(any(e['sustentada'] for e in prod._exame_desenhos(p,shot['quadros'])['Vento']['exposicoes']))

    def test_duracao_aprendida_e_sem_repeticao_de_olhar(self):
        self.incluir()
        def allocate(weight):
            with patch.object(m.ritmo_neural,'sugerir',side_effect=lambda _,fase,*ctx:dict(
                    fator=weight if fase=='avanco' else 1,atividade=.5,modelo='teste')):
                a=prod.preparar(self.text,15,'16:9',42)
                self.assertEqual(sum(t['quadros'] for t in a['tomadas']),360)
                self.assertLessEqual(sum(t['fase']=='olhar' for t in a['tomadas']),1)
                return sum(t['quadros'] for t in a['tomadas'] if t['fase']=='avanco')
        self.assertGreater(allocate(1.35),allocate(.65))


if __name__ == '__main__':
    unittest.main()
