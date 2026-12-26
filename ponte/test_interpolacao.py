"""Image-level flash, occlusion, release decisions and isolated evaluation."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import cv2 as cv

here=Path(__file__).resolve().parent
sys.path[:0]=[str(here/'.deps'),str(here),str(here.parent)]
tmp=tempfile.TemporaryDirectory(prefix='crossing-splits-')
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import servidor
import filme as f
import entremeios as e


def fixture(seed=0):
    rng=np.random.default_rng(seed)
    a=np.full((180,312,3),50,np.uint8)
    for _ in range(55):
        x=int(rng.integers(0,300))
        y=int(rng.integers(0,180))
        color=rng.integers(35,195,size=(3,)).tolist()
        cv.circle(a,(x,y),int(rng.integers(4,26)),color,-1)
    return a


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cv.setNumThreads(1)
        cls.start=fixture()
        cls.end=np.roll(cls.start,3,axis=1)
        cls.zero=[np.zeros(shape,'f') for shape in e.SHAPES]
        cls.net=e.Rede.from_weights(cls.zero)
        sheet=np.hstack([np.roll(cls.start,i,axis=1) for i in range(4)])
        (f.pasta('midia')/'poses.png').write_bytes(cv.imencode('.png',sheet)[1].tobytes())

    def test_exposure(self):
        flash=cv.add(self.end,65)
        info={}
        data,state=e.motion(self.start,flash,info)
        self.assertEqual(state,'fluxo')
        self.assertTrue(info['contraste_local'])
        self.assertGreater(info['cobertura'],.5)
        mid=self.net.quadro(self.start,flash,data,.5)
        self.assertLess(abs(mid.mean()-(flash.mean()+self.start.mean())/2),8)

    def test_protect(self):
        for cut in (255-self.start,np.full_like(self.end,255),fixture(55)):
            self.assertIsNone(e.motion(self.start,cut)[0])
        blank=np.full_like(self.end,30)
        self.assertIsNone(e.motion(blank,blank+15)[0])

    def test_interrupted(self):
        occluded=self.end.copy()
        occluded[:,129:229]=230
        motion,state=e.motion(self.start,occluded)
        self.assertEqual(state,'fluxo')
        frame=self.net.quadro(self.start,occluded,motion,.5)
        self.assertEqual(frame.shape,self.start.shape)
        self.assertTrue(np.array_equal(self.net.quadro(self.start,occluded,motion,1),occluded))

    def test_temporal_separation(self):
        self.assertEqual(e._training_boundaries(100),(70,80))
        self.assertEqual(e._training_boundaries(25),(20,20))
        metrics=[dict(sobrepostos=0,selecao=0,teste=0) for i in range(2)]
        selection,test=e._independent({1,2},[(0,(2,3),None,None),(0,(4,5),None,None)],
                                      [(1,(4,7),None,None),(1,(1,6),None,None),(1,(9,10),None,None)],metrics)
        self.assertEqual((len(selection),len(test)),(1,1))
        self.assertEqual(metrics[0]['sobrepostos'],1)
        self.assertEqual(metrics[1]['sobrepostos'],2)

    def test_selection(self):
        rows=np.ones((30,51),'f')
        with patch.object(e,'evaluate',side_effect=[dict(mae_rede=3.),dict(mae_rede=2.),dict(mae_rede=5.)]):
            selected,epoch=e._fit(rows,3,lambda *_:None,lambda:False,rows)
        reference,_=e._fit(rows,2,lambda *_:None,lambda:False)
        self.assertEqual(epoch,2)
        for x,y in zip(selected,reference):np.testing.assert_array_equal(x,y)

    def test_diagnostics(self):
        path=['midia/poses.png']
        eligible=e.diagnosticar_entremeios(path,grade=(4,1))
        self.assertEqual(eligible['contagem']['fluxo'],3)
        self.assertEqual(eligible['avaliacao']['quantidade'],0)
        previous=set(f.pasta('entremeios').iterdir())
        with patch.object(e,'Rede',return_value=self.net):
            metrics=e.diagnosticar_entremeios(path,'b'*16,(4,1))
            protected=e.diagnosticar_entremeios(path,'b'*16,(4,1),proteger=[2])
        self.assertEqual(metrics['avaliacao']['quantidade'],2)
        self.assertIn('mae_repetir',metrics['avaliacao'])
        self.assertEqual(protected['avaliacao']['quantidade'],0)
        self.assertEqual(protected['contagem']['protegido'],1)
        self.assertEqual(previous,set(f.pasta('entremeios').iterdir()))

    def test_sheets(self):
        names=[]
        for j in range(3):
            x=fixture(j)[:96,:128]
            sheet=np.vstack([np.hstack([np.roll(x,k,axis=1)
                                       for k in range(i,i+4)]) for i in range(0,16,4)])
            names.append(f'midia/test{j}.png')
            (f.HOME/names[-1]).write_bytes(cv.imencode('.png',sheet)[1].tobytes())
        settings=dict(imagens=names,grade=(4,4),proteger=[[4,8,12]]*3,epocas=2)
        with self.assertRaisesRegex(ValueError,'DIREITOS'):e.treinar_pranchas(**settings)
        with self.assertRaisesRegex(ValueError,'ORDEM'):e.treinar_pranchas(**settings,autorizado=True)
        settings.update(autorizado=True,sequenciais=True)
        check=e.treinar_pranchas(**settings)
        self.assertEqual(check['trios_possiveis'],[8]*3)
        self.assertEqual(check['papeis'],['treino','selecao','teste'])
        with patch.object(e.tarefas,'iniciar',side_effect=lambda _,cfg:cfg):
            op=e.treinar_pranchas(**settings,validar_apenas=False)
        model=e.executar(op,lambda *_:None,lambda:False)
        self.assertEqual(model['origem'],'pranchas')
        self.assertTrue(model['selecao_independente'])
        self.assertEqual(model['quadros_ocultos']['quantidade'],8)
        old=f.registro(model['modelo'],'entremeios').read_bytes()
        second=e.executar(dict(op,comparar_com=model['modelo']),lambda *_:None,lambda:False)
        self.assertEqual(second['recomendacao'],'manter_anterior')
        self.assertNotEqual(model['modelo'],second['modelo'])
        self.assertEqual(f.registro(model['modelo'],'entremeios').read_bytes(),old)
        (f.HOME/names[0]).write_bytes((f.HOME/names[1]).read_bytes())
        with self.assertRaisesRegex(ValueError,'ALTERADO'):
            e.executar(op,lambda *_:None,lambda:False)
        with self.assertRaisesRegex(ValueError,'GRUPO'):
            e.treinar_pranchas(**settings)

    def test_guard(self):
        with self.assertRaisesRegex(ValueError,'PROTECAO'):
            e.diagnosticar_entremeios(['midia/poses.png'],grade=(4,1),proteger=[4])
        with self.assertRaisesRegex(ValueError,'GRADE'):
            e.diagnosticar_entremeios(['midia/poses.png'],grade=(1,1))
        with self.assertRaisesRegex(ValueError,'GRADE'):
            e.diagnosticar_entremeios(['midia/poses.png'],grade=(4,4),margem=5)


if __name__=='__main__':
    try:unittest.main()
    finally:tmp.cleanup()
