// Medidor de energia do cluster: NodeMCU V3 (ESP8266) lendo um PZEM-004T v3.0 (100 A) por Modbus-RTU
// e publicando no Mosquitto. O PZEM fica na entrada da fonte dos três ESP32, então mede o cluster todo
// (placas, displays e perdas da fonte).
//
// Placa: "NodeMCU 1.0 (ESP-12E Module)". Bibliotecas: esp8266 core, PZEM004Tv30 (mandulaj), PubSubClient.
//
// Tópicos (PREFIXO padrão "tcc"):
//   tcc/energia/{MEDIDOR_ID}/leitura  a cada INTERVALO_MS, QoS 0
//   tcc/energia/{MEDIDOR_ID}/estado   retido; "online" ao conectar, LWT "offline"
#include <ESP8266WiFi.h>
#include <PZEM004Tv30.h>
#include <PubSubClient.h>
#include <SoftwareSerial.h>
#include <time.h>

#include "config.h"
#if MQTT_TLS
#include <WiFiClientSecure.h>
#include "ca.h"
#endif

#define VERSAO_FIRMWARE "1.0"

SoftwareSerial serialPzem(PINO_PZEM_RX, PINO_PZEM_TX);
PZEM004Tv30 pzem(serialPzem);

#if MQTT_TLS
BearSSL::WiFiClientSecure rede;
BearSSL::X509List ancora(CA_PEM);
#else
WiFiClient rede;
#endif
PubSubClient mqtt(rede);

const String topicoLeitura = String(PREFIXO) + "/energia/" + MEDIDOR_ID + "/leitura";
const String topicoEstado = String(PREFIXO) + "/energia/" + MEDIDOR_ID + "/estado";

unsigned long seq = 0;
unsigned long ultimaLeitura = 0;
unsigned long ultimaTentativaMqtt = 0;
unsigned long ultimoLimite = 0;
long limiteAlarmeW = -1;   // registrador 0x0001 do PZEM (não exposto pela biblioteca)
int endereco = -1;

// ---------------------------------------------------------------- Modbus: limite do alarme
uint16_t crcModbus(const uint8_t* dados, size_t n) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < n; i++) {
    crc ^= dados[i];
    for (int b = 0; b < 8; b++) crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : crc >> 1;
  }
  return crc;
}

// Lê o registrador de retenção 0x0001 (limite de potência do alarme, em W). -1 se não responder.
long lerLimiteAlarme() {
  uint8_t pedido[8] = {0xF8, 0x03, 0x00, 0x01, 0x00, 0x01, 0, 0};
  uint16_t crc = crcModbus(pedido, 6);
  pedido[6] = crc & 0xFF;
  pedido[7] = crc >> 8;
  while (serialPzem.available()) serialPzem.read();
  serialPzem.write(pedido, 8);
  uint8_t resp[7];
  size_t n = 0;
  unsigned long inicio = millis();
  while (n < 7 && millis() - inicio < 200) {
    if (serialPzem.available()) resp[n++] = serialPzem.read();
    else yield();
  }
  if (n < 7 || resp[1] != 0x03 || crcModbus(resp, 5) != (resp[5] | (resp[6] << 8))) return -1;
  return (resp[3] << 8) | resp[4];
}

// ---------------------------------------------------------------- JSON
// Acrescenta "nome":valor, ou null se o PZEM não respondeu (NaN).
void campo(String& json, const char* nome, float valor, int casas) {
  json += ",\"";
  json += nome;
  json += "\":";
  json += isnan(valor) ? String("null") : String(valor, casas);
}

String estadoJson(const char* estado) {
  String j = "{\"versao\":1,\"medidor_id\":\"" MEDIDOR_ID "\",\"estado\":\"";
  j += estado;
  j += "\",\"firmware\":\"" VERSAO_FIRMWARE "\",\"espiras\":" + String(ESPIRAS);
  j += ",\"intervalo_ms\":" + String(INTERVALO_MS) + ",\"simulado\":false";
  if (WiFi.isConnected()) j += ",\"ip\":\"" + WiFi.localIP().toString() + "\"";
  return j + "}";
}

// ---------------------------------------------------------------- conexão
void conectarWifi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_SENHA);
  Serial.print("Wi-Fi");
  while (!WiFi.isConnected()) {
    delay(250);
    Serial.print(".");
  }
  Serial.printf(" %s (RSSI %d)\n", WiFi.localIP().toString().c_str(), WiFi.RSSI());
#if MQTT_TLS
  // O certificado do broker só é validado com o relógio certo.
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  Serial.print("NTP");
  unsigned long inicio = millis();
  while (time(nullptr) < 1700000000 && millis() - inicio < 20000) {
    delay(250);
    Serial.print(".");
  }
  Serial.println(time(nullptr) < 1700000000 ? " falhou (TLS vai recusar)" : " ok");
