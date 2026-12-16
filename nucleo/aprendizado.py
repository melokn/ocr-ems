import json
import logging
from queue import Queue, Full
from threading import Thread, Lock
from uuid import uuid4
import cv2
from .biblioteca import raiz, adicionar_template
from .tesseract import reconhecer_caractere

fila = Queue(maxsize=32)
trava = Lock()
trava_worker = Lock()
worker = None
pasta = raiz / 'candidatos'

def processar_fila():
    while True:
        imagem, tipo, similaridade = fila.get()
        try:
            caractere = reconhecer_caractere(imagem, tipo)
            if caractere:
                with trava:
                    pasta.mkdir(parents=True, exist_ok=True)
                    if len(list(pasta.glob('*.json'))) >= 500:
                        continue
                    identificador = uuid4().hex
                    if cv2.imwrite(str(pasta / (identificador + '.png')), imagem):
                        (pasta / (identificador + '.json')).write_text(json.dumps(dict(id=identificador, caractere=caractere, tipo=tipo, similaridade=similaridade)), encoding='utf-8')
        except Exception:
            logging.exception('Falha no aprendizado OCR')
        finally:
            fila.task_done()

def enfileirar(imagem, tipo, similaridade):
    global worker
    with trava_worker:
        if worker is None or not worker.is_alive():
            worker = Thread(target=processar_fila, daemon=True)
            worker.start()
    try:
        fila.put_nowait((imagem.copy(), tipo, similaridade))
        return True
    except Full:
        return False

def listar_candidatos():
    with trava:
        return [json.loads(p.read_text(encoding='utf-8')) for p in sorted(pasta.glob('*.json'))]

def validar_candidato(identificador, caractere, substituir=None):
    if len(identificador) != 32 or any(c not in '0123456789abcdef' for c in identificador):
        raise ValueError('Identificador inválido')
    with trava:
        meta = pasta / (identificador + '.json')
        foto = pasta / (identificador + '.png')
        dados = json.loads(meta.read_text(encoding='utf-8'))
        permitidos = '0123456789' if dados['tipo'] == 'D' else 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
        if len(caractere) != 1 or caractere not in permitidos:
            raise ValueError('Rótulo incompatível')
        imagem = cv2.imread(str(foto), 0)
        if imagem is None:
            raise ValueError('Imagem inválida')
        resultado = adicionar_template(caractere, imagem, substituir)
        if resultado != 'limite_atingido':
            meta.unlink()
            foto.unlink()
        return resultado
