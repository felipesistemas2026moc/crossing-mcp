# Private remote MCP on your own Linux server

For a client on the same computer, follow the [local setup](../README.en.md#connect-your-ai). Local stdio needs no DNS, web server or public ports. Use this optional service when your AI client runs elsewhere. The distribution contains no hosted account, credentials or shared rendering capacity.

## What runs where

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
sudo install -o root -g crossing-muse -m 0640 remoto/servico.py remoto/autorizacao.py remoto/consentimento.py remoto/pagina.py remoto/espacos.py /opt/crossing-muse/remoto/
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
