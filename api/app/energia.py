"""Medidor de energia: leituras do PZEM-004T v3.0 (lido pelo esp32-03 e enviado por MQTT) e energia por execução.

O PZEM fica na entrada da fonte do cluster, então mede os três ESP32, os displays e as perdas da
fonte juntos. A energia de uma execução é a integral da potência (W) entre iniciado_em e
concluido_em, pela regra do trapézio sobre as leituras. O contador de energia do próprio PZEM tem
resolução de 1 Wh, grossa demais para execuções curtas, e só aparece como referência.

Contrato MQTT (prefixo padrão "tcc"):
  {prefixo}/energia/{medidor_id}/leitura   esp32-03 → API, a cada ~1 s, QoS 0
  {prefixo}/energia/{medidor_id}/estado    esp32-03 → API, retido; "offline" quando o nó cai

Sem o medidor físico, o Estimador (alimentado pelo orquestrador) grava amostras simuladas do medidor
"estimado" na mesma tabela: potência = base + adicional por nó ocupado. Tudo o que vem depois
(energia por execução, painel ao vivo, custo) funciona igual para leituras reais e estimadas.
"""
import math
from datetime import datetime, timedelta, timezone

from . import config, db

CAMPOS = ("tensao_v", "corrente_a", "potencia_w", "energia_wh", "frequencia_hz", "fator_potencia")


