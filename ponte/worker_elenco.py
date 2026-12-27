"""Adaptadores de inferência para os ambientes privados SCAIL-2 e MultiAnimate.

Executado via -I em um processo separado. A entrada é produzida por neural_atores,
nunca por um cliente remoto. Não aceita arquivos de objetos Python de usuários.
"""
from pathlib import Path
import sys
import json
import runpy


BASE_MULTI = "checkpoints/Wan2.1-I2V-14B-720P/"
CLIP = BASE_MULTI + "models_clip_open-clip-xlm-roberta-large-vit-huge-14.pth"
T5 = BASE_MULTI + "models_t5_umt5-xxl-enc-bf16.pth"
VAE = BASE_MULTI + "Wan2.1_VAE.pth"
DIT = [BASE_MULTI + f"diffusion_pytorch_model-{i:05}-of-00007.safetensors" for i in range(1, 8)]
MULTI = [f"checkpoints/epoch=39-step=7000.ckpt/output_dir/model-{i:05}-of-00008.safetensors"
         for i in range(1, 9)]
SC = "checkpoints/SCAIL-2"
SC_MODEL = "checkpoints/SCAIL-2.safetensors"
SC_VISION = SC + "/models_clip_open-clip-xlm-roberta-large-vit-huge-14-onlyvisual.pth"
TOKENIZER = ("tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "spiece.model")
REQUISITOS = {
    "scail-2": ["generate.py", "configs/config-14b.json", "wan/__init__.py",
                *(SC + "/umt5-xxl/" + f for f in TOKENIZER),
                SC_MODEL, SC_VISION, SC + "/Wan2.1_VAE.pth", SC + "/umt5-xxl/models_t5_umt5-xxl-enc-bf16.pth"],
    "multianimate": ["diffsynth/pipelines/wan_video_multi.py", "diffsynth/__init__.py",
                     *(BASE_MULTI + "google/umt5-xxl/" + f for f in TOKENIZER),
                     CLIP, T5, VAE, *DIT, *MULTI],
}


def argumentos_scail(pedido):
    # https://github.com/zai-org/SCAIL-2/tree/wan-scail2
    a = ["generate.py", "--model", "SCAIL-14B", "--ckpt_dir", SC, "--scail_path", SC_MODEL,
         "--target_w", str(pedido["largura"]), "--target_h", str(pedido["altura"]),
         "--image", pedido["referencia"], "--mask_image", pedido["mascara_referencia"],
         "--pose", pedido["guia"], "--mask_video", pedido["mascaras"][0],
         "--prompt=" + pedido["texto"], "--base_seed", str(pedido["semente"]),
         "--save_file", pedido["saida"]]
    if pedido["substituir"]:
        a.append("--replace_flag")
    if pedido["vistas"]:
        a.extend(["--additional_ref_image", *pedido["vistas"],
                  "--additional_ref_mask_image", *pedido["mascaras_vistas"]])
    if pedido["lora"]:
        a.extend(["--lora_path", "loras/" + pedido["lora"] + ".safetensors",
                  "--lora_alpha", str(pedido["forca_lora"])])
    return a


def multi(pedido):
    """O modelo padrão tem três canais de atores. Duas máscaras deixam o 3º vazio."""
    import cv2
    import torch
    import numpy as np
    from PIL import Image
    from diffsynth import ModelManager, WanUniAnimateVideoPipeline, save_video

    def video(path):
        cap = cv2.VideoCapture(path)
        try:
            # A fonte já foi decodificada e normalizada pelo FFmpeg do Crossing.
            tensor = torch.empty((3, pedido["quadros"], pedido["altura"], pedido["largura"]),
                                 dtype=torch.float32)
            for j in range(pedido["quadros"]):
                ok, pic = cap.read()
                if not ok:
                    raise ValueError("Controle incompleto")
                tensor[:, j] = torch.from_numpy(cv2.cvtColor(pic, cv2.COLOR_BGR2RGB)).permute(2, 0, 1)
            if cap.read()[0]:
                raise ValueError("Controle longo")
            return tensor
        finally:
            cap.release()

    pose = video(pedido["guia"])
    masks = [video(item) for item in pedido["mascaras"]]
    ref = Image.open(pedido["referencia"]).convert("RGB")
    refpose = torch.from_numpy(np.array(Image.open(pedido["pose_referencia"]).convert("RGB")))
    manager = ModelManager(device="cpu")
    manager.load_models([CLIP], torch_dtype=torch.float32)
    manager.load_models([DIT, T5, VAE], torch_dtype=torch.bfloat16)
    manager.load_lora_v2(MULTI, lora_alpha=1.)
    pipe = WanUniAnimateVideoPipeline.from_model_manager(
        manager, 3, torch_dtype=torch.bfloat16, device="cuda")
    pipe.enable_vram_management(num_persistent_param_in_dit=6_000_000_000)
    output = pipe(prompt=pedido["texto"], negative_prompt="distorted face, duplicate characters, flicker",
                  input_image=ref, seed=pedido["semente"], tiled=True, num_inference_steps=50,
                  cfg_scale=1.5, dwpose_data=pose, random_ref_dwpose=refpose, masks=masks,
                  height=pedido["altura"], width=pedido["largura"], num_frames=pedido["quadros"])
    save_video(output, pedido["saida"], fps=pedido["fps"], quality=8)


def main():
    cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
    sys.path.insert(0, str(Path.cwd()))
    if cfg["modo"] == "sondar":
        try:
            import torch
            if cfg["motor"] == "scail-2":
                if not (3, 10) <= sys.version_info[:2] <= (3, 12):
                    return 13
                import generate
                if not hasattr(generate, "generate_video"):
                    return 12
            else:
                import cv2
                from diffsynth import ModelManager, WanUniAnimateVideoPipeline, save_video
                if not hasattr(ModelManager, "load_lora_v2"):
                    return 12
            if not torch.cuda.is_available():
                return 11
            return 0
        except Exception:
            return 12
    if cfg["modo"] != "executar":
        return 12
    if cfg["motor"] == "scail-2":
        sys.argv = argumentos_scail(cfg)
        runpy.run_path("generate.py", run_name="__main__")
    elif cfg["motor"] == "multianimate":
        multi(cfg)
    else:
        return 12
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        if "out of memory" in str(exc).lower():
            sys.exit(14)
        raise
