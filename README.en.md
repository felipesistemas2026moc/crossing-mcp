<p align="center"><img src="desktop/web/brand.svg" width="68" alt=""></p>
<h1 align="center">Crossing MCP</h1>
<p align="center"><b>From script to video with the AI of your choice.</b><br>
0.1.0-beta.5 · Windows and Linux · Brazilian Portuguese · <a href="README.md">Português do Brasil</a></p>

[**English field guide**](GUIDE.en.md) · [Six English subtitle files](GUIDE.en.md#watch-in-english) · [GPL-3.0-or-later](LICENSE)

[![Eclipse • Hana and Vesper](exemplos/eclipse.png)](https://felipesistemas2026moc.github.io/crossing-mcp/#confronto)

An agent connected over MCP or HTTP can plan scenes, direct the camera, narrate in Brazilian Portuguese, sync captions, review the edit and export an MP4. You can preview the film, request a cut and return to an earlier revision. Each installation has its own media library.

**Get started without a video service account.** The CPU can assemble photos and clips, animate 3D space scenes and give Lume a voice with the speech models installed. Diffusion video generation is an optional feature for compatible GPUs. Crossing renders the frames separately from the language model. External AI clients may charge for use.

**To animate a fight**, ask your agent to check `recursos_acao` and preview the choreography. The [motion guide](GUIDE.en.md#choreography) covers pose editing, animation passes and optional models. Use `--perfil movimento` to install CPU capture. The basic profile already imports poses.

## Watch the results

[**Watch Eclipse**](https://felipesistemas2026moc.github.io/crossing-mcp/#confronto) · [Direct the duel and sound](GUIDE.en.md#eclipse) · [Download MP4](https://github.com/felipesistemas2026moc/crossing-mcp/releases/download/v0.1.0-beta.5/confronto.mp4)

The CPU engine rendered both versions of Eclipse and [Hana • Prism](https://github.com/felipesistemas2026moc/crossing-mcp/releases/download/v0.1.0-beta.5/acao.mp4) in Full HD at 60 fps and the seven earlier films in HD at 24 fps. Six feature original scripts and images, synthetic Portuguese narration and captions. The flight over the lake features water and wind. The client supplied a Brazilian Portuguese voice created with Sound. You can use your own recordings without a Sound account. The space scenes are illustrations. ORLA is a fictional drink. Eclipse features an original instrumental score, wind and timed effects.

| Watch or download | Duration | How it was made |
| --- | ---: | --- |
| [Eclipse • Clash](exemplos/confronto.mp4) | 9 s | Moving camera, new cuts and impact holds at 60 fps |
| [Eclipse • Four passes](exemplos/passes.mp4) | 9 s | Silent HD comparison of volume, masks, estimated depth and contours at 30 fps |
| [Eclipse • Hana and Vesper](exemplos/duelo.mp4) | 9 s | Two articulated characters, five blade contacts and an aerial exchange at 60 fps |
| [Hana • Prism](exemplos/acao.mp4) | 8 s | A rooftop sprint, a vault and two strikes. [Direct the action](GUIDE.en.md#direct-the-action) |
| [The rings of Saturn](exemplos/aneis.mp4) | 8.5 s | A 3D flight past a ringed planet with a focus transition |
| [Lume and the first star](exemplos/lume.mp4) | 8.5 s | A character whose mouth and expression respond to speech |
| [ORLA](exemplos/orla.mp4) | 8 s | Three camera angles, a focus pull and the sound of a can opening |
| [Before sunrise](exemplos/mata.mp4) | 9 s | A layered landscape illustration with a voice-over |
| [Change your perspective](exemplos/vertical.mp4) | 7 s | A journey through space in 9∶16 portrait format |
| [Hana • The Light Is Back](exemplos/anime.mp4) | 8 s | Anime with poses, facial expressions and spoken dialogue. [Animation guide](ponte/ANIMACAO.md) |
| [The valley](exemplos/vale.mp4) | 6 s | Mountains and lake reflections during a banked flight between islands |

If GitHub does not show the player, select **Download raw file**. [Recipes and reproduction steps](exemplos/README.md) · [Release files](https://github.com/felipesistemas2026moc/crossing-mcp/releases/tag/v0.1.0-beta.5)

## Install

Use 64-bit Python 3.12 with venv and pip. [Download the release source code](https://github.com/felipesistemas2026moc/crossing-mcp/archive/refs/tags/v0.1.0-beta.5.zip), extract it to a writable folder and open a terminal there. The basic profile runs the 3D example without downloading model weights.

**Windows · PowerShell**

```powershell
& ".\Install Crossing.cmd" --perfil basico
```

**Linux · terminal**

```sh
sh instalar.sh --perfil basico
```

To produce a video from an idea, run the installer again with `--perfil criador`. Add `--planejar` to preview the downloads before installing them. See the [installation guide](instalacao/README.md). The optional neural video accelerator may require more than 18 GB of additional storage.

## Connect your AI

Configure a local server in your MCP client using standard input and output (stdio). Use absolute paths. On Windows, change the command to `C:\Crossing\.venv\Scripts\python.exe` and adjust the script path. Use forward slashes or escape backslashes in JSON.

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

If you use Codex CLI on Linux, run this command in the extracted project folder with Codex installed.

```sh
codex mcp add crossing -- "$PWD/.venv/bin/python" -I -B "$PWD/instalacao/executar.py" mcp
```

For clients without MCP support, use the [local API](ponte/API.md). It provides OpenAPI and tool catalogs for different calling conventions. The calling application controls which provider receives your data. A chat without access to local tools needs an intermediary client.

## Make your first film

Try this prompt in your connected AI client.

> Use Crossing. Run diagnosticar and avaliar_trabalho. Create the sample project with exemplo, show me a preview and export a draft. Follow tarefa through completion, check the quality report and show me the MP4 path.

For `produzir_ideia`, the connected client writes the script by default (`roteirista="cliente"`) and supplies it in `roteiro`. Where server-side writing is available, explicitly set `roteirista="servidor"` and omit `roteiro` to delegate it.

Set `TRAVESSIA_VOZ=cliente` to disable speech synthesis and use only client audio. To work without speech, omit `voz` from `criar_filme`.

To use your own recorded narration, supply the matching script in `roteiro` and an audio file in `audio_narracao`, such as `midia/narracao.wav`. Leave out `voz`, `ritmo` and `interpretacao`. You can also pass an existing SRT file in `legendas_prontas`, such as `midia/narracao.srt`. Otherwise, install Whisper for automatic captions.

The library lives in `Filmes/`. Add your media to `Filmes/midia/`. The server accepts relative names such as `midia/entrada.mp4` and writes exports to `Filmes/exportados/`. Use `recentes` to find a project again. Studio and MCP have their own project formats. `render_studio` accepts a Studio ZIP file.

| Goal | Tools |
| --- | --- |
| Choose a technique and models | `diagnosticar`, `avaliar_trabalho`, `modelos_ia`, `medir_servidor` |
| Create or edit | `produzir_ideia`, `planejar`, `criar_filme`, `editar`, `previa` |
| Prepare narration and sound | `narrar`, `transcrever`, `sincronizar`, `efeitos_sonoros` in `produzir_ideia` |
| Review the result | `revisar_arte`, `revisar_movimento`, `revisar`, `exportar` |
| Assemble chapters | `criar_serie`, `consultar_serie`, `exportar_serie` |
| Reuse decisions | `estilos`, `salvar_estilo`, `preferencias` with permission |

Read the [production guide](ponte/README.md), [motion and Lume](ponte/MOVIMENTO.md), [chapters](ponte/CAPITULOS.md) and [collaboration over SSH](ponte/DISTRIBUIR.md).

## Beta limitations

- Research is optional. Crossing sends only the authorized search term to Portuguese Wikipedia. You can also supply offline summaries. Lexical matching and AI reviews can be wrong. Check facts and usage rights.
- Lume is a rigged 2D character. Lip sync approximates mouth movements. Continuity review flags likely differences and cannot guarantee a consistent identity across generated shots.
- `4k` sets the export resolution. Quality depends on the source media. Neural generation depends on hardware, memory and drivers. The demos in this release were rendered without Wan.
- The public repository provides no access to the maintainer’s server or library. Use a dedicated local account and connect only trusted clients.

## License

Copyright © 2026 Felipe Sistemas. The original code of Crossing MCP, formerly Travessia MCP, is free software. You may redistribute and modify it under the [GNU General Public License](LICENSE) as published by the Free Software Foundation, either version 3 or, at your option, any later version (SPDX `GPL-3.0-or-later`). It is distributed without warranty to the extent permitted by law. See [third-party notices](TERCEIROS.md) for separate terms covering fonts, models and dependencies. Rendering a video does not automatically put the video under the GPL.

Existing installations can keep the `TRAVESSIA_*` environment variables, client aliases and media paths. The interface and tool names remain in Portuguese.

[Release notes](RELEASE.md) · [Contribute and share feedback](CONTRIBUTING.md) · [Security](SECURITY.md) · [License](LICENSE) · [Third-party components](TERCEIROS.md)
