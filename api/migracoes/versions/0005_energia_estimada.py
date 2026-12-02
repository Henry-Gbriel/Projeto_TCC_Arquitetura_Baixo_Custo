"""Energia estimada pelo orquestrador: quais nós estavam ocupados em cada amostra.

Sem o medidor físico, a API grava amostras do medidor "estimado": potência = base do cluster +
adicional por nó ocupado (lote distribuído e ainda sem todos os resultados). O contador de energia
passa a ter 6 casas, porque cada amostra de 1 s soma menos de 0,01 Wh.

Revisão: 0005
Anterior: 0004
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE medicoes_energia ADD COLUMN IF NOT EXISTS nos_ocupados TEXT[]")
    op.execute("ALTER TABLE medicoes_energia ADD COLUMN IF NOT EXISTS segundos_ocupados NUMERIC(8,3)")
    op.execute("ALTER TABLE medicoes_energia ALTER COLUMN energia_wh TYPE NUMERIC(16,6)")


def downgrade() -> None:
    op.execute("ALTER TABLE medicoes_energia ALTER COLUMN energia_wh TYPE NUMERIC(12,2)")
    op.execute("ALTER TABLE medicoes_energia DROP COLUMN IF EXISTS segundos_ocupados")
    op.execute("ALTER TABLE medicoes_energia DROP COLUMN IF EXISTS nos_ocupados")
