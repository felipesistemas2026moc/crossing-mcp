"""Hana, exploradora original do Crossing. Ilustração articulada em RGBA."""
from __future__ import annotations

from functools import lru_cache
import math
import re

import cv2 as cv
import numpy as np
from PIL import Image, ImageColor, ImageDraw


_SS=2
_TINTA='#192237'
_PELE='#ffe2cb'
_SOL='#fff0db'
_SOMBRA='#edaa96'
_FUNDA='#b95e5f'
_LINHA='#6a3745'
_OURO='#ffbc54'
_CLARO='#fff6c5'
_COBRE='#985137'
_PADRAO=dict(cabelo='#17647A',olhos='#D98B32',roupa='#FFF0CC',lenco='#D63742')


def _suave(u):
    u=max(0.,min(1.,u))
    return u*u*(3-2*u)


def _arco(t,chaves):
    """Curva de ação com tangente contínua. Independe da ordem de renderização."""
    t%=chaves[-1][0]
    for (ti,vi),(tf,vf) in zip(chaves,chaves[1:]):
        if ti<=t<tf:
            return vi+(vf-vi)*_suave((t-ti)/(tf-ti))
    return chaves[-1][1]


def _pulso(t,centro,largura):
    return math.exp(-((t-centro)/largura)**2)


_PESO=((0,-.22),(.19,-.57),(.74,.96),(.97,.76),(1.26,.8),(1.83,-.84),
       (2.06,-.71),(2.42,-.8),(2.92,.62),(3.38,.43),(4.1,-.22))
_NOD=((0,.02),(.2,.38),(.56,-.44),(.86,.04),(1.17,-.07),(1.39,.98),
      (1.62,-.3),(1.88,.04),(2.32,-.1),(2.62,.55),(2.91,-.32),(3.31,.02))
_ATENCAO=((0,-.08),(.28,-.08),(.41,.31),(.85,.31),(.99,.07),(1.62,.07),
          (1.76,-.35),(2.14,-.35),(2.27,.15),(3.14,.15),(3.29,-.08))


def _pose(config,t):
    """A mão começa a sair do repouso antes da marca e freia depois dela."""
    chaves=config.get('_chaves') or ()
    pose=config.get('_pose_base','repouso') if chaves else config.get('pose','repouso')
    trechos=[(0.,pose)]
    for chave in chaves:
        valor=chave.get('pose')
        if not valor or valor==trechos[-1][1]:
            continue
        instante=chave['segundo']
        if instante==trechos[-1][0]:
            trechos.pop()
        trechos.append((instante,valor))
    for i,(inicio,valor) in enumerate(trechos):
        if valor=='repouso':
            continue
        fim,proxima=trechos[i+1] if i+1<len(trechos) else (math.inf,None)
        antes=.21 if i and trechos[i-1][1]=='repouso' else 0.
        depois=.08 if proxima=='repouso' else 0.
        if inicio-antes<=t<fim+depois:
            idade=t-inicio
            alta=_suave((idade+antes)/(.32 if i else .38))
            baixa=_suave((fim+depois-t)/.32)
            impulso=alta*baixa
            return valor,idade,impulso
    return 'repouso',t,0.


def _atuar(config,t,boca,p,olhar,expressao):
    pose,idade,gesto=_pose(config,t)
    s=t+.13*math.sin(p*2.3)
    peso=_arco(s,_PESO)
    inercia=_arco(s-.18,_PESO)-peso
    acento=_arco(s,_NOD)
    compasso=_arco(s+.07,_ATENCAO)
    alegre=expressao=='alegre'
    firme=expressao=='determinada'
    direcao={'acenar':1,'apontar':-1,'peito':.55}.get(pose,0)
    # O quadril conduz a transferência de peso. A cabeça compensa a linha
    # dos ombros e o olhar chega ao destino um pouco antes do rosto.
    sinal=gesto*direcao
    levantar=gesto*_pulso(idade,.39,.17)
    recuo=gesto*_pulso(idade,.14,.12)
    respiracao=math.sin(t*2.67+p)
    ombros=.055*peso-.037*sinal+.023*inercia
    quadril=14*peso+7*math.sin(1.7*t+p)
    inspirar=.98+.025*respiracao-.023*acento+.024*levantar
    guinada=min(1.,max(-1.,.83*olhar+.44*peso+.29*inercia))
    rot=.088*_arco(s-.1,_PESO)+.052*sinal+.022*math.sin(3.8*t+p)
    rot+=.032 if alegre else -.052 if expressao=='triste' else 0.
    # Impulso de retorno com atraso em relação ao braço e ao tronco.
    dx=quadril+ombros*485+guinada*13+11*inercia
    dy=23-12*respiracao+29*acento+16*recuo-16*levantar-3*boca
    if firme:
        dy+=10
    abertura=1+.019*acento+.015*gesto+.009*math.sin(2.6*t+p)
    dy=max(dy,(abertura-1)*700+max(0,202*rot-12,-103*rot-9))
    olhos=max(-1,min(1,.86*olhar+compasso+.055*math.sin(5.3*t+p)))
    return dict(pose=pose,idade=idade,gesto=gesto,quadril=quadril,ombros=ombros,
                inspirar=inspirar,dx=dx,dy=dy,rot=rot,escala=abertura,guinada=guinada,
                olhos=olhos,acento=acento,inercia=inercia,peso=peso,respiracao=respiracao)


def _mix(a,b,k):
    a,b=ImageColor.getrgb(a),ImageColor.getrgb(b)
    return '#%02x%02x%02x'%tuple(round(u+(v-u)*k) for u,v in zip(a,b))


def _cor(config,nome):
    valor=config.get(nome)
    return valor if isinstance(valor,str) and re.fullmatch(r'#[\da-fA-F]{6}',valor) else _PADRAO[nome]


@lru_cache(maxsize=256)
def _rgba(cor):
    return ImageColor.getrgb(cor)+(255,) if isinstance(cor,str) else cor


@lru_cache(maxsize=1024)
def _curva(caminho):
    dados=iter(re.findall(r'[CLQ]|-?\d+(?:\.\d+)?',caminho))
    pontos=[(float(next(dados)),float(next(dados)))]
    for cmd in dados:
        if cmd=='L':
            cmd=next(dados)
        if cmd not in ('Q','C'):
            pontos.append((float(cmd),float(next(dados))))
            continue
        a=np.array(pontos[-1])
        b=np.array([float(next(dados)),float(next(dados))])
        c=np.array([float(next(dados)),float(next(dados))])
        d=np.array([float(next(dados)),float(next(dados))]) if cmd=='C' else c
        passos=max(6,min(42,round((abs(d-a).sum()+abs(c-b).sum())/10)))
        t=np.arange(1,passos+1)[:,None]/passos
        if cmd=='C':
            seq=(1-t)**3*a+3*t*(1-t)**2*b+3*t*t*(1-t)*c+t**3*d
        else:
            seq=(1-t)**2*a+2*t*(1-t)*b+t*t*c
        pontos.extend(seq.tolist())
    return np.asarray(pontos,dtype='f')


_ANG=np.linspace(0,math.tau,55)
_CIRCULO=np.stack((np.cos(_ANG),np.sin(_ANG)),axis=1).astype('f')


