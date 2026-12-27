"""End-to-end fixtures with separate libraries and frame-accurate stereo."""
import sys,os,unittest,tempfile,wave,io
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory(prefix='crossing-desk-')
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import filme as f,curadoria as c,sonoplastia as sound,mesa,atlas
from roteiro2d import Plano


class Studio(unittest.TestCase):
    def setUp(self):
        sandbox=tempfile.TemporaryDirectory(dir=tmp.name)
        self.addCleanup(sandbox.cleanup)
        self.home=Path(sandbox.name).resolve()
        changes=patch.object(f,'HOME',self.home)
        changes.start()
        self.addCleanup(changes.stop)
        paths=patch.object(sound.midia,'HOME',self.home)
        paths.start()
        self.addCleanup(paths.stop)
        im=Image.new('RGBA',(200,100))
        pen=ImageDraw.Draw(im)
        pen.ellipse((22,14,76,85),fill='blue')
        pen.ellipse((124,12,167,88),fill='orange')
        self.path=f.pasta('midia')/'seq.png'
        im.save(self.path)
        self.data=dict(imagem='midia/seq.png',nome='Corrida',grade=(2,1),categoria='ator',fundo='alfa',
                       etiquetas=['floresta'],origem='studio',licenca='private')
        self.review=dict(**self.data,sha256=c.digest(self.path),estado='aprovado',parecer='OK')

    def test_nome_original_deduplicado(self):
        c.publicar([dict(self.review,fontes_drive=['Coleção/pose-de-voo.png','Outra/pose-de-salto.png'])])
        for q in ('voo','salto','POSE-DE-VOO.PNG','pose-de-salto.png','seq.png'):
            self.assertEqual(c.buscar_acervo(q)['total'],1)
        self.assertEqual(c.buscar_acervo('pose-de-corrida.png')['total'],0)

    def test_inspect(self):
        report=c.inspecionar_prancha('midia/seq.png',(2,1))
        self.assertEqual(report['distintas'],2)
        self.assertFalse(report['alertas'])
        self.assertGreater(report['celulas'][0]['pivo_sugerido'][1],.81)
        gray=np.full((80,80,4),37,'uint8')
        gray[:,:,3]=255
        gray[33:43,33:43,0]=245
        out=atlas.matte(gray,'escuro')
        self.assertEqual(out[0,0,3],0)
        self.assertGreater(out[36,36,3],210)

    def test_approved_scope_and_replay(self):
        key=c.entregar_prancha(**self.data,marcas=[c.Marca(celula=i,pose='Passo') for i in (1,2)])['entrega']
        args=(key,'Ritmo','Corrigir fundo')
        self.assertRaises(ValueError,c.registrar_aprovacao,*args)
        self.assertRaises(ValueError,c.registrar_aprovacao,*args,confirmada=True,cortes=[2])
        for first in (True,False):
            result=c.registrar_aprovacao(*args,confirmada=True,fps=30,cortes=[1])
            self.assertEqual(result['alterado'],first)
        row,=c.buscar_acervo('corrida')['itens']
        self.assertEqual((row['fps'],row['proteger_apos'],row['ressalvas']),(30,[1],'Corrigir fundo'))
        self.path.write_bytes(b'changed')
        self.assertRaises(ValueError,c.registrar_aprovacao,*args,confirmada=True)

    def test_parecer_por_montagem(self):
        key=c.entregar_prancha(**self.data,marcas=[c.Marca(celula=i,pose='Passo') for i in (1,2)])['entrega']
        plano=dict(entrega=key,quadros=[6,4],rever_apos=[1,1])
        args=('b'*64,'Roteiro','Rever as mãos',60,[plano])
        self.assertRaises(ValueError,c.avaliar_montagem,*args,confirmada=True)
        c.registrar_aprovacao(key,'Ritmo','Rever fundo',confirmada=True,fps=30)
        self.assertRaises(ValueError,c.avaliar_montagem,*args)
        self.assertRaises(ValueError,c.avaliar_montagem,*args[:-1],[plano,dict(plano,rever_apos=[2])],confirmada=True)
        self.assertNotIn('avaliacoes',c.buscar_acervo()['itens'][0])
        for n in (1,0):
            self.assertEqual(c.avaliar_montagem(*args,confirmada=True),dict(alteradas=n,quadros=10))
        c.registrar_aprovacao(key,'Ritmo e poses','Rever fundo',confirmada=True,fps=30)
        row,=c.buscar_acervo()['itens']
        self.assertEqual((row['fps'],row['ressalvas']),(30,'Rever fundo'))
        versao,=row['avaliacoes'].values()
        self.assertEqual((versao['fps'],versao['quadros'],versao['rever_apos']),(60,[6,4],[1]))
        self.assertEqual(versao['aprovado'],'Roteiro')

    def test_roundtrip(self):
        r=c.entregar_prancha(**self.data,marcas=[c.Marca(celula=1,pose='push',ancoras={'foot':(.3,.8)})])
        self.assertEqual(c.caixa_de_arte()['entregas'][0]['estado'],'pendente')
        self.assertEqual(c.ficha_entrega(r['entrega'])['marcas'][0]['pose'],'push')
        c.publicar([dict(self.review,entrega=r['entrega'])],dict(revisao=2,recado='next'))
        self.assertEqual(c.bulletin()['recado'],'next')
        self.assertEqual(c.caixa_de_arte()['entregas'][0]['estado'],'aprovado')
        self.assertEqual(c.buscar_acervo('running forest')['total'],1)
        v=c.entregar_prancha(**self.data,anterior=r['entrega'])
        self.assertEqual(c.entregar_prancha(**self.data,anterior=r['entrega']),v)
        self.assertEqual(v['versao'],2)
        self.assertFalse(c.buscar_acervo('space')['itens'])

    def test_rejection(self):
        with self.assertRaisesRegex(ValueError,'ACERVO_POSE'):
            c.entregar_prancha(**self.data,marcas=[c.Marca(celula=1,pose='out',pivo=(2,.2))])
        with self.assertRaisesRegex(ValueError,'ACERVO_ALTERADO'):c.publicar([dict(self.review,sha256='a'*64)])
        self.assertFalse(c.buscar_acervo()['itens'])
        with self.assertRaises(ValueError):c.inspecionar_prancha('midia/../seq.png',(2,1))

    def test_private_selection(self):
        buf=io.BytesIO()
        with self.assertRaises(ValueError):mesa.emit([self.review],buf)
        c.publicar([self.review])
        mesa.emit([self.review],buf)
        with patch.object(f,'HOME',self.home/'peer'):
            self.assertFalse(c.buscar_acervo()['itens'])
            self.assertFalse(c.caixa_de_arte()['entregas'])
            with self.assertRaises(ValueError):mesa.receive([self.review],io.BytesIO(buf.getvalue()[:-1]))
            self.assertFalse(c.files())
            self.assertEqual(mesa.receive([self.review],io.BytesIO(buf.getvalue()))['novas'],1)
            self.assertEqual(mesa.receive([self.review],io.BytesIO(buf.getvalue()))['novas'],0)
            self.assertEqual(c.buscar_acervo()['total'],1)
            self.assertNotEqual(c.buscar_acervo()['itens'][0]['imagem'],self.data['imagem'])

    def _film(self):
        m=f.Filme(nome='Foley',fps=30,resolucao='hd',cenas=[f.Cena(fonte='@plano',plano=Plano(tipo='estrela',duracao=1),duracao=1) for _ in range(2)])
        return f.salvar(m)['projeto']

    def _sounds(self):
        for name in ('a.wav','b.wav'):
            buf=np.zeros(48000,dtype='<i2')
            buf[4800:5200]=12000
            with wave.open(str(f.pasta('midia')/name),'wb') as fp:
                fp.setparams((1,2,48000,48000,'NONE','NONE'))
                fp.writeframes(buf.tobytes())

    def test_stereo(self):
        self._sounds()
        k=self._film()
        seq=[sound.Deixa(evento='hit',cena=j,quadro=3,fontes=['midia/a.wav','midia/b.wav'],x=j-1) for j in (1,2)]
        a=sound.sonorizar_cenas(k,seq)
        b=sound.sonorizar_cenas(k,seq,validar_apenas=False)
        self.assertNotIn('fonte',a)
        self.assertEqual(a['deixas'],b['deixas'])
        self.assertNotEqual(a['deixas'][0]['fonte'],a['deixas'][1]['fonte'])
        with wave.open(str(f.recurso(b['fonte'],f.AUDIOS)),'rb') as fp:
            pcm=np.frombuffer(fp.readframes(fp.getnframes()),dtype='<i2').reshape(-1,2)
        self.assertEqual(pcm.shape,(96000,2))
        self.assertTrue(pcm[4800,0]>5000 and pcm[4800,1]==0)
        self.assertTrue(pcm[52800,1]>5000 and pcm[52800,0]==0)
        self.assertTrue(np.max(np.abs(pcm))<=29000)

    def test_wrong_frame(self):
        with self.assertRaisesRegex(ValueError,'SOM_QUADRO'):
            sound.sonorizar_cenas(self._film(),[sound.Deixa(evento='hit',cena=1,quadro=30,fontes=['midia/a.wav'])])


if __name__=='__main__':unittest.main()
