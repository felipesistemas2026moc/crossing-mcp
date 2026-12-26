<p align="center"><img src="desktop/web/brand.svg" width="68" alt=""></p>
<h1 align="center">Crossing MCP</h1>
<p align="center"><b>Do roteiro ao vídeo, com a IA que você escolher.</b><br>
0.3.0-beta.1 · Windows e Linux · Português do Brasil · <a href="README.en.md">English</a></p>

[Curadoria e áudio](ponte/CURADORIA.md) · [Articulações e contatos](ponte/ARTICULACAO.md) · [Treino e interpolação](ponte/ENTREMEIOS.md) · [Descida orbital](ponte/PLANETA.md)

[Anime mosaicos, poses e efeitos](ponte/ANIMACAO.md) com biblioteca privada, tela dividida e ampliação neural opcional.

[Treine uma rede de interpolação](ponte/ANIMACAO.md#rede-privada-para-quadros-intermediários) · [Dirija planos com camadas, reutilize movimentos e anime cenas espaciais](ponte/ANIMACAO.md#direção-por-planos-e-biblioteca-privada)

[Controles de produção](ponte/README.md#controle-de-producao) incluem perfis de hardware, estimativa por teste curto, revisão de movimento, retomada e medição do áudio.

[**Guia em inglês**](GUIDE.en.md) · [Projetos de exemplo](exemplos/README.md) · [Servidor privado](remoto/README.md) · [GPL-3.0 ou posterior](LICENSE)

Um agente conectado por MCP ou HTTP pode planejar cenas, dirigir a câmera, narrar em português, sincronizar legendas, revisar a montagem e entregar um MP4. Você pode abrir a prévia, pedir um corte e voltar à revisão anterior. Cada pessoa instala sua própria biblioteca.

**Comece sem conta de serviço de vídeo.** A CPU já monta fotos e clipes, anima o espaço em 3D e dá voz ao personagem Lume com os modelos de fala instalados. A geração de clipes por difusão é uma opção separada para GPU compatível. Um modelo de linguagem sozinho não gera os fotogramas. Clientes de IA externos podem cobrar pelo uso.

**Para animar uma luta**, peça à IA que consulte `recursos_acao` e mostre primeiro a coreografia. O [guia de direção](ponte/ANIMACAO.md#movimento) explica como usar os personagens originais, aplicar poses, gerar passes e testar os modelos opcionais. O perfil `--perfil movimento` acrescenta a captura em CPU. A instalação básica já permite importar poses.

**[Dirija uma cena 3D](ponte/PERFORMANCE.md#português)** com golpes personalizados, captura por câmeras calibradas, figurinos articulados, edição no Blender e redesenho por quadro. Comece com `coreografar_3d` e envie `fonte` como `poses` para `filmar_3d`. Use `direcao="combate"`, `ambiente="floresta"` e `som_ambiente=true` para filmar os golpes e as reações com vegetação animada e som estéreo.

## Anime seus desenhos

Para anime em 2D, use [animar_tracos](ponte/ANIMACAO.md) com poses desenhadas pela IA conectada ou por um artista. Controle contornos, sombras e pausas por camada.

Use `animar_imagem` com um PNG de corpo inteiro ou uma prancha de poses. Confira [exemplos e limites](ponte/PRANCHAS.md#português). Para animar por rede neural consulte `recomendar_fluxo` com a imagem antes de pedir `estilizar_video`. Para [dublagem por ator](ponte/DIALOGO.md), use `montar_dialogo`. Compare episódios com `revisar_continuidade`.

## Escolha onde executar

Instale na sua máquina Windows ou Linux. O download inclui código, receitas e imagens de apoio ao editor. Os vídeos prontos e os pesos dos modelos ficam fora do pacote. Para conectar uma IA que roda em outro lugar, use o [guia de instalação no seu servidor](remoto/README.md). A instalação é independente e o acesso remoto é opcional.

**Se você já usou uma versão anterior**, guarde seus projetos, alterações locais e configurações. Use uma pasta nova para o código. O histórico do repositório foi reescrito para retirar os vídeos.

## Instale

Use Python 3.12 de 64 bits com venv e pip. [Baixe o código da versão](https://github.com/felipesistemas2026moc/crossing-mcp/archive/refs/tags/v0.3.0-beta.1.zip), extraia em uma pasta gravável e abra o terminal nela. O perfil básico atende ao exemplo 3D sem baixar pesos de IA.

**Windows · PowerShell**

```powershell
& ".\Install Crossing.cmd" --perfil basico
```

**Linux · terminal**

```sh
sh instalar.sh --perfil basico
```

Para produzir a partir de uma ideia, repita com `--perfil criador`. Para conhecer os downloads antes de instalá-los, acrescente `--planejar`. Consulte o [guia de instalação](instalacao/README.md). O acelerador de vídeo neural é opcional e pode exigir mais de 18 GB adicionais.

## Conecte sua IA

No cliente MCP, crie um servidor local por entrada e saída padrão. Use caminhos absolutos. No Windows troque o comando por `C:\Crossing\.venv\Scripts\python.exe` e ajuste o caminho do script. Em JSON, use barras normais ou escape as barras invertidas.

```json
{
  "mcpServers": {
    "crossing": {
      "command": "/opt/crossing/.venv/bin/python",
      "args": ["-I", "-B", "/opt/crossing/instalacao/executar.py", "mcp"]
    }
  }
}
```

Se preferir o Codex CLI, rode na raiz extraída em Linux com o Codex instalado.

```sh
codex mcp add crossing -- "$PWD/.venv/bin/python" -I -B "$PWD/instalacao/executar.py" mcp
```

Para clientes sem MCP, use a [API local](ponte/API.md). Ela oferece OpenAPI e catálogos de ferramentas para diferentes formatos de chamada. O aplicativo que chama a API controla a escolha do provedor e o envio de dados. Um chat sem acesso às ferramentas locais precisa de um cliente intermediário.

## Quem escreve o roteiro

Para usar exclusivamente a voz do cliente, defina `TRAVESSIA_VOZ=cliente` antes de iniciar o processo. Para produzir sem fala, use `criar_filme` sem `voz`.

Por padrão, o agente conectado escreve as falas e preenche `roteiro`. Para usar narração própria, envie o áudio em `audio_narracao`, como `midia/fala.wav`. Você pode entregar o SRT em `legendas_prontas` ou solicitar a transcrição. Se preferir uma voz do catálogo, omita o áudio e escolha `voz="Helena"`, `"Cadu"` ou `"Faber"`.

Para delegar a escrita, omita o roteiro e escolha `roteirista="servidor"`. Passe um identificador de `modelos_ia` no campo `modelo`. Há opções de texto integradas de 1,5 e 4 bilhões de parâmetros. Também é possível escolher um modelo maior já carregado em Ollama ou em servidor local compatível com Chat Completions. O limite depende da máquina e do provedor. Com `TRAVESSIA_DIRECAO=cliente`, a IA conectada assume a direção e não há chamadas aos modelos locais de linguagem ou de crítica visual.

## Faça o primeiro filme

Peça à IA conectada

> Use o Crossing. Rode diagnosticar e avaliar_trabalho. Crie o projeto com exemplo, mostre uma prévia e exporte em rascunho. Acompanhe tarefa até concluir, confira o controle de qualidade e me mostre o caminho do MP4.

O material fica em `Filmes/`. Coloque suas mídias em `Filmes/midia/`. O servidor recebe nomes relativos como `midia/entrada.mp4` e grava as exportações em `Filmes/exportados/`. Use `recentes` para reencontrar o projeto. O Studio e o MCP têm formatos de projeto próprios. `render_studio` aceita ZIP do Studio.

| Objetivo | Ferramentas |
| --- | --- |
| Escolher técnica e modelos | `diagnosticar`, `avaliar_trabalho`, `modelos_ia`, `medir_servidor` |
| Dirigir um anime | `exemplo_anime`, `dirigir_ator`, [camadas e desenhos próprios](ponte/ANIMACAO.md) |
| Criar ou editar | `produzir_ideia`, `planejar`, `criar_filme`, `editar`, `previa` |
| Preparar voz e som | `narrar`, `transcrever`, `sincronizar`, `efeitos_sonoros` em `produzir_ideia` |
| Conferir o resultado | `revisar_arte`, `revisar_movimento`, `revisar`, `exportar` |
| Montar capítulos | `criar_serie`, `consultar_serie`, `exportar_serie` |
| Reutilizar decisões | `estilos`, `salvar_estilo`, `preferencias` com autorização |

Leia o [guia de produção](ponte/README.md), [movimento e Lume](ponte/MOVIMENTO.md), [capítulos](ponte/CAPITULOS.md) e [colaboração por SSH](ponte/DISTRIBUIR.md).

## Limites da beta

- A pesquisa é opcional. Apenas o termo autorizado é enviado à Wikipédia em português. Também é possível fornecer resumos sem acessar a rede. A correspondência lexical e os pareceres da IA podem errar. Confira fatos e direitos de uso.
- O personagem Lume é uma animação 2D articulada. A sincronização aproxima os movimentos da boca. A revisão de continuidade aponta diferenças prováveis e não garante identidade entre planos gerados.
- `4k` define a resolução de exportação. A qualidade depende do material de entrada. O modo neural depende do dispositivo, da memória e dos drivers.
- O acesso público ao código não abre a biblioteca nem o servidor de quem o criou. Use uma conta local dedicada e somente clientes confiáveis.

## Licença

Copyright © 2026 Felipe Sistemas. O código original do Crossing MCP, antes chamado Travessia MCP, é software livre sob a [GNU GPL versão 3](LICENSE) ou, a seu critério, qualquer versão posterior publicada pela Free Software Foundation (SPDX `GPL-3.0-or-later`). O programa é fornecido sem garantia, nos limites da lei. Ao redistribuir, mantenha os avisos e a licença, identifique alterações e disponibilize o código-fonte correspondente nos termos da GPL. Os [componentes de terceiros](TERCEIROS.md) têm licenças próprias. A GPL não se estende automaticamente aos vídeos que você criar.

Quem já usa o Travessia pode manter as variáveis `TRAVESSIA_*`, o nome do servidor no cliente e os caminhos de mídia. A interface e os nomes das ferramentas continuam em português.

[Notas da versão](RELEASE.md) · [Contribuir e avaliar](CONTRIBUTING.md) · [Segurança](SECURITY.md) · [Licença](LICENSE) · [Componentes externos](TERCEIROS.md)
