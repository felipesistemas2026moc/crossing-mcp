"""One local text-to-image shot per request. No client-supplied commands, paths or model names."""
from __future__ import annotations

import asyncio
import base64
from contextlib import closing
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile
import time
from typing import Annotated, Literal
import unicodedata

from PIL import Image,ImageStat
from pydantic import Field
from mcp.types import TextContent,ImageContent

import filme as f
import tarefas

ESTILOS={
    'anime':'2D anime key visual, expressive clean ink lines, cel shading, painted background, dynamic composition',
    'cinema':'cinematic film still, natural colors, atmospheric light, detailed photographic texture',
    'ilustracao':'editorial illustration, layered composition, painterly details',
    'livre':''
}
MOTOR='DreamShaper 8 LCM'
VERSAO=1

def _base():
    return f.BASE/'modelos'/'ilustracao'

def _arquivos():
    base=_base()
    cli=base/('sd-cli.exe' if os.name=='nt' else 'sd-cli')
    model=base/'dream8.safetensors'
    decoder=base/'taesd.safetensors'
    for item in (cli,model,decoder):
        if (not item.is_file() or item.resolve()!=item or item.stat().st_size==0 or
            os.name=='posix' and (item.stat().st_mode & 0o022 or item.stat().st_uid not in (0,os.geteuid()))):
            raise ValueError('IMAGEM_MOTOR: instale o motor local e os pesos aprovados. Se a IA tiver gerador próprio, use importar_midia. Nenhuma imagem foi criada.')
    if not os.access(cli,os.X_OK):
        raise ValueError('IMAGEM_MOTOR: executável indisponível.')
    return cli,model,decoder

def _pedido(prompt,estilo,formato,qualidade,semente):
    text=unicodedata.normalize('NFC',' '.join(prompt.split()))
    if (not 2<=len(text)<=650 or re.search(r'[<>\x00-\x1f\x7f]|://|__|[\\/]',text)
        or not any(c.isalpha() for c in text)):
        raise ValueError('IMAGEM_TEXTO: use uma descrição de 2 a 650 caracteres, sem tags de modelo, caminhos ou links.')
    if estilo not in ESTILOS or formato not in ('horizontal','quadrado','vertical') or qualidade not in ('previa','final'):
        raise ValueError('IMAGEM_OPCOES: estilo, formato ou qualidade inválida.')
    if type(semente)!=int or not 0<=semente<=2147483647:raise ValueError('IMAGEM_SEMENTE')
    return dict(prompt=text,estilo=estilo,formato=formato,qualidade=qualidade,semente=semente)

def _tela(op):
    final=op['qualidade']=='final'
    w,h=(768,448) if final else (448,256)
    if op['formato']=='quadrado':w=h=640 if final else 448
    if op['formato']=='vertical':w,h=h,w
    return w,h,8 if final else 4

def _chave(op):
    versions=[(p.stat().st_size,p.stat().st_mtime_ns) for p in _arquivos()]
    return hashlib.sha256(json.dumps([VERSAO,op,versions,ESTILOS[op['estilo']]],sort_keys=True).encode()).hexdigest()

