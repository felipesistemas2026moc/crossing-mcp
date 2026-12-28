"""Interface HTTP da biblioteca do Crossing. Uma sessão por processo SSH."""
from pathlib import Path
import asyncio
import hmac
import json
import logging
import math
import os
import re
import secrets
import sys
import threading

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / '.deps'), str(HERE), str(HERE.parent)]

import uvicorn
from starlette.requests import Request, ClientDisconnect
from starlette.responses import JSONResponse, FileResponse
from servidor import mcp,VERSAO
import filme
from intercambio import BASE64_MAX

PORTA = 17640
BASE = f'http://127.0.0.1:{PORTA}'
LIMITE = 512 * 1024
LIMITE_MIDIA = BASE64_MAX + 4096
CAB = {'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff',
       'Referrer-Policy':'no-referrer', 'Cross-Origin-Resource-Policy':'same-origin'}


def erro(status, mensagem):
    h = dict(CAB)
    if status == 401:
        h['WWW-Authenticate'] = 'Bearer'
    return JSONResponse({'erro': mensagem}, status_code=status, headers=h)


def mensagem_ferramenta(exc,nome):
    causa=exc.__cause__
    if nome in ('animar_coreografia','caixa_de_arte','entregar_prancha','ficha_entrega','buscar_acervo','inspecionar_prancha','diagnosticar_entremeios','treinar_pranchas','sonorizar_cenas','registrar_atlas','consultar_atlas','treinar_entremeios','consultar_entremeios','interpolar_desenhos','finalizar_movimento','criar_sequencia','estudar_movimento','consultar_movimentos','transferir_estudo','criar_duelo','validar_elenco','animar_poses','criar_filme','sonorizar_duelo','preparar_duelo'):
        # Não inclua os argumentos da requisição ou a exceção interna no erro REST.
        import re
        achado=re.search(r'(?:GESTO|ACERVO|ATLAS|ELENCO|SOM|PLANO|ESTUDO|ENTREMEIO)_[A-Z_]+: [^\r\n]+',str(causa or exc))
        if achado:
            return achado.group().split(' [type=')[0][:350]
        if nome in ('criar_duelo','validar_elenco'):
            return 'ELENCO_INVALIDO: envie dois personagens com nome e imagem de importar_midia. Confira o PNG transparente, a grade e as juntas.'
    return 'Confira os argumentos da ferramenta e as mídias.'


def esquema(schema):
    """Resolve referências locais do Pydantic para uso fora de seu documento."""
    defs = schema.get('$defs', {})

    def expandir(item, pilha=()):
        if isinstance(item, list):
            return [expandir(v, pilha) for v in item]
        if not isinstance(item, dict):
            return item
        ref = item.get('$ref', '')
        base = {}
        if isinstance(ref, str) and ref.startswith('#/$defs/'):
            nome = ref[8:]
            if nome not in pilha and nome in defs:
                base = expandir(defs[nome], pilha+(nome,))
        base.update({k:expandir(v, pilha) for k,v in item.items() if k not in ('$defs','$ref')})
        return base
    return expandir(schema)


def catalogo(tools, formato):
    funcoes = [dict(name=t.name, description=t.description or t.name,
                    parameters=esquema(t.inputSchema)) for t in tools]
    if formato == 'chat':
        return {'tools':[{'type':'function', 'function':f} for f in funcoes]}
    if formato == 'responses':
        return {'tools':[dict(type='function', strict=False, **f) for f in funcoes]}
    if formato == 'anthropic':
        return {'tools':[dict(name=f['name'], description=f['description'],
                              input_schema=f['parameters']) for f in funcoes]}
    if formato == 'gemini':
        return {'tools':[{'functionDeclarations':[
            dict(name=f['name'], description=f['description'], parametersJsonSchema=f['parameters'])
            for f in funcoes]}]}
    raise ValueError('Formato desconhecido.')


