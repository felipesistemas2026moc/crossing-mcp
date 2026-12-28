"""Preparo local de tomadas sem cortes. Recebe Paths já autorizados pelo servidor.

SCAIL-2 e2e segue zai-org/SCAIL-Pose, process_animation_aio e TrackSam3.
O guia é RGB. As máscaras são calculadas localmente, sem depender de SAM3.
A ordem das fotos corresponde à esquerda e à direita no primeiro quadro.
"""
from __future__ import annotations

from contextlib import ExitStack, closing
import math
from pathlib import Path
import shutil
import tempfile

import cv2 as cv
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageOps

import captura

_CORES = [(0, 0, 255), (255, 0, 0)]  # RGB
_NOMES = dict(imagem="ref.jpg", mascara_referencia="ref_mask.jpg",
              video="rendered_v2.mp4", mascara_video="rendered_mask_v2.mp4")


def _validar(cond, msg):
    if not cond:
        raise ValueError(msg)


def _midia(p, tipos, mib):
    p = Path(p).absolute()
    _validar(p.suffix.lower() in tipos and p.resolve() == p and p.is_file()
             and 0 < p.stat().st_size <= mib * 1048576, "Arquivo local ausente ou inválido.")
    return p


def _reduzir(rgb, limite):
    h, w = rgb.shape[:2]
    escala = min(1., limite / max(w, h))
    tam = tuple(2 * max(1, round(k*escala/2)) for k in (w, h))
    return cv.resize(rgb, tam, interpolation=cv.INTER_AREA) if tam != (w, h) else rgb


def _frames(guia, inicio, n, fps, cancelar):
    with closing(captura._video(guia, fps, inicio, n/fps, n, cancelar)) as stream:
        lidos = 0
        for pic in stream:
            lidos += 1
            yield pic
        _validar(lidos == n, f"Guia curto. Apenas {lidos} de {n} quadros disponíveis.")


def _dividir(guia, inicio, duracao, fps, cancelar):
    guia = _midia(guia, (".mp4", ".mov"), 1024)
    captura._numero(inicio, 0, 86400, "inicio")
    captura._numero(duracao, 1/fps, 120, "duracao")
    n = round(fps * duracao)
    cortes, anterior = [0], None
    for k, pic in enumerate(_frames(guia, inicio, n, fps, cancelar)):
        mini = cv.resize(pic, (112, 64), interpolation=cv.INTER_AREA)
        hist = cv.calcHist([mini], [0, 1, 2], None, [8]*3, [0, 256]*3)
        if anterior is not None:
            delta = cv.absdiff(mini, anterior).astype(np.float32)
            troca = cv.compareHist(hist, hist_ant, cv.HISTCMP_BHATTACHARYYA)
            if (delta.mean() > 44 and troca > .58) or (
                    delta.mean() > 68 and np.mean(delta.max(axis=2) > 54) > .71):
                cortes.append(k)
        anterior, hist_ant = mini, hist
    return [dict(inicio=inicio+a/fps, duracao=(b-a)/fps, quadros=b-a)
            for a, b in zip(cortes, cortes[1:]+[n])]


def dividir(guia: Path, inicio: float, duracao: float, *, cancelar=lambda: False) -> list[dict]:
    """Identifica cortes prováveis na grade de 16 fps, sem escrever arquivos."""
    return _dividir(guia, inicio, duracao, 16, cancelar)


def _regioes(mask):
    n, labels, stats, _ = cv.connectedComponentsWithStats(mask.astype(np.uint8))
    lim = max(30, mask.size*.0035)
    ids = [k for k in range(1, n) if stats[k, cv.CC_STAT_AREA] >= lim]
    _validar(len(ids) <= 2, "Mais de dois corpos ou fundo mal separado. Isole os atores.")
    return [labels == k for k in ids]


def _fundo_liso(pic):
    borda = np.concatenate((pic[0], pic[-1], pic[:, 0], pic[:, -1]))
    cor = np.median(borda, axis=0)
    if np.mean(abs(borda-cor).max(axis=1) <= 18) < .88:
        return None
    mask = (abs(pic.astype(np.int16)-cor.astype(np.int16)).max(axis=2) > 33).astype(np.uint8)
    # Uma moldura preta em torno de uma cena inteira não é uma silhueta.
    if mask.mean() > .72:
        return None
    return cv.morphologyEx(mask, cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))


