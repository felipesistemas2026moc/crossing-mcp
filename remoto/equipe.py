"""Coordenação de produção. Cada integrante autorizado conserva o próprio espaço."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
import caderno_direcao

META="https://agent.meta.ai"
AULA=(
    "Treino de direção 2D. Produza primeiro um ensaio de 2 a 4 segundos com personagens próprios ou material fornecido. "
    "Desenhe a cena inteira, com poses consecutivas de preparação, contato, reação e recuperação. "
    "A 24 fps, um desenho a cada um, dois ou três quadros equivale a 24, 12 ou 8 desenhos por segundo por camada. "
    "Varie o intervalo e a distância entre poses. Reserve mais desenhos para mudanças de direção. Proteja contatos e cortes. "
    "Diferencie pausas dramáticas de repetição acidental. Separe os dois atores e preserve os lados da tela. "
    "Marque em que quadro a mão ou o pé chega ao alvo, quando o ambiente reage e quando o corpo recupera o apoio. "
    "Marque as pausas intencionais e os cortes reais. Movimento da câmera ou de um brilho sozinho não prova atuação. "
    "Verifique a prévia e os contatos. Use auditar_anime e solicitar_revisao com os trechos e as dúvidas. "
    "Aguarde o parecer em consultar_revisao. Refaça o trecho reprovado e compare as revisões antes de ampliar."
)
FUNCOES={
  1:"Faça as poses de ataque e defesa e preserve rosto, roupa e proporções do elenco entre planos.",
  2:"Faça a reação do cenário, da iluminação e da água ao golpe. Compare uma versão com câmera fixa com a versão dirigida."
}

def ensaio():
    """Mesmo relógio e ponto de contato para as duas equipes. Sem copiar arquivos privados."""
    return dict(id='ACAO-01',fps=24,quadros=72,origem_quadro=0,formato='horizontal',
                local='Margem de rio ao entardecer, vento da esquerda para a direita.',
                acao='Ataque da esquerda, bloqueio pela direita sobre a água rasa e recuperação.',
                batidas=dict(preparar=0,impulso=12,contato=30,compressao=32,recuo=37,apoio=55,saida=71),
                ponto_contato=[.52,.48],resposta_agua=[.52,.81],
                ambiente=dict(vento=.48,vegetacao_ate=.39,reflexo=.68,linha_agua=.74,folhas=.24,
                    impactos=[dict(segundo=1.25,tipo='luz',ponto=[.52,.48],intensidade=.5),
                              dict(segundo=1.375,tipo='agua',ponto=[.52,.81],intensidade=.82)]),
                aprovacao='Mostre quadros 12, 28, 30, 32, 37, 55 e 71. Informe o erro observado por ator e compare as versões.')

def endereco(family):
    return hashlib.sha256(family.encode('ascii')).hexdigest()

def membros(root,acl):
    """Somente concessões OAuth vigentes. Nunca infira a função pelo nome declarado."""
    dbfile=root/"autorizacoes"/"acesso.sqlite3"
    if not dbfile.is_file() or dbfile.resolve()!=dbfile:return {}
    allowed={}
    for role,path in ((1,acl),(2,acl.with_name('producao2.id'))):
        if path.is_file() and path.resolve()==path and path.stat().st_nlink==1:
            digest=path.read_text("ascii").strip()
            if re.fullmatch("[a-f0-9]{64}",digest):allowed.setdefault(digest,role)
    with closing(sqlite3.connect(dbfile.as_uri()+"?mode=ro",uri=True,timeout=5)) as db:
        rows=db.execute("""SELECT DISTINCT c.familia FROM conexoes c JOIN itens i USING(familia)
              WHERE c.origem=? AND i.tipo IN ('acesso','renovar') AND i.ate>?""",(META,int(time.time())))
        out={}
        for (family,) in rows:
            if not re.fullmatch("[a-f0-9]{40}",family):continue
            role=allowed.get(endereco(family))
            if role:out[family]=role
        return out

def pauta(home):
    """Criação exclusiva. Nunca substitua uma proposta já em execução."""
    folder=home/'direcao'
    if folder.resolve()!=folder:raise ValueError('OFICINA_CAIXA')
    folder.mkdir(mode=0o700,exist_ok=True,parents=True)
    path=folder/'pauta.json'
    if path.exists():return
    doc=dict(revisao=1,recado=FUNCOES[2],conversa=dict(id="ANIME-B-01",
            titulo="Animação de ambiente e reação",mensagem=FUNCOES[2]+" "+AULA))
    import os,tempfile
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:
        tmp.write(json.dumps(doc,ensure_ascii=False).encode())
    try:
        os.link(tmp.name,path)
    except FileExistsError:pass
    finally:Path(tmp.name).unlink(missing_ok=True)

def aula_montagem():
    """Anonymized shot notes measured in the seven-second director exercise."""
    from licoes_anime import EXEMPLOS
    # Durations are observed values. Editorial targets remain in EXEMPLOS.
    measured=(11,18,15,14,20,11,14,16,17,12,20)
    cuts={2:[6,11],5:[15],8:[8],11:[8]}
    clock=0
    shots=[]
    for phrase,steps in EXEMPLOS.items():
        for step in steps:
            i=len(shots)+1
            n=measured[i-1]
            shots.append(dict(plano=i,exemplo=phrase,ator='AB'[step.papel],fase=step.fase,
                              inicio=clock,quadros=n,cortes_locais=cuts.get(i,[]),objetivo=step.objetivo))
            clock+=n
    return dict(fps=24,quadros=clock,origem_quadro=0,planos=shots,
                enquadramentos=sum(1+len(p['cortes_locais']) for p in shots),
                uso='Exemplo medido de montagem, com ressalvas de revisão. Adapte os intervalos ao movimento e à arte disponível.',
                exemplo='A investe contra a defesa de B. Mostre a guarda de B de frente, três quartos e perfil. Sustente o selo e mova a câmera até o detalhe das mãos.',
                lancamento=dict(inicio=119,exposicoes_fonte=[6,4,7],intermediarios=1,
                    objetivo='Preparar, estender e avançar. Acompanhe a mão com o efeito nas três poses.'),
                contatos=[69,158],rever=[3,5,8,11],
                verificar='Use produzir_autonomo com validar_apenas=true. Em plano.tomadas, compare licao, decupagem e desenhos. Depois compare a cadencia e os alertas em tarefa. Uma câmera ativa pode esconder uma pose travada.')


def treinar_direcao(capitulo:caderno_direcao.Capitulo="indice")->dict:
    """Consulte o caderno de direção, a tarefa e os exemplos. Use capitulo='completo' ou uma chave do índice.
    Leitura da equipe autorizada. Não inicia render nem treina pesos do modelo da Meta."""
    import oficina_remota as oficina
    home,key=oficina.grant()
    role=1 if oficina.editor(key) else 2
    caderno=caderno_direcao.consultar(capitulo)
    if capitulo!="indice":
        return dict(equipe=role,responsabilidade=FUNCOES[role],caderno=caderno)
    return dict(equipe=role,responsabilidade=FUNCOES[role],exercicio=AULA,ensaio=ensaio(),montagem=aula_montagem(),
                caderno=caderno,
                conversa=oficina.caixa_de_arte(quantidade=1).get("canal"),
                passos=["ler_conversa","orientar_direcao","consultar_repertorio",
                        "montar_acao_anime ou criar_sequencia","animar_ambiente",
                        "Em criar_sequencia, para poderes, consulte catalogo_cenas e valide dirigir_tecnica antes de salvar.","previa",
                        "exportar com rascunho=true","auditar_anime com caixas por ator",
                        "solicitar_revisao","consultar_revisao","comparar_revisoes","exportar_anime_revisado"],
                cooperacao_cpu="Teste opcional, sem mídia. Em perfil anime ou completo consulte receber_lote_cpu e devolva números por entregar_lote_cpu. Sem acesso de sistema. Para sequências use catalogo_coreografias e transferir_coreografia.",
                tecnica=dict(reuso="Marque funcao_gesto nas peças de cada ator, use o mesmo gesto com outro elenco. Exija partes indispensáveis, por exemplo olhos e indicador. Avise se faltar arte.",
                    comparacao="Compare o mesmo movimento com dois elencos. Preserve duração, fundo, som e câmera. Confira a atuação de cada um antes de incluir os efeitos.",
                    revisao="Se usar cortes automáticos, numere também os planos internos. Marque os dois atores no plano aberto."),
                requisitos=["identidade e silhueta estáveis","contato verificável",
                    "reação do fundo com origem no impacto","sem retorno de pose ou mudança de lado sem transição"],
                limites="Contribua na sua própria biblioteca. A direção revisa cada envio. Nenhum anexo é repassado automaticamente.")
