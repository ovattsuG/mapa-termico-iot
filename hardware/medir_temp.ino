#include <ESP8266WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include "config.h"
#include "DHT.h"

// --- Configurações de Conexão
const char* ssid = SECRET_SSID;
const char* password = SECRET_PASS;
const char* mqtt_server = "broker.hivemq.com";

// --- Hardware ---
#define DHTPIN_A 2  // D4
#define DHTPIN_B 5  // D1 
DHT dht11(DHTPIN_A, DHT11);
DHT dht22(DHTPIN_B, DHT22);

WiFiClient espClient;
PubSubClient client(espClient);

unsigned long tempoAnterior = 0;
const long intervalo = 15000; // Envia a cada 5 segundos

void setup_wifi() {
  Serial.print("\nConectando em ");
  Serial.println(ssid);
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi Conectado!");
}

void reconnect() {
  while (!client.connected()) {
    Serial.print("Tentando conexão MQTT...");
    // Identificador único para o broker não te confundir com outro user
    String clientId = "GustavoESP8266-" + String(random(0xffff), HEX);
    if (client.connect(clientId.c_str())) {
      Serial.println("conectado ao Broker!");
    } else {
      Serial.print("falhou, rc=");
      Serial.print(client.state());
      delay(5000);
    }
  }
}

void setup() {
  Serial.begin(115200); // ESP8266 trabalha melhor em 115200
  dht11.begin();
  dht22.begin();
  setup_wifi();
  client.setServer(mqtt_server, 1883);
}

void loop() {
  if (!client.connected()) {
    reconnect();
  }
  client.loop(); // Mantém a conexão ativa

  unsigned long tempoAtual = millis();

  // Só entra aqui a cada 5 segundos
  if (tempoAtual - tempoAnterior >= intervalo) {
    tempoAnterior = tempoAtual;

    float t1 = dht11.readTemperature();
    float t2 = dht22.readTemperature();

    if (isnan(t1) || isnan(t2)) {
      Serial.println("Falha na leitura dos sensores!");
      return; 
    }

    // Criando o pacote JSON para o Python
    StaticJsonDocument<128> doc;
    doc["id"] = "ESP_SALA_01";
    doc["temp_s1"] = t1;
    doc["temp_s2"] = t2;

    char buffer[128];
    serializeJson(doc, buffer);

    // Enviando para o tópico
    Serial.print("Publicando: ");
    Serial.println(buffer);
    client.publish("gustavo/projeto/mapa", buffer);
  }
}