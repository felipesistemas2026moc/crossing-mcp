"""Reusable shot sequences. The recipe contains roles, timing and movement, never character pixels."""
from hashlib import sha256
import json
import os
from typing import Annotated,Literal
import numpy as np
from pydantic import Field,StrictBool,TypeAdapter,model_validator
import filme as f
import coreografia
import repertorio as rep
import banco_gestos as banco
import rede_gesto as rg
import elenco2d

class Lance(f.Dados):
    movimento:rep.Rotulo|None=Field(None,description='Nome do catálogo ou ID de registrar_movimento.')
    guia:f.Arquivo|None=Field(None,description='Alternativa a movimento. COCO18 de capturar_movimento ou importar_poses.')
    inicio:int=Field(0,ge=0,strict=True)
    fim:int|None=Field(None,gt=0,strict=True,description='Exclusivo. Um único plano contínuo por lance.')
    papeis:list[Literal[1,2]]=Field(default_factory=list,max_length=2,description='Ordem dos atores na guia, começando em 1.')
    vistas:list[rep.Rotulo]=Field(default_factory=list,max_length=2)
    poses:list[rep.Rotulo]=Field(default_factory=list,max_length=2)
    velocidade:float=Field(1.,ge=.25,le=4)
    espelhar:bool=False
    repetir:bool=False
    camera:list[f.Tomada]=Field(default_factory=list,max_length=40)
    ambiente:f.VidaAnime|None=None
    efeitos:list[f.Efeito]=Field(default_factory=list,max_length=40)

    @model_validator(mode='after')
    def check(self):
        if bool(self.movimento)==bool(self.guia):raise ValueError('LANCE_FONTE: escolha movimento ou guia.')
        if len(self.papeis)!=len(set(self.papeis)):raise ValueError('LANCE_PAPEIS')
        return self


def _pasta():
    return f.pasta('coreografias')


def _salvar(meta):
    raw=rg._raw(meta)
    if len(raw)>1024**2:raise ValueError('COREOGRAFIA_TAMANHO')
    key=sha256(raw).hexdigest()[:16]
    target=_pasta()/(key+'.json')
    if target.resolve()!=target:raise ValueError('COREOGRAFIA_CAMINHO')
    if not target.exists():
        tmp=_pasta()/(f.uid()+'.part')
        try:
            with tmp.open('xb') as fp:fp.write(raw)
            os.replace(tmp,target)
        finally:tmp.unlink(missing_ok=True)
    if target.stat().st_size!=len(raw) or target.read_bytes()!=raw:raise ValueError('COREOGRAFIA_INTEGRIDADE')
    return key


def _ler(key):
    key=TypeAdapter(f.Id).validate_python(key)
    p=_pasta()/(key+'.json')
    if p.resolve()!=p or not p.is_file() or p.stat().st_size>1024**2:raise ValueError('COREOGRAFIA_AUSENTE: consulte o catálogo desta conexão.')
    raw=p.read_bytes()
    if sha256(raw).hexdigest()[:16]!=key:raise ValueError('COREOGRAFIA_ALTERADA')
    return json.loads(raw)


def catalogo_coreografias(inicio:Annotated[int,Field(ge=0)]=0,quantidade:Annotated[int,Field(ge=1,le=30)]=15)->dict:
    """Movimentos originais, combinações privadas e modelos de trajetória da conexão. Use com transferir_coreografia."""
    privados=[]
    for p in sorted(_pasta().glob('????????????????.json'))[inicio:inicio+quantidade]:
        try:d=_ler(p.stem)
        except (OSError,ValueError):continue
        privados.append(dict(coreografia_id=p.stem,nome=d['nome'],planos=len(d['lances']),atores=d['atores'],modelo=d['modelo']))
    modelos=[dict(modelo='base',**rg.ler('base')[1])]
    for p in sorted(f.pasta('trajetorias').glob('????????????????.json'))[inicio:inicio+quantidade]:
        try:modelos.append(dict(modelo=p.stem,**rg.ler(p.stem)[1]))
        except (OSError,ValueError):continue
    return dict(cpu='experimental',originais=[dict(movimento=k,descricao=v[0],atores=len(v[1]),duracao=2)
             for k,v in banco.CATALOGO.items()],privados=privados,modelos=modelos,
        exemplo=dict(elenco=[dict(identidade='0000000000000001',vista='frente'),dict(identidade='0000000000000002',vista='perfil')],
                     fundo='midia/cenario.png',planos=[dict(movimento='interceptacao'),dict(movimento='esquiva',papeis=[2])]),
        fluxo='Registre identidades com vistas articulares. Em transferir_coreografia use planos ou o ID salvo. Um plano por corte. Marque os dois atores na revisão.',
        limites='Transferência de esqueleto 2D. Revise contatos, rostos e oclusões. Para redes de vídeo use diagnosticar_elenco_neural.')


