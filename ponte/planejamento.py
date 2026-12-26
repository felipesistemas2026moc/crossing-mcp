"""Planos ordenados por dependências. Sem instalação ou conversão implícita."""
import math
import os
import re

ORDEM = ('ideia','narracao','transcricao','captura','multivista','atuacao_3d','rig_3d',
         'bloqueio','animacao_3d','anime','video_ia','guiado','redesenho','estilo_onnx',
         'fluidez','montagem','ritmo','mixagem','continuidade','arte','revisao','distribuido')
NEURAIS = {'guiado','video_ia','redesenho'}
MOTORES = {'redesenho':'comfyui','estilo_onnx':'estilo_onnx'}


def orientar(tipo,alvos,env,ext,erros,avisos,pedido,carga,resolucao,fps):
    parametros={}
    perfil='cpu'
    if tipo in ('atuacao_3d','multivista','rig_3d','bloqueio','estilo_onnx','captura','animacao_3d'):
        perfil='cpu_intensiva'
    if tipo=='studio' and os.getenv('CROSSING_REMOTO')=='1':
        erros.append('O editor Studio 14 roda somente na instalação local.')
    if tipo=='distribuido':
        perfil='cpu_distribuida' if env.get('colaborador') else 'cpu'
        avisos.append('Cooperação SSH apenas para @aneis, @mundo e @voo. Confira distribuicao no resultado.')
    if tipo=='atuacao_3d':
        parametros={'coreografar_3d':dict(fps=fps),'filmar_3d':dict(amostras=1,resolucao='rascunho',inicio=0,fim=min(fps,carga['quadros']))}
        avisos.append('Confira a duração das poses antes de fixar o intervalo da filmagem.')
    if tipo=='multivista':
        if ext.count('.json')<2:
            if not env.get('captura',{}).get('disponivel'):
                avisos.append('Traga duas a oito capturas JSON ou instale DWPose.')
            else:avisos.append('Extraia uma captura por câmera.')
        avisos.append('Informe as matrizes de projeção calibradas.')
    if tipo=='rig_3d':
        if not env.get('bloqueio',{}).get('blender'):erros.append('Blender ausente. Configure CROSSING_BLENDER.')
        if '.json' not in ext and not {'multivista','atuacao_3d'}.intersection(alvos):
            avisos.append('Forneça poses 3D ou use coreografar_3d.')
    if tipo in MOTORES:
        recurso=env.get(tipo,{})
        if not recurso.get('disponivel'):
            erros.extend(recurso.get('ausentes') or ['Motor ausente. Consulte recursos_acao.'])
        parametros={'redesenhar_video':dict(motor=MOTORES[tipo],retomar=True)}
        if '.mp4' not in ext and not {'multivista','atuacao_3d','video_ia','anime'}.intersection(alvos):
            avisos.append('Importe um vídeo MP4 com taxa constante.')
        if carga['quadros']>fps:
            avisos.append('Teste um segundo. Estime o tempo total a partir de tempo_segundos e redesenhados na mesma resolução.')
        if tipo=='estilo_onnx' and re.search(r'\b(anime|manga|fotorreal\w*)\b',pedido,re.I):
            avisos.append('Mosaic não produz o estilo solicitado. Confirme a escolha antes de aplicar.')
    if tipo in NEURAIS:
        perfil='comfyui_socket' if os.environ.get('CROSSING_COMFY_SOCKET') else 'comfyui_local'
        gpu=(env.get('redesenho',{}).get('gpu') or {}) if tipo=='redesenho' else env.get('wan',{})
        if not erros and gpu.get('livre_mib') is not None:
            livre=gpu['livre_mib']
            if livre < (8000 if tipo=='video_ia' else 4096):
                avisos.append(f'VRAM livre de {livre} MiB. Faça um teste curto no nó antes do lote.')
        if tipo=='redesenho' and not erros and not gpu.get('disponivel'):
            avisos.append('GPU do nó não confirmada. Teste um quadro e confira o tempo antes do lote.')
    if tipo=='mixagem':
        parametros={'mixar_som':dict(ducking=True,alvo_lufs=-16.)}
    if tipo in MOTORES or tipo in ('atuacao_3d','multivista'):
        import filme
        w,h=filme.PRESETS[resolucao]
        # Decoded frame working set, not model weights or a bound on peak RSS.
        carga['buffers_mib']=math.ceil(w*h*64/1048576)
        livre=env['hardware'].get('ram_livre_mib')
        if livre is not None and livre<carga['buffers_mib']+512:
            avisos.append('RAM livre próxima ao custo dos buffers. Teste um plano com uma amostra por eixo.')
        if tipo in MOTORES:
            carga['checkpoint_rgb_mib']=math.ceil(w*h*3*carga['quadros']/1048576)
            if env['hardware']['disco_livre_mib']<carga['checkpoint_rgb_mib']+carga['estimativa_mib']:
                avisos.append('A projeção de quadros RGB e saída ultrapassa o disco livre. Divida em planos.')
    return perfil,parametros


