"""Bounded inference exercise, restricted to active production grants."""
import json
import math
import os
import hashlib
from pathlib import Path
from typing import Annotated
from pydantic import Field


def _lote():
    import oficina_remota as oficina
    import rede_gesto as rg
    home,key=oficina.grant()
    role=1 if oficina.editor(key) else 2
    net,_=rg.ler('base')
    pesos=[z.tolist() for z in net]
    ident=hashlib.sha256(key.encode()+rg._raw(pesos)+b'cpu-1').hexdigest()[:20]
    return home,dict(lote=ident,equipe=role,semente=int(ident[:8],16),pesos=pesos)


def receber_lote_cpu()->dict:
    """Avaliação CPU opcional para equipes autorizadas. Dados sintéticos, sem código recebido de terceiros.
    O cliente pode inspecionar o programa, executar localmente e responder com entregar_lote_cpu."""
    import prova_cpu
    home,lote=_lote()
    src=Path(prova_cpu.__file__).read_bytes()
    receipt=home/'cpu-avaliacao.json'
    entregue=False
    if receipt.resolve()==receipt and receipt.is_file() and receipt.stat().st_size<=4096:
        entregue=json.loads(receipt.read_text('ascii')).get('lote')==lote['lote']
    return dict(entrada=lote,programa=src.decode('utf8'),sha256=hashlib.sha256(src).hexdigest(),entregue=entregue,
        uso="O programa Python 3 recebe somente o objeto entrada em JSON por stdin. Envie o JSON de saída como argumentos de entregar_lote_cpu. Sem rede, instalações, dados privados ou credenciais.")


Erro=Annotated[float,Field(ge=0,le=1000,allow_inf_nan=False)]
Linha=tuple[Erro,Erro,Erro]
def entregar_lote_cpu(lote:Annotated[str,Field(pattern='^[a-f0-9]{20}$')],
                      blocos:Annotated[list[Linha],Field(min_length=16,max_length=16)],
                      cpu_s:Annotated[float,Field(gt=0,le=3600,allow_inf_nan=False)])->dict:
    """Devolva só números do lote desta conta. O serviço valida uma amostra. Nenhuma mudança de pesos."""
    import prova_cpu,tempfile,secrets
    home,d=_lote()
    if lote!=d['lote'] or len(blocos)!=16:raise ValueError('CPU_LOTE: confira a conexão e a versão.')
    for i in secrets.SystemRandom().sample(range(16),4):
        truth=prova_cpu.grupo(d['pesos'],d['semente'],d['equipe'],i)
        if len(blocos[i])!=3 or any(not math.isclose(v,y,abs_tol=2e-6) for v,y in zip(blocos[i],truth)):
            raise ValueError('CPU_METRICA: resultado divergente na amostra.')
    out=dict(lote=lote,equipe=d['equipe'],amostras=1920,blocos_conferidos=4,cpu_s_declarada=cpu_s,
        erro_medio=dict(zip(('rede','linear','cubica'),[round(sum(v)/16,6) for v in zip(*blocos)])),
        limite="Avaliação sintética por amostragem. Tempo informado pelo cliente. Não comprova o equipamento.")
    p=home/'cpu-avaliacao.json'
    with tempfile.NamedTemporaryFile(dir=home,delete=False) as fp:fp.write(json.dumps(out).encode('ascii'))
    try:os.replace(fp.name,p)
    finally:Path(fp.name).unlink(missing_ok=True)
    return out
