"""Tools for performing, inspecting, lighting and rendering an original 3D scene."""
from contextlib import ExitStack
from pathlib import Path
from typing import Literal
import json
import tempfile
from pydantic import Field
import filme as f
import tarefas
import diretor3d
from elenco3d import Ativacao, Perfil, Espetaculo


class Golpe(f.Dados):
    segundo:float=Field(ge=.55,le=29.2,description='Ápice em segundos, após a preparação.')
    ator:Literal[0,1]
    acao:Literal['jab','direto','gancho','chute','giratorio','voadora','joelhada','uppercut','cotovelada','rasteira','martelo','espada',
                 'estocada','tecnica','corrida','salto','mortal','estrela','arremesso','aereo']
    x:float|None=Field(None,ge=-30,le=30)
    z:float|None=Field(None,ge=-30,le=30)
    rumo:float|None=Field(None,ge=-360,le=360)
    altura:float|None=Field(None,ge=0,le=10)
    resposta:Literal['contato','bloqueio','esquiva','esquerda','direita','recuo','queda','rolamento']='contato'
    intensidade:float=Field(default=1,ge=.5,le=1.5)


class Plano(f.Dados):
    segundo:float=Field(default=0,ge=0,le=120)
    alvo:Literal['mundo','dupla','pelvis','head','chest','wrist_l','wrist_r','ankle_l','ankle_r']='mundo'
    centro:tuple[float,float,float]=(0.,1.,0.)
    ator:Literal[0,1]=0
    distancia:float=Field(default=5.6,ge=.21,le=200)
    azimute:float=Field(default=8,ge=-360,le=360)
    elevacao:float=Field(default=4,ge=-88,le=88)
    giro:float=Field(default=0,ge=-180,le=180)
    lente:float=Field(default=39,ge=10,le=280,description='Milímetros. Sensor horizontal de 36 mm.')
    corte:bool=False


class Expressao3D(f.Dados):
    segundo:float=Field(ge=0,le=120)
    ator:Literal[0,1]
    sobrancelhas:f.Ponto|None=None
    boca:f.Ponto|None=None
    piscar:f.Ponto|None=None
    olhar_x:float|None=Field(default=None,ge=-1,le=1)
    olhar_y:float|None=Field(default=None,ge=-1,le=1)
    sorriso:float|None=Field(default=None,ge=-1,le=1)
    virar:float|None=Field(default=None,ge=-1.4,le=1.4)
    inclinar:float|None=Field(default=None,ge=-.8,le=.8)


class Objeto(f.Dados):
    centro:tuple[float,float,float]
    velocidade:tuple[float,float,float]=(0.,0.,0.)
    raio:float=Field(default=.16,ge=.04,le=.6)
    massa:float=Field(default=.5,ge=.035,le=50)
    cor:f.Cor='#e84f32'


def _save(data):
    import captura3d
    clean=captura3d.validar(data)
    output=f.pasta('gerados')/('corpo-'+f.uid()+'.json')
    raw=json.dumps(dict(versao=1,**clean),separators=(',',':'),allow_nan=False).encode()
    if len(raw)>16*1024**2:raise ValueError('Divida o plano em segmentos de até 16 MiB.')
    metrics=captura3d.avaliar(data)
    with output.open('xb') as file:file.write(raw)
    return dict(fonte='gerados/'+output.name,avaliacao=metrics,eventos=clean['eventos'],
                captura=data.get('captura'),proxima_ferramenta='filmar_3d')


