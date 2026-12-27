# Directed 2D action

## Automatic direction

For a lateral tracking shot, keep a small amount of space in front of the runner. The director matches horizontal camera travel to the actor while preserving vertical movement. Animate the legs and arms independently and keep the environment moving even when a drawing is held for two frames. Check the supporting foot against the moving ground. Keep starts, stops, frontal approaches and two-person contact shots separate. A single articulated pose still requires a warning and does not establish a full stride cycle.

Start with `consultar_atlas` and check the cast, background and techniques in the **current connection**. Each installation provides its own art. Registering a transparent actor, a full-frame close-up and a technique effect serves three different purposes. A full-frame insert already has a background. Do not overlay its energy again.

Use `produzir_autonomo` with `motor="anime"`, a prompt, duration in seconds, aspect ratio and seed. Inspect the planned shots and any held drawings. Pass the returned task ID to `tarefa` and review the resulting MP4. A job can finish with review warnings. A missing required drawing calls for additional material.

For a close-up, search for `inserto:gesto` in the atlas. Request `Anime, close das mãos de ACTOR usando TECHNIQUE` for 1–5 seconds, substituting the registered names. A local operator can register a reviewed opaque grid using `gestos_anime.registrar`. Supply an imported image path, actor name, lowercase technique, groups, origin and license. Each group contains a view label, one-based cell numbers in reading order and positive exposure weights of 1–15. For example, a six-cell 3×2 sheet can use `[("prepare", [1, 2, 3], [4, 2, 3]), ("release", [4, 5, 6], [1, 2, 4])]`. Weight a hold instead of copying an image. Keep anticipation, release and recovery distinct. Inspect the crop for fingertips, eyeline and unwanted borders.

The optional 15–20 second water sequence requires 16:9, matched actors, an appropriate water background, registered supporting feet, a side view, an assistant, a seal, a palm set, an attack sheet, an expression and a guard. The director uses a timed sequence and anchored effects. It does not train a model during a render. A single side pose remains a limited sprint even if the camera moves.

## One prompt for a key image

For a new concept or background, the connected assistant can call `gerar_imagem` directly. Translate the user's visual request into a short English prompt. One example is `{"prompt":"A red footbridge over a turquoise mountain river at sunrise, pink cherry trees, no people"}`. The default returns one opaque PNG preview. Set `mostrar=false` when you only need the private file ID. The tool returns a task ID if the worker is still busy. Repeat the same request to retrieve the image or wait with `tarefa`. Concurrent identical calls in the same grant share a job. A failed or deleted result can be generated again.

Use `qualidade="final"` only after reviewing the concept. Final quality runs the full decoder at a larger resolution with more sampling steps. This is a new generation and the composition can change. For exact character appearance and transparent layers use the client's supplied artwork. The local image model creates stills. For motion continue with the steps below.

