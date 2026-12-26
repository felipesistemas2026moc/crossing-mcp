"""Animação 2D em curvas cúbicas dirigidas pelo cliente. Sem scripts no projeto."""
from bisect import bisect_right
from math import ceil
from typing import Literal

import cv2 as cv
import numpy as np

import filme as f


def _rgb(hexadecimal):
    return tuple(bytes.fromhex(hexadecimal[1:])) if hexadecimal else None


class Tela:
    def __init__(self,tracos,w,h):
        self.w,self.h=w,h
        self.fundo=_rgb(tracos.fundo)
        self.camadas=[]
        # Rasterize in output space, using sub-pixel positions even in draft previews.
        self.escala=np.array([w-1,h-1],dtype=np.float64)*64
        u=np.linspace(0.,1.,max(14,min(64,max(w,h)//44+1)))[1:,None]
        self.bezier=np.hstack(((1-u)**3,3*(1-u)**2*u,3*(1-u)*u*u,u**3))
        for c in tracos.camadas:
            curvas=[]
            for p in c.poses:
                prev=p.caminho[0]
                pontos=[np.array([prev])]
                for seg in p.caminho[1:]:
                    if len(seg)==6:
                        pontos.append(self.bezier@np.array([prev,seg[:2],seg[2:4],seg[4:]]))
                    else:
                        pontos.append(np.array([seg]))
                    prev=seg[-2:]
                curvas.append(np.concatenate(pontos)*self.escala)
            self.camadas.append((c,[p.segundo for p in c.poses],curvas,
                                 _rgb(c.preenchimento),_rgb(c.tinta),
                                 max(1,round(c.espessura*min(w,h)/720))))

    def quadro(self,t):
        img=np.empty((self.h,self.w,3),np.uint8)
        img[:]=self.fundo
        for c,tempos,curvas,cor,tinta,largura in self.camadas:
            if t<tempos[0] or (c.fim is not None and t>=c.fim):
                continue
            i=bisect_right(tempos,t)-1
            pontos=curvas[i]
            modo=c.poses[i].ate_proxima
            if i+1<len(tempos) and modo!='segurar':
                q=(t-tempos[i])/(tempos[i+1]-tempos[i])
                if modo=='suave':
                    q=q*q*(3-2*q)
                pontos=pontos+(curvas[i+1]-pontos)*q
            pontos=np.rint(pontos).astype(np.int32)
            if cor:
                cv.fillPoly(img,[pontos],cor,lineType=cv.LINE_AA,shift=6)
            if tinta:
                cv.polylines(img,[pontos],bool(cor),tinta,largura,cv.LINE_AA,6)
        return img


def animar_tracos(tracos:f.Tracos,nome:str='Traços 2D',duracao:float=2.,
                  resolucao:f.Resolucao='hd',formato:f.Formato='horizontal',
                  fps:Literal[24,25,30,50,60]=24)->dict:
    """Desenhe um plano 2D editável. Forneça caminhos normalizados em camadas, do fundo à frente, com poses em segundos. Use curvas cúbicas e segurar para cortes ou trocas de silhueta. Para mudar a perspectiva, desenhe outra vista. Confira previa antes de exportar."""
    cena=f.Cena(fonte='@tracos',tracos=tracos,duracao=duracao)
    filme=f.Filme(nome=nome,cenas=[cena],fps=fps,resolucao=resolucao,formato=formato,fade=0)
    def aparece(c):
        primeiro=ceil(c.poses[0].segundo*fps)
        return primeiro<round(duracao*fps) and (c.fim is None or primeiro/fps<c.fim)
    if not any(aparece(c) for c in tracos.camadas):
        raise ValueError('Nenhum desenho aparece nos quadros da tomada.')
    resultado=f.salvar(filme)
    resultado.update(metodo='tracos_2d',camadas=len(tracos.camadas),
                     poses=sum(len(c.poses) for c in tracos.camadas))
    return resultado
