# Cosmos · CPU astronomy director

Pass a narration to `produzir_cosmos`. Each sentence, newline or vertical bar starts a shot. The planner recognizes Portuguese and English, maps named targets to the local catalog and reports the renderer, duration, notices, sources and the text it understood. Explicit names take precedence over the optional local intent classifier. Rendering works offline on CPU.

## Cinema on CPU

Call `catalogo_cosmos(busca="cinema 3d")` for the supported shot prompts and local resources. Run `produzir_cosmos` with `validar_apenas=true` first. Inspect `motor`, `mundo`, `direcao` (scene, camera and ordered stages), `avisos` and `erros`. For example

```json
{"roteiro":"Uma nave atravessa os anéis de Saturno, desvia de blocos de gelo e mergulha na atmosfera com som de propulsão","segundos_por_cena":7,"fps":24,"legendas":false,"semente":42,"validar_apenas":true}
```

Pass the same request with `validar_apenas=false` and poll `tarefa`. A vertical bar separates independent shots. The built-in sequences cover specific actions and views. Unsupported combinations can still require separate prompts. Missing models, contradictory camera angles, an explicit landing on a gas giant and a request for an uncut orbital descent through clouds are rejected. The opt-in cabin effect is synthesized and can mix under narration. Cloud integration now runs at the requested raster size. Check the cost at preview size before a long render.

Real mission geometry uses a limited arc of baked Cycles views. The other vehicles are simplified solids. Globe and height-field projection, directional lighting, noise, particle trajectories and a cloud-occluded transition are artistic approximations. Quantum optics and density plots are educational diagrams. The renderer does not calculate orbital ephemerides, relativistic ray paths, many-body dynamics or engineering deployment timelines.

### Optional private resource pack

