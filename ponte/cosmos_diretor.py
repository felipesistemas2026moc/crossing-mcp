"""A deterministic science storyboard, shared by preflight and the queued renderer."""

import re
from typing import Literal

from cosmos_catalogo import (
    GIGANTES,
    PLANETAS,
    PROBES,
    assuntos,
    caminho,
    candidatos,
    detalhes,
    exoplaneta,
    mapas,
    normal,
    perfil,
    por_sha,
    resumo,
    temas,
)

PLANOS = {
    "voo_luz",
    "buraco_negro",
    "estrela",
    "supernova",
    "sistema",
    "universo",
    "nebulosa",
    "galaxia",
    "multiverso",
    "materia_escura",
    "gravidade",
    "tempo",
    "tunel",
    "fraca",
    "acelerador",
    "emaranhado",
    "magnetismo",
    "molecula",
    "atomica",
    "meteoro",
    "gps",
    "olhar",
    "vulcao",
    "cometa",
    "asteroide",
    "nave",
    "foguete",
    "colisao",
    "satelite",
}
TEORIA = {
    "materia_escura",
    "magnetismo",
    "gravidade",
    "fraca",
    "molecula",
    "acelerador",
    "emaranhado",
    "sistema",
    "gps",
    "universo",
}
HIPOTESE = {"multiverso", "tempo", "tunel"}
OBSERVACAO = PROBES | {
    "webb",
    "hubble",
    "andromeda",
    "via_lactea",
    "iss",
    "astronauta",
    "meteorito",
    "microscopio",
    "telescopio",
    "plutao",
    "encelado",
    "io",
    "tita",
    "europa",
    "aurora",
    "agua",
}


def dividir(roteiro):
    if not 1 <= len(roteiro.strip()) <= 12000:
        raise ValueError("COSMOS_TEXTO: envie de 1 a 12000 caracteres.")
    texto = re.sub(r"[ \t]+", " ", roteiro.strip())
    partes = [p.strip() for p in re.split(r"[\n|]+|(?<=[.!?])\s+", texto) if p.strip()]
    if not 1 <= len(partes) <= 80 or any(len(p) > 450 for p in partes):
        raise ValueError(
            "COSMOS_TOMADAS: use de 1 a 80 frases de até 450 caracteres, separadas por | ou por linha."
        )
    return partes


