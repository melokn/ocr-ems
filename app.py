import time
from flask import Flask, request, redirect, url_for, render_template_string

import shared_state

app = Flask(__name__)

PAGINA = """
<!doctype html>
<html lang="pt-br">
<head>
  <meta charset="utf-8">
  <title>Verificação de Lote</title>
  <style>
    body { font-family: sans-serif; max-width: 600px; margin: 30px auto; padding: 0 16px; }
    label { display: block; margin-top: 12px; font-weight: bold; }
    input, select { width: 100%; padding: 8px; margin-top: 4px; box-sizing: border-box; font-size: 16px; }
    button { margin-top: 20px; padding: 12px; width: 100%; font-size: 16px; cursor: pointer; }
    .foto-container { margin-top: 32px; text-align: center; }
    .foto-container img {
      max-width: 100%;
      border: 10px solid {{ cor_borda }};
      border-radius: 6px;
      box-sizing: border-box;
    }
    .status { font-size: 22px; font-weight: bold; margin-top: 10px; color: {{ cor_borda }}; }
    .motivos { text-align: left; margin-top: 10px; }
  </style>
</head>
<body>
  <h2>Configuração da Produção</h2>
  <form method="post" action="/config">
    <label>Lote-mãe</label>
    <input type="text" name="lote_mae" value="{{ config.lote_mae }}">

    <label>Fabricação esperada (ex: F0325)</label>
    <input type="text" name="fabricacao_esperada" value="{{ config.fabricacao_esperada }}">

    <label>Validade esperada (ex: V0327)</label>
    <input type="text" name="validade_esperada" value="{{ config.validade_esperada }}">

    <label>Tipo de embalagem</label>
    <select name="tipo_embalagem">
      <option value="cartucho" {% if config.tipo_embalagem == "cartucho" %}selected{% endif %}>Cartucho</option>
      <option value="blister" {% if config.tipo_embalagem == "blister" %}selected{% endif %}>Blister</option>
    </select>

    <label>Intervalo sensor → câmera (segundos)</label>
    <input type="number" step="0.01" min="0" name="intervalo_sensor_camera" value="{{ config.intervalo_sensor_camera }}">

    <label>Intervalo câmera → relé (segundos)</label>
    <input type="number" step="0.01" min="0" name="intervalo_camera_rele" value="{{ config.intervalo_camera_rele }}">

    <button type="submit">Salvar configuração</button>
  </form>

  <div class="foto-container">
    <h2>Última leitura</h2>
    {% if resultado %}
      <img src="{{ url_for('static', filename='ultima_foto.png') }}?t={{ agora }}">
      <div class="status">{{ "APROVADO" if resultado.aprovado else "REPROVADO" }}</div>
      {% if not resultado.aprovado %}
        <ul class="motivos">
          {% for motivo in resultado.motivos %}
            <li>{{ motivo }}</li>
          {% endfor %}
        </ul>
      {% endif %}
    {% else %}
      <p>Nenhuma leitura registrada ainda.</p>
    {% endif %}
  </div>
</body>
</html>
"""


@app.route("/")
def index():
    config = shared_state.carregar_config()
    resultado = shared_state.carregar_resultado()

    if resultado is None:
        cor_borda = "#999999"
    elif resultado.get("aprovado"):
        cor_borda = "#2ecc71"
    else:
        cor_borda = "#e74c3c"

    return render_template_string(
        PAGINA, config=config, resultado=resultado,
        cor_borda=cor_borda, agora=time.time(),
    )


@app.route("/config", methods=["POST"])
def salvar():
    config = {
        "lote_mae": request.form.get("lote_mae", "").strip(),
        "fabricacao_esperada": request.form.get("fabricacao_esperada", "").strip(),
        "validade_esperada": request.form.get("validade_esperada", "").strip(),
        "tipo_embalagem": request.form.get("tipo_embalagem", "cartucho"),
        "intervalo_sensor_camera": float(request.form.get("intervalo_sensor_camera") or 0),
        "intervalo_camera_rele": float(request.form.get("intervalo_camera_rele") or 0),
    }
    shared_state.salvar_config(config)
    return redirect(url_for("index"))


if __name__ == "__main__":
   app.run(host="0.0.0.0", port=5000, debug=False)