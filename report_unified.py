# report_unified.py
# Relatório Premium Telegram - BTC / ETH / SOL

from collector_unified import collect_all


def fmt_money(value):
    if value is None:
        return "N/D"
    if value >= 1_000_000_000_000:
        return f"US$ {value / 1_000_000_000_000:.2f}T"
    if value >= 1_000_000_000:
        return f"US$ {value / 1_000_000_000:.2f}B"
    if value >= 1_000_000:
        return f"US$ {value / 1_000_000:.2f}M"
    return f"US$ {value:,.2f}"


def fmt_pct(value):
    if value is None:
        return "N/D"
    arrow = "↗️" if value >= 0 else "↘️"
    return f"{value:.2f}% {arrow}"


def fmt_btc(value):
    return "N/D" if value is None else f"{value:,.2f} BTC"


def fmt_num(value, decimals=2):
    return "N/D" if value is None else f"{value:.{decimals}f}"


def fmt_ratio(value):
    return "N/D" if value is None else f"{value:.3f} ({value * 100:.1f}%)"


def fmt_dominance(value):
    return "N/D" if value is None else f"{value:.2f}%"


def _network_context_lines(symbol, btc_onchain, network_metrics, network_validation=None):
    """Renderiza somente métricas pertencentes à blockchain do ativo."""
    network = network_metrics.get(symbol, {}) if isinstance(network_metrics, dict) else {}
    validation = network_validation.get(symbol, {}) if isinstance(network_validation, dict) else {}

    if symbol == "BTC":
        lines = [
            f"• Hashrate BTC: <code>{fmt_num(btc_onchain.get('hashrate_eh'))} EH/s</code>",
            f"• Fee média BTC: <code>{fmt_num(btc_onchain.get('fee_medium'), 0)} sat/vB</code>",
        ]
    elif symbol == "ETH":
        lines = [
            f"• Gas Price Ethereum: <code>{fmt_num(network.get('gas_price_gwei'))} Gwei</code>",
            f"• Taxa estimada transferência simples (21k gas): <code>{fmt_money(network.get('simple_transfer_fee_usd'))}</code>",
            f"• Burn Rate Ethereum: <code>N/D</code>",
        ]
    elif symbol == "SOL":
        lines = [
            f"• TPS Solana: <code>{fmt_num(network.get('tps'))}</code>",
            f"• Transações Solana (24h): <code>{fmt_num(network.get('transactions_24h'), 0)}</code>",
            f"• Fee prioritária mediana Solana: <code>{fmt_num(network.get('priority_fee_micro_lamports_per_cu'))} µ-lamports/CU</code>",
        ]
    else:
        lines = ["• Métricas específicas da rede: <code>N/D</code>"]

    fng = network_metrics.get("fear_greed") if isinstance(network_metrics, dict) else None
    lines.append(
        f"• Sentimento global (Fear & Greed): <code>{fng if fng is not None else 'N/D'}/100</code>"
    )
    if symbol in ("ETH", "SOL"):
        status = validation.get("status", "N/D")
        lines.append(f"• Validação da coleta RPC: <code>{status}</code>")
        lines.append(f"• Fonte dos dados: <code>{validation.get('source') or network.get('source') or 'N/D'}</code>")
        lines.append(
            f"• Horário da coleta (UTC): <code>{validation.get('observed_at') or network.get('observed_at') or 'N/D'}</code>"
        )
    return lines


def score_market(change_24h, fear_greed):
    score = 50
    if change_24h is not None:
        score += max(-20, min(20, change_24h * 2))
    if fear_greed is not None:
        score += (fear_greed - 50) / 2
    return max(0, min(100, round(score)))


def classify_score(score):
    if score >= 70:
        return "🟢 Forte"
    if score >= 50:
        return "🟡 Neutro"
    return "🔴 Fraco"


