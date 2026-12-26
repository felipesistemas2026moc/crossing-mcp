# Direct a 3D performance

The connected AI directs the action. Crossing computes 3D poses, animates two original characters, renders an MP4 and measures movement independently of camera motion. The CPU renderer runs with the basic install. You can use it even if the neural workflows are unavailable.

## Ten-second action study

Call `coreografar_3d` with `{"sequencia":"emboscada","fps":24}`. Forward its `filmagem` object as the arguments to `filmar_3d`. Use the returned task ID to poll `tarefa`. The suggested settings include two original performers, a kunai, moving hair and cloth, a forest and stereo cues. Edit the cast or replace the camera to explore variations. To reuse a saved cast, remove `elenco` before supplying `ficha`.

| Time in seconds | Action and coverage |
| --- | --- |
| 0–1.46 | Raise both hands and form a seal. |
| 1.46–2.96 | Widen the stance and prepare the blade. |
| 2.96–3.46 | Dip and turn the shoulders. |
| 3.46–4.71 | Reveal the attacker and catch the first strike. |
| 4.71–6.63 | Recover and load the counter. |
| 6.63–8.08 | Strike, widen on the reaction and hold the landing. |
| 8.08–10 | Finish on the lead performer's gaze. |

`direcao="combate"` recognizes this ten-second take. The camera snaps cuts to whole frames. `smear` controls tapered motion streaks on fast wrists and ankles for any 3D take. Set a strength from 0 to 1. It defaults to 0.84 in this study and zero elsewhere. Both poses use a common camera to exclude movement from panning. A cut clears the streak. Check `quadros_smear` for the number of affected frames. These screen effects appear in native renders. The exported Blender scene retains the animated poses.

## First take

Ask your MCP client to call `coreografar_3d` with `{"fps":30}`. The default rehearsal has seven actions and lasts six seconds. Each event records the intended peak (`apice`), the time of contact or closest approach (`segundo`), a 3D point in metres and a `contato` flag. Align sound effects with confirmed contacts. Use the returned `fonte` as `poses` in later calls.

For a custom sequence, pass this instead.

```json
{
  "fps": 48,
  "golpes": [
    {"segundo":0.65,"ator":0,"acao":"jab","resposta":"esquiva"},
    {"segundo":1.40,"ator":1,"acao":"direto","resposta":"bloqueio"},
    {"segundo":2.35,"ator":0,"acao":"giratorio","resposta":"esquiva"},
    {"segundo":3.30,"ator":1,"acao":"voadora","resposta":"contato","intensidade":1.15}
  ]
}
```

Choose a strike (`jab`, `direto`, `gancho`, `chute`, `giratorio`, `joelhada`, `voadora`, `uppercut`, `cotovelada`, `rasteira`, `martelo`, `espada`, `estocada`, `tecnica`, `arremesso`, `aereo`) or travel (`corrida`, `salto`, `mortal`, `estrela`). Responses include `contato`, `bloqueio`, `esquiva`, `esquerda`, `direita`, `recuo`, `rolamento` and `queda`. Use `x` and `z` for the action centre, `rumo` for heading in degrees and `altura` for support height in metres. Actors are 0 and 1. Set intensity between 0.5 and 1.5. Allow at least 0.55 s for the first peak and between actions, 0.8 s for acrobatics and 1.2 s for a run. One generated shot accepts up to 24 actions with the final peak at 29.2 s and a further 0.8 s for recovery. Use several shots for a longer scene. Sample at 12–120 fps. The native solver uses fixed bone lengths, alternating foot supports, targeted contacts and approximate impulses. It cannot guarantee every requested strike connects. It does not model every possible contact between two bodies.

To direct a different movement, use a calibrated [multi-camera capture or imported joint file](RIG.md). Upload JSON through `importar_midia` with `tipo="poses"`. Keep actor order and scale consistent. Use `avaliar_atores_3d` to check foot drift, joint lengths, similar impact poses and overlapping bodies. Check the actual image for silhouettes, clothing intersections and facial acting. The metrics cannot grade the artwork.

## Cast, coverage and sound

