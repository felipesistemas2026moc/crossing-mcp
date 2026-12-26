# Captura de movimento em 2D

Use um vídeo em que os pés e as mãos fiquem visíveis. Para duas pessoas, comece com os atores separados, sem cortes e com a câmera estável. Um teste de dois segundos ajuda a conferir as identidades antes de processar a coreografia inteira. Use gravações e modelos que você tenha autorização para utilizar.

## Caminho A · Extrair de um vídeo

1. Consulte `recursos_acao` com `{}`. O campo `captura` informa se o ONNX Runtime para CPU e os dois arquivos estão disponíveis. A primeira extração testa sua compatibilidade.
2. Se necessário, instale o [perfil de movimento](../instalacao/README.md) na raiz do projeto. No Windows PowerShell, use `& ".\Install Crossing.cmd" --perfil movimento`. No Linux, use `sh instalar.sh --perfil movimento`. Acrescente `--planejar` para conferir os downloads antes de instalar. A captura não baixa pesos.
3. Coloque o vídeo em `Filmes/midia/guia.mp4`. Outra opção é enviar um MP4 pela ferramenta `importar_midia` com `tipo="video"` e base64 puro, até 16 MiB de entrada. Nesse caso, use o caminho de `fonte` devolvido pela ferramenta.
4. Envie estes argumentos a `capturar_movimento` para medir dois segundos a partir de meio segundo do vídeo.

```json
{
  "video": "midia/guia.mp4",
  "atores": 2,
  "fps": 24,
  "inicio": 0.5,
  "duracao": 2
}
```

5. Acompanhe com `tarefa`, passando o identificador da tarefa em `tarefa` e `esperar` igual a 10. Ao obter `estado="concluida"`, guarde `resultado.fonte`. Em caso de erro, leia `mensagem`. Para interromper, use `cancelar`. Uma inferência já iniciada pode terminar antes da interrupção.

A extração aceita MP4 ou MOV local com cabeçalho `ftyp` de até 1 GiB. Use um ou dois atores, de 1 a 60 fps inteiros e de 0,1 a 30 segundos. A origem pode começar entre 0 e 86.400 segundos. O limite por quadro é 4.096 pixels por lado e 8.847.360 pixels. A soma dos quadros amostrados pode atingir 5,4 bilhões de pixels, o suficiente para dez segundos em UHD a 60 fps. Escolher uma frequência maior que a da câmera pode repetir quadros. Filmes com mais pessoas podem alterar a associação.

