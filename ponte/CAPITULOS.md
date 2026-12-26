# Produção por capítulos

Cada capítulo corresponde a um projeto já salvo no Travessia, com até 30 minutos de duração. Organize os identificadores das revisões na ordem do filme. Você pode repetir um projeto. Uma sequência de três projetos de vinte minutos pode gerar uma hora de vídeo.

## Preparar o filme

1. Escolha como primeiro capítulo o projeto que tem a resolução, o formato e a taxa de quadros desejados para o filme inteiro.
2. Confira o início e o fim de cada capítulo. Os cortes entre projetos são diretos. O Travessia mantém as transições e os fades internos de cada projeto. Para uma passagem sem escurecimento, ajuste o campo `fade` dos projetos envolvidos.
3. Use `criar_serie` com um nome e a lista de projetos. Guarde o identificador `serie` retornado. A criação confere as revisões e calcula a duração sem renderizar.
4. Solicite `exportar_serie` com esse identificador e acompanhe a tarefa. A ferramenta `consultar_serie` mostra quais capítulos já estão prontos. Quando terminar, abra o caminho relativo indicado em `fonte` dentro de `exportados/`. Reprodutores compatíveis permitem navegar pelos capítulos com os nomes dos projetos.

Se os capítulos tiverem proporções diferentes, o vídeo mantém o enquadramento e preenche as margens com preto. Em taxas diferentes, os cortes seguem a posição acumulada na linha do tempo. Assim, o arredondamento da duração inteira fica dentro de meio quadro da taxa final.

O áudio é estéreo a 48 kHz. Um capítulo mudo recebe silêncio até a fronteira exata com o capítulo seguinte. O motor usa áudio ALAC sem perdas nos blocos de retomada e AAC na saída. O vídeo H.264 de um bloco compatível é aproveitado diretamente na união.

## Interrupções e retomada

Em caso de cancelamento, reinício ou erro, corrija o problema indicado e exporte novamente **a mesma série**. A retomada acontece na fronteira entre capítulos. O capítulo em andamento pode precisar ser refeito. Não há reinício automático de tarefas depois que o processo termina.

O Travessia grava o estado da fila e seus blocos em `series/`. Reserve espaço para esses arquivos e para o MP4 final. Os blocos permanecem disponíveis após a exportação para recompor o filme. Preserve as mídias originais, os projetos e a pasta de séries.

Ao retomar, o sistema verifica o conteúdo de fotos, clipes, áudios, legendas, referências de cor e blocos já produzidos com SHA-256. Ele refaz capítulos que perderam arquivos ou cujas mídias mudaram. Se a única perda for o MP4 final, basta repetir a união. Um arquivo final válido pode ser reaproveitado quando nada mudou. O sistema preserva saídas anteriores ao gerar uma nova versão.

Cada novo bloco e o arquivo final passam por decodificação completa e conferência de duração, resolução, taxa de quadros, contagem de imagens e amostras de áudio. O último pacote AAC pode incluir preenchimento do codificador. O estado `concluida` indica que a verificação terminou. A consulta mostra o último estado salvo e detecta ausência ou truncamento da saída. A conferência de conteúdo ocorre durante a exportação.

Para substituir uma revisão ou mudar a ordem dos capítulos, crie outra série com os identificadores desejados.

## Integração em Python

- `capitulos.criar(nome, projetos)` recebe uma lista ordenada de identificadores de projetos. O retorno inclui `serie`, `duracao`, `fps`, `quadros` e `blocos`.
- `capitulos.consultar(serie)` informa o estado da fila, a quantidade de capítulos concluídos e a situação de cada bloco.
- `capitulos.render(serie, progress, cancel)` executa ou retoma a produção. O callback `progress(fracao, mensagem)` recebe frações de 0 a 1. O callback `cancel()` deve retornar verdadeiro para interromper. O resultado inclui a quantidade de blocos reutilizados em `retomados`, o arquivo em `fonte`, seu tamanho em bytes e o resumo SHA-256.
