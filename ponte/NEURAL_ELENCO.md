# Multi-actor motion transfer

## CPU motion library

Start with `catalogo_coreografias`. It lists seven original motions, the shared model trained exclusively on original articulated trajectories, and the current account's private models and recipes. Register each actor once with `registrar_identidade` using a full-body transparent PNG and a usable articulated view. Call `transferir_coreografia` first with `validar_apenas=true`. The following example uses placeholder IDs.

```json
{
  "elenco": [{"identidade":"0000000000000001","vista":"frente"},{"identidade":"0000000000000002","vista":"perfil"}],
  "fundo":"midia/stage.png",
  "planos":[{"movimento":"interceptacao"},{"movimento":"esquiva","papeis":[2]},{"movimento":"aereo"}],
  "validar_apenas":true
}
```

Use one shot per cut. A shot can instead have a private movement ID in `movimento` or a COCO18 JSON path in `guia` with inclusive `inicio` and exclusive `fim` frame indices. Obtain a guide from `capturar_movimento` or `importar_poses`. Assign per-shot views in `vistas` and named poses in `poses` in guide order. Verify the direction and track order after an occlusion. Explicit repeats need `repetir=true`. Save with `validar_apenas=false`. Replace the entire `planos` field with the returned `coreografia_id` to recast. The server binds the guide checksums and saves roles, views, model, frame rate, format, motion, environment and camera independently of the cast and background. Review the draft MP4, including contact after adapting the limbs and the silhouettes of both actors. Run `auditar_anime` with boxes for each actor.

The CPU model predicts intermediate joint positions from local velocities. This is 2D rig animation with neural interpolation. New facial drawings, unseen viewpoints and realistic occlusion recovery require additional art or a video generation model. At source rates at or above the output fps, inserted poses may fall between displayed frames. Each motion input is restricted to one uninterrupted shot. The outermost intervals use linear interpolation and the last exposure is held. Measure performance on held-out motion before choosing a private model.

To fit a private output layer call `treinar_trajetoria` with `autorizado=true` only on material you can train on. Supply two disjoint arrays `treino` and `teste`, each with objects such as `{"guia":"gerados/take.json","cortes":[48,96]}`. Keep all clips of a single source video on the same side. The server rejects identical guides, excludes exact duplicated windows, ignores cuts and low-confidence points, and reports average landmark error against repetition, linear, cubic and the shared network. Lower is better. Detected points serve as a proxy and are not annotated ground truth. A private result must be selected explicitly via `modelo`.

## GPU installation

On the Linux worker use `python3 preparar_elenco_gpu.py scail-2` or `python3 preparar_elenco_gpu.py multianimate` to fetch pinned manifest metadata only. Review licenses, upstream dependencies, drivers, free space and model files first. For provisioning, use a dedicated non-root model owner with write access to a trusted `/opt/crossing-modelos` directory. Append `--instalar` to install a separate environment, fetch the pinned source and weights, check LFS hashes and convert SCAIL-2. The standard directories are detected automatically on future requests. For other roots set the environment variables below. The installation needs additional space for dependencies and temporary files. Run the diagnostic and a real short shot before claiming GPU readiness. The CPU library never silently replaces a requested GPU render.

Consulte `diagnosticar_elenco_neural` antes de produzir. Os dois motores são opcionais. O operador precisa configurar um ambiente de inferência com pesos e GPU. O agente fornece referências, guia e máscaras da sua biblioteca privada. Comece por 17 quadros e revise as identidades no contato e na saída de uma oclusão. O Crossing recusa o pedido quando faltar um requisito.

## Direct a shot

Call `diagnosticar_elenco_neural()` to check each environment, the approved LoRA names and the GPU exposed to PyTorch. A successful probe checks imports and files. Only a real test shot can establish memory fit and visual quality.

Pass private media identifiers returned by the upload tools to `animar_elenco_neural`. Each image and its control must be distinct files with matching dimensions. Use a single continuous take per guide. Supply mask videos at the same resolution and duration as that guide. The adapter samples from the start, preserves aspect ratio with padding and drops audio. Use a frame count of 4k+1. Time the action for the output frame rate.