def _escolha(texto, anterior, interpretacao=None):
    s = normal(texto)
    if re.search(r"\b(?:kilonova|quilonova)\b", s):
        if interpretacao is not None:
            interpretacao.update(fenomeno="quilonova")
        return s, "estrela", "estrela", "", None, []
    if re.search(r"\b(movie star|rock star|lancamento de (um )?(livro|produto))\b", s):
        raise ValueError("Especifique um tema astronômico.")
    t, pred = assuntos(s)
    if not t and re.search(r"\b(solar eruption|coronal loops?|solar prominence)\b", s):
        t = {"sol"}
    if pred and interpretacao is not None:
        interpretacao.update(pred)
    extra = exoplaneta(s)
    # Don't treat an unspecified catalog number as a generic planet.
    if not extra and re.search(r"\b(?:kepler|trappist|toi|gj|hd|k2|wasp) \d+\s?[b-z]\b", s):
        raise ValueError("Exoplaneta ausente do catálogo local. Confira a grafia e o catálogo.")
    corpos = sorted(t & PLANETAS.keys(), key=lambda k: (s.find(k) if k in s else len(s), k))
    if "lua" in corpos and t & {"io", "europa", "tita", "encelado"}:
        corpos.remove("lua")
    if "sol" in corpos and "colisao" in t:
        raise ValueError("Não há simulação de impacto no Sol.")
    if len(corpos) > 2 and "sistema" not in t:
        raise ValueError("Separe a colisão em pares de astros.")
    if "terra" in corpos and "lua" in corpos and "apollo" in s:
        corpos.remove("terra")
    if len(corpos) > 1 and not t & {"sistema", "colisao", "ruptura"}:
        raise ValueError("Separe os astros em planos com | ou descreva o sistema solar.")
    mundo = corpos[0] if corpos else ""
    if extra:
        mundo = "exoplaneta"
    if "anel" in t and not mundo:
        mundo = "saturno"
    descer = bool(
        re.search(
            r"\b(pous\w*|aterriss\w*|aluniss\w*|descend\w*|descida|descer|desce|entrar|entrando|atmosfera|nuvens|adentr\w*|atmosferica|atmosferico|nevoa|gases|clouds?|landing|descent|atmosphere|superficie)\b",
            s,
        )
    )
    if "nascimento" in t:
        t.add("nebulosa")
    if extra and (t & OBSERVACAO or "exoplaneta" in t and corpos):
        raise ValueError("Separe a missão ou planeta e o exoplaneta com |.")
    if (
        not t
        and not extra
        and not (anterior and (descer or re.search(r"\b(ele|ela|seu|sua|gira|orbita)\b", s)))
    ):
        raise ValueError("Tema sem correspondência. Especifique o astro ou indique uma mídia.")
    if not mundo and anterior in PLANETAS and (descer or not t or t & {"satelite", "ruptura", "anel"}):
        mundo = anterior
    evento = "ruptura" in t
    ordem = [
        "supernova",
        "buraco_negro",
        "tunel",
        "tempo",
        "fraca",
        "magnetismo",
        "gravidade",
        "atomica",
        "acelerador",
        "emaranhado",
        "molecula",
        "multiverso",
        "materia_escura",
        "luz",
        "gps",
        "olhar",
        "sistema",
        "meteoro",
    ]
    ordem += sorted(OBSERVACAO - {"sonda", "telescopio"}) + [
        "sonda",
        "telescopio",
        "foguete",
        "nave",
        "satelite",
        "colisao",
        "vulcao",
        "cometa",
        "asteroide",
        "nebulosa",
        "galaxia",
        "estrela",
    ]
    tema = next((k for k in ordem if k in t), mundo or next(iter(sorted(t - {"ruptura"})), ""))
    if not tema:
        raise ValueError("Falta indicar o objeto da explosão ou o astro.")
    if tema == "planeta":
        raise ValueError("Indique o planeta pelo nome.")
    if tema == "sonda" and re.search(
        r"\b(sonda|probe)\s+(?!(espacial|space|em|de|no|na|sobre|orbita|viaja|viajando|passando|pela)\b)\w+",
        s,
    ):
        raise ValueError("Missão sem correspondência. Consulte o catálogo ou indique a mídia da missão.")
    if tema == "exoplaneta" and not extra:
        raise ValueError("Informe o nome de catálogo do exoplaneta.")
    if tema in {"gps", "olhar"} and mundo and mundo != "terra":
        raise ValueError("GPS e mapa-múndi disponíveis para a Terra.")
    if tema == "nave" and mundo and descer and "orbita" not in s:
        tema = mundo
    if "apollo" in s and "astronauta" in t:
        tema = "lua"
    if tema in ("via_lactea", "andromeda") and "colisao" in t:
        raise ValueError("A colisão entre galáxias é genérica. Para um esquema, peça 'galáxias colidem'.")
    if tema in ("satelite", "gps", "olhar", "meteoro") and not mundo:
        mundo = "terra"
    motor = {"sol": "estrela", "luz": "voo_luz"}.get(tema, tema)
    if evento and tema == "foguete":
        motor = "falha_foguete"
    elif (evento or tema == "colisao") and mundo and tema in {mundo, "colisao", "asteroide"}:
        motor = "fratura"
    elif tema in PLANETAS.keys() | {"exoplaneta"} and tema != "sol":
        motor = "descida" if descer else "globo"
    elif tema == "nave" and mundo:
        motor = "nave_orbital"
    if "anel" in t and mundo != "saturno":
        raise ValueError("Anéis disponíveis em torno de Saturno.")
    if "colisao" in t and t & {"galaxia", "andromeda", "via_lactea"}:
        tema = "colisao"
        motor = "fusao_galactica"
    if tema == "colisao" and t & {"andromeda", "via_lactea"}:
        raise ValueError("Não há simulação específica da colisão destas galáxias.")
    if tema == "estrela" and evento:
        tema = motor = "supernova"
    if tema == "nave" and "orbita" not in s and not mundo and "moderna" in s:
        motor = "nave_moderna"
    if "telescopio_dados" in t:
        tema = motor = "materia_escura"
    if "sistema" in t and len(corpos) > 1 and tema != "sistema":
        raise ValueError("Descreva o sistema solar em um plano separado.")
    if tema == "vulcao" and mundo in GIGANTES:
        raise ValueError("Vulcões exigem uma superfície sólida.")
    return s, tema, motor, mundo, extra, corpos


