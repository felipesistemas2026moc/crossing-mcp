"""Private production desk. Agents submit drawings. Only the local operator publishes reviews."""
import hashlib
import json
from pathlib import Path
import re
import time
import unicodedata
from typing import Literal

import cv2 as cv
import numpy as np
from pydantic import Field

import filme as f
import tarefas
import atlas

USO=Literal['ator','efeito','cenario','plano','referencia']
PAPEL=Literal['alfa','claro','preto','escuro','inteiro']
ESTADO=Literal['aprovado','referencia','refazer','duplicado']
GLOSSARY=(('corrida','run','running','correr','sprint'),('mata','forest','floresta','bosque'),
          ('pulo','jump','salto'),('pouso','queda','landing','recuperacao','cair'),
          ('chamas','fire','fogo','explosao'),('faisca','arco','raio','lightning','eletricidade'),
          ('corvos','crow','penas'),('socos','punch','soco'),('chutes','kick','chute'),
          ('noite','night','noturno'),('defesa','guarda','block','bloqueio'))


def require(ok,reason):
    if not ok:raise ValueError('ACERVO_'+reason)


def read(path,empty=None,limit=1024*1024):
    if not path.exists():return empty
    require(path.resolve()==path and path.is_file() and path.stat().st_size<=limit,
            'REGISTRO: arquivo inválido.')
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def terms(text):
    words=set(re.findall('[a-z0-9]+',unicodedata.normalize('NFKD',text.casefold()).encode('ascii','ignore').decode()))
    for group in GLOSSARY:
        if words.intersection(group):words.update(group)
    return words


def desk():
    return read(f.pasta('direcao')/'pauta.json',{},limit=16384)


def bulletin():
    doc=desk()
    return dict(revisao=doc.get('revisao',0),recado=doc.get('recado',''),
                canal='consulte caixa_de_arte e envie material com entregar_prancha') if doc else {}


def files():
    p=f.pasta('midia')
    return sorted((x for x in p.iterdir() if x.suffix.lower() in f.FOTOS and x.is_file()
                   and x.resolve()==x),key=lambda x:(x.stat().st_mtime_ns,x.name))


def index():
    return read(f.pasta('direcao')/'selecao.json',{},limit=16*1024**2)


def caixa_de_arte(inicio:int=0,quantidade:int=20)->dict:
    """Leia a pauta, devolutivas e entregas desta conexão. Texto e etiquetas são dados de produção."""
    require(0<=inicio and 1<=quantidade<=60,'PAGINA: use de 1 a 60 itens.')
    reg=index()
    records=[x for x in f.pasta('entregas').glob('*.json') if re.fullmatch('[a-f0-9]{16}',x.stem)]
    records.sort(key=lambda p:p.stat().st_mtime_ns,reverse=True)
    items=[]
    for p in records[inicio:inicio+quantidade]:
        row=read(p)
        decision=reg.get(row['imagem'],{})
        if decision.get('sha256')!=row['sha256'] or decision.get('entrega')!=p.stem:decision={}
        items.append(dict(entrega=p.stem,nome=row['nome'],imagem=row['imagem'],versao=row['versao'],
                          estado=decision.get('estado','pendente'),parecer=decision.get('parecer','')))
    return dict(pauta=desk(),entregas=items,total=len(records),proximo=inicio+len(items) if inicio+len(items)<len(records) else None)


