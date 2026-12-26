"""Three short real renders, repeated without reading cached final frames."""
from pathlib import Path
import hashlib
import sys
import unittest
import subprocess
import tempfile
import wave
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import servidor
import numpy as np
import filme as f
import midia, montagem, dialogo, encenacao3d, tarefas, luta3d


def medida(nome,audio=False):
    arq=f.recurso(nome)
    args=['-vn','-f','s16le','-ar','48000','-ac','1'] if audio else ['-an','-pix_fmt','rgb24','-f','rawvideo']
    bruto=subprocess.check_output(midia.BASE+midia.entrada(arq)+args+['-'],timeout=45,creationflags=midia.FLAGS)
    if audio:
        dados=np.frombuffer(bruto,'<i2')
        assert len(dados)>0 and np.max(dados)>500
        return hashlib.sha256(bruto).digest()
    n=640*360*3
    assert len(bruto)%n==0
    return [hashlib.sha256(bruto[i:i+n]).digest() for i in range(0,len(bruto),n)]


class ProducaoFixa(unittest.TestCase):
    def setUp(self):
        d=self.enterContext(tempfile.TemporaryDirectory(prefix='crossing-regression-'))
        for mod in (f,midia,montagem,tarefas):
            self.enterContext(patch.object(mod,'HOME',Path(d).resolve()))

    def repetir(self,plano,som=False):
        controle=montagem.verificar_previa(plano)
        def uma():
            resultado=montagem.render(plano,lambda *_:None,lambda:False,reutilizar=False,
                                     previa_aprovada=controle['assinatura'])
            fonte=resultado['fonte']
            return medida(fonte),medida(fonte,True) if som else None
        a,b=uma(),uma()
        self.assertEqual(a,b)
        self.assertGreater(len(set(a[0])),2)
        inicio,n,_=plano.tempos()
        self.assertEqual(len(a[0]),inicio[-1]+n[-1])

    def test_luta(self):
        op=dict(poses='teste',camera=[encenacao3d.Plano().model_dump()],ambiente='estudio',
                resolucao='rascunho',inicio=12,fim=24,vento=1.,amostras=1,objetos=[],expressoes=[])
        def tomada():
            r=encenacao3d._render(op,luta3d.criar(24),lambda *_:None,lambda:False)
            self.assertEqual(r['quadros_visiveis'],[12,12])
            self.assertEqual(len(r['controle_visual']['metricas']['atores']),2)
            return medida(r['fonte'])
        a,b=tomada(),tomada()
        self.assertEqual(a,b)
        self.assertGreater(len(set(a)),8)

    def test_dialogo(self):
        # Measurement pulses only. No TTS or network.
        with wave.open(str(f.pasta('midia')/'sinal.wav'),'wb') as out:
            out.setparams((1,2,48000,0,'NONE','NONE'))
            t=np.arange(19200)/48000
            x=.32*np.sin(2*np.pi*236*t)
            x[(t<.05)|(t>.37)]=0.
            out.writeframes((32767*x).astype('<i2').tobytes())
        ator=f.Ator(nome='Rana',chaves=[f.Chave(segundo=0,x=.5,y=.6,escala=1.)])
        p=f.Filme(nome='Diálogo',resolucao='rascunho',fade=0,
                  cenas=[f.Cena(fonte='@anime',anime=f.Anime(atores=[ator]),duracao=.75)])
        d=dialogo.montar(f.salvar(p)['projeto'],[dict(ator='Rana',audio='midia/sinal.wav',texto='Oi')])
        p,_=f.abrir(d['projeto'])
        self.assertTrue(p.legendas)
        self.repetir(p,True)

    def test_cinema(self):
        plano=f.Filme(nome='Órbita',resolucao='rascunho',fade=0,
            cenas=[f.Cena(fonte='@mundo',semente=19,duracao=.5,transicao='dissolver',fusao=.125),
                   f.Cena(fonte='@aneis',semente=24,duracao=.5)])
        self.assertEqual(plano.tempos()[0],[0,9])
        self.repetir(plano)
        selo=montagem.verificar_previa(plano)['assinatura']
        plano.cenas[1].semente=42
        with patch.object(montagem.engine,'render_timeline') as pesado:
            with self.assertRaisesRegex(ValueError,'Prévia alterada'):
                montagem.render(plano,lambda *_:None,lambda:False,previa_aprovada=selo)
            pesado.assert_not_called()


if __name__=='__main__':unittest.main(verbosity=2)
