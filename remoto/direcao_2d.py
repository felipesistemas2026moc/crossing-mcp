"""Read-only coaching for a single, locked-off two-actor blocking exercise."""
from bisect import bisect_left
from itertools import accumulate
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Frame = Annotated[int, Field(ge=1, le=1800, strict=True)]
Unit = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Modulo = Literal['guia','movimento','anatomia','cenario','coreografia','audio','interpolacao','exemplo']


class Ensaio(BaseModel):
    """Um plano de ataque e defesa com câmera fixa. Quadros do MP4 contados desde 1."""
    model_config=ConfigDict(extra="forbid")
    fps: Literal[24,25,30,50,60]
    apoio: Frame
    guarda: Frame
    contato: Frame
    compressao: Frame
    saida: Frame
    ponto: tuple[Unit,Unit] | None = Field(None, description="Contato em UV [x,y] medido desde o canto superior esquerdo.")
    exposicoes: list[Annotated[int,Field(ge=1,le=600,strict=True)]] | None = Field(
        None,min_length=2,max_length=64,description="Opcional. Quadros por célula da prancha composta, em ordem de leitura.")

    @model_validator(mode='after')
    def limites(self):
        end=sum(self.exposicoes) if self.exposicoes else 30*self.fps
        if max(getattr(self,k) for k in FASES)>end or end>30*self.fps:
            raise ValueError("ENSAIO_TEMPO: use até 30 s e confira a soma das exposições.")
        return self


FASES=('apoio','guarda','contato','compressao','saida')
LICOES={
    'movimento':(
        'Como o corpo ganha e perde velocidade?',
        'Marque a última sola apoiada e o quadril. Abaixe o centro antes de impulsionar. Abra os espaços entre poses na arrancada e encurte na frenagem. Atrase cabelo e tecido um desenho.',
        'Com câmera fixa, acompanhe a sola no piso em avaliar_movimento_2d. No voo trace o arco do quadril até o pouso. Redesenhe a passagem se o corpo volta a subir sem outro impulso.',
        'planejar_movimento','avaliar_movimento_2d'),
    'anatomia':(
        'O rosto, os membros e a roupa continuam reconhecíveis?',
        'Separe referências de frente, perfil e três quartos por ator. Marque olhos, queixo, ombro, cotovelo, punho e dois detalhes do figurino. Compare a mesma vista sob luz equivalente. Desenhe a virada.',
        'Em inspecionar_continuidade_arte use recortes [esquerda, topo, direita, base] por célula e por ator. Veja as poses lado a lado. Preserve o encurtamento por perspectiva. Troque só a célula ruim e reveja as duas vizinhas.',
        'inspecionar_continuidade_arte','reparar_prancha','aplicar_prancha'),
    'cenario':(
        'O chão permanece estável enquanto o ambiente reage?',
        'Fixe dois pontos do piso e a linha do horizonte. Separe fundo, chuva distante, PNGs dos atores, sombras, spray e primeiro plano. Se os corpos se cruzam, desenhe a oclusão no mesmo plano. Mantenha as gotas após a saída.',
        'Oculte os efeitos. As marcas do chão devem continuar alinhadas. Reative o respingo no ponto de apoio e siga os anéis na água. Em rastrear_acao a caixa é [x,y,largura,altura]. Se perder a referência, marque outra faixa.',
        'criar_sequencia','reagir_ambiente','rastrear_acao'),
    'coreografia':(
        'A reação é causada por um contato visível?',
        'Faça o defensor acompanhar o avanço com os olhos e preparar a guarda. Mostre a aproximação, o toque, a compressão dos braços e o recuo do quadril. Só depois inicie a resposta. Preserve o eixo de tela entre cortes.',
        'Desligue som, clarão e tremor. Confira as pontas no quadro anterior e no contato. Se o golpe atravessa a guarda, ajuste os desenhos. Marque transferir_peso=false no ar ou quando a base não é visível.',
        'auditar_continuidade_acao','avaliar_movimento_2d'),
    'audio':(
        'O que se ouve no instante de cada ação?',
        'Separe ambiente, roupa, deslocamento do ar, toque e cauda. O ar pode antecipar a colisão. Alinhe o ataque do impacto ao toque observado, com panorama no ponto de encontro. Varie os sons entre ações e preserve o ambiente contínuo.',
        'Ouça cada camada isolada e depois a mixagem. Complete a deixa com fontes próprias. Em solicitar_revisao marque o evento em segundos do MP4. Confira a origem do transiente. Se o áudio se repetiu em cenas distintas, confira a sincronia de cada uma.',
        'sonorizar_cenas','solicitar_revisao','comparar_revisoes'),
    'interpolacao':(
        'A nova pose melhora a trajetória sem duplicar o traço?',
        'Compare classico e traco na mesma prancha opaca. Oculte poses de teste com diagnosticar_entremeios. Observe erro absoluto, F1 de contornos, linhas extras e nitidez. Compare rosto, dedos e silhueta em tamanho real.',
        'Separe cortes, oclusões, clarões e impactos. Use interpolar_prancha apenas em pares com fluxo confiável e exposição suficiente. Confira o mapa e a duração. Se aparecer outra mão ou contorno duplo, retire o par e peça um desenho de passagem.',
        'consultar_entremeios','diagnosticar_entremeios','interpolar_prancha'),
}