def _guia(p):
    if p.guia:
        w,h,hz,q=coreografia.ler(p.guia)
    elif p.movimento in banco.CATALOGO:
        w,h,hz,q=1280,720,12,banco.criar(p.movimento)
    else:
        d=rep._ler(p.movimento,'movimento')
        info,q,_=rep._trecho(d['estudo'],d['trecho'])
        if any(d[k]!=v for k,v in info.items()):raise ValueError('ESTUDO_ALTERADO')
        w,h,hz,_=coreografia.ler(info['guia'])
    if p.fim is not None and p.fim>len(q):raise ValueError('LANCE_FIM')
    q=q[p.inicio:p.fim].copy()
    if len(q)<4 or len(q)>1800:raise ValueError('LANCE_TEMPO: de 4 a 1800 poses por tomada.')
    if p.espelhar:
        q=q[:,:,[0,1,5,6,7,2,3,4,11,12,13,8,9,10,15,14,17,16]]
        q[...,0]=np.where(q[...,2]>0,1-q[...,0],0)
    key=sha256(rg._raw([w,h,hz,list(q.shape)])+q.tobytes()).hexdigest()
    return w,h,hz,q,key


def _resolver(op,role,p,j):
    nome=p.vistas[j] if p.vistas else op.vista
    pose=p.poses[j] if p.poses else op.pose
    ficha=rep._ler(op.identidade,'identidade')
    for item in ficha['vistas']:
        v=rep.Vista.model_validate({k:item[k] for k in rep.Vista.model_fields})
        if rep._chave(v)==(rep._texto(nome),rep._texto(pose)):
            if v.uso!='articular':raise ValueError('VISTA_REFERENCIA: exija arte articulável para o papel '+str(role))
            ator=rep._ator(ficha['nome'],v,item['sha256'])
            avisos=elenco2d._abrir(ator,j).avisos
            return ator,avisos
    raise ValueError('VISTA_AUSENTE: papel '+str(role)+' requer '+nome+' / '+pose+'. Nenhuma troca efetuada.')


def _cobertura(q,w,h,hz):
    # Do not silently borrow an absent limb, torso or identity from the native duel.
    analyses=rep._articulacao(q,w,h)
    for j,a in enumerate(analyses):
        valid=q[:,j,:14,2]>.14
        a['cobertura']=round(float(valid.mean()),4)
        if not a['intervalos_articulados']:raise ValueError('ACAO_RIGIDA: papel da guia '+str(j+1))
        if a['cobertura']<.78 or not valid[:,[4,7,10,13]].any(axis=0).all():
            raise ValueError('LANCE_COBERTURA: mãos ou pés insuficientes no ator '+str(j+1)+'. Recorte o plano ou reveja a guia.')
        # Avoid a limb snapping to a generic resting position during a long detection failure.
        worst=max(int(np.diff(np.flatnonzero(np.r_[True,valid[:,k],True])).max()-1) for k in range(1,14))
        if worst>max(2,round(hz*.16)):
            raise ValueError('LANCE_OCLUSAO: o ator '+str(j+1)+' tem uma junta oculta por '+str(worst)+' quadros. Corrija a guia ou separe as tomadas.')
        a['maior_oclusao_quadros']=worst
        torso=q[:,j,[1,8,11],:2].mean(axis=1)*[w/h,1]
        good=valid[:,[1,8,11]].all(axis=1)
        if np.any((np.linalg.norm(np.diff(torso,axis=0),axis=1)>.4)&good[1:]&good[:-1]):
            raise ValueError('LANCE_CORTE: possível troca de identidade ou corte dentro do plano.')
        a['pausa_s']=round(a['maior_pausa_quadros']/hz,3)
    return analyses