class _Segmentador:
    """Alfa, fundo uniforme ou U²-NetP. DWPose fornece caixas para separar pessoas."""
    def __init__(self):
        self.pose = self.u2 = None
        self.path = captura._arquivos()[0].parents[1] / "u2netp.onnx"
        self.tem_pose = captura.diagnostico()["disponivel"]
        self.tem_recorte = captura._valido(self.path)

    def dw(self):
        if self.pose is None:
            self.pose = captura._DWPose()
        return self.pose

    def recorte(self, pic):
        if self.tem_recorte:
            if self.u2 is None:
                try:
                    import onnxruntime as ort
                except (ImportError, OSError):
                    self.u2 = cv.dnn.readNetFromONNX(str(self.path))
                else:
                    opts = ort.SessionOptions()
                    opts.intra_op_num_threads = 2
                    opts.inter_op_num_threads = 1
                    opts.log_severity_level = 3
                    self.u2 = captura._sessao(ort, self.path, opts, (320, 320))
            dim = self.u2[2:] if isinstance(self.u2, tuple) else (320, 320)
            x = cv.resize(pic, dim, interpolation=cv.INTER_CUBIC).astype(np.float32)
            x /= max(1., float(x.max()))
            x -= np.float32([.485, .456, .406])
            x /= np.float32([.229, .224, .225])
            if isinstance(self.u2, tuple):
                saida = captura._inferir(self.u2, x)[0].squeeze()
            else:
                self.u2.setInput(np.ascontiguousarray(x.transpose(2, 0, 1)[None]))
                saida = self.u2.forward().squeeze()
            _validar(saida.ndim == 2 and np.isfinite(saida).all() and np.ptp(saida) >= .15,
                     "O U²-NetP não conseguiu distinguir um ator do fundo.")
            return cv.resize(saida, pic.shape[1::-1]) > (saida.min()+saida.max())/2
        # Usado somente em recortes com uma detecção humana confirmada.
        h, w = pic.shape[:2]
        gc = np.zeros((h, w), np.uint8)
        cv.grabCut(pic.copy(), gc, (2, 2, w-4, h-4), None, None, 2, cv.GC_INIT_WITH_RECT)
        return (gc & 1) == 1

    def mascaras(self, pic, n):
        h, w = pic.shape[:2]
        liso = _fundo_liso(pic)
        if liso is not None:
            ms = _regioes(liso)
            if len(ms) == n:
                return ms
        if self.tem_pose:
            caixas = self.dw().caixas(pic)
            if len(caixas) == n:
                ms = []
                for x, y, a, b in caixas:
                    ys = slice(max(0, int(y-b*.07)), min(h, math.ceil(y+b*1.07)))
                    xs = slice(max(0, int(x-a*.09)), min(w, math.ceil(x+a*1.09)))
                    m = np.zeros((h, w), bool)
                    m[ys, xs] = self.recorte(pic[ys, xs])
                    ms.append(m)
                return ms
            _validar(len(caixas) <= n, "Mais atores no guia que fotos fornecidas.")
        if self.tem_recorte:
            return _regioes(self.recorte(pic))
        raise ValueError("Não consegui separar os atores. Use PNG transparente ou fundo uniforme, "
                         "ou configure DWPose e U²-NetP.")


def _validar_ms(ms, n):
    _validar(len(ms) == n and all(.003 <= m.mean() <= .90 for m in ms),
             "Ator ausente ou máscara inconclusiva. Escolha um trecho com todos visíveis.")
    if n == 2:
        comum = ms[0] & ms[1]
        _validar(comum.sum() < .18*min(m.sum() for m in ms),
                 "Oclusão ambígua. Divida a tomada antes da sobreposição.")
        for m in ms:
            m[comum] = False


