# Animate an illustration

[Português](#português)

Use `animar_imagem` with your own artwork. It creates an editable project. Return to `previa`, `editar`, `exportar` and `tarefa` to review and finish the scene. Your client supplies the image through `importar_midia` or a local file. Use the returned relative path. Long-term consistency is easier with a separate character design and background.

### Hand-drawn run cycle

Ask your image tool for one transparent PNG with 16 distinct right-facing sprint drawings in a 4 by 4 grid. Keep all figures at the same scale, with the same clothes, light and direction. Lay them out chronologically from left to right and top to bottom. Alternate contact, compression, passing, extension and flight on both legs. Leave transparent padding between bodies and exclude shadows, labels, borders and scenery. Render the landscape separately as a wide panoramic image. Inspect hands, feet and left/right leg order before importing.

```json
{
  "desenho": {
    "imagem": "midia/run.png", "grade": [4, 4], "ritmo": 30,
    "fundo": "midia/sky.jpg", "trajeto": "seguir", "altura": 0.62,
    "atmosfera": "brasa", "vento": 0.84
  },
  "duracao": 3, "fps": 60, "resolucao": "hd"
}
```

`ritmo` controls drawings per second. The camera, stage and particles update at output fps. At 30 drawings per second and 60 fps, each drawing lasts two frames. Use `ordem` for one-based remapping or deliberate holds. A sheet supports up to 64 cells, up to 16 per axis. `ancora` can be `pe` for foot alignment, `original` to preserve cell placement or `centro` to stabilize the torso. Choose `cruzar` for a crossing, `salto` for a ballistic jump, `seguir` for tracking or `fixo` for a clean backdrop. `atmosfera` accepts `limpa`, `chuva` or `brasa`. Use `ciclo=false` to hold the last drawing.

### One drawing with articulated limbs

Use a transparent front-facing A pose, arms extended away from the body, shoes completely visible and feet apart. A single drawing supports `guarda`, `aceno` and `chute`. For custom choreography set `guia` to a [normalized pose file](CAPTURA.md) and `ator` to 1 or 2. The guide takes precedence over the built-in movement. DWPose can detect starting joints with the motion profile installed.

```json
{
  "desenho": {
    "imagem": "midia/actor.png", "acao": "chute",
    "trajeto": "seguir", "vento": 0, "chao": 0.91,
    "altura": 0.73, "atmosfera": "limpa"
  },
  "duracao": 2.3, "resolucao": "rascunho", "fps": 30
}
```

If detection fails, set `juntas` to 18 [x, y] pairs normalized from the top left. Use the actor's right and left. COCO18 order is nose, neck, right shoulder/elbow/wrist, left shoulder/elbow/wrist, right hip/knee/ankle, left hip/knee/ankle, right eye, left eye, right ear, left ear. The returned points can be reviewed and adjusted. Limb lengths stay fixed. Hidden surfaces, hands, hair, cloth and facial details in a single drawing cannot be reconstructed reliably. Inspect joint seams. For portrait photos, complex backgrounds or new viewpoints, call `recomendar_fluxo` and check [GPU requirements](NEURAL.md).

### Continuity and lighting

`revisar_continuidade` takes `projeto` and an optional earlier project ID in `referencia`. It checks named anime actors, drawing references, large scale changes and sheet cadence. With `corrigir=true` it saves a revision for palette discrepancies on native actors and excessive drawing cadence. Drawings and intentional cuts stay under your control. Check duplicates and morphology visually.

For modeled light, request `planejar_3d` with `motor="blender"`, `cinema=true`, `resolucao="rascunho"` and a short pose interval. The result includes the studio MP4 at `cinema` and `fonte`, the editable Blender file and separate CPU controls. The camera tracks volumes estimated from 2D joints. The studio uses Cycles on CPU, eight samples and denoising. Limit each shot to 120 frames and 56 million pixels in total. Start with three frames to check installation and time. The model is a lighting study with simplified anatomy.

## Português

Use os dois exemplos JSON acima na ferramenta `animar_imagem`. Envie a arte com `importar_midia` e substitua os nomes de arquivo pelas fontes retornadas. Para corrida, gere uma prancha de 16 poses diferentes, em ordem de leitura, sobre fundo transparente. Mantenha pés, mãos e cabelos dentro de cada célula, sem sombra nem moldura. Use `ordem` para trocar ou repetir células, começando em 1. A cadência dos desenhos é independente da câmera. Em 30 desenhos por segundo e saída a 60 fps, cada pose dura dois quadros. Revise a troca das pernas e o contato no chão.

Para animar um único PNG, use a figura inteira de frente, braços afastados, pés separados e sem fundo. Escolha `aceno`, `guarda` ou `chute`. O [perfil de movimento](CAPTURA.md) detecta as articulações iniciais. Você também pode fornecer os 18 pares normalizados COCO18 em `juntas`. Para transferir a ação de um vídeo use o JSON de `capturar_movimento` em `guia`. O desenho mantém as proporções dos membros. Confira pivôs e sobreposições, especialmente na roupa, nos quadris e nas mãos. Uma foto com cenário ou uma vista de outro ângulo exige outra técnica. Consulte `recomendar_fluxo`.

Entre capítulos, use `revisar_continuidade` com o projeto atual e o anterior em `referencia`. A correção opcional grava outra revisão para ajustes de paleta dos atores nativos e cadência. Confira a prévia. Para iluminação em 3D, use `planejar_3d` com `cinema=true` e Blender. Comece com três quadros. O máximo por tarefa é 120 quadros e 56 milhões de pixels somados. Os personagens 3D são volumes de estudo. O resultado ajuda a conferir câmera e luz antes do acabamento.