class _Arte:
    def __init__(self,img,m=None,vento=None):
        self.img=img
        self.d=ImageDraw.Draw(img) if isinstance(img,Image.Image) else None
        self.m=np.eye(3,dtype='f') if m is None else m
        self.vento=vento

    def grupo(self,x=0,y=0,ang=0,sx=1,sy=1,centro=(0,0),vento=None):
        c,s=math.cos(ang),math.sin(ang)
        u,v=centro
        m=np.array([[sx*c,-sy*s,x+u-sx*c*u+sy*s*v],
                    [sx*s, sy*c,y+v-sx*s*u-sy*c*v],[0,0,1]],dtype='f')
        return _Arte(self.img,self.m@m,vento)

    def pontos(self,traco):
        p=_curva(traco) if isinstance(traco,str) else np.asarray(traco,dtype='f')
        if self.vento is not None:
            p=self.vento(p)
        return np.rint((p@self.m[:2,:2].T+self.m[:2,2])*_SS).astype(np.int32)

    def p(self,cor,traco,borda=None,largura=3):
        pts=self.pontos(traco)
        if self.d is None:
            if cor:
                cv.fillPoly(self.img,[pts],_rgba(cor),lineType=cv.LINE_AA)
            if borda:
                cv.polylines(self.img,[pts],bool(cor),_rgba(borda),max(1,round(_SS*largura)-1),cv.LINE_AA)
            return
        pts=pts.ravel().tolist()
        if cor:
            self.d.polygon(pts,fill=cor)
        if borda:
            if cor:
                pts.extend(pts[:2])
            self.d.line(pts,fill=borda,width=max(1,round(_SS*largura)),joint='curve')

    def l(self,cor,largura,traco):
        self.p(None,traco,cor,largura)

    def e(self,cor,x,y,rx,ry=None,borda=None,largura=2):
        self.p(cor,_CIRCULO*(rx,ry or rx)+(x,y),borda,largura)

    def colar(self,img,x,y):
        # As superfícies dos olhos recebem a mesma rotação da cabeça.
        cx,cy=self.pontos([(x,y)])[0]
        matriz=self.m[:2].copy()
        metade=np.array(img.size)/2
        matriz[:,2]=metade-matriz[:,:2]@metade
        # Interpolar em alfa pré-multiplicado para preservar as bordas.
        olho=cv.warpAffine(np.asarray(img.convert('RGBa')),matriz,img.size)
        x0,y0=int(cx)-img.width//2,int(cy)-img.height//2
        alvo=self.img[y0:y0+img.height,x0:x0+img.width]
        alpha=255-olho[:,:,3]
        self.img[y0:y0+img.height,x0:x0+img.width]=cv.add(olho,cv.multiply(
            alvo,cv.merge([alpha]*4),scale=1/255))


def _estrela(a,x,y,r,angulo=0,cor=_OURO):
    g=a.grupo(x,y,angulo)
    g.p(cor,[(0,-r),(r*.29,-r*.25),(r*.83,0),(r*.24,r*.24),(0,r),
             (-r*.24,r*.24),(-r*.83,0),(-r*.29,-r*.25)],_TINTA if r>=17 else None,2.4)
    g.p(_CLARO,[(0,-r*.88),(r*.21,-r*.21),(r*.73,0),(0,0),(-r*.7,0),(-r*.22,-r*.21)])
    g.p('#ce7134',[(0,0),(r*.73,0),(r*.19,r*.2),(0,r*.87)])


def _corpo(a,cor,pose,gesto):
    s=_mix(cor,'#69445d',.35)
    m=_mix(cor,'#38304a',.53)
    l=_mix(cor,'#ffffff',.67)
    # Ombros arredondados, parte frontal do casaco e pregas do cotovelo.
    a.p(cor,'403 813 Q318 834 220 890 C136 921 120 1014 100 1139 L70 1240 Q43 1271 60 1309 L24 1458 1063 1458 1024 1234 Q1029 1191 1004 1151 C984 1022 969 939 880 900 Q768 840 647 815',_TINTA,6)
    a.p(s,'220 890 Q149 945 131 1091 L105 1152 141 1109 99 1222 62 1255 Q55 1290 76 1317 L47 1449 293 1454 294 1076 Q219 1003 220 890')
    a.p(m,'275 1114 Q243 1230 124 1280 Q214 1272 247 1252 L209 1308 276 1273 273 1446 328 1445')
    a.p(l,'193 915 Q154 954 139 1150 L179 1075 152 1165 Q220 1067 202 977 L224 1028 Q222 933 285 867')
    a.p(s,'854 899 Q914 935 887 1077 L845 1187 808 1451 1057 1453 1019 1247 969 1193 1013 1216 Q991 1167 965 1123 L997 1150 Q946 907 854 899')
    a.p(m,'819 1111 Q887 1245 984 1278 L915 1265 1000 1345 Q868 1302 840 1280 L877 1456 801 1455')
    a.p(l,'886 924 Q953 973 978 1125 L946 1065 967 1159 Q920 1114 920 1003')
    a.l(_TINTA,3,'898 920 Q868 1002 836 1071 Q805 1137 827 1247 L854 1391')
    a.l(_TINTA,3,'193 925 Q222 984 250 1081 Q292 1160 241 1274 L236 1422')
    a.l(m,3,'994 1162 Q928 1125 909 1070')
    a.l(m,3,'108 1197 Q165 1150 199 1145')
    # Camiseta com gola canelada e faixas do zíper.
    a.p('#243449','389 866 686 866 770 1476 320 1476',_TINTA,4)
    a.p('#35475d','438 1099 Q526 1184 681 1102 L687 1226 Q554 1336 423 1274')
    a.p('#1a2339','380 918 716 942 682 1188 545 1320 482 1185')
    a.l('#4e636e',4,'457 1115 Q531 1191 638 1125')
    a.p(cor,'216 902 398 801 Q419 1017 536 1471 L221 1471 251 1367 Q221 1165 272 1098',_TINTA,4)
    a.p(cor,'691 808 881 913 Q834 1012 810 1135 Q849 1226 827 1367 L846 1471 575 1471 Q665 1123 691 808',_TINTA,4)
    a.p(s,'283 1127 Q261 1185 272 1266 L386 1300 337 1275 436 1248 Q319 1240 283 1127')
    a.p(s,'813 1122 Q798 1203 697 1262 L784 1254 683 1328 824 1294 Q835 1197 813 1122')
    a.p(s,'233 914 373 837 522 1460 456 1414 364 1187 321 1131 314 977')
    a.p(m,'842 911 709 855 607 1373 697 1175 795 1118')
    a.p(l,'256 1376 415 1402 362 1448 239 1451')
    # Arnês de couro preso às costuras dos ombros.
    for lado in (1,-1):
        b=a if lado==1 else a.grupo(1081,3,sx=-1)
        b.p('#773d3a','235 893 Q251 858 309 848 Q275 993 318 1143 L300 1202 269 1200 Q218 1040 235 893',_TINTA,4)
        b.p('#af5940','241 891 Q255 867 283 864 Q252 999 300 1149 L276 1151 Q229 1009 241 891')
        b.l('#da8652',3,'252 898 Q237 996 282 1143')
        b.p(_OURO,'253 1113 305 1100 321 1166 268 1181',_TINTA,4)
        b.p('#633447','263 1121 299 1112 309 1156 274 1170',_COBRE,2)
        b.p('#8f473d','276 1163 308 1154 319 1193 Q301 1220 287 1207',_TINTA,3)
        b.l(_CLARO,3,'257 1116 301 1104')
        b.e(_OURO,298,1186,6,borda=_TINTA)
        b.p(cor,'348 865 Q382 1074 531 1466 L362 1206 411 1142 350 1148 306 965',_TINTA,4)
        b.p(l,'347 1004 380 1061 521 1452 370 1205 416 1138 355 1142')
        b.p(s,'318 1010 357 1144 409 1135 361 1179 338 1125')
        b.l(m,2,'371 1212 468 1363')
        b.l(_TINTA,5,'416 1093 543 1464')
        b.l('#eaaf61',3,'425 1095 552 1464')
        b.p('#cf9064','262 1314 407 1336 413 1362 256 1343',_TINTA,3)
        b.p('#553743','267 1327 406 1345 406 1355 262 1340')
        b.e(_OURO,278,1334,6,borda=_TINTA)
    # Insígnia de navegação, com estrela polar e arcos esmaltados.
    a.e('#854633',707,1254,49,borda=_TINTA,largura=4)
    a.e(_OURO,707,1254,43)
    a.e('#235360',707,1254,37,borda=_TINTA)
    a.e('#326e71',707,1254,30,borda=_CLARO,largura=1.5)
    _estrela(a,707,1254,31,.21)
    a.e(_CLARO,707,1254,4)
    # Pescoço e sombra projetada pelo queixo.
    a.p(_PELE,'425 674 C440 762 430 790 374 834 Q427 978 552 987 Q668 948 706 839 C635 814 636 745 639 666',_LINHA,4)
    a.p(_SOMBRA,'425 684 639 686 Q626 781 673 822 L594 884 487 811 Q446 789 425 684')
    a.p('#d88078','424 696 630 681 635 766 544 825 440 765')
    a.l(_FUNDA,2.5,'442 773 Q456 823 497 853')
    if pose in ('acenar','apontar') and gesto>.42:
        lado=a if pose=='acenar' else a.grupo(1080,0,sx=-1)
        k=_suave((gesto-.42)/.56)
        ponta=24+200*k
        borda=[(49,1275),(65+91*k,1342),(ponta,1385),(ponta,1495)]
        lado.p((0,0,0,0),[(0,1495),(0,1275),*borda])
        lado.l(_TINTA,4,borda)