def aula(modulo):
    if modulo=='exemplo':
        return exemplo()
    keys=LICOES if modulo=='guia' else (modulo,)
    return dict(licoes={key:dict(pergunta=LICOES[key][0],pratica=LICOES[key][1],
        verificacao=LICOES[key][2],ferramentas=LICOES[key][3:]) for key in keys},
        exercicio='Use modulo=exemplo para ensaiar uma troca em 48 quadros. Depois informe seus próprios marcos em ensaio. Preserve elenco e cenário pedidos. Com material ausente, informe o que falta.',
        criterio='Reveja o movimento limpo antes dos efeitos e compare a mesma ação. A decisão artística é humana.')


def exemplo():
    # This is a timing exercise, never a measurement of a submitted MP4.
    e=Ensaio(fps=24,apoio=9,guarda=15,contato=21,compressao=23,saida=33,
             ponto=(.53,.42),exposicoes=[2]*9+[1]*4+[2]*9+[4]*2)
    marcas=[]
    for q,hip,hand,guard in [(15,.30,.37,.56),(19,.32,.44,.54),(20,.34,.49,.53),
                              (21,.36,.53,.53),(23,.37,.55,.55),(33,.32,.41,.57)]:
        marcas.append(dict(ator='A',quadro=q,altura=.76,ancoras=dict(quadril=[hip,.59],
                      sola_esq=[.21,.90],sola_dir=[.42,.90],punho=[hand,.42])))
        marcas.append(dict(ator='B',quadro=q,altura=.78,guarda=True,
                      ancoras=dict(quadril=[.66 if q<23 else .69,.6],braco=[guard,.42])))
    return dict(origem='Exemplo numérico fictício de ataque apoiado. Substitua as marcas pelas da nova tomada.',
        grade=[6,4],quadros=48,ensaio=e.model_dump(mode='json'),
        desenho=['1–8. A mede a distância. B acompanha o olhar.',
                 '9–14. A firma a sola e gira o quadril. B eleva os antebraços.',
                 '15–20. A acelera. A guarda já está na trajetória e ainda há espaço entre as pontas.',
                 '21–22. Primeiro contato. Mantenha a leitura da silhueta.',
                 '23–32. B absorve o golpe. Mostre o peso chegando ao quadril.',
                 '33–48. A se afasta. B recupera a base. Roupa e água continuam em movimento.'],
        auditar_continuidade_acao=dict(marcas=marcas,impactos=[dict(quadro=21,ator='A',ancora='punho',
                                        outro='B',oposta='braco',bloqueio=True,quadro_efeito=21)],fps=24),
        teste='Execute auditar_continuidade_acao com os argumentos acima. Mude guarda para false em B no quadro 21 e compare o aviso com a primeira execução. Não envie dados fictícios como medição.')


