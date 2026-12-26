<p align="center"><img src="desktop/web/brand.svg" width="68" alt=""></p>
<h1 align="center">Travessia MCP</h1>
<p align="center"><b>Do roteiro ao vídeo, com a IA que você escolher.</b><br>
0.1.0-beta.1 · Windows e Linux · Português do Brasil · <a href="README.en.md">English</a></p>

[![Anéis e luz • cena nativa do Travessia](demo/assets/imagens/03-aneis.jpg)](https://github.com/felipesistemas2026moc/travessia-mcp/releases/download/v0.1.0-beta.1/aneis.mp4)

Um agente conectado por MCP ou HTTP pode planejar cenas, dirigir a câmera, narrar em português, sincronizar legendas, revisar a montagem e entregar um MP4. Você pode abrir a prévia, pedir um corte e voltar à revisão anterior. Cada pessoa instala sua própria biblioteca.

**Comece sem conta de serviço de vídeo.** A CPU já monta fotos e clipes, anima o espaço em 3D e dá voz ao personagem Lume com os modelos de fala instalados. A geração de clipes por difusão é uma opção separada para GPU compatível. Um modelo de linguagem sozinho não gera os fotogramas. Clientes de IA externos podem cobrar pelo uso.

## Veja o resultado

O motor renderizou sete MP4 em CPU. Seis trazem roteiros fornecidos, imagens originais, voz sintética em português e legendas. O voo sobre o lago é silencioso. Foram gerados em HD a 24 fps. As cenas espaciais são ilustrações. A bebida ORLA é fictícia.

| Assistir ou baixar | Duração | Como foi feito |
| --- | ---: | --- |
| [Hana • Além da colina](exemplos/anime.mp4) | 8 s | Anime com direção de poses, expressões e fala |
| [O vale](exemplos/vale.mp4) | 6 s | Voo sobre montanhas e lago em 3D |
| [Os anéis de Saturno](exemplos/aneis.mp4) | 8,5 s | Voo e planeta com anéis em 3D, voz Helena |
| [Lume e a primeira estrela](exemplos/lume.mp4) | 8,5 s | Personagem com boca e expressão animadas pela fala |
| [ORLA](exemplos/orla.mp4) | 8 s | Três enquadramentos, luz e som de bolhas |
| [Antes do sol](exemplos/mata.mp4) | 9 s | Paisagem ilustrada em camadas e voz Faber |
| [Mude o ponto de vista](exemplos/vertical.mp4) | 7 s | Viagem espacial em formato 9∶16 |

Se o GitHub não mostrar o player, use **Download raw file**. [Receitas e reprodução](exemplos/README.md) · [Arquivos da versão](https://github.com/felipesistemas2026moc/travessia-mcp/releases/tag/v0.1.0-beta.1)

## Instale

Use Python 3.12 de 64 bits com venv e pip. [Baixe o código da versão](https://github.com/felipesistemas2026moc/travessia-mcp/archive/refs/tags/v0.1.0-beta.1.zip), extraia em uma pasta gravável e abra o terminal nela. O perfil básico atende ao exemplo 3D sem baixar pesos de IA.

**Windows · PowerShell**

```powershell
& ".\Instalar Travessia.cmd" --perfil basico
```

**Linux · terminal**

```sh
sh instalar.sh --perfil basico
```

Para produzir a partir de uma ideia, repita com `--perfil criador`. Para conhecer os downloads antes de instalá-los, acrescente `--planejar`. Consulte o [guia de instalação](instalacao/README.md). O acelerador de vídeo neural é opcional e pode exigir mais de 18 GB adicionais.

## Conecte sua IA

No cliente MCP, crie um servidor local por entrada e saída padrão. Use caminhos absolutos. No Windows troque o comando por `C:\Travessia\.venv\Scripts\python.exe` e ajuste o caminho do script. Em JSON, use barras normais ou escape as barras invertidas.

```json
{
  "mcpServers": {
    "travessia": {
      "command": "/opt/travessia/.venv/bin/python",
      "args": ["-I", "-B", "/opt/travessia/instalacao/executar.py", "mcp"]
    }
  }
}
```

Se preferir o Codex CLI, rode na raiz extraída em Linux com o Codex instalado.

```sh
codex mcp add travessia -- "$PWD/.venv/bin/python" -I -B "$PWD/instalacao/executar.py" mcp
```

Para clientes sem MCP, use a [API local](ponte/API.md). Ela oferece OpenAPI e catálogos de ferramentas para diferentes formatos de chamada. O aplicativo que chama a API controla a escolha do provedor e o envio de dados. Um chat sem acesso às ferramentas locais precisa de um cliente intermediário.

## Quem escreve o roteiro

Por padrão, o agente conectado escreve as falas e preenche `roteiro`. Para usar narração própria, envie o áudio em `audio_narracao`, como `midia/fala.wav`. Você pode entregar o SRT em `legendas_prontas` ou solicitar a transcrição. Se preferir uma voz do catálogo, omita o áudio e escolha `voz="Helena"`, `"Cadu"` ou `"Faber"`.

Para delegar a escrita, omita o roteiro e escolha `roteirista="servidor"`. Passe um identificador de `modelos_ia` no campo `modelo`. Há opções de texto integradas de 1,5 e 4 bilhões de parâmetros. Também é possível escolher um modelo maior já carregado em Ollama ou em servidor local compatível com Chat Completions. O limite depende da máquina e do provedor. Com `TRAVESSIA_DIRECAO=cliente`, a IA conectada assume a direção e não há chamadas aos modelos locais de linguagem ou de crítica visual.

## Faça o primeiro filme

Peça à IA conectada

> Use o Travessia. Rode diagnosticar e avaliar_trabalho. Crie o projeto com exemplo, mostre uma prévia e exporte em rascunho. Acompanhe tarefa até concluir, confira o controle de qualidade e me mostre o caminho do MP4.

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
- `4k` define a resolução de exportação. A qualidade depende do material de entrada. O modo neural depende do dispositivo, da memória e dos drivers. As demonstrações desta versão não usaram Wan.
- O acesso público ao código não abre a biblioteca nem o servidor de quem o criou. Use uma conta local dedicada e somente clientes confiáveis.

[Notas da versão](RELEASE.md) · [Contribuir e avaliar](CONTRIBUTING.md) · [Segurança](SECURITY.md) · [Licença](LICENSE) · [Componentes externos](TERCEIROS.md)
