# Direct a 3D performance

The connected AI directs the action. Crossing computes 3D poses, animates two original characters, renders an MP4 and measures movement independently of camera motion. The CPU renderer runs with the basic install. You can use it even if the neural workflows are unavailable.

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

Choose `jab`, `direto`, `gancho`, `chute`, `giratorio`, `joelhada` or `voadora`. Actors are 0 and 1. Set intensity between 0.5 and 1.5. Allow at least 0.55 s for the first peak and between actions, or 0.8 s before a spin or flying kick. One generated shot accepts up to 24 actions with the final peak at 29.2 s and a further 0.8 s for recovery. Use several shots for a longer scene. Sample at 12–120 fps. The native solver uses fixed bone lengths, alternating foot supports, targeted contacts and approximate impulses. It cannot guarantee every requested strike connects. It does not model every possible contact between two bodies.

To direct a different movement, use a calibrated [multi-camera capture or imported joint file](RIG.md). Upload JSON through `importar_midia` with `tipo="poses"`. Keep actor order and scale consistent. Use `avaliar_atores_3d` to check foot drift, joint lengths, similar impact poses and overlapping bodies. Check the actual image for silhouettes, clothing intersections and facial acting. The metrics cannot grade the artwork.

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
- The stage uses Y up, +Z toward the audience. Keep the camera above the floor and outside the actors. The near plane can clip surfaces in extreme close-ups. The wet stage (`lago`) and rooftop (`terraco`) include a moving sky perspective, contact ripples and sparks. `estudio` removes these effects. Up to 24 moving spheres collide with limbs, one another, the floor and stage bounds. The scenery itself is decorative. Props do not push the skeleton.
- Cloth panels, scarves and a hair lock follow constrained particle chains. The pose and [face controls](RIG.md) also work in `exportar_rig_3d`. The editable blend contains the performers and its own camera. The native stages, accessories in `objetos` and shot list belong to `filmar_3d`. Facial curves drive the eyes, eyebrows, jaw and head. Fingers are posed as fists.
- Choose `rascunho`, `hd`, `fullhd` or `4k`. Set `amostras` from 1 to 4 to supersample geometry along each dimension. Large buffers are subdivided. At 4× the renderer may shade 16 times as many samples. Rendering time and free space vary. Choose settings explicitly.
- `inicio` and `fim` select a frame range with an exclusive end. Each worker warms up dynamics from frame zero. This lets you render adjacent chunks on trusted machines with identical input and settings. Assemble chunks in order without a transition. Check `quadros_visiveis` before using a long shot.
- Rendered videos are silent. Use `mixar_som` for the soundtrack. Call [redesenhar_video](REDRAW.md) with the cut times in `cortes` for optional neural finishing. Mosaic gives stained-glass textures. Prompt-based repainting needs the operator's ComfyUI installation. Check temporal consistency before publishing.

## Português

Use `coreografar_3d` para obter a fonte das poses. Para material próprio, use `capturar_3d` com duas ou mais vistas sincronizadas e calibradas ou importe um esqueleto 3D. Confira cada atleta em `avaliar_atores_3d`. Peça a `filmar_3d` um estudo em câmera fixa e depois dirija os cortes. Use `tarefa` para acompanhar. A cena editável do Blender sai de `exportar_rig_3d`. O perfil `estilo` instala o Mosaic para CPU. Para redesenhar por descrição, configure o ComfyUI e consulte `recursos_acao` antes de chamar `redesenhar_video`. A câmera e as partículas ficam fora da avaliação das articulações.
