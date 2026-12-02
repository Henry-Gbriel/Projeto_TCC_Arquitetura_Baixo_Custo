# Medidor de energia do cluster (NodeMCU V3 + PZEM-004T v3.0)

O PZEM-004T v3.0 (100 A, com o transformador de corrente externo, o anel preto) fica **na entrada da fonte**
que alimenta os três ESP32. Ele mede tensão, corrente, potência, energia acumulada, frequência e fator de
potência. O NodeMCU V3 (ESP8266) lê o PZEM por Modbus-RTU a cada segundo e publica no Mosquitto. A API
cruza as leituras com o início e o fim de cada execução e calcula Wh por execução e Wh por mil registros.

A medição inclui os três ESP32, os displays, as perdas da fonte e, se ligado na mesma fonte, o próprio NodeMCU.

## Ligação

> ⚠️ **127/220 V.** O lado de tensão do PZEM (bornes L e N) fica ligado na tomada. Monte com o cabo
> **desligado**, isole os bornes (caixa plástica, sem partes expostas) e só depois ligue na tomada.

**Lado de tensão (PZEM):**
- Bornes **L e N** do PZEM: na mesma tomada que alimenta a fonte do cluster (é de onde ele mede a tensão).
- **Anel (TC)** em volta **só do fio de fase** que vai para a fonte (nunca fase e neutro juntos, senão as
  correntes se anulam). O cabo do anel encaixa no conector de 2 pinos do PZEM.
- **Espiras:** o cluster puxa só alguns watts (≈ 0,03 A em 127 V), perto do mínimo do PZEM de 100 A
  (cerca de 0,02 A). Passe o fio de fase **várias vezes** pelo anel (por exemplo, 10 voltas) e coloque o
  mesmo número em `ESPIRAS` no `config.h`. O firmware divide corrente, potência e energia por esse valor.
  Tensão, frequência e fator de potência não mudam.

**Lado de baixa tensão (PZEM ↔ NodeMCU V3):**

| PZEM (TTL) | NodeMCU V3 | Observação |
| --- | --- | --- |
| 5V  | VU  | 5 V vindos do USB (no V3 "LoLin", o pino VU) |
| GND | G   | |
| TX  | D5 (GPIO14) | **Divisor de tensão**: TX → 1 kΩ → D5, e D5 → 2 kΩ → GND (5 V → 3,3 V) |
| RX  | D6 (GPIO12) | Direto |

A serial do PZEM é em software (`SoftwareSerial`, 9600 baud). Assim a USB continua livre para gravar o
firmware e ver o log no Monitor Serial (115200 baud).

## Gravar

1. **Arduino IDE → Preferências → URLs adicionais:**
   `https://arduino.esp8266.com/stable/package_esp8266com_index.json`. Depois, em **Gerenciador de Placas**,
   instale **esp8266**.
2. **Gerenciador de Bibliotecas:** instale **PZEM004Tv30** (Jakub Mandula) e **PubSubClient** (Nick O'Leary).
3. Copie `config_exemplo.h` para `config.h` (não versionado) e preencha:
   - Wi-Fi.
   - Broker: o mesmo `MQTT_USUARIO`/`MQTT_SENHA` do `deploy/.env`.
   - `MEDIDOR_ID` e `ESPIRAS`.

   Para usar o Mosquitto local do laboratório, defina `MQTT_TLS 0`, `MQTT_HOST` com o IP do computador e
   `MQTT_PORTA 1884`.
4. Abra `firmware_energia.ino`. Placa: **NodeMCU 1.0 (ESP-12E Module)**; porta: a do micro-USB. Clique em
   **Carregar**.
5. No Monitor Serial (115200) aparece uma linha `-> {...}` por leitura publicada. O LED azul pisca a cada envio.

`ca.h` é a CA do broker da AWS (a mesma de `firmware/quadra-ca.der`), já em PEM. Se a CA mudar, regenere com
`openssl x509 -inform der -in firmware/quadra-ca.der -outform pem` e cole entre os marcadores do arquivo.

## O que é enviado

`tcc/energia/pzem-01/leitura` (QoS 0, a cada `INTERVALO_MS`):

```json
{"versao":1,"medidor_id":"pzem-01","seq":812,"uptime_s":815,"tensao_v":127.3,"corrente_a":0.0318,
 "potencia_w":3.12,"energia_wh":41.00,"frequencia_hz":60.0,"fator_potencia":0.58,"alarme":false,
 "limite_alarme_w":23000,"endereco":248,"espiras":10,"rssi":-61,"mem_livre":38120,"simulado":false}
```

Se o PZEM não responder (sem tensão nos bornes L/N, fio solto), vai `"erro":"pzem_sem_resposta"` sem as
medições, e o painel mostra o medidor como **sem leitura**.

`tcc/energia/pzem-01/estado` (retido): `online` ao conectar e `offline` pelo LWT, se o NodeMCU cair.

O horário de cada leitura é o de **chegada na API**, o mesmo relógio que marca o início e o fim das execuções.
O NodeMCU só sincroniza o relógio por NTP para validar o certificado TLS.

## Sem hardware

`python scripts/simulador_pzem.py` publica leituras falsas no mesmo formato, marcadas `simulado: true`. A
potência sobe enquanto os nós devolvem resultados.
