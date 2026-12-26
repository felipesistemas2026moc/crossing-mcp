# Como reproduzir as demonstrações

As sete amostras foram renderizadas em CPU. Os MP4 incluem os cortes e o áudio finais. Não há música. Os tempos e os pixels de uma nova renderização podem variar com o motor de voz, os modelos, as bibliotecas e o equipamento.

1. Instale os perfis `voz` e `legendas` para reproduzir as falas originais. O perfil `visuais` acrescenta análise de fotos e profundidade.
2. Para ORLA e a mata, gere seis imagens com `.venv/bin/python -I -B exemplos/cenarios.py Filmes/midia`. No Windows use `.venv\Scripts\python.exe`. O script substitui os arquivos `orla1.jpg` a `orla3.jpg` e `mata1.jpg` a `mata3.jpg` no destino. Escolha uma pasta vazia.
3. Escolha uma entrada em [receitas.json](receitas.json). Passe o objeto a `produzir_ideia` com os campos comuns abaixo. Os títulos dos vídeos estão em `nome`. O roteiro fornecido é preservado.
4. Consulte `tarefa` até obter `concluida`. Compare a prévia e os avisos. O arquivo indicado em `resultado.fonte` é relativo à biblioteca.

```json
{
  "tecnica": "montagem",
  "roteirista": "cliente",
  "resolucao": "hd",
  "duracao_exata": true,
  "efeitos_sonoros": true,
  "reordenar": false,
  "revisao_artistica": false
}
```

### Paisagem em 3D

Envie este projeto a `criar_filme` no campo `filme` e passe o ID a `exportar`. O tempo de processamento cresce com o número de pixels.

```json
{
  "nome": "O vale",
  "resolucao": "hd",
  "fps": 24,
  "cenas": [{"fonte":"@vale","duracao":6,"semente":42,"intensidade":1}]
}
```

### Animação de Hana

Use `exemplo_anime` sem argumentos para ver uma versão silenciosa. Para a versão falada, chame `narrar` com Helena e interpretação automática e forneça o texto abaixo. Gere um SRT com `transcrever`. Passe os dois nomes relativos a `exemplo_anime` nos campos `voz` e `legendas`. A amostra publicada ajusta a locução para a janela de oito segundos antes de transcrever.

> O sol já vai se pôr. Mas eu fiz uma promessa. Vou seguir a luz até encontrar o meu caminho.

A [sequência editável](../ponte/anime.json) mostra o cenário, os cortes e os tempos das poses. Use `dirigir_ator` para alterar um ator. Para substituir o cenário ou acrescentar desenhos próprios, abra o filme, altere a ficha `anime` com `editar` e gere outra revisão. [Detalhes do motor](../ponte/ANIMACAO.md).

As imagens estáticas distribuídas com o Studio são quadros do motor. O programa `preparar.py` permite gerar outra coleção de seis fotos em uma pasta nova.