def coreografar_3d(golpes:list[Golpe]|None=None,fps:int=30,sequencia:Literal['perseguicao','contragolpe','emboscada']|None=None)->dict:
    """Cria uma luta 3D em metros, sem câmera. Use sequencia emboscada para 10 s com selo, esquiva e contra-ataque. Envie filmagem a filmar_3d para usar elenco, som e câmera sugeridos. Para outra sequência, use até 24 golpes com centro x/z, rumo em graus e altura do apoio em metros. Reserve 0,55 s entre ápices, 0,8 s em acrobacias e 1,2 s em corrida. Sem parâmetros usa o estudo de 6 s. Use fonte em filmar_3d."""
    import luta3d
    if sequencia is not None:
        if golpes is not None:raise ValueError('Use golpes ou sequencia.')
        if sequencia=='emboscada':
            import batidas3d
            out=_save(batidas3d.criar(fps))
            out['filmagem']=dict(poses=out['fonte'],ambiente='floresta',direcao='combate',
                                resolucao='hd',semente=2026,vento=1.35,som_ambiente=True,impacto=.72,smear=.84,
                                elenco=[dict(nome='Nami',traje='armadura',cabelo='longo',
                                    acessorio='mascara',arma='kunai',paleta=dict(base='#1c2d4a',luz='#356475',
                                    tecido='#c43825',detalhe='#ffcd7b',cabelo='#e2edf0')),
                                    dict(nome='Kael',traje='manto',cabelo='coque',temperamento='feroz',
                                    paleta=dict(base='#26172c',luz='#53263d',tecido='#73233c',detalhe='#ffc376',cabelo='#18102b'))])
            return out
        golpes=[Golpe(**g) for g in diretor3d.ensaio(sequencia)]
    return _save(luta3d.criar(fps,golpes))


def combinar_movimentos_3d(fontes:list[f.Arquivo],transicao:float=.2,busca:float=.4)->dict:
    """Combina 2–8 tomadas 3D com mesmo elenco e fps, escolhendo poses compatíveis nas extremidades. Tempos em segundos."""
    import movimentos3d
    return _save(movimentos3d.combinar(fontes,transicao,busca))


def salvar_elenco_3d(elenco:list[Perfil])->dict:
    """Grava uma ficha de figurinos, temperamentos e poderes para reutilizar em filmar_3d ou exportar_rig_3d."""
    return diretor3d.salvar_elenco_3d(elenco)


def planejar_camera_3d(poses:f.Arquivo,direcao:Literal['cinema','orbita','combate']='cinema')->dict:
    """Planeja cortes, altura, lente e acompanhamento. combate intercala câmera baixa, contato e reação quando há impactos espaçados. Edite camera ou reutilize direcao em filmar_3d."""
    import captura3d
    return diretor3d.dirigir(captura3d.importar(poses),direcao)


def capturar_3d(poses:list[f.Arquivo],projecoes:list[list[list[float]]],erro_max_px:float=6.,
                lacuna:int=3,confianca_min:f.Ponto=.3)->dict:
    """Triangula 2 a 8 guias COCO18 sincronizados. Use capturar_movimento por vídeo, mesma ordem de atores, matrizes 3x4 calibradas em pixels e metros, Y para cima. Acompanhe tarefa."""
    import captura3d
    if not 2<=len(poses)<=8:raise ValueError('Informe duas a oito câmeras.')
    captura3d._matrizes(projecoes,len(poses))
    for path in poses:f.recurso(path,('.json',))
    return tarefas.iniciar('multivista',dict(poses=poses,projecoes=projecoes,erro_max_px=erro_max_px,
                                           lacuna=lacuna,confianca_min=confianca_min))


def avaliar_atores_3d(poses:f.Arquivo)->dict:
    """Analisa cada ator no espaço 3D, sem atribuir à câmera o movimento corporal. Aceita esqueleto externo em metros e saídas de coreografar_3d e capturar_3d."""
    import captura3d
    return captura3d.avaliar(captura3d.importar(poses))


def _prepare(poses,expressoes,vento):
    import captura3d
    frames=captura3d.importar(poses)
    if len(expressoes or [])>900:raise ValueError('Use até 900 chaves faciais por plano.')
    face=sorted((Expressao3D.model_validate(e).model_dump(exclude_none=True) for e in expressoes or []),
                key=lambda e:e['segundo'])
    if len({(k['ator'],k['segundo']) for k in face})!=len(face):
        raise ValueError('Combine controles faciais do mesmo ator e instante em uma chave.')
    if any(e['ator']>=len(frames['quadros'][0]) or e['segundo']>len(frames['quadros'])/frames['fps'] for e in face):
        raise ValueError('Chave facial fora do elenco ou do intervalo do plano.')
    if not 0<=vento<=6:raise ValueError('Vento entre 0 e 6.')
    return dict(poses=poses,expressoes=face,vento=vento)