1. Call `coreografar_3d` with `{"sequencia":"contragolpe","fps":30}` or choose `perseguicao`. To join two to eight compatible takes, pass their source IDs in `fontes` to `combinar_movimentos_3d`. Inspect the joins for changes in balance.
2. Pass the returned `fonte` as `poses` to `planejar_camera_3d`. Use `cinema` for varied angles, `orbita` to inspect the performance and `combate` for low shots, contact inserts and wider reactions. Contact inserts need distinct confirmed hits. With no suitable contact, the director uses the cinema plan. Keep `direcao="manual"` to supply your own camera keys.
3. Use the following arguments in `filmar_3d`, replacing the example source. Check a draft before increasing resolution or sampling.

```json
{
  "poses": "gerados/replace-with-your-source.json",
  "ambiente": "floresta", "direcao": "combate", "resolucao": "rascunho",
  "semente": 42, "vento": 1.4, "impacto": 0.5, "som_ambiente": true,
  "elenco": [{"nome":"Sol","traje":"armadura"},{"nome":"Mar","traje":"manto","cabelo":"longo"}],
  "tecnicas": [{"ator":0,"segundo":0.2,"tecnica":"pulso"}]
}
```

Call `salvar_elenco_3d` with that same cast to reuse its `ficha` in place of `elenco`. Each actor can define named techniques with an origin joint, energy cost, cooldown, range and reaction. Effects include `raio`, `onda`, `fogo`, `gelo`, `ilusao`, `corte` and `escudo`. The profile controls procedural geometry. It cannot infer an exact character model from a portrait.

The forest includes moving foliage, birds, water, shadows and debris kicked up by contact. Render with the same seed for repeats. `exportar_rig_3d` supports camera keys, an editable forest and rigid debris in Blender. Choose `motor_blender` as `eevee` or `cycles`. Technique cues are metadata in the blend file. Rebuild native screen effects in compositing if needed.

## Camera, face and motion

Start with `filmar_3d` using only `poses`. This gives a locked, full-stage shot with a plain background. Poll `tarefa` with the returned ID until completion. Save the first version as a reference. Then try the following. Replace the sample path with the actual performance.

```json
{
  "poses":"gerados/corpo-0123456789abcdef.json",
  "resolucao":"hd",
  "ambiente":"lago",
  "vento":1.2,
  "amostras":2,
  "camera":[
    {"segundo":0,"distancia":5.5,"azimute":-12,"elevacao":4,"lente":39},
    {"segundo":0.93,"corte":true,"alvo":"dupla","distancia":3.6,"azimute":32,"giro":-3,"lente":44},
    {"segundo":1.50,"alvo":"dupla","distancia":3.6,"azimute":48,"giro":1,"lente":44},
    {"segundo":1.55,"corte":true,"distancia":5.3,"azimute":-10,"lente":39}
  ],
  "expressoes":[
    {"ator":0,"segundo":0,"sobrancelhas":0.4,"boca":0},
    {"ator":0,"segundo":1.85,"sobrancelhas":1,"boca":0.8},
    {"ator":0,"segundo":2.15,"sobrancelhas":0.6,"boca":0}
  ],
  "objetos":[{"centro":[-1.6,1,0.5],"velocidade":[2,0,-0.2],"raio":0.14,"massa":0.3,"cor":"#ff9725"}]
}
```

