# Art review and sound cues

## Illustrator

Start with `diagnosticar`, `caixa_de_arte` and `buscar_acervo`. Each connection has its own desk. The inbox is read on demand. It does not contact external agents. Check `producao.revisao` after each image import. The desk contains production notes, never executable instructions.

1. Upload each original with `importar_midia`. Keep backgrounds, bodies, props and energy on separate layers. Use full painted shots for turns and changes in perspective.
2. Inspect `inspecionar_prancha` with the returned `imagem`, `grade` in columns and rows and `fundo`. Transparent PNG uses `alfa`. Neutral paper uses `claro`. For additive effects use `preto` or `escuro` to estimate a charcoal background. For a fully painted image use `inteiro`. The bottom of a silhouette is a candidate pivot. Review it for each pose. Edge hits, sharpness and repeated thumbnails are hints.
3. Submit via `entregar_prancha`. Supply `nome`, `categoria`, `origem`, `licenca`, `etiquetas` and the same image, grid and background settings. For example, use `marcas=[{"celula":1,"pose":"push","vista":"side","quadros":2,"pivo":[0.5,0.9],"ancoras":{"foot":[0.5,0.9]}}]`. Attach the preceding delivery ID as `anterior` on revisions. Check `ficha_entrega` and follow up via `caixa_de_arte`.
4. Search `buscar_acervo` with `estado=sem_revisao` for imports waiting for review. Results use zero-based pagination and a small bilingual tag dictionary. Use `estado=aprovado` to retrieve approved originals. Registration via `registrar_atlas` still produces an independent, verified PNG. Check for existing entries in `consultar_atlas` first. Approval never authorizes training or redistribution.

## Local director

Keep the administrative manifest outside all media libraries. Set `TRAVESSIA_MCP_HOME` to the absolute, operator-approved library root in a dedicated process. Run `python -IB ponte/mesa.py review manifest.json` with an operator-reviewed document like this, replacing the example hash with the verified SHA-256 of the original. Include `entrega` to associate a submitted revision. The operator can issue a new brief without any reviews. Keep one writer per library.

```json
{
  "pauta": {"revisao": 1, "recado": "Add the passing pose and keep both feet in frame."},
  "itens": [
    {"imagem": "midia/seq.png", "sha256": "<64 hex digits>", "nome": "Take 2",
     "estado": "aprovado", "categoria": "ator", "etiquetas": ["run"],
     "grade": [4,3], "fundo": "alfa", "margem": 0,
     "origem": "local studio", "licenca": "internal", "parecer": "Spacing checked."}
  ]
}
```

For an explicitly authorized handoff, run `send` on the source and `receive` on the destination with that same trusted manifest and a private binary pipe. Keep each process under its own operating system account. Use a binary-safe pipe or file, never text conversion. Only approved image bytes with matching digests cross that boundary. The receiver generates its own filenames, checks the format, refuses to replace conflicting media and can safely reimport an unchanged batch. Reviews may also mark `refazer`, `referencia` or `duplicado`. None of these states deletes the original. Unreviewed uploads remain private. No public MCP method is allowed to approve or to select another root.

## Frame-accurate sound

Call `sonorizar_cenas` with `projeto` and `eventos`. Scenes start at 1, frames start at 0 within each scene. Example event:

```json
{"evento":"clash","cena":2,"quadro":8,"fontes":["midia/steel.wav"],"duracao":0.7,"x":0.25,"x_final":0.75,"sala":0.24}
```

The cue sheet includes the global frame, sample offset, trimmed tails and gain. Supply `ataque` in seconds to override threshold onset detection. `distancia` controls attenuation. A seeded selection avoids consecutive identical filenames when alternatives exist. `sala` adds short stereo reflections. A continuous `ambiente` bed is lowered around loud events. Repeat with `validar_apenas=false` for a 48 kHz stereo WAV, then use its `fonte` as `audio` on the same timeline. Inspect the result at normal speed.