def _direcao(config,direcao,camera,elenco,ficha,tecnicas,semente):
    import captura3d
    if not 0<=semente<2**32:raise ValueError('Semente entre 0 e 4294967295.')
    if camera and direcao!='manual':raise ValueError('Selecione direcao manual para enviar camera.')
    dados=captura3d.importar(config['poses'])
    perfis=diretor3d.elenco_validado(ficha,elenco)
    ativacoes=[Ativacao.model_validate(e).model_dump(mode='json') for e in tecnicas or []]
    show=Espetaculo(dados,perfis,ativacoes)
    planos=[]
    if direcao!='manual':
        tomada=diretor3d.dirigir(dados,direcao,show.eventos)
        camera,planos=tomada['camera'],tomada['planos']
    keys=[Plano.model_validate(v).model_dump() for v in camera or []]
    if len(keys)>256 or any(b['segundo']<=a['segundo'] for a,b in zip(keys,keys[1:])):
        raise ValueError('Ordene até 256 chaves de câmera no tempo.')
    if any(max(map(abs,c['centro']))>1000 for c in keys):raise ValueError('Centro de câmera fora do palco.')
    config.update(camera=keys,planos=planos,elenco=perfis,tecnicas=ativacoes,semente=semente,direcao=direcao)
    return config


def exportar_rig_3d(poses:f.Arquivo,expressoes:list[Expressao3D]|None=None,vento:float=1.,
                    ambiente:Literal['estudio','floresta']='estudio',motor_blender:Literal['eevee','cycles']='eevee',
                    direcao:Literal['manual','cinema','orbita','combate']='manual',camera:list[Plano]|None=None,
                    elenco:list[Perfil]|None=None,ficha:f.Arquivo|None=None,tecnicas:list[Ativacao]|None=None,
                    semente:int=42)->dict:
    """Gera um .blend editável com ossos e superfícies animadas. Requer Blender local. Acompanhe com tarefa."""
    import bloqueio
    if not bloqueio._blender():raise ValueError('Configure CROSSING_BLENDER com o executável do Blender.')
    op=_direcao(_prepare(poses,expressoes,vento),direcao,camera,elenco,ficha,tecnicas,semente)
    op.update(ambiente=ambiente,motor_blender=motor_blender)
    return tarefas.iniciar('rig3d',op)


def filmar_3d(poses:f.Arquivo,camera:list[Plano]|None=None,expressoes:list[Expressao3D]|None=None,
              ambiente:Literal['estudio','lago','terraco','floresta']='estudio',objetos:list[Objeto]|None=None,
              vento:float=1.,resolucao:f.Resolucao='hd',amostras:Literal[1,2,3,4]=1,
              inicio:int=0,fim:int|None=None,direcao:Literal['manual','cinema','orbita','combate']='manual',
              elenco:list[Perfil]|None=None,ficha:f.Arquivo|None=None,tecnicas:list[Ativacao]|None=None,
              semente:int=42,som_ambiente:bool=False,impacto:f.Ponto=0.,smear:f.Ponto|None=None)->dict:
    """Renderiza um MP4 de corpos 3D com tecido, cabelo e rosto. Use ambiente floresta, direcao combate para recortar impactos ou cinema para alternar planos, som_ambiente=true e impacto=0.5 para ação. Ficha persistente ou elenco, técnicas por segundo. smear de 0 a 1 estende membros velozes, automático na emboscada. Manual sem câmera é ensaio fixo. amostras multiplica cada dimensão antes da redução. inicio e fim exclusivo são quadros. Consulte tarefa."""
    config=_prepare(poses,expressoes,vento)
    if len(objetos or [])>24:raise ValueError('Use até 24 objetos.')
    _direcao(config,direcao,camera,elenco,ficha,tecnicas,semente)
    keys=config['camera'] or [Plano().model_dump()]
    if smear is not None and not 0<=smear<=1:raise ValueError('smear deve ficar entre 0 e 1.')
    config.update(som_ambiente=som_ambiente,impacto=impacto,smear=smear)
    items=[Objeto.model_validate(v).model_dump() for v in objetos or []]
    if any(max(map(abs,item['centro']))>4 or max(map(abs,item['velocidade']))>25 for item in items):
        raise ValueError('Posicione os objetos até 4 m da origem, com velocidade de até 25 m/s por eixo.')
    if inicio<0 or (fim is not None and fim<=inicio):raise ValueError('Trecho vazio.')
    config.update(camera=keys,ambiente=ambiente,objetos=items,resolucao=resolucao,amostras=amostras,inicio=inicio,fim=fim)
    return tarefas.iniciar('filmagem3d',config)