def _recuperar_mascaras(anterior, atuais, anterior_rgb, rgb):
    """Propague apenas regiões confirmadas pela ida e volta e pela cor.

    O detector ainda precisa localizar cada ator. Sem evidência independente
    (por exemplo, se um ator sumiu), mantenha a recusa de _associar.
    """
    if anterior_rgb is None or len(atuais) != 2 or len(anterior) != len(atuais):
        return atuais
    h, w = rgb.shape[:2]
    a = cv.cvtColor(anterior_rgb, cv.COLOR_RGB2GRAY)
    b = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    flow = cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_FAST)
    volta = flow.calc(b, a, None)
    ida = flow.calc(a, b, None)
    xy = np.indices((h, w), dtype=np.float32)[::-1].transpose(1, 2, 0) + volta

    def mover(x, modo=cv.INTER_LINEAR):
        return cv.remap(x, xy, None, modo, borderMode=cv.BORDER_CONSTANT)

    erro = np.linalg.norm(volta + mover(ida), axis=2)
    cor = cv.absdiff(rgb, mover(anterior_rgb)).mean(axis=2)
    valido = (erro < max(1.75, .008*min(w, h))) & (cor < 27)
    visiveis = [mover(m.astype(np.uint8), cv.INTER_NEAREST).astype(bool) & valido
                for m in anterior]
    ocupada = np.logical_or.reduce(atuais)
    saida = []
    usados = set()
    for m in atuais:
        comum = np.array([(m & x).sum() for x in visiveis])
        i = int(comum.argmax())
        if (i in usados or comum[i] < .32*m.sum() or
                comum.sum()-comum[i] > .15*m.sum() or
                visiveis[i].sum() < .44*anterior[i].sum()):
            return atuais
        usados.add(i)
        novo = m | (visiveis[i] & ~ocupada)
        saida.append(novo)
        ocupada |= novo
    return saida


def _tracos(pic, m):
    x, y, w, h = cv.boundingRect(m.astype(np.uint8))
    c = np.array([x+w/2, y+h/2])/pic.shape[1::-1]
    hist = cv.calcHist([pic], [0, 1, 2], m.astype(np.uint8), [6]*3, [0, 256]*3)
    return c, hist


def _associar(pic, ms, prev):
    """Associação conjunta considerando velocidade e aparência do ator no próprio guia."""
    dados = [_tracos(pic, m) for m in ms]
    if not prev:
        ordem = sorted(range(len(ms)), key=lambda k: dados[k][0][0])
        if len(ms) == 2:
            _validar(abs(dados[0][0][0]-dados[1][0][0]) > .05,
                     "Ordem inicial ambígua. Comece com um ator de cada lado.")
    else:
        custos = np.array([[np.linalg.norm(c-centro-vel) +
                            .31*cv.compareHist(hist, cor, cv.HISTCMP_BHATTACHARYYA)
                            for c, hist in dados] for centro, cor, vel, _ in prev])
        ordem = [0]
        if len(ms) == 2:
            margem = custos.trace() - custos[:, ::-1].trace()
            _validar(abs(margem) > .055, "Identidades ambíguas durante o cruzamento.")
            ordem = [0, 1] if margem < 0 else [1, 0]
        _validar(all(custos[i, k] < .58 for i, k in enumerate(ordem)),
                 "Salto de posição ou perda de identidade. Selecione outra tomada.")
    atual = []
    for i, k in enumerate(ordem):
        c, cor = dados[k]
        vel = .65*(c-prev[i][0])+.35*prev[i][2] if prev else np.zeros(2)
        area = ms[k].sum()
        if prev:
            _validar(.32 < area/prev[i][3] < 3.1,
                     "Área do ator mudou bruscamente. Verifique a máscara e as oclusões.")
        atual.append((c, cor, vel, area))
    return [ms[k] for k in ordem], atual


def ordem_entre_planos(guia, inicios, cancelar=lambda:False):
    """Match source actors to the first take even when a cut reverses screen direction."""
    seg=_Segmentador()
    primeira=None
    permutacoes=[]
    for inicio in inicios:
        with closing(_frames(guia,inicio,1,16,cancelar)) as stream:
            pic=_reduzir(next(stream),1024)
        ms=seg.mascaras(pic,2)
        _validar_ms(ms,2)
        _,atual=_associar(pic,ms,[])
        cores=[a[1] for a in atual]
        if primeira is None:
            primeira=cores
            permutacoes.append((0,1))
            continue
        custo=np.array([[cv.compareHist(a,b,cv.HISTCMP_BHATTACHARYYA)
                         for a in primeira] for b in cores])
        ids=tuple(int(k) for k in custo.argmin(axis=1))
        # A diferença precisa superar também as pequenas variações de compressão nas bordas.
        _validar(len(set(ids))==2 and all(custo[i,k]<.72 and custo[i,1-k]-custo[i,k]>.18
                    for i,k in enumerate(ids)),
                 f"Identidades ambíguas após o corte em {inicio:.2f}s. Separe as tomadas e confira a ordem das fotos.")
        permutacoes.append(ids)
    return permutacoes


