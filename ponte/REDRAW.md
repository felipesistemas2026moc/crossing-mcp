# Redraw a Crossing video

Use `redesenhar_video` to repaint the frames of a finished animation. Choose `motor="comfyui"` for prompt-guided image-to-image generation or `motor="estilo_onnx"` for a fixed artistic style on the local CPU. The original MP4 remains intact. Start with a short test shot from the library and check the character's face, fine lines, and fast motion before committing to a long run.

## Use the CPU style model

Run `sh instalar.sh --perfil estilo` on Linux or `"Install Crossing.cmd" --perfil estilo` on Windows. The installer checks the pinned revision and SHA-256 of the 6.7 MB Mosaic model. Use `recursos_acao` to check `estilo_onnx`. Use the manual procedure below for an existing Python environment.

Install ONNX Runtime in the worker's Python environment. An operator places the [Fast Neural Style Mosaic model](https://github.com/onnx/models/tree/main/validated/vision/style_transfer/fast_neural_style) at `modelos/estilo/mosaic-9.onnx` under the application root. If `TRAVESSIA_MODELS` is set, use its `estilo/` directory instead. Run `redesenho.diagnostico_onnx()` to verify loading and a small synthetic inference locally. This reports the model filename and SHA-256 digest on success.

```json
{
  "motor": "estilo_onnx",
  "video": "exportados/shot.mp4",
  "texto": "",
  "forca": 0.7,
  "coerencia": 0.55,
  "horas": 12,
  "retomar": true
}
```

Here `forca` is the fraction of stylized pixels blended into the source, from 0.01 to 1. The learned style is fixed. Text prompts, seed, sampling controls and ControlNet have no effect. This mode never contacts ComfyUI. It shares the motion compensation, cut handling, deadline, checkpointing and audio transfer described below.

An operator can set `CROSSING_STYLE_ONNX` to another trusted filename such as `candy-9.onnx` in that directory. Use a self-contained ONNX file up to 64 MiB with one RGB float32 input and one matching output in NCHW order, batch 1, range 0–255. The filename can contain ASCII letters, digits, hyphens and underscores before the extension. The worker uses the CPU provider and binds cached frames to the actual model bytes.

Frames receive reflected padding to a multiple of four. A model with dynamic spatial dimensions runs on the padded frame. For fixed square inputs such as 224 × 224, the worker passes overlapping tiles with reflected margins and blends them with smooth weights before cropping to the original dimensions. It accepts square sizes from 64 through 1024 divisible by four. Local contrast and texture can vary across tiles. High resolutions may require many CPU passes per frame.

## Set up ComfyUI

