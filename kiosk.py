"""Local inspection prototype. No physical reject output is enabled."""
import json, os, sqlite3, threading, time, re
from pathlib import Path
from flask import Flask, jsonify, request, Response, render_template
ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("OCR_DB", str(ROOT / "inspection.sqlite3")))
app = Flask(__name__, template_folder="web")
lock = threading.Lock()
pendentes = {}
sequencia = 0

def cancelar_rejeicoes():
    for temporizador in pendentes.values():
        temporizador.cancel()
    pendentes.clear()
    state["pulso_simulado"] = False

def agendar_rejeicao(inicio, receita):
    global sequencia
    prazo = inicio + receita["atraso_rejeicao_ms"] / 1000
    with lock:
        if not state["running"]: return "cancelada"
        if time.monotonic() >= prazo:
            state.update(running=False, fault="Prazo de rejeição excedido")
            cancelar_rejeicoes()
            return "prazo_excedido"
        sequencia += 1
        identificador = sequencia
        def finalizar():
            with lock:
                if identificador not in pendentes: return
                pendentes.pop(identificador)
                state["pulso_simulado"] = False
        def disparar():
            with lock:
                if identificador not in pendentes or not state["running"]: return
                atraso = (time.monotonic() - prazo) * 1000
                if atraso > 50 or state["pulso_simulado"]:
                    state.update(running=False, fault="Falha de temporização da rejeição")
                    cancelar_rejeicoes()
                    return
                state["rejeicoes_simuladas"] += 1
                state["pulso_simulado"] = True
                state["ultimo_atraso_ms"] = round((time.monotonic()-inicio)*1000)
                temporizador = threading.Timer(receita["duracao_pulso_ms"]/1000, finalizar)
                temporizador.daemon = True
                pendentes[identificador] = temporizador
                temporizador.start()
        temporizador = threading.Timer(max(0, prazo-time.monotonic()), disparar)
        temporizador.daemon = True
        pendentes[identificador] = temporizador
        temporizador.start()
        return "agendada_simulacao"
state = {"running": False, "busy": False, "fault": None, "pulso_simulado": False, "rejeicoes_simuladas": 0, "ultimo_atraso_ms": None}
def connect():
    c = sqlite3.connect(DB, timeout=5)
    c.row_factory = sqlite3.Row
    return c
def init():
    with connect() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("CREATE TABLE IF NOT EXISTS recipe (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS inspection (id INTEGER PRIMARY KEY, created REAL, data TEXT, photo BLOB)")
def recipe():
    with connect() as c:
        r = c.execute("SELECT data FROM recipe WHERE id=1").fetchone()
    return dict(atraso_rejeicao_ms=1100, duracao_pulso_ms=100, prefixo_lote="L", prefixo_fabricacao="F", prefixo_validade="V") | json.loads(r[0]) if r else None
def snapshot():
    with connect() as c:
        rows = c.execute("SELECT id,created,data FROM inspection ORDER BY id DESC LIMIT 1").fetchone()
        counts = c.execute("SELECT count(*), coalesce(sum(json_extract(data,'$.aprovado')=1),0) FROM inspection").fetchone()
    return dict(state, rejeicoes_pendentes=len(pendentes), recipe=recipe(), total=counts[0], approved=counts[1], rejected=counts[0]-counts[1],
                last=dict(id=rows[0], created=rows[1], **json.loads(rows[2])) if rows else None)
@app.get("/")
def index():
    resposta = app.make_response(render_template("index.html", simulacao=os.environ.get("OCR_SIMULATION")=="1"))
    resposta.headers["Cache-Control"] = "no-store"
    return resposta
