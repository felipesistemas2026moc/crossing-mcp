"""Composição 2D. Desenhos em RGBA pré-multiplicado, deformados antes da exposição."""
from math import pi,sin,cos,hypot
from hashlib import sha256
from typing import Literal
import cv2 as cv
import numpy as np
import filme as f
from roteiro2d import Plano,Nave
import pranchas
import articulacao2d as arm

CONTEUDO={
 'supernova':['colapso','flash','choque','filamentos','detritos','particulas'],
 'buraco_negro':['disco','lente','jatos','espiral'],
 'estrela':['granulacao','proeminencias','fusao_ilustrada'],
 'orbita':['planeta','satelite','sinal'],
 'planeta':['terreno','atmosfera','nuvens','lava','vulcao','trajetoria'],
 'voo_luz':['estrelas','perspectiva'],
 'anime':['desenho']}
LIMITES=('Ilustração procedural. Sem simulação hidrodinâmica, nuclear ou relativística. '
         'A fusão é uma visualização do núcleo em corte. O voo é uma perspectiva artística. '
         'O morph exige marcos correspondentes. Novas vistas, partes ocultas e poses complexas exigem desenhos.')
def catalogo_cenas()->dict:
    """Recursos e requisitos reais de criar_sequencia. Verifique antes de prometer o resultado."""
    from typing import get_args
    from roteiro2d import Tecnica
    return dict(atlas='registrar_atlas e consultar_atlas. Plano opaco com papel=plano, poses com altura=1, sem fundo. Para dois lados use tela_dividida. VFX isolados usam papel=efeito.',
        articulacao='Marque pivo e ancoras UV por pose. Ligue peças com pai e encaixe, em ordem livre. Use cadeias com primeiro, segundo, ponta, alvos e dobra para IK. Para cópias temporizadas use instancias em uma faixa independente.',
        contatos='Marque camada, ancora, inicio e fim para medir deriva. Use alvo fixo ou outra e oposta para choque. Tolerância em fração da altura da tela antes da câmera. exigir=false mede sem bloquear.',
        poderes='Com seguir e ancora o efeito nasce na junta. Para um alvo móvel informe seguir_destino e ancora_destino. Combine arco_eletrico, chama_negra, cone_fogo, vortice, lua_vermelha e corvos.',
        planeta='Use tipo planeta e trajetórias 3D em planeta.chaves, de progresso 0 a 1. O céu é gerado no próprio mundo.',
        sombra='Em cada pose transparente, ajuste sombra de 0 a 1 e chao em fração da altura. Reduza a sombra em saltos.',
        direcao=[
          dict(entrada='Prancha desenhada',usar='registrar_atlas',verificar='Graduação de alfa, tamanho das células e contornos. Consulte consultar_atlas antes de ampliar com AnimeVideo-v3.'),
          dict(entrada='Impacto',usar='criar_sequencia',verificar='Exponha o contato por 2–4 quadros. Mantenha poses de antecipação e recuperação. Marque o som no mesmo quadro.'),
          dict(entrada='Poses de um vídeo',usar='estudar_movimento',verificar='Inspecione trocas de identidade e oclusões. Na transferência, confira a posição das mãos e dos pés.'),
          dict(entrada='Geração externa',usar='recomendar_fluxo',verificar='Verifique o nó ComfyUI e os pesos no operador. HunyuanVideo e CogVideoX exigem fluxos compatíveis. Não presuma a VRAM pela família.'),
          dict(entrada='LoRA de câmera',usar='validar com o operador',verificar='Jib Up LTX-2 19B e Push In Wan 2.1 I2V 720p têm bases próprias. Não misture com LTX-2.5 ou Wan 2.2 sem validação.'),
          dict(entrada='Som de efeitos',usar='criar_sequencia com audio',verificar='Importe um WAV mixado. MMAudio e AudioLDM são opções externas. Reveja o sincronismo no MP4.')],
        planos=CONTEUDO,efeitos=get_args(Tecnica),limites=LIMITES,
        etapas=['avaliar_trabalho','importar_midia','criar_sequencia com validar_apenas=true','criar_sequencia','previa','revisar','exportar'],
        anime='Forneça o fundo completo e PNGs transparentes. Uma pose por célula. Use pelo menos dois desenhos ou malha animada por ator. Varie poses, ações e respostas. Use outra vista nos cortes.',
        trocar='Reutilize tempos e arcos. Adapte os pontos à silhueta de cada personagem. Use animar_poses para transferir COCO18.',
        colaboracao='Revise os clipes em estudar_movimento. As bibliotecas são privadas por conexão. Informe o ID do projeto e o nome da conexão ao dono para revisão.',
        exemplos=[dict(tipo='supernova',duracao=7,exigencias=['colapso','choque','filamentos']),
        dict(tipo='anime',duracao=2,fundo='midia/fundo.png',camadas=[dict(nome='A',imagem='midia/poses.png',grade=[2,1],
             poses=[dict(segundo=0,centro=[.2,.5],acao='salto',arco=[0,-.16]),dict(segundo=1.8,centro=[.7,.6],celula=2,acao='pouso')])],
             efeitos=[dict(tipo='poeira',inicio=1.8,fim=2,origem=[.7,.88])])])

