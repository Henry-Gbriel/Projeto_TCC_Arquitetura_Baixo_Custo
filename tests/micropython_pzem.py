# Roda no MicroPython (port Unix) e no CPython: protocolo do PZEM sem hardware.
import sys
sys.path.insert(0, "firmware")
import pzem

falhas = 0


def confere(nome, obtido, esperado):
    global falhas
    if obtido != esperado:
        falhas += 1
        print("FALHA", nome, obtido, "!=", esperado)


def resposta(regs, endereco=0xF8):
    q = bytearray([endereco, 0x04, 20])
    for r in regs:
        q.append(r >> 8)
        q.append(r & 0xFF)
    c = pzem.crc16(q)
    q.append(c & 0xFF)
    q.append(c >> 8)
    return bytes(q)


# Pedido padrão documentado pela Peacefair para ler os 10 registradores.
confere("quadro leitura", pzem.quadro(0x04, 0x0000, 10), bytes([0xF8, 0x04, 0x00, 0x00, 0x00, 0x0A, 0x64, 0x64]))

# 127,3 V; 0,032 A; 3,1 W; 41 Wh; 60,0 Hz; FP 0,58; sem alarme
regs = [1273, 32, 0, 31, 0, 41, 0, 600, 58, 0]
m = pzem.decodificar(resposta(regs))
confere("tensao", m["tensao_v"], 127.3)
confere("corrente", m["corrente_a"], 0.032)
confere("potencia", m["potencia_w"], 3.1)
confere("energia", m["energia_wh"], 41)
confere("frequencia", m["frequencia_hz"], 60.0)
confere("fp", m["fator_potencia"], 0.58)
confere("alarme", m["alarme"], False)

# 32 bits com palavra alta (energia 70000 Wh) e 10 espiras
m = pzem.decodificar(resposta([1270, 320, 0, 310, 0, 70000 & 0xFFFF, 70000 >> 16, 600, 58, 0xFFFF]), espiras=10)
confere("energia 32 bits / espiras", m["energia_wh"], 7000)
confere("corrente / espiras", m["corrente_a"], 0.032)
confere("potencia / espiras", m["potencia_w"], 3.1)
confere("alarme ligado", m["alarme"], True)

# Respostas inválidas viram None (CRC errado, curta, vazia)
ruim = bytearray(resposta(regs))
ruim[5] ^= 0x01
confere("crc errado", pzem.decodificar(bytes(ruim)), None)
confere("curta", pzem.decodificar(resposta(regs)[:10]), None)
confere("vazia", pzem.decodificar(None), None)

print("falhas:", falhas)