def _arquivo(tema, s, usados, estilo, exato, semente=0, formato="", movimento="original", fixa=False):
    def lista(k):
        return candidatos(k, "" if exato else s, usados, estilo == "filmagem", True, semente, formato)

    items = lista(tema)
    if not items and not exato and tema == "osiris" and "bennu" in s:
        from cosmos_busca import atributos

        if "amostra" in atributos(s):
            items = lista("asteroide")
    if (
        not exato
        and tema in ("webb", "hubble")
        and re.search(
            r"\b(capt\w+|registr\w+|fotograf\w+|observ\w+|imagens do|nebulosa|galaxia|estrelas|viu|pilares da criacao|pillars of creation)\b",
            s,
        )
    ):
        alvo = next((a for a in ("nebulosa", "estrela", "galaxia", "materia_escura") if a in temas(s)), None)
        assuntos = [alvo] if alvo else ["nebulosa", "estrela", "galaxia", "materia_escura"]
        items = [
            r
            for k in assuntos
            for r in lista(k)
            if tema in normal(r["titulo"]) or (tema == "webb" and "jwst" in normal(r["titulo"]))
        ]
    if estilo == "observacional":
        # Metadata and a visual classifier alone cannot certify a documentary source.
        items = [r for r in items if r["classe"] in ("imagem", "filmagem") and r["status"] == "revisado"]
    if estilo == "artistico":
        items = [r for r in items if r["classe"] in ("ilustracao", "arte")]
    if not exato:
        if estilo in ("automatico", "acervo", "observacional") and re.search(
            r"\b(fotos?|fotografias?|photos?|photographs?)\b", s
        ):
            items = [r for r in items if r["classe"] == "imagem"]
        if tema == "aurora":
            for query, target in [
                (
                    r"\b(boreal|boreais|borealis|luzes do norte|northern lights)\b",
                    r"\b(borealis|northern lights|boreal)\b",
                ),
                (
                    r"\b(austral|austrais|australis|luzes do sul|southern lights)\b",
                    r"\b(australis|southern lights|austral)\b",
                ),
            ]:
                if re.search(query, s):
                    items = [r for r in items if re.search(target, normal(r["titulo"]))]
        if tema in ("juno", "parker") and not re.search(r"\b(lancamento|foguete|decolagem|launch)\b", s):
            items = [r for r in items if "launch" not in normal(r["titulo"])]
        if tema in ("juno", "parker") and re.search(r"\b(lancamento|foguete|decolagem|launch)\b", s):
            items = [r for r in items if "launch" in normal(r["titulo"])]
        if tema == "meteorito" and "coleta" in s:
            items = [r for r in items if "collected" in normal(r["termos"])]
        if tema == "webb":
            items = [r for r in items if "briefing" not in normal(r["titulo"])]
        if tema == "lua" and "apollo" in s and "terra" not in s:
            items = [r for r in items if "terra vista" not in normal(r["titulo"])]
        if tema == "foguete" and ("explos" in s or "explode" in s):
            items = [r for r in items if "explos" in normal(r["titulo"])]
        if "campo profundo" in s or "deep field" in s:
            items = [r for r in items if "deep field" in normal(r["titulo"])]
        items.sort(
            key=lambda r: (
                r["sha"] in usados,
                r["classe"] != "arte" if estilo in ("automatico", "artistico") and not detalhes(s) else False,
            )
        )
    for nome in (
        "artemis",
        "falcon 9",
        "apollo 11",
        "apollo 14",
        "voyager 1",
        "voyager 2",
        "saturn v",
        "orion",
        "pillars of creation",
        "carina",
        "cassiopeia",
        "apollo 17",
    ):
        if nome in s:
            items = [r for r in items if nome in normal(r["titulo"] + " " + r["termos"])]
    if exato:
        items = [r for r in items if r["sha"] == exato]
    elif "pilares da criacao" in s or "pillars of creation" in s:
        items = [r for r in items if "pillars of creation" in normal(r["titulo"])]
    elif "grande mancha vermelha" in s:
        items = [r for r in items if "red spot" in normal(r["titulo"] + " " + r["termos"])]
    from cosmos_movimento import escolher

    if fixa and not exato and estilo != "filmagem":
        items = [r for r in items if r["classe"] != "filmagem"]
    return escolher(items, movimento)