def _num(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return None if math.isnan(v) or math.isinf(v) else float(v)


def _int(v) -> int | None:
    n = _num(v)
    return None if n is None else int(n)


# ---------------------------------------------------------------- recepção (thread do orquestrador)
def registrar_leitura(medidor_id: str, msg: dict, recebido_em: datetime) -> None:
    """Grava uma leitura. Sem potência (PZEM não respondeu), só marca o medidor como sem_leitura."""
    valores = {c: _num(msg.get(c)) for c in CAMPOS}
    simulado = bool(msg.get("simulado", False))
    estado = "online" if valores["potencia_w"] is not None else "sem_leitura"
    with db.conexao() as conn:
        if estado == "online":
            conn.execute(
                """INSERT INTO medicoes_energia (medidor_id, recebido_em, seq, tensao_v, corrente_a, potencia_w,
                       energia_wh, frequencia_hz, fator_potencia, alarme, limite_alarme_w, espiras, rssi, simulado)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (medidor_id, recebido_em, _int(msg.get("seq")), *valores.values(),
                 msg.get("alarme") if isinstance(msg.get("alarme"), bool) else None,
                 _int(msg.get("limite_alarme_w")), _int(msg.get("espiras")) or 1, _int(msg.get("rssi")), simulado))
        _atualizar_medidor(conn, medidor_id, estado, simulado, msg, recebido_em)


def registrar_estado(medidor_id: str, msg: dict, recebido_em: datetime) -> None:
    estado = str(msg.get("estado", "desconhecido"))
    with db.conexao() as conn:
        anterior = conn.execute("SELECT estado FROM medidores WHERE medidor_id=%s", (medidor_id,)).fetchone()
        _atualizar_medidor(conn, medidor_id, estado, bool(msg.get("simulado", False)), msg, recebido_em)
        if not anterior or anterior["estado"] != estado:
            db.evento(conn, "estado_medidor", medidor_id=medidor_id, estado=estado,
                      anterior=anterior["estado"] if anterior else None)


def _atualizar_medidor(conn, medidor_id, estado, simulado, msg, recebido_em) -> None:
    conn.execute(
        """INSERT INTO medidores (medidor_id, estado, simulado, detalhe, ultimo_contato) VALUES (%s,%s,%s,%s,%s)
           ON CONFLICT (medidor_id) DO UPDATE SET estado=EXCLUDED.estado, simulado=EXCLUDED.simulado,
               detalhe=EXCLUDED.detalhe, ultimo_contato=EXCLUDED.ultimo_contato""",
        (medidor_id, estado, simulado, db.Jsonb(msg), recebido_em))


# ---------------------------------------------------------------- energia estimada (sem medidor)
def custo(wh: float | None) -> float | None:
    """R$ = Wh ÷ 1000 × tarifa (R$/kWh)."""
    return None if wh is None else wh / 1000 * config.TARIFA_KWH


class Estimador:
    """Potência estimada do cluster a partir de quando cada nó está ocupado.

    `atualizar(ocupados, agora)` é chamado pelo orquestrador depois de cada mensagem e de cada tick, com
    os nós que têm lote em andamento (do envio até o último resultado). Entre duas chamadas, cada nó
    ocupado acumula segundos de ocupação. Em `gravar`, a potência do intervalo é a média ponderada:
        P = base + por_no × (segundos ocupados somados de todos os nós) ÷ duração do intervalo
    e a energia acumulada cresce P × segundos ÷ 3600.
    """

    def __init__(self, medidor_id: str | None = None, base_w: float | None = None, por_no_w: float | None = None):
        self.medidor_id = medidor_id or config.ENERGIA_MEDIDOR_ESTIMADO
        self.base_w = config.ENERGIA_BASE_W if base_w is None else base_w
        self.por_no_w = config.ENERGIA_POR_NO_W if por_no_w is None else por_no_w
        self.ocupados: set[str] = set()
        self.marca: datetime | None = None          # última chamada de atualizar
        self.inicio_intervalo: datetime | None = None
        self.segundos: dict[str, float] = {}        # no_id -> segundos ocupado no intervalo atual
        self.energia_wh: float | None = None        # contador acumulado (continua do banco após reinício)
        self.seq = 0

    def atualizar(self, ocupados: set[str], agora: datetime) -> None:
        if self.marca is not None:
            dt = (agora - self.marca).total_seconds()
            if dt > 0:
                for no in self.ocupados:
                    self.segundos[no] = self.segundos.get(no, 0.0) + dt
        if self.inicio_intervalo is None:
            self.inicio_intervalo = agora
        self.marca = agora
        self.ocupados = set(ocupados)

    def potencia(self, segundos_ocupados: float, duracao_s: float) -> float:
        return self.base_w + self.por_no_w * (segundos_ocupados / duracao_s if duracao_s > 0 else 0.0)

    def gravar_se_vencido(self, agora: datetime) -> bool:
        if self.inicio_intervalo is None:
            self.atualizar(self.ocupados, agora)
            return False
        if (agora - self.inicio_intervalo).total_seconds() < config.ENERGIA_AMOSTRA_S:
            return False
        self.gravar(agora)
        return True

    def gravar(self, agora: datetime) -> None:
        self.atualizar(self.ocupados, agora)            # fecha o intervalo em `agora`
        duracao = (agora - self.inicio_intervalo).total_seconds()
        ocupado_s = sum(self.segundos.values())
        nos = sorted(n for n, s in self.segundos.items() if s > 0)
        p = self.potencia(ocupado_s, duracao)
        with db.conexao() as conn:
            if self.energia_wh is None:
                r = conn.execute("""SELECT energia_wh, seq FROM medicoes_energia WHERE medidor_id=%s
                                    ORDER BY recebido_em DESC LIMIT 1""", (self.medidor_id,)).fetchone()
                self.energia_wh = float(r["energia_wh"] or 0) if r else 0.0
                self.seq = (r["seq"] or 0) if r else 0
            # Um intervalo longo (API parada, banco travado) não vira consumo inventado.
            if duracao <= config.ENERGIA_LACUNA_MAX_S:
                self.energia_wh += p * duracao / 3600
            self.seq += 1
            conn.execute(
                """INSERT INTO medicoes_energia (medidor_id, recebido_em, seq, potencia_w, energia_wh, espiras,
                       simulado, nos_ocupados, segundos_ocupados)
                   VALUES (%s,%s,%s,%s,%s,1,true,%s,%s)""",
                (self.medidor_id, agora, self.seq, round(p, 3), round(self.energia_wh, 6), nos, round(ocupado_s, 3)))
            _atualizar_medidor(conn, self.medidor_id, "online", True, {
                "estimado": True, "base_w": self.base_w, "por_no_w": self.por_no_w,
                "tarifa_kwh": config.TARIFA_KWH, "intervalo_s": config.ENERGIA_AMOSTRA_S,
                "nos_ocupados": sorted(self.ocupados)}, agora)
        self.inicio_intervalo = agora
        self.segundos = {}


# ---------------------------------------------------------------- cálculo
def integrar(amostras: list[tuple[datetime, float]], inicio: datetime, fim: datetime,
             lacuna_max_s: float) -> tuple[float, float]:
    """Energia (Wh) e segundos cobertos entre `inicio` e `fim`.

    Trapézio entre leituras consecutivas, recortado na janela por interpolação linear. Um intervalo
    maior que `lacuna_max_s` (medidor fora do ar, leituras perdidas) não entra: em vez de inventar o
    consumo, ele reduz a cobertura informada.
    """
    joules = coberto = 0.0
    for (t0, p0), (t1, p1) in zip(amostras, amostras[1:]):
        dt = (t1 - t0).total_seconds()
        if dt <= 0 or dt > lacuna_max_s:
            continue
        a, b = max(t0, inicio), min(t1, fim)
        if b <= a:
            continue
        pa = p0 + (p1 - p0) * (a - t0).total_seconds() / dt
        pb = p0 + (p1 - p0) * (b - t0).total_seconds() / dt
        segundos = (b - a).total_seconds()
        joules += (pa + pb) / 2 * segundos
        coberto += segundos
    return joules / 3600, coberto


def _f(v) -> float | None:
    return None if v is None else float(v)


def _r(v: float | None, casas: int) -> float | None:
    return None if v is None else round(v, casas)


def energia_execucao(exec_id: str) -> dict | None:
    """Energia consumida pelo cluster durante uma execução, por medidor."""
    lacuna = timedelta(seconds=config.ENERGIA_LACUNA_MAX_S)
    repouso = timedelta(seconds=config.ENERGIA_REPOUSO_S)
    with db.conexao() as conn:
        ex = conn.execute(
            """SELECT e.id, e.status, e.iniciado_em, e.concluido_em, now() AS agora,
                      (SELECT count(*) FROM registros_silver s WHERE s.execucao_id = e.id) AS registros
               FROM execucoes e WHERE e.id = %s""", (exec_id,)).fetchone()
        if not ex:
            return None
        base = {"execucao_id": ex["id"], "status": ex["status"], "registros": ex["registros"],
                "inicio": ex["iniciado_em"], "fim": ex["concluido_em"], "medidores": []}
        if not ex["iniciado_em"]:
            return {**base, "duracao_s": 0, "sobreposta": False, "repouso_sobreposto": False}
        inicio = ex["iniciado_em"]
        fim = ex["concluido_em"] or (ex["agora"] if ex["status"] == "em_andamento" else None)
        if fim is None:  # falhou sem concluido_em: usa o último resultado gravado
            fim = conn.execute("SELECT max(recebido_em) AS t FROM registros_silver WHERE execucao_id=%s",
                               (exec_id,)).fetchone()["t"] or inicio
        # O medidor vê o cluster inteiro: outra execução no mesmo intervalo divide a mesma energia.
        sobrepostas = conn.execute(
            """SELECT id, iniciado_em, fim FROM (
                   SELECT id, iniciado_em,
                          coalesce(concluido_em, CASE WHEN status = 'em_andamento' THEN now() END,
                                   (SELECT max(s.recebido_em) FROM registros_silver s WHERE s.execucao_id = e.id),
                                   iniciado_em) AS fim
                   FROM execucoes e WHERE id <> %s AND iniciado_em IS NOT NULL AND iniciado_em < %s) x
               WHERE fim > %s""",
            (exec_id, fim, inicio - repouso)).fetchall()
        medidores = [r["medidor_id"] for r in conn.execute(
            "SELECT DISTINCT medidor_id FROM medicoes_energia WHERE recebido_em BETWEEN %s AND %s ORDER BY 1",
            (inicio - repouso - lacuna, fim + lacuna))]
        series = {m: conn.execute(
            """SELECT recebido_em, potencia_w, tensao_v, corrente_a, frequencia_hz, fator_potencia, energia_wh,
                      espiras, simulado, nos_ocupados,
                      CASE WHEN nos_ocupados IS NULL THEN NULL ELSE cardinality(nos_ocupados) END AS ocupados_qtd
               FROM medicoes_energia WHERE medidor_id = %s AND recebido_em BETWEEN %s AND %s
               ORDER BY recebido_em""", (m, inicio - repouso - lacuna, fim + lacuna)).fetchall()
            for m in medidores}

    duracao = (fim - inicio).total_seconds()
    sobreposta = any(o["fim"] > inicio for o in sobrepostas)
    repouso_sobreposto = any(o["iniciado_em"] < inicio for o in sobrepostas)
    for medidor_id, linhas in series.items():
        amostras = [(l["recebido_em"], float(l["potencia_w"])) for l in linhas]
        wh, coberto = integrar(amostras, inicio, fim, config.ENERGIA_LACUNA_MAX_S)
        dentro = [l for l in linhas if inicio <= l["recebido_em"] <= fim]
        if not dentro and not coberto:
            continue
        pot = [float(l["potencia_w"]) for l in dentro]
        media = lambda campo: _media([_f(l[campo]) for l in dentro])  # noqa: E731
        contador = [float(l["energia_wh"]) for l in dentro if l["energia_wh"] is not None]

        wh_rep, coberto_rep = integrar(amostras, inicio - repouso, inicio, config.ENERGIA_LACUNA_MAX_S)
        potencia_repouso = None
        if coberto_rep >= repouso.total_seconds() / 2 and not repouso_sobreposto:
            potencia_repouso = wh_rep * 3600 / coberto_rep
        potencia_media = wh * 3600 / coberto if coberto else None
        regs = ex["registros"]
        base["medidores"].append({
            "medidor_id": medidor_id,
            "simulado": any(l["simulado"] for l in linhas),
            "espiras": linhas[-1]["espiras"],
            "amostras": len(dentro),
            "cobertura": _r(min(coberto / duracao, 1.0), 4) if duracao > 0 else None,
            "energia_wh": _r(wh, 8),
            "estimado": any(l["nos_ocupados"] is not None for l in linhas),
            "custo_rs": _r(custo(wh), 8),
            "custo_por_mil_registros_rs": _r(custo(wh) / regs * 1000, 8) if regs and coberto else None,
            "nos_ocupados_medio": _r(media("ocupados_qtd"), 3),
            "wh_por_mil_registros": _r(wh / regs * 1000, 6) if regs and coberto else None,
            "joules_por_registro": _r(wh * 3600 / regs, 4) if regs and coberto else None,
            "potencia_media_w": _r(potencia_media, 3),
            "potencia_min_w": min(pot) if pot else None,
            "potencia_max_w": max(pot) if pot else None,
            "tensao_media_v": _r(media("tensao_v"), 1),
            "corrente_media_a": _r(media("corrente_a"), 4),
            "frequencia_media_hz": _r(media("frequencia_hz"), 2),
            "fator_potencia_medio": _r(media("fator_potencia"), 3),
            "energia_contador_wh": _r(contador[-1] - contador[0], 2) if len(contador) > 1 else None,
            "potencia_repouso_w": _r(potencia_repouso, 3),
            "energia_acima_repouso_wh": _r(wh - potencia_repouso * coberto / 3600, 8)
                                        if potencia_repouso is not None else None,
        })
    return {**base, "fim": fim, "duracao_s": round(duracao, 3), "sobreposta": sobreposta,
            "repouso_sobreposto": repouso_sobreposto}


def _media(valores: list[float | None]) -> float | None:
    v = [x for x in valores if x is not None]
    return sum(v) / len(v) if v else None


# ---------------------------------------------------------------- ao vivo
def ao_vivo(minutos: int = 10, passo_s: int = 5) -> dict:
    """Estado de cada medidor, a última leitura completa e a potência média em janelas de `passo_s`."""
    with db.conexao() as conn:
        medidores = conn.execute(
            """SELECT medidor_id, estado, simulado, detalhe, ultimo_contato,
                      extract(epoch FROM now() - ultimo_contato) AS segundos_sem_contato
               FROM medidores ORDER BY medidor_id""").fetchall()
        for m in medidores:
            m["ultima"] = conn.execute(
                """SELECT recebido_em, seq, tensao_v, corrente_a, potencia_w, energia_wh, frequencia_hz,
                          fator_potencia, alarme, limite_alarme_w, espiras, rssi, nos_ocupados
                   FROM medicoes_energia WHERE medidor_id = %s ORDER BY recebido_em DESC LIMIT 1""",
                (m["medidor_id"],)).fetchone()
            janela = conn.execute(
                """SELECT recebido_em, potencia_w FROM medicoes_energia
                   WHERE medidor_id = %s AND recebido_em > now() - make_interval(mins => %s)
                   ORDER BY recebido_em""", (m["medidor_id"], minutos)).fetchall()
            amostras = [(l["recebido_em"], float(l["potencia_w"])) for l in janela]
            wh = integrar(amostras, amostras[0][0], amostras[-1][0], config.ENERGIA_LACUNA_MAX_S)[0] if amostras else 0.0
            acumulado = _f(m["ultima"]["energia_wh"]) if m["ultima"] else None
            m["energia_janela_wh"] = _r(wh, 8)
            m["custo_janela_rs"] = _r(custo(wh), 8)
            m["custo_acumulado_rs"] = _r(custo(acumulado), 6)
            m["serie"] = conn.execute(
                """SELECT to_timestamp(floor(extract(epoch FROM recebido_em) / %s) * %s) AS t,
                          round(avg(potencia_w), 2) AS potencia_w,
                          round(avg(cardinality(nos_ocupados)), 2) AS nos_ocupados
                   FROM medicoes_energia
                   WHERE medidor_id = %s AND recebido_em > now() - make_interval(mins => %s)
                   GROUP BY 1 ORDER BY 1""", (passo_s, passo_s, m["medidor_id"], minutos)).fetchall()
            m["online"] = (m["estado"] == "online"
                           and m["segundos_sem_contato"] <= config.ENERGIA_OFFLINE_S)
            del m["ultimo_contato"]
    return {"agora": datetime.now(timezone.utc), "janela_min": minutos, "passo_s": passo_s,
            "tarifa_kwh": config.TARIFA_KWH, "medidores": medidores}
