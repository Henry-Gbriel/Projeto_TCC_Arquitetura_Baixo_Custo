"""Medidor de energia (PZEM-004T v3.0 lido por um ESP8266): estado do medidor e série de leituras.

As leituras chegam por MQTT (tcc/energia/{medidor_id}/leitura). O horário usado nos cálculos é o de
chegada na API (recebido_em), o mesmo relógio de iniciado_em/concluido_em das execuções.

Revisão: 0004
Anterior: 0003
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS medidores (
            medidor_id      TEXT PRIMARY KEY,
            estado          TEXT NOT NULL,              -- online | offline | sem_leitura
            simulado        BOOLEAN NOT NULL DEFAULT false,
            detalhe         JSONB NOT NULL DEFAULT '{}', -- última mensagem (leitura ou estado)
            ultimo_contato  TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute("""
        CREATE TABLE IF NOT EXISTS medicoes_energia (
            id              BIGSERIAL PRIMARY KEY,
            medidor_id      TEXT NOT NULL,
            recebido_em     TIMESTAMPTZ NOT NULL,
            seq             BIGINT,                     -- contador do ESP8266 (mostra leituras perdidas)
            tensao_v        NUMERIC(6, 1),              -- resolução do PZEM: 0,1 V
            corrente_a      NUMERIC(9, 4),              -- 0,001 A, já dividida pelas espiras
            potencia_w      NUMERIC(9, 2),              -- 0,1 W, já dividida pelas espiras
            energia_wh      NUMERIC(12, 2),             -- contador interno do PZEM (1 Wh), dividido pelas espiras
            frequencia_hz   NUMERIC(5, 1),              -- 0,1 Hz
            fator_potencia  NUMERIC(4, 2),              -- 0,01
            alarme          BOOLEAN,                    -- potência acima do limite configurado no PZEM
            limite_alarme_w INT,
            espiras         SMALLINT NOT NULL DEFAULT 1, -- voltas do fio de fase no anel (sensibilidade)
            rssi            SMALLINT,
            simulado        BOOLEAN NOT NULL DEFAULT false
        )""")
    op.execute("CREATE INDEX IF NOT EXISTS medicoes_energia_tempo ON medicoes_energia (medidor_id, recebido_em)")
    op.execute("CREATE INDEX IF NOT EXISTS medicoes_energia_recebido ON medicoes_energia (recebido_em)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS medicoes_energia")
    op.execute("DROP TABLE IF EXISTS medidores")