1. Run a trusted [ComfyUI](https://github.com/Comfy-Org/ComfyUI) installation on loopback. Crossing connects to `127.0.0.1` on port `8188`. Set `TRAVESSIA_COMFY_PORT` in the Crossing service environment to use a different local port between 1024 and 65535. Proxy environment variables and redirects are disabled.
2. Install [v1-5-pruned-emaonly.safetensors](https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5/blob/main/v1-5-pruned-emaonly.safetensors) in ComfyUI's `models/checkpoints`. An administrator can select another compatible SD 1.5 checkpoint by setting `CROSSING_REDRAW_CHECKPOINT` to its plain `.safetensors` filename. Use a checkpoint with a compatible text encoder and VAE.
3. For outlines, place `control_v11p_sd15_canny_fp16.safetensors` from the [ControlNet collection](https://huggingface.co/comfyanonymous/ControlNet-v1-1_fp16_safetensors/tree/main) in `models/controlnet`. Set `contorno` to zero to skip this model.
4. Refresh ComfyUI's model inventory and restart Crossing after changing its environment. The Python helper `redesenho.diagnostico()` checks the advertised node inputs and weight names. Use `redesenho.diagnostico(0)` for plain image-to-image. A positive result still requires a test render to check model compatibility and available memory.

Crossing supplies a fixed graph of [built-in nodes](https://github.com/Comfy-Org/ComfyUI/blob/master/nodes.py). It installs no models or extensions. The operator chooses and verifies model files and their terms of use. No GPU model or VRAM threshold is enforced. CPU execution can be very slow.

An administrator can forward a local loopback port through a separately managed, authenticated SSH tunnel to an authorized GPU host. Keep both endpoints bound to loopback. **The renderer receives the prompt, reference images and optional edge maps.** Its operator can see the imagery and ComfyUI may retain history and temporary PNGs. Use a trusted, private instance and plan disk space and cleanup on both hosts. Crossing sends neither the MP4 container nor its soundtrack. Requests cannot specify a host, credentials, workflow, weight path or arbitrary output filename.

### Unix socket for an isolated Linux service

With [systemd PrivateNetwork=true](https://man7.org/linux/man-pages/man5/systemd.exec.5.html), a host loopback listener may be unreachable from the worker. A filesystem Unix socket can remain accessible if the service permits AF_UNIX and can see and traverse the directory. An authorized operator can run a separate [OpenSSH local forward](https://man.openbsd.org/ssh.1) outside that network namespace. This example assumes an existing private directory, a verified host key and an authorized SSH alias named `gpu-host`.

```sh
ssh -N -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=yes \
  -L /run/crossing-private/comfy.sock:127.0.0.1:8188 gpu-host
```

Give the service account access to the socket through a private directory controlled by the operator. Keep ComfyUI bound to loopback on the GPU host. Supply `CROSSING_COMFY_SOCKET=/run/crossing-private/comfy.sock` in the worker's environment. This uses [HTTPX over a Unix socket](https://www.python-httpx.org/advanced/transports/) for every Crossing ComfyUI request and takes precedence over the port. An empty, relative, missing, redirected or non-socket path causes an error without a TCP fallback. Unset the variable to restore loopback TCP.

Crossing never launches SSH, edits service settings, or opens a public listener. Only forward to a machine authorized to process the imagery.

### Inspect the rendering host

In the worker's Python environment, call `wan.gpu()` for a memory snapshot or `redesenho.diagnostico()["gpu"]` for the same information alongside the model checks. Both use the existing operator-selected connection. With a tunnel, the snapshot describes the rendering host. No media or prompts are required.

The worker reads [ComfyUI system statistics](https://github.com/Comfy-Org/ComfyUI/blob/master/server.py) and converts reported bytes to whole MiB. `dispositivos` lists accelerator types and memory separately. The top-level `vram_mib` and `livre_mib` values describe the primary device when it is an accelerator. Memory from multiple GPUs and PyTorch allocator counters is never added together. Treat shared-memory devices accordingly. Missing or inconsistent values remain null. `consultado=false` means the snapshot was unavailable. The check cannot predict peak usage, reserve memory or guarantee that a graph will fit. Missing statistics never prevent rendering.

### Transfer boundaries

Each redraw attempt uses randomly named temporary input slots. The worker waits for one frame to finish before reusing those slots. Each submission carries a fresh UUID. Crossing checks the returned job history against the submitted identifier or the echoed graph and reference names on older ComfyUI versions. An inconsistent job, wrong output node, unexpected filename, extra image or invalid PNG stops the attempt. A reverse proxy must preserve the relevant history fields and honor identity encoding.

| Redraw transfer | Maximum received | Transfer budget |
| --- | --- | --- |
| Device statistics | 256 KiB | 4 s |
| Node inventory | 48 MiB | 20 s |
| Upload acknowledgement | 64 KiB | 90 s |
| Prompt acknowledgement | 256 KiB | 60 s |
| Individual history poll | 8 MiB | 25 s |
| Preview PNG | 40 MiB | 90 s |
| Queue removal | 64 KiB | 5 s |

An input PNG is limited to 40 MiB and its multipart envelope to 41 MiB. Other request bodies are limited to 1 MiB. The client checks declared lengths and counts transferred bytes, including streamed responses. It rejects redirects and encoded response bodies. Connect and connection-pool waits are capped at five seconds. A single read or write can wait up to fifteen seconds, subject to the smaller request budget. Elapsed time is checked between blocks. An in-progress I/O call may outlast a deadline.

## Run a prompt-guided shot

Use the library identifier returned by the original render. A four-second shot with a cut at two seconds could use these arguments.

```json
{
  "motor": "comfyui",
  "video": "exportados/shot.mp4",
  "texto": "Original mountain courier at dawn, cel shading, indigo coat, crisp amber rim light",
  "negativo": "blurred edges, double outlines, lettering",
  "forca": 0.4,
  "coerencia": 0.55,
  "contorno": 0.75,
  "semente": 42,
  "passos": 24,
  "cfg": 6.5,
  "cortes": [2.0],
  "horas": 12,
  "retomar": true
}
```

| Argument | Default | Effect |
| --- | --- | --- |
| `video` | required | Crossing library MP4, constant 1–120 fps, up to 30 minutes. Use even dimensions of at least 64 pixels per side, up to 4096 per side and 8,294,400 total pixels. Use square pixels with rotation already baked in. |
| `texto`, `negativo` | required for ComfyUI, empty | Positive and negative descriptions up to 3000 and 1600 characters. Leave out URLs and paths. |
| `forca` | 0.46 | Denoise from 0.01 to 1. Lower values retain more source detail. |
| `coerencia` | 0.55 | Temporal influence from 0 to 1. Reduce it if fast motion leaves trails. Zero disables optical flow. |
| `contorno` | 0.75 | ControlNet strength from 0 to 2. Positive values require the Canny model. |
| `semente` | 42 | Integer seed from 0 through 2⁶³ − 1. The first frame index of each new shot offsets the seed. |
| `passos`, `cfg` | 24, 6.5 | 1–150 Euler steps and guidance from 1 to 20. |
| `cortes` | empty | Up to 1800 extra shot boundaries in seconds, rounded to frame indices. Use these for cuts between similar shots. |
| `horas` | 12 | Time budget from 0.01 to 720 hours per running attempt. Includes ComfyUI queue time and MP4 assembly. |
| `retomar` | true | Reuse the verified sequence of completed frames. False starts at frame zero. |

ComfyUI encodes each reference through the VAE. The original frame supplies the optional Canny outlines. Only the right and bottom edges are padded when needed to align the VAE to eight pixels. The result is cropped back to the original dimensions.

## Motion and output

Before starting either engine, Crossing samples the source locally with `controle_visual.video` using the requested cut times. The result includes `controle_visual.erros`, `controle_visual.alertas` and `controle_visual.metricas`. Objective validation failures stop the job before any image upload. Warnings remain visible in `avisos` and allow rendering to proceed. Sampling cannot certify every frame or the artistic quality of the source.

Both engines use bidirectional optical flow and local color agreement to align the previous drawing to the current frame and blend it into the reference and the decoded result. Cuts reset temporal feedback. Occlusion and stillness bypass propagation. Automatic detection can miss edits or react to flashes. Expect some flicker and possible changes in fine details or identity. A seed cannot guarantee identical output across systems.

Crossing verifies the frame count, timing, dimensions and audio presence before publishing an H.264 MP4 under `exportados/`. The first audio stream is copied up to the video duration. Extra tracks, chapters, subtitles and source metadata are omitted. The task result includes `fonte`, `motor`, `quadros`, `retomados`, `redesenhados`, `metodos` and `tempo_segundos`.

## Resume and troubleshoot

Each completed frame is saved atomically as a lossless checkpoint under `redesenhos/` in the private library. Allow space for the entire sequence and the final encode. For example, 2400 frames at 1 MiB each require about 2.34 GiB before assembly. ComfyUI previews consume additional space. Keep the process and rendering host awake.

After cancellation, a deadline, a crash or a failed frame, repeat the request with the same source bytes, model filenames and visual parameters. You can increase `horas`. Crossing checks the chained frame digests and regenerates everything from the first missing or corrupt frame. If weights were replaced under the same name, set `retomar` to false to avoid mixing results. Successful publication removes the completed local frame records. An interrupted run keeps its records for a retry.

Each frame commits before its atomic `estado` marker. The marker records a job fingerprint, total, confirmed count, chain digest and checksum. It contains no raw prompt, filenames or images. A retry reads only the committed prefix, even after an interrupted fresh start. Old checkpoints without a marker and damaged markers trigger a scan of the chain. Checksums detect accidental corruption. Keep the library writable only by trusted accounts.

Call `redesenho.verificar_checkpoint(op)` with the original argument dictionary for a read-only inspection. This hashes the local source and checks the saved frames without contacting ComfyUI. It returns `total`, `verificados`, one-based `proximo`, `sequencia_sha256`, `estado` and `estavel`. Inspect while the writer is idle. If the marker changes during inspection, repeat the check. The final task result includes the verified chain digest under `checkpoint` even after the frame files have been removed. A completely cached run can finish assembly without opening a ComfyUI connection.

Python consumers can read `exc.falha` on `wan.FalhaComfy` and `redesenho.FalhaVisual`. Fields include `codigo`, `etapa`, `mensagem`, `recuperavel`, `acao`, `status_http` and one-based `quadro` when applicable. Frame failures also report the verified checkpoint prefix. Codes include `HTTP_COMFY`, `TEMPO_COMFY`, `VRAM_INSUFICIENTE`, `TAREFA_DIVERGENTE` and `CONTROLE_VISUAL`. Response bodies, remote tracebacks and submitted text are excluded from these diagnostics. A retryable error still needs a new request.

Cancellation and deadlines are cooperative. An active I/O operation can take time to return. Crossing requests removal of its own queued prompt only. A frame already running on ComfyUI may finish there. No global interrupt is sent. Missing nodes, weights, invalid responses or exhausted memory stop rendering without switching engines or reducing resolution.

The offline tests in `test_redesenho.py` exercise real MP4 decoding, optical flow, edge extraction, weighted tile assembly, recovery and remuxing with a simulated ComfyUI transport and ONNX session. They do not measure neural quality, throughput or VRAM.


To inspect from MCP, repeat the same arguments to `redesenhar_video` with `somente_verificar=true`. This reads the matching checkpoint without starting a task or contacting the backend.
