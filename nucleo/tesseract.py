import os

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

def reconhecer_caractere(imagem, tipo):
    import cv2
    import pytesseract
    caminho = os.environ.get('TESSERACT_CMD')
    if not caminho and os.name == 'nt':
        padrao = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
        if os.path.isfile(padrao):
            caminho = padrao
    if caminho:
        pytesseract.pytesseract.tesseract_cmd = caminho
    permitidos = '0123456789' if tipo == 'D' else 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    imagem = cv2.copyMakeBorder(imagem, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)
    imagem = cv2.resize(imagem, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    texto = pytesseract.image_to_string(imagem, config='--psm 10 -c tessedit_char_whitelist=' + permitidos, timeout=3).strip()
    return texto if len(texto) == 1 and texto in permitidos else None