def _plano(
    texto,
    estilo,
    usados,
    anterior,
    fonte,
    mapas_locais,
    semente=0,
    formato="horizontal",
    interpretacao=None,
    movimento="original",
    fixa=False,
    intensidade=1.0,
):
    from cosmos_movimento import TEMAS, escolher, inspecionar, intencao

    from cosmos_atmosfera import planejar, PERFIS
    from cosmos_contexto import orientar, especifico
    import cosmos_biblioteca

    alertas = []
    if movimento == "imersao" and fonte:
        raise ValueError("COSMOS_IMERSAO: remova a fonte explícita para gerar nuvens em volume.")
    if fonte and not re.fullmatch("[0-9a-f]{64}", fonte):
        import filme

        path = filme.recurso(fonte, filme.FOTOS)
        plano = dict(
            tema="cliente", motor="foto", imagem=fonte, classe="Imagem fornecida", avisos=[], mundo=""
        )
        if movimento != "original":
            try:
                assunto = _escolha(texto, anterior, interpretacao)[1]
            except ValueError:
                assunto = "cliente"
            modo_foto = intencao(normal(texto), assunto, movimento)
            anim = inspecionar(path, assunto, "", modo_foto, livre=True)
            if not anim and modo_foto in TEMAS:
                raise ValueError("COSMOS_MOVIMENTO: esta imagem não permite o efeito pedido.")
            if anim:
                plano["movimento"] = anim
        return plano
    if fonte:
        row = por_sha(fonte)
        if row["status"] not in ("revisado", "validado_auto"):
            raise ValueError("A referência escolhida não foi revisada.")
        if row["classe"] == "animacao":
            return cosmos_biblioteca.plano(texto, estilo, movimento, row)
        s, tema, motor, mundo, extra, corpos = normal(texto), row["tema"], "foto", "", None, []
    else:
        import cosmos_cinema

        cinema = cosmos_cinema.planejar(texto, estilo, movimento, fixa, mapas_locais)
        if cinema:
            return cinema
        lab = cosmos_biblioteca.plano(texto, estilo, movimento)
        if lab:
            return lab
        visual, alertas = orientar(texto, anterior)
        s, tema, motor, mundo, extra, corpos = _escolha(visual, anterior, interpretacao)
        if tema in ("tita", "io", "europa", "encelado", "plutao"):
            mundo = tema
        if re.search(r"\b(derreteria|derreteriam|derreter|melt here)\b", s):
            alertas.append("Contexto planetário. Não mostra a fusão do material.")
        if especifico(s) and estilo == "simulacao":
            raise ValueError("COSMOS_IDENTIDADE: use o acervo ou forneça uma mídia deste objeto.")
    if any(x in s for x in ("filmagem real", "video real", "filmagem de arquivo")):
        estilo = "filmagem"
    if (
        "foto real" in s
        or "imagem real" in s
        or (
            estilo != "filmagem"
            and re.search(r"\b(documental|documentario|documentary|registro real|actual photograph)\b", s)
        )
    ):
        estilo = "observacional"
    if tema == "marte" and estilo == "filmagem" and motor == "descida":
        tema = "perseverance"
    if "fotorrealista" in s and estilo == "automatico":
        estilo = "artistico"
    if not fonte and (movimento == "imersao" or tema in (mundo, "nave", "tita")):
        if (
            estilo == "automatico"
            and movimento == "automatico"
            and not fixa
            and mundo in PERFIS
            and tema == mundo
            and not especifico(s)
            and re.search(r"\b(nuvem|nuvens|nevoa|atmosfera|atmosphere|clouds?|gases|gas carbonico)\b", s)
            and not re.search(
                r"\b(foto\w*|imagem|image|photos?|orbita\w*|orbit\w*|pous\w*|solo|surface|superficie|vista de fora|panoramica|globo)\b",
                s,
            )
        ):
            if not re.search(r"\b(entr\w*|desc\w*|atravess\w*|voo|voando|through|fly\w*)\b", s):
                s += " voo entre nuvens"
                alertas.append("As nuvens ilustram a atmosfera. A composição química não é simulada.")
        voo = planejar(s, "tita" if tema == "tita" else mundo, movimento, estilo, fonte, fixa, intensidade)
        if voo:
            voo["avisos"].extend(alertas)
            return voo
    if mundo in GIGANTES and motor == "descida":
        alertas.append("Descida pelas nuvens. Este planeta não tem superfície sólida acessível para pouso.")
    if extra:
        alertas.append(
            "Aparência hipotética. O catálogo identifica o astro. Cores, órbita e terreno são ilustrativos."
        )
    if (
        estilo == "automatico"
        and motor == "globo"
        and re.search(r"\b(foto|fotografia|photo|imagem|image)\b", s)
    ):
        movimento = intencao(s, tema, movimento)
    from cosmos_temporal import EFEITOS
    if re.search(r"\b(?:kilonova|quilonova)\b", s):
        if movimento == "original" or estilo in ("filmagem", "observacional", "simulacao"):
            raise ValueError("COSMOS_QUILONOVA: use uma ilustração animada ou uma fonte específica.")
        alertas.append("Quilonova ilustrativa sobre fundo estelar. A fonte identifica somente o fundo.")
    if estilo == "automatico" and movimento in ("automatico", "obrigatorio"):
        sugestao = intencao(s, tema, movimento)
        if sugestao in EFEITOS or sugestao == "quilonova":
            movimento = sugestao
    arquivo = estilo in ("observacional", "filmagem", "artistico", "acervo") or fonte or movimento in TEMAS
    auto = estilo == "automatico"
    if auto and especifico(s):
        arquivo = True
    if auto and tema in PLANETAS.keys() | {
        "galaxia",
        "nebulosa",
        "estrela",
        "supernova",
        "vulcao",
        "satelite",
        "cometa",
        "asteroide",
    }:
        if re.search(
            r"\b(fotos?|fotografias?|fotografa|imagens|imagem|photos?|images?|retrato|registro|photographs?)\b",
            s,
        ) or (
            motor in ("globo", "galaxia", "nebulosa", "estrela", "descida")
            and detalhes(s)
            and not re.search(r"\b(orbita|gira|rotacao|aneis|pouso|descida|nuvens|solar|pousar)\b", s)
            and candidatos(tema, s, revisados=True)
        ):
            arquivo = True
    if auto and (
        tema in OBSERVACAO
        or motor == "nave_moderna"
        or re.search(r"\b(apollo|artemis|falcon|orion|campo profundo|deep field)\b", s)
    ):
        arquivo = True
    if (
        auto
        and tema in ("galaxia", "nebulosa", "estrela")
        and re.search(r"\b(foto|fotografia|observacao|telescope)\b", s)
    ):
        arquivo = True
    if motor == "nave_moderna" and auto:
        estilo = "observacional"
    if auto and tema == "marte" and motor == "descida" and "pous" in s:
        tema = "perseverance"
        arquivo = True
    if auto and tema == "acelerador" and re.search(r"\b(tunel|interior|por dentro)\b", s):
        arquivo = True
    if (
        auto
        and tema == "foguete"
        and motor == "foguete"
        and "orbita" not in s
        and candidatos("foguete", s, revisados=True)
    ):
        arquivo = True
    item = None
    if arquivo or (auto and (motor == "descida" or tema == "nave" and not mundo or "aneis" in s)):
        if arquivo:
            movimento = intencao(s, tema, movimento)
            if movimento == "automatico" and "eclipse" in s:
                movimento = "original"
            if motor == "fratura" and movimento != "original":
                raise ValueError(
                    "COSMOS_FRATURA: use o estilo simulacao com mapa global para fragmentar o planeta."
                )
        item = (
            _arquivo(tema, s, usados, estilo, fonte, semente, formato, movimento, fixa) if arquivo else None
        )
        if not arquivo:
            artes = [
                r
                for r in candidatos(tema, s, usados, revisados=True)
                if r["classe"] == "arte" and not (tema == "saturno" and motor == "descida")
            ]
            item = escolher(artes, movimento)
        if arquivo and not item:
            raise ValueError(
                "Sem mídia habilitada para "
                + tema
                + " neste estilo. Consulte catalogo_cosmos ou envie uma foto."
            )
    if item:
        caminho(item)
        if tema == "meteorito" and "possible meteorite" in normal(item["termos"]):
            alertas.append(
                "A fonte identifica possíveis meteoritos após a coleta, sem confirmação da classificação."
            )
        if (
            tema in PROBES
            and re.search(r"\b(orbita|orbitando|voando|sobrevoando|sobrevoa)\b", s)
            and re.search(
                r"\b(launch|installation|flight center|denver|arrival|assembly|laboratory)\b",
                normal(item["titulo"]),
            )
        ):
            raise ValueError("O material da missão é terrestre. Não há registro desta manobra em órbita.")
        usados.add(item["sha"])
        classe = {
            "arte": "Arte gerada",
            "imagem": "Imagem de arquivo",
            "ilustracao": "Ilustração de arquivo",
            "filmagem": "Filmagem de arquivo",
        }[item["classe"]]
        if item["classe"] == "filmagem":
            motor = "filmagem"
        elif item["classe"] == "arte" and tema in (
            "jupiter",
            "netuno",
            "saturno",
            "venus",
            "nave",
            "buraco_negro",
            "webb",
            "juno",
            "lua",
        ):
            motor = "ambiente"
        else:
            motor = "foto"
        if motor == "foto":
            alertas.append("Imagem fixa com movimento de câmera.")
        if motor == "ambiente":
            alertas.append("Ilustração fixa com câmera e efeitos em camadas.")
        if item["status"] == "validado_auto":
            alertas.append("Triagem automática. Confira o crédito e o conteúdo antes de publicar.")
        plano = dict(tema=tema, classe=classe, motor=motor, mundo=mundo, midia=resumo(item), avisos=alertas)
        if item.get("_movimento"):
            plano["movimento"] = item["_movimento"]
        if motor == "foto":
            from cosmos_atlas import trilha

            info = perfil(item["sha"])
            if info:
                plano["camera"] = trilha(item, info, formato, semente)
        return plano
    if motor not in PLANOS | {
        "globo",
        "descida",
        "nave_orbital",
        "fratura",
        "falha_foguete",
        "fusao_galactica",
    }:
        raise ValueError("Sem simulação para " + tema + ". Consulte o acervo ou forneça uma imagem.")
    if motor == "descida" and mundo == "exoplaneta":
        raise ValueError("A ficha do exoplaneta não fornece imagens de sua atmosfera.")
    classe = (
        "Hipótese visual"
        if motor in HIPOTESE or extra
        else "Esquema"
        if motor in TEORIA
        else "Simulação artística"
    )
    bases = []
    if motor in ("globo", "fratura", "satelite", "gps", "nave_orbital", "olhar", "descida", "meteoro"):
        bases = [mundo]
        if mundo == "exoplaneta":
            bases = ["jupiter" if float(extra.get("pl_rade") or 0) > 4 else "marte"]
        if mundo == "terra":
            bases += ["noite", "nuvens"]
        if motor == "descida" and mundo == "venus":
            bases[0] = "venus_solo"
        if motor == "fratura" and len(corpos) > 1:
            bases.append(corpos[1])
        for b in bases:
            if b not in mapas_locais:
                raise ValueError("Mapa ausente para " + b + ". Instale as texturas de cosmos_importar.")
    return dict(
        tema=tema,
        classe=classe,
        motor=motor,
        mundo=mundo,
        avisos=alertas,
        mapas=[resumo(mapas_locais[k]) for k in dict.fromkeys(bases)],
        exoplaneta=extra,
        impacto=corpos[1] if len(corpos) > 1 and motor == "fratura" else "",
    )