def redesenhar_video(video:f.Arquivo,texto:str='',negativo:str='',forca:float=.46,coerencia:float=.55,
                     contorno:float=.75,semente:int=42,passos:int=24,cfg:float=6.5,cortes:list[float]|None=None,
                     horas:float=12.,retomar:bool=True,motor:Literal['comfyui','estilo_onnx']='comfyui',somente_verificar:bool=False,
                     distribuir:bool=False,proteger_elenco:f.Id|None=None)->dict:
    """proteger_elenco recebe o projeto de duelo que gerou o MP4 para manter os pixels originais dos atores na máscara sincronizada. Redesenha o MP4 quadro a quadro via ComfyUI com texto ou estilo_onnx em CPU com estilo fixo sem texto. Envie os cortes em segundos. contorno=0 dispensa ControlNet. Retome repetindo o pedido. Use somente_verificar=true com os mesmos parâmetros para inspecionar checkpoints sem conexão nem nova inferência. distribuir=true divide nos cortes entre ComfyUI autorizados pelo operador via CROSSING_REDRAW_PORTS. Nunca inicia download de modelos."""
    op=locals().copy()
    import redesenho
    if op.pop('somente_verificar'):return redesenho.verificar_checkpoint(op)
    redesenho.conferir(op)
    return tarefas.iniciar('redesenho',op)


def registrar(mcp):
    for item in (coreografar_3d,combinar_movimentos_3d,salvar_elenco_3d,planejar_camera_3d,capturar_3d,avaliar_atores_3d,filmar_3d,exportar_rig_3d,redesenhar_video):
        mcp.tool()(item)