def _cauda(a,cor,t,mov):
    s=_mix(cor,'#511238',.56)
    m=_mix(cor,'#331331',.74)
    l=_mix(cor,'#ff9946',.52)
    def onda(p):
        x,y=p.T
        k=np.clip((438-x)/355,0,1)
        # Preservar a ponta bifurcada mesmo quando o compositor desloca
        # a personagem para um dos lados da cena.
        u=x+.47*np.maximum(0,198-x)
        atraso=k*4.13+(y-849)*.002
        j=3.83*t-atraso
        return np.stack((u+k*(19*np.cos(j)+10*mov['inercia']),
                         y+k*(74*np.sin(j)+31*np.sin(5.27*t-1.5*atraso)
                              +44*mov['inercia']-24*mov['acento'])),axis=1)
    b=a.grupo(vento=onda)
    b.p(s,'425 876 Q301 842 210 879 Q128 909 -47 774 L9 912 -29 974 C145 1048 217 921 381 957',_TINTA,5)
    b.p(m,'25 903 C167 952 177 882 300 875 L196 921 Q116 991 25 903')
    b.l(l,7,'25 841 49 926 27 965')
    b.p(cor,'411 891 Q295 886 249 754 C189 623 63 751 -52 583 L-12 701 -51 754 C91 842 152 722 230 861 Q266 936 407 940',_TINTA,5)
    b.p(l,'-21 624 C86 750 207 620 253 786 Q221 730 131 734 Q25 733 -21 624')
    b.p(s,'-39 758 Q106 785 148 738 Q186 740 227 847 C151 749 98 849 -39 758')
    b.p(m,'195 753 Q244 878 338 889 L305 919 Q243 902 225 857')
    b.l('#ffbb67',7,'29 677 Q41 732 16 778')
    b.l('#ffbb67',2,'41 682 Q53 742 27 779')


def _lenco(a,cor):
    s=_mix(cor,'#571632',.55)
    m=_mix(cor,'#281228',.74)
    l=_mix(cor,'#ff9845',.41)
    a.p('#293041','347 891 Q325 983 412 1060 L497 1204 511 1152 593 1280 714 1046 763 958')
    a.p(cor,'354 837 Q383 797 424 785 C506 901 634 791 701 813 Q778 855 730 956 L585 1222 534 1128 465 1165 358 927',_TINTA,5)
    a.p(s,'393 891 Q483 968 570 1004 L541 1124 472 1156 447 1087 468 1077')
    a.p(m,'419 884 702 898 624 1106 592 1080 548 1140 460 1031')
    a.p(s,'705 935 Q653 1096 586 1217 L541 1122 Q635 1078 705 935')
    a.p(l,'630 1073 597 1158 650 1083 588 1208 564 1139')
    a.l('#ffb45c',5,'645 1089 584 1194 554 1131')
    a.p(cor,'339 806 Q361 760 427 791 C498 838 582 878 713 802 Q767 801 761 861 Q782 891 748 925 Q743 971 684 987 Q618 1059 527 1044 C462 1040 384 980 341 963 Q291 938 298 895 Q277 856 339 806',_TINTA,5)
    a.p(s,'368 807 Q400 786 426 804 Q572 880 691 813 Q605 923 487 899 Q438 867 368 807')
    a.p(m,'432 819 Q565 896 697 814 Q585 906 496 878')
    a.p(l,'309 858 Q353 783 401 825 Q487 912 601 914 Q476 952 378 847 L325 876 353 835')
    a.p(s,'311 890 C403 967 479 1017 615 981 L525 1010 Q645 1020 746 924 Q726 971 680 985 Q610 1049 527 1040 Q457 1032 398 990 L325 951')
    a.p(m,'381 935 C500 1029 586 981 679 945 Q587 1009 489 995')
    a.p(l,'716 816 Q612 914 504 928 Q657 941 746 845 Q733 824 716 816')
    a.p(l,'367 959 Q422 1019 512 1028 Q437 997 390 961')
    a.p(s,'589 964 Q683 923 757 865 Q749 922 697 937 L714 916')
    a.l('#761e35',3,'311 891 Q335 908 392 930')
    a.l('#761e35',2.5,'551 939 Q681 925 717 865')
    a.l('#ffb66b',4,'346 813 Q372 788 405 809')
    a.l('#ffb66b',4,'468 915 Q496 923 530 925')


@lru_cache(maxsize=18)
def _iris(cor):
    # Fibras radiais, limbo escuro e reflexo quente na base da íris.
    y,x=np.ogrid[-1:1:232j,-1:1:184j]
    r=np.hypot(x,y)
    a=np.arctan2(y,x)
    paleta=[_mix(cor,'#12152d',.87),_mix(cor,'#211630',.57),cor,
            _mix(cor,'#ffe68a',.69),_mix(cor,'#511a34',.69)]
    camadas=np.array([ImageColor.getrgb(c) for c in paleta])
    dados=np.stack([np.interp(y+.05*r,[-.7,-.19,.31,.74,1],k) for k in camadas.T],axis=2)
    brilho=(np.sin(33*a+6*r)+np.sin(79*a)+np.cos(59*a-3*r))*.07
    dados*=1+(brilho*np.exp(-((r-.69)/.23)**2))[...,None]
    dados+=np.array([57,42,26])*np.exp(-((r-.58)/.054)**2)[...,None]
    dados*=1-.42*np.clip((r-.8)/.15,0,1)[...,None]
    dados[r>.944]=[43,23,39]
    saida=np.dstack((np.clip(dados,0,255),np.where(r<=1,255,0))).astype('uint8')
    return Image.fromarray(saida)


