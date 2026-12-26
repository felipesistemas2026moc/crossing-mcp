"""Character identity, weapon attachments, timing, projection and Blender handoff."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import elenco3d as cast
import exportar3d
import figurino3d as rig
import luta3d
import objetiva3d


def _scene(effect='raio',origin='wrist_r',**kwargs):
    spec=cast.Tecnica(nome='Arco',efeito=effect,origem=origin,**kwargs)
    return [cast.Perfil(nome='Iara',arma='espada',tecnicas=[spec],cabelo='coque',acessorio='brincos',
                        paleta={'tecido':'#29bfa1','iris':'#9393ad'},traje='manto',estilo='ofensivo'),
            cast.Perfil(nome='Davi',traje='armadura',porte=1.17,cabelo='longo',temperamento='feroz')]


def _cast(**kwargs):
    return dict(dict(ator=0,segundo=.1,tecnica='Arco'),**kwargs)


def _cam(scale=1,angle=.31):
    return objetiva3d.Camera(320*scale,180*scale,np.array([0.,1.,0.]),4.,angle,.1,0,37)


class TestCast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=luta3d.criar(24)

    def test_identity_roundtrip_and_explicit_curves(self):
        profiles=_scene()
        show=cast.Espetaculo(self.data,[json.loads(p.model_dump_json()) for p in profiles],[_cast()])
        self.assertEqual(show.perfis,profiles)
        self.assertEqual(show.energia,[80,100])
        self.assertEqual(show.cues[0]['som'],'trovao')
        self.assertAlmostEqual(show.cues[0]['impacto'],show.eventos[0]['segundo'])
        self.assertEqual(show.eventos[0]['membro'],'wrist_r')
        neutral=rig.expression(.01,1,[],[],profiles[0])
        angry=rig.expression(.01,1,[],[],profiles[1])
        self.assertLess(neutral['sobrancelhas'],angry['sobrancelhas'])
        override=rig.expression(.01,1,[],[dict(ator=1,segundo=0.,sobrancelhas=.05)],profiles[1])
        self.assertEqual(override['sobrancelhas'],.05)
        self.assertEqual(cast.Espetaculo(self.data).perfis,[None,None])
        self.assertEqual(cast.Espetaculo(self.data,None,[_cast(tecnica='eclipse')]).cues[0]['alvo'],1)

    def test_invalid_profiles(self):
        for opts in [dict(nome=' '),dict(nome='X',paleta={'base':'not-a-color'}),
                     dict(nome='X',porte=np.nan),dict(nome='X',cabelo='unknown'),
                     dict(nome='X',tecnicas=[dict(nome='X',efeito='corte',origem='arma')]),
                     dict(nome='X',tecnicas=[dict(nome=x,efeito='raio') for x in ['Luz','LUZ']])]:
            with self.subTest(opts=opts),self.assertRaises(ValueError):
                cast.Perfil(**opts)

    def test_charge_restrictions(self):
        with self.assertRaisesRegex(ValueError,'perfil'):
            cast.Espetaculo(self.data,_scene()[:1])
        for opts,timeline,message in [
                ({},[_cast(alvo=0)],'escudo'),
                ({},[_cast(ator=1)],'possui'),
                ({},[_cast(segundo=5.9)],'duração'),
                ({'custo':74},[_cast(intensidade=1.5)],'Energia'),
                ({'alcance':.02},[_cast()],'alcance'),
                ({'recarga':1.},[_cast(),_cast(segundo=1.)],'recarga'),
                ({'recarga':0.},[_cast(),_cast(segundo=.5)],'simultâneas')]:
            with self.subTest(message=message),self.assertRaisesRegex(ValueError,message):
                cast.Espetaculo(self.data,_scene(**opts),timeline)
        timeline=[_cast(segundo=1.1),_cast()]
        prepared=cast.Espetaculo(self.data,_scene(),timeline)
        self.assertEqual([q['segundo'] for q in prepared.cues],[.1,1.1])
        self.assertEqual(prepared.energia,[60,100])

    def test_solo_shield(self):
        data=dict(self.data,quadros=[x[:1] for x in self.data['quadros']],eventos=[])
        with self.assertRaises(ValueError):
            cast.Espetaculo(data,_scene()[:1],[_cast()])
        shield=cast.Espetaculo(data,_scene('escudo')[:1],[_cast()])
        self.assertEqual(shield.cues[0]['alvo'],0)
        self.assertFalse(shield.eventos[0]['contato'])

    def test_frozen_target_and_recovery(self):
        show=cast.Espetaculo(self.data,_scene('ilusao','olho',reacao='imobilizar'),[_cast()])
        hit=show.cues[0]['impacto']
        def snapshot(time):
            return show.pose(cast._frame(self.data,time),time)[1]
        for k,v in snapshot(hit+.05).items():
            np.testing.assert_allclose(v,snapshot(hit+.16)[k])
        original=cast.Espetaculo(self.data,_scene())
        np.testing.assert_allclose(snapshot(1.)['nose'],original.pose(cast._frame(self.data,1.),1.)[1]['nose'])

    def test_recoil_respects_limb_lengths(self):
        show=cast.Espetaculo(self.data,_scene(),[_cast()])
        before=cast._frame(self.data,.56)
        after=show.pose(before,.56)
        self.assertGreater(np.linalg.norm(before[1]['head']-after[1]['head']),.01)
        for actor,pose in zip(before,after):
            for joint in ['ankle_l','toe_l','ankle_r','toe_r','pelvis']:
                np.testing.assert_array_equal(actor[joint],pose[joint])
            for a,b in [('wrist_r','elbow_r'),('shoulder_l','chest'),('pelvis','chest')]:
                self.assertAlmostEqual(np.linalg.norm(actor[a]-actor[b]),np.linalg.norm(pose[a]-pose[b]))

    def test_fixed_topology_and_anchor(self):
        for weapon,accessory in [('bastao','viseira'),('adagas','brincos'),('espada','mascara')]:
            profile=cast.Perfil(nome='Eva',arma=weapon,acessorio=accessory,paleta={'base':'#703f8b'})
            actor=rig.Actor(0,profile.model_dump())
            for i in range(2):
                p=cast._frame(self.data,i/24)[0]
                v,f,c=actor.mesh(p,i/24,1/24,[],[])
                self.assertTrue(np.isfinite(v).all())
                self.assertIn(0x703f8b,c)
                self.assertLess(np.min(np.linalg.norm(v-cast._origin(p,'arma',profile),axis=1)),.031)
                if not i:
                    base=f,c
                else:
                    np.testing.assert_array_equal(base[0],f)
                    np.testing.assert_array_equal(base[1],c)

    def test_projected_effects_are_deterministic(self):
        previews=[]
        for kind,anchor in zip(cast.SOM,['wrist_r','wrist_l','ankle_r','ankle_l','olho','arma','chest']):
            show=cast.Espetaculo(self.data,_scene(kind,anchor),[_cast()])
            def frame(t,cam):
                actors=show.pose(cast._frame(self.data,t),t)
                return show.pintar(np.zeros((180,320,3),np.uint8),cam,t,actors)
            time=show.cues[0]['impacto']+.02
            image=frame(time,_cam())
            self.assertGreater(np.count_nonzero(image),25)
            self.assertEqual(np.count_nonzero(frame(.01,_cam())),0)
            self.assertEqual(np.count_nonzero(frame(.95,_cam())),0)
            np.testing.assert_array_equal(frame(time,_cam()),image)
            np.testing.assert_array_equal(frame(time,_cam(2)),image)
            self.assertFalse(np.array_equal(frame(time,_cam(angle=-.53)),image))
            previews.append(image.tobytes())
        self.assertEqual(len(set(previews)),7)

    def test_light_uses_metric_depth_and_supersampled_camera(self):
        cam=_cam(2)
        rgb=np.full((180,320,3),35,np.uint8)
        depth=np.zeros((180,320),np.float32)
        depth[89:92,158:163]=.25
        depth[90,161]=.125
        p=cam.eye+cam.basis[2]*4
        cast.iluminar_superficie(rgb,cam,depth,p,'#189fff',.8)
        self.assertGreater(rgb[90,160,2],rgb[90,160,0])
        self.assertTrue(np.all(rgb[90,161]==35))
        self.assertTrue(np.all(rgb[depth==0]==35))

    def test_occlusion_precedes_bloom(self):
        depth=np.zeros((360,640),np.float32)
        for kind in cast.SOM:
            show=cast.Espetaculo(self.data,_scene(kind),[_cast()])
            t=show.cues[0]['impacto']+.02
            actors=show.pose(cast._frame(self.data,t),t)
            def paint():
                return show.pintar(np.zeros((180,320,3),np.uint8),_cam(2),t,actors,profundidade=depth)
            depth[:]=0
            clear=paint()
            self.assertGreater(np.sum(clear),0)
            depth[:,:320]=1
            partial=paint()
            self.assertLessEqual(np.sum(partial),np.sum(clear))
            depth[:]=1
            self.assertEqual(np.sum(paint()),0)

    def test_blender_handoff(self):
        data=dict(self.data,quadros=self.data['quadros'][:6],eventos=[
            dict(segundo=.1,ator=0,contato=True,ponto=['x',3,1])])
        op=dict(elenco=_scene('corte','arma',duracao=.2),tecnicas=[_cast(segundo=.01)],
                semente=52,motor_blender='cycles',ambiente='floresta',
                camera=[dict(segundo=0.,distancia=4.,alvo='dupla',azimute=0.,elevacao=4.,
                             giro=0.,lente=42.,corte=False)])
        with tempfile.TemporaryDirectory(prefix='Crossing-elenco-') as d:
            doc=exportar3d._preparar(data,[],1.,Path(d),lambda *a:None,lambda:False,op)
            self.assertEqual(len(doc['camera_frames']),6)
            self.assertEqual(doc['camera_frames'][0]['lente'],42.)
            self.assertEqual(doc['motor_blender'],'cycles')
            self.assertEqual(doc['semente'],52)
            self.assertEqual(len(doc['impactos']),1)
            self.assertEqual(doc['tecnicas'][0]['efeito'],'corte')
            poses=json.loads((Path(d)/'poses.jsonl').read_text().splitlines()[0])
            self.assertNotEqual(poses[0]['pose']['head'],data['quadros'][0][0]['head'])


if __name__=='__main__':
    unittest.main(verbosity=2)
