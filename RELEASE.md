# Crossing MCP 0.3.0-beta.35

## Changes in beta.35

- Six CPU effects for binary stars, kilonovae, expanding ejecta, coronal loops, polar jets and accretion disks. The director recognizes Portuguese and English cues.
- An offline cutter and a small motion classifier learn timing from reviewed clips. Validation holds out each source family. Individual effects can abstain from automatic use.
- Explicit requests work with compatible stills even without a trained bank. Archive footage and observational requests retain their original motion. No training media or fitted weights ship with the package.

## Changes in beta.34

- The offline Cosmos trainer accepts `--max-centros` for both cross-validation and the final fit. The default remains 3,072. Larger libraries can opt in to 5,120 visual centers.
- Sampling reserves at least one center per represented topic. The training report includes the requested limit and the number actually retained.
- Existing indexes remain readable. Rebuild to use the new sampling policy. No private images, labels or model weights ship with this release.

## Changes in beta.33

- Cosmos v5 adds alternate visual descriptions, a two-scale similarity classifier and a closest-example comparison for each topic.
- The director scores 23 visual contrasts for framing and action. It can distinguish a rocket on a pad from one in flight, or a planet's full disk from surface terrain.
- The offline builder supports an independent image-only accuracy requirement. Previous v2 through v4 indexes remain readable. Rebuild to enable contrast scoring.
- See [Cosmos](exemplos/COSMOS.md) for private validation. Classifier weights and media remain local.

## Changes in beta.32

- Cosmos trains a source classifier from original titles and descriptive terms. It combines that evidence with visual scores, keeps a separate image prediction and falls back to pixels when descriptions are missing.
- Optional local SigLIP 2 features complement CLIP on CPU. The index builder reports pixel, source and combined results separately across five folds and 66 topics.
- Visual conflicts go to review. No suggestion changes an approval or a source topic.
- See [Cosmos](exemplos/COSMOS.md) to validate a private v4 index. The server can still read v2 and v3. No private assets or model weights are distributed.

## Changes in beta.31

- Cosmos combines full-frame and center views with science descriptions, balanced classification and similarity to local examples. Training and validation run offline on CPU.
- The index builder checks independent example counts across 66 supported visual topics. Private learning references stay outside the render library.
- Use `catalogo_cosmos` to check training coverage. Request `revisar_visual=true` to inspect uncertain suggestions and disagreements. A prediction cannot approve a source.
- Existing v2 archives remain readable. See [Cosmos](exemplos/COSMOS.md) to build and validate a v3 index. Private weights and examples are excluded.

## Changes in beta.30

- Expand the trainable Portuguese and English astronomy classifier and keep track of the subject across atmospheric descriptions and comparisons.
- Add optional local search indexes, visual ranking, mission and event checks, media filters and pagination. Original media and private model weights stay outside the release.
- Add opt-in discovery for studies, images and video in the current workspace. Review decisions remain separate. See [Cosmos](exemplos/COSMOS.md).

## Changes in beta.29

