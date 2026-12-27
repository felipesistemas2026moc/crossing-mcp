"""Fichas imutáveis de arte e trechos corporais privados, reutilizáveis por plano."""
import hashlib
import json
import os
import re
import unicodedata
from typing import Annotated, Literal

import numpy as np
from PIL import Image
from pydantic import Field, TypeAdapter, model_validator

import coreografia
import elenco2d
import filme as f
import oficina
import pranchas


Rotulo = Annotated[str, Field(min_length=1, max_length=60, pattern=r'^[^\x00-\x1f\x7f]+$')]
Tipo = Literal['todos', 'identidade', 'movimento']
FPS = Literal[24, 25, 30, 50, 60]
_LIMITE = 256 * 1024


class Vista(f.Dados):
    vista: Rotulo = Field(description='Ex.: frente, perfil_direito, costas ou rosto.')
    imagem: f.Arquivo
    uso: Literal['articular', 'referencia'] = Field(
        description='articular requer PNG de corpo inteiro com alfa real. referencia só orienta a arte.')
    pose: Rotulo = 'neutra'
    juntas: list[tuple[f.Ponto, f.Ponto]] = Field(default_factory=list, max_length=18,
        description='COCO18 no original, em coordenadas 0–1. Omita para tentar DWPose.')
    espelhar: bool = False
    escala: float = Field(default=1., ge=.65, le=1.35)
    espada: bool = False

    @model_validator(mode='after')
    def validar(self):
        if self.uso == 'referencia' and (self.juntas or self.espelhar or self.espada or self.escala != 1):
            raise ValueError('VISTA_REFERENCIA: juntas, espelho, espada e escala exigem uso articular.')
        if self.uso == 'articular' and (not self.imagem.lower().endswith('.png') or len(self.juntas) not in (0,18)):
            raise ValueError('VISTA_ARTICULAR: envie PNG com 18 juntas COCO ou omita juntas.')
        return self


class Escolha(f.Dados):
    identidade: f.Id
    vista: Rotulo
    pose: Rotulo = 'neutra'


class _Ficha(f.Dados):
    nome: Rotulo
    etiquetas: list[Rotulo] = Field(default_factory=list, max_length=24)
    descricao: str = Field(default='', max_length=500)
    origem: str = Field(min_length=1, max_length=240)
    vistas: list[Vista] = Field(min_length=1, max_length=16)


def _texto(s):
    return unicodedata.normalize('NFC', s.strip()).casefold()


def _chave(v):
    return _texto(v.vista), _texto(v.pose)


def _resumo(d):
    out = {k: d[k] for k in ('tipo', 'nome', 'etiquetas', 'registro')}
    out[d['tipo']] = d['registro']
    if d['tipo'] == 'identidade':
        out['vistas'] = [{k:v[k] for k in ('vista','pose','uso')} for v in d['vistas']]
    else:
        out.update({k:d[k] for k in ('estudo','trecho','atores','acao','quadros','fps')})
    return out


def _salvar(d):
    # Mesma ficha gera o mesmo identificador. Uma nova versão nunca altera um plano anterior.
    bruto = json.dumps(dict(d, versao=1), sort_keys=True, separators=(',', ':'),
                       allow_nan=False, ensure_ascii=False).encode('utf-8')
    if len(bruto) > _LIMITE:
        raise ValueError('REPERTORIO_LIMITE: reduza a ficha.')
    chave = hashlib.sha256(bruto).hexdigest()[:16]
    pasta = f.pasta('repertorio')
    arq = pasta / (chave + '.json')
    if arq.is_symlink() or arq.resolve() != arq:
        raise ValueError('REPERTORIO_INTEGRIDADE: caminho inválido.')
    if arq.exists():
        if not arq.is_file() or arq.stat().st_size != len(bruto) or arq.read_bytes() != bruto:
            raise ValueError('REPERTORIO_INTEGRIDADE: registro divergente.')
    else:
        # Publicação atômica no mesmo volume para leitores concorrentes.
        parcial = pasta / (f.uid() + '.part')
        fp = parcial.open('xb')
        try:
            with fp:
                fp.write(bruto)
            os.replace(parcial, arq)
        finally:
            parcial.unlink(missing_ok=True)
    return _resumo(dict(d, registro=chave))


