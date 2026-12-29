"""Timed documentary captions and optional independent per-shot callouts."""
from bisect import bisect_right
from difflib import SequenceMatcher
from functools import lru_cache
import re
from pathlib import Path
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import filme
from cosmos_catalogo import normal


def _srt(path, duracao=1800.):
    from desktop import projects
    words = projects._srt(path)
    if (not words or words[-1]["fim"] > duracao + .04 or
            any(a["fim"] > b["inicio"] + .001 for a,b in zip(words,words[1:]))):
        raise ValueError("COSMOS_LEGENDA: confira os tempos do SRT, a duração e sobreposições.")
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    blocks = re.split(r"\n[ \t]*\n+", text.replace("\r\n","\n").replace("\r","\n").strip())
    result = []
    cursor = 0
    for block in blocks:
        m = projects._RANGE.search(block)
        if not m or block.count("-->") != 1:
            raise ValueError("COSMOS_LEGENDA: bloco SRT inválido.")
        count = len(re.sub(r"<[^>\n]{0,140}>","",block[m.end():]).split())
        if not count or cursor+count>len(words):
            raise ValueError("COSMOS_LEGENDA: bloco SRT vazio ou inválido.")
        result.append(words[cursor:cursor+count])
        cursor += count
    if cursor != len(words):
        raise ValueError("COSMOS_LEGENDA: confira a divisão dos blocos.")
    return result


def legendas_cosmos(arquivo: str = "", srt: str = "", inicio: int = 0) -> dict:
    """Leia um SRT da conexão por página, ou envie srt em texto para criar uma versão revisada.
    Não sobrescreve. Use o caminho devolvido em produzir_cosmos(legendas_prontas=...)."""
    if bool(arquivo) == bool(srt) or inicio < 0:
        raise ValueError("Informe arquivo ou srt e início válido.")
    if srt:
        import midia
        if inicio or len(srt.encode("utf8")) > 512*1024 or "\0" in srt:
            raise ValueError("Use um SRT de até 512 KiB e início zero para importar.")
        with tempfile.TemporaryDirectory(prefix="crossing-srt-") as tmp:
            path = Path(tmp)/"texto.srt"
            path.write_text(srt.lstrip("\ufeff"),encoding="utf-8-sig")
            _srt(path)
            arquivo = midia.publicar(path,filme.pasta("midia")/("cosmos-"+filme.uid()+".srt"))
        return dict(arquivo=arquivo, criado=True)
    path = filme.recurso(arquivo,(".srt",))
    if path.stat().st_nlink != 1:
        raise ValueError("SRT inválido.")
    _srt(path)
    try:
        data = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        data = path.read_text(encoding="cp1252")
    if inicio>len(data):
        raise ValueError("Início fora do arquivo.")
    end = inicio + 24000
    return dict(arquivo=arquivo,srt=data[inicio:end],proximo=end if end<len(data) else None)


def destaque(p, manual):
    """Never infer a measurement that isn't present in the script."""
    if manual is not None:
        if len(manual) > 84 or any(not c.isprintable() for c in manual):
            raise ValueError("COSMOS_DESTAQUE: até 84 caracteres de texto por cena.")
        heading, sep, value = manual.partition(" / ")
        return {"contexto": heading.strip() if sep else "", "titulo": (value if sep else heading).strip()}
    text = p["texto"]
    number = re.search(
        r"(?<!\w)([+−-]?\d[\d.,]*\s*(?:km/h|km/s|m/s|[°º]\s*[CF]|km|metros|m|hPa|bar|atm|K|%))(?!\w)", text, re.I)
    key = normal(text)
    where = next((label for pattern, label in (
        (r"\bventos?\b", "Ventos"), (r"temperatura|graus", "Temperatura"),
        (r"altitude", "Altitude"), (r"pressao", "Pressão"), (r"velocidade", "Velocidade"),
        (r"distancia", "Distância"), (r"profundidade", "Profundidade"),
    ) if re.search(pattern, key)), "")
    if number:
        return {"contexto": where, "titulo": number[1]}
    for pattern, title in (("acido sulfurico", "Ácido sulfúrico"), ("efeito estufa", "Efeito estufa"),
                           ("dioxido de carbono|gas carbonico", "CO₂"), ("buraco negro", "Buraco negro"),
                           ("james webb", "James Webb"), ("via lactea", "Via Láctea"),
                           ("atmosfera", "Atmosfera"), ("nuvens", "Nuvens"), ("chumbo", "Chumbo")):
        if re.search(pattern, key):
            return {"contexto": "", "titulo": title}
    # Keep the original language, accents and case of the named subject.
    for token in text.split():
        if normal(token) in {p.get("tema"), p.get("mundo")}:
            return {"contexto": "", "titulo": token.strip(".,?!…:")}
    return {"contexto": "", "titulo": " ".join(text.split()[:4])[:48].rstrip(".,?!…:")}