@app.get("/api/status")
def status(): return jsonify(snapshot())
@app.get("/api/receita")
def get_recipe(): return jsonify(recipe())
@app.put("/api/receita")
def put_recipe():
    d = request.get_json(silent=True) or {}
    try:
        r = {k:str(d[k]).strip().upper() for k in ("lote_mae","fabricacao_esperada","validade_esperada")}
        r["tipo_embalagem"] = d["tipo_embalagem"]
        for campo, chave, padrao, tamanho in (("lote_mae","prefixo_lote","L",6), ("fabricacao_esperada","prefixo_fabricacao","F",4), ("validade_esperada","prefixo_validade","V",4)):
            prefixo = str(d.get(chave, padrao)).strip().upper()
            if not re.fullmatch(r"[A-Z]", prefixo):
                raise ValueError("Prefixo deve ser uma letra")
            r[chave] = prefixo
            if len(r[campo]) == tamanho:
                r[campo] = prefixo + r[campo]
            elif r[campo] and not r[campo].startswith(prefixo):
                raise ValueError("Prefixo divergente em " + campo)
        for campo, minimo, maximo in (("atraso_rejeicao_ms", 100, 5000), ("duracao_pulso_ms", 10, 500)):
            valor = str(d[campo])
            if not valor.isdecimal() or not minimo <= int(valor) <= maximo: raise ValueError(f"{campo}: informe um inteiro entre {minimo} e {maximo} ms")
            r[campo] = int(valor)
        if r["tipo_embalagem"] not in ("cartucho","blister"): raise ValueError("Tipo de embalagem inválido")
        if not re.fullmatch(r"[A-Z][0-9][A-Z][0-9]{4}",r["lote_mae"]): raise ValueError("Lote inválido. Exemplo: L5P9500")
        for k,p in (("fabricacao_esperada",r["prefixo_fabricacao"]),("validade_esperada",r["prefixo_validade"])):
            if k=="fabricacao_esperada" and r["tipo_embalagem"]=="blister": r[k]=None; continue
            if not re.fullmatch(p+r"(0[1-9]|1[0-2])[0-9]{2}",r[k]): raise ValueError(f"{k}: use o formato {p}MMAA, com mês de 01 a 12")
        if r["fabricacao_esperada"] and r["fabricacao_esperada"][3:]+r["fabricacao_esperada"][1:3] >= r["validade_esperada"][3:]+r["validade_esperada"][1:3]: raise ValueError("Validade deve ser posterior à fabricação")
    except ValueError as erro: return jsonify(error=str(erro)),400
    except (KeyError,TypeError): return jsonify(error="Receita incompleta"),400
    with lock:
        if state["running"] or state["busy"]: return jsonify(error="Pause e aguarde a inspeção"),409
        with connect() as c: c.execute("INSERT OR REPLACE INTO recipe VALUES(1,?)",(json.dumps(r),))
    return jsonify(r)
@app.post("/api/operacao/<action>")
def operation(action):
    with lock:
        if action=="pausar":
            state["running"]=False
            cancelar_rejeicoes()
        elif action=="iniciar":
            if not recipe(): return jsonify(error="Salve uma receita válida antes de iniciar"),409
            if state["busy"]: return jsonify(error="Aguarde a inspeção atual"),409
            state.update(running=True,fault=None)
        else: return jsonify(error="Comando inválido"),404
    return jsonify(state)
def inspect(simulate=None, inicio=None):
    start = time.monotonic() if inicio is None else inicio
    with lock:
        if not state["running"] or state["busy"]: return False
        state["busy"]=True
        r=recipe()
    photo=None
    try:
        if simulate is not None:
            result={"aprovado":simulate,"motivos":[] if simulate else ["Reprovação simulada"],"dados_lidos":{"lote":r["lote_mae"] if simulate else None},"simulado":True}
        else:
            import cv2, ocr
            result=ocr.verificar_embalagem_ao_vivo(roi="auto",**{k:r[k] for k in ("lote_mae","tipo_embalagem","fabricacao_esperada","validade_esperada")})
            ok, buf=cv2.imencode(".jpg",result.pop("imagem_tratada"))
            if not ok: raise RuntimeError("Falha ao codificar imagem")
            photo=buf.tobytes()
    except Exception as e:
        result={"aprovado":False,"motivos":["Falha de inspeção: "+str(e)],"dados_lidos":None}
        with lock:
            state.update(running=False,fault=str(e))
            cancelar_rejeicoes()
    try:
        result.update(receita=r,latencia_ms=round((time.monotonic()-start)*1000))
        result["rejeicao"] = agendar_rejeicao(start, r) if not result["aprovado"] else "desnecessaria"
        with connect() as c: c.execute("INSERT INTO inspection(created,data,photo) VALUES(?,?,?)",(time.time(),json.dumps(result),photo))
    except Exception as e:
        with lock: state.update(running=False,fault=str(e))
    finally:
        with lock: state["busy"]=False
    return True
@app.post("/api/simular/<kind>")
def simulate(kind):
    if os.environ.get("OCR_SIMULATION")!="1": return jsonify(error="Modo de simulação desativado"),403
    if kind not in ("ok","fail"): return jsonify(error="Simulação inválida"),404
    return (jsonify(ok=True),202) if inspect(kind=="ok") else (jsonify(error="Inicie a operação e aguarde a inspeção atual"),409)
@app.get("/api/foto/<int:id>")
def photo(id):
    with connect() as c: row=c.execute("SELECT photo FROM inspection WHERE id=?",(id,)).fetchone()
    return Response(row[0],mimetype="image/jpeg") if row and row[0] else ("",404)
@app.get("/api/historico")
def history():
    with connect() as c: rows=c.execute("SELECT id,created,data FROM inspection ORDER BY id DESC LIMIT 100").fetchall()
    return jsonify([dict(id=x[0],created=x[1],**json.loads(x[2])) for x in rows])
