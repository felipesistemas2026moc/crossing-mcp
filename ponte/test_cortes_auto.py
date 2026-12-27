"""Shot composition regressions with locally drawn fixtures only."""
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path[:0] = [str(_here / '.deps'), str(_here), str(_here.parent)]

import unittest
from unittest.mock import patch
import numpy as np
from PIL import Image

import test_diretor_auto as fixtures
import diretor_auto as d
import producao_dirigida as prod
import insercoes
import articulacao2d as arm
from roteiro2d import Camada, Pose


class Cortes(unittest.TestCase):
    def setUp(self):
        f=fixtures.Direcao()
        f.setUp()
        self.fx=f
        self.addCleanup(f.doCleanups)
        for name in ('Lia','Vento'):
            f.sheet(name,'Passada',(4,2))
        f.sheet('Lia','Energia',(2,2),['pico:4','mao:4:0.78:0.39'])
        for name,who,anchor in [('anel lunar','Lia','contato'),('barreira','Vento','foco')]:
            f.sheet('VFX',name,(4,4),['tecnica:'+name,'ator:'+who,'ancora:'+anchor])
            f.atlas[str(len(f.atlas)-1)]['categoria']='efeito'
        self.text='Lia vs Vento na floresta com anel lunar e barreira'

    def test_palavras_de_camera_e_contato(self):
        text=self.text+'. Use close no rosto e reações em ângulos diferentes. Mostre os dois juntos só no contato.'
        plan=d.planejar(text,7,'16:9',42)
        self.assertTrue(any(v['fase']=='carga' for v in plan['direcao']))
        self.assertTrue(any(v['fase']=='lancamento' for v in plan['direcao']))
        self.assertNotEqual(plan['direcao'],d.planejar(self.text,7,'16:9',42)['direcao'])
        frames=0
        for meta,shot in zip(plan['direcao'],plan['planos']):
            if not meta['close']:
                frames+=round(24*shot['duracao'])
                self.assertTrue(shot['contatos'])
        self.assertTrue(0<frames<84)
        with self.assertRaisesRegex(ValueError,'CENARIO'):
            d.planejar('Lia vs Vento em Lisboa com close no rosto',7,'16:9',42)

    def test_composicao_e_piso(self):
        for suffix,modo in [('', 'padrao'),(' em plano aberto','aberto'),(' sem mostrar os pés','sem')]:
            plan=prod.preparar(self.text+suffix,7,'16:9',42,True)
            for t,p in zip(plan['tomadas'],plan['_direcao'][0]):
                with self.subTest(modo=modo,fase=t['fase']):
                    stage=prod.p2.Palco(p,320,180)
                    _,geo=prod._medir(stage,t['quadros'],(320,180),t['impacto'],lambda:False)
                    if modo=='aberto' or t['enquadramento']=='detalhe da passada':
                        self.assertGreater(geo['apoios_no_quadro'],0)
                        self.assertNotEqual(modo,'sem')
                    else:
                        self.assertEqual(geo['apoios_no_quadro'],0)
                    detail=t.get('detalhe_ambiente')
                    if detail:
                        self.assertEqual(modo,'padrao')
                        self.assertGreater(detail['quadro'],t['impacto']+2)
                        self.assertTrue(any(c.corte for c in p.camera))
                        self.assertTrue(all(c.fim<=detail['quadro']/24 for c in p.camadas))

    def test_apoio_e_dono_do_poder(self):
        a=prod.preparar(self.text,7,'16:9',42,True)
        self.assertEqual(sum(t['quadros'] for t in a['tomadas']),168)
        p=a['_direcao'][0][-1]
        self.assertEqual({c.pai for c in p.camadas if c.papel=='efeito'},{'Lia','Vento'})
        stage=prod.p2.Palco(p,320,180)
        t=a['tomadas'][-1]
        _,geo=prod._medir(stage,t['quadros'],(320,180),t['impacto'],lambda:False)
        self.assertLessEqual(geo['desvio_apoio_impacto_px'],.1)
        for c in p.camadas:
            if c.papel=='ator':
                for k in c.poses:k.centro=(k.centro[0],k.centro[1]-.16)
        with self.assertRaisesRegex(ValueError,'APOIO'):
            prod._proxy(p,{'quadro_impacto':t['impacto']},t['quadros'],320,180,prod.Camadas(),lambda:False)

    def test_expressao_com_identidade(self):
        paths=[]
        for j in range(6):
            p=d.f.pasta('midia')/('tom'+str(j)+'.png')
            Image.new('RGB',(164,164),(60+19*j,60,26)).save(p)
            paths.append('midia/'+p.name)
        row=insercoes.registrar('Lia','expressao',paths,'fixture','own')
        self.fx.atlas[row['atlas']]=row
        self.assertIsNone(insercoes.buscar([row],'Vento','expressao'))
        self.assertEqual(row,insercoes.registrar('Lia','expressao',paths,'fixture','own'))
        with self.assertRaisesRegex(ValueError,'distintos'):
            insercoes.registrar('Lia','expressao',[paths[0]]*6,'fixture','own')
        plan=prod.preparar(self.text,7,'16:9',42,True)
        cuts=[p for p in plan['_direcao'][0] if p.camadas[0].papel=='plano']
        self.assertTrue(cuts)
        for p in cuts:
            self.assertEqual(p.camadas[0].nome,'Lia')
            self.assertFalse(p.fundo)
            self.assertGreater(len({k.celula for k in p.camadas[0].poses}),1)
        wide=prod.preparar(self.text+' em plano aberto',7,'16:9',42,True)
        self.assertTrue(all(t['enquadramento']=='corpo inteiro' for t in wide['tomadas']))

    def test_orientacao_local_sem_troca_de_eixo(self):
        c=Camada(nome='A',imagem='ator.png',grade=[2,1],poses=[
            Pose(segundo=0,celula=1,ancoras={'mao':(.8,.5)}),
            Pose(segundo=.5,celula=2,inverter_vista=True,ancoras={'mao':(.2,.5)})])
        before,after=[arm.Estado(c,t,(200,100),(320,180)).ponto('mao') for t in (0,.5)]
        np.testing.assert_allclose(before,after)

    def test_direcao_influencia_lente(self):
        def with_camera(speed):
            with patch.object(d.rede_plano,'sugerir',return_value={'camera':speed,'movimento':.50,'modelo':'x'}):
                return d.planejar(self.text,7,'16:9',42)
        x,y=with_camera(.1),with_camera(.9)
        self.assertEqual(x['elenco'],y['elenco'])
        self.assertNotEqual(x['planos'][0]['camera'],y['planos'][0]['camera'])


if __name__ == '__main__':
    unittest.main()