def configurar(plan, origem, pronto, descricoes, destaques):
    from desktop import speech
    if destaques is not None and (not descricoes or len(destaques) != len(plan["planos"])):
        raise ValueError("COSMOS_DESTAQUES: ative descricoes e envie um destaque por plano ou omita a lista.")
    if descricoes:
        for i, p in enumerate(plan["planos"]):
            p["destaque"] = destaque(p, destaques[i] if destaques is not None else None)
    if not plan["legendas"] or plan["saida"] != "video":
        if pronto or origem == "whisper":
            raise ValueError("COSMOS_LEGENDA: habilite legendas em vídeo para usar SRT ou Whisper.")
        plan["metodo_legendas"] = "desligado"
        return
    if pronto:
        if origem != "auto":
            raise ValueError("COSMOS_LEGENDA: escolha apenas uma fonte de legendas.")
        _srt(filme.recurso(pronto, (".srt",)),plan["duracao"])
        plan.update(metodo_legendas="srt", legendas_prontas=pronto)
    elif origem == "roteiro" or (origem == "auto" and not plan["audio_narracao"]):
        plan["metodo_legendas"] = "roteiro"
    elif not plan["audio_narracao"] or not speech.has_whisper():
        if origem == "whisper":
            raise ValueError("COSMOS_LEGENDA: Whisper requer narração e modelo instalado.")
        plan["metodo_legendas"] = "roteiro"
        plan["planos"][0]["avisos"].append("Whisper indisponível. Tempos estimados pelo roteiro.")
    else:
        plan["metodo_legendas"] = "whisper"


def estimar(p, fps):
    tokens = p["texto"].split()
    weights = [len(t) + 2 for t in tokens]
    step = p["quadros"] / fps / sum(weights)
    start = p["inicio"] / fps
    for word, weight in zip(tokens, weights):
        end = start + step*weight
        yield dict(texto=word, inicio=start, fim=end)
        start = end


def agrupar(words, width, height, end):
    """Read at most two short lines. Preserve real pauses and never cross the video end."""
    limit = 32 if width < height else (46 if width == height else 62)
    # Score the next line break with a short look-ahead. Keep quantities with
    # units and avoid leaving an isolated last word at a sentence boundary.
    i = 0
    while i < len(words) and words[i]["inicio"] < end:
        choices = []
        chars = 0
        for j in range(i,min(i+20,len(words))):
            w = words[j]
            if w["inicio"] >= end:
                break
            chars += len(w["texto"]) + int(j>i)
            length = w["fim"] - words[i]["inicio"]
            if j>i and (length>4.35 or chars>limit):
                break
            word = w["texto"]
            following = words[j+1] if j+1<len(words) else None
            stop = (not following or following["inicio"] - w["fim"] > .45 or
                    word.endswith((".", "?", "!", "…")))
            score = abs(length-2.65) + .7*abs(chars/limit-.69)
            if word.endswith((",", ":", ";")):
                score -= .85
            if stop:
                choices.append((-100.,j+1))
                break
            if normal(word) in {"a","o","as","os","e","em","um","uma","de","do","da","dos","das","que",
                                "no","na","para","com","the","a","of","to","in","gas","acido","quase"}:
                score += 2.7
            if re.search(r"\d$",word) and re.match(r"^(km|m|K|graus|°|bar|atm|%)",following["texto"]):
                score += 8
            if j+2==len(words) or following["texto"].endswith((".","!","?","…")):
                score += 4
            choices.append((score,j+1))
        split = min(choices)[1]
        yield _trecho(words[i:split], end)
        i = split


