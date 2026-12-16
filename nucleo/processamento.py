import cv2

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
