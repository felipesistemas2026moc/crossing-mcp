# Direct a short film over MCP

Use these examples with a fresh Crossing server. The language model supplies a shot list. Crossing resolves the available renderers, validates media, queues the job and checks the final MP4. No private library is required for the CPU example.

## First render on Linux

Run these commands at the repository root with Python 3.12 and venv installed.

```sh
sh instalar.sh --perfil basico
.venv/bin/python -IB exemplos/benchmark.py --case cpu
```

This runs the real stdio client, validates a two-shot plan, renders four seconds, decodes the output, checks its hash and removes the temporary library. The JSON has no media or paths. To keep a movie, configure your MCP client with the absolute path to `.venv/bin/python` and arguments `-IB` and the absolute path to `ponte/servidor.py`. Set `CROSSING_PERFIL=rapido` for the short list. Call `perfil_crossing` to check the running and installed versions. Restart the server process and refresh the client's tools after upgrading. An old running server cannot install this check on itself.

Call `produzir_roteiro` with the following arguments.

```json
{
  "validar_apenas": true,
  "semente": 42,
  "qualidade": "previa",
  "roteiro": [
    {"motor": "espaco", "acao": "Supernova", "segundos": 2},
    {"motor": "espaco", "acao": "Black hole with accretion disk", "segundos": 2}
  ]
}
```

Check each entry in `plano.tomadas`. Pass the same arguments with `validar_apenas=false` and copy `plano.assinatura` to `assinatura_esperada`. Poll `tarefa` with the returned task ID and `esperar=2`. A successful job returns `resultado.fonte`, a library handle. Use `cancelar` to request cancellation. A remote GPU may finish an already running job. Crossing never issues a global ComfyUI interrupt.

## Choose a renderer

