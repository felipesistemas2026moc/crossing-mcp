"""Check the timing of a drawn exchange using supplied screen-space landmarks."""
from collections import defaultdict
from math import hypot
from typing import Annotated

from pydantic import Field, StrictBool, validate_call

from direcao_movimento import Ancora, FPS, Indice
from roteiro2d import Base, UV


Quadro = Annotated[int, Field(ge=1, le=10800)]
Escala = Annotated[float, Field(ge=.0001, le=10)]
Fracao = Annotated[float, Field(gt=0, le=1)]


class MarcaAcao(Base):
    cena: Indice = 1
    quadro: Quadro = Field(description='Quadro local do desenho, desde 1.')
    ator: Ancora
    ancoras: dict[Ancora, UV] = Field(min_length=1, max_length=36,
        description='UV estabilizado no plano. Marque quadril, sola_esq, sola_dir e os pontos do golpe.')
    altura: Escala | None = Field(None, description='Estatura em pé projetada na tela, em frações de sua altura. Não use a caixa de uma pose agachada.')
    guarda: StrictBool | None = Field(None, description='A defesa já está na linha de ataque neste desenho? Omitir se não for visível.')
    celula: int | None = Field(None, ge=1, le=256, description='Célula de origem na prancha, desde 1.')


class Impacto(Base):
    cena: Indice = 1
    quadro: Quadro = Field(description='Primeiro quadro previsto de contato físico, desde 1.')
    ator: Ancora
    ancora: Ancora
    outro: Ancora
    oposta: Ancora
    bloqueio: bool = Field(False, description='Exige a marca guarda no defensor.')
    transferir_peso: bool = Field(True, description='Use apenas em golpes com base no solo e pés visíveis.')
    quadro_efeito: Quadro | None = Field(None, description='Início real da faísca ou som de colisão, se houver.')


class CorteAcao(Base):
    cena: Annotated[int, Field(ge=2, le=100)]
    fator: Escala = Field(1., description='Escala projetada nova dividida pela anterior. Exemplo: 2 para aproximar ao dobro.')


def _check(ok, msg):
    if not ok:
        raise ValueError('CONTINUIDADE_ACAO: '+msg)


def _dist(a,b,aspecto):
    return hypot((a[0]-b[0])*aspecto,a[1]-b[1])


def _base(m):
    """Projected pelvis position relative to the span of both soles, from left to right."""
    if m and all(k in m.ancoras for k in ('sola_esq','sola_dir','quadril')):
        x,y=sorted(m.ancoras[k][0] for k in ('sola_esq','sola_dir'))
        if y-x>=.01:
            return (m.ancoras['quadril'][0]-x)/(y-x)
    return None


def _peso(e,trilha,first,when,limiar,report,add):
    atual=trilha.get(when)
    final=_base(atual)
    if final is None or e.ancora not in atual.ancoras:
        add('pendencias','peso_sem_base',e,when,'Marque quadril, as duas solas separadas e a ponta do golpe. Desative transferir_peso para golpes aéreos.')
        return
    # The attack axis must have a visible horizontal component for this 2D proxy.
    direcao=atual.ancoras[e.ancora][0]-atual.ancoras['quadril'][0]
    if abs(direcao)<.01:
        add('pendencias','eixo_indefinido',e,when,'Confira o peso na vista lateral. O ataque é quase vertical ou em profundidade.')
        return
    sentido=1 if direcao>0 else -1
    prev=[(q,_base(trilha.get(q))) for q in range(first,when)]
    valid=[(q,v) for q,v in prev if v is not None]
    if not valid:
        add('pendencias','sem_preparacao',e,when,'Marque o quadril e as solas na preparação para comparar com o contato.')
        return
    q,base=min(valid,key=lambda item:sentido*item[1])
    delta=sentido*(final-base)
    report.update(preparacao=q,transferencia=round(delta,4),quadril_na_base=round(final,4))
    if delta<limiar:
        add('avisos','peso_insuficiente',e,when,
            'Confira o apoio traseiro na preparação. Desloque o quadril para o apoio dianteiro antes da extensão ou revise a intenção.',
            desde=q,transferencia=round(delta,4))
    if not -.15<=final<=1.15:
        add('avisos','fora_da_base',e,when,
            'O quadril ultrapassa a base. Mostre outro apoio, queda ou passo de recuperação se houver desequilíbrio.')


