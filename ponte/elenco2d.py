"""Elenco externo de ação. O cliente fornece a arte, o Crossing fornece a coreografia."""
from bisect import bisect_right
from hashlib import sha256
from math import atan2

import cv2 as cv
import numpy as np
from PIL import Image
import esqueleto as es
import filme as f
import pranchas


def _carimbo(ficha):
    caminho=f.recurso(ficha.imagem,f.FOTOS)
    h=sha256()
    with caminho.open('rb') as fonte:
        for bloco in iter(lambda: fonte.read(262144),b''):
            h.update(bloco)
    valor=h.hexdigest()
    if ficha.sha256 and ficha.sha256!=valor:
        raise ValueError('A arte mudou. Reimporte a versão desejada e aprove outra prévia.')
    ficha.sha256=valor


def _abrir(ficha,i):
    try:
        _carimbo(ficha)
        arte=Arte(ficha)
        arte.indice=i
        return arte
    except (OSError,ValueError,RuntimeError,IndexError,cv.error,Image.DecompressionBombError) as e:
        motivo=str(e) if type(e) is ValueError else 'Falha ao decodificar arte ou pose. Confira o PNG e forneça juntas COCO18.'
        raise ValueError(f'ELENCO_INVALIDO: personagem {i+1} ({ficha.nome}). {motivo[:220]} Nenhuma substituição.') from e


def conferir(c):
    if c.fonte=='@mocap':
        import coreografia
        largura,altura,fps,seq=coreografia.ler(c.poses)
        seq[...,:2]*=(largura,altura)
        if seq.shape[1]!=len(c.personagens):
            raise ValueError('ELENCO_INCOMPLETO: envie um personagem para cada ator do guia.')
        if any(not any(coreografia.preparar(a) is not None for a in pessoa) for pessoa in seq.transpose(1,0,2,3)):
            raise ValueError('ELENCO_POSE: um dos atores não possui pescoço e quadril rastreáveis.')
    for i,ficha in enumerate(c.personagens):
        if ficha.poses and ficha.poses[-1].segundo>=(9 if c.fonte=='@duelo' else len(seq)/fps):
            raise ValueError('ELENCO_TEMPO: a última pose precisa estar dentro da coreografia.')
        _abrir(ficha,i)
    if len(c.personagens)==2 and c.personagens[0].sha256==c.personagens[1].sha256:
        raise ValueError("ELENCO_REPETIDO: use uma arte distinta para cada ator.")


def carregar(c):
    if not c.personagens:
        c.arquivo()  # Recusar elenco ausente também ao abrir o renderizador diretamente.
        return []
    return [_abrir(item,i) for i,item in enumerate(c.personagens)]


def _limb(p,q,i,a,b,alvo_meio,alvo_fim):
    # Resolve a dobra que melhor acompanha a guia, conservando os dois comprimentos da arte.
    l1,l2=es.tam(p[a]-p[i]),es.tam(p[b]-p[a])
    candidatos=[es.perna(q[i],alvo_fim,l1,l2,k) for k in (-1,1)]
    q[a],q[b]=min(candidatos,key=lambda par:es.tam(par[0]-alvo_meio))