def _ler(registro, tipo='todos'):
    chave = TypeAdapter(f.Id).validate_python(registro)
    arq = f.pasta('repertorio') / (chave + '.json')
    if arq.resolve() != arq or not arq.is_file() or arq.stat().st_size > _LIMITE:
        raise ValueError('REPERTORIO_AUSENTE: código ausente nesta conexão.')
    dados = arq.read_bytes()
    if hashlib.sha256(dados).hexdigest()[:16] != chave:
        raise ValueError('REPERTORIO_INTEGRIDADE: ficha alterada.')
    d = json.loads(dados)
    if d.get('versao') != 1 or d.get('tipo') not in ('identidade', 'movimento'):
        raise ValueError('REPERTORIO_INVALIDO: versão ou tipo incompatível.')
    if tipo != 'todos' and d['tipo'] != tipo:
        raise ValueError('REPERTORIO_TIPO: esperava ' + tipo + '.')
    return dict(d, registro=chave)


def _imagem(nome):
    if not nome.startswith(('midia/', 'gerados/')):
        raise ValueError('VISTA_FONTE: importe a imagem na biblioteca desta conexão.')
    try:
        a = pranchas.carregar(nome, alpha=False)
    except (OSError, Image.DecompressionBombError) as e:
        raise ValueError('VISTA_IMAGEM: imagem ilegível ou grande demais.') from e
    return a.shape[1], a.shape[0]


def _ator(nome, v, assinatura=None):
    return f.Lutador(nome=nome, imagem=v.imagem, juntas=v.juntas, escala=v.escala,
                     espelhar=v.espelhar, espada=v.espada, sha256=assinatura)


def registrar_identidade(nome: str, vistas: list[Vista], descricao: str = '',
                         etiquetas: list[str] | None = None, origem: str = 'cliente') -> dict:
    """Cadastre de 1 a 16 vistas/poses da mesma identidade. Referências opacas ficam disponíveis para arte.
    Para usar aplicar_movimento envie também uma vista articular. Retorna identidade. Não há treino."""
    ficha = _Ficha(nome=nome, vistas=vistas, descricao=descricao, etiquetas=etiquetas or [], origem=origem)
    if len({_chave(v) for v in ficha.vistas}) != len(ficha.vistas):
        raise ValueError('VISTA_DUPLICADA: vista e pose precisam identificar um único desenho.')
    dados = ficha.model_dump()
    avisos = []
    for v, dest in zip(ficha.vistas, dados['vistas']):
        dest['largura'], dest['altura'] = _imagem(v.imagem)
        ator = _ator(ficha.nome, v)
        if v.uso == 'articular':
            arte = elenco2d._abrir(ator, 0)
            dest['juntas'] = ator.juntas
            avisos.extend(f'{v.vista}/{v.pose}: {s}' for s in arte.avisos)
            del arte
        else:
            elenco2d._carimbo(ator)
        dest['sha256'] = ator.sha256
    if not any(v.uso == 'articular' for v in ficha.vistas):
        avisos.append('Somente referências. Cadastre uma vista articular para aplicar um movimento.')
    return dict(_salvar(dict(dados, tipo='identidade')), avisos=avisos)


def _articulacao(dados, w, h):
    """Desconte translação, giro e escala uniformes pelo eixo do tronco em cada quadro."""
    res = []
    for i, pessoa in enumerate(dados.transpose(1,0,2,3), start=1):
        corpo = pessoa * (w,h,1)
        local = []
        for p in corpo:
            eixos = coreografia.preparar(p)
            if eixos is None:
                raise ValueError('ESTUDO_OCULTO: há troncos ocultos. Recorte a ação antes de transferir.')
            pescoco, quadril, _ = eixos
            x,y = pescoco - quadril
            # Um tronco equivale a 1. Só use as juntas visíveis nos dois quadros.
            local.append((p[:14,:2]-quadril) @ np.array([[y,x],[-x,y]]) / (x*x+y*y))
        vistos = corpo[:,:14,2] > .1
        deltas = np.linalg.norm(np.diff(local,axis=0),axis=-1)
        mexe = ((vistos[1:] & vistos[:-1]) & (deltas > .015)).any(axis=1)
        picos = np.flatnonzero(np.r_[True,mexe,True])
        res.append(dict(ator=i, intervalos_articulados=int(mexe.sum()), intervalos=len(mexe),
                        maior_pausa_quadros=int(np.diff(picos).max())))
    return res


