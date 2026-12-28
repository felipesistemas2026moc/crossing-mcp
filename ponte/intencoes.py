"""Match *all* requested concepts, independent of their order. Unknown details stay explicit."""
import re
import unicodedata

_FILL=set("""gere gerar crie criar mostre faca quero gostaria preciso pode poderia renderize produza produzir por favor
me para mim um uns uma umas a o os as de com do da das dos e em no na ao se durante por video segundos segundo s
cena plano animacao espaco sideral universo cinematografico cinematografica hd fluido fluida curta curto animado animada
bem mais muito tambem vemos onde que aparece mostrando destaque detalhes detalhado detalhada
generate make create show render produce please i want would like me for of the and with in space
cinematic smooth animated animation a an video scene seconds second short detailed featuring""".split())
_VOC={
    'supernova': (('supernova','supernovae'), """explosao explodindo explode colapso colapsando onda ondas choque expansao expandindo
        flash brilho pulso luz filamentos detritos particulas nucleo estrela estelar plasma gas
        blast explosion exploding explodes into shockwave shock wave expanding collapse core star particles debris bright light"""),
    'buraco_negro': (('buraco negro','black hole'), """disco acrecao rotacao girando jatos jato polares polar materia
        espiralando lente gravitacional particulas plasma luz horizonte eventos diferencial gas poeira orbita
        accretion disk disc rotating jets jet gravitational lensing particles matter spiraling"""),
    'estrela': (('estrela','star'), """superficie turbulenta turbulencia granulacao proeminencias plasma brilho luz
        proeminencia atividade solar turbulenta chamas erupcoes turbulent surface granulation prominences"""),
    'orbita': (('planeta','planet'),"""satelite orbita orbitando gira girando rotacao sinal viajando envia emitindo luz
        transmissao radio satellite in orbit orbiting signal rotating spinning"""),
    'voo_luz': (('velocidade da luz','voo de luz','speed of light','light speed'),"""voo viagem viajar viajando estrelas
        atraves entre pelo pela pelo rastro rastros flight travel through stars starfield at""")
}
def conceitos(texto):
    return ' '.join(re.findall(r'[a-z0-9]+',''.join(c for c in unicodedata.normalize('NFD',texto.lower()) if not unicodedata.combining(c))))
def orbital(texto):
    return bool(re.search(r'\b(?:camera orbital|orbital camera|orbiting camera|camera em orbita)\b',conceitos(texto)))
def espaco(texto,duracao):
    raw=conceitos(texto)
    raw=re.sub(r'^(?:(?:por favor|please) )?(?:anime|animar|animate) (?=(?:(?:um|uma|a|o|an|the) )?(?:supernova|explosao|buraco|estrela|planeta|black hole|star|planet|voo)\b)','',raw)
    if any(int(n)!=duracao for n in re.findall(r'\b([0-9]+) *(?:s|segundos?|seconds?)\b',raw)):return None
    raw=re.sub(r'\b[0-9]+ *(?:s|segundos?|seconds?)\b',' ',raw)
    for nome,(principais,extras) in _VOC.items():
        restante=re.sub(r'\b(?:'+'|'.join(principais)+r')\b',' ',raw)
        if raw==restante:continue
        if nome=='orbita' and not {'satelite','satellite'}.intersection(restante.split()):continue
        if nome=='buraco_negro' and orbital(restante):
            restante=re.sub(r'\b(?:camera orbital|orbital camera|orbiting camera|camera em orbita)\b',' ',restante)
            restante=re.sub(r'\b(lenta|lento|slow|lentamente|slowly)\b',' ',restante)
        if not set(restante.split())-_FILL-set(extras.split()):return nome
    return None
