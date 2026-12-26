"""Testes isolados, sem gerar cobranças nem escrever na biblioteca do usuário."""
from pathlib import Path
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import shutil
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import httpx
from PIL import Image
import filme as f
from desktop import engine
import midia
import montagem as m
import tarefas
import wan


class Teste(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='travessia-testes-')
        cls.old=f.HOME
        cls.root=Path(cls.tmp.name).resolve()/'mídia local'
        f.HOME=midia.HOME=m.HOME=tarefas.HOME=cls.root
        base=f.pasta('midia')
        cls.mp4=base/'teste.mp4'
        subprocess.run([midia.EXE,'-loglevel','error','-f','lavfi','-i','testsrc2=s=384x216:r=24:d=2',
                        '-f','lavfi','-i','anullsrc=r=48000:cl=stereo:d=2',
                        '-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(cls.mp4)],check=True)
        Image.new('RGB',(140,90),'#abcdef').save(base/'azul.png')

    @classmethod
    def tearDownClass(cls):
        f.HOME=midia.HOME=m.HOME=tarefas.HOME=cls.old
        cls.tmp.cleanup()

    def construir(self,**op):
        return f.Filme(nome='Filme',resolucao='rascunho',cenas=[dict(fonte='midia/teste.mp4',duracao=1.5)],**op)

    def test_fora(self):
        for nome in ('../teste.mp4','midia/../../teste.mp4','C:/teste.mp4','midia/CON.png','https://a/a.jpg','midia/x:m.jpg','midia/x.py'):
            with self.assertRaises(ValueError):f.recurso(nome)

    def test_transicoes(self):
        for tipo in ('corte','preto','dissolver','cortina','luz'):
            p=f.Filme(nome='Teste',cenas=[dict(fonte='@1',duracao=1,transicao=tipo,fusao=.25),dict(fonte='@2',duracao=1)])
            self.assertEqual(p.resumo()['quadros'],48 if tipo=='corte' else 42)
            self.assertGreater(len(m.previa(p,.85)),1000)

    def test_interseccao(self):
        with self.assertRaises(ValueError):
            f.Filme(nome='Inválido',cenas=[dict(fonte='@1',duracao=1,transicao='luz',fusao=.7)]*3)

    def test_alinhar(self):
        a=[dict(texto=t,inicio=i,fim=i+1) for i,t in enumerate('Aqui está um planeta'.split())]
        b=tarefas.alinhar(a,'Aqui está o planeta.')
        self.assertEqual([t['texto'] for t in b],['Aqui','está','o','planeta.'])
        self.assertEqual(b[-1]['fim'],4)
        self.assertFalse(tarefas.alinhar(a,'Uma frase bem diferente.'))

    def test_editar(self):
        original=f.salvar(self.construir())['projeto']
        result=f.editar(original,'dividir',1,{},None,.75)
        revisao=result['projeto']
        self.assertEqual(f.abrir(revisao)[0].cenas[1].inicio,.75)
        self.assertEqual(result['quadros'],36)
        self.assertEqual(len(f.abrir(original)[0].cenas),1)
        alt=f.editar(revisao,'alterar',1,dict(velocidade=1.2),None,None)
        mov=f.editar(alt['projeto'],'mover',2,{},1,None)
        self.assertEqual(f.abrir(mov['projeto'])[0].cenas[0].inicio,.75)
        with self.assertRaises(ValueError): f.editar(original,'filme',1,dict(fps=12),None,None)

    def test_duracao(self):
        p=self.construir()
        p.cenas[0].inicio=1.95
        with self.assertRaises(ValueError):m.Pista(p)

    def test_wan_sem_rede(self):
        grafo=wan.grafo('ondas','', 'vertical',5,99,'imagem.png')
        self.assertEqual(grafo['6']['inputs']['length'],121)
        self.assertIn('start_image',grafo['6']['inputs'])
        self.assertEqual(grafo['11']['inputs']['format'],'mp4')
        def retorno(req):
            url=req.url.path
            if url.startswith('/object_info/'):
                tipo=url.split('/')[-1]
                params={}
                if tipo in wan.PESOS:
                    campo,peso=wan.PESOS[tipo]
                    params={campo:[[peso]]}
                return httpx.Response(200,json={tipo:{'input':{'required':params}}})
            if url=='/prompt':
                corpo=json.loads(req.read())
                self.assertEqual(corpo['prompt']['4']['inputs']['text'],'ondas')
                return httpx.Response(200,json={'prompt_id':'abcd'})
            if url=='/history/abcd':
                return httpx.Response(200,json={'abcd':{'outputs':{'11':{'images':[{'filename':'video.mp4','type':'output'}]}}}})
            if url=='/view':return httpx.Response(200,content=self.mp4.read_bytes())
            raise AssertionError(url)
        cliente=httpx.Client(transport=httpx.MockTransport(retorno),base_url='http://127.0.0.1:8188')
        with patch.object(wan,'cliente',lambda:cliente):
            r=wan.gerar(dict(texto='ondas',negativo='',formato='horizontal',duracao=2,semente=45),
                        lambda *a:None,lambda:False)
        self.assertEqual(r['largura'],384)
        self.assertEqual(f.recurso(r['fonte']).read_bytes(),self.mp4.read_bytes())

    def test_exportar(self):
        p=f.Filme(nome='Vertical',formato='vertical',resolucao='rascunho',cenas=[
            dict(fonte='midia/teste.mp4',duracao=.75,inicio=.25,velocidade=1.5,transicao='cortina',fusao=.25),
            dict(fonte='midia/teste.mp4',duracao=.75,inicio=.125,velocidade=.75,ajuste='conter')])
        r=m.render(p,lambda *a:None,lambda:False)
        self.assertEqual((r['quadros'],r['largura'],r['altura'],r['audio']),(30,360,640,True))
        self.assertTrue(midia.sondar(f.recurso(r['fonte']))['audio'])

    def test_cancelar(self):
        with self.assertRaises(InterruptedError):
            m.render(self.construir(),lambda *a:None,lambda:True)

    def test_enquadramentos(self):
        for tipo,tamanho in [('vertical',(2160,3840)),('horizontal',(3840,2160)),('quadrado',(2160,2160))]:
            filme=f.Filme(nome='Planeta',cenas=[dict(fonte='@mundo',duracao=1)],formato=tipo,resolucao='4k')
            self.assertEqual(filme.dimensoes(),tamanho)
            self.assertEqual(Image.open(io.BytesIO(m.previa(filme))).size,filme.dimensoes(True))

    def test_regressao_studio(self):
        cfg=dict(imagens=[f.DEMO['@1'].relative_to(f.BASE).as_posix()],cenas=[{'duracao':.5,'imagem':0}],
                 saida=dict(largura=320,altura=180,fps=24,threads=1))
        out=self.root/'studio.mp4'
        self.assertEqual(engine.render(cfg,f.BASE,out)['quadros'],12)
        with self.assertRaises(FileExistsError):engine.render(cfg,f.BASE,out)

    @unittest.skipUnless(all((f.BASE/'modelos'/p).is_file() for p in ('pt_BR-faber-medium.onnx','ggml-base.bin','clip.onnx','tokenizer.json','depth-anything-v2-small.onnx')),'requer modelos do servidor')
    def test_producao_neural(self):
        shutil.copyfile(f.DEMO['@6'],f.pasta('midia')/'telescopio.jpg')
        opcoes=dict(nome='Teste',roteiro='O telescópio observa o céu. Uma galáxia aparece ao longe.',
                    imagens=['midia/telescopio.jpg','@2'],ritmo=0,reordenar=True,formato='horizontal',
                    resolucao='rascunho',trilha=None)
        saida=tarefas.produzir(opcoes,lambda *a:None,lambda:False)
        print(saida['analise'],saida['metodos'],saida['quadros'],saida['avisos'],flush=True)
        self.assertIn('Análise visual com CLIP',saida['analise'])
        self.assertIn('Depth Anything v2',saida['metodos'])
        self.assertTrue(saida['audio'] and saida['legendas']['palavras'])
        self.assertTrue(f.abrir(saida['projeto'])[0].voz)


if __name__=='__main__':
    unittest.main(verbosity=2)
