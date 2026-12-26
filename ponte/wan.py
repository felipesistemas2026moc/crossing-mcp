"""Adaptador restrito ao ComfyUI local. Sem acesso a APIs de geração pagas."""
import io
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time

import httpx
from PIL import Image, ImageOps
from filme import FOTOS, recurso, pasta,uid
from midia import publicar, sondar

PESOS={'UNETLoader':('unet_name','wan2.2_ti2v_5B_fp16.safetensors'),
       'CLIPLoader':('clip_name','umt5_xxl_fp8_e4m3fn_scaled.safetensors'),
       'VAELoader':('vae_name','wan2.2_vae.safetensors')}

MIB=1024**2
_ROTAS=re.compile(r'/(system_stats|object_info(?:/[A-Za-z0-9_]+)?|upload/image|prompt|'
                  r'history/[a-fA-F0-9-]{1,64}|view|queue)')


class FalhaComfy(ValueError):
    """Somente campos públicos. Nunca incorpora corpo, host, prompt ou traceback remoto."""
    def __init__(self,codigo,etapa,mensagem,recuperavel=True,status_http=None,acao=None):
        if acao is None:
            acao=('Verifique o motor e retome o pedido com os mesmos parâmetros.' if recuperavel
                  else 'Confira a configuração do ComfyUI e a compatibilidade da instalação.')
        self.falha=dict(codigo=codigo.upper(),etapa=etapa,mensagem=mensagem,acao=acao,
                        recuperavel=recuperavel,status_http=status_http,quadro=None)
        super().__init__(f'[{codigo.upper()}] {mensagem}')


def falha_execucao(status):
    """Classifica exceções conhecidas, sem reproduzir seus detalhes privados."""
    mensagens=status.get('messages')
    if isinstance(mensagens,list):
        for item in mensagens[-32:]:
            if not (isinstance(item,list) and len(item)==2 and item[0]=='execution_error'
                    and isinstance(item[1],dict)):
                continue
            erro=item[1].get('exception_type')
            texto=item[1].get('exception_message')
            texto=texto[:512].casefold() if isinstance(texto,str) else ''
            if (erro in ('torch.cuda.OutOfMemoryError','torch.OutOfMemoryError')
                or any(p in texto for p in ('cuda out of memory','hip out of memory','mps backend out of memory'))):
                return FalhaComfy('VRAM_INSUFICIENTE','history','O ComfyUI informou falta de memória na GPU.',
                                  acao='Confira a memória livre no nó e retome quando houver capacidade.')
            if erro in ('MemoryError','builtins.MemoryError') or 'defaultcpuallocator' in texto:
                return FalhaComfy('RAM_INSUFICIENTE','history','O ComfyUI informou falta de RAM.',
                                  acao='Confira a RAM no computador que processa os quadros.')
    return FalhaComfy('EXECUCAO_COMFY','history','O ComfyUI falhou ao desenhar o quadro.')


def _tempo(etapa):
    return FalhaComfy('tempo_comfy',etapa,'Tempo de comunicação com o ComfyUI excedido.')


class _Envio(httpx.SyncByteStream):
    def __init__(self,stream,conferir,limite):
        self.stream=stream
        self.conferir=conferir
        self.limite=limite

    def __iter__(self):
        total=0
        for parte in self.stream:
            for pos in range(0,len(parte),65536):
                self.conferir()
                bloco=parte[pos:pos+65536]
                total+=len(bloco)
                if total>self.limite:
                    raise FalhaComfy('envio_grande','envio','O envio excede o limite de tamanho.',False)
                yield bloco

    def close(self):
        self.stream.close()