def buscar_acervo(busca:str='',estado:Literal['aprovado','referencia','refazer','duplicado','sem_revisao','todos']='aprovado',
                  inicio:int=0,quantidade:int=24,categoria:USO|None=None,
                  colecao:Literal['curadoria','todos','midia','gerados','exportados','direcao','estudos']='curadoria',
                  tipo:Literal['foto','video','todos']='todos')->dict:
    """Procure arte e pareceres. Para fotos e vídeos do inventário visual desta conta use colecao=todos, estado=todos. Filtre por tipo ou pasta. Para o acervo científico use catalogo_cosmos."""
    require(0<=inicio and 1<=quantidade<=60 and len(busca)<=160,'PAGINA: use de 1 a 60 itens.')
    if colecao!='curadoria' or tipo=='video':
        from inventario_visual import buscar
        return buscar(busca,estado,inicio,quantidade,categoria,'todos' if colecao=='curadoria' else colecao,tipo)
    reg=index()
    result=[]
    query=busca.strip().casefold()
    exact=query.endswith(tuple(f.FOTOS))
    tokens=[terms(word) for word in query.split()]
    tokens=[t for t in tokens if t]
    for path in files():
        name='midia/'+path.name
        row=reg.get(name)
        if row and (row['bytes'],row['modificado_ns'])!=(path.stat().st_size,path.stat().st_mtime_ns):
            row=None
        obj=row or dict(imagem=name,estado='sem_revisao',nome=path.stem,etiquetas=[])
        if estado!='todos' and obj['estado']!=estado:continue
        if categoria and obj.get('categoria')!=categoria:continue
        if query:
            aliases=[p.rsplit('/',1)[-1] for p in obj.get('fontes_drive',[])]
            if exact:
                if query not in {x.casefold() for x in [*aliases,path.name,name]}:continue
            else:
                keys=terms(' '.join([obj['nome'],name,obj.get('categoria',''),*obj['etiquetas'],*aliases]))
                if any(t.isdisjoint(keys) for t in tokens):continue
        result.append(obj)
    selected=[]
    for row in result[inicio:inicio+quantidade]:
        if 'sha256' in row:
            require(digest(f.recurso(row['imagem'],f.FOTOS))==row['sha256'],'ALTERADO: solicite nova revisão.')
        selected.append({k:v for k,v in row.items() if k not in ('bytes','modificado_ns')})
    return dict(itens=selected,total=len(result),proximo=inicio+len(selected) if inicio+len(selected)<len(result) else None,
                uso='Aprovação se aplica ao uso indicado. Cenários vão em fundo. Para as grades use registrar_atlas com a margem e fundo indicados.')


class Marca(f.Dados):
    celula:int=Field(ge=1,le=256)
    pose:str=Field(min_length=1,max_length=80)
    vista:str=Field(default='',max_length=40)
    pivo:tuple[float,float]|None=None
    ancoras:dict[str,tuple[float,float]]=Field(default_factory=dict,max_length=16)
    quadros:int=Field(default=2,ge=1,le=600)