def _referencias(fotos, seg, w, h):
    ref = np.full((h, w, 3), 245, np.uint8)
    ids = np.full_like(ref, 255)
    largura = w//len(fotos)
    for i, foto in enumerate(fotos):
        with Image.open(foto, formats=("JPEG", "PNG", "WEBP")) as im:
            _validar(16 <= min(im.size) and im.width*im.height <= 36000000,
                     "Dimensões inválidas na foto.")
            rgba = _reduzir(np.asarray(ImageOps.exif_transpose(im).convert("RGBA")), 1280)
        pic = np.ascontiguousarray(rgba[:, :, :3])
        alfa = rgba[:, :, 3] > 112
        if alfa.all():
            ms = seg.mascaras(pic, 1)
        else:
            # Componentes pequenos podem ser roupa, cabelo ou acessórios separados.
            _, _, stats, _ = cv.connectedComponentsWithStats(alfa.astype(np.uint8))
            _validar(np.count_nonzero(stats[1:, cv.CC_STAT_AREA] >= alfa.sum()*.23) <= 1,
                     "Duas silhuetas na mesma referência. Envie uma foto por ator.")
            ms = [alfa]
        _validar_ms(ms, 1)
        x, y, a, b = cv.boundingRect(ms[0].astype(np.uint8))
        fator = .92*min(largura/a, h/b)
        l, t = max(1, round(a*fator)), max(1, round(b*fator))
        recorte = cv.resize(pic[y:y+b, x:x+a], (l, t))
        m = cv.resize(ms[0][y:y+b, x:x+a].astype(np.uint8), (l, t)) > 0
        ox, oy = i*largura+(largura-l)//2, (h-t)//2
        ref[oy:oy+t, ox:ox+l][m] = recorte[m]
        ids[oy:oy+t, ox:ox+l][m] = _CORES[i]
    return ref, ids


def _gravar(stack, path, w, h, fps):
    out = stack.enter_context(closing(imageio_ffmpeg.write_frames(
        str(path), (w, h), fps=fps, codec="libx264", pix_fmt_out="yuv420p",
        quality=None, macro_block_size=1, ffmpeg_log_level="error",
        output_params=["-crf", "12", "-threads", "2", "-an"])))
    out.send(None)
    return out


def _amostras_controle(total, quantidade=None):
    """Keep both ends of a continuous shot on a shorter 4k+1 model grid."""
    if quantidade is None:
        return range(total)
    _validar(type(quantidade) is int and 5 <= quantidade <= total and quantidade % 4 == 1,
             "Quantidade de quadros de controle incompatível com o guia.")
    return {round(i*(total-1)/(quantidade-1)) for i in range(quantidade)}