def _reconciliar(words, plan):
    """Use only closely matching script lines for spelling. Never replace a paraphrase."""
    import tarefas
    fps = plan["fps"]
    index = 0
    matched = 0
    out = []
    for k,p in enumerate(plan["planos"]):
        limit = (p["inicio"] + p["quadros"])/fps
        start = index
        while index<len(words) and (words[index]["inicio"]+words[index]["fim"])/2 < limit:
            index += 1
        if k+1 < len(plan["planos"]) and index>start:
            next_token = normal(plan["planos"][k+1]["texto"].split()[0])
            last = words[index-1]
            if (last["inicio"] >= limit-.18 and normal(last["texto"]) == next_token
                    and next_token != normal(p["texto"].split()[-1])):
                index -= 1
        group = words[start:index]
        if not group:
            continue
        tokens = p["texto"].split()
        heard = [normal(w["texto"]) for w in group]
        if (len(heard)>2 and len(tokens)>1 and tokens[-1].lower().rstrip(".,!")=="°c"
                and heard[-2:]==["graus","celsius"] and normal(tokens[-2])==heard[-3]):
            group=group[:-2]+[dict(texto=tokens[-1],inicio=group[-2]["inicio"],fim=group[-1]["fim"])]
            heard=heard[:-2]+["c"]
        matcher = SequenceMatcher(None, heard, [normal(w) for w in tokens], autojunk=False)
        blocks = matcher.get_matching_blocks()
        matched += sum(b.size for b in blocks)
        # A different quantity or negation can reverse the meaning of a sentence.
        def facts(ts):
            return [w for w in ts if re.search(r"\d",w) or w in {"nao","no","never","not","sem"}]
        if (matcher.ratio()>=.8 and facts(heard)==facts(matcher.b)
                and heard[0]==matcher.b[0] and heard[-1]==matcher.b[-1]):
            aligned = tarefas.alinhar(group,p["texto"])
            if aligned:
                out.extend(aligned)
                continue
        for block in blocks:
            for n in range(block.size):
                i=block.a+n
                orig=group[i]["texto"]
                target=tokens[block.b+n]
                if heard[i] and target[0].isupper()==orig[0].isupper():
                    group[i]["texto"]=target
        out.extend(group)
    out.extend(words[index:])
    size=sum(len(p["texto"].split()) for p in plan["planos"])+len(words)
    return out, round(2*matched/max(1,size),3)


def _trecho(group, end):
    return dict(texto=" ".join(w["texto"] for w in group),
                inicio=round(group[0]["inicio"], 3), fim=round(min(group[-1]["fim"], end), 3))


def preparar(plan, progress, cancel):
    metodo = plan["metodo_legendas"]
    if metodo == "desligado":
        return []
    grupos = []
    if metodo == "srt":
        grupos = _srt(filme.recurso(plan["legendas_prontas"], (".srt",)),plan["duracao"])
    elif metodo == "whisper":
        import tarefas
        try:
            words = tarefas.reconhecer(plan["audio_narracao"], progress, cancel, plan["idioma_voz"])
        except ValueError as e:
            if plan["origem_legendas"] != "auto" or "Nenhuma fala detectada" not in str(e):
                raise
            words = []
        words = [w for w in words if not re.match(r"^\[|^\((?:music|música)", w["texto"], re.I)]
        if not words:
            if plan["origem_legendas"] == "whisper":
                raise ValueError("COSMOS_LEGENDA: nenhuma fala detectada.")
            plan["planos"][0]["avisos"].append("Sem fala detectada. Legendas estimadas pelo roteiro.")
            plan["metodo_legendas"] = "roteiro"
        else:
            words, ratio = _reconciliar(words,plan)
            plan["correspondencia_roteiro"] = ratio
            if ratio < .95:
                plan["planos"][0]["avisos"].append("Whisper diverge do roteiro. Confira a fala, os números e o SRT.")
            grupos.append(words)
    if plan["metodo_legendas"] == "roteiro":
        grupos = [list(estimar(p, plan["fps"])) for p in plan["planos"]]
    cues = [c for g in grupos for c in agrupar(g, plan["largura"], plan["altura"], plan["duracao"])]
    if not cues or any(c["fim"] <= c["inicio"] for c in cues):
        raise ValueError("COSMOS_LEGENDA: tempos inválidos.")
    return cues


