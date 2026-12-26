# Prévia da luta por poses

O bloqueio ajuda a revisar ritmo, enquadramento e oclusões antes de gerar a arte final. Cada quadro usa as mesmas articulações e a mesma câmera para todos os passes. O cálculo é local. Nenhuma imagem ou pose é enviada a um serviço externo por este módulo.

## Entrada

Use um JSON UTF-8 da biblioteca em `midia/` ou `gerados/`. O objeto tem `versao` igual a 1, `fps`, `largura`, `altura` e uma lista `quadros`. Cada quadro tem um ou dois atores na mesma ordem ao longo da tomada. Mantenha a posição de cada ator na lista mesmo quando ele sair de cena, usando 18 pontos ausentes.

Cada ator contém exatamente 18 trios `[x, y, confianca]` entre 0 e 1. A origem é o canto superior esquerdo. X cresce para a direita e Y para baixo. Use `[0, 0, 0]` quando um ponto estiver ausente. Uma confiança positiva indica presença.

| Índices COCO18 | Pontos na ordem da lista |
| --- | --- |
| 0–1 | Nariz, pescoço |
| 2–4 | Ombro, cotovelo e punho direitos |
| 5–7 | Ombro, cotovelo e punho esquerdos |
| 8–10 | Quadril, joelho e tornozelo direitos |
| 11–13 | Quadril, joelho e tornozelo esquerdos |
| 14–17 | Olho direito, olho esquerdo, orelha direita, orelha esquerda |

Os lados são os da pessoa retratada. A entrada aceita até 16 MiB, de 1 a 120 quadros por segundo, até 3.600 quadros e no máximo 120 segundos. O áudio é tratado na montagem.

## Exemplo de opções

```json
{
  "poses": "gerados/poses.json",
  "motor": "automatico",
  "camera": "frontal",
  "inicio_quadro": 0,
  "fim_quadro": 48,
  "resolucao": "hd",
  "frente": 1,
  "png": true,
  "comparar": true
}
```

O exemplo usa os quadros 0 a 47. Omita `fim_quadro` para ir até o fim. O trecho resultante começa no tempo zero e mantém a cadência da fonte. As opções de resolução são `rascunho`, `hd`, `fullhd` e `original`. O vídeo usa dimensões pares e preserva a proporção com arredondamento.

- `frontal` preserva o enquadramento das poses. Use essa opção para alinhar o resultado com um vídeo existente.
- `orbita` desloca a câmera ao redor do centro da cena em um arco de 34 graus.
- `alta` mostra a cena de cima em um ângulo de 22 graus.
- `aproximar` aproxima a câmera ao longo da tomada.

O campo `frente` aceita 1 ou 2 e define a prioridade de profundidade entre os corpos durante toda a tomada. Quando os lutadores trocarem de plano, exporte trechos separados com a ordem adequada. O movimento da câmera é reiniciado a cada trecho.

## Passes

| Chave | Conteúdo |
| --- | --- |
| `cor` e `fonte` | Mesmo MP4 da prévia iluminada, com o ator 1 em azul e o ator 2 em laranja |
| `mascaras` | MP4 de identificação por pixel. Fundo 0, ator 1 em 127 e ator 2 em 255 |
| `profundidade` | MP4 em tons de cinza. O fundo vale 0 e as superfícies mais próximas são claras |
| `contorno` | MP4 com silhuetas e descontinuidades de profundidade em branco sobre preto |
| `comparacao` | MP4 opcional com os quatro passes em mosaico. Use `comparar` para gerar esse arquivo separado do ZIP |
| `png` | ZIP opcional com `manifesto.json` e uma pasta por passe, a partir de `000000.png` |
| `blend` | Cena Blender editável, quando solicitada e disponível |

Para segmentação com valores exatos, prefira os PNGs. Conversões de espaço de cor durante a leitura de MP4 podem deslocar os níveis em um ou dois pontos. A saída usa uma única máscara dos atores visíveis. As partes cobertas pelo outro lutador ficam ausentes.

**Limites da estimativa.** Os pontos 2D não informam distância, rotação completa nem o lado de uma articulação encurtada pela perspectiva. O motor posiciona volumes simples no espaço usando uma estimativa de escala, encurtamento e ordem dos corpos. As câmeras laterais podem revelar erros de oclusão, alterações de comprimento ou pés acima ou abaixo do piso de referência. O mapa de profundidade é relativo e não representa distâncias medidas. Não há simulação de colisão, reconstrução facial ou roupas.

## Blender opcional

O modo `cpu` sempre gera os quatro passes com o rasterizador de volumes em perspectiva. O modo `automatico` também exporta uma cena se o Blender estiver configurado. Em caso de indisponibilidade, consulte `avisos`. O modo `blender` exige a exportação e retorna erro se ela falhar. Os MP4 e os PNGs usam o mesmo rasterizador CPU nos três modos.

O operador pode definir `CROSSING_BLENDER` com o caminho absoluto do executável `blender` ou `blender.exe` no ambiente do processo. Também é aceito `TRAVESSIA_BLENDER`. A chamada usa o script interno `blender_cena.py`, as configurações de fábrica e a execução automática de scripts desativada. A entrada de poses não seleciona executáveis ou scripts. Consulte os [argumentos de linha de comando do Blender](https://docs.blender.org/manual/en/dev/advanced/command_line/arguments.html).

No arquivo exportado, cada ator fica em uma coleção separada de volumes com [quadros-chave de transformação](https://docs.blender.org/api/4.3/bpy.types.bpy_struct.html#bpy.types.bpy_struct.keyframe_insert). O primeiro quadro do trecho aparece no quadro 1 do Blender. A câmera escolhida já está ativa. Para experimentar outra vista, selecione uma das quatro câmeras na coleção de câmeras e iluminação e torne-a ativa.

A cena inclui três luzes e passes de distância Z e índice dos objetos. O piso de referência é exibido em arame no visor e fica oculto na renderização para evitar que ele corte os pés dos lutadores. A iluminação e os níveis desses passes no Blender podem diferir dos guias calculados em CPU.