def openapi(tools):
    paths = {}
    for t in tools:
        paths['/v1/tools/'+t.name] = {'post':{
            'operationId':t.name, 'description':t.description or t.name,
            'requestBody':{'required':True, 'content':{
                'application/json':{'schema':esquema(t.inputSchema)}}},
            'responses':{'200':{'description':'Resultado da ferramenta', 'content':{
                'application/json':{'schema':{'type':'object', 'properties':{
                    'resultado':esquema(t.outputSchema or {})}}}}},
                'default':{'description':'Erro de autenticação, parâmetros ou execução'}}}}
    paths['/v1/videos/{grupo}/{nome}'] = {'get':{
        'operationId':'baixar_mp4_travessia', 'description':'Leia um MP4 da biblioteca.',
        'parameters':[{'name':nome,'in':'path','required':True,'schema':{'type':'string'}}
                      for nome in ('grupo','nome')],
        'responses':{'200':{'description':'Vídeo MP4', 'content':{
            'video/mp4':{'schema':{'type':'string','format':'binary'}}}}}}}
    paths['/v1/artefatos/gerados/{nome}'] = {'get':{
        'operationId':'baixar_material_acao', 'description':'Baixe poses, cena Blender ou pacote de passes.',
        'parameters':[{'name':'nome','in':'path','required':True,'schema':{'type':'string'}}],
        'responses':{'200':{'description':'Material gerado pelo Crossing','content':{
            'application/octet-stream':{'schema':{'type':'string','format':'binary'}}}}}}}
    return {'openapi':'3.1.0', 'info':{'title':'Crossing','version':VERSAO},
            'servers':[{'url':BASE}], 'paths':paths, 'security':[{'bearer':[]}],
            'components':{'securitySchemes':{'bearer':{'type':'http','scheme':'bearer'}}}}


def objeto(pares):
    if len(dict(pares)) != len(pares):
        raise ValueError('Chave repetida.')
    return dict(pares)


def numero(valor):
    n = float(valor)
    if not math.isfinite(n):
        raise ValueError('Número inválido.')
    return n


async def ler(req, limite=LIMITE):
    buf = bytearray()
    async for parte in req.stream():
        if len(buf)+len(parte) > limite:
            raise OverflowError
        buf.extend(parte)
    # O único corpo grande permitido tem dois campos de texto simples. Evita
    # expandir listas ou dicionários grandes na memória do decodificador JSON.
    if limite>LIMITE and (buf.count(b'{')!=1 or b'[' in buf or buf.count(b',')!=1):
        raise ValueError('Envie apenas dados_base64 e tipo.')
    return json.loads(buf.decode('utf-8'), object_pairs_hook=objeto,
                      parse_constant=numero, parse_float=numero)


def serializar(valor):
    if isinstance(valor, tuple) and len(valor) == 2 and isinstance(valor[1], dict):
        return valor[1]
    if hasattr(valor, 'structuredContent'):
        return valor.structuredContent if valor.structuredContent is not None else serializar(valor.content)
    if isinstance(valor, (list,tuple)):
        # FastMCP 1.21 entrega dicionários sem esquema como um único TextContent.
        if len(valor) == 1 and getattr(valor[0], 'type', None) == 'text':
            try:
                return json.loads(valor[0].text)
            except ValueError:
                return valor[0].text
        return [serializar(v) for v in valor]
    if hasattr(valor, 'model_dump'):
        return valor.model_dump(mode='json', by_alias=True, exclude_none=True)
    return valor


def baixar_artefato(req, nome):
    try:
        if not re.fullmatch(r'(?:(?:captura|corpo)-[0-9a-f]{16}\.json|bloqueio-[0-9a-f]{16}\.(?:blend|zip))',nome):
            raise ValueError
        p = filme.recurso('gerados/'+nome, ('.json','.zip','.blend'))
        with p.open('rb') as arq:
            stat = os.fstat(arq.fileno())
            prefixos = {'.json':(b'{"versao":1,',),'.zip':(b'PK\x03\x04',),
                        '.blend':(b'BLENDER',b'\x28\xb5\x2f\xfd',b'\x1f\x8b')}
            if stat.st_nlink != 1 or not arq.read(32).startswith(prefixos[p.suffix]):
                raise ValueError
    except (OSError,ValueError,RuntimeError):
        return erro(404,'Material indisponível.')
    return enviar_arquivo(req,p,stat,'application/octet-stream')


