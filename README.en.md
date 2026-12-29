<p align="center"><img src="desktop/web/brand.svg" width="68" alt=""></p>
<h1 align="center">Crossing MCP</h1>
<p align="center"><b>Plan shots, connect ComfyUI and render MP4s from your MCP client.</b><br>
0.3.0-beta.35 · Linux server · Optional Windows client · <a href="README.pt-BR.md">Português do Brasil</a></p>

[**Render an astronomy script on CPU**](exemplos/COSMOS.md)

Fly through planetary cloud layers, use local Whisper timing and turn scene titles and subtitles on or off independently. [Try the two-shot example](exemplos/COSMOS.md#documentary-flight-titles-and-subtitles).

[**Reuse a 2D motion across characters**](exemplos/MOTION_2D.md)

[**Run the four-second benchmark**](exemplos/SHOT_GUIDE.md#first-render-on-linux) · [Direct a shot list](exemplos/SHOT_GUIDE.md#choose-a-renderer) · [Connect a GPU](exemplos/SHOT_GUIDE.md#try-a-connected-gpu) · [Share results](https://github.com/felipesistemas2026moc/crossing-mcp/discussions)

[CPU container](instalacao/DOCKER.md) · [Tool permissions](remoto/PERMISSIONS.md)

**Try it on CPU first.** Set up the basic profile and run `.venv/bin/python -IB exemplos/benchmark.py` on Linux. Crossing makes a supernova and a black hole, joins the shots and checks the video. The benchmark uses a disposable library. It prints a small JSON report.

**Bring your own ComfyUI installation.** Send typed shot lists with `produzir_roteiro` and inspect the plan before spending GPU time. This beta includes Wan text and image workflows, controls for compatible models and a private SSH option. Hardware testing is welcome. Model weights, private artwork and hosted inference are excluded.

[Art review and sound](ponte/CURADORIA.md) · [2D rigs and contacts](ponte/ARTICULACAO.md) · [Inbetween tests](ponte/ENTREMEIOS.md) · [Orbital descent](ponte/PLANETA.md)

[Animate a sheet of cels](GUIDE.en.md#animate-a-sheet-of-cels) with private libraries, split screens, timed effects and optional neural enlargement.

[Train a private inbetween model](GUIDE.en.md#train-and-use-a-private-inbetween-model) · [Direct layered shots, reuse movement and render space scenes](GUIDE.en.md#directed-animation-and-motion-studies)

[Production checks](GUIDE.en.md#production-checks) cover hardware profiles, pilot timing, motion review, resumable redraw and measured audio mixing.

[**English field guide**](GUIDE.en.md) · [Sample projects](exemplos/README.md) · [Private remote access](remoto/README.md) · [GPL-3.0-or-later](LICENSE)

An agent connected over MCP or HTTP can plan scenes, direct the camera, narrate in Brazilian Portuguese, sync captions, review the edit and export an MP4. You can preview the film, request a cut and return to an earlier revision. Each installation has its own media library.

**Get started without a video service account.** The CPU can assemble photos and clips, animate 3D space scenes and give Lume a voice with the speech models installed. Diffusion video generation is an optional feature for compatible GPUs. Crossing renders the frames separately from the language model. External AI clients may charge for use.

**To animate a fight**, ask your agent to check `recursos_acao` and preview the choreography. The [motion guide](GUIDE.en.md#choreography) covers pose editing, animation passes and optional models. Use `--perfil movimento` to install CPU capture. The basic profile already imports poses.

**[Direct a 3D performance](ponte/PERFORMANCE.md)** with a custom attack sequence, calibrated multi-camera capture, an editable Blender rig and frame-by-frame neural finishing. Start with `coreografar_3d`, then pass its `fonte` to `filmar_3d` as `poses` to render a fixed-camera rehearsal. Try `direcao="combate"`, `ambiente="floresta"` and `som_ambiente=true` for a second take with impact cuts, moving foliage and stereo effects.

## Animate your own artwork

For drawn anime, [animate outlines and flat shadows](GUIDE.en.md#draw-a-shot-in-2d) with `animar_tracos`. The connected artist or agent supplies key drawings. You can hold a pose, animate a curve or replace the silhouette at a cut.

Start with a transparent full-body drawing or a sheet of hand-drawn poses. Ask for `animar_imagem` and review a frame at the middle of each movement. The [motion guide](ponte/PRANCHAS.md) includes ready-to-use examples, the COCO18 joint order and tips on avoiding sliding feet. For image-to-video on GPU, call `recomendar_fluxo` before `estilizar_video`.

Use `montar_dialogo` for character-specific lines, pauses and expression. Check changes across episodes with `revisar_continuidade`. For a short lighting test, `planejar_3d` can now render the pose volumes using Blender Cycles.

## Choose where to run Crossing

Start on your own Windows or Linux computer. The installer sets up a local Python environment. You bring your AI client and choose which files to import. The repository includes project recipes, source code and a few stills for the editor. Rendered videos and model weights stay out of the download.

| I want to | Start with |
| --- | --- |
| Connect an AI running on this computer | [Local MCP setup](#connect-your-ai) |
| Connect a client running elsewhere | [Host a private HTTPS endpoint on your Linux server](remoto/README.md) |
| Build a client with function calling | [Local HTTP API](ponte/API.md) or the [remote tool catalog](remoto/README.md#tool-calling) |
| Make my first clip | [Guide with working JSON](GUIDE.en.md#shot-1--fly-across-a-lake) |

**Upgrading from beta.5 or earlier** — Back up your projects, local changes and settings, then use a fresh folder. The repository history was rewritten to remove large video files.

## Install

Use 64-bit Python 3.12 with venv and pip. [Download the release source code](https://github.com/felipesistemas2026moc/crossing-mcp/archive/refs/tags/v0.3.0-beta.35.zip), extract it to a writable folder and open a terminal there. The basic profile runs the 3D example without downloading model weights.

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
- `4k` sets the export resolution. Quality depends on the source media. Neural generation depends on hardware, memory and drivers.
- The public repository provides no access to the maintainer’s server or library. Use a dedicated local account and connect only trusted clients.

## License

Copyright © 2026 Felipe Sistemas. The original code of Crossing MCP, formerly Travessia MCP, is free software. You may redistribute and modify it under the [GNU General Public License](LICENSE) as published by the Free Software Foundation, either version 3 or, at your option, any later version (SPDX `GPL-3.0-or-later`). It is distributed without warranty to the extent permitted by law. See [third-party notices](TERCEIROS.md) for separate terms covering fonts, models and dependencies. Rendering a video does not automatically put the video under the GPL.

Existing installations can keep the `TRAVESSIA_*` environment variables, client aliases and media paths. The interface and tool names remain in Portuguese.

[Release notes](RELEASE.md) · [Contribute and share feedback](CONTRIBUTING.md) · [Security](SECURITY.md) · [License](LICENSE) · [Third-party components](TERCEIROS.md)
