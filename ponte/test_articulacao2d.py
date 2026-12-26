"""Regression tests for UV anchors, linked cels, two-bone IK and contact gates."""
import os,sys,tempfile,unittest
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory(prefix='crossing-rig2d-')
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import filme as f,planos2d as p
from roteiro2d import Plano


def part(name,key,**kwargs):
    return dict(nome=name,imagem='midia/p.png',poses=[dict(segundo=0,
                centro=[.35,.5] if name=='arm' else [.5,.5],altura=.2,
                pivo=[.1,.5],ancoras={key:[.9,.5]})],**kwargs)


def rig():
    layers=[part('arm','joint'),part('forearm','hand',pai='arm',encaixe='joint',papel='objeto'),
            part('blade','tip',pai='forearm',encaixe='hand',papel='objeto')]
    layers[2]['poses'][0]['altura']=.08
    return dict(tipo='anime',duracao=1,fundo='midia/f.png',camadas=layers[::-1],
         cadeias=[dict(primeiro='arm',segundo='forearm',ponta='hand',
              alvos=[dict(segundo=0,centro=[.46,.5]),dict(segundo=.8,centro=[.46,.42])])])


def line():
    a=part('actor','foot')
    a['grade']=[2,1]
    a['imagem']='midia/pair.png'
    a['poses'].append(dict(segundo=.5,celula=2,pivo=[.2,.5],
                             altura=.2,ancoras={'foot':[.8,.5]}))
    a['poses'][0]['pivo']=[.9,.5]
    a['poses'][1]['pivo']=[.8,.5]
    return dict(tipo='anime',duracao=1,fundo='midia/f.png',camadas=[a],
                contatos=[dict(camada='actor',ancora='foot',inicio=0,fim=1)])


class RigTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder=f.pasta('midia')
        Image.new('RGB',(160,90),(32,64,96)).save(folder/'f.png')
        im=Image.new('RGBA',(100,100))
        ImageDraw.Draw(im).rectangle((8,41,92,59),fill='#ec3328')
        im.save(folder/'p.png')
        pair=Image.new('RGBA',(200,100))
        pair.paste(im);pair.paste(im,(100,0))
        ImageDraw.Draw(pair).rectangle((149,28,160,51),fill='#123456')
        pair.save(folder/'pair.png')

    def test_two_bones(self):
        params=rig()
        plan=Plano(**params,contatos=[
          dict(camada='forearm',ancora='hand',inicio=.8,alvo=[.46,.42]),
          dict(camada='arm',ancora='joint',inicio=0,outra='forearm',oposta='hand',exigir=False)])
        report=p.criar_sequencia([plan],fps=30,validar_apenas=True)
        checks=report['planos_validados'][0]['articulacao']
        self.assertEqual(checks['fps'],30)
        self.assertLess(checks['erro_ik']['arm'],1e-6)
        self.assertTrue(checks['contatos'][0]['aprovado'])
        self.assertFalse(checks['contatos'][1]['aprovado'])
        stage=p.Palco(plan,320,180)
        for t in [0,.25,.5,.99]:
            g,_=stage.grafo.estados(t)
            np.testing.assert_allclose(g['arm'].ponto('joint'),g['forearm'].centro)
            np.testing.assert_allclose(g['forearm'].ponto('hand'),g['blade'].centro)
            self.assertAlmostEqual(np.linalg.norm(g['arm'].ponto('joint')-g['arm'].centro),28.8)
        self.assertFalse(np.array_equal(stage.quadro(0),stage.quadro(.7)))
        self.assertTrue(np.array_equal(stage.quadro(.2),stage.quadro(.2)))

    def test_bad_target(self):
        r=rig()
        r['cadeias'][0]['alvos'][1]['centro']=[.99,.9]
        with self.assertRaisesRegex(ValueError,'PLANO_IK'):p.criar_sequencia([Plano(**r)],validar_apenas=True)

    def test_locked_foot(self):
        r=line()
        a=p.verificar(Plano(**r))
        self.assertEqual(a['articulacao']['contatos'][0]['erro_maximo'],0)
        r['camadas'][0]['poses'][1]['centro']=[.51,.7]
        with self.assertRaisesRegex(ValueError,'PLANO_CONTATO'):p.verificar(Plano(**r))

    def test_missing_anchor(self):
        r=line()
        r['camadas'][0]['poses'][0]['ancoras']={}
        with self.assertRaisesRegex(ValueError,'PLANO_ANCORA'):Plano(**r)

    def test_cycle(self):
        r=rig()
        r['camadas'][-1].update(pai='blade',encaixe='tip')
        with self.assertRaisesRegex(ValueError,'PLANO_HIERARQUIA'):Plano(**r)

    def test_instance(self):
        r=line()
        r['camadas'][0]['instancias']=[dict(deslocamento=[.3,.1],defasagem=.45)]
        a=p.Palco(Plano(**r),320,180)
        b=p.Palco(Plano(**line()),320,180)
        np.testing.assert_array_equal(a.quadro(.1),b.quadro(.1))
        self.assertFalse(np.array_equal(a.quadro(.6),b.quadro(.6)))

    def test_power(self):
        e=dict(tipo='raio',inicio=0,fim=1,seguir='forearm',ancora='hand',
               seguir_destino='arm',ancora_destino='joint')
        plan=Plano(**rig(),efeitos=[e])
        a=p.Palco(plan,320,180)
        b=p.Palco(Plano(**rig()),320,180)
        self.assertFalse(np.array_equal(a.quadro(.55),b.quadro(.55)))
        e.update(ancora_destino='missing')
        with self.assertRaisesRegex(ValueError,'PLANO_ANCORA'):Plano(**rig(),efeitos=[e])

    def test_new_effects(self):
        for name in ['chama_negra','cone_fogo','lua_vermelha','vortice']:
            with self.subTest(name=name):
                e=dict(tipo=name,inicio=0,fim=1,seguir='forearm',ancora='hand',destino=(.8,.25))
                stage=p.Palco(Plano(**rig(),efeitos=[e]),320,180)
                a=stage.quadro(.5)
                self.assertEqual(a.dtype,np.uint8)
                self.assertTrue(np.array_equal(a,stage.quadro(.5)))
                self.assertFalse(np.array_equal(a,p.Palco(Plano(**rig()),320,180).quadro(.5)))


    def test_attached_and_delayed(self):
        r=line()
        r['contatos']=[]
        actor=r['camadas'][0]
        for pose in actor['poses']:pose['ancoras']['wrist']=[.5,.5]
        actor.update(espelhar=True,atraso=.1)
        actor['poses'][1].update(centro=[.3,.6],giro=90,altura=.4)
        prop=part('tool','tip',pai='actor',encaixe='wrist',papel='objeto')
        prop.update(atraso=.1)
        prop['poses'][0]['altura']=.10
        r['camadas'].insert(0,prop)
        stage=p.Palco(Plano(**r),320,180)
        self.assertFalse(stage.grafo.estados(.05)[0])
        g=stage.grafo.estados(.1)[0]
        np.testing.assert_allclose(g['actor'].ponto('foot'),[160,90])
        np.testing.assert_allclose(g['tool'].centro,[174.4,90])
        np.testing.assert_allclose(g['tool'].ponto('tip'),[160,90])
        g=stage.grafo.estados(.6)[0]
        np.testing.assert_allclose(g['actor'].ponto('foot'),[96,108])
        np.testing.assert_allclose(g['tool'].centro,[96,86.4])
        np.testing.assert_allclose(g['tool'].ponto('tip'),[96,115.2])
        self.assertTrue(np.array_equal(stage.quadro(.6),stage.quadro(.6)))

    def test_single_frame_drift_is_undefined(self):
        r=line()
        r['contatos'][0]['fim']=.02
        with self.assertRaisesRegex(ValueError,'PLANO_CONTATO'):
            p.criar_sequencia([Plano(**r)],fps=24,validar_apenas=True)

    def test_contacts_use_render_aspect_and_rate(self):
        r=rig()
        r['contatos']=[dict(camada='forearm',ancora='hand',inicio=.8,
                            alvo=[.46,.42],tolerancia=.0001)]
        r['cadeias'][0]['alvos'][1]['segundo']=.8
        out=p.criar_sequencia([Plano(**r)],fps=60,formato='vertical')
        film=f.abrir(out['projeto'])[0]
        w,h=film.dimensoes()
        stage=p.Palco(film.cenas[0].plano,w,h)
        target=stage.grafo.estados(.8)[0]['forearm'].ponto('hand')
        np.testing.assert_allclose(target,[.46*w,.42*h])

    def test_preserve_opaque_landmark_during_hold(self):
        im=Image.new('RGB',(160,90),(93,88,48))
        ImageDraw.Draw(im).rectangle((80,3,123,80),fill='#d73745')
        im.save(f.pasta('midia')/'full.png')
        layer=dict(papel='plano',nome='cut',imagem='midia/full.png',grade=[2,1],poses=[
            dict(altura=1,segundo=0,celula=1,ancoras={'eye':[.25,.45]}),
            dict(altura=1,segundo=.5,celula=2,ancoras={'eye':[.75,.45]})])
        stage=p.Palco(Plano(tipo='anime',duracao=1,camadas=[layer]),160,90)
        before=stage.grafo.estados(.49)[0]['cut'].ponto('eye')
        after=stage.grafo.estados(.50)[0]['cut'].ponto('eye')
        self.assertAlmostEqual(before[0],40)
        self.assertAlmostEqual(after[0],120)

if __name__=='__main__':unittest.main()
