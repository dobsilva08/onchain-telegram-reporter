# collector_unified.py
# Coleta dados de mercado reais para BTC, ETH e SOL

import requests
from onchain_metrics import collect_new_metrics
import json
import os
from statistics import median
import math
from datetime import datetime, timezone

TIMEOUT = 20
HISTORY_FILE = "history.json"

ASSETS = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana"
}


# --------------------------------------------------
# UTIL
# --------------------------------------------------

def fetch_json(url, params=None, headers=None):
    r = requests.get(url, params=params, headers=headers, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


# --------------------------------------------------
# COINGECKO
# --------------------------------------------------

def fetch_market_data():
    """Busca preço, variação 24h, volume e market cap."""

    ids = ",".join(ASSETS.values())

    url = "https://api.coingecko.com/api/v3/coins/markets"

    params = {
        "vs_currency": "usd",
        "ids": ids,
        "order": "market_cap_desc",
        "per_page": 10,
        "page": 1,
        "sparkline": "false",
        "price_change_percentage": "24h,7d"
    }

    data = fetch_json(url, params=params)

    result = {}

    for coin in data:
        symbol = coin["symbol"].upper()

        result[symbol] = {
            "price": coin.get("current_price"),
            "change_24h": coin.get("price_change_percentage_24h"),
            "change_7d": coin.get("price_change_percentage_7d_in_currency"),
            "volume_24h": coin.get("total_volume"),
            "market_cap": coin.get("market_cap"),
            "market_cap_rank": coin.get("market_cap_rank"),
            "ath": coin.get("ath"),
            "ath_change_pct": coin.get("ath_change_percentage"),
        }

    return result


def fetch_dominance(market=None):
    """Busca dominância BTC/ETH/SOL; SOL é calculada com market caps coerentes."""
    url = "https://api.coingecko.com/api/v3/global"
    data = fetch_json(url)
    global_data = data.get("data", {})
    dom = global_data.get("market_cap_percentage", {})
    total_market_cap = global_data.get("total_market_cap", {}).get("usd")

    result = {}
    for symbol in ("BTC", "ETH"):
        value = dom.get(symbol.lower())
        result[symbol] = round(float(value), 2) if isinstance(value, (int, float)) else None

    sol_value = dom.get("sol")
    if isinstance(sol_value, (int, float)):
        result["SOL"] = round(float(sol_value), 2)
    else:
        sol_market_cap = (market or {}).get("SOL", {}).get("market_cap")
        if (isinstance(sol_market_cap, (int, float))
                and isinstance(total_market_cap, (int, float))
                and total_market_cap > 0):
            result["SOL"] = round(sol_market_cap / total_market_cap * 100, 2)
        else:
            result["SOL"] = None

    return result


# --------------------------------------------------
# BTC ON-CHAIN
# --------------------------------------------------

def fetch_btc_onchain():
    result = {}

    try:
        hashrate_data = fetch_json(
            "https://mempool.space/api/v1/mining/hashrate/1w"
        )

        if hashrate_data and "currentHashrate" in hashrate_data:
            result["hashrate_eh"] = round(
                hashrate_data["currentHashrate"] / 1e18,
                2
            )

            result["difficulty"] = hashrate_data.get(
                "currentDifficulty"
            )

    except Exception:
        result["hashrate_eh"] = None
        result["difficulty"] = None

    try:
        mempool_data = fetch_json(
            "https://mempool.space/api/v1/mempool"
        )

        result["mempool_count"] = mempool_data.get("count")

        result["mempool_size_mb"] = round(
            mempool_data.get("vsize", 0) / 1e6,
            2
        )

    except Exception:
        result["mempool_count"] = None
        result["mempool_size_mb"] = None

    try:
        fees_data = fetch_json(
            "https://mempool.space/api/v1/fees/recommended"
        )

        result["fee_fast"] = fees_data.get("fastestFee")
        result["fee_medium"] = fees_data.get("halfHourFee")
        result["fee_slow"] = fees_data.get("hourFee")

    except Exception:
        result["fee_fast"] = None
        result["fee_medium"] = None
        result["fee_slow"] = None

    try:
        block_height = fetch_json(
            "https://mempool.space/api/blocks/tip/height"
        )

        result["block_height"] = block_height

    except Exception:
        result["block_height"] = None

    return result


# --------------------------------------------------
# NETWORK-SPECIFIC METRICS (ETH / SOL)
# --------------------------------------------------

ETH_RPC_URL = os.getenv("ETH_RPC_URL", "https://ethereum-rpc.publicnode.com")
SOL_RPC_URL = os.getenv("SOL_RPC_URL", "https://api.mainnet-beta.solana.com")


def _rpc_post(url, payload):
    response = requests.post(url, json=payload, timeout=TIMEOUT)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or body.get("error") or "result" not in body:
        raise ValueError("Resposta JSON-RPC inválida")
    return body["result"]


def fetch_eth_network_metrics(eth_price_usd=None):
    """Obtém gas price via JSON-RPC; taxa USD é estimativa para transferência simples."""
    result = {
        "gas_price_gwei": None,
        "simple_transfer_fee_usd": None,
        "burn_rate_eth": None,
        "observed_at": None,
        "attempted_at": datetime.now(timezone.utc).isoformat(),
        "source": "Ethereum JSON-RPC (eth_gasPrice)",
        "error": None,
    }
    try:
        gas_price_hex = _rpc_post(ETH_RPC_URL, {
            "jsonrpc": "2.0", "method": "eth_gasPrice", "params": [], "id": 1
        })
        gas_price_wei = int(gas_price_hex, 16)
        if gas_price_wei < 0:
            raise ValueError("Gas price negativo")
        gas_price_gwei = gas_price_wei / 1e9
        result["gas_price_gwei"] = round(gas_price_gwei, 4)
        if isinstance(eth_price_usd, (int, float)) and eth_price_usd > 0:
            # Estimativa ilustrativa para transferência simples: 21.000 unidades de gas.
            result["simple_transfer_fee_usd"] = round(
                (gas_price_wei * 21_000 / 1e18) * eth_price_usd, 6
            )
        result["observed_at"] = datetime.now(timezone.utc).isoformat()
    except Exception as exc:
        result["error"] = str(exc)[:240]
        print(f"[NETWORK] Ethereum RPC indisponível: {exc}")
    return result


def fetch_sol_network_metrics():
    """Calcula TPS a partir das amostras recentes oficiais do RPC Solana."""
    result = {
        "tps": None,
        "transactions_24h": None,
        "avg_fee_sol": None,
        "priority_fee_micro_lamports_per_cu": None,
        "observed_at": None,
        "attempted_at": datetime.now(timezone.utc).isoformat(),
        "source": "Solana JSON-RPC (getRecentPerformanceSamples / getRecentPrioritizationFees)",
        "error": None,
    }
    try:
        samples = _rpc_post(SOL_RPC_URL, {
            "jsonrpc": "2.0",
            "method": "getRecentPerformanceSamples",
            "params": [5],
            "id": 1,
        })
        if not isinstance(samples, list) or not samples:
            raise ValueError("Amostras de performance ausentes")
        valid = [
            sample for sample in samples
            if isinstance(sample, dict)
            and isinstance(sample.get("numTransactions"), (int, float))
            and isinstance(sample.get("samplePeriodSecs"), (int, float))
            and sample["samplePeriodSecs"] > 0
        ]
        total_seconds = sum(sample["samplePeriodSecs"] for sample in valid)
        if total_seconds <= 0:
            raise ValueError("Amostras de performance sem duração válida")
        total_transactions = sum(sample["numTransactions"] for sample in valid)
        result["tps"] = round(total_transactions / total_seconds, 2)

        priority_fees = _rpc_post(SOL_RPC_URL, {
            "jsonrpc": "2.0",
            "method": "getRecentPrioritizationFees",
            "params": [],
            "id": 2,
        })
        if isinstance(priority_fees, list):
            values = [
                item.get("prioritizationFee")
                for item in priority_fees
                if isinstance(item, dict)
                and isinstance(item.get("prioritizationFee"), (int, float))
                and item.get("prioritizationFee") >= 0
            ]
            if values:
                result["priority_fee_micro_lamports_per_cu"] = round(median(values), 2)

        result["observed_at"] = datetime.now(timezone.utc).isoformat()
    except Exception as exc:
        result["error"] = str(exc)[:240]
        print(f"[NETWORK] Solana RPC indisponível: {exc}")
    return result


def _metric_check(value, unit, source, observed_at, error=None):
    valid = isinstance(value, (int, float)) and math.isfinite(value) and value >= 0
    return {
        "status": "OK" if valid else ("ERROR" if error else "MISSING"),
        "value": value if valid else None,
        "unit": unit,
        "source": source,
        "observed_at": observed_at,
    }


def validate_network_metrics(network_metrics):
    """Valida presença, tipo e não negatividade das métricas ETH/SOL."""
    definitions = {
        "ETH": [("gas_price_gwei", "Gwei"), ("simple_transfer_fee_usd", "USD (21k gas)")],
        "SOL": [("tps", "transactions/second"), ("priority_fee_micro_lamports_per_cu", "µ-lamports/CU")],
    }
    validation = {}
    for symbol, metrics in definitions.items():
        data = network_metrics.get(symbol, {}) or {}
        observed_at = data.get("observed_at")
        checks = {}
        for field, unit in metrics:
            checks[field] = _metric_check(
                data.get(field), unit, data.get("source", "unknown"),
                observed_at, data.get("error")
            )
        states = [item["status"] for item in checks.values()]
        overall = "OK" if all(state == "OK" for state in states) else (
            "ERROR" if all(state == "ERROR" for state in states) else "PARTIAL"
        )
        validation[symbol] = {
            "status": overall,
            "source": data.get("source", "unknown"),
            "observed_at": observed_at,
            "attempted_at": data.get("attempted_at"),
            "error": data.get("error"),
            "metrics": checks,
        }
    return validation


def log_network_validation(validation):
    """Registra valor, unidade, origem, status e horário de coleta."""
    for symbol, data in validation.items():
        print(
            f"[NETWORK_VALIDATION] {symbol} status={data['status']} "
            f"source={data['source']} observed_at={data['observed_at'] or 'N/D'} "
            f"attempted_at={data['attempted_at'] or 'N/D'}"
        )
        for name, metric in data["metrics"].items():
            value = metric["value"] if metric["value"] is not None else "N/D"
            print(
                f"[NETWORK_METRIC] asset={symbol} metric={name} value={value} "
                f"unit={metric['unit']} status={metric['status']} "
                f"source={metric['source']} observed_at={metric['observed_at'] or 'N/D'}"
            )
        if data.get("error"):
            print(f"[NETWORK_ERROR] asset={symbol} error={data['error']}")


def fetch_network_metrics(market):
    """Coleta métricas por rede sem reaproveitar campos de outra blockchain."""
    return {
        "ETH": fetch_eth_network_metrics((market.get("ETH") or {}).get("price")),
        "SOL": fetch_sol_network_metrics(),
    }


# --------------------------------------------------
# FEAR & GREED
# --------------------------------------------------

def fetch_fear_greed():
    try:
        data = fetch_json(
            "https://api.alternative.me/fng/?limit=1"
        )

        entry = data["data"][0]

        return {
            "value": int(entry["value"]),
            "classification": entry["value_classification"]
        }

    except Exception:
        return {
            "value": None,
            "classification": "N/A"
        }


# --------------------------------------------------
# COLETA COMPLETA
# --------------------------------------------------

def collect_all():

    date_str = datetime.now(timezone.utc).strftime("%d/%m/%Y")
    time_str = datetime.now(timezone.utc).strftime("%H:%M UTC")

    print("[1/4] Coletando dados de mercado...")
    market = fetch_market_data()

    print("[2/4] Coletando dominância...")
    dominance = fetch_dominance(market)

    print("[3/4] Coletando dados on-chain BTC...")
    btc_onchain = fetch_btc_onchain()

    print("[4/6] Coletando métricas específicas de Ethereum e Solana...")
    network_metrics = fetch_network_metrics(market)
    network_validation = validate_network_metrics(network_metrics)
    log_network_validation(network_validation)

    print("[5/6] Coletando Fear & Greed...")
    fng = fetch_fear_greed()
    print("[6/6] Coletando MVRV/SOPR e stablecoin liquidity...")
    new_metrics = collect_new_metrics()

    snapshot = {
        "date": date_str,
        "time": time_str,
        "market": market,
        "dominance": dominance,
        "btc_onchain": btc_onchain,
        "network_metrics": network_metrics,
        "network_validation": network_validation,
        "fear_greed": fng,
        "new_metrics": new_metrics
    }

    with open("snapshot.json", "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)

    print(f"[OK] Snapshot salvo - {date_str} {time_str}")

    return snapshot


# --------------------------------------------------
# HISTÓRICO
# --------------------------------------------------

def load_history():

    if os.path.exists(HISTORY_FILE):

        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)

            return data if isinstance(data, dict) else {}

        except Exception:
            return {}

    return {}


def save_history(state: dict):

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    collect_all()