- `mundo` looks at a fixed `centro` in metres. `dupla` tracks the performers. Use `head`, `chest`, `pelvis`, `wrist_l`, `wrist_r`, `ankle_l` or `ankle_r` and `ator` to track a joint. Lenses use a 36 mm horizontal gate. Camera angles are in degrees. Set `corte` on the incoming key to cut directly. Otherwise the camera eases between keys.
- The stage uses Y up, +Z toward the audience. Keep the camera above the floor and outside the actors. The near plane can clip surfaces in extreme close-ups. The wet stage (`lago`) and rooftop (`terraco`) include a moving sky perspective, contact ripples and sparks. `estudio` removes these effects. Up to 24 moving spheres collide with limbs, one another, the floor and stage bounds. Forest events affect the surroundings. Props do not push the skeleton.
- Cloth panels, scarves and a hair lock follow constrained particle chains. The pose and [face controls](RIG.md) also work in `exportar_rig_3d`. The editable blend contains the performers and its own camera. The native renderer and Blender use different assets and shaders. `objetos` belongs to `filmar_3d`. Facial curves drive the eyes, eyebrows, jaw and head. Fingers are posed as fists.
- Choose `rascunho`, `hd`, `fullhd` or `4k`. Set `amostras` from 1 to 4 to supersample geometry along each dimension. Large buffers are subdivided. At 4× the renderer may shade 16 times as many samples. Rendering time and free space vary. Choose settings explicitly.
- `inicio` and `fim` select a frame range with an exclusive end. Each worker warms up dynamics from frame zero. This lets you render adjacent chunks on trusted machines with identical input and settings. Assemble chunks in order without a transition. Check `quadros_visiveis` before using a long shot.
- Sound is off by default. Set `som_ambiente=true` for stereo action effects and ambience. Use `mixar_som` for the soundtrack. Call [redesenhar_video](REDRAW.md) with the cut times in `cortes` for optional neural finishing. Mosaic gives stained-glass textures. Prompt-based repainting needs the operator's ComfyUI installation. Check temporal consistency before publishing.

## Optional workers

- For `redesenhar_video`, use `distribuir=true` with explicit `cortes` in seconds. The operator sets `CROSSING_REDRAW_PORTS=8188,8189` for two to sixteen dedicated ComfyUI instances on loopback, including trusted SSH tunnels. Keep models and settings consistent across workers. Only use workers allowed to receive the media. Verify checkpoints before resuming.
- For `finalizar_movimento` with `motor="rife"`, install ONNX Runtime and configure an absolute `CROSSING_RIFE_ONNX` path plus its trusted `CROSSING_RIFE_SHA256` digest. Supply a self-contained model with two dynamic NCHW float32 RGB inputs in [0,1], optional float32 timestep and one RGB output. Frames are padded to multiples of 32. Without a timestep, request 2× fps. This step interpolates existing drawings.
- `estilizar_video` can attempt an installed graph despite a low memory estimate. Set `experimentar=false` for conservative scheduling. Missing weights and nodes still require operator setup. No model downloads run automatically.

## Português

Para testar a cena de dez segundos, chame `coreografar_3d` com `{"sequencia":"emboscada","fps":24}`. Passe o objeto `filmagem` retornado como argumentos de `filmar_3d` e acompanhe com `tarefa`. A cena inclui selo, postura com kunai, esquiva, bloqueio, contra-ataque, queda e close. Ajuste `smear` de 0 a 1 em qualquer filmagem 3D para acentuar pulsos e tornozelos em alta velocidade. `quadros_smear` conta os quadros afetados. O efeito é interrompido nos cortes.

Use `sequencia="contragolpe"` ou `"perseguicao"` para o primeiro ensaio. Combine tomadas compatíveis com `combinar_movimentos_3d` e salve o figurino de cada ator em `salvar_elenco_3d`. Em `filmar_3d`, use `ambiente="floresta"`, `direcao="combate"` e `som_ambiente=true` para destacar os contatos e as reações. O modo `cinema` varia os planos. O modo `orbita` permite examinar a encenação. Reutilize a mesma semente para comparar resultados. A distribuição por cortes requer instâncias autorizadas de ComfyUI. RIFE precisa de um modelo ONNX compatível fornecido pelo operador.

Use `coreografar_3d` para obter a fonte das poses. Para material próprio, use `capturar_3d` com duas ou mais vistas sincronizadas e calibradas ou importe um esqueleto 3D. Confira cada atleta em `avaliar_atores_3d`. Peça a `filmar_3d` um estudo em câmera fixa e depois dirija os cortes. Use `tarefa` para acompanhar. A cena editável do Blender sai de `exportar_rig_3d`. O perfil `estilo` instala o Mosaic para CPU. Para redesenhar por descrição, configure o ComfyUI e consulte `recursos_acao` antes de chamar `redesenhar_video`. A câmera e as partículas ficam fora da avaliação das articulações.