def _olho(cor,dir,expressao,aberto,olhar,vertical):
    # O espelhamento altera a anatomia do olho direito. O reflexo de luz
    # continua do mesmo lado nos dois olhos.
    tam=240*_SS
    img=Image.new('RGBA',(tam,tam))
    base=_Arte(img)
    extra={'surpresa':1.13,'determinada':.79,'triste':.87,'alegre':.87}.get(expressao,1.)
    f=aberto*extra
    virada={'triste':-.12,'determinada':.09,'alegre':.03}.get(expressao,0.)
    p=base.grupo(120,125,virada*dir,sx=dir,sy=max(.13,f)).grupo(-120,-125)
    if f>.16:
        limite='42 105 C62 32 165 39 193 103 Q202 111 199 134 Q171 170 119 167 C78 166 56 147 42 105'
        mascara=Image.new('L',img.size)
        ImageDraw.Draw(mascara).polygon(p.pontos(limite).ravel().tolist(),fill=255)
        p.p('#fff9f4',limite)
        p.p('#c9bbce','43 104 C64 34 165 40 194 105 C137 70 73 94 53 126')
        # A pálpebra cobre a íris durante a piscada, sem achatá-la.
        iris=Image.new('RGBA',img.size)
        cx=122+olhar*24
        cy=105+({'triste':9,'surpresa':4}.get(expressao,0))+vertical
        fator=.86 if expressao=='surpresa' else 1.
        forma=_iris(cor)
        if fator!=1:
            forma=forma.resize((int(184*fator),int(232*fator)),Image.Resampling.LANCZOS)
        iris.alpha_composite(forma,(round(cx*_SS-forma.width/2),round(cy*_SS-forma.height/2)))
        olho=_Arte(iris).grupo(cx,cy,sx=fator,sy=fator)
        olho.e('#491f31',0,0,23,34)
        olho.e('#21192e',0,-4,18,31)
        olho.e('#322036',0,11,12,13)
        olho.p(_mix(cor,'#ffeb90',.64),'-33 16 Q-16 44 3 40 Q22 38 33 18 Q25 48 3 49 Q-25 48 -33 16')
        olho.e('#fffad3',-23,28,3.7)
        olho.e('#fff6b2',15,32,3.4)
        olho.e('#ffe48b',26,20,2)
        olho.e('#fffdf6',-21,-17,13,15)
        olho.e('#ffffff',-4,-24,4.5)
        olho.e('#fff5d1',25,12,5.6)
        olho.e('#ffda8d',34,4,2)
        olho.l('#ffe4a5',2.3,'-12 35 -10 41')
        olho.l('#ffe4a5',2,'-4 37 -3 43')
        # Brilho que atravessa a íris e a esclera.
        img.alpha_composite(iris)
        img.putalpha(mascara)
        p.p('#512a3c','51 133 Q78 175 147 164 Q83 184 51 133')
        p.p('#50243b','162 159 Q185 153 201 130 Q193 152 162 159')
        p.l('#a36166',1.8,'72 170 Q97 181 122 176')
        p.p('#733c49','64 86 Q100 40 165 65 Q118 23 64 86')
        p.l('#9e5d62',2.4,'57 62 Q108 18 169 58')
        p.l('#ad666a',1.9,'66 57 Q58 61 51 70')
        p.p('#271d33','200 121 C188 75 129 51 89 71 C58 82 52 106 53 132 L42 115 Q19 93 14 70 Q31 83 40 78 Q23 66 23 50 Q43 69 58 62 C100 27 170 43 194 94')
        p.p('#472238','37 96 C70 46 112 39 163 64 Q80 42 52 105')
        p.p('#251c32','41 96 Q24 99 13 91 Q26 112 51 113')
        p.p('#251c32','62 74 Q45 46 51 35 Q52 48 78 57')
        p.p('#251c32','55 139 38 146 58 146')
        p.p('#251c32','68 151 57 162 76 156')
        p.l('#ffe6cc',2,'64 72 80 63')
    else:
        base.grupo(120,0,sx=dir).grupo(-120,0).p('#351f33',
            '203 132 Q135 92 70 126 Q42 145 21 117 L46 120 Q26 108 20 97 Q45 112 62 105 Q140 72 203 132'
            if expressao=='alegre' else
            '204 128 Q128 159 61 128 Q33 129 24 114 L47 118 23 97 Q42 110 67 112 Q122 141 204 128')
    return img


def _sobrancelha(a,x,y,dir,expressao):
    arcos={
        'neutra':'-80 -8 Q-26 -39 71 -1 Q51 2 35 -2 Q-21 -23 -80 -8',
        'alegre':'-78 -6 Q-22 -54 54 -24 L68 -12 Q-21 -37 -78 -6',
        'triste':'-78 15 Q-29 -6 53 -31 L70 -23 Q32 -4 -12 -1',
        'surpresa':'-73 -22 Q-29 -65 50 -36 L68 -23 Q-17 -48 -73 -22',
        'determinada':'-78 -23 Q-49 -24 12 2 Q48 16 74 15 L63 27 Q39 32 8 15 Q-48 -18 -78 -23'}
    b=a.grupo(x,y,sx=dir)
    b.p('#382333',arcos[expressao],_LINHA,1.4)


def _boca(a,k,expressao,t,guinada,voz=None):
    largura={'alegre':61,'surpresa':31,'triste':40,'determinada':47}.get(expressao,47)
    curva={'alegre':18,'triste':-8,'surpresa':0,'determinada':-2}.get(expressao,9)
    if expressao=='surpresa' and not voz:
        k=.24+.76*k
    if voz:
        visema,forma,denticao,energia,emocao,intensidade=voz
        redondo=max(0,min(1,(1-forma)*1.9))
        largura*=forma
        if visema=='pbm':
            curva*=.33
        curva+=intensidade*{'carinho':4,'medo':-6,'raiva':-7}.get(emocao,0)
    else:
        redondo=k*_arco(t,((0,.2),(.16,.94),(.32,.03),(.59,.25),(.71,.87),(.92,.04),(1.29,.2)))
        largura*=1+.11*k-.55*redondo
        denticao=1-.91*redondo
    curva*=1-.9*redondo
    abre=k*({'alegre':68,'surpresa':70,'triste':39}.get(expressao,53))
    abre*=1+.18*redondo
    cantos=-curva
    b=a.grupo(548+14*guinada,648-abre*.065,ang=.043*math.sin(t*4.65)*k,sx=largura/50)
    # Contornos paramétricos com cantos coincidentes. A língua e os
    # dentes ficam recortados pela mesma abertura, inclusive no meio-tom.
    x=np.linspace(-1,1,43)
    labios=cantos*x*x+1.25*np.sin(x*4.15)
    fenda=(1-x*x)**(.83-.25*redondo)
    topo=labios-.24*abre*fenda
    inferior=labios+.72*abre*fenda
    pontos=lambda y:np.stack((50*x,y),axis=1)
    if k<.085:
        b.l(_LINHA,4,pontos(labios))
    else:
        contorno=np.vstack((pontos(topo),pontos(inferior)[::-1]))
        b.p('#692536',contorno)
        if k>.18:
            lingua=inferior-abre*np.maximum(0,.35-.94*x*x)
            b.p('#e8757c',np.vstack((pontos(lingua),pontos(inferior)[::-1])))
        if (voz or expressao!='surpresa') and k>.10 and denticao>.08:
            dentes=topo+fenda*min(14,abre*.61)*denticao
            b.p('#fff8e8',np.vstack((pontos(topo),pontos(dentes)[::-1])))
        b.l(_LINHA,3.2,contorno)
    b.e('#dc8f82',0,abre*.72+16,13,2.7)
    b.e('#fff8e7',-5,abre*.72+12,7,2.5)


