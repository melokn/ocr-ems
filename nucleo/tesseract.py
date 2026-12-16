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
