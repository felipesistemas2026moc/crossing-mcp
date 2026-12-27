"""Synthetic RGBA/RGB sheet tests, isolated from all user libraries."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]

import numpy as np
from PIL import Image
import atlas
import filme as f
import reparo_arte as art


class CelRepair(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='crossing-repair-')
        self.addCleanup(temp.cleanup)
        override = patch.object(f, 'HOME', Path(temp.name).resolve())
        override.start()
        self.addCleanup(override.stop)
        self.path = f.pasta('midia')
        self.full = np.full((48, 96, 3), [35, 110, 185], 'uint8')
        self.full[:, :48] = [124, 63, 28]
        self.actor = np.zeros((48, 48, 4), 'uint8')
        self.actor[:, :, :3] = [255, 0, 255]
        self.actor[3:45, 14:34] = [12, 120, 234, 255]
        self.actor[3, 14:34, 3] = 110
        self.sheet = np.hstack((self.actor, self.actor))
        self.red = self.actor.copy()
        self.red[3:45, 14:34, :3] = [255, 22, 13]
        for name, array in [('actor', self.actor), ('red', self.red), ('sheet', self.sheet),
                            ('full', self.full), ('rgb', self.full[:, :48])]:
            self.save(name, array)

    def save(self, name, pixels):
        Image.fromarray(pixels).save(self.path/(name+'.png'))

    def apply(self, **kwargs):
        preview = art.reparar_prancha(**kwargs)
        self.assertNotIn('fonte', preview)
        return art.reparar_prancha(**kwargs, validar_apenas=False, revisao=preview['revisao'])

    def test_exact_rgba_and_hash(self):
        source = self.path/'sheet.png'
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        result = self.apply(imagem='midia/sheet.png', grade=[2, 1], sha256=digest,
                            trocas=[{'celula': 2, 'imagem': 'midia/red.png'}])
        path = f.recurso(result['fonte'])
        self.assertEqual(path.parent, f.pasta('gerados'))
        self.assertEqual(result['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(digest, hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertEqual(result['alteradas'], [2])
        np.testing.assert_array_equal(atlas._source(path), np.hstack((self.actor, self.red)))

    def test_composition(self):
        import planos2d
        from roteiro2d import Plano
        self.save('green', np.full((48,48,3), [11,240,22], 'uint8'))
        result = self.apply(imagem='midia/full.png', grade=(2, 1),
                            trocas=[{'celula':1,'imagem':'midia/green.png'}])
        layer = dict(**result['camada'], nome='base', papel='plano',
                     poses=[dict(segundo=0, altura=1), dict(segundo=.5, altura=1, celula=2)])
        shot = Plano(tipo='anime', duracao=1, camadas=[layer])
        planos2d.verificar(shot)
        stage = planos2d.Palco(shot, 120, 120)
        self.assertGreater(stage.quadro(0)[60, 60, 1], 210)
        self.assertGreater(stage.quadro(.8)[60, 60, 2], 173)

    def test_odd_width_internal_margins(self):
        src = np.full((52, 157, 3), [2, 45, 107], 'uint8')
        self.save('odd', src)
        result = self.apply(imagem='midia/odd.png', grade=(3, 1), margem=2,
                            trocas=[dict(celula=3, imagem='midia/full.png', grade=[2,1], origem=2)])
        self.assertTrue(result['requer_atlas'])
        self.assertNotIn('camada',result)
        src[2:50,107:155] = self.full[:,48:]
        np.testing.assert_array_equal(atlas._source(f.recurso(result['fonte']))[:, :, :3],src)

    def test_swap_in_same_sheet_reads_original(self):
        swap=[dict(celula=1,imagem='midia/full.png',grade=(2,1),origem=2),
              dict(celula=2,imagem='midia/full.png',grade=(2,1),origem=1)]
        result = self.apply(imagem='midia/full.png', grade=(2,1), trocas=swap)
        np.testing.assert_array_equal(atlas._source(f.recurso(result['fonte']))[:,:,:3], self.full[:,::-1])

    def test_hold_or_duplicate(self):
        data = art.inspecionar_continuidade_arte('midia/sheet.png', (2,1))
        self.assertEqual(data['revisar'], [2])
        self.assertEqual(data['celulas'][1]['miniatura_igual_a'], 1)

    def test_scale_and_palette(self):
        self.save('short', np.vstack((self.red[:20],self.red[-1:].repeat(28,0))))
        data = art.inspecionar_continuidade_arte('midia/short.png',(1,1),'midia/actor.png')
        self.assertTrue({'paleta','escala_ou_pose'} <= set(data['celulas'][0]['alertas']))

    def test_tracking_region(self):
        sheet = np.full((48,96,3),42,'uint8')
        sheet[10:30,4:24]=[240,15,20]
        sheet[14:34,58:78]=[10,15,240]
        self.save('costume',sheet)
        data = art.inspecionar_continuidade_arte('midia/costume.png',(2,1),
                regioes=[dict(celula=1,recorte=[4/48,10/48,24/48,30/48]),
                         dict(celula=2,recorte=[10/48,14/48,30/48,34/48])])
        self.assertEqual(data['revisar'],[2])
        self.assertIn('paleta',data['celulas'][1]['alertas'])
        with self.assertRaisesRegex(ValueError,'RECORTE'):
            art.inspecionar_continuidade_arte('midia/costume.png',(2,1),recorte_referencia=(.8,0,.4,1))

    def test_snapshot_and_validation(self):
        req = dict(imagem='midia/sheet.png',grade=(2,1),trocas=[dict(celula=1,imagem='midia/red.png')])
        preview = art.reparar_prancha(**req)
        self.assertFalse((f.HOME/'gerados').exists())
        with self.assertRaisesRegex(ValueError,'REVISAO'):
            art.reparar_prancha(**req,validar_apenas=False)
        self.save('red',self.actor)
        with self.assertRaisesRegex(ValueError,'ALTERADA'):
            art.reparar_prancha(**req,validar_apenas=False,revisao=preview['revisao'])
        with self.assertRaisesRegex(ValueError,'ALTERADA'):
            art.reparar_prancha(**req,sha256='a'*64)
        self.assertFalse((f.HOME/'gerados').exists())

    def test_invalid_rejects_entire_batch(self):
        for source, swap in [('sheet','rgb'),('full','red')]:
            with self.assertRaisesRegex(ValueError,'ALFA'):
                art.reparar_prancha('midia/'+source+'.png',(2,1),[dict(celula=1,imagem='midia/'+swap+'.png')])
        good=dict(celula=1,imagem='midia/red.png')
        for bad in [good,dict(good,celula=3),dict(good,celula=2,origem=6),
                    dict(good,celula=2,margem=18),dict(good,celula=2,imagem='midia/../red.png'),
                    dict(good,celula=2,imagem='@1'),dict(good,celula=2,imagem='midia/full.png',ajustar=True)]:
            with self.assertRaises(ValueError):
                art.reparar_prancha('midia/sheet.png',(2,1),[good,bad])
        self.assertFalse((f.HOME/'gerados').exists())

    def test_opt_in_resize(self):
        self.save('big', self.red.repeat(2,0).repeat(2,1))
        req = dict(imagem='midia/sheet.png',grade=(2,1),trocas=[dict(celula=1,imagem='midia/big.png')])
        with self.assertRaisesRegex(ValueError,'TAMANHO'):
            art.reparar_prancha(**req)
        req['trocas'][0]['ajustar']=True
        result=self.apply(**req)
        pixels=atlas._source(f.recurso(result['fonte']))
        np.testing.assert_array_equal(pixels[:,48:],self.actor)
        self.assertGreater(pixels[20,23,0],240)
        self.assertEqual(pixels[10,1,3],0)

    def test_mcp(self):
        from mcp.server.fastmcp import FastMCP
        mcp=FastMCP('sheets')
        mcp.tool()(art.reparar_prancha)
        mcp.tool()(art.inspecionar_continuidade_arte)
        async def call(name, args):
            result=await mcp.call_tool(name,args)
            return result[1] if isinstance(result,tuple) else json.loads(result[0].text)
        async def run():
            req=dict(imagem='midia/full.png',grade=[2,1],trocas=[{'celula':2,'imagem':'midia/rgb.png'}])
            preview=await call('reparar_prancha',req)
            saved=await call('reparar_prancha',dict(req,validar_apenas=False,revisao=preview['revisao']))
            report=await call('inspecionar_continuidade_arte',dict(imagem=saved['fonte'],grade=[2,1]))
            self.assertEqual(report['sha256'],saved['sha256'])
            self.assertEqual(report['revisar'],[2])
        asyncio.run(run())


if __name__=='__main__':
    unittest.main()
