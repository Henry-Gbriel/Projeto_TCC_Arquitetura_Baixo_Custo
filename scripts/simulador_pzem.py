"""Simulador do medidor de energia (PZEM-004T no esp32-03) para TESTES sem hardware.

Fala o mesmo contrato MQTT de firmware/pzem.py + main.py e marca tudo com "simulado": true. A potência
imita o cluster: repouso de ~3 W, que sobe enquanto chegam resultados dos nós em {prefixo}/resultados.

    python scripts/simulador_pzem.py                     # sim-pzem, 1 leitura/s
    python scripts/simulador_pzem.py --intervalo 0.5 --repouso 2.8 --por-registro 0.05
"""
import argparse
import json
import random
import sys
import threading
import time
from collections import deque
from pathlib import Path

import paho.mqtt.client as mqtt

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "api"))
from app import config  # noqa: E402  (lê .env)


class PzemSimulado:
    def __init__(self, medidor_id, host, porta, prefixo="tcc", intervalo_s=1.0, repouso_w=3.0,
                 por_registro_w=0.08, maximo_w=6.0, usuario=None, senha=None):
        self.medidor_id = medidor_id
        self.intervalo_s = intervalo_s
        self.repouso_w = repouso_w
        self.por_registro_w = por_registro_w
        self.maximo_w = maximo_w
        self.prefixo = prefixo
        self.topico_leitura = f"{prefixo}/energia/{medidor_id}/leitura"
        self.topico_estado = f"{prefixo}/energia/{medidor_id}/estado"
        self.resultados = deque()           # instantes dos últimos resultados vistos
        self.energia_wh = 0.0
        self.seq = 0
        self.encerrado = threading.Event()
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"pzem-{medidor_id}", clean_session=True)
        if usuario:
            self.c.username_pw_set(usuario, senha)
        self.c.will_set(self.topico_estado, self._estado("offline"), qos=1, retain=True)
        self.c.on_connect = self._on_connect
        self.c.on_message = lambda c, u, m: self.resultados.append(time.monotonic())
        self.host, self.porta = host, porta

    def _estado(self, estado):
        return json.dumps({"versao": 1, "medidor_id": self.medidor_id, "estado": estado, "simulado": True,
                           "espiras": 1, "intervalo_ms": int(self.intervalo_s * 1000)})

    def _on_connect(self, c, u, f, rc, p):
        c.subscribe(f"{self.prefixo}/resultados", qos=0)
        c.publish(self.topico_estado, self._estado("online"), qos=1, retain=True)

    def potencia(self) -> float:
        agora = time.monotonic()
        while self.resultados and agora - self.resultados[0] > 2:
            self.resultados.popleft()
        taxa = len(self.resultados) / 2  # resultados por segundo
        return min(self.repouso_w + self.por_registro_w * taxa, self.maximo_w) + random.uniform(-0.05, 0.05)

    def leitura(self) -> dict:
        self.seq += 1
        tensao = round(random.uniform(126.0, 128.5), 1)
        fp = round(random.uniform(0.55, 0.62), 2)
        potencia = round(self.potencia(), 1)
        self.energia_wh += potencia * self.intervalo_s / 3600
        return {"versao": 1, "medidor_id": self.medidor_id, "seq": self.seq, "uptime_s": int(self.seq * self.intervalo_s),
                "tensao_v": tensao, "corrente_a": round(potencia / (tensao * fp), 4), "potencia_w": potencia,
                "energia_wh": float(int(self.energia_wh)), "frequencia_hz": 60.0, "fator_potencia": fp,
                "alarme": False, "limite_alarme_w": 23000, "endereco": 248, "espiras": 1, "rssi": -55,
                "simulado": True}

    def rodar(self, bloquear=True):
        self.c.connect(self.host, self.porta, keepalive=10)
        self.c.loop_start()

        def publicar():
            while not self.encerrado.wait(self.intervalo_s):
                self.c.publish(self.topico_leitura, json.dumps(self.leitura()), qos=0)

        t = threading.Thread(target=publicar, daemon=True)
        t.start()
        if bloquear:
            try:
                t.join()
            except KeyboardInterrupt:
                self.parar()

    def parar(self):
        self.encerrado.set()
        self.c.publish(self.topico_estado, self._estado("offline"), qos=1, retain=True).wait_for_publish(2)
        self.c.loop_stop()
        self.c.disconnect()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", default="sim-pzem")
    ap.add_argument("--host", default=config.MQTT_HOST)
    ap.add_argument("--porta", type=int, default=config.MQTT_PORTA)
    ap.add_argument("--prefixo", default=config.MQTT_PREFIXO)
    ap.add_argument("--intervalo", type=float, default=1.0, help="segundos entre leituras")
    ap.add_argument("--repouso", type=float, default=3.0, help="potência sem processamento (W)")
    ap.add_argument("--por-registro", type=float, default=0.08, help="W a mais por registro/s processado")
    a = ap.parse_args()
    print(f"Simulando {a.id} em {a.host}:{a.porta} ({a.prefixo}/energia/{a.id}/leitura). Ctrl+C para parar.")
    PzemSimulado(a.id, a.host, a.porta, a.prefixo, a.intervalo, a.repouso, a.por_registro,
                 usuario=config.MQTT_USUARIO, senha=config.MQTT_SENHA).rodar()


if __name__ == "__main__":
    main()
