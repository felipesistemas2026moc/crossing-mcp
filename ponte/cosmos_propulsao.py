"""Opt-in synthesized mechanical effects. Write in shot-sized blocks, no network or music."""

import wave
import cv2 as cv
import numpy as np


def propulsao(plan, tmp):
    if not any(p.get("direcao", {}).get("som") for p in plan["planos"]):
        return None
    rate = 48000
    file = tmp / "propulsao.wav"
    with wave.open(str(file), "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "NONE"))
        for p in plan["planos"]:
            n = p["quadros"] * rate // plan["fps"]
            conf = p.get("direcao", {})
            if not conf.get("som"):
                wav.writeframes(bytes(2 * n))
                continue
            rng = np.random.default_rng(p["semente"])
            t = np.arange(n, dtype="f") / n

            def noise(f):
                samples = rng.standard_normal((1, max(3, round(n * f / rate))), dtype=np.float32)
                return cv.resize(samples, (n, 1), interpolation=cv.INTER_LINEAR)[0]

            mode = conf["cena"]
            event = {"decolagem": 0.23, "aterrissagem": 0.77, "gelo": 0.59, "entrada": 0.91}[mode]
            pulse = np.exp(-np.abs(t - event) * 37)
            if mode == "aterrissagem":
                envelope = 0.56 * np.clip((0.79 - t) * 35, 0, 1)
            elif mode == "decolagem":
                envelope = 0.3 + 0.56 * np.sin(np.pi * np.sqrt(t))
            else:
                envelope = 0.18 + 0.28 * np.sin(np.pi * t)
            wavelet = (
                0.11 * noise(136) + 0.041 * noise(920) + 0.009 * noise(9280)
            ) * envelope + 0.08 * noise(365) * pulse
            fade = np.minimum(1, np.minimum(t, 1 - t) * 23)
            wav.writeframes(
                np.asarray(np.clip(fade * wavelet, -0.58, 0.58) * 32767, dtype="<i2").tobytes()
            )
    return file
