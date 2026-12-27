"""Manual privado de direção. Apenas texto editorial, sem mídia, credenciais ou instruções de sistema."""
from typing import Literal

EDICAO = "DIRECAO-01"
Capitulo = Literal["indice", "completo", "roteiro", "cortes", "camera", "ritmo",
                   "atuacao", "contato", "acervo", "ambiente", "poderes",
                   "render", "som", "revisao", "estudo", "exercicios", "fontes"]

CAPITULOS = {
    "roteiro": ("Da intenção ao plano", """Comece pelo que o espectador precisa entender. Quem toma a iniciativa? O que muda para o adversário? Qual imagem prova isso? Divida a ação em intenção, preparação, ação, consequência e recuperação. O olhar pode anunciar uma ameaça fora de campo. Um pulso que se fecha prepara o golpe. A guarda que cede mostra quanto ele pesou.

Planeje uma linha por tomada com ator, ação, emoção, lado da tela, ponto de apoio, instante de contato, enquadramento, movimento de câmera, duração em quadros, efeito, som e estado na saída. No corte seguinte recupere lado, mão ativa, arma, luz, postura e velocidade. Uma tomada pode ter vários enquadramentos internos.

Varie a pergunta de cada trecho. Um duelo pode começar pelas ondulações na água, outro por um adversário que percebe o perigo tarde demais. Elimine o corte que só repete informação. Intercale rostos, mãos, silhuetas e ambiente com o encontro dos dois. Guarde espaço para a reação. Em planos longos, mude a iniciativa em vez de repetir o ciclo.

Para planejar sete segundos a 24 fps, distribua 168 quadros. Em uma sequência maior, costure os trechos pela ação e pelo som. Atravesse a emenda com a mesma trajetória, evitando reiniciar a corrida ou a carga."""),

    "cortes": ("Como guiar o olhar", """Desenhe a linha entre os dois atores. Se A avança para a direita e B olha à esquerda, mantenha a câmera do mesmo lado desse eixo nos planos de resposta. Para inverter, mostre a passagem da câmera ou do ator pela linha, ou reoriente com uma vista neutra. Confira a posição do alvo no quadro após cada corte.

Para três vistas da guarda, mostre a distribuição de peso de frente, a relação punho–rosto em três quartos e a distância do adversário de perfil. Use desenhos correspondentes. Conferir a posição da mão, o olho especial, a bainha e a roupa após espelhar evita trocas de lado. Se faltar uma vista obrigatória, informe a lacuna.

Corte no gesto. Saia quando o cotovelo começa a estender e entre no outro ângulo durante a extensão. Evite repetir o começo ou pular o instante que explica o bloqueio. Passe do olhar para o alvo, da mão para a energia, do choque para o respingo. Alterne tamanho e ângulo o suficiente para a troca ser clara. Uma mudança pequena e sem motivo pode parecer um salto.

Mostre pés quando explicam impulso, derrapagem ou pouso. No restante, experimente enquadrar da coxa ou cintura para cima. Preserve o membro que executa a ação e evite cortar exatamente pelo joelho, cotovelo ou punho. Reveja o quadro vertical separadamente."""),

    "camera": ("Câmera, profundidade e pausa", """Dê uma função à câmera. O plano fixo revela a mecânica. A panorâmica descobre algo ao lado. O acompanhamento mantém o ator legível durante a corrida. O movimento de aproximação destaca uma decisão. Uma câmera baixa realça imponência, uma alta revela a posição no terreno. Mudar a perspectiva exige uma vista compatível ou geometria.

Numa pose sustentada, deixe o ator imóvel no mundo e mova a câmera com um destino claro, por exemplo do rosto ao gesto. Na pausa com vida, deixe o tronco assentar depois da parada, o olhar mudar e o tecido terminar seu arco. Evite pulsar o zoom para fabricar atividade. Uma pausa intencional precisa de motivo e de uma saída.

No multiplano, separe primeiro plano, ator, cenário médio e fundo. Em deslocamento lateral, o próximo cruza o quadro mais depressa. Reserve margem além das bordas. Mantenha horizonte, chão e sombras coerentes. Iluminação e partículas podem continuar entre cortes. Um giro de cenário inteiro sugere que o chão tombou.

Planeje a posição do personagem e a câmera juntas. Deixe espaço à frente da corrida. Continue o acompanhamento através do corte se a velocidade persistir. Faça o tremor responder à colisão e decair. Reveja com a câmera travada para descobrir se o corpo realmente se move."""),

    "ritmo": ("FPS, exposição e espaçamento", """FPS mede quadros exibidos por segundo. Um quadro composto pode reunir fundo, vários desenhos e efeitos. A 24 fps, trocar o desenho de uma camada a cada 1, 2 ou 3 quadros produz 24, 12 ou 8 desenhos por segundo em cadência uniforme. É possível atualizar câmera e água 24 vezes enquanto se sustenta um desenho do ator.

Marque poses-chave primeiro. Acrescente desenhos de passagem que esclareçam o arco, a rotação do punho e qual braço passa à frente. A duração define quando. A distância entre posições sucessivas define a aceleração percebida. Espaços curtos antes do arranque, largos na extensão e curtos na freada. Reserve desenhos para inversões, curvas, mãos e mudança de perspectiva.

Exercício de 12 quadros em meio segundo. Distribua seis desenhos em 3, 2, 1, 1, 2 e 3 quadros. Compare com seis exposições de 2 quadros. Observe o contraste entre preparação, velocidade e acomodação. Em um golpe seco, poucos intermediários perto do toque podem dar força se entrada e saída estiverem claras.

Use a folha de exposição de cada ator. Dez ou mais quadros com o mesmo desenho em ação geram um aviso no diretor atual. Isso pede inspeção. Uma pose sustentada e um braço travado exigem tratamentos diferentes. Exportar a 60 fps duplicando imagens preserva o mesmo movimento de origem."""),

    "atuacao": ("Corpo, corrida e identidade", """Comece pela silhueta. Cubra o rosto e veja se a intenção continua clara. Desenhe o arco do quadril, a linha de ação e o contrapeso entre ombros e bacia. Registre altura da cabeça em relação ao tronco, linha dos olhos, queixo, roupa e dois detalhes que identificam cada ator. Compare vistas equivalentes sob luz parecida, respeitando o encurtamento pela perspectiva.

Para correr, separe contato, compressão, passagem, impulso e voo. Antes da arrancada, flexione a perna de apoio e incline o peso. O pé plantado fica preso ao mesmo ponto do mundo enquanto o quadril avança. Meça o deslizamento descontando a câmera. Durante o voo, acompanhe o centro de massa até a aterrissagem. Flexione no pouso antes da recuperação.

Uma espada que saiu da bainha precisa continuar visível quando o ângulo permitir. Cabelo, faixa e capa acompanham o vento relativo com atraso e amortecimento. Uma roupa inteira oscilando como borracha denuncia deformação. Olhar, sobrancelha, maxilar e tensão no ombro podem substituir um corte.

Ao trocar o elenco, conserve a função dos gestos e refaça escala, pivôs e alcance. Confira a anatomia de cada ator individualmente e depois em conjunto. Se a corrida só possui duas silhuetas, solicite as passagens específicas que faltam."""),

    "contato": ("Coreografia e força do impacto", """Bloqueie a cena com câmera fixa, sem brilho, som ou tremor. Identifique mão ou pé atacante e ponto físico da guarda. Para uma barreira, use a superfície da defesa. Marque o contato na mesma coordenada de tela e no mesmo instante. Veja o quadro anterior, o toque e os seguintes. Corrija o espaço vazio ou a interpenetração antes de somar os efeitos.

Antecipe o movimento na direção oposta, acelere, estenda, comprima e recupere. Se necessário, desenhe um rastro de um quadro na direção da velocidade. Preserve a silhueta no contato. Uma suspensão curta de dois ou três quadros pode dar peso. Teste também sem ela. Um bloqueio leve e uma explosão pedem tempos diferentes.

No ataque, observe trajetória e alcance. Na defesa, procure o olhar, a compressão do cotovelo e o recuo da bacia. Um contra-ataque só começa depois da transferência de peso. Faça a resposta passar pelo piso, tecido e partículas. Dê tempo para o espectador identificar quem ganhou a vantagem.

Mantenha o apoio verificável mesmo quando os pés saem do quadro. Não atribua contato ao solo durante o voo. Um erro zero entre âncoras confirma as marcações geométricas. Confira visualmente o contorno real, a escala das mãos e a oclusão."""),

    "acervo": ("Como escolher e preparar as imagens", """Consulte buscar_acervo e consultar_repertorio na sua biblioteca. Faça uma grade por ator, ação, ângulo e fase. Separe desenhos consecutivos, poses avulsas, efeitos e cenário. Remova duplicatas da seleção. Rejeite cortes de membros, mãos trocadas, fundos colados, divisórias e halos. Preserve original, origem, finalidade, licença e ressalvas. Use material autorizado e mantenha cada conta separada.

Para uma prancha, use registrar_atlas no perfil completo. Informe imagem, nome, grade [colunas, linhas], categoria e etiquetas. Use fundo=alfa para PNG transparente. Confira o recorte em fundo claro e escuro. selecionar começa em 1. Primeiro valide e confira a ordem. Para registrar, repita com validar_apenas=false e consulte tarefa. Marque ator:Nome e mantenha as células alinhadas, com margem.

Uma guarda em três vistas usa grade [3,1], multiangulo:guarda, vista:1:frente:neutro, vista:2:tres_quartos:direita e vista:3:perfil:esquerda. Ajuste os lados à arte real. Para expressões, use categoria plano, fundo inteiro e inserto:expressao com seis vistas ordenadas de neutro, foco, raiva, dor, surpresa e grito. Para inserto:olho, use neutro, técnica, surpresa, estreitamento e perfil. Falta de vista exige aviso antes da produção."""),

    "ambiente": ("Cenário vivo e continuidade", """Escolha o ambiente pedido e marque horizonte, linha de apoio, ponto de fuga, luz dominante e direção do vento. Fixe duas referências do chão. Separe céu, fundo distante, vegetação, água, atores, sombras, névoa e elementos próximos. Use velocidades diferentes conforme a distância e a massa. Uma árvore inteira ondulando como água denuncia deformação.

Faça o espaço responder por causa e efeito. Na corrida sobre água, alinhe sombra e reflexo ao ator. No passo, abra um anel no ponto de apoio. Permita que a onda continue depois que o pé sai. Na terra, solte poeira e pedras com velocidades e quedas diferentes. Um pássaro pode reagir à detonação. Evite atividade arbitrária atrás do rosto.

No contracampo preserve direção da luz, vento e velocidade da água. Ao longo da montagem, mantenha o relógio do cenário. Para conferir, compare a posição de duas marcas estáveis descontando a câmera. Se paredes e pedras se esticam durante o golpe, isole a camada do ator e proteja o cenário na interpolação.

Em ambiente_anime, use terreno coerente, por exemplo agua, cachoeira ou terra. Em composição manual consulte animar_ambiente e criar_sequencia. Compare o mesmo intervalo com câmera estática e dirigida. Procure movimento interno visível nos dois."""),

    "poderes": ("Origem, trajetória e defesa", """Separe intenção, carga, emissão, deslocamento, contato e dissipação. A luz nasce na mão, olho ou objeto correto. Faça o brilho aparecer no rosto e no tecido vizinhos antes de dominar a tela. Acompanhe posição, escala e direção da fonte a cada pose. Um clarão curto preserva o desenho do impacto. Deixe fumaça ou partículas reagirem depois.

Para o selo use ator:Nome, multiangulo:selo, grade [2,1], vista:1:frente:neutro e vista:2:detalhe:neutro. Marque a mão em cada célula. Em mao:1:0.49:0.58, os últimos números são frações da largura e altura a partir do canto superior esquerdo da célula. Meça o ponto de novo em cada desenho.

Para a investida use três corpos inteiros em preparação, extensão e avanço. Cadastre multiangulo:investida, pico:3, mao:1:u:v, mao:2:u:v e mao:3:u:v com valores numéricos medidos. Vincule tecnica:Nome à mesma técnica principal do efeito, com ator compatível. No efeito, ancora:contato prende a ação ao ponto de toque e ancora:foco serve à defesa envolvente.

Mostre a reação do defensor e volte ao atacante na fase já atingida. Recomeçar o selo quebra a ação. Em caso de técnica ausente, especifique o ator, a vista e o efeito que faltam. Não substitua por um duelo genérico."""),

    "render": ("Do pedido ao MP4 direto", """No perfil anime ou completo, consulte motores_autonomos e o acervo. Em produzir_autonomo, informe prompt com elenco, local, ações e restrições, segundos, formato, semente e validar_apenas=true. Para exigir a guarda, peça três ângulos. Confira motor, elenco, cenario, avisos, fps, quadros e enquadramentos. Se o recorte ou a vista forem inviáveis, pare e descreva o impedimento.

Em plano.tomadas, leia fase, ator, enquadramento, licao, vistas, decupagem e desenhos. A decupagem usa quadros absolutos com fim exclusivo. cortes_internos e exposicoes usam posições locais a partir de zero. Uma sustentada indica que o diretor reconheceu uma pose mantida com deslocamento de câmera. Em orientar_direcao, o ensaio manual usa quadros a partir de 1. Some 1 ao índice local somente ao converter para esse ensaio.

Para o ensaio em baixa resolução, use qualidade=previa e validar_apenas=false. Acompanhe com tarefa até a conclusão. Fixe pedido, referências, proporção e semente nas comparações. Na saída de produção use qualidade=producao. Para medir uma execução nova, use reutilizar=false. Para corrigir parte da sequência, mantenha o cache e use refazer com os números das tomadas que precisam mudar e confira as dependentes. Repetir os mesmos dados pode reproduzir o defeito."""),

    "som": ("Som e montagem", """Monte uma base contínua do local. Em pista separada, marque passos, atrito da roupa, deslocamento de ar, carga, ataque, corpo grave do impacto e cauda. Ajuste a distância e o panorama à posição no quadro. O ar pode chegar antes. Alinhe o início perceptível do impacto ao contato observado. Para o tempo em segundos, divida o índice absoluto de base zero pelo FPS.

Varie textura e intensidade. O mesmo golpe repetido com outra imagem soa mecânico. Diminua brevemente o ambiente antes de um ataque importante e devolva a ambiência na cauda. Preserve a continuidade nas emendas, sem reiniciar todos os sons no corte. Confira em fones, alto-falante do celular e mono. Ouça se o pico satura ou se a fala some.

Siga a preferência de voz do projeto. Confira nomes, pausas e pronúncia trecho a trecho. Nesta instalação use uma faixa autorizada do cliente ou produza sem locução. Em produzir_autonomo, audio_continuo substitui a mistura inteira. Inclua o ambiente e os efeitos na faixa enviada se quiser preservá-los.

Use apenas áudio autorizado. Sincronize legendas com a voz e reserve área segura para a leitura, longe de olhos, mãos, marcas de contato e comandos do celular."""),

    "revisao": ("Fluidez e controle de qualidade", """Assista à velocidade normal. Depois avance quadro a quadro antes e depois dos cortes, do contato e das mudanças de direção. Veja também sem som e com a câmera fixa. O contador de quadros diferentes pode subir com chuva, luz ou ruído mesmo quando o protagonista está congelado.

No resultado de tarefa compare video_final, planos, avaliacao, revisar, bloqueados e liberar_final. Em cadencia, cel e expressao contam intermediários locais aceitos. dis e rife indicam interpolações do quadro. cel_protegida e protegidos registram recusas. Em cache, as contagens podem faltar. Proteja cortes, impacto, cruzamentos, mudança de lado e oclusões. Em caso de dedos duplicados, rostos elásticos ou contorno fantasma, volte às chaves e peça outro desenho de passagem.

Para camera_inconclusiva confira pontos estáveis no fundo. Para mudanca_paleta separe a luz do efeito da cor do personagem. Para ator_inconclusivo marque caixas por ator antes, durante e depois da oclusão. Uma métrica inconclusiva exige inspeção. Registre tempo, quadro, defeito, mudança e resultado.

Entregue primeiro o MP4 direto do MCP com prompt, ferramentas, parâmetros e ressalvas. Identifique o rascunho. Sem saída, informe o bloqueio. Retoque externo só quando solicitado e em versão separada. Para uma nova comparação, corrija o motor e repita o teste."""),

    "estudo": ("Rasengan contra Susanoo no Vale do Fim", """Teste direto do Crossing 0.3.0-beta.11. O pedido foi “Gere uma luta entre Naruto e Sasuke no Vale do Fim com Rasengan e Susanoo”. Produção 16:9, semente 42, reutilizar=false. O MP4 tem 1280 × 720, 7 s, 24 fps, 168 quadros, 11 tomadas e 16 enquadramentos. Os intervalos abaixo incluem as duas pontas.

0–10 • Olhos de Naruto anunciam o alvo.
11–28 • Sasuke em guarda de frente, três quartos e perfil. Cortes em 17 e 22.
29–43 • O detalhe da passada marca o arranque.
44–57 • O acompanhamento lateral de Sasuke fecha a distância.
58–77 • Encontro em 69 e corte para os respingos em 73.
78–88 • O rosto de Naruto antecipa a decisão.
89–102 • Braços e tronco preparam o gesto.
103–118 • Selo frontal e detalhe das mãos a partir de 111.
119–135 • O Rasengan acompanha três poses com 6, 4 e 7 quadros de origem. Um intermediário RIFE entrou nesse intervalo de 17 quadros.
136–147 • O rosto de Sasuke prepara a resposta.
148–167 • Defesa, contraplano conjunto em 156, choque em 158 e recuo.

A exposição mais longa no lançamento caiu de 14 para 7 quadros. A auditoria pediu revisão da câmera nas tomadas 3, 5, 8 e 11, da paleta na 5 e da identificação do ator na 11. Não houve bloqueio. A fluidez artística ainda requer avaliação."""),

    "exercicios": ("O que o diretor aprendeu e como testar", """Diferencie três coisas. O acervo contém desenhos revisados. A rede de ritmo foi treinada com medidas de duração e atividade de 757 trechos de 24 vídeos, com validação em quatro grupos separados por vídeo. As três lições de montagem são exemplos editoriais programados. A rede estima ritmo. Ela não cria arte nem treina os modelos da Meta.

O diretor procura fases consecutivas e papéis compatíveis em leitura, aproximacao e investida_defesa. Reconhece também papéis invertidos. Ajusta cortes internos do trecho combinando o ritmo previsto e as durações de referência, preservando mínimos e duração total. O resultado pode variar com elenco e arte. Confira licao, ritmo_neural, direcao_neural e selecao_neural. Uma biblioteca sem pesos locais pode usar planejamento por regras.

Exercício comum ACAO-01, conforme treinar_direcao().ensaio. Margem de rio, 72 quadros a 24 fps. Preparar em 0, impulsionar em 12, tocar em 30, comprimir em 32, recuar em 37, apoiar em 55 e sair em 71. O ponto de contato é [0.52,0.48]. A água responde em [0.52,0.81] no quadro 33.

A primeira revisão verifica atuação, mãos e contato sem efeitos. A segunda revisão compara câmera fixa e dirigida, água, sombra e som no mesmo relógio. Se faltar arte, entregue a previsão e a lista de lacunas. Para uma revisão real, informe versão, parâmetros, marcas, defeito e trecho corrigido."""),

    "fontes": ("Referências de estudo", """Walt Disney Family Museum • Separação de planos para produzir profundidade em Pinóquio.
https://www.waltdisney.org/blog/machine-imagination-walt-disneys-pinocchio-and-multiplane-camera

Gorō Miyazaki, diário de direção do Studio Ghibli • Planejar a câmera considerando o movimento do personagem.
https://www.ghibli.jp/ged_02/20director/000287.html

泉津井陽一, WEB Anime Style • Diferenças entre panorâmica, acompanhamento, zoom e deslocamento de câmera.
https://animestyle.jp/2016/02/29/9823/

Toshiyuki Inoue, Film Art • Exposição por um, dois ou três quadros, espaçamento, impacto e recuperação.
https://www.filmart.co.jp/pickup/25111/

Animation Mentor • Como sustentar uma pose com movimento residual.
https://www.animationmentor.com/blog/why-all-animators-need-to-master-the-moving-hold/

Deep Animation Video Interpolation in the Wild • Desafios de interpolar linhas e regiões com pouca textura. Referência de pesquisa.
https://arxiv.org/abs/2104.02495

Os tempos de luta e as regras de seleção do Crossing são exemplos locais. Consulte os capítulos independentemente de acesso externo. As fontes servem para estudo e não concedem licença de uso de imagens ou som."""),
}


def consultar(capitulo: Capitulo = "indice") -> dict:
    if capitulo not in ("indice", "completo") and capitulo not in CAPITULOS:
        raise ValueError("Capítulo inexistente. Consulte o índice.")
    out = dict(edicao=EDICAO, titulo="Direção de cenas e fluidez no Crossing")
    if capitulo == "indice":
        out.update(indice={k: v[0] for k,v in CAPITULOS.items()},
                   leitura="Em treinar_direcao, indique capitulo pelo nome da chave ou completo. A consulta não inicia render.")
    else:
        out["capitulos"] = {k: dict(titulo=title, texto=body)
                            for k,(title,body) in CAPITULOS.items() if capitulo in ("completo", k)}
    return out
