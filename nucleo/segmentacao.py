import cv2
import numpy as np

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

def segmentar_cartucho(imagem_binaria):
    mascara = imagem_binaria < 128
    altura, largura = mascara.shape
    linhas_ativas = np.flatnonzero(mascara.sum(axis=1) >= 2)
    if not linhas_ativas.size:
        return None
    grupos = np.split(linhas_ativas, np.where(np.diff(linhas_ativas) > 1)[0] + 1)
    # Une fragmentos verticais próximos sem presumir caracteres.
    faixas = []
    for grupo in grupos:
        inicio, fim = int(grupo[0]), int(grupo[-1]) + 1
        if faixas and inicio - faixas[-1][1] <= max(2, altura // 50):
            faixas[-1][1] = fim
        else:
            faixas.append([inicio, fim])
    if len(faixas) != 3:
        return None
    y0, y1 = faixas[0]
    _, _, stats, _ = cv2.connectedComponentsWithStats(
        mascara[y0:y1].astype(np.uint8), connectivity=8
    )
    caixas = sorted((int(x), int(w), int(h)) for x, y, w, h, area in stats[1:]
                    if area >= 3 and h >= (y1-y0)*0.45)
    if len(caixas) != 7:
        return None
    centros = np.array([x+w/2 for x,w,h in caixas])
    passo, origem = np.polyfit(np.arange(7), centros, 1)
    if passo < 3 or np.max(np.abs(centros - (origem + passo*np.arange(7)))) > passo*0.20:
        return None
    limites = np.rint(origem + passo*(np.arange(8)-0.5)).astype(int)
    if limites[0] < 0 or limites[-1] > largura:
        return None
    linhas = []
    for (inicio, fim), ocupadas in zip(faixas, (range(7), (0,1,2,5,6), (0,1,2,5,6))):
        faixa = mascara[inicio:fim]
        if faixa[:, :limites[0]].any() or faixa[:, limites[-1]:].any():
            return None
        caracteres = []
        for posicao in range(7):
            esquerda, direita = limites[posicao:posicao+2]
            celula = faixa[:, esquerda:direita]
            ys, xs = np.where(celula)
            if posicao not in ocupadas:
                if xs.size:
                    return None
                continue
            if not xs.size or ys.max()-ys.min()+1 < (fim-inicio)*0.45:
                caracteres.append(None)
                continue
            if celula[:,0].any() or celula[:,-1].any():
                return None
            recorte = imagem_binaria[inicio+ys.min():inicio+ys.max()+1,
                                      esquerda+xs.min():esquerda+xs.max()+1]
            caracteres.append(cv2.copyMakeBorder(recorte, 4, 4, 4, 4,
                                                  cv2.BORDER_CONSTANT, value=255))
        linhas.append(caracteres)
    return linhas
