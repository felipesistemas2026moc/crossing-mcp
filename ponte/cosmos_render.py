"""Offline CPU renderer. Reopen catalog entries by digest, never by external URL."""

import json
import subprocess
import tempfile
from math import sin
from pathlib import Path

import cv2 as cv
import filme
import midia
import numpy as np
from cosmos_catalogo import caminho, por_sha
from cosmos_orbita import brilho, ler_foto, rgb, ruido
from PIL import Image


def movimento(p, w, h, maximo=4096):
    path = caminho(por_sha(p["midia"]["sha"])) if "midia" in p else filme.recurso(p["imagem"], filme.FOTOS)
    foto = ler_foto(path, maximo)
    sh, sw = foto.shape[:2]
    rng = np.random.default_rng(p["semente"])
    interno = None
    if p.get("movimento"):
        from cosmos_campos import preparar

        interno = preparar(foto, p["movimento"], w, h, rng)
    fx = p["tema"] if p["motor"] == "ambiente" else ""
    m = min(w, h)
    if not interno and fx in ("jupiter", "venus", "netuno"):
        fog = ruido(rng, w, h)
        y, x = np.mgrid[:h, :w].astype("f")
    dust = rng.random((115, 3))

    def frame(t):
        pose = 0.5 if p.get("camera_fixa") else t
        if "camera" in p:
            from cosmos_atlas import camera

            scale, x0, y0 = camera(p["camera"], pose, sw, sh, w, h)
        else:
            scale = max(w / sw, h / sh) * (1.01 + pose * 0.079)
            x0 = -(sw * scale - w) * (0.45 + 0.1 * pose)
            y0 = -(sh * scale - h) * (0.54 - 0.08 * pose)
        if interno:
            return interno(t, scale, x0, y0)
        img = cv.warpAffine(foto, np.float32([[scale, 0, x0], [0, scale, y0]]), (w, h), flags=cv.INTER_CUBIC)
        if fx in ("jupiter", "venus", "netuno"):
            vapor = cv.remap(
                fog, x + t * 0.18 * w, y + t * 0.12 * h, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT
            )
            mist = np.clip((vapor - 0.14) * 0.125, 0, 0.35)[..., None]
            img = rgb(
                img * (1 - mist) + mist * np.float32([168, 206, 234] if fx == "netuno" else [255, 208, 137])
            )
            if fx == "jupiter":
                flash = sum(np.exp(-(((t - u) * 79) ** 2)) for u in [0.23, 0.28, 0.74])
                brilho(
                    img,
                    x0 + sw * scale * 0.66,
                    y0 + sh * scale * 0.34,
                    h * 0.59,
                    np.array([155, 175, 240]) * flash,
                )
        if fx == "lua":
            # Ballistic ejecta at touchdown. No atmospheric haze.
            for a, b, c in dust:
                u = t * 1.75 - 0.68 - c * 0.79
                if u <= 0 or u >= 1:
                    continue
                xx = int(w * (0.5 + (a - 0.5) * (u + 0.24)))
                yy = int(h * (0.94 - 1.03 * b * u * (1 - u)))
                cv.line(
                    img,
                    (xx, yy),
                    (xx + int((a - 0.5) * m * 0.02), yy + int((u - 0.5) * m * 0.01)),
                    (179, 170, 161),
                    1,
                    cv.LINE_AA,
                )
        if fx in ("webb", "juno"):
            for a, b in (
                [(0.31, 0.14), (0.61, 0.32), (0.88, 0.18)]
                if fx == "juno"
                else [(0.345, 0.343), (0.5, 0.094), (0.642, 0.353)]
            ):
                pulse = np.exp(-360 * (t - a) ** 2)
                brilho(
                    img,
                    x0 + a * sw * scale,
                    y0 + b * sh * scale,
                    m * 0.078,
                    np.array([206, 187, 122]) * pulse,
                )
        if fx == "saturno":
            for a, b, c in dust:
                z = 1 - ((b + t * 0.66) % 1) * 0.87
                u = int((0.5 + (a - 0.5) / z) * w)
                v = int(y0 + sh * scale * (0.55 + 0.073 / z))
                r = max(1, int(c * m * 0.004 / z))
                cv.circle(img, (u, v), r, (74, 61, 55), -1, cv.LINE_AA)
                cv.ellipse(img, (u, v), (r, r), 0, 157, 288, (251, 206, 161), max(1, r // 3), cv.LINE_AA)
        if fx == "nave":
            for v in [0.405, 0.47, 0.536]:
                brilho(
                    img,
                    x0 + 0.914 * sw * scale,
                    y0 + v * sh * scale,
                    m * 0.099,
                    np.array([79, 158, 255]) * (0.65 + 0.32 * sin(t * 66 + v)),
                )
        if fx == "buraco_negro":
            for a, b, c in dust:
                u = a * 6.283 + t * (1.2 + c * 2)
                v = 0.55 + 0.066 * b * sin(u)
                if v < 0.55:
                    continue
                brilho(
                    img,
                    x0 + (0.5 + 0.43 * b * np.cos(u)) * scale * sw,
                    y0 + v * sh * scale,
                    m * 0.02,
                    (219, 84, 24),
                )
        return img

    return frame


def quadros(p, w, h, fps, still):
    n = p["quadros"]
    motor = p["motor"]
    if motor == "cinema":
        from cosmos_cena3d import preparar

        fn = preparar(p, w, h)
        for i in [int(0.59 * n)] if still else range(n):
            yield fn(i / max(n - 1, 1))
        return
    if motor == "laboratorio":
        from cosmos_laboratorio import preparar

        lab = preparar(p, w, h)
        for i in [int(0.59 * n)] if still else range(n):
            yield lab(i / max(n - 1, 1))
        return
    if motor in ("filmagem", "animacao"):
        path = caminho(por_sha(p["midia"]["sha"]))
        f = f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
        if motor == "animacao":
            # Keep both detectors and graph axes visible in portrait and square exports.
            f = f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
        cmd = (
            midia.BASE
            + midia.entrada(path, (n / 2) / fps if still else 0)
            + [
                "-an",
                "-vf",
                f,
                "-frames:v",
                str(1 if still else n),
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
                "pipe:1",
            ]
        )
        with subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=midia.FLAGS
        ) as proc:
            try:
                for i in range(1 if still else n):
                    b = proc.stdout.read(w * h * 3)
                    if len(b) != w * h * 3:
                        raise ValueError("COSMOS_CLIP: a filmagem terminou antes da tomada.")
                    yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
                if proc.wait(timeout=20):
                    raise ValueError("COSMOS_CLIP: falha de decodificação.")
            finally:
                if proc.poll() is None:
                    proc.kill()
        return
    if p.get("viagem"):
        from cosmos_voo import preparar

        voo = preparar(p, w, h, p["viagem"])
        for i in [int(0.59 * n)] if still else range(n):
            yield voo(i / max(n - 1, 1))
        return
    if motor in ("estrela", "supernova", "voo_luz", "buraco_negro"):
        from cenas_autonomas import _espaco

        fn, _ = _espaco(motor, w, h, n, fps, p["semente"])
    else:
        if motor == "imersao":
            from cosmos_atmosfera import preparar

            proc = preparar(p, w, h)
        elif motor in ("foto", "ambiente"):
            proc = movimento(p, w, h)
        elif p.get("mapas"):
            from cosmos_orbita import preparar

            proc = preparar(p, w, h)
        else:
            from cosmos_fisica import preparar

            proc = preparar(p, w, h)
        fn = lambda i: proc(i / max(n - 1, 1))
    for i in [int(0.59 * n)] if still else range(n):
        yield fn(i)


def exportar(plan, progress, cancel):
    from contextlib import closing

    cv.setNumThreads(2)
    w, h, fps = (plan[k] for k in ("largura", "altura", "fps"))
    ident = "cosmos-" + filme.uid()
    dst = filme.pasta("exportados")
    still = plan["saida"] == "imagens"
    from cosmos_texto import preparar, sobrepor
    from desktop import speech
    if cancel():
        raise InterruptedError()
    cues = preparar(plan, lambda f, msg: progress(f*.15, msg), cancel)
    outputs = []
    with tempfile.TemporaryDirectory(prefix="crossing-cosmos-") as d:
        tmp = Path(d)
        proc = None
        try:
            if not still:
                movie = tmp / (ident + ".mp4")
                cmd = midia.BASE + [
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-s",
                    f"{w}x{h}",
                    "-r",
                    str(fps),
                    "-i",
                    "pipe:0",
                ]
                from cosmos_propulsao import propulsao

                fx = propulsao(plan, tmp)
                if fx and plan["audio_narracao"]:
                    voice = filme.recurso(plan["audio_narracao"], filme.AUDIOS)
                    cmd += midia.entrada(voice) + midia.entrada(fx) + [
                        "-filter_complex",
                        "[1:a]apad[v];[2:a]volume=0.4[s];[v][s]amix=inputs=2:duration=shortest:normalize=0,alimiter=limit=0.96[a]",
                        "-map", "0:v", "-map", "[a]", "-c:a", "aac", "-b:a", "192k",
                    ]
                elif fx:
                    cmd += midia.entrada(fx) + ["-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k"]
                elif plan["audio_narracao"]:
                    voice = filme.recurso(plan["audio_narracao"], filme.AUDIOS)
                    cmd += midia.entrada(voice) + [
                        "-map",
                        "0:v",
                        "-map",
                        "1:a:0",
                        "-af",
                        "apad",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                    ]
                else:
                    cmd += ["-an"]
                cmd += [
                    "-t",
                    str(plan["duracao"]),
                    "-c:v",
                    "libx264",
                    "-threads",
                    "3",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "16",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(movie),
                ]
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=midia.FLAGS,
                )
            count = 0
            from cosmos_qualidade import Audit

            for j, p in enumerate(plan["planos"]):
                audit = None if still else Audit(p["quadros"])
                if cancel():
                    raise InterruptedError()
                overlay = sobrepor(p, w, h, fps, cues) if not still or p.get("destaque") else None
                with closing(quadros(p, w, h, fps, still)) as frames:
                    for img in frames:
                        if cancel():
                            raise InterruptedError()
                        if img.shape != (h, w, 3) or img.dtype != np.uint8:
                            raise ValueError("COSMOS_FORMATO: quadro inválido.")
                        if still:
                            f = tmp / f"{ident}-{j + 1:03}.png"
                            Image.fromarray(overlay(img, count) if overlay else img).save(f, compress_level=3)
                            outputs.append(f)
                        else:
                            audit.add(img)
                            proc.stdin.write(overlay(img, count).tobytes())
                        count += 1
                        if still or count % 6 == 1:
                            progress(
                                0.15 + 0.78 * count / (len(plan["planos"]) if still else plan["quadros"]),
                                f"Plano {j + 1} de {len(plan['planos'])} · {p['motor']}",
                            )
                if audit:
                    p["auditoria"] = audit.report(p)
            if proc:
                proc.stdin.close()
                if proc.wait(timeout=180):
                    raise ValueError("COSMOS_MP4: falha de codificação. Confira o áudio e a mídia.")
                check = midia.sondar(movie)
                if (
                    (check["largura"], check["altura"]) != (w, h)
                    or abs(check["duracao"] - plan["duracao"]) > 0.08
                    or count != plan["quadros"]
                ):
                    raise ValueError("COSMOS_MP4: duração ou formato inesperado.")
                outputs.append(movie)
        finally:
            if proc and proc.poll() is None:
                proc.kill()
                proc.wait()
            if proc and not proc.stdin.closed:
                try:
                    proc.stdin.close()
                except BrokenPipeError:
                    pass
        if cancel():
            raise InterruptedError()
        if cues:
            srt = tmp / (ident + ".srt")
            srt.write_text(speech.srt(cues), encoding="utf-8-sig")
            plan["srt"] = srt.name
        manifest = tmp / (ident + ".json")
        manifest.write_text(
            json.dumps(
                dict(
                    plan,
                    arquivos=[p.name for p in outputs],
                    creditos=[
                        "Textures by Solar System Scope, CC BY 4.0, https://www.solarsystemscope.com/textures/ (reprojected and animated)",
                        "https://creativecommons.org/licenses/by/4.0/",
                        "NASA media, original credits and source pages per shot",
                        "https://www.nasa.gov/nasa-brand-center/images-and-media/",
                        "NASA Exoplanet Archive / Caltech-IPAC, PSCompPars",
                    ],
                ),
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        escritos = []
        try:
            for f in outputs + ([srt] if cues else []) + [manifest]:
                escritos.append(midia.publicar(f, dst / f.name))
        except BaseException:
            for ref in escritos:
                (filme.HOME / ref).unlink(missing_ok=True)
            raise
        return dict(
            arquivo=escritos[0],
            arquivos=escritos[:len(outputs)],
            legendas=escritos[-2] if cues else None,
            metodo_legendas=plan["metodo_legendas"],
            trechos_legenda=len(cues),
            correspondencia_roteiro=plan.get("correspondencia_roteiro"),
            manifesto=escritos[-1],
            quadros=count,
            planos=len(plan["planos"]),
            duracao=None if still else plan["duracao"],
            largura=w,
            altura=h,
            avisos=[msg for p in plan["planos"] for msg in p["avisos"]],
        )
