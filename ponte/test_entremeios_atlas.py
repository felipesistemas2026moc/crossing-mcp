"""Run the private Rede inference path on synthetic data without a training job."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import cv2 as cv
import numpy as np
from PIL import Image

import entremeios_atlas as sheets
import entremeios as e
import filme as f
import planos2d
from roteiro2d import Plano


class Interpolate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='crossing-neural-sheet-')
        self.addCleanup(tmp.cleanup)
        home = patch.object(f,'HOME',Path(tmp.name).resolve())
        home.start()
        self.addCleanup(home.stop)
        self.id = 'a'*16
        self.model_path = f.registro(self.id,'entremeios')
        weights = [np.zeros(s,dtype='f') for s in e.SHAPES]
        weights[-1][:] = [.3,.4,.15,.2]
        self.meta = dict(modelo=self.id,versao=e.VERSION,pesos=[x.tolist() for x in weights])
        self.model_path.write_text(json.dumps(self.meta))
        self.cells=[]
        for i in range(4):
            raw=np.full((100,160,3), 25, np.uint8)
            x=13+i*7
            cv.rectangle(raw,(x,17),(x+60,83),(218,55,102),-1)
            cv.circle(raw,(x+25,42),15,(234,190,60),-1)
            self.cells.append(raw)
        self.path = f.pasta('midia')/'sheet.png'
        self.save()
        self.options=dict(imagem='midia/sheet.png',grade=(2,2),modelo=self.id,pares=[1,3],
                          exposicoes=[2,1,3,2],proteger=[2])

    def save(self):
        Image.fromarray(np.vstack((np.hstack(self.cells[:2]),np.hstack(self.cells[2:])))).save(self.path)

    def call(self, **kwargs):
        return sheets.interpolar_prancha(**(self.options | kwargs))

    def test_originals_network_and_clock(self):
        before=self.path.read_bytes()
        with patch.object(e.Rede,'quadro',side_effect=AssertionError('dry run')):
            info=self.call()
        self.assertNotIn('fonte',info)
        self.assertFalse((f.HOME/'gerados').exists())
        result=self.call(validar_apenas=False,revisao=info['revisao'])
        self.assertEqual(result['substituicoes'],[])
        self.assertEqual(result['inferencias'],2)
        self.assertEqual(result['quadros'],8)
        self.assertEqual([x['inicio'] for x in result['mapa']],[0,1,2,3,5,6])
        self.assertEqual([x['quadros'] for x in result['mapa']],[1,1,1,2,1,2])
        self.assertEqual(self.path.read_bytes(),before)
        path=f.recurso(result['fonte'])
        self.assertEqual(result['sha256'],hashlib.sha256(path.read_bytes()).hexdigest())
        with Image.open(path) as im:
            image=np.array(im)
        for row in result['mapa']:
            dest=sheets._tile(image,result['grade'],0,row['celula'])
            if 'original' in row:
                np.testing.assert_array_equal(dest,self.cells[row['original']-1])
            else:
                i=row['par']
                a,b=[cv.cvtColor(x,cv.COLOR_RGB2BGR) for x in self.cells[i-1:i+1]]
                flow,_=e.motion(a,b)
                expected=e.Rede(self.id).quadro(a,b,flow,row['fracao'])
                np.testing.assert_array_equal(dest,expected[:,:,::-1])
        shot=Plano.model_validate(result['plano'])
        out=planos2d.criar_sequencia([shot],fps=24)
        self.assertEqual(f.abrir(out['projeto'])[0].tempos()[1],[8])

    def test_refuses_protected_boundaries(self):
        for req in (dict(pares=[2]),dict(impactos=[2]),dict(impactos=[3]),dict(pares=[0]),
                    dict(pares=[1,1]),dict(pares=[4]),dict(pares=[]),dict(exposicoes=[1]*4),
                    dict(exposicoes=[3,2]),dict(margem=27),dict(modelo='b'*16)):
            with self.assertRaises(ValueError):
                self.call(**req)

    def test_pauses_cuts_flash_and_alpha(self):
        for tile in (self.cells[0],np.full_like(self.cells[0],235),cv.add(self.cells[0],(44,44,44,0))):
            self.cells[1]=tile
            self.save()
            with self.assertRaisesRegex(ValueError,'PAR|FLASH'):
                self.call()
        self.assertEqual(self.call(pares=[3])['inferencias'],1)
        with Image.open(self.path) as im:
            rgba=np.array(im.convert('RGBA'))
        rgba[0,0,3]=0
        Image.fromarray(rgba).save(self.path)
        with self.assertRaisesRegex(ValueError,'ALFA'):
            self.call(pares=[3])

    def test_model_or_source_changed(self):
        args=dict(validar_apenas=False,revisao=self.call()['revisao'])
        with self.assertRaisesRegex(ValueError,'REVISAO'):
            self.call(validar_apenas=False)
        self.cells[0][0,0,0]=1
        self.save()
        with self.assertRaisesRegex(ValueError,'REVISAO'):
            self.call(**args)
        args['revisao']=self.call()['revisao']
        self.meta['pesos'][-1][0]=.5
        self.model_path.write_text(json.dumps(self.meta))
        with self.assertRaisesRegex(ValueError,'REVISAO'):
            self.call(**args)
        self.assertFalse((f.HOME/'gerados').exists())

    def test_refuses_bad_network_output(self):
        info=self.call()
        with patch.object(e.Rede,'quadro',side_effect=lambda a,*args:a):
            with self.assertRaisesRegex(ValueError,'REPETICAO'):
                self.call(validar_apenas=False,revisao=info['revisao'])
        self.assertFalse((f.HOME/'gerados').exists())

    def test_profile_is_bound_and_measured(self):
        classical=self.call()
        ink=self.call(perfil='traco')
        self.assertNotEqual(ink['revisao'],classical['revisao'])
        with self.assertRaisesRegex(ValueError,'REVISAO'):
            self.call(perfil='traco',revisao=classical['revisao'],validar_apenas=False)
        result=self.call(perfil='traco',revisao=ink['revisao'],validar_apenas=False)
        self.assertEqual(result['passagens_rede'],4)
        self.assertEqual(result['mapa'],classical['mapa'])
        self.assertEqual(result['quadros'],8)
        report=e.diagnosticar_entremeios(['midia/sheet.png'],self.id,(2,2),perfil='traco')
        self.assertGreater(report['avaliacao']['quantidade'],0)
        self.assertIn('f1_contornos',report['qualidade_traco']['rede'])
        self.assertIn('alertas',report['trios'][0]['traco'])
        protected=e.diagnosticar_entremeios(['midia/sheet.png'],self.id,(2,2),proteger=[2],perfil='traco')
        self.assertFalse(protected['qualidade_traco'])

    def test_temporal_reversal(self):
        a,b=self.cells[:2]
        net=e.Rede(self.id)
        data,_=e.motion(a,b)
        A,B,g,ab,ba,qa,qb=data
        for t in (0.,.25,.5,.75,1.):
            direct=net.quadro(a,b,data,t,'traco')
            reverse=net.quadro(b,a,(B,A,g,ba,ab,qb,qa),1-t,'traco')
            np.testing.assert_array_equal(direct,reverse)
            if t in (0.,1.):
                np.testing.assert_array_equal(direct,a if t==0 else b)

    def test_memory_limit_and_grid(self):
        with self.assertRaisesRegex(ValueError,'TAMANHO'):
            sheets._layout(257,100,100)
        with self.assertRaisesRegex(ValueError,'TAMANHO'):
            sheets._layout(20,1280,900)
        self.assertEqual(sheets._layout(19,320,180),(4,5))

    def test_schema(self):
        from mcp.server.fastmcp import FastMCP
        mcp=FastMCP('test')
        mcp.tool()(sheets.interpolar_prancha)
        result=asyncio.run(mcp.call_tool('interpolar_prancha',dict(self.options,grade=[2,2])))
        meta=result[1] if isinstance(result,tuple) else json.loads(result[0].text)
        self.assertEqual(meta['motor'],'treinado')


if __name__=='__main__':
    unittest.main()
