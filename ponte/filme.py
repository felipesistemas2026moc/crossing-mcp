"""Contrato das ferramentas. Projetos imutáveis e relógio inteiro de quadros."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

BASE = Path(__file__).resolve().parents[1]
def voz_cliente():
    return os.getenv('TRAVESSIA_VOZ')=='cliente' or (BASE.name=='app' and (BASE.parent/'.voz-cliente').is_file())

def exigir_sintese():
    if voz_cliente():
        raise ValueError('Síntese local desativada. Forneça áudio da IA conectada ou gravação própria em audio_narracao para produzir_ideia ou em voz para criar_filme.')

HOME = Path(os.environ.get('TRAVESSIA_MCP_HOME') or BASE / 'Filmes').resolve()
FOTOS = ('.jpg', '.jpeg', '.png', '.webp')
VIDEOS = ('.mp4', '.mov', '.mkv', '.webm')
AUDIOS = ('.wav', '.mp3', '.m4a', '.aac', '.flac', '.ogg', '.opus')
DEMO = {f'@{i}': f for i, f in enumerate(sorted((BASE/'demo/assets/imagens').glob('*.jpg')), 1)}
PRESETS = {'rascunho': (640, 360), 'hd': (1280, 720), 'fullhd': (1920, 1080), '4k': (3840, 2160)}
CANAIS = ('midia', 'gerados', 'exportados')
Formato = Literal['horizontal', 'vertical', 'quadrado']
Resolucao = Literal['rascunho','hd','fullhd','4k']
Look = Literal['original','cinema','documental','vintage','noturno']
Interpretacao = Literal['natural','documental','energico','calmo','automatico','dramatico','alegre','intimo']
Modo = Literal['automatico','cpu','gpu']
Colecao = Annotated[str, Field(pattern=r'^[a-z0-9][a-z0-9_-]{0,39}$')]
Movimento = Literal['manual','aproximar','afastar','lateral','orbita','foco']
Luz = Literal['natural','dourada','azul','contraluz']
Deslocamento = Annotated[float, Field(ge=-.2,le=.2)]
Id = Annotated[str, Field(pattern=r'^[0-9a-f]{16}$')]
Cor = Annotated[str, Field(pattern=r'^#[0-9A-Fa-f]{6}$')]
Ganho = Annotated[float, Field(ge=0, le=2)]
Ponto = Annotated[float, Field(ge=0, le=1)]
Zoom = Annotated[float, Field(ge=.15, le=1.8)]
Giro = Annotated[float, Field(ge=-180, le=180)]
Arquivo = Annotated[str, Field(min_length=1, max_length=220)]


def uid():
    return uuid.uuid4().hex[:16]


def pasta(nome):
    local = HOME / nome
    if local.resolve() != local or local.parent != HOME:
        raise ValueError('Diretório redirecionado fora da área do Crossing.')
    local.mkdir(exist_ok=True, parents=True)
    return local


def recurso(nome, tipos=FOTOS+VIDEOS):
    if nome in DEMO and DEMO[nome].suffix in tipos:
        return DEMO[nome]
    partes = nome.replace('\\','/').split('/')
    if (len(partes) < 2 or partes[0] not in CANAIS or
            any(p in ('', '.', '..') or p.endswith((' ', '.')) or
                re.search(r'[\x00-\x1f:*?"<>|]', p) or
                re.match(r'(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)', p) for p in partes)):
        raise ValueError('Use um arquivo relativo de midia/, gerados/ ou exportados/.')
    local = HOME.joinpath(*partes)
    if local.suffix.lower() not in tipos or local.resolve() != local or not local.is_file():
        raise ValueError(f'Recurso inexistente, redirecionado ou formato inválido: {nome}')
    if not 0 < local.stat().st_size <= (64 if local.suffix.lower() in FOTOS else 65536 if partes[0]=="exportados" and local.suffix.lower()==".mp4" else 4096)*1024**2:
        raise ValueError('Arquivo vazio ou acima do limite de tamanho.')
    return local


def inventario():
    arquivos = {k:f.name for k,f in DEMO.items()}
    for canal in CANAIS:
        for arq in pasta(canal).iterdir():
            if arq.suffix.lower() in FOTOS+VIDEOS+AUDIOS+('.srt','.zip','.json','.blend') and arq.is_file() and arq.resolve()==arq:
                arquivos[arq.relative_to(HOME).as_posix()] = arq.stat().st_size
                if len(arquivos) >= 200:
                    return arquivos
    return arquivos


class Dados(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, str_strip_whitespace=True)


Expressao=Literal['neutra','alegre','surpresa','determinada','triste']
Pose=Literal['repouso','acenar','apontar','peito']
class Chave(Dados):
    segundo:float=Field(ge=0,le=180)
    x:float=Field(ge=-1,le=2,description='Centro horizontal normalizado.')
    y:float=Field(ge=-1,le=2,description='Centro vertical normalizado.')
    escala:float=Field(gt=0,le=4,description='Altura relativa à tela.')
    giro:Giro=0
    opacidade:Ponto=1
    curva:Literal['linear','suave','degrau']='suave'
    expressao:Expressao|None=None
    pose:Pose|None=None
    olhar:float|None=Field(default=None,ge=-1,le=1)
    falar:bool|None=None

class Ator(Dados):
    nome:str=Field(default='Hana',min_length=1,max_length=60)
    desenho:Arquivo|None=Field(default=None,description='Foto ou folha horizontal de sprites do usuário. Se omitido, usa Hana.')
    quadros:int=Field(default=1,ge=1,le=64)
    cadencia:int=Field(default=12,ge=1,le=60)
    cabelo:Cor|None=None
    olhos:Cor|None=None
    roupa:Cor|None=None
    lenco:Cor|None=None
    pose:Pose='repouso'
    expressao:Expressao='neutra'
    olhar:float=Field(default=0,ge=-1,le=1)
    falar:bool=True
    espelhar:bool=False
    chaves:list[Chave]=Field(default_factory=list,max_length=80)

class Anime(Dados):
    cenario:Literal['cidade','noite','campo']='cidade'
    fundo:Arquivo|None=None
    atores:list[Ator]=Field(default_factory=lambda:[Ator()],max_length=8)
    camera:tuple[float,float,float,float]=(0.,0.,.45,0.)
    cadencia:Literal[8,12,24,30,60]=12
    @model_validator(mode='after')
    def validar(self):
        if any(abs(i)>1 for i in self.camera):raise ValueError('Câmera entre -1 e 1.')
        if self.fundo:recurso(self.fundo,FOTOS)
        for ator in self.atores:
            if ator.desenho:recurso(ator.desenho,FOTOS)
            if any(a.segundo>=b.segundo for a,b in zip(ator.chaves,ator.chaves[1:])):
                raise ValueError('Ordene as chaves de animação por segundo sem repetir tempos.')
        return self

class Tomada(Dados):
    segundo:float=Field(ge=0,le=180)
    alvo:Literal['geral','hana','vesper','olhar_hana','olhar_vesper','contato','pouso']='geral'
    escala:float=Field(default=1.,ge=.45,le=1.8)
    x:float=Field(default=0,ge=-.45,le=.45)
    y:float=Field(default=0,ge=-.45,le=.45)
    giro:float=Field(default=0,ge=-18,le=18)
    inclinacao:float=Field(default=0,ge=-.2,le=.2)
    corte:bool=False


class DirecaoAcao(Dados):
    estilo:Literal['classico','cinema']='cinema'
    tomadas:list[Tomada]=Field(default_factory=list,max_length=60)
    hitstop:int=Field(default=3,ge=0,le=4,description='Quadros de sustentação de pose por contato a 60 fps. Câmera e partículas seguem em movimento.')
    arrasto:Ponto=.66
    tremor:Ganho=.8
    velocidade_fundo:Ponto=.63
    aberracao:Ponto=.18
    impacto_pb:bool=False
    linhas:Ponto=.65
    passe:Literal['final','fundo','atores','hana','vesper','efeitos','mascara','esqueleto']='final'

    @model_validator(mode='after')
    def ordem(self):
        if any(a.segundo>=b.segundo for a,b in zip(self.tomadas,self.tomadas[1:])):
            raise ValueError('As tomadas devem estar em ordem crescente, sem tempos repetidos.')
        return self


class Desenho(Dados):
    imagem:Arquivo
    fundo:Arquivo|None=None
    grade:tuple[int,int]=(1,1)
    ordem:list[int]=Field(default_factory=list,max_length=240)
    ritmo:float=Field(default=16,ge=1,le=60)
    ancora:Literal['centro','pe','original']='centro'
    trajeto:Literal['seguir','cruzar','salto','fixo']='seguir'
    altura:float=Field(default=.58,ge=.12,le=1.35)
    vento:float=Field(default=1,ge=-3,le=3)
    chao:float=Field(default=.84,ge=.15,le=1.25)
    atmosfera:Literal['brasa','chuva','limpa']='brasa'
    espelhar:bool=False
    ciclo:bool=True
    acao:Literal['guarda','chute','aceno']='guarda'
    guia:Arquivo|None=None
    juntas:list[tuple[Ponto,Ponto]]=Field(default_factory=list,max_length=18)
    ator:Literal[1,2]=1
    @model_validator(mode='after')
    def conferir(self):
        x,y=self.grade
        if not 1<=x<=16 or not 1<=y<=16 or x*y>64:raise ValueError('Grade com 1 a 64 desenhos, até 16 por lado.')
        if self.ordem and any(not 1<=i<=x*y for i in self.ordem):raise ValueError('Os números das células começam em 1.')
        if self.juntas and len(self.juntas)!=18:raise ValueError('Forneça os 18 pontos COCO normalizados.')
        if x*y>1 and (self.juntas or self.guia):raise ValueError('O esqueleto é aplicado a uma imagem individual.')
        recurso(self.imagem,FOTOS)
        if self.fundo:recurso(self.fundo,FOTOS)
        if self.guia:recurso(self.guia,('.json',))
        return self


CoordTraco = Annotated[float, Field(ge=-4,le=5)]
Trecho = tuple[CoordTraco,CoordTraco] | tuple[CoordTraco,CoordTraco,CoordTraco,CoordTraco,CoordTraco,CoordTraco]


class PoseTraco(Dados):
    segundo:float=Field(ge=0,le=87120)
    caminho:list[Trecho]=Field(min_length=2,max_length=256,description='Comece em [x,y]. Continue por pontos [x,y] ou curvas [cx1,cy1,cx2,cy2,x,y]. Coordenadas normalizadas.')
    ate_proxima:Literal['linear','suave','segurar']='suave'


class Traco(Dados):
    nome:str=Field(default='',max_length=80)
    tinta:Cor|None='#151526'
    espessura:float=Field(default=2,ge=.1,le=32,description='Espessura em pixels para o lado curto de 720 px.')
    preenchimento:Cor|None=None
    fim:float|None=Field(default=None,gt=0,le=87120)
    poses:list[PoseTraco]=Field(min_length=1,max_length=1024)

    @model_validator(mode='after')
    def conferir(self):
        if not (self.tinta or self.preenchimento):
            raise ValueError('Escolha tinta ou preenchimento.')
        anterior=None
        for pose in self.poses:
            if len(pose.caminho[0])!=2:
                raise ValueError('Comece o traço com um par [x,y].')
            if self.preenchimento and len(pose.caminho)==2 and len(pose.caminho[1])==2:
                raise ValueError('Um preenchimento precisa de uma curva ou três pontos.')
            if anterior:
                if pose.segundo<=anterior.segundo:
                    raise ValueError('Ordene poses por segundos crescentes.')
                if anterior.ate_proxima!='segurar' and list(map(len,anterior.caminho))!=list(map(len,pose.caminho)):
                    raise ValueError('Para mudar o número ou tipo dos segmentos use segurar na pose anterior.')
            anterior=pose
        if self.fim is not None and self.fim<=self.poses[-1].segundo:
            raise ValueError('O fim do traço deve ocorrer depois da última pose.')
        return self


class Tracos(Dados):
    fundo:Cor='#192032'
    camadas:list[Traco]=Field(min_length=1,max_length=512,description='Pinte do fundo para a frente. Cada camada nasce na primeira pose e desaparece em fim.')

    @model_validator(mode='after')
    def orcamento(self):
        pontos=sum(len(t)//2 for c in self.camadas for p in c.poses for t in p.caminho)
        if pontos>24000:
            raise ValueError('Divida a cena em planos de até 24 mil pontos de controle.')
        return self


class PoseDuelo(Dados):
    segundo:float=Field(ge=0,le=1800,description='Tempo na coreografia, antes de ajustar a cadência dos golpes.')
    celula:int=Field(ge=1,le=64,description='Índice a partir de 1, por linhas.')
    apoio:tuple[Ponto,Ponto]|None=Field(default=None,description='Pivô dos pés dentro da célula, normalizado. Na ausência, centro inferior da figura.')
    contato:tuple[Ponto,Ponto]|None=Field(default=None,description='Ponta da arma ou punho na célula. Alinha o contato no duelo.')


class Lutador(Dados):
    nome:str=Field(min_length=1,max_length=60)
    imagem:Arquivo=Field(description='fonte de importar_midia, personagem inteiro com alfa real ou grade transparente.')
    juntas:list[tuple[Ponto,Ponto]]=Field(default_factory=list,max_length=18,description='COCO18 normalizado no original. Sem pontos, tenta DWPose para imagem única.')
    grade:tuple[int,int]=(1,1)
    sequencia:Literal['ciclo','combate']='ciclo'
    poses:list[PoseDuelo]=Field(default_factory=list,max_length=240)
    ritmo:float=Field(default=12,ge=1,le=60)
    espelhar:bool=Field(default=False,description='Ative se a arte original olha à esquerda. O segundo ator será virado para o primeiro.')
    escala:float=Field(default=1,ge=.65,le=1.35)
    espada:bool=Field(default=True,description='Desenhar espada na mão articulada. Grades incluem as armas na arte.')
    sha256:str|None=Field(default=None,pattern='^[0-9a-f]{64}$',description='Identidade da imagem, preenchida pelo servidor. Omita no primeiro envio.')

    @model_validator(mode='after')
    def conferir(self):
        x,y=self.grade
        if not 1<=x<=16 or not 1<=y<=16 or x*y>64:
            raise ValueError('ELENCO_GRADE: use 1 a 64 células, até 16 por lado.')
        if self.sequencia=='combate' and (self.grade!=(3,3) or self.poses):
            raise ValueError('ELENCO_GRADE: combate usa grade [3,3] sem poses manuais.')
        if x*y==1 and (self.poses or len(self.juntas) not in (0,18)):
            raise ValueError('ELENCO_POSE: use 18 pontos COCO ou omita juntas. poses exige uma grade.')
        if x*y>1 and self.juntas:
            raise ValueError('ELENCO_POSE: envie juntas apenas para imagem única.')
        if self.poses and (self.poses[0].segundo!=0 or any(k.celula>x*y for k in self.poses)
                or any(a.segundo>=b.segundo for a,b in zip(self.poses,self.poses[1:]))
                or len({p.celula for p in self.poses})<2):
            raise ValueError('ELENCO_POSE: comece em zero e ordene tempos crescentes com pelo menos duas células da grade.')
        return self


from roteiro2d import Plano,Efeito,VidaAnime
from pauta2d import Encenacao

class Cena(Dados):
    gesto:Encenacao|None=None
    plano:Plano|None=None
    ambiente_anime:VidaAnime|None=None
    fundo_integral:bool=False
    variar_duelo:bool=False
    efeitos_acao:list[Efeito]=Field(default_factory=list,max_length=40)
    tracos:Tracos|None=None
    desenho:Desenho|None=None
    anime:Anime|None=None
    batidas_acao:tuple[float,float,float,float,float]|None=Field(default=None,description='Em @acao, segundos do arranque, salto, primeiro golpe, pouso e segundo golpe no ciclo de oito segundos.')
    inverter_acao:bool=False
    fundo_duelo:Arquivo|None=Field(default=None,description='Imagem panorâmica de fundo para @duelo.')
    golpes_duelo:tuple[float,float,float,float,float]|None=Field(default=None,description='Instantes dos cinco contatos de @duelo no ciclo de 9 s.')
    inverter_duelo:bool=False
    direcao_acao:DirecaoAcao|None=None
    elenco:tuple[Literal['hana','vesper'],Literal['hana','vesper']]|None=None
    personagens:list[Lutador]|None=Field(default=None,min_length=1,max_length=2,description='Arte externa em @duelo, @gesto ou @mocap. Não combine com elenco.')
    poses:Arquivo|None=Field(default=None,description='Arquivo de movimento COCO18 normalizado para @mocap.')
    fonte: Arquivo = Field(description='@1 a @6, arquivo midia/ ou gerados/, @gesto para coreografia 2D ou 3D nativo @aneis, @mundo, @voo, @vale, @tracos para desenho vetorial em camadas, @mocap para dados de pose, @duelo para combate em 9 s, @acao para corpo inteiro em 8 s, personagem animado @apresentador ou @anime com campo anime.')
    duracao: float = Field(ge=.1, le=180, description='Segundos exibidos incluindo sobreposições.')
    inicio: float = Field(default=0, ge=0, le=86400, description='Entrada no clipe em segundos, antes do ajuste de velocidade.')
    velocidade: float = Field(default=1, ge=.25, le=4)
    som: Ganho = Field(default=1, description='Volume do áudio do clipe. Zero silencia.')
    transicao: Literal['corte','dissolver','preto','luz','cortina','panorama','desfocar'] = 'corte'
    fusao: float = Field(default=.5, ge=.04, le=5, description='Segundos de sobreposição com a próxima cena.')
    ajuste: Literal['preencher','conter'] = 'preencher'
    efeito: Literal['livre','estatica','paisagem','retrato','agua','nuvens','galaxia','estrela','disco','telescopio'] = 'livre'
    camera: tuple[Ponto,Ponto,Ponto,Ponto,Zoom,Zoom,Giro,Giro] = Field(
        default=(.5,.5,.5,.5,1,.82,0,0), description='Nas fotos e planetas: x0,y0,x1,y1,escala0,escala1,rotação0,rotação1. Escala menor aproxima.')
    intensidade: float = Field(default=.8,ge=0,le=2)
    camadas: bool = Field(default=False,description='Nas fotos separa assunto e fundo com recorte e reconstrução, mais lento.')
    semente: int = Field(default=42,ge=0,le=2**31-1)
    titulo: str = Field(default='',max_length=95)
    detalhe: str = Field(default='',max_length=100)
    legenda: str = Field(default='',max_length=180)
    posicao: Literal['esquerda','centro','direita'] = 'esquerda'
    tom: Literal['original','ambar','frio','pb'] = 'original'
    movimento: Movimento = 'manual'
    luz: Luz = 'natural'
    foco: tuple[Ponto,Ponto] | None = None
    deslocamento: tuple[Deslocamento,Deslocamento] = (0.,0.)
    estabilizar: bool = False
    acabamento: bool = False
    som_efeito: Arquivo | None = None
    instante_efeito: float = Field(default=0,ge=0,le=180)
    volume_efeito: Ganho = .65

    def arquivo(self):
        if self.ambiente_anime and (self.fonte!='@mocap' or not self.fundo_duelo or
                any(e.segundo>=self.inicio+self.duracao*self.velocidade for e in self.ambiente_anime.impactos)):
            raise ValueError('AMBIENTE_CENA: use @mocap com fundo e eventos dentro do trecho ou configure no plano de anime.')
        if (self.fonte=='@plano')!=bool(self.plano):raise ValueError('PLANO_FICHA: combine @plano com plano.')
        if self.plano and self.inicio+self.duracao*self.velocidade>self.plano.duracao+.00001:
            raise ValueError('PLANO_TEMPO: trecho fora da animação.')
        if (self.fonte=='@tracos') != bool(self.tracos):
            raise ValueError('Combine @tracos com uma ficha tracos.')
        if (self.fonte=='@desenho') != bool(self.desenho):raise ValueError('Combine @desenho com uma ficha desenho.')
        if self.desenho:self.desenho.conferir()
        if (self.fonte=='@gesto') != bool(self.gesto):
            raise ValueError('GESTO_FICHA: combine @gesto com a ficha gesto.')
        if self.gesto:
            self.gesto.validar_elenco(self)
        if self.personagens is not None and self.fonte not in ('@duelo','@mocap','@gesto'):
            raise ValueError('ELENCO_FONTE: use personagens em @duelo, @gesto ou @mocap.')
        if self.fonte in ('@duelo','@mocap','@gesto'):
            if self.personagens is not None:
                if self.elenco is not None:
                    raise ValueError('ELENCO_CONFLITO: não misture personagens externos e elenco interno.')
                if self.fonte=='@duelo' and len(self.personagens)!=2:
                    raise ValueError('ELENCO_INCOMPLETO: envie dois personagens com nome e imagem.')
                if len({p.nome.casefold() for p in self.personagens})!=len(self.personagens):
                    raise ValueError('ELENCO_NOME: use nomes distintos para os atores.')
            elif self.elenco is None and not self.gesto and not (self.direcao_acao and self.direcao_acao.passe in ('esqueleto','fundo','efeitos')):
                raise ValueError('ELENCO_AUSENTE: envie personagens com nome e imagem. Nenhum ator será substituído.')
            elif self.fonte=='@duelo' and self.elenco is not None and self.elenco!=('hana','vesper'):
                raise ValueError('ELENCO_ORDEM: use inverter_duelo para espelhar o duelo interno.')
        if self.direcao_acao and self.fonte not in ('@duelo','@mocap'):
            raise ValueError('Use direcao_acao com @duelo ou @mocap.')
        if self.direcao_acao and self.direcao_acao.passe=='esqueleto' and self.fonte!='@mocap':
            raise ValueError('Use esqueleto com @mocap. Para um duelo, exporte as poses antes.')
        if self.fonte=='@mocap':
            if self.direcao_acao and self.direcao_acao.passe=='efeitos':
                raise ValueError('Efeitos do combate exigem @duelo.')
            if not self.poses or self.golpes_duelo:raise ValueError('Informe poses para @mocap. Use os tempos do próprio movimento.')
            if self.inverter_duelo:raise ValueError('Inversão do duelo só se aplica a @duelo.')
            if recurso(self.poses,('.json',)).stat().st_size>16*1024**2:raise ValueError('Use poses de até 16 MiB.')
        elif self.poses:raise ValueError('Use poses apenas com @mocap.')
        if (self.golpes_duelo or (self.fundo_duelo and not self.gesto) or self.inverter_duelo) and self.fonte not in ('@duelo','@mocap'):
            raise ValueError('Os controles de duelo exigem @duelo.')
        if self.fundo_duelo:recurso(self.fundo_duelo,FOTOS)
        if self.fundo_integral and not self.fundo_duelo:
            raise ValueError('PLANO_FUNDO: informe uma imagem de cenário.')
        if self.variar_duelo and self.fonte!='@duelo':
            raise ValueError('PLANO_COREOGRAFIA: variar_duelo exige @duelo.')
        if self.efeitos_acao:
            if self.fonte not in ('@duelo','@mocap') or sum(e.quantidade for e in self.efeitos_acao)>40000:
                raise ValueError('PLANO_EFEITOS: use até 40 mil partículas em duelo ou captura.')
            for e in self.efeitos_acao:
                if e.seguir or not 0<=e.inicio<e.fim<=self.duracao or (e.tipo in ('raio','rastro','sinal','agua','fogo') and e.destino is None):
                    raise ValueError('PLANO_EFEITOS: use tempos locais e origem e destino em coordenadas de tela. Para seguir camadas use criar_sequencia.')
        if self.golpes_duelo:
            pontos=(0.,*self.golpes_duelo,9.)
            if any(b-a<.25-1e-8 for a,b in zip(pontos,pontos[1:])):
                raise ValueError('Separe golpes e limites do duelo por pelo menos 0,25 s.')
        if (self.batidas_acao or self.inverter_acao) and self.fonte!='@acao':
            raise ValueError('Batidas e inversão de ação exigem @acao.')
        if self.batidas_acao:
            pontos=(0.,*self.batidas_acao,8.)
            if any(b-a<.20-1e-8 for a,b in zip(pontos,pontos[1:])):
                raise ValueError('Separe as cinco batidas de ação por 0,2 s ou mais entre 0 e 8 segundos.')
        if self.anime and self.fonte!='@anime':raise ValueError('Use a fonte @anime com a ficha anime.')
        if self.fonte in ('@plano','@tracos','@gesto','@desenho','@aneis','@mundo','@voo','@vale','@acao','@duelo','@mocap','@apresentador','@anime'):
            return None
        return recurso(self.fonte)

    def video(self):
        f = self.arquivo()
        return f if f and f.suffix.lower() in VIDEOS else None


class Filme(Dados):
    nome: str = Field(min_length=1,max_length=90)
    cenas: list[Cena] = Field(min_length=1,max_length=100)
    formato: Formato = 'horizontal'
    resolucao: Resolucao = 'fullhd'
    look: Look = 'original'
    referencia_cor: Arquivo | None = None
    ambiente: Arquivo | None = None
    volume_ambiente: Ganho = .16
    ducking: bool = True
    normalizar: bool = False
    fps: Literal[24,25,30,50,60] = 24
    cor: Cor = '#FFD395'
    trilha: Arquivo | None = None
    volume_trilha: Ganho = .2
    voz: Arquivo | None = None
    dialogo: Arquivo | None = None
    inicio_voz: float = Field(default=0,ge=0,le=1800,description='Entrada da voz e de suas legendas em segundos.')
    legendas: Arquivo | None = Field(default=None,description='Arquivo SRT sincronizado, opcional. Evite sobrepor à legenda de cena.')
    volume_voz: Ganho = 1
    fade: float = Field(default=.35,ge=0,le=4,description='Entrada e saída em segundos.')

    def dimensoes(self, previa=False):
        w,h = PRESETS['rascunho' if previa else self.resolucao]
        if self.formato == 'vertical':
            return h,w
        if self.formato == 'quadrado':
            return h,h
        return w,h

    def tempos(self):
        quantos = [round(c.duracao*self.fps) for c in self.cenas]
        fusoes = [0 if c.transicao=='corte' else round(c.fusao*self.fps)
                  for c in self.cenas[:-1]] + [0]
        inicios = [0]
        for i,n in enumerate(quantos):
            if fusoes[i]+fusoes[i-1] >= n:
                raise ValueError(f'Encurte as transições da cena {i+1}.')
            if i+1 < len(quantos):
                inicios.append(inicios[-1]+n-fusoes[i])
        return inicios,quantos,fusoes

    @model_validator(mode='after')
    def conferir(self):
        inicio,n,_ = self.tempos()
        if inicio[-1]+n[-1] > 1800*self.fps:
            raise ValueError('Limite de 30 minutos por filme.')
        if self.inicio_voz*self.fps>=inicio[-1]+n[-1]:
            raise ValueError('Início da voz fora da sequência.')
        for c in self.cenas:
            c.arquivo()
            if c.plano:
                import planos2d
                planos2d.verificar(c.plano,self.fps,self.dimensoes())
            if c.personagens:
                import elenco2d
                elenco2d.conferir(c)
            if c.som_efeito:
                recurso(c.som_efeito,AUDIOS)
                if c.instante_efeito>=c.duracao:
                    raise ValueError('Efeito sonoro fora da cena.')
        if self.referencia_cor:
            recurso(self.referencia_cor,FOTOS)
        for a in (self.trilha,self.voz,self.ambiente):
            if a:
                recurso(a,AUDIOS)
        if self.dialogo:recurso(self.dialogo,('.json',))
        if self.legendas:
            recurso(self.legendas,('.srt',))
        return self

    def resumo(self):
        inicio,n,_ = self.tempos()
        frames = inicio[-1]+n[-1]
        return dict(nome=self.nome,dimensoes=self.dimensoes(),fps=self.fps,quadros=frames,
                    duracao=round(frames/self.fps,4),inicios=[round(i/self.fps,4) for i in inicio])


def registro(chave, grupo='projetos'):
    if not re.fullmatch('[0-9a-f]{16}',chave):
        raise ValueError('Identificador inválido.')
    path = pasta(grupo) / (chave+'.json')
    if path.resolve()!=path:
        raise ValueError('Registro redirecionado.')
    return path


def contexto(chave):
    path=registro(chave)
    if not path.is_file() or path.stat().st_size>1024**2:
        raise ValueError('Projeto inexistente ou inválido.')
    return json.loads(path.read_bytes()).get('contexto') or {}


def salvar(filme, anterior=None, contexto_producao=None):
    chave = uid()
    extra=contexto_producao if contexto_producao is not None else (contexto(anterior) if anterior else {})
    if anterior and extra.get('arquivo_voz')!=filme.voz:
        extra={k:v for k,v in extra.items() if k not in ('arquivo_voz','voz','interpretacao')}
    dados=dict(anterior=anterior,filme=filme.model_dump(),contexto=extra)
    compacto=any(c.tracos or c.gesto for c in filme.cenas)
    corpo=json.dumps(dados,ensure_ascii=False,**({'separators':(',',':')} if compacto else {'indent':2})).encode('utf-8')
    if len(corpo)>1024**2:
        raise ValueError('O projeto excede 1 MiB. Exporte planos menores e monte os clipes.')
    with registro(chave).open('xb') as fp:
        fp.write(corpo)
    return dict(projeto=chave,anterior=anterior,**filme.resumo())


def abrir(chave):
    path = registro(chave)
    if not path.is_file() or path.stat().st_size>1024**2:
        raise ValueError('Projeto inexistente ou inválido.')
    obj=json.loads(path.read_text('utf-8'))
    return Filme.model_validate(obj['filme']),obj.get('anterior')


def editar(chave, acao, cena, alteracoes, destino, segundo):
    filme,_=abrir(chave)
    dados=filme.model_dump()
    cenas=dados['cenas']
    i=cena-1
    if acao=='filme':
        if 'cenas' in alteracoes:
            raise ValueError('Use a edição de cena para alterar a sequência.')
        dados.update(alteracoes)
    elif acao=='inserir' and 0 <= i <= len(cenas):
        cenas.insert(i,alteracoes)
    elif not 0 <= i < len(cenas):
        raise ValueError('Cena inexistente. A numeração começa em 1.')
    elif acao=='alterar':
        cenas[i].update(alteracoes)
    elif acao=='remover':
        cenas.pop(i)
    elif acao=='mover' and destino and 1<=destino<=len(cenas):
        cenas.insert(destino-1,cenas.pop(i))
    elif acao=='dividir' and segundo is not None:
        original = cenas[i]
        if not filme.cenas[i].video():
            raise ValueError('Dividir aplica-se a clipes de vídeo. Para fotos use inserir e alterar.')
        primeiro = round(segundo*filme.fps)
        total = round(original['duracao']*filme.fps)
        ponto = primeiro/filme.fps
        cenas[i:i+1] = [dict(original,duracao=ponto,transicao='corte'),
                        dict(original,duracao=(total-primeiro)/filme.fps,
                             inicio=original['inicio']+ponto*original['velocidade'])]
        if original['som_efeito']:
            if original['instante_efeito']>=ponto:
                cenas[i].update(som_efeito=None,instante_efeito=0)
                cenas[i+1]['instante_efeito']-=ponto
            else:
                cenas[i+1].update(som_efeito=None,instante_efeito=0)
    else:
        raise ValueError('Confira a ação, o destino ou o segundo do corte.')
    return salvar(Filme.model_validate(dados),chave)
