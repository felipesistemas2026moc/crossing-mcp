"""Da ideia à edição. O modelo sugere texto e intenções. Somente o motor controla arquivos e operações."""
from typing import Literal
from pathlib import Path
import math, re, tempfile, unicodedata, difflib
import numpy as np
from PIL import Image,ImageDraw,ImageOps
import filme as f
import editorial, sonorizacao
import capacidade, direcao, inteligencia, interpretacao, midia, preferencias
from desktop import automation, projects
Tecnica=Literal['automatica','montagem','espaco','grafismo','neural','anime']
EMOCOES=['documental','dramatico','alegre','intimo','energico','calmo','natural']

def normal(t):
    return unicodedata.normalize('NFKD',t.lower()).encode('ascii','ignore').decode()

def decidir(ideia,fontes,tecnica,modo,env):
    if tecnica in ('automatica','espaco','grafismo') and re.search(r'supernova|buraco negro|black hole|disco de acre|fusao nuclear|velocidade da luz|explosao estelar|accretion disk',normal(ideia)):
        raise ValueError('PLANO_ESPECIFICO: consulte catalogo_cenas e use criar_sequencia com exigencias. Nenhuma cena genérica criada.')
    espacial=bool(re.search(r'\b(planet\w*|cosmos|universo|sistema solar|astronomi\w*|via lactea|orbita|estrel\w*|saturno|aneis|espaco sideral|galaxia\w*|terra vista do espaco)\b',normal(ideia)))
    neural='video_ia' in capacidade.tipos(ideia) or bool(re.search(r'\b(filmagem real|video generativo|cinema realista|video por difusao)\b',normal(ideia)))
    if tecnica=='automatica':
        if modo=='gpu' or neural:tecnica='neural'
        elif fontes:tecnica='montagem'
        elif 'anime' in capacidade.tipos(ideia):tecnica='anime'
        elif espacial:tecnica='espaco'
        else:tecnica='grafismo'
    if modo=='gpu' and tecnica!='neural':raise ValueError('Neste motor o modo GPU gera cenas neurais. A montagem usa CPU.')
    if tecnica=='neural':
        if modo=='cpu':raise ValueError('A técnica neural requer GPU. Selecione outra técnica explicitamente.')
        if not (env['wan']['disponivel'] or env['automatico']['apto']):
            raise ValueError('Vídeo neural indisponível. '+' '.join(env['automatico']['motivos'])+' Use fontes reais ou escolha grafismo explicitamente.')
        if len(fontes)>1:raise ValueError('Use no máximo uma foto de referência para a sequência neural.')
        for item in fontes:f.recurso(item,f.FOTOS)
    elif tecnica=='montagem':
        if not fontes:raise ValueError('A montagem exige fotos, vídeos ou cenários nativos.')
        for item in fontes:
            if item not in ('@mundo','@aneis','@voo','@vale','@acao','@duelo','@apresentador','@anime'):f.recurso(item)
    elif fontes:raise ValueError('Para incluir as fontes use montagem ou automática.')
    return tecnica