- Add first-person atmospheric flight through seeded cloud volumes on CPU for seven planets and Titan.
- Time captions with local Whisper, the script or a reviewed SRT. Export and revise subtitles with `legendas_cosmos`. Large per-shot titles work independently.
- Add the remote `cosmos` discovery profile and report the private workshop base version alongside the running service. Existing editor authorization is required for code changes.
- [Examples and limits](exemplos/COSMOS.md#documentary-flight-titles-and-subtitles)

## Changes in beta.28

- Animate catalog stills and user images with 25 CPU effects, a locked camera option and a preview check before rendering. Select `observacional` to preserve documentary imagery.
- Add atmospheric advection, cloud shadows, differential ring motion and decelerating ejecta for textured planets. The offline renderer produces artistic approximations.
- Inspect `movimento` on individual shots and use `movimento_interno="obrigatorio"` to reject camera-only stills. See [Cosmos](exemplos/COSMOS.md) for examples and limits.

## Changes in beta.27

- Extend bilingual astronomy training with planetary terrain, atmospheric bands, aurora descriptions and everyday counterexamples. Resolve stellar nurseries before falling back to generic stars.
- To update the optional classifier, train a new candidate in staging and validate it before replacing the previous checkpoint. Existing catalogs remain compatible.

## Changes in beta.26

- Train a small optional Portuguese and English intent classifier for astronomy descriptions. The director keeps explicit names and reports inferred subjects in preflight.
- Index stills offline with local contrast or an optional CLIP encoder. Camera tracks follow the image composition and aspect ratio. Change the seed to vary closely matched shots.
- Search high resolution candidates with an operator flag. Human review, automated screening and pending candidates have separate states. Observational mode requires reviewed sources.
- The [Cosmos guide](exemplos/COSMOS.md) covers setup and limitations. Media, user selections and trained weights stay on the operator's machine.

## Changes in beta.25

- Turn short science scripts into MP4s or PNGs with `produzir_cosmos`. Plan first, inspect the source and shot type, then queue a CPU render. Existing 2D and ComfyUI production paths remain available.
- Search reviewed local media with `catalogo_cosmos`. Import optional planet maps, exoplanet parameters and a few NASA image candidates as an operator. The release carries no media archive or weights.
- The quick discovery profile includes the new producer. Use the full profile for catalog search and `recomendar_fluxo`.
- This beta uses keyword rules and illustrative physics. It requires local assets for orbital planets and archive shots. [Setup and limitations](exemplos/COSMOS.md)

## Changes in beta.24

- Direct a solo or two-actor 2D movement with `animar_coreografia`. Save a score, swap the cast, adjust limb lengths and render the same choreography again.
- Render a continuous sequence from hand and foot targets, cubic timing, camera cuts, contact checks, wrist effects and ground dust. Supply a single transparent PNG per actor or explicitly choose the built-in vector cast.
- Import COCO18 tracks. For a single subject in a fixed composition, `capturar_movimento` accepts an optional normalized region for DWPose. It retries missing joints on nearby crops when the torso agrees.
- The two examples use 95 and 44 authored poses. Custom scores and captured poses do not require generative video weights. This beta assumes a side view. Check feet, occlusion and identity before export.

[2D motion guide](exemplos/MOTION_2D.md)

## Changes in beta.23

### Shot direction and repeatable review

- A brief can now progress through different beats. Use `|` for a cut and `→` for a continuation. Explicit camera direction and native Wan 5B orientation are shared by preflight and rendering.
- Detect oscillation and repeated exposures after assembly. Interpolate supported low-rate ComfyUI clips per shot. Review any fallback, seam or framing warnings.
- Reuse verified segments in the private cache. Regenerate a shot and its continuations. Compare two versions on a contact sheet. Independent procedural scenes can run concurrently.
- The remote installation now includes its missing modules. Optional process-wide tool limits, per-job resource estimates, ComfyUI progress events and a Linux amd64 CPU container are available.

Run `python -IB exemplos/benchmark.py --case cpu --repeat` to check a cold render, a warm render and a single-shot redo. Tests use synthetic fixtures for GPU workflows. The native GPU validation and artistic assessment remain separate steps.

[Shot guide](exemplos/SHOT_GUIDE.md) · [CPU container](instalacao/DOCKER.md) · [Tool permissions](remoto/PERMISSIONS.md)

## Changes in beta.22

### Direct and test a film over MCP

- Send timed shots through `produzir_roteiro`. Inspect the chosen workflows, input controls, native sizes and delivery clock before committing a render. Pin the validated plan to detect changes.
- Route simple text or image requests to a ready ComfyUI installation. Use Wan text-to-video, attach pose or depth controls to supported workflows, or request a continuation from the previous shot.
- Set native resolution as the operator, connect a trusted GPU through an optional SSH launcher and inspect frame-level stretch warnings. The short tool list includes workflow discovery and shot planning.
- Run a reproducible four-second CPU or GPU benchmark with a temporary media library. The CPU path was exercised on Linux. ComfyUI tests use simulated HTTP responses with real video encoding and decoding. Physical GPU performance and visual fidelity need independent testing.

[Try the benchmark and read the integration guide](https://github.com/felipesistemas2026moc/crossing-mcp/blob/v0.3.0-beta.23/exemplos/SHOT_GUIDE.md). Please share sanitized results in [Discussions](https://github.com/felipesistemas2026moc/crossing-mcp/discussions).

## Changes in beta.21

- Add two optional anime image-to-video backends, AnimeGen I2V and AniSora v3, with local CPU execution. Use a single reference image or let the director compose the opening of each shot.
- Report the generator for each cut, separate caches by model and stop if a queued request loses its selected backend. These are experimental drafts. Check faces, action and timing before release.
- Flag low change within individual actor silhouettes in directed action shots, even when other parts of the frame are moving. Flagged takes are excluded from new cache writes.
- See [neural setup](ponte/NEURAL.md) for model locations, checksums and preflight examples. Weights and private libraries are excluded.

## Changes in beta.20

- Stabilize two-actor SCAIL masks during brief segmentation failures. The tracker uses forward and backward optical flow, checks color agreement and requires current evidence for both actors. Ambiguous contact and missing actors still stop the shot.
- Keep both ends of the source action when adapting a continuous shot to the SCAIL CPU frame count. The shot report includes the guide and model frame counts. This corrects timing and mask preparation. Character identity still requires visual review.

## Changes in beta.19

- Add an optional local FastWan 2.2 5B video backend for a prompt or a single reference image.
- Flag sustained loss of outlines and detail in a moving neural shot. This heuristic can miss character changes. Review each candidate before publishing.
- Let the anime director choose an initial composition per cut and synthesize motion with FastWan. The experimental path bypasses reviewed sequence playback. It reports the actual reference frame, generation seed, native cadence, cache reuse and review flags.
- Use the [neural setup guide](ponte/NEURAL.md#fastwan-and-directed-anime) to install the external weights and run a short draft. The default 2D path remains available.

## Changes in beta.18

- Honor direct Portuguese and English technique assignments in the duel planner. Report conflicting owners instead of borrowing the other actor's effect.
- Add offline alignment for reviewed animation cels and checks for loss of line detail, local changes in scale and backward jumps after rejected interpolations.
- Preserve the effect name on replay. Keep private drawings, training samples and videos in the local library. [Operator guide](ponte/DOMAIN.md#reviewing-motion-between-drawings).

## Changes in beta.17

- Rebuild reviewed animation sequences from private drawings and intermediate sheets. The director checks the script, cast order, setting, framing, duration and choreography before reuse.
- Fit a camera path for each take while preserving impact framing and sound timing. Track original drawings, accepted interpolations, held poses and rejected candidates separately.
- [Operator guide](ponte/DOMAIN.md#reviewed-animation-sequences). No private media or weights are included.

## Changes in beta.16

- Compare direct renders, manual edits and independent replays. Reuse compatible private sheets, cel timing and fitted camera paths. Keep intermediate drawings and human review separate.

- Support an actor-bound domain expansion in solo shots and duels, including eye, gesture, light wave, reaction, depth trails and a final field.
- Train a small timing model locally from reviewed frame ranges. Inspect lighting and temporal variation on held-out windows before installing a study.
- Use private art and a matching approved study. Missing assets stop planning. [Setup](ponte/DOMAIN.md).

## Changes in beta.15

- Keep solo lateral sprints framed while the camera follows the actor. Retain vertical motion, cel timing and lead room. This does not infer a complete cycle from one drawing.
- Run the MCP and connection approval directly on Linux. Windows is optional. The local Windows client retries transient file contention when saving progress.
- Test both runners with native temporary paths and exercise the isolated Git fixture on both systems.

## Changes since beta.1

- Use `produzir_autonomo` for prompt-driven production and `tarefa` for progress. Review camera, palette and movement warnings before approving the export.
- Build multi-shot timelines with individual coverage, holds, reaction shots, anchored energy, hand inserts, water contact and a countershot. A directed water sequence needs a compatible cast, environment and reviewed gestures.
- Reuse completed takes and test timing, interpolation and continuity with local fixtures. A reviewed drawing can be held across multiple output frames.
- Isolate libraries by connection. The public source contains no private cast, media, weights, service credentials or preconfigured access to a renderer.

Read the [animation guide](ponte/PRODUCAO_ANIME.md#automatic-direction) and [worker requirements](ponte/NEURAL_ELENCO.md) before rendering.

## Other capabilities

[Art review and sound](ponte/CURADORIA.md) · [2D rigs and contacts](ponte/ARTICULACAO.md) · [Inbetween tests](ponte/ENTREMEIOS.md) · [Orbital descent](ponte/PLANETA.md)

[Install on Windows or Linux](https://github.com/felipesistemas2026moc/crossing-mcp#install) · [Português](https://github.com/felipesistemas2026moc/crossing-mcp/blob/main/README.pt-BR.md)

- Submit private art revisions, inspect cell boundaries, review approved originals and hand off selected drawings using a local operator account.
- Animate linked limbs, place effects on moving anchors and validate contact positions per frame. Align stereo sound events to shot frames.
- Compare private inbetween models on the same unseen samples and train on authorized continuous sheets with protected cuts.
- Fly through procedural clouds to a volcanic surface and control the trajectory with camera keys.
- [Animate painted shots and transparent action sheets](GUIDE.en.md#animate-a-sheet-of-cels) with private search, optional AnimeVideo-v3 enlargement, split screens, contact shadows, six timed effects and continuous audio.
- [Train a private inbetween model](GUIDE.en.md#train-and-use-a-private-inbetween-model) on authorized clips. Interpolate video or adjacent drawings, protect cuts and inspect errors on held-out frames. ToonCrafter requires a separate configured node.
- Study movement in an authorized clip, inspect tracked body, face and hand landmarks and reuse a qualified body performance with a different cast. Each connection has a private library.
- Direct [layered shots and space effects](GUIDE.en.md#directed-animation-and-motion-studies) with a capability check, geometric inbetweens, timed effects and explicit camera paths. Try the seven-second supernova with a fixed camera.
- Import transparent PNG fighters or 3×3 action sheets and check each actor with [the cast workflow](GUIDE.en.md#eclipse). A missing cast stops new duels. Clients requesting the built-in demonstration must pass `usar_padrao=true`.
- Check media signatures across scenes, align layered sound effects with five contacts, and protect actor pixels during neural redraw.

- Draw [editable 2D shots](GUIDE.en.md#draw-a-shot-in-2d) with `animar_tracos`. The planner now prioritizes drawing for anime fights and keeps explicit 3D requests on the 3D path.
- Render a [ten-second action study](ponte/PERFORMANCE.md#ten-second-action-study) with `sequencia="emboscada"`. Pass its `filmagem` object to `filmar_3d` to try a hand seal, a kunai stance, evasion, a block, a counter and recovery. The new `smear` control works on any take and resets at cuts.
- Combine 3D performances and reuse character profiles across shots. The action library now covers 20 actions and eight responses. Schedule seven kinds of effects with a separate energy budget for each actor.
- Choose automatic camera coverage, orbit the set or cut from an impact to the reaction. The forest responds to wind and contact. Enable stereo ambience and action cues with `som_ambiente=true`.
- Export an editable Blender forest with a directed camera. Split redraw jobs at shot boundaries across operator-approved ComfyUI workers. Optional RIFE interpolation requires a compatible ONNX export. Tests used simulated inference for these two integrations.
- [Plan each stage](https://github.com/felipesistemas2026moc/crossing-mcp/blob/main/GUIDE.en.md#production-checks) with CPU, intensive CPU, distributed CPU and configured ComfyUI profiles. A completed 3D or redraw pilot can estimate the duration of a longer run.
- [Direct a 3D fight](https://github.com/felipesistemas2026moc/crossing-mcp/blob/main/ponte/PERFORMANCE.md) with revised foot planting, guards, landings and motion smoothing. Check the timing, framing, clothing and visibility of each performer.
- Inspect a draft before export, pin a reviewed preview and get structured failure or retry details. Three fixed regression scenes exercise choreography, dialogue with timed captions, and transitions.
- [Verify a redraw checkpoint](https://github.com/felipesistemas2026moc/crossing-mcp/blob/main/ponte/REDRAW.md) before resuming. The worker checks video samples, handles per-request limits and reports memory on compatible ComfyUI nodes.
- Set an optional loudness target for the final mix. Crossing measures the encoded audio and reports when peak limits constrain the gain.

The native characters are stylized. Joint and contact constraints are approximate. Visual checks use sampled frames and declared actor attributes. Review facial likeness and artistic intent yourself. ComfyUI tests used a simulated backend. The CPU Mosaic filter applies one fixed style.

Keep your media and environment settings when upgrading. Restart your MCP client to refresh its tool list. The code runs on your own hardware. The release contains no model weights or rendered sample videos.

Original code under GPL-3.0-or-later. Third-party components retain their own terms.
