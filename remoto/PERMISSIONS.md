# Operator tool permissions

Set these optional environment variables on the server process. The same policy applies to all its clients. It narrows the tools available to each client while preserving authentication, workspace isolation and workshop grants.

| Variable | Unset | Empty | Configured |
| --- | --- | --- | --- |
| `CROSSING_TOOLS_ALLOW` | Existing registry | No tools | Only the named tools |
| `CROSSING_TOOLS_DENY` | No extra restrictions | No extra restrictions | Always exclude the named tools |

Use exact, case-sensitive tool names separated by commas. Spaces around names are optional. Unknown names, empty entries inside a list and wildcards stop startup. Choose names registered on the selected transport. Denials win over allowances.

For a local stdio process, run this from the repository root.

```sh
CROSSING_TOOLS_ALLOW=perfil_crossing,diagnosticar,recomendar_fluxo sh ponte/iniciar.sh mcp
```

For the [private Linux service](README.md), a systemd override for a render client could contain the following settings.

```ini
[Service]
Environment="CROSSING_TOOLS_ALLOW=perfil_crossing,produzir_roteiro,tarefa,cancelar,ler_material"
```

Restart after changing the environment and refresh the client catalog. `perfil_crossing` changes discovery only. Even the full profile cannot override these limits. Direct MCP calls and REST tool requests enforce the restrictions. Excluding `ler_material` also closes the two remote MP4 download routes.

The policy covers tool entry points. An allowed tool can still perform its internal operations, including file access, rendering or task creation. Separate artifact routes, the local HTTP file downloads and already-running jobs remain outside this filter. Use distinct service instances and OS permissions for separate trust boundaries.

Run `.venv/bin/python -IB ponte/test_permissoes_mcp.py` and `.venv/bin/python -IB remoto/test_permissoes_remoto.py` to check stdio and in-process HTTP with temporary workspaces.
