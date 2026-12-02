"""Integração da potência (trapézio) usada para a energia por execução. Não precisa de banco."""
from datetime import datetime, timedelta, timezone

import pytest

from app import config
from app.energia import integrar

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def serie(potencias, passo_s=1.0, inicio=T0):
    return [(inicio + timedelta(seconds=i * passo_s), p) for i, p in enumerate(potencias)]


def s(segundos):
    return T0 + timedelta(seconds=segundos)


def test_potencia_constante():
    wh, coberto = integrar(serie([10.0] * 361), s(0), s(360), lacuna_max_s=10)
    assert wh == pytest.approx(1.0)          # 10 W × 360 s = 3600 J = 1 Wh
    assert coberto == pytest.approx(360)


def test_rampa_linear():
    wh, _ = integrar(serie([0.0, 3600.0]), s(0), s(1), lacuna_max_s=10)
    assert wh == pytest.approx(0.5)          # média 1800 W por 1 s = 0,5 Wh


def test_recorta_na_janela_com_interpolacao():
    # leituras a cada 10 s, rampa de 0 a 100 W; janela de 5 s a 15 s → potência de 50 a 150 W
    wh, coberto = integrar(serie([0.0, 100.0, 200.0], passo_s=10), s(5), s(15), lacuna_max_s=10)
    assert coberto == pytest.approx(10)
    assert wh == pytest.approx(100 * 10 / 3600)


def test_lacuna_reduz_cobertura_sem_inventar_consumo():
    amostras = serie([5.0] * 11) + serie([5.0] * 11, inicio=s(40))   # buraco de 30 s
    wh, coberto = integrar(amostras, s(0), s(50), lacuna_max_s=10)
    assert coberto == pytest.approx(20)
    assert wh == pytest.approx(5 * 20 / 3600)


def test_sem_amostras_na_janela():
    assert integrar(serie([5.0] * 5), s(100), s(200), lacuna_max_s=10) == (0.0, 0.0)
    assert integrar([], s(0), s(1), lacuna_max_s=10) == (0.0, 0.0)


# ---------------------------------------------------------------- energia estimada
def test_estimador_soma_segundos_ocupados_por_no():
    from app.energia import Estimador
    e = Estimador("x", base_w=3.0, por_no_w=0.5)
    t = T0
    e.atualizar(set(), t)
    e.atualizar({"esp32-01", "esp32-02"}, t + timedelta(seconds=0.2))   # dois nós começam
    e.atualizar({"esp32-01"}, t + timedelta(seconds=0.6))                # esp32-02 termina
    e.atualizar(set(), t + timedelta(seconds=1.0))                       # esp32-01 termina
    assert e.segundos == pytest.approx({"esp32-01": 0.8, "esp32-02": 0.4})
    # 1,2 s de nó ocupado em 1 s de intervalo -> 3 + 0,5 × 1,2 = 3,6 W
    assert e.potencia(sum(e.segundos.values()), 1.0) == pytest.approx(3.6)


def test_estimador_exemplo_dois_nos_ocupados_o_tempo_todo():
    from app.energia import Estimador, custo
    e = Estimador("x", base_w=3.0, por_no_w=0.5)
    assert e.potencia(2.0, 1.0) == pytest.approx(4.0)            # 3 W + 2 × 0,5 W
    wh = 4.0 * 3600 / 3600                                        # 4 W durante 1 h
    assert custo(wh) == pytest.approx(wh / 1000 * config.TARIFA_KWH)
