import cv2

def capturar_da_webcam(indice=0, descartar_frames=5):
    cap = cv2.VideoCapture(indice)
    if not cap.isOpened():
        raise RuntimeError(f'Não foi possível abrir a câmera (índice {indice}).')
    for _ in range(descartar_frames):
        cap.read()
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError('Falha ao capturar frame da webcam.')
    return frame