For the private Linux deployment, install the [stable-diffusion.cpp CLI](https://github.com/leejet/stable-diffusion.cpp/releases/tag/master-1339-75c49f8) and matching CPU libraries in `modelos/ilustracao`. Install [DreamShaper 8 LCM](https://huggingface.co/Lykon/DreamShaper/blob/228d79cb20811466f5c5710aa91f05dabd0b8a14/DreamShaper8_LCM.safetensors) as `dream8.safetensors` and [TAESD](https://huggingface.co/madebyollin/taesd/blob/614f76814bbe30edbe2e627ace1c2234c81a2c0e/diffusion_pytorch_model.safetensors) as `taesd.safetensors`. Use the complete TAESD file. Check publisher digests, model terms and executable permissions. Keep these files read-only for the service and outside all media libraries. The tool does not download models, ask for API keys or send requests to the internet.

The remote `perfil_crossing` tool can narrow the discovery list to `imagem` or `anime`. Refresh the client's list after switching. Use `completo` to restore all permitted tools. The setting applies to a single grant.

## Assemble and review a shot

A shot describes choreography, camera, weather and which view each role needs. The cast list supplies the identities. Keep the shot list and change the cast IDs to perform the same sequence with another pair. Each grant owns its own assets.

1. Upload each approved view via `importar_midia`. Call `registrar_identidade` once per character with a name, origin and views. A view with `uso=articular` requires an isolated full-body transparent PNG and 18 COCO joints, or working DWPose. Use `uso=referencia` for detail drawings. An alternate angle needs a corresponding view. The rig cannot reveal the far side of a single drawing.
2. Run `estudar_movimento` on an authorized short clip with the right actor count. Wait for `tarefa`, then inspect `consultar_movimentos`. Register a full-body segment with `registrar_movimento`. Check each actor's moving intervals and longest hold. For opaque drawings, use complete painted frames in `criar_sequencia` instead.
3. Use `consultar_repertorio` to obtain the private IDs. Try `aplicar_movimento` for one shot or `montar_acao_anime` for a sequence. Preview with `validar_apenas=true` first. Both roles must use the required view and pose labels. The roles follow the order of the source tracks. Keep camera movement off while checking contact.
4. Supply background, wind, water line, light, rain and timed impacts in each shot, or edit a saved project with `animar_ambiente`. Regions use fractions of the frame. The canopy ends at `vegetacao_ate`, water starts at `linha_agua`. Use the same seed and advance `fase` by elapsed seconds between continuous shots. Water distortion and canopy movement precede actor drawing. Some drops and leaves pass in front. Check the actual locations of the hand and foot before placing impacts.
5. Use `previa` and `exportar(rascunho=true)`. Wait for completion. Check the MP4 via `auditar_anime`, with the real cuts in seconds, moving boxes per actor, `exigir_atores=true` and optional joint annotations. Capture close-ups separately when framing changes. The checks estimate camera motion, freezes, repetition, color changes and joint consistency. A reviewer must still examine identity, contact, intent and anatomy.
6. Use `exportar_anime_revisado` for the reviewed workflow. Supply the exact project and completed draft task IDs, one shot per scene and actor boxes in absolute seconds. Only pass `identidade_conferida=true` after checking the images. Set `validar_apenas=false` to queue the final render if all checks pass. Approval of a different revision, a missing cast or a changed preview blocks this workflow. The general export tool remains available for drafts and other workflows. For longer films, review in sections of at most 60 seconds and 1,800 frames, then assemble the approved takes.

## Direct a reusable technique

Use `dirigir_tecnica` on an untrimmed anime scene created by `criar_sequencia`. For a new sequence put the same `direcao` object in the shot. Start with a moving actor layer named A with a `mao` anchor on every pose and a separate background. The following example uses two actors, each with an `olho` anchor. Replace the project ID with your own.

```json
{
  "projeto": "0a00000000000001",
  "cena": 1,
  "direcao": {"ator": "A", "adversario": "B", "estilo": "expansao", "ancora": "mao", "cortes": true},
  "exigencias": ["luz_reativa", "espaco_dinamico", "camera_tecnica"],
  "validar_apenas": true
}
```

Review the warnings and the local cut times. Set `validar_apenas=false` to save a new revision. The previous project stays intact. Copy the returned `reutilizar` settings to another shot and match its role names. No model training is required for this transfer. No file or project identifiers are shared between grants.

For reuse across differently named rigs, label each child layer once with `funcao_gesto`. Face slots are `olhos`, `boca`, `sobrancelhas` and `pupilas`. Finger slots are numbered from the base, for example `indicador1` through `indicador3`. The selected actor owns its own slots. Set `"ponta_de":"indicador","ancora":"ponta"` in the direction to follow the last available segment. Its tip must have that anchor. Explicit face and finger bindings override the corresponding slots. Require individual parts by name in `exigencias` to stop when a target rig lacks them. With `ambiente=false`, the gesture and lighting remain available and the spatial effect is disabled.

* `expansao` bends the plate with an advancing wave. `vortice` has rotating spiral trails. `descarga` adds branching discharges behind the cast. They use different shot timing and framing. Set `ativacao` as a fraction of duration from 0.18 to 0.68. The light follows the emitter. A baked full-frame plate needs `ambiente=false` because the actors cannot be separated from it.
* Set `cortes=true` for face, hand, wide shot and reaction shots. This requires the gaze anchors and excludes other camera tracks. Count these internal cuts when marking actor boxes in seconds from the start of the film. Check both roles in the wide shot. Review holds explicitly. Motion in particles alone does not certify acting.
* Supply named child layers with `papel="objeto"`, one rest pose at time zero, parent attachment, pivot and transparent artwork. Map them in `rosto` for the eyes, brows, mouth or pupils. Each facial strip except the pupils uses three distinct cells in reading order (neutral, contracted, open). Pupils use a separate movable cutout. Use a base drawing without the features being overlaid.
* In `dedos`, list one to three child layers per finger in order from base to tip. Set each segment pivot at the proximal joint and attach the next to a distal anchor. Optional `flexao` specifies signed total degrees per finger. The joints share this rotation and respond with a staggered delay. Use `emissor` and `ancora` for a specific fingertip. Declare `rosto`, `dedos` or `cinco_dedos` in `exigencias` when required. See `catalogo_cenas().direcao_tecnica` for a mapping example.

These procedural shots require supplied motion and art. They cannot infer unseen features, train a new identity from a still, or guarantee correct anatomy. The actor review is a separate step.

## Example request for montar_acao_anime

Replace all sample IDs and media paths with those in the current grant. Each actor needs the corresponding view. The motion in this example must last longer than 1.375 seconds.

```json
{
  "identidades": ["0a00000000000001", "0b00000000000002"],
  "planos": [{
    "movimento": "0000000000000003",
    "papeis": [{"ator": 1, "vista": "perfil"}, {"ator": 2, "vista": "frente"}],
    "fundo": "midia/river.png",
    "ambiente": {
      "vento": 0.48, "vegetacao_ate": 0.39, "reflexo": 0.68, "linha_agua": 0.74,
      "impactos": [{"segundo": 1.375, "tipo": "agua", "ponto": [0.52, 0.81]}]
    }
  }],
  "validar_apenas": true
}
```

See [multi-actor inference](NEURAL_ELENCO.md) for the optional neural backends. Run the diagnostic in the target runtime. A CPU render does not train a video generation model.

## Operação em português

Use `treinar_direcao` quando estiver disponível. As duas equipes recebem o mesmo relógio de cena. A primeira cuida do elenco e a segunda dirige a reação do cenário. Envie o ensaio da sua biblioteca por `solicitar_revisao`, confira o parecer com `consultar_revisao` e compare a correção em `comparar_revisoes`. Cada conexão mantém suas imagens e conversas privadas. O monitor responde às mensagens recebidas enquanto estiver ativo. O aplicativo cliente precisa consultar a caixa para receber as orientações.