def _rosto(a,p,t,expressao,boca,mov,olhos):
    # Orelha, brinco e base do rosto, com sombra sob a franja.
    a.p(_PELE,'309 520 Q259 460 240 518 C229 559 274 631 329 627',_LINHA,4)
    a.p(_SOMBRA,'295 532 Q253 478 256 535 Q266 577 294 586 Q269 551 295 532')
    a.l(_LINHA,3,'252 528 Q265 501 290 537 L277 557 292 572')
    a.e(_OURO,282,596,11,borda=_LINHA)
    a.e(_CLARO,279,592,4)
    fio=a.grupo(ang=.25*math.sin(4.6*t+p)+mov['inercia']*.51,centro=(282,596))
    fio.l(_LINHA,5,'282 601 282 636')
    fio.l(_OURO,2,'282 601 282 636')
    _estrela(fio,282,650,21)
    a.p(_SOMBRA,'731 525 C768 486 822 482 809 551 Q794 612 728 628',_LINHA,4)
    a.p(_PELE,'309 492 C280 301 370 167 549 171 C743 170 808 299 773 493 L760 569 Q750 640 677 700 C635 735 576 770 550 774 C521 777 457 744 409 708 Q332 650 325 596',_LINHA,5)
    a.p(_SOMBRA,'307 490 Q272 170 546 174 Q822 173 768 507 L759 561 Q744 535 727 461 L732 385 683 413 Q672 387 636 363 Q596 433 543 454 L569 391 Q516 421 479 423 Q511 379 511 340 Q457 403 401 442 L407 399 Q378 454 334 492 L357 592 Q345 569 337 533 341 623 323 586')
    a.p(_SOMBRA,'764 499 Q728 584 716 609 L724 603 Q700 692 553 761 Q523 767 482 752 Q521 776 550 771 Q582 764 624 737 L687 688 Q753 633 758 560')
    a.p('#ffedd4','357 569 Q368 651 445 708 Q361 638 357 569')
    # Blush suave e hachuras de cel.
    for x,largura in [(397,52),(694,46)]:
        for j in range(13):
            cor=_mix(_PELE,'#fa998a',j*.027)
            a.e(cor,x,567,largura-j*2.8,21-j*1.1)
        for j in range(4):
            xx=x-19+11*j
            a.l('#dd8c7e',1.7,[(xx-2,573),(xx+6,562)])
    giro=mov['guinada']
    nod=mov['acento']
    face=a.grupo(17*giro,7*nod,ang=.014*giro,centro=(542,509))
    voz=mov.get('voz')
    energia,emocao,peso=voz[3:] if voz else (0.,'natural',0.)
    arco=9*nod-10*boca+4*math.sin(t*4.3+p)-energia*6
    arco+=peso*{'surpresa':-18,'medo':-12,'raiva':11,'carinho':-3}.get(emocao,0)
    _sobrancelha(face,429,397+arco+5*giro,1,expressao)
    _sobrancelha(face,652,393+arco-5*giro,-1,expressao)
    ciclo=(t+p*.48)%4.1
    aberto=_suave(abs(ciclo-2.77)/(.104 if ciclo<2.77 else .146))
    aberto*=1-.17*max(0,nod)+.058*math.sin(3.35*t+p)
    aberto*=1+peso*{'medo':.105,'raiva':-.17,'carinho':-.115,'tristeza':-.12}.get(emocao,0)
    if expressao=='alegre':
        aberto*=1-.97*_pulso(t%4.1,1.62,.108)
    mirar=mov['olhos']
    vertical=8*nod+3*math.sin(3.21*t+p)+peso*{'tristeza':7,'medo':-5,'firmeza':-3}.get(emocao,0)
    for dir,x,y in ((1,424,489),(-1,649,485)):
        olho=face.grupo(sx=1+dir*giro*.078,centro=(x,y))
        olho.colar(_olho(olhos,dir,expressao,aberto,mirar,vertical),x,y)
    a=face
    # Pequenas sardas sobre o nariz.
    for x,y in [(444,557),(455,563),(466,558),(480,565),(611,557),(628,559),(637,552),(659,563)]:
        a.e('#c78570',x,y,1.8)
    nariz=a.grupo(15*giro,0)
    nariz.p('#e29681','552 534 566 566 550 575 555 564')
    nariz.l('#a75e58',2.7,'556 553 565 566 556 572')
    nariz.p('#fff8e5','542 531 545 570 537 560')
    nariz.e('#ae615b',543,584,3,1.6)
    _boca(a,boca,expressao,t,giro,voz)


