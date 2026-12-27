"""Directed environmental reactions. Everything is authored in pre-camera shot space."""
from math import ceil, hypot
from typing import Literal
from pydantic import Field, model_validator

import filme as f
import articulacao2d as arm
import planos2d
from roteiro2d import Base, Efeito, Nome, Plano, Tempo, UV


class Gatilho(Base):
    tipo:Literal["passo","arrancada","queda","bloqueio","emissao"]
    superficie:Literal["agua","água","poca","poça","terra","rocha","metal","folhagem","ar"]
    segundo:Tempo
    camada:Nome|None=None
    ancora:Nome|None=None
    ponto:UV|None=Field(None,description="UV do plano antes da câmera. Ou use camada e ancora.")
    vetor:tuple[float,float]|None=Field(None,description="Direção do impacto em UV do plano. Y positivo para baixo.")
    intensidade:float=Field(1.,ge=.15,le=2)
    atraso:float=Field(0.,ge=0,le=1,description="Atraso da resposta do meio. Conserva o ponto original.")
    sombra:bool=Field(False,description="Sombra sob o ator. Exige pose de contato no instante exato.")
    poder:Literal["fogo","agua","arco_eletrico"]|None=None
    alcance:float=Field(.42,ge=.03,le=1.5,description="Alcance do poder em frações da altura.")

    @model_validator(mode="after")
    def validar(self):
        if bool(self.camada)!=bool(self.ancora) or (self.ponto is None)!=bool(self.camada):
            raise ValueError("AMBIENTE_ORIGEM: use ponto ou o par camada e ancora.")
        if self.vetor and not 1e-6 <= hypot(*self.vetor) <= 100:
            raise ValueError("AMBIENTE_VETOR: informe uma direção não nula.")
        if self.poder and (self.tipo!="emissao" or not self.vetor):
            raise ValueError("AMBIENTE_PODER: use emissao com vetor e poder.")
        if self.sombra and (not self.camada or self.tipo not in ("passo","queda","arrancada")):
            raise ValueError("AMBIENTE_SOMBRA: use âncora de contato com o piso.")
        return self


def _origin(g,graph,t,tela):
    if g.ponto is not None:
        return g.ponto
    state=graph.estados(t)[0].get(g.camada)
    if state is None or state.alfa<=0 or g.ancora not in state.anchors:
        raise ValueError("AMBIENTE_ANCORA: camada invisível, inativa ou âncora ausente no contato.")
    point=tuple(map(float,state.ponto(g.ancora)/tela))
    if not all(0<=v<=1 for v in point):
        raise ValueError("AMBIENTE_FORA: contato fora do plano.")
    if g.sombra:
        c=graph.layers[g.camada]
        key=next((k for k in c.poses if abs(k.segundo+c.atraso-t)<1e-6),None)
        if c.papel!="ator" or key is None or c.instancias:
            raise ValueError("AMBIENTE_SOMBRA: use uma pose de ator sem cópias no quadro do contato.")
        key.chao=point[1]
        key.sombra=max(key.sombra,min(.65,.33*g.intensidade))
    return point


