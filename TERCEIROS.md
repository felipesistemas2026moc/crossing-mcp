# Componentes externos e créditos

Consulte [LICENSE](LICENSE) para os termos do Crossing. As bibliotecas, os executáveis, as fontes e os modelos externos têm termos próprios. A seleção instalada depende do perfil e da plataforma. As referências abaixo identificam a origem dos componentes usados pelo projeto e pelos exemplos.

## Demonstrações da beta

Os onze [vídeos de exemplo](exemplos/README.md) usam imagens produzidas pelo Crossing. Seis deles têm roteiros originais, vozes sintéticas em português brasileiro e legendas. A paisagem e a cena de ação usam efeitos sem narração. Eclipse inclui o panorama original criado com o gerador de imagens da OpenAI e música instrumental original gerada no Sound. ORLA é uma bebida fictícia. A IA conectada gerou a locução em português brasileiro com uma voz original no Sound da OpenAI. Os passos, golpes, estilhaços, vento, água e som da lata também vieram do Sound. O Crossing combinou os sons com as imagens. Os vídeos são demonstrações. A referência privada de voz, os arquivos de continuação e as gravações isoladas não integram a distribuição. A licença GPL do código não altera os termos dos recursos externos. As representações do espaço são ilustrações.

O perfil de movimento baixa separadamente os pesos ONNX do [DWPose](https://github.com/IDEA-Research/DWPose) e do detector [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX) disponíveis no [repositório de modelos](https://huggingface.co/yzd-v/DWPose/tree/1a7144101628d69ee7a3768d1ee3a094070dc388). A [lista de arquivos](instalacao/pose.json) fixa a revisão, o tamanho e o SHA-256. Blender, ComfyUI, extensões, LoRAs e pesos de difusão são instalações externas. Verifique os termos dos modelos e dos materiais usados em cada produção.

| Vídeo | Voz |
| --- | --- |
| [Os anéis de Saturno](exemplos/aneis.mp4) | Voz externa |
| [Lume e a primeira estrela](exemplos/lume.mp4) | Voz externa |
| [ORLA](exemplos/orla.mp4) | Voz externa |
| [Antes do sol](exemplos/mata.mp4) | Voz externa |
| [Mude o ponto de vista](exemplos/vertical.mp4) | Voz externa |
| [Hana • A luz voltou](exemplos/anime.mp4) | Voz externa |
| [Eclipse • Hana e Vesper](exemplos/duelo.mp4) | Panorama gerado, trilha e efeitos, sem narração |
| [Hana • Prisma](exemplos/acao.mp4) | Sem narração |
| [O vale](exemplos/vale.mp4) | Sem narração |

Os [roteiros e as receitas](exemplos/receitas.json) registram os parâmetros usados e as referências factuais fornecidas. A referência sobre [Saturno, da NASA](https://science.nasa.gov/saturn/facts/), orienta o texto do primeiro exemplo. A arte de ORLA e as paisagens de floresta são geradas pelo [script de cenários](exemplos/cenarios.py).

## Vozes e tipografia

| Recurso | Origem e informações da distribuição |
| --- | --- |
| Helena | [brunodbarros/piper-tts-pt_BR-helena-medium](https://huggingface.co/brunodbarros/piper-tts-pt_BR-helena-medium) · licença MIT indicada pelo repositório do modelo |
| Faber | [Ficha de pt_BR-faber-medium em rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices/blob/main/pt/pt_BR/faber/medium/MODEL_CARD) · a ficha identifica o conjunto de dados como CC0 |
| Cadu | [Ficha de pt_BR-cadu-medium em rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices/blob/main/pt/pt_BR/cadu/medium/MODEL_CARD) · opção de voz adicional |
| Vozes do sistema | [Microsoft Speech API](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/ms723627(v=vs.85)) · usa as vozes compatíveis instaladas no Windows |
| Anton | [Família no Google Fonts](https://github.com/google/fonts/tree/main/ofl/anton) · [SIL Open Font License](https://github.com/google/fonts/blob/main/ofl/anton/OFL.txt) |
| Inter | [Família no Google Fonts](https://github.com/google/fonts/tree/main/ofl/inter) · [SIL Open Font License](https://github.com/google/fonts/blob/main/ofl/inter/OFL.txt) |

A indicação CC0 na ficha de Faber se refere aos dados de treinamento. Consulte separadamente a documentação do sintetizador, de cada voz e de cada pacote distribuído.

## Ambiente Python e multimídia

As versões usadas pela ponte estão em [ponte/requirements.txt](ponte/requirements.txt). O instalador usa [Python](https://www.python.org/), [venv](https://docs.python.org/3/library/venv.html) e [pip](https://pip.pypa.io/).

| Componente | Uso e origem |
| --- | --- |
| `mcp` | [SDK Python do Model Context Protocol](https://github.com/modelcontextprotocol/python-sdk) para conectar as ferramentas |
| `imageio-ffmpeg` | [Interface e executáveis do ImageIO](https://github.com/imageio/imageio-ffmpeg) para [FFmpeg](https://ffmpeg.org/), com codificação H.264 por [x264](https://www.videolan.org/developers/x264.html). Consulte as [informações de licença da compilação](https://ffmpeg.org/legal.html) |
| `numpy` | [NumPy](https://numpy.org/) para operações numéricas com pixels, formas de onda e trajetórias |
| `pillow` | [Pillow](https://python-pillow.org/) para imagens, textos e composições |
| `opencv-python-headless` | [OpenCV](https://opencv.org/) e [pacotes Python](https://github.com/opencv/opencv-python) para processamento de imagens e movimento |
| `onnxruntime` | [ONNX Runtime](https://github.com/microsoft/onnxruntime) para executar modelos ONNX |
| `tokenizers` | [Hugging Face Tokenizers](https://github.com/huggingface/tokenizers) para preparar entradas de texto |
| `piper-tts` | [Pacote de síntese Piper](https://pypi.org/project/piper-tts/) para narração local |
| `pywhispercpp` | [Interface Python para whisper.cpp](https://pypi.org/project/pywhispercpp/) para transcrição |
| `pywin32` | [Extensões Python para Windows](https://github.com/mhammond/pywin32) para integração com o sistema operacional |

A ponte HTTP também usa [HTTPX](https://www.python-httpx.org/), [Starlette](https://www.starlette.io/) e [Uvicorn](https://www.uvicorn.org/). Os contratos de dados usam [Pydantic](https://docs.pydantic.dev/).

## Modelos de fala, imagem e direção

O [manifesto de modelos](instalacao/modelos.json) registra arquivos, origens e resumos de integridade. Em alguns casos, o projeto de pesquisa e a conversão dos pesos têm repositórios distintos.

| Função | Projeto e pesos |
| --- | --- |
| Transcrição | [OpenAI Whisper](https://github.com/openai/whisper), [whisper.cpp](https://github.com/ggml-org/whisper.cpp) e [pesos GGML](https://huggingface.co/ggerganov/whisper.cpp) |
| Relação entre imagem e texto | [OpenAI CLIP](https://github.com/openai/CLIP) e [CLIP ViT-B/32 em ONNX com tokenizador](https://huggingface.co/Xenova/clip-vit-base-patch32) |
| Profundidade | [Depth Anything V2](https://github.com/DepthAnything/Depth-Anything-V2) e [versão Small em ONNX](https://huggingface.co/onnx-community/depth-anything-v2-small) |
| Recorte de objetos | [U²-Net](https://github.com/xuebinqin/U-2-Net) e [U²-NetP distribuído pelo rembg](https://github.com/danielgatis/rembg/releases/tag/v0.0.0) |
| Reconstrução de fundo | [LaMa](https://github.com/advimman/lama) e [conversão ONNX](https://huggingface.co/Carve/LaMa-ONNX) |
| Escrita e direção locais | [llama.cpp](https://github.com/ggml-org/llama.cpp), [Qwen2.5 1.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) e [Qwen3 4B](https://huggingface.co/Qwen/Qwen3-4B-GGUF) |
| Análise visual local | [Qwen3-VL 2B Instruct e projetor visual](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF) |

O [manifesto de direção no Linux](ponte/diretor-linux.json) também identifica a biblioteca [GNU libgomp](https://gcc.gnu.org/onlinedocs/libgomp/) distribuída pelo [Ubuntu](https://packages.ubuntu.com/noble/libgomp1). A pesquisa opcional usa a [API da Wikipédia em português](https://pt.wikipedia.org/w/api.php).

## Vídeo neural opcional

O [preparador do acelerador](ponte/acelerador.py) usa [ComfyUI](https://github.com/Comfy-Org/ComfyUI), [PyTorch](https://pytorch.org/) e [TorchVision](https://github.com/pytorch/vision). O fluxo de vídeo usa [Wan 2.2](https://github.com/Wan-Video/Wan2.2), com o modelo TI2V-5B e o VAE do [pacote Wan 2.2 da Comfy-Org](https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged) e o codificador de texto UMT5 do [pacote Wan 2.1 da Comfy-Org](https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged). Os seis vídeos desta beta foram produzidos em CPU.

## Ferramentas de empacotamento

Os componentes abaixo participam do empacotamento independente do Studio. Para identificar os modelos oferecidos pelo instalador do Crossing MCP, consulte [instalacao/modelos.json](instalacao/modelos.json).

- Para Windows, a rotina referencia a [distribuição incorporável do Python 3.13.5](https://www.python.org/downloads/release/python-3135/), [whisper.cpp 1.8.3](https://github.com/ggml-org/whisper.cpp/releases/tag/v1.8.3), [ONNX Runtime 1.23.2](https://github.com/microsoft/onnxruntime/releases/tag/v1.23.2) e os pacotes [FlatBuffers](https://github.com/google/flatbuffers), [Protocol Buffers](https://github.com/protocolbuffers/protobuf), [packaging](https://github.com/pypa/packaging) e [pathvalidate](https://pypi.org/project/pathvalidate/).
- Para Android, a rotina referencia [ONNX Runtime Android](https://repo.maven.apache.org/maven2/com/microsoft/onnxruntime/onnxruntime-android/1.23.2/), o código de whisper.cpp, os pesos Tiny quantizados do Whisper e a variante quantizada do Depth Anything V2 Small. A compilação nativa usa [Android NDK](https://developer.android.com/ndk) e [CMake](https://cmake.org/).