- `produzir_autonomo` accepts a prompt. Use `validar_apenas=true` first. Recognized CPU scenes, pose sheets, dedicated anime engines and actor transfer each keep their own routing. For a simple generation request with text or one image, auto checks installed ComfyUI workflows before local Wan or FastWan. Set `motor="comfyui"` to require the workflow route. A missing explicit engine stops the job. Use the structured API for shot boundaries and controls.
- `produzir_roteiro` defaults to validation. It supports up to 64 shots, 1–7 whole seconds each, at most 120 seconds total. Use `espaco` for procedural space, `comfyui` for approved workflows or `auto` to try them in order. Fixed workflows accept specific lengths. The older dedicated anime director and actor transfer routes remain in `produzir_autonomo`. Structured runs always render fresh. `refazer` stays on the local cached path.
- `motores_autonomos` reports ready workflow IDs. `recomendar_fluxo` checks exact inputs against installed nodes, weights and available devices. It can also list workflows requiring setup. Automatic production only selects ready workflows. Use `perfil_crossing` with `modo="completo"` for advanced tools and refresh tools/list.
- For a GPU outside the host, see [private GPU](#private-gpu). A GPU alone does not install weights or guarantee a working workflow.

## Try a connected GPU

Configure a compatible ComfyUI server on loopback port 8188, install the weights listed by `recursos_acao` in the full profile, then run the following checks.

```sh
.venv/bin/python -IB exemplos/benchmark.py --case gpu --check
.venv/bin/python -IB exemplos/benchmark.py --case gpu
```

The second command generates a four-second paper boat shot from text, followed by an image-conditioned continuation. It uses your GPU. The first command only checks readiness. Neither command downloads weights. The GPU server may keep inputs and outputs in its own storage. A successful preflight does not certify available memory, speed, identity or motion quality.

For your own shot, use the handles returned by `importar_midia`. Replace the sample path before calling the tool.

```json
{
  "roteiro": [
    {"segundos": 2, "acao": "A paper boat glides along a stream", "camera": "Low tracking shot", "fluxo": "wan-foto-5b", "referencia": "midia/boat.png"},
    {"segundos": 2, "acao": "A ripple gently tilts the boat", "continuar": true, "fluxo": "wan-foto-5b"}
  ],
  "validar_apenas": true
}
```

| Workflow | Controls | Seconds | Native rate |
| --- | --- | --- | --- |
| wan-texto-5b | action text | 1 or 2 | 24 |
| wan-foto-5b | reference image and text | 1 or 2 | 24 |
| wan-animate-14b | reference image and pose video | 3 | 16 |
| wan-vace-1_3b | reference image and guide video | 3 | 16 |
| controlnet-pose, controlnet-profundidade | pose or depth video | 2 | 8 |
| tooncrafter-512 | first and final images | 2 | 8 |
| svd-xt | reference and optional motion strength, omit text | 4 | 6 |
| cameractrl-zoom, cameractrl-pan | selected explicitly, fixed zoom-in or right pan | 2 | 8 |

`acao` and `camera` form a text instruction. The model may interpret that direction differently. `guia`, `pose` and `profundidade` are prepared control media. Use a separate control clip for each shot. Only compatible combinations are allowed. `continuar` derives a reference from the preceding frames, with stabilization when appropriate. It cannot carry a model's internal state. Controls that require the same reference slot are mutually exclusive. Optional `lora` and `forca_lora` require an approved, installed adapter. For continuous sound provide a full-length `audio_continuo`. Silent clips receive a silent audio track.

The final timeline uses 24 fps. Lower-rate sources can repeat exposures. A higher delivery rate does not add drawings. Inspect `resultado.revisar` and each shot's `auditoria` for long holds, lost detail, join warnings and alternating stretch. Global stretch is a tracking heuristic. Perspective and deliberate effects can trigger it, while local anatomy errors can escape detection.

## Native resolution

Operators can set `CROSSING_WAN_SIZE=1280x704` for the two Wan 5B recipes. The image path adjusts orientation for portrait and square inputs. Set `CROSSING_NATIVE_PREVIA`, `CROSSING_NATIVE_PRODUCAO` or `CROSSING_NATIVE_ALTA` for the local CLI. Supply landscape dimensions in multiples of 32 between 128 and 4096 with at most 8,294,400 pixels. Restart after changes. Higher settings increase memory demand. Check `nativa` for generation and `saida` for delivery. The structured editor fits the result into HD or half-size preview with padding. Changing the preview size does not reduce the workload of a fixed neural recipe. Check the [Wan node definition](https://github.com/Comfy-Org/ComfyUI/blob/master/comfy_extras/nodes_wan.py) when updating ComfyUI.

## Private GPU

Only the operator configures destinations. For a separate, trusted Linux GPU box, configure a dedicated SSH alias with a verified host key and key-based authentication. Run ComfyUI on that machine's loopback interface. On the Linux MCP host, change the stdio entry point from `ponte/servidor.py` to `exemplos/gpu_tunnel.py` and append the SSH alias, for example `render-box`. Use absolute paths. The launcher maps a temporary private Unix socket through [OpenSSH local forwarding](https://man.openbsd.org/ssh#L). Keep the client connected until jobs finish. If the connection drops, restart the launcher. The operator is responsible for access and retention on both hosts. Only use material approved for transfer. Client prompts cannot choose a host or submit executable graphs.

## Extend and reproduce

`ponte/decupagem_ia.py` registers Python adapters with a preflight and a render method. Register trusted implementations in the server source, add request validation, and test against a fresh library. For compatible ComfyUI nodes prefer the existing operator-managed workflow catalog in `CROSSING_FLUXOS`. It enforces allowed nodes and recipe hashes. The plan signature covers the submitted shots, resolved graphs, seed, delivery settings and source file metadata. It does not hash GPU weights or guarantee identical pixels across devices.

When sharing results include the release tag, CPU or GPU model, VRAM if applicable, ComfyUI version and benchmark JSON. Remove private data. Record visual findings separately. A simulated HTTP test verifies dispatch and MP4 handling but cannot measure inference quality.
