"""Fila persistente de projetos MCP e montagem contínua de vídeo longo."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import time

import filme as f
import midia
import montagem


HZ=48000
VERSAO=1
ID=re.compile(r'[0-9a-f]{16}')
FONTE=re.compile(r'exportados/travessia-[0-9a-f]{16}\.mp4')
MINIMO=64*1024**2


def _id(chave):
    if not isinstance(chave,str) or not ID.fullmatch(chave):
        raise ValueError('Identificador inválido.')
    return chave


def _cancelar(cancel):
    if cancel():
        raise InterruptedError('Produção de capítulos cancelada.')


def _regular(path,diretorio=False):
    st=path.lstat()
    tipo=stat.S_ISDIR(st.st_mode) if diretorio else stat.S_ISREG(st.st_mode) and st.st_nlink==1
    if (not tipo or path.resolve()!=path or
            getattr(st,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024)):
        raise ValueError('Arquivo de série redirecionado ou inválido.')
    return st


def _pasta(serie):
    local=f.pasta('series')/_id(serie)
    _regular(local.parent,True)
    local.mkdir(mode=0o700,exist_ok=True)
    _regular(local,True)
    return local


def _registro(serie):
    return f.registro(_id(serie),'series')


@contextmanager
def _trava(local):
    # O sistema operacional libera a trava inclusive em uma queda de energia.
    path=local/'fila.lock'
    try:
        with path.open('xb') as out:
            out.write(b'1')
    except FileExistsError:
        pass
    _regular(path)
    with path.open('r+b',buffering=0) as item:
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(item.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(item,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise BlockingIOError('A série já está em processamento.') from exc
        yield


def _persistir(pasta):
    if os.name=='posix':
        fd=os.open(pasta,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _gravar(path,conteudo):
    provisoria=path.with_name('.'+f.uid()+'.part')
    with provisoria.open('xb') as arq:
        try:
            arq.write(conteudo)
            arq.flush()
            os.fsync(arq.fileno())
            arq.close()
            os.replace(provisoria,path)
            _persistir(path.parent)
        finally:
            arq.close()
            provisoria.unlink(missing_ok=True)


def _salvar(doc):
    doc['atualizado']=int(time.time())
    _gravar(_registro(doc['serie']),json.dumps(doc,ensure_ascii=False,allow_nan=False).encode('utf8'))


def _ler(serie):
    path=_registro(serie)
    if not path.exists() or _regular(path).st_size>16*1024**2:
        raise ValueError('Série inexistente ou registro inválido.')
    doc=json.loads(path.read_bytes())
    if (doc.get('versao')!=VERSAO or doc.get('serie')!=serie or not doc.get('blocos')
            or type(doc.get('fps')) is not int or doc['fps'] not in (24,25,30,50,60)
            or any(type(doc.get(dim)) is not int or not 16<=doc[dim]<=3840
                   for dim in ('largura','altura'))):
        raise ValueError('Registro de capítulos inválido.')
    for item in doc['blocos']:
        _id(item['projeto'])
        if type(item.get('quadros')) is not int or not 1<=item['quadros']<=1800*doc['fps']:
            raise ValueError('Número de quadros inválido.')
    if sum(b['quadros'] for b in doc['blocos'])!=doc.get('quadros'):
        raise ValueError('Duração da série inconsistente.')
    if doc.get('fonte') and not re.fullmatch('exportados/serie-'+serie+r'-[a-f0-9]{16}\.mp4',doc['fonte']):
        raise ValueError('Referência de saída inválida.')
    return doc


def _resumo(doc):
    blocos=[{k:b[k] for k in ('projeto','nome','inicio','quadros','duracao','estado','audio_original')
             if k in b} for b in doc['blocos']]
    pronto=doc['estado']=='concluida'
    return dict(serie=doc['serie'],nome=doc['nome'],estado=doc['estado'],mensagem=doc['mensagem'],
                capitulos=len(blocos),concluidos=sum(b['estado']=='concluido' for b in blocos),
                retomados=doc.get('retomados',0),largura=doc['largura'],altura=doc['altura'],
                fps=doc['fps'],quadros=doc['quadros'],duracao=doc['quadros']/doc['fps'],
                blocos=blocos,atualizado=doc['atualizado'],fonte=doc.get('fonte') if pronto else None,
                audio=pronto,bytes=doc.get('bytes',0) if pronto else 0,sha256=doc.get('sha256') if pronto else None)


def consultar(serie):
    doc=_ler(serie)
    if doc['estado']=='executando':
        try:
            with _trava(_pasta(serie)):
                doc=_ler(serie)
                if doc['estado']=='executando':
                    doc.update(estado='interrompida',mensagem='Retome a série para conferir os capítulos salvos.')
        except BlockingIOError:
            pass
    if doc['estado']=='concluida':
        destino=f.HOME/doc['fonte']
        if not destino.exists() or _regular(destino).st_size!=doc['bytes']:
            doc.update(estado='interrompida',mensagem='Saída ausente ou incompleta. Retome a série para refazer a união.')
    return _resumo(doc)


def _projeto(plano):
    return hashlib.sha256(json.dumps(plano.model_dump(),ensure_ascii=False,
                          sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()


def criar(nome:str,projetos:list[str]):
    if not isinstance(nome,str) or not 1<=len(nome.strip())<=90:
        raise ValueError('Escolha um nome de até 90 caracteres.')
    if not isinstance(projetos,list) or not projetos:
        raise ValueError('Escolha pelo menos um projeto salvo no Travessia.')
    serie=f.uid()
    doc=dict(versao=VERSAO,serie=serie,nome=nome.strip(),blocos=[],estado='pronta',
             mensagem='Projetos enfileirados.',quadros=0)
    # Um relógio de 48 kHz representa sem frações todos os FPS do editor.
    # Arredondar posições acumuladas evita somar erros de arredondamento.
    amostras=0
    for chave in projetos:
        plano=f.abrir(_id(chave))[0]
        if not doc['blocos']:
            w,h=plano.dimensoes()
            doc.update(largura=w,altura=h,fps=plano.fps)
        origem=plano.resumo()['quadros']
        amostras+=origem*(HZ//plano.fps)
        limite=(amostras*doc['fps']+HZ//2)//HZ
        n=limite-doc['quadros']
        doc['blocos'].append(dict(projeto=chave,nome=plano.nome,plano=_projeto(plano),
                                  inicio=doc['quadros']/doc['fps'],quadros=n,
                                  duracao=n/doc['fps'],estado='pendente'))
        doc['quadros']=limite
    if _registro(serie).exists():
        raise FileExistsError('Identificador já utilizado.')
    _salvar(doc)
    return _resumo(doc)


def _identidade(path):
    s=path.stat()
    return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns


def _sha(path,cancel,cache=None):
    identidade=_identidade(path)
    if cache is not None and cache.get(path,(None,))[0]==identidade:
        return cache[path][1]
    h=hashlib.sha256()
    with path.open('rb') as arq:
        while dados:=arq.read(1024**2):
            _cancelar(cancel)
            h.update(dados)
    if identidade!=_identidade(path):
        raise ValueError('Arquivo alterado durante a conferência.')
    valor=h.hexdigest()
    if cache is not None:
        cache[path]=(identidade,valor)
    return valor


def _fontes(item,cancel,cache):
    plano=f.abrir(item['projeto'])[0]
    if _projeto(plano)!=item['plano']:
        raise ValueError('O projeto foi alterado no disco. Crie uma série com a revisão desejada.')
    arquivos={c.arquivo() for c in plano.cenas}
    for nome in [plano.trilha,plano.ambiente,plano.voz,*(c.som_efeito for c in plano.cenas)]:
        if nome:
            arquivos.add(f.recurso(nome,f.AUDIOS))
    if plano.legendas:
        arquivos.add(f.recurso(plano.legendas,('.srt',)))
    if plano.referencia_cor:
        arquivos.add(f.recurso(plano.referencia_cor,f.FOTOS))
    assinatura=hashlib.sha256(item['plano'].encode())
    for path in sorted(arquivos-{None}):
        assinatura.update(_sha(path,cancel,cache).encode())
    return plano,assinatura.hexdigest()


def _valido(path,item,cancel,cache):
    try:
        return (item.get('sha256') is not None and _regular(path).st_size==item.get('bytes')
                and _sha(path,cancel,cache)==item['sha256'])
    except FileNotFoundError:
        return False


def _rodar(args,total,progress,cancel,etapa):
    """Uma leitura por vez. Logs e configurações do FFmpeg não são publicados."""
    _cancelar(cancel)
    cmd=[midia.EXE,'-hide_banner','-nostdin','-xerror','-nostats','-progress','pipe:1',*args]
    with tempfile.TemporaryDirectory(prefix='travessia-capitulos-') as tmp:
        log=Path(tmp)/'log'
        status=Path(tmp)/'progresso'
        inicio=time.monotonic()
        with log.open('wb') as erro,status.open('wb') as dados:
            proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=dados,stderr=erro,
                                  creationflags=midia.FLAGS)
            try:
                ultimo=0.
                while proc.poll() is None:
                    _cancelar(cancel)
                    agora=time.monotonic()
                    if agora-inicio>max(180,total*12):
                        raise TimeoutError('Tempo excedido durante '+etapa+'.')
                    if agora-ultimo>=1:
                        ultimo=agora
                        with status.open('rb') as arq:
                            arq.seek(max(0,status.stat().st_size-2048))
                            tempos=re.findall(rb'^out_time_us=(\d+)',arq.read(),re.M)
                        if tempos:
                            progress(min(.99,int(tempos[-1])/1e6/total),etapa)
                    time.sleep(.07)
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
        _cancelar(cancel)
        texto=status.read_text('ascii','replace')
        if proc.returncode or 'progress=end' not in texto:
            raise ValueError('Falha na etapa de '+etapa+'. Verifique as mídias e o espaço livre.')
        return texto,log.read_text('utf8','replace')


def _entrada(path):
    return ['-protocol_whitelist','file','-f','mov','-threads','2','-i',str(path)]


def _verificar(path,doc,n,final,progress,cancel):
    # Decodificar todas as amostras. AAC pode completar o último pacote
    # com até 1.023 amostras. Os blocos ALAC têm comprimento exato.
    duracao=n/doc['fps']
    args=[*_entrada(path),'-map','0:v:0','-map','0:a:0','-fps_mode','passthrough',
          '-af','astats=reset=0:measure_perchannel=none:measure_overall=Number_of_samples',
          '-f','null','-']
    status,log=_rodar(args,duracao,progress,cancel,'verificação do MP4')
    frames=re.findall(r'^frame=\s*(\d+)',status,re.M)
    samples=re.findall(r'Number of samples:\s*(\d+)',log)
    video=next((s for s in log.splitlines() if 'Video: h264' in s),'')
    tamanho=f"{doc['largura']}x{doc['altura']}"
    taxa=re.search(r'([\d.]+) fps\b',video)
    codec='aac' if final else 'alac'
    audio=next((s for s in log.splitlines() if 'Audio: '+codec in s),'')
    meta=midia.sondar(path)
    esperado=n*(HZ//doc['fps'])
    if (not frames or int(frames[-1])!=n or tamanho not in video or 'yuv420p' not in video
            or not taxa or abs(float(taxa[1])-doc['fps'])>.02
            or '48000 Hz' not in audio or 'stereo' not in audio
            or abs(meta['duracao']-duracao)>.011 or not samples
            or not 0<=int(samples[-1])-esperado<=(1023 if final else 0)):
        raise ValueError(f'O MP4 não passou na conferência de {n} quadros e {esperado} amostras.')


def _intervalo(progress,base,tamanho):
    return lambda p,s:progress(base+tamanho*min(1,max(0,p)),s)


def _video(local,i):
    return local/f'c{i:06d}.mp4'


def _mp4(marcas='-1'):
    return ['-map_metadata',marcas,'-map_chapters',marcas,'-video_track_timescale',str(HZ),
            '-movie_timescale',str(HZ),'-movflags','+faststart','-f','mp4']


def _preparar(plano,origem,destino,doc,n,progress,cancel):
    meta=midia.sondar(origem)
    w,h=doc['largura'],doc['altura']
    fps=doc['fps']
    if ((meta['largura'],meta['altura'])!=plano.dimensoes()
            or abs(meta['duracao']-plano.resumo()['duracao'])>.055):
        raise ValueError('O capítulo renderizado diverge do projeto.')
    args=_entrada(origem)
    if not meta['audio']:
        args+=['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
    args+=['-map','0:v:0','-map','0:a:0' if meta['audio'] else '1:a:0']
    if plano.dimensoes()==(w,h) and plano.fps==fps and plano.resumo()['quadros']==n:
        args+=['-c:v','copy']
    else:
        vf=(f'fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,'
            f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,tpad=stop_mode=clone:stop_duration=0.2,'
            f'trim=end_frame={n},setpts=N')
        args+=['-vf',vf,'-r',str(fps),'-fps_mode','cfr','-c:v','libx264','-crf','17','-preset','fast',
               '-pix_fmt','yuv420p','-threads','3']
    som=f'aresample=48000,aformat=channel_layouts=stereo,apad=whole_len={n*(HZ//fps)},atrim=end_sample={n*(HZ//fps)},asettb=1/48000,asetpts=N'
    args+=['-af',som,'-c:a','alac','-sample_fmt','s16p',*_mp4(),str(destino)]
    _rodar(args,n/fps,progress,cancel,'preparação do capítulo')
    return bool(meta['audio'])


def _juntar(local,destino,doc,progress,cancel):
    def titulo(nome):
        nome=' '.join(re.sub(r'[\x00-\x1f]',' ',nome).split())
        return 'title='+re.sub(r'([\\=;#])',r'\\\1',nome)

    lista=['ffconcat version 1.0']
    marcas=[';FFMETADATA1',titulo(doc['nome'])]
    amostras=anterior=0
    for i,item in enumerate(doc['blocos']):
        inicio=amostras
        amostras+=item['quadros']*(HZ//doc['fps'])
        marcas.extend(['[CHAPTER]',f'TIMEBASE=1/{HZ}',f'START={inicio}',f'END={amostras}',titulo(item['nome'])])
        # O demuxer concat usa microssegundos inteiros. O erro de cada
        # fronteira deve ser inferior a meia amostra, mesmo em filas longas.
        micros=(amostras*1000000+HZ//2)//HZ
        lista.extend(['file '+_video(local,i).name,f'duration {(micros-anterior)/1e6:.6f}'])
        anterior=micros
    indice=local/'fila.ffconcat'
    titulos=local/'titulos.ffmeta'
    for path in (indice,titulos):
        if path.exists():
            _regular(path)
    _gravar(indice,('\n'.join(lista)+'\n').encode('ascii'))
    _gravar(titulos,('\n'.join(marcas)+'\n').encode('utf8'))
    args=['-protocol_whitelist','file','-f','concat','-safe','1','-i',str(indice),
          '-protocol_whitelist','file','-f','ffmetadata','-i',str(titulos),
          '-map','0:v:0','-map','0:a:0','-c:v','copy','-af','asettb=1/48000,asetpts=N',
          '-c:a','aac','-b:a','192k','-ar','48000',*_mp4('1'),str(destino)]
    _rodar(args,doc['quadros']/doc['fps'],progress,cancel,'união dos capítulos')


def _publicar(provisoria,destino,cancel):
    _cancelar(cancel)
    _regular(provisoria)
    with provisoria.open('r+b') as dados:
        os.fsync(dados.fileno())
    os.replace(provisoria,destino)
    _persistir(destino.parent)


def _capitulo(plano,local,i,doc,progress,cancel,cache):
    item=doc['blocos'][i]
    conhecidos={p.name for p in f.pasta('exportados').glob('travessia-*.mp4')}
    rel=montagem.render(plano,_intervalo(progress,0,.78),cancel)
    nome=rel['fonte']
    if not FONTE.fullmatch(nome) or Path(nome).name in conhecidos:
        raise ValueError('Nome inesperado na exportação do capítulo.')
    origem=f.recurso(nome,('.mp4',))
    _regular(origem)
    temporario=local/'bloco.part.mp4'
    try:
        _cancelar(cancel)
        n=item['quadros']
        audio=_preparar(plano,origem,temporario,doc,n,_intervalo(progress,.78,.08),cancel)
        _verificar(temporario,doc,n,False,_intervalo(progress,.86,.13),cancel)
        if _fontes(item,cancel,cache)[1]!=item['fontes']:
            raise ValueError('Uma mídia mudou durante a exportação. Retome a série.')
        sha=_sha(temporario,cancel)
        tamanho=temporario.stat().st_size
        _publicar(temporario,_video(local,i),cancel)
        item.update(estado='concluido',audio_original=audio,sha256=sha,bytes=tamanho)
    finally:
        origem.unlink(missing_ok=True)
        temporario.unlink(missing_ok=True)


def _processar(local,doc,progress,cancel):
    cache={}
    blocos=doc['blocos']
    total=doc['quadros']
    feitos=0
    for nome in ('bloco.part.mp4','uniao.part.mp4'):
        residuo=local/nome
        if residuo.exists():
            _regular(residuo)
            residuo.unlink()
    for i,item in enumerate(blocos):
        _cancelar(cancel)
        etapa=f'Capítulo {i+1} de {len(blocos)}'
        doc.update(mensagem=etapa)
        _salvar(doc)
        progress(.82*feitos/total,etapa+' · Conferindo as fontes')
        plano,assinatura=_fontes(item,cancel,cache)
        destino=_video(local,i)
        if (item['estado']=='concluido' and item.get('fontes')==assinatura
                and _valido(destino,item,cancel,cache)):
            doc['retomados']+=1
        else:
            for campo in ('fonte','sha256','bytes'):
                doc.pop(campo,None)
            item.update(estado='pendente',fontes=assinatura)
            _salvar(doc)
            if shutil.disk_usage(local).free<MINIMO:
                raise OSError('Menos de 64 MiB disponíveis para os capítulos.')
            def parcial(p,s):
                progress(.82*(feitos+item['quadros']*p)/total,etapa+' · '+s)
            _capitulo(plano,local,i,doc,parcial,cancel,cache)
        feitos+=item['quadros']
        _salvar(doc)
        progress(.82*feitos/total,etapa+' · Verificado')
    _cancelar(cancel)
    if doc.get('fonte') and _valido(f.HOME/doc['fonte'],doc,cancel,cache):
        return
    doc.update(mensagem='Unindo os capítulos')
    _salvar(doc)
    if shutil.disk_usage(local).free<MINIMO:
        raise OSError('Espaço insuficiente para a união. Os capítulos já verificados foram mantidos.')
    destino=f.pasta('exportados')/f"serie-{doc['serie']}-{f.uid()}.mp4"
    if destino.exists() or destino.resolve()!=destino:
        raise ValueError('Destino da série indisponível.')
    provisoria=local/'uniao.part.mp4'
    try:
        _juntar(local,provisoria,doc,_intervalo(progress,.82,.08),cancel)
        progress(.90,'Verificando todas as faixas da série')
        _verificar(provisoria,doc,total,True,_intervalo(progress,.90,.09),cancel)
        for i,item in enumerate(blocos):
            if (_fontes(item,cancel,cache)[1]!=item['fontes'] or
                    not _valido(_video(local,i),item,cancel,cache)):
                raise ValueError('Uma mídia ou capítulo foi alterado durante a união. Retome a série.')
        sha=_sha(provisoria,cancel)
        tamanho=provisoria.stat().st_size
        _publicar(provisoria,destino,cancel)
        doc.update(fonte=destino.relative_to(f.HOME).as_posix(),sha256=sha,bytes=tamanho)
    finally:
        provisoria.unlink(missing_ok=True)


def render(serie,progress,cancel):
    _ler(serie)
    local=_pasta(serie)
    with _trava(local):
        doc=_ler(serie)
        doc.update(estado='executando',mensagem='Conferindo os capítulos',retomados=0)
        _salvar(doc)
        try:
            _processar(local,doc,progress,cancel)
        except InterruptedError:
            doc.update(estado='cancelada',mensagem='Cancelada. Retome a série para reutilizar os capítulos verificados.')
            _salvar(doc)
            raise
        except Exception:
            doc.update(estado='erro',mensagem=doc['mensagem']+'. Corrija o problema e retome a série.')
            _salvar(doc)
            raise
        doc.update(estado='concluida',mensagem='Todos os capítulos e o MP4 final foram conferidos.')
        _salvar(doc)
        progress(1.,doc['mensagem'])
        return _resumo(doc)