An operator with Blender 4.5, the Python dependencies and an existing Cosmos texture archive can build a fresh directory. Review attribution and the applicable media terms for every source. Place the [Juno](https://science.nasa.gov/resource/juno-3d-model/) and [ISS](https://science.nasa.gov/resource/international-space-station-3d-model/) GLB files as `juno.glb` and `iss.glb` under a trusted, local input folder. Add the [CGI Moon Kit](https://svs.gsfc.nasa.gov/4720/) 5760×2880 unsigned 16-bit displacement TIFF as `luna.tif` and the [MGS MOLA MEGDR](https://pds-geosciences.wustl.edu/mgs/mgs-m-mola-5-megdr-l3-v1/mgsl_300x/meg016/) 16-pixel/degree signed big-endian elevation raster as `mola.img`. Keep the credits with the pack. The first two commands produce 192 rendered views.

```bash
for model in iss juno; do
  mkdir -p "$INPUT/$model"
  blender -b --factory-startup --python-exit-code 1 -P exemplos/cosmos_modelos_blender.py -- "$model" "$INPUT" $(seq 0 95)
done
python exemplos/cosmos_instalar_cinema.py "$INPUT" "$STAGING/cinema-v1"
```

Publish the verified directory as `cinema-v1` in the archive with read-only access for the renderer. The installer refuses an existing destination. Missing optional packs do not prevent use of other scenes. Never expose the operator scripts or an arbitrary Blender script runner as a public MCP tool.

### Audit and optional training

Video manifests include per-shot `auditoria`. Frame count, exact repetitions in a 160×90 luma proxy, mean absolute change and Laplacian variance are measured before subtitles. Dynamic shots that are completely frozen in the proxy fail. Short holds are allowed. Optional small neural heads inspect ten central frames for camera changes and quality symptoms. Their scores are advisory and cannot verify scientific accuracy, subject identity or artistic quality.

To train on your own private studies, provide `estudos.json` as an array of objects with `arquivo` (basename under `clipes/`), `sha256` and `familia` (independent source group). Supply at least six families of decoded clips with ten or more frames each. Run `python ponte/cosmos_aprender_cinema.py STUDIES NEW_FILE.json`. This creates controlled variations and holds out entire families before fitting. Check each confusion matrix, test other material and review clean-shot false alarms before installing a candidate as `cinema-v1/auditoria.json`. Only heads meeting the internal thresholds are exported. The repository ships without private media or trained weights.


## CPU laboratory and starter sequences

Use `catalogo_cosmos(busca="roteiros")` to page through 24 starting scripts. Each entry supplies a script, style and shot length. Always preflight on the target installation. Some sequences require local observations, textures or the optional 3D shot.

Search `catalogo_cosmos(busca="quantum")`, `"astronomy"`, `"orbital"` or `"dupla fenda"`. The `laboratorio` section has its own count and offset, independent of media matches. Its 30 bilingual recipes run without downloaded models or a media archive. Pass the returned `roteiro` or `english` to `produzir_cosmos`. For example

```json
{"roteiro":"Interferência de dupla fenda | Dupla fenda com marcação de caminho | Tunelamento quântico","segundos_por_cena":6,"qualidade":"hd","fps":24,"legendas":false,"validar_apenas":true}
```

Inspect the plan, then submit with `validar_apenas=false` and poll `tarefa`. A procedural plan uses `motor=laboratorio` and redraws at output size. For reusable stock, query `classe="animacao"` and pass the reviewed SHA in `fontes`, or use the exact recipe with `estilo="acervo"`. Stock plays at its native duration by default. A shorter shot extracts the beginning. A longer request fails. Prefer 24 fps horizontal for stock. A 30 fps conversion can repeat frames and square or portrait stock uses padding. Use a procedural plan for native portrait composition. Observational and footage requests cannot use these synthetic clips.

### Reading the images

- The stellar transit uses a numerical dimming curve over a limb-darkened disc. The microlensing curve represents unresolved magnification. The binary solves Kepler's equation. The ring uses a thin point lens. Apparent sizes, speeds, spectra, the gravitational wave spiral and pulsar beams are illustrative.
- Hydrogen clouds sample real orbital densities. Blue and gold separate signs of the wave function, not charges. A moving section reveals the interior of spherical orbitals. These are views of a distribution, never electron trajectories.
- Wave panels show a rescaled probability density above and the real component below. The finite barrier uses split-step propagation in one dimension. Some incoming energies can exceed the barrier. The two box experiments mix modes 1 and 2 or 1 and 3.
- Diffraction screens accumulate seeded samples of idealized intensities. The marked-path example distinguishes the two paths and removes the interference term. The Bloch sphere depicts driven rotation, phase or dephasing. The Bell bar represents equal outcomes for ideal linear polarizers on a Phi-plus pair. It does not measure a Bell inequality.

These illustrations omit quantitative axes and are unsuitable for measurement. Verify scientific claims separately. The lab is excluded from photo-classifier training.

### Optional offline builds

Use a new temporary path for each stage. In the same Python environment as the server, render the lab with `python ponte/cosmos_gerar_laboratorio.py /tmp/new-lab`. To limit the batch append e.g. `--only barrier double` to both commands. Review every clip. Then run `python ponte/cosmos_gerar_laboratorio.py /tmp/new-lab --import-reviewed /path/to/cosmos`. IDs are versioned. The importer checks hashes and decoded frames and rejects conflicting IDs.

The optional terrestrial satellite shot uses local global Earth and cloud maps. Set `CROSSING_COSMOS_ARCHIVE` to your archive and run `python exemplos/cosmos_satelite.py /tmp/new-orbit --blender /path/to/blender` using Blender 4.5 in background mode. Review the shot and map credits before running `python exemplos/cosmos_satelite.py /tmp/new-orbit --import-reviewed`. Request `Satélite 3D sobre a Terra` or `3D satellite over Earth` in automatic mode. Cycles renders a wide background once and a bounded transparent spacecraft pass with the planet still visible to reflections. Compositing uses display-space alpha and a matched sensor shift. This shortcut is limited to this camera path, static background lighting and minimal background parallax. Use a fresh full render for large viewpoint changes or dynamic shadow interactions. Neither build exposes arbitrary scripts over MCP.


## Cockpit journeys

For an illustrative flight, use the default automatic style and include both a cockpit view and a wormhole in the shot list. Try `Vista da cabine da nave em órbita da Terra | Entrada do buraco de minhoca | Travessia do buraco de minhoca | Proxima Cen b em rotação | Vista da cabine da nave chegando em Andrômeda`. Check the local catalog for the named world, Earth maps and galaxy imagery first. The preflight manifest marks participating shots with `viagem`.

Adjacent wormhole shots share a camera clock and two seeded star fields. The window frames a moving view, with an escort craft in galaxy shots. Small exoplanets use fictional relief keyed to their catalog names, including a near-horizon perspective for sunrise. Ocean coverage, sky colors, the lens and the journey itself are speculative. This mode does not establish habitability or simulate a physical wormhole.

Explicit sources, an effects list, a fixed camera, a non-default motion policy or a non-automatic style bypass the flight treatment.

## Temporal reference studies

On a compatible local archive, try `Supernova em expansão | Erupção solar | Estrelas binárias | Quilonova | Jatos polares do buraco negro | Disco de acreção do buraco negro`. Start with `validar_apenas=true` and inspect the per-shot motion preview. These are illustrative CPU effects. A kilonova follows a merger, polar jets and expanding material in the same shot. A supernova can use the expanding shell independently.

Named effects are `ejecta`, `arcos_coronais` (requires a visible solar limb), `binarias`, `quilonova` (both use a dark stellar background), `disco_relativistico` and `jatos_polares`. A named effect takes priority over learned suggestions. Observational mode and archival video preserve the source. Check `catalogo_cosmos.referencias_movimento` for validation counts and eligible automatic suggestions.

The offline operator can supply a JSON list of reviewed single shots. Keep media below the manifest directory. Give crops and re-encodes of the same original the same `familia`. Each clip requires a local path, start and end seconds, a motion label and provenance.

```json
[{"arquivo":"study.mp4","inicio":2.1,"fim":5.8,"efeito":"ejecta","familia":"simulation-A","origem":"local study","credito":"Studio","natureza":"simulation","descricao":"Shell expands past the star"}]
```

```sh
python -IB ponte/cosmos_clipes.py cut cuts.json clips
python -IB ponte/cosmos_clipes.py train clips/clipes.json candidate
```

One row is enough to test cutting. Training requires at least two classes with three independent source families each. Use single shots of 0.8 to 12 seconds. A merger sequence uses the same optional `serie` on three successive intervals of the same video in order `binarias`, `jatos_polares`, `ejecta`. The labels `espiral`, `fluxo`, `plasma` and `nebulosa` transfer timing only to existing scripts. They are excluded from classifier scores. Keep source footage, reports and models private.

The trainer decodes up to 33 uniformly spaced samples per clip and measures optical flow and luminance. With only the basic dependencies it trains a small motion classifier. For a visual candidate, add `--modelos /path/to/models` to the training command and use a fresh output directory. This variant uses local `clip.onnx` and `tokenizer.json`, scores eight frames per clip and learns a calibration layer. The encoder stays frozen. Both variants estimate timing from motion.

The source-grouped validation report in `validacao.json` measures labels on held-out videos. It does not measure still-image retrieval, scientific accuracy or artistic quality. Review errors and render a preview before installing only `temporal-v1.json` in the Cosmos index directory. The live director matches stills to eligible examples by grayscale layout. The chosen classifier scores the reference. Conservative per-class checks, shot geometry and the requested subject limit automatic routing. Without a bank, named effects use built-in timing.

## First render without an archive

```json
{
  "roteiro": "A supernova lança matéria no espaço. | A gravidade deforma o espaço-tempo. | Duas galáxias colidem.",
  "qualidade": "previa",
  "segundos_por_cena": 3,
  "semente": 42,
  "validar_apenas": true
}
```

Inspect `pronto`, `erros`, `planos` and the notices for each shot. Send the same request with `validar_apenas=false` to queue it. Poll `tarefa` with the task ID. `cancelar` stops the job. The result contains a relative MP4 path and a JSON manifest in the client's exports. Use `ler_material` to transfer files. `saida="imagens"` exports one clean PNG per shot plus its manifest. Preserve the manifest and add the appropriate source credits before distribution.

- Quality options are `previa`, `hd`, `fullhd`. Supported framing is `horizontal`, `vertical` or `quadrado` at 24 or 30 fps. Video labels distinguish archive footage, stills, generated art, simulations and conceptual sketches. `legendas=false` disables the script captions. Check framing in portrait mode as the camera crops to fill.
- Supply a recording in `audio_narracao` for optional narration. With automatic timing, the director distributes the duration by estimated reading time. It does not align individual words. With fixed timing, a longer recording blocks the job and a shorter one ends in silence. Without audio the film is silent.
- Use one target per sentence, up to 80 shots, 450 characters per shot, 1–12 seconds each and ten minutes overall. The seed controls the procedural random streams. Output dimensions can exceed the source resolution.

## Documentary flight, titles and subtitles

Try this CPU example without an image archive. The first shot descends into a cloud bank and the second travels between clouds. The renderer integrates density and light at 32 depths per frame in a seeded 3D field with bounded internal resolution. These are artistic reconstructions.

```json
{
  "roteiro": "Entramos na atmosfera de Vênus. | A nave atravessa as nuvens de Vênus.",
  "efeitos": ["imersao", "imersao"],
  "qualidade": "previa",
  "segundos_por_cena": 5,
  "semente": 243225,
  "legendas": true,
  "descricoes": true,
  "destaques": ["Segundo planeta / Vênus", "Atmosfera / Nuvens"],
  "validar_apenas": true
}
```

Check `pronto`, resubmit with `validar_apenas=false` and poll `tarefa`. Requests such as “Fly through the clouds of Neptune” also select the flight renderer. See `catalogo_cosmos` for supported worlds. Fixed cameras, explicit sources and observational footage are incompatible with forced flights.

Set `legendas` (video captions, on by default) and `descricoes` (large titles, off by default) independently. Source labels remain visible. Omit `destaques` for automatic headings, or send one string per scene. Use `Context / Value` for two levels and an empty string to skip a shot.

Supply one continuous recording in `audio_narracao` and set `idioma_voz` to `pt` or `en`. The renderer preserves the voice. It cannot separate speakers or repair pronunciation. Automatic timing uses local Whisper when available and reports estimates when using the script. Set `origem_legendas` to `whisper` to require transcription, or `roteiro` to estimate timing. Review names, numbers and script mismatch warnings.

The job result includes `legendas` (SRT path), `metodo_legendas` and `trechos_legenda`. Read the SRT with `legendas_cosmos(arquivo=...)`, following `proximo` via `inicio`. Submit corrected text with `legendas_cosmos(srt=...)`. Use the returned file in `legendas_prontas` with `origem_legendas="auto"`.

## Optional local archive

The public release contains code only. An operator can populate a small catalog on the render host. Run from the repository root in its Python environment. Point `TRAVESSIA_MCP_HOME` at the same media directory used by the MCP process. With no environment setting, the importer writes to `Filmes/cosmos`. A deployment with multiple workspaces can instead expose a dedicated, read-only catalog to the workers via `CROSSING_COSMOS_ARCHIVE`. Only share material that every permitted client may see. Keep private uploads in their own workspaces. Prepare and review new catalogs offline before mounting them.

```sh
.venv/bin/python -IB ponte/cosmos_importar.py --exoplanetas
.venv/bin/python -IB ponte/cosmos_importar.py --sem-mapas --temas webb andromeda nebulosa --por-tema 2
.venv/bin/python -IB ponte/cosmos_importar.py --listar
```

The first command requests the planet textures and a table of exoplanet properties. The second requests up to two candidate images for each named subject. The default for candidate photos is zero. Use `--alta` for available canonical JPEG or PNG files. The per-topic target can range from 0 to 100, including existing images. Leave extra space above the default 10 GiB reserve for concurrent transfers. The importer deduplicates identical bytes. Check the summary for missing maps or retrieval failures. Review the candidates, their classifications and their original sources. To promote a candidate pass its full digest to `--aprovar`. Add reviewed synthetic stills with their own attribution.

```sh
.venv/bin/python -IB ponte/cosmos_importar.py --aprovar "$SHA256"
.venv/bin/python -IB ponte/cosmos_importar.py --arte /path/to/storm.png --assunto jupiter --titulo "Cloud decks" --autor "Studio credit"
```

Use `catalogo_cosmos` to inspect the inventory and search by subject. Select `perfil_crossing(modo="completo")` for full discovery. Supply optional `fontes` in script order using an empty string for automatic selection, a reviewed SHA-256 for a particular asset, or an image handle such as `midia/shot.png`. The director inspects a supplied image for compatible motion. Use an explicit effect to direct its animation. An explicit source is an editorial choice by the caller.

## Internal motion on CPU

Run `catalogo_cosmos` to inspect the list of effects and per-item suggestions. Run `produzir_cosmos` with validation on before submitting a job. The following example requires compatible local images.

```json
{
  "roteiro": "Plasma do Sol | Uma supernova | Matéria escura | Aurora boreal",
  "estilo": "acervo",
  "movimento_interno": "obrigatorio",
  "efeitos": ["plasma", "choque", "lente", "aurora"],
  "camera_fixa": true,
  "intensidade": 1.0,
  "segundos_por_cena": 4,
  "validar_apenas": true
}
```

The default `automatico` checks metadata, geometry and color. Some images only support camera movement. Check each shot's warnings. Use `obrigatorio` to reject those stills before queueing. The search examines up to four ranked candidates by default and twelve in strict or named mode. Pin a source digest to test a particular item. The director never writes to the source images. `desligado` suppresses synthetic layers on stills. Native simulations and recorded videos have their own motion. For documentary shots, select `observacional` or `filmagem`. Synthetic animation is labeled in video even with captions off.

The optional `efeitos` list accepts one entry per shot. Use `auto`, `original` or a named effect. An explicit effect requests an image, subject to visual checks. A supplied image handle also accepts a named effect without a catalog topic. The caller must verify that the effect makes sense for the image.

| Effects | Use |
| --- | --- |
| `rotacao`, `vortice`, `correntes`, `aurora`, `horizonte`, `aneis` | Short visible-hemisphere turn, atmospheric jets, clouds, curtains of light, limb glow and ring highlights |
| `plasma`, `espiral`, `nebulosa`, `choque`, `cintilacao` | Convection, differential shear, gas flow, expanding shell and stellar peaks |
| `acrecao`, `lente`, `mares`, `orbita` | Disk inflow, deflection, tidal stretching and depth-aware orbital debris |
| `cauda`, `meteoros`, `poeira`, `lava`, `cinzas`, `exaustao` | Comet trails, showers, ballistic dust, thermal flow, ash and engine plumes |
| `ondas`, `reflexo`, `campo`, `fluxo` | Glints, moving specular light, field tracers and radial streaks |

Set `camera_fixa` on stills and compatible mapped globes to isolate internal motion. Set `intensidade` between 0.1 and 2 for layer strength. Video preflight compares four reduced frames with a locked camera. `movimento.previa.fracao_alterada` is the fraction of pixels with a channel change greater than 3 on the 0–255 scale. Below 0.06% the effect fails preflight. This check measures pixel change only. Inspect the render for timing, subject choice, cropping and credibility.

For a textured globe, use `estilo="simulacao"` with a global texture and omit named effects. This supports moving cloud shadows on Earth, jet streams on giant planets, differential ring motion on Saturn and decelerating fragments on breakup. A single disk photo only gives a limited visible arc. These kernels are deterministic visual approximations. They do not infer unseen terrain, train a model or calculate a calibrated physical simulation.

## Optional training and camera preparation

Work on a writable staging copy. The operator importer uses `$TRAVESSIA_MCP_HOME/cosmos`. Point `CROSSING_COSMOS_ARCHIVE` at that same folder when using the indexer and evaluating a candidate. Keep public servers on a read-only validated copy.

```sh
export CROSSING_COSMOS_ARCHIVE="$TRAVESSIA_MCP_HOME/cosmos"
.venv/bin/python -IB ponte/cosmos_idioma.py "$CROSSING_COSMOS_ARCHIVE/intencao-v1.npz"
.venv/bin/python -IB ponte/cosmos_atlas.py
.venv/bin/python -IB ponte/test_cosmos_atlas.py
```

The trainer refuses to overwrite a checkpoint. It fits a small classifier to the built-in phrase list. Check unfamiliar phrasings and unrelated prompts before deployment. Its score is an internal ranking signal. It cannot synthesize missing video or infer arbitrary physics. For example, try `Foto do planeta vermelho | Caminhada espacial | Luzes do norte`. The preflight field `interpretacao` identifies predictions. A missing model leaves keyword routing available.

The basic indexer computes subject framing from local contrast. For optional offline visual screening install ONNX Runtime and tokenizers. Pass `--modelos DIR` containing a compatible joint CLIP graph named `clip.onnx` with 512-dimensional embeddings and its `tokenizer.json`. To rank images using editorial feedback, call `cosmos_atlas.ajustar_seletor` on normalized embeddings with binary keep or reject labels, reserve separate groups for evaluation, then save validated weights with NumPy and pass `--seletor FILE.npy`. Use the same encoder. Rebuilding without these options replaces the visual scores with basic framing data.

Add `--validar-auto` only on an operator-controlled staging archive to enable eligible candidates. It checks resolution, visual family, perceptual duplicates and contrast. Review contact sheets for irrelevant subjects and verify captions and credit. `validado_auto` allows general archive selection. `observacional` still requires `revisado`. Keep pending material out of production. The source stays intact. The plan distinguishes synthetic motion from camera-only framing. The plan records normalized focus and zoom keyframes under `camera`. Matching topics, image composition, format and seed drive the selection. Reuse a digest for an exact match.

## Direction and limits

- `automatico` combines planet textures, archive footage, illustration and procedural scenes. `simulacao` requests a procedural renderer. `acervo` requires reviewed material. `artistico` selects generated or illustrated material. `observacional` filters by archive classification. `filmagem` requires an actual reviewed video clip. The downloader imports images and data only. Video shots require a separately prepared catalog with approved local MP4 segments.
- Try `A Terra gira. | Um satélite orbita a Terra. | Os anéis de Saturno. | Uma nave orbita Kepler-22 b.` with the maps and exoplanet table installed. A missing topic, required map or required archive entry blocks the batch. A keyword match does not guarantee perfect context or correct mission attribution. Review the plan, especially for negations, complex sentences, multiple targets and specific probes.
- Rotating spheres, atmospheric passes, fragments, particles, star and black hole effects and conceptual physics are stylized. Giant planets have cloud descents. Rocky terrain is an approximate texture projection. Exoplanets use a named catalog entry with an illustrative surface. Orbital motion, gravity, particle interactions and speculative phenomena are educational graphics without physical calibration. A still with overlays remains a still. Exact vehicle dynamics, seamless landings and arbitrary reconstruction of science footage are outside this beta.

## Local discovery and retraining

`catalogo_cosmos` accepts a topic or a mission, `classe` (imagem, arte, ilustracao, textura or filmagem), `colecao`, `limite` and `inicio`. The first page reports collection counts. Follow `proximo` until null. Two topics alternate in results. A missing match for a named object can return zero results. A comparison can carry a planet across shots. Use explicit subjects and inspect the preflight for ambiguous sentences.

Offline build on Linux after importing and reviewing your own archive, with CLIP ONNX and its matching tokenizer in `MODELS`:

```sh
mkdir -p "$CANDIDATE"
.venv/bin/python -IB ponte/cosmos_idioma.py "$CANDIDATE/intencao-v2.npz"
.venv/bin/python -IB ponte/cosmos_indexar.py --modelos "$MODELS" --destino "$CANDIDATE/busca-v5.sqlite"
.venv/bin/python -IB ponte/inventario_visual.py --modelos "$MODELS" --destino "$CANDIDATE/inventario-v2.json"
```

Start with a fresh private candidate directory. Set `CROSSING_COSMOS_INDEX` to it for preflight. Without this setting, the server looks beside the catalog and can still load v2, v3 and v4 indexes. Promote the v5 file only after validation.

On each rebuild the CLIP encoder compares 23 pairs of visual descriptions. The director can use these stored contrasts for requests such as a launch pad, liftoff, full planetary disk, terrain, spacecraft cabin or spacewalk. For topics with at least eight eligible views it also compares views within the topic. The adjustment is capped at seven points. It cannot override a rejected identity or grant an approval. Search requires no live image model.

### Visual coverage and review

The command checks for ten distinct examples in every topic defined by `cosmos_descricoes.py`. To evaluate a partial collection for development only, pass `--minimo-por-tema 0`. Maps, unreviewed candidates and additional frames or views of the same file do not raise the count. The trainer groups matching perceptual hashes. Inspect near duplicates and verify subject labels before importing.

Optionally add `--referencias /private/stills` to the index command. This directory contains private JPEG or PNG files named by their SHA-256 digest and a UTF-8 `manifesto.json` array. Each entry requires `arquivo` (digest and extension), `sha`, `tema`, `titulo`, `autor`, `pagina` and `licenca`. Keep attribution and source records. Only include material you are authorized to use. These samples are for training and cross-validation only. They never appear among search or render results. Supply this directory on each rebuild.

The classifier combines two views when useful, class descriptions and two scales of similarity plus per-topic nearest examples on frozen embeddings. Five held-out folds compare the new classifier with a linear baseline on identical samples. The report separates original assets, private examples, reviewed records, videos and per-topic results. Compare the old and new candidates on the original records too. High agreement with catalog labels cannot establish scientific accuracy. This step trains a classifier only.

For an optional second visual encoder, pass `--siglip2 /path/to/vision_model_quantized.onnx`. The tested [SigLIP 2 ONNX vision graph](https://huggingface.co/onnx-community/siglip2-base-patch16-224-ONNX/blob/dedd1e35000301332db9d8d769b3c0f9d5af72ad/onnx/vision_model_quantized.onnx) has SHA-256 `5f2b401c1a4fc095702a5d45348e17ad46c4f87064085365b43c6e8eaa5c0070`. Only the private index builder needs this file. Use a trusted local graph with a 224 × 224 input and a 768-dimensional pooled output.

The v5 report separates `visual` (pixels and generic class prompts), `texto` (source text where available) and `contexto` (combined with fallback to pixels). Inspect `acervo` and `todos` in each channel. Divide `acertos` by `total` for top-1 accuracy. The per-topic mean gives each topic equal weight. Flagged records stay in the denominator. Matching perceptual hashes share a fold. A video contributes one item. Keep a separate, never-trained sample for testing new sources.

Use original titles and keywords in `titulo` and `termos`. Keep assigned labels out of these fields. Vocabulary, word weights and class predictors are fitted inside each training fold. Captions may name the subject directly, so combined accuracy cannot measure image recognition in isolation. When available, `classificacao.visual` retains the separate pixel result. A confident visual disagreement triggers review even when the combined result matches the catalog.

Pass `--acerto-minimo 86` to require 86% combined top-1 on both the original archive and all eligible examples before writing a new index. Incomplete evaluation also fails this check. Pass `--acerto-visual-minimo` with a percentage to require a separate top-1 minimum on pixels alone for both groups. Both checks can run together and default to zero. Test on new sources before deployment.

The trainer uses up to 3,072 examples as centers for local similarity scoring. If your library is larger, try `--max-centros 5120` when building a candidate index. The report records the limit in `max_centros` and the actual count in `centros_visuais`. The same limit applies to every fold and the final model. The global classifier still trains on all eligible training examples. Validation scores include every eligible test example.

Choose a limit from 1 to 5,120 that covers at least one center per represented topic. Above the limit, sampling first reserves one example per topic, then distributes the remaining slots across the other examples. Memory for the dense kernel grows quadratically with the number of centers. Compare per-topic scores, memory use and accuracy on unseen photos before replacing an existing index.

Call `catalogo_cosmos()` for `exemplos_visuais` and `catalogo_cosmos(revisar_visual=true)` for conflicts or uncertainty. Each prediction gives three suggestions when available and the gap between the two highest scores. Treat a margin below 0.65 as uncertain. The threshold is a review heuristic. Validate it on your own data. Review flags preserve the existing label and approval status.

The third file belongs only in the same workspace's `direcao/` after review. Use `buscar_acervo(colecao="todos", estado="todos", tipo="video")` for private video references. Rebuild after adding media. Labels are suggestions. A study is never a render input and indexing does not approve it. Keep all three files private.

## Sources and credit

- [Solar System Scope textures](https://www.solarsystemscope.com/textures/) are credited to Solar System Scope under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The renderer reprojects, lights and animates these maps.
- [NASA Image and Video Library](https://images.nasa.gov/) and [media guidance](https://www.nasa.gov/nasa-brand-center/images-and-media/). Check each original credit, including third-party rights. Archive images can include processed colors or illustrations.
- [NASA Exoplanet Archive, Caltech/IPAC, composite parameters](https://exoplanetarchive.ipac.caltech.edu/docs/pscp_about.html). A name in this table does not imply a resolved photograph.

Run `.venv/bin/python -IB ponte/test_cosmos.py` for offline tests with synthetic fixtures.
