# Vídeo condicionado no Crossing

## Directed anime with specialized weights

Use the same Linux sd-cli as below with Wan MoE, forward LoRA, CLIP vision and mmap support. Install only the desired model under `$CROSSING_MODEL_ROOT`. Verify the SHA-256 of each download before making its directory readable by the worker. Keep the original model terms and licenses with your installation. The MCP checks path, readability and file size. It never downloads weights. No GPU service or remote upload is required.

| Relative path | Source | SHA-256 |
| --- | --- | --- |
| `animegen-cpu/I2V_high_noise_Q4_K_M.gguf` | [NullpoLab/AnimeGen-I2V-GGUF](https://huggingface.co/NullpoLab/AnimeGen-I2V-GGUF/blob/fa6e65aa71021f96cba36eda1979114b7495e562/I2V_high_noise_Q4_K_M.gguf) | `75faa2aee1b2a9a6d0dfd6b84524b7c0eaa0aaacee08706f98f358118f254c20` |
| `animegen-cpu/I2V_low_noise_Q4_K_M.gguf` | [NullpoLab/AnimeGen-I2V-GGUF](https://huggingface.co/NullpoLab/AnimeGen-I2V-GGUF/blob/fa6e65aa71021f96cba36eda1979114b7495e562/I2V_low_noise_Q4_K_M.gguf) | `02c32e0ff47463344c7bfe0b4bda371405a25e41d112f1732ae58267b707bd69` |
| `animegen-cpu/high_noise_model.safetensors` | [lightx2v/Wan2.2-Lightning](https://huggingface.co/lightx2v/Wan2.2-Lightning/blob/18bccf8884ec0a078eed79785eb4ef13ea16ce1e/Wan2.2-I2V-A14B-4steps-lora-rank64-Seko-V1/high_noise_model.safetensors) | `d176c808d6fc461999b68e321efcb7501b20b8c3797523ed0df14f7d1deff11e` |
| `animegen-cpu/low_noise_model.safetensors` | [lightx2v/Wan2.2-Lightning](https://huggingface.co/lightx2v/Wan2.2-Lightning/blob/18bccf8884ec0a078eed79785eb4ef13ea16ce1e/Wan2.2-I2V-A14B-4steps-lora-rank64-Seko-V1/low_noise_model.safetensors) | `024f21de095bc8fad9809ded3e9e49a2e170dcf27075da8145ba7d60d8aab7f9` |
| `anisora-cpu/AniSora-v3-Q4_K_M.gguf` | [woctordho/AniSora-v3-GGUF](https://huggingface.co/woctordho/AniSora-v3-GGUF/blob/c17882c2520e46a5acb26d8e9ef0075ba66806d8/AniSora-v3-Q4_K_M.gguf) | `83d47d29a5527163b6989a130e1609c160568bbcd61f7d2729584fbe05ba31ea` |
| `wan-shared/umt5-xxl-encoder-Q4_K_M.gguf` | Wan text encoder | `17cf97a5bbbc60a646d6105b832b6f657ce904a8a1ad970e4b59df0c67584a40` |
| `wan-shared/Wan2_1_VAE_fp32.safetensors` | Wan decoder | `fd1531e31cdd20af005a9fb66e69afe4ea481a6db9b07cd889ece2e1ca2e67b9` |
| `wan-shared/clip_vision_h.safetensors` | AniSora only | `64a7ef761bfccbadbaa3da77366aac4185a6c58fa5de5f589b42a65bcc21f161` |

[AnimeGen I2V](https://huggingface.co/aidealab/AnimeGen-I2V) uses two experts and a matching high/low Lightning pair over four steps. [AniSora v3](https://github.com/bilibili/Index-anisora/tree/main/anisoraV3) uses eight steps and CLIP vision. Legacy shared files in `scail-2-cpu/weights` are also recognized. The combined installation takes about 38.1 decimal GB including shared weights. Measure actual latency, memory use and visual quality on your system.

Call `motores_autonomos` to check availability. Try `produzir_autonomo` with one uploaded composition, or with two supported names in a library duel. Use `validar_apenas` first.

```json
{"motor":"animegen","prompt":"Side view, the runner plants the left foot and pivots.","fotos":["midia/runner.png"],"segundos":1,"reutilizar":false,"validar_apenas":true}
```

```json
{"motor":"anisora","prompt":"Lia vs Vento na floresta, chute e esquiva","segundos":1,"semente":821,"reutilizar":false,"validar_apenas":true}
```

The explicit engine must be available. An automatic anime request with one photo selects AnimeGen first and then AniSora. For a library duel, `anime-neural` follows that order and also supports legacy FastWan installations. Inspect `plano.gerador` for duels or `plano.motor` for single images. An inference error stops the shot. Both specialized paths use only the opening frame of a shot. They do not replace actors in a source video or condition on a second keyframe. Check the result for unwanted character or background changes.

For physical action shots, the director checks each visible actor region in the opening composition. It reports the 85th percentile of the area that changes by more than 22 intensity levels in at least one color channel relative to the first decoded frame. Less than 8% triggers a review flag. The check catches some static poses surrounded by moving effects. Camera motion, occlusion and lighting changes can mislead it. It cannot certify identity, anatomy or correct choreography.

## FastWan and directed anime

Use `motores_autonomos` to check file presence, then test a short shot with `produzir_autonomo`. These experimental Linux CPU modes run sd-cli locally. A successful preflight checks prerequisites only. Download and verify the following files as operator, outside the repository. Use a read-only installation for service accounts.

| Location | Source |
| --- | --- |
| `$CROSSING_MODEL_ROOT/fastwan-cpu/FastWan2.2-TI2V-5B-Q6_K.gguf` | [FastWan 2.2 TI2V 5B conversion](https://huggingface.co/PatiPix/FastWan2.2-TI2V-5B-GGUF/tree/8dd948e84ba5342cf3bf1cc0fcb3ce654100a611) |
| `$CROSSING_MODEL_ROOT/fastwan-cpu/wan2.2_vae.safetensors` | [Wan 2.2 VAE](https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/tree/5df3a4a3ed0628002308022198249dbbbd045d09/split_files/vae) |
| `$CROSSING_MODEL_ROOT/scail-2-cpu/weights/umt5-xxl-encoder-Q4_K_M.gguf` | Same 3,655,145,312-byte encoder as the CPU VACE path |
| `modelos/ilustracao/sd-cli` and libraries | [stable-diffusion.cpp with FastWan support](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/models/wan.md) |

The model root defaults to `/opt/crossing-modelos`. The FastWan GGUF and VAE SHA-256 digests are `219b7707993aab360e4b187e2a652a67831bab396f4c6e053a0dfaf40cce172f` and `e40321bd36b9709991dae2530eb4ac303dd168276980d3e9bc4b6e2b75fed156`. Use the specified distilled checkpoint with its three-step LCM schedule. The ordinary Wan VACE backend uses a different schedule and decoder.

For a single shot, omit `fotos` for text-only generation or pass one existing image in the current library.

```json
{"motor":"fastwan","prompt":"A runner in a green jacket sprints to the right, fixed side view.","fotos":["midia/runner.png"],"segundos":1,"qualidade":"previa","reutilizar":false,"validar_apenas":true}
```

For the director, supply names and a setting from your own collection. Select `anime-neural` explicitly or start an automatic prompt with `Anime neural:`. Ordinary anime requests retain the existing 2D workflow.

```json
{"motor":"anime-neural","prompt":"Lia vs Vento na floresta, chute e esquiva","segundos":1,"semente":821,"qualidade":"producao","reutilizar":false,"validar_apenas":true}
```

Inspect the planned shots, set `validar_apenas` to false, then poll `tarefa`. The director selects one starting picture in the first 30% of each shot by checking visible silhouettes. It omits saved shot corrections and generates motion with the selected model. Physical contact, facial identity, and sound timing require review. The reported source rate is 16 fps. The MCP retimes the result to 24 fps and scales it to the delivery size. Each uncached shot incurs a separate inference. A missing model fails explicitly. Results are drafts. No training or automatic promotion is performed.

[English](#controlled-video-in-crossing)

O adaptador usa o ComfyUI que o operador já instalou no mesmo computador do processo Crossing. Em cada máquina, configure a GPU, instale os nós e pesos compatíveis e inicie o ComfyUI restrito a `127.0.0.1`. Se a porta for diferente de 8188, defina `TRAVESSIA_COMFY_PORT` entre 1024 e 65535 no ambiente do processo. Use uma instância do Crossing por computador e consulte o diagnóstico em cada uma. Uma solicitação nunca escolhe outro host.

`neural.diagnostico()` lê [as rotas do servidor ComfyUI](https://docs.comfy.org/development/comfyui-server/comms_routes). Em `gpus`, confira o dispositivo ativo e a memória livre. Em `fluxos`, veja `id`, `entradas` obrigatórias, `controles` disponíveis, dimensões, cadência, nós, pesos exigidos e itens ausentes. Em `loras`, confira os aliases autorizados para o fluxo. O diagnóstico compara o inventário de `/object_info` com as receitas. Uma indicação positiva ainda depende da compatibilidade dos pesos, da memória livre durante a geração e do funcionamento dos nós no computador.

## Animar uma foto

Chame `recomendar_fluxo` com a referência já importada. A consulta lê as dimensões e a orientação EXIF localmente. Ela verifica as entradas, os controles compatíveis, os pesos instalados e a VRAM de cada dispositivo ativo. Não soma memória entre placas. A GPU indicada é uma candidata. No ComfyUI existente, a escolha efetiva pertence ao próprio servidor.

Para experimentar movimento de menor intensidade, consulte `recomendar_fluxo(referencia="midia/paisagem.png", movimento=0.25)`. Se a recomendação for `svd-xt`, use estes parâmetros com `estilizar_video`

```json
{"fluxo":"svd-xt","referencia":"midia/paisagem.png","movimento":0.25,"semente":42}
```

O controle de 0 a 1 alimenta `motion_bucket_id` no [condicionamento de vídeo do ComfyUI](https://github.com/Comfy-Org/ComfyUI/blob/master/comfy_extras/nodes_video_model.py). A faixa usada é de 1 a 253, com 127 como padrão. O parâmetro influencia o movimento aprendido. Zero ainda permite movimento. Fixe a semente e compare tomadas. Para descrever a ação em texto, use a foto e `texto` sem `movimento`. A receita `wan-foto-5b` usa o [Wan 2.2 TI2V](https://docs.comfy.org/tutorials/video/wan/wan2_2). Nenhuma das duas receitas fixa uma trajetória exata.

`recomendado` contém o ID escolhido ou `null` quando faltar um recurso ou a combinação de controles não existir. `recomendacoes` detalha as opções que usam todas as entradas. Consulte `ausentes` e `avisos` antes da geração. `disponivel` indica que o motor já responde e `preparavel` indica uma ativação opcional permitida no próprio computador. Os dois fluxos de foto usam as dimensões da tabela em paisagem, invertem os eixos em retrato e escolhem uma saída quadrada para proporções próximas de 1. O enquadramento usa margens para preservar a referência. A qualidade em formatos diferentes dos usados pelo modelo pode variar.

## Receitas incluídas

| ID | Entradas | Saída | Uso |
| --- | --- | --- | --- |
| `svd-xt` | `referencia` imagem | 1024 × 576 ou 768 × 768, 25 quadros a 6 fps | Movimento por intensidade. Sem texto. |
| `wan-foto-5b` | `referencia` imagem e texto opcional | 832 × 480 ou 640 × 640, 49 quadros a 24 fps | Dirigir a ação pela descrição. |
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

## Ativação local opcional

ComfyUI existente é a opção padrão. Para o serviço privado em Linux x86-64 com Python 3.12, o operador pode indicar uma pasta absoluta de modelos via `CROSSING_MODELOS_COMFY`, fora da biblioteca e sem links. Em POSIX, use arquivos e diretórios do usuário do serviço ou root, sem escrita pelo grupo ou terceiros. O adaptador usa os arquivos diretamente, confere o SHA-256 antes do uso e não substitui arquivos inesperados. São aceitos os nomes a seguir nas subpastas indicadas.

* `checkpoints/svd_xt.safetensors`, publicado pela [Stability AI](https://huggingface.co/stabilityai/stable-video-diffusion-img2vid-xt/blob/main/svd_xt.safetensors).
* `diffusion_models/wan2.2_ti2v_5B_fp16.safetensors`, `vae/wan2.2_vae.safetensors` e `text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors`. As revisões e hashes do pacote Wan são fixados em [acelerador.py](acelerador.py).

| `CROSSING_ATIVAR_LOCAL` | Comportamento ao solicitar um desses dois fluxos sem ComfyUI compatível |
| --- | --- |
| Ausente | Ativação privada desabilitada. |
| `1` | Requer ambiente privado já instalado e pesos presentes. Não baixa pacotes nem pesos. |
| `pacotes` | Autoriza obter o [ComfyUI oficial](https://github.com/Comfy-Org/ComfyUI/releases/tag/v0.50.0), [PyTorch 2.11](https://pytorch.org/get-started/previous-versions/) e dependências ausentes. Os pesos continuam obrigatoriamente locais. |

Os modos acima valem para `estilizar_video`. As funções `preparar_video_ia` e `gerar_clipe_ia` mantêm o comportamento próprio de obter os componentes Wan ausentes. O serviço privado usa somente a interface local, sem nós personalizados nem LoRAs externas, e encerra ao fim da tarefa. O diagnóstico considera RAM, espaço livre e compatibilidade estimada do driver. A preparação testa multiplicação de matrizes FP16 na GPU. Arquiteturas recentes que passam pela triagem ainda podem falhar nessa verificação. Para sistemas diferentes ou várias placas AMD, configure o ComfyUI separadamente e consulte `recursos_acao`.

## Aprovação de grafos e LoRAs

A triagem compara a VRAM total do dispositivo com um piso configurável por fluxo. Adotamos 8.192 MiB para SVD-XT, Wan Foto 5B, VACE 1,3B, CameraCtrl e ControlNet, 10.240 MiB para ToonCrafter e 20.480 MiB para Wan-Animate. São estimativas locais para evitar tentativas em GPUs pequenas. Memória disponível, precisão, transferência para RAM e extensões podem mudar o resultado. Em `pisos_vram_mib`, o administrador pode substituir o piso de qualquer ID. Zero desativa a comparação daquele fluxo no ComfyUI existente. A ativação privada mantém os requisitos próprios.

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
4. Verifique `avisos` e faça um teste curto. Um catálogo recusado desativa todos os extras. Os nove IDs internos são reservados. O adaptador jamais substitui o fluxo solicitado.

`modelo` pode ser `svd-xt`, `wan-foto`, `vace`, `wan-animate`, `tooncrafter`, `cameractrl`, `controlnet-pose` ou `controlnet-profundidade`. Cada entrada aponta para um `LoadImage` ou `LoadVideo`. Os controles de texto, negativo, semente, movimento e LoRA são opcionais. `movimento` aponta para o nó `SVD_img2vid_Conditioning`. `alvo_lora` indica o nó cuja entrada `model` receberá o `LoraLoaderModelOnly`. `vram_mib` é um piso local opcional de memória total. A saída de um grafo aprovado deve coincidir com os valores declarados. A lista de classes aceitas está em `PERMITIDOS` e os grafos se limitam a 128 nós e 241 quadros, até 15 segundos.

Extensões e pesos são componentes de confiança do operador. Revise a origem dos checkpoints e bloqueie a saída para a internet no processo do ComfyUI se precisar garantir isolamento, pois extensões podem ter dependências externas. Em instâncias compartilhadas o cancelamento remove somente a tarefa pendente. Uma inferência já iniciada pode continuar. Os temporários da ponte são removidos, mas uploads e resultados nativos permanecem sob a política de retenção do ComfyUI.

## Controlled video in Crossing

Run an already configured ComfyUI instance on `127.0.0.1` on each Crossing host. Set `TRAVESSIA_COMFY_PORT` only when using a different port from 8188. Query `neural.diagnostico()` on each host. It reports active accelerators, free and total VRAM, approved LoRAs and the exact nodes and model filenames required by each workflow. Availability checks inventory only. Test an actual generation on the target GPU before relying on a workflow.

Pass the JSON example above as `op` to `neural.executar(op, progress, cancel)`. The API uses the same Portuguese keys in both languages. Use library assets only. `texto` is the prompt, `negativo` the negative prompt, `semente` an unsigned 63-bit seed. Optional `lora` selects an operator-approved alias. `forca_lora` sets its model strength from 0 to 2.

* For a single photo, try `recomendar_fluxo(referencia="midia/photo.png", movimento=0.25)`. Use the recommended ID with `estilizar_video`. `svd-xt` maps motion strength from 0–1 to the model’s motion bucket from 1–253. It produces 25 frames at 6 fps. For a text-directed shot, provide `texto` instead of `movimento`. `wan-foto-5b` produces 49 frames at 24 fps. Both use EXIF-aware landscape, portrait or square framing. Motion conditioning cannot guarantee a precise trajectory. A null recommendation indicates missing resources or incompatible inputs.
* `wan-vace-1_3b` uses VACE 1.3B with a reference still (`referencia`) and a prepared control clip (`guia`). `wan-animate-14b` takes a still and a pose video (`pose`) in motion mode. Both produce 49 frames at 16 fps, 832 × 480.
* `tooncrafter-512` interpolates two stills (`referencia` and `final`). `cameractrl-zoom` and `cameractrl-pan` use text with fixed camera trajectories. `controlnet-pose` and `controlnet-profundidade` use a prepared skeleton or depth clip under `pose` or `profundidade`. The latter two work frame by frame and can flicker. These five workflows produce 16 frames at 8 fps, 512 × 320.

Control videos are letterboxed, resampled, stripped of audio and trimmed or padded with their last frame. No automatic pose or depth extraction is performed. Video inputs and results are limited to 512 MiB each. `fonte` identifies the checked MP4 under `gerados/`. Missing resources cause an error. No automatic model substitution is performed.

Private startup for the two direct photo workflows is disabled by default. On Linux x86-64 with Python 3.12, set `CROSSING_MODELOS_COMFY` to a protected absolute directory outside the media library. Use the official names and subfolders under “Ativação local opcional” above. `CROSSING_ATIVAR_LOCAL=1` only starts a previously installed private environment. `CROSSING_ATIVAR_LOCAL=pacotes` also permits downloading ComfyUI, PyTorch and dependencies. Both require local model weights and verify their SHA-256 digests. The separate legacy tools `preparar_video_ia` and `gerar_clipe_ia` may download missing Wan weights. Screening uses individual GPU memory, never pooled capacity. Test the actual GPU and a short clip before production.

Default total VRAM screening thresholds are 8,192 MiB for SVD-XT, Wan Foto 5B, VACE, CameraCtrl and ControlNet, 10,240 MiB for ToonCrafter and 20,480 MiB for Wan-Animate. These estimates are adjustable per workflow through `pisos_vram_mib`. Zero disables only the memory check for an existing ComfyUI instance. Actual memory needs depend on the installed software, available memory, precision and CPU offloading.

Use the component links above for the relevant model families. For custom workflows, an administrator must save an API-format graph as `<id>.json` in a protected, non-linked directory outside the project and media library. Follow the `catalogo.json` example above. Replace the sample node IDs with the actual graph IDs and enter the lowercase SHA-256 digest of the graph. Point `CROSSING_FLUXOS` at that directory and pin the SHA-256 digest of the catalog itself in `CROSSING_CATALOGO_SHA256`. Restart the service. Use `"fluxos": {}` and existing workflow IDs in the alias list for LoRAs only. Restrict write access to the operator and service account. On POSIX, files must belong to root or the effective service user without group or world write access.

Only the local classes in `PERMITIDOS` are accepted. Bind each media key to one `LoadImage` or `LoadVideo` and use a single `SaveVideo` output. `alvo_lora` identifies the receiving model input. Set `vram_mib` for an optional minimum total VRAM. Keep model weights and extension dependencies local and trusted. Block outbound traffic for strict offline operation. Cancelling deletes only the selected queued job. Running inference may finish. ComfyUI retains its own input and output files.
