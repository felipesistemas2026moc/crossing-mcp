# Cosmos · CPU astronomy director

Pass a narration to `produzir_cosmos`. Each sentence, newline or vertical bar starts a shot. The planner recognizes Portuguese and English, maps named targets to the local catalog and reports the renderer, duration, notices, sources and the text it understood. Explicit names take precedence over the optional local intent classifier. Rendering works offline on CPU.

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

Use `catalogo_cosmos` to inspect the inventory and search by subject. Select `perfil_crossing(modo="completo")` for full discovery. Supply optional `fontes` in script order using an empty string for automatic selection, a reviewed SHA-256 for a particular asset, or an image handle such as `midia/shot.png`. The director treats a supplied image as a still with camera movement. An explicit source is an editorial choice by the caller.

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

Add `--validar-auto` only on an operator-controlled staging archive to enable eligible candidates. It checks resolution, visual family, perceptual duplicates and contrast. Review contact sheets for irrelevant subjects and verify captions and credit. `validado_auto` allows general archive selection. `observacional` still requires `revisado`. Keep pending material out of production. A photo remains a still with a camera track. The plan records normalized focus and zoom keyframes under `camera`. Matching topics, image composition, format and seed drive the selection. Reuse a digest for an exact match.

## Direction and limits

- `automatico` combines planet textures, archive footage, illustration and procedural scenes. `simulacao` requests a procedural renderer. `acervo` requires reviewed material. `artistico` selects generated or illustrated material. `observacional` filters by archive classification. `filmagem` requires an actual reviewed video clip. The downloader imports images and data only. Video shots require a separately prepared catalog with approved local MP4 segments.
- Try `A Terra gira. | Um satélite orbita a Terra. | Os anéis de Saturno. | Uma nave orbita Kepler-22 b.` with the maps and exoplanet table installed. A missing topic, required map or required archive entry blocks the batch. A keyword match does not guarantee perfect context or correct mission attribution. Review the plan, especially for negations, complex sentences, multiple targets and specific probes.
- Rotating spheres, atmospheric passes, fragments, particles, star and black hole effects and conceptual physics are stylized. Giant planets have cloud descents. Rocky terrain is an approximate texture projection. Exoplanets use a named catalog entry with an illustrative surface. Orbital motion, gravity, particle interactions and speculative phenomena are educational graphics without physical calibration. A still with overlays remains a still. Exact vehicle dynamics, seamless landings and arbitrary reconstruction of science footage are outside this beta.

## Sources and credit

- [Solar System Scope textures](https://www.solarsystemscope.com/textures/) are credited to Solar System Scope under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The renderer reprojects, lights and animates these maps.
- [NASA Image and Video Library](https://images.nasa.gov/) and [media guidance](https://www.nasa.gov/nasa-brand-center/images-and-media/). Check each original credit, including third-party rights. Archive images can include processed colors or illustrations.
- [NASA Exoplanet Archive, Caltech/IPAC, composite parameters](https://exoplanetarchive.ipac.caltech.edu/docs/pscp_about.html). A name in this table does not imply a resolved photograph.

Run `.venv/bin/python -IB ponte/test_cosmos.py` for offline tests with synthetic fixtures.
