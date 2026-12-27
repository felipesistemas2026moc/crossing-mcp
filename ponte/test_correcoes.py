"""Private references must not be necessary for the public regression tests."""
from pathlib import Path
import sys
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here/'.deps'),str(here),str(here.parent)]
import unittest
from unittest.mock import patch
import tempfile
import hashlib
import json
import numpy as np
import cv2 as cv
import expansao as ex
import estudo_tecnica as st
import correcoes as cr
from roteiro2d import Efeito
import diretor_auto as d
import exemplo_direcao as ed
from copy import deepcopy


class Estudos(unittest.TestCase):
    def test_demonstracao(self):
        poses=[dict(celula=i+1,segundo=k/24) for i,k in enumerate([0,6,11])]
        layer=dict(papel='plano',grade=[3,1],sha256='f'*64,poses=poses)
        plan=dict(camadas=[layer],duracao=20/24)
        data=dict(elenco=['A','B'],cenario='shore',planos=[plan],direcao=[dict(acao='passo',ator='A')])
        note=dict(acao='passo',ator='A',exposicoes=[0,4,10],objetivo='contact',
                  lente=[[0,47,46,120],[6,48,52,118],[19,50,50,103]])
        with self.assertRaises(ValueError):
            ed.compilar(data,[dict(note,exposicoes=[0,0,3])],'a'*64)
        docs=ed.compilar(data,[note],'a'*64)
        item=next(iter(docs.values()))
        with tempfile.TemporaryDirectory() as x:
            home=Path(x).resolve()
            (home/'direcao').mkdir()
            file=home/'direcao'/'exemplos-v1.json'
            def run(obj):
                file.write_text(json.dumps(dict(versao=1,planos=docs)))
                out=deepcopy(obj)
                ed.aplicar(out,home)
                return out
            self.assertEqual(run(data),data)
            item['validado']=True
            for changed in [dict(data,cenario='sunset'),dict(data,elenco=['A','C']),
                            dict(data,planos=[dict(plan,duracao=2.)]),
                            dict(data,planos=[dict(plan,camadas=[dict(layer,sha256='0'*64)])]),
                            dict(data,direcao=[dict(acao='passo',ator='A',quadro_impacto=6)])]:
                self.assertEqual(run(changed),changed)
            got=run(data)
            lens=got['planos'][0]['camera']
            self.assertEqual(len(lens),20)
            self.assertEqual(lens[-1]['centro'],[.5,.5])
            self.assertEqual(got['planos'][0]['camadas'][0]['poses'][1]['segundo'],4/24)
            self.assertEqual(got['direcao'][0]['exemplo_direcao']['objetivo'],'contact')
            self.assertEqual(got,run(data))

    def test_fit_and_holdout(self):
        y=[np.column_stack([np.linspace(0,1,60),np.linspace(.9,.3,60)]) for _ in st.FASES]
        model=st.ajustar(y)
        self.assertTrue(all(model['avaliacao']['usar']))
        self.assertGreater(model['avaliacao']['teste'],0)
        self.assertGreater(model['avaliacao']['intervalo'],0)
        self.assertEqual(len(st.curvas(model,'selo')),32)
        model['avaliacao']['usar']=[False,False]
        with self.assertRaises(ValueError):st.curvas(model,'selo')

    def test_clock(self):
        m=dict(intervalos={name:[0,30+10*i] for i,name in enumerate(ex.ESTILOS)})
        for n in range(96,169):
            ticks=ex.duracoes(m,n)
            self.assertEqual(sum(ticks),n)
            self.assertTrue(all(i>=9 for i in ticks))
        self.assertTrue(d.candidato('Ari faz uma expansão de domínio'))
        self.assertTrue(ex.pedido('domain expansion'))
        self.assertFalse(ex.pedido('expansao de luz'))

    def test_no_wrong_owner(self):
        extras=[dict(categoria='plano',etiquetas=['ator:Ari','inserto:gesto','gesto:unlimited void'])]
        with self.assertRaisesRegex(ValueError,'outro ator'):
            ex.encenar('ari vs teo teo usa a expansao de dominio',{'ari':'Ari','teo':'Teo'},
                       {},extras,10,'16:9',1,'livre')
        with tempfile.TemporaryDirectory() as path:
            with self.assertRaisesRegex(ValueError,'estudo privado'):ex._reference(Path(path),'1'*16)

    def test_effect(self):
        with self.assertRaises(ValueError):Efeito(tipo='campo_infinito',inicio=0,fim=1)
        for phase in ex.ESTILOS:
            e=Efeito(tipo='campo_infinito',fase_campo=phase,inicio=0,fim=1,curva_campo=[(.2,.2),(.8,.9)])
            samples=np.random.default_rng(1).random((40,5))
            def render(u):
                rgb=np.full((90,160,3),31,'uint8')
                ex.compor(rgb,e,(76,45),u,samples)
                return rgb
            self.assertTrue(np.array_equal(render(.4),render(.4)))
            self.assertFalse(np.array_equal(render(.15),render(.7)))

    def test_retrieval(self):
        key='a'*16
        row=dict(atlas=key,etiquetas=['ator:B','correcao:arco'])
        with tempfile.TemporaryDirectory() as path,patch.object(cr.f,'HOME',Path(path).resolve()):
            self.assertIsNone(cr.buscar([row],'arco','B'))
            dest=cr.f.HOME/'direcao'/'correcoes'
            dest.mkdir(parents=True)
            sha=hashlib.sha256(b'abc').hexdigest()
            doc=dict(validado=True,ator='B',acao='arco',oponente='A',cenario='C',atlas=key,
                original=sha,sha256='a',celulas=['um','dois','reserva'],
                trechos={'defesa':dict(ids=[1,2],pesos=[1,3])})
            (dest/(key+'.json')).write_text(json.dumps(doc))
            self.assertIsNone(cr.buscar([row],'arco','B','Z','C'))
            self.assertIsNone(cr.buscar([row],'arco','B','A','D'))
            pic=cr.f.HOME/'orig.png'
            pic.write_bytes(b'abc')
            rec=dict(original_sha256=sha,imagem='orig.png',sha256='a',grade=[3,1],celulas=3)
            with patch.object(cr.atlas,'consultar_atlas',return_value=rec),patch.object(cr.f,'recurso',return_value=pic):
                hit=cr.buscar([row],'arco','B','A','C')
                self.assertEqual(cr._tempo(hit,'defesa',10),[(0,1),(3,2)])
                pic.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'diverge'):cr.buscar([row],'arco','B','A','C')


if __name__=='__main__':
    unittest.main()
