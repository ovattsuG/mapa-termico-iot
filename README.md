# 🌡️ Mapa Térmico em Tempo Real — IoT + MQTT + IDW

Visualização de temperatura ambiente em tempo real com interpolação espacial entre sensores IoT.  
Os dados chegam via **MQTT**, são processados pelo backend Python com **IDW (Inverse Distance Weighting)** e exibidos como heatmap interativo em **HTML/Canvas** — sem dependência de matplotlib ou geração de imagens.

---

## Arquitetura

```
Sensor IoT (ESP8266 + DHT11/DHT22)
        │
        │  publica JSON via MQTT
        ▼
broker.hivemq.com (broker público)
        │
        │  subscrição
        ▼
backend/temperatura.py  ──── IDW ────► grade 50×50 de temperaturas interpoladas
        │
        │  GET /mapa  (Flask REST API)
        ▼
frontend/index.html  ──── Canvas ────► Mapa térmico interativo no navegador
```

---

## Estrutura do Projeto

```
mapa-termico-iot/
├── backend/
│   └── temperatura.py        # MQTT + interpolação IDW + API Flask
├── frontend/
│   └── index.html            # Heatmap em canvas puro (HTML/JS)
├── hardware/
│   ├── medir_temp.ino        # Firmware ESP8266
│   ├── config.h              # ⚠️ Credenciais Wi-Fi (não versionar!)
│   └── config.h.example      # Modelo de config.h para novos devs
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Backend — `backend/temperatura.py`

### O que faz
- Conecta ao broker MQTT público `broker.hivemq.com` e subscreve o tópico `gustavo/projeto/mapa`
- A cada mensagem recebida, executa a interpolação **IDW** e armazena a grade de temperaturas em memória
- MQTT roda em thread em background; Flask serve os dados na thread principal
- Expõe dois endpoints REST:

| Endpoint | Descrição |
|---|---|
| `GET /mapa` | Grade interpolada completa + posição e temperatura dos sensores |
| `GET /status` | Status de conexão e últimas leituras brutas |

### Formato das mensagens MQTT esperadas

```json
{
  "id": "ESP_SALA_01",
  "temp_s1": 25.1,
  "temp_s2": 23.7
}
```

### Posição dos sensores (configurável em `temperatura.py`)

```python
pontos_conhecidos = np.array([[2, 5], [8, 5]])  # (x, y) em metros
LARGURA_SALA = 10   # metros
ALTURA_SALA  = 10   # metros
RESOLUCAO    = 50   # grade 50×50 = 2500 pontos interpolados
```

### Resposta do `GET /mapa`

```json
{
  "sensores": [
    {"x": 2.0, "y": 5.0, "temp": 25.1},
    {"x": 8.0, "y": 5.0, "temp": 23.7}
  ],
  "grid":      [[24.5, 24.6, ...], ...],
  "resolucao": 50,
  "largura":   10,
  "altura":    10
}
```

---

## Frontend — `frontend/index.html`

Arquivo HTML/JS puro, sem dependências externas (exceto fonte Google Fonts).

### Funcionalidades

- **Polling** do endpoint `/mapa` a cada N segundos (slider ajustável de 1–30 s)
- **Heatmap em `<canvas>`** renderizado diretamente no navegador com paleta térmica:

| Temperatura | Cor |
|---|---|
| Mais fria | 🔵 Azul escuro |
| Intermediária fria | 🩵 Ciano |
| Intermediária quente | 🟡 Amarelo |
| Mais quente | 🔴 Vermelho |

- **Tooltip interativo**: ao passar o mouse sobre qualquer ponto do mapa, exibe a temperatura interpolada naquele ponto e as coordenadas em metros
- **Mira (crosshair)** tracejada que acompanha o cursor no mapa
- **Marcadores** dos sensores S1/S2 com posição e temperatura atual
- **Cards** com leitura de cada sensor, delta entre eles e min/máx interpolado na sala
- **Barra de status** indicando se o servidor está online, aguardando ou offline

---

## Hardware — `hardware/medir_temp.ino`

Firmware para **ESP8266** com dois sensores DHT (DHT11 e DHT22).

### Dependências (Arduino IDE / PlatformIO)

| Biblioteca | Uso |
|---|---|
| `ESP8266WiFi` | Conexão Wi-Fi |
| `PubSubClient` | Cliente MQTT |
| `ArduinoJson` | Serialização JSON |
| `DHT sensor library` | Leitura dos sensores de temperatura |

### Configuração das credenciais

1. Copie `hardware/config.h.example` para `hardware/config.h`
2. Preencha com seu SSID e senha Wi-Fi:

```cpp
#define SECRET_SSID "minha_rede"
#define SECRET_PASS "minha_senha"
```

> ⚠️ `config.h` está no `.gitignore` e **nunca deve ser commitado**.

---

## Como Executar

### 1. Criar ambiente virtual e instalar dependências

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 2. Iniciar o backend

```bash
.venv/bin/python backend/temperatura.py
```

O servidor sobe em `http://localhost:5000`.  
Para matar e reiniciar:

```bash
pkill -f "temperatura.py" && .venv/bin/python backend/temperatura.py
```

### 3. Abrir o frontend

```bash
xdg-open frontend/index.html
```

---

## Dependências Python

| Pacote | Uso |
|---|---|
| `paho-mqtt` | Cliente MQTT (callback API v2) |
| `numpy` | Cálculo da grade IDW |
| `flask` | Servidor REST API |
| `flask-cors` | Permite requisições cross-origin do frontend |

> **Nota:** `scipy` e `matplotlib` **não são utilizados**. A interpolação IDW é implementada diretamente com NumPy, e a visualização é feita no browser via Canvas.

---

## Interpolação IDW

A **Inverse Distance Weighting** estima a temperatura em cada ponto da grade como a média ponderada das leituras dos sensores, com peso inversamente proporcional à distância:

$$T_p = \frac{\sum_{i} w_i \cdot T_i}{\sum_{i} w_i}, \quad w_i = \frac{1}{d_i^{\,p}}$$

- `d_i` — distância do ponto ao sensor *i*
- `p` — potência (padrão: 2)

**Por que IDW em vez de `scipy.griddata`?**
- Funciona com qualquer número de sensores (inclusive 2)
- Não exige pontos não-colineares (sem erros de triangulação Delaunay)
- Sem dependências além de NumPy
