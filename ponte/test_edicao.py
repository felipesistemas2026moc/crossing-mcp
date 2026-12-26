"""Regressões da primeira versão pública, com dados artificiais e sem rede externa."""
import io,json,os,sys,time,wave,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import nullcontext
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory()
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import servidor as s,filme as f, editorial, preferencias, sonorizacao, direcao, tarefas, producao
import numpy as np

class Publicacao(unittest.TestCase):
    def test_voz_externa(self):
        with patch.dict(os.environ,{'TRAVESSIA_VOZ':'cliente'}):
            self.assertFalse(s.speech.voices())
            self.assertIn('audio_narracao',s.diagnosticar()['recursos'])
            self.assertNotIn('narracao',s.diagnosticar()['recursos'])
            with self.assertRaisesRegex(ValueError,'audio_narracao'):s.narrar('Oi!',voz='Helena')
            with self.assertRaisesRegex(ValueError,'audio_narracao'):s.produzir_ideia('Oi',roteiro='Oi!')
            with self.assertRaisesRegex(ValueError,'audio_narracao'):s.produzir('Filme','Oi!',['@1'])
            plano=s.avaliar_trabalho(pedido='dublagem feminina',tipo='narracao')
            self.assertIn('audio_narracao',str(plano['etapas']))
            self.assertNotIn('Helena',str(plano['etapas']))
            self.assertFalse(s.recursos()['ambiente']['vozes'])

    def setUp(self):
        self.plano=f.Filme(nome='Teste',cenas=[dict(fonte='@apresentador',duracao=1.5)])
        self.id=f.salvar(self.plano)['projeto']

    def test_catalogo(self):
        self.assertEqual(s.recursos()['versao'],s.diagnosticar()['versao'])
        self.assertIn('@apresentador',s.recursos()['nativo'])
        self.assertTrue(s.diagnosticar()['recursos']['montagem']['pronto'])
        self.assertEqual(preferencias.combinar(dict(genero='redes_sociais'))['formato'],'vertical')
        self.assertEqual(len(s.estilos()['biblioteca']),8)

    def test_roteirista_explicito(self):
        with self.assertRaisesRegex(ValueError,'Forneça o roteiro'):s.produzir_ideia('Uma viagem curta')
        with self.assertRaisesRegex(ValueError,'preservar'):s.produzir_ideia('Uma viagem',roteirista='servidor',roteiro='Oi!')
        env=dict(whisper=True,vozes=['Helena'],hardware={})
        with patch.object(s.capacidade,'ambiente',return_value=env),patch.object(tarefas,'iniciar',side_effect=lambda tipo,op:op),patch.object(editorial.ia,'escolher',return_value='local:direcao') as escolher:
            cliente=s.produzir_ideia('Viagem',roteiro='Oi, Lume!')
            self.assertFalse(cliente['critica'])
            escolher.assert_not_called()
            local=s.produzir_ideia('Viagem',roteirista='servidor')
            self.assertTrue(local['critica'])
            escolher.assert_called_once()

    def test_estilo_declarativo(self):
        e=direcao.Estilo(nome='Poesia',tempo=4,transicao='luz',movimentos=['foco'])
        key=s.salvar_estilo(e)['estilo']
        self.assertEqual(direcao.perfil('cinema',key)['movimentos'],['foco'])
        with self.assertRaises(ValueError):direcao.Estilo(nome='inválido',comando='arbitrario')

    def test_so_cliente(self):
        with patch.dict(os.environ,{'TRAVESSIA_DIRECAO':'cliente'}),patch.object(editorial.ia,'processo',side_effect=AssertionError()):
            self.assertEqual(s.modelos_ia()['modelos'],[])
            self.assertEqual(s.diagnosticar()['direcao'],'cliente')
            with self.assertRaises(ValueError):s.consultar_ia('Escreva algo.')
            with self.assertRaises(ValueError):s.produzir_ideia('Criar vídeo',roteirista='servidor')
            with self.assertRaises(ValueError):editorial.ia.escolher('chat:exemplo',False,{})

    def test_audio_proprio(self):
        with wave.open(str(f.pasta('midia')/'externa.wav'),'wb') as w:
            w.setparams((1,2,48000,0,'NONE','NONE'))
            w.writeframes(sonorizacao.efeito('brisa',2,1).tobytes())
        (f.pasta('midia')/'cliente.srt').write_text('1\n00:00:00,100 --> 00:00:01,700\nUm exemplo.\n','utf8')
        env=dict(whisper=False,vozes=[],hardware={})
        with patch.dict(os.environ,{'TRAVESSIA_DIRECAO':'cliente'}),patch.object(s.capacidade,'ambiente',return_value=env),patch.object(tarefas,'iniciar',side_effect=lambda tipo,op:op):
            op=s.produzir_ideia('Exemplo',roteiro='Um exemplo.',fontes=['@apresentador'],resolucao='rascunho',
                audio_narracao='midia/externa.wav',legendas_prontas='midia/cliente.srt',revisao_artistica=False)
            with patch.object(producao.midia,'narrar',side_effect=AssertionError()),patch.object(tarefas,'transcrever',side_effect=AssertionError()),patch.object(tarefas,'exportar',return_value=dict(avisos=[])):
                r=producao.realizar(op,lambda *a:None,lambda:False)
            self.assertEqual(r['narracao']['origem'],'midia/externa.wav')
            self.assertEqual(r['legendas']['palavras'],2)
            self.assertEqual(r['autor']['roteiro'],'Um exemplo.')

    def test_notas(self):
        self.assertFalse(s.preferencias('avaliar',self.id,nota=2)['preferencias'])
        self.assertEqual(s.preferencias('avaliar',self.id,nota=4)['aprovacoes'],1)
        with self.assertRaises(ValueError):s.preferencias('avaliar',self.id,nota=6)
        self.assertFalse(s.preferencias('retirar',self.id)['notas'])

    def test_ficha(self):
        op=editorial.preparar(dict(ficha=dict(figurino='capa azul',personagem='Lume')))
        self.assertIn('capa azul',op['continuidade'])
        rel=dict(cenas=[dict(cena=2,similaridade_referencia=.2)],avisos=[])
        editorial.conferir(rel,op['ficha'])
        self.assertIn('figurino',rel['avisos'][0])
        with self.assertRaises(ValueError):editorial.preparar(dict(ficha=dict(referencia='../foto.jpg')))

    def test_fontes(self):
        with self.assertRaises(ValueError):editorial.Fonte(titulo='X',url='file:///etc',resumo='erro')
        with patch.object(editorial.httpx,'stream') as request:
            request.return_value.__enter__.return_value.iter_bytes.return_value=[
                json.dumps(dict(query=dict(pages=[dict(title='Planeta A',extract='Um exemplo.')]))).encode()]
            r=s.pesquisar_fontes('Planeta')
            self.assertIn('Planeta_A',r['fontes'][0]['url'])
            self.assertIn('Um exemplo.',editorial.instrucao(dict(fontes_pesquisa=r['fontes'])))
            self.assertFalse(request.call_args.kwargs['follow_redirects'])
            self.assertEqual(request.call_args.args[1],'https://pt.wikipedia.org/w/api.php')

    def test_critica(self):
        autor=dict(roteiro='O vento sopra e sopra e sopra e sopra na mata.',modelo='local:direcao')
        op=dict(ideia='Vento',duracao_alvo=4)
        modelos=[dict(id='local:'+m,pronto=True) for m in ('direcao','roteiro')]
        resp=dict(acao='revisar',parecer='Repetição',proposta='O vento sopra forte na mata.')
        with patch.object(editorial.ia,'lista',return_value=modelos),patch.object(editorial.ia,'processo',side_effect=lambda *a:nullcontext((None,0,None))),patch.object(editorial.ia,'inferir',side_effect=lambda *a,**k:dict(resp)):
            r=editorial.criticar(dict(op,roteiro=autor['roteiro']),autor,{},lambda:False)
            self.assertFalse(r['aplicada'])
            r=editorial.criticar(op,autor,{},lambda:False)
            self.assertEqual(r['modelo'],'local:roteiro')
            self.assertTrue(r['aplicada'])
            self.assertEqual(autor['roteiro'],resp['proposta'])

    def test_triagem_de_fontes(self):
        fontes=[dict(titulo='Saturno',resumo='Os anéis de Saturno são compostos por bilhões de fragmentos de gelo e rocha.')]
        self.assertTrue(editorial.cobertura('O gelo se desintegra sob a pressão do vazio espacial. Cada pedaço é um legado de astros que se transformaram em neve cósmica.',fontes)['revisar'])
        self.assertFalse(editorial.cobertura('Os anéis de Saturno contêm gelo e rocha.',fontes)['revisar'])
        self.assertEqual(editorial.cobertura('Saturno tem 15 anéis.',fontes)['numeros_sem_fonte'],['15'])

    def test_efeitos(self):
        for nome in ('brisa','agua','efervescencia','passagem','asas','clique'):
            x=sonorizacao.efeito(nome,1,42)
            self.assertEqual(len(x),48000)
            self.assertGreater(abs(x).max(),0)
            self.assertTrue(np.array_equal(x,sonorizacao.efeito(nome,1,42)))
        cena=[dict(fonte='@apresentador',semente=42,duracao=2,transicao='corte')]
        guia=[dict(trecho='Oi')]
        sonorizacao.aplicar(cena,guia)
        self.assertEqual(guia[0]['efeito_sonoro'],'asas')
        self.assertTrue(f.recurso(cena[0]['som_efeito'],f.AUDIOS).exists())

    def test_legendas_sintese(self):
        voz=dict(relatorio_interpretacao=dict(trechos=[dict(inicio=.1,fim=.5),dict(inicio=1.,fim=1.6)]))
        itens=tarefas.tempos_sintese(voz,'Oi! Sou Lume.',None)
        self.assertEqual([p['texto'] for p in itens],['Oi!','Sou','Lume.'])
        self.assertEqual(itens[1]['inicio'],1.)
        self.assertEqual(tarefas.tempos_sintese({},'Voz externa.',None),[])

    def test_tempo(self):
        with wave.open(str(f.pasta('midia')/'fala.wav'),'wb') as w:
            w.setparams((1,2,48000,0,'NONE','NONE'))
            w.writeframes(bytes(48000*2*4))
        voz=dict(arquivo='midia/fala.wav')
        with self.assertRaises(ValueError):sonorizacao.ajustar(dict(voz),3)
        v=sonorizacao.ajustar(voz,4.8)
        self.assertEqual(round(v['duracao']*24)+25,round(4.8*24))
        self.assertGreater(v['velocidade'],1)

    def interromper(self,tipo):
        key=f.uid()
        path=f.registro(key,'tarefas')
        tarefas.gravar(path.with_suffix('.pedido'),dict(projeto=self.id,rascunho=True))
        tarefas.gravar(path,dict(tarefa=key,tipo=tipo,pid=9999999,estado='executando'))
        return key,path

    def test_retomar(self):
        key,path=self.interromper('render')
        with patch.object(tarefas.subprocess,'Popen') as p:
            self.assertEqual(tarefas.recuperar(key),[key])
            self.assertEqual(tarefas.recuperar(key),[])
            self.assertEqual(p.call_count,1)
        with patch.object(tarefas,'executar',return_value={'ok':True}):
            tarefas.worker(key)
        self.assertEqual(tarefas.consultar(key)['estado'],'concluida')
        self.assertFalse(path.with_suffix('.pedido').exists())

    def test_nao_repetir(self):
        key,path=self.interromper('wan')
        self.assertEqual(tarefas.recuperar(key),[])
        self.assertEqual(tarefas.consultar(key)['estado'],'erro')
        key,path=self.interromper('render')
        path.with_suffix('.cancel').touch()
        self.assertFalse(tarefas.recuperar(key))
        self.assertEqual(tarefas.consultar(key)['estado'],'cancelada')

    def test_trava_ativa(self):
        key,path=self.interromper('serie')
        with path.with_suffix('.lock').open('a+b') as l:
            tarefas.reservar(l,lambda:False)
            self.assertFalse(tarefas.recuperar(key))
        self.assertEqual(tarefas.consultar(key)['estado'],'executando')

if __name__=='__main__':
    try:unittest.main()
    finally:tmp.cleanup()
