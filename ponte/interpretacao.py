"""Prosódia e leitura em português. O roteiro de exibição permanece separado da fala."""
from dataclasses import dataclass
from datetime import date
import re
import unicodedata


# Ajuste de velocidade, intervalo em ms, altura em semitons, ganho, variação fonética.
PERFIS={
    'natural':     ( 0,160, 0., 1., .667),
    'documental':  (-1,330,-.5, .98,.55),
    'energico':    ( 1, 95, .7,1.03,.72),
    'calmo':       (-2,450,-.6, .93,.49),
    'dramatico':   (-1,520,-1.,1.02,.62),
    'alegre':      ( 1,180,1.1,1.02,.74),
    'intimo':      (-1,365,-.7, .82,.48),
    'automatico':  ( 0,160, 0., 1., .667),
}

_UNIDADES='zero um dois três quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis dezessete dezoito dezenove'.split()
_DEZENAS='- - vinte trinta quarenta cinquenta sessenta setenta oitenta noventa'.split()
_CENTENAS='- cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos'.split()
_MESES='- janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro'.split()
_LETRAS=dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ','á bê cê dê é éfe gê agá i jota cá éle ême êne ó pê quê érre ésse tê u vê dáblio xis ípsilon zê'.split()))
_SIGLAS={
    'IA':'i á','API':'á pê i','MCP':'ême cê pê','NASA':'Nasa','ONU':'Onu',
    'PIX':'pix','Pix':'pix','USB':'u ésse bê','CPF':'cê pê éfe','CNPJ':'cê êne pê jota',
    'HTML':'agá tê ême éle','HTTP':'agá tê tê pê','HTTPS':'agá tê tê pê ésse',
    'SUS':'sus','IBGE':'i bê gê é','GPS':'gê pê ésse','TI':'tê i','T.I':'tê i',
    'PC':'pê cê','RAM':'ram','HD':'agá dê','Wi-Fi':'uai fai','5G':'cinco gê',
    '3D':'três dê','4K':'quatro cá','MP4':'ême pê quatro','MP3':'ême pê três',
}
_MEDIDAS={'km':('quilômetro','quilômetros'),'km/h':('quilômetro por hora','quilômetros por hora'),
          'kg':('quilo','quilos'),'cm':('centímetro','centímetros'),'mm':('milímetro','milímetros'),
          'GB':('gigabyte','gigabytes'),'MB':('megabyte','megabytes'),
          'Hz':('hertz','hertz'),'°C':('grau Celsius','graus Celsius')}
_COMANDO=re.compile(r'\[\s*(voz|emoção|emocao|interpretação|interpretacao|pausa)\s*[:=]\s*([^\[\]\n]*)\]',re.I)
_NUMERO=re.compile(r'([+-]?)(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?(%|km/h|km|kg|cm|mm|GB|MB|Hz|°C)?')
_PONTUACAO='“”"‘’«»()[]{},;:!?….*'


def _normal(s):
    return ''.join(c for c in unicodedata.normalize('NFD',s.casefold()) if not unicodedata.combining(c))


def _numero(n):
    if n<20:
        return _UNIDADES[n]
    if n==100:
        return 'cem'
    if n<1000:
        ordem=10 if n<100 else 100
        base=(_DEZENAS if n<100 else _CENTENAS)[n//ordem]
        return base+(' e '+_numero(n%ordem) if n%ordem else '')
    for ordem,um,muitos in ((10**12,'um trilhão','trilhões'),(10**9,'um bilhão','bilhões'),
                            (10**6,'um milhão','milhões'),(1000,'mil','mil')):
        if n>=ordem:
            q,r=divmod(n,ordem)
            base=um if q==1 else _numero(q)+' '+muitos
            if not r:
                return base
            return base+(' e ' if r<100 or r<1000 and r%100==0 else ' ')+_numero(r)


def _digitos(s):
    return ' '.join(_UNIDADES[int(i)] for i in s)


def _ler(palavra):
    if palavra in _SIGLAS:
        return _SIGLAS[palavra]
    if re.fullmatch(r'[A-Z]{2,6}',palavra) and (len(palavra)<=3 or not re.search('[AEIOU]',palavra)):
        if palavra not in ('OS','AS','DE','DA','DO','AO','NA','NO','EM','UM','SE','EU','OU','FOI','UMA',
                           'DAS','DOS','ELA','ELE','SUA','SEU','QUE','DIA','POR','COM','MAS','SIM','SEM'):
            return ' '.join(_LETRAS[c] for c in palavra)
    data=re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})',palavra)
    if data:
        d,m,a=map(int,data.groups())
        try:
            date(a,m,d)
        except ValueError:
            return palavra
        return ('primeiro' if d==1 else _numero(d))+' de '+_MESES[m]+' de '+_numero(a)
    hora=re.fullmatch(r'([01]?\d|2[0-3])(?:h([0-5]\d)?|:([0-5]\d))',palavra)
    if hora:
        h,m=int(hora[1]),int(hora[2] or hora[3] or 0)
        t=('uma' if h==1 else 'duas' if h==2 else _numero(h))+(' hora' if h==1 else ' horas')
        return t+(' e '+_numero(m)+(' minuto' if m==1 else ' minutos') if m else '')
    dinheiro=palavra.startswith('R$')
    numero=_NUMERO.fullmatch(palavra[2:] if dinheiro else palavra)
    if not numero:
        return palavra
    sinal,inteiro,decimal,unidade=numero.groups()
    inteiro=inteiro.replace('.','')
    if len(inteiro)>32 or len(decimal or '')>20:
        return palavra
    n=int(inteiro)
    base=_digitos(inteiro) if len(inteiro)>15 or (inteiro.startswith('0') and not dinheiro) else _numero(n)
    if dinheiro and not unidade and len(decimal or '')<=2:
        centavos=int((decimal or '').ljust(2,'0'))
        if n>=10**6 and n%10**6==0:
            base+=' de'
        base+=(' real' if n==1 else ' reais')
        if centavos:
            base=(base+' e ' if n else '')+_numero(centavos)+(' centavo' if centavos==1 else ' centavos')
    else:
        if decimal:
            base+=' vírgula '+_digitos(decimal)
        if unidade=='%':
            base+=' por cento'
        elif unidade:
            base+=' '+_MEDIDAS[unidade][int(n!=1 or bool(decimal))]
    return {'-':'menos ','+':'mais ','':''}[sinal]+base


