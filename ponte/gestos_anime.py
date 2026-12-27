"""Operator-reviewed hand coverage. An opaque insert has its own background.
Never mistake an eye, a palm or an isolated VFX plate for an actor sprite.
"""
from hashlib import sha256
import json
import re
from PIL import Image
import atlas
import filme as f
import tarefas

FPS=24

def registrar(src,ator,tecnica,grupos,origem,licenca,*,margem=9,grade=(4,4)):
    """Each group is (view label, ordered 1-based cels, timing weights).
    The first group is preparation, the last group must end in recovery.
    Author-selected holds use a weight, never a repeated cell.
    """
    path=f.recurso(src,f.FOTOS)
    digest=sha256(path.read_bytes()).hexdigest()
    cols,rows=grade
    if not (origem and licenca and 1<=len(ator)<=50 and re.fullmatch(r'[a-z0-9 ]{2,40}',tecnica)
            and 1<=cols<=16 and 1<=rows<=16 and 2<=len(grupos)<=8 and 0<=margem<=32):
        raise ValueError('GESTO: confirme autoria, técnica, margem e etapas.')
    used=set()
    for label,ids,weights in grupos:
        if not (1<=len(label)<=52 and len(ids)==len(weights) and len(ids)>=2 and
                all(type(v) is int and 1<=v<=cols*rows for v in ids) and
                all(type(v) is int and 1<=v<=15 for v in weights) and
                len(set(ids)-used)==len(ids)):
            raise ValueError('GESTO: confira a ordem dos desenhos e os tempos de leitura.')
        used.update(ids)
    key=sha256(json.dumps([ator,tecnica,digest,grupos,grade,margem],ensure_ascii=True).encode()).hexdigest()[:16]
    meta=f.registro(key,'atlas')
    if meta.exists():
        item=atlas.consultar_atlas(atlas=key)
        if item['original_sha256']!=digest:raise ValueError('GESTO: conflito de conteúdo.')
        return item
    with Image.open(path) as im:
        w,h=im.size
        if (w*h>24000000 or w%cols or h%rows or min(w//cols,h//rows)-2*margem<112 or
                im.convert('RGBA').getchannel('A').getextrema()!=(255,255)):
            raise ValueError('GESTO: verifique a grade e o fundo opaco.')
        x,y=w//cols,h//rows
        strip=Image.new('RGB',(w-2*margem*cols,h-2*margem*rows))
        distinct=set()
        for i in range(cols*rows):
            a,b=i%cols,i//cols
            cel=im.crop((a*x+margem,b*y+margem,(a+1)*x-margem,(b+1)*y-margem)).convert('RGB')
            if i+1 in used:
                if max(l-j for j,l in cel.getextrema())<12:raise ValueError('GESTO: célula vazia.')
                distinct.add(sha256(cel.tobytes()).digest())
            strip.paste(cel,(a*cel.width,b*cel.height))
    if len(distinct)!=len(used):raise ValueError('GESTO: remova cópias da sequência.')
    dest=f.pasta('gerados')/('atlas-'+key+'.png')
    with dest.open('xb') as out:strip.save(out,format='PNG')
    try:
        item=dict(atlas=key,nome=ator+' • '+tecnica+' • gesto',categoria='plano',grade=list(grade),
                  fundo='inteiro',margem=margem,escala=1,motor='original',origem=origem,licenca=licenca,
                  etiquetas=['ator:'+ator,'inserto:gesto','gesto:'+tecnica],distintas=len(used),celulas=cols*rows,
                  imagem=src,original_sha256=digest,grupos=grupos,fonte=dest.relative_to(f.HOME).as_posix(),
                  sha256=sha256(dest.read_bytes()).hexdigest())
        tarefas.gravar(meta,item)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return item

def candidatos(extras,ator,tecnica):
    need={'inserto:gesto','ator:'+ator.casefold(),'gesto:'+tecnica}
    return [a for a in extras if a.get('categoria')=='plano' and
            need<={t.casefold() for t in a['etiquetas']}]

def exposicao(grupos,n):
    flat=[(i,w) for _,ids,weights in grupos for i,w in zip(ids,weights)]
    if n<len(flat) or not flat:raise ValueError('GESTO: duração insuficiente para mostrar os desenhos.')
    total=sum(w for _,w in flat)
    acc=0
    for j,(i,w) in enumerate(flat):
        yield j+round((n-len(flat))*acc/total),i
        acc+=w

# Reviewed focal points for square inserts. Keep the whole drawing for the
# archive and position the crop in the renderer, never in a duplicate file.
_FOCUS={'hollow purple':(.57,.31),'unlimited void':(.53,.29),'rasenshuriken':(.59,.423),
        'rasengan':(.49,.423),'clone das sombras':(.49,.457),'chidori':(.438,.533),
        'genki dama':(.50,.385),'teleporte':(.548,.45),'katon':(.49,.476),
        'amaterasu':(.42,.49),'kamehameha':(.50,.468),'susanoo':(.49,.49),
        'garra de energia':(.56,.418),'manto kurama':(.60,.48)}
def plano(item,ator,n,seed,preparo=False,skip=0):
    rec=atlas.consultar_atlas(atlas=item['atlas'])
    groups=rec['grupos'][:1] if preparo else rec['grupos']
    if skip:
        label,ids,weights=groups[0]
        groups=[(label,ids[skip:],weights[skip:]),*groups[1:]]
    tech=next(t[6:] for t in rec['etiquetas'] if t.startswith('gesto:'))
    target=_FOCUS.get(tech,(.5,.5))
    poses=[]
    cam=[]
    views=[]
    keys=list(exposicao(groups,n))
    pos=0
    for j,(label,ids,weights) in enumerate(groups):
        k=keys[pos][0]
        pos+=len(ids)
        end=keys[pos][0] if pos<len(keys) else n
        views.append(dict(vista=label,quadro=k,quadros=end-k,desenho=ids[0]))
        for time,offset in [(k,-.029),(end-1,.029)]:
            cam.append(dict(segundo=time/FPS,centro=[.5+offset*(-1 if j%2 else 1),.50-.45*offset],
                            zoom=1.09,corte=bool(time==k and j),continuidade=True))
    for k,i in keys:
        poses.append(dict(segundo=k/FPS,celula=i,altura=1,curva='segurar',ancoras={'alvo_inserto':target}))
    layer=dict(nome=ator,papel='plano',imagem=rec['fonte'],grade=rec['grade'],sha256=rec['sha256'],poses=poses)
    return dict(tipo='anime',duracao=n/FPS,semente=seed,camadas=[layer],camera=cam),views

def pedido(p):
    return bool(re.search(r'\b(close|detalhe|plano detalhe|insert|closeup|primeirissimo plano)\b',p) and
                re.search(r'\b(maos?|dedos?|palma|selos?|hands?|hand signs?|gesto)\b',p))

def solo(p,extra,n,seed):
    import diretor_auto as d
    for alias,exact in [('vazio roxo','hollow purple'),('expansao de dominio','unlimited void'),
                        ('rasen shuriken','rasenshuriken'),('clone da sombra','clone das sombras'),
                        ('clones das sombras','clone das sombras'),('genkidama','genki dama')]:
        if d._has(p,alias):p+=' '+exact
    options=[]
    for a in extra:
        tags=a.get('etiquetas',[])
        if a.get('categoria')!='plano' or 'inserto:gesto' not in tags:continue
        art=next((t[5:] for t in tags if t.startswith('ator:')),'')
        tech=next((t[6:] for t in tags if t.startswith('gesto:')),'')
        if art and tech and d._has(p,d._norm(art)) and d._has(p,tech):options.append((art,tech,a))
    if len(options)!=1 or not 24<=n<=120:
        raise ValueError('DIRECAO_GESTO: peça um close de 1 a 5 segundos com um ator e uma técnica cadastrados.')
    name,tech,a=options[0]
    pl,views=plano(a,name,n,seed)
    detail=dict(acao='gesto',ator=name,close=True,fase='gesto',quadro_impacto=None,recorte=True,
                inicio=0,efeito=tech,enquadramento='detalhe da técnica',vistas=views,
                licao=dict(exemplo='gesto',referencia_24fps=n,objetivo='Ler o gesto antes da luz. Cortar no impulso.'))
    return dict(planos=[pl],direcao=[detail],elenco=[name],evento_fps=FPS,cenario='Fundo da própria prancha',
                resumo=name+' • '+tech+' • '+' → '.join(v['vista'] for v in views),
                avisos=['Plano desenhado com fundo próprio e energia integrada às poses.'],
                eventos=[dict(tipo='ar' if j==0 else 'poder',x=.5,segundo=v['quadro']/FPS) for j,v in enumerate(views[:2])])
