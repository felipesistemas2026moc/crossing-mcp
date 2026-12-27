"""Reaction timing and camera holds, with synthetic cast and disposable art."""
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path[:0] = [str(_here / '.deps'), str(_here), str(_here.parent)]

import unittest
from unittest.mock import patch
import numpy as np
from PIL import Image
import diretor_auto as d
import producao_dirigida as p
import test_montagem_anime as fixtures


class Pausa(unittest.TestCase):
    def setUp(self):
        base=fixtures.Montagem()
        base.setUp()
        self.addCleanup(base.doCleanups)
        base.incluir()
        self.fx=base.fx
        self.text=base.text
        for who in ('Vento','Lia'):
            paths=[]
            for i in range(6):
                path=d.f.pasta('midia')/(who+str(i)+'.png')
                Image.new('RGB',(140,140),(75+i*20,47,75)).save(path)
                paths.append('midia/'+path.name)
            sheet=d.insercoes.registrar(who,'expressao',paths,'fixture','own')
            base.fx.atlas[sheet['atlas']]=sheet
        for item in base.fx.atlas.values():
            if 'multiangulo:selo' in item['etiquetas']:
                item['etiquetas'].append('rig_selo:0.5:0.36:0.61:0.17:0.83')

    def test_leitura_e_resposta(self):
        for length in (7,15):
            for fmt in ('16:9','9:16','1:1'):
                a=p.preparar(self.text,length,fmt,42,True)
                self.assertEqual(sum(t['quadros'] for t in a['tomadas']),24*length)
                ts=a['tomadas']
                k=next(i for i,t in enumerate(ts) if t['fase']=='ataque')
                self.assertEqual([t['fase'] for t in ts[k:k+5]],
                                 ['ataque','carga','reacao','lancamento','choque'])
                self.assertEqual([t['ator'] for t in ts[k:k+5]],['Lia','Lia','Vento','Lia','Vento'])
                self.assertEqual(ts[k]['cortes_internos'],[])
                self.assertEqual(ts[k]['interpretacao']['exposicoes'],[30,24])
                self.assertEqual(ts[k+2]['interpretacao']['exposicoes'],[17])
                for t in ts[k+1:k+5]:
                    for cut in t['decupagem']:
                        self.assertIn(cut['fim_exclusivo']-cut['inicio'],range(12,25))
                shot=a['_direcao'][0][k]
                def view(j):
                    return p.p2.lente(shot.camera,j/24)[1]
                self.assertTrue(all(np.allclose(view(j),view(30)) for j in range(26,35)))
                self.assertLess(view(0)[0],view(26)[0])
                self.assertGreater(view(53)[0],view(34)[0])
                self.assertEqual([x.celula for x in shot.camadas[0].poses],[1,2])
                self.assertEqual(len(set((c.zoom,c.giro) for c in shot.camera)),1)
                self.assertEqual(ts[k+1]['vistas'][0]['movimento'],'elevação das mãos')
                hand=a['_direcao'][0][k+1].camadas[0].poses
                self.assertGreater(hand[0].ancoras['contato'][1],hand[1].ancoras['contato'][1])
                self.assertEqual(hand[0].centro,hand[1].centro)

    def test_prioridade_e_duracao(self):
        text=self.text+'. Segure o rosto no mesmo ângulo e mostre uma expressão de surpresa na carga.'
        direct=p.preparar(text,7,'16:9',42)
        self.assertNotIn('virada',direct['acoes'])
        self.assertTrue(any(t.get('interpretacao') for t in direct['tomadas']))
        for suffix in (' em três ângulos',' com cortes rápidos',' em plano aberto'):
            a=p.preparar(self.text+suffix,7,'16:9',44)
            self.assertFalse(any('interpretacao' in t for t in a['tomadas']))
        for length in (5,6,8,9):
            a=p.preparar(self.text,length,'16:9',42)
            self.assertEqual(a['quadros'],24*length)
            for t in a['tomadas']:
                if t['fase']=='ataque' and 'interpretacao' in t:
                    x,y=t['interpretacao']['exposicoes']
                    self.assertIn(x,range(24,49))
                    self.assertEqual(y,24)

    def test_protecao_estatica(self):
        a=p.preparar(self.text,7,'16:9',42,True)
        i=next(t['plano']-1 for t in a['tomadas'] if t.get('interpretacao',{}).get('intencao','').startswith('surpresa'))
        shot=a['_direcao'][0][i]
        shot.camera[1].centro=shot.camera[0].centro
        with self.assertRaisesRegex(ValueError,'PLANO_ESTATICO'):
            p.p2.verificar(shot)

    def test_cotovelo_sem_mover_rosto(self):
        im=np.random.default_rng(21).integers(0,255,(128,128,4),dtype='uint8')
        rig=dict(selo_topo=(.5,.44),selo_esq=(.15,.67),selo_dir=(.84,.67),selo_alvo=(.5,.53))
        first=p.p2._selo(im,rig)
        np.testing.assert_array_equal(first[:55],im[:55])
        self.assertFalse(np.array_equal(first[75:90],im[75:90]))
        rig['selo_alvo']=rig['selo_topo']
        np.testing.assert_array_equal(p.p2._selo(im,rig),im)

    def test_abertura_com_apoio(self):
        for name in ('Lia','Vento'):
            self.fx.sheet(name,'Postura',(2,1))
        real=d.sn.analisar
        def stable(*args,**kwargs):
            return dict(real(*args,**kwargs),firme=.92,corrida=.04)
        with patch.object(d.sn,'analisar',side_effect=stable):
            for fmt in ('16:9','9:16','1:1'):
                a=p.preparar(self.text,9,fmt,42,True)
                t=a['tomadas'][0]
                self.assertEqual((t['fase'],t['quadros'],t['cortes_internos']),('apresentacao',48,[]))
                self.assertEqual(a['quadros'],216)
                self.assertEqual(a['tomadas'][1]['inicio'],2)
                shot=a['_direcao'][0][0]
                self.assertTrue(p.p2._guarda_conjunta(shot,24))
                dims={'16:9':(320,180),'9:16':(180,320),'1:1':(240,240)}[fmt]
                stage=p.p2.Palco(shot,*dims)
                points=[stage.grafo.estados(j/24)[0] for j in (0,12,24,36,47)]
                for who in ('Lia','Vento'):
                    self.assertTrue(all(np.array_equal(st[who].m,points[0][who].m) for st in points))
                    self.assertTrue(t['desenhos'][who]['exposicoes'][0]['sustentada'])
                self.assertFalse(np.allclose(p._camera(stage,0),p._camera(stage,47/24)))
                _,g=p._medir(stage,48,dims,None,lambda:False)
                self.assertEqual(g['apoios_no_quadro'],g['amostras'])
                self.assertEqual(g['fracao_proxima_solo'],1)
                self.assertEqual(g['corte_medio'],0)
                shot.camera[0].centro=shot.camera[1].centro
                with self.assertRaisesRegex(ValueError,'PLANO_ESTATICO'):
                    p.p2.verificar(shot)
            a=p.preparar(self.text+'. Abra com plano aberto',7,'16:9',42)
            self.assertEqual(a['tomadas'][0]['fase'],'apresentacao')
            self.assertTrue(any(t['fase']=='ataque' for t in a['tomadas'][1:]))

    def test_abertura_restricoes(self):
        for text in ('sem abertura','sem mostrar os pés','juntos só no contato','cortes rápidos'):
            self.assertEqual(d.montagem.abertura(d._norm(text),240)[1],0)
        with self.assertRaisesRegex(ValueError,'DIRECAO_GUARDA'):
            p.preparar(self.text+' com plano de apresentação',9,'16:9',42)
        with self.assertRaisesRegex(ValueError,'DIRECAO_ABERTURA'):
            p.preparar(self.text+' com os dois parados sem mostrar os pés',9,'16:9',42)


if __name__ == '__main__':
    unittest.main()