def _reaction(plan,g,graph,tela,fps):
    n=round(plan.duracao*fps)
    frame=ceil(g.segundo*fps-1e-8)
    start=frame+ceil(g.atraso*fps-1e-8)
    if start+1>=n:
        raise ValueError("AMBIENTE_TEMPO: reserve pelo menos dois quadros para a reação.")
    origin=_origin(g,graph,frame/fps,tela)
    surface={"água":"agua","poça":"poca"}.get(g.superficie,g.superficie)
    level=dict(passo=.45,arrancada=.75,queda=1.3,bloqueio=.85,emissao=1.)[g.tipo]*g.intensidade
    strength=level**.5
    indices=[]
    aspect=tela[0]/tela[1]
    dx,dy=g.vetor or (0.,0.)
    length=hypot(dx*aspect,dy) or 1.
    dx,dy=dx*aspect/length,dy/length
    def dest(x,y):
        return origin[0]+x/aspect,origin[1]+y
    def add(kind,delay,duration,radius,color,count,gravity=0.,gain=1.,target=None):
        i=start+round(delay*fps)
        if i+1>=n:
            i=n-2
        end=min(plan.duracao,(i+max(2,round(duration*fps)))/fps)
        plan.efeitos.append(Efeito(tipo=kind,inicio=i/fps,fim=end,origem=origin,destino=target,
                            cor=color,raio=radius*strength,gravidade=gravity*strength,
                            intensidade=min(2.,gain*strength),quantidade=max(1,round(count*strength))))
        indices.append(len(plan.efeitos))

    if g.tipo in ("bloqueio","emissao"):
        add("brilho",0,.14,.065,"#FFE5AC",1,gain=.8)
        if g.tipo=="bloqueio":
            add("fagulhas",0,.28,.18,"#FFC279",26,.15)
        if g.poder:
            add(g.poder,0,.44,.1,None,130 if g.poder!="arco_eletrico" else 12,
                target=dest(dx*g.alcance,dy*g.alcance))
    if surface in ("agua","poca"):
        size=(.13 if surface=="agua" else .08)*strength
        for sign in (-1,1):
            add("agua",0,.29,.036,"#8AD8F6",28,gain=.76,
                target=dest(size*(sign*.7+dx*.43),-size*(.52+.15*abs(dy))))
        add("particulas",.022,.35,.115,"#B7E8FE",32,.23,.65)
        add("deslocamento",.052,.46,.16,None,1,gain=.55)
    elif surface in ("terra","rocha","folhagem"):
        add("poeira",.034,.45,.14,"#CFB28A" if surface!="rocha" else "#AEAAA8",66,-.14,.86)
        if surface=="folhagem":
            add("folhas",.02,.66,.12,"#86A351",19,1.5,.93,dest(.17*dx*strength,-.12*strength))
        else:
            add("particulas",0,.32,.097,"#DEC29F" if surface=="terra" else "#A6A4A1",24,.2,.64)
    elif surface=="metal":
        add("fagulhas",.018,.37,.16,"#FFB356",22,.25)
    elif surface=="ar" and g.tipo not in ("bloqueio","emissao"):
        raise ValueError("AMBIENTE_SUPERFICIE: indique o piso do passo ou da queda.")
    if g.tipo=="queda":
        add("deslocamento",0,.21,.15,None,1,gain=.64)
    if g.vetor and g.tipo!="emissao":
        # A short directional accent beside the contact, never an emitter stuck to a moving limb.
        sign=-1. if g.tipo in ("passo","arrancada","bloqueio") else 1.
        add("rastro",0,.15,.038,"#E0CEAE" if surface=="terra" else "#B6D6EA",1,gain=.35,
            target=dest(sign*dx*.088*strength,min(0.,dy*sign)*.088*strength))
    tag=g.poder or g.tipo
    cue=dict(segundo=start/fps,tipo=tag+"_"+surface,ganho=round(min(1.,.7*strength),3),
             panoramica=round(origin[0]*2-1,4))
    return dict(tipo=g.tipo,superficie=surface,contato_s=frame/fps,inicio_s=start/fps,
                origem=list(origin),vetor=g.vetor,efeitos=indices),cue


def reagir_ambiente(plano:Plano,gatilhos:list[Gatilho],resolucao:f.Resolucao="hd",
                    formato:f.Formato="horizontal",fps:Literal[24,25,30,50,60]=24)->dict:
    """Enriqueça um plano de anime com reações fixadas no ponto do contato antes da câmera.
    Use ponto UV ou camada e ancora. Reutilize plano em criar_sequencia na mesma resolução,
    formato e fps. Eventos sonoros são marcações locais para sonorização e revisão."""
    if not 1<=len(gatilhos)<=32 or fps not in (24,25,30,50,60):
        raise ValueError("AMBIENTE_PARAMETROS: use de 1 a 32 gatilhos e o fps da sequência.")
    plan=Plano.model_validate(plano).model_copy(deep=True)
    if plan.tipo!="anime":
        raise ValueError("AMBIENTE_TIPO: apenas planos de anime.")
    triggers=[Gatilho.model_validate(g) for g in gatilhos]
    w,h=f.PRESETS[resolucao]
    tela=(h,w) if formato=="vertical" else (h,h) if formato=="quadrado" else (w,h)
    graph=None
    if any(g.camada for g in triggers):
        dims={c.nome:planos2d.carregar_faixa(c).shape[1::-1] for c in plan.camadas}
        graph=arm.Grafo(plan,dims,*tela)
    reactions=[]
    cues=[]
    for g in sorted(triggers,key=lambda g:g.segundo+g.atraso):
        reaction,cue=_reaction(plan,g,graph,tela,fps)
        reactions.append(reaction)
        cues.append(cue)
    result=Plano.model_validate(plan.model_dump())
    checked=planos2d.verificar(result,fps,tela)
    return dict(plano=result.model_dump(mode="json",exclude_none=True,exclude_defaults=True),
                reacoes=reactions,eventos_sonoros=cues,recursos=checked["recursos"],
                resolucao=resolucao,formato=formato,fps=fps,substituicoes=[],
                limites="Acentos 2D procedurais, sem simulação de fluidos ou geração de áudio. "
                        "Sombras usam o centro do ator. Índices de efeitos começam em 1.")
