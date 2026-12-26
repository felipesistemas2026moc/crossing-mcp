# Vídeo condicionado no Crossing

[English](#controlled-video-in-crossing)

O adaptador usa o ComfyUI que o operador já instalou no mesmo computador do processo Crossing. Em cada máquina, configure a GPU, instale os nós e pesos compatíveis e inicie o ComfyUI restrito a `127.0.0.1`. Se a porta for diferente de 8188, defina `TRAVESSIA_COMFY_PORT` entre 1024 e 65535 no ambiente do processo. Use uma instância do Crossing por computador e consulte o diagnóstico em cada uma. Uma solicitação nunca escolhe outro host.

`neural.diagnostico()` lê [as rotas do servidor ComfyUI](https://docs.comfy.org/development/comfyui-server/comms_routes). Em `gpus`, confira o dispositivo ativo e a memória livre. Em `fluxos`, veja `id`, `entradas` obrigatórias, `controles` disponíveis, dimensões, cadência, nós, pesos exigidos e itens ausentes. Em `loras`, confira os aliases autorizados para o fluxo. O diagnóstico compara o inventário de `/object_info` com as receitas. Uma indicação positiva ainda depende da compatibilidade dos pesos, da memória livre durante a geração e do funcionamento dos nós no computador.

## Receitas incluídas

| ID | Entradas | Saída | Uso |
| --- | --- | --- | --- |
| `wan-vace-1_3b` | `referencia` imagem, `guia` vídeo | 832 × 480, 49 quadros a 16 fps | VACE 1,3B. Transferir aparência com um vídeo de controle, por exemplo contornos ou profundidade. |
| `wan-animate-14b` | `referencia` imagem, `pose` vídeo | 832 × 480, 49 quadros a 16 fps | Animar o personagem seguindo poses previamente estimadas em vídeo. |
| `tooncrafter-512` | `referencia` e `final` imagens | 512 × 320, 16 quadros a 8 fps | Interpolar dois desenhos. Sem prompt negativo e sem LoRA dinâmica. |
| `cameractrl-zoom` e `cameractrl-pan` | Texto | 512 × 320, 16 quadros a 8 fps | Aproximação ou panorâmica para a direita com AnimateDiff. |
| `controlnet-pose` | `pose` vídeo | 512 × 320, 16 quadros a 8 fps | Condicionamento por esqueleto OpenPose. |
| `controlnet-profundidade` | `profundidade` vídeo | 512 × 320, 16 quadros a 8 fps | Condicionamento por mapas de profundidade. |

Traga os mapas de controle prontos. Os dois fluxos ControlNet geram um lote de imagens por quadro e podem apresentar cintilação. Wan Animate usa poses no modo de movimento e não extrai expressões faciais da gravação. Vídeos de controle perdem o áudio, recebem margens para preservar a proporção, são reamostrados e cortados a partir do início ou completados repetindo o último quadro. Selecione o trecho certo antes do envio.

Exemplo de parâmetros de `neural.executar(op, progress, cancel)` para recursos já importados na biblioteca

```json
{
  "fluxo": "wan-vace-1_3b",
  "texto": "Uma exploradora atravessa um desfiladeiro de gelo",
  "negativo": "letras, deformações",
  "referencia": "midia/exploradora.png",
  "guia": "midia/contornos.mp4",
  "semente": 412
}
```

Use texto de até 3.000 caracteres, negativo de até 1.600 e semente inteira de 0 a 2⁶³−1. Para uma LoRA autorizada, acrescente `"lora": "aquarela", "forca_lora": 0.7`. A força aceita valores de 0 a 2 e atua no modelo de difusão. O resultado inclui `fonte` em `gerados/`, modelo, fluxo, LoRA, duração, dimensões, quadros e fps. Apenas a saída MP4 associada à tarefa é aceita. O adaptador decodifica os quadros e confere tamanho, duração e contagem antes de publicar. O limite é 512 MiB para cada controle de vídeo e para o resultado, 36 megapixels para imagens de entrada e duas horas de espera pelo processamento.

## Instalação dos componentes

Os nomes exatos dos pesos estão em `requisitos` no diagnóstico de cada fluxo.

* Wan usa as pastas locais `diffusion_models`, `text_encoders` e `vae`. Animate também usa `clip_vision`. Os grafos nativos nesta versão adaptam [VACE](https://docs.comfy.org/tutorials/video/wan/vace) e [Wan Animate](https://docs.comfy.org/tutorials/video/wan/wan2-2-animate). Confira o [fluxo oficial VACE](https://github.com/Comfy-Org/workflow_templates/blob/main/templates/video_wan_vace_outpainting.json) e as entradas de [WanVaceToVideo, WanAnimateToVideo e TrimVideoLatent](https://github.com/Comfy-Org/ComfyUI/blob/master/comfy_extras/nodes_wan.py).
* ToonCrafter usa [ComfyUI-ToonCrafter](https://github.com/AIGODLIKE/ComfyUI-ToonCrafter) com `ToonCrafterNode`. A pasta de checkpoints da extensão deve listar `tooncrafter_512_interp_v1/model.ckpt`. Prepare também as dependências locais do codificador de texto e imagem.
* CameraCtrl usa [AnimateDiff-Evolved Gen2](https://github.com/Kosinkadink/ComfyUI-AnimateDiff-Evolved), o módulo de movimento `v3_sd15_mm.ckpt` e `CameraCtrl_pruned.safetensors` no inventário de modelos de movimento. Os dois fluxos de câmera e os de ControlNet usam [SD 1.5](https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5/blob/main/v1-5-pruned-emaonly.safetensors) em `checkpoints`. Instale os [pesos ControlNet correspondentes](https://huggingface.co/comfyanonymous/ControlNet-v1-1_fp16_safetensors/tree/main) em `controlnet`.

## Aprovação de grafos e LoRAs

A triagem compara a VRAM total do dispositivo com um piso configurável por fluxo. Adotamos 8.192 MiB para VACE 1,3B, CameraCtrl e ControlNet, 10.240 MiB para ToonCrafter e 20.480 MiB para Wan-Animate. São estimativas locais para evitar tentativas em GPUs pequenas. Memória disponível, precisão, transferência para RAM e extensões podem mudar o resultado. Em `pisos_vram_mib`, o administrador pode substituir o piso de qualquer ID. Zero desativa apenas a comparação de memória, mantendo a exigência de um acelerador.

O administrador escolhe os arquivos localmente. Crie uma pasta absoluta fora da instalação e da biblioteca, sem links ou redirecionamentos. No Linux, o proprietário deve ser o usuário do processo ou root e não pode haver escrita por grupo ou terceiros. No Windows, restrinja as permissões NTFS ao administrador e ao serviço. Proteja também a configuração de ambiente do processo.

1. No ComfyUI, salve o grafo no formato API, um objeto com IDs de nós, `class_type` e `inputs`. Use um `SaveVideo`, sem prévias desconectadas e sem carregadores por caminho externo. Salve, por exemplo, `vale.json`. Os IDs do exemplo abaixo correspondem a `_wan(False)` em [neural.py](neural.py), que já é uma receita executável. Para uma exportação própria, substitua os IDs pelos do arquivo.
2. Calcule o SHA-256 dos bytes do arquivo usando `sha256sum vale.json` ou `(Get-FileHash -Algorithm SHA256 -LiteralPath vale.json).Hash.ToLowerInvariant()`. Escreva `catalogo.json` com o hash em minúsculas.

```json
{
  "fluxos": {
    "vale": {
      "sha256": "substitua_pelo_sha256_de_vale_json",
      "modelo": "vace",
      "entradas": {"referencia": "7", "guia": "8"},
      "texto": "4",
      "negativo": "5",
      "semente": "11",
      "alvo_lora": "6",
      "saida": "91",
      "largura": 832,
      "altura": 480,
      "fps": 16,
      "quadros": 49,
      "vram_mib": 0
    }
  },
  "pisos_vram_mib": {"wan-vace-1_3b": 8192},
  "loras": {
    "aquarela": {
      "peso": "aquarela.safetensors",
      "fluxos": ["vale", "wan-vace-1_3b"]
    }
  }
}
```

3. Defina `CROSSING_FLUXOS` como a pasta e `CROSSING_CATALOGO_SHA256` como o SHA-256 de `catalogo.json`. Reinicie o processo com esse ambiente. Refaça os hashes após cada alteração aprovada. Para habilitar apenas LoRAs, use `"fluxos": {}` no nível superior e mantenha apenas IDs de receitas existentes dentro do alias.
4. Verifique `avisos` e faça um teste curto. Um catálogo recusado desativa todos os extras. Os sete IDs internos são reservados. O adaptador jamais substitui o fluxo solicitado.

`modelo` pode ser `vace`, `wan-animate`, `tooncrafter`, `cameractrl`, `controlnet-pose` ou `controlnet-profundidade`. Cada entrada aponta para um `LoadImage` ou `LoadVideo`. Os controles de texto, negativo, semente e LoRA são opcionais. `alvo_lora` indica o nó cuja entrada `model` receberá o `LoraLoaderModelOnly`. `vram_mib` é um piso local opcional de memória total. A saída de um grafo aprovado deve coincidir com os valores declarados. A lista de classes aceitas está em `PERMITIDOS` e os grafos se limitam a 128 nós e 241 quadros, até 15 segundos.

O adaptador não instala pacotes, baixa modelos nem inicia o ComfyUI. Extensões e pesos são componentes de confiança do operador. Revise a origem dos checkpoints e bloqueie a saída para a internet no processo do ComfyUI se precisar garantir isolamento, pois extensões podem ter dependências externas. O cancelamento remove somente a tarefa pendente. Uma inferência já iniciada pode continuar. Os temporários da ponte são removidos, mas uploads e resultados nativos permanecem sob a política de retenção do ComfyUI.

## Controlled video in Crossing

Run an already configured ComfyUI instance on `127.0.0.1` on each Crossing host. Set `TRAVESSIA_COMFY_PORT` only when using a different port from 8188. Query `neural.diagnostico()` on each host. It reports active accelerators, free and total VRAM, approved LoRAs and the exact nodes and model filenames required by each workflow. Availability checks inventory only. Test an actual generation on the target GPU before relying on a workflow.

Pass the JSON example above as `op` to `neural.executar(op, progress, cancel)`. The API uses the same Portuguese keys in both languages. Use library assets only. `texto` is the prompt, `negativo` the negative prompt, `semente` an unsigned 63-bit seed. Optional `lora` selects an operator-approved alias. `forca_lora` sets its model strength from 0 to 2.

* `wan-vace-1_3b` uses VACE 1.3B with a reference still (`referencia`) and a prepared control clip (`guia`). `wan-animate-14b` takes a still and a pose video (`pose`) in motion mode. Both produce 49 frames at 16 fps, 832 × 480.
* `tooncrafter-512` interpolates two stills (`referencia` and `final`). `cameractrl-zoom` and `cameractrl-pan` use text with fixed camera trajectories. `controlnet-pose` and `controlnet-profundidade` use a prepared skeleton or depth clip under `pose` or `profundidade`. The latter two work frame by frame and can flicker. These five workflows produce 16 frames at 8 fps, 512 × 320.

Control videos are letterboxed, resampled, stripped of audio and trimmed or padded with their last frame. No automatic pose or depth extraction is performed. Video inputs and results are limited to 512 MiB each. `fonte` identifies the checked MP4 under `gerados/`. Missing resources cause an error. No automatic model substitution, installation or startup is performed.

Default total VRAM screening thresholds are 8,192 MiB for VACE, CameraCtrl and ControlNet, 10,240 MiB for ToonCrafter and 20,480 MiB for Wan-Animate. These estimates are adjustable per workflow through `pisos_vram_mib`. Zero disables only the memory check. Actual memory needs depend on the installed software, available memory, precision and CPU offloading.

Use the component links above for the relevant model families. For custom workflows, an administrator must save an API-format graph as `<id>.json` in a protected, non-linked directory outside the project and media library. Follow the `catalogo.json` example above. Replace the sample node IDs with the actual graph IDs and enter the lowercase SHA-256 digest of the graph. Point `CROSSING_FLUXOS` at that directory and pin the SHA-256 digest of the catalog itself in `CROSSING_CATALOGO_SHA256`. Restart the service. Use `"fluxos": {}` and existing workflow IDs in the alias list for LoRAs only. Restrict write access to the operator and service account. On POSIX, files must belong to root or the effective service user without group or world write access.

Only the local classes in `PERMITIDOS` are accepted. Bind each media key to one `LoadImage` or `LoadVideo` and use a single `SaveVideo` output. `alvo_lora` identifies the receiving model input. Set `vram_mib` for an optional minimum total VRAM. Keep model weights and extension dependencies local and trusted. Block outbound traffic for strict offline operation. Cancelling deletes only the selected queued job. Running inference may finish. ComfyUI retains its own input and output files.
