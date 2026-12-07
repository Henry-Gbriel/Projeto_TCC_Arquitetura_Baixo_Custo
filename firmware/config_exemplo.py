# Copie para config.py (não versionado) e ajuste para cada ESP32.
WIFI_SSID = "minha-rede"      # rede 2,4 GHz (ex.: roteador do celular)
WIFI_SENHA = "minha-senha"

# Broker MQTT na AWS, com TLS (o main.py valida o servidor com /quadra-ca.der).
MQTT_HOST = "203.0.113.7.sslip.io"   # domínio do servidor (precisa bater com o certificado)
MQTT_PORTA = 8883
MQTT_USUARIO = "tcc"         # MQTT_USUARIO do deploy/.env do servidor
MQTT_SENHA = "troque"        # MQTT_SENHA do deploy/.env do servidor
PREFIXO = "tcc"

NO_ID = "esp32-01"           # esp32-01, esp32-02 ou esp32-03

# OLED SSD1306 0,96" I2C (pinos padrão do ESP32 DevKit)
I2C_SDA = 21
I2C_SCL = 22
OLED_ENDERECO = 0x3C
OLED_LARGURA = 128
OLED_ALTURA = 64

BATIMENTO_S = 10             # intervalo de publicação do estado

# Medidor de energia PZEM-004T v3.0 (só no nó que tem o PZEM ligado; nos outros deixe False).
# Ligação pelo conversor de nível HW-209: TX do PZEM -> B1/A1 -> GPIO16; GPIO17 -> A2/B2 -> RX do PZEM;
# VA e OE no 3V3, VB no 5 V, GND comum. Não use RX0/TX0 (GPIO3/1): são a serial do USB/REPL.
PZEM_ATIVO = False
PZEM_UART = 2
PZEM_RX = 17                # recebe a resposta do PZEM (PZEM TX -> HW-209 -> GPIO17)
PZEM_TX = 16                # envia o pedido (GPIO16 -> HW-209 -> PZEM RX)
PZEM_INTERVALO_MS = 1000     # uma leitura por segundo, só entre registros
MEDIDOR_ID = "pzem-01"
ESPIRAS = 1                  # voltas do fio de fase no anel (corrente/potência/energia são divididas por isso)
