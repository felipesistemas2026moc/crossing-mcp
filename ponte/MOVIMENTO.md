# Movimento, luz e apresentação

## Revisar uma tomada de vídeo

A análise observa o trecho usado na montagem, incluindo a velocidade e o enquadramento escolhidos. Examina clipes curtos inteiros. Em clipes longos, examina janelas contíguas do começo, meio e fim. O relatório identifica os intervalos medidos. Fotos e cenas nativas ficam fora dessa inspeção de captura.

O rastreamento compara quadros vizinhos e também intervalos próximos de 125 ms. O ajuste de câmera separa o deslocamento dominante de movimentos locais. O indicador de tremor usa o percentil 78 da distância entre a trajetória observada e uma trajetória suavizada, em coordenadas normalizadas pela largura e pela altura. Pausas de pelo menos 0,38 s e movimentos locais divergentes geram avisos. Água, paralaxe, objetos independentes e pausas deliberadas também podem produzir esses sinais.

Ao solicitar a correção, o Travessia habilita a estabilização apenas para trechos com indícios de tremor, movimento global confiável e ajuste para preencher o quadro. Durante a exportação, o motor mede a trajetória completa antes de aplicar o deslocamento. Preserva panorâmicas lineares e pode manter o original se detectar cortes, deformação, pouca textura ou movimento excessivo. Um pequeno recorte fixo evita bordas vazias. A correção se limita ao deslocamento horizontal e vertical. Revise elementos perto das margens.

## Acabamento

O campo de cena `acabamento` ativa uma curva tonal e ajuste de contraste local. Em fotos, o relevo acompanha a câmera e as camadas para projetar sombras suaves e modular a luz conforme a profundidade estimada. Confira cabelos, reflexos, transparências e contornos em contraluz.

## Lume

Use a fonte `@apresentador` com a voz do filme, o instante de entrada da voz e, quando disponível, um SRT sincronizado com o início do áudio. Para um título lateral em formato horizontal, deixe o lado oposto livre. Em formato vertical, prefira apresentar o título numa cena separada.

A boca de Lume segue a intensidade da narração a cada 10 ms. As palavras do SRT orientam a forma dos lábios por aproximação ortográfica em português. Sem SRT, o nível e a energia dos agudos orientam a articulação. Confira nomes próprios, abreviações e outros idiomas. Sem voz ou com volume zero, Lume continua se movendo com a boca em repouso.

O apresentador é um desenho nativo. Não recebe fotos de pessoas. A cena é calculada localmente, fora da fila de colaboradores e do cache persistente de cenas.

## Vale do lago

Use a fonte `@vale` para um voo sobre um lago alpino. Um primeiro plano de 6 segundos, em formato horizontal com 24 fps, intensidade 1, semente 42 e luz natural, mostra as margens, as montanhas e o sol refletido. A luz dourada aquece o amanhecer e a luz azul aproxima a cena do crepúsculo. Fotos e modelos externos são dispensáveis.

O terreno tem alturas e materiais gerados por semente. O movimento manual percorre o eixo do lago, afastar inverte o percurso e lateral ou órbita amplia o deslocamento horizontal. Os centros e as escalas da câmera ajustam o enquadramento. Mantenha a mesma semente para reconhecer o lugar em outra tomada. A vegetação usa silhuetas com teste de profundidade. A perspectiva da água é calculada por uma câmera virtual espelhada, com ondulações animadas.

A geração é uma simulação de paisagem para CPU. O primeiro quadro constrói a malha e a iluminação, que são reaproveitadas ao longo do voo. Os quadros completos podem ser reutilizados pelo cache de cenas. Em 4K, o cálculo é dividido em faixas sobrepostas para reduzir o uso de memória.
