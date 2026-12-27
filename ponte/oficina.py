"""Estudos de referências autorizadas. Um índice privado por biblioteca de mídia."""
import json
from typing import Literal
from pathlib import Path
import cv2 as cv
import numpy as np
import filme as f
import captura,coreografia,tarefas

GRUPOS={'corpo':(0,17),'pes':(17,23),'rosto':(23,91),'mao_esquerda':(91,112),'mao_direita':(112,133)}

def estudar_movimento(video:f.Arquivo,acao:str,atores:Literal[1,2]=1,fps:int=24,inicio:float=0.,
                      duracao:float=3.,janela:tuple[f.Ponto,f.Ponto,f.Ponto,f.Ponto]|None=None,
                      camera:str='',direcao:str='',efeitos:str='',origem:str='cliente')->dict:
    """Estude clipe autorizado. Mede cortes, câmera e movimento residual, separa trechos de até 96 amostras e guarda COCO18 e pontos DWPose detalhados. Use janela=[x,y,largura,altura] normalizada somente em um close com uma pessoa. Consulte tarefa e consultar_movimentos. Sem treino de pesos."""
    f.recurso(video,('.mov','.mp4'))
    if not 1<=fps<=60 or not .1<=duracao<=30 or not 0<=inicio<=86400:
        raise ValueError('ESTUDO_TEMPO: use 0,1–30 s e 1–60 FPS.')
    if janela:
        x,y,w,h=janela
        if atores!=1 or min(w,h)<.08 or x+w>1.000001 or y+h>1.000001:
            raise ValueError('ESTUDO_JANELA: selecione uma região visível de um único ator.')
    if not acao.strip() or max(map(len,(acao,camera,direcao,efeitos,origem)))>240:
        raise ValueError('ESTUDO_ROTULO: descreva a ação. Até 240 caracteres por anotação.')
    if not captura.diagnostico()['disponivel']:
        raise ValueError('ESTUDO_MODELO: instale o perfil movimento ou envie coordenadas com importar_poses.')
    return tarefas.iniciar('estudo',dict(video=video,acao=acao,atores=atores,fps=fps,inicio=inicio,duracao=duracao,
        janela=janela,camera=camera,direcao=direcao,efeitos=efeitos,origem=origem))

def medir(a,b):
    # Fluxo esparso. Mediana robusta aproximada, não confundir travelling com articulação.
    if a is None:return [0.,0.,0.,False]
    corte=np.mean(cv.absdiff(a,b))>48
    p=cv.goodFeaturesToTrack(a,220,.009,5)
    if p is None:return [0.,0.,0.,bool(corte)]
    q,v,e=cv.calcOpticalFlowPyrLK(a,b,p,None,winSize=(21,21),maxLevel=3)
    ok=((v>0)&(e<25)).ravel()
    if ok.sum()<8:return [0.,0.,0.,bool(corte or (len(p)>30 and np.mean(cv.absdiff(a,b))>25))]
    fluxo=(q-p).reshape(-1,2)[ok]
    med=np.median(fluxo,axis=0)
    residual=np.percentile(np.linalg.norm(fluxo-med,axis=1),85)
    return [round(float(z),3) for z in (*med,residual)]+[bool(corte and ok.mean()<.42)]

