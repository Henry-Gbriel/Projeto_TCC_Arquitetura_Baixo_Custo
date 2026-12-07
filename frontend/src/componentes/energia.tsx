// Energia do cluster: cartão ao vivo (cluster e painel) e resumo de uma execução (painel).
// Vale para o medidor físico (PZEM-004T lido pelo esp32-03) e para o medidor "estimado", que a API calcula
// sem hardware: potência = base + adicional por nó ocupado.
import { useState } from "react";
import { Area, AreaChart, ResponsiveContainer, Tooltip, YAxis } from "recharts";
import { api, type EnergiaAoVivo, type EnergiaExecucao, type MedidorEnergia } from "../api";
import { custoEnergia, energia, haQuanto, hora, numero } from "../formato";
import { usePeriodico } from "./comuns";

export function useEnergiaAoVivo(ms = 2000) {
  const [dados, setDados] = useState<EnergiaAoVivo | null>(null);
  const [erro, setErro] = useState(false);
  usePeriodico(() => {
    api<EnergiaAoVivo>("/energia").then((d) => { setDados(d); setErro(false); }).catch(() => setErro(true));
  }, ms);
  return { dados, erro };
}

const estimado = (m: MedidorEnergia) => m.detalhe?.estimado === true;
const nd = (v: unknown) => (typeof v === "number" ? v : null);

function situacao(m: MedidorEnergia): { rotulo: string; classe: string } {
  if (m.online) return { rotulo: estimado(m) ? "Estimando" : "Medindo", classe: "ok pulsa" };
  if (m.estado === "sem_leitura" && m.segundos_sem_contato < 30) return { rotulo: "PZEM sem resposta", classe: "alerta" };
  return { rotulo: "Sem sinal", classe: "alerta" };
}

/** Uma linha "rótulo  valor" em fonte mono. */
function Linha({ nome, valor, alerta }: { nome: string; valor: string; alerta?: boolean }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
      <dt className="suave">{nome}</dt>
      <dd className={`mono ${alerta ? "alerta" : ""}`} style={{ margin: 0 }}>{valor}</dd>
    </div>
  );
}

