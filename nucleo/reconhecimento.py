import cv2
from .aprendizado import enfileirar
from .biblioteca import trava_biblioteca, calcular_similaridade
from .biblioteca import TEMPLATES_DIGITOS, TEMPLATES_LETRAS, _normalizar_para_comparacao
from .segmentacao import _segmentar_por_linhas, segmentar_cartucho

TEMPLATE_LOTE = 'LDLDDDD'
TEMPLATE_DATA = 'LDDDD'
LIMIAR_CONFIANCA = 0.8
LIMIAR_FALLBACK = 0.4

def _reconhecer_caractere(imagem_caractere, tipo_esperado, treinamento=False):
    if imagem_caractere is None or imagem_caractere.size == 0:
        return None
    alvo = _normalizar_para_comparacao(imagem_caractere)
    with trava_biblioteca:
        biblioteca = TEMPLATES_DIGITOS if tipo_esperado == 'D' else TEMPLATES_LETRAS
        candidatos = {c: tuple(exemplos) for c, exemplos in biblioteca.items()}
    if not candidatos:
        if treinamento:
            enfileirar(imagem_caractere, tipo_esperado, None)
        return None
    pontuacoes = {c: max(calcular_similaridade(alvo, t) for t in exemplos)
                  for c, exemplos in candidatos.items() if exemplos}
    if not pontuacoes:
        return None
    melhor = max(pontuacoes, key=pontuacoes.get)
    score = pontuacoes[melhor]
    if score >= LIMIAR_CONFIANCA:
        return melhor
    if score >= LIMIAR_FALLBACK:
        enfileirar(imagem_caractere, tipo_esperado, score)
    return None

def _reconhecer_grupo(caracteres_imagem, template, treinamento=False):
    if len(caracteres_imagem) != len(template):
        return None
    resultado = []
    for imagem_char, tipo in zip(caracteres_imagem, template):
        char = _reconhecer_caractere(imagem_char, tipo, treinamento)
        resultado.append(char)
    return None if None in resultado else ''.join(resultado)

def extrair_dados_cartucho(imagem_tratada, treinamento=False):
    linhas = segmentar_cartucho(imagem_tratada)
    if linhas is None or len(linhas) != 3:
        return None
    return {'lote': _reconhecer_grupo(linhas[0], TEMPLATE_LOTE, treinamento), 'fabricacao': _reconhecer_grupo(linhas[1], TEMPLATE_DATA, treinamento), 'validade': _reconhecer_grupo(linhas[2], TEMPLATE_DATA, treinamento)}

def extrair_dados_blister(imagem_tratada, treinamento=False):
    linhas = _segmentar_por_linhas(imagem_tratada, n_linhas_esperadas=1)
    if not linhas or not linhas[0]:
        return None
    caracteres = linhas[0]
    tamanho_esperado = len(TEMPLATE_LOTE) + len(TEMPLATE_DATA)
    if len(caracteres) != tamanho_esperado:
        return None
    caracteres_lote = caracteres[:len(TEMPLATE_LOTE)]
    caracteres_validade = caracteres[len(TEMPLATE_LOTE):]
    return {'lote': _reconhecer_grupo(caracteres_lote, TEMPLATE_LOTE, treinamento), 'fabricacao': None, 'validade': _reconhecer_grupo(caracteres_validade, TEMPLATE_DATA, treinamento)}
