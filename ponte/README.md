# Guia de produção · Crossing MCP 0.3.0-beta.20

[Curadoria e áudio](CURADORIA.md) · [Articulações e contatos](ARTICULACAO.md) · [Treino e interpolação](ENTREMEIOS.md) · [Descida orbital](PLANETA.md)

[Anime mosaicos, poses e efeitos](ANIMACAO.md) com biblioteca privada, tela dividida e ampliação neural opcional.

[Direção de movimento em 3D](PERFORMANCE.md#português) · [Blender](RIG.md) · [Redesenho neural](REDRAW.md)

O Codex ou outro cliente pode escrever o roteiro ou delegar a criação ao servidor. O MCP funciona por entrada e saída padrão (stdio), sem conta do Runway e sem serviço HTTP público.

<a id="controle-de-producao"></a>
## Controle de produção

- Rode `avaliar_trabalho` com as mídias, a cadência e as dimensões reais. Consulte `execucao` e as condições por etapa. Para uma luta, escolha `atuacao_3d`. Use `multivista` para capturas calibradas e `rig_3d` para o Blender.
- Faça uma tomada curta em câmera fixa. Confira apoio, contato, enquadramento e alertas em `controle_visual`. Para projetar o tempo, use o identificador de uma tarefa concluída de filmagem ou redesenho em `tarefa_piloto`. Mantenha resolução, motor e configurações. O custo da fila fica fora do cálculo.
- Escolha `estilo_onnx` para Mosaic em CPU ou `redesenho` para ComfyUI disponível. A opção `somente_verificar=true` de `redesenhar_video` confere a retomada com os mesmos dados sem iniciar inferência. O colaborador SSH de cenas espaciais não renderiza projetos Blender.
- Veja a grade de `previa` e peça `revisar` com `visual=true`. Confira `revisao.controle_visual`. Para impedir que a exportação use outra prévia, informe a assinatura em `previa_aprovada`. Esse controle verifica o plano e amostras reduzidas. Revise manualmente o rosto, as mãos, as áreas fora das amostras e o efeito dos cortes.
- Falhas de tarefas incluem `falha.codigo` e uma sugestão em `falha.acao`. A exportação registra novas tentativas e retornos ao processamento local em `resultado.eventos`.
- Transcreva a voz isolada, revise o SRT e ajuste os tempos antes da mixagem. Em `mixar_som`, use `ducking=true` e, se desejar, `alvo_lufs=-16`. Consulte a medição final e ouça os trechos. O limite de pico pode impedir atingir a meta.


A biblioteca, os modelos e a fila são compartilhados entre sessões autorizadas. Os clientes podem usar MCP por SSH ou a [API com chave temporária](API.md). Para iniciar diretamente no Linux, use `sh ponte/iniciar.sh api-terminal`. O [processamento compartilhado](DISTRIBUIR.md) é opcional.

## Produzir a partir de uma ideia

Se a direção é exclusiva do cliente, escreva o roteiro no assistente e forneça o campo `roteiro`. Use `audio_narracao` para uma locução pronta e `legendas_prontas` para um SRT correspondente. Omitir o SRT aciona o Whisper. Omitir o áudio usa a síntese com a voz escolhida. O conteúdo do roteiro pronto não é reescrito.

### Controles de produção

- `duracao_exata=true` ajusta o áudio antes de calcular as legendas e compensa as fusões no relógio de 24 fps. Reserva 10 quadros iniciais e 15 finais, permite acelerar até 23% e desacelerar até 10%. Uma fala muito longa pede ajuste de texto. Uma fala curta ganha silêncio final. A medida solicitada é arredondada ao quadro mais próximo.
- `efeitos_sonoros=true` cria som de passagem, vento, água, asas, clique ou bolhas de acordo com cada trecho. O efeito pode ser substituído na edição. `acabamento=true` liga o tratamento de luz e contraste.
- `ficha` aceita personagem, figurino, objetos, ambiente, paleta e uma foto em referencia. A ficha orienta o gerador neural e a avaliação visual. O resultado compara figuras e cores quando há modelos técnicos suficientes. O roteiro e a prévia ficam disponíveis para a IA conectada revisar.
- `fontes_pesquisa` aceita até cinco entradas com titulo, url HTTPS e resumo. O motor não abre esses links. O termo em `pesquisa` pede uma consulta online explícita. O agente pode pesquisar antes e fornecer referências. Confira a autoria, a licença e os fatos. Termos e números com pouca cobertura em texto gerado provocam uma reescrita e, se necessário, interrompem a locução. Essa medida não detecta todos os erros. A [Wikipédia em português](https://pt.wikipedia.org/) disponibiliza texto sob [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Mantenha a atribuição e o endereço de cada página utilizada.
- `preferencias` exige consentimento. Com `acao="avaliar"`, envie um projeto e uma nota de 1 a 5. Só notas 4 e 5 ou aprovações são usadas nas sugestões da coleção. `retirar` desfaz o registro. Não há treinamento automático.
- `salvar_estilo` aceita um perfil JSON com esquema 1. `estilos` informa o esquema completo, os oito gêneros e os perfis salvos. É possível mudar duração média, movimentos, transição, voz, luz e paleta sem instalar código.
- A retomada usa uma trava de processo e o pedido persistido. Ao iniciar ou consultar uma tarefa abandonada, o motor tenta novamente até duas vezes. Uma etapa local pode ser refeita e gerar uma revisão adicional. Cancelamentos, preparação de GPU, consultas a provedores, geração neural e pesquisas externas não são repetidos automaticamente. Capítulos válidos são reaproveitados.

> Use o Crossing para avaliar e produzir um vídeo de aproximadamente 15 segundos sobre a luz das estrelas. Use o 3D espacial, a voz da Helena, legendas e revisão artística. Mostre o vídeo e as observações da revisão.

Chame `avaliar_trabalho` e inspecione `recursos` antes da produção. O exemplo abaixo delega a escrita ao modelo do servidor. Por padrão o cliente envia `roteiro` pronto. Use `critica=false` e `revisao_artistica=false` para dispensar também os pareceres textuais e visuais dos modelos de linguagem. A voz e o reconhecimento de fala continuam locais.

```json
{
  "ideia": "Por que olhar as estrelas é olhar o passado?",
  "nome": "Luz em viagem",
  "roteirista": "servidor",
  "tecnica": "espaco",
  "voz": "Helena",
  "duracao_alvo": 15,
  "resolucao": "hd",
  "revisao_artistica": true,
  "colecao": "astronomia"
}
```

Acompanhe o ID por `tarefa` até receber o MP4, o projeto editável, o texto, as legendas, os planos e a revisão. O alvo da locução aceita de 3 a 120 segundos. O tempo final acompanha a voz, as pausas e as margens. Para preservar um texto específico passe `roteiro`. Confira fatos, pronúncia, duração e sugestões antes de publicar.

| Escolha de técnica | Produção |
| --- | --- |
| `montagem` | Fotos, clipes e cenas nativas. O motor associa fotos aos trechos com CLIP e preserva as posições dos vídeos. `reordenar=false` mantém a ordem recebida. |
| `espaco` | Cenários espaciais nativos em 3D. |
| `anime` | Personagem original em camadas, expressão e fala animada. Consulte [Animação](ANIMACAO.md). |
| `grafismo` | Cartazes animados com títulos, narração e legendas para um assunto sem fontes. |
| `neural` | Clipes Wan com GPU. Uma imagem de referência, uma semente e as notas de continuidade orientam os planos. Sem foto, reaproveita uma imagem do primeiro clipe como referência. |
| `automatica` | Escolhe a partir do pedido e das fontes. Um pedido explícito de vídeo realista ou neural sem equipamento adequado gera aviso de indisponibilidade. Para outro tema sem mídia, informe ao usuário que a técnica escolhida é grafismo. |

O modo `cpu` restringe a produção à montagem local. O modo `gpu` exige a técnica neural disponível. Em ambos, o Linux cuida da voz, da edição, da revisão e da exportação. A fila processa um trabalho pesado por vez. A primeira preparação de Wan requer internet, espaço e driver compatível.

### Modelos e desempenho

Use `modelos_ia` para ver disponibilidade e medições. O servidor inicia os modelos sob demanda usando llama.cpp b13714 em loopback com chave de sessão. Cada processo é encerrado depois do uso. [Qwen2.5 1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) atende roteiros leves. [Qwen3 4B](https://huggingface.co/Qwen/Qwen3-4B-GGUF) tem preferência para redação quando há margem de memória e a prova de texto termina em menos de 16 segundos. [Qwen3-VL 2B](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF) avalia imagens. Os pesos, as licenças e o executável ficam em `diretor/`. As versões, origens e hashes estão em `diretor-linux.json`. Os componentes externos ao ambiente Python ficam nessa pasta privada.

`medir_servidor` calcula 24 quadros em cada uma de duas resoluções e mede a abertura, o texto e uma imagem nos modelos elegíveis. A estimativa de velocidade não inclui exportação e varia com a carga. Uma mudança de CPU, memória, GPU ou versão do motor invalida a seleção medida. A descoberta usa as condições atuais e é possível repetir a medição sem alterar a configuração. Para uma segunda opinião use `consultar_ia` com o pedido e, se desejar, o projeto. Os [conectores de IA](API.md) permitem escolher outro provedor local.

### Voz, revisão e preferências

- Use `interpretacao="automatico"` para trabalhar por trecho. Também estão disponíveis natural, documental, calmo, energico, dramatico, alegre e intimo. Exemplo de roteiro com instruções de voz e pausa em milissegundos — `[voz=Helena][emocao=intimo] De onde vem a luz? [pausa=420] [voz=Faber][emocao=documental] Ela viaja pelo espaço.` Em `pronuncias`, use por exemplo `{"IA":"inteligência artificial"}`. As marcas ficam fora do SRT alinhado. A transcrição bruta é preservada.
- `revisar_arte` avalia uma amostra por cena. CLIP mede semelhança visual. O modelo visual examina folhas de quadros, a orientação e uma foto de referência opcional. Para conferir um trecho, passe `cenas=[2,3]`. Com `corrigir=true` o motor testa ajustes de câmera, enquadramento, iluminação ou posição do título. Só grava outra revisão quando o índice de composição melhora. O julgamento do modelo e a semelhança visual não confirmam identidade de personagem nem fidelidade em todos os quadros.
- `preferencias` guarda somente escolhas de projetos aprovados explicitamente. Para aprovar use `{"acao":"aprovar","projeto":"ID","colecao":"astronomia"}`. Para desfazer use `retirar`. A escolha mais frequente vence, o empate favorece a última aprovação e a duração por cena usa a mediana. É possível separar clientes e séries por coleção. Para ignorar a memória em uma produção envie `colecao=null`. Escolhas explícitas têm precedência. Os pesos dos modelos permanecem intactos.
- A exportação reutiliza quadros sem perdas antes de títulos, legendas e mixagem. O relatório `cache` mostra acertos e quadros calculados, incluindo os de fusões. A primeira gravação pode ser mais lenta. O limite padrão é 1 GiB por biblioteca. A limpeza de entradas com mais de sete dias ocorre durante o uso. `reutilizar=false` evita leitura e gravação na tarefa. `TRAVESSIA_CACHE_MIB=0` desativa o cache.

## Como dirigir um trabalho

1. Chame `avaliar_trabalho` com o pedido completo, parâmetros de duração, resolução, fps, arquivos disponíveis e, se existir, o ID do projeto. Em trabalhos compostos, confirme cada etapa com `tipo`. A classificação por palavras ajuda na triagem. O modelo conectado deve interpretar o pedido e conferir as mídias. Para um projeto salvo, prevalecem os dados da montagem.
2. Use `recursos` para ver recomendações por tipo de trabalho, hardware, modelos e mídias. Explique impedimentos e confirme mudanças de técnica ou qualidade com a pessoa que pediu o vídeo. A estimativa de disco é aproximada. A fila verifica novamente a memória e o espaço antes de processar.
3. Use `salvar_estilo` para guardar uma identidade, `estilos` para recuperá-la e `planejar` para distribuir o roteiro pelas fontes em ordem. Escolha cinema, documentario, social ou contemplativo. O planejamento salva cenas editáveis. As falas ficam no plano devolvido à IA. Para síntese e legendas automáticas com fotos, use `produzir`. O estilo salvo substitui o gênero, e a voz explícita tem preferência.
4. Com `TRAVESSIA_VOZ=cliente`, forneça `audio_narracao` em `produzir_ideia`. Para um projeto manual passe o áudio em `voz` no objeto `filme`. Se a síntese local estiver liberada, para a voz feminina em português brasileiro, passe `voz="Helena"` em `produzir`, `narrar` ou no perfil. Há também Cadu e Faber. As interpretações natural, documental, calmo e energico modulam pausas e velocidade. Confira pronúncias e a última palavra de cada legenda. Consulte as fontes de [Helena](https://huggingface.co/brunodbarros/piper-tts-pt_BR-helena-medium) e [Cadu](https://huggingface.co/rhasspy/piper-voices/blob/main/pt/pt_BR/cadu/medium/MODEL_CARD).
5. Use `movimento`, `foco`, `deslocamento` e `luz` nas fotos. Nas cenas 3D há movimentos de câmera, atmosfera e reflexos próprios de cada cenário. Para clipes prontos use corte, velocidade, ajuste, iluminação e cor. `referencia_cor` aproxima as cores dos planos. A referência e a semente ajudam a manter o estilo, sem garantir a identidade de uma pessoa. Os efeitos de luz e profundidade são aproximações visuais.
6. `sincronizar` ajusta os cortes ao pulso da trilha quando detectável. O filme pode ter trilha, voz e ambiente. Cada cena aceita um arquivo em `som_efeito`, posição em segundos e volume. Use `ducking` para reduzir a trilha durante a voz e `normalizar` para nivelar a mistura. O alvo de loudnorm é −16 LUFS e −1,5 dBTP em passagem única. O relatório final mede média e pico em dBFS.
7. Confira `previa` e `revisar`. A opção `corrigir=true` pode ajustar um clipe que ultrapassa o fim da fonte e estender a última foto para cobrir a fala. As alterações ficam em outra revisão. A exportação checa a montagem, decodifica o vídeo, inspeciona até oito amostras de imagem e mede o áudio. Um erro técnico na inspeção ou tempo excedido permite uma nova tentativa local. Avisos artísticos pedem revisão da IA ou da pessoa. A verificação por amostragem pode deixar passar defeitos pontuais.

## Vídeo neural opcional

O modelo de linguagem dirige as cenas. O modo instalado inclui composição, vídeo existente, animações 3D por cálculo, movimento de fotos com profundidade e fala neural. Escolher 4K define a resolução de saída e não recupera detalhe ausente na fonte.

`gerar_clipe_ia` usa o [Wan 2.2 TI2V 5B](https://docs.comfy.org/tutorials/video/wan/wan2_2) com texto ou foto. Cada plano tem de 1 a 5 segundos, aproximadamente 720p a 24 fps. Combine os planos na montagem. A duração é arredondada para a sequência de quadros admitida pelo modelo.

O servidor detecta o hardware a cada consulta. Se um ComfyUI local já estiver pronto na porta 8188 ou em TRAVESSIA_COMFY_PORT, são conferidos dispositivo, nós e pesos. Caso contrário, a primeira geração elegível prepara automaticamente um serviço privado em `~/travessia/acelerador`, com ambiente Python separado, ComfyUI 0.50.0 e [PyTorch 2.11.0](https://pytorch.org/get-started/previous-versions/). A preparação exige acesso à internet e baixa cerca de 18,15 GB de pesos mais dependências. O código do ComfyUI e os pesos são validados por SHA-256. Downloads parciais dos pesos podem ser retomados. O serviço iniciado pela tarefa encerra ao fim dela. O cancelamento de uma tarefa em um ComfyUI externo pode deixar a inferência em curso para preservar outros trabalhos.

Use `preparar_video_ia` para antecipar a instalação ou verificar a inicialização após atualizar o hardware. O perfil automático é específico do Linux x86-64 com Python 3.12. A triagem admite GPU com pelo menos 7.800 MiB e driver funcional, NVIDIA com CUDA 12.8 ou uma das Radeon reconhecidas para ROCm 7.2. Há margens de RAM e armazenamento em `acelerador.py`. O MCP não altera drivers nem permissões do sistema. A prova real do PyTorch, a memória disponível durante a geração e a compatibilidade do dispositivo determinam se o clipe pode ser produzido.
