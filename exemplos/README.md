# Como reproduzir as demonstrações

As onze amostras foram renderizadas em CPU. O [mosaico de passes](passes.mp4) é um estudo sem áudio. Para refazê-lo, execute `poses_duelo` com `fps=30` e depois `planejar_3d` com a fonte retornada, `motor="cpu"`, `camera="orbita"`, `resolucao="hd"` e `comparar=true`. Use o vídeo de `comparacao`. Os outros dez MP4 incluem os cortes e o áudio finais. Eclipse tem música instrumental original. Os tempos e os pixels de uma nova renderização podem variar com o motor de voz, os modelos, as bibliotecas e o equipamento.

Compare [Confronto](confronto.mp4) e [Hana e Vesper](duelo.mp4). A coreografia e o material sonoro são os mesmos. Em Confronto, `direcao_acao` ativa novos enquadramentos, arrasto e uma breve sustentação no contato. Os dois filmes usam os desenhos articulados em CPU. Nenhum deles foi gerado pelo ComfyUI.

Em **Eclipse**, importe [eclipse.png](eclipse.png) por `importar_midia` e forneça o nome retornado em `fundo` de `criar_duelo`. O fundo padrão é procedural. Use os seus arquivos separados para a trilha, o vento e os efeitos. [Como dirigir e experimentar](../ponte/ANIMACAO.md#eclipse).

Para editar os cortes exatos da beta.5, abra [planos.json](planos.json) e selecione um dos dez objetos. Forneça seus arquivos nos caminhos relativos indicados ou remova os campos opcionais `voz`, `legendas`, `trilha`, `ambiente` e `som_efeito` para trabalhar sem esses sons. Passe o objeto em `filme` a `criar_filme`. Os planos com fotos usam os cenários gerados no passo 2. Para uma montagem automática diferente, use as receitas abaixo.

1. Grave a locução do campo `roteiro` ou peça a uma IA com síntese de fala. Salve o WAV indicado em `audio_narracao` na biblioteca, junto com um SRT de mesmo tempo em `legendas_prontas`. Para gerar o SRT com Whisper, instale o perfil `legendas` e omita o campo de legendas. Os MP4 incluem a interpretação final. A voz privada do Sound e os arquivos de áudio isolados ficam com o autor. As [legendas em inglês](../GUIDE.en.md#watch-in-english) acompanham os tempos dos exemplos publicados. O perfil `visuais` acrescenta análise de fotos e profundidade.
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

### Hana em movimento

O objeto `acao` em [planos.json](planos.json) inclui um campo de ambiente para a mixagem original. Retire `ambiente` para renderizar a sequência sem som. Veja [como ajustar a coreografia](../ponte/ANIMACAO.md).

### Paisagem em 3D

Envie este projeto a `criar_filme` no campo `filme` e passe o ID a `exportar`. O tempo de processamento cresce com o número de pixels.

```json
{
  "nome": "O vale",
  "resolucao": "hd",
  "fps": 24,
  "cenas": [{"fonte":"@vale","duracao":6,"semente":42,"intensidade":1,"movimento":"aproximar","luz":"dourada"}]
}
```

### Animação de Hana

Use `exemplo_anime` sem argumentos para ver uma versão silenciosa. Para a versão falada, prepare uma gravação de até oito segundos com o texto abaixo e gere um SRT com `transcrever` ou forneça as legendas. Passe os dois nomes relativos a `exemplo_anime` nos campos `voz` e `legendas`. A amostra publicada usa uma pausa após a pergunta e uma chamada com energia no plano final.

> Olha... Tá vendo aquela luz? Eu sabia que ela ia voltar. Vem! É por ali!

A [sequência editável](../ponte/anime.json) mostra o cenário, os cortes e os tempos das poses. Use `dirigir_ator` para alterar um ator. Para substituir o cenário ou acrescentar desenhos próprios, abra o filme, altere a ficha `anime` com `editar` e gere outra revisão. [Detalhes do motor](../ponte/ANIMACAO.md).

As imagens estáticas distribuídas com o Studio são quadros do motor. O programa `preparar.py` permite gerar outra coleção de seis fotos em uma pasta nova.
