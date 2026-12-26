# Cartoon inbetweens · Quadros intermediários

## Operating guide

Use `diagnosticar_entremeios` before attempting to interpolate. Provide 2–64 consecutive opaque drawings at the same size, or one opaque sheet with `grade` set to [columns, rows]. Compose transparent layers over their background first. Only pass a model ID from the current connection. This operation computes a report in memory.

```json
{
  "imagens": ["midia/sequence-a.png"],
  "grade": [4, 4],
  "margem": 2,
  "proteger": [4, 8, 12]
}
```

The example contains four independent rows. Cells use reading order, starting at 1. Pair 4 is the transition from drawing 4 to drawing 5. Mark the boundaries on both sides of a single impact pose when necessary. Explicit protection takes priority over motion detection. Never force a blend across a cut or a change of viewpoint. The diagnostic does not alter a later render. Carry the protected boundaries into the rendering request. With `interpolar_desenhos`, use individual drawings and set the interval to 1 at protected boundaries. For `finalizar_movimento` use `preservar` in seconds.

- `fluxo` indicates that flow passed the consistency checks. Inspect the actual preview for double outlines, moving masks, eyes, hands and weapons.
- `corte`, `oclusao` and `pausa` protect unsupported changes or holds. These labels are estimates. Rapid action or a bright flash can look like a cut. Add a drawn breakdown when necessary.
- With `modelo`, the benchmark withholds each middle drawing, infers from the two endpoints and scores supported triples at up to 512 px on the longer side. A protected boundary excludes both adjacent triples. Error uses mean absolute channel difference on a 0–255 scale. Lower is better. Report coverage alongside error. Comparing means over different eligible drawings can be misleading.

## Supervised training from sheets

Only use authorized, **sequential and equally spaced** drawings. A character reference board or a set of unrelated poses cannot supply a ground-truth middle drawing. Keep art from the same take together. Use a different take in each sheet. Call `treinar_pranchas` with 2–12 distinct opaque sheets of the same grid. Example for a confirmed, authorized set of three sequences with four independent rows each.

```json
{
  "imagens": ["midia/train.png", "midia/select.png", "midia/test.png"],
  "grade": [4, 4],
  "proteger": [[4, 8, 12], [4, 8, 12], [4, 8, 12]],
  "sequenciais": true,
  "autorizado": true,
  "epocas": 12,
  "validar_apenas": true
}
```

Validation checks the grid, files and number of potential triples. Run the diagnostics separately. Repeat with `validar_apenas=false` to enqueue a private training job. Follow `tarefa`. The final sheet is held out for testing. With three or more sheets, the penultimate sheet selects the checkpoint. With only two, the final epoch is used. At least 8 usable training triples and 2 usable test triples must survive the motion and overlap checks. Supply enough extra poses to cover possible rejections.

For video training, `treinar_entremeios` uses the native frame rate specified in `fps`. The final fifth of each video is held out. If there are at least 40 decoded frames, a separate preceding tenth is reserved for checkpoint selection. The frame buffer is cleared at each split. Exact decoded matches with fitting or selection data are excluded from subsequent evaluation. Near duplicates or re-encoded scenes may escape this check. Use separate takes for independent evaluation.

Both operations accept `comparar_com` to evaluate an existing model on the candidate's held-out examples. Every run has its own ID. `validacao` reports sampled pixel errors before visibility correction. `quadros_ocultos` checks actual predictions including occlusion handling on full proxy frames. For videos this uses a bounded sample of up to four examples per clip. The recommendation never switches the active model. Inspect candidate and prior model on the same independent shots before making a production choice.

## Guia rápido em português

1. Separe os desenhos por ação e ângulo. Use `diagnosticar_entremeios` para conferir a continuidade antes de interpolar. Uma prancha 4 × 4 de quatro tomadas independentes usa `proteger=[4,8,12]` para bloquear as passagens entre linhas. Informe `modelo` para avaliar a previsão do desenho central oculto de cada trio. Aponte os mesmos cortes no render.
2. Reserve `treinar_pranchas` para desenhos consecutivos, em intervalos iguais, com autorização confirmada. Exclua folhas de referência e poses soltas. A última prancha é de teste. A penúltima seleciona a época quando houver pelo menos três pranchas. Valide primeiro e acompanhe a tarefa ao iniciar o treino.
3. Para vídeos autorizados use `treinar_entremeios` e informe a cadência real. Use `comparar_com` nos dois modos para medir outra rede nos mesmos exemplos reservados. Os pesos anteriores continuam intactos. Avalie a cobertura de trios, o erro em relação à repetição do quadro anterior e a aparência no vídeo. Uma previsão com erro baixo ainda pode deformar as mãos ou o rosto.
