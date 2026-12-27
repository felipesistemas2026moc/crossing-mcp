"""Exposure planning in world space and independent checks on marked screen points."""
from collections import defaultdict
from math import ceil, cos, dist, radians, sin
from statistics import median
from typing import Annotated, Literal

from pydantic import Field, validate_call

from roteiro2d import Base, Nave


FPS = Literal[24, 25, 30, 50, 60]
Quadro = Annotated[int, Field(ge=0, le=10800)]
Indice = Annotated[int, Field(ge=1, le=100)]
Metros = Annotated[float, Field(ge=-10000, le=10000, allow_inf_nan=False)]
Ancora = Annotated[str, Field(min_length=1, max_length=40)]
Acao = Literal['corrida', 'ataque', 'bloqueio', 'esquiva', 'salto', 'queda',
               'recuperacao', 'poder', 'guarda']


def exigir(ok, motivo):
    if not ok:
        raise ValueError('MOVIMENTO_2D: ' + motivo)


class Trajeto(Base):
    nome: Ancora
    acao: Acao
    x_m: Metros | None = Field(None, description='Posição inicial em metros. Herdada entre planos.')
    dx_m: Metros = Field(0, description='Deslocamento total assinado em metros. Direita positiva.')
    passos: int | None = Field(None, ge=1, le=120, description='Somente na corrida. Um apoio por passo.')
    primeiro_pe: Literal['esq', 'dir'] | None = None


class Choque(Base):
    quadro: Quadro
    ator: Ancora
    ancora: Ancora
    outro: Ancora
    oposta: Ancora


class PlanoAcao(Base):
    quadros: int = Field(ge=8, le=10800, description='Duração em quadros, incluindo a pausa do impacto.')
    atores: list[Trajeto] = Field(min_length=1, max_length=8)
    contatos: list[Choque] = Field(default_factory=list, max_length=24)
    pausa: int = Field(2, ge=1, le=8, description='Quadros de exposição do contato, incluindo o primeiro.')
    ambiente: Literal['terra','agua','rua','floresta','neve'] = 'terra'


_PISO = {
    'terra': 'Poeira baixa no apoio. Pedras em arco na queda.',
    'agua': 'Ondas a partir do apoio. Respingos na queda e reflexo deformado.',
    'rua': 'Solte cascalho na frenagem. Mantenha prédios e rachaduras registrados.',
    'floresta': 'Erga folhas no arranque. Atrase o balanço dos galhos após a passagem.',
    'neve': 'Pegada fixa no chão. Cristais acompanham a saída do pé.',
}


def _relogio(p):
    # Strip held frames before solving motion. All participants share the same clock.
    pausas={c.quadro for c in p.contatos}
    retidos=set()
    for q in sorted(pausas):
        exigir(0 < q and q+p.pausa < p.quadros and q not in retidos,
               'Reserve antecipação e recuperação. Não sobreponha pausas de impacto.')
        retidos.update(range(q+1,q+p.pausa))
    t, clock = -1, []
    for q in range(p.quadros):
        if q not in retidos:
            t+=1
        clock.append(t)
    exigir(t>=6, 'Amplie o plano para acomodar as pausas.')
    return clock, pausas


def _rampa(u):
    """Integrated trapezoidal speed curve, including unit-area normalization."""
    a=.22
    if u<a:
        return u*u/(2*a*(1-a)),u/(a*(1-a)),'acelerar'
    if u>1-a:
        return 1-(1-u)**2/(2*a*(1-a)),(1-u)/(a*(1-a)),'frear'
    return (u-a/2)/(1-a),1/(1-a),'passada'


