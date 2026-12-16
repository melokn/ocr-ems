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
    altura, largura = imagem_binaria.shape
    if altura < 12 or largura < 14:
        return None
    imagem = cv2.resize(imagem_binaria, (round(largura * 120 / altura), 120), interpolation=cv2.INTER_NEAREST)
    mascara = imagem < 128
    projecao = mascara.sum(axis=1)
    cortes = [0]
    for centro in (40, 80):
        cortes.append(centro - 9 + int(np.argmin(projecao[centro-9:centro+10])))
    cortes.append(120)
    linhas = []
    passo = None
    origem = None
    for inicio, fim, posicoes in zip(cortes, cortes[1:], (range(7), (0,1,2,5,6), (0,1,2,5,6))):
        faixa = mascara[inicio:fim]
        ativos = np.flatnonzero(faixa.sum(axis=0) >= 2)
        if not ativos.size:
            return None
        grupos = np.split(ativos, np.where(np.diff(ativos)>2)[0]+1)
        caixas = [(int(g[0]), int(g[-1])+1) for g in grupos if len(g)>max(2, imagem.shape[1]*0.015)]
        if len(caixas) != len(posicoes):
            return None
        centros = np.array([(a+b)/2 for a,b in caixas])
        passo_linha, origem_linha = np.polyfit(list(posicoes), centros, 1)
        if passo_linha < 3 or np.max(np.abs(centros-(origem_linha+passo_linha*np.array(posicoes)))) > passo_linha*0.20:
            return None
        if passo is None:
            passo, origem = passo_linha, origem_linha
        elif abs(passo_linha-passo)>passo*0.15 or abs(origem_linha-origem)>passo*0.35:
            return None
        caracteres = []
        for esquerda,direita in caixas:
            ys,xs = np.where(faixa[:,esquerda:direita])
            if not ys.size or ys.max()-ys.min()+1 < 0.45*(fim-inicio):
                return None
            recorte = imagem[inicio+ys.min():inicio+ys.max()+1,esquerda:direita]
            caracteres.append(cv2.copyMakeBorder(recorte,4,4,4,4,cv2.BORDER_CONSTANT,value=255))
        linhas.append(caracteres)
    return linhas