def _processar(guia, fotos, pasta, inicio, duracao, fps, cancelar, multi=False,
               quadros_saida=None):
    _validar(1 <= len(fotos) <= 2, "Forneça uma ou duas fotos do elenco.")
    fotos = [_midia(f, (".jpg", ".jpeg", ".png", ".webp"), 64) for f in fotos]
    _validar(len(set(fotos)) == len(fotos), "Use referências separadas para cada ator.")
    trechos = _dividir(guia, inicio, duracao, fps, cancelar)
    if len(trechos) > 1:
        melhor = max(trechos, key=lambda t: t["quadros"])
        raise ValueError(f"Corte em {trechos[1]['inicio']:.4f}s. Experimente início "
                         f"{melhor['inicio']:.4f}s e duração {melhor['duracao']:.4f}s.")
    n = trechos[0]["quadros"]
    amostras = _amostras_controle(n, quadros_saida)
    seg, prev = _Segmentador(), []
    anteriores, ultimo = [], None
    arqs = {k: pasta/v for k, v in _NOMES.items()}
    if multi:
        arqs["mascara2"] = pasta/"mascara2.mp4"
    with ExitStack() as stack:
        for j, pic in enumerate(_frames(Path(guia), inicio, n, fps, cancelar)):
            pic = _reduzir(pic, 1024)
            if not j:
                h, w = pic.shape[:2]
                ref, ids = _referencias(fotos, seg, w, h)
                if multi:
                    ids = _pose(seg, ref, [np.all(ids == cor, axis=2) for cor in _CORES])
                for key, rgb in (("imagem", ref), ("mascara_referencia", ids)):
                    Image.fromarray(rgb).save(arqs[key], quality=98, subsampling=0)
                stream = _gravar(stack, arqs["video"], w, h, fps)
                ctrl = [_gravar(stack, arqs[k], w, h, fps)
                        for k in ("mascara_video", "mascara2") if k in arqs]
            _validar(pic.shape == (h, w, 3), "Resolução variável no guia.")
            try:
                ms = seg.mascaras(pic, len(fotos))
                _validar_ms(ms, len(fotos))
                if seg.tem_pose and not multi and _fundo_liso(pic) is None:
                    ms = _recuperar_mascaras(anteriores, ms, ultimo, pic)
                    _validar_ms(ms, len(fotos))
                ms, prev = _associar(pic, ms, prev)
                anteriores, ultimo = ms, pic
            except ValueError as exc:
                raise ValueError(f"Guia em {inicio+j/fps:.4f}s. {exc}") from exc
            # Track every input frame, then sample RGB and identity masks together.
            if j not in amostras:
                continue
            stream.send(_pose(seg, pic, ms) if multi else pic)
            if multi:
                for out, m in zip(ctrl, ms):
                    out.send(np.repeat(m[:, :, None], 3, axis=2).astype(np.uint8)*255)
            else:
                mapa = np.zeros_like(pic)
                for cor, m in zip(_CORES, ms):
                    mapa[m] = cor
                ctrl[0].send(mapa)
    for p in arqs.values():
        if p.suffix == ".mp4":
            for _ in _frames(p, 0, len(amostras), fps, cancelar):
                pass
    return arqs


def preparar(guia: Path, fotos: list[Path], pasta: Path, inicio: float, duracao: float,
             *, cancelar=lambda: False, quadros_saida=None) -> dict:
    """Prepara apenas uma tomada a 16 fps. Não substitui arquivos ou atores."""
    pasta = Path(pasta).absolute()
    _validar(pasta.resolve() == pasta, "Use uma pasta de trabalho local sem links.")
    pasta.mkdir(parents=True, exist_ok=True)
    gravados = {}
    with tempfile.TemporaryDirectory(prefix="crossing-guia-") as d:
        fontes = _processar(guia, fotos, Path(d), inicio, duracao, 16, cancelar,
                            quadros_saida=quadros_saida)
        try:
            for k, p in fontes.items():
                dest = pasta / p.name
                with p.open("rb") as src, dest.open("xb") as dst:
                    gravados[k] = dest
                    shutil.copyfileobj(src, dst)
        except BaseException:
            for dest in gravados.values():
                dest.unlink(missing_ok=True)
            raise
    return gravados


def _pose(seg, pic, ms):
    """Controles DWPose em tela RGB com corpo, rosto e dedos detectados."""
    import coreografia

    h, w = pic.shape[:2]
    pessoas, detalhes = [], []
    for m in ms:
        caixa = cv.boundingRect(m.astype(np.uint8))
        pts, full = seg.dw().corpo(pic, caixa, completo=True)
        _validar(np.count_nonzero(pts[:, 2]) >= 7 and np.count_nonzero(pts[[2, 5, 8, 11], 2]) >= 2,
                 "DWPose inconclusivo. Use referências e guia de corpo inteiro.")
        pts[:, :2] *= (w, h)
        xy = pts[pts[:, 2] > 0, :2].astype(int)
        perto = cv.dilate(m.astype(np.uint8), np.ones((9, 9), np.uint8))
        _validar(perto[xy[:, 1].clip(0, h-1), xy[:, 0].clip(0, w-1)].mean() >= .6,
                 "A pose não corresponde ao ator na máscara.")
        pessoas.append(pts)
        if len(full) == 133:
            full[:, :2] *= (w, h)
            detalhes.append(full)

    tela = coreografia.esqueleto(pessoas, w, h)
    for pts in detalhes:
        for x, y, c in pts[23:91]:
            if c > .3:
                cv.circle(tela, (round(x), round(y)), 1, (255, 255, 255), -1, cv.LINE_AA)
        for mao in (pts[91:112], pts[112:133]):
            for k in range(1, 21):
                a, b = mao[0 if k % 4 == 1 else k-1], mao[k]
                if min(a[2], b[2]) <= .3:
                    continue
                cor = cv.cvtColor(np.uint8([[[(k-1)*9, 255, 255]]]), cv.COLOR_HSV2RGB)[0, 0]
                cv.line(tela, tuple(np.int32(a[:2])), tuple(np.int32(b[:2])),
                        tuple(map(int, cor)), 2, cv.LINE_AA)
    return tela