def escrever(opts,perfil,cancel):
    nome=opts.get('modelo','automatico')
    conteudo=opts.get('roteiro','').strip()
    palavras=max(6,round((opts['duracao_alvo']-1)*2.3))
    prompt=('Escreva uma narração original curta e concreta em português brasileiro sobre o tema delimitado. '
            'Somente palavras que o locutor vai dizer. Sem instruções, rubricas, números de cenas, aspas ou metalinguagem. '
            f'Use aproximadamente {palavras} palavras em estilo {perfil["genero"]}. '
            'Comece por uma imagem concreta, desenvolva e termine com uma ideia completa. '
            f'Tema delimitado <tema>{opts["ideia"]}</tema>. Referência editorial <estilo>{perfil["notas"][:400]}</estilo>.')
    if conteudo:
        return dict(roteiro=conteudo,modelo='fornecido',emocao=interpretacao._automatico(conteudo),arco='Roteiro fornecido',titulo=opts['nome'])
    nome=inteligencia.escolher(nome,False,capacidade.hardware())
    if nome.startswith('local:'):
        chave=nome.split(':')[1]
        n=min(12,max(1,math.ceil(palavras/9)))
        chaves=['frase'] if n==1 else ['abertura']+['desenvolvimento_'+str(i+1) for i in range(n-2)]+['final']
        tamanho=round(palavras/n)
        campos={k:{'type':'string','minLength':max(10,tamanho*3),'maxLength':min(250,8*tamanho+15)} for k in chaves}
        campos.update(emocao={'type':'string','enum':EMOCOES},titulo={'type':'string','maxLength':55})
        prompt=(f'Crie uma locução de {perfil["genero"]} em português do Brasil. Escreva {n} frases de {tamanho} palavras cada. '
                'Cada frase é completa e avança a ideia. Abertura sensorial, explicação concreta e final marcante. Para perguntas use instruções diretas. '
                'Não repita o enunciado. Evite metáforas vagas e personagens inventados. '
                'Exemplo de formato para o tema mar: {"abertura":"Uma onda quebra na areia e desaparece em segundos.",'
                '"desenvolvimento_1":"A energia que a trouxe percorreu milhares de quilômetros.",'
                '"final":"Até uma praia tranquila guarda a força de uma tempestade.","emocao":"calmo","titulo":"A origem das ondas"}. '
                'Agora escreva uma locução inédita com título de até cinco palavras. '
                +('Referência editorial: '+perfil['notas'][:350]+'. ' if perfil['notas'] else '')+'Tema do vídeo: '+opts['ideia'])
        prompt+=editorial.instrucao(opts)
        with inteligencia.processo(chave,cancel) as (http,_,__):
            for tentativa in range(2):
                if cancel():raise InterruptedError()
                try:
                    dados=inteligencia.inferir(http,chave,prompt,campos,max_tokens=1100)
                    partes=[dados.pop(k).strip().strip('"').strip(' ,;:') for k in chaves]
                    texto=' '.join(t if t.endswith(('.','!','?','…')) else t+'.' for t in partes)
                    total=len(texto.split())
                    eco=difflib.SequenceMatcher(None,normal(opts['ideia']),normal(texto)).ratio()
                    if (eco>.82 or len(set(partes))!=len(partes) or
                        re.search(r'\[(?:voz|emocao|emoção|pausa|interpreta)[^]]*\]|(?:^|\n)\s*(?:cena|tomada|narrador|roteiro|locutor)\s*\d*\s*[:\-]|\b(?:roteiro|roteirista|da primeira cena|português brasileiro)\b|[\u4e00-\u9fff]',texto,re.I)
                        or total>max(18,palavras*1.7) or total<palavras*.6):
                        raise ValueError('O modelo não desenvolveu a ideia na duração pedida. Tente outro modelo ou forneça um roteiro.')
                    return dict(dados,modelo=nome,roteiro=texto,arco=[interpretacao._automatico(p) for p in partes])
                except ValueError:
                    if tentativa:raise
                    prompt+=f' Refaça com {n} partes, aproximadamente {palavras} palavras no total. Somente a fala em cada trecho.'
    r=inteligencia.consultar(nome,prompt+editorial.instrucao(opts),None,cancel)
    texto=interpretacao.texto_limpo(r['roteiro'])
    return dict(roteiro=texto,modelo=nome,emocao=interpretacao._automatico(texto),arco=r['notas'],titulo=opts['nome'])

