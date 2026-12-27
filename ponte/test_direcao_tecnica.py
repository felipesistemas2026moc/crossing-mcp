"""Original small fixtures, no external services or character art."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image,ImageDraw

here=Path(__file__).resolve().parent
sys.path[:0]=[str(here/'.deps'),str(here),str(here.parent)]
import filme as f
import direcao_tecnica as dt
import planos2d as p
from roteiro2d import Plano,DirecaoTecnica
import qualidade_anime as qa


def fixture():
    folder=f.pasta('midia')
    bg=Image.new('RGB',(320,180),'#1d2945')
    draw=ImageDraw.Draw(bg)
    for i in range(0,320,16):draw.line((i,0,160,180),fill='#46577e')
    bg.save(folder/'grid.png')
    im=Image.new('RGBA',(144,96))
    draw=ImageDraw.Draw(im)
    for x,dy in [(0,0),(72,5)]:
        draw.rounded_rectangle((x+8,5+dy,x+62,87),radius=18,fill='#985932')
    im.save(folder/'stage.png')
    part=Image.new('RGBA',(72,16))
    draw=ImageDraw.Draw(part)
    for i,h in enumerate([3,1,6]):
        draw.ellipse((2+i*24,8-h,21+i*24,8+h),fill='white')
    part.save(folder/'face.png')
    im=Image.new('RGBA',(12,26))
    ImageDraw.Draw(im).rounded_rectangle((3,2,9,24),radius=3,fill='#ffcb99')
    im.save(folder/'digit.png')


def sample():
    layers=[]
    for name,x in [('A',.3),('B',.76)]:
        layers.append(dict(nome=name,imagem='midia/stage.png',grade=[2,1],
            poses=[dict(segundo=t,centro=(x+t*.03,.52),celula=i,
                        ancoras={'olho':(.48,.28),'mao':(.81,.65),'boca':(.49,.45)}) for t,i in [(0,1),(.9,2)]]))
    for name,anchor in [('eyes','olho'),('mouth','boca')]:
        layers.append(dict(nome=name,papel='objeto',pai='A',encaixe=anchor,grade=[3,1],
            imagem='midia/face.png',poses=[dict(segundo=0,altura=.095)]))
    fingers={}
    for j,label in enumerate(dt.DIGITOS):
        chain=[]
        for index in range(3 if j==1 else 1):
            name=label+str(index)
            layers.append(dict(nome=name,papel='objeto',pai=chain[-1] if chain else 'A',
                encaixe='ponta' if chain else 'mao',imagem='midia/digit.png',
                poses=[dict(segundo=0,pivo=(.5,.94),altura=.058,ancoras={'ponta':(.5,.12)},
                            centro=(.5 if chain else .5+j*.012,.5))]))
            chain.append(name)
        fingers[label]=chain
    return dict(tipo='anime',duracao=2,fundo='midia/grid.png',camadas=layers,
        direcao=dict(ator='A',adversario='B',emissor='indicador2',ancora='ponta',
                     rosto=dict(olhos='eyes',boca='mouth'),dedos=fingers,flexao=dict(indicador=43),cortes=True))


class TestDirecao(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='crossing-atuacao-')
        self.addCleanup(temp.cleanup)
        change=patch.object(f,'HOME',Path(temp.name).resolve(strict=True))
        change.start()
        self.addCleanup(change.stop)
        fixture()

    def test_tracks_and_cuts(self):
        a=Plano(**sample())
        rel=p.verificar(a,24,(320,180))
        self.assertIn('cinco_dedos',rel['recursos'])
        self.assertEqual(len(rel['direcao']['cortes_s']),3)
        b=dt.preparar(a)
        by={c.nome:c for c in b.camadas}
        self.assertEqual(len(a.camadas[2].poses),1)
        self.assertEqual(set(k.celula for k in by['eyes'].poses),{1,2,3})
        self.assertAlmostEqual(sum(by['indicador'+str(i)].poses[2].giro for i in range(3)),43)
        self.assertNotEqual(by['polegar0'].poses[2].segundo,by['medio0'].poses[2].segundo)
        self.assertEqual(b.model_dump(),dt.preparar(a).model_dump())

    def test_render_and_seek(self):
        frames=[]
        for name in dt.GESTOS:
            a=sample()
            a['direcao']['estilo']=name
            stage=p.Palco(Plano(**a),320,180)
            shot=stage.quadro(1.21)
            for i in (0,6,10,12,19,23,46):
                self.assertEqual(stage.quadro(i/24).shape,(180,320,3))
            self.assertTrue(np.array_equal(shot,stage.quadro(1.21)))
            self.assertFalse(np.array_equal(shot,stage.quadro(1.31)))
            frames.append(shot)
        self.assertEqual(len({x.tobytes() for x in frames}),3)

    def test_light_and_space(self):
        a=sample()
        a['direcao']=dict(ator='A')
        def render(value):return p.Palco(Plano(**value),320,180).quadro(1.5)
        lit=render(a)
        a['direcao']['ambiente']=False
        flat=render(a)
        self.assertGreater(np.abs(lit[:20].astype(int)-flat[:20]).sum(),3000)
        del a['direcao']
        base=render(a)
        self.assertGreater(int(flat[94,110].sum()),int(base[94,110].sum()))

    def test_missing(self):
        for extra in [dict(ancora='ausente'),dict(adversario='A'),dict(emissor='B'),
                      dict(dedos={'medio':[]}),dict(rosto={'olhos':'indicador0'}),
                      dict(flexao={'minimo':15}),dict(dedos={'medio':['indicador0','minimo0']})]:
            a=sample()
            a['direcao']=dict(ator='A',**extra)
            with self.subTest(extra=extra),self.assertRaises(ValueError):Plano(**a)
        a=sample()
        a['direcao']=dict(ator='B')
        with self.assertRaisesRegex(ValueError,'PLANO_INDISPONIVEL'):
            p.verificar(Plano(**a,exigencias=['dedos']))
        with self.assertRaisesRegex(ValueError,'DIRECAO_TEMPO'):p.verificar(Plano(**a),2)

    def test_project_and_retarget(self):
        a=sample()
        d=DirecaoTecnica(**a.pop('direcao'))
        uid=p.criar_sequencia([Plano(**a)])['projeto']
        self.assertNotIn('projeto',p.dirigir_tecnica(uid,1,d))
        r=p.dirigir_tecnica(uid,1,d,['rosto','cinco_dedos'],False)
        self.assertEqual(DirecaoTecnica(**r['reutilizar']),d)
        self.assertEqual(f.abrir(r['projeto'])[0].cenas[0].plano.direcao,d)
        self.assertIsNone(f.abrir(uid)[0].cenas[0].plano.direcao)
        for actor in ('A','B'):
            self.assertIn('luz_reativa',p.dirigir_tecnica(uid,1,DirecaoTecnica(ator=actor))['recursos'])

    def test_transfer_by_function(self):
        from copy import deepcopy
        shot=sample()
        spec=shot.pop('direcao')
        for layer in shot['camadas'][2:]:
            name=layer['nome']
            layer['funcao_gesto']=dict(eyes='olhos',mouth='boca').get(name)
            if not layer['funcao_gesto']:
                layer['funcao_gesto']=name[:-1]+str(int(name[-1])+1)
        copies=deepcopy(shot['camadas'][2:])
        for layer in copies:
            layer['nome']='other_'+layer['nome']
            layer['pai']='B' if layer['pai']=='A' else 'other_'+layer['pai']
        shot['camadas']+=copies
        uid=p.criar_sequencia([Plano(**shot)])['projeto']
        spec=dict(ator='A',ponta_de='indicador',ancora='ponta',flexao=spec['flexao'])
        for actor,prefix in [('A',''),('B','other_')]:
            spec['ator']=actor
            r=p.dirigir_tecnica(uid,1,DirecaoTecnica(**spec),['olhos','indicador','cinco_dedos'],False)
            spec=r['reutilizar']
            self.assertNotIn('emissor',spec)
            plan=f.abrir(r['projeto'])[0].cenas[0].plano
            ready=dt.preparar(plan)
            self.assertEqual(ready.direcao.emissor,prefix+'indicador2')
            self.assertEqual(ready.direcao.rosto['olhos'],prefix+'eyes')
            self.assertEqual(sum(len(c.poses)>1 for c in ready.camadas[2:]),len(copies))
            self.assertEqual(p.Palco(plan,320,180).quadro(1.).shape,(180,320,3))
        shot['direcao']=spec
        copies[0]['funcao_gesto']='boca'
        with self.assertRaisesRegex(ValueError,'DIRECAO_MAPA'):Plano(**shot)
        copies[0]['funcao_gesto']='olhos'
        copies[-1]['funcao_gesto']='minimo3'
        with self.assertRaisesRegex(ValueError,'DIRECAO_MAPA'):Plano(**shot)

    def test_review_duo(self):
        project=p.criar_sequencia([Plano(**sample())])['projeto']
        job=dict(tipo='render',estado='concluida',rascunho=True,resultado=dict(
            projeto=project,fonte='exportados/draft.mp4',controle_visual=dict(assinatura='3'*64)))
        def box(n,label='A'):
            return dict(plano=n,nome=label,marcas=[dict(segundo=0,caixa=[.2,.1,.3,.6])])
        entries=[box(k) for k in range(1,5)]
        with patch('tarefas.consultar',return_value=job),patch.object(qa,'auditar_anime',
                return_value=dict(liberar_final=True,quadros=48,fps=24)) as audit:
            def review():return qa.exportar_anime_revisado(project,'0'*16,entries,identidade_conferida=True)
            self.assertEqual(review()['elenco_incompleto'],[3])
            self.assertEqual(len(audit.call_args.args[1]),3)
            entries.append(box(3,'B'))
            self.assertTrue(review()['liberar_final'])


if __name__=='__main__':unittest.main()