def _reusar(op):
    key=_chave(op)
    dbfile=f.pasta('tarefas')/'ilustracoes.sqlite3'
    if dbfile.is_symlink() or dbfile.resolve()!=dbfile or (dbfile.exists() and dbfile.stat().st_nlink!=1):
        raise ValueError('IMAGEM_CACHE: índice indisponível.')
    with closing(sqlite3.connect(dbfile,timeout=4)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS imagens (id TEXT PRIMARY KEY, tarefa TEXT NOT NULL)')
        old=db.execute('SELECT tarefa FROM imagens WHERE id=?',(key,)).fetchone()
        if old:
            try:
                state=tarefas.consultar(old[0])
                if state['tipo']=='imagem' and state['estado'] not in ('erro','cancelada'):
                    if state['estado']=='concluida':
                        result=state['resultado']
                        path=f.recurso(result['fonte'],('.png',))
                        if path.stat().st_nlink!=1 or hashlib.sha256(path.read_bytes()).hexdigest()!=result['sha256']:
                            raise ValueError('IMAGEM_CACHE')
                    return state,True
            except (ValueError,FileNotFoundError,KeyError):
                pass
        state=tarefas.iniciar('imagem',op)
        db.execute('INSERT OR REPLACE INTO imagens VALUES (?,?)',(key,state['tarefa']))
        return state,False

def _processar(cli,peso,work,op,progress,cancel):
    w,h,steps=_tela(op)
    prompt=work/'prompt.txt'
    prompt.write_text(', '.join(filter(None,(op['prompt'],ESTILOS[op['estilo']]))),encoding='utf-8')
    source=work/'imagem.png'
    argv=[str(cli),'-m',str(peso),'--prompt-file',str(prompt),'-W',str(w),'-H',str(h),
          '--steps',str(steps),'--cfg-scale','1','--sampling-method','lcm','--scheduler','lcm',
          '-s',str(op['semente']),'-t',str(min(4,os.cpu_count() or 1)),'--mmap','-o',str(source)]
    if op['qualidade']=='previa':
        argv.extend(['--taesd',str(cli.parent/'taesd.safetensors')])
    env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','SYSTEMROOT','WINDIR','TEMP','TMP','TMPDIR')}
    env.update(LD_LIBRARY_PATH=str(cli.parent),OMP_NUM_THREADS='4',HOME=str(work))
    start=time.monotonic()
    if cancel():raise InterruptedError()
    with subprocess.Popen(argv,cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        try:
            while proc.poll() is None:
                dt=time.monotonic()-start
                if cancel():raise InterruptedError()
                if dt>900:raise TimeoutError('IMAGEM_TEMPO: a imagem não terminou em 15 minutos.')
                progress(min(.88,.06+dt/120),'Gerando uma imagem local com '+MOTOR)
                time.sleep(.3)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    if proc.returncode!=0 or not source.is_file() or source.resolve()!=source:
        raise ValueError('IMAGEM_EXECUCAO: o motor local falhou. Verifique pesos e bibliotecas. Nenhuma substituição.')
    return source

def executar(opts,progress,cancel):
    op=_pedido(**opts)
    cli,peso,_=_arquivos()
    w,h,steps=_tela(op)
    with tempfile.TemporaryDirectory(prefix='crossing-imagem-') as tmp:
        path=_processar(cli,peso,Path(tmp),op,progress,cancel)
        progress(.96,'Verificando o desenho e removendo metadados')
        with Image.open(path) as pic:
            if pic.format!='PNG' or pic.size!=(w,h):raise ValueError('IMAGEM_SAIDA: formato ou dimensões inesperadas.')
            rgb=pic.convert('RGB')
            if max(ImageStat.Stat(rgb).stddev)<2:raise ValueError('IMAGEM_SAIDA: imagem uniforme. Revise o pedido.')
            rgb.info.clear()
            stream=io.BytesIO()
            rgb.save(stream,format='PNG')
    if cancel():raise InterruptedError()
    data=stream.getvalue()
    dest=f.pasta('gerados')/('imagem-'+f.uid()+'.png')
    with dest.open('xb') as writer:writer.write(data)
    return dict(fonte='gerados/'+dest.name,largura=w,altura=h,modelo=MOTOR,passos=steps,
                semente=op['semente'],sha256=hashlib.sha256(data).hexdigest(),qualidade=op['qualidade'])

def _resposta(state,reused,mostrar):
    doc=dict(tarefa=state['tarefa'],estado=state['estado'],reutilizada=reused)
    content=[]
    if state['estado']=='concluida':
        r=state['resultado']
        doc.update({k:r[k] for k in ('fonte','largura','altura','modelo','semente','qualidade')})
        if mostrar:
            data=f.recurso(r['fonte'],('.png',)).read_bytes()
            if hashlib.sha256(data).hexdigest()!=r['sha256']:raise ValueError('IMAGEM_SAIDA: arquivo alterado.')
            content.append(ImageContent(type='image',mimeType='image/png',data=base64.b64encode(data).decode('ascii')))
    elif state['estado'] in tarefas.FINAL:
        doc['mensagem']=state['mensagem']
    else:
        doc['acompanhar']='Chame tarefa com esperar=20 ou repita este pedido para receber a imagem sem duplicar o trabalho.'
    return [TextContent(type='text',text=json.dumps(doc,ensure_ascii=False)),*content]

async def gerar_imagem(prompt:Annotated[str,Field(min_length=2,max_length=650)],
                       estilo:Literal['anime','cinema','ilustracao','livre']='anime',
                       formato:Literal['horizontal','vertical','quadrado']='horizontal',
                       qualidade:Literal['previa','final']='previa',
                       semente:Annotated[int,Field(ge=0,le=2147483647)]=42,
                       esperar:Annotated[int,Field(ge=0,le=45)]=40,mostrar:bool=True):
    """Uma imagem por prompt, sem API paga. Redija a descrição visual em inglês a partir do pedido do usuário.
    Repita a chamada idêntica para obter a mesma imagem. Outra semente pede nova variação. mostrar=false economiza contexto.
    Saída PNG opaca. Para preservar um rosto específico, use arte aprovada. Não gera vídeo."""
    op=_pedido(prompt,estilo,formato,qualidade,semente)
    state,reused=await asyncio.to_thread(_reusar,op)
    for _ in range(2*esperar):
        if state['estado'] in tarefas.FINAL:break
        if state['estado']=='fila' and _>=10:break
        await asyncio.sleep(.5)
        state=await asyncio.to_thread(tarefas.consultar,state['tarefa'])
    return _resposta(state,reused,mostrar)