def painel(i,perfil):
    # Cartaz para textos autorais. Reserva o lado de leitura e deixa o motivo no outro terço.
    w,h=1920,1080
    if perfil['formato']=='vertical':w,h=h,w
    elif perfil['formato']=='quadrado':w=h
    y,x=np.ogrid[:h,:w]
    x=x.astype(np.float32)/w
    y=y.astype(np.float32)/h
    foco=(.72,.23) if h>w else (.81,.40+.085*np.sin(i*1.7))
    r=np.hypot((x-foco[0])*w/h,y-foco[1])
    ang=np.arctan2(y-foco[1],(x-foco[0])*w/h)
    tom=np.array(list(bytes.fromhex(perfil['cor'][1:])),np.float32)
    cor=np.array([(12,42,62),(20,42,52),(30,34,62),(26,48,56)][i%4],np.float32)
    curva=r+.022*np.sin(ang*4+i*.7)+.012*np.cos(ang*7-i)
    linha=np.power(np.maximum(0,np.cos(curva*116)),28)*np.exp(-r*2.9)
    luz=np.exp(-r*4)
    dados=(np.array([6,12,23],np.float32)+(luz*2.4+(.1+x*.36))[...,None]*cor+
           (linha*.58+.25*np.exp(-np.abs(curva-.32)*96)+.27*np.exp(-r*14))[...,None]*tom)
    img=Image.fromarray(np.clip(dados,0,255).astype('uint8'))
    d=ImageDraw.Draw(img)
    for n in range(4):
        a=n*1.35+.51*i
        px=foco[0]*w+math.cos(a)*h*.28
        py=foco[1]*h+math.sin(a)*h*.28
        d.ellipse((px-4,py-4,px+4,py+4),fill=perfil['cor'])
    with tempfile.TemporaryDirectory(prefix='travessia-painel-') as tmp:
        path=Path(tmp)/'fundo.jpg'
        img.save(path,'JPEG',quality=95)
        return midia.publicar(path,f.pasta('gerados')/('cartaz-'+f.uid()+'.jpg'))

def distribuir_falas(arquivo,duracao,n):
    palavras=projects._srt(f.recurso(arquivo,('.srt',)))
    pontos=automation.split_points([dict(duracao=3)]*n,[(w['inicio'],w['fim'],w['texto']) for w in palavras],duracao,True)
    trechos=[' '.join(w['texto'] for w in palavras if a<=(w['inicio']+w['fim'])/2<b) for a,b in zip(pontos,pontos[1:])]
    return pontos,trechos

def selecionar(fontes,falas,reordenar,cancel):
    """Só reordena as fotos. Preserva posições de vídeo e associa pelo assunto e pelo texto."""
    idx=[i for i,n in enumerate(fontes) if n not in ('@mundo','@aneis','@voo','@vale','@acao','@duelo','@apresentador','@anime') and f.recurso(n).suffix.lower() in f.FOTOS]
    pos={}
    imagens=[]
    for i in idx:
        if cancel():raise InterruptedError()
        with Image.open(f.recurso(fontes[i],f.FOTOS),formats=['PNG','WEBP','JPEG']) as img:
            if img.width*img.height>36000000:raise ValueError('Foto maior que 36 megapixels.')
            img.thumbnail((420,420))
            pic=ImageOps.exif_transpose(img).convert('RGB')
            pos[fontes[i]]=automation.visual(pic)[1]
            imagens.append(automation.vision_input(pic))
    lista=list(fontes)
    if len(idx)<2 or not reordenar:return lista,pos,'Ordem preservada'
    textos=[falas[i][:600] for i in idx]
    sim=automation.clip_similarity(imagens,textos,lambda *args:None,cancel)
    if sim is None:return lista,pos,'CLIP não instalado. Ordem preservada.'
    n=len(automation.TOPICS)
    rel=sim[:,n:].T.copy()
    sem=np.stack([automation.topics(t) for t in textos])
    rel+=.7*(sem@sim[:,:n].T)
    rel+=np.eye(len(idx))*.012
    for a,b in enumerate(automation.assignment(rel,cancel)):lista[idx[a]]=fontes[idx[b]]
    return lista,pos,'Ordem das fotos por CLIP e associação global de assuntos'

def clipes_neurais(fontes,falas,perfil,opts,pontos,progress,cancel):
    import acelerador,wan
    ref=fontes[0] if fontes else opts.get('referencia') or perfil.get('referencia_cor')
    out=[]
    # A mesma referência, o mesmo identificador visual e a mesma semente atravessam os planos.
    with acelerador.motor(lambda p,s:progress(p*.2,s),cancel):
        for i,frase in enumerate(falas):
            if cancel():raise InterruptedError()
            plano=('wide shot','medium shot','close detail','slow tracking shot')[i%4]
            texto=f'{opts["ideia"][:800]}. {perfil["notas"][:500]}. {opts.get("continuidade","")[:1000]}. {plano}. {frase[:440]}. Same subject, wardrobe and setting. No text.'
            item=wan.gerar(dict(texto=texto,referencia=ref,duracao=min(5,max(1,pontos[i+1]-pontos[i]+1.4)),
                           formato=perfil['formato'],semente=perfil['semente'],negativo='flicker, artifacts, watermark, text'),
                           lambda p,s:progress(.2+.8*(i+p)/len(falas),s),cancel)
            out.append(item['fonte'])
            if not ref and len(falas)>1:
                with tempfile.TemporaryDirectory(prefix='travessia-referencia-') as tmp:
                    from subprocess import run
                    img=Path(tmp)/'referencia.png'
                    run(midia.BASE+midia.entrada(f.recurso(out[0]),.25)+['-frames:v','1',str(img)],check=True,timeout=30,capture_output=True,creationflags=midia.FLAGS)
                    ref=midia.publicar(img,f.pasta('gerados')/('referencia-'+f.uid()+'.png'))
    return out,ref