@lru_cache(maxsize=128)
def fonte(px):
    local = filme.BASE / "fontes" / "Inter-Regular.ttf"
    return ImageFont.truetype(str(local), max(9,px))


def _linhas(texto, largura, tamanho, max_linhas=2):
    for px in range(max(9,tamanho), 8, -1):
        f = fonte(px)
        linhas = [""]
        for word in texto.split():
            linha = (linhas[-1] + " " + word).strip()
            if linhas[-1] and f.getlength(linha) > largura:
                linhas.append(word)
            else:
                linhas[-1] = linha
        if len(linhas) <= max_linhas and all(f.getlength(line) <= largura for line in linhas):
            return f, linhas
    raise ValueError("COSMOS_LEGENDA: reduza o comprimento das palavras.")


def _camada(im):
    a = np.array(im)
    y,x = np.nonzero(a[:,:,3])
    alpha = a[y,x,3:].astype("f")/255
    fg = a[y,x,:3]*alpha
    def aplicar(img):
        if not img.flags.writeable:
            img=img.copy()
        img[y,x] = fg + (1-alpha)*img[y,x]
        return img
    return aplicar


def sobrepor(p, w, h, fps, cues):
    """Keep typography out of the motion fields. Rebuild only when the cue changes."""
    m = min(w,h)
    base=Image.new("RGBA",(w,h))
    d=ImageDraw.Draw(base)
    title=p.get("destaque",{})
    x = round(.063*w)
    label = p["classe"].upper()
    if p.get("midia",{}).get("pagina","").startswith("https://images.nasa.gov/"):
        label += "  /  NASA"
    f,_ = _linhas(label,.9*w,max(10,int(.022*m)),1)
    d.text((x,.062*h),label,font=f,anchor="lm",fill="#edf4fa",stroke_width=max(1,m//740),stroke_fill="#111722")
    if title.get("titulo"):
        cy = (.26 if w<h else .43)*h
        face, lines = _linhas(title["titulo"],w*(.85 if w<h else .55),round(.124*m))
        top = round(cy - len(lines)*face.size*.61)
        gold = "#ffdb8e"
        d.rectangle((x,top-.062*m,x+.073*m,top-.059*m),fill=gold)
        if title["contexto"]:
            ctx = title["contexto"].upper()
            f,_ = _linhas(ctx,.77*w,round(.03*m),1)
            d.text((x,top-.018*m),ctx,font=f,anchor="ls",fill=gold,stroke_width=1,stroke_fill="#18120d")
        for i,line in enumerate(lines):
            d.text((x,top+(i*1.18+.95)*face.size),line,font=face,anchor="ls",fill="#fffbf1",
                   stroke_width=max(1,round(face.size*.032)),stroke_fill="#fffbf1")
    fixo = _camada(base)
    if title.get("titulo"):
        # Soft local scrim to keep type legible against a sunlit cloud.
        y0,y1=max(0,int(cy-.4*m)),min(h,int(cy+.4*m))
        xx=np.arange(w)/w
        yy=np.arange(y0,y1)
        mask=np.exp(-((yy-cy)/(.24*m))**4)[:,None]*np.clip(1.2-xx/(.94 if w<h else .7),0,1)
        gain=np.float32(1-mask*.62)[...,None]
    start = [c["inicio"] for c in cues]
    @lru_cache(maxsize=1)
    def caption(text):
        screen=Image.new("RGBA",(w,h))
        draw=ImageDraw.Draw(screen)
        f,lines=_linhas(text,w*.868,round(.057*m))
        for i,line in enumerate(reversed(lines)):
            draw.text((w/2,.896*h-i*1.26*f.size),line,font=f,anchor="ms",fill="white",
                      stroke_width=max(1,round(.07*f.size)),stroke_fill=(5,9,14,240))
        return _camada(screen)
    def aplicar(im,frame):
        if not im.flags.writeable:
            im=im.copy()
        if title.get("titulo"):
            im[y0:y1]=im[y0:y1]*gain
        im=fixo(im)
        t=frame/fps
        k=bisect_right(start,t)-1
        if k>=0 and t<cues[k]["fim"]:
            im=caption(cues[k]["texto"])(im)
        return im
    return aplicar