#endif
}

bool conectarMqtt() {
#if MQTT_TLS
  rede.setTrustAnchors(&ancora);
  rede.setX509Time(time(nullptr));
#endif
  const char* usuario = strlen(MQTT_USUARIO) ? MQTT_USUARIO : nullptr;
  const char* senha = strlen(MQTT_USUARIO) ? MQTT_SENHA : nullptr;
  String lwt = estadoJson("offline");
  Serial.printf("MQTT %s:%d... ", MQTT_HOST, MQTT_PORTA);
  if (!mqtt.connect(MEDIDOR_ID, usuario, senha, topicoEstado.c_str(), 1, true, lwt.c_str())) {
    Serial.printf("falhou (estado %d)\n", mqtt.state());
    return false;
  }
  Serial.println("ok");
  mqtt.publish(topicoEstado.c_str(), estadoJson("online").c_str(), true);
  return true;
}

// ---------------------------------------------------------------- leitura
void publicarLeitura() {
  // A biblioteca lê os 10 registradores de entrada de uma vez e guarda por 200 ms:
  // todas as chamadas abaixo usam a mesma resposta do PZEM.
  float tensao = pzem.voltage();
  float corrente = pzem.current() / ESPIRAS;
  float potencia = pzem.power() / ESPIRAS;
  float energiaWh = pzem.energy() * 1000.0f / ESPIRAS;   // a biblioteca devolve kWh
  float frequencia = pzem.frequency();
  float fp = pzem.pf();
  bool alarme = pzem.getPowerAlarm();

  if (millis() - ultimoLimite > 60000 || limiteAlarmeW < 0) {  // configuração muda pouco: lê a cada 1 min
    limiteAlarmeW = lerLimiteAlarme();
    int lido = pzem.readAddress();
    endereco = (lido >= 0x01 && lido <= 0xF7) ? lido : -1;   // 0 = PZEM não respondeu
    ultimoLimite = millis();
  }

  seq++;
  String j = "{\"versao\":1,\"medidor_id\":\"" MEDIDOR_ID "\",\"seq\":" + String(seq);
  j += ",\"uptime_s\":" + String(millis() / 1000);
  if (isnan(tensao)) {
    j += ",\"erro\":\"pzem_sem_resposta\"";
  } else {
    campo(j, "tensao_v", tensao, 1);
    campo(j, "corrente_a", corrente, 4);
    campo(j, "potencia_w", potencia, 2);
    campo(j, "energia_wh", energiaWh, 2);
    campo(j, "frequencia_hz", frequencia, 1);
    campo(j, "fator_potencia", fp, 2);
    j += ",\"alarme\":";
    j += alarme ? "true" : "false";
  }
  if (limiteAlarmeW >= 0) j += ",\"limite_alarme_w\":" + String(limiteAlarmeW);
  if (endereco >= 0) j += ",\"endereco\":" + String(endereco);
  j += ",\"espiras\":" + String(ESPIRAS) + ",\"rssi\":" + String(WiFi.RSSI());
  j += ",\"mem_livre\":" + String(ESP.getFreeHeap()) + ",\"simulado\":false}";

  bool ok = mqtt.publish(topicoLeitura.c_str(), j.c_str());
  Serial.printf("%s %s\n", ok ? "->" : "!!", j.c_str());
  digitalWrite(LED_BUILTIN, LOW);   // pisca o LED azul a cada leitura publicada
  delay(20);
  digitalWrite(LED_BUILTIN, HIGH);
}

void setup() {
  Serial.begin(115200);
  delay(100);
  Serial.println("\nMedidor de energia " MEDIDOR_ID " (firmware " VERSAO_FIRMWARE ")");
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, HIGH);
  mqtt.setServer(MQTT_HOST, MQTT_PORTA);
  mqtt.setBufferSize(512);   // o padrão (256 bytes) é curto para uma leitura completa
  mqtt.setKeepAlive(30);
  conectarWifi();
}

void loop() {
  if (!WiFi.isConnected()) {
    Serial.println("Wi-Fi caiu, reconectando");
    conectarWifi();
  }
  if (!mqtt.connected()) {
    if (millis() - ultimaTentativaMqtt < 5000 && ultimaTentativaMqtt) return;
    ultimaTentativaMqtt = millis();
    if (!conectarMqtt()) return;
  }
  mqtt.loop();
  if (millis() - ultimaLeitura >= INTERVALO_MS) {
    ultimaLeitura = millis();
    publicarLeitura();
  }
}