def resposta(http,rota,metodo='GET',*,limite=MIB,tempo=25,controlar=None,
             destino=None,binario=False,**kwargs):
    """Rotas internas. Limites por transferência, inclusive em fluxo sem Content-Length."""
    if not _ROTAS.fullmatch(rota) or metodo not in ('GET','POST'):
        raise ValueError('Rota de comunicação inválida.')
    etapa=rota.split('/')[1]
    subida=41*MIB if etapa=='upload' else MIB
    fim=time.monotonic()+tempo
    def conferir():
        if controlar is not None:
            controlar()
        if time.monotonic()>=fim:
            raise _tempo(etapa)
    conferir()
    try:
        timeout=httpx.Timeout(min(tempo,15),connect=min(tempo,5),pool=min(tempo,5))
        req=http.build_request(metodo,rota,headers={'Accept-Encoding':'identity'},timeout=timeout,**kwargs)
        if req.url.scheme!='http' or req.url.host!='127.0.0.1':
            raise FalhaComfy('destino_invalido',etapa,'Use somente o transporte autorizado.',False)
        if int(req.headers.get('Content-Length',0))>subida:
            raise FalhaComfy('envio_grande',etapa,'O envio excede o limite de tamanho.',False)
        req.stream=_Envio(req.stream,conferir,subida)
        resp=http.send(req,stream=True,follow_redirects=False)
        try:
            conferir()
            status=resp.status_code
            if not 200<=status<300:
                raise FalhaComfy('http_comfy',etapa,f'ComfyUI respondeu com HTTP {status}.',
                                 status in (408,425,429) or status>=500,status)
            if resp.headers.get('Content-Encoding','identity').lower()!='identity':
                raise FalhaComfy('resposta_codificada',etapa,'Codificação de resposta não aceita.',False)
            informado=resp.headers.get('Content-Length')
            if informado is not None and (not re.fullmatch(r'[0-9]{1,12}',informado)
                                           or int(informado)>limite):
                raise FalhaComfy('resposta_grande',etapa,'A resposta excede o limite de tamanho.',False)
            buf=bytearray()
            tamanho=0
            # Por bloco recebido, sem reagrupar leituras lentas em blocos grandes.
            for parte in resp.iter_bytes():
                conferir()
                tamanho+=len(parte)
                if tamanho>limite:
                    raise FalhaComfy('resposta_grande',etapa,'A resposta excede o limite de tamanho.',False)
                if destino is not None:
                    destino.write(parte)
                else:
                    buf.extend(parte)
            conferir()
            if informado is not None and tamanho!=int(informado):
                raise FalhaComfy('resposta_incompleta',etapa,'Resposta incompleta do ComfyUI.')
        finally:
            resp.close()
    except httpx.TimeoutException:
        raise _tempo(etapa) from None
    except (httpx.HTTPError,httpx.InvalidURL):
        raise FalhaComfy('conexao_comfy',etapa,'Conexão com o ComfyUI ausente ou interrompida.') from None
    if destino is not None:
        return tamanho
    if binario:
        return buf
    try:
        obj=json.loads(buf)
        if not isinstance(obj,dict):
            raise ValueError()
        return obj
    except (ValueError,RecursionError):
        raise FalhaComfy('json_comfy',etapa,'Resposta JSON inválida do ComfyUI.') from None


