import time
from flask import Flask, request, redirect, url_for, render_template_string

import shared_state

app = Flask(__name__)

PAGINA = """
<!doctype html>
<html lang="pt-br">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Verificação de Lote</title>
  <style>
    body {
      font-family: sans-serif;
      max-width: 500px;
      margin: 0 auto;
      padding: 24px 16px 40px;
      text-align: center;
    }
    h1 { font-size: 20px; }

    .foto-container img {
      max-width: 100%;
      border: 10px solid {{ cor_borda }};
      border-radius: 6px;
      box-sizing: border-box;
    }
    .status { font-size: 26px; font-weight: bold; margin-top: 14px; color: {{ cor_borda }}; }
    .motivos { text-align: left; margin-top: 12px; display: inline-block; }
    .sem-leitura { color: #777; margin-top: 40px; }

    .botao-receita {
      margin-top: 40px;
      padding: 14px;
      width: 100%;
      font-size: 16px;
      cursor: pointer;
      border: none;
      border-radius: 6px;
      background: #333;
      color: white;
    }

    dialog {
      border: none;
      border-radius: 8px;
      padding: 24px;
      width: 90%;
      max-width: 440px;
    }
    dialog::backdrop { background: rgba(0,0,0,0.5); }

    label { display: block; margin-top: 12px; font-weight: bold; text-align: left; }
    input, select {
      width: 100%; padding: 8px; margin-top: 4px;
      box-sizing: border-box; font-size: 16px;
    }
    .botoes-modal { display: flex; gap: 8px; margin-top: 20px; }
    .botoes-modal button {
      flex: 1; padding: 12px; font-size: 16px; cursor: pointer;
      border: none; border-radius: 6px;
    }
    .btn-salvar { background: #2ecc71; color: white; }
    .btn-cancelar { background: #ddd; }
  </style>
</head>
<body>
  <h1>Verificação de Lote</h1>

  <div class="foto-container">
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
      <p class="sem-leitura">Nenhuma leitura registrada ainda.</p>
    {% endif %}
  </div>

  <button class="botao-receita" onclick="document.getElementById('modal-receita').showModal()">
    Alterar receita
  </button>

  <dialog id="modal-receita">
    <form method="post" action="/config">
      <h2>Alterar receita</h2>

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

      <div class="botoes-modal">
        <button type="button" class="btn-cancelar" onclick="document.getElementById('modal-receita').close()">Cancelar</button>
        <button type="submit" class="btn-salvar">Salvar</button>
      </div>
    </form>
  </dialog>

  {% if abrir_modal %}
  <script>document.getElementById('modal-receita').showModal();</script>
  {% endif %}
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
        abrir_modal=request.args.get("editar") == "1",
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