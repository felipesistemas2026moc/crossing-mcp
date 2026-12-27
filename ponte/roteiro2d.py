"""Contrato público de planos de animação. Todos os tempos são locais, em segundos."""
from planeta import TrajetoPlaneta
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
Tipo=Literal['anime','supernova','buraco_negro','estrela','orbita','voo_luz','planeta']
Tecnica=Literal['particulas','choque','deslocamento','raio','fogo','agua','ilusao','corvos','rastro','poeira','olho','sinal','penas','folhas','riscos','arco_eletrico','brilho','fagulhas','vortice','chama_negra','cone_fogo','lua_vermelha','luz_indireta',
                'condensacao','nucleo','vento_cortante','projecao','sopro_clone','passo_agua','tracos_rapidos','campo_infinito']

class Pose(Base):
    segundo:Tempo
    centro:Ponto=Field(default=(.5,.5),description='Posição em frações da tela, origem superior esquerda.')
    altura:float=Field(default=.65,ge=.005,le=5,description='Altura da célula em frações da tela.')
    pivo:UV=Field(default=(.5,.5),description='Ponto local do desenho posicionado em centro ou no encaixe do pai.')
    ancoras:dict[Nome,UV]=Field(default_factory=dict,max_length=36,description='Marcos nomeados UV por pose, após a deformação. Ex. mao, olho, pe.')
    giro:float=Field(default=0,ge=-1080,le=1080)
    celula:int=Field(default=1,ge=1,le=256,description='Grade em ordem de leitura, começa em 1.')
    inverter_vista:bool=Field(default=False,description='Corrige uma célula desenhada no sentido contrário ao da sequência.')
    pontos:list[UV]=Field(default_factory=list,max_length=80,description='Mesmos marcos em cada pose. UV dentro da célula. Morph por deformação de malha.')
    arco:Ponto=Field(default=(0,0),description='Desvio no meio do trajeto até a próxima pose, em frações de tela.')
    curva:Literal['linear','suave','antecipar','frear','segurar']='suave'
    opacidade:U=1
    sombra:U=Field(default=0,description='Densidade da sombra de contato sob o centro da pose.')
    chao:Coord=Field(default=.94,description='Linha do piso em fração da altura da tela, antes da câmera.')
    acao:str=Field(default='',max_length=60)

class Instancia(Base):
    deslocamento:Ponto
    escala:float=Field(default=1,ge=.01,le=3)
    defasagem:float=Field(default=0,ge=0,le=30)
    opacidade:U=1

