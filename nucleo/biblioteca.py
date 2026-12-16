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
from pathlib import Path
from threading import RLock
from uuid import uuid4
import numpy as np

LIMITE_TEMPLATES = 5
LIMIAR_DUPLICACAO = 0.95
trava_biblioteca = RLock()
raiz = Path(PASTA_TEMPLATES)

def categoria(caractere):
    if len(caractere) != 1 or caractere not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789':
        raise ValueError('Caractere inválido')
    return 'digitos' if caractere.isdigit() else 'letras'

def calcular_similaridade(a, b):
    if np.std(a) == 0 or np.std(b) == 0:
        return 0.0
    return float(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED).max())

def carregar_ativos(tipo):
    dados = _carregar_templates(str(raiz / tipo))
    return {c: exemplos[:LIMITE_TEMPLATES] for c, exemplos in dados.items()
            if len(c) == 1 and c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789' and categoria(c) == tipo}

TEMPLATES_DIGITOS = carregar_ativos('digitos')
TEMPLATES_LETRAS = carregar_ativos('letras')

def atualizar_cache(tipo):
    biblioteca = TEMPLATES_DIGITOS if tipo == 'digitos' else TEMPLATES_LETRAS
    biblioteca.clear()
    biblioteca.update(carregar_ativos(tipo))

def adicionar_template(caractere, imagem, substituir=None):
    tipo = categoria(caractere)
    pasta = raiz / tipo
    novo = _normalizar_para_comparacao(imagem)
    if np.std(novo) == 0:
        raise ValueError('Imagem sem contraste')
    with trava_biblioteca:
        pasta.mkdir(parents=True, exist_ok=True)
        existentes = sorted(pasta.glob(caractere + '_*.png'))
        for arquivo in existentes:
            anterior = cv2.imread(str(arquivo), 0)
            if anterior is not None and calcular_similaridade(novo, _normalizar_para_comparacao(anterior)) >= LIMIAR_DUPLICACAO:
                return 'duplicado'
        antigo = None
        if len(existentes) >= LIMITE_TEMPLATES:
            if substituir is None or len(existentes) > LIMITE_TEMPLATES:
                return 'limite_atingido'
            antigo = next((p for p in existentes if p.name == substituir), None)
            if antigo is None:
                raise ValueError('Template de substituição inválido')
        destino = pasta / (caractere + '_' + uuid4().hex + '.png')
        if not cv2.imwrite(str(destino), novo):
            raise OSError('Falha ao salvar template')
        try:
            if antigo:
                arquivo = raiz / 'arquivados' / tipo
                arquivo.mkdir(parents=True, exist_ok=True)
                antigo.rename(arquivo / (uuid4().hex + '_' + antigo.name))
        except OSError:
            destino.unlink()
            raise
        atualizar_cache(tipo)
        return 'substituido' if antigo else 'adicionado'
