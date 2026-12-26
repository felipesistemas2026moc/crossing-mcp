"""Contrato do combate e da edição de áudio, com mídia local temporária."""
from pathlib import Path
import sys, math, os, tempfile, unittest, wave, io

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory()
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import duelo, filme as f, montagem, servidor as s
from sonoplastia import Efeito


class Duelo(unittest.TestCase):
    def test_contatos(self):
        for t,y in zip(duelo.CONTATOS,duelo.ALTURAS):
            alvo=(0,-y-duelo.salto(t))
            for lado in (-1,1):
                p=duelo.ator(t,lado,0,(0,1,0))
                raio=math.dist(p['mao'],alvo)
                self.assertTrue(.07<raio<.55)
                self.assertLess(math.dist(duelo.ponta(p,raio),alvo),1e-6)

    def test_articulacoes(self):
        for i in range(540):
            t=i/60
            for k in (-1,1):
                p=duelo.ator(t,k,0,(0,1,0))
                for lado in ('','2'):
                    for a,b,tamanho in [('quadril','joelho'+lado,.24),('joelho'+lado,'tornozelo'+lado,.24),
                                        ('ombro'+lado,'cotovelo'+lado,.154),('cotovelo'+lado,'mao'+lado,.154)]:
                        self.assertAlmostEqual(math.dist(p[a],p[b]),tamanho,places=6)
                self.assertLess(duelo.ponta(p)[1],0)
        self.assertTrue(duelo.ator(1.937,1,0,(0,1,0))['tornozelo'][1]<-.09)

    def test_tempo(self):
        a=(1.77,2.93,3.59,5.53,7.11)
        for t,b in zip(a,duelo.CONTATOS):self.assertAlmostEqual(duelo.tempo(t,a),b)
        self.assertTrue(np.all(np.diff([duelo.tempo(i/60,a) for i in range(541)])>0))
        with self.assertRaises(ValueError):s.preparar_duelo(golpes=(1,1,2,3,4))
        with self.assertRaises(ValueError):f.Cena(fonte='@anime',duracao=9,golpes_duelo=a).arquivo()
        with self.assertRaises(ValueError):s.criar_duelo(fundo='../../arquivo.jpg')

    def test_projeto(self):
        pl=s.preparar_duelo()
        self.assertEqual(pl['golpes'],duelo.CONTATOS)
        r=s.criar_duelo(usar_padrao=True,resolucao='rascunho')
        self.assertEqual(r['quadros'],540)
        p=f.abrir(r['projeto'])[0]
        with montagem.Pista(p) as pista:
            a=pista.imagem(0,99)
            self.assertFalse(np.array_equal(a,pista.imagem(0,100)))
        p.cenas[0].inverter_duelo=True
        with montagem.Pista(p) as pista:
            self.assertTrue(np.array_equal(a[:,::-1],pista.imagem(0,99)))

    def test_som(self):
        entrada=f.pasta('midia')/'teste.wav'
        with wave.open(str(entrada),'wb') as w:
            w.setparams((1,2,48000,0,'NONE','NONE'))
            w.writeframes(np.full(4800,2048,dtype='<i2').tobytes())
        e=Efeito(fonte='midia/teste.wav',instante=.1,panoramica=-1)
        a=s.montar_efeitos(.3,[e])
        with wave.open(str(f.recurso(a['fonte'],f.AUDIOS))) as w:
            dados=np.frombuffer(w.readframes(14400),dtype='<i2').reshape(-1,2)
            self.assertFalse(dados[:4800].any())
            self.assertTrue(dados[5200,0]>0)
            self.assertFalse(dados[:,1].any())
        with wave.open(io.BytesIO(s.ouvir_trecho(a['fonte'],.1,.1).data)) as w:
            self.assertEqual((w.getnframes(),w.getframerate()),(2400,24000))
        with self.assertRaises(ValueError):s.ouvir_trecho(a['fonte'],0,20)
        with self.assertRaises(ValueError):s.montar_efeitos(.1,[e])


if __name__=='__main__':
    try:unittest.main()
    finally:tmp.cleanup()
