"""Configuração lida de variáveis de ambiente (e do arquivo .env na raiz, se existir)."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _carregar_env(caminho: Path) -> None:
    """Parser mínimo de .env: não sobrescreve variáveis já definidas no ambiente."""
    if not caminho.is_file():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


_carregar_env(RAIZ / ".env")


def _lista(nome: str, padrao: str) -> list[str]:
    return [x.strip() for x in os.environ.get(nome, padrao).split(",") if x.strip()]


PG_DSN = os.environ.get("PG_DSN") or (
    f"host={os.environ.get('PG_HOST', 'localhost')} "
    f"port={os.environ.get('PG_PORTA', '5434')} "
    f"dbname={os.environ.get('PG_DB', 'tcc_itbi')} "
    f"user={os.environ.get('PG_USER', 'tcc')} "
    f"password={os.environ.get('PG_PASSWORD', '')}"
)

MQTT_HOST = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORTA = int(os.environ.get("MQTT_PORTA", "1884"))
MQTT_USUARIO = os.environ.get("MQTT_USUARIO") or None
MQTT_SENHA = os.environ.get("MQTT_SENHA") or None
# Prefixo dos tópicos (tcc/nos/{no_id}/tarefa, tcc/resultados...). Testes usam outro prefixo.
MQTT_PREFIXO = os.environ.get("MQTT_PREFIXO", "tcc")
MQTT_CLIENT_ID = os.environ.get("MQTT_CLIENT_ID", "tcc-orquestrador")

BRONZE_DIR = Path(os.environ.get("BRONZE_DIR", str(RAIZ / "data" / "bronze")))

# Nós físicos padrão; uma execução pode escolher um subconjunto (experimentos 1, 2 e 3 nós).
NOS_PADRAO = _lista("NOS_PADRAO", "esp32-01,esp32-02,esp32-03")
TAMANHO_LOTE = int(os.environ.get("TAMANHO_LOTE", "10"))
# Segundos sem resposta para um registro enviado antes de reenviar.
TIMEOUT_REGISTRO_S = float(os.environ.get("TIMEOUT_REGISTRO_S", "15"))
# Reenvios do mesmo registro ao mesmo nó antes de expirar a tentativa do lote.
MAX_REENVIOS = int(os.environ.get("MAX_REENVIOS", "2"))
# Tentativas de lote (atribuições) antes de marcá-lo como falhou.
MAX_TENTATIVAS_LOTE = int(os.environ.get("MAX_TENTATIVAS_LOTE", "3"))
# Nó sem mensagem de estado por esse tempo é considerado offline.
NO_OFFLINE_S = float(os.environ.get("NO_OFFLINE_S", "45"))

FONTE_ITBI_SP_URL = os.environ.get(
    "FONTE_ITBI_SP_URL",
    "https://prefeitura.sp.gov.br/web/fazenda/w/acesso_a_informacao/31501",
)
HTTP_TIMEOUT_S = float(os.environ.get("HTTP_TIMEOUT_S", "60"))

# Desliga o orquestrador MQTT (útil em testes que só usam leitura/API).
ORQUESTRADOR_ATIVO = os.environ.get("ORQUESTRADOR_ATIVO", "1") == "1"

# Login do painel de controle. Sem SESSAO_SEGREDO, um segredo aleatório é gerado a cada início da API
# (as sessões caem quando ela reinicia). ADMIN_USUARIO/ADMIN_SENHA criam o primeiro usuário se não houver nenhum.
SESSAO_SEGREDO = os.environ.get("SESSAO_SEGREDO") or None
SESSAO_HORAS = float(os.environ.get("SESSAO_HORAS", "12"))
# Só envia o cookie por HTTPS. Deixe 0 enquanto a API roda em http://localhost ou na rede do laboratório.
COOKIE_SEGURO = os.environ.get("COOKIE_SEGURO", "0") == "1"
ADMIN_USUARIO = os.environ.get("ADMIN_USUARIO") or None
ADMIN_SENHA = os.environ.get("ADMIN_SENHA") or None

# Medidor de energia (PZEM-004T lido pelo esp32-03). Intervalos entre leituras maiores que ENERGIA_LACUNA_MAX_S não
# entram na integração (contam como falta de cobertura). ENERGIA_REPOUSO_S: janela antes do início da execução
# usada como potência de repouso. Medidor sem mensagem por ENERGIA_OFFLINE_S aparece como offline.
ENERGIA_LACUNA_MAX_S = float(os.environ.get("ENERGIA_LACUNA_MAX_S", "10"))
ENERGIA_REPOUSO_S = float(os.environ.get("ENERGIA_REPOUSO_S", "60"))
ENERGIA_OFFLINE_S = float(os.environ.get("ENERGIA_OFFLINE_S", "15"))

# Energia ESTIMADA (sem medidor físico). O orquestrador considera um nó ocupado do envio do lote até o último
# resultado (inclui a comunicação) e grava a cada ENERGIA_AMOSTRA_S uma amostra do medidor "estimado":
#   potência = ENERGIA_BASE_W + ENERGIA_POR_NO_W × nós ocupados (média no intervalo)
#   energia (Wh) += potência × segundos ÷ 3600;   custo (R$) = Wh ÷ 1000 × TARIFA_KWH
# Valores padrão são exemplos: ajuste ao cluster e à tarifa da distribuidora.
ENERGIA_ESTIMADA = os.environ.get("ENERGIA_ESTIMADA", "1") == "1"
ENERGIA_MEDIDOR_ESTIMADO = os.environ.get("ENERGIA_MEDIDOR_ESTIMADO", "estimado")
ENERGIA_BASE_W = float(os.environ.get("ENERGIA_BASE_W", "3.0"))
ENERGIA_POR_NO_W = float(os.environ.get("ENERGIA_POR_NO_W", "0.5"))
ENERGIA_AMOSTRA_S = float(os.environ.get("ENERGIA_AMOSTRA_S", "1.0"))
TARIFA_KWH = float(os.environ.get("TARIFA_KWH", "0.80"))

# Consultas públicas com menos transações que isto mostram aviso de amostra pequena.
AMOSTRA_MINIMA = int(os.environ.get("AMOSTRA_MINIMA", "30"))