def baixar(req, nome):
    try:
        if not re.fullmatch(r'(?:midia|gerados|exportados)/[^/\\]{1,220}',nome):
            raise ValueError
        p = filme.recurso(nome, ('.mp4',))
        with p.open('rb') as arq:
            stat = os.fstat(arq.fileno())
            if stat.st_nlink != 1 or arq.read(12)[4:8] != b'ftyp':
                raise ValueError
    except (OSError,ValueError,RuntimeError):
        return erro(404,'MP4 não encontrado.')
    return enviar_arquivo(req,p,stat,'video/mp4')


def enviar_arquivo(req,p,stat,tipo):
    if 'range' in req.headers and not re.fullmatch(r'bytes=(?:\d{1,15}-\d{0,15}|-\d{1,15})',req.headers['range']):
        return erro(416,'Informe um único intervalo de bytes.')
    return FileResponse(p, media_type=tipo, filename=p.name, stat_result=stat, headers=dict(CAB))


class API:
    def __init__(self, token, porta=PORTA):
        if not re.fullmatch(r'[A-Za-z0-9_-]{43}',token):
            raise ValueError('Credencial de sessão inválida.')
        self.auth = b'Bearer '+token.encode('ascii')
        self.hosts = (f'127.0.0.1:{porta}',f'localhost:{porta}')
        self.slots = asyncio.Semaphore(4)
        self.importacao = asyncio.Semaphore(1)

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return
        req = Request(scope,receive)
        try:
            resp = await self.atender(req)
        except ClientDisconnect:
            return
        except Exception:
            resp = erro(500,'Não foi possível atender à solicitação.')
        await resp(scope, receive, send)

    async def atender(self,req):
        h = req.headers
        host = h.get('host','').lower()
        if h.getlist('host') != [host] or host not in self.hosts:
            return erro(403,'Host inválido.')
        if 'origin' in h and h.getlist('origin') != ['http://'+host]:
            return erro(403,'Origem recusada.')
        if len(h.getlist('authorization')) != 1 or not hmac.compare_digest(
                h['authorization'].encode('latin1'),self.auth):
            return erro(401,'Use a credencial temporária da sessão.')
        path = req.scope['path']
        if req.scope['query_string'] and (path != '/v1/tools' or req.method != 'GET'
                or list(req.query_params.keys()) != ['formato'] or len(req.query_params.multi_items()) != 1):
            return erro(400,'Parâmetros de URL inválidos.')
        if len(h.getlist('content-length')) > 1 or not re.fullmatch(r'[0-9]{1,10}',h.get('content-length','0')):
            return erro(400,'Comprimento inválido.')
        tamanho = int(h.get('content-length','0'))
        importar = req.method=='POST' and path=='/v1/tools/importar_midia'
        limite = LIMITE_MIDIA if importar else LIMITE
        excesso = 'Envie até 16 MiB de mídia em base64.' if importar else 'Envie até 512 KiB.'
        if tamanho > limite:
            return erro(413,excesso)
        if req.method in ('GET','HEAD'):
            if tamanho or 'transfer-encoding' in h:
                return erro(400,'Requisição de leitura com corpo.')
            if path.startswith('/v1/artefatos/gerados/'):
                return baixar_artefato(req,path[len('/v1/artefatos/gerados/'):])
            if path.startswith('/v1/videos/'):
                return baixar(req,path[len('/v1/videos/'):])
            if req.method == 'GET' and path == '/openapi.json':
                return JSONResponse(openapi(await mcp.list_tools()),headers=CAB)
            if req.method == 'GET' and path == '/v1/tools':
                try:
                    doc = catalogo(await mcp.list_tools(),req.query_params.get('formato','chat'))
                except ValueError:
                    return erro(400,'Use chat, responses, anthropic ou gemini.')
                return JSONResponse(doc,headers=CAB)
            return erro(404,'Endereço inválido.')
        if req.method != 'POST':
            return erro(405,'Método indisponível.')
        nome = path.removeprefix('/v1/tools/')
        tools = {t.name:t for t in await mcp.list_tools()}
        if not path.startswith('/v1/tools/') or nome not in tools:
            return erro(404,'Ferramenta inexistente.')
        if h.get('content-type','').split(';')[0].strip().lower() != 'application/json' or 'content-encoding' in h:
            return erro(415,'Envie JSON UTF-8 sem compactação.')
        if importar:
            if self.importacao.locked():
                return erro(429,'Já existe uma importação em andamento.')
            async with self.importacao:
                return await self.chamar(req,nome,tools[nome],limite,excesso)
        return await self.chamar(req,nome,tools[nome],limite,excesso)

    async def chamar(self,req,nome,ferramenta,limite,excesso):
        try:
            args = await asyncio.wait_for(ler(req,limite),timeout=60 if limite>LIMITE else 12)
        except asyncio.TimeoutError:
            return erro(408,'Tempo de envio excedido.')
        except OverflowError:
            return erro(413,excesso)
        except (ValueError,RecursionError):
            return erro(400,'JSON inválido.')
        props = ferramenta.inputSchema.get('properties',{})
        if not isinstance(args,dict) or set(args)-set(props):
            return erro(422,'Envie um objeto com os parâmetros da ferramenta.')
        if self.slots.locked():
            return erro(429,'Tente novamente após outra chamada terminar.')
        async with self.slots:
            try:
                # As funções síncronas do FastMCP não devem bloquear a leitura do canal SSH.
                res = await asyncio.to_thread(lambda:asyncio.run(mcp.call_tool(nome,args)))
                return JSONResponse({'resultado':serializar(res)},headers=CAB)
            except Exception as exc:
                causa = exc.__cause__
                msg = str(causa) if type(causa) is ValueError else mensagem_ferramenta(exc,nome)
                return erro(422,msg[:350])