class Camada(Base):
    nome:Nome
    funcao_gesto:str|None=Field(default=None,pattern=r'^(olhos|boca|pupilas|sobrancelhas|(polegar|indicador|medio|anelar|minimo)[1-3])$',
        description='Função reutilizável no ator pai. Ex. olhos, indicador1 na base, indicador2 no meio e indicador3 na ponta.')
    imagem:Imagem
    grade:tuple[Par,Par]=(1,1)
    poses:list[Pose]=Field(min_length=1,max_length=600)
    fim:Tempo|None=None
    papel:Literal['ator','roupa','cabelo','objeto','ambiente','efeito','plano']='ator'
    pai:Nome|None=Field(default=None,description='Nome da camada pai. Herda rotação, espelhamento, escala relativa e opacidade.')
    encaixe:Nome|None=Field(default=None,description='Âncora nomeada do pai. Centro [.5,.5] alinha pivô ao encaixe, outros valores deslocam.')
    instancias:list[Instancia]=Field(default_factory=list,max_length=48,description='Cópias adicionais da faixa independente para clones e figurantes.')
    espelhar:bool=False
    vento:U=0
    atraso:float=Field(default=0,ge=0,le=.5)
    sha256:str|None=Field(default=None,pattern='^[0-9a-f]{64}$')

    @model_validator(mode='after')
    def ordem(self):
        if bool(self.pai)!=bool(self.encaixe):
            raise ValueError('PLANO_HIERARQUIA: informe pai e encaixe juntos.')
        if self.instancias and self.pai:
            raise ValueError('PLANO_INSTANCIA: use uma faixa independente.')
        if any(p.ancoras.keys()!=self.poses[0].ancoras.keys() for p in self.poses):
            raise ValueError('PLANO_ANCORA: mantenha os nomes das âncoras em todas as poses da camada.')
        if self.papel=='plano' and (self.pai or self.instancias or self.fim or self.atraso or self.vento or self.poses[0].segundo!=0 or
                any(p.pivo!=(.5,.5) or p.giro or p.sombra or p.pontos or p.opacidade!=1 or p.altura!=1 or p.centro!=(.5,.5) or p.arco!=(0,0) for p in self.poses)):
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
    fase_campo:Literal['olhar','selo','abertura','reacao','fluxo','imersao']|None=None
    curva_campo:list[UV]|None=Field(default=None,min_length=2,max_length=64)
    inicio:Tempo
    fim:Tempo
    origem:Ponto=(.5,.5)
    destino:Ponto|None=None
    seguir:Nome|None=Field(default=None,description='Nome da camada. A origem passa a ser UV da célula.')
    ancora:Nome|None=Field(default=None,description='Âncora nomeada da camada seguir no lugar da origem UV.')
    seguir_destino:Nome|None=None
    ancora_destino:Nome|None=None

    @model_validator(mode='after')
    def alvos(self):
        if self.tipo=='campo_infinito':
            if not self.fase_campo or not self.curva_campo:
                raise ValueError('CAMPO: indique a fase e as curvas de luz e movimento.')
        elif self.fase_campo or self.curva_campo:
            raise ValueError('CAMPO: parâmetros reservados ao campo infinito.')
        if (self.ancora or self.seguir_destino) and not self.seguir:
            raise ValueError('PLANO_ANCORA: informe a camada de origem em seguir.')
        if bool(self.seguir_destino)!=bool(self.ancora_destino) or (self.seguir_destino and self.destino is not None):
            raise ValueError('PLANO_DESTINO: informe seguir_destino e ancora_destino juntos e omita destino.')
        if self.tipo=='cone_fogo' and not (self.destino or self.seguir_destino):
            raise ValueError('PLANO_DESTINO: o cone precisa de alvo.')
        return self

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
    continuidade:bool=False

class Alvo(Base):
    segundo:Tempo
    centro:Ponto

class Cadeia(Base):
    primeiro:Nome=Field(description='Camada do braço ou coxa, com pivô no ombro ou quadril.')
    segundo:Nome=Field(description='Filha do primeiro com encaixe na junta intermediária e pivô no cotovelo ou joelho.')
    ponta:Nome=Field(description='Âncora do segundo segmento que deve alcançar o alvo.')
    alvos:list[Alvo]=Field(min_length=1,max_length=200,description='Posições em frações da tela, antes da câmera.')
    dobra:Literal[-1,1]=1
    tolerancia:U=Field(default=.01,description='Erro de alcance admissível em fração da altura do quadro.')

class Contato(Base):
    camada:Nome
    ancora:Nome
    inicio:Tempo
    fim:Tempo|None=Field(default=None,description='Fim exclusivo. Omitir para impacto em um só quadro.')
    alvo:Ponto|None=None
    outra:Nome|None=None
    oposta:Nome|None=None
    tolerancia:U=Field(default=.01,description='Erro tolerado em fração da altura. Sem alvo, mede a deriva desde o primeiro quadro.')
    exigir:bool=True

class ChoqueAmbiente(Base):
    segundo:Tempo
    ponto:UV
    intensidade:float=Field(default=.8,gt=0,le=2)
    tipo:Literal['agua','poeira','luz']='agua'

class VidaAnime(Base):
    """Movimentos do espaço cênico em coordenadas normalizadas, antes da câmera."""
    terreno:Literal['livre','terra','agua','cachoeira']=Field(default='livre',
        description='Livre mantém o corte central. Outros modos preservam a base da paisagem e projetam os pés no solo ou na água.')
    profundidade:U=Field(default=0,description='Compensação horizontal do fundo distante em tomadas sem o piso visível.')
    chuva:U=0
    vento:float=Field(default=0,ge=-1,le=1)
    folhas:U=0
    reflexo:U=0
    linha_agua:U=.77
    vegetacao_ate:U=0
    luz:U=0
    fase:float=Field(default=0,ge=0,le=3600,description='Tempo decorrido no mesmo cenário antes deste plano.')
    impactos:list[ChoqueAmbiente]=Field(default_factory=list,max_length=32)
    @model_validator(mode='after')
    def validar(self):
        if self.reflexo and self.linha_agua>=1:
            raise ValueError('AMBIENTE_AGUA: escolha uma linha de água visível.')
        if not (self.chuva or self.folhas or self.reflexo or self.luz or self.impactos or self.vento*self.vegetacao_ate or self.terreno!='livre'):
            raise ValueError('AMBIENTE_VAZIO: indique uma reação ou uma região a animar.')
        return self

