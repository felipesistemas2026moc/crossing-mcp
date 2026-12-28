"""A motion score is data, independent of the cast, camera output size and FPS."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Registro(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


Coordenada = Annotated[float, Field(ge=-4, le=4)]
Vetor = tuple[Coordenada, Coordenada]
Tempo = Annotated[float, Field(ge=0, le=30)]
Angulo = Annotated[float, Field(ge=-180, le=180)]
Fator = Annotated[float, Field(ge=.65, le=1.35)]


class Pose(Registro):
    t: Tempo
    x: float = Field(ge=-24, le=24)
    altura: float = Field(ge=-1, le=10)
    inclinacao: Angulo
    rosto: Angulo
    mao: Vetor
    mao2: Vetor
    pe: Vetor
    pe2: Vetor


class Camera(Registro):
    t: Tempo
    x: float = Field(ge=-24, le=24)
    y: float = Field(ge=-5, le=12)
    zoom: float = Field(ge=.1, le=5)
    corte: bool = False


class Evento(Registro):
    t: Tempo
    tipo: Literal['choque', 'carga', 'disparo', 'poeira']
    ator: Literal[0, 1]
    duracao: float = Field(ge=.04, le=10)


class Perfil(Registro):
    escala: Fator = 1
    braco: Fator = 1
    perna: Fator = 1
    tronco: Fator = 1


Trilha = Annotated[list[Pose], Field(min_length=2, max_length=600)]
Personagem = Literal['hana', 'vesper']


class Partitura(Registro):
    duracao: float = Field(ge=.5, le=30)
    atores: list[Trilha] = Field(min_length=1, max_length=2)
    camera: list[Camera] = Field(min_length=2, max_length=180)
    eventos: list[Evento] = Field(default_factory=list, max_length=64)

    @model_validator(mode='after')
    def conferir(self):
        for trilha in [*self.atores, self.camera]:
            if trilha[0].t != 0 or abs(trilha[-1].t-self.duracao) > 1e-6 or any(
                    b.t-a.t < 1e-5 for a, b in zip(trilha, trilha[1:])):
                raise ValueError('GESTO_TEMPO: ordene as chaves de zero até a duração da cena.')
        choques = []
        for e in self.eventos:
            if e.ator >= len(self.atores) or e.t >= self.duracao:
                raise ValueError('GESTO_EVENTO: ator ou instante fora da partitura.')
            if e.tipo == 'choque':
                if len(self.atores) != 2 or any(abs(t-e.t) < .22 for t in choques):
                    raise ValueError('GESTO_CHOQUE: use dois atores e separe os contatos por 0,22 s.')
                choques.append(e.t)
        return self


class Encenacao(Registro):
    partitura: Partitura
    internos: list[Personagem] | None = Field(default=None, min_length=1, max_length=2)
    perfis: list[Perfil] = Field(min_length=1, max_length=2)

    def validar_elenco(self, cena):
        n = len(self.partitura.atores)
        if (self.internos is None) == (cena.personagens is None) or cena.elenco:
            raise ValueError('GESTO_ELENCO: escolha explicitamente artes externas ou elenco interno.')
        if len(self.internos or cena.personagens) != n or len(self.perfis) != n:
            raise ValueError('GESTO_ELENCO: forneça uma arte e um perfil por trilha.')
        if cena.personagens:
            if any(p.grade != (1, 1) or p.espada for p in cena.personagens):
                raise ValueError('GESTO_RIG: use PNG individual articulado, espada=false. Grades exigem animar_imagem.')
            if any(p != Perfil() for p in self.perfis):
                raise ValueError('GESTO_RIG: o PNG determina os ossos. Ajuste escala no próprio personagem.')
        if cena.inicio + cena.duracao*cena.velocidade > self.partitura.duracao + .00001:
            raise ValueError('GESTO_TEMPO: trecho fora da partitura.')
