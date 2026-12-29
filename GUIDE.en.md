# Crossing MCP · English field guide

[Art review and sound](ponte/CURADORIA.md) · [2D rigs and contacts](ponte/ARTICULACAO.md) · [Inbetween tests](ponte/ENTREMEIOS.md) · [Orbital descent](ponte/PLANETA.md)

[Direct a 3D performance](ponte/PERFORMANCE.md) · [Edit in Blender](ponte/RIG.md) · [Neural redraw](ponte/REDRAW.md)

**0.3.0-beta.31** · [Get started](README.en.md) · [Example projects](exemplos/planos.json) · [Release](https://github.com/felipesistemas2026moc/crossing-mcp/releases/tag/v0.3.0-beta.31)

[Run the CPU or GPU benchmark and direct a structured sequence](exemplos/SHOT_GUIDE.md).

## Timing and camera in 0.3.0-beta.11

Read `plano.fps` and `plano.quadros` before rendering. Each take includes `decupagem` with zero-based, absolute `inicio` and exclusive `fim_exclusivo`. A matched `licao` gives the name of the editorial example, its goal and the reference duration in frames. Compare this target with the actual allocation in `quadros`. The director matches neighboring phases by role, blends the reference timing with the planned cuts within each phrase, and preserves its frame budget. The examples cover establishing a gaze, closing distance, and following an attack through a defensive response. Other combinations can use the regular timing model. These authored lessons are separate from neural training.

Start with `produzir_autonomo` and `validar_apenas=true`. For a fight, describe the cast, location and action. Ask for "three angles" to require a reviewed guard sequence. Allow time for the preparation and recovery. If the director reports `DIRECAO_VISTAS`, check the available drawings and duration. Use a separate wide shot if full-body coverage matters.

Register reviewed transparent actor drawings in a single row with `categoria="ator"` and the tag `ator:Name`. Group only the same gesture, costume and identity.

* A guard uses three drawings with `multiangulo:guarda`, `vista:1:frente:neutro`, `vista:2:tres_quartos:direita` and `vista:3:perfil:esquerda`. Set each direction to match the art. The director can mirror a view to preserve screen direction. Check asymmetrical costume details.
* A hand seal uses two drawings with `multiangulo:selo`, `vista:1:frente:neutro`, `vista:2:detalhe:neutro` and a contact point in each cell, such as `mao:1:0.50:0.58` and `mao:2:0.47:0.39`. Measure from the upper left in fractions of the cell.
* For a directed lunge, register three full-body drawings in order of preparation, extension and thrust. Tag with `multiangulo:investida`, `pico:3`, one `mao` point per cell and the same primary `tecnica:Name` as the matching effect. Check continuity of the leading hand across the reverse shot.

Inspect `plano.enquadramentos` and `plano.tomadas`. Each take reports `cortes_internos`, `vistas`, and an exposure sheet per actor under `desenhos`. Read `exposicoes` in frames from zero within the take at 24 fps. One cel may be held during a camera move. `sustentada` flags intentional holds with a moving lens. A long run of one drawing during an action needs visual review. Adding secondary motion to the scenery never increments the source drawing count. After rendering, inspect `resultado.planos[].cadencia` for accepted inbetweens and protected transitions. Check silhouettes at the cut and the point of contact.

The optional private `direcao/ritmo-neural-v1.json` predicts relative duration and activity from neighboring action labels. Use `ritmo_neural.treinar` offline on authorized numerical shot studies. Validate by video before installing a candidate. Inspect `ritmo_neural` in each take to see where learned scores were used. The director preserves the total frame budget and protects contacts and hard cuts. Missing drawings still require new art.

## Automatic direction in 0.3.0-beta.10

Call `produzir_autonomo` with `validar_apenas=true` before a render. Include the location, both names, the attacks, and any requested close-ups or reactions. The default cuts between single characters, inserts and contact shots. Ask for a "continuous two shot" to retain the joint staging. Inspect `plano.tomadas` for `fase`, `enquadramento`, `individual`, `direcao_neural` and `selecao_neural`. Missing learned scores mean deterministic planning. Check `avisos` for limited pose coverage. A moving camera cannot reconstruct a missing view.

Use `registrar_atlas` with `categoria="plano"`, `fundo="inteiro"`, `ator:Name` and `inserto:expressao` for six faces in one row (neutral, focus, anger, pain, surprise, outcry). Use `inserto:olho` for five eye views (neutral, technique, surprise, narrowed, profile). Review the identity, sequence and framing first. Keep the gaze and head size consistent. Under `ambiente_anime`, choose `terreno` from `livre`, `terra`, `agua` and `cachoeira`. Place the sole at `apoio` in cell coordinates and specify `chao`. The reported impact error measures projected anchor distance from the authored floor. Check cropped frames and occlusions visually.

The optional numerical models read account-local files under `direcao/`. Offline operators can use `rede_plano.treinar` on authorised shot measurements and `selecao_neural.treinar` on silhouette descriptors with reviewed labels. Hold out entire videos or characters. Review candidate metrics before installing `rede-plano-v1.json` or `selecao-pose-v1.json`. These models guide timing, tracking and drawing selection. They do not generate new artwork. Keep weights, labels and reference media private.

Fight coverage normally isolates the feet for takeoff and follows the upper body during the exchange. A kick may still enter the frame. Request "wide shot" for full figures or "hide feet" to skip the foot insert. A short ground reaction can appear inside a contact take. Inspect `detalhe_ambiente.quadro` for its zero-based start and `quadros` for its duration. In the render report, `apoios_no_quadro` counts sampled support anchors inside the camera view. It cannot detect every visible limb.

Use `perfil_crossing(modo="rapido")` and refresh `tools/list` to show the compact tool set. Restore the full set with `modo="completo"`. The selection does not grant permissions. Each connection uses its own private media.

1. Use `buscar_acervo` to find approved scenery and references. Use `estado="todos"` to include material awaiting review. Follow `proximo` as the next `inicio` in both asset and atlas searches.
2. Register action sheets with `registrar_atlas`. A 4 by 4 source can supply a walk with `grade=[4,4]` and `selecionar=[1,2,3,4,5,6,7,8]`. Indices start at one and follow reading order. Pass an ordered subset for each action, outfit or view. Tag an actor with `ator:Name`, direction and action. Keep close-ups out of full-body cycles. A sheet on light paper uses `fundo="claro"`. Check the returned output grid before repeating with `validar_apenas=false`.
   For a casting gesture, `pico:4` selects the fourth output cell at release. Set `mao:4:0.22:0.35` for its hand using local cell coordinates from the top left, before mirroring. Register moving effects separately under `categoria="efeito"` with tags such as `tecnica:lunar ring` and `ator:Lia`. Add `ancora:foco` to bind a body aura instead of a hand effect. The director requires a matching actor and at least two distinct effect images. Mixed layouts need separate passes. Flag unusable sheets with `nao_revisado`.
3. Run `atualizar_acervo(validar_apenas=true)` to inspect eligible motion studies and reviewed artwork. Repeat with `false` to register accepted records. This step does not train model weights. Insufficient joint evidence leaves a study out of retargeting.
4. Call `produzir_autonomo` with explicit settings. Use the same prompt, duration, aspect ratio and seed throughout the review.

```json
{
  "prompt": "Two characters fight in a forest with melee combat, powers and a final twist.",
  "segundos": 15,
  "formato": "16:9",
  "motor": "anime",
  "coreografia": "livre",
  "qualidade": "previa",
  "semente": 42,
  "validar_apenas": true
}
```

5. Check the cast, location and shots in the response. Available choreography options are `livre`, `corporal`, `aereo`, `espada` and `poderes`. Explicit walking approaches need a cycle for each actor. Request missing artwork if the plan is blocked. Set `validar_apenas=false` and use `tarefa` to follow the preview. Change quality to `producao` for final output.
6. Inspect the returned shot warnings, the timing of each impact and the original MP4. The renderer protects cuts and uses DIS or RIFE where supported. Visual checks estimate movement, palette, geometry and contact. They cannot certify identity or anatomical accuracy. On the same plan, `refazer=[2]` recomputes shot two and dependencies. `reutilizar=false` bypasses the private render cache.

## Direct short shots and deliver one MP4

Call `avaliar_trabalho`, then `motores_autonomos` to check the current host. In `produzir_autonomo` start with `validar_apenas=true`. Inspect `plano.acoes` and `plano.tomadas`. Each render window has a one-based number, start time, duration, profile and link to the previous window. A hard cut resets composition. A continuation carries the scene clock or the previous neural image. One action can span several windows.

Use `|` for an intended cut. Within a Wan shot use `→` for successive actions in the same composition. A sentence such as “A runner accelerates, then jumps” can also split automatically. Include the cast, setting and lighting again after each intentional cut. A guide clip defines its own edits and requires one reference per actor in initial left-to-right order. Supply consecutive drawings in chronological order for a sheet.

```json
{"prompt":"Supernova | Planeta com satélite em órbita","segundos":15,"validar_apenas":true}
```

The scheduler budgets 1–3 seconds for combat, 2–4 for running, 3–5 for powers, 4–7 for dialogue and 5–7 for landscapes. Short scripts can compress the lower end. Neural windows are capped at 5 seconds. The dialogue profile controls timing only. For a supplied recording use `audio_continuo` with a library audio file at least as long as the film. This replaces the entire soundtrack. By default the guide audio or the rendered audio is retained. A silent generator provides no sound effects or speech.

Submit the same request with validation off. Poll `tarefa`. The final report lists attempts and reused windows. `refazer=[2]` forces a fresh second window. A changed Wan anchor also invalidates dependent windows. Explicit cuts stay independent. Procedural re-renders keep the original seed to preserve continuity. Cache entries are private per library, expire after 24 hours and are pruned on access, with a 256 MiB ceiling. Set `reutilizar=false` to skip reading and writing the cache. An ephemeral Studio job loses its cache on exit.

Allow 1–120 seconds, up to 32 pipe-separated scenes and 64 render windows per request. A native duel or sheet supports up to 30 seconds. Use `criar_serie` and `exportar_serie` for longer projects. Inspect faces, poses, contact and camera transitions. The automatic review checks motion, integrity and extreme visual jumps. It cannot certify the identity of a character.

## Train and use a private inbetween model

The local CPU option learns how to combine two motion-compensated drawings. It uses DIS optical flow and a 2,224-parameter pixel network with two hidden layers. Its outputs control visibility, edge detail and corrections from pixels in the original frames. Use nearby poses with consistent anatomy and a single camera angle. Draw additional poses for turns, crossings and changes of silhouette. It cannot invent a new fight, identify the cast or synthesize hidden anatomy reliably.

1. Import authorized MP4 or MOV clips into this connection. Select the correct sampling rate and include movement near the end. Use 1–8 clips per run, each between 1 and 60 seconds, up to 120 seconds total. The upload limit still applies. Call `treinar_entremeios` only with permission. Training starts from scratch and produces a new ID. It never overwrites an earlier run.
2. Poll `tarefa` until completion. Call `consultar_entremeios` to find the model. The last fifth of each clip is excluded from optimization. The model learns from real withheld frames between neighbouring drawings in the first four fifths. The validation report compares mean absolute error in RGB levels on sampled pixels of the reserved tail, before final edge protection. Compare both baselines. Test additional footage and inspect contours at full size, especially around occlusion. No improvement is guaranteed.
3. For a video, choose `finalizar_movimento` with `motor="treinado"`, the private `modelo`, and a higher output rate. For example use 48 fps for 24 fps material. The `preservar` list protects impacts and cuts in seconds. This mode has no added motion blur. Check `inferencias` and `pares`. An entirely skipped clip is rejected.
4. For a new shot use `interpolar_desenhos`. Pass 2–64 opaque RGB drawings of the same even size in sequence. Composite transparency over the intended background beforehand. Each interval is the distance between keyframes in frames. Use 1 for a cut. Preflight defaults to true. Set it to false to submit the job. The output length is one plus the sum of the intervals. Confirm the preview before publication.

Example arguments in order, using IDs and paths from your own connection

```json
{"videos":["midia/movement.mp4"],"autorizado":true,"fps":24,"epocas":18}
```
```json
{"video":"midia/action.mp4","fps":48,"preservar":[1.6],"motor":"treinado","modelo":"0123456789abcdef"}
```
```json
{"imagens":["midia/first.png","midia/strike.png","midia/land.png"],"motor":"treinado","modelo":"0123456789abcdef","intervalos":[4,6],"fps":24,"validar_apenas":true}
```

For the external [ToonCrafter workflow](ponte/NEURAL.md), check `recomendar_fluxo` first. Call `interpolar_desenhos` with `motor="tooncrafter"`, two 512×320 images and optional `texto`. Omit the private model and intervals. This uses a configured ComfyUI node with its own checkpoint at 8 fps for 16 frames. If unavailable, the tool refuses the request without switching engines.

An OAuth connection grants access to its own library and tasks. It grants no repository or server administration privileges. The model registry stores numeric JSON weights and aggregate metrics. Media and weights stay in the selected workspace. There is no public training corpus or implicit ingestion.

## Directed animation and motion studies

Call `catalogo_cenas` before proposing a shot. Use `avaliar_trabalho` with the actual request, time, media and output settings. The connected model supplies the artwork and choices. The renderer follows this structured plan. It cannot infer missing artwork or guarantee a requested likeness. Declare required capabilities by their catalog names in `exigencias` on **each** shot. If something is missing, stop and tell the user. Never silently replace a shot with a slide or a sample.

### Seven-second supernova

Send this to `criar_sequencia`. Set `validar_apenas` to false after checking the result. Render previews using `previa` at 0, 1.4, 1.68, 2.5, 4 and 6.8 seconds. Use `revisar` with visual checks and pass the accepted preview signature to `exportar`. Follow the job with `tarefa`.

```json
{"nome":"Stellar ejecta","resolucao":"hd","fps":30,"validar_apenas":true,
 "planos":[{"tipo":"supernova","duracao":7,"evento":0.24,
 "exigencias":["colapso","flash","choque","filamentos","detritos","particulas"]}]}
```

The default camera is stationary. The star contracts and the ejecta, rippled front, debris, wisps and shock evolve on the local clock. Every frame can be sampled independently. `buraco_negro` uses a differential disk, spiral infall, approximate lensing and jets. `estrela` shows granulation, prominences and a cutaway core. `orbita` rotates a globe, moves a satellite and sends a pulse. `voo_luz` projects a star field. These are cinematic approximations. They do not solve relativistic, stellar or fluid dynamics. The core and near-light flight are illustrative. Use your own equirectangular `textura` on stars and planets. The full `fundo` image replaces the star field.

### Animate artwork without a slide transition

Use one `importar_midia` call per file. Replace the sample paths below with returned `fonte` values from the same connection. Use the same cast names throughout. For changing silhouettes, draw additional cells. Provide aligned landmarks in local cell coordinates for deformation. The renderer moves pixels toward the interpolated positions and switches the source drawing at the midpoint. It does not infer hidden regions. Avoid folding the mesh and mark intentional holds. Use `animar_tracos` for hand-authored vector paths.

```json
{"nome":"Leap","fps":24,"validar_apenas":true,"planos":[{
  "tipo":"anime","duracao":2,"fundo":"midia/valley.png","exigencias":["morph","choque"],
  "camadas":[{"nome":"Rin","imagem":"midia/rin.png","grade":[3,1],
    "poses":[
      {"segundo":0,"celula":1,"centro":[0.21,0.6],"pontos":[[0.5,0.2],[0.46,0.6]],"acao":"crouch","arco":[0,-0.15]},
      {"segundo":0.74,"celula":2,"centro":[0.51,0.36],"pontos":[[0.57,0.22],[0.52,0.5]],"acao":"leap","curva":"antecipar"},
      {"segundo":1.5,"celula":3,"centro":[0.72,0.6],"pontos":[[0.61,0.35],[0.48,0.61]],"acao":"land"}]}],
  "efeitos":[{"tipo":"choque","inicio":1.5,"fim":2,"origem":[0.72,0.88],"raio":0.28}]
}]}
```

Layer order is back to front. `centro` uses fractions of the image, `altura` fractions of screen height, `giro` degrees. Cells start at 1. The grid supports up to 16 by 16. Key times are local seconds. For cloth and hair use separate transparent layers with `papel`, `atraso` and `vento`. Give each attack and response a distinct `acao`. Set `repetir_acao` only for intentional cycles. The repetition checks use cell indices, image digests and labels. A review of actual performance is still essential.

Set `seguir` to a layer name to express an effect's origin in local UVs. Destinations remain in screen coordinates. `raio`, `fogo`, `agua`, `rastro` and `sinal` need a destination. Use `choque` or `deslocamento` for radial displacement. Control particle count, gravity, tint, radius and intensity. Camera keys take `segundo`, `centro`, `zoom`, `giro` and optional `corte`. A path starts at zero. `manter_camera` checks or inherits the preceding final framing. Use fresh drawings when the viewpoint changes. The ship camera moves through the projected composition, with depth motion in the flight preset.

### Learn from a reference without training a model

1. Upload an authorized MP4 up to 16 MiB. Call `estudar_movimento` with `video`, `acao`, `atores` (1 or 2), `fps`, `inicio`, `duracao` and optional labels `camera`, `direcao`, `efeitos`, `origem`. Use the motion profile. For close-ups of one person set `janela` to a normalized bounding rectangle [x,y,width,height]. A window cannot be transferred as a full body.
2. Poll `tarefa`. Inspect `consultar_movimentos` by search or study ID. Check the recommended windows, key indices, visibility and cuts. At most 96 sampled frames per analysis window. Sparse optical flow reports median translation and residual motion at 288 px width. Parallax, zoom and cuts can affect this heuristic. For detailed DWPose, request `quadro` starting at zero, `ator` starting at one and a group such as `mao_direita`. A score is a detector estimate. Manually verify fingers, occlusions and identity.
3. For an eligible full-body window use `transferir_estudo` with `estudo`, one-based `trecho`, `fundo` and an array of `personagens` with `nome`, `imagem` and optionally COCO18 `juntas`. Supply a separate full-body A-pose PNG per actor. Use `apoio_continuo` only when at least one foot stays on the ground. Use `efeitos_acao` for timed screen effects. For custom edits use the COCO18 `guia` in `montar_poses` and `animar_poses`. Detailed face and hand points are review data, not automatic finger animation.
4. Each grant has its own studies. Connected models can add studies, inspect the library and direct new shots within that grant. No public dataset, model training, implicit sharing, network download or automatic approval is involved.

## Production checks

Ask the connected agent to run `avaliar_trabalho` with the actual files, duration, resolution and frames per second. Read `execucao.etapas_bloqueadas` and each stage's `perfil`, `parametros` and `condicoes`. Tool suggestions are a shortlist. The full catalog remains available. Use explicit types when the brief is ambiguous.

| Request | Explicit type | What to check |
| --- | --- | --- |
| Drawn action | `anime` | Supply 2D paths or aligned drawings. Check eyes and foot contact. |
| A 3D fight | `atuacao_3d` | Review the actors in a fixed camera before changing lenses. |
| Several calibrated views | `multivista` | Supply matching actor identities, times and projection matrices. |
| Blender rig | `rig_3d` | Blender must be installed. |
| Fixed Mosaic filter | `estilo_onnx` | Install the style profile and use `motor=estilo_onnx`. This can be slow on CPU. |
| Prompt redraw | `redesenho` | Check the configured ComfyUI device, weights and nodes. |
| Final mix | `mixagem` | Supply the voice, effects and background separately. |

For a time estimate, render a representative short take. Call `avaliar_trabalho` again with `tarefa_piloto` set to that completed task ID, the same output resolution and the new duration. The planner projects the measured seconds per frame in `carga_estimada.tempo_etapa`. Use the same model, settings and machine. A cached redraw, a different resolution or a different engine cannot serve as a pilot. The estimate includes startup time and excludes the queue. Memory and disk figures are planning aids, not reservations.

1. Prepare the script, voice and subtitle timing. Use `transcrever` on isolated speech when Whisper is available. Check names and pauses.
2. Inspect the contact sheet with `previa`. Use a time in seconds to zoom in on a cut or gesture. Run `revisar` with `visual=true` and check `revisao.controle_visual`. The draft samples every scene. Character appearance checks use declared attributes when available. Lighting changes may be intentional.
3. To pin the reviewed draft, pass its `assinatura` as `previa_aprovada` to `exportar` with the same settings. A changed project description or sampled image stops that export. This fingerprint covers the project data and small preview samples. It cannot establish that every source byte or unsampled frame stayed unchanged.
4. Follow `tarefa` through completion. Inspect `falha.codigo` and `falha.acao` on errors, `resultado.eventos` on recovered exports and `controle_visual` on successful renders. Pass the exported MP4 as `video` to `revisar` with `visual=true` for another sample check.
5. Use `mixar_som` with separate stems and `ducking=true`. The optional `alvo_lufs` accepts −30 to −12. The mixer measures integrated loudness and true peak, applies constant gain with a peak margin, then measures the encoded result. Inspect `sonoridade.depois` and listen with `ouvir_trecho`. A very short or silent signal may have no measurable loudness.

CPU rendering and SSH collaboration are separate from ComfyUI. The optional SSH helper only shares native space shots. Configure a private ComfyUI transport as described in [Neural redraw](ponte/REDRAW.md). Never send project files or credentials to an unknown worker.

You can direct Crossing in English. Keep the Portuguese tool names, field names and option values exactly as written. Your titles, dialogue and captions can be in English.

## Animate an image

Follow the [illustration guide](ponte/PRANCHAS.md) for a CPU rig or frame-by-frame animation. Use [image-to-video workflows](ponte/NEURAL.md) for a compatible GPU. Compare character palettes with `revisar_continuidade` before rendering. Call `montar_dialogo` with a project and one recording per line. The [dialogue guide](ponte/DIALOGO.md) includes the timing parameters.

## Choreography

1. Ask the client to call `avaliar_trabalho` and `recursos_acao`. Check the missing requirements on this machine. Keep direction and approval in the connected client. No job installs a model or starts ComfyUI.
2. To request the built-in demonstration explicitly, try `criar_duelo` with `{"usar_padrao":true,"direcao":{"estilo":"cinema","hitstop":3},"resolucao":"rascunho"}` and inspect `previa`. Compare two drafts with different camera settings. Omitting `direcao` preserves the earlier camera. Set `direcao.tomadas` to `[{"segundo":0},{"segundo":0.7,"alvo":"olhar_hana","corte":true},{"segundo":1.2,"alvo":"geral","corte":true}]` to insert an eye close-up. Use `direcao.passe` to isolate the background, actors, masks or effects on solid backgrounds.
3. Get a skeleton from `poses_duelo` or [import or capture motion](ponte/CAPTURA.md). Set `--perfil movimento` for CPU detection. Inspect coverage and identity at crossings. Try `montar_poses` with `{"trechos":[{"poses":"gerados/FILE.json","inicio":0,"fim":2,"velocidade":1.25}]}`. Replace the path with the returned source. Run `animar_poses` with `passe` set to `esqueleto`, then `final`. For the final pass supply one entry in `personagens` per captured actor, or explicitly choose `elenco=["hana","vesper"]` for the demonstration. Props and facial performances need separate direction.
4. Use `planejar_3d` to [block a shot and export depth and line guides](ponte/BLOQUEIO.md). Set `comparar` to `true` to create a four-way preview. Depth from a 2D skeleton is an estimate. Fetch generated JSON, ZIP and BLEND files with authenticated `GET /v1/artefatos/gerados/NAME` and MP4 clips at `GET /v1/videos/gerados/NAME`. For uploads, `importar_midia` accepts `video` or `poses`. Uploaded reference video loses its audio.
5. Only run `estilizar_video` when the [selected workflow](ponte/NEURAL.md) is available. Poll queued jobs with `tarefa`. Check hands, edges, identity and timing before scaling up. CPU-only users can still animate drawings and edit existing clips.
6. Try `finalizar_movimento` on a constant-rate MP4 up to 30 seconds. Pass protected times in seconds in `preservar`. Review the result at normal speed as well as with `revisar_fluidez`. Optical flow can distort crossing limbs. Frame timing alone cannot assess animation quality.

## Eclipse

Ask your agent to call `preparar_duelo` with a setting and musical direction. It returns separate image, ambience, score and effects briefs. Your client generates the media with its own tools or supplies existing files. Upload a separate transparent PNG for each fighter. Keep scenery in `fundo`. The server cannot read files or image URLs in another assistant's workspace. Clients must provide the bytes using `importar_midia` in the same authorized library.

Call `validar_elenco` with the following structure, replacing the paths with the two returned `fonte` values.

```json
{"personagens":[
  {"nome":"Ari","imagem":"midia/first.png","grade":[3,3],"sequencia":"combate"},
  {"nome":"Sol","imagem":"midia/second.png","grade":[3,3],"sequencia":"combate"}
]}
```

Pass the returned `personagens` unchanged to `criar_duelo`. Check `atores`, `fontes` and the proposed preview times. The two legacy camera targets `hana` and `vesper` refer to slots one and two. A 3×3 combat sheet runs from left to right and top to bottom. Draw guard, crouch, push-off, airborne stride, opposite stride, wind-up, horizontal thrust, aerial attack and landing. Keep figures at one scale, facing right with transparent gaps and the tip of the weapon ahead. For original timing, omit `sequencia` and supply `poses` with increasing `segundo` and one-based `celula`. Optional `apoio` and `contato` are normalized cell coordinates.

For one full-body PNG per actor, omit `grade` and `sequencia`. Keep arms and legs separate. Supply normalized COCO18 `juntas` if the local DWPose model is unavailable. The rig retains visible piece lengths. Hidden details and changes of viewpoint need new drawings. `espelhar=true` corrects left-facing artwork. Crossing automatically faces the second actor toward the first. `espada=false` removes the generated blade from an articulated actor.

Stop on an `ELENCO_` error. New duels require a cast. The built-in pair requires explicit `usar_padrao=true`. Never use that option to recover from a failed upload. Existing saved casts still load. `revisar_continuidade` compares file signatures, scales and joints, with visual review still required. In `redesenhar_video`, optionally set `proteger_elenco` to the source project ID of an uncut external duel. The synchronized mask keeps original actor pixels during neural background processing. Check the model in `recursos_acao` first.

For timed stereo effects, send at least two distinct `impactos` and one sound each in `ar` and `piso` to `sonorizar_duelo`. Optional `tecido` and `detritos` add secondary sounds. Pass its returned source as `efeitos` with matching `golpes` and `inverter`.

1. Upload one file at a time with `importar_midia`. The client reads up to 16 MiB, encodes the bytes directly as `dados_base64`, and sets `tipo` to `imagem` or `audio`. With the local API running, try `python -I -B instalacao/enviar_midia.py imagem your-panorama.png` in a terminal.
2. Pass each returned `fonte` to `criar_duelo` as `fundo`, `ambiente`, `trilha`, `efeitos` or `voz`. All are optional. Use the same five increasing times in `golpes` for planning and rendering. Keep gaps of at least 0.25 s including the endpoints. Reposition the sound cues to match.
3. Use `montar_efeitos` to place up to 60 cues in a stereo WAV. Each event has a source (`fonte`), placement (`instante`), trim start (`inicio`), length (`duracao`), gain (`ganho`) and left/right pan (`panoramica`, from −1 to 1). Times are in seconds.
4. Listen to a short take with `ouvir_trecho` before committing to a performance. You may place an approved sample at `midia/referencia-voz.wav` for comparison. The tool returns up to 12 seconds of mono WAV. It does not clone voices.
5. Check `previa` around each contact, call `exportar` and poll `tarefa`. Inspect the MP4 with `revisar_fluidez`. Coverage is limited to 30 seconds, 1,800 frames and 5.4 billion decoded pixels. Check `parcial`. Review flagged cuts and motion by eye.
6. Compare scores with `mixar_som`. It copies the video packets to a new MP4, mutes the previous mix by default and ducks the background under a separate voice track. Supply the MP4 or the ID of an exported revision. Call `ouvir_trecho` on each version to compare.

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

Hana • Prism is a dialogue-free eight-second rooftop sequence. The camera follows the runner, slows at the top of the leap and reacts to the landing. This silent example needs no external files. Send the JSON to `criar_filme`.

```json
{"filme":{"nome":"Prism","fps":60,"resolucao":"fullhd","cenas":[{"fonte":"@acao","duracao":8,"intensidade":1,"semente":42,"batidas_acao":[0.62,3.06,4.51,5.34,6.565]}]}}
```

The five time marks are the launch, takeoff, first strike, landing and second strike. Keep them in order with at least 0.2 seconds between events, including the start and end. Set `inverter_acao` to `true` to reverse the screen direction. For a two-second slow-motion replay, set `inicio` to 4, `velocidade` to 0.5 and `duracao` to 2. Reposition your sound cues after retiming. This source has one built-in choreography. Use your own sprites in `@anime` for different characters.

## Draw a shot in 2D

Use `avaliar_trabalho` with `tipo="anime"` for a drawn fight. Call `animar_tracos` to create an editable `@tracos` shot from line work supplied by the connected agent or artist. This example opens and holds an eyelid. Try it with `previa` at 0, 0.125 and 0.25 seconds.

```json
{
  "nome": "Blink",
  "duracao": 0.5,
  "fps": 24,
  "tracos": {
    "fundo": "#E8B89C",
    "camadas": [{
      "nome": "Lid",
      "tinta": "#201520",
      "espessura": 6,
      "preenchimento": "#FFF9EF",
      "poses": [
        {"segundo": 0, "caminho": [[0.2,0.5],[0.35,0.52,0.65,0.52,0.8,0.5]]},
        {"segundo": 0.25, "ate_proxima": "segurar", "caminho": [[0.2,0.5],[0.35,0.18,0.65,0.26,0.8,0.5]]}
      ]
    }]
  }
}
```

Draw back to front. Start each path at a normalized `[x,y]`, with the origin at the top left. Add a straight segment with another point or a cubic curve with `[control1x,control1y,control2x,control2y,x,y]`. A fill closes the path. The stroke width scales from a 720 px short side. Use `"tinta":null` for a flat shadow. Each layer appears at its first pose and disappears at its optional `fim` in seconds.

Use matching segments for smooth or linear motion (`suave` or `linear`). Set `ate_proxima` to `segurar` on the previous drawing to replace it on a cut, change the silhouette or hold a contact. Stagger hair and cloth behind the body. Check foot placement relative to the ground, hips and face proportions in motion. Review the art yourself. The renderer follows supplied paths and timing. It does not infer anatomy or extract new angles from a collage. Keep each shot under 24,000 control points and each saved project within 1 MiB. Export shots separately for longer edits.

## Animate a sheet of cels

1. Import an authorized PNG, WebP or JPEG with `importar_midia`. Call `registrar_atlas` with `imagem`, `nome`, `grade=[columns, rows]`, `origem`, `licenca` and optional `etiquetas`. The default is a dry run. Set `margem` in pixels on each side of each cell. Check the dimensions, then repeat with `validar_apenas=false` and poll the task.
2. Use `fundo=alfa` for transparent art, `claro` for a light neutral sheet, `preto` for light effects on black, or `inteiro` and `categoria=plano` for fully painted shots. Inspect pale hair, dark outlines, dust and gaps between limbs. Prefer the original alpha when available. Each connection has a separate library. Look up the task result in `consultar_atlas` by tag or verify a saved ID with `atlas`.
3. Pass the returned `fonte` as the layer's `imagem` and keep its `grade`. Index starts at 1, left to right. For example, replace the path below with a 2 × 1 painted sheet. The second pose begins at frame 12 at 24 fps. Shot times are local.

```json
{
  "fps": 24,
  "validar_apenas": true,
  "planos": [{
    "tipo": "anime", "duracao": 1,
    "camadas": [{
      "nome": "counter", "papel": "plano",
      "imagem": "gerados/atlas-0123456789abcdef.png", "grade": [2,1],
      "poses": [
        {"segundo": 0, "altura": 1, "celula": 1},
        {"segundo": 0.5, "altura": 1, "celula": 2}
      ]
    }],
    "efeitos": [{"tipo":"fagulhas","inicio":0.5,"fim":0.8,"origem":[0.56,0.4]}]
  }]
}
```

4. For continuous action, add anticipation and recovery drawings. Hold a contact for a few frames. Use `tela_dividida=true` for two leading opaque layers with independent timing. They fill each panel by cropping, so leave headroom. For a transparent actor over a separate `fundo`, use pose fields `sombra` (density) and `chao` (vertical position). Time feathers, leaves, speed lines, electric arcs, glows and sparks with `penas`, `folhas`, `riscos`, `arco_eletrico`, `brilho` and `fagulhas`. Use `audio` and `volume_audio` on `criar_sequencia` for one continuous mix across cuts. Check the preview before export.

### Optional neural enlargement

The operator can convert the [official AnimeVideo-v3 weights](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0) offline. In an isolated conversion environment with PyTorch and ONNX (tested with 2.7 and 1.18), run `python -I instalacao/animevideo.py realesr-animevideov3.pth MODELS`. Use an empty directory. Place the resulting ONNX and SHA-256 files in the operator's `TRAVESSIA_MODELS` directory outside the media root, readable by the worker. Install ONNX Runtime in the worker environment. Check `consultar_atlas`, then select `escala=2`, `3` or `4` in `registrar_atlas`. The model processes RGB per cell, with an 18-pixel overlap. Alpha is resized separately. Enlargement cannot create new poses. A missing or changed model stops the request. Scale 1 preserves native resolution.

Use `recomendar_fluxo` to check configured ComfyUI workflows. [Wan push-in](https://huggingface.co/lovis93/Motion-Lora-Camera-Push-In-Wan-14B-720p-I2V) targets Wan 2.1 I2V 14B 720p and [Jib Up](https://huggingface.co/Lightricks/LTX-2-19b-LoRA-Camera-Control-Jib-Up) targets LTX-2 19B. Validate the base and nodes before considering another checkpoint. External video models, LoRAs, sound generators and third-party sprite packs require separate setup and license review. Crossing does not fetch them from a client request.
