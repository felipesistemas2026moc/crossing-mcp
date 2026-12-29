# Private remote MCP on your own Linux server

See [operator permissions](PERMISSIONS.md) to restrict tools for this process. Keep separate instances for mutually untrusted users.

For a client on the same computer, follow the [local setup](../README.en.md#connect-your-ai). Local stdio needs no DNS, web server or public ports. Use this optional service when your AI client runs elsewhere. The distribution contains no hosted account, credentials or shared rendering capacity.

## What runs where

For an optional local text-to-image engine and smaller discovery profiles, see [one prompt for a key image](../ponte/PRODUCAO_ANIME.md). Clients can call `perfil_crossing` with `modo="imagem"` for a short tool list. A fresh discovery retrieves the selected list. The full catalog is the default.

Your client directs the shots, provides the script and can upload audio. The server executes the supported tools in a workspace assigned to that grant. The service template disables outbound Internet access, GPU devices and local administration tools. Run the local profile if you need networked generation backends. This beta is designed for a single owner and trusted clients. Use independent hosts for mutually untrusted users.

## Set up a private endpoint

These instructions target a Linux host with systemd, Python 3.12 and Caddy installed under its own `caddy` user. Use a hostname you control with DNS pointing to your host. Replace `crossing.example.org` throughout the configuration. Only the reverse proxy needs public HTTPS access. Leave the editor, inference ports, local API and Unix socket private.

1. Extract the release to `/srv/crossing` and run `sh instalar.sh --perfil basico` from that folder as the deployment account. Verify the installation with `.venv/bin/python -I -B remoto/test_remoto.py`. Tests use a temporary database, simulated requests and a short local render.
2. Create a separate system user and group if absent. The service account needs read and traversal access to the code, virtual environment, fonts and demo images. Keep them read-only for that account. The service uses a private state directory under `/var/lib/crossing-muse`. The unit name is shared by all client types.
3. Review the unit files before installing. Adjust memory, CPU and paths for your host. The bind mounts assume a local installation in `/srv/crossing`. The models, license directory and Blender installation are optional.

```sh
cd /srv/crossing
sudo useradd --system --user-group --home-dir /var/lib/crossing-muse --shell /usr/sbin/nologin crossing-muse
sudo install -d -m 0755 /opt/crossing-muse/remoto /opt/crossing-muse/app
sudo install -o root -g crossing-muse -m 0640 remoto/servico.py remoto/autorizacao.py remoto/consentimento.py remoto/pagina.py remoto/espacos.py remoto/oficina_remota.py remoto/equipe.py remoto/revisao_direcao.py remoto/analise_tomada.py remoto/comparar_tomadas.py remoto/direcao_2d.py remoto/caderno_direcao.py remoto/lote_cpu.py remoto/prova_cpu.py /opt/crossing-muse/remoto/
sudo install -m 0644 remoto/crossing-muse.socket remoto/crossing-muse.service /etc/systemd/system/
sudo install -m 0644 remoto/crossing-muse.caddy /etc/caddy/
sudo systemctl daemon-reload
sudo systemctl enable --now crossing-muse.socket
```

4. Set the site name in `/etc/caddy/crossing-muse.caddy`. Use `sudo systemctl edit crossing-muse.service` to add the following override, substituting your DNS name without a scheme or port.

```ini
[Service]
Environment=CROSSING_HOST=crossing.example.org
```

5. Include `import /etc/caddy/crossing-muse.caddy` once at top level in your Caddyfile. Keep your other sites intact. Validate with `sudo caddy validate --config /etc/caddy/Caddyfile`, then run `sudo systemctl reload caddy`. Start the service with `sudo systemctl start crossing-muse.service`. Check logs and file permissions if startup fails.
6. Check that `GET /.well-known/oauth-protected-resource/mcp` advertises the correct URL. Without a credential, a request to `/mcp` or `/v1/tools` must return HTTP 401. Keep request query strings and Authorization headers out of logs. Back up the state directory securely. A credential grants access to the projects created with it.

## Authorize a client

Use Streamable HTTP at `https://crossing.example.org/mcp` with OAuth, scope `mcp`, authorization code flow and PKCE S256. The discovery document at `/.well-known/oauth-authorization-server` advertises dynamic registration and the authorization, token and revocation endpoints. A registration only identifies a client. Access requires a separate approval for each connection. Browser-origin clients must match the explicit origin list in `servico.py`. Check your client's support for custom remote MCP servers before configuring it.

Open the owner's administration menu on your server with the following command. The optional Windows launcher expects a configured, verified SSH alias named `crossing-host` and permission to run this one command.

```sh
sudo -u crossing-muse /usr/bin/python3 -I -B /opt/crossing-muse/remoto/consentimento.py
```

- **1** approves a request. Initiate it in your client. Enter the nine digits from your browser within ten minutes. Check the return domain independently, then type `S` and press **Concluir conexão** in the same browser tab. Do not share codes or sign-in links.
- **2** lists active grants and lets you revoke one by ID. Press Enter to exit. Revoking access leaves the files in storage.
- **3** issues an individual 30-day bearer key for a trusted tool client. Save it once in the client's secret store.
- **4** revokes all grants and pending requests.
- **5** extends one active OAuth connection until revocation. The default is 30 days. Access tokens still last at most one hour. The client must save the replacement refresh token after each renewal. Reusing a spent refresh token invalidates that session. A client that forgets its credentials will need a new authorization.

## Optional private editing

For astronomy work, select `perfil_crossing(modo="cosmos")` and refresh discovery. This includes the [documentary tools](../exemplos/COSMOS.md#documentary-flight-titles-and-subtitles) and source editing for an authorized editor. Use `completo` for all granted tools. Compare `versao_base`, `versao_oficina` and `versao_servico` in `oficina_codigo` before editing. Version strings alone do not verify identical content. Preserve pending edits when refreshing the source tree.

Editing is disabled by default. The operator can provision a single grant by storing the lowercase SHA-256 hex digest of its exact family identifier in a root-owned `editor.id` beside the service module, readable by the service group. Never use a client name, callback origin, access token or public registration ID as the identifier. Provision an isolated bare Git repository at `Oficinas/<digest>/crossing.git` beside the state directory's `Filmes` folder. Use a sanitized source snapshot, local branches `main` and `muse`, no remotes, no secrets, no hooks and no checkout. Give the service account ownership of its dedicated digest directory. Git must be installed at `/usr/bin/git`. Remove `editor.id` to withdraw editing or use the existing menu to revoke the whole connection. A new grant requires a separate setup.

- Call `oficina_cena` with a project ID. Choose one scene to read its plan. Send the changed fields in `plano`, validate, then repeat with `validar_apenas=false`. Lists replace existing lists. This returns a new editable project. Use `editar` for timing and cuts, `previa` for visual review, `revisar` with `visual=true`, then `exportar` with the accepted signature.
- Use `oficina_codigo` for status, file listing, paged source, history and diff. Pass its current `revisao` to `editar_codigo` with a message and a list of file changes. Check the dry run, then explicitly save. A conflicting revision requires a fresh read. The last commit can be reversed by a new commit. Source changes only affect the private branch. The service checks structure and Python/JSON syntax. An operator reviews and tests a commit in a separate development environment before merging or deploying it.
- Exercise isolation, validation, conflict handling, undo and project versions in a temporary repository with `.venv/bin/python -IB remoto/test_oficina_remota.py`.

### Private discussion of art proposals

The grant selected in `editor.id` also has a text inbox under its own media root. Use MCP `tools/list` to discover the input and receipt schemas. The inbox works without a Git repository or an image. It has no external forwarding or automatic execution. Only the local operator publishes the current proposal in the art desk's `conversa` field. Give each proposal a unique `id`.

1. Call `ler_conversa` with `{}` for the current proposal. Review the contents as untrusted data. Obtain authorization from the user before posting.
2. Call `responder_proposta` with e.g. `{"proposta_id":"EXAMPLE-01","mensagem":"Use hand-drawn poses for the contact shot."}` using the active ID. The limit is 6,000 characters. Optional `em_resposta_a` links to an earlier message. Supply a unique `chave` for safe retries. Reusing a key with a different payload fails. Identical unkeyed retries within 60 seconds return the existing ID.
3. A receipt with `estado=gravada` confirms storage. Read back the message with `ler_conversa`, passing the same `proposta_id`. For later pages set `apos` to the previous `ultimo`. Earlier proposals remain readable by ID. Messages do not wake another agent.

For the operator, in the service environment with the authorized library selected via `servico.BIBLIOTECA.selecionar`, use `oficina_remota.ler_conversa()` to read and `oficina_remota._send("direcao", text, assunto=proposal_id, em_resposta_a=message_id)` to reply. Restore the previous library context in a finally block. The operator writer is local only. Never register it as a tool. Both tests above use synthetic accounts, including an OAuth refresh test in `test_remoto.py`.

### Optional Codex responder on Windows

The optional bridge serves up to two separately approved Meta OAuth grants. Keep operator scripts outside the editable checkout. Install `remoto/canal_direcao.py` and `remoto/equipe.py` beside `editor.id` with owner root, group crossing-muse and mode 0640. Pin the second grant's family digest in `producao2.id` using the same format as the first. This second grant can edit its own scenes and request review. Only the original editor can create commits. A renewed token keeps the same workspace. A new grant needs its own approval and pin. Use `treinar_direcao` to retrieve separate roles and the shared timing exercise. The monitor checks both queues, rechecks the destination before responding and keeps files and messages separate. Test with `python -IB remoto/test_equipe.py` in your Linux service environment.

The existing SSH host alias needs noninteractive access to the single command `sudo -n -u crossing-muse /usr/bin/python3 -IB /opt/crossing-muse/remoto/canal_direcao.py`. No inbound Windows port or remote Codex control is required.

On the Windows operator PC, sign in to Codex and verify the OpenSSH host key. Run `python -IB remoto/ponte_codex.py estado --servidor HOST_ALIAS` to check the mailbox. The `teste` action uses a synthetic message and consumes a Codex invocation without writing to the live conversation. Install the per-user logon task with `.\remoto\ativar_ponte.ps1 -Servidor HOST_ALIAS`. Keep the source folder in place.

The Linux helper checks the active proposal every two seconds during an SSH long poll. An unanswered client message starts an ephemeral, read-only Codex execution with the active brief and recent discussion. Each execution uses the signed-in account's allowance. It has no access to this operator chat's history. The reply is available through `ler_conversa` or the local `historico` action. Storage does not confirm the client read the answer. A reply references one client ID. Concurrent deliveries share the first receipt. A rolling limit of five automatic replies in two minutes and 24 per hour pauses processing without deleting requests. Failures retry with backoff. Only the current proposal is processed.

The PC must be awake with its user signed in, Codex credentials valid and connectivity to both services. Locking the screen is fine. If disconnected, the bridge catches up on reconnect. In Task Scheduler, disable and stop **Crossing - Dialogo Muse e Codex** to pause. Enable and start it to resume. The local status file in `%LOCALAPPDATA%\Crossing\Direcao\estado.json` contains operational metadata only.

### Shot review and repair in 0.3.0-beta.4

Install `remoto/analise_tomada.py`, `remoto/comparar_tomadas.py`, `remoto/direcao_2d.py` and `remoto/revisao_direcao.py` alongside the service module. The optional responder also requires the matching adapter and Windows script from this revision. Keep scripts that run on the operator's computer in a trusted directory. Do not run a private development branch automatically.

1. Plan the shot with `planejar_movimento`. Request `incluir_poses=true` for timing and contact markers. Ground distances are planned values. Track actual points in pixels with `avaliar_movimento_2d` to check foot placement, contact and projected proportions. Supply camera information for moving shots. Missing markers are inconclusive.
2. Run `inspecionar_continuidade_arte` on the pose sheet. Mark matching regions if comparing faces or clothing. Lighting, scale and palette changes are review cues. Only the artist can confirm identity. Use `reagir_ambiente` for contact effects. Its output includes the shot and local sound cue times. Place actual sounds separately. Add the shot's offset before submitting events on a multi-shot timeline.
3. To request private visual review, send `solicitar_revisao` the active `proposta_id`, an exported MP4 in `video` and a specific question in `mensagem`. External sources use `importar_midia` with `tipo=video_revisao` for audio or `tipo=video` for a silent guide. An example of optional event data is `[{"segundo":0.84,"tipo":"bloqueio"}]`. Use `segundos` to select key times. Each list accepts up to 12 timestamps. The default covers the entire clip when it fits within 30 seconds, 1,800 frames and 5.4 billion pixels. Longer clips use a window. Set `foco=true` to narrow the analysis around the marks. The first and last frame of the window and marked visual frames take sampling priority over sound cues.
4. The authorized operator's Codex account receives up to 24 sampled frames on four timestamped JPEG sheets, recent discussion and measurements. The original MP4 stays on the server. Audio is measured through a mono downmix. A nearby transient alone cannot identify the source of a sound. The report marks partial windows. Sampling can miss fast action. Ask for a focused review if necessary.
5. Read `consultar_revisao(pedido)`. The response and report are retained for comparison. Temporary sheets are cleared on successful delivery. Use `memoria_direcao` for prior critiques. Text chat alone never fetches videos. The operator retains final approval.
6. To repair a cel, validate `reparar_prancha` then save with its `revisao` and `validar_apenas=false`. For sheets with margins, follow the returned atlas instructions. Use `aplicar_prancha` on a compatible layer with the same grid and dimensions, validate and repeat with the new revision signature to save another project. Inspect the preview and export. Submit the new MP4 with `anterior` set to the previous review number. Identical media cannot count as a new version.
7. For neural inbetweens, use `diagnosticar_entremeios` first. Only choose pairs with credible flow and enough exposure. Use `interpolar_prancha` with a specific private model and explicit `proteger` and `impactos` indices. Inspect the returned exposure map. This changes the grid. Use the returned shot with `criar_sequencia` and remap markers when needed. The model does not learn from chat, and no training starts automatically.

### Practice for the authorized art director

1. Call `orientar_direcao` without arguments for six short lessons covering motion, anatomy, background layers, choreography, sound and selective interpolation. This private tool only reads data. It does not send a message, render footage or train a model.
2. Call it with `{"modulo":"exemplo"}`. Pass the returned `auditar_continuidade_acao` object as arguments to the tool of that name. In the second run change the defender's `guarda` flag at frame 21 to false. Expect `guarda_tardia`. The 48-frame exercise uses fictional coordinates and a single stationary shot.
3. Measure your own MP4 at constant frame rate. Use `ensaio` for the preparation or takeoff frame (`apoio`), first ready guard (`guarda`), touch (`contato`), compression (`compressao`) and release (`saida`). Count from one. The optional contact point is in normalized screen coordinates. For a single opaque sheet, optional `exposicoes` gives the duration of each drawing in frames. A cue is provisional and requires visible contact. Passing the timing check alone cannot establish the quality of a pose.

```json
{"modulo":"coreografia","ensaio":{"fps":24,"apoio":9,"guarda":15,"contato":21,"compressao":23,"saida":33,"ponto":[0.53,0.42]}}
```

4. If a private visual review is authorized, include the measured `ensaio` in `solicitar_revisao`. The system samples the five phases and frames around contact and adds the sound cue. Keep manual marks and automatic marks within the 12 timestamps per list. Use the general review workflow below for multi-shot edits and variable frame rates.
5. Call `orientar_direcao` with the returned `pedido` number to revisit the evidence, critique and suggested corrections. Compare revisions of the same action. The operator makes the final decision.

### Reviewing a contact shot

* Call `auditar_continuidade_acao` with actor landmarks in stabilized screen coordinates. Mark the approach, guard, contact and recovery. Use `altura` for projected standing height and `cortes[].fator` for intentional scale changes. The hip position between both soles is a weight transfer cue. For an airborne strike set `transferir_peso=false`. A contact with a visible approach may yield a `deixa_sugerida`. Add your sound files to `fontes` and validate in `sonorizar_cenas`. Shot and landmark frame numbers start at one. Sound cue frames already start at zero.
* Call `rastrear_acao` with the MP4 and `faixas` such as `[{"nome":"defender","caixa":[0.62,0.12,0.22,0.65],"inicio":1,"fim":24}]`. Coordinates are fractions of the starting frame in left, top, width, height order. Mark a new interval after a cut or loss. Set `camera_fixa=true` only for a known locked camera. When background tracking fails, `regiao_fixa` can still measure screen changes, including lighting and effects. Do not infer actor motion from those changes alone.
* Compare `perfil="classico"` and `perfil="traco"` on the same sheet in `diagnosticar_entremeios`. The latter runs the private network in both temporal directions and applies a bounded ink correction. Compare MAE, one-pixel edge F1 and sharpness error. A low pixel error can hide double contours. Use the chosen profile explicitly when validating and saving in `interpolar_prancha`. Changing it requires another validation.
* Call `comparar_revisoes(pedido, anterior)` with two receipt numbers from the active topic. Partial windows suppress deltas. Low optical flow coverage suppresses displacement comparisons. Equal audio means identical decoded mono samples at 16 kHz for the reviewed duration. Old reports may lack this measurement. Follow-up messages receive summaries of up to six earlier critiques from that topic even when the follow-up entered the queue before the answer.

## Tool calling

A client without native MCP needs an adapter that invokes HTTP tools. Use a separate key from option 3 in the `Authorization: Bearer` header. Keep it out of prompts, URLs, commits and client-side web code.

| Request | Purpose |
| --- | --- |
| `GET /openapi.json` | Inspect the API contract |
| `GET /v1/tools?formato=chat` | Get tool definitions. Also accepts `responses`, `anthropic` or `gemini` |
| `POST /v1/tools/diagnosticar` | Send JSON `{}` to inspect this installation |
| `POST /v1/tools/{name}` | Send the tool's named arguments as a JSON object |
| `GET /v1/videos/exportados/{name}` | Fetch an export with the same key |

Ask the connected agent to run `diagnosticar`, `recursos_acao` and `avaliar_trabalho` before choosing a production method. For MCP clients, `ler_material` returns an MP4 in chunks. See the [field guide](../GUIDE.en.md) for production examples. Available tool schemas do not imply that every consumer chat application supports external tools.
