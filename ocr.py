

import re
import cv2
import pytesseract


pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"



def capturar_frame(fonte=0):
    
    cap = cv2.VideoCapture(fonte)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError("Não foi possível capturar o frame.")
    return frame



def preprocessar_imagem(frame, roi=None):
    
    if roi is not None:
        x, y, w, h = roi
        frame = frame[y:y + h, x:x + w]

    cinza = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

   
    cinza = cv2.resize(cinza, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)

    
    _, binarizado = cv2.threshold(
        cinza, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )

    
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2))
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


CONFUSAO_PARA_DIGITO = {
    "O": "0", "Q": "0", "D": "0",
    "S": "5",
    "I": "1", "L": "1",
    "B": "8",
    "Z": "2",
    "G": "6",
}
CONFUSAO_PARA_LETRA = {
    "0": "O", "5": "S", "1": "I", "8": "B", "2": "Z", "6": "G",
}


def _corrigir_por_template(candidato, template):
   
    if len(candidato) != len(template):
        return None

    corrigido = []
    for char, tipo in zip(candidato, template):
        if tipo == "D" and not char.isdigit():
            char = CONFUSAO_PARA_DIGITO.get(char, char)
        elif tipo == "L" and char.isdigit():
            char = CONFUSAO_PARA_LETRA.get(char, char)
        corrigido.append(char)

    corrigido = "".join(corrigido)

    for char, tipo in zip(corrigido, template):
        if tipo == "D" and not char.isdigit():
            return None
        if tipo == "L" and not char.isalpha():
            return None

    return corrigido


def _buscar_candidato(bloco_texto, template):
   
    tamanho = len(template)
    bloco = bloco_texto.upper().replace(" ", "")
    candidatos_brutos = re.findall(rf"[A-Z0-9]{{{tamanho}}}", bloco)

    for bruto in candidatos_brutos:
        corrigido = _corrigir_por_template(bruto, template)
        if corrigido:
            return corrigido

    return None


def extrair_dados_cartucho(texto_ocr):
   
    linhas = [l for l in texto_ocr.splitlines() if l.strip()]

    if len(linhas) < 3:
        return None  

    return {
        "lote": _buscar_candidato(linhas[0], TEMPLATE_LOTE),
        "fabricacao": _buscar_candidato(linhas[1], TEMPLATE_DATA),
        "validade": _buscar_candidato(linhas[2], TEMPLATE_DATA),
    }


def extrair_dados_blister(texto_ocr):
    
    texto = texto_ocr.strip()
    campos = texto.split()

    if len(campos) < 2:
        return None

    return {
        "lote": _buscar_candidato(campos[0], TEMPLATE_LOTE),
        "fabricacao": None,  # blister não imprime fabricação
        "validade": _buscar_candidato(campos[1], TEMPLATE_DATA),
    }



def _parse_mes_ano(data_str):
   
    if data_str is None:
        return None
    mes = int(data_str[1:3])
    ano = int(data_str[3:5])
    if not (1 <= mes <= 12):
        return None
    return (ano, mes)


def validar_dados(dados, lote_mae):
    
    motivos = []

    if dados is None or dados.get("lote") is None:
        return {"aprovado": False, "motivos": ["lote não identificado pelo OCR"]}

    if dados["lote"] != lote_mae.strip().upper():
        motivos.append("lote divergente do lote-mãe")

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



def verificar_embalagem(caminho_imagem, lote_mae, tipo_embalagem, roi=None):
    
    extratores = {
        "cartucho": extrair_dados_cartucho,
        "blister": extrair_dados_blister,
    }
    if tipo_embalagem not in extratores:
        raise ValueError('tipo_embalagem deve ser "cartucho" ou "blister"')

    frame = cv2.imread(caminho_imagem)
    if frame is None:
        raise FileNotFoundError(f"Imagem não encontrada: {caminho_imagem}")

    imagem_tratada = preprocessar_imagem(frame, roi=roi)
    texto = extrair_texto(imagem_tratada)
    dados = extratores[tipo_embalagem](texto)
    resultado_validacao = validar_dados(dados, lote_mae)

    return {
        "texto_bruto_ocr": texto,
        "dados_lidos": dados,
        "lote_mae": lote_mae,
        **resultado_validacao,
    }


def debug_salvar_etapas(caminho_imagem, prefixo="debug", roi=None, tipo_embalagem=None):
    
    frame = cv2.imread(caminho_imagem)
    if frame is None:
        raise FileNotFoundError(f"Imagem não encontrada: {caminho_imagem}")

    if roi is not None:
        x, y, w, h = roi
        frame = frame[y:y + h, x:x + w]
    cv2.imwrite(f"{prefixo}_1_recorte.png", frame)

    cinza = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    cinza = cv2.resize(cinza, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    cv2.imwrite(f"{prefixo}_2_cinza.png", cinza)

    _, binarizado = cv2.threshold(
        cinza, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2))
    fechado = cv2.morphologyEx(binarizado, cv2.MORPH_CLOSE, kernel)
    cv2.imwrite(f"{prefixo}_3_binarizado.png", fechado)

    texto = extrair_texto(fechado)
    print(f"Etapas salvas com prefixo '{prefixo}_*.png' -- confira cada uma.")
    print("Texto BRUTO do OCR (sem correção):", repr(texto))

    if tipo_embalagem is not None:
        extratores = {"cartucho": extrair_dados_cartucho, "blister": extrair_dados_blister}
        dados = extratores[tipo_embalagem](texto)
        print("Dados JÁ CORRIGIDOS pelo template:", dados)


if __name__ == "__main__":
    
    print(verificar_embalagem(caminho_imagem="teste12.png", lote_mae="L4R0818", tipo_embalagem="cartucho", roi=(350, 650, 600, 300)))
    
   