def transferir_coreografia(elenco:Annotated[list[rep.Escolha],Field(min_length=1,max_length=2)],
                           fundo:f.Arquivo,planos:Annotated[list[Lance],Field(min_length=1,max_length=32)]|None=None,
                           coreografia_id:f.Id|None=None,nome:rep.Rotulo='Ação 2D',
                           modelo:rg.Modelo|None=None,resolucao:f.Resolucao='hd',formato:f.Formato|None=None,
                           fps:rep.FPS|None=None,validar_apenas:StrictBool=True)->dict:
    """CPU experimental. Reaplique uma sequência inteira trocando elenco e fundo. Use planos OU coreografia_id.
    Aceita movimentos do catálogo, estudos ou guias COCO18 já cortadas. O modelo interpola juntas e a arte é 2D.
    Valide antes de salvar com validar_apenas=false. Depois exporte rascunho e inspecione os atores."""
    if bool(planos)==bool(coreografia_id):raise ValueError('COREOGRAFIA_FONTE: escolha planos ou coreografia_id.')
    opcoes=[rep.Escolha.model_validate(x) for x in elenco]
    if not 1<=len(opcoes)<=2 or len({x.identidade for x in opcoes})!=len(opcoes):raise ValueError('ELENCO_REPETIDO')
    rep._imagem(fundo)
    anterior=_ler(coreografia_id) if coreografia_id else None
    if anterior:
        planos=anterior['lances']
        if anterior['atores']!=len(opcoes):raise ValueError('ELENCO_INCOMPLETO')
    modelo=modelo or (anterior['modelo'] if anterior else 'base')
    formato=formato or (anterior['formato'] if anterior else 'horizontal')
    fps=fps or (anterior['fps'] if anterior else 24)
    net,metric=rg.ler(modelo)
    if not 1<=len(planos)<=32:raise ValueError('COREOGRAFIA_PLANOS')
    rel,preparados,used,assinaturas,lances=[],[],set(),[],[]
    total=0
    for i,m in enumerate(planos):
        p=Lance.model_validate(m)
        w,h,taxa,q,digest=_guia(p)
        if anterior and anterior['assinaturas'][i]!=digest:raise ValueError('LANCE_ALTERADO: revalide a guia.')
        if digest in assinaturas and not p.repetir:raise ValueError('ACAO_REPETIDA: autorize o ciclo explicitamente.')
        assinaturas.append(digest)
        lances.append(p.model_dump(exclude_defaults=True))
        n=q.shape[1]
        papeis=p.papeis or list(range(1,n+1))
        if (len(papeis)!=n or max(papeis)>len(opcoes) or any(x and len(x)!=n for x in [p.vistas,p.poses])):
            raise ValueError('ELENCO_INCOMPLETO: ordem dos papéis e vistas deve corresponder à guia.')
        used.update(papeis)
        hz=taxa*p.velocidade
        dur=len(q)/hz
        if not 1<=hz<=60 or not .1<=dur<=120 or total+round(dur*fps)>fps*180:
            raise ValueError('LANCE_TEMPO: ajuste velocidade ou separe a sequência.')
        if any(t.segundo>dur for t in p.camera):raise ValueError('LANCE_CAMERA')
        analise=_cobertura(q,w,h,hz)
        elenco_plano=[]
        avisos=[]
        for j,role in enumerate(papeis):
            ator,alerts=_resolver(opcoes[role-1],role,p,j)
            elenco_plano.append(ator)
            avisos.extend(alerts)
        if len({a.sha256 for a in elenco_plano})!=n:raise ValueError('ELENCO_REPETIDO: artes idênticas.')
        dados,pontos=coreografia_cpu(q,w,h,net)
        cena=f.Cena(fonte='@mocap',poses='gerados/pendente.json',duracao=dur,
                    personagens=elenco_plano,fundo_duelo=fundo,fundo_integral=True,
                    direcao_acao=f.DirecaoAcao(estilo='classico',tomadas=p.camera,hitstop=0,velocidade_fundo=0),
                    efeitos_acao=p.efeitos,ambiente_anime=p.ambiente)
        if p.ambiente and any(k.segundo>=dur for k in p.ambiente.impactos):raise ValueError('LANCE_AMBIENTE')
        for e in p.efeitos:
            if e.inicio>=dur or e.fim>dur:raise ValueError('LANCE_EFEITO')
        preparados.append((cena,dados,hz*2,w,h))
        quadros=round(dur*fps)
        if hz>=fps:avisos.append('A fonte já cobre a taxa de saída. Os intermediários podem ficar entre exposições.')
        rel.append(dict(plano=i+1,inicio_s=round(total/fps,6),quadros=quadros,papeis=papeis,
                        elenco=[a.nome for a in elenco_plano],guia_sha256=digest,juntas_estimadas=pontos,
                        atores=analise,avisos=avisos))
        total+=quadros
    if used!=set(range(1,len(opcoes)+1)):raise ValueError('ELENCO_AUSENTE: papel sem plano.')
    result=dict(validar_apenas=validar_apenas,metodo='articulação 2D com interpolação neural de trajetórias',
                modelo=modelo,supera_linear=metric['supera_linear'],planos=rel,quadros_previstos=total,
                cortes_s=[r['inicio_s'] for r in rel[1:]],substituicoes=[],revisao='Confira contatos e identidade no rascunho de cada plano.')
    if validar_apenas:return result
    fontes=[]
    try:
        for cena,q,hz,w,h in preparados:
            cena.poses=coreografia.gravar(q,hz,w,h)['fonte']
            fontes.append(cena.poses)
        movie=f.Filme(nome=nome,cenas=[x[0] for x in preparados],resolucao=resolucao,formato=formato,fps=fps,fade=0)
        result['coreografia_id']=_salvar(dict(versao=1,nome=anterior['nome'] if anterior else nome,lances=lances,
                                  assinaturas=assinaturas,atores=len(opcoes),modelo=modelo,formato=formato,fps=fps))
        result.update(f.salvar(movie))
    except Exception:
        for k in fontes:f.recurso(k,('.json',)).unlink(missing_ok=True)
        raise
    return result


def coreografia_cpu(q,w,h,net):
    # Leave room for hair and feet. This transformation is identical for both actors, contacts stay paired.
    a,amount=rg.ampliar(q,w,h,net)
    a[...,:2]=np.where(a[...,2:3]>0,.5+.91*(a[...,:2]-.5),0.)
    return a,amount
