# Diálogos com vozes externas

Use `montar_dialogo` para dublar um projeto do Crossing com gravações próprias ou vozes geradas pelo seu cliente de IA. A ferramenta cria outra revisão do filme, monta o áudio e calcula o movimento da boca de cada personagem. Funciona com a síntese local desativada por `TRAVESSIA_VOZ=cliente`.

## Dirija a conversa

1. Abra o projeto com `abrir_filme`. Em cenas `@anime`, dê um nome exclusivo a cada personagem. Use o mesmo nome ao longo das tomadas. Para Lume, use uma cena `@apresentador` e o nome `Lume`. Reserve `Narrador` para fala fora de quadro.
2. Grave uma fala por arquivo, sem música ou outros personagens misturados. Coloque as gravações em `Filmes/midia/` ou use `importar_midia` com `tipo="audio"`. Nesse caso, copie o valor retornado em `fonte` para o campo `audio` de cada fala. Use vozes que tenha autorização para utilizar.
3. Chame `montar_dialogo` com os argumentos abaixo. Substitua o identificador, os nomes e os arquivos pelos do projeto. A primeira fala começa em 0,3 s. A resposta entra depois de 0,18 s de pausa.

```json
{
  "projeto": "0123456789abcdef",
  "legendas": true,
  "falas": [
    {
      "ator": "Hana",
      "audio": "midia/pergunta.wav",
      "texto": "Você também viu aquela luz?",
      "inicio": 0.3,
      "pausa": 0.18,
      "emocao": "surpresa",
      "intensidade": 0.85,
      "ritmo": 1.04
    },
    {
      "ator": "Nina",
      "audio": "midia/resposta.m4a",
      "texto": "Eu vi. Ela voltou.",
      "emocao": "carinho",
      "ritmo": 0.96,
      "ajuste_labial": -0.03,
      "volume": 0.9
    }
  ]
}
```

4. Guarde o novo `projeto`. Na resposta, `falas` informa o início e o fim efetivos de cada gravação. Confira com `previa` no meio da pergunta, na pausa e no começo da resposta. Chame `exportar` com `rascunho=true` e acompanhe `tarefa` até `estado="concluida"`. Ouça o MP4 em `resultado.fonte`.
5. Para corrigir, monte novamente a lista completa com o roteiro e os arquivos originais. O campo `fim` é calculado e precisa ser retirado ao reutilizar uma resposta como entrada. Omita `inicio` nas falas que devem continuar encadeadas. Cada montagem substitui a voz e as legendas na nova revisão. O projeto anterior permanece disponível.

## Ajustes por fala

| Campo | Efeito |
| --- | --- |
| `ator` | Nome do personagem. A comparação ignora diferenças de maiúsculas e minúsculas. |
| `audio` e `texto` | Gravação e transcrição da mesma fala. Até 500 caracteres de texto simples. |
| `inicio` | Segundo absoluto no filme. Ao omitir, usa o primeiro instante após as pausas já programadas. |
| `pausa` | De 0 a 10 segundos após a frase. Padrão de 0,2 s. O silêncio existente na gravação também conta. |
| `ritmo` | De 0,75 a 1,35. Acima de 1 acelera a fala preservando aproximadamente a altura da voz. |
| `emocao` | `natural`, `alegria`, `tristeza`, `surpresa`, `firmeza`, `medo`, `raiva` ou `carinho`. |
| `intensidade` | De 0 a 1,5. Modula a expressão e a equalização. O valor padrão é 1. |
| `volume` | Ganho maior que 0 e até 2. A mistura reduz os picos quando necessário. |
| `ajuste_labial` | Entre −0,2 e +0,2 segundo. Valores negativos adiantam o movimento sem deslocar o áudio ou a legenda. |

Para uma interrupção, defina o `inicio` da segunda fala antes do fim da primeira. Cada personagem conserva o movimento da própria boca. A mesma pessoa não pode ter duas gravações simultâneas. O SRT agrupa falas coincidentes e pode exigir revisão manual. Para manter a fala sem texto sobre a imagem, passe `legendas=false`.

## Como a atuação funciona

O Crossing mede a energia de cada gravação em intervalos de 10 ms, antes de somar as vozes. A transcrição orienta a abertura, a largura dos lábios e a exposição dos dentes. O fechamento de sons como P, B e M e a posição das vogais são aproximações baseadas na escrita do português. A precisão depende da articulação, da limpeza da gravação e da fidelidade do texto.

Nos desenhos nativos, o perfil altera a expressão, as pálpebras, as sobrancelhas e o movimento da cabeça. No anime, quem escuta olha para quem fala quando não há direção de olhar própria. A opção `falar=false` bloqueia a articulação do personagem. A emoção também regula o corpo e a presença da voz por equalização. A intenção principal vem da interpretação gravada. O Crossing não clona vozes.

Fotos, sprites prontos, filmagens e personagens de ação podem receber a faixa de áudio. Eles não recebem deformação facial automática. Nos planos de anime com dois personagens, use posições diferentes em `chaves` para que os desenhos não se cubram.

## Arquivos e limites

A revisão usa uma voz WAV mono a 48 kHz, um mapa JSON de curvas individuais e, se solicitado, um SRT em `gerados/`. Preserve esses arquivos juntos. A ferramenta aceita de 1 a 60 falas de 0,05 a 30 segundos após o ajuste de ritmo. As gravações locais podem ter até 64 MiB por fala. A soma das durações pode chegar a 240 segundos com sobreposições, dentro dos primeiros 180 segundos do filme. Se uma fala ultrapassar o projeto, ajuste o ritmo, encurte as pausas ou aumente a duração das cenas antes de repetir a montagem.