class DirecaoTecnica(Base):
    """Um efeito dirigido por uma junta, com tempos em frações da duração do plano."""
    ator:Nome
    ancora:Nome='mao'
    emissor:Nome|None=None
    ponta_de:Literal['polegar','indicador','medio','anelar','minimo']|None=Field(default=None,
        description='Use a última falange deste dedo como emissor e declare a ancora correspondente.')
    estilo:Literal['expansao','descarga','vortice']='expansao'
    ativacao:float=Field(default=.38,ge=.18,le=.68)
    intensidade:float=Field(default=1,gt=0,le=2)
    cor:str|None=Field(default=None,pattern='^#[a-fA-F0-9]{6}$')
    ambiente:bool=True
    cortes:bool=False
    olhar:Nome='olho'
    adversario:Nome|None=None
    rosto:dict[Literal['olhos','boca','sobrancelhas','pupilas'],Nome]=Field(default_factory=dict)
    dedos:dict[Literal['polegar','indicador','medio','anelar','minimo'],list[Nome]]=Field(
        default_factory=dict,description='De uma a três falanges em ordem, da base à ponta.')
    flexao:dict[Literal['polegar','indicador','medio','anelar','minimo'],
                Annotated[float,Field(ge=-145,le=145)]]=Field(default_factory=dict)

class Plano(Base):
    tipo:Tipo
    direcao:DirecaoTecnica|None=None
    ambiente_anime:VidaAnime|None=None
    duracao:float=Field(gt=.09,le=180)
    fundo:Imagem|None=Field(default=None,description='Obrigatório em anime sem camada de plano completo.')
    textura:Imagem|None=Field(default=None,description='Mapa de superfície equiretangular para orbita ou estrela.')
    camadas:list[Camada]=Field(default_factory=list,max_length=32)
    efeitos:list[Efeito]=Field(default_factory=list,max_length=80)
    camera:list[Nave]=Field(default_factory=list,max_length=100,description='Vazia deixa o enquadramento fixo.')
    planeta:TrajetoPlaneta|None=None
    cadeias:list[Cadeia]=Field(default_factory=list,max_length=12)
    contatos:list[Contato]=Field(default_factory=list,max_length=48)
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
        if self.ambiente_anime:
            if self.tipo!='anime' or any(i.segundo>=self.duracao for i in self.ambiente_anime.impactos):
                raise ValueError('AMBIENTE_PLANO: use anime e impactos dentro do plano.')
            if not self.fundo and (self.ambiente_anime.terreno!='livre' or self.ambiente_anime.reflexo or self.ambiente_anime.vento*self.ambiente_anime.vegetacao_ate):
                raise ValueError('AMBIENTE_FUNDO: água e vegetação exigem fundo separado dos atores.')
        if self.planeta is not None and self.tipo!='planeta':
            raise ValueError('PLANO_PLANETA: trajetória planetária exige tipo planeta.')
        if self.tipo=='planeta' and self.fundo:
            raise ValueError('PLANO_PLANETA: o céu é gerado na trajetória do planeta.')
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
            if e.tipo in ('fogo','raio','agua','sinal','rastro') and not (e.destino or e.seguir_destino):
                raise ValueError('PLANO_DESTINO: informe a trajetória do efeito.')
        from articulacao2d import validar_grafo
        validar_grafo(self)
        if self.direcao:
            from direcao_tecnica import validar
            validar(self)
        if sum(e.quantidade for e in self.efeitos)>40000:
            raise ValueError('PLANO_PARTICULAS: divida os emissores em planos.')
        return self
