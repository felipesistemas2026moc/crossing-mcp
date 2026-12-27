"""Regression cases for the scoped private motion index."""
from pathlib import Path
import tempfile
import json
import sys
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent),str(HERE.parent/'tools')]
import filme,oficina,referencias
from indexar_referencias import segmento
import numpy as np

class Teste(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        (self.base/'direcao').mkdir()
        (self.base/'estudos').mkdir()
        (self.base/'midia').mkdir()
        self.file=self.base/'midia'/'local.mp4'
        self.file.write_bytes(b'fixture')
        self.key='9'*16
        self.sha='f'*64
        self.row=dict(inicio=0,fim=24,descricao='Saída da guarda',fase='ação')
        self.arr=np.zeros((24,7))
        self.arr[1:,6]=10
        self.arr[1:,3]=9
        self.arr[1:,5]=4
        self.arr[12,2]=1
        self.clip=segmento(self.row,self.arr,24,self.sha)
        self.src=dict(id='a',anime='Azul',titulo='Giro em ação',posicao=1,
                      video='midia/local.mp4',sha256=self.sha,bytes=7,fps=24,trechos=[self.clip])
        self.data=dict(versao=1,fontes=[self.src,dict(id='b',titulo='Arco',anime='Vento',posicao=2)],apelidos={self.key:'Azul Giro em ação'})
        self.indice=self.base/'direcao'/'fontes-v1.json'
        self.indice.write_text(json.dumps(self.data))
        (self.base/'direcao'/('ritmo-'+self.sha+'.json')).write_text(json.dumps(dict(
            versao=1,sha=self.sha,dados=self.arr.tolist(),largura=224,altura=126)))
        (self.base/'estudos'/(self.key+'.json')).write_text(json.dumps(dict(acao='chute',camera='',
            direcao='',efeitos='',origem='',estudo=self.key,atores=1,guia='g',pontos=133,quadros=24)))
        cm=patch.object(filme,'HOME',self.base)
        cm.start()
        self.addCleanup(cm.stop)
    def test_busca(self):
        for q in ('chute','acao azul','Giro em ação'):
            self.assertEqual(oficina.consultar_movimentos(busca=q)['estudos'][0]['estudo'],self.key)
    def test_particao(self):
        with patch.object(filme,'HOME',self.base/'outra'):
            self.assertEqual(oficina.consultar_movimentos(modo='catalogo')['total'],0)
            self.assertFalse(oficina.consultar_movimentos(busca='azul')['estudos'])
    def test_titulo_e_paginacao(self):
        self.clip['estudos']=[dict(estudo=self.key,codigo='D1')]
        self.indice.write_text(json.dumps(self.data))
        r=oficina.consultar_movimentos(busca='azul')
        self.assertEqual(r['estudos'][0]['titulo'],'Giro em ação')
        self.assertEqual(r['estudos'][0]['codigo'],'D1')
        for i in range(81):
            (self.base/'estudos'/('%016x.json'%i)).write_bytes((self.base/'estudos'/(self.key+'.json')).read_bytes())
        r=oficina.consultar_movimentos(inicio=80,quantidade=2)
        self.assertEqual((r['total'],r['proximo'],len(r['estudos'])),(82,None,2))
    def test_janela(self):
        a,b=self.clip['janela']
        self.assertFalse(a<12<b)
        self.arr[:,5]=0
        self.assertIsNone(segmento(self.row,self.arr,24,self.sha)['janela'])
    def test_fonte(self):
        self.assertFalse(oficina.consultar_movimentos(busca='catalogo: Arco')['itens'][0]['disponivel'])
        self.assertEqual(oficina.consultar_movimentos(modo='trechos',busca='Arco')['total'],0)
        self.file.unlink()
        self.assertEqual(oficina.consultar_movimentos(modo='trechos')['total'],0)
    def test_lote_e_codigo_coincidentes(self):
        self.src['lote']='L01'
        self.clip['estudos']=[dict(estudo=self.key,codigo='L10')]
        self.data['fontes'].append(dict(self.src,lote='L10',id='segunda'))
        self.indice.write_text(json.dumps(self.data))
        r=oficina.consultar_movimentos(busca='trechos: l10 guarda')
        self.assertEqual([v['id'] for v in r['itens']],['segunda'])
        self.assertEqual(oficina.consultar_movimentos(busca='trechos: L01 L10')['total'],1)
    def test_ritmo(self):
        r=oficina.consultar_movimentos(busca='ritmo: '+self.clip['codigo'],inicio=9,quantidade=3)
        self.assertEqual((r['proximo'],r['total'],len(r['medidas'])),(12,24,3))
        self.assertIsNone(oficina.consultar_movimentos(modo='ritmo',busca=self.clip['codigo'],inicio=12)['proximo'])
    def test_universo(self):
        cap=dict(codigo='U1.02',tema='Disco de acreção',direcao='Alinhar a borda',
                 inicio_s=20,fim_s=40,planos=[dict(sugestao='arco azul',instante_s=30)])
        self.src['capitulos']=[cap,dict(cap,usar=False)]
        doc=dict(versao=1,fontes=[self.src,dict(self.src,id='y',video='midia/../local.mp4')],uso='Visual')
        (self.base/'direcao'/'universo-v1.json').write_text(json.dumps(doc))
        r=oficina.consultar_movimentos(busca='universo: acrecao',quantidade=1)
        self.assertEqual((r['total'],r['proximo'],r['itens'][0]['video']),(2,1,'midia/local.mp4'))
        r=oficina.consultar_movimentos(modo='universo',busca='planos: U1.02 azul',inicio=1)
        self.assertFalse(r['itens'][0]['disponivel'])
        self.assertNotIn('video',r['itens'][0])
        self.assertEqual(r['itens'][0]['instante_s'],30)
        with patch.object(filme,'HOME',self.base/'outra'):
            self.assertEqual(oficina.consultar_movimentos(modo='universo')['total'],0)
    def test_range(self):
        for opts in (dict(inicio=-1),dict(quantidade=33),dict(modo='ritmo',busca='../outro')):
            with self.assertRaises(ValueError):
                oficina.consultar_movimentos(**dict({'modo':'trechos'},**opts))
    def test_legado(self):
        self.indice.unlink()
        self.assertEqual(len(oficina.consultar_movimentos(busca='chute')['estudos']),1)
        self.assertFalse(oficina.consultar_movimentos(modo='catalogo')['itens'])
    def test_alerta_alcanca_recorte_e_preserva_medicao(self):
        self.clip['estudos']=[dict(estudo='a'*16,inicio=5,fim=12,alerta='Conferir lateralidade')]
        self.indice.write_text(json.dumps(self.data))
        p=self.base/'estudos'/(self.key+'.json')
        d=dict(estudo=self.key,video='midia/local.mp4',inicio=0,avisos=[],
               trechos=[dict(inicio=0,fim=.5,uso='corpo'),dict(inicio=.5,fim=1,uso='corpo')])
        p.write_text(json.dumps(d))
        r=oficina.consultar_movimentos(estudo=self.key)
        self.assertEqual([t['uso'] for t in r['trechos']],['referencia_visual','corpo'])
        self.assertEqual(r['avisos'],['Conferir lateralidade'])
        self.assertEqual(json.loads(p.read_bytes()),d)

if __name__=='__main__':unittest.main()
