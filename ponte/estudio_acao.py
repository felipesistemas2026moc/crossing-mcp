"""Direção pelo cliente, diagnóstico local e tarefas para os motores de movimento."""
from typing import Literal

import capacidade
import coreografia
import filme as f
import tarefas

FPS=Literal[24,25,30,50,60]


def recursos_acao() -> dict:
    """Leia antes de dirigir uma ação. Detecta aceleradores, modelos, câmera e entradas. Não inicia serviços nem baixa modelos."""
    import captura,bloqueio,neural,redesenho
    import rede_planos, rife3d, luta3d
    hw=capacidade.hardware()
    return dict(hardware=hw,cinema=dict(acoes=luta3d.TODAS_ACOES,respostas=luta3d.TODAS_RESPOSTAS,
                perfis='salvar_elenco_3d',estilos_camera=['manual','cinema','orbita'],
                ambientes=['estudio','lago','terraco','floresta'],rife=rife3d.estado(),
                nos_redesenho=len(rede_planos.portas())),captura=captura.diagnostico(),previsao=bloqueio.diagnostico(),
                neural=neural.diagnostico(),redesenho=redesenho.diagnostico(),estilo_onnx=redesenho.diagnostico_onnx(),
                palco_3d='coreografar_3d ou capturar_3d → avaliar_atores_3d → filmar_3d. Teste em câmera fixa, depois use ambiente floresta, direcao cinema e som_ambiente=true. Grave fichas em salvar_elenco_3d. Para poses externas use combinar_movimentos_3d. exportar_rig_3d requer Blender. Para pintura neural, redesenhar_video com ComfyUI configurado.',
                cpu=['catalogo_cenas','criar_sequencia','consultar_movimentos','coreografar_3d','capturar_3d','avaliar_atores_3d','filmar_3d','animar_imagem','revisar_continuidade','montar_dialogo','criar_duelo','animar_coreografia','poses_duelo','importar_poses','montar_poses','animar_poses','planejar_3d','finalizar_movimento'],
                direcao='Para planos com fundo, técnicas, efeitos ou poderes use catalogo_cenas e criar_sequencia. Para extrair referências autorizadas use estudar_movimento e consultar_movimentos. Duelo 2D com PNGs do cliente: importar_midia por ator, validar_elenco e criar_duelo com personagens. Nunca substitua elenco ausente. Para coreografia livre, capture ou importe poses. Para fala use voz externa e teste a interpretação.',
                controle='Use animar_poses com passe esqueleto para controle por pose. Para profundidade use planejar_3d. Use as dimensões, a cadência e os arquivos do fluxo escolhido.',
                limites='A disponibilidade indica pré-requisitos detectados. Teste um trecho antes de renderizar. Não confunda a projeção de poses 2D com captura de profundidade real.')


def poses_duelo(golpes:tuple[float,float,float,float,float]|None=None,fps:int=24,hitstop:int=3) -> dict:
    """Exporta as articulações de Hana e Vesper para COCO18 editável em JSON, em câmera geral e com cinco tempos ajustáveis."""
    return coreografia.guia_duelo(golpes,fps,hitstop)


def importar_poses(arquivo:f.Arquivo) -> dict:
    """Valida e converte JSON OpenPose ou Crossing em movimento COCO18. Use a fonte normalizada nas próximas ferramentas."""
    import captura
    return captura.importar(arquivo)


def capturar_movimento(video:f.Arquivo,atores:Literal[1,2]=1,fps:int=24,inicio:float=0.,duracao:float=5.,
                       regiao:tuple[f.Ponto,f.Ponto,f.Ponto,f.Ponto]|None=None) -> dict:
    """Extrai articulações de vídeo local com DWPose em tarefa. Um ator em plano estável pode usar regiao [x,y,largura,altura] em frações da imagem para localizar o corpo. Revise cobertura, ambiguidades, ocultações e o MP4 guia."""
    import captura
    captura.validar_regiao(regiao,atores)
    f.recurso(video,('.mp4','.mov'))
    if not captura.diagnostico()['disponivel']:raise ValueError('Instale o perfil movimento ou importe um JSON OpenPose.')
    if not 1<=fps<=60 or not .1<=duracao<=30 or not 0<=inicio<=86400:raise ValueError('Use de 1 a 60 fps e um trecho de 0,1 a 30 s.')
    return tarefas.iniciar('captura',dict(video=video,atores=atores,fps=fps,inicio=inicio,duracao=duracao,regiao=regiao))


def montar_poses(trechos:list[coreografia.Trecho],fps:int=24) -> dict:
    """Monta uma nova coreografia. Recorte, inverta o tempo ou o lado, troque os atores e dissolva entre sequências compatíveis."""
    return coreografia.montar(trechos,fps)


