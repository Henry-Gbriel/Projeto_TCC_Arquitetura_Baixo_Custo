# Medidor de energia PZEM-004T v3.0 (100 A) lido por Modbus-RTU numa UART do ESP32.
#
# Ligação (via conversor de nível HW-209, porque o TX do PZEM sai em 5 V):
#   PZEM TX -> B | A -> GPIO17 (RX da UART2)     VA -> 3V3, VB -> 5 V, GND comum
#   PZEM RX <- B | A <- GPIO16 (TX da UART2)     (OE -> 3V3, se a placa tiver o pino)
#
# Uma leitura pede os 10 registradores de entrada (função 0x04) e leva ~40 ms a 9600 baud.
# O main.py só chama ler() com a fila de tarefas vazia, entre um registro e outro.
import time

ENDERECO = 0xF8          # endereço "geral" do PZEM: responde qualquer que seja o endereço gravado
TAMANHO_RESPOSTA = 25    # endereço, função, nº de bytes (20), 10 registradores, CRC
TIMEOUT_MS = 200


def crc16(dados):
    crc = 0xFFFF
    for b in dados:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def quadro(funcao, registro, quantidade, endereco=ENDERECO):
    """Pedido Modbus-RTU com CRC (byte baixo primeiro)."""
    q = bytearray([endereco, funcao, registro >> 8, registro & 0xFF, quantidade >> 8, quantidade & 0xFF])
    c = crc16(q)
    q.append(c & 0xFF)
    q.append(c >> 8)
    return bytes(q)


def resposta_valida(r, funcao, n_bytes):
    if r is None or len(r) < 5 + n_bytes or r[1] != funcao or r[2] != n_bytes:
        return False
    fim = 3 + n_bytes
    return crc16(r[:fim]) == (r[fim] | (r[fim + 1] << 8))


def decodificar(r, espiras=1):
    """Resposta dos registradores 0x0000-0x0009 -> medições. None se a resposta for inválida.

    Valores de 32 bits vêm com a palavra baixa primeiro. Corrente, potência e energia são
    divididas pelo número de voltas do fio de fase no anel (espiras).
    """
    if not resposta_valida(r, 0x04, 20):
        return None
    reg = [(r[3 + 2 * i] << 8) | r[4 + 2 * i] for i in range(10)]
    return {
        "tensao_v": round(reg[0] / 10, 1),
        "corrente_a": round((reg[1] | (reg[2] << 16)) / 1000 / espiras, 4),
        "potencia_w": round((reg[3] | (reg[4] << 16)) / 10 / espiras, 2),
        "energia_wh": round((reg[5] | (reg[6] << 16)) / espiras, 2),
        "frequencia_hz": round(reg[7] / 10, 1),
        "fator_potencia": round(reg[8] / 100, 2),
        "alarme": reg[9] == 0xFFFF,
    }


class Pzem:
    def __init__(self, uart_id=2, rx=17, tx=16, espiras=1):
        from machine import UART
        self.uart = UART(uart_id, baudrate=9600, bits=8, parity=None, stop=1, rx=rx, tx=tx)
        self.espiras = espiras

    def _transacao(self, pedido, tamanho):
        while self.uart.any():          # descarta lixo de uma resposta anterior atrasada
            self.uart.read()
        self.uart.write(pedido)
        buf = b""
        inicio = time.ticks_ms()
        while len(buf) < tamanho and time.ticks_diff(time.ticks_ms(), inicio) < TIMEOUT_MS:
            if self.uart.any():
                buf += self.uart.read(tamanho - len(buf))
            else:
                time.sleep_ms(2)
        return buf if len(buf) == tamanho else None

    def ler(self):
        """Medições ou None se o PZEM não respondeu (sem tensão em L/N, fio solto, nível lógico)."""
        return decodificar(self._transacao(quadro(0x04, 0x0000, 10), TAMANHO_RESPOSTA), self.espiras)

    def limite_alarme(self):
        """Registrador de retenção 0x0001: limite de potência do alarme (W). None se não responder."""
        r = self._transacao(quadro(0x03, 0x0001, 1), 7)
        return ((r[3] << 8) | r[4]) if resposta_valida(r, 0x03, 2) else None