def _btc_onchain_sections(metrics):
    exchanges = metrics.get("exchange_flows", {})
    whale = metrics.get("whale_activity", {})
    miners = metrics.get("miner_activity", {})
    vp = metrics.get("valuation_profitability", {})
    liq = metrics.get("stablecoin_liquidity", {})

    return [
        "━━━━━━━━━━━━━━", "🏦 <b>Fluxos de Exchanges — on-chain</b>", "",
        f"• Exchange Inflow 24h: <code>{fmt_btc(exchanges.get('inflow_btc'))}</code>",
        f"• Exchange Outflow 24h: <code>{fmt_btc(exchanges.get('outflow_btc'))}</code>",
        f"• Exchange Netflow 24h: <code>{fmt_btc(exchanges.get('netflow_btc'))}</code>",
        f"• Inflow média 7d: <code>{fmt_btc(exchanges.get('inflow_ma7_btc'))}</code>",
        f"• Exchange Reserves: <code>{fmt_btc(exchanges.get('reserve_btc'))}</code>",
        f"• Variação das reservas 7d: <code>{fmt_btc(exchanges.get('reserve_change_7d_btc'))}</code>",
        f"• Data do fluxo: <code>{exchanges.get('observed_at') or 'N/D'}</code>",
        f"• Data das reservas: <code>{exchanges.get('reserve_observed_at') or 'N/D'}</code>", "",
        "Netflow positivo representa entrada líquida em exchanges; negativo representa saída líquida. Dados baseados em carteiras identificadas.", "",
        "━━━━━━━━━━━━━━", "🐋 <b>Whale Activity</b>", "",
        f"• Transações ≥100 BTC: <code>{fmt_num(whale.get('tx_count_100_btc'), 0)}</code>",
        f"• Volume total em transações ≥100 BTC: <code>{fmt_btc(whale.get('tx_volume_100_btc'))}</code>",
        f"• Depósitos ≥100 BTC em exchanges: <code>{fmt_btc(whale.get('exchange_deposit_100_btc'))}</code>",
        f"• Data das transações: <code>{whale.get('observed_at') or 'N/D'}</code>", "",
        "Transferências grandes não comprovam venda: podem incluir custódia, reorganização de carteiras ou transferências entre entidades.", "",
        "━━━━━━━━━━━━━━", "📉 <b>Exchange Whale Ratio</b>", "",
        f"• Exchange Whale Ratio: <code>{fmt_ratio(whale.get('exchange_whale_ratio'))}</code>",
        f"• Inflow das 10 maiores entradas: <code>{fmt_btc(whale.get('top10_inflow_btc'))}</code>",
        f"• Inflow total: <code>{fmt_btc(whale.get('total_inflow_btc'))}</code>",
        f"• Data: <code>{whale.get('ratio_observed_at') or 'N/D'}</code>", "",
        "Mede a concentração das entradas nas 10 maiores transações; não confirma intenção de venda.", "",
        "━━━━━━━━━━━━━━", "⛏️ <b>Miner Flow</b>", "",
        f"• Miner Inflow: <code>{fmt_btc(miners.get('inflow_btc'))}</code>",
        f"• Miner Outflow: <code>{fmt_btc(miners.get('outflow_btc'))}</code>",
        f"• Miner Netflow: <code>{fmt_btc(miners.get('netflow_btc'))}</code>",
        f"• Miner Reserves: <code>{fmt_btc(miners.get('reserve_btc'))}</code>",
        f"• Data: <code>{miners.get('observed_at') or 'N/D'}</code>", "",
        "Fluxos representam movimentações em carteiras identificadas como mineradoras/pools, não vendas confirmadas.", "",
        "━━━━━━━━━━━━━━", "🧭 <b>Valuation & Realização (BTC)</b>", "",
        f"• MVRV Z-Score: <code>{fmt_num(vp.get('mvrv_zscore'), 3)}</code>",
        f"• SOPR diário: <code>{fmt_num(vp.get('sopr'), 4)}</code>",
        f"• SOPR média 7d: <code>{fmt_num(vp.get('sopr_7d'), 4)}</code>",
        f"• Data MVRV: <code>{vp.get('mvrv_date') or 'N/D'}</code>",
        f"• Data SOPR: <code>{vp.get('sopr_date') or 'N/D'}</code>",
        "• Fonte: Kote Charts — <a href='https://kotecharts.com/docs'>metodologia e API</a>.", "",
        "━━━━━━━━━━━━━━", "💧 <b>Liquidez em Stablecoins</b>", "",
        f"• Oferta agregada: <code>{fmt_money(liq.get('total_usd'))}</code>",
        f"• Variação 30d: <code>{fmt_pct(liq.get('change_30d_pct'))}</code>",
        f"• Data da série: <code>{liq.get('date') or 'N/D'}</code>",
        "• Fonte: DeFiLlama (API pública)",
        "• Liquidez em stablecoins não implica fluxo direto para BTC.",
    ]