def montar(op,perfil,autor,voz,legendas,tecnica,progress,cancel):
    fontes=op['fontes']
    tempo=voz['duracao']
    alvo=3.8 if tecnica=='neural' else min(10,max(1.6,perfil['tempo']))
    count=len(fontes) if tecnica=='montagem' else min(50,max(2 if tempo>=6 else 1,round(tempo/alvo)))
    if tecnica=='neural' and tempo>5*count:count=math.ceil(tempo/4.5)
    if count>50 or tempo+.95>180*count:raise ValueError('Divida o roteiro ou adicione mais fontes.')
    pontos,falas=distribuir_falas(legendas['legendas'],tempo,count)
    referencia=op.get('referencia')
    pos={}
    metodo=tecnica
    if tecnica=='montagem':
        fontes,pos,metodo=selecionar(fontes,falas,op['reordenar'],cancel)
    elif tecnica=='anime':
        fontes=['@anime']*count
    elif tecnica=='espaco':
        fontes=[]
        for i,trecho in enumerate(falas):
            t=normal(trecho)
            escolhido='@aneis' if re.search(r'aneis|saturno|gasoso',t) else '@mundo' if re.search(r'terra|oceano|agua|mundo',t) else ('@voo','@mundo','@aneis')[i%3]
            if fontes and escolhido==fontes[-1]:escolhido='@voo' if escolhido!='@voo' else '@mundo'
            fontes.append(escolhido)
    elif tecnica=='grafismo':
        fontes=[]
        for i in range(count):
            if cancel():raise InterruptedError()
            fontes.append(painel(i,perfil))
    else:fontes,referencia=clipes_neurais(fontes,falas,perfil,op,pontos,progress,cancel)
    fps=24
    cortes=[round(p*fps) for p in pontos]
    dur=[b-a for a,b in zip(cortes,cortes[1:])]
    dur[0]+=10
    dur[-1]+=15
    cenas=[]
    guia=[]
    for i,fonte in enumerate(fontes):
        if cancel():raise InterruptedError()
        emocao=interpretacao._automatico(falas[i])
        if emocao=='natural' and autor['emocao']!='natural':emocao=autor['emocao']
        if perfil['interpretacao']!='automatico':emocao=perfil['interpretacao']
        ritmo={'energico':('aproximar','corte'),'alegre':('lateral','luz'),'dramatico':('aproximar','preto'),
               'intimo':('foco','dissolver'),'calmo':('afastar','dissolver')}
        mov,tr=ritmo.get(emocao,(perfil['movimentos'][i%len(perfil['movimentos'])],perfil['transicao']))
        if i and mov==cenas[-1]['movimento']:mov='afastar' if mov!='afastar' else 'aproximar'
        sobre=min(10,dur[i]//3,dur[i+1]//3,180*fps-dur[i]) if tr!='corte' and i+1<count else 0
        if sobre<=0:tr='corte';sobre=0
        duracao=(dur[i]+sobre)/fps
        x,y=pos.get(fonte,(.5,.5))
        cena=dict(fonte=fonte,duracao=duracao,acabamento=op.get('acabamento',False),movimento=mov,luz=perfil['luz'],semente=perfil['semente'],
                  camera=(x,y,x,y,1,.84,0,0),transicao=tr,fusao=sobre/fps if sobre else .4)
        if fonte=='@anime':
            cena['anime']=op.get('anime') or dict(cenario=('cidade','noite','campo')[i%3])
        if tecnica=='grafismo':
            titulo=(autor['titulo'] if i==0 else ' '.join(falas[i].split()[:5]))[:52]
            cena.update(titulo=titulo.rstrip('.,;'),detalhe=f'{i+1:02d}    /    {count:02d}',luz='natural',movimento='lateral')
        if fonte not in ('@mundo','@aneis','@voo','@vale','@acao','@duelo','@apresentador','@anime') and f.recurso(fonte).suffix.lower() in f.VIDEOS:
            info=midia.sondar(f.recurso(fonte))
            if info['duracao']<duracao*.25:raise ValueError(f'Vídeo curto demais na cena {i+1}. Use um clipe mais longo ou mais cenas.')
            cena.update(som=.14,movimento='manual',velocidade=min(1,info['duracao']/duracao))
        cenas.append(cena)
        guia.append(dict(cena=i+1,emocao=emocao,trecho=falas[i][:260],movimento=cena['movimento'],transicao=tr))
    if op.get('efeitos_sonoros'):sonorizacao.aplicar(cenas,guia)
    plano=f.Filme(nome=op['nome'],formato=perfil['formato'],resolucao=op['resolucao'],fps=fps,cenas=cenas,
            referencia_cor=perfil['referencia_cor'],cor=perfil['cor'],look=perfil['look'],trilha=op.get('trilha'),voz=voz['arquivo'],
            inicio_voz=10/fps,legendas=legendas['legendas'],ambiente=op.get('ambiente'),volume_trilha=perfil['volume_trilha'],normalizar=True)
    return plano,dict(planos=guia,tecnica=tecnica,metodo=metodo,referencia=referencia,arco=autor['arco'])

def realizar(op,progress,cancel):
    import arte, tarefas, ritmo, revisao
    def faixa(a,b):return lambda p,s:progress(a+p*(b-a),s)
    env=capacidade.ambiente()
    tecnica=decidir(op['ideia'],op['fontes'],op['tecnica'],op['modo'],env)
    op=editorial.preparar(dict(op))
    if op.get('pesquisa'):
        progress(.005,'Consultando as fontes públicas solicitadas')
        op['fontes_pesquisa']=(op.get('fontes_pesquisa') or [])+editorial.pesquisar(op['pesquisa'])
    perfil=preferencias.combinar(op)
    progress(.01,'Preparando roteiro e intenção emocional')
    try:
        autor=escrever(op,perfil,cancel)
    except ValueError:
        if op.get('modelo')!='automatico' or op.get('roteiro'):raise
        usados=inteligencia.escolher('automatico',False,env['hardware'])
        outro=next((m['id'] for m in env['diretor'] if m['pronto'] and m['id']!=usados),None)
        if not outro:raise
        progress(.06,'Refazendo o texto com outro modelo local')
        autor=escrever(dict(op,modelo=outro),perfil,cancel)
        autor['segunda_opcao']=True
    if cancel():raise InterruptedError()
    fontes=op.get('fontes_pesquisa') or []
    if fontes and not op.get('roteiro') and editorial.cobertura(autor['roteiro'],fontes)['revisar']:
        progress(.07,'Reescrevendo trechos com pouca correspondência nas fontes')
        novo=dict(op,ideia='Relate somente o fato apresentado, sem explicar causas ausentes. Reutilize os termos técnicos. '+op['ideia'][:600])
        autor=escrever(novo,perfil,cancel)
        autor['reescrita_por_fontes']=True
        if editorial.cobertura(autor['roteiro'],fontes)['revisar']:
            raise ValueError('A locução gerada tem pouco apoio nas referências. Confira as fontes e forneça um roteiro revisado.')
    if op.get('critica'):
        progress(.08,'Segunda leitura com outro modelo')
        autor['critica']=editorial.criticar(op,autor,env['hardware'],cancel)
    autor['fontes']=fontes
    if fontes:
        apoio=editorial.cobertura(autor['roteiro'],fontes)
        if apoio['revisar'] and autor.get('roteiro_anterior'):
            autor['roteiro']=autor.pop('roteiro_anterior')
            autor['critica'].update(aplicada=False,aviso='Alteração recusada pela triagem de fontes.')
            apoio=editorial.cobertura(autor['roteiro'],fontes)
        autor['triagem']=apoio
    progress(.1,'Interpretando o roteiro')
    texto=autor['roteiro']
    if perfil['interpretacao']=='automatico' and not op.get('roteiro') and autor['emocao'] not in ('documental','natural'):
        trechos=re.split(r'(?<=[.!?…])\s+',texto)
        texto=' '.join('[emocao='+ (autor['emocao'] if interpretacao._automatico(t)=='natural' else 'automatico')+'] '+t for t in trechos)
    if op.get('audio_narracao'):
        voz=sonorizacao.importar(op['audio_narracao'])
    else:voz=midia.narrar(texto,op.get('ritmo',0),perfil['voz'],perfil['interpretacao'],op.get('pronuncias'))
    if op.get('duracao_exata'):sonorizacao.ajustar(voz,op['duracao_alvo'])
    if op.get('legendas_prontas'):
        legenda=sonorizacao.legendar(op['legendas_prontas'],voz)
    else:legenda=tarefas.transcrever(voz['arquivo'],faixa(.15,.23),cancel,texto,op.get('pronuncias'),voz)
    progress(.24,'Escolhendo planos, movimentos e transições')
    plano,dados=montar(op,perfil,autor,voz,legenda,tecnica,faixa(.24,.39),cancel)
    if plano.trilha and op.get('alinhar_batidas'):plano,dados['batidas']=ritmo.sincronizar(plano)
    if op.get('duracao_exata') and plano.resumo()['quadros']!=round(op['duracao_alvo']*plano.fps):
        raise ValueError('A duração final diverge da solicitada. Revise os cortes.')
    extra=dict(ficha=op.get('ficha'),fontes=autor['fontes'],voz=voz['voz'],arquivo_voz=voz['arquivo'],interpretacao=perfil['interpretacao'],genero=perfil['genero'],
               continuidade=op.get('continuidade','') or perfil['notas'],referencia=dados['referencia'],tecnica=tecnica)
    projeto=f.salvar(plano,contexto_producao=extra)['projeto']
    progress(.4,'Projeto '+projeto+' salvo. Conferindo o resultado.')
    original=projeto
    if op.get('revisao_artistica'):
        novo,rel=arte.analisar(plano,faixa(.4,.6),cancel,True,not inteligencia.externa(),extra['continuidade']+' '+texto,extra['referencia'])
        editorial.conferir(rel,op.get('ficha'))
        dados['arte']=rel
        if novo!=plano:
            projeto=f.salvar(novo,projeto)['projeto']
            plano=novo
    if op.get('revisar_movimento') and any(c.video() for c in plano.cenas):
        import movimento
        dados['movimento']=movimento.analisar(plano,cancel,faixa(.60,.67))
        novo=movimento.corrigir(plano,dados['movimento'])
        if novo!=plano:
            projeto=f.salvar(novo,projeto)['projeto']
            plano=novo
    out=tarefas.exportar(plano,dict(projeto=projeto,corrigir=True,distribuir=op.get('distribuir',False),
                reutilizar=op.get('reutilizar',True)),faixa(.68,1),cancel)
    out.update(direcao=dados,autor=autor,projeto_original=original,narracao=voz,legendas=legenda,
               alvo_s=op['duracao_alvo'],duracao_real_s=plano.resumo()['duracao'])
    if autor.get('critica',{}).get('aviso'):out['avisos'].append(autor['critica']['aviso'])
    if autor.get('triagem',{}).get('revisar'):out['avisos'].append('Confira as frases e os números sinalizados em autor.triagem. O texto fornecido foi preservado.')
    out['avisos'].extend(dados.get('movimento',{}).get('avisos',[]))
    if voz.get('silencio_final_s',0)>1.5:out['avisos'].append('Há uma pausa longa ao final. Confira a duração do texto.')
    if not legenda['alinhado']:out['avisos'].append('Confira a transcrição bruta, que não pôde ser alinhada ao roteiro.')
    if abs(out['duracao_real_s']-op['duracao_alvo'])>max(1.,op['duracao_alvo']*.2):
        out['avisos'].append('A duração acompanhou a fala e ficou a mais de 20% do alvo. Revise o roteiro ou o ritmo.')
    out['avisos'].extend(dados.get('arte',{}).get('avisos',[]))
    return out