@app.get("/api/events")
def events():
    def stream():
        previous=None
        while True:
            data=json.dumps(snapshot(),ensure_ascii=False)
            if data!=previous:
                yield "data: "+data+"\n\n"
                previous=data
            else: yield ": heartbeat\n\n"
            time.sleep(.15)
    return Response(stream(),mimetype="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.post("/api/treinamento/imagem")
def treinar_imagem():
    if os.environ.get("OCR_SIMULATION") != "1":
        return jsonify(error="Disponível apenas em simulação"), 403
    import cv2, numpy as np, ocr
    arquivo = request.files.get("imagem")
    if not arquivo:
        return jsonify(error="Envie uma imagem"), 400
    dados = arquivo.read(8 * 1024 * 1024 + 1)
    if len(dados) > 8 * 1024 * 1024:
        return jsonify(error="Imagem excede 8 MB"), 413
    frame = cv2.imdecode(np.frombuffer(dados, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None or frame.size > 36000000:
        return jsonify(error="Imagem inválida ou muito grande"), 400
    with lock:
        if state["running"] or state["busy"]:
            return jsonify(error="Pause a operação"), 409
        r = recipe()
        if not r:
            return jsonify(error="Cadastre uma receita"), 409
        state["busy"] = True
    try:
        resultado = ocr._processar_frame(frame, roi="auto", treinamento=True, **{k:r[k] for k in ("lote_mae","tipo_embalagem","fabricacao_esperada","validade_esperada")})
        resultado.pop("imagem_tratada")
        return jsonify(resultado)
    finally:
        with lock:
            state["busy"] = False

@app.get("/api/aprendizado/candidatos")
def candidatos_aprendizado():
    if os.environ.get("OCR_SIMULATION") != "1":
        return jsonify(error="Disponível apenas em simulação"), 403
    from nucleo.aprendizado import listar_candidatos
    return jsonify(listar_candidatos())

@app.post("/api/aprendizado/candidatos/<identificador>")
def aprovar_candidato(identificador):
    if os.environ.get("OCR_SIMULATION") != "1":
        return jsonify(error="Disponível apenas em simulação"), 403
    from nucleo.aprendizado import validar_candidato
    dados = request.get_json(silent=True) or {}
    with lock:
        if state["running"] or state["busy"]:
            return jsonify(error="Pause a operação"), 409
        try:
            resultado = validar_candidato(identificador, str(dados.get("caractere","")).upper(), dados.get("substituir"))
            return jsonify(resultado=resultado)
        except (ValueError, FileNotFoundError) as erro:
            return jsonify(error=str(erro)), 400

@app.get("/api/aprendizado/biblioteca")
def biblioteca_aprendizado():
    if os.environ.get("OCR_SIMULATION") != "1":
        return jsonify(error="Disponível apenas em simulação"), 403
    from nucleo.biblioteca import raiz, trava_biblioteca
    from nucleo.aprendizado import fila
    with trava_biblioteca:
        ativos = [{"tipo": tipo, "arquivo": p.name, "caractere": p.name.split("_")[0]}
                  for tipo in ("letras", "digitos") for p in sorted((raiz / tipo).glob("*.png"))]
    return jsonify(ativos=ativos, fila=fila.qsize())

@app.get("/api/aprendizado/imagem/<tipo>/<arquivo>")
def imagem_aprendizado(tipo, arquivo):
    if os.environ.get("OCR_SIMULATION") != "1":
        return "", 403
    from flask import send_from_directory
    from nucleo.biblioteca import raiz
    if tipo not in ("letras", "digitos", "candidatos") or not re.fullmatch(r"[A-Za-z0-9_]+\.png", arquivo):
        return "", 404
    return send_from_directory(raiz / tipo, arquivo, mimetype="image/png")

@app.delete("/api/aprendizado/candidatos/<identificador>")
def descartar_candidato(identificador):
    if os.environ.get("OCR_SIMULATION") != "1":
        return "", 403
    from nucleo.aprendizado import pasta, trava
    if not re.fullmatch(r"[0-9a-f]{32}", identificador):
        return jsonify(error="Identificador inválido"), 400
    with lock:
        if state["running"] or state["busy"]:
            return jsonify(error="Pause a operação"), 409
        with trava:
            meta = pasta / (identificador + ".json")
            if not meta.exists():
                return jsonify(error="Candidato inexistente"), 404
            meta.unlink()
            (pasta / (identificador + ".png")).unlink(missing_ok=True)
    return jsonify(ok=True)

def sensor_loop():
    from gpiozero import Button
    sensor=Button(int(os.environ.get("OCR_SENSOR_PIN","17")),pull_up=True,bounce_time=.02)
    def trigger(inicio):
        if state["running"]:
            if not inspect(inicio=inicio):
                with lock:
                    state.update(running=False,fault="Sensor acionado durante inspeção")
                    cancelar_rejeicoes()
    sensor.when_pressed=lambda: threading.Thread(target=trigger,args=(time.monotonic(),),daemon=True).start()
    threading.Event().wait()
if __name__=="__main__":
    init()
    if os.environ.get("OCR_SIMULATION")!="1":
        threading.Thread(target=sensor_loop,daemon=True).start()
    app.run(host="127.0.0.1",port=5000,threaded=True,use_reloader=False)
