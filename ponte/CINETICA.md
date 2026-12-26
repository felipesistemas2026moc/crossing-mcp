# Apoios e movimento secundário

O Crossing aplica os ajustes automaticamente em `@acao`, `@duelo` e `@mocap`. A prévia e a exportação usam o mesmo relógio do ator. É possível buscar um quadro isolado sem reproduzir a cena desde o início.

Em `@acao` e `@duelo`, o motor amostra a coreografia em coordenadas de mundo a 120 Hz e guarda as correções em memória. Quando a bota está perto do piso e com baixa velocidade, ela mantém a posição de apoio. Os joelhos absorvem a flexão e a devolução do peso. Na aproximação da mão ao ombro, o arco da mão é suavizado antes de calcular o cotovelo. As espadas continuam mirando o ponto de encontro da coreografia.

Em `@mocap`, a leitura conserva o arquivo original. A animação preenche falhas curtas entre pontos confiáveis por até 125 ms e no máximo seis amostras. O filtro atua mais em oscilações pequenas e preserva movimentos rápidos. A interpolação limita cada coordenada ao intervalo entre os pontos observados. O detector de cortes usa o deslocamento conjunto do tronco para interromper a interpolação e reiniciar a resposta das roupas.

A altura aparente do piso é estimada pela posição dos tornozelos. Recortes sem os pés, movimentos rápidos de câmera, mudanças de plano pouco visíveis e superfícies em níveis diferentes podem causar estimativas incorretas. Nesses casos, divida a captura em tomadas antes da montagem.

O cabelo, as abas, a faixa da Hana e o manto de Vesper respondem a molas amortecidas com tempos de resposta diferentes. A faixa e o manto conservam o comprimento de cada segmento da curva animada durante o arrasto. A simulação usa a projeção lateral e não calcula colisões tridimensionais do tecido.

## Conferência

Execute `python -I -B test_cinetica.py` na pasta da ponte. O teste de deslizamento soma o deslocamento horizontal absoluto dos tornozelos em dois instantes consecutivos a até 0,003 altura corporal da posição de apoio. A comparação usa a mesma coreografia antes e depois da aplicação dos ajustes. É uma medida dos apoios observados nessas cenas. As capturas importadas dependem dos pontos disponíveis.
