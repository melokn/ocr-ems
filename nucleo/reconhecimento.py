import cv2
from .biblioteca import TEMPLATES_DIGITOS, TEMPLATES_LETRAS, _normalizar_para_comparacao
from .segmentacao import _segmentar_por_linhas, segmentar_cartucho

TEMPLATE_LOTE = 'LDLDDDD'
TEMPLATE_DATA = 'LDDDD'
LIMIAR_CONFIANCA = 0.6

def _reconhecer_caractere(imagem_caractere, tipo_esperado):
    if imagem_caractere is None or imagem_caractere.size == 0:
        return None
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
    linhas = segmentar_cartucho(imagem_tratada)
    if linhas is None or len(linhas) != 3:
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