def build_asset_report(symbol, data, snapshot):
    fng = snapshot.get("fear_greed", {})
    btc_onchain = snapshot.get("btc_onchain", {})
    network_metrics = snapshot.get("network_metrics", {})
    dominance = snapshot.get("dominance", {})
    fear_value = fng.get("value")
    fear_class = fng.get("classification", "N/D")
    score = score_market(data.get("change_24h"), fear_value)
    score_label = classify_score(score)
    bias = "🟢 Altista" if score >= 70 else "🟡 Neutro" if score >= 50 else "🔴 Baixista"

    lines = [
        f"🟠 <b>RELATÓRIO ON-CHAIN {symbol}</b>",
        f"📅 {snapshot['date']} — Diário", "",
        "━━━━━━━━━━━━━━", "📊 <b>Atividade de Mercado</b>", "",
        f"• Volume negociado 24h: <code>{fmt_money(data.get('volume_24h'))}</code>",
        f"• Variação de preço 24h: <code>{fmt_pct(data.get('change_24h'))}</code>",
        f"• Variação de preço 7d: <code>{fmt_pct(data.get('change_7d'))}</code>", "",
    ]

    if symbol == "BTC":
        lines.extend(_btc_onchain_sections(snapshot.get("new_metrics", {})))
    
    lines.extend([
        "━━━━━━━━━━━━━━", "🏦 <b>Capitalização e Dominância</b>", "",
        f"• Market Cap: <code>{fmt_money(data.get('market_cap'))}</code>",
        f"• Dominância: <code>{fmt_dominance(dominance.get(symbol))}</code>",
        f"• Ranking: <code>#{data.get('market_cap_rank', 'N/D')}</code>", "",
        "━━━━━━━━━━━━━━", "⚙️ <b>Contexto da Rede</b>", "",
        *_network_context_lines(
            symbol, btc_onchain, {**network_metrics, "fear_greed": fear_value},
            snapshot.get("network_validation", {})
        ),
        f"• Classificação do sentimento global: <code>{fear_class}</code>", "",
        "━━━━━━━━━━━━━━", "📊 <b>Interpretação Executiva</b>", "",
        f"• Score de Mercado: <code>{score}/100</code>",
        f"• Viés de Mercado: {bias}", f"• Classificação: {score_label}",
        "• Score combina variação de preço e Fear & Greed; não é um score on-chain puro.", "",
        "━━━━━━━━━━━━━━", "⚠️ <i>Relatório automatizado via GitHub Actions</i>",
        "Data: Kote Charts — kotecharts.com (uso não comercial com atribuição).",
    ])
    return "\n".join(lines)


def generate_all_reports(snapshot=None):
    if snapshot is None:
        snapshot = collect_all()
    market = snapshot.get("market", {})
    return [build_asset_report(symbol, data, snapshot) for symbol, data in market.items()]


if __name__ == "__main__":
    for report in generate_all_reports():
        print(report)
        print("\n" + "=" * 80 + "\n")
