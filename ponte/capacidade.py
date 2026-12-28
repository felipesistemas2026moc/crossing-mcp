"""Consulta sem downloads. A classificação é explicável, com parâmetros explícitos prioritários."""
import math, os, platform, re, shutil, subprocess, tempfile, unicodedata
from pathlib import Path
from typing import Literal
import filme as f

Tipo=Literal['automatico','montagem','anime','animacao_3d','video_ia','filme_narrado','narracao','transcricao',
             'captura','bloqueio','guiado','fluidez','ritmo','revisao','distribuido','studio','continuidade','mixagem','ideia','arte','preferencias','desempenho','consulta_ia','atuacao_3d','rig_3d','redesenho','estilo_onnx','multivista']
GUIA={
 'atuacao_3d':('coreografar_3d → avaliar_atores_3d → filmar_3d → tarefa → revisar_fluidez','Comece em rascunho, câmera fixa e amostras=1. Confira apoio dos pés e contatos por ator antes de dirigir a câmera. Para combinar tomadas use combinar_movimentos_3d. Reutilize as poses com direcao cinema, ambiente floresta, ficha de elenco e som_ambiente=true.'),
 'multivista':('capturar_movimento → capturar_3d → tarefa → avaliar_atores_3d → filmar_3d','Use projeções calibradas em metros, vídeos sincronizados e a mesma ordem de atores.'),
 'rig_3d':('avaliar_atores_3d → exportar_rig_3d → tarefa','O arquivo Blender é editável. Requer dados 3D em metros. Para prévia de movimento use filmar_3d.'),
 'redesenho':('recursos_acao → redesenhar_video → tarefa → revisar_fluidez','Defina motor=comfyui, texto, semente e cortes. Contorno positivo requer ControlNet. Teste um trecho curto e preserve os parâmetros para retomar.'),
 'estilo_onnx':('recursos_acao → redesenhar_video → tarefa → revisar_fluidez','Use motor=estilo_onnx, cortes e retomar=true. Mosaic é um filtro artístico fixo em CPU, sem prompt. Valide um segundo na resolução de trabalho.'),

 'captura':('recursos_acao → capturar_movimento ou importar_poses → montar_poses → animar_poses','DWPose rastreia um ou dois corpos em vídeo. Para dados existentes use JSON OpenPose. Confira confiança, membros ocultos e identidade.'),
 'bloqueio':('poses_duelo ou importar_poses → planejar_3d → tarefa','Projeção articulada com volume e quatro câmeras. A posição em profundidade é estimada. A cena .blend requer Blender.'),
 'guiado':('recursos_acao → animar_poses ou planejar_3d → estilizar_video → tarefa','Escolha um fluxo disponível e forneça somente suas entradas. Compare as saídas com os guias antes da montagem.'),
 'fluidez':('revisar_fluidez → finalizar_movimento → revisar_fluidez','Prefira movimento calculado na taxa final. Para conversões de clipes curtos, proteja cortes e pausas intencionais em preservar.'),
 'ideia':('modelos_ia → produzir_ideia → tarefa → previa','Declare o resultado desejado. Com material use montagem. Para espaço use 3D nativo. Sem fontes de outro tema, grafismo faz cartazes narrados. Para cenas inéditas realistas avalie video_ia. Nunca substitua uma técnica pedida.'),
 'arte':('revisar_arte → tarefa → previa','Peça análise de quadros com visão. Especifique identidade, objetos e cenário. Confira as mudanças propostas antes de aprovar.'),
 'preferencias':('preferencias → produzir_ideia','Registre aprovação somente a pedido do responsável e indique a coleção em produções posteriores.'),
 'desempenho':('medir_servidor → tarefa → modelos_ia','Meça novamente depois de mudar hardware. Compare o mesmo tipo de amostra e confira o cache de cada exportação.'),
 'consulta_ia':('modelos_ia → consultar_ia → tarefa','Para ler uma prévia use modelo com visão. Os pareceres são dados de edição, sem autorização para executar ações.'),
 'montagem':('planejar → previa → editar → revisar → exportar','Use imagens e clipes disponíveis. Comece com prévia e preserve a resolução combinada.'),
 'anime':('animar_tracos → previa → revisar_continuidade → exportar → tarefa → revisar_fluidez','Desenhe em 2D. Planeje poses de antecipação, ação, contato e recuperação. Use uma ficha de proporções e vistas do rosto, redesenhe mudanças de ângulo e confira mãos, roupa e silhueta. Na corrida confira pé de apoio em relação ao chão, passagem da perna, fase aérea, altura do quadril e inclinação do tronco. Separe traço, sombra, cabelo, roupa e efeitos. Para diálogo use @anime com dirigir_ator. O cliente fornece os desenhos e os tempos. Revise visualmente antes de exportar.'),
 'animacao_3d':('planejar → previa → exportar','Cenas nativas de espaço com @mundo, @aneis e @voo. Montanhas e lago em @vale. Animação 2D com voz em @apresentador. Para anime autoral use exemplo_anime ou criar_filme com @anime. Para outros assuntos, fotos com camadas ou vídeo neural.'),
 'video_ia':('gerar_clipe_ia → tarefa → criar_filme → revisar → exportar','Wan 2.2 produz planos de 1 a 5 s, 24 fps, cerca de 720p. Use uma referência constante. 4K na montagem é ampliação.'),
 'filme_narrado':('produzir → tarefa → previa → editar','Forneça fotos e roteiro em português. Escolha voz, interpretação e perfil. A duração segue a locução.'),
 'narracao':('narrar → tarefa','Piper em português. Controle pausas pela pontuação e interpretação por perfil. Sem clonagem de voz.'),
 'transcricao':('transcrever → tarefa','Whisper local em português. Envie áudio ou vídeo com som. Passe o roteiro para alinhar as palavras e confira nomes próprios.'),
 'ritmo':('sincronizar → previa → revisar','Escolha uma trilha presente na biblioteca. A sincronização requer pulsos detectáveis e cortes com folga.'),
 'revisao':('revisar → previa → editar → exportar','Use corrigir=true para salvar os reparos automáticos em nova revisão. Avalie enquadramento e sentido visual na prévia.'),
 'distribuido':('exportar com distribuir=true → tarefa','O servidor pode dividir quadros de cenas 3D com um colaborador voluntário por SSH. Sem colaborador, ele conclui sozinho.'),
 'studio':('render_studio → tarefa','Use o arquivo ZIP de projeto do Studio 14. Faça um rascunho antes da entrega final.'),
 'continuidade':('salvar_estilo → estilos → planejar','Guarde paleta, referência de cor, iluminação, voz, notas e semente. Revise identidade e continuidade entre cenas.'),
 'mixagem':('editar → revisar → exportar','Gere as faixas no cliente, use importar_midia e mixar_som para versões diferentes sem recodificar o vídeo. Use trilha, ambiente e efeitos de cena. Ative ducking para destacar a voz e normalizar para nivelar o conjunto.')
}