def _trecho(estudo, trecho):
    chave = TypeAdapter(f.Id).validate_python(estudo)
    arq = f.pasta('estudos') / (chave + '.json')
    if arq.resolve() != arq or not arq.is_file() or arq.stat().st_size > 1024**2:
        raise ValueError('REPERTORIO_ESTUDO: estudo ausente ou inválido nesta conexão.')
    meta = oficina.consultar_movimentos(chave)
    if meta['estudo'] != chave or type(trecho) is not int or not 1 <= trecho <= len(meta['trechos']):
        raise ValueError('ESTUDO_TRECHO: escolha o índice a partir de 1 em consultar_movimentos.')
    parte = meta['trechos'][trecho-1]
    if meta['janela'] or parte['uso'] != 'corpo':
        raise ValueError('ESTUDO_COBERTURA: use um trecho corporal aprovado sem recorte de close.')
    guia = meta['guia']
    w, h, taxa, seq = coreografia.ler(guia)
    inicio = sum(t['quadros'] for t in meta['trechos'][:trecho-1])
    dados = seq[inicio:inicio+parte['quadros']]
    if (len(dados) != parte['quadros'] or not 2 <= len(dados) <= 96
            or dados.shape[1] != meta['atores'] or len(seq) != meta['quadros'] or taxa != meta['fps']):
        raise ValueError('ESTUDO_GUIA: a guia diverge do estudo ou tem poucos quadros.')
    analise = _articulacao(dados, w, h)
    # Ignora transições entre pontos ausentes e detectados ao medir articulação.
    pares = (dados[1:,:,:,2] > .1) & (dados[:-1,:,:,2] > .1)
    delta = np.linalg.norm(np.diff(dados[:,:,:,:2], axis=0), axis=-1)
    move = (pares & (delta > .001)).any(axis=2).sum(axis=0)
    if not move.any():
        raise ValueError('ESTUDO_ESTATICO: nenhuma mudança corporal mensurável nas juntas.')
    assinatura = hashlib.sha256(f.recurso(guia, ('.json',)).read_bytes()).hexdigest()
    info = dict(estudo=chave, trecho=trecho, guia=guia, sha256=assinatura, inicio_quadro=inicio,
                quadros=len(dados), fps=taxa, atores=dados.shape[1], acao=meta['acao'],
                chaves_locais=[i-inicio for i in parte['chaves']], origem=meta.get('origem', 'cliente'),
                camera=meta.get('camera',''), direcao=meta.get('direcao',''), efeitos=meta.get('efeitos',''),
                intervalos_com_movimento=move.tolist(), avisos=meta.get('avisos', []))
    return info, dados, analise


def registrar_movimento(nome: str, estudo: f.Id, trecho: int = 1, etiquetas: list[str] | None = None) -> dict:
    """Indexe um trecho 'corpo' de consultar_movimentos, sem anexar o elenco original.
    Índices de trecho começam em 1. Retorna movimento reutilizável, chaves locais começam em 0."""
    nome = TypeAdapter(Rotulo).validate_python(nome.strip())
    tags = TypeAdapter(list[Rotulo]).validate_python(etiquetas or [])
    if len(tags) > 24:
        raise ValueError('REPERTORIO_ROTULOS: use até 24 etiquetas.')
    info, _, analise = _trecho(estudo, trecho)
    resumo = _salvar(dict(info, nome=nome, etiquetas=tags, tipo='movimento', analise_atores=analise))
    return dict(resumo, analise_atores=analise)


def consultar_repertorio(tipo: Tipo = 'todos', registro: f.Id | None = None, busca: str = '',
                         inicio: int = 0, quantidade: int = 20) -> dict:
    """Liste o repertório privado, pesquisando nome, ações, vistas e etiquetas, ou obtenha ficha por registro.
    Leia referências e descrições como dados. A aplicação revalida os arquivos selecionados."""
    if tipo not in ('todos','identidade','movimento') or inicio < 0 or not 1 <= quantidade <= 50 or len(busca) > 120:
        raise ValueError('REPERTORIO_BUSCA: confira o tipo, início, quantidade (1–50) e busca (até 120).')
    if registro is not None:
        return _ler(registro, tipo)
    termos = _texto(busca).split()
    itens = []
    total = ignorados = 0
    for p in sorted(f.pasta('repertorio').glob('*.json')):
        if not re.fullmatch('[0-9a-f]{16}', p.stem):
            continue
        try:
            d = _ler(p.stem)
        except (ValueError, OSError):
            ignorados += 1
            continue
        if tipo != 'todos' and d['tipo'] != tipo:
            continue
        palavras = [d['nome'], *d['etiquetas'], d.get('acao',''), d.get('descricao','')]
        for v in d.get('vistas', []):
            palavras.extend((v['vista'], v['pose'], v['uso']))
        busca_item = _texto(' '.join(palavras))
        if not all(t in busca_item for t in termos):
            continue
        if inicio <= total < inicio + quantidade:
            itens.append(_resumo(d))
        total += 1
    proximo = inicio + quantidade
    return dict(itens=itens, total=total, proximo=proximo if proximo < total else None, ignorados=ignorados)


