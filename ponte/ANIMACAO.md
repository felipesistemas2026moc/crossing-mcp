# Direção de anime e desenho em camadas

[Curadoria e áudio](CURADORIA.md) · [Articulações e contatos](ARTICULACAO.md) · [Treino e interpolação](ENTREMEIOS.md) · [Descida orbital](PLANETA.md)

## Mosaicos, poses e efeitos

Importe uma prancha autorizada e valide com `registrar_atlas`. Use `grade=[colunas, linhas]`, margem interna em pixels e `fundo` igual a `alfa` para PNG, `claro` para papel neutro, `preto` para luz em fundo escuro ou `inteiro` com `categoria=plano` para cenas completas. Registre origem e licença. Para processar, repita com `validar_apenas=false` e acompanhe a tarefa. A ampliação neural opcional usa AnimeVideo-v3 instalado pelo operador. Confira contornos e partes claras após o recorte.

Em `consultar_atlas`, busque por etiqueta ou informe o ID para verificar a integridade. Use `fonte` como imagem da camada em `criar_sequencia`, conserve a grade e numere as células a partir de 1. Planos completos usam `papel=plano` e `altura=1`, sem fundo adicional. A tela dividida usa dois planos completos no início das camadas. Em poses de atores recortados, regule `sombra` e a altura do `chao`. Alinhe o contato ao som com `audio` contínuo na sequência. Confira [o exemplo e a instalação](../GUIDE.en.md#animate-a-sheet-of-cels).

## Rede privada para quadros intermediários

Use `treinar_entremeios` com vídeos autorizados na cadência original. Acompanhe `tarefa` e confira em `consultar_entremeios` o erro nos 20% finais reservados de cada clipe. O ajuste é novo para cada treino. Não há aprendizado automático com outras conexões. Use `finalizar_movimento` com motor `treinado`, ID de `modelo` e 48 fps para um vídeo de 24 fps. Proteja cortes e impactos em `preservar`.

Para uma tomada nova, use `interpolar_desenhos` com desenhos opacos já compostos, `intervalos` em quadros e `validar_apenas=true`. Depois da validação mude para false. Para o fluxo externo selecione `tooncrafter` com duas imagens de 512×320. O nó ComfyUI e os pesos precisam estar configurados. Nunca há troca automática de motor. Revise mãos, contornos e oclusões no tamanho final. Veja os [exemplos e limites](../GUIDE.en.md#train-and-use-a-private-inbetween-model).

## Direção por planos e biblioteca privada

Para o operador local, após `entregar_prancha` e a confirmação do responsável, use `curadoria.registrar_aprovacao(entrega, aspectos, ressalvas, confirmada=True, fps=30, cortes=[4])`. O exemplo protege a passagem da quarta célula para a quinta. Informe FPS apenas com todas as células marcadas. Consulte o escopo e os tempos em `buscar_acervo`. A aprovação não inicia treino e não concede poder de aprovar ao agente remoto.

Após aprovação, registre no acervo da conexão os aspectos aceitos, a origem, a autorização e as restrições. Marque poses, duração e cortes. Separe planos completos de atores transparentes. Uma sequência com intervalos irregulares serve para direção e avaliação, mas não como exemplo de passos iguais em `treinar_pranchas`. Use trechos com falhas para testes de regressão. Confira a qualidade em material independente antes de mudar o modelo de produção.

No acabamento, `finalizar_movimento` preserva por padrão vizinhanças estáveis em todos os canais de cor. Para movimentos sutis de câmera, compare com `fixar_fundo=false`. A contagem `pares_com_fundo_fixo` mede os pares com alguma região protegida. Elementos que mudam de forma entre desenhos exigem corrigir o desenho ou separar atores e fundo na composição. Informe cortes e impactos em `preservar`. Com RIFE, o operador pode instalar a exportação ONNX 4.9 de `edgetools/rife` em `modelos/rife49.onnx`. O digest é verificado no carregamento. As variáveis de configuração explícitas têm prioridade e exigem caminho e digest juntos.

Consulte `catalogo_cenas` e `avaliar_trabalho`. Para um cenário específico e ações livres, use `criar_sequencia` com `validar_apenas=true` e `exigencias` por plano. Se algo faltar, informe a limitação e pare. Repita com `validar_apenas=false` para salvar. Confira a prévia, revise e exporte. Veja [exemplos em JSON](../GUIDE.en.md#directed-animation-and-motion-studies).

- Em anime, forneça o fundo completo e cada camada PNG por `importar_midia`. Defina `grade`, `poses`, ações distintas e os mesmos marcos UV em cada pose para deformação. Use novos desenhos nos cortes, nas oclusões e nas mudanças de ângulo. A câmera fica parada quando omitida. Há ventos, atrasos, arcos e efeitos por tempo. `repetir_acao` libera ciclos deliberados.
- Em `estudar_movimento`, envie o vídeo autorizado e as etiquetas da ação. Use `tarefa` e `consultar_movimentos` para identificar trechos corporais, cortes, fluxo óptico e grupos DWPose. Para um close, use `janela` normalizada. `transferir_estudo` utiliza um trecho corporal por vez, com PNG articulável por ator e fundo. `apoio_continuo` só é adequado sem saltos. O corpo usa COCO18. Até 133 pontos ficam disponíveis para conferir mãos, pés e rosto. Revise as estimativas antes de reutilizar.
- Para espaço, use `supernova`, `estrela`, `orbita`, `buraco_negro` ou `voo_luz`. São ilustrações procedurais. A fusão é representada em corte. Não há simulação relativística ou hidrodinâmica.
- Cada concessão tem a própria biblioteca. Os estudos guardam medidas e referências, sem treinamento automático de pesos. Os efeitos e o elenco dependem de arquivos enviados na mesma conexão.

## Desenho 2D em movimento

Para uma luta de anime, use `avaliar_trabalho` com `tipo="anime"`. Em `animar_tracos`, a IA conectada ou o artista fornece o desenho. Veja o [exemplo de uma pálpebra](../GUIDE.en.md#draw-a-shot-in-2d). Cada camada tem um contorno com pontos e curvas cúbicas em coordenadas normalizadas, com origem no alto à esquerda. Use preenchimento sem tinta para sombras. As camadas seguem a ordem do fundo para a frente.

Use poses de preparação, contato e recuperação. `ate_proxima` aceita `linear`, `suave` ou `segurar`. Para trocar a silhueta, escolha `segurar` no desenho anterior. A camada surge na primeira pose e pode sair no tempo `fim`. Use outra camada para o cabelo e atrase suas pontas em relação à cabeça. Faça a conferência visual com `previa` e use `exportar` no projeto editável. Limites por plano de 24 mil pontos e por projeto de 1 MiB.

Antes de finalizar, confira o rosto de frente, de perfil e em três quartos. Na corrida compare o contato do pé com o chão, a altura da bacia, a fase aérea e a posição dos braços. O renderizador segue os caminhos e tempos fornecidos. A anatomia e a semelhança dependem dos desenhos. Uma prancha de planos diferentes orienta o enquadramento. Uma grade para `animar_imagem` requer poses alinhadas e transparência.

## Movimento

1. Peça à IA que consulte `avaliar_trabalho` e `recursos_acao`. Confira o que falta antes de enfileirar. A IA conectada escolhe a direção e os arquivos. A instalação de pesos e serviços fica com o operador.
2. Para pedir explicitamente a demonstração, use `criar_duelo` com `{"usar_padrao":true,"direcao":{"estilo":"cinema","hitstop":3},"resolucao":"rascunho"}`. Use `previa` antes de exportar. Omitir `direcao` mantém a câmera anterior. Compare duas prévias com enquadramentos distintos. A pose pode parar por até quatro quadros de referência a 60 fps enquanto partículas e câmera se movem.
3. Para escolher os cortes, passe `tomadas` dentro de `direcao`. Por exemplo, `[{"segundo":0},{"segundo":0.7,"alvo":"olhar_hana","corte":true},{"segundo":1.2,"alvo":"geral","corte":true}]`. Ajuste `escala`, `x`, `y`, `inclinacao` e `giro`. Troque `passe` entre `fundo`, `hana`, `vesper`, `atores`, `mascara`, `efeitos` e `final`. Os MP4 de passes usam fundos sólidos. Para um guia de articulações, use a etapa seguinte.
4. Comece com `poses_duelo` ou [importe ou capture um trecho](CAPTURA.md). Examine a cobertura e confira quem é quem. Use `montar_poses` com `{"trechos":[{"poses":"gerados/ARQUIVO.json","inicio":0,"fim":1.5},{"poses":"gerados/ARQUIVO.json","inicio":1.5,"fim":3,"velocidade":1.25,"fusao":0.1}]}`. Substitua os caminhos pelas fontes reais. Teste `animar_poses` com `passe` igual a `esqueleto` e depois `final`. Para a versão final, envie um item em `personagens` por ator da guia ou escolha explicitamente o elenco interno. Objetos e expressões não são reconstruídos pelo esqueleto.
5. Para [estudar volume e gerar mapas](BLOQUEIO.md), use `planejar_3d` com um intervalo curto. Ative `comparar` para ver os quatro passes sincronizados. A profundidade é estimada. Na API autenticada, baixe os JSON, ZIP e BLEND em `GET /v1/artefatos/gerados/NOME` e os vídeos em `GET /v1/videos/gerados/NOME`. Use os nomes retornados, sem repetir a pasta. O envio por `importar_midia` aceita `tipo` igual a `video` ou `poses`. O vídeo guia é normalizado sem som.
6. Se o diagnóstico liberar o fluxo, consulte [as entradas do ComfyUI](NEURAL.md) e use `estilizar_video`. Confira mãos, contornos, continuidade e identidade antes de aumentar a duração. Acompanhe as tarefas com `tarefa`. Sem GPU, continue com os desenhos ou monte clipes prontos.
7. Use `finalizar_movimento` em MP4 de até 30 s com taxa constante e a lista de segundos `preservar` nos cortes e contatos. Confira `revisar_fluidez` e veja a imagem em velocidade normal. A interpolação pode deformar linhas cruzadas e a verificação de cadência não mede a qualidade artística.

## Eclipse

Peça à IA conectada um duelo de nove segundos e descreva o lugar, a luz e o som. A ferramenta `preparar_duelo` devolve orientações de arte e áudio e o tempo dos cinco contatos. A IA usa os geradores disponíveis no cliente ou suas gravações. Confira os termos dos materiais que escolher. A arena, os protagonistas e as lâminas são animados pelo motor. Trocar o panorama muda o cenário distante. Envie um PNG transparente por ator em `importar_midia`. A IA precisa transferir os bytes na mesma conexão. Envie a `validar_elenco` uma lista `personagens` com dois objetos contendo `nome` e `imagem`, usando a `fonte` devolvida por arquivo. Passe a lista validada a `criar_duelo`. Em caso de erro `ELENCO_`, pare e informe a causa. O exemplo interno exige `usar_padrao=true`. Nunca o use para substituir uma arte recusada.

Em PNG único, use o corpo inteiro com braços afastados. Forneça `juntas` COCO18 normalizadas se a detecção falhar. Para nove poses por ator, use `grade=[3,3]` e `sequencia="combate"`. Desenhe da esquerda para a direita, linha a linha, na mesma escala, com margem transparente. Use guarda, agachamento, arranque, suspensão, passada oposta, preparação, estocada, ataque aéreo e pouso. As figuras devem olhar para a direita. Para outra ordem, omita `sequencia` e preencha `poses` com `segundo` e `celula` a partir de 1. Os alvos de câmera `hana` e `vesper` identificam a primeira e a segunda posição.

Confira `fontes`, `previas` e `revisar_continuidade`. A assinatura identifica o arquivo. Confira visualmente o rosto e as mãos. No redesenho neural de um duelo externo sem cortes posteriores, use `proteger_elenco` com o ID do projeto original para preservar os pixels dos atores. Use `sonorizar_duelo` com listas de arquivos de `impactos` distintos, `ar`, `piso` e, opcionalmente, `tecido` e `detritos`. Reutilize os parâmetros de tempo e inversão do duelo.

1. Passe cada arquivo a `importar_midia` em base64 puro, com `tipo` igual a `imagem` ou `audio`. O limite é de 16 MiB por envio. Converta os bytes diretamente no cliente, sem colar base64 na conversa. Com a API aberta, outra opção é executar `python -I -B instalacao/enviar_midia.py imagem seu-panorama.png` no terminal. A chave fica oculta.
2. Abra `criar_duelo` com as fontes devolvidas em `fundo`, `trilha`, `ambiente` e `efeitos`. Todos são opcionais. A lista `golpes` aceita cinco tempos crescentes em segundos, com intervalo mínimo de 0,25 s até as extremidades. Use os mesmos tempos em `preparar_duelo`. O motor acompanha a nova cadência. Reposicione também os sons.
3. Para construir a faixa de efeitos, chame `montar_efeitos`. Um evento como `{"fonte":"midia/metal.wav","instante":1.68,"inicio":0.05,"duracao":0.38,"ganho":0.8,"panoramica":-0.3}` recorta o som aos 50 ms e o coloca um pouco à esquerda no primeiro contato. Use até 60 recortes e 180 s de faixa.
4. Se houver fala, confira `recursos.referencia_voz`, ouça uma amostra com `ouvir_trecho` e escolha a interpretação. Um operador pode indicar sua gravação aprovada em `midia/referencia-voz.wav`. A referência orienta a escuta. A automação não clona voz. O duelo aceita narração. Para sincronizar a boca numa tomada de diálogo, use `@anime`.
5. Confira `previa` antes, durante e depois dos contatos. Depois de `exportar`, acompanhe `tarefa` e chame `revisar_fluidez` no MP4. A leitura cobre até 30 s e 1.800 quadros, com orçamento de 5,4 bilhões de pixels. Confira `parcial`. O diagnóstico não avalia atuação.
6. Compare versões com `mixar_som`. Informe o MP4 ou uma revisão com exportação concluída, as pistas novas e os ganhos. Por padrão o áudio original fica mudo. O motor copia a imagem comprimida, repete ambiente e trilha e aplica redução automática de volume sob a voz separada. Use `ouvir_trecho` para conferir até 12 segundos do resultado.

## Diálogo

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
- As poses de Hana são `repouso`, `acenar`, `apontar` e `peito`. As expressões são `neutra`, `alegre`, `surpresa`, `determinada` e `triste`. Hana antecipa os gestos e interpola os braços entre poses. As expressões seguem o instante da chave. O olhar varia entre −1 e 1 e se move nos últimos 160 ms antes da chave, exceto em degrau. Use `espelhar` para inverter o ator.
- `falar` seleciona quem articula a boca no áudio global. Nas conversas alterne esse valor a cada fala. A abertura acompanha o áudio, com aproximação das formas do português quando há SRT. A animação tem um único canal de narração por filme.
- `desenho` aceita imagem própria, inclusive PNG transparente ou uma sequência horizontal de quadros iguais. Exemplo de ator `{"nome":"Vento","desenho":"midia/vento.png","quadros":8,"cadencia":12}`. A largura deve ser divisível por `quadros`. Até 64 quadros por folha e 36 megapixels combinados por cena. A folha repete o ciclo e segue as chaves de posição. Prepare seus desenhos para novas anatomias, estilos, roupas e movimentos específicos.
- O recurso nativo faz animação dirigida em camadas e desenho procedural. Uma instrução em texto não cria automaticamente um conjunto ilimitado de personagens ou cenas 3D. Para episódios, divida em projetos e use [capítulos](CAPITULOS.md). Escolha desenhos e referências que tenha autorização para utilizar.


## Transições e duração

A transição pertence à cena que termina. Experimente `"transicao":"desfocar","fusao":0.375` entre um plano médio e um detalhe. A nitidez diminui, a nova tomada entra e o foco retorna. Use `panorama` para atravessar horizontalmente o corte com desfoque proporcional à velocidade. A 24 fps, cada fusão de 0,375 segundo usa nove quadros de sobreposição. O exemplo de Hana tem 210 quadros de material e duas fusões de nove quadros, resultando em 192 quadros e oito segundos.

## Corpo inteiro em 60 fps

Use `criar_filme` com o objeto abaixo e solicite `previa` em 0,6, 2,1, 4,5 e 5,5 segundos. Valide a ação num rascunho antes de exportar. A cena `@acao` gera os movimentos da personagem, a câmera, o telhado e os dois prismas sem exigir pesos de IA.

```json
{"filme":{"nome":"Prisma","resolucao":"fullhd","fps":60,"cenas":[{"fonte":"@acao","duracao":8,"intensidade":1,"semente":42,"batidas_acao":[0.62,3.06,4.51,5.34,6.565]}]}}
```

Os cinco tempos indicam arranque, salto, primeiro golpe, pouso e segundo golpe. Defina-os em ordem crescente entre 0 e 8 segundos, com no mínimo 0,2 segundo entre os marcos e as extremidades. A interpolação preserva a ordem e suaviza a velocidade. Para repetir um detalhe em câmera lenta use outra cena com `inicio=4`, `velocidade=0.5` e `duracao=2`. Para inverter a direção, use `inverter_acao=true`. A intensidade controla o brilho, não a duração. Ao mudar os tempos, ajuste os efeitos de áudio também. A coreografia é específica desta fonte. Para outros personagens use a composição em camadas.