class Arte:
    def __init__(self,d):
        self.d=d
        self.indice=0
        self.variar=False
        self.rig=None
        self.avisos=[]
        im=pranchas.carregar(d.imagem)
        if np.count_nonzero(im[:,:,3]>90)<100:
            raise ValueError('PNG vazio ou sem figura visível.')
        if d.grade==(1,1):
            self.rig=es.Marionete(im,f.Desenho(imagem=d.imagem,juntas=d.juntas))
            d.juntas=[tuple(z) for z in self.rig.juntas]
            r=self.rig
            # Confirmar que os pivôs do corpo pertencem à silhueta, tolerando mãos e roupa solta.
            h,w=im.shape[:2]
            raio=max(2,round(.055*h))
            for j,(u,v) in enumerate(d.juntas[:14]):
                x,y=round(w*u),round(h*v)
                if not np.any(im[max(0,y-raio):y+raio+1,max(0,x-raio):x+raio+1,3]>42):
                    raise ValueError(f'Junta COCO18 {j} fora da figura. Corrija o ponto ou use uma grade de poses.')
            self.avisos.extend(r.avisos)
            for i,j,_,pixels in r.partes:
                if not np.any(pixels[:,:,3]>90):
                    raise ValueError(f'Segmento {i}–{j} sem desenho. Separe os membros.')
            if (es.tam(r.p[4]-r.p[7])<.115*r.alt and all(abs(r.p[j,0]-r.p[1,0])<.14*r.alt for j in (4,7))):
                raise ValueError('Mãos sobrepostas ao tronco. Use PNG com braços afastados ou grade com poses desenhadas.')
            if abs(r.p[4,0]-r.p[7,0])<.18*r.alt:
                self.avisos.append('Mãos próximas. Revise recortes de braços ou forneça poses desenhadas.')
            self.altura=r.alt
        else:
            self.tempos=[item.segundo for item in d.poses]
            ordem=list(dict.fromkeys(item.celula for item in d.poses))
            ordem=ordem or list(range(1,d.grade[0]*d.grade[1]+1))
            itens,self.altura,avisos=pranchas.verificar_grade(im,f.Desenho(imagem=d.imagem,grade=d.grade,ordem=ordem))
            self.poses={i-1:item for i,item in zip(ordem,itens)}
            if d.sequencia=='combate':
                self.altura=self.poses[0][0].shape[0]
            self.avisos.extend(avisos)
            self.celula=np.array([im.shape[1]/d.grade[0],im.shape[0]/d.grade[1]])
            if not d.poses and d.sequencia=='ciclo':
                self.avisos.append('Grade reproduzida em ciclo. Use poses para marcar contatos e recuperação.')
            self.faces={}
            for n,(a,_,_) in self.poses.items():
                # Centro da cabeça pela área superior da silhueta. Só serve de alvo de câmera.
                altura,largura=a.shape[:2]
                y,x=np.nonzero(a[:max(1,round(.14*self.altura)),:,3]>128)
                self.faces[n]=np.array([np.median(x) if x.size else largura*.5,.14*self.altura])
                a[:,:,:3]=np.uint8(a[:,:,:3]*(a[:,:,3:4].astype(np.float32)/255.))

    def adaptar(self,guia):
        """Posições em pixels do desenho, no referencial da pelve. Retorna a mão real para a arma."""
        r=self.rig
        p=r.p
        q=p.copy()
        lado=-1 if self.d.espelhar else 1
        escala=guia['s']*self.d.escala/r.alt
        origem=np.asarray(guia['quadril'])
        def local(nome):
            return p[18]+(np.asarray(guia[nome])-origem)*[lado,1]/escala
        def tela(v):
            return tuple(origem+(v-p[18])*[lado,1]*escala)
        # A rotação é aplicada ao tórax inteiro. Não esticar o rosto quando o tronco inclina.
        giro=es.ang(local('peito')-p[18])-es.ang(p[1]-p[18])
        for i in (1,2,5):
            q[i]=p[18]+es.rot(giro)@(p[i]-p[18])
        q[0]=q[1]+es.rot(lado*guia['rosto'])@(p[0]-p[1])
        for i in (8,11):
            q[i]=p[18]+es.rot(.23*giro)@(p[i]-p[18])
        for i in (0,1):
            suf='2' if i else ''
            j=5 if (i==0)==self.d.espelhar else 2
            _limb(p,q,j,j+1,j+2,local('cotovelo'+suf),local('mao'+suf))
            j+=6
            _limb(p,q,j,j+1,j+2,local('joelho'+suf),local('tornozelo'+suf))
            if guia.get('projetada'):
                # A fotografia encurta o eixo do osso. A largura e a cabeça permanecem rígidas.
                for ini,meio,fim in ((j-6,'cotovelo','mao'),(j,'joelho','tornozelo')):
                    for n,ponto in ((ini+1,meio),(ini+2,fim)):
                        v=local(ponto+suf)-q[n-1]
                        norma=es.tam(v)
                        l=es.tam(p[n]-p[n-1])
                        if norma>1.e-5:
                            q[n]=q[n-1]+v*(min(l*1.09,max(l*.38,norma))/norma)
        punho=tela(q[7 if self.d.espelhar else 4])
        base=tela(r.base)
        return q,base,punho

    def selecionar(self,t):
        if self.d.sequencia=='combate':
            # Cada trecho tem preparação, ação e saída próprias. O relógio já inclui hitstop.
            from duelo import CONTATOS
            for i,ti in enumerate(CONTATOS):
                dt=t-ti
                if -.235<=dt<-.077:
                    return (7 if i==3 else (5 if i%2==self.indice else 1)),None
                if -.077<=dt<.127:
                    if self.variar:
                        # Uma resposta diferente por contato, incluindo esquiva baixa e ataque no ar.
                        return ((6,5),(1,6),(7,8),(7,7),(6,6))[i][self.indice],None
                    return (7 if i==3 else 6),None
                if .127<=dt<.31:return (1 if i%2==self.indice else 5),None
            if t<.30 or t>=8.13:return 0,None
            if .46<=t<1.5 or 6.61<=t<7.23:
                return (2,3,4,3)[(int(t*11)+2*self.indice)%4],None
            if 3.91<=t<6.03:return (7 if t<4.63 or t>5.18 else 5),None
            if 6.03<=t<6.35 or 7.77<=t<8.13:return 8,None
            return (1 if t<.46 or t>6.35 or 3.63<t<3.91 else 0),None
        if self.tempos:
            marca=self.d.poses[max(0,bisect_right(self.tempos,t)-1)]
            return marca.celula-1,marca
        return int(t*self.d.ritmo)%len(self.poses),None

    def desenhar(self,img,p,t,passe,alvo=None,peso=0):
        mascara=passe=='mascara'
        lado=-1 if self.d.espelhar else 1
        altura=p['s']*self.d.escala
        if self.rig:
            q,base,punho=self.adaptar(p)
            tela=np.array(img)
            self.rig.desenhar(tela,t,*base,altura,lado,pose=q,mascara=mascara,projetada=p.get("projetada",False))
            img.paste(Image.fromarray(tela))
            if self.d.espada and 'lamina' in p:
                # Corrigir a direção a partir do punho da arte, inclusive para braços curtos.
                p['mao']=punho
                if alvo is not None:
                    p['lamina']=es.arco(p['lamina'],atan2(alvo[1]-punho[1],alvo[0]-punho[0]),peso)
            return
        n,k=self.selecionar(t)
        a,u,v=self.poses[n]
        h,w=a.shape[:2]
        ancora=np.array([w*.5,h]) if not k or k.apoio is None else self.celula*k.apoio-[u,v]
        pos=np.array([p['quadril'][0],max(p['tornozelo'][1],p['tornozelo2'][1])+.051*p['s']])
        # Renderizar somente a área visível. Em close, uma célula inteira pode exceder a tela.
        z=altura/self.altura
        escala=np.array([lado*z,z])
        origem=pos-ancora*escala
        if k and k.contato and alvo is not None:
            origem+=(np.asarray(alvo)-origem-(self.celula*k.contato-[u,v])*escala)*peso
        if self.d.sequencia=='combate' and n in (6,7) and alvo is not None:
            ponta=np.array([w if lado==1 else 0,h*(.29 if n==6 else .27)])
            borda=a[:,-10:,3] if lado==1 else a[:,:10,3]
            alturas=np.nonzero(borda>64)[0]
            if alturas.size:ponta[1]=float(np.median(alturas))
            origem+=(np.asarray(alvo)-origem-ponta*escala)*peso
        if altura>img.height*1.35:
            kzoom=min(1.,(altura/img.height-1.35)/1.25)
            origem+=kzoom*(np.asarray(p['cabeca'])-origem-self.faces[n]*escala)
        fim=origem+escala*[w,h]
        x0,y0=np.maximum(0,np.floor(np.minimum(origem,fim)).astype(int)-1)
        x1,y1=np.minimum(img.size,np.ceil(np.maximum(origem,fim)).astype(int)+1)
        if x1<=x0 or y1<=y0:return
        m=np.column_stack((np.diag(escala),origem-[x0,y0]))
        bloco=cv.warpAffine(a,m,(int(x1-x0),int(y1-y0)),flags=cv.INTER_LINEAR)
        bg=np.float32(img.crop((x0,y0,x1,y1)))
        tinta=bloco[:,:,3:4] if mascara else bloco[:,:,:3]
        saida=np.uint8(np.minimum(255.,bg*((255.-bloco[:,:,3:4])*(1./255.))+tinta))
        img.paste(Image.fromarray(saida),(int(x0),int(y0)))