def animar_poses(poses:f.Arquivo,nome:str='Estudo de movimento',fundo:f.Arquivo|None=None,
                 elenco:tuple[Literal['hana','vesper'],Literal['hana','vesper']]|None=None,
                 passe:Literal['final','atores','hana','vesper','mascara','esqueleto','fundo']='final',
                 tomadas:list[f.Tomada]|None=None,resolucao:f.Resolucao='hd',fps:FPS=60,
                 formato:f.Formato='horizontal',renderizar:bool=False,personagens:list[f.Lutador]|None=None,efeitos_acao:list[f.Efeito]|None=None) -> dict:
    """Aplica uma captura a personagens com PNG transparente, um por ator, ou elenco interno escolhido explicitamente. Use passe esqueleto para guia de IA. Com renderizar inicia uma tarefa."""
    _,_,taxa,seq=coreografia.ler(poses)
    duracao=len(seq)/taxa
    if duracao<.1:raise ValueError('Use ao menos 0,1 s de poses.')
    direcao=f.DirecaoAcao(estilo='classico',passe=passe,tomadas=tomadas or [],hitstop=0,velocidade_fundo=0)
    c=f.Cena(fonte='@mocap',fundo_integral=bool(fundo),efeitos_acao=efeitos_acao or [],poses=poses,duracao=duracao,fundo_duelo=fundo,elenco=elenco,personagens=personagens,direcao_acao=direcao)
    plano=f.Filme(nome=nome,cenas=[c],resolucao=resolucao,fps=fps,formato=formato,fade=0)
    r=f.salvar(plano)
    r.update(atores=seq.shape[1],fps_origem=taxa,passe=passe)
    if renderizar:r['exportacao']=tarefas.iniciar('render',dict(projeto=r['projeto'],reutilizar=False))
    return r


def planejar_3d(poses:f.Arquivo,motor:Literal['automatico','cpu','blender']='automatico',
                resolucao:Literal['rascunho','hd','fullhd','original']='hd',
                camera:Literal['frontal','orbita','alta','aproximar']='frontal',frente:Literal[1,2]=1,
                inicio_quadro:int=0,fim_quadro:int|None=None,png:bool=False,comparar:bool=False,cinema:bool=False) -> dict:
    """Enfileira pré-visualização, máscaras, contorno e profundidade estimada. cinema gera um MP4 adicional no Cycles. Intervalo começa em zero e exclui o fim. Blender gera cena editável. Use comparar para obter também um mosaico sincronizado."""
    import bloqueio
    op=dict(poses=poses,motor=motor,resolucao=resolucao,frente=frente,png=png,camera=camera,comparar=comparar,cinema=cinema,
            inicio_quadro=inicio_quadro,fim_quadro=fim_quadro)
    bloqueio._opcoes(op)
    return tarefas.iniciar('bloqueio',op)


def recomendar_fluxo(referencia:f.Arquivo|None=None,final:f.Arquivo|None=None,guia:f.Arquivo|None=None,
                       pose:f.Arquivo|None=None,profundidade:f.Arquivo|None=None,texto:str='',movimento:f.Ponto|None=None)->dict:
    """Selecione um fluxo para as entradas, modelos e memória disponíveis. Não inicia geração nem downloads."""
    import neural
    return neural.recomendar(referencia=referencia,final=final,guia=guia,pose=pose,profundidade=profundidade,texto=texto,movimento=movimento)


def estilizar_video(fluxo:str,texto:str='',negativo:str='',referencia:f.Arquivo|None=None,
                    final:f.Arquivo|None=None,guia:f.Arquivo|None=None,pose:f.Arquivo|None=None,
                    profundidade:f.Arquivo|None=None,lora:str|None=None,forca_lora:f.Ganho=1.,semente:int=0,movimento:f.Ponto|None=None,
                    experimentar:bool=True) -> dict:
    """Executa só um fluxo autorizado do ComfyUI detectado por recursos_acao. Use o ID e as entradas exatas. experimentar=true permite testar nós e pesos presentes apesar da estimativa de memória. Sem envio automático para nuvem."""
    import neural
    op=dict(fluxo=fluxo,texto=texto,negativo=negativo,referencia=referencia,final=final,guia=guia,
            pose=pose,profundidade=profundidade,lora=lora,forca_lora=forca_lora,semente=semente,movimento=movimento,experimentar=experimentar)
    atual=next((x for x in neural.diagnostico()['fluxos'] if x['id']==fluxo),None)
    if not atual:raise ValueError('Fluxo ausente. Consulte recursos_acao.')
    if not atual['disponivel'] and not atual.get('preparavel') and not (experimentar and atual.get('instalado')):raise ValueError('Indisponível. Confira '+', '.join(atual['ausentes'][:8]))
    neural._pedido(op,neural._catalogo())
    return tarefas.iniciar('guiado',op)


def finalizar_movimento(video:f.Arquivo,fps:Literal[24,25,30,48,50,60]=60,desfoque:f.Ponto|None=None,
                        preservar:list[float]|None=None,motor:Literal['fluxo','rife','treinado']='fluxo',modelo:f.Id|None=None,
                        fixar_fundo:bool=True) -> dict:
    """Converte MP4 com fluxo, RIFE ONNX ou motor treinado. Para treinado indique modelo de consultar_entremeios e FPS maior que a origem. Em preservar, indique cortes e impactos em segundos. fixar_fundo protege regiões imóveis. Para câmera em movimento contínuo pode desativar."""
    import acabamento_acao
    if desfoque is None:desfoque=0. if motor=='treinado' else .22
    op=dict(video=video,fps=fps,modelo=modelo,desfoque=desfoque,preservar=preservar or [],motor=motor,fixar_fundo=fixar_fundo)
    acabamento_acao.conferir(op)
    return tarefas.iniciar('fluido',op)


def registrar(mcp):
    for func in (recursos_acao,poses_duelo,importar_poses,capturar_movimento,montar_poses,
                 animar_poses,planejar_3d,recomendar_fluxo,estilizar_video,finalizar_movimento):
        mcp.tool()(func)
