"""Executable editorial examples at 24 fps. Slots are roles, never character IDs.

An exemplar supplies a timing target for a compatible phrase, not a new cast,
new actions, a new setting, or a replacement for missing artwork.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Passo:
    fase: str
    papel: int
    duracao: int
    objetivo: str


# The three phrases together describe a seven-second example. A shorter
# contiguous match can teach the hand-off even without the same opening.
EXEMPLOS = {
    'leitura': (
        Passo('olhar',0,10,'Estabelecer o alvo pelo olhar antes de acelerar.'),
        Passo('guarda_multi',1,18,'Mostrar a mesma guarda por três vistas sem inverter o adversário.'),
    ),
    'aproximacao': (
        Passo('avanco',0,16,'Marcar o impulso e a direção de saída.'),
        Passo('avanco',1,13,'Responder no sentido oposto e fechar a distância.'),
        Passo('golpe',0,21,'Reunir os corpos no contato e deixar o impacto legível.'),
    ),
    'investida_defesa': (
        Passo('ataque',0,11,'Mostrar a decisão antes do gesto.'),
        Passo('preparo',0,14,'Preparar o tronco e posicionar os braços.'),
        Passo('carga',0,16,'Mostrar a origem da energia antes da extensão.'),
        Passo('lancamento',0,17,'Acelerar a mão até o ápice e preservar a direção do ataque.'),
        Passo('reacao',1,12,'Mostrar a resposta de quem recebe o golpe.'),
        Passo('choque',1,20,'Estabelecer a defesa, juntar os adversários no impacto e ler o recuo.'),
    ),
}


# A continuous performance has its own exposure budget. These marks take
# priority over short fragments learned from action montages.
INTERPRETACAO = {
    'decisao': Passo('ataque',0,54,'Sustentar o rosto, parar a câmera na troca de expressão e ler a decisão.'),
    'gesto': Passo('carga',0,36,'Passar dos braços ao detalhe da mão no mesmo eixo. Formar a energia no gesto.'),
    'energia': Passo('carga',0,22,'Apresentar a origem da energia antes do lançamento.'),
    'resposta': Passo('reacao',1,17,'Ler o adversário durante a carga, antes de soltar a técnica.'),
    'soltura': Passo('lancamento',0,18,'Voltar à mão com o poder já formado e completar o arco do braço.'),
    'encontro': Passo('choque',1,24,'Enquadrar a defesa antes de reunir os dois no contato.'),
}


def exemplos(script):
    """Use the longest contiguous match with consistent attacker/defender roles."""
    matches=[None]*len(script)
    for start,b in enumerate(script):
        if matches[start]:continue
        best=[]
        for nome,steps in EXEMPLOS.items():
            for offset,step in enumerate(steps):
                flip=b.role ^ step.papel
                part=[]
                for actual,ref in zip(script[start:],steps[offset:]):
                    phase=actual.fase or actual.action
                    if phase!=ref.fase or actual.role!=(ref.papel ^ flip):break
                    if phase in ('choque','golpe') and actual.close:break
                    if phase=='choque' and not actual.eco:break
                    if phase not in ('choque','golpe') and not actual.close:break
                    part.append(dict(exemplo=nome,referencia_24fps=ref.duracao,objetivo=ref.objetivo))
                if len(part)>len(best):best=part
        if len(best)>=2:
            matches[start:start+len(best)]=best
    for i,b in enumerate(script):
        ref=INTERPRETACAO.get(getattr(b,'leitura',''))
        if ref:
            matches[i]=dict(exemplo='decisao_e_contracampo',referencia_24fps=ref.duracao,
                            objetivo=ref.objetivo)
    return matches


def ajustar(cuts,floors,lessons):
    """Blend example and neural budgets inside a phrase. Keep hard minima."""
    result=cuts.copy()
    i=0
    while i<len(lessons):
        if not lessons[i]:
            i+=1
            continue
        j=i+1
        while j<len(lessons) and lessons[j] and lessons[j]['exemplo']==lessons[i]['exemplo']:
            j+=1
        total=cuts[j]-cuts[i]
        room=total-sum(floors[i:j])
        targets=[s['referencia_24fps'] for s in lessons[i:j]]
        extra=[max(0,total*ref/sum(targets)-base) for ref,base in zip(targets,floors[i:j])]
        prior=cuts[i]
        if room>0 and sum(extra)>0:
            for k in range(i+1,j):
                prior+=floors[k-1]+room*extra[k-i-1]/sum(extra)
                result[k]=max(result[k-1]+floors[k-1],min(cuts[j]-sum(floors[k:j]),
                               int(.5*cuts[k]+.5*prior+.5)))
        i=j
    return result


def cortes(take,start):
    """A cut list on the output clock. End frame is exclusive."""
    views={v['quadro']:v['vista'] for v in take['vistas']}
    detail=take['detalhe_ambiente'] or {}
    bounds=[0,*take['cortes_internos'],take['quadros']]
    result=[]
    for i,(a,b) in enumerate(zip(bounds,bounds[1:])):
        view=views.get(a,take['enquadramento'])
        if detail.get('quadro')==a:view=detail['motivo']
        if take['fase']=='choque' and len(bounds)>2:
            view='defesa' if i==0 else 'contato'
        result.append(dict(inicio=start+a,fim_exclusivo=start+b,vista=view))
    return result
