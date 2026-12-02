// Copie para config.h (não versionado) e ajuste. Placa na Arduino IDE: "NodeMCU 1.0 (ESP-12E Module)".
#pragma once

#define WIFI_SSID     "minha-rede"          // rede 2,4 GHz (o ESP8266 não conecta em 5 GHz)
#define WIFI_SENHA    "minha-senha"

// Broker da AWS com TLS (valida o servidor com ca.h). Para o Mosquitto do laboratório (docker compose,
// sem TLS), use MQTT_TLS 0, MQTT_HOST com o IP do computador e MQTT_PORTA 1884.
#define MQTT_HOST     "203.0.113.7.sslip.io" // domínio do servidor (precisa bater com o certificado)
#define MQTT_PORTA    8883
#define MQTT_TLS      1
#define MQTT_USUARIO  "tcc"                 // MQTT_USUARIO do deploy/.env do servidor ("" para anônimo)
#define MQTT_SENHA    "troque"
#define PREFIXO       "tcc"

#define MEDIDOR_ID    "pzem-01"
#define INTERVALO_MS  1000                  // uma leitura por segundo

// Voltas do fio de fase dentro do anel (TC). O cluster puxa poucos watts, perto do mínimo que o PZEM
// de 100 A consegue medir; com N voltas o sensor vê N vezes a corrente. O firmware divide corrente,
// potência e energia por ESPIRAS antes de enviar.
#define ESPIRAS       1

// Serial em software para o PZEM (deixa a USB livre para gravar e ver o log).
#define PINO_PZEM_RX  D5   // GPIO14 <- TX do PZEM (com divisor de tensão se o PZEM estiver em 5 V)
#define PINO_PZEM_TX  D6   // GPIO12 -> RX do PZEM
