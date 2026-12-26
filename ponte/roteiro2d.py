"""Contrato público de planos de animação. Todos os tempos são locais, em segundos."""
from typing import Literal,Annotated
from pydantic import BaseModel,ConfigDict,Field,model_validator

class Base(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False,str_strip_whitespace=True)

U=Annotated[float,Field(ge=0,le=1)]
Coord=Annotated[float,Field(ge=-2,le=3)]
Tempo=Annotated[float,Field(ge=0,le=180)]
Nome=Annotated[str,Field(min_length=1,max_length=100)]
Imagem=Annotated[str,Field(min_length=1,max_length=220)]
Ponto=tuple[Coord,Coord]
UV=tuple[U,U]
Par=Annotated[int,Field(ge=1,le=16)]
Tipo=Literal['anime','supernova','buraco_negro','estrela','orbita','voo_luz']
Tecnica=Literal['particulas','choque','deslocamento','raio','fogo','agua','ilusao','corvos','rastro','poeira','olho','sinal','penas','folhas','riscos','arco_eletrico','brilho','fagulhas']

class Pose(Base):
    segundo:Tempo
    centro:Ponto=Field(default=(.5,.5),description='Posição em frações da tela, origem superior esquerda.')
    altura:float=Field(default=.65,ge=.005,le=5,description='Altura da célula em frações da tela.')
    giro:float=Field(default=0,ge=-1080,le=1080)
    celula:int=Field(default=1,ge=1,le=256,description='Grade em ordem de leitura, começa em 1.')
    pontos:list[UV]=Field(default_factory=list,max_length=80,description='Mesmos marcos em cada pose. UV dentro da célula. Morph por deformação de malha.')
    arco:Ponto=Field(default=(0,0),description='Desvio no meio do trajeto até a próxima pose, em frações de tela.')
    curva:Literal['linear','suave','antecipar','frear','segurar']='suave'
    opacidade:U=1
    sombra:U=Field(default=0,description='Densidade da sombra de contato sob o centro da pose.')
    chao:Coord=Field(default=.94,description='Linha do piso em fração da altura da tela, antes da câmera.')
    acao:str=Field(default='',max_length=60)

class Camada(Base):
    nome:Nome
    imagem:Imagem
    grade:tuple[Par,Par]=(1,1)
    poses:list[Pose]=Field(min_length=1,max_length=600)
    fim:Tempo|None=None
    papel:Literal['ator','roupa','cabelo','objeto','ambiente','efeito','plano']='ator'
    espelhar:bool=False
    vento:U=0
    atraso:float=Field(default=0,ge=0,le=.5)
    sha256:str|None=Field(default=None,pattern='^[0-9a-f]{64}$')

    @model_validator(mode='after')
    def ordem(self):
        if self.papel=='plano' and (self.fim or self.atraso or self.vento or self.poses[0].segundo!=0 or
                any(p.giro or p.sombra or p.pontos or p.opacidade!=1 or p.altura!=1 or p.centro!=(.5,.5) or p.arco!=(0,0) for p in self.poses)):
            raise ValueError('PLANO_INTEGRAL: altura=1, centro fixo, opaco desde zero. Use camera para reenquadrar.')
        cols,rows=self.grade
        if any(p.celula>cols*rows for p in self.poses):raise ValueError('PLANO_GRADE: célula ausente.')
        if any(a.segundo>=b.segundo for a,b in zip(self.poses,self.poses[1:])):
            raise ValueError('PLANO_TEMPO: ordene as poses com tempos distintos.')
        if self.fim is not None and self.fim<=self.poses[-1].segundo+self.atraso:
            raise ValueError('PLANO_TEMPO: fim anterior à pose.')
        if len({len(p.pontos) for p in self.poses})!=1:
            raise ValueError('PLANO_MALHA: repita os mesmos marcos na mesma ordem.')
        for p in self.poses:
            if len(set(p.pontos))!=len(p.pontos):raise ValueError('PLANO_MALHA: marcos coincidentes.')
        return self

