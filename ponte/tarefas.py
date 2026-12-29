"""Trabalhos em processo separado. Estado atômico e trava compartilhada entre sessões."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import time
import difflib
import falhas
import re
import unicodedata

from filme import uid, registro, abrir, pasta, recurso, AUDIOS, VIDEOS, HOME
from midia import publicar, BASE, FLAGS, entrada

FINAL=('concluida','erro','cancelada')


def gravar(arq,doc):
    aux=arq.with_suffix('.'+uid()+'.part')
    try:
        with aux.open('x',encoding='utf-8') as fp:
            json.dump(doc,fp,ensure_ascii=False,allow_nan=False)
        # Windows can temporarily deny replacement while a client polls status.
        # Keep the previous complete file readable until the atomic swap succeeds.
        for attempt in range(6):
            try:
                os.replace(aux,arq)
                break
            except PermissionError as exc:
                if getattr(exc,'winerror',None) not in (5,32,33) or attempt==5:
                    raise
                time.sleep(.01 * 2**attempt)
    finally:
        aux.unlink(missing_ok=True)


def consultar(chave):
    arq=registro(chave,'tarefas')
    if not arq.exists():
        raise ValueError('Tarefa não encontrada.')
    doc=json.loads(arq.read_text('utf8'))
    if doc['estado'] not in FINAL and time.time()-arq.stat().st_mtime>30:
        if arq.with_suffix('.pedido').is_file():
            recuperar(chave)
            doc=json.loads(arq.read_bytes())
        elif os.name=='posix' and not Path('/proc',str(doc.get('pid',-1))).exists():
            doc.update(estado='erro',falha=falhas.interrupcao(doc['tipo']),mensagem='Processo interrompido. O projeto está salvo.')
    return doc


def cancelar(chave):
    doc=consultar(chave)
    if doc['estado'] not in FINAL:
        registro(chave,'tarefas').with_suffix('.cancel').touch(exist_ok=True)
        doc['mensagem']='Cancelamento solicitado. Uma inferência já ativa no ComfyUI pode terminar.'
    return doc


def _lancar(*args,**kwargs):
    import threading
    processo=subprocess.Popen(*args,**kwargs)
    # A long-lived MCP host has no reason to keep a finished worker as a zombie.
    if os.name=='posix':
        try:threading.Thread(target=processo.wait,daemon=True).start()
        except RuntimeError:pass  # Popen still reaps children during its next launch.
    return processo


def iniciar(tipo,opcoes):
    from versao import conferir
    conferir()
    pasta('tarefas')
    chave=uid()
    arq=registro(chave,'tarefas')
    doc=dict(tarefa=chave,tipo=tipo,estado='fila',progresso=0,mensagem='Aguardando o motor.')
    if 'projeto' in opcoes:
        doc.update(projeto=opcoes['projeto'])
    if tipo=='render':
        doc['rascunho']=bool(opcoes.get('rascunho'))
    dados=arq.with_suffix('.pedido')
    gravar(dados,opcoes)
    gravar(arq,doc)
    try:
        _lancar([sys.executable,'-I','-B',str(Path(__file__).with_name('servidor.py')),'--tarefa',chave],
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                         start_new_session=os.name=='posix',creationflags=FLAGS,
                         env=dict(os.environ,TRAVESSIA_MCP_HOME=str(HOME)))
    except Exception:
        dados.unlink(missing_ok=True)
        arq.unlink(missing_ok=True)
        raise
    return doc


def reservar(trava,cancel):
    if os.name=='nt':
        import msvcrt
        def obter():
            trava.seek(0)
            msvcrt.locking(trava.fileno(),msvcrt.LK_NBLCK,1)
    else:
        import fcntl
        def obter():
            fcntl.flock(trava.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    while not cancel():
        try:
            obter()
            return
        except OSError as ex:
            if ex.errno not in (11,13,35,36):
                raise
            time.sleep(.3)
    raise InterruptedError()


def alinhar(words,roteiro):
    """Use os intervalos detectados e distribua cada substituição entre âncoras."""
    def norm(token):
        return re.sub('[^a-z0-9]','',unicodedata.normalize('NFKD',token.casefold()))
    alvo=roteiro.split()
    matcher=difflib.SequenceMatcher(None,[norm(w['texto']) for w in words],
                                    [norm(w) for w in alvo],autojunk=False)
    if not alvo or len(alvo)>12000 or matcher.ratio()<.65:
        return []
    limites=[(0,words[0]['inicio'])]
    for block in matcher.get_matching_blocks():
        for j in range(block.size):
            pos=block.b+j
            if pos:
                limites.append((pos,words[block.a+j]['inicio']))
    limites.append((len(alvo),words[-1]['fim']))
    out=[]
    for (ini,t0),(fim,t1) in zip(limites,limites[1:]):
        if t1-t0 < .005*(fim-ini):
            return []
        tokens=alvo[ini:fim]
        total=sum(map(len,tokens))
        t=t0
        for palavra in tokens:
            end=t+(t1-t0)*len(palavra)/total
            out.append(dict(texto=palavra,inicio=round(t,3),fim=round(end,3)))
            t=end
    return out


def tempos_sintese(voz,roteiro,pronuncias):
    """Só para voz produzida nesta mesma tarefa. Pausas e limites vêm do áudio gerado."""
    import interpretacao as fala
    tempos=voz.get('relatorio_interpretacao',{}).get('trechos',[])
    if not tempos or not all('inicio' in dado and 'fim' in dado for dado in tempos):return []
    _,trechos=fala.planejar(roteiro,0,None,'natural',pronuncias)
    if len(trechos)!=len(tempos):return []
    palavras=[]
    for t,d in zip(trechos,tempos):
        a=d['inicio']
        itens=t.texto.split()
        total=sum(map(len,itens))
        for p in itens:
            b=a+(d['fim']-a)*len(p)/total
            if b-a<.005:return []
            palavras.append(dict(texto=p,inicio=round(a,3),fim=round(b,3)))
            a=b
            total-=len(p)
    return fala.alinhar(palavras,roteiro,pronuncias,alinhar)

def reconhecer(nome,progress,cancel,idioma='pt'):
    """Recognize a complete track without publishing intermediate subtitle files."""
    from desktop import speech,projects
    if not speech.has_whisper():
        raise ValueError('Instale o modelo ggml-base.bin e um mecanismo Whisper local.')
    fonte=recurso(nome,AUDIOS+VIDEOS)
    with tempfile.TemporaryDirectory(prefix='travessia-legendas-') as d:
        raiz=Path(d)
        (raiz/'assets').mkdir()
        wav=raiz/'assets/voz.wav'
        cmd=BASE+entrada(fonte)+['-map','0:a:0','-vn','-ar','16000','-ac','1','-t','1801',str(wav)]
        speech.run(cmd,cancel,raiz)
        if projects.duration(wav)>1800:
            raise ValueError('O áudio excede 30 minutos.')
        cfg,_=speech.transcribe(dict(audio='assets/voz.wav',estilo={}),raiz,progress,cancel,idioma=idioma)
        return cfg['palavras']


def transcrever(nome,progress,cancel,roteiro='',pronuncias=None,sintese=None):
    import interpretacao as fala
    from desktop import speech
    words=reconhecer(nome,progress,cancel)
    with tempfile.TemporaryDirectory(prefix='travessia-srt-') as d:
        raiz=Path(d)
        srt=raiz/'legenda.srt'
        srt.write_text(speech.srt(words),'utf-8-sig')
        bruto=publicar(srt,pasta('gerados')/('legenda-'+uid()+'.srt'))
        resultado=dict(legendas=bruto,bruto=bruto,alinhado=False,
                       palavras=len(words),texto=' '.join(w['texto'] for w in words)[:6000])
        if roteiro:
            novos=fala.alinhar(words,roteiro,pronuncias,alinhar)
            resultado['metodo']='Whisper'
            if not novos and sintese and sintese.get('arquivo')==nome:
                novos=tempos_sintese(sintese,roteiro,pronuncias)
                if novos:resultado.update(metodo='Piper · intervalos medidos por trecho, palavras estimadas',estimado=True)
            if novos:
                srt.write_text(speech.srt(novos),'utf-8-sig')
                resultado.update(legendas=publicar(srt,pasta('gerados')/('roteiro-'+uid()+'.srt')),
                                 alinhado=True,roteiro=fala.texto_limpo(roteiro)[:6000])
            else:
                resultado['aviso']='Fala e roteiro divergentes. Use a legenda bruta e revise.'
        return resultado


def produzir(opts,progress,cancel):
    from desktop import projects, automation
    import filme, midia, montagem
    def etapa(inicio,tamanho):
        return lambda p,msg:progress(inicio+tamanho*p,msg)
    progress(.02,'Narrando o roteiro')
    voz=midia.narrar(opts['roteiro'],opts['ritmo'],opts.get('voz'),opts.get('interpretacao','natural'),opts.get('pronuncias'))
    if cancel():raise InterruptedError()
    legendas=transcrever(voz['arquivo'],etapa(.1,.18),cancel,opts['roteiro'],opts.get('pronuncias'),voz)
    if cancel():raise InterruptedError()
    with tempfile.TemporaryDirectory(prefix='travessia-direcao-') as d:
        raiz=Path(d)
        fontes=opts['imagens']
        cfg=projects.new()
        cfg['palavras']=projects._srt(recurso(legendas['legendas'],('.srt',)))
        cfg['audio']=projects.upload(recurso(voz['arquivo'],AUDIOS),'narracao.wav',raiz)['path']
        for i,nome in enumerate(fontes):
            if cancel():raise InterruptedError()
            foto=recurso(nome,filme.FOTOS)
            cfg['imagens'].append(projects.upload(foto,foto.name,raiz)['path'])
            cfg['cenas'].append(dict(imagem=i,duracao=3.0))
        cfg,metodo=automation.arrange(cfg,raiz,dict(reorder=opts['reordenar'],effects=True,timing=True),
                                      etapa(.28,.14),cancel)
        # As fusões consomem tempo das duas cenas. Devolva a duração exata em quadros.
        cenas=[]
        fps=24
        for i,c in enumerate(cfg['cenas']):
            n=round(c['duracao']*fps)+(12 if i==0 else 0)+(18 if i==len(fontes)-1 else 0)
            fusao=min(10,n//3,round(cfg['cenas'][i+1]['duracao']*fps)//3) if i+1<len(fontes) else 0
            cenas.append(dict(fonte=fontes[c['imagem']],duracao=(n+fusao)/fps,camera=c['camera'],
                              efeito=c['tipo'],transicao='dissolver' if fusao else 'corte',
                              fusao=fusao/fps if fusao else .4))
    cfg={}
    if opts.get('perfil'):
        import direcao
        # automation.arrange já escreve os dois pares de coordenadas do modo dirigido.
        cfg=direcao.aplicar(cenas,opts['perfil'])
    plano=filme.Filme(nome=opts['nome'],cenas=cenas,formato=opts['formato'],resolucao=opts['resolucao'],
                       voz=voz['arquivo'],inicio_voz=.5,legendas=legendas['legendas'],trilha=opts['trilha'],
                       ambiente=opts.get('ambiente'),normalizar=True,**cfg)
    batidas=None
    if plano.trilha and opts.get('alinhar_batidas'):
        import ritmo
        plano,batidas=ritmo.sincronizar(plano)
    contexto=dict(voz=voz['voz'],arquivo_voz=voz['arquivo'],interpretacao=voz['interpretacao'],genero=(opts.get('perfil') or {}).get('genero'))
    projeto=filme.salvar(plano,contexto_producao=contexto)['projeto']
    result=exportar(plano,dict(projeto=projeto,corrigir=True,reutilizar=opts.get('reutilizar',True)),etapa(.42,.58),cancel)
    result.update(narracao=voz,legendas=legendas,analise=metodo,batidas=batidas)
    if not legendas['alinhado']:
        result['avisos'].append('A transcrição bruta precisa de revisão.')
    return result


def exportar(plano,opts,progress,cancel):
    import capacidade,filme,montagem,revisao
    projeto=opts['projeto']
    progress(.005,'Revisando cortes, fontes e áudio')
    novo,antes=revisao.analisar(plano,opts.get('corrigir',False))
    if antes['erros']:
        raise ValueError('Projeto '+projeto+' — '+' '.join(antes['erros']))
    if novo!=plano:
        projeto=filme.salvar(novo,projeto)['projeto']
    plano=novo.model_copy(deep=True)
    if opts.get('assinatura_rascunho'):
        amostra=plano.model_copy(update={'resolucao':'rascunho'})
        if montagem.verificar_previa(amostra,cancel)['assinatura']!=opts['assinatura_rascunho']:
            raise ValueError('ANIME_REVISAO: a prévia mudou. Refaça e audite o rascunho.')
    if opts.get('rascunho'):plano.resolucao='rascunho'
    hw=capacidade.hardware()
    carga=capacidade.espaco(hw,plano.resumo()['duracao'],plano.resolucao,plano.fps)
    if not carga['suficiente']:
        antes['avisos'].append('O espaço disponível está abaixo da estimativa conservadora de exportação.')
    if min(hw['disco_livre_mib'],hw['temporario_livre_mib'])<64:
        raise OSError('Menos de 64 MiB livres para a exportação.')
    for tentativa in range(2):
        if cancel():raise InterruptedError()
        try:
            result=montagem.render(plano,lambda p,s:progress(.01+.94*p,s),cancel,
                                   distribuir=opts.get('distribuir',False) and tentativa==0,
                                   reutilizar=opts.get('reutilizar',True) and tentativa==0,
                                   previa_aprovada=opts.get('previa_aprovada'))
        except TimeoutError:
            if tentativa or cancel():raise
            antes['avisos'].append('Tempo excedido na primeira tentativa. Exportação refeita no servidor.')
            continue
        progress(.96,'Conferindo imagem e áudio do MP4')
        depois=revisao.inspecionar(plano,result['fonte'],cancel)
        if not depois['erros']:break
        # Só retirar a própria saída deste processo se reprovada e ainda com o nome gerado.
        if re.fullmatch(r'exportados/travessia-[0-9a-f]{16}\.mp4',result['fonte']):
            recurso(result['fonte'],VIDEOS).unlink()
        if tentativa:raise ValueError('Projeto '+projeto+' — '+' '.join(depois['erros']))
        antes['avisos'].append('A verificação pediu uma segunda exportação local. '+' '.join(depois['erros']))
    eventos=[]
    if tentativa:
        eventos.append(dict(codigo='NOVA_TENTATIVA_LOCAL',etapa='render',motivo=antes['avisos'][-1]))
    equipe=result.get('distribuicao',{})
    if opts.get('distribuir') and (not equipe.get('remotos') or equipe.get('descartados')):
        eventos.append(dict(codigo='RETOMADA_LOCAL',etapa='distribuicao',motivo=equipe.get('motivo','Sem quadros remotos.')))
    result['eventos']=eventos
    result.update(projeto=projeto,controle=dict(antes=antes,depois=depois,tentativas=tentativa+1))
    result['avisos']=list(dict.fromkeys(list(result.get('avisos',[]))+antes['avisos']+depois['avisos']))
    return result


def executar(tipo,opts,progress,cancel):
    import capacidade
    hw=capacidade.hardware()
    if hw['ram_livre_mib'] is not None and hw['ram_livre_mib']<384:
        raise ValueError('Pouca memória livre no servidor. Aguarde e reavalie o trabalho.')
    if min(hw['disco_livre_mib'],hw['temporario_livre_mib'])<32:
        raise OSError('Pouco espaço livre para processar a tarefa.')
    if tipo=='cosmos':
        import cosmos_diretor
        return cosmos_diretor.executar(opts,progress,cancel)
    if tipo=='autonomo':
        import autonomia
        return autonomia.produzir(opts,progress,cancel)
    if tipo=='imagem':
        import imagem_prompt
        return imagem_prompt.executar(opts,progress,cancel)
    if tipo in ('multivista','rig3d','filmagem3d'):
        import encenacao3d
        return encenacao3d.executar(tipo,opts,progress,cancel)
    if tipo=='redesenho':
        import redesenho
        return redesenho.executar(opts,progress,cancel)
    if tipo in ('treino2d','desenhos2d'):
        import entremeios
        fn=entremeios.executar if tipo=='treino2d' else entremeios.desenhos
        return fn(opts,progress,cancel)
    if tipo=='atlas':
        import atlas
        return atlas.executar(opts,progress,cancel)
    if tipo=='estudo':
        import oficina
        return oficina.executar(opts,progress,cancel)
    if tipo=='captura':
        import captura
        return captura.extrair(**opts,progress=progress,cancel=cancel)
    if tipo in ('bloqueio','guiado','fluido'):
        import bloqueio,neural,acabamento_acao
        motor={'bloqueio':bloqueio,'guiado':neural,'fluido':acabamento_acao}[tipo]
        return motor.executar(opts,progress,cancel)
    if tipo=='serie':
        import capitulos
        return capitulos.render(opts['serie'],progress,cancel)
    if tipo=='movimento':
        import movimento,filme as f
        p=opts['projeto']
        plano=abrir(p)[0]
        rel=movimento.analisar(plano,cancel,progress)
        novo=movimento.corrigir(plano,rel) if opts['corrigir'] else plano
        if cancel():raise InterruptedError()
        return dict(projeto=f.salvar(novo,p)['projeto'] if novo!=plano else p,original=p,movimento=rel)
    if tipo=='ideia':
        import producao
        return producao.realizar(opts,progress,cancel)
    if tipo=='medir':
        import inteligencia
        return inteligencia.medir(progress,cancel,opts['com_modelos'])
    if tipo=='consulta':
        import inteligencia, montagem
        progress(.03,'Preparando a consulta local')
        foto=montagem.previa(abrir(opts['projeto'])[0]) if opts.get('projeto') else None
        progress(.2,'Consultando o modelo escolhido')
        return inteligencia.consultar(opts['modelo'],opts['pedido'],foto,cancel)
    if tipo=='arte':
        import arte, filme as f, revisao
        p=opts['projeto']
        anterior=abrir(p)[0]
        contexto=f.contexto(p)
        ver=revisao.analisar(anterior)[1]
        if ver['erros']:raise ValueError('Confira o projeto. '+' '.join(ver['erros']))
        novo,rel=arte.analisar(anterior,progress,cancel,opts['corrigir'],opts['visual'],
                  opts.get('orientacao') or contexto.get('continuidade',''),opts.get('referencia') or contexto.get('referencia'),opts.get('cenas'))
        if cancel():raise InterruptedError()
        chave=f.salvar(novo,p)['projeto'] if novo!=anterior else p
        return dict(projeto=chave,original=p,arte=rel)
    if tipo=='produzir':
        return produzir(opts,progress,cancel)
    if tipo=='render':
        filme,_=abrir(opts['projeto'])
        return exportar(filme,opts,progress,cancel)
    if tipo in ('wan','preparar'):
        import acelerador
        return acelerador.processar(opts,progress,cancel)
    if tipo=='legendas':
        return transcrever(opts['arquivo'],progress,cancel,opts.get('roteiro',''),opts.get('pronuncias'))
    if tipo=='narracao':
        import midia
        progress(.1,'Sintetizando fala em português')
        return midia.narrar(**opts)
    if tipo=='studio':
        from desktop import projects,engine
        with tempfile.TemporaryDirectory(prefix='travessia-studio-') as tmp:
            arquivo=recurso(opts['arquivo'],('.zip',))
            cfg=projects.upload(arquivo,arquivo.name,Path(tmp))['config']
            if opts.get('rascunho'):
                s=cfg['saida']
                escala=640/max(s['largura'],s['altura'])
                s.update(largura=round(s['largura']*escala/2)*2,altura=round(s['altura']*escala/2)*2,
                         qualidade='rapida',fps=24,threads=1)
            destino=pasta('exportados')/('studio-'+uid()+'.mp4')
            r=engine.render(cfg,tmp,destino,progress,cancel)
            return dict(r,fonte=destino.relative_to(HOME).as_posix())
    raise ValueError('Operação inválida.')


def _reservar_uma_vez(lock):
    calls=iter((False,True))
    try:reservar(lock,lambda:next(calls,True))
    except InterruptedError:return False
    return True

def recuperar(chave=None):
    """O SO libera a trava de cada tarefa quando o processo morre, inclusive após reinício."""
    raiz=pasta('tarefas')
    lista=[registro(chave,'tarefas').with_suffix('.pedido')] if chave else raiz.glob('*.pedido')
    retomadas=[]
    for pedido in lista:
        if not re.fullmatch('[0-9a-f]{16}',pedido.stem) or pedido.resolve()!=pedido:continue
        arq=registro(pedido.stem,'tarefas')
        stop=arq.with_suffix('.cancel')
        lock=arq.with_suffix('.lock')
        if not arq.exists() or not pedido.exists() or lock.resolve()!=lock:continue
        try:
            with lock.open('a+b') as l:
                if not _reservar_uma_vez(l):continue
                doc=json.loads(arq.read_bytes())
                if doc['estado'] in FINAL:
                    pedido.unlink(missing_ok=True)
                    continue
                # Lançamento ainda sem trava. Evite duplicar uma inicialização recente.
                if doc['estado']=='fila' and not doc.get('pid') and time.time()-arq.stat().st_mtime<30:continue
                tentativas=doc.get('retomadas',0)
                opts=json.loads(pedido.read_bytes())
                if stop.exists() or tentativas>=2 or doc['tipo'] in ('wan','preparar','consulta','guiado') or (doc['tipo']=='ideia' and (
                      opts.get('pesquisa') or opts.get('tecnica')=='neural' or str(opts.get('modelo')).startswith(('chat:','ollama:')))):
                    doc.update(estado='cancelada' if stop.exists() else 'erro',mensagem='Interrompida. Verifique o último projeto antes de solicitar novamente.')
                    if doc['estado']=='erro':doc['falha']=falhas.interrupcao(doc['tipo'])
                    doc.pop('pid',None)
                    gravar(arq,doc)
                    pedido.unlink(missing_ok=True)
                    stop.unlink(missing_ok=True)
                    continue
                doc.update(estado='fila',retomadas=tentativas+1,mensagem='Retomando trabalho local interrompido.')
                doc.pop('pid',None)
                gravar(arq,doc)
                _lancar([sys.executable,'-I','-B',str(Path(__file__).with_name('servidor.py')),'--tarefa',arq.stem],
                    stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                    start_new_session=os.name=='posix',creationflags=FLAGS,
                         env=dict(os.environ,TRAVESSIA_MCP_HOME=str(HOME)))
                retomadas.append(arq.stem)
        except (OSError,ValueError,KeyError,TypeError):continue
    return retomadas

def worker(chave):
    arq=registro(chave,'tarefas')
    lock=arq.with_suffix('.lock')
    if lock.resolve()!=lock:raise ValueError('Trava redirecionada.')
    with lock.open('a+b') as l:
        if not _reservar_uma_vez(l):return
        doc=json.loads(arq.read_bytes())
        if doc['estado'] not in FINAL:_processar(chave,doc)
    if os.name!='nt' or arq.exists():
        try:lock.unlink(missing_ok=True)
        except OSError:pass

def _processar(chave,doc):
    from metricas_producao import Medidor
    medidor=None
    arq=registro(chave,'tarefas')
    dados=arq.with_suffix('.pedido')
    stop=arq.with_suffix('.cancel')
    inicio=time.monotonic()
    doc['pid']=os.getpid()
    gravar(arq,doc)
    ultimo=0.
    def progresso(p,s):
        nonlocal ultimo
        if time.monotonic()-ultimo>=.65 or p>=.94:
            ultimo=time.monotonic()
            doc.update(progresso=round(min(.99,p),4),mensagem=s)
            gravar(arq,doc)
    try:
        opts=json.loads(dados.read_text('utf8'))
        with (arq.parent/'motor.lock').open('a+b') as trava:
            reservar(trava,stop.exists)
            if stop.exists():raise InterruptedError()
            doc.update(estado='executando',mensagem='Preparando o projeto',fila_s=round(time.monotonic()-inicio,3))
            inicio=time.monotonic()
            gravar(arq,doc)
            medidor=Medidor()
            resultado=executar(doc['tipo'],opts,progresso,stop.exists)
            doc.update(estado='concluida',progresso=1.,mensagem='Concluído',resultado=resultado)
    except InterruptedError:
        doc.update(estado='cancelada',mensagem='Cancelada')
    except Exception as e:
        erro=falhas.classificar(e,doc['tipo'])
        doc.update(estado='erro',falha=erro,mensagem=f"{type(e).__name__} — {erro.get('mensagem',str(e))[:650]}")
    finally:
        doc['tempo_s']=round(time.monotonic()-inicio,3)
        if medidor is not None:
            doc['metricas']=medidor.resumo()
        doc.pop('pid',None)
        gravar(arq,doc)
        stop.unlink(missing_ok=True)
        dados.unlink(missing_ok=True)
