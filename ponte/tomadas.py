"""One 16 Hz planning clock. Render windows are distinct from editorial cuts."""
from __future__ import annotations
from dataclasses import dataclass
import math
import re
import unicodedata

PERFIS = {'combate': (1,3), 'corrida': (2,4), 'poder': (3,5),
          'dialogo': (4,7), 'paisagem': (5,7), 'geral': (2,5)}
ESPACO = ('supernova','estrela','buraco_negro','orbita','voo_luz')
GUIA = ('scail-2','scail-cpu','multianimate')
ANIME_I2V = ('animegen','anisora')
GERACAO = ('wan','fastwan',*ANIME_I2V)
MAX_TOMADAS = 64

def perfil(texto,motor):
    if motor=='duelo':return 'combate'
    if motor in ESPACO:return 'paisagem'
    t=unicodedata.normalize('NFKD',texto.casefold()).encode('ascii','ignore').decode()
    for nome,padrao in (
        ('poder',r'explos\w*|explod\w*|poder\w*|feiti[cç]\w*|magia|energy blast|spell|jutsu|raio\w*|lightning|shockwave'),
        ('corrida',r'corr(?:e|er|endo|ida|em)|sprint\w*|run(?:ning|s)?|chase|esquiv\w*|dodg\w*|persegu\w*|salt\w*|jump\w*'),
        ('combate',r'combat\w*|lut\w*|soco\w*|chut\w*|duel\w*|fight\w*|golpe\w*|ataqu\w*|attack\w*|kick\w*|punch\w*|battle\w*|batalha\w*|sparring'),
        ('dialogo',r'dialog\w*|convers\w*|talk\w*|speech|monologo|entrevista|interview|speaking'),
        ('paisagem',r'panoram\w*|paisage\w*|landscape\w*|mountains?|montanhas?|ocean\w*|univers\w*|espaco|nebul\w*|galax\w*|planet\w*|orbit\w*|space|stars?|cosm\w*|buraco negro|black hole|supernova')):
        if re.search(r'\b(?:'+padrao+r')\b',t):return nome
    return 'geral'

def separar(partes,tipos,segundos):
    # A pipe is an intentional edit. In a continuous neural shot the next
    # action can instead be written with an arrow or a temporal connective.
    grupos=[]
    for texto,motor in zip(partes,tipos):
        if motor not in GERACAO:
            grupos.append([texto])
            continue
        trechos=re.split(r'\s*(?:->|→)\s*',texto)
        if any(not x.strip() for x in trechos):
            raise ValueError('Indique a ação dos dois lados da seta.')
        if len(trechos)==1:
            candidatos=re.split(r'(?i)[,;.]\s+(?:em seguida|depois|ent[aã]o|e depois|and then|then|next)\s*,?\s+',texto)
            if len(candidatos)>1 and all(len(s.strip())>=3 for s in candidatos):
                trechos=candidatos
        grupos.append(trechos)
    if sum(map(len,grupos))>min(segundos,MAX_TOMADAS):
        # Never lose an explicit direction. A short natural sentence can be
        # rendered intact when there is no space for the implicit beats.
        grupos=[re.split(r'\s*(?:->|→)\s*',s) if t in GERACAO else [s] for s,t in zip(partes,tipos)]
    if sum(map(len,grupos))>min(segundos,MAX_TOMADAS):
        raise ValueError('Reserve pelo menos um segundo por ação e até 64 tomadas por produção.')
    return [(s.strip(),t,idx>0) for trechos,t in zip(grupos,tipos) for idx,s in enumerate(trechos)]

def _tempos(perfis,segundos):
    # Allocate time by genre. Preserve the minimum if the script fits.
    mins=[PERFIS[p][0] for p in perfis]
    if sum(mins)>segundos:mins=[1]*len(perfis)
    pesos=[sum(PERFIS[p]) for p in perfis]
    livre=4*(segundos-sum(mins))
    acumulado=anterior=0
    for minimo,peso in zip(mins,pesos):
        acumulado+=peso
        fim=round(livre*acumulado/sum(pesos))
        yield 16*minimo+4*(fim-anterior)
        anterior=fim

def dividir(quadros,teto=80,passo=1):
    if quadros<=0 or teto<=0:raise ValueError('Trecho sem duração.')
    qtd=math.ceil(quadros/teto)
    bordas=[0]+[passo*round(i*quadros/(qtd*passo)) for i in range(1,qtd)]+[quadros]
    return [b-a for a,b in zip(bordas,bordas[1:])]

@dataclass(frozen=True)
class Trecho:
    motor:str
    texto:str
    tipo:str
    cena:int
    inicio:int  # global 16 Hz ticks
    local:int
    total:int
    n:int
    ligacao:str
    origem:float=0.
    inferencia:int|None=None

    @property
    def segundos(self):return self.n/16

    def janela(self,fps):
        start=round(self.local*fps/16)
        return dict(inicio_quadro=start,total_quadros=round(self.total*fps/16),
                    quadros_trecho=round((self.local+self.n)*fps/16)-start)

    def resumo(self,i):
        info=dict(plano=i,cena=self.cena,inicio=self.inicio/16,segundos=self.segundos,
                  perfil=self.tipo,ligacao=self.ligacao,motor=self.motor)
        if self.motor=='scail-cpu' and self.inferencia:
            info.update(quadros_guia=self.n,quadros_rede=self.inferencia)
        return info

def programar(plan,segundos,cortes=None):
    guia=plan['motor'] in GUIA
    textos=plan['planos']
    tipos=plan.get('tipos',[plan['motor']]*len(textos))
    if guia:
        if not cortes:raise ValueError('Não há quadros utilizáveis no guia.')
        partes=[(textos[0],plan['motor'],False)]*len(cortes)
    else:partes=separar(textos,tipos,segundos)
    perfis=[perfil(t,m) for t,m,_ in partes]
    duracoes=[p['quadros'] for p in cortes] if guia else list(_tempos(perfis,segundos))
    out=[]
    inicio=0
    for j,((texto,motor,continua),tipo,total) in enumerate(zip(partes,perfis,duracoes)):
        if motor in ('duelo','prancha') and total>480:
            raise ValueError('Reserve até 30 s por duelo ou prancha. Separe novas ações com |.')
        teto=min(PERFIS[tipo][1],5 if motor in GERACAO or guia else 7)
        local=0
        for n in dividir(total,teto*16,1 if guia else 4):
            origem=0.
            nf=None
            if guia:
                origem=cortes[j]['inicio']+local/16
                fps=15 if motor=='multianimate' else 16
                nf=1+4*math.floor((n*fps/16-1)/4)
                if nf<(5 if motor=='scail-cpu' else 17):
                    raise ValueError(f'O guia tem uma tomada curta demais perto de {origem:.2f} s. Recorte entre os cortes.')
            ligacao='inicio' if not out else 'continua' if local or continua else 'corte'
            out.append(Trecho(motor,texto,tipo,j+1,inicio,local,total,n,ligacao,origem,nf))
            inicio+=n
            local+=n
    if inicio!=segundos*16 or not 1<=len(out)<=MAX_TOMADAS:
        raise ValueError('Confira a duração e divida em capítulos com até 64 tomadas cada.')
    return out
