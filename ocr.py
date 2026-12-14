import os
import cv2
from time import perf_counter

def capturar_da_webcam(indice=0, descartar_frames=5):
    cap = cv2.VideoCapture(indice)
    if not cap.isOpened():
        raise RuntimeError(f'Não foi possível abrir a câmera (índice {indice}).')
    for _ in range(descartar_frames):
        cap.read()
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError('Falha ao capturar frame da webcam.')
    return frame

def detectar_roi_automatico(frame, margem=30, area_minima_relativa=0.0001):
    cinza = frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    binarizado = cv2.adaptiveThreshold(cinza, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, blockSize=51, C=15)
    invertida = cv2.bitwise_not(binarizado)
    n_labels, _, stats, _ = cv2.connectedComponentsWithStats(invertida, connectivity=8)
    area_minima = area_minima_relativa * frame.shape[0] * frame.shape[1]
    candidatos = []
    for i in range(1, n_labels):
        x, y, w, h, area = stats[i]
        if area < area_minima:
            continue
        candidatos.append((x, y, w, h))
    if not candidatos:
        return None
    alturas = sorted((c[3] for c in candidatos))
    altura_mediana = alturas[len(alturas) // 2]
    caixas = [(x, y, w, h) for x, y, w, h in candidatos if 0.3 * altura_mediana <= h <= 3 * altura_mediana]
    if not caixas:
        return None
    x0 = max(0, min((c[0] for c in caixas)) - margem)
    y0 = max(0, min((c[1] for c in caixas)) - margem)
    x1 = min(frame.shape[1], max((c[0] + c[2] for c in caixas)) + margem)
    y1 = min(frame.shape[0], max((c[1] + c[3] for c in caixas)) + margem)
    return (x0, y0, x1 - x0, y1 - y0)

def preprocessar_imagem(frame, roi=None):
    if roi == 'auto':
        roi = detectar_roi_automatico(frame)
    if roi is not None:
        x, y, w, h = roi
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > frame.shape[1] or y + h > frame.shape[0]:
            raise ValueError('ROI fora dos limites da imagem')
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
    _, binarizado = cv2.threshold(cinza, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return binarizado

def extrair_texto(imagem_processada):
    import pytesseract
    caminho = os.environ.get('TESSERACT_CMD')
    if not caminho and os.name == 'nt':
        padrao = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
        if os.path.isfile(padrao):
            caminho = padrao
    if caminho:
        pytesseract.pytesseract.tesseract_cmd = caminho
    config = '--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    texto = pytesseract.image_to_string(imagem_processada, config=config)
    return texto.strip()
TEMPLATE_LOTE = 'LDLDDDD'
TEMPLATE_DATA = 'LDDDD'
PASTA_TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates')
LIMIAR_CONFIANCA = 0.6

def _normalizar_para_comparacao(imagem, tamanho=64):
    h, w = imagem.shape
    escala = tamanho / max(h, w)
    nova_w, nova_h = (max(1, int(w * escala)), max(1, int(h * escala)))
    redimensionada = cv2.resize(imagem, (nova_w, nova_h), interpolation=cv2.INTER_AREA)
    canvas = cv2.copyMakeBorder(redimensionada, (tamanho - nova_h) // 2, tamanho - nova_h - (tamanho - nova_h) // 2, (tamanho - nova_w) // 2, tamanho - nova_w - (tamanho - nova_w) // 2, cv2.BORDER_CONSTANT, value=255)
    return canvas

def _carregar_templates(pasta):
    templates = {}
    if not os.path.isdir(pasta):
        return templates
    for nome_arquivo in os.listdir(pasta):
        if not nome_arquivo.lower().endswith('.png'):
            continue
        caractere = os.path.splitext(nome_arquivo)[0].split('_')[0]
        imagem = cv2.imread(os.path.join(pasta, nome_arquivo), cv2.IMREAD_GRAYSCALE)
        if imagem is not None:
            templates.setdefault(caractere, []).append(_normalizar_para_comparacao(imagem))
    return templates
TEMPLATES_DIGITOS = _carregar_templates(os.path.join(PASTA_TEMPLATES, 'digitos'))
TEMPLATES_LETRAS = _carregar_templates(os.path.join(PASTA_TEMPLATES, 'letras'))
if not TEMPLATES_DIGITOS or not TEMPLATES_LETRAS:
    print(f"AVISO: biblioteca de templates não encontrada ou incompleta em '{PASTA_TEMPLATES}'. Dígitos carregados: {len(TEMPLATES_DIGITOS)}, letras carregadas: {len(TEMPLATES_LETRAS)}. Sem templates, TODO caractere será rejeitado (None). Confirme que a pasta 'templates/digitos' e 'templates/letras' estão no mesmo diretório deste arquivo.")

def _segmentar_por_linhas(imagem_binaria, n_linhas_esperadas, area_minima_relativa=0.02):
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 1))
    fechada = cv2.morphologyEx(imagem_binaria, cv2.MORPH_CLOSE, kernel)
    invertida = cv2.bitwise_not(fechada)
    n_labels, _, stats, _ = cv2.connectedComponentsWithStats(invertida, connectivity=8)
    area_minima = max(50, int(area_minima_relativa * imagem_binaria.shape[0] ** 2 / max(1, n_linhas_esperadas) ** 2))
    brutos = []
    for i in range(1, n_labels):
        x, y, w, h, area = stats[i]
        if area < area_minima:
            continue
        brutos.append((x, y, w, h))
    if not brutos:
        return [[] for _ in range(n_linhas_esperadas)]
    alturas = sorted((c[3] for c in brutos))
    altura_referencia = alturas[len(alturas) // 2]
    caixas = []
    for x, y, w, h in brutos:
        n_estimado = max(1, round(h / altura_referencia))
        if n_estimado <= 1:
            caixas.append((x, y, w, h))
        else:
            fatia_h = h // n_estimado
            for i in range(n_estimado):
                caixas.append((x, y + i * fatia_h, w, fatia_h))
    if n_linhas_esperadas <= 1:
        grupos_indices = [list(range(len(caixas)))]
    else:
        ordem = sorted(range(len(caixas)), key=lambda i: caixas[i][1] + caixas[i][3] / 2)
        centros_y = [caixas[i][1] + caixas[i][3] / 2 for i in ordem]
        saltos = sorted([(centros_y[i + 1] - centros_y[i], i) for i in range(len(centros_y) - 1)], reverse=True)
        cortes = sorted((i for _, i in saltos[:n_linhas_esperadas - 1]))
        grupos_indices = []
        inicio = 0
        for corte in cortes:
            grupos_indices.append(ordem[inicio:corte + 1])
            inicio = corte + 1
        grupos_indices.append(ordem[inicio:])
    grupos_indices.sort(key=lambda grupo: sum((caixas[i][1] for i in grupo)) / len(grupo) if grupo else 0)
    margem = 4
    linhas = []
    for grupo in grupos_indices:
        grupo_ordenado = sorted(grupo, key=lambda i: caixas[i][0])
        recortes = []
        for i in grupo_ordenado:
            x, y, w, h = caixas[i]
            x0 = max(0, x - margem)
            y0 = max(0, y - margem)
            x1 = min(fechada.shape[1], x + w + margem)
            y1 = min(fechada.shape[0], y + h + margem)
            recortes.append(fechada[y0:y1, x0:x1])
        linhas.append(recortes)
    return linhas

def _reconhecer_caractere(imagem_caractere, tipo_esperado):
    candidatos = TEMPLATES_DIGITOS if tipo_esperado == 'D' else TEMPLATES_LETRAS
    if not candidatos:
        return None
    alvo = _normalizar_para_comparacao(imagem_caractere)
    melhor_caractere = None
    melhor_score = -1.0
    for caractere, exemplos in candidatos.items():
        for template in exemplos:
            resultado = cv2.matchTemplate(alvo, template, cv2.TM_CCOEFF_NORMED)
            score = resultado.max()
            if score > melhor_score:
                melhor_score = score
                melhor_caractere = caractere
    if melhor_score < LIMIAR_CONFIANCA:
        return None
    return melhor_caractere

def _reconhecer_grupo(caracteres_imagem, template):
    if len(caracteres_imagem) != len(template):
        return None
    resultado = []
    for imagem_char, tipo in zip(caracteres_imagem, template):
        char = _reconhecer_caractere(imagem_char, tipo)
        if char is None:
            return None
        resultado.append(char)
    return ''.join(resultado)

def extrair_dados_cartucho(imagem_tratada):
    linhas = _segmentar_por_linhas(imagem_tratada, n_linhas_esperadas=3)
    if len(linhas) < 3:
        return None
    return {'lote': _reconhecer_grupo(linhas[0], TEMPLATE_LOTE), 'fabricacao': _reconhecer_grupo(linhas[1], TEMPLATE_DATA), 'validade': _reconhecer_grupo(linhas[2], TEMPLATE_DATA)}

def extrair_dados_blister(imagem_tratada):
    linhas = _segmentar_por_linhas(imagem_tratada, n_linhas_esperadas=1)
    if not linhas or not linhas[0]:
        return None
    caracteres = linhas[0]
    tamanho_esperado = len(TEMPLATE_LOTE) + len(TEMPLATE_DATA)
    if len(caracteres) != tamanho_esperado:
        return None
    caracteres_lote = caracteres[:len(TEMPLATE_LOTE)]
    caracteres_validade = caracteres[len(TEMPLATE_LOTE):]
    return {'lote': _reconhecer_grupo(caracteres_lote, TEMPLATE_LOTE), 'fabricacao': None, 'validade': _reconhecer_grupo(caracteres_validade, TEMPLATE_DATA)}

def _parse_mes_ano(data_str):
    if data_str is None:
        return None
    mes = int(data_str[1:3])
    ano = int(data_str[3:5])
    if not 1 <= mes <= 12:
        return None
    return (ano, mes)

def validar_dados(dados, lote_mae, fabricacao_esperada=None, validade_esperada=None):
    motivos = []
    if dados is None or dados.get('lote') is None:
        return {'aprovado': False, 'motivos': ['lote não identificado pelo OCR']}
    if dados['lote'] != lote_mae.strip().upper():
        motivos.append('lote divergente do lote-mãe')
    if fabricacao_esperada is not None:
        if dados.get('fabricacao') != fabricacao_esperada.strip().upper():
            motivos.append('fabricação divergente do esperado para este lote')
    if validade_esperada is not None:
        if dados.get('validade') != validade_esperada.strip().upper():
            motivos.append('validade divergente do esperado para este lote')
    if dados.get('validade') is not None:
        validade = _parse_mes_ano(dados['validade'])
        if validade is None:
            motivos.append('validade com mês inválido (possível erro de impressão)')
        if dados.get('fabricacao') is not None:
            fabricacao = _parse_mes_ano(dados['fabricacao'])
            if fabricacao is None:
                motivos.append('fabricação com mês inválido (possível erro de impressão)')
            elif validade is not None and fabricacao >= validade:
                motivos.append('fabricação não é anterior à validade')
    return {'aprovado': len(motivos) == 0, 'motivos': motivos}

def _processar_frame(frame, lote_mae, tipo_embalagem, roi=None, fabricacao_esperada=None, validade_esperada=None, diagnostico=False):
    tempos = {}
    inicio = perf_counter()
    extratores = {'cartucho': extrair_dados_cartucho, 'blister': extrair_dados_blister}
    if tipo_embalagem not in extratores:
        raise ValueError('tipo_embalagem deve ser "cartucho" ou "blister"')
    imagem_tratada = preprocessar_imagem(frame, roi=roi)
    tempos["preprocessamento"] = round((perf_counter() - inicio) * 1000, 2)
    inicio = perf_counter()
    dados = extratores[tipo_embalagem](imagem_tratada)
    tempos["reconhecimento"] = round((perf_counter() - inicio) * 1000, 2)
    inicio = perf_counter()
    resultado_validacao = validar_dados(dados, lote_mae, fabricacao_esperada=fabricacao_esperada, validade_esperada=validade_esperada)
    tempos['validacao'] = round((perf_counter() - inicio) * 1000, 2)
    inicio = perf_counter()
    texto = extrair_texto(imagem_tratada) if diagnostico else None
    tempos['tesseract'] = round((perf_counter() - inicio) * 1000, 2)
    return {'tempos_ms': tempos, 'texto_bruto_ocr': texto, 'dados_lidos': dados, 'lote_mae': lote_mae, 'imagem_tratada': imagem_tratada, **resultado_validacao}

def verificar_embalagem(caminho_imagem, lote_mae, tipo_embalagem, roi=None, fabricacao_esperada=None, validade_esperada=None, diagnostico=False):
    inicio = perf_counter()
    frame = cv2.imread(caminho_imagem)
    if frame is None:
        raise FileNotFoundError(f'Imagem não encontrada: {caminho_imagem}')
    captura = round((perf_counter() - inicio) * 1000, 2)
    resultado = _processar_frame(frame, lote_mae, tipo_embalagem, roi=roi, fabricacao_esperada=fabricacao_esperada, validade_esperada=validade_esperada, diagnostico=diagnostico)
    resultado["tempos_ms"]["captura"] = captura
    return resultado

def verificar_embalagem_ao_vivo(lote_mae, tipo_embalagem, indice_camera=0, roi=None, fabricacao_esperada=None, validade_esperada=None, diagnostico=False):
    inicio = perf_counter()
    frame = capturar_da_webcam(indice_camera)
    captura = round((perf_counter() - inicio) * 1000, 2)
    resultado = _processar_frame(frame, lote_mae, tipo_embalagem, roi=roi, fabricacao_esperada=fabricacao_esperada, validade_esperada=validade_esperada, diagnostico=diagnostico)
    resultado["tempos_ms"]["captura"] = captura
    return resultado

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

if __name__ == '__main__':
    import time
    import shared_state
    print('Sistema pronto (Ctrl+C para sair).')
    while True:
        input('Pressione Enter para simular a passagem de um item...')
        config = shared_state.carregar_config()
        time.sleep(config['intervalo_sensor_camera'])
        resultado = verificar_embalagem_ao_vivo(lote_mae=config['lote_mae'], tipo_embalagem=config['tipo_embalagem'], roi='auto', fabricacao_esperada=config['fabricacao_esperada'] or None, validade_esperada=config['validade_esperada'] or None)
        imagem_tratada = resultado.pop('imagem_tratada')
        shared_state.salvar_resultado(resultado, imagem_tratada)
        print(resultado)
        if not resultado['aprovado']:
            print('REPROVADO:', resultado['motivos'])
            time.sleep(config['intervalo_camera_rele'])
            # acionar_descarte()
        else:
            print('Aprovado.')