def _cabelo(a,cor,t,p,frente,mov):
    sombra=_mix(cor,'#0f1330',.48)
    fundo=_mix(cor,'#0c112b',.73)
    luz=_mix(cor,'#6fdfd8',.47)
    brilho=_mix(cor,'#b2fff0',.65)
    tinta=_mix(cor,'#0a0b22',.87)
    def vento(pts):
        x,y=pts.T
        peso=np.clip((y-348)/425,0,1)**1.9
        dx=peso*(35*np.sin(3.6*t+p+y*.011)+16*np.sin(5*t-x*.016)+61*mov['inercia'])
        dy=peso*(23*np.sin(3.6*t+.023*x+p)-18*mov['acento'])
        if frente:
            franja=np.clip((y-196)/246,0,1)*np.maximum(0,1-abs(x-530)/272)
            dx+=franja*(23*np.sin(3.8*t+.014*x+p)+37*mov['inercia']+12*mov['guinada'])
            dy+=franja*(13*np.sin(4*t+.011*x+p)+9*mov['acento'])
        return np.stack((x+dx,y+dy),axis=1)
    b=a.grupo(vento=vento)
    if not frente:
        # Silhueta da nuca curta e mechas que levantam com o vento.
        b.p(fundo,'203 429 C172 287 305 116 472 128 Q661 41 795 237 Q893 354 856 520 C855 584 886 634 936 651 Q908 664 873 648 Q898 702 942 704 Q902 727 846 710 L878 751 Q805 748 779 700 Q792 753 849 790 Q758 788 725 740 L739 803 Q690 788 666 744 Q647 780 655 807 Q617 772 619 720 L445 711 Q428 766 439 809 Q401 796 396 758 L351 811 Q362 780 350 759 Q307 816 234 795 Q285 777 293 726 Q257 782 164 764 L211 724 Q159 735 120 711 Q182 694 190 645 Q138 663 104 623 Q196 639 194 555',tinta,6)
        b.p(cor,'198 495 C207 569 207 649 123 636 Q177 655 198 617 Q197 673 147 704 Q207 680 221 655 Q226 702 195 744 Q258 718 254 621')
        b.p(sombra,'328 632 Q334 730 262 781 Q343 749 347 697 L334 765 402 701')
        b.p(sombra,'788 585 Q792 674 840 717 L824 682 Q874 707 916 702 Q848 668 844 597')
        b.p(luz,'843 524 Q859 642 926 653 Q865 663 842 588')
        b.l(cor,3,'882 587 Q913 663 965 628')
        b.l(cor,3,'173 614 Q128 644 94 602')
        b.l(tinta,3,'191 725 Q214 763 164 794')
        return
    # Mechas soltas no topo da cabeça.
    topo=a.grupo(ang=.098*math.sin(t*3.7+p)+.106*mov['inercia'],centro=(491,168))
    topo.p(cor,'500 172 C459 128 390 34 307 99 C348 38 450 25 504 146 Q492 57 582 31 Q500 75 523 168',tinta,4)
    topo.p(luz,'323 87 Q397 13 479 124 Q389 46 323 87')
    topo.l(tinta,2.7,'473 127 Q430 58 384 40')
    topo.l(luz,3,'498 117 Q502 76 539 55')
    # Bob assimétrico, com franja em camadas e orelha à mostra.
    b.p(cor,'223 530 Q186 483 174 398 Q158 433 130 438 Q178 385 183 331 Q163 351 141 355 Q196 290 234 227 Q306 114 434 122 Q521 88 623 132 Q690 134 760 205 Q789 242 846 235 Q827 259 794 256 Q875 318 877 410 Q895 479 922 488 Q883 489 867 470 C887 524 822 644 888 711 Q815 701 800 635 Q787 685 819 756 C751 720 716 625 737 537 Q742 493 725 437 L696 361 Q678 342 641 316 Q624 371 576 408 Q593 381 592 338 Q554 402 481 432 Q531 372 521 303 C501 359 422 422 379 421 Q431 386 435 337 Q385 408 330 434 Q319 525 360 596 Q328 579 307 536 Q306 585 330 628 Q279 586 277 514 C252 494 224 530 253 587 Q231 637 168 667 Q218 614 223 530',tinta,5.8)
    # Faces laterais e sombras de recorte.
    b.p(sombra,'198 368 Q185 432 219 492 Q218 430 261 387 L217 493 Q266 475 281 491 Q281 556 312 596 L301 509 Q333 566 350 583 Q316 523 328 430 L397 364 Q326 406 282 417 Q253 448 245 459 L253 420 Q226 445 212 474')
    b.p(fundo,'252 585 Q225 646 178 662 Q209 631 232 569')
    b.p(fundo,'219 502 Q243 468 276 498 L298 573 Q276 546 277 513 Q258 495 233 517')
    b.p(sombra,'315 423 Q395 367 450 304 Q423 401 389 417 Q425 380 435 337 L333 435')
    b.p(sombra,'435 373 Q505 326 526 253 Q535 339 484 426 Q526 372 520 304 C495 356 462 375 435 373')
    b.p(sombra,'518 396 Q592 328 591 235 Q624 296 584 396 L592 338 Q565 379 518 396')
    b.p(sombra,'614 264 Q664 332 719 339 L689 317 Q728 335 756 387 L776 427 Q777 380 746 336 Q828 408 796 598 Q785 511 758 491 C766 621 772 670 811 743 Q719 665 741 527 Q734 425 701 369 L666 339 641 316 623 363 Q633 303 614 264')
    b.p(fundo,'732 470 Q772 504 751 610 L794 719 Q731 653 740 546')
    b.p(sombra,'821 319 Q855 468 812 536 Q839 518 846 491 Q812 649 875 702 Q810 684 799 619 L801 498 Q844 410 821 319')
    b.p(fundo,'845 497 Q811 645 866 692 Q825 670 819 637 L809 576')
    # Grandes lápis de luz no alto e brilhos quebrados nas mechas.
    b.p(_mix(cor,luz,.38),'225 316 C262 198 371 122 467 127 Q381 138 328 228 Q395 160 511 134 Q407 176 360 240 Q470 143 544 156 L516 184 Q603 136 655 186 Q730 174 783 249 Q716 228 663 206 L719 243 Q627 208 564 229 L539 246 Q489 226 422 250 L443 220 Q360 263 299 311 L314 280')
    b.p(luz,'257 308 Q309 241 393 219 L353 260 385 249 315 308 322 285 280 322 286 303')
    b.p(luz,'347 301 Q409 229 482 219 L469 241 506 217 Q470 270 429 288 L443 259 383 299 397 277')
    b.p(luz,'488 271 Q522 229 535 208 L537 232 564 213 552 254 535 247 519 272 520 249')
    b.p(luz,'593 203 Q682 200 748 275 L706 250 720 275 674 245 688 269 630 236 617 244')
    b.p(luz,'779 296 Q834 357 821 429 L803 372 802 400 775 338 793 354')
    b.p(luz,'181 395 Q193 298 263 238 Q241 277 232 324 L224 317')
    b.p(brilho,'232 257 Q318 131 449 125 Q298 153 232 257')
    b.p(brilho,'277 288 334 251 310 274')
    b.p(brilho,'384 270 430 242 419 257')
    b.p(brilho,'463 241 490 223 474 244')
    b.p(brilho,'543 239 554 207 556 227')
    b.p(brilho,'676 236 706 248 717 259')
    b.p(brilho,'295 464 Q274 517 318 606 Q284 500 295 464')
    b.p(luz,'762 508 Q750 620 781 666 Q763 614 774 553')
    b.p(luz,'839 450 Q861 543 826 563 Q839 537 839 450')
    for caminho in [
        '276 427 Q319 355 394 286 Q337 361 276 427',
        '240 396 Q260 288 347 199 Q265 300 240 396',
        '365 331 Q466 259 505 156 Q479 246 365 331',
        '454 384 Q483 341 496 287 Q485 348 454 384',
        '544 339 Q579 250 560 182 Q593 245 544 339',
        '746 351 Q690 295 644 220 Q708 304 746 351',
        '787 559 Q800 427 737 321 Q812 409 787 559',
        '843 467 Q875 381 800 297 Q879 371 843 467',
        '378 179 Q450 128 505 131 Q437 140 378 179']:
        b.p(sombra,caminho)
    b.l(tinta,2,'482 414 Q564 364 570 237')
    b.l(tinta,2,'339 439 Q375 415 398 372')
    b.l(tinta,2.7,'691 367 Q685 327 639 286')
    b.l(tinta,2.8,'777 420 Q791 576 832 608')
    b.l(tinta,2.4,'184 370 Q150 472 176 514')
    b.l(tinta,2.3,'778 257 Q926 352 884 502')
    b.l(luz,3,'322 205 Q377 156 433 142')
    b.l(luz,3,'594 135 Q694 145 760 213')
    b.l(luz,3,'209 481 Q183 421 200 382')
    # Fivelas de latão e constelação pessoal.
    b.l(tinta,13,'221 384 325 338')
    b.l(_OURO,8,'221 384 325 338')
    b.l(_CLARO,2.8,'220 381 323 336')
    b.l(tinta,11,'230 407 313 372')
    b.l(_OURO,7,'230 407 313 372')
    b.l(_CLARO,2,'231 405 309 373')
    _estrela(b,280,359,39,.2)
    _estrela(b,232,397,22,-.16)
    b.e('#fff6b0',330,334,6,borda=_COBRE)
    b.e('#fff7df',279,359,5)


