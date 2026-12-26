# Instalação e manutenção

Use Windows x64 ou Linux x86-64. A referência é Python 3.12 x64 com venv e pip. O instalador aceita 3.11 e 3.13 se houver pacotes binários compatíveis. O motor opcional de difusão tem requisitos mais restritos. No Linux, instale o pacote de venv da distribuição e prefira ter libgomp1 disponível para o roteirista integrado.

Extraia a versão em uma pasta gravável. Abra o terminal nessa pasta. O comando cria `.venv` no projeto, instala as dependências Python por pacotes binários e confere os módulos. A instalação usa a internet e depende da disponibilidade dos distribuidores. Não execute com permissões administrativas.

| Perfil | O que acrescenta |
| --- | --- |
| `basico` | Motor de edição, animação, API e MCP. Sem pesos extras. |
| `voz` | Vozes brasileiras Helena, Cadu e Faber |
| `legendas` | Whisper base para transcrição |
| `visuais` | CLIP, profundidade, recorte e reconstrução de fundo |
| `roteiro` | Roteirista integrado Qwen2.5 1.5B para texto |
| `direcao` | Qwen3 4B para uma opção maior de texto |
| `visao` | Qwen3-VL 2B e projetor visual |
| `criador` | Voz, legendas e roteirista leve |
| `estilo` | Mosaic de 6,7 MB para estilização neural em CPU |
| `completo` | Todos os perfis acima. Wan é preparado à parte |

### Linux

```sh
sh instalar.sh --perfil criador --planejar
sh instalar.sh --perfil criador
sh instalar.sh --perfil criador --verificar
.venv/bin/python -I -B instalacao/executar.py central
```

### PowerShell no Windows

```powershell
& ".\Install Crossing.cmd" --perfil criador --planejar
& ".\Install Crossing.cmd" --perfil criador
& ".\Install Crossing.cmd" --perfil criador --verificar
& ".\.venv\Scripts\python.exe" -I -B instalacao/executar.py central
```

Abra o endereço indicado pela Central. Os atalhos adicionais `Open Crossing.cmd`, `Open Crossing API.cmd` e `Join Crossing.cmd` são para um **servidor remoto** já configurado com o alias SSH `travessia-host` e o código em `~/travessia`. Para uso na própria máquina escolha `central`, `api-terminal` ou `mcp` no lugar do último argumento do comando Python.

`--planejar` lista as origens, tamanho e SHA-256 dos arquivos extras. `--verificar` e `--offline` conferem uma instalação já feita sem baixar nada. `--reparar` permite repor arquivos gerenciados divergentes, após conferir se você deseja substituir esses arquivos. As dependências Python são conferidas por `pip check` e importação. Um download de modelo ou motor que não coincide com o manifesto é rejeitado.

Você pode instalar perfis em sequência. Para dirigir as cenas com uma IA externa, instale somente os recursos técnicos necessários. Com `audio_narracao` e `legendas_prontas`, as etapas de síntese e transcrição são dispensadas. Para desativar a síntese local do MCP e do Studio, defina `TRAVESSIA_VOZ=cliente` no ambiente de cada processo antes de iniciá-lo. Envie gravações ou use os recursos de fala da IA conectada. Para impedir consultas a modelos de linguagem do servidor, defina `TRAVESSIA_DIRECAO=cliente` no ambiente do MCP antes de iniciá-lo. Para usar modelos maiores já servidos por Ollama ou outro servidor compatível em loopback, consulte o [guia de conexão](../ponte/API.md). Use o identificador completo de `modelos_ia` em `modelo` e escolha `roteirista="servidor"`. O cliente pode também simplesmente produzir o texto e enviá-lo em `roteiro`.

Se houver erro de memória, use `diagnosticar` e `avaliar_trabalho` e revise o perfil. Para atualizar, mantenha os diretórios de mídia separados, faça backup, extraia a nova versão e valide uma prévia antes de migrar. `TRAVESSIA_MCP_HOME` seleciona a biblioteca, `TRAVESSIA_HOME` o projeto Studio, `TRAVESSIA_MODELS` os modelos técnicos e `TRAVESSIA_DIRETOR` os modelos de linguagem. O instalador grava apenas na árvore da versão que está sendo instalada.