def dicionario(pronuncias):
    if pronuncias is None:
        return {}
    if not isinstance(pronuncias,dict) or len(pronuncias)>150:
        raise ValueError('Use um dicionário com até 150 pronúncias.')
    resultado={}
    for chave,valor in pronuncias.items():
        if not (isinstance(chave,str) and isinstance(valor,str) and
                1<=len(chave.strip())<=80 and 1<=len(valor.strip())<=160 and
                not re.search(r'[\x00-\x1f\[\]]',chave+valor)):
            raise ValueError('Informe termos de até 80 caracteres e pronúncias de até 160 caracteres sem comandos.')
        chave=' '.join(chave.casefold().split())
        if chave in resultado:
            raise ValueError('Há termos repetidos no dicionário de pronúncia.')
        resultado[chave]=' '.join(valor.split())
    return resultado


def _pares(texto,dic):
    """Pares de palavras exibidas e faladas. As substituições não são recursivas."""
    palavras=texto.split()
    tamanhos=sorted({len(k.split()) for k in dic},reverse=True)
    i=0
    while i<len(palavras):
        token=palavras[i]
        antes=token[:len(token)-len(token.lstrip(_PONTUACAO))]
        for n in tamanhos:
            if i+n>len(palavras):
                continue
            original=' '.join(palavras[i:i+n])
            chave=original.casefold()
            depois=original[len(original.rstrip(_PONTUACAO)):]
            if chave in dic:
                novo=dic[chave]
                break
            if chave.strip(_PONTUACAO) in dic:
                novo=antes+dic[chave.strip(_PONTUACAO)]+depois
                break
        else:
            n=1
            original=token
            termo=token.strip(_PONTUACAO)
            if not termo:
                yield [token],[token]
                i+=1
                continue
            if i+1<len(palavras):
                proximo=palavras[i+1].rstrip(_PONTUACAO)
                if ((termo=='R$' and _NUMERO.fullmatch(proximo)) or
                    (_NUMERO.fullmatch(termo) and proximo in (*_MEDIDAS,'%'))):
                    n=2
                    original+=' '+palavras[i+1]
                    termo+=proximo
            depois=original[len(original.rstrip(_PONTUACAO)):]
            novo=antes+_ler(termo)+depois
        yield original.split(),novo.split()
        i+=n


def texto_limpo(roteiro):
    return _COMANDO.sub(' ',roteiro).strip()


def _automatico(texto):
    normal=_normal(texto)
    if re.search(r'\b(perigo|misterio|medo|perda|urgente|silencio|tragica|tragico)\b',normal) or normal.endswith(('…','...')):
        return 'dramatico'
    if re.search(r'\b(parabens|alegria|feliz|maravilha|vitoria|incrivel|conseguimos)\b',normal):
        return 'alegre'
    if normal.endswith('!'):
        return 'energico'
    if normal.endswith('?') or re.search(r'\b(segredo|saudade|carinho|amo)\b',normal):
        return 'intimo'
    if re.search(r'\b(respire|calma|tranquilo|relaxe|devagar)\b',normal):
        return 'calmo'
    return 'documental' if re.search(r'\d',normal) else 'natural'