def _trajeto(a,x,pe,n,fps,g,chave):
    """n is the last moving tick, not the number of samples."""
    corrida=a.acao=='corrida'
    voo=a.acao in ('queda','salto')
    exigir(corrida or a.passos is None, 'passos só se aplica à corrida.')
    exigir(not corrida or a.dx_m!=0, 'Informe dx_m para a corrida.')
    passos=a.passos or min((n+1)//4,max(1,round(abs(a.dx_m)/1.35)))
    exigir(n+1>=4*passos,'Reserve quatro quadros móveis por passo ou reduza passos.')
    saida=round(.16*n) if a.acao=='salto' else 0
    pouso=round(.70*n)
    t_ar=(pouso-saida)/fps
    freio=(n-pouso)/fps
    vx_ar=a.dx_m/(t_ar+freio/2)
    alvo=chave if chave is not None else round(.58*n)
    inicio=max(1,round(alvo*.32))
    for tick in range(n+1):
        h=vy=0.
        apoio=None
        if corrida:
            u,v,fase=_rampa(tick/n)
            vx=v*a.dx_m*fps/n
            px=x+a.dx_m*u
            passo=tick*passos//(n+1)
            ini=ceil(passo*(n+1)/passos)
            fim=ceil((passo+1)*(n+1)/passos)
            contato=fim if passo==passos-1 else ini+max(2,round((fim-ini)*.50))
            if tick<contato:
                centro=(ini+contato-1)/2/n
                ponto=x+a.dx_m*_rampa(centro)[0]
                apoio=('sola_'+(pe if passo%2==0 else _outro(pe)),ponto)
            else:
                fase='suspensao'
                t=(tick-contato+1)/fps
                T=(fim-contato+1)/fps
                h=.5*g*t*(T-t)
                vy=g*(T*.5-t)
        elif voo:
            if tick<saida:
                px,vx,fase=x,0.,'antecipar'
                apoio=('sola_'+pe,x)
            elif tick<pouso:
                t=(tick-saida)/fps
                px,vx=x+vx_ar*t,vx_ar
                h=.5*g*t*(t_ar-t)
                vy=g*(t_ar*.5-t)
                fase='impulso' if tick==saida else ('subir' if vy>0 else 'descer')
            else:
                t=(tick-pouso)/fps
                vx=vx_ar*(1-t/freio)
                px=x+vx_ar*(t_ar+t-t*t/(2*freio))
                fase='pouso' if tick==pouso else ('rolar' if a.acao=='queda' else 'frear')
                if tick==n:
                    fase='recuperar'
                    apoio=('sola_'+pe,px)
        else:
            # Keep an attack from sailing through the point of contact.
            end=alvo if a.acao in ('ataque','bloqueio','poder') else n
            k=min(1.,tick/end)
            px=x+a.dx_m*k*k*(3-2*k)
            vx=6*a.dx_m*k*(1-k)*fps/end
            fase=('antecipar' if tick<inicio else a.acao if tick<=alvo else 'recuperar')
            if a.acao in ('guarda','recuperacao'):
                fase=a.acao
            if abs(px-x)<=.25:
                apoio=('sola_'+pe,x)
            elif abs(px-x-a.dx_m)<=.25:
                apoio=('sola_'+_outro(pe),x+a.dx_m)
        row=dict(fase=fase,x_m=round(px,5),altura_m=round(h,5),
                 vx_m_s=round(vx,4),vy_m_s=round(vy,4))
        if apoio:
            row.update(apoio=apoio[0],sola_x_m=round(apoio[1],5))
        yield row


def _outro(pe):
    return 'dir' if pe=='esq' else 'esq'


def _expor(rows,clock,impactos,cadencia):
    """Never straddle a new support, an impact or its release with the same drawing."""
    inicios=[]
    anterior=None
    for q,t in enumerate(clock):
        estado=tuple((poses[t]['fase'],poses[t].get('apoio')) for poses in rows.values())
        if q and t==clock[q-1]:
            continue
        if (estado!=anterior or q-inicios[-1]>=cadencia or t in impactos or t+1 in impactos
                or t-1 in impactos or any(f=='pouso' for f,_ in estado) or q==len(clock)-1):
            inicios.append(q)
        anterior=estado
    return inicios


def _apoios(rows,clock,fps):
    intervalos=[]
    for nome,trilha in rows.items():
        anterior=None
        for q in range(len(clock)+1):
            apoio=trilha[clock[q]].get('apoio') if q<len(clock) else None
            if apoio!=anterior:
                if anterior and q-inicio>=2:
                    intervalos.append(dict(camada='arte',ancora=nome+'.'+anterior,
                                           inicio=inicio/fps,fim=q/fps))
                anterior,inicio=apoio,q
    return intervalos


@validate_call
def planejar_movimento(planos:Annotated[list[PlanoAcao],Field(min_length=1,max_length=100)],
                       fps:FPS=24, exposicao:Annotated[int,Field(ge=1,le=8)]=2,
                       gravidade:Annotated[float,Field(gt=0,le=100)]=9.81,
                       inicio:Annotated[int,Field(ge=0)]=0,
                       quantidade:Annotated[int,Field(ge=1,le=120)]=24,
                       incluir_poses:bool=False)->dict:
    """Planeje desenhos 2D por quadro. Exemplo de planos [{"quadros":48,"atores":[{"nome":"A","acao":"corrida","x_m":0,"dx_m":5}]}].
    Cenas e células desde 1, quadros desde 0. X mundial em metros, altura sobre o chão. Retome com inicio=proximo.
    incluir_poses entrega chaves de plano inteiro para criar_sequencia. Forneça a arte e marque as âncoras UV reais."""
    total=sum(p.quadros for p in planos)
    exigir(total<=1800*fps and inicio<total,'Verifique a duração total e o início da página.')
    exigir(all(p.quadros<=180*fps for p in planos),'Divida planos maiores que 180 segundos.')
    fim=min(inicio+quantidade,total)
    posicoes, pes, resumo, pagina, avisos = {}, {}, [], [], []
    origem=0
    for cena,p in enumerate(planos,1):
        nomes={a.nome for a in p.atores}
        exigir(len(nomes)==len(p.atores),'Use nomes únicos por plano.')
        clock,pausas=_relogio(p)
        hits={clock[q] for q in pausas}
        exigir((clock[-1]+1)<=256*exposicao,'Divida o plano em pranchas de até 256 células.')
        chaves={}
        contatos=[]
        som=[]
        marcos={n:set() for n in nomes}
        for c in p.contatos:
            exigir(c.ator!=c.outro and {c.ator,c.outro}<=nomes, 'O contato exige dois atores deste plano.')
            for nome,ancora in ((c.ator,c.ancora),(c.outro,c.oposta)):
                marcos[nome].add(ancora)
                chaves[nome]=min(clock[c.quadro],chaves.get(nome,p.quadros))
            contatos.append(dict(camada='arte',ancora=c.ator+'.'+c.ancora,inicio=c.quadro/fps,
                                 outra='arte',oposta=c.outro+'.'+c.oposta))
        for q in sorted(pausas):
            som.append(dict(cena=cena,quadro=q,evento='impacto'))
        rows={}
        entrada={}
        for a in p.atores:
            exigir(a.nome not in posicoes or a.x_m is None or abs(posicoes[a.nome]-a.x_m)<1e-6,
                   f'Corte na cena {cena} desloca {a.nome}. Herde x_m ou desenhe a transição.')
            exigir(a.x_m is not None or a.nome in posicoes or len(nomes)==1,
                   f'Informe x_m na primeira aparição de {a.nome}.')
            x=posicoes.get(a.nome,a.x_m or 0.)
            entrada[a.nome]=round(x,5)
            poses=list(_trajeto(a,x,a.primeiro_pe or pes.get(a.nome,'esq'),clock[-1],fps,gravidade,chaves.get(a.nome)))
            rows[a.nome]=poses
            posicoes[a.nome]=x+a.dx_m
            if poses[-1].get('apoio'):
                fim_pe=poses[-1]['apoio'][-3:]
                pes[a.nome]=_outro(fim_pe) if a.acao=='corrida' else fim_pe
            marcos[a.nome].update(['quadril','ombro','cabeca'])
            marcos[a.nome].update(r['apoio'] for r in poses if 'apoio' in r)
            if any(abs(r['sola_x_m']-r['x_m'])>.65 for r in poses if 'apoio' in r):
                avisos.append(f'Cena {cena}, {a.nome}. Apoio longo. Marque outro passo e confira o alcance.')
            if a.acao=='corrida' and abs(a.dx_m)<.4:
                avisos.append(f'Cena {cena}, {a.nome}. Pouco avanço. Confira o deslocamento no cenário.')
            for q,t in enumerate(clock):
                if q and t==clock[q-1]:
                    continue
                r=poses[t]
                if r['fase']=='pouso' or (a.acao=='corrida' and r.get('apoio') and t and not poses[t-1].get('apoio')):
                    evento='pouso' if r['fase']=='pouso' else 'passo'
                    som.append(dict(cena=cena,quadro=q,evento=evento+' '+a.nome))
        inicios=_expor(rows,clock,hits,exposicao)
        exigir(len(inicios)<=256,'Divida o plano em pranchas de até 256 células.')
        marcadores=[nome+'.'+marca for nome,marcas in marcos.items() for marca in marcas]
        exigir(len(marcadores)==len(set(marcadores)),'Use nomes de âncoras e atores sem ambiguidades.')
        exigir(len(marcadores)<=36,'O plano opaco admite 36 âncoras. Separe as camadas.')
        info=dict(cena=cena,inicio_global=origem,quadros=p.quadros,duracao=p.quadros/fps,
                  entrada_m=entrada,saida_m={a.nome:round(posicoes[a.nome],5) for a in p.atores},
                  desenhos=len(inicios),ancoras={a.nome:sorted(marcos[a.nome]) for a in p.atores},
                  ambiente=_PISO[p.ambiente],contatos=contatos,sons=sorted(som,key=lambda x:x['quadro']))
        if inicio<origem+p.quadros and fim>origem:
            if incluir_poses:
                info['poses']=[dict(segundo=q/fps,celula=i,altura=1,curva='segurar',acao=f'pose {i}')
                               for i,q in enumerate(inicios,1)]
                info['marcas']=[dict(celula=i,pose=f'pose {i}',quadros=end-ini)
                                for i,(ini,end) in enumerate(zip(inicios,inicios[1:]+[p.quadros]),1)]
                info['apoios']=_apoios(rows,clock,fps)
                if len(info['apoios'])+len(contatos)>48:
                    avisos.append(f'Cena {cena}. Selecione até 48 contatos e apoios por validação.')
            for i,(ini,end) in enumerate(zip(inicios,inicios[1:]+[p.quadros]),1):
                for q in range(max(ini,inicio-origem),min(end,fim-origem)):
                    t=clock[q]
                    pagina.append(dict(cena=cena,quadro=q,global_q=origem+q,celula=i,inicio_pose=ini,
                                       exposicao=end-ini,impacto=t in hits,atores={nome:poses[t] for nome,poses in rows.items()}))
        resumo.append(info)
        origem+=p.quadros
    return dict(fps=fps,total=total,planos=resumo,quadros=pagina,proximo=fim if fim<total else None,
                avisos=avisos,
                uso='Trajetória ideal por quadro. Desenhe a posição do inicio_pose. Durante a pausa, velocidades são as de entrada. Use camada arte com papel plano e células em ordem. Marque Ator.ancora em todas as poses antes de usar contatos. Em fundo fixo, adicione apoios a contatos. Complete sons com fontes para sonorizar_cenas. Confira o desenho real com avaliar_movimento_2d.')


class CameraMedida(Nave):
    segundo: float = Field(0,ge=0,le=180,description='Opcional. A transformação deve ser a do quadro observado.')


Pixel = Annotated[float, Field(ge=-100000,le=100000)]


class Amostra(Base):
    cena: Indice = 1
    quadro: Quadro
    ator: Ancora
    ancoras: dict[Ancora,tuple[Pixel,Pixel]] = Field(min_length=1,max_length=36,
        description='Pontos medidos no quadro final em pixels. Origem no canto superior esquerdo.')
    apoio: Ancora | None = Field(None,description='Nome do ponto da sola que deve ficar fixo neste quadro.')
    camera: CameraMedida | None = Field(None,description='Câmera efetiva do quadro. Centro UV, zoom e giro em graus. Padrão fixo.')


class ContatoMedido(Choque):
    cena: Indice = 1


def _sem_camera(ponto,cam,w,h):
    # Inverse of the final OpenCV affine transform in planos2d.Palco.quadro.
    u,v=(ponto[0]-w/2)/cam.zoom,(ponto[1]-h/2)/cam.zoom
    r=radians(cam.giro)
    return (cam.centro[0]*w+u*cos(r)-v*sin(r),cam.centro[1]*h+u*sin(r)+v*cos(r))


_SEGMENTOS=(('cabeca','queixo'),('ombro','quadril'),('ombro','cotovelo'),
            ('cotovelo','punho'),('quadril','joelho'),('joelho','tornozelo'))


@validate_call
def avaliar_movimento_2d(
    amostras:Annotated[list[Amostra],Field(min_length=1,max_length=4000)],
    contatos:Annotated[list[ContatoMedido],Field(max_length=400)]|None=None,
    largura:Annotated[int,Field(ge=16,le=16384)]=1280,
    altura:Annotated[int,Field(ge=16,le=16384)]=720,
    tolerancia_px:Annotated[float,Field(ge=0,le=1000)]=5.,
    variacao:Annotated[float,Field(gt=0,le=2)]=.20,
    segmentos:Annotated[list[tuple[Ancora,Ancora]],Field(max_length=24)]|None=None
)->dict:
    """Confira pontos marcados no vídeo em pixels. Exemplo de amostra {"quadro":0,"ator":"A","ancoras":{"sola":[120,600]},"apoio":"sola"}.
    Repita cada apoio em quadros consecutivos. Use câmera efetiva por quadro. Contato exige ator, ancora, outro, oposta e quadro.
    Proporções são comprimentos projetados relativos à mediana por ator e cena. Sem detecção automática de poses."""
    segmentos=_SEGMENTOS if segmentos is None else segmentos
    exigir(all(a!=b for a,b in segmentos),'Um segmento precisa de dois pontos distintos.')
    mapas,cameras,grupos={},{},defaultdict(list)
    for m in amostras:
        key=(m.cena,m.quadro,m.ator)
        exigir(key not in mapas, 'Amostra repetida para o mesmo ator, cena e quadro.')
        mapas[key]=m
        grupos[m.cena,m.ator].append(m)
        if m.camera is not None:
            anterior=cameras.setdefault(key[:2],m.camera)
            exigir(anterior==m.camera,'A câmera deve ser a mesma para todos os atores no quadro.')
    fixa=CameraMedida()
    pontos={}
    for key,m in mapas.items():
        cam=cameras.get(key[:2],fixa)
        pontos[key]={k:_sem_camera(v,cam,largura,altura) for k,v in m.ancoras.items()}
    erros,pendentes=[],[]
    medidas=dict(apoio=0,contato=0,proporcao=0)
    maximos=dict(apoio_px=None,contato_px=None,variacao_relativa=None)

    def medir(tipo,valor,limite,base):
        nome='variacao_relativa' if tipo=='proporcao' else tipo+'_px'
        medidas[tipo]+=1
        maximos[nome]=max(maximos[nome] or 0.,round(valor,5))
        if valor>limite+1e-7:
            erros.append(dict(tipo=tipo,**base,**{nome:round(valor,5)}))

    for (cena,ator),grupo in sorted(grupos.items()):
        anterior,ancora,primeiro,valor=None,None,None,None
        comprimentos=defaultdict(list)
        for m in sorted(grupo,key=lambda x:x.quadro):
            q=m.quadro
            pts=pontos[cena,q,ator]
            base=dict(cena=cena,ator=ator,quadro=q)
            cam=cameras.get((cena,q),fixa)
            if cam.corte or anterior!=q-1 or ancora!=m.apoio or not m.apoio or m.apoio not in pts:
                if ancora and primeiro==anterior:
                    pendentes.append(dict(cena=cena,ator=ator,quadro=primeiro,ancora=ancora,motivo='apoio_isolado'))
                ancora=None
            if m.apoio:
                if m.apoio not in pts:
                    pendentes.append(dict(**base,ancora=m.apoio,motivo='ancora_ausente'))
                elif not ancora:
                    primeiro,ancora,valor=q,m.apoio,pts[m.apoio]
                else:
                    medir('apoio',dist(pts[ancora],valor),tolerancia_px,dict(**base,desde=primeiro,ancora=ancora))
            anterior=q
            for a,b in segmentos:
                if a in pts and b in pts:
                    comprimento=dist(pts[a],pts[b])
                    if comprimento<1e-6:
                        pendentes.append(dict(**base,motivo='segmento_sem_comprimento',segmento=[a,b]))
                    else:
                        comprimentos[a,b].append((q,comprimento))
        if ancora and primeiro==anterior:
            pendentes.append(dict(cena=cena,ator=ator,quadro=primeiro,ancora=ancora,motivo='apoio_isolado'))
        for par,lista in sorted(comprimentos.items()):
            if len(lista)<2:
                continue
            ref=median(comprimento for _,comprimento in lista)
            for q,comprimento in lista:
                medir('proporcao',abs(comprimento/ref-1),variacao,
                      dict(cena=cena,ator=ator,quadro=q,segmento=list(par),mediana_px=round(ref,3)))
    for c in contatos or []:
        exigir(c.ator!=c.outro, 'Informe dois atores diferentes para a colisão.')
        a=pontos.get((c.cena,c.quadro,c.ator),{}).get(c.ancora)
        b=pontos.get((c.cena,c.quadro,c.outro),{}).get(c.oposta)
        if a is None or b is None:
            pendentes.append(dict(**c.model_dump(),motivo='contato_sem_marcos'))
        else:
            medir('contato',dist(a,b),tolerancia_px,c.model_dump())
    estado='revisar' if erros else ('inconclusivo' if pendentes or not any(medidas.values()) else 'dentro_das_tolerancias')
    return dict(estado=estado,medicoes=medidas,maximos=maximos,tolerancia_px=tolerancia_px,
                variacao_permitida=variacao,sem_medicao=[k for k,n in medidas.items() if not n],
                total_alertas=len(erros),alertas=sorted(erros,key=lambda r:(r['cena'],r['quadro']))[:60],
                total_pendencias=len(pendentes),pendencias=pendentes[:30],
                limites='Apenas marcos informados. Distâncias antes da câmera. Profundidade e perspectiva mudam o comprimento projetado. Revise o desenho nos quadros indicados antes de rejeitar uma pose.')