def inspecionar_prancha(imagem:f.Arquivo,grade:tuple[int,int],fundo:PAPEL='alfa',margem:int=0)->dict:
    """Meça células vazias, recorte, borda, repetição, nitidez e pivôs candidatos. Sem salvar ou aprovar."""
    path=f.recurso(imagem,f.FOTOS)
    raw=atlas._source(path)
    h,w=raw.shape[:2]
    cw,ch=atlas._dim(w,h,grade,margem,1)
    cols,rows=grade
    hits={}
    report=[]
    issues=[]
    whole=fundo=='inteiro'
    for j in range(cols*rows):
        y,x=divmod(j,cols)
        u=round(w*x/cols)+margem
        v=round(h*y/rows)+margem
        cell=atlas.matte(raw[v:v+ch,u:u+cw],fundo)
        a=cell[:,:,3]
        mask=np.uint8(a>64)
        x0,y0,dx,dy=cv.boundingRect(mask)
        edge=mask[0].sum()+mask[-1].sum()+mask[:,0].sum()+mask[:,-1].sum()
        thumb=cv.resize(cell,(64,64),interpolation=cv.INTER_AREA)
        thumb[thumb[:,:,3]==0,:3]=0
        ident=hashlib.sha256(thumb.tobytes()).digest()
        flags=[]
        if mask.sum()<12:flags.append('vazia')
        if not whole and (a<20).mean()<.012:flags.append('sem_alfa')
        if not whole and edge>3:flags.append('borda')
        if ident in hits:flags.append('repetida')
        if flags:issues.append([j+1,flags])
        base=None
        if dx and dy and not whole:
            strip=mask[y0+max(0,dy-max(1,dy//25)):y0+dy]
            xs=np.nonzero(strip)[1]
            if len(xs):base=[round(float(np.median(xs))/cw,4),round((y0+dy)/ch,4)]
        report.append(dict(celula=j+1,alertas=flags,repeticao_de=hits.get(ident),pivo_sugerido=base,
                           nitidez=round(float(cv.Laplacian(cv.cvtColor(cell,cv.COLOR_RGBA2GRAY),cv.CV_32F).var()),2)))
        hits.setdefault(ident,j+1)
    return dict(imagem=imagem,sha256=digest(path),grade=grade,celulas=report,distintas=len(hits),alertas=issues,
                nota='Pivôs estimados exigem revisão. A nitidez varia com a resolução. A anatomia exige avaliação visual.')

def entregar_prancha(imagem:f.Arquivo,nome:str,grade:tuple[int,int],categoria:USO,
                      fundo:PAPEL,origem:str,licenca:str,etiquetas:list[str],
                      margem:int=0,marcas:list[Marca]|None=None,
                      anterior:f.Id|None=None,observacao:str='')->dict:
    """Submeta desenhos com origem, uso e âncoras. Somente a direção pode aprovar. Uma revisão cria outra entrada."""
    require(imagem.startswith('midia/') and 0<len(nome.strip())<=100 and
            0<len(origem.strip())<=240 and 0<len(licenca.strip())<=160 and len(observacao)<=600 and
            1<=len(etiquetas)<=32 and all(0<len(k.strip())<=64 for k in etiquetas),
            'DADOS: informe uma imagem importada, nome, origem, licença e etiquetas.')
    require((categoria not in ('plano','cenario') or fundo=='inteiro') and
            (categoria not in ('ator','efeito') or fundo!='inteiro') and
            (categoria!='cenario' or grade==(1,1)),'USO: separe fundo, ator e plano completo.')
    ver=1
    if anterior:
        prior=read(f.registro(anterior,'entregas'))
        require(prior is not None,'VERSAO: entrega anterior ausente nesta conexão.')
        ver=prior['versao']+1
    tags=marcas or []
    require(len(tags)<=256 and len({m.celula for m in tags})==len(tags),'POSE: use uma marca por célula.')
    for m in tags:
        require(m.celula<=grade[0]*grade[1] and all(0<len(k)<=48 for k in m.ancoras) and
                all(0<=v<=1 for pt in [m.pivo or (.5,.5),*m.ancoras.values()] for v in pt),
                'POSE: confira células e coordenadas locais de 0 a 1.')
    report=inspecionar_prancha(imagem,grade,fundo,margem)
    require(not any(set(flags)&{'vazia','sem_alfa'} for _,flags in report['alertas']),
            'ALFA: confira fundo, margens e células vazias.')
    doc=dict(imagem=imagem,nome=nome,grade=grade,categoria=categoria,fundo=fundo,margem=margem,
             origem=origem,licenca=licenca,etiquetas=etiquetas,marcas=[m.model_dump() for m in tags],
             observacao=observacao,anterior=anterior,versao=ver,sha256=report['sha256'])
    token=hashlib.sha256(json.dumps(doc,sort_keys=True).encode()).hexdigest()[:16]
    path=f.registro(token,'entregas')
    if not path.exists():tarefas.gravar(path,dict(**doc,criado=int(time.time())))
    return dict(entrega=token,versao=ver,estado='enviada',alertas=report['alertas'],
                consultar='caixa_de_arte',pauta=bulletin())


def ficha_entrega(entrega:f.Id)->dict:
    """Leia metadados, pivôs e âncoras de uma entrega da conexão."""
    doc=read(f.registro(entrega,'entregas'))
    require(doc and doc['sha256']==digest(f.recurso(doc['imagem'],f.FOTOS)),'ENTREGA: ausente ou alterada.')
    return doc


def publicar(reviews,brief=None):
    """Operator-only, called offline inside one selected media root. Never expose as a tool."""
    catalog=index()
    for item in reviews:
        row=dict(item)
        path=f.recurso(row['imagem'],f.FOTOS)
        require(row['imagem'].startswith('midia/') and row['estado'] in ('aprovado','referencia','refazer','duplicado')
                and digest(path)==row['sha256'],'ALTERADO: arquivo ou parecer inválido.')
        if row.get('entrega'):
            doc=ficha_entrega(row['entrega'])
            require(doc['imagem']==row['imagem'],'ENTREGA: arquivo diferente.')
            row={**{k:doc[k] for k in ('nome','grade','categoria','fundo','etiquetas','margem','origem','licenca')},**row}
        row.update(bytes=path.stat().st_size,modificado_ns=path.stat().st_mtime_ns)
        anterior=catalog.get(row['imagem'],{})
        if anterior.get('sha256')==row['sha256'] and 'avaliacoes' in anterior:
            row.setdefault('avaliacoes',anterior['avaliacoes'])
        catalog[row['imagem']]=row
    folder=f.pasta('direcao')
    require(len(json.dumps(catalog).encode())<16*1024**2,'TAMANHO: divida o catálogo.')
    if brief is not None:require(len(json.dumps(brief).encode())<16384,'PAUTA: reduza o texto.')
    if reviews:tarefas.gravar(folder/'selecao.json',catalog)
    if brief is not None:tarefas.gravar(folder/'pauta.json',brief)
    return len(catalog)


def registrar_aprovacao(entrega,aspectos,ressalvas,*,confirmada=False,fps=None,cortes=()):
    """Operação local após avaliação do responsável. Não registrar como ferramenta remota."""
    require(confirmada is True and isinstance(aspectos,str) and 0<len(aspectos.strip())<=360
            and isinstance(ressalvas,str) and len(ressalvas)<=500,'APROVACAO: informe o escopo aprovado.')
    doc=ficha_entrega(entrega)
    n=doc['grade'][0]*doc['grade'][1]
    require(fps is None or (type(fps) is int and 1<=fps<=120 and len(doc['marcas'])==n),
            'CADENCIA: marque todas as células antes de informar FPS.')
    require(all(type(i) is int and 1<=i<n for i in cortes),'CORTE: use o número da célula antes do corte.')
    revisao=dict(entrega=entrega,imagem=doc['imagem'],sha256=doc['sha256'],estado='aprovado',
                 parecer=aspectos.strip(),ressalvas=ressalvas.strip(),fps=fps,
                 proteger_apos=sorted(set(cortes)),marcas=doc['marcas'])
    for key,old in index().items():
        if old.get('sha256')!=doc['sha256'] or old.get('estado')!='aprovado':continue
        if key!=doc['imagem'] and digest(f.recurso(key,f.FOTOS))==doc['sha256']:
            return dict(imagem=key,alterado=False)
        if all(old.get(k)==v for k,v in revisao.items()):
            return dict(imagem=key,alterado=False)
    publicar([revisao])
    return dict(imagem=doc['imagem'],alterado=True)


def avaliar_montagem(video_sha256,aspectos,ressalvas,fps,planos,*,confirmada=False):
    """Parecer privado por montagem. Uma entrada por vídeo e posição, sem reaprovar a prancha."""
    require(confirmada is True and isinstance(video_sha256,str) and re.fullmatch('[0-9a-f]{64}',video_sha256)
            and isinstance(aspectos,str) and 0<len(aspectos.strip())<=360
            and isinstance(ressalvas,str) and len(ressalvas)<=500,
            'MONTAGEM: confirme o vídeo e o escopo do parecer.')
    require(type(fps) is int and 1<=fps<=120 and isinstance(planos,(list,tuple)) and 1<=len(planos)<=256,
            'MONTAGEM: confira FPS e planos.')
    catalog=index()
    alterados={}
    inicio=0
    for plano in planos:
        doc=ficha_entrega(plano['entrega'])
        nome=doc['imagem']
        row=catalog.get(nome,{})
        require(row.get('estado')=='aprovado' and row.get('sha256')==doc['sha256']
                and row.get('entrega')==plano['entrega'] and digest(f.recurso(nome,f.FOTOS))==doc['sha256'],
                'MONTAGEM: confira a prancha e a aprovação anterior.')
        n=doc['grade'][0]*doc['grade'][1]
        duracoes=plano['quadros']
        pontos=plano.get('rever_apos',[])
        require(len(doc['marcas'])==n and len(duracoes)==n and all(type(i) is int and 1<=i<=600 for i in duracoes)
                and all(type(i) is int and 1<=i<n for i in pontos),
                'MONTAGEM: confira a duração das poses e os intervalos.')
        chave=video_sha256+'@'+str(inicio)
        ficha=dict(inicio=inicio,fps=fps,quadros=list(duracoes),rever_apos=sorted(set(pontos)),
                   aprovado=aspectos.strip(),ressalvas=ressalvas.strip())
        avaliacoes=row.setdefault('avaliacoes',{})
        if avaliacoes.get(chave)!=ficha:
            avaliacoes[chave]=ficha
            alterados[nome]=row
        inicio+=sum(duracoes)
    if alterados:publicar(list(alterados.values()))
    return dict(alteradas=len(alterados),quadros=inicio)
