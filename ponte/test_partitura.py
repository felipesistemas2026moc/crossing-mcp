"""Synthetic regression tests. No connection to the production media directory."""
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path[:0] = [str(_here / '.deps'), str(_here), str(_here.parent)]

from unittest import TestCase,main
from unittest.mock import patch
import tempfile
import numpy as np
import json
import coreografia as co
import filme as f
import banco_gestos as bg
import rede_gesto as rg
import partitura as p
import test_repertorio as fixture

class Sequencia(TestCase):
    def setUp(self):
        self.caso=fixture.Repertorio()
        self.caso.setUp()
        self.addCleanup(self.caso.doCleanups)
        op=self.caso.opcoes(2)
        self.elenco=op['elenco']
        self.cfg=dict(elenco=self.elenco,fundo=op['fundo'],resolucao='rascunho')
        self.p=[dict(movimento='interceptacao'),dict(movimento='salto',papeis=[2])]
        self.q=bg.criar('interceptacao',24)
        self.guia=co.gravar(self.q,24,1280,720)['fonte']

    def test_base_reproduzivel(self):
        net,meta=rg.ler('base')
        self.assertEqual(meta['origem']['teste'],['salto'])
        self.assertTrue(meta['supera_linear'])
        fitted=bg.treinar_base()
        for a,b in zip(net,fitted['pesos']):np.testing.assert_allclose(a,b,atol=1e-8)
        self.assertIn('interceptacao',[k['movimento'] for k in p.catalogo_coreografias()['originais']])

    def test_todos_os_gestos_e_contato(self):
        for k in bg.CATALOGO:
            q=bg.criar(k)
            x,n=rg.ampliar(q,1280,720,rg.ler('base')[0])
            self.assertTrue((x>=0).all() and (x<=1).all() and n>0)
            np.testing.assert_array_equal(x[::2],q)
            self.assertEqual(len(x),48)
            if k=='interceptacao':np.testing.assert_allclose(x[24,0,4],x[24,1,4])
            cfg=dict(self.cfg,elenco=self.elenco[:q.shape[1]])
            self.assertTrue(p.transferir_coreografia(**cfg,planos=[dict(movimento=k)])['validar_apenas'])

    def test_transferencia(self):
        a=p.transferir_coreografia(**self.cfg,planos=self.p)
        self.assertNotIn('projeto',a)
        self.assertEqual(p.catalogo_coreografias()['privados'],[])
        a=p.transferir_coreografia(**self.cfg,planos=self.p,validar_apenas=False)
        b=p.transferir_coreografia(**dict(self.cfg,elenco=self.elenco[::-1]),coreografia_id=a['coreografia_id'],validar_apenas=False)
        self.assertEqual(a['cortes_s'],[2.])
        self.assertEqual(a['coreografia_id'],b['coreografia_id'])
        self.assertEqual(b['quadros_previstos'],96)
        self.assertEqual(a['planos'][0]['elenco'],b['planos'][0]['elenco'][::-1])
        for x,y in zip(*[f.abrir(i['projeto'])[0].cenas for i in (a,b)]):
            np.testing.assert_allclose(co.ler(x.poses)[3],co.ler(y.poses)[3])
            self.assertNotEqual(x.personagens[0].nome,y.personagens[0].nome)
        with tempfile.TemporaryDirectory() as other,patch.object(f,'HOME',Path(other).resolve()):
            with self.assertRaisesRegex(ValueError,'AUSENTE'):p._ler(a['coreografia_id'])

    def test_guias_cortes(self):
        a=p.transferir_coreografia(**self.cfg,planos=[dict(guia=self.guia,fim=24),dict(guia=self.guia,inicio=24)],validar_apenas=False)
        self.assertEqual(a['cortes_s'],[1.])
        self.assertEqual(a['quadros_previstos'],48)
        path=f.recurso(self.guia,('.json',))
        data=json.loads(path.read_bytes())
        data['quadros'][3][0][5][0]=.28
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'LANCE_ALTERADO'):
            p.transferir_coreografia(**self.cfg,coreografia_id=a['coreografia_id'])

    def test_erros_sem_projeto(self):
        for bad in [[dict(movimento='interceptacao',vistas=['inexistente','perfil'])],
                    [dict(movimento='interceptacao',papeis=[1,1])],self.p*2,
                    [dict(movimento='interceptacao',guia=self.guia)],
                    [dict(guia=self.guia,inicio=47)],[dict(movimento='avanco')]]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                p.transferir_coreografia(**self.cfg,planos=bad,validar_apenas=False)
        self.assertFalse(list(f.pasta('projetos').glob('*.json')))
        hidden=self.q.copy()
        hidden[10:19,0,4]=0
        with self.assertRaisesRegex(ValueError,'LANCE_OCLUSAO'):p._cobertura(hidden,1280,720,24)
        self.q[:,1,4,:]=0
        with self.assertRaisesRegex(ValueError,'LANCE_COBERTURA'):p._cobertura(self.q,1280,720,24)

    def test_treino_privado(self):
        train=[rg.Fonte(guia=self.guia)]
        other=co.gravar(bg.criar('salto',24),24,1280,720)['fonte']
        test=[rg.Fonte(guia=other,cortes=[24])]
        with self.assertRaisesRegex(ValueError,'AUTORIZACAO'):rg.treinar_trajetoria(train,test)
        with self.assertRaisesRegex(ValueError,'REPETIDA'):rg.treinar_trajetoria(train,train,True)
        a=rg.treinar_trajetoria(train,test,True)
        self.assertEqual(a,rg.treinar_trajetoria(train,test,True))
        self.assertEqual(a['validacao']['amostras'],len(rg._lote(bg.criar('salto',24).round(6),1280,720,[24])))
        self.assertIn(a['modelo'],[x['modelo'] for x in p.catalogo_coreografias()['modelos']])
        with tempfile.TemporaryDirectory() as other,patch.object(f,'HOME',Path(other).resolve()):
            with self.assertRaisesRegex(ValueError,'REDE_AUSENTE'):rg.ler(a['modelo'])
        (f.pasta('trajetorias')/(a['modelo']+'.json')).write_text('{}')
        with self.assertRaisesRegex(ValueError,'REDE_INTEGRIDADE'):rg.ler(a['modelo'])

if __name__=='__main__':main()
