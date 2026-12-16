import os
import cv2

PASTA_TEMPLATES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'templates')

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