def trechos(medidas,seq,fps,w,h):
    ns=len(seq)
    out=[]
    inicio=0
    pontos=seq.copy()
    pontos[...,:2]*=(w,h)
    tronco=np.asarray([[coreografia.preparar(p) is not None for p in frame] for frame in pontos])
    vis=seq[...,2]>0
    bons=tronco.all(axis=1)&vis[:,:,[4,7,10,13]].all(axis=(1,2))
    for t in range(1,ns+1):
        if t<ns and t-inicio<96 and not medidas[t][3]:continue
        a=np.array(medidas[inicio:t],float)
        a[0,:3]=0
        p=tronco[inicio:t].all(axis=1)
        media=float(np.mean(a[:,2]))
        confiavel=float(bons[inicio:t].mean())
        uso='corpo' if confiavel>=.70 and media>=.35 else 'referencia_visual'
        dominante=float(np.linalg.norm(a[:,:2],axis=1).mean())
        chaves=[inicio,t-1]
        for i in np.argsort(-a[:,2]):
            if len(chaves)>=6:break
            if a[i,2]>.2 and min(abs(inicio+i-j) for j in chaves)>=max(2,fps//7):chaves.append(int(inicio+i))
        out.append(dict(inicio=round(inicio/fps,5),fim=round(t/fps,5),quadros=t-inicio,
            chaves=sorted(set(chaves)),fluxo_residual_px=round(media,3),camera_px=round(dominante,3),
            troncos=int(p.sum()),corpos_com_extremidades=int(bons[inicio:t].sum()),uso=uso))
        inicio=t
    return out

def executar(op,progress,cancel):
    caminho=f.recurso(op['video'],('.mov','.mp4'))
    fps,n=op['fps'],op['atores']
    limite=max(1,round(op['duracao']*fps))
    if caminho.stat().st_size>1024**3:raise ValueError('ESTUDO_VIDEO: arquivo acima de 1 GiB.')
    mdl=captura._DWPose()
    leituras=[];medidas=[];originais={}
    antes=None
    frames=captura._video(caminho,fps,op['inicio'],op['duracao'],limite,cancel)
    try:
        for j,rgb in enumerate(frames):
            if cancel():raise InterruptedError()
            h,w=rgb.shape[:2]
            if not j:forma=(h,w)
            if (h,w)!=forma:raise ValueError('ESTUDO_VIDEO: resolução variável.')
            mini=cv.resize(cv.cvtColor(rgb,cv.COLOR_RGB2GRAY),(288,max(16,round(h*288/w))),interpolation=cv.INTER_AREA)
            medidas.append(medir(antes,mini));antes=mini
            caixas=[np.multiply(op['janela'],[w,h,w,h])] if op['janela'] else mdl.caixas(rgb)
            det=[]
            for caixa in caixas[:4]:
                if cancel():raise InterruptedError()
                p,full=mdl.corpo(rgb,caixa,completo=True)
                if (p[:,2]>0).sum()>=3 or (op['janela'] and np.any(p[:,2]>0)):
                    det.append((p,None))
                    originais[id(p)]=full
            leituras.append(det)
            progress(.96*(j+1)/limite,'Estudando quadro '+str(j+1))
    finally:frames.close()
    if not leituras:raise ValueError('ESTUDO_VIDEO: sem quadros legíveis.')
    selecionados={}
    cortes=[0]+[i for i,m in enumerate(medidas) if i and m[3]]+[len(leituras)]
    blocos=[];ambiguos=0
    for ini,fim in zip(cortes,cortes[1:]):
        def associar(t,ator,p):
            selecionados[ini+t,ator]=originais[id(p)]
        dados,err=captura._rastrear(leituras[ini:fim],n,fps,associar)
        blocos.append(dados);ambiguos+=err
    seq=np.concatenate(blocos)
    if not selecionados:raise ValueError('ESTUDO_SEM_POSE: nenhum ator visível. Tente um trecho aberto ou uma janela de close.')
    numero=max(len(z) for z in selecionados.values())
    detalhes=np.zeros((len(seq),n,numero,3),np.float32)
    for (k,i),z in selecionados.items():detalhes[k,i]=z
    if cancel():raise InterruptedError()
    avisos=[]
    if ambiguos:avisos.append(f'Identidade incerta em {ambiguos} quadros. Pontos omitidos.')
    if len(cortes)>2:avisos.append('Há possíveis cortes. Confira as identidades ao montar trechos.')
    if op['janela']:avisos.append('Estimativa de close. Confira os dedos e as partes ocultas visualmente.')
    guia=captura._salvar(seq,fps,w,h,avisos)
    janelas=trechos(medidas,seq,fps,w,h)
    grupos={k:round(float((detalhes[:,:,a:b,2]>0).mean()),4) for k,(a,b) in GRUPOS.items() if b<=numero}
    ident=f.uid()
    resumo=dict(estudo=ident,**op,guia=guia['fonte'],pontos=numero,grupos=grupos,avisos=avisos,
        quadros=len(seq),trechos=janelas,recomendacao='Revise as chaves em índices a partir de zero. Para transferir o corpo use montar_poses e animar_poses com PNG articulado. Mãos e rosto são referências. Biblioteca privada, sem treino automático.')
    arq=f.pasta('estudos')/(ident+'.npz')
    try:
        with arq.open('xb') as fp:
            np.savez_compressed(fp,detalhes=detalhes,fluxo=np.float32(medidas))
        with arq.with_suffix('.json').open('x',encoding='utf8') as fp:json.dump(resumo,fp,ensure_ascii=False)
    except Exception:
        arq.unlink(missing_ok=True)
        raise
    return resumo

def consultar_movimentos(estudo:f.Id|None=None,busca:str='',quadro:int|None=None,ator:int=1,grupo:Literal['corpo','pes','rosto','mao_esquerda','mao_direita']='corpo',
                         modo:Literal['estudos','trechos','catalogo','ritmo','universo']='estudos',
                         inicio:int=0,quantidade:int=12)->dict:
    """Procure por ação, título, personagem ou lote. modo=trechos localiza ações no MP4 e sugere janelas. catalogo inclui fontes ainda sem vídeo. ritmo detalha um trecho pelo código. universo pesquisa capítulos visuais por tema. Use o prefixo planos: na busca de universo para detalhes por capítulo. Só use registros validados para transferência. Em estudo, quadro começa em zero e ator em 1. Confiança zero indica ponto ausente."""
    pasta=f.pasta('estudos')
    if estudo is None:
        if quadro is not None:raise ValueError('Informe o estudo.')
        import referencias
        if modo=='estudos' and ':' in busca:
            prefixo,_,termo=busca.partition(':')
            if prefixo in ('catalogo','trechos','ritmo','universo'):
                modo,busca=prefixo,termo.strip()
        if modo!='estudos':
            return referencias.consultar(f.HOME,modo,busca,inicio,quantidade)
        if inicio<0 or not 1<=quantidade<=32 or len(busca)>160:
            raise ValueError('Consulta inválida. Use início a partir de zero e 1 a 32 itens.')
        aliases,fichas=referencias.cadastro(f.HOME)
        itens=[]
        for a in sorted(pasta.glob('*.json'),key=lambda p:(p.stat().st_mtime_ns,p.name),reverse=True):
            if a.resolve()!=a or a.stat().st_size>1024**2:continue
            try:r=json.loads(a.read_bytes())
            except (ValueError,OSError):continue
            if not isinstance(r,dict) or not all(k in r for k in ('acao','camera','direcao','efeitos','origem','estudo','atores','guia','pontos','quadros')):continue
            rotulo=' '.join(str(r[k]) for k in ('acao','camera','direcao','efeitos','origem'))
            if busca.casefold() in rotulo.casefold() or referencias.combina(busca,rotulo+' '+aliases.get(a.stem,'')):
                itens.append(dict({k:r[k] for k in ('estudo','acao','atores','guia','pontos','quadros','camera','efeitos')},
                                  **fichas.get(a.stem,{})))
        prox=inicio+quantidade
        return dict(estudos=itens[inicio:prox],total=len(itens),proximo=prox if prox<len(itens) else None)
    import re
    if not re.fullmatch('[a-f0-9]{16}',estudo):raise ValueError('Estudo inválido.')
    a=pasta/(estudo+'.json')
    if not a.is_file() or a.resolve()!=a:raise ValueError('Estudo ausente nesta biblioteca.')
    r=json.loads(a.read_bytes())
    if quadro is None:
        import referencias
        return referencias.revisar(f.HOME,r)
    lo,hi=GRUPOS[grupo]
    if not (0<=quadro<r['quadros'] and 1<=ator<=r['atores'] and hi<=r['pontos']):
        raise ValueError('ESTUDO_INTERVALO: ator, quadro ou grupo indisponível.')
    arquivo=a.with_suffix('.npz')
    if not arquivo.is_file() or arquivo.resolve()!=arquivo:raise ValueError('Estudo incompleto.')
    with np.load(arquivo,allow_pickle=False) as data:
        p=data['detalhes'][quadro,ator-1,lo:hi]
        fluxo=data['fluxo'][quadro]
    return dict(estudo=estudo,grupo=grupo,ator=ator,segundo=r['inicio']+quadro/r['fps'],pontos=p.tolist(),
        camera_xy_px=fluxo[:2].tolist(),residual_px=float(fluxo[2]),corte=bool(fluxo[3]),largura_analise=288)

def transferir_estudo(estudo:f.Id,personagens:list[f.Lutador],fundo:f.Arquivo,trecho:int=1,
                      nome:str='Transferência',resolucao:f.Resolucao='hd',formato:f.Formato='horizontal',
                      fps:Literal[24,25,30,50,60]=30,velocidade:float=1.,apoio_continuo:bool=False,
                      efeitos_acao:list[f.Efeito]|None=None)->dict:
    """Aplique um trecho corporal aprovado pelo diagnóstico a novos PNGs articulados da conexão, sem repetir o ciclo do duelo. Trecho começa em 1. apoio_continuo firma o piso. Use só sem saltos. Verifique a prévia e os contatos antes de exportar."""
    from estudio_acao import animar_poses
    from elenco2d import _abrir
    meta=consultar_movimentos(estudo)
    if not 1<=trecho<=len(meta['trechos']):raise ValueError('ESTUDO_TRECHO: índice fora do estudo.')
    parte=meta['trechos'][trecho-1]
    if parte['uso']!='corpo' or meta['janela']:
        raise ValueError('ESTUDO_COBERTURA: use como referência visual. Capture o corpo inteiro em outro trecho.')
    if len(personagens)!=meta['atores'] or any(p.grade!=(1,1) for p in personagens):
        raise ValueError('ESTUDO_ATORES: use um PNG articulável por ator do estudo. Para sequências desenhadas use criar_sequencia.')
    f.recurso(fundo,f.FOTOS)
    for i,p in enumerate(personagens):_abrir(p,i)
    w,h,taxa,seq=coreografia.ler(meta['guia'])
    primeiro=sum(c['quadros'] for c in meta['trechos'][:trecho-1])
    dados=seq[primeiro:primeiro+parte['quadros']].copy()
    if not .25<=velocidade<=4 or len(dados)/taxa/velocidade<.1 or not 1<=taxa*velocidade<=60:
        raise ValueError('ESTUDO_RITMO: use fator 0,25 a 4, taxa até 60 e pelo menos 0,1 s.')
    if any(coreografia.preparar(p*np.array([w,h,1])) is None for frame in dados for p in frame):
        raise ValueError('ESTUDO_OCULTO: há troncos ocultos. Recorte a ação antes de transferir.')
    arq=_guia_recortada(dados,taxa*velocidade,w,h,apoio_continuo)
    try:
        r=animar_poses(arq,nome=nome,fundo=fundo,personagens=personagens,formato=formato,resolucao=resolucao,
                       fps=fps,efeitos_acao=efeitos_acao)
    except Exception:
        f.recurso(arq,('.json',)).unlink(missing_ok=True)
        raise
    return dict(**r,estudo=estudo,trecho=trecho,elenco=[p.nome for p in personagens],substituicoes=[])

def _guia_recortada(dados,taxa,w,h,apoio_continuo):
    # Margem evita cortar a cabeça ou os pés ao mudar as proporções do personagem.
    dados[...,:2]=np.where(dados[...,2:3]>0,.5+.81*(dados[...,:2]-.5),0)
    if apoio_continuo:
        for ator in dados.transpose(1,0,2,3):
            if (ator[:,[10,13],2].max(axis=1)<.1).any():
                raise ValueError('ESTUDO_APOIO: faltam tornozelos visíveis.')
            nivel=ator[:,[10,13],1].max(axis=1)
            ator[:,:,1]=np.where(ator[:,:,2]>.0,ator[:,:,1]+(.845-nivel)[:,None],0)
    return coreografia.gravar(dados,taxa,w,h)['fonte']