def preparar(e):
    """Map one-based drawing marks to a zero-based sound clock and atlas protections."""
    q={k:getattr(e,k) for k in FASES}
    sec={k:round((v-1)/e.fps,7) for k,v in q.items()}
    issues=[]
    if e.apoio>=e.contato:
        issues.append('Mostre o apoio ou impulso antes do golpe.')
    if e.guarda>=e.contato:
        issues.append('Antecipe a guarda do defensor para antes do contato.')
    if not e.contato<e.compressao<e.saida:
        issues.append('Separe contato, absorção do golpe e saída nessa ordem.')
    end=sum(e.exposicoes) if e.exposicoes else 30*e.fps
    frames=sorted(set(q.values())|{max(1,e.contato-1),min(end,e.contato+1)})
    plan=dict(quadros=q,segundos=sec,amostrar=[round((i-1)/e.fps,7) for i in frames],
              correcoes=issues,origem='Marcas declaradas de um plano único. Verifique a posição em cada desenho.',
              limites='A ordem temporal sozinha não confirma contato, anatomia ou som. Nenhum desenho é gerado ou aprovado.')
    if e.exposicoes:
        ends=list(accumulate(e.exposicoes))
        cells={k:bisect_left(ends,v)+1 for k,v in q.items()}
        if cells['contato']==cells['compressao']:
            issues.append('Desenhe uma pose própria para a compressão.')
        if cells['contato']==cells['guarda']:
            issues.append('Separe o desenho de guarda do contato.')
        for name in ('guarda','contato','compressao'):
            if q[name]>1 and q[name]-1 not in ends:
                issues.append(f'A marca de {name} cai no meio da exposição. Confira o primeiro quadro visível do desenho.')
        hits=sorted({cells['contato'],cells['compressao']})
        locked=sorted({i for c in hits for i in (c-1,c) if 1<=i<len(ends)})
        plan.update(celulas=cells,quadros_planejados=ends[-1],impactos=hits,proteger=locked,
                    exposicao_suficiente=[i for i,h in enumerate(e.exposicoes[:-1],1) if h>=2 and i not in locked],
                    interpolacao='Os pares com exposição suficiente ainda exigem verificação de fluxo, cortes e oclusões. Proteja também os limites reais da tomada.')
    if not issues and e.ponto is not None:
        plan['deixa_provisoria']=dict(cena=1,quadro=e.contato-1,x=e.ponto[0],evento='bloqueio')
        plan['gatilho_provisorio']=dict(segundo=sec['contato'],tipo='bloqueio',superficie='ar',ponto=e.ponto)
    return plan


def conferir(e,report):
    """Keep observations separate from the artist's declared intent."""
    plan=preparar(e)
    if abs(e.fps-report['fps'])>.001 or max(plan['quadros'].values())>report['quadros_total']:
        raise ValueError('ENSAIO_VIDEO: confira FPS e quadros do arquivo final.')
    if e.exposicoes and sum(e.exposicoes)!=report['quadros_total']:
        raise ValueError('ENSAIO_VIDEO: exposições e duração do MP4 divergem.')
    tolerance=.49/e.fps
    missing=[k for k,s in plan['segundos'].items()
             if not any(abs(s-t)<tolerance for t in report['amostras_s'])]
    sync=next((item for item in report['audio'].get('sincronia',[])
               if abs(item['evento_s']-plan['segundos']['contato'])<.0001),None)
    return dict(marcas_declaradas=plan['quadros'],ordem_e_exposicao=plan['correcoes'],
                sem_amostra_exata=missing,ataque_proximo=sync,
                leitura='Compare guarda, aproximação, primeiro toque, compressão e recuperação nas amostras disponíveis. Marcas e efeitos declarados precisam de confirmação visual. Um transiente não identifica a fonte do som.')


def orientar_relatorio(report):
    tips=[]
    rehearsal=report.get('ensaio') or {}
    tips.extend(rehearsal.get('ordem_e_exposicao',[]))
    if rehearsal.get('sem_amostra_exata') or report.get('parcial'):
        tips.append('Amostragem incompleta. Peça a janela que contém a aproximação, o toque e a saída.')
    movement=report.get('movimento',{})
    n=movement.get('pares_distintos',0)-report.get('possiveis_cortes',0)
    if n<=0 or movement.get('pares_estimados',0)<n*.5:
        tips.append('Sem referência suficiente para medir o movimento. Marque os atores manualmente e confira o fundo separado.')
    audio=report.get('audio',{})
    if audio.get('estado')!='medido':
        tips.append('Som indisponível ou silencioso. Para avaliar sincronia, envie o MP4 com áudio em video_revisao.')
    elif not audio.get('sincronia'):
        tips.append('Há áudio sem evento marcado. Informe o primeiro toque para medir o desvio.')
    elif any(x['estado']!='próximo' for x in audio['sincronia']):
        tips.append('Confira a entrada de cada efeito em relação ao contato. Ouça o ataque isolado.')
    tips.extend(report.get('comparacao',{}).get('alertas',[]))
    return dict(rever=tips,leitura='Triagem do relatório existente. Não substitui a leitura visual das poses.')
