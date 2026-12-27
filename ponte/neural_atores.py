"""Transferência temporal por elenco em ambientes de inferência separados do MCP."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import time
from typing import Literal

from PIL import Image
import numpy as np

import filme as f
import midia
import neural
import worker_elenco as worker

Motor = Literal["scail-2", "multianimate"]
AMBIENTES = {"scail-2": "CROSSING_SCAIL2", "multianimate": "CROSSING_MULTIANIMATE"}
FORMATOS = {"scail-2": (896, 512, 16), "multianimate": (832, 480, 15)}
PRAZO = 24 * 3600
exigir = neural._exigir


def _raiz(motor):
    valor = os.environ.get(AMBIENTES[motor])
    if valor is None and os.name=="posix":
        instalado=Path("/opt/crossing-modelos")/motor
        if instalado.is_dir():valor=str(instalado)
    if not valor:
        return None
    p = Path(valor)
    exigir(p.is_absolute() and not str(p).startswith(("//", "\\\\"))
           and not p.is_relative_to(f.HOME) and not p.is_relative_to(f.BASE))
    neural._protegido(p, True)
    return p


def _arquivo(path):
    if not path.is_file() or path.resolve() != path:
        return False
    st = path.lstat()
    return (stat.S_ISREG(st.st_mode) and st.st_size > 0 and
            (os.name != "posix" or st.st_uid in (0, os.geteuid()) and not st.st_mode & 0o022))


def _python(base):
    return base / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _ambiente():
    # Nenhuma credencial ou variável de configuração da conexão é herdada.
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "HOME", "USERPROFILE", "LANG", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR",
        "WINDIR", "LOCALAPPDATA", "CUDA_VISIBLE_DEVICES", "CUDA_PATH", "LD_LIBRARY_PATH",
        "ROCR_VISIBLE_DEVICES", "HIP_VISIBLE_DEVICES", "PYTORCH_CUDA_ALLOC_CONF",
    }}
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
               MODELSCOPE_OFFLINE="1", TOKENIZERS_PARALLELISM="false", WANDB_DISABLED="true")
    return env


def _processo(base, pedido, pasta, cancelar, segundos):
    caminho = pasta / "entrada.json"
    caminho.write_text(json.dumps(pedido, ensure_ascii=True), encoding="ascii")
    neural._parar(cancelar)
    argv = [str(_python(base)), "-I", "-B", str(Path(worker.__file__).resolve()), str(caminho)]
    with subprocess.Popen(argv, cwd=base, env=_ambiente(), creationflags=midia.FLAGS,
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL) as proc:
        limite = time.monotonic() + segundos
        try:
            while proc.poll() is None:
                neural._parar(cancelar)
                if time.monotonic() >= limite:
                    raise TimeoutError("Tempo esgotado no ambiente neural.")
                time.sleep(.2)
            return proc.returncode
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def _perfil(motor, sondar=True):
    w, h, fps = FORMATOS[motor]
    faltam = []
    loras = []
    checado = False
    try:
        base = _raiz(motor)
        if not base:
            faltam.append(AMBIENTES[motor])
        else:
            if not _python(base).is_file():
                faltam.append("Python do ambiente .venv")
            for arquivo in worker.REQUISITOS[motor]:
                if not _arquivo(base / arquivo):
                    faltam.append(arquivo)
            if motor == "scail-2":
                loras = sorted(p.stem for p in (base / "loras").glob("*.safetensors")
                               if neural._nome(p.stem) and _arquivo(p))[:128]
            if sondar and not faltam:
                with tempfile.TemporaryDirectory(prefix="crossing-checagem-") as tmp:
                    code = _processo(base, dict(modo="sondar", motor=motor), Path(tmp),
                                     lambda: False, 45)
                    checado = True
                    if code:
                        faltam.append({11: "GPU via PyTorch", 13: "Python 3.10 a 3.12"}.get(
                            code, "Dependências ou versão do projeto incompatíveis"))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
        faltam.append("Ambiente ausente, sem resposta ou recusado por permissões.")
    return dict(motor=motor, largura=w, altura=h, fps=fps, ambiente_conferido=checado,
                disponivel=checado and not faltam, ausentes=faltam, loras=loras,
                entradas=("Imagem + máscara colorida, guia + máscara de vídeo. Vistas extras opcionais."
                          if motor == "scail-2" else
                          "Imagem conjunta, pose de referência, guia DWPose e um vídeo de máscara para cada um dos 2 ou 3 atores."))


def diagnosticar_elenco_neural() -> dict:
    """Confira SCAIL-2 e MultiAnimate sem carregar pesos. A sondagem verifica imports e GPU,
    não garante memória suficiente ou compatibilidade dos pesos. Não há download nem substituição."""
    import captura,rede_gesto
    return dict(motores=[_perfil(m) for m in AMBIENTES], ferramenta="animar_elenco_neural",
                trajetoria_cpu=dict(ferramenta="transferir_coreografia",extrator=captura.diagnostico()["disponivel"],
                    instalado=rede_gesto.ARQUIVO.is_file(),natureza="Esqueleto 2D. Exige elenco articular e cenário. Sem difusão ou troca automática de motor."),
                limite="Valide uma tomada curta. A fidelidade de cada ator requer revisão.")


def _pedido(op):
    motor = op["motor"]
    exigir(motor in AMBIENTES, "Motor de elenco inválido.")
    sc = motor == "scail-2"
    w, h, fps = FORMATOS[motor]
    n = op["quadros"]
    exigir(type(n) is int and 17 <= n <= (241 if sc else 81) and n % 4 == 1,
           "Use 4k+1 quadros, entre 17 e 241 no SCAIL-2 ou 17 e 81 no MultiAnimate.")
    texto = op["texto"]
    exigir(isinstance(texto, str) and 0 < len(texto.strip()) <= 3000 and
           not re.search(r"[\\/\x00-\x1f]|\.\.|(?:https?|file|data):", texto, re.I),
           "Descreva o plano sem endereços nem caminhos.")
    exigir(type(op["substituir"]) is bool and type(op["semente"]) is int
           and 0 <= op["semente"] < 2**31, "Semente ou modo de troca inválido.")
    lora, forca = op["lora"], op["forca_lora"]
    exigir((lora is None or sc and neural._nome(lora)) and type(forca) in (int, float)
           and 0 <= forca <= 2 and (lora is not None or forca == 1),
           "Use somente uma LoRA de SCAIL-2 listada, com força de 0 a 2.")
    mascaras, vistas, mv = op["mascaras"], op["vistas"], op["mascaras_vistas"]
    exigir(all(isinstance(x, list) for x in (mascaras, vistas, mv)) and
           len(vistas) == len(mv) <= 5, "Cada vista adicional requer uma máscara, no máximo cinco.")
    if sc:
        exigir(len(mascaras) == 1 and op["mascara_referencia"] and not op["pose_referencia"],
               "SCAIL-2 exige mascara_referencia e um único vídeo de máscaras de identidade.")
    else:
        exigir(2 <= len(mascaras) <= 3 and op["pose_referencia"] and not op["mascara_referencia"]
               and not vistas and not op["substituir"],
               "MultiAnimate exige pose_referencia e uma máscara para cada um dos 2 ou 3 atores, sem modo de troca.")

    def imagem(nome):
        exigir(isinstance(nome, str) and 1 <= len(nome) <= 220 and not nome.startswith("@"),
               "Use somente a arte fornecida pela conexão.")
        p = f.recurso(nome, f.FOTOS)
        neural._foto(p)
        return p

    def par(origem, controle):
        a, b = imagem(origem), imagem(controle)
        exigir(a != b and neural._foto(a) == neural._foto(b),
               "Referência e seu controle precisam de arquivos distintos e dimensões iguais.")
        return a, b

    ref, controle = par(op["referencia"], op["mascara_referencia"] if sc else op["pose_referencia"])
    pares = [par(a, b) for a, b in zip(vistas, mv)]
    videos = []
    for nome in [op["guia"], *mascaras]:
        exigir(isinstance(nome, str) and 1 <= len(nome) <= 220, "Identificador de vídeo inválido.")
        p = f.recurso(nome, f.VIDEOS)
        exigir(p.stat().st_size <= 512 * neural.MIB and p not in videos,
               "Use vídeos distintos com até 512 MiB cada.")
        info = midia.sondar(p)
        exigir(info["duracao"] + .01 >= n / fps, "Controle curto. Reduza quadros ou forneça o movimento completo.")
        if videos:
            exigir(all(info[k] == guia[k] for k in ("largura", "altura"))
                   and abs(info["duracao"] - guia["duracao"]) <= .5 / fps,
                   "A máscara e o guia precisam de resolução e duração iguais.")
        else:
            guia = info
        videos.append(p)
    formato = dict(largura=w, altura=h, quadros=n, fps=fps)
    return formato, (ref, controle, pares, videos)


def animar_elenco_neural(motor: Motor, referencia: f.Arquivo, guia: f.Arquivo, texto: str,
                         mascaras: list[f.Arquivo], mascara_referencia: f.Arquivo | None = None,
                         pose_referencia: f.Arquivo | None = None, substituir: bool = False,
                         semente: int = 0, validar_apenas: bool = True, quadros: int = 49,
                         vistas: list[f.Arquivo] | None = None,
                         mascaras_vistas: list[f.Arquivo] | None = None,
                         lora: str | None = None, forca_lora: float = 1.) -> dict:
    """Transfira uma tomada sem cortes do início do guia para o elenco indicado.
    SCAIL-2 (16 fps) exige referência, sua máscara e um guia com um vídeo de máscaras
    com cores de identidade correspondentes. Aceita substituição e vistas extras pareadas.
    MultiAnimate (15 fps) exige uma imagem com os atores juntos, pose_referencia,
    guia DWPose e 2 ou 3 vídeos de máscaras individuais ordenados. Use 4k+1 quadros.
    O padrão confere entradas e ambiente. validar_apenas=false enfileira a inferência privada.
    Não repete o final do guia. Revise a identidade e o contato antes de interpolar."""
    exigir(type(validar_apenas) is bool, "validar_apenas precisa ser booleano.")
    op = dict(motor=motor, referencia=referencia, guia=guia, texto=texto, mascaras=mascaras,
              mascara_referencia=mascara_referencia, pose_referencia=pose_referencia,
              substituir=substituir, semente=semente, quadros=quadros, vistas=[] if vistas is None else vistas,
              mascaras_vistas=[] if mascaras_vistas is None else mascaras_vistas,
              lora=lora, forca_lora=forca_lora)
    formato, arquivos = _pedido(op)
    estado = _perfil(motor)
    if lora and lora not in estado["loras"]:
        estado["ausentes"].append("LoRA não aprovada para SCAIL-2.")
        estado["disponivel"] = False
    if validar_apenas:
        return dict(**estado, quadros=quadros, duracao=quadros/formato["fps"],
                    executado=False, avisos=[
                        "Amostragem a partir do início, com ajuste proporcional e barras. Saída sem som.",
                        "A validação de conteúdo das máscaras ocorre antes da inferência, na tarefa."])
    exigir(estado["disponivel"], "Sem inferência: " + ", ".join(estado["ausentes"][:4]))
    import tarefas
    return tarefas.iniciar("guiado", {"elenco_neural": op})


def _video(entrada, pasta, formato, cancelar):
    """Guia e máscaras usam o mesmo relógio, sem estender o último quadro."""
    w, h, fps, n = (formato[k] for k in ("largura", "altura", "fps", "quadros"))
    saida = pasta / (f.uid() + ".mp4")
    filtros = (f"setpts=PTS-STARTPTS,fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,"
               f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    neural._ffmpeg(["-max_pixels", "36000000", "-threads", "2", *midia.entrada(entrada),
                    "-map", "0:V:0", "-an", "-map_metadata", "-1", "-map_chapters", "-1",
                    "-vf", filtros, "-frames:v", str(n), "-c:v", "libx264", "-threads", "2",
                    "-crf", "12", "-pix_fmt", "yuv420p", "-fs", str(128 * neural.MIB), str(saida)], cancelar)
    exigir(0 < saida.stat().st_size < 128 * neural.MIB, "Falha ao preparar o vídeo de controle.")
    neural._verificar(saida, formato, pasta, cancelar)
    return str(saida)


def _validar_mascaras(mascaras, n, pasta, cancelar):
    vistos = []
    for video in mascaras:
        amostra = pasta / (f.uid() + ".rgb")
        neural._ffmpeg([*midia.entrada(Path(video)), "-map", "0:V:0", "-an", "-vf", "scale=96:54",
                        "-pix_fmt", "rgb24", "-frames:v", str(n), "-threads", "1", "-f", "rawvideo",
                        str(amostra)], cancelar)
        pixels = np.fromfile(amostra, dtype=np.uint8)
        exigir(pixels.size == n*96*54*3, "Máscara truncada.")
        pixels = pixels.reshape(n, -1, 3)
        exigir((np.ptp(pixels, axis=1) > 30).any(), "Máscara sem região de personagem.")
        if len(mascaras) > 1:
            ativo = (pixels > 127).any(axis=-1)
            exigir(ativo.any(), "Máscara de ator vazia.")
            for anterior in vistos:
                uniao = np.count_nonzero(anterior | ativo)
                exigir(np.count_nonzero(anterior & ativo) < .96*uniao, "Máscaras de atores duplicadas.")
            vistos.append(ativo)


def _preparar(op, formato, arquivos, pasta, cancelar):
    ref, controle, pares, videos = arquivos
    def imagem(path, validar=False):
        if validar:
            with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as img:
                exigir(any(b-a > 30 for a, b in img.convert("RGB").getextrema()),
                       "Máscara ou pose de referência vazia.")
        normal, _ = neural._preparar(path, pasta, formato, cancelar)
        return str(normal)
    pedido = {k: op[k] for k in ("motor", "texto", "semente", "substituir", "lora", "forca_lora")}
    pedido.update(formato, modo="executar", referencia=imagem(ref), saida=str(pasta/"saida.mp4"),
                  vistas=[imagem(a) for a, _ in pares], mascaras_vistas=[imagem(b, True) for _, b in pares],
                  guia=_video(videos[0], pasta, formato, cancelar),
                  mascaras=[_video(p, pasta, formato, cancelar) for p in videos[1:]])
    chave = "mascara_referencia" if op["motor"] == "scail-2" else "pose_referencia"
    pedido[chave] = imagem(controle, True)
    _validar_mascaras(pedido["mascaras"], formato["quadros"], pasta, cancelar)
    return pedido


def executar(op, progress, cancel):
    """Revalide o ambiente e os caminhos privados ao retirar da fila."""
    neural._parar(cancel)
    progress(.02, "Conferindo entradas e ambiente neural.")
    formato, arquivos = _pedido(op)
    perfil = _perfil(op["motor"])
    exigir(perfil["disponivel"], "Motor indisponível: " + ", ".join(perfil["ausentes"][:4]))
    exigir(not op["lora"] or op["lora"] in perfil["loras"], "LoRA ausente ou não autorizada.")
    base = _raiz(op["motor"])
    exigir(base is not None, "O ambiente do operador mudou.")
    with tempfile.TemporaryDirectory(prefix="crossing-elenco-") as tmp:
        pasta = Path(tmp).resolve()
        exigir(shutil.disk_usage(pasta).free > 1024*neural.MIB, "Espaço temporário insuficiente.")
        progress(.08, "Sincronizando as máscaras por ator e o guia temporal.")
        cfg = _preparar(op, formato, arquivos, pasta, cancel)
        progress(.23, "Gerando a tomada no motor " + op["motor"] + ".")
        code = _processo(base, cfg, pasta, cancel, PRAZO)
        exigir(code != 14, "VRAM insuficiente na geração do elenco.")
        exigir(code == 0, "Falha de inferência. Confira a versão do motor, os pesos e o equipamento.")
        neural._parar(cancel)
        progress(.94, "Validando todos os quadros antes de publicar.")
        final = Path(cfg["saida"])
        exigir(final.is_file() and final.resolve() == final and final.stat().st_nlink == 1
               and 0 < final.stat().st_size <= 512*neural.MIB, "MP4 de saída ausente ou inválido.")
        meta = neural._verificar(final, formato, pasta, cancel)
        exigir(not meta["audio"], "O motor deve retornar somente o vídeo solicitado.")
        neural._parar(cancel)
        destino = f.pasta("gerados") / ("elenco-" + f.uid() + ".mp4")
        fonte = midia.publicar(final, destino)
        return dict(fonte=fonte, motor=op["motor"], semente=op["semente"], lora=op["lora"],
                    quadros=formato["quadros"], fps=formato["fps"], **meta,
                    revisao="Confira rostos, mãos, oclusões e os quadros de contato antes da montagem.")