def _impacto(e,tracks,start,stop,aspecto,tol,limiar,add):
    a=tracks[e.cena,e.ator]
    b=tracks[e.cena,e.outro]
    report=dict(cena=e.cena,ator=e.ator,outro=e.outro,previsto=e.quadro)
    distancias={}
    for q in range(start,stop+1):
        if q in a and q in b and e.ancora in a[q].ancoras and e.oposta in b[q].ancoras:
            distancias[q]=_dist(a[q].ancoras[e.ancora],b[q].ancoras[e.oposta],aspecto)
    hits=[q for q,d in distancias.items() if d<=tol+1e-9]
    nearest=min(hits,key=lambda q:abs(q-e.quadro),default=None)
    contact=nearest
    if contact is not None:
        while contact-1 in distancias and distancias[contact-1]<=tol+1e-9:
            contact-=1
    report['primeiro_contato_observado']=contact
    # A collision transient needs a visible approach, not a pose that
    # was already touching when the shot or the measurement began.
    if contact is not None and contact-1 in distancias and (
            not e.bloqueio or b[contact].guarda is True):
        x=(a[contact].ancoras[e.ancora][0]+b[contact].ancoras[e.oposta][0])/2
        report['deixa_sugerida']=dict(cena=e.cena,quadro=contact-1,x=round(x,5),
                                      evento='bloqueio' if e.bloqueio else 'impacto')
    if e.quadro not in distancias:
        add('pendencias','contato_sem_marcas',e,e.quadro,
            'Marque no quadro previsto tanto a ponta atacante quanto a superfície atingida.')
    else:
        report['distancia_na_batida']=round(distancias[e.quadro],5)
        if e.quadro not in hits:
            add('erros','impacto_sem_contato',e,e.quadro,
                'Corrija as duas poses para o encontro das superfícies ou mova a batida para o contato observado.',
                observado=contact,distancia=report['distancia_na_batida'])
        elif contact<e.quadro:
            add('avisos','contato_antecipado',e,contact,
                'Separe as pontas durante a aproximação ou antecipe o início do contato até este desenho.',previsto=e.quadro)
        elif contact>start and contact-1 not in distancias:
            add('pendencias','aproximacao_oculta',e,contact-1,'Marque as duas pontas antes do golpe para verificar a primeira aproximação.')
    if contact is not None and e.quadro_efeito is not None:
        if e.quadro_efeito<contact:
            if e.quadro_efeito in distancias and e.quadro_efeito not in hits:
                add('erros','efeito_sem_contato',e,e.quadro_efeito,
                    'Atrase o efeito de colisão até as pontas se tocarem.',alvo=contact)
            else:
                add('pendencias','efeito_sem_marcas',e,e.quadro_efeito,
                    'Confira a posição das duas pontas no início do efeito.')
        elif e.quadro_efeito>contact+1:
            add('avisos','efeito_atrasado',e,e.quadro_efeito,'Alinhe a entrada do som ou da faísca ao primeiro contato.',alvo=contact)
    when=contact or e.quadro
    if e.bloqueio:
        guard=b[when].guarda if when in b else None
        ready=next((q for q in range(when,stop+1) if q in b and b[q].guarda),None)
        report['guarda_no_contato']=guard
        if guard is None:
            add('pendencias','guarda_desconhecida',e,when,'Marque guarda no defensor no encontro das pontas.',ator=e.outro)
        elif not guard:
            add('erros','guarda_tardia' if ready else 'guarda_ausente',e,when,
                'Antecipe o antebraço do defensor até a linha do golpe. Mostre compressão no encontro.',
                ator=e.outro,pronta_em=ready)
        elif when-1 in b and b[when-1].guarda is False:
            add('avisos','guarda_sem_preparo',e,when-1,
                'Confira se a transição até a defesa cabe em um quadro. Desenhe a elevação do braço.',ator=e.outro)
    if e.transferir_peso:
        _peso(e,a,start,when,limiar,report,add)
    return report