def _aceno(a):
    # Palma aberta, falanges que divergem a partir das articulações.
    a.p(_PELE,'101 1000 Q113 945 91 925 Q54 890 55 819 L25 731 Q20 706 34 701 Q49 696 60 718 L91 783 63 675 C56 643 86 636 96 662 L128 766 120 642 C118 612 150 605 156 636 L169 767 192 656 Q197 632 214 638 Q231 644 225 670 L207 789 Q203 821 216 822 C234 818 247 764 279 762 Q302 762 293 785 L262 834 Q240 907 215 926 Q205 942 214 995',_LINHA,4.5)
    a.p(_SOMBRA,'45 706 Q51 732 83 789 L51 757 30 719 Q32 708 45 706')
    a.p(_SOMBRA,'86 656 Q83 697 120 759 L104 745 71 661 Q75 652 86 656')
    a.p(_SOMBRA,'147 624 154 637 167 765 153 756 137 676')
    a.p(_SOMBRA,'215 641 Q229 657 213 706 L205 795 Q202 838 223 821 Q191 826 183 840 L173 868 175 831 193 802')
    a.p(_SOMBRA,'292 776 Q236 839 213 888 Q187 921 154 925 L117 893 132 923 105 935 105 963 207 975 Q201 940 219 916 Q248 880 259 835')
    a.p(_SOL,'63 820 Q105 770 155 778 Q105 790 82 844')
    a.p(_SOL,'219 846 253 788 277 770')
    a.l('#c57a72',2.4,'81 809 Q139 780 175 794')
    a.l('#bd7369',2.4,'107 834 Q141 806 176 813')
    a.l('#cb8279',2.3,'199 821 Q154 841 163 889')
    for linea in ['47 748 60 742','79 693 94 690','92 730 109 726','129 660 145 657',
                  '134 704 152 701','199 683 216 686','189 730 208 732','248 798 262 809']:
        a.l('#d99284',2.3,linea)
    for x,y in [(37,715),(77,664),(134,634),(205,654)]:
        a.e(_SOL,x,y,5,8)


def _apontar(a):
    a.p(_PELE,'106 987 Q118 939 96 920 Q56 877 64 825 L70 797 Q76 773 97 776 Q101 743 131 746 Q139 719 173 728 L126 596 Q115 564 138 558 Q155 553 165 578 L224 735 Q239 766 238 791 Q259 816 244 871 L216 920 Q204 948 215 992',_LINHA,4.5)
    a.p(_SOMBRA,'156 572 216 726 229 781 213 784 175 683 177 710 155 627')
    a.p(_SOMBRA,'74 844 Q84 887 132 884 L175 900 Q222 899 244 840 Q234 894 210 922 L209 981 121 968 203 945 126 931')
    a.p(_SOL,'134 567 Q124 586 157 643 L146 594 Q145 566 134 567')
    a.l('#ca7f74',2,'143 622 166 615')
    a.l('#ce8a7b',2,'163 681 192 670')
    a.p(_PELE,'125 788 Q113 745 145 727 Q179 711 190 751 L198 793 Q197 836 173 839 Q158 839 148 823',_LINHA,3.6)
    a.p(_SOMBRA,'144 732 Q150 718 173 732 Q192 755 188 780 L174 777 163 741')
    a.p(_PELE,'97 811 Q89 747 119 740 Q145 731 151 767 L156 811 Q156 856 137 853 Q117 860 113 843',_LINHA,3.6)
    a.p(_SOMBRA,'132 746 Q149 749 150 787 L154 818 Q153 854 134 849 Q145 835 137 819 L140 784')
    a.p(_PELE,'67 837 Q60 781 87 770 Q110 767 116 798 L125 830 Q126 855 107 861 Q80 868 67 837',_LINHA,3.6)
    a.p(_SOMBRA,'103 779 Q123 824 113 847 L85 848 Q112 865 120 840')
    a.p(_PELE,'171 864 Q171 839 206 821 Q197 802 172 817 C130 834 120 801 139 788 Q173 763 208 766 Q240 767 247 813 L246 842',_LINHA,3.8)
    a.p(_SOMBRA,'137 804 Q158 812 181 799 L203 794 221 823 Q190 840 184 861 L239 845 Q241 894 200 915 L176 854 Q189 827 200 823 L185 812 Q145 833 137 804')
    a.p(_PELE,'174 861 Q183 834 210 823 L247 811 Q249 884 205 896')
    a.l('#cb7d72',2,'173 863 Q177 840 203 827')
    a.l('#d58b7a',2.4,'142 790 Q164 781 168 800 Q158 813 140 810')
    a.l('#d58b7a',2.4,'82 809 104 806')
    a.l('#d58b7a',2.4,'112 786 135 785')
    a.l('#d58b7a',2.4,'142 759 163 758')


def _manga(a,cor):
    s=_mix(cor,'#663c56',.42)
    m=_mix(cor,'#393655',.61)
    l=_mix(cor,'#ffffff',.69)
    a.p(cor,'75 1019 L230 1020 Q246 1118 268 1159 L256 1198 Q289 1268 255 1369 Q215 1451 132 1430 C58 1412 5 1329 23 1220 L44 1139 Q49 1068 75 1019',_TINTA,5)
    a.p(s,'213 1035 236 1057 263 1150 235 1124 254 1192 Q283 1266 251 1365 Q188 1484 73 1384 Q197 1397 221 1298 L179 1327 229 1266 Q178 1263 134 1217 L222 1235 221 1190 194 1131 216 1144')
    a.p(l,'82 1031 72 1123 40 1206 30 1271 103 1149 88 1194 140 1135 134 1042')
    a.p(m,'251 1196 Q183 1185 111 1116 Q168 1149 206 1145')
    a.p(s,'43 1144 Q88 1068 91 1040 L189 1049 210 1092 93 1082')
    a.l(_TINTA,2.7,'234 1139 Q218 1116 175 1099')
    a.l(m,2.5,'246 1198 Q180 1192 137 1163')
    a.l(m,3,'43 1218 Q49 1191 74 1167')
    a.p('#263748','69 959 Q123 939 229 955 L246 1042 Q138 1079 50 1036',_TINTA,5)
    a.p('#42546a','85 960 163 953 165 1056 74 1044')
    a.l(_OURO,4,'68 978 Q134 961 232 970')
    a.l(_OURO,6,'61 1021 Q162 1050 241 1023')
    a.p('#a6573a','152 960 207 955 213 1041 160 1049',_TINTA,3)
    a.e(_OURO,184,1001,16,borda=_TINTA,largura=2.6)
    a.e(_CLARO,180,994,5)