@dataclass
class Trecho:
    texto:str
    voz:str|None
    perfil:str
    ritmo:int
    pausa:int
    altura:float
    ganho:float
    variacao:float
    intervalo:tuple[float,float]|None=None


def planejar(texto,ritmo,voz,perfil,pronuncias=None):
    if perfil not in PERFIS:
        raise ValueError('Interpretação desconhecida. Use '+', '.join(PERFIS)+'.')
    dic=dicionario(pronuncias)
    atual,estilo=voz,perfil
    trechos=[]
    inicio=pos=expansao=trocas=0
    explicita=False
    comandos=list(_COMANDO.finditer(texto))
    if len(comandos)>256:
        raise ValueError('Use até 256 instruções de narração.')
    for comando in [*comandos,None]:
        bloco=texto[pos:comando.start() if comando else None]
        for frase in re.split(r'(?<=[.!?…])\s+|\n+',bloco.strip()):
            if not frase.strip():
                continue
            modo=_automatico(frase) if estilo=='automatico' else estilo
            ajuste,intervalo,altura,ganho,variacao=PERFIS[modo]
            falado=' '.join(' '.join(b) for _,b in _pares(frase,dic))
            expansao+=len(falado)
            if expansao>36000:
                raise ValueError('Texto expandido acima de 36 mil caracteres. Divida a narração.')
            while falado:
                corte=len(falado)
                if corte>420:
                    corte=falado.rfind(' ',100,420)
                    if corte<100:
                        corte=420
                parte,falado=falado[:corte],falado[corte:].strip()
                enfase=modo!='natural' and parte.endswith(('!','?'))
                tom=altura+(.75 if enfase and parte.endswith('?') else .3 if enfase else 0)
                velocidade=ritmo+ajuste+int(enfase and modo in ('energico','documental','alegre'))
                pausa=60 if falado else intervalo
                if parte.endswith(('…','...')):
                    pausa+=210
                elif parte.endswith('?'):
                    pausa+=85
                if trechos and trechos[-1].voz!=atual:
                    trocas+=1
                if len(trechos)>=800 or trocas>32:
                    raise ValueError('Divida o roteiro em até 800 trechos e 32 trocas de voz por narração.')
                trechos.append(Trecho(parte,atual,modo,min(5,max(-5,velocidade)),pausa,tom,ganho,variacao))
                explicita=False
        if comando:
            pos=comando.end()
            tipo,valor=_normal(comando[1]),comando[2].strip()
            if tipo=='pausa':
                numero=re.fullmatch(r'(\d{1,5})\s*(?:ms)?',valor,re.I)
                if not numero or int(numero[1])>10000:
                    raise ValueError('Indique a pausa em milissegundos, de 0 a 10000.')
                ms=int(numero[1])
                if trechos:
                    trechos[-1].pausa=(trechos[-1].pausa if explicita else 0)+ms
                    explicita=True
                else:
                    inicio+=ms
            elif tipo=='voz':
                if not valor or len(valor)>150:
                    raise ValueError('Informe uma voz instalada ou use [voz=padrao].')
                atual=voz if _normal(valor)=='padrao' else valor
            else:
                estilo=perfil if _normal(valor)=='padrao' else _normal(valor)
                if estilo not in PERFIS:
                    raise ValueError('Use [emocao=...] com um perfil de interpretação disponível.')
    if not trechos:
        raise ValueError('O roteiro precisa de pelo menos uma frase.')
    if not explicita:
        trechos[-1].pausa=0
    if inicio+sum(t.pausa for t in trechos)>=1800000:
        raise ValueError('As pausas excedem a duração disponível.')
    return inicio,trechos


def alinhar(words,roteiro,pronuncias,alinhador):
    """Alinha o texto falado com Whisper e volta à grafia original das legendas."""
    if not words:
        return []
    limpo=texto_limpo(roteiro)
    dic=dicionario(pronuncias)
    pares=[p for parte in _COMANDO.sub('\n',roteiro).splitlines() for p in _pares(parte,dic)]
    expandido=' '.join(p for _,lido in pares for p in lido)
    if len(expandido)>36000:
        return alinhador(words,limpo)
    dados=alinhador(words,expandido)
    if not dados:
        return alinhador(words,limpo)
    i=0
    resultado=[]
    for orig,lido in pares:
        inicio=dados[i]['inicio']
        fim=dados[i+len(lido)-1]['fim']
        i+=len(lido)
        total=sum(map(len,orig))
        for palavra in orig:
            limite=round(inicio+(fim-inicio)*len(palavra)/total,3)
            if limite<=inicio:
                return alinhador(words,limpo)
            resultado.append(dict(texto=palavra,inicio=inicio,fim=limite))
            inicio=limite
            total-=len(palavra)
    return resultado
