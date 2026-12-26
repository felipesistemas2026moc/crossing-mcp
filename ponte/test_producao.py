"""Fluxos de produção sem acesso à biblioteca real, à rede ou a chaves de terceiros."""
import sys,os,json,tempfile,unittest,asyncio
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import servidor as s
import filme as f
import inteligencia as ia
import tarefas,midia,montagem,producao,arte,preferencias
from PIL import Image,ImageDraw
import numpy as np

class Producao(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory(prefix='travessia-producao-'))).resolve()
        for mod in (f,midia,montagem,tarefas):self.enterContext(patch.object(mod,'HOME',self.root))
        self.hw=dict(sistema='Linux',arquitetura='x86_64',ram_mib=16384,ram_livre_mib=7500,threads=8,
                     disco_livre_mib=66000,temporario_livre_mib=66000,cpu='teste',gpus=[])
        self.env=dict(hardware=self.hw,wan=dict(disponivel=False),automatico=dict(apto=False,motivos=['GPU ausente']),
                    whisper=True,vozes=['Helena'],diretor=[])
        self.p=f.Filme(nome='Teste',resolucao='rascunho',cenas=[dict(fonte='@mundo',duracao=1.2),dict(fonte='@voo',duracao=1.5)])
    def test_ferramentas(self):
        t={f.name for f in asyncio.run(s.mcp.list_tools())}
        self.assertTrue({'medir_servidor','modelos_ia','consultar_ia','produzir_ideia','preferencias','revisar_arte'}<=t)
        with patch.object(s.capacidade,'ambiente',return_value=self.env),patch.object(tarefas,'iniciar',side_effect=lambda nome,args:args):
            r=s.produzir_ideia('Planetas em órbita',roteiro='Onde começa uma viagem?')
            self.assertEqual(r['tecnica'],'espaco')
            self.assertEqual(r['processamento'],'cpu')
            with self.assertRaises(ValueError):s.produzir_ideia('Vídeo realista do zero',roteiro='Uma viagem.')
    def test_escolha(self):
        self.assertEqual(producao.decidir('Tutorial',[],'automatica','cpu',self.env),'grafismo')
        self.assertEqual(producao.decidir('Tutorial',['@2'],'automatica','automatico',self.env),'montagem')
        with self.assertRaises(ValueError):producao.decidir('Estrelas',[],'neural','cpu',self.env)
        self.env['wan']['disponivel']=True
        self.assertEqual(producao.decidir('Estrelas',[],'automatica','gpu',self.env),'neural')
        with self.assertRaises(ValueError):producao.decidir('Teste',['../foto.jpg'],'montagem','automatico',self.env)
    def test_memoria_explicita(self):
        chave=f.salvar(self.p)['projeto']
        self.assertFalse(s.preferencias()['preferencias'])
        s.preferencias('aprovar',chave)
        r=s.preferencias('aprovar',chave)
        self.assertEqual(r['aprovacoes'],1)
        self.assertEqual(r['preferencias']['tempo'],1.35)
        self.assertFalse(s.preferencias(colecao='outra')['preferencias'])
        s.preferencias('retirar',chave)
        self.assertEqual(s.preferencias()['aprovacoes'],0)
        self.assertEqual(f.abrir(chave)[0],self.p)
        with self.assertRaises(ValueError):s.preferencias(colecao='../saida')
    def test_sobrescrever_perfil(self):
        chave=f.salvar(self.p,contexto_producao=dict(genero='social'))['projeto']
        s.preferencias('aprovar',chave)
        self.assertEqual(preferencias.combinar(dict(colecao='principal'))['genero'],'social')
        self.assertEqual(preferencias.combinar(dict(colecao='principal',genero='cinema'))['genero'],'cinema')
    def test_revisao_sem_pesos(self):
        p=f.salvar(self.p)['projeto']
        with patch.object(arte,'vetores',return_value=None):
            r=tarefas.executar('arte',dict(projeto=p,corrigir=False,visual=False,cenas=[1]),lambda *a:None,lambda:False)
        self.assertEqual(len(r['arte']['cenas']),1)
        self.assertEqual(r['original'],r['projeto'])
        self.assertEqual(f.abrir(p)[0],self.p)
        with self.assertRaises(ValueError):s.revisar_arte(p,cenas=[3])
    def test_compara_correcao(self):
        pic=Image.new('RGB',(960,540),'black')
        draw=ImageDraw.Draw(pic)
        for i in range(0,450,10):
            draw.rectangle((500+i,25,505+i,515),fill='white')
        pic.save(f.pasta('midia')/'assunto.png')
        plano=f.Filme(nome='Comparação',resolucao='rascunho',cenas=[dict(fonte='midia/assunto.png',duracao=1,
                        camera=(.1,.5,.1,.5,.32,.32,0,0),movimento='aproximar')])
        p=f.salvar(plano)['projeto']
        with patch.object(arte,'vetores',return_value=None):
            r=tarefas.executar('arte',dict(projeto=p,corrigir=True,visual=False),lambda *a:None,lambda:False)
        c=r['arte']['cenas'][0]
        self.assertGreater(c['testadas'],0)
        self.assertGreater(c['depois']['indicio'],c['antes']['indicio'])
        self.assertNotEqual(p,r['projeto'])
        self.assertEqual(f.abrir(r['projeto'])[1],p)
        self.assertEqual(f.abrir(p)[0],plano)
    def test_medicao(self):
        with patch.object(ia,'disponivel',return_value=True):
            antes=ia.assinatura(self.hw)
            self.assertNotEqual(antes,ia.assinatura(dict(self.hw,threads=16)))
            self.assertEqual(ia.escolher('automatico',True,self.hw),'local:visao')
            tarefas.gravar(f.registro(antes,'medicoes'),dict(modelos={'roteiro':{'texto_s':2},'direcao':{'texto_s':5}}))
            self.assertEqual(ia.escolher('automatico',False,self.hw),'local:direcao')
            self.assertEqual(ia.escolher('automatico',False,dict(self.hw,ram_livre_mib=2800)),'local:roteiro')
            with self.assertRaises(ValueError):ia.escolher('automatico',True,dict(self.hw,ram_livre_mib=250))
    def test_local_limpo(self):
        with patch.dict(os.environ,dict(TRAVESSIA_CHAT_PORTA='5432'),clear=True):
            with ia.conector(8080,'prova'):
                self.assertEqual(os.environ['TRAVESSIA_CHAT_PORTA'],'8080')
            self.assertNotIn('TRAVESSIA_CHAT_TOKEN',os.environ)
            self.assertEqual(os.environ['TRAVESSIA_CHAT_PORTA'],'5432')
    def test_cartaz(self):
        caminho=producao.painel(1,preferencias.combinar(dict(formato='vertical')))
        with Image.open(f.recurso(caminho)) as img:
            self.assertEqual(img.size,(1080,1920))
        with self.assertRaises(InterruptedError):arte.analisar(self.p,lambda *a:None,lambda:True)
    def test_preserva_titulo(self):
        perfil=preferencias.combinar({})
        a=producao.escrever(dict(roteiro='Olá!',nome='Minha fala',duracao_alvo=20,ideia='Abertura'),perfil,lambda:False)
        self.assertEqual(a['modelo'],'fornecido')
        self.assertEqual(a['roteiro'],'Olá!')

if __name__=='__main__':unittest.main(verbosity=2)