def _placas(stats):
    lista=stats.get('devices')
    if not isinstance(lista,list) or len(lista)>64:
        raise FalhaComfy('estatisticas_invalidas','system_stats','Inventário do ComfyUI indisponível.')
    ativos=[]
    for i,d in enumerate(lista):
        if not isinstance(d,dict) or d.get('type') not in ('cuda','hip','xpu','mps','privateuseone'):
            continue
        total=d.get('vram_total')
        livre=d.get('vram_free')
        total=total if type(total) is int and 0<total<=2**60 else None
        livre=livre if total and type(livre) is int and 0<=livre<=total else None
        ativos.append(dict(tipo=d['type'],ordem=i,principal=i==0,
                           vram_mib=total//MIB if total is not None else None,
                           livre_mib=livre//MIB if livre is not None else None))
    principal=next((p for p in ativos if p['principal']),{})
    return dict(consultado=True,disponivel=bool(ativos),dispositivos=ativos,
                vram_mib=principal.get('vram_mib'),livre_mib=principal.get('livre_mib'))


def gpu(http=None,controlar=None):
    """Memória segundo o ComfyUI do operador. Nunca soma GPUs nem a reserva PyTorch."""
    try:
        if http is None:
            with cliente() as local:
                return gpu(local,controlar)
        return _placas(resposta(http,'/system_stats',limite=256*1024,tempo=4,controlar=controlar))
    except ValueError as exc:
        return dict(consultado=False,disponivel=False,dispositivos=[],vram_mib=None,livre_mib=None,
                    motivo=getattr(exc,'falha',{}).get('codigo','configuracao_comfy'))


def cliente():
    socket=os.environ.get('CROSSING_COMFY_SOCKET')
    if socket is not None:
        # O operador escolhe exclusivamente um socket do sistema de arquivos.
        # Configuração inválida nunca deve encaminhar material a outro motor.
        local=Path(socket)
        try:
            valido=(local.is_absolute() and '..' not in local.parts and
                    local.resolve(strict=True)==local and local.is_socket())
        except (OSError,ValueError,RuntimeError):
            valido=False
        if not valido:
            raise ValueError('CROSSING_COMFY_SOCKET deve apontar para um socket Unix absoluto e acessível.')
        transporte=httpx.HTTPTransport(uds=str(local),trust_env=False)
        return httpx.Client(base_url='http://127.0.0.1',transport=transporte,timeout=25,
                            trust_env=False,follow_redirects=False)
    porta=int(os.environ.get('TRAVESSIA_COMFY_PORT','8188'))
    if not 1024<=porta<=65535:
        raise ValueError('Porta local do ComfyUI inválida.')
    return httpx.Client(base_url=f'http://127.0.0.1:{porta}',timeout=25,trust_env=False,
                        follow_redirects=False)


def checar(http,fluxo='wan-foto-5b'):
    faltam=[]
    if fluxo=='wan-foto-5b':
        pesos=PESOS
        nos=('Wan22ImageToVideoLatent','ModelSamplingSD3','CLIPTextEncode')
    elif fluxo=='svd-xt':
        pesos={'ImageOnlyCheckpointLoader':('ckpt_name','svd_xt.safetensors')}
        nos=('SVD_img2vid_Conditioning','VideoLinearCFGGuidance')
    else:
        raise ValueError('Fluxo sem preparação local.')
    for tipo,(campo,modelo) in pesos.items():
        no=resposta(http,'/object_info/'+tipo,tempo=4,limite=8*MIB).get(tipo)
        if not no or no.get('api_node'):
            faltam.append(tipo)
            continue
        spec=no['input']['required'][campo]
        opcoes=spec[0] if isinstance(spec[0],list) else spec[1].get('options',[]) if len(spec)>1 else []
        if modelo not in opcoes:
            faltam.append(modelo)
    dinamico=False
    for tipo in ('SaveVideo','CreateVideo','KSampler','VAEDecode','LoadImage',*nos):
        no=resposta(http,'/object_info/'+tipo,tempo=4,limite=8*MIB).get(tipo)
        if not no or no.get('api_node'):
            faltam.append(tipo)
        elif tipo=='SaveVideo':
            formato=no.get('input',{}).get('required',{}).get('format',[])
            dinamico=bool(formato and formato[0]=='COMFY_DYNAMICCOMBO_V3')
    return dict(disponivel=not faltam,ausentes=faltam,savevideo_dinamico=dinamico)


def diagnostico(fluxo='wan-foto-5b'):
    try:
        with cliente() as http:
            stats=resposta(http,'/system_stats',tempo=2,limite=256*1024)
            ativos=_placas(stats)['dispositivos']
            if not ativos:
                return dict(checar(http,fluxo),dispositivo='CPU ou dispositivo não reportado',
                            vram_mib=0,livre_mib=0,aviso='Sem GPU anunciada. Teste uma tomada curta.')
            gpu=max(ativos,key=lambda d:d['livre_mib'] or 0)
            nome=stats['devices'][gpu['ordem']].get('name')
            if not isinstance(nome,str) or not re.fullmatch(r'[\w ():.,+\-]{1,120}',nome):
                nome='GPU'
            return dict(checar(http,fluxo),dispositivo=nome,
                        vram_mib=gpu['vram_mib'] or 0,livre_mib=gpu['livre_mib'] or 0)
    except (httpx.HTTPError,KeyError,TypeError,IndexError,AttributeError,ValueError,OverflowError):
        return dict(disponivel=False,motivo='ComfyUI local ausente, inacessível ou incompatível.')


def grafo(texto,negativo,formato,duracao,semente,referencia=None):
    w,h={'vertical':(704,1280),'horizontal':(1280,704),'quadrado':(960,960)}[formato]
    if not 1<=duracao<=5 or (not referencia and not texto.strip()) or len(texto)>3000 or len(negativo)>1600:
        raise ValueError('Informe uma descrição ou uma foto e de 1 a 5 segundos por clipe.')
    def no(tipo,**inputs):
        return {'class_type':tipo,'inputs':inputs}
    graph={
        '1':no('UNETLoader',unet_name=PESOS['UNETLoader'][1],weight_dtype='default'),
        '2':no('CLIPLoader',clip_name=PESOS['CLIPLoader'][1],type='wan',device='default'),
        '3':no('VAELoader',vae_name=PESOS['VAELoader'][1]),
        '4':no('CLIPTextEncode',text=texto,clip=['2',0]),
        '5':no('CLIPTextEncode',text=negativo,clip=['2',0]),
        '6':no('Wan22ImageToVideoLatent',vae=['3',0],width=w,height=h,length=math.ceil(duracao*6)*4+1,batch_size=1),
        '7':no('ModelSamplingSD3',model=['1',0],shift=8.0),
        '8':no('KSampler',model=['7',0],positive=['4',0],negative=['5',0],latent_image=['6',0],
               seed=semente,steps=20,cfg=5.0,sampler_name='uni_pc',scheduler='simple',denoise=1.0),
        '9':no('VAEDecode',samples=['8',0],vae=['3',0]),
        '10':no('CreateVideo',images=['9',0],fps=24.0),
        '11':no('SaveVideo',video=['10',0],filename_prefix='Travessia/'+uid(),format='mp4',codec='h264')}
    if referencia:
        graph['12']=no('LoadImage',image=referencia)
        graph['6']['inputs']['start_image']=['12',0]
    return graph


def enviar(http,ref):
    with Image.open(recurso(ref,FOTOS),formats=['PNG','WEBP','JPEG']) as foto:
        if foto.width*foto.height>36000000:
            raise ValueError('Referência muito grande.')
        foto=ImageOps.exif_transpose(foto).convert('RGB')
        foto.thumbnail((2048,2048))
        buf=io.BytesIO()
        foto.save(buf,'PNG')
    name='travessia-'+uid()+'.png'
    item=resposta(http,'/upload/image','POST',tempo=90,
                  files={'image':(name,buf.getvalue(),'image/png')})
    if item.get('name')!=name or item.get('subfolder',''):
        raise ValueError('O ComfyUI retornou um arquivo inesperado.')
    return name


def gerar(opcoes,progress,cancel):
    with cliente() as http:
        rel=checar(http)
        if not rel['disponivel']:
            raise ValueError('Os pesos ou nós do Wan 2.2 não estão instalados neste ComfyUI.')
        opts=dict(opcoes)
        if opts.get('referencia'):
            opts['referencia']=enviar(http,opts['referencia'])
        graph=grafo(**opts)
        if rel['savevideo_dinamico']:
            saida=graph['11']['inputs']
            saida['format.codec']=saida.pop('codec')
            saida['format.codec.encoding']='auto'
        if cancel(): raise InterruptedError()
        job=resposta(http,'/prompt','POST',json={'prompt':graph})['prompt_id']
        if not re.fullmatch(r'[\da-fA-F-]{1,64}',job):
            raise ValueError('Identificador de tarefa inesperado.')
        progress(.08,'Na fila local do ComfyUI. '+job)
        limite=time.monotonic()+7200
        while time.monotonic()<limite:
            if cancel():
                # /interrupt é global em algumas versões. Nunca parar outras gerações.
                try:
                    resposta(http,'/queue','POST',json={'delete':[job]},binario=True,tempo=5)
                except FalhaComfy:
                    pass
                raise InterruptedError()
            item=resposta(http,'/history/'+job,limite=8*MIB).get(job)
            if item and item.get('status',{}).get('status_str')=='error':
                raise falha_execucao(item['status'])
            if item and '11' in item.get('outputs',{}):
                break
            time.sleep(2)
        else:
            raise TimeoutError('Tempo de espera pelo Wan excedido.')
        saida=item['outputs']['11']
        obj=next((r for k in ('images','videos','gifs') for r in saida.get(k,[]) if
                  r.get('type')=='output' and re.fullmatch(r'[a-zA-Z0-9_.-]+\.mp4',r.get('filename','')) and
                  r.get('subfolder','') in ('Travessia','')),None)
        if not obj:
            raise ValueError('O modelo não retornou MP4.')
        progress(.92,'Validando clipe local')
        with tempfile.TemporaryDirectory(prefix='travessia-wan-') as d:
            f=Path(d)/'wan.mp4'
            params={k:obj.get(k,'') for k in ('filename','subfolder','type')}
            def controlar():
                if cancel():
                    raise InterruptedError()
            with f.open('xb') as tmp:
                resposta(http,'/view',params=params,limite=512*MIB,tempo=600,
                         destino=tmp,controlar=controlar)
            meta=sondar(f)
            nome=publicar(f,pasta('gerados')/('wan-'+uid()+'.mp4'))
            return dict(fonte=nome,modelo='Wan 2.2 TI2V 5B',**meta)