class Servidor(uvicorn.Server):
    def __init__(self,config,pronto):
        super().__init__(config)
        self.pronto = pronto

    async def startup(self,sockets=None):
        await super().startup(sockets=sockets)
        if self.started and not self.should_exit:
            self.pronto()


def executar(porta=PORTA,terminal=False):
    import tarefas
    tarefas.recuperar()
    entrada = sys.stdin.buffer
    if terminal:
        if os.name != 'posix' or not os.isatty(0) or not os.isatty(1) or os.ttyname(0) != os.ttyname(1):
            print('Abra um terminal interativo sem redirecionamento. Para SSH, use -t.',file=sys.stderr)
            return 2
        chave = secrets.token_urlsafe(32)
    else:
        linha = entrada.readline(45)
        if not re.fullmatch(rb'[A-Za-z0-9_-]{43}\n',linha):
            return 2
        chave = linha[:-1].decode('ascii')

    def pronto():
        if terminal:
            # Somente após bind bem-sucedido, diretamente no TTY, fora do logger.
            texto = (f'\033[?1049h\033[2J\033[HCrossing   /   http://127.0.0.1:{porta}\n\n'
                     'Catálogo  /v1/tools     OpenAPI  /openapi.json\n'
                     'Copie a credencial apenas no campo reservado do cliente local.\n\n'
                     f'Authorization: Bearer {chave}\n\n'
                     'Mantenha esta sessão aberta. Pressione Enter para encerrar.\n')
            os.write(1,texto.encode('utf-8'))
        else:
            print('TRAVESSIA-API-PRONTA',flush=True)

    logging.disable(logging.CRITICAL)
    config = uvicorn.Config(API(chave,porta),host='127.0.0.1',port=porta,
                            proxy_headers=False, access_log=False, log_config=None,
                            lifespan='off', ws='none', http='h11', interface='asgi3',
                            server_header=False, timeout_keep_alive=5, limit_concurrency=24,
                            h11_max_incomplete_event_size=16384,timeout_graceful_shutdown=4)
    server = Servidor(config,pronto)
    def observar():
        try:
            os.read(entrada.fileno(),1)
        finally:
            server.should_exit = True
    threading.Thread(target=observar,daemon=True).start()
    try:
        server.run()
    finally:
        if terminal and server.started:
            try:
                os.write(1,b'\033[2J\033[H\033[?1049l')
            except OSError:
                pass
    return 0 if server.started else 1


if __name__ == '__main__':
    if sys.argv[1:] not in ([],['--terminal']):
        raise SystemExit('Use api_local.py ou api_local.py --terminal.')
    try:
        raise SystemExit(executar(terminal='--terminal' in sys.argv))
    except KeyboardInterrupt:
        raise SystemExit(130)
