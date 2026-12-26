# Direção de anime e desenho em camadas

Comece com `exemplo_anime`. A ferramenta cria um projeto de oito segundos com a personagem original Hana em três tomadas. Abra `previa` em 1, 4 e 6 segundos. Para alterar a atuação use `dirigir_ator`. Para trocar a câmera ou o fundo use `abrir_filme` e substitua a ficha `anime` da cena por `editar`. Cada edição cria um identificador de revisão. Examine a prévia antes de exportar.

O exemplo abaixo é uma cena para `criar_filme`. O objeto completo vai em `filme`.

```json
{
  "nome": "O encontro",
  "resolucao": "hd",
  "cenas": [{
    "fonte": "@anime",
    "duracao": 4,
    "anime": {
      "cenario": "campo",
      "camera": [-0.8, 0, 0.6, -0.2],
      "cadencia": 12,
      "atores": [{
        "nome": "Hana",
        "olhos": "#E3AA2C",
        "lenco": "#BD3758",
        "chaves": [
          {"segundo":0, "x":0.38,"y":0.61,"escala":1.12,"pose":"repouso","expressao":"surpresa"},
          {"segundo":1, "x":0.43,"y":0.63,"escala":1.2,"pose":"acenar","expressao":"alegre"},
          {"segundo":3.8,"x":0.51,"y":0.72,"escala":1.54,"pose":"peito","olhar":0.3}
        ]
      }]
    }
  }]
}
```

### O que o diretor controla

- `cenario` aceita `cidade`, `noite` ou `campo`. Um arquivo `fundo` substitui o cenário. A câmera liga duas posições por `[x0,y0,x1,y1]` com coordenadas entre −1 e 1. Nos cenários nativos as camadas percorrem distâncias diferentes.
- Até oito atores por cena, desenhados na ordem indicada. Use `atores: []` para um plano aberto. Mude `cabelo`, `roupa`, `olhos` e `lenco` em cores hexadecimais. `propagar_cores=true` em `dirigir_ator` aplica a paleta a todos os atores de mesmo nome.
- `x` e `y` definem o centro da camada em frações da tela. `escala` é altura relativa, `giro` é dado em graus e `opacidade` vai de 0 a 1. Defina até 80 chaves por ator em ordem crescente. A curva da chave de partida pode ser `linear`, `suave` ou `degrau`.
- As poses de Hana são `repouso`, `acenar`, `apontar` e `peito`. As expressões são `neutra`, `alegre`, `surpresa`, `determinada` e `triste`. Elas mudam no instante da chave. Olhar entre −1 e 1. Use `espelhar` para inverter o ator.
- `falar` seleciona quem articula a boca no áudio global. Nas conversas alterne esse valor a cada fala. A abertura acompanha o áudio, com aproximação das formas do português quando há SRT. A animação tem um único canal de narração por filme.
- `desenho` aceita imagem própria, inclusive PNG transparente ou uma sequência horizontal de quadros iguais. Exemplo de ator `{"nome":"Vento","desenho":"midia/vento.png","quadros":8,"cadencia":12}`. A largura deve ser divisível por `quadros`. Até 64 quadros por folha e 36 megapixels combinados por cena. A folha repete o ciclo e segue as chaves de posição. Prepare seus desenhos para novas anatomias, estilos, roupas e movimentos específicos.
- O recurso nativo faz animação dirigida em camadas e desenho procedural. Uma instrução em texto não cria automaticamente um conjunto ilimitado de personagens ou cenas 3D. Para episódios, divida em projetos e use [capítulos](CAPITULOS.md). Escolha desenhos e referências que tenha autorização para utilizar.
