"""Clientes locais e contratos das funções. Os HTTP simulados escutam só em loopback."""
import asyncio
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent)]
from PIL import Image
from jsonschema import Draft202012Validator
import cliente_ia as ia


PROPOSTA = dict(roteiro='A luz atravessa a janela.',genero='cinema',
                notas='O contraste destaca a janela.',
                sugestoes=[dict(cena=1,sugestao='Aproxime a câmera lentamente.')])


def foto(formato='JPEG'):
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[315] = 'autor-de-teste'
    Image.new('RGB',(1800,900),'orange').save(buf,formato,exif=exif)
    return buf.getvalue()


class Simulador(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        s = self.server
        corpo = self.rfile.read(int(self.headers.get('Content-Length',0)))
        chave = self.headers.get('Authorization')
        assert s.token.encode() not in corpo
        s.registro.append((self.path,json.loads(corpo) if corpo else None,
                           chave == 'Bearer '+s.token if self.path.startswith('/v1/') else chave is None))
        estado,saida = s.resposta(self.path)
        payload = saida if isinstance(saida,bytes) else json.dumps(saida).encode('utf8')
        try:
            self.send_response(estado)
            if estado == 302:
                self.send_header('Location','/ignorar')
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except (ConnectionError,OSError):
            pass

    do_POST = do_GET


class Cliente(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = ThreadingHTTPServer(('127.0.0.1',0),Simulador)
        cls.http.token = secrets.token_urlsafe(32)
        threading.Thread(target=cls.http.serve_forever,daemon=True).start()
        cls.addClassCleanup(cls.http.server_close)
        cls.addClassCleanup(cls.http.shutdown)

    def setUp(self):
        porta = str(self.http.server_port)
        env = patch.dict(os.environ,{
            'TRAVESSIA_OLLAMA_PORTA':porta,'TRAVESSIA_CHAT_PORTA':porta,
            'TRAVESSIA_CHAT_TOKEN':self.http.token,'TRAVESSIA_CHAT_SCHEMA':'1',
            'TRAVESSIA_CHAT_VISAO':'visao','TRAVESSIA_IA_TIMEOUT':'5',
            'HTTP_PROXY':'http://127.0.0.1:1','NO_PROXY':''})
        env.start()
        self.addCleanup(env.stop)
        self.http.registro = []
        self.rotas = {
            '/api/tags':{'models':[{'name':'modelo:3b'},{'name':'fora:cloud'},
                                   {'name':'alias','remote_host':'remoto'}]},
            '/api/show':{'capabilities':['vision','thinking','completion']},
            '/api/chat':{'message':{'role':'assistant','content':json.dumps(PROPOSTA)},'done':True},
            '/v1/models':{'data':[{'id':'roteiro'},{'id':'visao'},{'id':'x','cloud':True}]},
            '/v1/chat/completions':{'choices':[{'message':{'role':'assistant',
                'content':json.dumps(PROPOSTA)},'finish_reason':'stop'}]}}
        self.http.resposta = lambda rota:(200,self.rotas[rota])

    def test_catalogo_selecao(self):
        resultado = ia.catalogo()
        self.assertEqual([m['id'] for m in resultado['modelos']],
                         ['chat:roteiro','chat:visao','ollama:modelo:3b'])
        self.assertTrue(resultado['modelos'][1]['visao'])
        self.assertEqual([r[0] for r in self.http.registro],['/api/tags','/v1/models'])
        self.assertTrue(all(r[2] for r in self.http.registro))
        self.assertTrue(self.http.token not in json.dumps(resultado))
        for modelo in ('http://externo','chat:http://externo','ollama:fora:cloud',
                       'ollama:alias','chat:inexistente','chat:../arquivo'):
            with self.assertRaises(ValueError):
                ia.consultar(modelo,'teste')
        self.assertTrue(all(r[1] is None for r in self.http.registro))

    def test_ollama(self):
        proposta = ia.consultar('ollama:modelo:3b','Avalie o contraste',foto())
        self.assertEqual(proposta,dict(**PROPOSTA,modelo='ollama:modelo:3b',visual=True))
        self.assertTrue(all(r[2] for r in self.http.registro))
        rota,dados,_ = self.http.registro[-1]
        self.assertEqual(rota,'/api/chat')
        self.assertEqual(dados['format'],ia.ESQUEMA)
        self.assertEqual(dados['options']['num_ctx'],4096)
        self.assertEqual(dados['options']['num_predict'],512)
        self.assertFalse(dados['think'] or dados['stream'])
        jpg = base64.b64decode(dados['messages'][1]['images'][0])
        self.assertNotIn(b'autor-de-teste',jpg)
        with Image.open(io.BytesIO(jpg)) as imagem:
            self.assertEqual(imagem.size,(1280,640))
        self.rotas['/api/show'] = {'remote_model':'oculto'}
        with self.assertRaises(ValueError):
            ia.consultar('ollama:modelo:3b','teste')
        self.assertEqual(self.http.registro[-1][0],'/api/show')

    def test_chat_e_schema(self):
        self.assertEqual(ia.consultar('chat:roteiro','Escreva')['roteiro'],PROPOSTA['roteiro'])
        rota,dados,_ = self.http.registro[-1]
        self.assertEqual(rota,'/v1/chat/completions')
        self.assertEqual(dados['max_tokens'],512)
        self.assertNotIn('tools',dados)
        self.assertFalse(dados['stream'])
        self.assertEqual(dados['response_format']['json_schema']['schema'],ia.ESQUEMA)
        Draft202012Validator(ia.ESQUEMA).validate(PROPOSTA)
        with patch.dict(os.environ,{'TRAVESSIA_CHAT_SCHEMA':'0'}):
            resultado = ia.consultar('chat:visao','Revise',foto())
        self.assertTrue(resultado['visual'])
        self.assertTrue(all(r[2] for r in self.http.registro))
        dados = self.http.registro[-1][1]
        self.assertEqual(dados['response_format'],{'type':'json_object'})
        self.assertTrue(dados['messages'][1]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,'))

    def test_bloqueia_imagens(self):
        for modelo,imagem in [('chat:roteiro',foto()),('chat:visao',foto('PNG')),
                             ('chat:visao',b'x'*2_097_153),('chat:visao',b'')]:
            with self.assertRaises(ValueError):
                ia.consultar(modelo,'Revise',imagem)
        self.assertTrue(all(r[1] is None for r in self.http.registro))
        self.rotas['/api/show'] = {'capabilities':['completion']}
        with self.assertRaises(ValueError):
            ia.consultar('ollama:modelo:3b','Revise',foto())
        self.assertEqual(self.http.registro[-1][0],'/api/show')

    def test_recusa_saida_invalida(self):
        resposta = self.rotas['/v1/chat/completions']['choices'][0]
        msg = resposta['message']
        for objeto in [dict(PROPOSTA,comando='um texto'),dict(PROPOSTA,genero='inexistente'),
                       dict(PROPOSTA,notas=' '),dict(PROPOSTA,sugestoes=[]),
                       dict(PROPOSTA,sugestoes=PROPOSTA['sugestoes']*2),
                       dict(PROPOSTA,sugestoes=[dict(cena=True,sugestao='Oi')]),
                       dict(PROPOSTA,sugestoes=[dict(cena=101,sugestao='Oi')]),
                       dict(PROPOSTA,roteiro='\x00'),dict(PROPOSTA,roteiro=self.http.token)]:
            msg['content'] = json.dumps(objeto)
            with self.assertRaises(ValueError) as erro:
                ia.consultar('chat:roteiro','Texto confidencial')
            self.assertTrue(self.http.token not in str(erro.exception))
            self.assertNotIn('Texto confidencial',str(erro.exception))
        msg['content'] = json.dumps(PROPOSTA)
        msg['tool_calls'] = [{'name':'exportar'}]
        with self.assertRaises(ValueError):
            ia.consultar('chat:roteiro','teste')
        del msg['tool_calls']
        resposta['finish_reason'] = 'length'
        with self.assertRaises(ValueError):
            ia.consultar('chat:roteiro','teste')

    def test_falhas_http(self):
        for codigo,dados in [(302,{}),(500,{'error':self.http.token}),(200,b'{' ),
                             (200,b'x'*2_097_153),(200,b'{"a":1,"a":2}')]:
            self.http.resposta = lambda rota:(codigo,dados)
            with self.assertRaises(ValueError) as erro:
                ia.consultar('chat:roteiro','teste')
            self.assertTrue(self.http.token not in str(erro.exception))
        self.assertNotIn('/ignorar',[r[0] for r in self.http.registro])
        def lento(rota):
            time.sleep(.25)
            return 200,{}
        self.http.resposta = lento
        with self.assertRaisesRegex(ValueError,'Tempo esgotado'):
            ia._requisicao(self.http.server_port,'/v1/models',time.monotonic()+.04)

    def test_sem_servicos(self):
        with patch.dict(os.environ,{'TRAVESSIA_CHAT_PORTA':'https://remoto','TRAVESSIA_OLLAMA_PORTA':'0'}):
            status = ia.catalogo()
            self.assertEqual(status['modelos'],[])
            self.assertEqual(status['provedores']['ollama']['estado'],'desativado')
            self.assertEqual(status['provedores']['chat']['estado'],'indisponivel')
        self.assertEqual(self.http.registro,[])


class Catalogos(unittest.TestCase):
    def test_chamadas_por_contrato(self):
        with tempfile.TemporaryDirectory(prefix='Travessia-funcoes-') as pasta:
            with patch.dict(os.environ,{'TRAVESSIA_MCP_HOME':pasta,'TRAVESSIA_HOME':pasta}):
                import api_local
                with patch.object(api_local.filme,'HOME',Path(pasta).resolve()):
                    tools = asyncio.run(api_local.mcp.list_tools())
                    args = {'filme':{'nome':'Contrato','cenas':[{'fonte':'@voo','duracao':1}]}}
                    for formato in ('chat','responses','anthropic','gemini'):
                        with self.subTest(formato=formato):
                            funcoes = api_local.catalogo(tools,formato)['tools']
                            if formato == 'chat':
                                funcoes = [item['function'] for item in funcoes]
                            elif formato == 'gemini':
                                funcoes = funcoes[0]['functionDeclarations']
                            criar = next(f for f in funcoes if f['name']=='criar_filme')
                            chave = {'anthropic':'input_schema','gemini':'parametersJsonSchema'}.get(formato,'parameters')
                            schema = criar[chave]
                            Draft202012Validator.check_schema(schema)
                            validacao = Draft202012Validator(schema)
                            validacao.validate(args)
                            self.assertFalse(validacao.is_valid({'filme':{'nome':'Sem cenas'}}))
                            # Somente funções de teste explícitas. O simulador não seleciona a ação.
                            saida = asyncio.run(api_local.mcp.call_tool('criar_filme',args))
                            self.assertEqual(api_local.serializar(saida)['duracao'],1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