def _peito(a,cor):
    s=_mix(cor,'#5e3950',.41)
    a.p(_PELE,'293 1182 Q331 1136 335 1101 C336 1076 315 1025 329 1008 Q342 991 359 1014 Q377 1046 377 1066 L426 966 C440 936 464 950 454 977 L426 1057 488 961 Q506 933 523 951 Q530 960 521 978 L463 1070 534 992 C556 965 582 990 565 1012 L495 1098 556 1057 C581 1040 593 1068 576 1085 L489 1164 Q436 1219 391 1242',_LINHA,4.4)
    a.p(_SOMBRA,'306 1173 Q351 1134 362 1082 L356 1131 Q396 1142 438 1097 L371 1169 Q434 1196 571 1085 L495 1152 394 1242')
    a.p(_SOMBRA,'451 961 Q444 1000 405 1107 L434 1061 424 1058')
    a.p(_SOMBRA,'523 961 Q503 1001 443 1101 L481 1048 468 1067')
    a.p(_SOMBRA,'561 1011 483 1104 536 1073 500 1093')
    a.l('#be786b',2.5,'379 1068 Q374 1081 378 1093')
    a.l('#db9587',2.5,'399 1030 413 1038')
    a.l('#db9587',2.5,'461 1011 477 1021')
    a.l('#db9587',2.5,'514 1025 527 1037')
    a.l('#db9587',2.5,'533 1088 541 1099')
    for x,y,ang in [(439,970,.43),(508,961,.55),(551,999,.71),(571,1069,.93)]:
        b=a.grupo(x,y,ang)
        b.e('#ffcdb8',0,0,7,13,borda='#da8d7d',largura=1.5)
        b.e(_SOL,-2,-3,2.5,5)
    a.p(cor,'61 1540 Q35 1507 41 1453 Q35 1352 121 1278 Q200 1214 263 1143 L410 1254 Q360 1350 292 1456 Q183 1594 61 1540',_TINTA,5)
    a.p(s,'65 1535 84 1451 265 1308 221 1327 319 1244 387 1278 289 1454 Q191 1582 65 1535')
    a.p(s,'191 1223 222 1178 379 1286 305 1286 241 1232 238 1261')
    a.p('#fffae8','138 1272 205 1219 237 1242 161 1288 183 1288 90 1351')
    a.p('#273649','210 1185 280 1114 Q360 1157 435 1227 L378 1311 Q265 1264 210 1185',_TINTA,5)
    a.p('#475670','231 1197 291 1126 347 1168 281 1245')
    a.l(_OURO,4,'265 1128 Q345 1168 420 1242')
    a.l(_OURO,6,'227 1175 Q287 1250 386 1292')
    a.p('#a35640','285 1240 352 1160 389 1192 327 1270',_TINTA,3)
    a.e(_OURO,340,1215,16,borda=_TINTA,largura=2.5)
    a.e(_CLARO,335,1209,6)


def _gesto(a,mov,cor,t,p):
    pose=mov['pose']
    idade=mov['idade']
    alto=mov['gesto']
    if alto<=0 or pose=='repouso':
        return
    resp=mov['respiracao']
    impulso=_pulso(idade,.43,.145)-.6*_pulso(idade,.64,.12)
    if pose=='peito':
        pressao=.61*_arco(idade,_NOD)+.35*math.sin(t*4.3+p)+.65*impulso
        def apoio(pts):
            x,y=pts.T
            ponta=np.clip((1220-y)/235,0,1)**1.85
            return np.stack((x+ponta*((x-435)*.114*pressao+13*resp),
                             y+ponta*(17*pressao+6*np.sin(t*4+x*.026))),axis=1)
        # O braço cruza o corpo, amortece ao tocar o peito e acompanha o fôlego.
        base=a.grupo(23*alto,167*(1-alto)-16*resp,
                     1.22*(1-alto)+.124*pressao-.16,centro=(124,1405),vento=apoio)
        _peito(base,cor)
        return
    aceno=pose=='acenar'
    b=a if aceno else a.grupo(1080,0,sx=-1)
    v=idade+.045*math.sin(p)
    if aceno:
        balanco=math.sin(6.89*v-.13)
        gesto=.105+.137*balanco
        punho=.133+.351*math.sin(6.89*v-.71)
        altura=-28*math.cos(6.89*v)-33*impulso
    else:
        # Recolher, estender o indicador e devolver o peso ao ombro.
        apontar=_arco(v,((0,.45),(.29,.1),(.51,1.),(.68,.76),(1.04,.73),
                         (1.28,.28),(1.55,.98),(1.77,.78),(2.34,.43),(2.69,.45)))
        gesto=.326-.313*apontar
        punho=.53-.6*apontar
        altura=109-173*apontar
    # Cotovelo e pulso têm eixos independentes. A palma descreve um arco
    # em torno do cotovelo, nunca se desloca solta em relação ao punho.
    rot=1.54*(1-alto)+alto*gesto
    ang=1.92*(1-alto)+alto*punho
    levantar=(1-alto)*250+alto*altura
    braco=b.grupo(37+9*math.sin(3.6*t+p),levantar,rot,centro=(147,1384))
    def dedos(pts):
        x,y=pts.T
        k=np.clip((824-y)/212,0,1)**1.8
        if aceno:
            fechar=.55*(1-alto)+.25+.21*math.cos(v*6.89+.4)
            dx=k*((148-x)*fechar*.31+16*np.sin(v*6.89+x*.011))
            dy=k*(48*fechar+8*np.sin(v*6.89+x*.026))
        else:
            curvar=(1-alto)*.84+.62*(1-apontar)
            dx=k*43*curvar
            dy=k*98*curvar
        return np.stack((x+dx,y+dy),axis=1)
    mao=braco.grupo(ang=ang-rot,centro=(160,975),vento=dedos)
    if aceno:
        _aceno(mao)
    else:
        _apontar(mao)
    _manga(braco,cor)


def desenhar(tela:Image.Image,config:dict,t:float,boca:float)->None:
    """Compõe Hana na tela RGBA, com atuação determinística por segundo."""
    cores={k:_cor(config,k) for k in _PADRAO}
    expressao=config.get('expressao','neutra')
    if expressao not in ('neutra','alegre','surpresa','determinada','triste'):
        expressao='neutra'
    olhar=max(-1.,min(1.,float(config.get('olhar',0))))
    fase=(int(config.get('semente',42))%389)/389*math.pi
    boca=max(0.,min(1.,float(boca)))
    mov=_atuar(config,t,boca,fase,olhar,expressao)
    if config.get('_articulacao'):
        mov['voz']=config['_articulacao']
        energia,emocao,peso=mov['voz'][3:]
        mov['rot']+=peso*{'tristeza':-.038,'carinho':.048,'surpresa':.024,'raiva':-.019}.get(emocao,0)
        mov['dy']+=peso*{'tristeza':13,'medo':-5,'surpresa':-8,'raiva':6}.get(emocao,0)+energia*6
        mov['ombros']+=.012*energia
    tecido=np.zeros((1440*_SS,1080*_SS,4),dtype=np.uint8)
    a=_Arte(tecido)
    corpo=a.grupo(mov['quadril'],12,ang=mov['ombros'],centro=(541,1440),
                  sx=.963+.012*mov['respiracao'],sy=mov['inspirar'])
    cabeca=a.grupo(mov['dx'],mov['dy'],ang=mov['rot'],centro=(540,725),
                   sx=mov['escala'],sy=mov['escala'])
    def maxilar(pts):
        x,y=pts.T
        k=np.clip((y-582)/190,0,1)**1.57
        return np.stack((x+k*14*mov['guinada'],y+k*13*boca),axis=1)
    def pano(pts):
        x,y=pts.T
        folga=np.clip((y-824)/365,0,1)
        return np.stack((x+folga*(26*mov['inercia']+11*np.sin(3.4*t+y*.013)),
                         y+folga*(18*mov['respiracao']+11*np.sin(4*t+x*.015))),axis=1)
    _cauda(corpo,cores['lenco'],t+fase,mov)
    _cabelo(cabeca,cores['cabelo'],t,fase,False,mov)
    _corpo(corpo,cores['roupa'],mov['pose'],mov['gesto'])
    _lenco(corpo.grupo(vento=pano),cores['lenco'])
    _rosto(cabeca.grupo(vento=maxilar),fase,t,expressao,boca,mov,cores['olhos'])
    _cabelo(cabeca,cores['cabelo'],t,fase,True,mov)
    _gesto(corpo,mov,cores['roupa'],t,fase)
    amostra=cv.resize(tecido,tela.size,interpolation=cv.INTER_AREA)
    tela.alpha_composite(Image.frombytes('RGBa',tela.size,amostra.tobytes()).convert('RGBA'))
