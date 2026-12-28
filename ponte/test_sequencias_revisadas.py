"""Exercise the director with synthetic cels and no installed private media."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

here=Path(__file__).resolve().parent
sys.path[:0]=[str(here/'.deps'),str(here),str(here.parent)]
import sequencias_revisadas as seq


class Reviewed(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name).resolve()
        self.sheets={i*16:dict(atlas=i*16,sha256=i*64,original_sha256='0'*64,grade=[4,1],
                              categoria='plano',celulas=4,fonte='gerados/fixture.png') for i in 'ab'}
        mock=patch.object(seq.atlas,'consultar_atlas',side_effect=lambda atlas:self.sheets[atlas])
        mock.start()
        self.addCleanup(mock.stop)
        picks=[1,2,3,3]
        layer=dict(nome='A',grade=[4,1],imagem='gerados/fixture.png',sha256='b'*64,papel='plano',
                   poses=[dict(celula=k,segundo=t/24) for t,k in enumerate(picks)])
        d=dict(ator='A',acao='parry',fase='defesa',close=True,enquadramento='perfil',quadro_impacto=2,efeito='fagulhas')
        self.scene=dict(elenco=['A','B'],cenario='river')
        cues=[dict(tipo='impacto',segundo=2/24,x=.5)]
        scene=dict(self.scene,planos=[dict(duracao=4/24,camadas=[layer],efeitos=[])],
                   direcao=[d],evento_fps=24,eventos=cues)
        marks=[dict(quadro=k,base=1 if k<2 else 2,metodo=m)
               for k,m in enumerate(['desenho','rife','desenho','protegido'])]
        marks[1].update(fracao=.5,destino=2)
        self.row=dict(acao='parry',atlas='b'*16,origem='a'*16,sha256='b'*64,quadros=4,
                      celulas=picks,marcas=marks,ids=[1,2],objetivo='hold at contact',
                      lente=[[0,50,50,105],[2,52,47,116],[3,50,50,108]])
        self.report=dict(opcoes=dict(prompt='A vs B',segundos=4/24,formato='16:9'),
                         decupagem=scene,resultado=dict(sha256='c'*64),plano=[self.row])
        self.doc=seq.compilar(self.report)
        self.path=self.home/'direcao'/'sequencias-v1'/(self.doc['dados']['chave']+'.json')
        self.path.parent.mkdir(parents=True)
        self.args=('a  vs B',4/24,'16:9','livre',71)

    def save(self,valid=True):
        self.path.write_text(json.dumps(dict(self.doc,validado=valid)),encoding='utf8')

    def test_binding(self):
        self.save(False)
        self.assertIs(seq.aplicar(self.scene,self.home,*self.args),self.scene)
        self.save()
        for edit in [dict(elenco=['B','A']),dict(cenario='plain')]:
            other=dict(self.scene,**edit)
            self.assertIs(seq.aplicar(other,self.home,*self.args),other)
        for j,value in enumerate(['A vs C',10,'9:16','other']):
            args=list(self.args)
            args[j]=value
            self.assertIs(seq.aplicar(self.scene,self.home,*args),self.scene)

    def test_contact_and_provenance(self):
        self.save()
        result=seq.aplicar(self.scene,self.home,*self.args)
        p=result['planos'][0]
        self.assertEqual([e['celula'] for e in p['camadas'][0]['poses']],[1,2,3,3])
        self.assertEqual(p['camera'][2]['segundo'],result['eventos'][0]['segundo'])
        self.assertEqual(p['camera'][2]['zoom'],1.16)
        self.assertEqual(result['direcao'][0]['correcao']['contagem'],dict(desenho=2,rife=1,protegido=1))
        self.assertEqual(p['semente'],71)
        self.assertEqual(result['direcao'][0]['efeito'],'fagulhas')
        self.assertNotIn('planos',self.scene)

    def test_changed_sheet(self):
        self.save()
        for ref in self.sheets.values():
            with patch.dict(ref,grade=[2,2]),self.assertRaises(ValueError):
                seq.aplicar(self.scene,self.home,*self.args)

    def test_changed_recipe(self):
        self.doc['dados']['planos'][0]['celulas'][-1]=4
        self.save()
        with self.assertRaises(ValueError):
            seq.aplicar(self.scene,self.home,*self.args)

    def test_reject_bad_halfway_or_unprotected_cell(self):
        self.row['marcas'][1]['fracao']=1
        with self.assertRaises(ValueError):
            seq.compilar(self.report)
        self.row['marcas'][1]['fracao']=.5
        self.row['celulas'][3]=4
        self.report['decupagem']['planos'][0]['camadas'][0]['poses'][3]['celula']=4
        with self.assertRaises(ValueError):
            seq.compilar(self.report)


if __name__=='__main__':
    unittest.main()