### SCAIL-2

The adapter uses 896×512 at 16 fps for 17 to 241 frames. Supply a color identity mask for the reference and a matching mask video for the motion guide. Keep the same color assigned to each actor through the shot. Use `substituir` for the upstream replacement mode. Up to five extra reference images in `vistas` each require a mask in `mascaras_vistas`. Select an approved adapter with `lora` and `forca_lora` from 0 to 2.

```json
{
  "motor": "scail-2",
  "referencia": "midia/duo.png",
  "mascara_referencia": "midia/duo_ids.png",
  "guia": "midia/motion.mp4",
  "mascaras": ["midia/motion_ids.mp4"],
  "texto": "Two dancers cross, change sides and recover their balance.",
  "quadros": 17,
  "semente": 42,
  "validar_apenas": true
}
```

### MultiAnimate

The adapter uses 832×480 at 15 fps for 17 to 81 frames. Supply a shared reference image and its DWPose image. Use a DWPose video for motion and one white-on-black mask video per actor in stable order. Two or three actors are supported. The model uses its own adapter and rejects SCAIL options.

```json
{
  "motor": "multianimate",
  "referencia": "midia/duo.png",
  "pose_referencia": "midia/duo_pose.png",
  "guia": "midia/pose.mp4",
  "mascaras": ["midia/actor_a.mp4", "midia/actor_b.mp4"],
  "texto": "The dancer in green steps forward. The dancer in red pivots.",
  "quadros": 17,
  "semente": 42,
  "validar_apenas": true
}
```

Validation is the default. Fix missing requirements in `ausentes` first. Set `validar_apenas` to `false` to queue inference. The job decodes and aligns all controls, screens for empty and duplicate actor masks, runs the selected worker and checks the decoded MP4 before publishing. Neither engine trains on the assets. Inspect the result for face changes, limb swaps and contact timing before interpolating, adding sound or proceeding with longer takes.

## Operator setup

Review upstream code, weight provenance and licensing. Stage only trusted packages and checkpoints. Each environment variable must name the absolute project directory outside Crossing and all user libraries. Create a dedicated `.venv` inside each upstream project with its dependencies and a GPU build of PyTorch. Keep the checkout and models protected from user writes. On Linux use files owned by root or the service account without group or public write permission. Materialize weight files locally without symlinks. The workers execute trusted code with the service account's privileges. Python isolation and environment filtering do not provide an OS sandbox.

* Set `CROSSING_SCAIL2` to the [Wan implementation of SCAIL-2](https://github.com/zai-org/SCAIL-2/tree/wan-scail2). Use Python 3.10 through 3.12. Place the [checkpoint](https://huggingface.co/zai-org/SCAIL-2) including VAE, T5, tokenizer and the reference image encoder `models_clip_open-clip-xlm-roberta-large-vit-huge-14-onlyvisual.pth` in `checkpoints/SCAIL-2/`. Follow upstream conversion to create `checkpoints/SCAIL-2.safetensors`. Optional approved adapters go under `loras/<alias>.safetensors` using aliases matching `[a-z][a-z0-9_-]{0,47}`.
* Set `CROSSING_MULTIANIMATE` to [MultiAnimate](https://github.com/hyc001/MultiAnimate). Use the project's bundled DiffSynth implementation. Stage [Wan 2.1 I2V 14B 720P](https://huggingface.co/Wan-AI/Wan2.1-I2V-14B-720P) with all seven DiT shards, CLIP, T5, VAE and tokenizer in `checkpoints/Wan2.1-I2V-14B-720P/`. Stage the eight MultiAnimate safetensors shards in `checkpoints/epoch=39-step=7000.ckpt/output_dir/`. The adapter builds control tensors directly from video. Clients never upload Python pickle files.

Restart the service after changing its environment. See `worker_elenco.REQUISITOS` for exact paths. The isolated subprocess uses offline model settings and a 24-hour inference timeout. Run `python -B -m unittest test_neural_atores` to verify input checks and real FFmpeg processing with simulated workers. This test suite does not exercise GPU inference.
