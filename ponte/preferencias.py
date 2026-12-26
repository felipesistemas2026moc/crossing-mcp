"""Preferências por coleção. Uma aprovação por projeto, reversível, sem treinamento de pesos."""
from collections import Counter
import json,re,statistics
import filme as f

def carregar(colecao):
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,39}',colecao):raise ValueError('Nome de coleção inválido.')
    p=f.pasta('preferencias')/(colecao+'.json')
    if p.resolve()!=p or (p.exists() and p.stat().st_size>512*1024):raise ValueError('Coleção inválida.')
    return p,json.loads(p.read_bytes()) if p.exists() else {}

def resumir(dados):
    registros=[r for r in reversed(list(dados.values())) if r.get('nota',5)>=4]
    campos=('cor','look','formato','luz','transicao','movimento','genero','voz','interpretacao','volume_trilha')
    out={}
    for k in campos:
        contagem=Counter(r[k] for r in registros if r.get(k) is not None)
        if contagem:out[k]=contagem.most_common(1)[0][0]
    if registros:out['tempo']=round(statistics.median(r['tempo'] for r in registros),2)
    return out

def memoria(colecao='principal',acao='consultar',projeto=None,nota=None):
    from tarefas import gravar,reservar
    if acao=='avaliar' and (type(nota)!=int or not 1<=nota<=5):raise ValueError('Informe uma nota inteira de 1 a 5.')
    if acao not in ('consultar','aprovar','retirar','avaliar'):raise ValueError('Ação inválida.')
    if acao!='consultar' and not projeto:raise ValueError('Informe o projeto.')
    if acao=='consultar':_,dados=carregar(colecao)
    else:
        with (f.pasta('preferencias')/'memoria.lock').open('a+b') as lock:
            reservar(lock,lambda:False)
            p,dados=carregar(colecao)
            if acao in ('aprovar','avaliar'):
                plano=f.abrir(projeto)[0]
                extra=f.contexto(projeto)
                def comum(k,cenas):
                    valores=[getattr(c,k) for c in cenas]
                    return Counter(valores).most_common(1)[0][0] if valores else None
                dados.pop(projeto,None)
                dados[projeto]=dict(nota=nota if acao=='avaliar' else 5,cor=plano.cor,look=plano.look,formato=plano.formato,
                    luz=comum('luz',plano.cenas),transicao=comum('transicao',plano.cenas[:-1]),
                    movimento=comum('movimento',plano.cenas),tempo=plano.resumo()['duracao']/len(plano.cenas),
                    volume_trilha=plano.volume_trilha if plano.trilha else None,
                    **{k:extra.get(k) for k in ('voz','interpretacao','genero')})
            else:dados.pop(projeto,None)
            if len(dados)>500:raise ValueError('A coleção já possui 500 aprovações. Escolha outra ou retire uma aprovação.')
            gravar(p,dados)
    return dict(colecao=colecao,aprovacoes=sum(r.get('nota',5)>=4 for r in dados.values()),notas={k:r.get('nota',5) for k,r in dados.items()},projetos=list(dados)[::-1],preferencias=resumir(dados),
                criterio='Escolhas mais frequentes, desempate pelo mais recente e mediana de duração por cena. Somente aprovações e notas 4 e 5.')

def combinar(opts):
    import direcao,midia
    mem=memoria(opts['colecao'])['preferencias'] if opts.get('colecao') else {}
    estilo=opts.get('estilo')
    genero=opts.get('genero') or mem.get('genero') or 'cinema'
    perfil=direcao.perfil(genero,estilo)
    if not estilo and not opts.get('genero'):
        perfil.update({k:v for k,v in mem.items() if k in ('look','cor','luz','transicao','tempo','interpretacao')})
        mov=mem.get('movimento')
        if mov and mov!='manual':perfil['movimentos']=[mov]+[m for m in perfil['movimentos'] if m!=mov]
    voz=opts.get('voz') or perfil.get('voz') or mem.get('voz')
    if opts.get('audio_narracao'):voz=None
    if voz and not opts.get('voz') and not perfil.get('voz') and not any(voz.casefold() in v.casefold() for v in midia.vozes()):
        raise ValueError('A voz aprendida não está disponível. Informe uma voz do catálogo.')
    perfil.update(voz=voz,interpretacao=opts.get('interpretacao') or (perfil['interpretacao'] if estilo else mem.get('interpretacao','automatico')),
                  volume_trilha=mem.get('volume_trilha',.2),formato=opts.get('formato') or mem.get('formato','vertical' if genero=='redes_sociais' else 'horizontal'))
    return perfil