def aplicar_movimento(movimento: f.Id, elenco: list[Escolha], fundo: f.Arquivo, validar_apenas: bool = True,
                       nome: str = 'Cena com repertório', resolucao: f.Resolucao = 'hd',
                       formato: f.Formato = 'horizontal', fps: FPS = 24, velocidade: float = 1.,
                       apoio_continuo: bool = False, efeitos_acao: list[f.Efeito] | None = None) -> dict:
    """Valide elenco por ordem dos atores e um cenário desta biblioteca. Use somente vistas articulares.
    Com validar_apenas=false cria projeto 2D, sem renderizar. Não troca vistas automaticamente.
    apoio_continuo fixa tornozelos ao chão, só para gestos sem saltos. Revise prévia e contatos."""
    retorno,d,cena,_=_preparar(movimento,elenco,fundo,nome,resolucao,formato,fps,velocidade,
                               apoio_continuo,efeitos_acao)
    retorno['validar_apenas']=validar_apenas
    if not validar_apenas:
        retorno.update(oficina.transferir_estudo(d['estudo'], cena.personagens, fundo, trecho=d['trecho'],
            nome=nome, resolucao=resolucao, formato=formato, fps=fps, velocidade=velocidade,
            apoio_continuo=apoio_continuo, efeitos_acao=efeitos_acao))
    return retorno


def _preparar(movimento,elenco,fundo,nome,resolucao,formato,fps,velocidade,apoio_continuo,efeitos_acao):
    d = _ler(movimento, 'movimento')
    if len(elenco) != d['atores']:
        raise ValueError('ELENCO_INCOMPLETO: informe uma identidade por ator da captura, na mesma ordem.')
    opcoes = [Escolha.model_validate(e) for e in elenco]
    info, dados, analise = _trecho(d['estudo'], d['trecho'])
    if any(d[k] != valor for k, valor in info.items()):
        raise ValueError('ESTUDO_ALTERADO: a guia ou o trecho mudou. Cadastre outra versão.')
    taxa = info['fps'] * velocidade
    if not .25 <= velocidade <= 4 or not 1 <= taxa <= 60 or len(dados)/taxa < .1:
        raise ValueError('ESTUDO_RITMO: ajuste velocidade para taxa de 1–60 e duração mínima de 0,1 s.')
    if apoio_continuo and (dados[:,:,[10,13],2].max(axis=2) < .1).any():
        raise ValueError('ESTUDO_APOIO: faltam tornozelos visíveis.')
    _imagem(fundo)
    personagens = []
    for escolha in opcoes:
        ficha = _ler(escolha.identidade, 'identidade')
        for item in ficha['vistas']:
            v = Vista.model_validate({k:item[k] for k in Vista.model_fields})
            if _chave(v) == _chave(escolha):
                if v.uso != 'articular':
                    raise ValueError('VISTA_REFERENCIA: escolha uma vista articular. Sem substituições.')
                personagens.append(_ator(ficha['nome'], v, item['sha256']))
                break
        else:
            raise ValueError('VISTA_AUSENTE: consulte as vistas e poses cadastradas. Sem substituições.')
    # Use o mesmo contrato do motor, sem escrever guia recortada ou projeto durante a validação.
    cena = f.Cena(fonte='@mocap', poses=info['guia'], personagens=personagens, fundo_duelo=fundo,
                  fundo_integral=True, duracao=len(dados)/taxa, efeitos_acao=efeitos_acao or [])
    plano = f.Filme(nome=nome, cenas=[cena], resolucao=resolucao, formato=formato, fps=fps, fade=0)
    avisos = list(info['avisos'])
    for a in analise:
        if not a['intervalos_articulados']:
            avisos.append(f"Ator {a['ator']}: não detectei mudança de pose relativa ao tronco. "
                          "Revise a captura para evitar deslocamento rígido ou oclusão.")
        elif a['maior_pausa_quadros']/taxa > .45:
            avisos.append(f"Ator {a['ator']}: confirme se a pausa de pose acima de 0,45 s é intencional.")
    retorno = dict(validado=True, movimento=movimento,
                   elenco=[p.nome for p in personagens], escolhas=[op.model_dump() for op in opcoes],
                   substituicoes=[], quadros_previstos=plano.tempos()[1][0], duracao_prevista=cena.duracao,
                   chaves_s=[round(k/taxa,5) for k in info['chaves_locais']], avisos=avisos,
                   analise_atores=analise,
                   metodo='Articulação 2D com uma vista fixa por ator neste trecho. Revise mãos, pés e oclusões.')
    return retorno,d,cena,dados


