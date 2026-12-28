# Reusable 2D motion

Use `animar_coreografia` in the complete MCP catalog or the remote anime profile. It runs on a CPU. No separate JavaScript interpreter, remote video service or graphics card is required. The tool stores the movement separately from the cast in an immutable film project. Pass data only. The server does not accept motion scripts for execution.

## First render

Send this object to `animar_coreografia`.

```json
{
  "modelo": "confronto",
  "internos": ["hana", "vesper"],
  "resolucao": "hd",
  "fps": 30,
  "semente": 42,
  "renderizar": true
}
```

Follow `exportacao.tarefa` with `tarefa` and use the returned media reference. Without `renderizar`, inspect the saved `projeto` with `previa` at 1, 2.5 and 5 seconds. These are the intended fist contacts. The six-second score has 46 and 49 pose keys. `modelo="impulso"` takes one actor and runs for four seconds with 44 pose keys. A pose key describes joint targets. At 30 fps the renderer computes 180 or 120 frames. Neither count represents hand-drawn inbetweens.

Reuse the first result's project ID for another cast. This also tests reach with a shorter arm. Specify the desired background, audio, seed, output settings and cast again. Only movement, events and camera are inherited.

```json
{
  "reutilizar_projeto": "PROJECT_ID",
  "internos": ["vesper", "hana"],
  "perfis": [{"braco": 0.8, "perna": 0.9}, {"braco": 1.2}],
  "resolucao": "hd",
  "fps": 30,
  "semente": 42,
  "renderizar": true
}
```

Use `internos` only when the caller chose the built-in art. For another cast omit both `internos` and `perfis`. Use `importar_midia` for each full-body transparent PNG, then send `personagens` with one entry per actor. Each entry needs `nome`, `imagem` containing the returned source and `espada=false`. Set `espelhar=true` for art facing left. Supply `juntas` with 18 normalized COCO points or install the optional DWPose profile. Separate the hands from the torso. A sheet, a cropped head and overlapping limbs cannot substitute for a full-body rig. Preview the silhouette and reject visible seams. Never replace a missing actor with a built-in character.

## Direct your own action

Choose exactly one of `modelo`, `reutilizar_projeto`, `poses` or `partitura`. To edit an existing motion, read `filme.cenas[0].gesto.partitura` from `abrir_filme`. Submit the edited score as `partitura`, together with a cast. This short example changes the stance, raises a hand and charges it. The two supplied examples are ordinary scores in [repertorio2d.py](../ponte/repertorio2d.py).

```json
{
  "internos": ["hana"],
  "partitura": {
    "duracao": 1.5,
    "atores": [[
      {"t":0,"x":0,"altura":0.46,"inclinacao":8,"rosto":0,"mao":[0.10,0.28],"mao2":[0.16,0.12],"pe":[0.16,0.05],"pe2":[-0.18,0.05]},
      {"t":0.65,"x":0,"altura":0.37,"inclinacao":20,"rosto":10,"mao":[-0.12,0.21],"mao2":[0.22,0.06],"pe":[0.16,0.05],"pe2":[-0.18,0.05]},
      {"t":1.5,"x":0,"altura":0.43,"inclinacao":12,"rosto":-5,"mao":[0.22,-0.06],"mao2":[0.14,0.08],"pe":[0.16,0.05],"pe2":[-0.18,0.05]}
    ]],
    "camera": [{"t":0,"x":0,"y":0.5,"zoom":1},{"t":1.5,"x":0.1,"y":0.62,"zoom":1.45}],
    "eventos": [{"t":0.65,"tipo":"carga","ator":0,"duracao":0.85}]
  }
}
```

- Use seconds, one or two tracks, 0.5–30 seconds, 2–600 strictly ordered keys per actor and 2–180 camera keys. Start each track at zero and end at the score duration.
- One unit is the reference body height. Floor height is zero. World X grows to the right. Actor 0 faces right and actor 1 faces left. Positive local X points forwards.
- `x` and `altura` position the pelvis. `inclinacao` and `rosto` are in degrees. Positive inclination leans forward. `mao` and `mao2` start at the chest with positive Y downwards. `pe` and `pe2` use X relative to the pelvis and positive ankle height above the ground. Begin with 0.05 for a planted ankle.
- Camera `x,y` specify a world center, Y upwards. Zoom 1 covers 1.5 body heights. Set `corte=true` on the first key of a new shot. The last view holds up to that cut.
- Each event accepts `t`, `ator` (zero-based), `duracao` and `tipo`. `carga` follows the wrist, `disparo` travels away from its release point, `choque` brings two primary fists together and `poeira` requires a landing or support. Only explicitly marked fist contacts are checked. The solver cannot guarantee anatomy, identity, foot placement or collisions throughout a complex shot.

## Recognize an existing movement

1. Upload an authorized guide video with `importar_midia`. Use a continuous, fixed-camera shot with visible feet. Run `capturar_movimento` and wait with `tarefa`. With one actor you can set `regiao` to normalized left, top, width and height. This restricts the pose search to a stable subject and enables additional crops for missing joints. Keep other people outside that area. Alternatively import OpenPose data through `importar_poses`.
2. Pass the returned `fonte` as `poses` to `animar_coreografia` with a new cast. Check the reported coverage. Missing landmarks, long occlusions or ambiguous tracks can invalidate a take. Split crossovers and camera cuts before capture.
3. Review the result. The reader estimates scale and floor, keeps the tracked order and converts positions to a new score. It cannot infer a script, detect every identity swap or reconstruct hidden body parts. Set camera cuts, attacks and effects yourself by editing the score. This flow uses existing pose estimation weights. It does not train a model.

## Uso em português

No catálogo completo ou no perfil remoto de anime, chame `animar_coreografia` com um dos exemplos acima. O projeto guarda a coreografia separada do elenco. Informe `reutilizar_projeto` para repetir o movimento com outras artes e confira os contatos com `previa`. Para editar, abra o projeto, copie `filme.cenas[0].gesto.partitura` e passe a versão editada em `partitura`. Para um vídeo de referência, primeiro chame `capturar_movimento`, aguarde a tarefa e forneça a fonte de poses. Para PNGs, use uma figura inteira com fundo transparente por personagem e `espada=false`. O motor aceita cenas de perfil. Verifique cabelos, roupas, mãos, oclusões e apoios. Se algum elemento falhar, corrija a entrada antes de exportar.
