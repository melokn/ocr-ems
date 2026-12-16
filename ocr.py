import cv2
from time import perf_counter
from nucleo.captura import capturar_da_webcam
from nucleo.processamento import detectar_roi_automatico, preprocessar_imagem
from nucleo.tesseract import extrair_texto
from nucleo.biblioteca import PASTA_TEMPLATES, TEMPLATES_DIGITOS, TEMPLATES_LETRAS, _carregar_templates, _normalizar_para_comparacao
from nucleo.segmentacao import _segmentar_por_linhas
from nucleo.reconhecimento import TEMPLATE_LOTE, TEMPLATE_DATA, LIMIAR_CONFIANCA, _reconhecer_caractere, _reconhecer_grupo, extrair_dados_cartucho, extrair_dados_blister
from nucleo.validacao import _parse_mes_ano, validar_dados

def _processar_frame(frame, lote_mae, tipo_embalagem, roi=None, fabricacao_esperada=None, validade_esperada=None, diagnostico=False, treinamento=False):
    tempos = {}
    inicio = perf_counter()
    extratores = {'cartucho': extrair_dados_cartucho, 'blister': extrair_dados_blister}
    if tipo_embalagem not in extratores:
        raise ValueError('tipo_embalagem deve ser "cartucho" ou "blister"')
    imagem_tratada = preprocessar_imagem(frame, roi=roi)
    tempos["preprocessamento"] = round((perf_counter() - inicio) * 1000, 2)
    inicio = perf_counter()
    dados = extratores[tipo_embalagem](imagem_tratada, treinamento=treinamento)
    tempos["reconhecimento"] = round((perf_counter() - inicio) * 1000, 2)
    inicio = perf_counter()
    resultado_validacao = validar_dados(dados, lote_mae, fabricacao_esperada=fabricacao_esperada, validade_esperada=validade_esperada)
    tempos['validacao'] = round((perf_counter() - inicio) * 1000, 2)
    inicio = perf_counter()
    texto = extrair_texto(imagem_tratada) if diagnostico else None
    tempos['tesseract'] = round((perf_counter() - inicio) * 1000, 2)
    return {'tempos_ms': tempos, 'texto_bruto_ocr': texto, 'dados_lidos': dados, 'lote_mae': lote_mae, 'imagem_tratada': imagem_tratada, **resultado_validacao}

def verificar_embalagem(caminho_imagem, lote_mae, tipo_embalagem, roi=None, fabricacao_esperada=None, validade_esperada=None, diagnostico=False, treinamento=False):
    inicio = perf_counter()
    frame = cv2.imread(caminho_imagem)
    if frame is None:
        raise FileNotFoundError(f'Imagem não encontrada: {caminho_imagem}')
    captura = round((perf_counter() - inicio) * 1000, 2)
    resultado = _processar_frame(frame, lote_mae, tipo_embalagem, roi=roi, fabricacao_esperada=fabricacao_esperada, validade_esperada=validade_esperada, diagnostico=diagnostico, treinamento=treinamento)
    resultado["tempos_ms"]["captura"] = captura
    return resultado

def verificar_embalagem_ao_vivo(lote_mae, tipo_embalagem, indice_camera=0, roi=None, fabricacao_esperada=None, validade_esperada=None, diagnostico=False, treinamento=False):
    inicio = perf_counter()
    frame = capturar_da_webcam(indice_camera)
    captura = round((perf_counter() - inicio) * 1000, 2)
    resultado = _processar_frame(frame, lote_mae, tipo_embalagem, roi=roi, fabricacao_esperada=fabricacao_esperada, validade_esperada=validade_esperada, diagnostico=diagnostico, treinamento=treinamento)
    resultado["tempos_ms"]["captura"] = captura
    return resultado

# import RPi.GPIO as GPIO
# import time

# PINO_SENSOR_PRESENCA = 17
# PINO_RELE_DESCARTE = 27

# GPIO.setmode(GPIO.BCM)
# GPIO.setup(PINO_SENSOR_PRESENCA, GPIO.IN, pull_up_down=GPIO.PUD_UP)
# GPIO.setup(PINO_RELE_DESCARTE, GPIO.OUT, initial=GPIO.LOW)

# def aguardar_presenca():
#     while GPIO.input(PINO_SENSOR_PRESENCA) != GPIO.LOW:
#         time.sleep(0.01)

# def acionar_descarte(duracao_segundos=0.3):
#     GPIO.output(PINO_RELE_DESCARTE, GPIO.HIGH)
#     time.sleep(duracao_segundos)
#     GPIO.output(PINO_RELE_DESCARTE, GPIO.LOW)

if __name__ == '__main__':
    import time
    import shared_state
    print('Sistema pronto (Ctrl+C para sair).')
    while True:
        input('Pressione Enter para simular a passagem de um item...')
        config = shared_state.carregar_config()
        time.sleep(config['intervalo_sensor_camera'])
        resultado = verificar_embalagem_ao_vivo(lote_mae=config['lote_mae'], tipo_embalagem=config['tipo_embalagem'], roi='auto', fabricacao_esperada=config['fabricacao_esperada'] or None, validade_esperada=config['validade_esperada'] or None)
        imagem_tratada = resultado.pop('imagem_tratada')
        shared_state.salvar_resultado(resultado, imagem_tratada)
        print(resultado)
        if not resultado['aprovado']:
            print('REPROVADO:', resultado['motivos'])
            time.sleep(config['intervalo_camera_rele'])
            # acionar_descarte()
        else:
            print('Aprovado.')