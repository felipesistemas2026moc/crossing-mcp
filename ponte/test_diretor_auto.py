"""Offline acceptance scenarios. No customer footage or reference assets."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent)]
from PIL import Image, ImageDraw
import numpy as np
import diretor_auto as d
import filme as f
import planos2d

BRIEF = ('Gere uma luta de 15 segundos entre dois personagens na floresta, '
         'com combate corporal, poderes e uma reviravolta final.')


class Direcao(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='crossing-diretor-')
        self.addCleanup(tmp.cleanup)
        self.replace(f,'HOME',Path(tmp.name).resolve())
        self.atlas = {}
        self.rows = []
        for name,labels in [('Luz no bambuzal',['floresta']),('Floresta',['dia']),
                            ('Caverna',['cristais']),('Céu',['espaço'])]:
            bg = f'cenario{len(self.rows)}.png'
            Image.new('RGB',(160,100),'#28431e').save(f.pasta('midia')/bg)
            self.rows.append(dict(nome=name,etiquetas=labels,imagem='midia/'+bg))
        self.sheet('Lia','Chute em giro',(4,2))
        self.sheet('Rio Azul','Combinação',(4,3))
        self.sheet('Vento','Combate',(3,3))
        self.sheet('Noa','Guarda',(1,1))
        self.sheet('Noa','Saque aéreo',(1,1))
        self.sheet('Lua','Desvio',(1,1),['nao_revisado'])
        def consulta(atlas=None):
            return self.atlas[atlas] if atlas else dict(itens=list(self.atlas.values()))
        self.replace(d.atlas,'consultar_atlas',consulta)
        def acervo(**kw):
            assert kw['estado']=='aprovado' and kw['categoria']=='cenario'
            return dict(itens=self.rows)
        self.replace(d.curadoria,'buscar_acervo',acervo)

    def replace(self,obj,prop,value):
        stub = patch.object(obj,prop,value)
        stub.start()
        self.addCleanup(stub.stop)

    def sheet(self,name,action,shape,tags=None):
        k=len(self.atlas)
        nx, ny = shape
        img=Image.new('RGBA',(nx*50,ny*76))
        pen=ImageDraw.Draw(img)
        for i in range(nx*ny):
            x,y = 50*(i%nx),76*(i//nx)
            pen.rectangle((x+9,y+7,x+24,y+70),fill=(k*30+20,55,66))
            pen.rectangle((x+20,y+27,x+29+i,y+31+i//3),fill='#1a3840')
        file=f.pasta('midia')/f'ator{k}.png'
        img.save(file)
        self.atlas[str(k)] = dict(nome=name+' • '+action,etiquetas=tags or [],
            categoria='ator',distintas=nx*ny,atlas=str(k),grade=shape,fonte='midia/'+file.name,
            sha256=sha256(file.read_bytes()).hexdigest())

    def validate(self,r,fmt='horizontal'):
        plans=[d.Plano.model_validate(i) for i in r['planos']]
        rel=planos2d.criar_sequencia(plans,formato=fmt,validar_apenas=True)
        self.assertFalse(rel['substituicoes'])
        self.assertTrue(all(0<p.duracao<=7 for p in plans))
        self.assertEqual(len(plans),len(r['direcao']))
        for p,meta in zip(plans,r['direcao']):
            self.assertEqual(len(p.camadas),1 if meta['close'] else 2)
            self.assertTrue({a.nome for a in p.camadas}<=set(r['elenco']))
            self.assertEqual(p.ambiente_anime.fase,meta['inicio'])
            for c in p.contatos:
                self.assertEqual(c.inicio*24,meta['quadro_impacto'])
                t=meta['inicio']+c.inicio
                self.assertTrue(any(abs(e['segundo']-t)<1e-6 and e['tipo']=='impacto' for e in r['eventos']))
        return plans

    def test_tecnica_ancorada(self):
        self.sheet('Lia','Selos e poder',(2,2),['pico:4','mao:4:0.28:0.31'])
        layer=d._Sheet(self.atlas[str(len(self.atlas)-1)])
        self.assertEqual(d._sequence(layer,'tecnica',False,0)[4].index,4)
        plan=d.planejar('Lia vs Vento na floresta com raio',7,'16:9',42)
        hero=next(c for c in plan['planos'][-1]['camadas'] if c['nome']=='Lia')
        self.assertEqual(hero['poses'][4]['ancoras']['contato'],[.28,.31])
        self.atlas[str(len(self.atlas)-1)]['etiquetas']=['mao:4:nan:0']
        with self.assertRaisesRegex(ValueError,'MAO'):
            d._Sheet(self.atlas[str(len(self.atlas)-1)])

    def test_atribuicao_explicita(self):
        for p in ('Lia usa o Kamui. Vento usa Katon.', 'Vento casts fireball. Lia activates Kamui.'):
            result=d.planejar('Lia vs Vento na floresta. '+p,10,'16:9',42)
            seen={entry.get('efeito'):entry['ator'] for entry in result['direcao']}
            self.assertEqual((seen['vortice'],seen['cone_fogo']),('Lia','Vento'))
        with self.assertRaisesRegex(ValueError,'DIRECAO_TECNICA'):
            d.planejar('Lia vs Vento na floresta. Vento usa Katon. Lia usa Katon.',10,'16:9',42)

    def test_proprietario_da_tecnica(self):
        self.sheet('VFX','Light',(4,4),['tecnica:anel lunar','ator:Lia'])
        key=str(len(self.atlas)-1)
        self.atlas[key]['categoria']='efeito'
        with self.assertRaisesRegex(ValueError,'DIRECAO_TECNICA'):
            d.planejar('Vento vs Lia na floresta. Vento usa anel lunar.',7,'16:9',42)
        result=d.planejar('Vento vs Lia na floresta com anel lunar',7,'16:9',42)
        fx=result['planos'][-1]['camadas'][-1]
        self.assertEqual((fx['papel'],fx['pai'],fx['encaixe']),('efeito','Lia','contato'))
        self.assertEqual(len({p.get('celula',1) for p in fx['poses']}),16)
        with self.assertRaisesRegex(ValueError,'TECNICA'):
            d.planejar('Vento vs Noa na floresta com anel lunar',7,'16:9',42)

    def test_brief_15s(self):
        self.assertTrue(d.candidato(BRIEF))
        r=d.planejar(BRIEF,15,'horizontal',42)
        self.assertEqual(r,json.loads(json.dumps(r)))
        self.assertEqual(r,d.planejar(BRIEF,15,'16:9',42))
        plans=self.validate(r)
        self.assertEqual(sum(round(p.duracao*24) for p in plans),360)
        self.assertEqual(r['cenario'],'Floresta')
        self.assertEqual(r['direcao'][-1]['acao'],'virada')
        self.assertTrue(any(e.tipo=='raio' and e.seguir_destino for p in plans for e in p.efeitos))
        self.assertGreater(sum(bool(p.contatos) for p in plans),2)
        self.assertGreater(len({t['acao'] for t in r['direcao']}),5)
        self.assertTrue(all(0<=e['x']<=1 and 0<=e['segundo']<15 for e in r['eventos']))

    def test_avanco(self):
        prompt='Lia vs Vento na floresta, corrida e luta'
        with self.assertRaisesRegex(ValueError,'PASSADA'):
            d.planejar(prompt,7,'16:9',1)
        for name in ('Lia','Vento'):
            self.sheet(name,'Passada',(4,2))
        r=d.planejar(prompt,7,'16:9',1)
        self.assertEqual(r['direcao'][0]['acao'],'avanco')
        layers=r['planos'][0]['camadas']
        for layer in layers:
            self.assertEqual(len(set(k['celula'] for k in layer['poses'])),8)
            self.assertLess(abs(layer['poses'][-1]['centro'][0]-.5),abs(layer['poses'][0]['centro'][0]-.5))
        self.assertFalse(any(x['imagem']==y['imagem'] for x in layers
                             for p in r['planos'][1:] for y in p['camadas']))

    def test_authored_roles(self):
        for text,cast,stage in [
            ('Batalha de Lia contra Vento no bambuzal!', ['Lia','Vento'],'Luz no bambuzal'),
            ('Noa vs. Lia in the crystal cave', ['Noa','Lia'],'Caverna'),
            ('Duelo entre Vento e Noa na caverna de cristais',['Vento','Noa'],'Caverna'),
        ]:
            with self.subTest(text=text):
                self.assertTrue(d.candidato(text))
                dct=d.planejar(text,7,'9:16',69,perfil='melee')
                self.assertEqual(dct['elenco'],cast)
                self.assertEqual(dct['cenario'],stage)
                plans=self.validate(dct,'vertical')
                self.assertTrue(all(not q['efeito'] for q in dct['direcao']))
                self.assertEqual(sum(round(p.duracao*24) for p in plans),7*24)
                for p in plans:
                    shot=planos2d.Palco(p,144,256)
                    frame=shot.quadro(p.camadas[0].poses[4].segundo)
                    self.assertEqual(frame.shape,(256,144,3))

    def test_fast_and_square(self):
        p=d.planejar('Vento vs Lia na floresta',1,'quadrado',10)
        self.assertTrue(self.validate(p,'quadrado')[0].contatos)

    def test_long_sequence_does_not_replay_same_attack(self):
        result=d.planejar(BRIEF,30,'16:9',0)
        plans=self.validate(result)
        self.assertEqual(sum(round(p.duracao*24) for p in plans),720)
        self.assertFalse(any(p.repetir_acao for p in plans))

    def test_borrowed_motion_and_stale_source(self):
        original=d.planejar(BRIEF,15,'16:9',42)
        track=dict(registro='a'*16,estudo='b'*16,trecho=1,nome='Postura em guarda',
                   acao='apoio',etiquetas=['guarda'],atores=1,quadros=16,sha256='c'*64)
        def lookup(tipo,registro=None,**kw):
            return track if registro else dict(itens=[track])
        seq=np.ones((16,1,18,3))
        seq[3:9,0,4,0]=.57
        seq[8:11,0,1,1]=.18
        info=dict(atores=1,sha256=track['sha256'])
        self.replace(d.repertorio,'consultar_repertorio',lookup)
        self.replace(d.repertorio,'_trecho',lambda *_:(info,seq,[dict(intervalos_articulados=4)]))
        result=d.planejar(BRIEF,15,'16:9',42)
        self.validate(result)
        self.assertEqual(result['direcao'][0]['movimento'],track['registro'])
        self.assertNotEqual(result['planos'][0],original['planos'][0])
        self.assertEqual(result['planos'][1:],original['planos'][1:])
        info['sha256']='d'*64
        with self.assertRaisesRegex(ValueError,'DIRECAO_GUIA'):
            d.planejar(BRIEF,15,'16:9',42)

    def test_no_substitution(self):
        for text,why in [('Lia contra Lua','ELENCO'),('Lia vs. Ninja','ELENCO'),
                         ('Lia vs Vento na praia','CENARIO'), ('Lia vs Vento na caverna de neve','CENARIO'),
                         ('Lia contra Vento em Kyoto','CENARIO'),('Lia contra Vento com espada','ATLAS'),
                         ('Duelo entre Vento e Lia com expansão de domínio','TECNICA')]:
            with self.subTest(text=text),self.assertRaisesRegex(ValueError,'DIRECAO_'+why):
                d.planejar(text,5,'1:1',7)

    def test_legacy(self):
        for text in ('Hana vs Alba','Hana vs Vesper','luta','A forest landscape','luta | luta',
                     'Lia vs Vento → Noa vs Lia','Prancha 3x3'):
            self.assertFalse(d.candidato(text))


if __name__=='__main__':
    unittest.main()
