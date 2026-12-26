# Compartilhar o processamento 3D

O servidor monta e verifica o filme. Um PC Windows pode calcular em paralelo parte dos quadros de **@mundo**, **@aneis** e **@voo**. A participação depende de duas escolhas. É preciso abrir o colaborador no PC e habilitar a distribuição na exportação. Por padrão, o servidor calcula tudo.

## Iniciar e conferir

1. No Windows, use a cópia atual do Travessia com Python 3.11 ou posterior, NumPy, OpenCV e Pillow instalados para esse Python. Configure o alias SSH `travessia-host` para o servidor Linux com o projeto em ~/travessia. O cliente exige chave do host previamente conferida e autenticação sem senha interativa.
2. Para uma prova curta, abra o PowerShell na pasta Travessia e execute `python -I -B ponte/distribuir.py --testar`. O servidor e o PC calculam 12 quadros de voo em 640 × 360. A prova usa uma fila separada e termina automaticamente. Confira se `locais` e `remotos` são positivos e somam 12. Nenhum filme é salvo.
3. Para trabalhar, abra **Participar Travessia.cmd** e aguarde a mensagem de disponibilidade. O diagnóstico do servidor passa a indicar `colaborador=true`. Deixe a janela aberta enquanto exporta.
4. No MCP, peça para exportar o projeto com `distribuir=true`. Para conferir a divisão, use uma cena de alguns segundos com fonte `@aneis` em HD. O relatório da tarefa traz `distribuicao`. O marcador `conectado` indica se havia colaborador no início da montagem. `remotos` conta os quadros efetivamente aproveitados do PC, `locais` os gerados no servidor e `descartados` os pedidos sem aproveitamento. `motivo` informa a condição final.
5. Para parar, use Ctrl+C na janela do colaborador. Sem tarefas por dez minutos, a sessão termina sozinha. A exportação continua no servidor se o PC sair.

As contagens cobrem apenas o 3D nativo antes da composição. Uma transição pode usar dois quadros de origem para cada quadro entregue. Cenas muito curtas podem ficar inteiramente no servidor. O mesmo vale para prévias, fotos, vídeos, áudio, geração por IA, legendas, correção de cor e codificação final.

## O que passa pela conexão

O colaborador usa os canais de entrada e saída de um comando fixo pelo SSH existente. Não abre portas, não instala serviços e não solicita credenciais. Verifica a compatibilidade do protocolo e dos arquivos de câmera, efeitos e geradores. Se as versões divergirem, atualize o Travessia nas duas máquinas antes de tentar novamente. Nunca desative a verificação da chave SSH.

O pedido contém identificador do gerador, câmera, movimento, duração, intensidade, semente, número do quadro, resolução e taxa de quadros. O PC devolve os pixels RGB comprimidos sem perda. A troca não inclui fotos, vídeos de origem, nomes de arquivo, títulos, roteiros ou trilhas. Use somente um PC confiável, pois os pixels devolvidos são incorporados ao filme. A validação verifica formato, integridade da compressão e tamanho, sem julgar o conteúdo artístico.

A fila temporária é privada por sessão do servidor e por montagem. Há no máximo três quadros antecipados por montagem, ou dois acima de três megapixels. A sessão confirma atividade periodicamente e perde a disponibilidade após 15 segundos sem resposta. Pedidos vencidos ou inválidos são recalculados no servidor. Em caso de atrasos repetidos, a montagem segue localmente. O ganho depende da velocidade das máquinas, da resolução e do envio de dados pelo PC. Compare os tempos do mesmo projeto com e sem distribuição antes de adotar em produções longas.
