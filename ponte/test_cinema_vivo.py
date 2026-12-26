"""End-to-end tests for character cards, shots, effects, sound and optional workers."""
import asyncio
import os
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import captura3d, diretor3d, elenco3d, encenacao3d as studio, filme as f, midia, servidor
import paisagem_sonora3d as sons
import rede_planos, rife3d, test_redesenho


class Cinema(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for mod in (f,midia):
            ctx=patch.object(mod,'HOME',Path(folder.name).resolve())
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_schema(self):
        tools={i.name:i.inputSchema for i in asyncio.run(servidor.mcp.list_tools())}
        for k in ('salvar_elenco_3d','combinar_movimentos_3d','planejar_camera_3d'):self.assertIn(k,tools)
        self.assertIn('floresta',tools['filmar_3d']['properties']['ambiente']['enum'])
        self.assertIn('rife',tools['finalizar_movimento']['properties']['motor']['enum'])
        self.assertIn('distribuir',tools['redesenhar_video']['properties'])

    def test_contact_coverage(self):
        src=studio.coreografar_3d(fps=30)['fonte']
        plan=studio.planejar_camera_3d(src,'combate')
        self.assertEqual(plan['planos'][0]['plano'],'rasante')
        self.assertEqual(plan['planos'][1]['plano'],'contato')
        self.assertEqual(plan['planos'][2]['plano'],'consequencia')
        hit=next(e for e in captura3d.importar(src)['eventos'] if e['contato'] and e['segundo']>=.45)
        self.assertLess(plan['cortes'][0],hit['segundo'])
        self.assertGreater(plan['cortes'][1],hit['segundo'])
        self.assertTrue(np.allclose(plan['camera'][2]['centro'],hit['ponto']))
        self.assertTrue(all(k['lente']>=10 for k in plan['camera']))

    def test_replay(self):
        src=studio.coreografar_3d(fps=12,sequencia='contragolpe')['fonte']
        data=captura3d.importar(src)
        cine=studio.planejar_camera_3d(src)
        self.assertGreaterEqual(len(cine['cortes']),4)
        self.assertEqual(cine,studio.planejar_camera_3d(src))
        self.assertEqual(studio.planejar_camera_3d(src,'orbita')['cortes'],[])
        self.assertEqual(len(studio.combinar_movimentos_3d([src,src])['avaliacao']['atores']),2)
        self.assertRaises(ValueError,studio.filmar_3d,src,direcao='cinema',camera=cine['camera'])
        self.assertRaises(ValueError,studio.filmar_3d,src,ficha='../actor.json')
        def synth(a,b):return sons.sintetizar(data,[],1.,42,True,a,b,lambda:False)
        full=synth(0,72)
        self.assertTrue(np.array_equal(full[8000:32000],synth(2,8)))
        self.assertTrue(full.any())
        self.assertFalse(np.array_equal(full[:,0],full[:,1]))

    def test_cast_sound_forest(self):
        src=studio.coreografar_3d(fps=12,sequencia='perseguicao')['fonte']
        profiles=[elenco3d.Perfil(nome='Vera',traje='armadura',arma='espada'),
                  elenco3d.Perfil(nome='Rio',cabelo='tranca',traje='manto')]
        sheet=studio.salvar_elenco_3d(profiles)['ficha']
        with patch.object(studio.tarefas,'iniciar',side_effect=lambda k,o:o):
            op=studio.filmar_3d(src,ambiente='floresta',resolucao='rascunho',direcao='cinema',som_ambiente=True,
                               ficha=sheet,tecnicas=[dict(ator=1,segundo=.1,tecnica='pulso')],inicio=3,fim=8)
        self.assertEqual(op['elenco'][1]['nome'],'Rio')
        result=studio.executar('filmagem3d',op,lambda *a:None,lambda:False)
        self.assertTrue(midia.sondar(f.recurso(result['fonte']))['audio'])
        self.assertEqual(result['tecnicas'][0]['efeito'],'raio')
        self.assertEqual(result['quadros'],5)
        self.assertEqual(result['quadros_visiveis'],[5,5])

    def test_rife_adapter(self):
        def tensor(s):return SimpleNamespace(shape=[1,3,'h','w'],type='tensor(float)',name=s)
        class Session:
            def get_inputs(self):return [tensor('a'),tensor('b'),SimpleNamespace(shape=[1],name='t',type='tensor(float)')]
            def get_outputs(self):return [tensor('out')]
            def run(self,_,d):
                assert d['a'].shape==(1,3,64,96)
                return [(1-d['t'])*d['a']+d['t']*d['b']]
        a=np.full((36,70,3),[240,64,0],np.uint8)
        out=rife3d.Modelo(Session()).quadro(a,a*0,.25)
        self.assertEqual(out.shape,a.shape)
        np.testing.assert_array_equal(out[10,10],[180,48,0])
        with patch.dict(os.environ,CROSSING_RIFE_ONNX='./untrusted.onnx'):
            self.assertFalse(rife3d.estado()['configurado'])

    def test_backend_contract(self):
        with patch.dict(os.environ,CROSSING_REDRAW_PORTS='1111,1111'):
            self.assertRaises(ValueError,rede_planos.portas)
        with patch.dict(os.environ,CROSSING_REDRAW_PORTS='8191,8192'):
            self.assertRaises(ValueError,rede_planos.cliente,8888)
            self.assertRaises(ValueError,rede_planos.dividir,dict(motor='comfyui',cortes=[]),10,12,'a')
            self.assertRaises(ValueError,rede_planos.dividir,dict(motor='estilo_onnx',cortes=[.25]),10,12,'a')

    def test_parallel_render(self):
        ctx=test_redesenho.Redesenho()
        ctx.setUp()
        self.addCleanup(ctx.doCleanups)
        test_redesenho.criar(ctx.origem)
        workers=[test_redesenho.Redesenho(),test_redesenho.Redesenho()]
        for worker in workers:
            worker.setUp()
            self.addCleanup(worker.doCleanups)
        # Isolated mocked ComfyUI nodes. Real video decoding, checkpoints and muxing.
        with patch.object(f,'HOME',ctx.raiz),patch.object(midia,'HOME',ctx.raiz),\
             patch.dict(os.environ,CROSSING_REDRAW_PORTS='8188,8190'),\
             patch.object(rede_planos,'cliente',side_effect=lambda port:workers[int(port==8190)].cliente()):
            out=ctx.render(distribuir=True)
            self.assertEqual([len(w.prompt) for w in workers],[2,4])
            self.assertEqual(out['quadros'],6)
            self.assertTrue(out['audio'])
            self.assertEqual(out['metodos']['manual'],1)
            self.assertEqual(len(out['gpu']['trabalhadores']),2)
            self.assertFalse(ctx.salvos())


if __name__=='__main__':unittest.main()
