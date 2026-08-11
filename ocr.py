import cv2
import pytesseract


pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def capturar_da_webcam(indice=0, descartar_frames=5):

    cap = cv2.VideoCapture(indice)
    if not cap.isOpened():
        raise RuntimeError(f"Não foi possível abrir a câmera (índice {indice}).")

    for _ in range(descartar_frames):
        cap.read()

    ok, frame = cap.read()
    cap.release()

    if not ok:
        raise RuntimeError("Falha ao capturar frame da webcam.")

    return frame

def preprocessar_imagem(frame, roi=None):
    if roi is not None:
        x, y, w, h = roi
        frame = frame[y:y + h, x:x + w]

    cinza = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    altura = cinza.shape[0]
    if altura < 200:
        fator = 3
    elif altura < 500:
        fator = 2
    else:
        fator = 1  

    if fator > 1:
        cinza = cv2.resize(cinza, None, fx=fator, fy=fator, interpolation=cv2.INTER_CUBIC)

    _, binarizado = cv2.threshold(
        cinza, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 1))
    fechado = cv2.morphologyEx(binarizado, cv2.MORPH_CLOSE, kernel)

    return fechado


def extrair_texto(imagem_processada):

    config = (
        "--psm 6 "
        "-c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    )
    texto = pytesseract.image_to_string(imagem_processada, config=config)
    return texto.strip()



TEMPLATE_LOTE = "LDLDDDD"  
TEMPLATE_DATA = "LDDDD"    


def _segmentar_linhas(imagem_binaria):
    invertida = cv2.bitwise_not(imagem_binaria) 
    projecao = invertida.sum(axis=1)

    linhas = []
    dentro_de_linha = False
    inicio = 0
    margem = 3

    for y, valor in enumerate(projecao):
        if valor > 0 and not dentro_de_linha:
            dentro_de_linha = True
            inicio = y
        elif valor == 0 and dentro_de_linha:
            dentro_de_linha = False
            y0 = max(0, inicio - margem)
            y1 = min(imagem_binaria.shape[0], y + margem)
            linhas.append(imagem_binaria[y0:y1, :])

    if dentro_de_linha:
        y0 = max(0, inicio - margem)
        linhas.append(imagem_binaria[y0:, :])

    return linhas


def _segmentar_caracteres(imagem_linha, area_minima=20):
    invertida = cv2.bitwise_not(imagem_linha)
    n_labels, _, stats, _ = cv2.connectedComponentsWithStats(invertida, connectivity=8)

    caixas = []
    for i in range(1, n_labels):  
        x, y, w, h, area = stats[i]
        if area < area_minima:
            continue
        caixas.append((x, y, w, h))

    caixas.sort(key=lambda c: c[0])

    margem = 4
    recortes = []
    for (x, y, w, h) in caixas:
        x0 = max(0, x - margem)
        y0 = max(0, y - margem)
        x1 = min(imagem_linha.shape[1], x + w + margem)
        y1 = min(imagem_linha.shape[0], y + h + margem)
        recortes.append(imagem_linha[y0:y1, x0:x1])

    return recortes


def _reconhecer_caractere(imagem_caractere, tipo_esperado):
    whitelist = "0123456789" if tipo_esperado == "D" else "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    config = f"--psm 10 -c tessedit_char_whitelist={whitelist}"
    texto = pytesseract.image_to_string(imagem_caractere, config=config).strip()
    return texto[0] if texto else None


def _reconhecer_grupo(caracteres_imagem, template):
    if len(caracteres_imagem) != len(template):
        return None

    resultado = []
    for imagem_char, tipo in zip(caracteres_imagem, template):
        char = _reconhecer_caractere(imagem_char, tipo)
        if char is None:
            return None
        resultado.append(char)

    return "".join(resultado)


def extrair_dados_cartucho(imagem_tratada):
    linhas = _segmentar_linhas(imagem_tratada)

    if len(linhas) < 3:
        return None

    return {
        "lote": _reconhecer_grupo(_segmentar_caracteres(linhas[0]), TEMPLATE_LOTE),
        "fabricacao": _reconhecer_grupo(_segmentar_caracteres(linhas[1]), TEMPLATE_DATA),
        "validade": _reconhecer_grupo(_segmentar_caracteres(linhas[2]), TEMPLATE_DATA),
    }


def extrair_dados_blister(imagem_tratada):
    linhas = _segmentar_linhas(imagem_tratada)
    if not linhas:
        return None

    caracteres = _segmentar_caracteres(linhas[0])
    tamanho_esperado = len(TEMPLATE_LOTE) + len(TEMPLATE_DATA)

    if len(caracteres) != tamanho_esperado:
        return None

    caracteres_lote = caracteres[:len(TEMPLATE_LOTE)]
    caracteres_validade = caracteres[len(TEMPLATE_LOTE):]

    return {
        "lote": _reconhecer_grupo(caracteres_lote, TEMPLATE_LOTE),
        "fabricacao": None, 
        "validade": _reconhecer_grupo(caracteres_validade, TEMPLATE_DATA),
    }


def _parse_mes_ano(data_str):
    if data_str is None:
        return None
    mes = int(data_str[1:3])
    ano = int(data_str[3:5])
    if not (1 <= mes <= 12):
        return None
    return (ano, mes)


def validar_dados(dados, lote_mae, fabricacao_esperada=None, validade_esperada=None):
    motivos = []

    if dados is None or dados.get("lote") is None:
        return {"aprovado": False, "motivos": ["lote não identificado pelo OCR"]}

    if dados["lote"] != lote_mae.strip().upper():
        motivos.append("lote divergente do lote-mãe")


    if fabricacao_esperada is not None:
        if dados.get("fabricacao") != fabricacao_esperada.strip().upper():
            motivos.append("fabricação divergente do esperado para este lote")

    if validade_esperada is not None:
        if dados.get("validade") != validade_esperada.strip().upper():
            motivos.append("validade divergente do esperado para este lote")


    if dados.get("validade") is not None:
        validade = _parse_mes_ano(dados["validade"])
        if validade is None:
            motivos.append("validade com mês inválido (possível erro de impressão)")

        if dados.get("fabricacao") is not None:
            fabricacao = _parse_mes_ano(dados["fabricacao"])
            if fabricacao is None:
                motivos.append("fabricação com mês inválido (possível erro de impressão)")
            elif validade is not None and fabricacao >= validade:
                motivos.append("fabricação não é anterior à validade")

    return {"aprovado": len(motivos) == 0, "motivos": motivos}



def _processar_frame(
    frame, lote_mae, tipo_embalagem, roi=None,
    fabricacao_esperada=None, validade_esperada=None,
):
    
    extratores = {
        "cartucho": extrair_dados_cartucho,
        "blister": extrair_dados_blister,
    }
    if tipo_embalagem not in extratores:
        raise ValueError('tipo_embalagem deve ser "cartucho" ou "blister"')

    imagem_tratada = preprocessar_imagem(frame, roi=roi)
    dados = extratores[tipo_embalagem](imagem_tratada)
    resultado_validacao = validar_dados(
        dados, lote_mae,
        fabricacao_esperada=fabricacao_esperada,
        validade_esperada=validade_esperada,
    )

    return {
        "texto_bruto_ocr": extrair_texto(imagem_tratada),  
        "dados_lidos": dados,
        "lote_mae": lote_mae,
        "imagem_tratada": imagem_tratada,  
        **resultado_validacao,
    }


def verificar_embalagem(
    caminho_imagem, lote_mae, tipo_embalagem, roi=None,
    fabricacao_esperada=None, validade_esperada=None,
):
    frame = cv2.imread(caminho_imagem)
    if frame is None:
        raise FileNotFoundError(f"Imagem não encontrada: {caminho_imagem}")

    return _processar_frame(
        frame, lote_mae, tipo_embalagem, roi=roi,
        fabricacao_esperada=fabricacao_esperada,
        validade_esperada=validade_esperada,
    )


def verificar_embalagem_ao_vivo(
    lote_mae, tipo_embalagem, indice_camera=0, roi=None,
    fabricacao_esperada=None, validade_esperada=None,
):
    frame = capturar_da_webcam(indice_camera)
    return _processar_frame(
        frame, lote_mae, tipo_embalagem, roi=roi,
        fabricacao_esperada=fabricacao_esperada,
        validade_esperada=validade_esperada,
    )




# import RPi.GPIO as GPIO
# import time

# PINO_SENSOR_PRESENCA = 17 
# PINO_RELE_DESCARTE = 27   

# GPIO.setmode(GPIO.BCM)
# GPIO.setup(PINO_SENSOR_PRESENCA, GPIO.IN, pull_up_down=GPIO.PUD_UP)
# GPIO.setup(PINO_RELE_DESCARTE, GPIO.OUT, initial=GPIO.LOW)


# def aguardar_presenca():
#     while GPIO.input(PINO_SENSOR_PRESENCA) != GPIO.LOW:
#         time.sleep(0.01)  


# def acionar_descarte(duracao_segundos=0.3):
#     GPIO.output(PINO_RELE_DESCARTE, GPIO.HIGH)
#     time.sleep(duracao_segundos)
#     GPIO.output(PINO_RELE_DESCARTE, GPIO.LOW)


if __name__ == "__main__":
    import time
    import shared_state

    print("Sistema pronto (Ctrl+C para sair).")
    while True:
        
        input("Pressione Enter para simular a passagem de um item...")

        config = shared_state.carregar_config()

        time.sleep(config["intervalo_sensor_camera"])
        resultado = verificar_embalagem(
            "teste4.png",
            lote_mae="L5Q8846",
            tipo_embalagem="cartucho",
            fabricacao_esperada="F0726",
            validade_esperada="V0728"
        )


        imagem_tratada = resultado.pop("imagem_tratada")
        shared_state.salvar_resultado(resultado, imagem_tratada)
        print(resultado)

        if not resultado["aprovado"]:
            print("REPROVADO:", resultado["motivos"])
            time.sleep(config["intervalo_camera_rele"])
            
        else:
            print("Aprovado.")