def validar_elenco(personagens:list[f.Lutador]) -> dict:
    """Valide dois PNGs transparentes ou grades sem renderizar. Retorna juntas, assinatura e avisos por ator. Corrija qualquer erro antes de criar_duelo. Nunca use substitutos."""
    if len(personagens)!=2 or len({a.nome.casefold() for a in personagens})!=2:
        raise ValueError('ELENCO_INCOMPLETO: envie dois atores distintos com nome e imagem.')
    atores=[]
    for i,d in enumerate(personagens):
        arte=_abrir(d,i)
        dados=dict(nome=d.nome,imagem=d.imagem,sha256=d.sha256,altura_arte_px=arte.altura,
                   metodo='articulado' if arte.rig else 'grade',avisos=arte.avisos)
        if arte.rig:
            r=arte.rig
            dados['medidas_relativas']={nome:round(es.tam(r.p[a]-r.p[b])/r.alt,4)
                for nome,a,b in [('tronco',18,1),('braco',2,3),('antebraco',3,4),('coxa',8,9),('perna',9,10)]}
        atores.append(dados)
    if personagens[0].sha256==personagens[1].sha256:
        raise ValueError('ELENCO_REPETIDO: as imagens são iguais. Forneça uma arte diferente por personagem.')
    return dict(estado='validado',atores=atores,personagens=[d.model_dump() for d in personagens],
                proxima='Envie personagens sem alterações a criar_duelo. Confira a identidade nas prévias antes de exportar.',
                limite='A assinatura confere a mídia, sem reconhecer rostos. Confira o encaixe das peças e a autoria.')
