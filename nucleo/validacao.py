def _parse_mes_ano(data_str):
    if data_str is None:
        return None
    mes = int(data_str[1:3])
    ano = int(data_str[3:5])
    if not 1 <= mes <= 12:
        return None
    return (ano, mes)

def validar_dados(dados, lote_mae, fabricacao_esperada=None, validade_esperada=None):
    motivos = []
    if dados is None or dados.get('lote') is None:
        return {'aprovado': False, 'motivos': ['lote não identificado pelo OCR']}
    if dados['lote'] != lote_mae.strip().upper():
        motivos.append('lote divergente do lote-mãe')
    if fabricacao_esperada is not None:
        if dados.get('fabricacao') != fabricacao_esperada.strip().upper():
            motivos.append('fabricação divergente do esperado para este lote')
    if validade_esperada is not None:
        if dados.get('validade') != validade_esperada.strip().upper():
            motivos.append('validade divergente do esperado para este lote')
    if dados.get('validade') is not None:
        validade = _parse_mes_ano(dados['validade'])
        if validade is None:
            motivos.append('validade com mês inválido (possível erro de impressão)')
        if dados.get('fabricacao') is not None:
            fabricacao = _parse_mes_ano(dados['fabricacao'])
            if fabricacao is None:
                motivos.append('fabricação com mês inválido (possível erro de impressão)')
            elif validade is not None and fabricacao >= validade:
                motivos.append('fabricação não é anterior à validade')
    return {'aprovado': len(motivos) == 0, 'motivos': motivos}
