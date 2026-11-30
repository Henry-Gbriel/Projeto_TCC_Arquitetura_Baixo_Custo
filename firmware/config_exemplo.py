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
