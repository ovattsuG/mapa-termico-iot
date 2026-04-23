import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
import json
import numpy as np
import threading
from flask import Flask, jsonify
from flask_cors import CORS

# -------------------------------------------------------------------
# 1. Configurações Físicas
# -------------------------------------------------------------------
# Posições dos sensores na sala (em metros)
# Sensor 1: (x=2, y=5)  |  Sensor 2: (x=8, y=5)
pontos_conhecidos = np.array([[2, 5], [8, 5]], dtype=float)
LARGURA_SALA = 10   # metros
ALTURA_SALA  = 10   # metros
RESOLUCAO    = 50   # pontos por eixo na grade (50x50 = 2500 pontos)

# Estado global compartilhado entre MQTT e Flask
estado = {
    "t1": None,
    "t2": None,
    "grid": None,   # matriz RESOLUCAO x RESOLUCAO com temperaturas interpoladas
}
lock = threading.Lock()

# -------------------------------------------------------------------
# 2. Interpolação IDW (Inverse Distance Weighting)
# -------------------------------------------------------------------
def interpolacao_idw(pontos, valores, grid_x, grid_y, potencia=2):
    """Calcula a temperatura em cada ponto da grade por ponderação inversa da distância."""
    grid_z = np.zeros_like(grid_x, dtype=float)
    for i in range(grid_x.shape[0]):
        for j in range(grid_x.shape[1]):
            distancias = np.sqrt(
                (pontos[:, 0] - grid_x[i, j])**2 +
                (pontos[:, 1] - grid_y[i, j])**2
            )
            if np.any(distancias == 0):
                grid_z[i, j] = valores[distancias == 0][0]
            else:
                pesos = 1.0 / distancias**potencia
                grid_z[i, j] = np.sum(pesos * valores) / np.sum(pesos)
    return grid_z

def calcular_grade(t1, t2):
    valores = np.array([t1, t2])
    grid_x, grid_y = np.mgrid[
        0:LARGURA_SALA:complex(RESOLUCAO),
        0:ALTURA_SALA:complex(RESOLUCAO)
    ]
    grid_z = interpolacao_idw(pontos_conhecidos, valores, grid_x, grid_y)
    return grid_z.tolist()   # lista de listas, fácil de serializar em JSON

# -------------------------------------------------------------------
# 3. MQTT
# -------------------------------------------------------------------
def on_message(client, userdata, msg):
    try:
        dados = json.loads(msg.payload.decode())
        t1 = float(dados['temp_s1'])
        t2 = float(dados['temp_s2'])
        print(f"[MQTT] Recebido: S1={t1}°C  S2={t2}°C")

        grade = calcular_grade(t1, t2)

        with lock:
            estado["t1"]   = t1
            estado["t2"]   = t2
            estado["grid"] = grade

    except Exception as e:
        print(f"[MQTT] Erro ao processar: {e}")

def iniciar_mqtt():
    cliente = mqtt.Client(CallbackAPIVersion.VERSION2)
    cliente.on_message = on_message
    cliente.connect("broker.hivemq.com", 1883)
    cliente.subscribe("gustavo/projeto/mapa")
    print("[MQTT] Conectado e aguardando mensagens…")
    cliente.loop_forever()

# -------------------------------------------------------------------
# 4. API Flask
# -------------------------------------------------------------------
app = Flask(__name__)
CORS(app)  # permite requests do frontend (qualquer origem)

@app.route("/mapa", methods=["GET"])
def get_mapa():
    """
    Retorna o estado atual do mapa térmico como JSON:
    {
      "sensores": [{"x": 2, "y": 5, "temp": 25.1}, ...],
      "grid": [[...], ...],          // grade RESOLUCAO x RESOLUCAO
      "resolucao": 50,
      "largura": 10,
      "altura": 10
    }
    """
    with lock:
        if estado["grid"] is None:
            return jsonify({"erro": "Aguardando dados dos sensores…"}), 503

        return jsonify({
            "sensores": [
                {"x": float(pontos_conhecidos[0][0]), "y": float(pontos_conhecidos[0][1]), "temp": estado["t1"]},
                {"x": float(pontos_conhecidos[1][0]), "y": float(pontos_conhecidos[1][1]), "temp": estado["t2"]},
            ],
            "grid":      estado["grid"],
            "resolucao": RESOLUCAO,
            "largura":   LARGURA_SALA,
            "altura":    ALTURA_SALA,
        })

@app.route("/status", methods=["GET"])
def get_status():
    with lock:
        return jsonify({
            "conectado": estado["grid"] is not None,
            "t1": estado["t1"],
            "t2": estado["t2"],
        })

# -------------------------------------------------------------------
# 5. Inicialização
# -------------------------------------------------------------------
if __name__ == "__main__":
    # MQTT roda em background; Flask roda na thread principal
    t = threading.Thread(target=iniciar_mqtt, daemon=True)
    t.start()

    print("[API] Servidor iniciado em http://localhost:5000")
    print("[API] Endpoint: GET /mapa")
    app.run(host="0.0.0.0", port=5000, debug=False)