export function CartaoMedidor({ m, janelaMin, tarifa }: { m: MedidorEnergia; janelaMin: number; tarifa: number }) {
  const s = situacao(m);
  const u = m.ultima;
  const atual = m.online ? u?.potencia_w : null;
  const est = estimado(m);
  const base = nd(m.detalhe?.base_w);
  const porNo = nd(m.detalhe?.por_no_w);
  const ocupados = m.online ? (u?.nos_ocupados ?? []) : [];
  return (
    <div className={`cartao ${m.online ? "" : "tracejado"}`} style={{ display: "grid", gap: 18 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <span className="mono" style={{ fontSize: 20 }}>
          {m.medidor_id}{m.simulado ? <small className="suave" style={{ fontSize: 12 }}> {est ? "estimativa" : "sim"}</small> : null}
        </span>
        <span className={`status ${s.classe}`}>{s.rotulo}</span>
      </div>
      <div className="grade" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 2fr)", alignItems: "center" }} data-quebra>
        <div className="kpi">
          <div className="nome" style={{ marginBottom: 8 }}>Potência agora</div>
          <div className="valor">{atual != null ? numero(atual, 1) : "—"}<small>W</small></div>
          <div className="nota" style={{ fontSize: 13 }}>
            {est ? `${numero(base, 1)} W + ${numero(porNo, 1)} W × nós ocupados` : "entrada da fonte · 3 ESP32 + displays"}
          </div>
        </div>
        <div style={{ height: 96 }} aria-label={`Potência nos últimos ${janelaMin} minutos`}>
          {m.serie.length > 1 ? (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={m.serie} margin={{ top: 4, right: 0, bottom: 0, left: 0 }}>
                <defs>
                  <linearGradient id={`grad-${m.medidor_id}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#c6f36b" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#c6f36b" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <YAxis hide domain={["dataMin - 0.3", "dataMax + 0.3"]} />
                <Tooltip
                  contentStyle={{ background: "var(--superficie)", border: "1px solid var(--linha)", borderRadius: 10, fontSize: 13 }}
                  labelFormatter={(_, p) => (p?.[0] ? hora(String(p[0].payload.t)) : "")}
                  formatter={(v, nome) => nome === "nos_ocupados"
                    ? [numero(Number(v), 1), "nós ocupados (média)"] : [`${numero(Number(v), 2)} W`, "potência"]} />
                <Area type="monotone" dataKey="potencia_w" stroke="#c6f36b" strokeWidth={2} fill={`url(#grad-${m.medidor_id})`}
                  dot={false} isAnimationActive={false} />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <p className="suave" style={{ fontSize: 14, margin: 0 }}>Sem leituras nos últimos {janelaMin} min.</p>
          )}
        </div>
      </div>
      {est && (
        <div className="aviso" style={{ fontSize: 14 }}>
          Estimativa, não medição: o medidor físico não está instalado. Um nó conta como ocupado do envio do lote até o
          último resultado (inclui a comunicação).
        </div>
      )}
      <dl className="grade" style={{ margin: 0, gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: "10px 28px" }}>
        {est && <Linha nome="Nós ocupados agora" valor={ocupados.length ? `${ocupados.length} · ${ocupados.join(", ")}` : "nenhum"} />}
        <Linha nome={est ? "Energia acumulada" : "Energia (contador do PZEM)"} valor={energia(u?.energia_wh)} />
        <Linha nome="Custo acumulado" valor={custoEnergia(m.custo_acumulado_rs)} />
        <Linha nome={`Energia em ${janelaMin} min`} valor={energia(m.energia_janela_wh)} />
        <Linha nome={`Custo em ${janelaMin} min`} valor={custoEnergia(m.custo_janela_rs)} />
        <Linha nome="Tarifa" valor={`R$ ${numero(tarifa, 2)}/kWh`} />
        {!est && <>
        <Linha nome="Tensão" valor={u?.tensao_v != null ? `${numero(u.tensao_v, 1)} V` : "—"} />
        <Linha nome="Corrente" valor={u?.corrente_a != null ? `${numero(u.corrente_a * 1000, 1)} mA` : "—"} />
        <Linha nome="Fator de potência" valor={u?.fator_potencia != null ? numero(u.fator_potencia, 2) : "—"} />
        <Linha nome="Frequência" valor={u?.frequencia_hz != null ? `${numero(u.frequencia_hz, 1)} Hz` : "—"} />
        <Linha nome="Alarme de potência" alerta={!!u?.alarme}
          valor={u?.alarme == null ? "—" : `${u.alarme ? "disparado" : "normal"}${u.limite_alarme_w != null ? ` · limite ${numero(u.limite_alarme_w)} W` : ""}`} />
        <Linha nome="Espiras no anel" valor={u ? String(u.espiras) : "—"} />
        <Linha nome="Wi-Fi (RSSI)" valor={u?.rssi != null ? `${u.rssi} dBm` : "—"} />
        </>}
        <Linha nome={est ? "Última amostra" : "Último sinal"} valor={haQuanto(m.segundos_sem_contato)} alerta={!m.online} />
      </dl>
    </div>
  );
}

/** Seção completa: um cartão por medidor, ou o aviso de que nenhum medidor conectou ainda. */
export function SecaoEnergia({ ms = 2000 }: { ms?: number }) {
  const { dados, erro } = useEnergiaAoVivo(ms);
  if (erro && !dados) return <div className="cartao tracejado suave">Medidor de energia: API indisponível.</div>;
  if (!dados) return <div className="cartao esqueleto" style={{ height: 220 }} />;
  if (dados.medidores.length === 0) {
    return (
      <div className="cartao tracejado">
        <p style={{ margin: 0 }}>Nenhuma leitura de energia ainda (medidor físico ou estimativa).</p>
        <p className="suave" style={{ fontSize: 14, margin: "8px 0 0" }}>
          Ele publica em <span className="mono">tcc/energia/&#123;id&#125;/leitura</span>. Sem hardware, a API estima o consumo com <span className="mono">ENERGIA_ESTIMADA=1</span>.
        </p>
      </div>
    );
  }
  return (
    <div className="grade" style={{ gap: 20 }}>
      {dados.medidores.map((m) => <CartaoMedidor key={m.medidor_id} m={m} janelaMin={dados.janela_min} tarifa={dados.tarifa_kwh} />)}
    </div>
  );
}

// ---------------------------------------------------------------- energia de uma execução (painel)
export function EnergiaDaExecucao({ e }: { e: EnergiaExecucao }) {
  if (!e.inicio) return <p className="suave" style={{ margin: 0, fontSize: 14 }}>A execução ainda não começou a distribuir lotes.</p>;
  if (e.medidores.length === 0) {
    return <p className="suave" style={{ margin: 0, fontSize: 14 }}>Nenhuma leitura do medidor de energia entre o início e o fim desta execução.</p>;
  }
  return (
    <div style={{ display: "grid", gap: 16 }}>
      {e.sobreposta && <div className="aviso">Outra execução rodou ao mesmo tempo: a energia abaixo é do cluster inteiro nesse intervalo, não só desta execução.</div>}
      {e.medidores.map((m) => (
        <div key={m.medidor_id} style={{ display: "grid", gap: 14 }}>
          <div className="grade g-4" style={{ gap: 12 }}>
            <Bloco nome="Energia da execução" valor={energia(m.energia_wh)} nota={`${numero(e.duracao_s, 1)} s de execução`} destaque />
            <Bloco nome="Por mil registros" valor={energia(m.wh_por_mil_registros)}
              nota={m.joules_por_registro != null ? `${numero(m.joules_por_registro, 3)} J por registro` : `${numero(e.registros)} registros`} />
            <Bloco nome="Potência média" valor={m.potencia_media_w != null ? `${numero(m.potencia_media_w, 2)} W` : "—"}
              nota={m.potencia_min_w != null ? `mín. ${numero(m.potencia_min_w, 1)} · máx. ${numero(m.potencia_max_w, 1)} W` : undefined} />
            <Bloco nome="Custo" valor={custoEnergia(m.custo_rs)}
              nota={m.custo_por_mil_registros_rs != null ? `${custoEnergia(m.custo_por_mil_registros_rs)} por mil registros` : undefined} />
          </div>
          {m.estimado && <div className="aviso" style={{ fontSize: 14 }}>Valores estimados (base + adicional por nó ocupado), não medidos.</div>}
          <dl className="grade" style={{ margin: 0, gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: "8px 28px", fontSize: 14 }}>
            <Linha nome="Medidor" valor={`${m.medidor_id}${m.estimado ? " (estimativa)" : m.simulado ? " (sim)" : ""}`} />
            {m.estimado && <Linha nome="Nós ocupados (média)" valor={numero(m.nos_ocupados_medio, 2)} />}
            <Linha nome="Acima do repouso" valor={`${energia(m.energia_acima_repouso_wh)}${m.potencia_repouso_w != null ? ` · repouso ${numero(m.potencia_repouso_w, 2)} W` : ""}`} />
            <Linha nome="Leituras na janela" valor={numero(m.amostras)} />
            <Linha nome="Cobertura" valor={m.cobertura != null ? `${numero(m.cobertura * 100, 1)}%` : "—"} alerta={m.cobertura != null && m.cobertura < 0.9} />
            {!m.estimado && <>
            <Linha nome="Tensão média" valor={m.tensao_media_v != null ? `${numero(m.tensao_media_v, 1)} V` : "—"} />
            <Linha nome="Corrente média" valor={m.corrente_media_a != null ? `${numero(m.corrente_media_a * 1000, 1)} mA` : "—"} />
            <Linha nome="Fator de potência médio" valor={m.fator_potencia_medio != null ? numero(m.fator_potencia_medio, 2) : "—"} />
            <Linha nome="Frequência média" valor={m.frequencia_media_hz != null ? `${numero(m.frequencia_media_hz, 2)} Hz` : "—"} />
            <Linha nome="Contador do PZEM (1 Wh)" valor={energia(m.energia_contador_wh)} />
            <Linha nome="Espiras no anel" valor={String(m.espiras)} />
            </>}
          </dl>
        </div>
      ))}
      <p className="suave" style={{ fontSize: 13, margin: 0 }}>
        Energia = soma da potência ao longo do tempo (W × s ÷ 3600) entre o início e o fim da execução; custo = Wh ÷ 1000 × tarifa.
        Intervalos sem leitura por mais de alguns segundos não entram e reduzem a cobertura. Repouso = potência média no minuto antes do início.
      </p>
    </div>
  );
}

function Bloco({ nome, valor, nota, destaque }: { nome: string; valor: string; nota?: string; destaque?: boolean }) {
  return (
    <div className={`cartao kpi ${destaque ? "destaque" : ""}`} style={{ padding: "18px 20px" }}>
      <div className="nome" style={{ marginBottom: 10 }}>{nome}</div>
      <div className="valor" style={{ fontSize: "clamp(22px, 2.2vw, 30px)" }}>{valor}</div>
      {nota && <div className="nota" style={{ fontSize: 13 }}>{nota}</div>}
    </div>
  );
}