Para modelos próprios, use arquivos ONNX autocontidos e confiáveis em `modelos/dwpose/` ou em `dwpose/` dentro da pasta definida por `TRAVESSIA_MODELS`. O detector `yolox_l.onnx` usa saída bruta YOLOX nas escalas 8, 16 e 32. O estimador `dw-ll_ucoco_384.onnx` fornece duas distribuições SimCC de escala 2 com 133 ou 17 pontos. O motor usa as 17 articulações iniciais e estima o pescoço pelo meio dos ombros quando ambos estão visíveis. Cada arquivo pode ter até 512 MiB. Consulte a implementação de referência do [detector](https://github.com/IDEA-Research/DWPose/blob/onnx/ControlNet-v1-1-nightly/annotator/dwpose/onnxdet.py), da [pose](https://github.com/IDEA-Research/DWPose/blob/onnx/ControlNet-v1-1-nightly/annotator/dwpose/onnxpose.py) e da [conversão corporal](https://github.com/IDEA-Research/DWPose/blob/onnx/ControlNet-v1-1-nightly/annotator/dwpose/wholebody.py).

## Caminho B · Importar articulações prontas

Este caminho dispensa os modelos. Coloque um JSON em `Filmes/midia/poses.json` e chame `importar_poses` com `{"arquivo":"midia/poses.json"}`. Se o cliente enviar o arquivo por `importar_midia` com `tipo="poses"`, use a `fonte` que a importação devolveu como `arquivo`. A resposta de `importar_poses` já contém a nova `fonte` normalizada.

O formato [OpenPose](https://github.com/CMU-Perceptual-Computing-Lab/openpose/blob/master/doc/02_output.md) guarda uma lista `people` por quadro. O campo `pose_keypoints_2d` de cada pessoa deve conter 54 números em COCO18 ou 75 em BODY25. Cada tripla contém x, y e confiança. Use coordenadas em pixels ou entre 0 e 1. Converta escalas negativas antes da importação. Os campos detalhados de dedos e rosto não entram no esqueleto corporal.

O leitor aceita um quadro individual, uma lista cronológica de quadros ou um objeto com `frames`, `fps`, `largura`, `altura` e `normalizado`. Para reunir os arquivos de uma pasta gerada por OpenPose, ajuste estes valores à sua gravação e execute o exemplo Python na raiz do projeto. Os nomes devem conter os números de quadro com zeros à esquerda.

```python
import json
from pathlib import Path

pasta = Path("Filmes/midia")
arquivos = sorted((pasta / "openpose").glob("*_keypoints.json"))
quadros = [json.loads(p.read_text(encoding="utf-8")) for p in arquivos]
doc = dict(fps=24, largura=1920, altura=1080, normalizado=False, frames=quadros)
with (pasta / "poses.json").open("x", encoding="utf-8") as destino:
    json.dump(doc, destino, separators=(",", ":"))
```

Preserve os quadros vazios com `{"people":[]}`. O leitor assume 24 fps quando a taxa está ausente. Sem dimensões, ele estima os limites pelos pontos ou adota uma tela quadrada de 1.080 pixels para dados normalizados. Isso pode alterar o enquadramento. Informe sempre as dimensões originais. O limite de entrada é 16 MiB, 1.800 quadros, 120 segundos e dois atores. As dimensões admitidas vão de 16 a 8.192 pixels por lado, com proporção entre 1∶5 e 5∶1.

## Conferir e animar

Confira `quadros`, `duracao` em segundos, `confianca_media` dos pontos visíveis, `cobertura` por ator e `avisos`. Cobertura de 0,75 significa que três em cada quatro posições de articulações receberam coordenadas. Uma confiança alta não garante identidade correta.

A primeira associação segue a posição horizontal. Quando existem identificadores `person_id` distintos e persistentes, eles têm prioridade. Sem eles, o rastreador compara o deslocamento previsto do tronco e a geometria das articulações visíveis. Se a associação ficar ambígua, pode deixar uma lacuna. Oclusões longas e cruzamentos ainda podem trocar identidades. Revise os quadros antes e depois de cada encontro. Um filtro de três quadros limita a correção a 0,65% por eixo e preserva os pontos ausentes.

Para conferir o movimento, chame `animar_poses` com a fonte real e o passe de esqueleto.

```json
{
  "poses": "gerados/captura-0123456789abcdef.json",
  "passe": "esqueleto",
  "resolucao": "rascunho",
  "fps": 60,
  "renderizar": true
}
```

Acompanhe a tarefa indicada em `exportacao.tarefa`. Quando aprovar o movimento, mude `passe` para `final` e `resolucao` para `hd`. O projeto animado precisa de pelo menos 0,1 segundo de poses. Use `montar_poses` para recortar trechos e trocar os atores com `trocar_atores`. A projeção é bidimensional. Interprete a profundidade e o contato físico com cuidado.

## Contrato do arquivo Crossing

O JSON gerado em `gerados/` contém `versao` igual a 1, `fps`, `largura`, `altura` e `quadros`. A sequência é indexada por quadro, ator e articulação. Cada articulação contém `[x,y,confianca]` entre 0 e 1, com origem no canto superior esquerdo. Um ponto ausente é `[0,0,0]`. A quantidade de atores permanece constante. Ao reimportar uma captura v1, o leitor mantém a ordem dos atores e dispensa nova suavização.

| Índices | Articulações na ordem do arquivo |
| --- | --- |
| 0–1 | Nariz e pescoço |
| 2–4 | Ombro, cotovelo e punho direitos |
| 5–7 | Ombro, cotovelo e punho esquerdos |
| 8–10 | Quadril, joelho e tornozelo direitos |
| 11–13 | Quadril, joelho e tornozelo esquerdos |
| 14–17 | Olho direito, olho esquerdo, orelha direita e orelha esquerda |