def _ler(p):
    try:return Path(p).read_text(errors='replace').strip()
    except OSError:return ''

def hardware():
    cpu=platform.processor()
    ram=livre=None
    n=os.cpu_count() or 1
    if sys_linux():
        n=len(os.sched_getaffinity(0))
        info=dict(re.findall(r'^(\w+):\s+(\d+)',_ler('/proc/meminfo'),re.M))
        ram=int(info.get('MemTotal',0))//1024
        livre=int(info.get('MemAvailable',0))//1024
        m=re.search(r'^model name\s*:\s*(.+)',_ler('/proc/cpuinfo'),re.M)
        if m:cpu=m[1]
        cg=Path('/sys/fs/cgroup')
        teto=_ler(cg/'memory.max')
        uso=_ler(cg/'memory.current')
        if teto.isdigit() and uso.isdigit():
            ram=min(ram,int(teto)//1048576)
            livre=min(livre,max(0,int(teto)-int(uso))//1048576)
        quota=_ler(cg/'cpu.max').split()
        if len(quota)==2 and quota[0].isdigit() and int(quota[1]):
            n=min(n,max(1,int(quota[0])//int(quota[1])))
    elif os.name=='nt':
        import ctypes
        mem=(ctypes.c_ulonglong*8)()
        mem[0]=64
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            ram,livre=mem[1]//1048576,mem[2]//1048576
    gpus=[]
    if shutil.which('nvidia-smi'):
        try:
            rows=subprocess.check_output(['nvidia-smi','--query-gpu=index,name,memory.total,memory.free,compute_cap,driver_version',
                 '--format=csv,noheader,nounits'],timeout=3,stderr=subprocess.DEVNULL,text=True,
                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            for row in rows.splitlines():
                i,nome,total,free,cap,driver=[v.strip() for v in row.split(',')]
                gpus.append(dict(id=int(i),nome=nome,fabricante='NVIDIA',vram_mib=int(total),livre_mib=int(free),
                                 arquitetura=cap,driver=driver))
        except (OSError,subprocess.SubprocessError,ValueError):pass
    for p in Path('/sys/class/drm').glob('card[0-9]*/device') if sys_linux() else ():
        if _ler(p/'vendor')=='0x1002':
            v=_ler(p/'mem_info_vram_total')
            gpus.append(dict(fabricante='AMD',nome='Radeon '+_ler(p/'device'),vram_mib=int(v)//1048576 if v.isdigit() else None))
    local=f.HOME
    while not local.is_dir() and local.parent!=local:local=local.parent
    disco=shutil.disk_usage(local).free//1048576
    return dict(sistema=platform.system(),arquitetura=platform.machine(),cpu=cpu,threads=n,ram_mib=ram,
                ram_livre_mib=livre,gpus=gpus,disco_livre_mib=disco,
                temporario_livre_mib=shutil.disk_usage(tempfile.gettempdir()).free//1048576)

def sys_linux():
    return platform.system()=='Linux'

def ambiente():
    import wan, acelerador, midia, inteligencia
    from desktop import speech
    try:
        import distribuir
        par=distribuir.ativo()
    except (ImportError,OSError):par=False
    hw=hardware()
    motor=wan.diagnostico()
    vozes=[] if f.voz_cliente() else midia.vozes()
    return dict(hardware=hw,wan=motor,automatico=acelerador.diagnostico(hw),vozes=vozes,voz_cliente=f.voz_cliente(),
                diretor=inteligencia.lista(hw),medicao=inteligencia.perfil(hw),
                voz_feminina_pt_br='Helena' if any('helena' in v.lower() for v in vozes) else None,
                whisper=speech.has_whisper(),colaborador=par,
                camadas=all((speech.MODELS/n).is_file() for n in ('u2netp.onnx','lama_fp32.onnx')))

def tipos(texto):
    t=unicodedata.normalize('NFKD',texto.casefold()).encode('ascii','ignore').decode()
    # "Sem modelagem 3D" and "no 3D" specify the desired medium, not a 3D job.
    t=re.sub(r'\bno\s+3d\b','2d',t) if re.search(r'\b(fight|drawn|animation|battle|draw|choreograph)\b',t) else t
    t=re.sub(r'\b(?:sem|nao|without|not|avoid|evite|nada de)\s+(?:(?:usar|utilizar|use|quero|o|a|de|do|essa|essas|tecnologias?|modelagem|modelos?|bonecos?|animacao|render|using|any|models?|modeling)\s+){0,5}(?:3d|tridimensional|blender)\b','2d',t)
    regras=[
     ('ideia',r'\b(ideia|automatico|autonomo|produza|produzir|crie|criar)\b.*(video|filme|documentario)|video.*(ideia|automatico|autonomo)'),
     ('arte',r'artistica|visual.*cena|continuidade visual'),('preferencias',r'preferencia|aprovacao|aprender'),
     ('desempenho',r'desempenho|benchmark|medir servidor'),('consulta_ia',r'consultar (modelo|ia)'),
     ('video_ia',r'\bwan\b|fotorreal|hiper.?real|texto (para|em) video|video (realista|neural|por ia)|ger(ar|e|acao).{0,40}(do zero|realist|sem (foto|imagem)|com ia|a partir de texto)|text.to.video|image.to.video|runway'),
     ('captura',r'dwpose|openpose|captur\w* (de |o )?movimento|mocap|motion capture|extrair pose'),
     ('bloqueio',r'\bblender\b|blockout|pre.?visualizacao 3d|mapa de profundidade|bloqueio 3d'),
     ('guiado',r'\bvace\b|wan[ -]?animate|controlnet|cameractrl|toon.?crafter|\blora\b|estilizar video'),
     ('fluidez',r'interpolacao|fluxo optico|optical flow|fluidez|hitstop|smear'),
     ('anime',r'\bfight\b|\banime\b|animacao 2d|desenho animado|sprite|manga animado|duelo|luta|combate|sword fight|anime battle|animar (?:uma? )?(?:imagem|desenho|png|foto)|animate (?:an? )?(?:image|drawing|photo)'),
     ('animacao_3d',r'\b3d\b|planeta|galaxia|espaco sideral|universo|orbita'),
     ('filme_narrado',r'(filme|video|fotos?|imagens?|documentario).*(narra|voz|locu)|narra.*(foto|imagem|video)'),
     ('narracao',r'narr|locu|voz|fala|dublag'),('transcricao',r'transcri|transcre|legend|srt'),
     ('ritmo',r'batida|puls(o|ac)|sincroniz.*(trilha|musica)|ritmo'),
     ('revisao',r'revis|defeito|corrigir|verific'),('distribuido',r'distribu|colabor'),
     ('studio',r'\bstudio\s*14\b|\b(?:importar|pacote|projeto)\s+(?:do\s+)?studio\b|\brender_studio\b|\.zip\b'),('continuidade',r'estilo|continuidade|identidade visual'),
     ('mixagem',r'mixag|mixar|trilha|efeito sonoro|musica|som ambiente|sonoplastia|soundtrack|sound effect|ducking|lufs|mix audio'),
     ('montagem',r'montagem|corte|transic|edi(cao|t)|junt|export')]
    nomes=[k for k,p in regras if re.search(p,t)]
    if 'guiado' in nomes and 'video_ia' in nomes:nomes.remove('video_ia')
    # Specific production operations outrank ambiguous style, editor and export keywords.
    rig=bool(re.search(r'\brig(?:ging)?\b|exportar_rig_3d|esqueleto editavel',t))
    multi=bool(re.search(r'multivista|multi.?view|capturar_3d|triangula|captura (?:corporal )?3d',t))
    atuar=bool(re.search(r'coreograf|choreograph|filmar_3d|avaliar_atores_3d|\bluta\w*\b|combate|\bfight\w*\b|personage\w* (?:em )?3d|atores? (?:em )?3d|3d (?:character|actor)',t))
    desenho=bool(re.search(r'\b(?:anime|2d|sakuga)\b|sprite|desenho (?:animado|em movimento)|tracos? (?:de |em )?anime|duelo de espadas|hand[ -]?drawn|cel animation|animar_tracos',t))
    if (re.search(r'\b(?:png|sprite|transparen\w*|personagens?|characters?)\b',t)
            and re.search(r'\b(?:duelo|luta|fight|battle|combate|vs)\b',t)):
        desenho=True
    if desenho and not re.search(r'\b3d\b|tridimensional|_3d\b|\bblender\b',t) and not multi and not rig:
        atuar=False
        if 'anime' not in nomes:nomes.append('anime')
        if 'ideia' in nomes and 'ideia' not in t:nomes.remove('ideia')
    mosaic=bool(re.search(r'\bmosaic\b|estilo[_ ]onnx',t))
    redraw=bool(re.search(r'redesenh|redraw|quadro a quadro.*comfyui',t))
    if rig or multi or atuar:
        if 'animacao_3d' in nomes:nomes.remove('animacao_3d')
        if rig and 'bloqueio' in nomes and not re.search('blockout|planejar_3d|profundidade',t):nomes.remove('bloqueio')
        if 'anime' in nomes and not re.search('sprite|animar (?:uma )?imagem|grade de poses|espada|duelo',t):nomes.remove('anime')
        if multi:nomes.append('multivista')
        if atuar and not multi:nomes.append('atuacao_3d')
        if rig:nomes.append('rig_3d')
    if mosaic or redraw:
        if 'continuidade' in nomes and not re.search('continuidade|identidade|salvar_estilo',t):nomes.remove('continuidade')
        if mosaic:nomes.append('estilo_onnx')
        if not mosaic or re.search('comfyui|controlnet',t):
            nomes.append('redesenho')
            if 'guiado' in nomes and not re.search('lora|toon.?crafter|cameractrl|vace|wan',t):nomes.remove('guiado')
    if rig or multi or atuar or mosaic or redraw:
        if 'montagem' in nomes and not re.search('montagem|corte|transic|junt|mp4',t):nomes.remove('montagem')
        if 'ideia' in nomes and 'ideia' not in t:nomes.remove('ideia')
    if re.search(r'supernova|buraco negro|black hole|acre[sc]|accretion|estrela turbulenta|sat[eé]lite|velocidade da luz|voo_luz|fusao nuclear|promin[eê]ncia solar',t):
        nomes=[x for x in nomes if x not in ('ideia','montagem','animacao_3d')]
        nomes.insert(0,'animacao_3d')
    return nomes or ['montagem']

def espaco(hw,duracao,resolucao,fps):
    w,h=f.PRESETS[resolucao]
    # Estimativa conservadora para MP4, mix PCM e temporários. Não é reserva nem benchmark.
    estimativa=round(96+duracao*(.58+w*h*fps*.25/(8*1048576)))
    return dict(estimativa_mib=estimativa,
                suficiente=min(hw['disco_livre_mib'],hw['temporario_livre_mib'])>=estimativa,
                quadros=round(duracao*fps),megapixels=round(w*h*fps*duracao/1e6))

def avaliar(pedido='',tipo='automatico',duracao=10,resolucao='fullhd',fps=24,arquivos=None,projeto=None,env=None,tarefa_piloto=None):
    if not .1<=duracao<=1800 or len(pedido)>6000 or len(arquivos or [])>150:raise ValueError('Até 30 min, 6.000 caracteres e 150 arquivos.')
    fontes=list(arquivos or [])
    if projeto:
        p=f.abrir(projeto)[0]
        duracao,resolucao,fps=p.resumo()['duracao'],p.resolucao,p.fps
        fontes += [c.fonte for c in p.cenas]+[a for a in (p.trilha,p.voz,p.ambiente) if a]
    alvos=tipos(pedido) if tipo=='automatico' else [tipo]
    partitura_2d = bool((projeto and any(c.gesto for c in p.cenas))
                        or re.search(r'(?i)animar_coreografia|@gesto|(?:partitura|coreografia|choreography|motion score) 2d|2d (?:choreography|motion score)',pedido))
    if tipo=='automatico' and partitura_2d:
        alvos=['anime']
    if tipo=='automatico' and ((projeto and any(c.personagens for c in p.cenas) and not pedido.strip()) or
            (sum(x.lower().endswith(('.png','.webp')) for x in fontes)>=2 and re.search('(?i)duelo|luta|fight|combate|battle| vs ',pedido) and not re.search('(?i)3d|blender|wan|neural',pedido))):
        alvos=['anime']
    if projeto and tipo=='automatico' and any(c.plano for c in p.cenas) and not pedido.strip():
        alvos=list(dict.fromkeys('anime' if c.plano.tipo=='anime' else 'animacao_3d' for c in p.cenas if c.plano))
    if projeto and tipo=='automatico' and any(c.fonte=='@tracos' for c in p.cenas) and not pedido.strip():
        alvos=['anime']
    if tipo=='automatico' and re.search(r'\b(feminina|helena|narradora)\b',pedido,re.I) and 'narracao' not in alvos:
        alvos.append('narracao')
    if env is None:
        env=ambiente()
        if set(alvos).intersection(('captura','guiado','bloqueio','rig_3d','multivista')):
            import captura,bloqueio,neural
            if 'captura' in alvos or 'multivista' in alvos:env['captura']=captura.diagnostico()
            if 'bloqueio' in alvos or 'rig_3d' in alvos:env['bloqueio']=bloqueio.diagnostico()
            if 'guiado' in alvos:env['guiado']=neural.diagnostico()
        if 'estilo_onnx' in alvos or 'redesenho' in alvos:
            import redesenho
            if 'estilo_onnx' in alvos:env['estilo_onnx']=redesenho.diagnostico_onnx()
            if 'redesenho' in alvos:env['redesenho']=redesenho.diagnostico()
    hw=env['hardware']
    carga=espaco(hw,duracao,resolucao,fps)
    invalidos=[]
    ext=[]
    for nome in fontes:
        if nome in ('@plano','@tracos','@aneis','@mundo','@voo','@vale','@acao','@duelo','@mocap','@gesto','@desenho','@apresentador','@anime'):continue
        try:ext.append(f.recurso(nome,f.FOTOS+f.VIDEOS+f.AUDIOS+('.srt','.zip','.json')).suffix.lower())
        except ValueError:invalidos.append(nome[:220])
    from planejamento import orientar,consolidar
    etapas=[]
    for chave in alvos:
        fluxo,dica=GUIA[chave]
        bloqueios=[]
        cond=[]
        perfil,parametros=orientar(chave,alvos,env,ext,bloqueios,cond,pedido,carga,resolucao,fps)
        if chave=='anime':
            dica+=' Para PNG isolado use animar_imagem com DWPose ou juntas COCO18. Para uma grade de desenhos, informe colunas, linhas e ritmo. Use montar_dialogo para falas individuais e revisar_continuidade para comparar capítulos.'
            if any(e in f.FOTOS for e in ext):
                fluxo='animar_tracos ou animar_imagem → previa → revisar_continuidade → exportar → tarefa → revisar_fluidez'
                dica+=' Mosaicos com ângulos, fundos ou cortes diferentes servem de referência. Use como grade apenas desenhos registrados, com poses alinhadas e transparência.'
            if projeto and any(c.fonte in ('@tracos','@duelo','@mocap','@gesto') for c in p.cenas):
                fluxo='previa → revisar_continuidade → exportar → tarefa → revisar_fluidez'
            if (re.search(r'(?i)duelo|luta|combate|fight|battle| vs ',pedido) and
                    (re.search(r'(?i)png|personage|elenco|character|custom|atores|transparen',pedido) or any(e in f.FOTOS for e in ext))):
                fluxo='preparar_duelo → importar_midia → validar_elenco → criar_duelo → previa → revisar → exportar → tarefa'
                dica='Para dois atores use personagens com nome e imagem do PNG transparente de cada um. Se não conseguir preparar o elenco, pare e informe a causa. Nunca escolha exemplos automaticamente. Use sonorizar_duelo para sincronizar variações de efeitos.'
                if not projeto and sum(e in f.FOTOS for e in ext)<2:
                    cond.append('Envie as duas artes com importar_midia e valide os personagens antes de criar_duelo.')
        if (chave=='animacao_3d' and ((projeto and any(c.plano for c in p.cenas)) or re.search('(?i)supernova|buraco negro|black hole|disco de acre|accretion|estrela|orbita|órbita|sat[eé]lite|velocidade da luz|voo_luz|fus[aã]o nuclear|promin[eê]ncia',pedido))) or (chave=='anime' and re.search(r'(?i)poder|magia|camadas|jutsu|cen[aá]rio|floresta|morph|supernova|c[oô]rvo|efeitos|fire|forest|magic|powers',pedido)):
            fluxo='catalogo_cenas → importar_midia → criar_sequencia → previa → revisar → exportar → tarefa'
            dica='Declare cada recurso em exigencias, use validar_apenas=true e interrompa se faltar algum. Espaço é ilustração procedural. Para anime envie fundo e PNG transparente por camada. Nunca recupere com um slide, arena ou personagem genérico.'
            if chave=='anime':
                cond=[x for x in cond if 'criar_duelo' not in x]
                if not projeto and sum(e in f.FOTOS for e in ext)<2:cond.append('Forneça cenário e desenhos em camadas antes da produção.')
        if chave=='anime' and projeto and any(c.plano for c in p.cenas):
            fluxo='previa → revisar_continuidade → revisar → exportar → tarefa → revisar_fluidez'
        if chave=='anime' and partitura_2d:
            fluxo='animar_coreografia → previa → revisar → exportar → tarefa → revisar_fluidez'
            dica=('Use modelo confronto ou impulso, partitura, poses de capturar_movimento ou reutilizar_projeto. '
                  'Escolha o elenco explicitamente. Cada PNG individual requer espada=false. Confira contatos e apoios.')
            cond=[x for x in cond if 'criar_duelo' not in x and 'cenário e desenhos' not in x]
        if chave=='mixagem':
            fluxo='importar_midia → mixar_som → ouvir_trecho'
            if not set(ext).intersection(f.VIDEOS) and not {'montagem','video_ia','atuacao_3d','multivista','redesenho','estilo_onnx','anime'}.intersection(alvos):
                cond.append('Forneça MP4 e as faixas separadas para mixar_som.')
            if 'transcricao' in alvos:dica+=' Transcreva a voz isolada e revise o SRT antes de misturar as demais faixas.'
        if chave=='animacao_3d':dica+=' Para ensaios de pose use planejar_3d. Com Blender disponível, cinema=true cria uma prova curta de iluminação.'
        if chave=='video_ia':dica+=' Para animar uma imagem chame recomendar_fluxo com os arquivos do pedido. Só inicie estilizar_video com o fluxo liberado.'
        externa=env.get('voz_cliente',False)
        if externa and chave in ('narracao','filme_narrado','ideia'):
            if not any(e in f.AUDIOS for e in ext):cond.append('Forneça uma gravação ou voz criada pelo cliente em audio_narracao.')
            fluxo='produzir_ideia → tarefa → previa'
            dica='Importe a voz do cliente. Use legendas_prontas para uma legenda SRT revisada.'
        elif chave=='ideia' and not env['vozes']:cond.append('Forneça audio_narracao ou instale uma voz.')
        elif chave in ('narracao','filme_narrado') and not env['vozes']:bloqueios.append('Sem voz instalada.')
        if chave in ('arte','ideia','consulta_ia'):
            disponiveis=[m for m in env.get('diretor',[]) if m['pronto'] and (chave!='arte' or m['visao'])]
            import inteligencia
            if inteligencia.externa():
                dica='A IA conectada escreve o roteiro e revisa a prévia. Envie roteiro e audio_narracao.'
                if chave=='consulta_ia':bloqueios.append('Consultas a roteiristas do servidor desativadas.')
            elif not disponiveis:cond.append('Sem modelo local elegível. Consulte o catálogo. Para a ideia forneça o roteiro ou um conector disponível.')
            else:
                import inteligencia
                dica+=' Modelo sugerido '+inteligencia.escolher('automatico',chave=='arte',hw)+'.'
            if chave=='ideia' and not fontes and 'video_ia' not in alvos and 'animacao_3d' not in alvos and 'anime' not in alvos:
                cond.append('Sem fontes, para assuntos fora do espaço será usado grafismo com textos. Confira se corresponde à ideia.')
        if chave=='ideia' and (not 3<=duracao<=120 or len(fontes)>50):
            bloqueios.append('A produção de uma ideia aceita alvo de 3 a 120 segundos e até 50 fontes. Planeje partes para durações maiores.')
        if chave=='ideia' and 'video_ia' not in alvos and 'video_ia' in tipos(pedido) and not (env['wan']['disponivel'] or env['automatico']['apto']):
            bloqueios.append('O pedido exige geração neural sem GPU disponível. Avalie video_ia para detalhes.')
        if not externa and chave in ('narracao','filme_narrado') and re.search(r'\b(feminina|helena|narradora)\b',pedido,re.I):
            if not env.get('voz_feminina_pt_br'):bloqueios.append('Helena indisponível. Verifique o catálogo de vozes.')
            else:dica+=' Selecione voz="Helena" em português brasileiro.'
        if chave=='ideia' and not env['whisper']:cond.append('Forneça audio_narracao e legendas_prontas ou instale Whisper.')
        if chave=='filme_narrado' and externa and not env['whisper'] and '.srt' not in ext:cond.append('Inclua legendas_prontas.')
        if (chave=='transcricao' or (chave=='filme_narrado' and not externa)) and not env['whisper']:bloqueios.append('Whisper indisponível.')
        if chave=='captura':
            if re.search('(?i)estud|biblioteca|133|dedo|close|refer[eê]ncia',pedido):
                fluxo='importar_midia → estudar_movimento → tarefa → consultar_movimentos → montar_poses → animar_poses'
                dica='Vídeo autorizado de corpo inteiro ou janela para um close. Valide grupos, cobertura e cortes antes de transferir os dados.'
            if '.json' not in ext:
                if not env.get('captura',{}).get('disponivel'):bloqueios.append('Instale o perfil movimento para extrair poses ou forneça JSON OpenPose.')
                if not set(ext).intersection(('.mov','.mp4')):cond.append('Forneça MP4 ou MOV autorizado.')
                if duracao>30:cond.append('Separe o vídeo em trechos de até 30 s.')
        if chave=='bloqueio':
            if 'blender' in pedido.lower() and not env.get('bloqueio',{}).get('blender'):
                bloqueios.append('Configure CROSSING_BLENDER com o executável do Blender para gerar .blend.')
            if '.json' not in ext:cond.append('Escolha poses_duelo, capturar_movimento ou importar_poses.')
        if chave=='guiado':
            cat=env.get('guiado',{})
            consulta=re.sub('[^a-z0-9]','',pedido.lower())
            famil=[x for x in ('wananimate','vace','tooncrafter','controlnet','cameractrl') if x in consulta]
            fluxos=[x for x in cat.get('fluxos',[]) if not famil or any(g in x['modelo'].replace('-','') for g in famil)]
            if not any(x['disponivel'] for x in fluxos):
                if any(x.get('instalado') for x in fluxos):
                    cond.append('Teste com experimentar=true. A estimativa de memória é informativa.')
                else:bloqueios.append('Fluxo neural indisponível. Confira conexão, nós e pesos em recursos_acao.')
            for familia in famil:
                if not any((x['disponivel'] or x.get('instalado')) and familia in x['modelo'].replace('-','') for x in fluxos):
                    bloqueios.append('Família indisponível — '+familia)
            if 'lora' in consulta and not any(l['disponivel'] for l in cat.get('loras',[])):bloqueios.append('Sem LoRA autorizada e disponível.')
            cond.append('Confira a entrada, o número de quadros e a resolução específicos do fluxo.')
        if chave=='fluidez' and not set(ext).intersection(f.VIDEOS):cond.append('Forneça o vídeo pronto para a revisão ou use hitstop no duelo.')
        if chave=='video_ia':
            if not env['wan']['disponivel']:
                if os.getenv('CROSSING_REMOTO')=='1':bloqueios.append('Wan indisponível no nó privado. Somente o operador pode configurar o motor.')
                elif env['automatico']['apto']:cond.append(env['automatico']['proximo_passo'])
                else:bloqueios.extend(env['automatico']['motivos'])
            if duracao>5:cond.append(f'Divida em {math.ceil(duracao/5)} ou mais planos e monte o resultado.')
            if duracao<1:cond.append('Gere pelo menos 1 s e corte na montagem.')
            if resolucao in ('fullhd','4k') or fps!=24:cond.append('A resolução ou os fps de entrega excedem o formato nativo. Confirme conversão.')
            if bloqueios:dica+=' Ofereça montagem com fotos, clipes existentes ou os cenários espaciais nativos. Aguarde a escolha.'
        if chave=='distribuido' and not env['colaborador']:cond.append('Nenhum colaborador conectado. O Linux pode processar sozinho.')
        if chave=='animacao_3d' and 'bloqueio' not in alvos and 'criar_sequencia' not in fluxo and not re.search('mundo|planet|espaço|estrel|universo|aneis|anéis|voo|órbita|galáxia|montanha|vale|lago',pedido,re.I):
            cond.append('Verifique o tema. O 3D nativo oferece espaço e paisagem de montanha com lago.')
        precisa={'transcricao':(f.AUDIOS+f.VIDEOS,'áudio ou vídeo com som'),'filme_narrado':(f.FOTOS,'fotos e roteiro'),
                 'studio':(('.zip',),'ZIP do Studio 14'),'ritmo':(f.AUDIOS,'trilha musical')}
        if chave in precisa and not set(ext).intersection(precisa[chave][0]):cond.append('Forneça '+precisa[chave][1]+'.')
        if chave=='montagem' and not fontes:cond.append('Selecione fontes disponíveis ou um projeto. Para criar imagens em movimento do zero avalie video_ia.')
        if chave in ('montagem','anime','animacao_3d','filme_narrado','studio','video_ia','ideia','atuacao_3d','multivista','estilo_onnx','redesenho','rig_3d'):
            if not carga['suficiente']:cond.append('Espaço abaixo da estimativa. Verifique antes de exportar.')
            if resolucao=='4k' or fps>30 or duracao>120:cond.append('Faça prévia e um teste curto antes da exportação pesada.')
        if hw['ram_livre_mib'] is not None and hw['ram_livre_mib']<1024:cond.append('Pouca RAM livre. Aguarde e consulte novamente.')
        etapas.append(dict(tipo=chave,estado='indisponivel' if bloqueios else 'condicional' if cond else 'viavel',
            impedimentos=bloqueios,condicoes=cond,fluxo=fluxo,recomendacao=dica,perfil=perfil,parametros=parametros))
    execucao=consolidar(etapas,carga,hw,invalidos)
    if tarefa_piloto:
        from planejamento import estimar
        carga['tempo_etapa']=estimar(tarefa_piloto,etapas,carga,resolucao)
    return dict(estado='indisponivel' if invalidos or any(e['impedimentos'] for e in etapas) else
                'condicional' if any(e['condicoes'] for e in etapas) else 'viavel',
                etapas=etapas,execucao=execucao,arquivos_invalidos=invalidos,ambiente=env,duracao=duracao,resolucao=resolucao,fps=fps,
                carga_estimada=carga,criterio='Triagem por palavras e parâmetros. Avalie também o conteúdo e as limitações. SEM substituição automática. Não é garantia de desempenho.')
