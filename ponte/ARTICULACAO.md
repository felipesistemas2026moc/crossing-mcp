# Directed character rigs and contact checks

Pass these fields to `criar_sequencia`. Use `catalogo_cenas` to check capabilities. Plan times are local seconds. Screen coordinates run from the top left to the bottom right in fractions of the frame **before** the camera moves. UV coordinates refer to one cell after its mesh deformation and before placement or mirroring.

## Place a drawing on another drawing

A pose's `pivo` is the UV point that lands at `centro`, both defaulting to [0.5, 0.5]. Rotating with positive `giro` turns counterclockwise on screen. Set `espelhar` to mirror the artwork horizontally around the pivot before rotation. Named UV marks live in `ancoras`. Keep the same names in every pose of the layer. Coordinates can change with different drawings. A held cel keeps its marks until the next cel replaces it. Marks interpolate within the same drawing or across a mesh transition.

Set `pai` to the parent layer name and `encaixe` to one of its marks. The child's pivot attaches there. For exact attachment, keep its `centro` at [0.5, 0.5] and its `arco` at [0, 0]. Other values add an offset in the parent frame. A child inherits the parent's rotation, mirror, change in scale relative to its initial height, and opacity. Parent and child stay in the drawing order supplied. A sleeve can appear behind a torso even though its transform depends on that torso. A parent must be active for the entire child interval. `atraso` shifts all that layer's poses in seconds.

## Two bones and a hand effect

Use three transparent PNGs with square cells, separate upper arm and forearm drawings extending rightwards from x=0.1 to x=0.9 along the centerline, and a painted background. The third cutout is a prop held in the hand. Replace the paths with imported assets in the same library. No artwork or model weights ship with this example.

```json
{
  "validar_apenas": true,
  "resolucao": "hd",
  "fps": 30,
  "planos": [{
    "tipo": "anime", "duracao": 1,
    "fundo": "midia/f.png",
    "exigencias": ["ik", "hierarquia", "ancoras", "contatos", "arco_eletrico"],
    "camadas": [
      {
        "nome": "arm", "imagem": "midia/arm.png",
        "poses": [{"segundo": 0, "altura": 0.2, "centro": [0.35, 0.5],
          "pivo": [0.1, 0.5], "ancoras": {"elbow": [0.9, 0.5]}}]
      },
      {
        "nome": "forearm", "papel": "objeto", "imagem": "midia/forearm.png",
        "pai": "arm", "encaixe": "elbow",
        "poses": [{"segundo": 0, "altura": 0.2, "pivo": [0.1, 0.5],
          "ancoras": {"hand": [0.9, 0.5]}}]
      },
      {
        "nome": "prop", "papel": "objeto", "imagem": "midia/prop.png",
        "pai": "forearm", "encaixe": "hand",
        "poses": [{"segundo": 0, "altura": 0.08, "pivo": [0.1, 0.5]}]
      }
    ],
    "cadeias": [{
      "primeiro": "arm", "segundo": "forearm", "ponta": "hand", "dobra": 1,
      "alvos": [{"segundo": 0, "centro": [0.46, 0.5]},
                {"segundo": 0.8, "centro": [0.46, 0.42]}]
    }],
    "contatos": [
      {"camada": "forearm", "ancora": "hand", "inicio": 0.8, "alvo": [0.46, 0.42]}
    ],
    "efeitos": [
      {"tipo": "arco_eletrico", "seguir": "forearm", "ancora": "hand",
       "inicio": 0.65, "fim": 1, "raio": 0.12, "quantidade": 8}
    ]
  }]
}
```

Use `dobra=-1` to switch the bend direction. Two-bone IK solves each rendered frame, keeping both segment lengths. Target times are shot-local, starting when both pieces appear. The target holds after the last key. A target beyond the reach tolerance fails preflight. Plan for the actual aspect ratio since the bone lengths come from cell dimensions and pose height. Use planted ankle targets during support and moving targets in flight.

## Contacts, powers and instances

- Check a collision at `inicio` with a fixed `alvo` or the pair `outra` and `oposta` for the other layer and its anchor. The nearest frame is measured. Set `fim` for an interval ending just before that time. With no target, the interval must cover at least two frames. The check then measures the largest drift from the first position.
- `tolerancia` is a fraction of the frame height, default 0.01. A failed required contact blocks output. `exigir=false` records a diagnostic instead. Inspect `planos_validados[].articulacao` for the worst local frame (zero-based), residuals and pass status. This checks the declared marks only. Review occlusion, silhouettes, contact visibility after the camera, and character likeness by eye.
- Start an effect at `seguir` plus `ancora`. A moving endpoint uses `seguir_destino` and `ancora_destino` together instead of `destino`. Use `cone_fogo` for a directed flame, `chama_negra` for rising dark fire, `vortice` for lens distortion and `lua_vermelha` for a red disc and color change. Combine effects with drawn poses. These are deterministic 2D effects.
- Use `instancias` on an independent transparent layer for delayed silhouettes or background characters. Each entry accepts `deslocamento` in screen fractions, `escala`, `defasagem` in seconds and `opacidade`. The copies share the sheet and draw underneath the source. They do not inherit the source's children.
- Validate the sheet, set `validar_apenas=false` to create the project, then inspect hands and feet in the preview before export.

## Português

Na ferramenta `criar_sequencia`, use `pivo` para posicionar a articulação e `ancoras` para marcar mãos, olhos, pés ou armas em cada desenho. Em uma peça ligada por `pai` e `encaixe`, mantenha o centro [0.5, 0.5] para unir os pontos. A ordem das camadas controla a profundidade. O exemplo acima usa duas peças articuladas, um objeto preso à mão e um arco elétrico.

Para medir o apoio do pé, inclua em `contatos` um item como `{"camada":"ator","ancora":"pe","inicio":0,"fim":0.3,"tolerancia":0.01}`. O sistema compara o deslocamento com 1% da altura do quadro antes da câmera. Para medir um golpe, informe um `alvo` ou outra camada e sua âncora com `outra` e `oposta`. Confira o pior quadro em `planos_validados[].articulacao`. A avaliação depende da precisão das marcações fornecidas. Revise a arte e o enquadramento na prévia.
