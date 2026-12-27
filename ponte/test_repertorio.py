"""Testes offline com imagens e movimentos artificiais dentro de uma biblioteca isolada."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]
import numpy as np
from PIL import Image, ImageDraw
import coreografia
import filme as f
import oficina
import repertorio as r


JUNTAS = [(.5,.1),(.5,.25),(.38,.25),(.26,.4),(.14,.51),(.62,.25),(.74,.4),(.86,.51),
          (.43,.5),(.39,.69),(.35,.91),(.57,.5),(.61,.69),(.65,.91)] + [(.5,.1)]*4


def png(nome, cor):
    im = Image.new('RGBA', (240,320))
    desenho = ImageDraw.Draw(im)
    for i,k in ((1,0),(1,2),(1,5),(1,8),(1,11),(2,3),(3,4),(5,6),(6,7),(8,9),(9,10),
                (11,12),(12,13),(8,11)):
        desenho.line([(round(JUNTAS[a][0]*240),round(JUNTAS[a][1]*320)) for a in (i,k)],fill=cor,width=26)
    im.save(f.pasta('midia')/nome)
    return 'midia/'+nome


class Repertorio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='crossing-repertorio-')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        home = patch.object(f, 'HOME', self.home)
        home.start()
        self.addCleanup(home.stop)
        Image.new('RGB',(320,180),'#181e3e').save(f.pasta('midia')/'noite.png')
        self.fundo = 'midia/noite.png'
        self.azul = dict(vista='Frente',uso='articular',juntas=JUNTAS,imagem=png('azul.png','#0099ff'))
        self.ouro = dict(vista='perfil',pose='guarda',uso='articular',juntas=JUNTAS,imagem=png('ouro.png','#ffca00'))
        self.ref = dict(vista='costas',uso='referencia',imagem=self.fundo)

    def estudo(self, pessoas=1, uso='corpo', estatico=False, sem_tornozelos=False, deslocar=False):
        dados = np.ones((24,pessoas,18,3))
        dados[...,:2] = JUNTAS
        dados[:,:,:,0] *= .52
        if pessoas == 2:
            dados[:,1,:,0] += .45
        if not estatico:
            dados[:,:,4,1] += np.linspace(0,.34,24)[:,None]
        if deslocar:
            dados[:,:,:,0] += np.linspace(0,.05,24)[:,None,None]
        if sem_tornozelos:
            dados[17,:,[10,13],2] = 0.
        guia = coreografia.gravar(dados,24,640,360)['fonte']
        identificador = f.uid()
        partes = [dict(uso=uso,quadros=12,chaves=[i,i+6,i+11]) for i in (0,12)]
        meta = dict(estudo=identificador, acao='descer braço', atores=pessoas, fps=24, guia=guia,
                    janela=None, quadros=24, trechos=partes)
        (f.pasta('estudos')/(identificador+'.json')).write_text(json.dumps(meta),encoding='utf-8')
        return identificador

    def opcoes(self, pessoas=1, **kw):
        mov = r.registrar_movimento('Vento',self.estudo(pessoas,**kw),trecho=2,etiquetas=['esquiva'])
        a = r.registrar_identidade('Azul',[self.azul,self.ref])
        elenco = [dict(identidade=a['registro'],vista='frente')]
        if pessoas == 2:
            b = r.registrar_identidade('Ouro',[self.ouro])
            elenco.append(dict(identidade=b['identidade'],vista='perfil',pose='guarda'))
        return dict(movimento=mov['movimento'], elenco=elenco, fundo=self.fundo, resolucao='rascunho')

    def test_montagem_por_papel(self):
        op=self.opcoes(2)
        ids=[p['identidade'] for p in op['elenco']]
        outro=r.registrar_movimento('Defesa',self.estudo(2),trecho=1)['movimento']
        papeis=[dict(ator=1,vista='frente'),dict(ator=2,vista='perfil',pose='guarda',repouso=True)]
        plano=dict(movimento=op['movimento'],papeis=papeis,fundo=self.fundo,ambiente=dict(chuva=.3))
        projeto=lambda planos,**args:r.montar_acao_anime(ids,planos,**args)
        antes=set(self.home.rglob('*'))
        with self.assertRaisesRegex(ValueError,'ACAO_REPETIDA'):projeto([plano,plano],validar_apenas=False)
        with self.assertRaisesRegex(ValueError,'VISTA_AUSENTE'):
            projeto([dict(plano,papeis=[dict(papeis[0],vista='topo'),papeis[1]])])
        cortes=[plano,dict(plano,movimento=outro)]
        self.assertEqual(projeto(cortes)['cortes_s'],[.5])
        self.assertEqual(antes,set(self.home.rglob('*')))
        saved=projeto(cortes,validar_apenas=False)
        shots=f.abrir(saved['projeto'])[0].cenas
        self.assertEqual(len(shots),2)
        self.assertNotEqual(shots[0].poses,shots[1].poses)
        self.assertEqual([x.nome for x in shots[1].personagens],['Azul','Ouro'])
        self.assertEqual(shots[0].ambiente_anime.chuva,.3)

    def test_projeto_com_dois_atores_e_previa(self):
        op = self.opcoes(2)
        antes = set(self.home.rglob('*'))
        pre = r.aplicar_movimento(**op)
        self.assertEqual(antes,set(self.home.rglob('*')))
        self.assertEqual(pre['quadros_previstos'],12)
        self.assertEqual([a['intervalos_articulados'] for a in pre['analise_atores']], [11,11])
        self.assertAlmostEqual(pre['chaves_s'][1],.25)
        self.assertNotIn('projeto',pre)
        with patch.object(oficina,'transferir_estudo',wraps=oficina.transferir_estudo) as transferir:
            res = r.aplicar_movimento(**op,validar_apenas=False)
            transferir.assert_called_once()
        self.assertFalse(res['substituicoes'])
        cena = f.abrir(res['projeto'])[0].cenas[0]
        self.assertEqual([p.nome for p in cena.personagens],['Azul','Ouro'])
        self.assertEqual(cena.fonte,'@mocap')
        self.assertTrue(all(p.sha256 and len(p.juntas)==18 for p in cena.personagens))
        self.assertFalse(cena.elenco)
        self.assertEqual(len(coreografia.ler(cena.poses)[3]),12)
        render = coreografia.Movimento(640,360,cena)
        inicio = render.quadro(0)
        fim = render.quadro(.45)
        self.assertGreater(np.count_nonzero(inicio!=fim),500)
        self.assertGreater(np.count_nonzero((inicio[:,:,0]>180)&(inicio[:,:,2]<100)),200)
        self.assertGreater(np.count_nonzero((inicio[:,:,2]>180)&(inicio[:,:,0]<100)),200)

    def test_troca_sem_alterar_a_cena_anterior(self):
        op = self.opcoes()
        a = r.aplicar_movimento(**op,validar_apenas=False)
        identidade = r.registrar_identidade('Ouro',[self.ouro])['identidade']
        op['elenco'] = [dict(identidade=identidade,vista='perfil',pose='guarda')]
        b = r.aplicar_movimento(**op,validar_apenas=False,velocidade=2)
        self.assertEqual(a['movimento'],b['movimento'])
        self.assertEqual(b['quadros_previstos'],6)
        c1,c2 = [f.abrir(d['projeto'])[0].cenas[0] for d in (a,b)]
        self.assertEqual(c1.personagens[0].nome,'Azul')
        self.assertEqual(c2.personagens[0].nome,'Ouro')
        np.testing.assert_equal(coreografia.ler(c1.poses)[3],coreografia.ler(c2.poses)[3])

    def test_versao_busca_paginacao(self):
        op = self.opcoes()
        a = r.registrar_identidade('Azul',[self.azul,self.ref])
        self.assertEqual(a['identidade'],op['elenco'][0]['identidade'])
        b = r.registrar_identidade('Azul',[self.azul,self.ref],descricao='jaqueta escura')
        self.assertNotEqual(a['identidade'],b['identidade'])
        self.assertEqual(r.consultar_repertorio('identidade',busca='COSTAS Azul')['total'],2)
        self.assertEqual(r.consultar_repertorio('identidade',busca='jaqueta')['total'],1)
        item = r.consultar_repertorio(registro=a['registro'])
        self.assertEqual(item['vistas'][0]['largura'],240)
        self.assertEqual(len(item['vistas'][0]['juntas']),18)
        self.assertEqual(r.consultar_repertorio('movimento',busca='esquiva braço')['total'],1)
        self.assertEqual(r.consultar_repertorio(quantidade=2)['proximo'],2)
        self.assertEqual(len(r.consultar_repertorio(inicio=2)['itens']),1)

    def test_recusar_arte_errada(self):
        op = self.opcoes()
        for vista,erro in [('trás','VISTA_AUSENTE'),('costas','VISTA_REFERENCIA')]:
            op['elenco'][0]['vista'] = vista
            with self.assertRaisesRegex(ValueError,erro):
                r.aplicar_movimento(**op,validar_apenas=False)
        self.assertFalse((self.home/'projetos').exists())
        with self.assertRaisesRegex(ValueError,'VISTA_DUPLICADA'):
            r.registrar_identidade('A',[self.ref,dict(self.ref,vista='COSTAS')])
        with self.assertRaisesRegex(ValueError,'ELENCO_INVALIDO'):
            r.registrar_identidade('A',[dict(self.azul,imagem=self.fundo)])
        with self.assertRaisesRegex(ValueError,'ELENCO_INCOMPLETO'):
            r.aplicar_movimento(**dict(op,elenco=[]))

    def test_sem_estudo_invalido(self):
        for dados, erro in [({'uso':'referencia_visual'},'ESTUDO_COBERTURA'),({'estatico':True},'ESTUDO_ESTATICO')]:
            with self.assertRaisesRegex(ValueError,erro):
                r.registrar_movimento('Teste',self.estudo(**dados))
        op = self.opcoes(sem_tornozelos=True)
        with self.assertRaisesRegex(ValueError,'ESTUDO_APOIO'):
            r.aplicar_movimento(**op,apoio_continuo=True)
        with self.assertRaisesRegex(ValueError,'ESTUDO_RITMO'):
            r.aplicar_movimento(**op,velocidade=4.)

    def test_cenario_andando_nao_conta_como_articulacao(self):
        op = self.opcoes(estatico=True, deslocar=True)
        pre = r.aplicar_movimento(**op)
        self.assertEqual(pre['analise_atores'][0]['intervalos_articulados'],0)
        self.assertEqual(pre['analise_atores'][0]['maior_pausa_quadros'],12)
        self.assertIn('deslocamento rígido',pre['avisos'][0])

    def test_multiplas_poses_um_angulo(self):
        op = self.opcoes()
        op['elenco'][0]['identidade'] = r.registrar_identidade('A',[
            self.azul, dict(self.ouro, vista='frente')])['identidade']
        op['elenco'][0]['pose'] = 'guarda'
        projeto = r.aplicar_movimento(**op, validar_apenas=False)['projeto']
        self.assertEqual(f.abrir(projeto)[0].cenas[0].personagens[0].imagem,self.ouro['imagem'])

    def test_integridade_arte_e_guia(self):
        op = self.opcoes()
        png('azul.png','#001122')
        with self.assertRaisesRegex(ValueError,'arte mudou'):
            r.aplicar_movimento(**op)
        guia = r.consultar_repertorio(registro=op['movimento'])['guia']
        with f.recurso(guia,('.json',)).open('ab') as fp:
            fp.write(b' ')
        with self.assertRaisesRegex(ValueError,'ESTUDO_ALTERADO'):
            r.aplicar_movimento(**op)

    def test_integridade_entre_bibliotecas(self):
        op = self.opcoes()
        with patch.object(f,'HOME',self.home/'outra'):
            with self.assertRaisesRegex(ValueError,'REPERTORIO_AUSENTE'):
                r.aplicar_movimento(**op)
        for arquivo in ('../a.png','midia/../azul.png','@1'):
            with self.assertRaises(ValueError):
                r.registrar_identidade('A',[dict(self.ref,imagem=arquivo)])
        with self.assertRaises(ValueError):
            r.consultar_repertorio(registro='../midia')
        arquivo = self.home/'repertorio'/(op['movimento']+'.json')
        arquivo.write_text('{}',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'REPERTORIO_INTEGRIDADE'):
            r.aplicar_movimento(**op)
        self.assertEqual(r.consultar_repertorio()['ignorados'],1)


if __name__ == '__main__':
    unittest.main()