class Efeito(Base):
    tipo:Tecnica
    inicio:Tempo
    fim:Tempo
    origem:Ponto=(.5,.5)
    destino:Ponto|None=None
    seguir:Nome|None=Field(default=None,description='Nome da camada. A origem passa a ser UV da célula.')
    cor:str|None=Field(default=None,pattern='^#[a-fA-F0-9]{6}$')
    intensidade:float=Field(default=1,gt=0,le=4)
    raio:float=Field(default=.24,gt=0,le=3,description='Raio em frações da altura da tela.')
    quantidade:int=Field(default=90,ge=1,le=5000)
    gravidade:float=Field(default=.2,ge=-4,le=4)

class Nave(Base):
    segundo:Tempo
    centro:Ponto=(.5,.5)
    zoom:float=Field(default=1,ge=1,le=6)
    giro:float=Field(default=0,ge=-90,le=90)
    corte:bool=False

class Plano(Base):
    tipo:Tipo
    duracao:float=Field(gt=.09,le=180)
    fundo:Imagem|None=Field(default=None,description='Obrigatório em anime sem camada de plano completo.')
    textura:Imagem|None=Field(default=None,description='Mapa de superfície equiretangular para orbita ou estrela.')
    camadas:list[Camada]=Field(default_factory=list,max_length=32)
    efeitos:list[Efeito]=Field(default_factory=list,max_length=80)
    camera:list[Nave]=Field(default_factory=list,max_length=100,description='Vazia deixa o enquadramento fixo.')
    tela_dividida:bool=False
    manter_camera:bool=Field(default=False,description='Continua a última chave do plano anterior, sem salto.')
    exigencias:list[Nome]=Field(default_factory=list,max_length=60,description='Recursos obrigatórios. Consulte catalogo_cenas. Erro se um recurso faltar.')
    repetir_acao:bool=False
    semente:int=Field(default=42,ge=0,le=2147483647)
    evento:U=Field(default=.24,description='Fração do tempo no flash da supernova ou envio do sinal.')
    velocidade:float=Field(default=1,ge=.1,le=8)
    som:Imagem|None=None

    @model_validator(mode='after')
    def validar(self):
        base=[i for i,c in enumerate(self.camadas) if c.papel=='plano']
        if base or self.tela_dividida:
            if self.tipo!='anime' or self.fundo or base!=([0,1] if self.tela_dividida else [0]):
                raise ValueError('PLANO_INTEGRAL: use uma primeira camada opaca, duas para tela dividida, sem fundo.')
        elif self.tipo=='anime' and (not self.fundo or not self.camadas):
            raise ValueError('PLANO_ARTE: envie cenário e camadas transparentes. Sem cenário genérico.')
        if self.tipo not in ('orbita','estrela') and self.textura:
            raise ValueError('PLANO_MAPA: textura exige orbita ou estrela.')
        if self.tipo in ('supernova','orbita') and not .08<=self.evento<=.85:
            raise ValueError('PLANO_EVENTO: reserve tempo para preparação e expansão.')
        nomes={c.nome for c in self.camadas}
        if len(nomes)!=len(self.camadas):raise ValueError('PLANO_NOME: nomes de camada devem ser únicos.')
        if any(p.poses[-1].segundo+p.atraso>self.duracao+1e-6 or p.poses[0].segundo+p.atraso>=self.duracao or
               (p.fim is not None and p.fim>self.duracao) for p in self.camadas):
            raise ValueError('PLANO_TEMPO: camada fora do plano.')
        if self.camera and (self.camera[0].segundo!=0 or self.camera[-1].segundo>self.duracao or
                            any(a.segundo>=b.segundo for a,b in zip(self.camera,self.camera[1:]))):
            raise ValueError('PLANO_CAMERA: comece em zero, em ordem, dentro do plano.')
        for e in self.efeitos:
            if not e.inicio<e.fim<=self.duracao:raise ValueError('PLANO_TEMPO: efeito fora do plano.')
            if e.seguir:
                c=next((c for c in self.camadas if c.nome==e.seguir),None)
                if c is None or e.inicio<c.poses[0].segundo+c.atraso or (c.fim and e.fim>c.fim):
                    raise ValueError('PLANO_ANCORA: efeito sem camada ativa.')
            if e.tipo in ('fogo','raio','agua','sinal','rastro') and not e.destino:
                raise ValueError('PLANO_DESTINO: informe a trajetória do efeito.')
        if sum(e.quantidade for e in self.efeitos)>40000:
            raise ValueError('PLANO_PARTICULAS: divida os emissores em planos.')
        return self