@validate_call
def auditar_continuidade_acao(
    marcas:Annotated[list[MarcaAcao],Field(min_length=1,max_length=6000)],
    impactos:Annotated[list[Impacto],Field(max_length=400)]|None=None,
    cortes:Annotated[list[CorteAcao],Field(max_length=99)]|None=None,
    fps:FPS=24, aspecto:Annotated[float,Field(gt=0,le=10)]=16/9,
    tolerancia_contato:Fracao=.015, variacao_escala:Fracao=.18,
    salto_alturas:Escala=.45, limiar_peso:Fracao=.12
)->dict:
    """Audite a ordem da guarda, contato, peso, efeitos e escala entre cortes. Cena e quadro desde 1.
    Use UV estabilizado, altura projetada e quadril por ator. Para peso inclua sola_esq e sola_dir.
    Exemplo de impacto {"quadro":6,"ator":"A","ancora":"punho","outro":"B","oposta":"mao","bloqueio":true}.
    Marque a aproximação e a reação. Distância de contato em frações da altura da tela. Não detecta poses.
    Complete deixa_sugerida com fontes para sonorizar_cenas. O quadro da deixa já começa em zero."""
    tracks=defaultdict(dict)
    for m in marcas:
        track=tracks[m.cena,m.ator]
        _check(m.quadro not in track,'Repita o ator só uma vez em cada quadro e cena.')
        track[m.quadro]=m
    factors={c.cena:c.fator for c in cortes or []}
    _check(len(factors)==len(cortes or []),'Use um único fator por corte.')
    cenas={k[0] for k in tracks}
    _check(all(c in cenas and c-1 in cenas for c in factors),'Forneça marcas dos dois lados de cada corte.')
    issues={'erros':[],'avisos':[],'pendencias':[]}
    medidas={'intervalos':0,'cortes':0,'impactos':0,'transferencias':0}

    def add(tipo,codigo,origem,q,correcao,ator=None,**dados):
        nome=ator or origem.ator
        m=tracks[origem.cena,nome].get(q)
        issues[tipo].append(dict(codigo=codigo,cena=origem.cena,quadro=q,quadro_mcp=q-1,
                                 ator=nome,celula=m.celula if m else None,correcao=correcao,**dados))

    for (cena,ator),trilha in sorted(tracks.items()):
        seq=sorted(trilha.values(),key=lambda m:m.quadro)
        prev=tracks.get((cena-1,ator))
        if prev:
            a,b=prev[max(prev)],seq[0]
            if a.altura and b.altura:
                medidas['cortes']+=1
                ratio=b.altura/a.altura
                fator=factors.get(cena,1.)
                if abs(ratio/fator-1)>variacao_escala+1e-9:
                    add('erros' if cena in factors else 'avisos','escala_no_corte',b,b.quadro,
                        'Confira o tamanho em pé no fim do plano anterior. Corrija a escala ou declare o fator de aproximação.',
                        fator_observado=round(ratio,4),referencia=fator)
            else:
                add('pendencias','escala_sem_altura',b,b.quadro,'Marque altura nos dois lados do corte.')
        for a,b in zip(seq,seq[1:]):
            if not (a.altura and b.altura and 'quadril' in a.ancoras and 'quadril' in b.ancoras):
                continue
            medidas['intervalos']+=1
            dt=b.quadro-a.quadro
            desloc=_dist(a.ancoras['quadril'],b.ancoras['quadril'],aspecto)
            speed=desloc*fps/(dt*24*(a.altura+b.altura)*.5)
            if speed>salto_alturas:
                add('avisos','possivel_teleporte',b,b.quadro,
                    'Confira a trajetória do quadril, a estabilização da câmera e o desenho de passagem. Preserve saltos intencionais.',
                    desde=a.quadro,alturas_por_1_24s=round(speed,4))
    rel=[]
    events=sorted(impactos or [],key=lambda e:(e.cena,e.ator,e.outro,e.ancora,e.oposta,e.quadro))
    janela=max(2,round(fps*.25))
    def pair(e):
        return e.cena,e.ator,e.outro,e.ancora,e.oposta
    for i,e in enumerate(events):
        _check(e.ator!=e.outro,'Identifique dois atores diferentes no impacto.')
        first,last=max(1,e.quadro-janela),min(10800,e.quadro+janela)
        if i and pair(events[i-1])==pair(e):
            _check(events[i-1].quadro!=e.quadro,'Impacto duplicado.')
            first=max(first,(events[i-1].quadro+e.quadro)//2+1)
        if i+1<len(events) and pair(events[i+1])==pair(e):
            last=min(last,(events[i+1].quadro+e.quadro)//2)
        report=_impacto(e,tracks,first,last,aspecto,tolerancia_contato,limiar_peso,add)
        medidas['impactos']+=int('distancia_na_batida' in report)
        medidas['transferencias']+=int('transferencia' in report)
        rel.append(report)
    if not any(medidas.values()):
        add('pendencias','sem_medicao',marcas[0],marcas[0].quadro,
            'Inclua altura e quadril em quadros sucessivos, o mesmo ator entre cortes ou um impacto com as duas pontas.')
    estado=('corrigir' if issues['erros'] else 'inconclusivo' if issues['pendencias']
            else 'revisar' if issues['avisos'] else 'sem_alertas_nas_medicoes')
    return dict(estado=estado,medicoes=medidas,impactos=sorted(rel,key=lambda r:(r['cena'],r['previsto'])),
                totais={k:len(v) for k,v in issues.items()},
                **{k:sorted(v,key=lambda r:(r['cena'],r['quadro'],r['ator']))[:80] for k,v in issues.items()},
                limites='Até 80 apontamentos por tipo. Só mede marcas fornecidas. Peso é o deslocamento projetado do quadril entre as solas. Perspectiva e oclusão exigem revisão. quadro_mcp começa em 0 para sonorizar_cenas.')