def executar_gpu(motor: str, guia: Path, fotos: list[Path], pasta: Path, inicio: float,
                 quadros: int, texto: str, semente: int = 0, cancelar=lambda: False) -> Path:
    """Geração síncrona dentro da tarefa do chamador, sem criar outra tarefa ou publicar."""
    import re
    import neural
    import neural_atores as na

    neural._parar(cancelar)
    _validar(motor in na.FORMATOS, "Selecione scail-2 ou multianimate.")
    multi = motor == "multianimate"
    _validar(len(fotos) == 2 if multi else len(fotos) in (1, 2),
             "MultiAnimate exige dois atores. SCAIL-2 aceita um ou dois.")
    _validar(type(quadros) is int and 17 <= quadros <= (81 if multi else 241) and quadros % 4 == 1,
             "Use 4k+1 quadros, de 17 a 81 no MultiAnimate ou 17 a 241 no SCAIL-2.")
    _validar(type(semente) is int and 0 <= semente < 2**31, "Semente inválida.")
    _validar(isinstance(texto, str) and 0 < len(texto.strip()) <= 3000
             and not re.search(r"[\\/\x00-\x1f]|\.\.|(?:https?|file|data):", texto, re.I),
             "Descreva o plano sem endereços nem caminhos.")
    perfil = na._perfil(motor)
    _validar(perfil["disponivel"], "Motor indisponível. " + ", ".join(perfil["ausentes"][:4]))
    if multi:
        _validar(captura.diagnostico()["disponivel"], "MultiAnimate automático requer DWPose.")
    raiz = na._raiz(motor)
    _validar(raiz is not None, "Ambiente do motor indisponível.")
    pasta = Path(pasta).absolute()
    destino = pasta/"resultado_gpu.mp4"
    _validar(pasta.resolve() == pasta and not destino.exists(),
             "Escolha uma pasta de tarefa local sem resultado anterior.")
    w, h, fps = na.FORMATOS[motor]
    formato = dict(largura=w, altura=h, fps=fps, quadros=quadros)
    op = dict(motor=motor, texto=texto, semente=semente, substituir=False, lora=None, forca_lora=1.)
    with tempfile.TemporaryDirectory(prefix="crossing-auto-gpu-") as d:
        temp = Path(d).resolve()
        _validar(shutil.disk_usage(temp).free > 1024*neural.MIB, "Espaço temporário insuficiente.")
        saidas = _processar(guia, fotos, temp, inicio, quadros/fps, fps, cancelar, multi)
        videos = [saidas["video"], saidas["mascara_video"]]
        if multi:
            videos.append(saidas["mascara2"])
        arquivos = (saidas["imagem"], saidas["mascara_referencia"], [], videos)
        cfg = na._preparar(op, formato, arquivos, temp, cancelar)
        code = na._processo(raiz, cfg, temp, cancelar, na.PRAZO)
        _validar(code != 14, "VRAM insuficiente no motor selecionado.")
        _validar(code == 0, f"Falha de inferência no motor {motor}.")
        neural._parar(cancelar)
        final = Path(cfg["saida"])
        _validar(final.is_file() and final.resolve() == final and final.stat().st_nlink == 1
                 and 0 < final.stat().st_size <= 512*neural.MIB, "Saída inválida do motor.")
        meta = neural._verificar(final, formato, temp, cancelar)
        _validar(not meta["audio"], "O motor retornou áudio inesperado.")
        neural._parar(cancelar)
        pasta.mkdir(parents=True, exist_ok=True)
        with final.open("rb") as src, destino.open("xb") as dst:
            try:
                shutil.copyfileobj(src, dst)
                dst.flush()
            except BaseException:
                dst.close()
                destino.unlink(missing_ok=True)
                raise
    return destino