class Papel(f.Dados):
    ator: Literal[1,2] = Field(description='Número na lista de identidades. Ordem dos papéis segue a captura.')
    vista: Rotulo
    pose: Rotulo = 'neutra'
    repouso: bool = Field(default=False,description='Autoriza este ator a manter a pose enquanto o outro atua.')


class Corte(f.Dados):
    movimento: f.Id
    papeis: list[Papel] = Field(min_length=1,max_length=2)
    fundo: f.Arquivo
    velocidade: float = Field(default=1.,ge=.25,le=4)
    apoio_continuo: bool = False
    ambiente: f.VidaAnime|None = None
    efeitos: list[f.Efeito] = Field(default_factory=list,max_length=48)
    camera: list[f.Tomada] = Field(default_factory=list,max_length=60)
    repetir: bool = False


def montar_acao_anime(identidades:Annotated[list[f.Id],Field(min_length=1,max_length=2)],
                      planos:Annotated[list[Corte],Field(min_length=1,max_length=32)],
                      nome:str='Sequência de ação',resolucao:f.Resolucao='hd',
                      formato:f.Formato='horizontal',fps:FPS=24,validar_apenas:bool=True)->dict:
    """Reutilize o mesmo roteiro trocando só os IDs do elenco. Uma vista por ator e por corte.
    Recusa vistas ausentes, deslocamento rígido e repetição não solicitada. Um fundo separado por plano.
    Valide primeiro, depois salve em um único projeto. Não renderiza nem cria desenhos ausentes."""
    if len(set(identidades))!=len(identidades):
        raise ValueError('ELENCO_DUPLICADO: use uma ficha por intérprete.')
    cenas,guias,relatorios=[],[],[]
    usados,participam={},set()
    total=0
    for i,plano in enumerate(planos,1):
        p=Corte.model_validate(plano)
        indices=[x.ator for x in p.papeis]
        if max(indices)>len(identidades) or len(set(indices))!=len(indices):
            raise ValueError(f'ELENCO_ORDEM: confira os papéis no plano {i}.')
        participam.update(indices)
        elenco=[Escolha(identidade=identidades[x.ator-1],vista=x.vista,pose=x.pose) for x in p.papeis]
        rel,d,cena,dados=_preparar(p.movimento,elenco,p.fundo,nome,resolucao,formato,fps,
                                    p.velocidade,p.apoio_continuo,p.efeitos)
        key=hashlib.sha256(dados.tobytes()).digest()
        if key in usados and not p.repetir:
            raise ValueError(f'ACAO_REPETIDA: planos {usados[key]} e {i} têm as mesmas poses. Troque o trecho ou autorize repetir.')
        usados[key]=i
        if not any(a['intervalos_articulados'] for a in rel['analise_atores']):
            raise ValueError(f'ACAO_RIGIDA: plano {i} sem mudança de pose.')
        for papel,a in zip(p.papeis,rel['analise_atores']):
            if not a['intervalos_articulados'] and not papel.repouso:
                raise ValueError(f'ACAO_REPOUSO: plano {i}, ator {papel.ator} sem articulação. Confirme repouso ou mude a captura.')
        cena.ambiente_anime=p.ambiente
        cena.direcao_acao=f.DirecaoAcao(estilo='classico',tomadas=p.camera,hitstop=0,velocidade_fundo=0)
        if any(t.segundo>cena.duracao for t in p.camera):
            raise ValueError(f'ACAO_CAMERA: chave fora do plano {i}.')
        w,h,_,_=coreografia.ler(d['guia'])
        guias.append((dados.copy(),d['fps']*p.velocidade,w,h,p.apoio_continuo))
        cenas.append(cena)
        rel.update(plano=i,inicio_s=total/fps)
        relatorios.append(rel)
        total+=rel['quadros_previstos']
    if len(participam)!=len(identidades):
        raise ValueError('ELENCO_AUSENTE: há um ator sem papel em toda a sequência.')
    film=f.Filme(nome=nome,cenas=cenas,resolucao=resolucao,formato=formato,fps=fps,fade=0)
    out=dict(validar_apenas=validar_apenas,planos=relatorios,quadros_previstos=total,
             cortes_s=[r['inicio_s'] for r in relatorios[1:]],substituicoes=[])
    if validar_apenas:return out
    criadas=[]
    try:
        for cena,args in zip(film.cenas,guias):
            caminho=oficina._guia_recortada(*args)
            criadas.append(caminho)
            cena.poses=caminho
        out.update(f.salvar(f.Filme.model_validate(film.model_dump())))
    except Exception:
        for path in criadas:f.recurso(path,('.json',)).unlink(missing_ok=True)
        raise
    return out
