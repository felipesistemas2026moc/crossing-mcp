"""Regressões de direção, alfa, movimento, capacidades e recusa antes de gravar."""
import os,sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image,ImageDraw
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory(prefix='crossing-planos-')
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import servidor as s,filme as f,montagem,planos2d as p,astrofisica,oficina,captura
from roteiro2d import Plano,Efeito,Camada

def anime():
    return dict(tipo='anime',duracao=2,fundo='midia/f.png',camadas=[
        dict(nome='A',imagem='midia/a.png',poses=[
          dict(segundo=0,centro=[.3,.5],pontos=[[.5,.5],[.5,.8]],arco=[.1,-.1]),
          dict(segundo=1.8,centro=[.7,.5],pontos=[[.75,.4],[.5,.8]])])])

class Testes(unittest.TestCase):
    def test_divisorias_do_mosaico(self):
        sheet=np.zeros((200,400,4),'uint8')
        sheet[0:3,2:195]=255
        sheet[0:105,0:3]=255
        sheet[10:165,200:202]=255
        sheet[45:56,15:180]=255
        sheet[170:195,220:365]=255
        sheet[0:3,201:398]=[255,10,5,255]
        expected=sheet.copy()
        expected[0:3,2:195]=0
        expected[0:105,0:3]=0
        expected[10:165,200:202]=0
        p.limpar_divisorias(sheet,(2,1))
        from types import SimpleNamespace
        layer=SimpleNamespace(imagem='gerados/atlas-teste.png',papel='ator',grade=(2,1))
        with patch.object(p,'carregar_faixa',return_value=sheet.copy()):
            rendered=p.Faixa(layer).img
        np.testing.assert_array_equal(rendered,expected)
        np.testing.assert_array_equal(sheet,expected)

    @classmethod
    def setUpClass(cls):
        folder=f.pasta('midia')
        Image.new('RGB',(160,90),(37,95,72)).save(folder/'f.png')
        im=Image.new('RGBA',(100,100))
        d=ImageDraw.Draw(im);d.ellipse((24,14,67,89),fill='#f44872')
        im.save(folder/'a.png')
        im.save(folder/'alpha.png')
    def test_exigencia(self):
        antes=set(f.pasta('projetos').iterdir())
        with self.assertRaisesRegex(ValueError,'PLANO_INDISPONIVEL'):
            p.criar_sequencia([Plano(tipo='supernova',duracao=7,exigencias=['teleporte'])])
        r=p.criar_sequencia([Plano(**anime())],validar_apenas=True)
        self.assertNotIn('projeto',r)
        self.assertEqual(set(f.pasta('projetos').iterdir()),antes)
        self.assertIn('morph',r['planos_validados'][0]['recursos'])
        with self.assertRaises(ValueError):Plano(tipo='pulsar',duracao=4)
    def test_estatico(self):
        z=anime()
        z['camadas'][0]['poses'][1]['pontos']=[[.5,.5],[.5,.8]]
        with self.assertRaisesRegex(ValueError,'PLANO_ESTATICO'):p.verificar(Plano(**z))
        with self.assertRaises(ValueError):Plano(tipo='anime',duracao=2)
        z=anime()
        z['camadas'][0]['imagem']='midia/f.png'
        with self.assertRaisesRegex(ValueError,'transpar'):p.verificar(Plano(**z))
        z=anime()
        for i in z['camadas'][0]['poses']:i['acao']='golpe'
        with self.assertRaisesRegex(ValueError,'REPETIDO'):p.verificar(Plano(**z))
    def test_corte_camera(self):
        a=Plano(**anime(),camera=[dict(segundo=0),dict(segundo=1,zoom=1.22)])
        b=Plano(tipo='orbita',duracao=1,manter_camera=True)
        r=p.criar_sequencia([a,b])
        filme=f.abrir(r['projeto'])[0]
        self.assertEqual(filme.cenas[1].plano.camera[0].zoom,1.22)
        with self.assertRaisesRegex(ValueError,'PLANO_CAMERA'):p.criar_sequencia([a,Plano(tipo='orbita',duracao=1,manter_camera=True,camera=[dict(segundo=0)])])
    def test_animacao(self):
        u=p.Palco(Plano(**anime()),320,180)
        frame=u.quadro(.85)
        self.assertTrue(np.array_equal(frame[0,0],[37,95,72]))
        self.assertFalse(np.array_equal(frame,u.quadro(0.)))
        self.assertTrue(np.array_equal(frame,u.quadro(.85)))
        m=np.zeros((96,96,4),np.uint8);m[41:54,41:54]=255
        q=p.deformar(m,[(.5,.5),(.5,.8)],[(.65,.5),(.5,.8)],0,0)
        self.assertGreater(np.where(q[:,:,3]>99)[1].mean(),52)
    def test_efeitos(self):
        for tipo in p.catalogo_cenas()['efeitos']:
            with self.subTest(tipo=tipo):
                extra={}
                if tipo=='campo_infinito':
                    with self.assertRaisesRegex(ValueError,'CAMPO'):
                        Efeito(tipo=tipo,inicio=0,fim=1)
                    extra=dict(fase_campo='abertura',curva_campo=[(.2,.3),(.85,.45)])
                e=Efeito(tipo=tipo,inicio=0,fim=1,origem=(.24,.4),destino=(.8,.51),**extra)
                a=np.zeros((180,320,3),np.uint8)
                a[:,:80]=(115,117,135)
                b=p.efeitos_tela(a,[e],.45,84)
                self.assertFalse(np.array_equal(a,b))
                self.assertTrue(np.array_equal(a,p.efeitos_tela(a,[e],1.5,84)))
                self.assertTrue(np.array_equal(b,p.efeitos_tela(a,[e],.45,84)))
        with self.assertRaises(ValueError):
            Plano(**anime(),efeitos=[dict(tipo='choque',inicio=0,fim=1,seguir='B')])
    def test_supernova(self):
        a=Plano(tipo='supernova',duracao=7)
        r=p.criar_sequencia([a],fps=30,resolucao='rascunho')
        filme=f.abrir(r['projeto'])[0]
        self.assertEqual(r['quadros'],210)
        self.assertEqual(len(filme.cenas),1)
        self.assertFalse(a.camera or a.fundo or a.camadas)
        with montagem.Pista(filme,True) as pista:
            ims=[pista.frame(t)[0] for t in (0,1.68,2.7,4.6,6.8)]
        self.assertGreater(ims[1].mean(),ims[0].mean()*3)
        def raio(im):
            y,x=np.where(im.mean(axis=2)>73)
            return np.percentile(np.hypot(x-320,y-180),92)
        v=list(map(raio,ims[2:]))
        self.assertTrue(v[2]>v[1]>v[0],v)
        self.assertLess(np.mean(np.abs(ims[2][:,:40].astype(float)-ims[-1][:,:40])),4)
    def test_corpos(self):
        for nome in ('estrela','orbita','buraco_negro','voo_luz'):
            with self.subTest(nome=nome):
                a=Plano(tipo=nome,duracao=4)
                u=p.Palco(a,240,140)
                self.assertTrue(np.array_equal(u.quadro(.1),u.quadro(.1)))
                self.assertFalse(np.array_equal(u.quadro(.1),u.quadro(1.2)))
    def test_wholebody(self):
        m=captura._DWPose.__new__(captura._DWPose)
        m.pose=(None,'',144,192)
        for tamanho in (17,133):
            a=np.zeros((1,tamanho,288));b=np.zeros((1,tamanho,384))
            a[:,:,125]=.8;b[:,:,205]=.85
            with patch.object(captura,'_inferir',return_value=(a,b)):
                base,pts=m.corpo(np.zeros((96,96,3),np.uint8),(0,0,96,96),completo=True)
            self.assertEqual(base.shape,(18,3))
            self.assertEqual(pts.shape,(tamanho,3))
    def test_segmentos(self):
        flow=[[0,1,3,i==110] for i in range(140)]
        seq=np.ones((140,1,18,3))
        seq[:,:,1,1]=.35
        seq[110:,:,4,2]=0
        out=oficina.trechos(flow,seq,24,200,200)
        self.assertEqual([a['quadros'] for a in out],[96,14,30])
        self.assertEqual([a['uso'] for a in out],['corpo','corpo','referencia_visual'])
        with self.assertRaises(ValueError):oficina.consultar_movimentos('../')
    def test_motores(self):
        with self.assertRaises(ValueError):__import__('producao').decidir('explosão de supernova',[],'automatica','cpu',{})
        self.assertIn('criar_sequencia',s.avaliar_trabalho('supernova de 7 s')['execucao']['ferramentas_sugeridas'])
        self.assertIn('criar_sequencia',s.avaliar_trabalho('anime de luta com poderes e cenário de floresta')['execucao']['ferramentas_sugeridas'])
if __name__=='__main__':unittest.main()