def _render(op,data,progress,cancel):
    import numpy as np
    import cv2 as cv
    import bloqueio, midia, objetiva3d, figurino3d, palco3d, controle_visual
    cv.setNumThreads(1)
    w,h=f.PRESETS[op['resolucao']]
    rate=data['fps']
    count=len(data['quadros'])
    start=op['inicio']
    end=op['fim'] if op['fim'] is not None else count
    if not 0<=start<end<=count:raise ValueError('O trecho deve ficar dentro da captura.')
    if any(k['alvo'] not in ('dupla','mundo') and k['ator']>=len(data['quadros'][0]) for k in op['camera']):
        raise ValueError('Ator da câmera ausente.')
    if cancel():raise InterruptedError()
    cortes=[k['segundo']-start/rate for k in op['camera'] if k['corte'] and start<rate*k['segundo']<end]
    controle=controle_visual.Cena3D(data,start,end,cortes,(w,h))
    show=Espetaculo(data,op.get('elenco'),op.get('tecnicas',[]))
    eventos=sorted([*data['eventos'],*show.eventos],key=lambda e:e['segundo'])
    models=[figurino3d.Actor(i,show.perfis[i]) for i in range(len(data['quadros'][0]))]
    if op['ambiente']=='floresta':
        import floresta3d
        world=floresta3d.Floresta(op['vento'],eventos,op.get('semente',42),quadros=data['quadros'],fps=rate)
    else:world=palco3d.Stage(op['ambiente'])
    props=palco3d.Props(op['objetos'])
    ss=op['amostras']
    import batidas3d
    strength=op.get('smear')
    ambush=any(e.get('encenacao')=='emboscada' for e in eventos)
    if strength is None:strength=.84 if ambush else 0.
    previous=None
    accents=0
    edits={round(k['segundo']*rate) for k in op['camera'] if k['corte']}
    visible=np.zeros(len(models),dtype=int)
    with tempfile.TemporaryDirectory(prefix='crossing-3d-') as folder, ExitStack() as stack:
        # The Windows runner may return a short name for its own TEMP prefix.
        # Canonicalize only this newly created folder, never an input supplied by a client.
        output=Path(folder).resolve(strict=True)/'filme.mp4'
        proc=bloqueio._encoder('cor',output,w,h,rate,stack)
        for n in range(end):
            if cancel():raise InterruptedError()
            t=n/rate
            actors=[{k:np.asarray(v,float) for k,v in actor.items()} for actor in data['quadros'][n]]
            actors=show.pose(actors,t)
            meshes=[m.mesh(actors[i],t,1/rate,eventos,op['expressoes'],op['vento']) for i,m in enumerate(models)]
            items=props.step(actors,1/rate,t)
            if items is not None:meshes.append(items)
            if n<start:
                previous=actors
                continue
            cam=diretor3d.camera_real(w*ss,h*ss,t,actors,op['camera'],eventos,op.get('impacto',0))
            controle.malhas(meshes)
            img,seen=objetiva3d.compose(cam,meshes,world,t,actors,props,eventos,ss,cancel)
            if strength and n not in edits:
                hits=batidas3d.rastro(img,cam,previous,actors,rate,strength,getattr(world,'depth',None))
                accents+=int(hits>0)
            previous=actors
            if ambush:
                batidas3d.choque(img,cam,getattr(world,'depth',None),eventos,t,op.get('impacto',0))
            show.pintar(img,cam,t,actors,op['expressoes'],profundidade=getattr(world,'depth',None))
            controle.quadro(cam,seen,img)
            visible+=seen
            proc.stdin.write(img.tobytes())
            progress(.98*(n+1)/end,f'Filmando quadro {n+1} de {end}')
        proc.stdin.close()
        if bloqueio._aguardar(proc,cancel,150):raise ValueError('Erro ao finalizar vídeo 3D.')
        if cancel():raise InterruptedError()
        progress(.99,'Conferindo atores, enquadramento e amostras do MP4')
        if op.get('som_ambiente'):
            import paisagem_sonora3d
            cues=show.cues+(batidas3d.sons() if ambush and rate*10==count else [])
            output=paisagem_sonora3d.montar(output,op,data,cues,start,end,cancel)
        relatorio=controle.finalizar(output,cortes)
        if cancel():raise InterruptedError()
        fonte=midia.publicar(output,f.pasta('exportados')/('cena3d-'+f.uid()+'.mp4'))
    return dict(fonte=fonte,poses=op['poses'],quadros=end-start,quadros_smear=accents,fps=rate,duracao=(end-start)/rate,
                dimensoes=[w,h],quadros_visiveis=visible.tolist(),colisoes_objetos=props.hits,ambiente=op['ambiente'],
                cortes=cortes,controle_visual=relatorio,planos=op.get('planos',[]),tecnicas=show.cues,
                som_ambiente=op.get('som_ambiente',False),semente=op.get('semente',42))


def executar(tipo,op,progress,cancel):
    import captura3d
    if tipo=='multivista':
        data=captura3d.triangular(**op,progress=progress,cancel=cancel)
        if cancel():raise InterruptedError()
        return _save(data)
    data=captura3d.importar(op['poses'])
    if tipo=='rig3d':
        import exportar3d
        return exportar3d.executar(data,op['expressoes'],op['vento'],progress,cancel,op=op)
    return _render(op,data,progress,cancel)
