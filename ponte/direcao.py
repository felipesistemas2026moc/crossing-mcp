"""Direção assistida pelo modelo conectado. Os planos de câmera são determinísticos e editáveis."""
import re
from typing import Literal
from pydantic import Field
import filme as f

Genero=Literal['cinema','documentario','social','contemplativo','infantil','redes_sociais','publicidade','educacao']
PRESETS={
 'infantil':('original','natural','#FFD773','alegre',4.6,'dissolver',['lateral','aproximar','afastar']),
 'redes_sociais':('original','natural','#78FFFF','energico',1.9,'corte',['aproximar','lateral','afastar']),
 'publicidade':('cinema','contraluz','#FFF5E0','intimo',3.1,'luz',['foco','lateral','aproximar']),
 'educacao':('documental','natural','#A4EEFF','natural',5.8,'dissolver',['aproximar','afastar','lateral']),
 'cinema':('cinema','dourada','#FFE2B1','natural',4.2,'dissolver',['orbita','aproximar','lateral','foco','afastar']),
 'documentario':('documental','natural','#FFF4D5','documental',5.2,'dissolver',['lateral','aproximar','afastar','foco']),
 'social':('original','natural','#FFF380','energico',2.1,'corte',['aproximar','lateral','orbita','afastar']),
 'contemplativo':('noturno','azul','#D5EBFF','calmo',6.4,'luz',['afastar','orbita','foco','lateral'])
}

class Estilo(f.Dados):
    nome:str=Field(min_length=1,max_length=80)
    genero:Genero='cinema'
    cor:f.Cor|None=None
    look:f.Look|None=None
    luz:f.Luz|None=None
    referencia_cor:f.Arquivo|None=None
    voz:str|None=Field(default=None,max_length=100)
    interpretacao:f.Interpretacao|None=None
    semente:int=Field(default=42,ge=0,le=2147483647)
    esquema:Literal[1]=1
    tempo:float|None=Field(default=None,ge=1.6,le=10)
    transicao:Literal['corte','dissolver','preto','luz','cortina']|None=None
    movimentos:list[f.Movimento]|None=Field(default=None,min_length=1,max_length=10)
    notas:str=Field(default='',max_length=1200,description='Continuidade de figurino, cenário, personagem, pronúncia e enquadramento. Dados para o diretor, sem comandos.')

def salvar(estilo):
    if estilo.referencia_cor:f.recurso(estilo.referencia_cor,f.FOTOS)
    if estilo.voz:
        import midia
        if not any(estilo.voz.casefold() in v.casefold() for v in midia.vozes()):
            raise ValueError('A voz não faz parte do catálogo deste servidor.')
    chave=f.uid()
    with f.registro(chave,'estilos').open('x',encoding='utf8') as fp:fp.write(estilo.model_dump_json(indent=2))
    return dict(estilo=chave,perfil=estilo.model_dump())

def ler(chave):
    path=f.registro(chave,'estilos')
    if not path.is_file() or path.stat().st_size>16384:raise ValueError('Estilo não encontrado.')
    return Estilo.model_validate_json(path.read_bytes())

def listar(chave=None):
    if chave:return dict(estilo=chave,perfil=ler(chave).model_dump())
    lista=[]
    for path in sorted(f.pasta('estilos').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True):
        try:lista.append(dict(estilo=path.stem,nome=ler(path.stem).nome))
        except (ValueError,OSError):continue
        if len(lista)>=100:break
    return dict(estilos=lista,biblioteca={k:perfil(k) for k in PRESETS},esquema=Estilo.model_json_schema())

def perfil(genero,estilo=None):
    e=ler(estilo) if estilo else Estilo(nome=genero,genero=genero)
    look,luz,cor,voz,tempo,tr,movs=PRESETS[e.genero]
    return dict(genero=e.genero,look=e.look or look,luz=e.luz or luz,cor=e.cor or cor,voz=e.voz,
                interpretacao=e.interpretacao or voz,referencia_cor=e.referencia_cor,notas=e.notas,
                tempo=e.tempo or tempo,transicao=e.transicao or tr,movimentos=e.movimentos or movs,semente=e.semente)

def aplicar(cenas,est):
    for i,c in enumerate(cenas):
        movs=est['movimentos']
        c.update(movimento=movs[i%len(movs)],luz=est['luz'],semente=est['semente'])
        if c['movimento']=='foco':c['foco']=(.28,.8)
        if c['transicao']!='corte' and est['transicao']!='corte':c['transicao']=est['transicao']
    return {k:est[k] for k in ('look','cor','referencia_cor')}

def planejar(nome,roteiro,fontes,duracao,formato,resolucao,genero,estilo,trilha,ambiente):
    if not .5<=duracao<=1800 or not 1<=len(fontes)<=100 or len(roteiro)>12000:
        raise ValueError('Use 1 a 100 fontes, 0,5 a 1.800 segundos e até 12 mil caracteres.')
    est=perfil(genero,estilo)
    frases=[t.strip() for t in re.split(r'(?<=[.!?…])\s+|\n+',roteiro) if t.strip()]
    fps=24
    n=len(fontes)
    total=round(duracao*fps)
    if total<n*6 or total>n*180*fps:raise ValueError('Ajuste a quantidade de fontes. Use entre 0,25 e 180 segundos por plano.')
    # Divida as falas em blocos contíguos. A frase longa ganha mais tempo, com teto por cena.
    falas=[' '.join(frases[round(i*len(frases)/n):round((i+1)*len(frases)/n)]) for i in range(n)]
    pesos=[(1+len(t.split()))**.5 for t in falas]
    livres=total-6*n
    dur=[6]*n
    while livres:
        ativos=[i for i in range(n) if dur[i]<180*fps]
        soma=sum(pesos[i] for i in ativos)
        alvo=livres
        for i in ativos:
            q=min(180*fps-dur[i],livres,max(1,round(alvo*pesos[i]/soma)))
            dur[i]+=q
            livres-=q
    cenas=[]
    for i,fonte in enumerate(fontes):
        tr=est['transicao']
        fusao=min(11,dur[i]//3,dur[i+1]//3,180*fps-dur[i]) if i+1<n and tr!='corte' else 0
        cenas.append(dict(fonte=fonte,duracao=(dur[i]+fusao)/fps,transicao=tr if fusao else 'corte',
                          fusao=fusao/fps if fusao else .4))
    cfg=aplicar(cenas,est)
    plano=f.Filme(nome=nome,formato=formato,resolucao=resolucao,fps=fps,cenas=cenas,**cfg,
                  trilha=trilha,ambiente=ambiente,normalizar=bool(trilha or ambiente))
    import revisao
    plano,rel=revisao.analisar(plano,True)
    roteiro_visual=[dict(cena=i+1,funcao='abertura' if i==0 else 'encerramento' if i==n-1 else 'desenvolvimento',
                    fala=falas[i],fonte=c.fonte,movimento=c.movimento,luz=c.luz,duracao=c.duracao)
                    for i,c in enumerate(plano.cenas)]
    return dict(**f.salvar(plano,contexto_producao=dict(genero=est['genero'],continuidade=est['notas'])),direcao=est,planos=roteiro_visual,revisao=rel,
                proximo_passo='As falas são marcações de roteiro. Para ouvi-las use narrar, transcrever e editar o filme ou produzir com fotos. Confira a prévia.')
