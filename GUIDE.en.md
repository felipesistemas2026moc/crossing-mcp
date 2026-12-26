# Crossing MCP · English field guide

**0.1.0-beta.5** · [Get started](README.en.md) · [Example projects](exemplos/planos.json) · [Release](https://github.com/felipesistemas2026moc/crossing-mcp/releases/tag/v0.1.0-beta.5)

You can direct Crossing in English. Keep the Portuguese tool names, field names and option values exactly as written. Your titles, dialogue and captions can be in English.

## Choreography

1. Ask the client to call `avaliar_trabalho` and `recursos_acao`. Check the missing requirements on this machine. Keep direction and approval in the connected client. No job installs a model or starts ComfyUI.
2. Try `criar_duelo` with `{"direcao":{"estilo":"cinema","hitstop":3},"resolucao":"rascunho"}` and inspect `previa`. Compare [Clash](https://felipesistemas2026moc.github.io/crossing-mcp/#confronto) with the earlier cut. Omitting `direcao` preserves the earlier camera. Set `direcao.tomadas` to `[{"segundo":0},{"segundo":0.7,"alvo":"olhar_hana","corte":true},{"segundo":1.2,"alvo":"geral","corte":true}]` to insert an eye close-up. Use `direcao.passe` to isolate the background, actors, masks or effects on solid backgrounds.
3. Get a skeleton from `poses_duelo` or [import or capture motion](ponte/CAPTURA.md). Set `--perfil movimento` for CPU detection. Inspect coverage and identity at crossings. Try `montar_poses` with `{"trechos":[{"poses":"gerados/FILE.json","inicio":0,"fim":2,"velocidade":1.25}]}`. Replace the path with the returned source. Run `animar_poses` with `passe` set to `esqueleto`, then `final`. The retargeting uses the built-in drawings. Props and facial performances need separate direction.
4. Use `planejar_3d` to [block a shot and export depth and line guides](ponte/BLOQUEIO.md). Set `comparar` to `true` to create a [four-way preview](https://felipesistemas2026moc.github.io/crossing-mcp/#passes). Depth from a 2D skeleton is an estimate. Fetch generated JSON, ZIP and BLEND files with authenticated `GET /v1/artefatos/gerados/NAME` and MP4 clips at `GET /v1/videos/gerados/NAME`. For uploads, `importar_midia` accepts `video` or `poses`. Uploaded reference video loses its audio.
5. Only run `estilizar_video` when the [selected workflow](ponte/NEURAL.md) is available. Poll queued jobs with `tarefa`. Check hands, edges, identity and timing before scaling up. CPU-only users can still animate drawings and edit existing clips.
6. Try `finalizar_movimento` on a constant-rate MP4 up to 30 seconds. Pass protected times in seconds in `preservar`. Review the result at normal speed as well as with `revisar_fluidez`. Optical flow can distort crossing limbs. Frame timing alone cannot assess animation quality.

## Eclipse

[Watch the duel](https://felipesistemas2026moc.github.io/crossing-mcp/#duelo) · [Original panorama](exemplos/eclipse.png)

Ask your agent to call `preparar_duelo` with a setting and musical direction. It returns separate image, ambience, score and effects briefs. Your client generates the media with its own tools or supplies existing files. Crossing animates two original fighters, their weapons and the arena with a nine-second choreography. A different background changes the distant landscape. Custom character drawings belong in `@anime`.

1. Upload one file at a time with `importar_midia`. The client reads up to 16 MiB, encodes the bytes directly as `dados_base64`, and sets `tipo` to `imagem` or `audio`. With the local API running, try `python -I -B instalacao/enviar_midia.py imagem exemplos/eclipse.png` in a terminal.
2. Pass each returned `fonte` to `criar_duelo` as `fundo`, `ambiente`, `trilha`, `efeitos` or `voz`. All are optional. Use the same five increasing times in `golpes` for planning and rendering. Keep gaps of at least 0.25 s including the endpoints. Reposition the sound cues to match.
3. Use `montar_efeitos` to place up to 60 cues in a stereo WAV. Each event has a source (`fonte`), placement (`instante`), trim start (`inicio`), length (`duracao`), gain (`ganho`) and left/right pan (`panoramica`, from −1 to 1). Times are in seconds.
4. Listen to a short take with `ouvir_trecho` before committing to a performance. You may place an approved sample at `midia/referencia-voz.wav` for comparison. The tool returns up to 12 seconds of mono WAV. It does not clone voices.
5. Check `previa` around each contact, call `exportar` and poll `tarefa`. Inspect the MP4 with `revisar_fluidez`. Coverage is limited to 30 seconds, 1,800 frames and 5.4 billion decoded pixels. Check `parcial`. Review flagged cuts and motion by eye.
6. Compare scores with `mixar_som`. It copies the video packets to a new MP4, mutes the previous mix by default and ducks the background under a separate voice track. Supply the MP4 or the ID of an exported revision. Call `ouvir_trecho` on each version to compare.

## Watch in English

Download the MP4 and the matching English SRT into the same folder. Open the video in a player that supports external subtitles. Add the SRT as a subtitle track, select English and set the track position to **top center** so the translation leaves the original Portuguese captions visible.

| Film | English subtitles |
| --- | --- |
| [The rings of Saturn](exemplos/aneis.mp4) | [aneis.en.srt](exemplos/aneis.en.srt) |
| [Lume and the first star](exemplos/lume.mp4) | [lume.en.srt](exemplos/lume.en.srt) |
| [Before sunrise](exemplos/mata.mp4) | [mata.en.srt](exemplos/mata.en.srt) |
| [Change your perspective](exemplos/vertical.mp4) | [vertical.en.srt](exemplos/vertical.en.srt) |
| [ORLA](exemplos/orla.mp4) | [orla.en.srt](exemplos/orla.en.srt) |
| [Hana • The Light Is Back](exemplos/anime.mp4) | [anime.en.srt](exemplos/anime.en.srt) |

[The valley](exemplos/vale.mp4) has ambient sound only. Listen for the wind and water.

## Set up the editor

Run `& ".\Install Crossing.cmd" --perfil basico` in Windows PowerShell or `sh instalar.sh --perfil basico` on Linux from the extracted folder. Connect your client with the [stdio configuration](README.en.md#connect-your-ai). Call `diagnosticar` with `{}` to inspect the installation.

The following blocks are complete argument objects for **`criar_filme`**. Send one at a time. Both use built-in scenes and work without recordings or model weights. Each call saves a project and returns its `projeto` identifier.

## Shot 1 · Fly across a lake

Let the islands reveal the depth of the valley. The native `@vale` source draws the landscape and controls the flight. This six-second study is silent. The released film adds ambient audio.

```json
{
  "filme": {
    "nome": "Across the lake",
    "resolucao": "hd",
    "fps": 24,
    "cenas": [
      {"fonte": "@vale", "duracao": 6, "semente": 42}
    ]
  }
}
```

## Shot 2 · Direct a performance

Hana notices something, waves, then brings her hand to her chest. Keep the last pose long enough for the viewer to read the expression.

```json
{
  "filme": {
    "nome": "A familiar face",
    "resolucao": "hd",
    "fps": 24,
    "cenas": [{
      "fonte": "@anime",
      "duracao": 5,
      "anime": {
        "cenario": "cidade",
        "camera": [-0.7, 0.3, 0.6, -0.2],
        "cadencia": 12,
        "atores": [{
          "nome": "Hana",
          "chaves": [
            {"segundo": 0, "x": 0.36, "y": 0.61, "escala": 1.12, "pose": "repouso", "expressao": "surpresa"},
            {"segundo": 1.2, "x": 0.43, "y": 0.63, "escala": 1.2, "pose": "acenar", "expressao": "alegre"},
            {"segundo": 3.8, "x": 0.51, "y": 0.72, "escala": 1.54, "pose": "peito", "olhar": 0.3}
          ]
        }]
      }
    }]
  }
}
```

The four numbers in `anime.camera` are the starting and ending x/y coordinates, each between −1 and 1. Try `campo` for a meadow or `noite` for moonlight. Set `atores` to an empty array for an establishing shot. Actor positions use fractions of the screen. Key times are in seconds.

For a two-shot edit, put both scene objects in one `cenas` array. Add `"transicao": "desfocar", "fusao": 0.375` to the **outgoing** scene for a focus change. Choose `panorama` for a sweeping horizontal cut. At 24 fps the overlap removes nine frames from the combined running time.

## Preview, export and verify

1. Use the returned project ID in `abrir_filme`. Request a still with `previa` and arguments `{"projeto":"PROJECT_ID","segundo":1.2}`. Replace the placeholder everywhere. Compare the anime shot at 0, 1.2 and 3.8 seconds.
2. Adjust an actor with `dirigir_ator` or the edit with `editar`. Scene and actor numbers start at 1. Keep the new revision ID for the next step.
3. Call `exportar` with `{"projeto":"PROJECT_ID","rascunho":true}`. Save the returned `tarefa` ID separately.
4. Poll `tarefa` with `{"tarefa":"TASK_ID","esperar":10}` while `estado` is `fila` or `executando`. On `erro` or `cancelada`, read `mensagem`. On `concluida`, inspect `resultado` and play the MP4 at `resultado.fonte` relative to `Filmes/`.
5. Repeat the export and polling steps with `rascunho` set to `false`. Call `revisar` with `projeto` and the final relative path in `video`. Check the report, watch the cuts and listen for clipped speech. Use `recentes` to recover an ID later.

## Bring your AI's voice

Place an authorized recording and optional UTF-8 SRT in `Filmes/midia/`. For `produzir_ideia`, send `ideia`, the exact spoken text in `roteiro`, and `audio_narracao` set to `midia/narration.wav`. Supply `legendas_prontas` as `midia/narration.srt` or install Whisper for automatic captions. Omit `voz`, `ritmo` and `interpretacao`. This tool queues production directly. Follow the returned task.

For a hand-directed `criar_filme` project, the corresponding file fields inside `filme` are `voz` and `legendas`. Set `falar` to `true` on the speaking actor. Avoid placing a scene caption over an SRT cue. The [release plans](exemplos/planos.json) list the media paths to supply under `midia/` when reproducing individual edits.

Set `TRAVESSIA_VOZ=cliente` in the server environment to disable speech synthesis. Set `TRAVESSIA_DIRECAO=cliente` to keep writing and critique with the connected client. Restart the server after changing these settings.

## Connect other models over HTTP

Start the local bridge in an interactive terminal with `.venv/bin/python -I -B instalacao/executar.py api-terminal` on Linux or `.\.venv\Scripts\python.exe -I -B instalacao/executar.py api-terminal` in PowerShell. Keep the temporary credential in the client and send it in the `Authorization: Bearer TOKEN` header. Keep it out of prompts and logs.

Use `http://127.0.0.1:17640` as the base URL. Fetch `GET /openapi.json` or `GET /v1/tools`. Send either example above as an application/json body to `POST /v1/tools/criar_filme`. The client decides which requests to run and what data reaches the model. Press Enter in the terminal to close the bridge. See the [API reference](ponte/API.md) for catalog formats and SSH forwarding.

## Direct the action

[Hana • Prism](exemplos/acao.mp4) is a dialogue-free eight-second rooftop sequence. The camera follows the runner, slows at the top of the leap and reacts to the landing. The sound effects in the MP4 came from the client. This silent example needs no external files. Send the JSON to `criar_filme`.

```json
{"filme":{"nome":"Prism","fps":60,"resolucao":"fullhd","cenas":[{"fonte":"@acao","duracao":8,"intensidade":1,"semente":42,"batidas_acao":[0.62,3.06,4.51,5.34,6.565]}]}}
```

The five time marks are the launch, takeoff, first strike, landing and second strike. Keep them in order with at least 0.2 seconds between events, including the start and end. Set `inverter_acao` to `true` to reverse the screen direction. For a two-second slow-motion replay, set `inicio` to 4, `velocidade` to 0.5 and `duracao` to 2. Reposition your sound cues after retiming. This source has one built-in choreography. Use your own sprites in `@anime` for different characters.
