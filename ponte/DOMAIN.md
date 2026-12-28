# Directing a learned effect

Use a private library on Linux. Ask produzir_autonomo for an identified actor performing a domain expansion in 16:9, 4–7 s alone or 7–24 s in a duel. Validate first. Inspect estudo_tecnica and correcao on each shot. Unsupported actors or missing art must stop planning. A hand-only study of 1–5 s is still a separate insert.

## Preparing a local study

1. Select a licensed constant-frame-rate video. Mark six disjoint zero-based intervals, end exclusive, each 24–480 frames. The roles in order are olhar (eye), selo (sign), abertura (release), reacao (countershot), fluxo (depth) and imersao (field).
2. Run the offline trainer with Python 3.12. Replace the synthetic timings with your reviewed ranges.

```sh
.venv/bin/python -IB ponte/estudo_tecnica.py reference.mp4 candidate '{"olhar":[0,45],"selo":[45,100],"abertura":[100,132],"reacao":[132,183],"fluxo":[183,234],"imersao":[234,294]}'
```

3. Inspect candidate PNGs and avaliacao. The small tanh model estimates luminance and temporal difference over phase time. Two withheld windows per phase are separated from training by a gap. A channel must beat the phase mean by 2% on that same clip or it uses the phase mean. Reject the study if both fail. This does not test generalization to new footage, infer pose, synthesize drawings or learn the order of shots.
4. Register a reviewed 4×4 action sheet as a private plano atlas with tags ator:NAME, inserto:gesto and gesto:unlimited void. Cells 1–7 form the hand sign, 8–10 open the barrier, 11–14 show depth, 15–16 reveal the actor. Also register the five-cell eye strip and six-cell opponent expression strip following insercoes.py. Use the exact actor names from the cast. Confirm the staged sequence. Bind the matching atlas id and its rendered PNG digest as atlas and arte_sha256 in expansao-v1.json and set aprovado to true only after review. Keep the candidate directory under the private media root at direcao/tecnicas/ATLAS_ID. No study or character assets ship with the repository.

## Reusing corrections

Register original, unflattened sheets with registrar_atlas. Preserve every drawing in the source even if unused. Operator-controlled files under direcao/correcoes/ATLAS_ID.json bind a validated atlas and original digest to a correction. See test_correcoes.py for the minimal structure. Record the problem, intended fix, original job (antes), author, cel annotations and the per-action ids and integer exposure weights in trechos. The atlas needs ator:NAME and correcao:ACTION. Mark the profile validado only after checking the content. Keep user acceptance separate.

The supported templates are impulso (transparent multiangulo:arrancada, segment arrancada), arco (opaque, passo, clone, lancamento and defesa), and contra-ataque (opaque, avanco, esquiva, contato and venda). Match the opponent and location for prepainted scenes. Director matching uses these private examples as explicit animation instructions. Weight training is separate. Compare the original and revised tasks on the same clock before using the revision as a reference. Never commit the media library, corrections or fitted weights.

After rendering both versions through the MCP, run the operator command below in the same private library. Supply two completed autonomous anime jobs at 24 fps with matching cast, location and frame count. The tool verifies the videos, records each frame's shot and cel references under direcao/comparacoes, and catalogs the complete sheets including unused cells. It does not mark a revision as accepted or change the weights.

```sh
TRAVESSIA_MCP_HOME=/path/to/library .venv/bin/python -IB ponte/historico_correcao.py BEFORE_ID AFTER_ID
```

## Three-way review

1. Keep the untouched MCP result and all arguments. Set reutilizar to false. Record a refusal as a refusal.
2. Direct a separate edit. Save the source sheets, timing and camera keys before encoding. The operator can call exemplo_direcao.compilar with the original director data, a list of reviewed changes and the edited movie SHA-256. See test_demonstracao in test_correcoes.py. Each lens key contains a local frame number, horizontal and vertical center in percent and magnification in percent. Exposures are zero-based starting frames. The compiler fits a smooth path with an acceleration penalty.
3. Preview the fitted shots in isolation before marking their records validado. Store the merged dictionary in planos of the private direcao/exemplos-v1.json index with versao set to 1. This is a local operator decision. Audience approval is separate.
4. Repeat the original request with the same seed, art, format and duration and no cache. Compare the three distinct outputs. Check exemplo_direcao on each shot. Playback uses the matched art, cast, setting, action and cel order. A conflicting impact or incompatible timing leaves the original shot untouched. A successful replay demonstrates reuse on that shot only.

## Reviewed animation sequences

Use this operator workflow when a correction requires new drawings or new shots. Keep both the original art grids and the timed grids in the same private library. Keep a separate record of unused cells and the reasons for excluding them.

1. Register both kinds of sheets as full-frame plans. Prepare the shot notes before encoding the manual edit. Mark each output frame as a drawing (desenho), an accepted interpolation (rife), a hold (exposicao) or a rejected interpolation (protegido). A rejected candidate must resolve to its source drawing. Number frames from zero and cells from one.
2. Run sequencias_revisadas.compilar(report) locally. See test_sequencias_revisadas.py for a complete synthetic input. The compiler returns an inactive recipe. Preserve the original edit report with its frame marks and source hashes.
3. Check the plan in an isolated library. After review, set validado to true on the outer record. Save it atomically under direcao/sequencias-v1/<key>.json with the key from dados.chave. Never accept a recipe from an untrusted prompt. Move the record out of this directory to deactivate it.
4. Call produzir_autonomo with the same arguments and reutilizar set to false. Inspect correcao on each take for the original grid ID, selected drawings, timed cells and counts. Review images and sound before accepting the result. The renderer reads the private sheets and fits the camera again. It does not read the edited movie.

The native planner must accept the request first. Only matching scripts (ignoring case and spacing), cast order, location, aspect ratio, duration and choreography profile can select a sequence. A changed grid or damaged active recipe stops the render. A different request uses the ordinary director. This process teaches a specific sequence through retrieval. It does not fine-tune the neural model or imply audience approval.

## Reviewing motion between drawings

When writing a duel prompt, name the performer in each action. For example, "A uses lightning. B casts fireball." A direct assignment takes priority over a score based on the number of matching tags. Use distinct shots if both actors use the same effect.

The optional offline helper intercalacao_revisada operates on one shot at a time. Pass a list of matching uint8 BGR drawings to registrar with normalized background windows (left, top, right, bottom). Use an empty list for pans or shots without a stable landmark. The helper translates each drawing by at most 2.7 percent of its short edge. Keep a fixed crop with enough headroom for those margins. Inspect the offsets before treating a moving landmark as the background.

Call intercalar(model, art, ids, ticks, n, proteger) with an initialized RIFE model, the registered drawings, one-based original cell IDs, zero-based start frames, total frame count and zero-based indices of intervals to protect. Mark collisions and silhouette changes. Keep the returned candidate frames in a separate timed sheet in order. Set celulas to the returned playback indices and marcas to the frame log. Preserve the original sheet. Preview the result before activating it through the reviewed sequence workflow.

The checks compare line detail, tracked positions and local spacing. They can miss incorrect anatomy and reject useful motion in snow or smoke. Rejected inbetweens stay in the review sheet. The playback list holds the preceding drawing until a valid transition can continue without going backwards.