def produzir_cosmos(
    roteiro: str,
    validar_apenas: bool = True,
    estilo: Literal[
        "automatico", "simulacao", "observacional", "artistico", "filmagem", "acervo"
    ] = "automatico",
    saida: Literal["video", "imagens"] = "video",
    qualidade: Literal["previa", "hd", "fullhd"] = "hd",
    formato: Literal["horizontal", "vertical", "quadrado"] = "horizontal",
    fps: Literal[24, 30] = 24,
    segundos_por_cena: float = 0,
    semente: int = 42,
    legendas: bool = True,
    audio_narracao: str = "",
    fontes: list[str] | None = None,
    movimento_interno: Literal["automatico", "obrigatorio", "desligado"] = "automatico",
    efeitos: list[str] | None = None,
    camera_fixa: bool = False,
    intensidade: float = 1.0,
    descricoes: bool = False,
    destaques: list[str] | None = None,
    origem_legendas: Literal["auto", "roteiro", "whisper"] = "auto",
    legendas_prontas: str = "",
    idioma_voz: Literal["pt", "en"] = "pt",
) -> dict:
    """Astronomia e física quântica PT/EN. Consulte cinema e laboratorio em catalogo_cosmos. Frase ou | por plano. Inspecione antes de validar_apenas=false e tarefa. Fontes por plano (SHA, imagem local ou vazio). Para animar fotos use acervo, movimento_interno obrigatório para vetar fotos estáticas, efeitos por plano (auto, original ou nome de catalogo_cosmos), intensidade de 0.1 a 2. Câmera fixa em fotos e globos. Observacional preserva o registro. Envie uma narração única em audio_narracao. legendas=true usa Whisper local no áudio ou estima tempos pelo roteiro. Use origem_legendas=whisper para exigir transcrição, idioma_voz=pt/en sem tradução, ou legendas_prontas com caminho SRT. descricoes=true ativa chamadas grandes independentes. destaques aceita um texto por plano, "Contexto / Valor" ou vazio para omitir. Para voo entre nuvens use efeito imersao com nome do planeta e sem fonte. Sem rede ou síntese de voz."""
    import filme
    from cosmos_movimento import configurar, medir, politica

    if not 0 <= semente <= 2147483647 or not (segundos_por_cena == 0 or 1 <= segundos_por_cena <= 12):
        raise ValueError(
            "COSMOS_TEMPO: duração automática 0 ou 1 a 12 segundos por plano. Confira também a semente."
        )
    partes = dividir(roteiro)
    if efeitos is not None and len(efeitos) != len(partes):
        raise ValueError("COSMOS_EFEITOS: envie um efeito por plano ou omita a lista.")
    if fontes and len(fontes) != len(partes):
        raise ValueError("COSMOS_FONTES: envie uma entrada por plano ou omita a lista.")
    if audio_narracao:
        if saida != "video":
            raise ValueError("COSMOS_AUDIO: áudio só se aplica ao vídeo.")
        import subprocess

        import midia

        voice = filme.recurso(audio_narracao, filme.AUDIOS)
        info = subprocess.run(
            [midia.EXE, "-nostdin", "-hide_banner", *midia.entrada(voice)],
            capture_output=True,
            timeout=25,
            creationflags=midia.FLAGS,
        )
        log = info.stderr.decode("utf-8", "replace")
        dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
        if not dur or "Audio: " not in log:
            raise ValueError("COSMOS_AUDIO: duração ou áudio inválido.")
        length = int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3])
    w, h = filme.PRESETS["rascunho" if qualidade == "previa" else qualidade]
    if formato == "vertical":
        w, h = h, w
    if formato == "quadrado":
        w = h
    shots = []
    erros = []
    usados = set()
    anterior = ""
    total = 0
    texturas = mapas()
    for i, texto in enumerate(partes):
        try:
            seed = (semente + 7919 * i) % 2147483648
            interpretacao = {}
            modo = politica(
                normal(texto), estilo, movimento_interno, efeitos[i] if efeitos else "", intensidade
            )
            p = _plano(
                texto,
                estilo,
                usados,
                anterior,
                fontes[i] if fontes else "",
                texturas,
                seed,
                formato,
                interpretacao,
                modo,
                camera_fixa,
                intensidade,
            )
            configurar(p, modo, intensidade, camera_fixa)
            if interpretacao:
                p["interpretacao"] = interpretacao
            anterior = p["mundo"] or (p["tema"] if p["tema"] in PLANETAS else "")
            tempo = segundos_por_cena or max(3, min(12, len(texto.split()) / 2.55 + 0.65))
            if not segundos_por_cena and p["motor"] == "animacao":
                tempo = min(12, p["midia"]["duracao"])
            n = round(tempo * fps)
            if p["motor"] in ("filmagem", "animacao") and n > round(p["midia"]["duracao"] * fps):
                raise ValueError("Animação mais curta que a tomada." if p["motor"] == "animacao"
                                 else "Filmagem mais curta que a tomada.")
            if p["motor"] == "animacao":
                if fps != 24:
                    p["avisos"].append("Clipe de 24 fps. A conversão para 30 fps pode repetir quadros.")
                if formato != "horizontal":
                    p["avisos"].append("Clipe horizontal com margens para preservar o campo completo.")
            p.update(texto=texto, inicio=total, quadros=n, semente=seed)
            if p.get("movimento") and saida == "video":
                medir(p, w, h)
            total += n
            shots.append(p)
        except (OSError, ValueError) as exc:
            erros.append(
                dict(
                    plano=i + 1,
                    texto=texto,
                    erro=str(exc) if isinstance(exc, ValueError) else "Mídia indisponível.",
                )
            )
    if audio_narracao and not erros:
        if segundos_por_cena and length > total / fps + 0.04:
            erros.append(dict(erro="Narração maior que o vídeo. Ajuste a duração ou use tempo automático."))
        elif not segundos_por_cena:
            alvo = round(length * fps)
            for p in shots:
                fim = round((p["inicio"] + p["quadros"]) * alvo / total)
                p["inicio"] = round(p["inicio"] * alvo / total)
                p["quadros"] = fim - p["inicio"]
                if not fps <= p["quadros"] <= 12 * fps:
                    erros.append(
                        dict(erro="Narração precisa de 1 a 12 segundos por plano. Redivida o roteiro.")
                    )
                    break
            total = alvo
    if total > 600 * fps:
        erros.append(dict(erro="Divida o roteiro em partes de até dez minutos."))
    plan = dict(
        pronto=not erros,
        erros=erros,
        planos=shots,
        quadros=total,
        duracao=total / fps,
        fps=fps,
        largura=w,
        altura=h,
        legendas=legendas,
        descricoes=descricoes,
        origem_legendas=origem_legendas,
        idioma_voz=idioma_voz,
        saida=saida,
        audio_narracao=audio_narracao,
        aviso="Tempos em quadros. Simulações são didáticas, sem escala física. Confira os créditos e as decisões por plano.",
    )
    if not erros:
        from cosmos_texto import configurar as configurar_texto
        from cosmos_voo import planejar as planejar_voo

        try:
            planejar_voo(plan, estilo, movimento_interno, efeitos, camera_fixa, fontes)
            configurar_texto(plan, origem_legendas, legendas_prontas, descricoes, destaques)
        except (ValueError, OSError) as exc:
            erros.append(dict(erro=str(exc) if isinstance(exc, ValueError) else "SRT indisponível."))
            plan["pronto"] = False
    if validar_apenas or erros:
        return plan
    import tarefas

    return tarefas.iniciar("cosmos", plan)


def executar(opts, progress, cancel):
    from cosmos_render import exportar

    return exportar(opts, progress, cancel)