def consolidar(etapas,carga,hw,invalidos):
    ordem={t:i for i,t in enumerate(ORDEM)}
    etapas.sort(key=lambda e:ordem.get(e['tipo'],-1))
    bloqueadas=[e['tipo'] for e in etapas if e['impedimentos']]
    perfis=list(dict.fromkeys(e['perfil'] for e in etapas))
    pilha=[]
    for etapa in etapas:
        if etapa['impedimentos']:continue
        for trecho in etapa['fluxo'].split(' → '):
            for nome in re.findall(r'(?:^| ou )([a-z][a-z0-9_]*)',trecho):
                if nome not in pilha:pilha.append(nome)
    return dict(perfis=perfis,etapas_bloqueadas=bloqueadas,
                ferramentas_sugeridas=pilha,automatico=not invalidos and all(
                    e['estado']=='viavel' for e in etapas),
                politica='Respeite a ordem das etapas. Resolva impedimentos e confirme condições antes do lote. Nunca troque de motor sem autorização.',
                recursos=dict(ram_livre_mib=hw.get('ram_livre_mib'),disco_livre_mib=hw['disco_livre_mib'],
                              gpu_local=hw.get('gpus',[]),quadros=carga['quadros']))


def estimar(piloto,etapas,carga,resolucao):
    """Use only a completed, fresh render from this client's own task directory."""
    import tarefas
    import filme
    doc=tarefas.consultar(piloto)
    if doc['estado']!='concluida':
        raise ValueError('A tarefa piloto precisa estar concluída.')
    r=doc['resultado']
    if doc['tipo']=='filmagem3d':
        tipos={'atuacao_3d','multivista'}
        w,h=r.get('dimensoes',(0,0))
        tempo=doc.get('tempo_s')
        n=r.get('quadros')
        motor='filmar_3d'
    elif doc['tipo']=='redesenho':
        motor=r.get('motor')
        tipos={chave for chave,valor in MOTORES.items() if valor==motor}
        w,h=r.get('largura'),r.get('altura')
        tempo=r.get('tempo_segundos')
        n=r.get('redesenhados')
        if r.get('retomados'):raise ValueError('Use um piloto sem quadros reaproveitados.')
    else:raise ValueError('Use uma tarefa piloto de filmar_3d ou redesenhar_video.')
    if not tipos.intersection(e['tipo'] for e in etapas):
        raise ValueError('O motor do piloto não corresponde ao pedido.')
    if not n or not tempo or tuple(sorted((w or 0,h or 0)))!=tuple(sorted(filme.PRESETS[resolucao])):
        raise ValueError('Use um piloto da mesma resolução, com tempo e quadros medidos.')
    return dict(motor=motor,piloto=piloto,quadros_medidos=n,tempo_medido_s=tempo,
                estimativa_s=round(tempo*carga['quadros']/n,2),
                criterio='Projeção linear apenas para esta etapa. Use mesmo nó, cena, modelo e parâmetros. Inclui custo de início, exclui fila e pode variar.')