def carregar_faixa(c):
    if c.papel!='plano':return pranchas.carregar(c.imagem)
    from atlas import _source
    a=_source(f.recurso(c.imagem,f.FOTOS))
    if a[:,:,3].min()!=255:raise ValueError('O plano deve ser opaco.')
    return a.copy()


def verificar(plano,fps=24,tela=(1280,720)):
    a=plano
    presentes=set(CONTEUDO[a.tipo])|{a.tipo}|{e.tipo for e in a.efeitos}
    for arq in (a.fundo,a.textura):
        if arq:
            try:pranchas.carregar(arq,False)
            except (ValueError,OSError) as exc:raise ValueError('PLANO_IMAGEM: não foi possível ler o fundo ou mapa.') from exc
    if a.som:f.recurso(a.som,f.AUDIOS)
    dados=[]
    dim={}
    movidos=arm.articulados(a)
    if a.cadeias:presentes.add('ik')
    if a.contatos:presentes.add('contatos')
    if any(c.pai for c in a.camadas):presentes.add('hierarquia')
    if any(c.instancias for c in a.camadas):presentes.add('instancias')
    if any(c.poses[0].ancoras for c in a.camadas):presentes.add('ancoras')
    for c in a.camadas:
        try:path=f.recurso(c.imagem,f.FOTOS)
        except ValueError as exc:raise ValueError('PLANO_IMAGEM: camada ausente ou inválida.') from exc
        digest=sha256(path.read_bytes()).hexdigest()
        if c.sha256 and c.sha256!=digest:raise ValueError('PLANO_ALTERADO: revalide a arte de '+c.nome)
        c.sha256=digest
        try:img=carregar_faixa(c)
        except (ValueError,OSError) as exc:raise ValueError('PLANO_ALFA: o plano exige arte opaca. Outras camadas exigem transparência.') from exc
        ny,nx=img.shape[:2]
        dim[c.nome]=(nx,ny)
        cols,rows=c.grade
        hashes=set()
        for k in {p.celula-1 for p in c.poses}:
            j,i=divmod(k,cols)
            cel=img[ny*j//rows:ny*(j+1)//rows,nx*i//cols:nx*(i+1)//cols]
            if min(cel.shape[:2])<4 or (cel[:,:,3]>50).sum()<12 or (c.papel!='plano' and not (cel[:,:,3]<20).any()):
                raise ValueError('PLANO_ALFA: célula vazia, opaca ou pequena em '+c.nome)
            hashes.add(sha256(cel.tobytes()).digest())
        morph=any(p.pontos and p.pontos!=q.pontos and p.curva!='segurar' for p,q in zip(c.poses,c.poses[1:]))
        if morph:presentes.add('morph')
        if c.vento:presentes.add('vento')
        if any(p.sombra for p in c.poses):presentes.add('sombra')
        if c.papel in ('ator','plano') and (len(hashes)<2 and not morph and c.nome not in movidos or not any(p.opacidade for p in c.poses)):
            raise ValueError('PLANO_ESTATICO: '+c.nome+' precisa de poses distintas ou marcos móveis. Para PNG único use animar_poses.')
        marcas=[p.acao.strip().casefold() for p in c.poses if p.acao.strip()]
        if not a.repetir_acao and any(marcas[i:i+n]==marcas[i+n:i+2*n] for n in range(1,len(marcas)//2+1) for i in range(len(marcas)-2*n+1)):
            raise ValueError('PLANO_REPETIDO: sequência de ações duplicada em '+c.nome+'. Para um ciclo intencional marque repetir_acao.')
        seq=[p.celula for p in c.poses]
        seq=[k for i,k in enumerate(seq) if not i or k!=seq[i-1]]
        if not a.repetir_acao and c.papel in ('ator','plano') and any(seq[i:i+n]*2==seq[i:i+2*n] for n in range(2,len(seq)//2+1) for i in range(len(seq)-2*n+1)):
            raise ValueError('PLANO_REPETIDO: alterne desenhos ou autorize o ciclo.')
        dados.append(dict(nome=c.nome,imagem=c.imagem,desenhos=len(hashes),marcas=marcas,morph=morph,sha256=digest))
    if a.tipo=='anime' and not any(c.papel in ('ator','plano') for c in a.camadas):
        raise ValueError('PLANO_ATOR: identifique uma camada animada como ator.')
    if any(c.papel=='plano' for c in a.camadas):presentes.add('plano')
    if a.tela_dividida:presentes.add('tela_dividida')
    faltam=sorted(set(a.exigencias)-presentes)
    if faltam:raise ValueError('PLANO_INDISPONIVEL: '+', '.join(faltam)+'. Não há substituto automático.')
    rel=dict(tipo=a.tipo,recursos=sorted(presentes),camadas=dados)
    if a.cadeias or a.contatos:
        rel['articulacao']=arm.auditar(a,dim,tela,fps)
    return rel

def criar_sequencia(planos:list[Plano],nome:str='Sequência',resolucao:f.Resolucao='hd',
                     formato:f.Formato='horizontal',fps:Literal[24,25,30,50,60]=24,validar_apenas:bool=False,
                     audio:f.Arquivo|None=None,volume_audio:f.Ganho=1.)->dict:
    """Crie planos de anime 2D ou espaço. Informe cada requisito em exigencias segundo catalogo_cenas. Use validar_apenas antes da produção. Cortes secos, câmera fixa se omitida. Não substitui material ausente."""
    if not 1<=len(planos)<=100:raise ValueError('PLANO_TAMANHO: use de 1 a 100 planos.')
    cenas=[]
    rel=[]
    ultimo=None
    acoes=set()
    w,h=f.PRESETS[resolucao]
    tela=(h,w) if formato=='vertical' else (h,h) if formato=='quadrado' else (w,h)
    for a in planos:
        if a.manter_camera:
            if ultimo is None:raise ValueError('PLANO_CAMERA: falta o plano anterior.')
            inicial=ultimo.model_copy(update=dict(segundo=0.,corte=False))
            if not a.camera:a.camera=[inicial]
            elif a.camera[0]!=inicial:raise ValueError('PLANO_CAMERA: use a última posição anterior no segundo zero.')
        ultimo=a.camera[-1] if a.camera else Nave(segundo=0)
        rel.append(verificar(a,fps,tela))
        if a.tipo=='anime':
            assinatura=tuple((c.nome,c.sha256,tuple((m.celula,tuple(m.pontos),m.acao) for m in c.poses)) for c in a.camadas if c.papel in ('ator','plano'))
            if a.cadeias:assinatura+=(tuple(ik.model_dump_json() for ik in a.cadeias),)
            if assinatura in acoes and not a.repetir_acao:
                raise ValueError('PLANO_REPETIDO: mesmos desenhos e mesma ordem de ações. Varie as poses ou confirme repetir_acao.')
            acoes.add(assinatura)
        cenas.append(f.Cena(fonte='@plano',plano=a,duracao=a.duracao,som_efeito=a.som,semente=a.semente))
    filme=f.Filme(nome=nome,resolucao=resolucao,fps=fps,formato=formato,cenas=cenas,fade=0,trilha=audio,volume_trilha=volume_audio)
    r={} if validar_apenas else f.salvar(filme)
    return dict(**r,planos_validados=rel,substituicoes=[],validar_apenas=validar_apenas,limites=LIMITES)

def intervalo(seq,t):
    for a,b in zip(seq,seq[1:]):
        if t<b.segundo:
            return a,b,max(0,(t-a.segundo)/(b.segundo-a.segundo))
    return seq[-1],seq[-1],0.

def suavizar(k):return k*k*(3-2*k)

def interpolar(a,b,k):return (1-k)*np.asarray(a)+k*np.asarray(b)

def deformar(im,origem,alvo,vento,t):
    # Inversão local por pesos de distância em grade densa. Não mistura pixels de duas poses.
    if not vento and (not len(origem) or np.array_equal(origem,alvo)):return im
    h,w=im.shape[:2]
    y,x=np.mgrid[:65,:65].astype('f')/64
    dx=np.zeros_like(x);dy=dx.copy();pesos=dx.copy()
    for (u,v),(a,b) in zip(origem,alvo):
        k=1/((x-a)**2+(y-b)**2+.00008)**1.5
        dx+=k*(u-a);dy+=k*(v-b);pesos+=k
    borda=np.minimum(np.minimum(x,1-x),np.minimum(y,1-y))
    pesos+=1/(borda**2+.002)**1.3
    dx=dx/pesos+vento*.057*y*y*np.sin(9*t-8*y+2*x)
    dy=dy/pesos+vento*.018*y*np.sin(12*t-6*x)
    mx=cv.resize(dx,(w,h),interpolation=cv.INTER_CUBIC)*w+np.arange(w,dtype='f')
    my=cv.resize(dy,(w,h),interpolation=cv.INTER_CUBIC)*h+np.arange(h,dtype='f')[:,None]
    return cv.remap(im,mx,my,cv.INTER_LINEAR,borderMode=cv.BORDER_CONSTANT)

class Faixa:
    def __init__(self,c):
        self.c=c
        self.img=carregar_faixa(c)
        if c.papel!='plano':self.img[:,:,:3]=np.uint8(self.img[:,:,:3]*(self.img[:,:,3:4].astype('f')/255))

    def aplicar(self,base,state):
        c=self.c
        w,h=state.dim
        H,W=base.shape[:2]
        x,y=state.x,state.y
        im=self.img[y:y+h,x:x+w]
        im=deformar(im,state.desenho.pontos,state.marcos,c.vento,state.local)
        m=state.m.copy()
        painel=state.painel
        if c.papel=='plano':
            # Resize the actual cel once. No temporal morph between unrelated drawings.
            frame=cv.warpAffine(im[:,:,:3],m,(W,H),flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
            if painel:
                cut=np.int32(W*(.55-.10*np.arange(H)/H))
                roi=np.arange(W)[None,:]<cut[:,None]
                select=roi if painel<0 else ~roi
                base[select]=frame[select]
                if painel==1:cv.line(base,(int(cut[0]),0),(int(cut[-1]),H-1),(16,19,25),max(2,W//210),cv.LINE_AA)
            else:base[:]=frame
            return
        altura,alfa=state.altura,state.alfa
        density,ground=state.sombra,state.chao
        if density>0:
            rx=max(2,round(.35*altura*H*w/h))
            ry=max(1,round(.043*altura*H))
            x0,y0=round(state.centro[0]),round(ground*H)
            l,r=max(0,x0-rx),min(W,x0+rx+1)
            top,bot=max(0,y0-ry),min(H,y0+ry+1)
            if l<r and top<bot:
                yy,xx=np.ogrid[top:bot,l:r]
                mask=np.maximum(0,1-((xx-x0)/rx)**2-((yy-y0)/ry)**2)**1.3
                base[top:bot,l:r]=base[top:bot,l:r]*(1-density*alfa*mask[:,:,None])
        bounds=np.array([[0,0,1],[w,0,1],[w,h,1],[0,h,1]])@m.T
        x,y=np.maximum(0,np.floor(bounds.min(0)).astype(int)-1)
        X,Y=np.minimum([W,H],np.ceil(bounds.max(0)).astype(int)+1)
        if X>x and Y>y:
            m[:,2]-=[x,y]
            a=cv.warpAffine(im,m,(int(X-x),int(Y-y)))
            area=base[y:Y,x:X]
            area[:]=np.minimum(255,area*(1-a[:,:,3:4].astype('f')*(alfa/255))+a[:,:,:3]*alfa)

CORES={'particulas':'FFD68D','choque':'D4F6FF','raio':'54B7FF','fogo':'FF6617','agua':'239AFF',
       'ilusao':'C10A32','corvos':'101324','sinal':'69FFEF','poeira':'C8AA8F','olho':'F90B24','rastro':'FFFFFF'}

def ponto(x):return tuple(np.rint(x).astype(int).tolist())

class Palco:
    def __init__(self,p,w,h):
        self.w,self.h,self.p=w,h,p
        self.astro=None
        self.camadas=[Faixa(c) for c in p.camadas]
        self.grafo=arm.Grafo(p,{a.c.nome:a.img.shape[1::-1] for a in self.camadas},w,h)
        if p.tipo=='anime':
            if not p.fundo:
                self.bg=np.zeros((h,w,3),'uint8')
            else:
                im=pranchas.carregar(p.fundo,False)
                scale=max(w/im.shape[1],h/im.shape[0])
                self.bg=cv.warpAffine(im,np.float32([[scale,0,(w-scale*im.shape[1])*.5],[0,scale,(h-scale*im.shape[0])*.5]]),(w,h))
        else:
            from astrofisica import Universo
            self.astro=Universo(p,w,h)
        self.rand=[np.random.default_rng(p.semente+j).random((e.quantidade,5)) for j,e in enumerate(p.efeitos)]

    def efeito(self,img,e,j,t,maps):
        W,H=self.w,self.h
        u=(t-e.inicio)/(e.fim-e.inicio)
        raio=e.raio*H
        if e.seguir:
            mat=maps[e.seguir]
            if mat is None:raise ValueError('PLANO_ANCORA: camada fora do intervalo.')
            o=mat.ponto(e.ancora) if e.ancora else mat.uv(e.origem)
        else:o=np.multiply(e.origem,[W,H])
        d=np.multiply(e.destino if e.destino else e.origem,[W,H])
        if e.seguir_destino:
            d=maps[e.seguir_destino].ponto(e.ancora_destino)
        nome=e.tipo
        q=self.rand[j]
        cor=tuple(bytes.fromhex((e.cor or '#'+CORES.get(nome,'FFFFFF'))[1:]))
        amp=min(1.,(1-u)*7)*e.intensidade
        larg=max(1,round(H*.003))
        if nome in ('folhas','penas','riscos','arco_eletrico','brilho','fagulhas'):
            from efeitos_cel import compor
            return compor(img,e,o,d,t,u,q,self.p.semente+j)
        if nome in ('vortice','chama_negra','cone_fogo','lua_vermelha'):
            from efeitos_cel import poder
            return poder(img,e,o,d,t,u,q,self.p.semente+j)
        if nome in ('choque','deslocamento','ilusao'):
            y,x=np.ogrid[:H,:W]
            x=np.float32(x-o[0]);y=np.float32(y-o[1])
            r=np.hypot(x,y)+.001
            if nome=='ilusao':
                theta=np.arctan2(y,x)
                ang=amp*np.sin(pi*u)*np.exp(-r/raio)*2.85
                C=np.cos(ang);S=np.sin(ang)
                a=cv.remap(img,np.float32(o[0]+x*C-y*S),np.float32(o[1]+x*S+y*C),cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT)
                k=(.5+.43*np.sin(theta*13+2*ang+4*u+r*.04))*min(1,amp)*sin(pi*u)
                img[:]=a*(1-k[:,:,None])+np.float32(cor)*k[:,:,None]
            else:
                dist=r-raio*u**.72
                onda=np.exp(-((dist/max(1,raio*.095))**2))
                mult=1-onda*raio*.073*amp/r
                img[:]=cv.remap(img,np.float32(o[0]+x*mult),np.float32(o[1]+y*mult),cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT)
                if nome=='choque':img[:]=np.minimum(255,img+np.exp(-np.abs(dist[:,:,None])/larg)*np.float32(cor)*amp*.82)
            return
        luz=np.zeros_like(img)
        if nome=='olho':
            v=round(raio*(.74+.23*suavizar(min(1,u*4))))
            cv.circle(luz,ponto(o),v,cor,-1,cv.LINE_AA)
            cv.circle(luz,ponto(o),int(.39*v),(0,0,0),-1,cv.LINE_AA)
            img[:]=cv.addWeighted(img,1,luz,.55*amp,0)
            for i in range(3):
                theta=2*pi*i/3+4*suavizar(u)
                cv.circle(img,ponto(o+np.array([cos(theta),sin(theta)])*v*.69),max(1,v//7),(17,6,22),-1,cv.LINE_AA)
        elif nome in ('raio','rastro','sinal'):
            v=d-o
            normal=np.array([-v[1],v[0]])/(np.linalg.norm(v)+1e-5)
            k=min(1,u*5) if nome=='raio' else u
            f=np.linspace(0,k,42)
            offsets=np.zeros(len(f))
            if nome=='raio':
                rng=np.random.default_rng(self.p.semente+j+int(t*24))
                offsets=np.sin(f*pi)*rng.standard_normal(len(f))*raio*.115
            pts=np.int32(o+v*f[:,None]+normal*offsets[:,None])
            if nome!='raio':pts=pts[-13:]
            cv.polylines(luz,[pts],False,cor,larg*3,cv.LINE_AA)
            cv.polylines(luz,[pts],False,(255,255,255),larg,cv.LINE_AA)
            if nome=='raio':
                for h in (7,13,23,32):
                    a=pts[h]
                    b=a+v*.12+normal*raio*rng.uniform(-.68,.68)
                    cv.polylines(luz,[np.int32([a,(a+b)/2+normal*raio*.09,b])],False,cor,larg,cv.LINE_AA)
            cv.circle(luz,tuple(pts[-1]),larg*4,(255,255,255),-1,cv.LINE_AA)
        elif nome in ('fogo','agua'):
            v=d-o
            n=np.array([-v[1],v[0]])/(np.linalg.norm(v)+1e-5)
            for a,b,c,k,z in q:
                s=(u*1.58-a*.62)
                if not 0<=s<1.1:continue
                perfil=sin(pi*min(1,s))**.7
                pt=o+v*s+n*raio*perfil*((b-.5)*.9+sin(13*s-6*u)*.27)
                if nome=='agua':pt[1]-=perfil*raio*.45
                else:pt[1]-=raio*s*z*.54
                color=tuple(int(ch+(255-ch)*k**3) for ch in cor)
                cv.circle(luz,ponto(pt),max(1,int(raio*(.024+.16*c)*perfil)),color,-1,cv.LINE_AA)
        else:
            for a,b,c,k,z in q:
                v=2*pi*b
                s=max(0,u-.14*z)
                r=raio*(.22+.93*a)*s**.75
                p=o+np.array([r*cos(v),r*sin(v)+H*e.gravidade*s*s*.5])
                if nome=='corvos':
                    p[1]-=raio*s*.54
                    sz=raio*(.032+.14*k)*(.4+s)
                    m=sin(t*(15+5*k)+14*c)
                    poly=np.float32([[-1,m],[-.42,-.19],[0,0],[.45,-.22],[1,m],[.4,.1],[.08,.18],[0,.44],[-.12,.2],[-.55,.06]])
                    cv.fillPoly(img,[np.int32(p+poly*sz)],cor,cv.LINE_AA)
                elif nome=='poeira':
                    cv.circle(luz,ponto(p),int(raio*(.044+.12*c)*s),cor,-1)
                else:
                    cv.line(luz,ponto(p),ponto(p-(p-o)*(.04+.13*c)),cor,max(1,int(larg*k*1.6)),cv.LINE_AA)
            if nome=='corvos':return
        blur=cv.GaussianBlur(cv.resize(luz,(max(2,W//3),max(2,H//3))),(0,0),max(1,H/185))
        if nome=='poeira':
            img[:]=cv.addWeighted(img,1,cv.resize(blur,(W,H)),amp*.39,0)
        else:
            img[:]=cv.addWeighted(img,1,luz,amp,0)
            img[:]=cv.addWeighted(img,1,cv.resize(blur,(W,H)),amp*.78,0)

    def quadro(self,t):
        img=self.astro.quadro(t) if self.astro else self.bg.copy()
        maps,_=self.grafo.estados(t)
        for cam in self.camadas:
            if cam.c.nome in maps:
                for inst in self.grafo.copias(cam.c,t):cam.aplicar(img,inst)
                cam.aplicar(img,maps[cam.c.nome])
        for j,e in enumerate(self.p.efeitos):
            if e.inicio<=t<e.fim:self.efeito(img,e,j,t,maps)
        if self.p.camera:
            a,b,k=intervalo(self.p.camera,t)
            k=0 if b.corte else suavizar(k)
            giro,z=interpolar([a.giro,a.zoom],[b.giro,b.zoom],k)
            xy=interpolar(a.centro,b.centro,k)*[self.w,self.h]
            m=cv.getRotationMatrix2D(tuple(xy),float(giro),float(z))
            m[:,2]+=[self.w/2-xy[0],self.h/2-xy[1]]
            img=cv.warpAffine(img,m,(self.w,self.h),borderMode=cv.BORDER_REFLECT_101)
        return img

def efeitos_tela(img,efeitos,t,semente):
    from types import SimpleNamespace
    h,w=img.shape[:2]
    if not any(e.inicio<=t<e.fim for e in efeitos):return img
    emissor=SimpleNamespace(w=w,h=h,p=SimpleNamespace(semente=semente),
        rand=[np.random.default_rng(semente+j).random((e.quantidade,5)) for j,e in enumerate(efeitos)])
    img=img.copy()
    for j,e in enumerate(efeitos):
        if e.inicio<=t<e.fim:Palco.efeito(emissor,img,e,j,t,{})
    return img
