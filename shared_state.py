import json
import os
import cv2

CONFIG_PATH = "config.json"
RESULTADO_PATH = "resultado.json"
FOTO_PATH = os.path.join("static", "ultima_foto.png")

CONFIG_PADRAO = {
    "lote_mae": "",
    "fabricacao_esperada": "",
    "validade_esperada": "",
    "tipo_embalagem": "cartucho",
    "intervalo_sensor_camera": 0.0,
    "intervalo_camera_rele": 0.3,
}


def carregar_config():
    if not os.path.exists(CONFIG_PATH):
        return dict(CONFIG_PADRAO)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)
    return {**CONFIG_PADRAO, **config}


def salvar_config(config):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def salvar_resultado(resultado, imagem_tratada):
    os.makedirs("static", exist_ok=True)
    cv2.imwrite(FOTO_PATH, imagem_tratada)
    with open(RESULTADO_PATH, "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=2)


def carregar_resultado():
    if not os.path.exists(RESULTADO_PATH):
        return None
    with open(RESULTADO_PATH, "r", encoding="utf-8") as f:
        return json.load(f)