# onchain_metrics.py
"""Coleta de métricas BTC on-chain via Kote Charts e liquidez via DeFiLlama.

Kote Charts: uso não comercial com atribuição; uso comercial requer licença.
"""
import os
import time
from datetime import datetime, timezone, timedelta

import requests

TIMEOUT = 25
KOTE_BASE = "https://kotecharts.com/api/v1/public/charts"
LLAMA_BASE = "https://stablecoins.llama.fi"
KOTE_KEY = os.getenv("KOTE_API_KEY")
_LAST_KOTE_REQUEST = 0.0


def _get_json(url, params=None, headers=None):
    response = requests.get(url, params=params, headers=headers, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def _kote_chart(metric_id, granularity="day", include_partial=True, extra_params=None):
    """Busca um gráfico Kote respeitando o limite documentado de 3 req/s."""
    global _LAST_KOTE_REQUEST
    if not KOTE_KEY:
        return None
    elapsed = time.monotonic() - _LAST_KOTE_REQUEST
    if elapsed < 0.40:
        time.sleep(0.40 - elapsed)
    params = {"granularity": granularity}
    if include_partial and granularity == "day":
        params["includePartial"] = "true"
    if extra_params:
        params.update(extra_params)
    try:
        payload = _get_json(
            f"{KOTE_BASE}/{metric_id}",
            params=params,
            headers={"X-API-Key": KOTE_KEY},
        )
        _LAST_KOTE_REQUEST = time.monotonic()
        if not isinstance(payload, dict) or payload.get("success") is False:
            print(f"[ONCHAIN] Kote {metric_id}: resposta sem sucesso")
            return None
        data = payload.get("data", {})
        if not isinstance(data, dict):
            return None
        return data
    except Exception as exc:
        _LAST_KOTE_REQUEST = time.monotonic()
        print(f"[ONCHAIN] Kote {metric_id} indisponível: {exc}")
        return None


def _series(data):
    values = data.get("series", []) if isinstance(data, dict) else []
    return values if isinstance(values, list) else []


def _num(point, key):
    value = point.get(key) if isinstance(point, dict) else None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _point_date(point):
    value = point.get("t") if isinstance(point, dict) else None
    if not value:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000 if value > 10**12 else value, tz=timezone.utc).date()
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
        except ValueError:
            return None


def _latest_point(data, required_fields, max_age_hours):
    """Último ponto com todos os campos essenciais e data dentro do SLA."""
    today = datetime.now(timezone.utc).date()
    for point in reversed(_series(data)):
        observed = _point_date(point)
        if observed is None or (today - observed).total_seconds() > max_age_hours * 3600:
            continue
        if all(_num(point, field) is not None for field in required_fields):
            return point
    return None


def _date_text(point):
    observed = _point_date(point)
    return observed.isoformat() if observed else None


def _has_consecutive_days(points, count=7):
    if len(points) < count:
        return False
    dates = [_point_date(p) for p in points[-count:]]
    if any(day is None for day in dates):
        return False
    return all((dates[i] - dates[i - 1]).days == 1 for i in range(1, len(dates)))


def _kote_result(data, point):
    if not data or not point:
        return None
    return {
        "observed_at": _date_text(point),
        "as_of": data.get("asOf"),
        "partial": bool(point.get("partial", False)),
        "source": "Kote Charts",
    }


def fetch_exchange_metrics():
    result = {
        "inflow_btc": None, "outflow_btc": None, "netflow_btc": None,
        "inflow_ma7_btc": None, "reserve_btc": None, "reserve_change_7d_btc": None,
        "observed_at": None, "reserve_observed_at": None, "source": "Kote Charts",
    }
    net_data = _kote_chart("exchange-netflow", include_partial=True)
    points = _series(net_data)
    valid = [
        p for p in points
        if _point_date(p) and _num(p, "exInBtc") is not None
        and _num(p, "exOutBtc") is not None and _num(p, "exNetBtc") is not None
    ]
    if valid:
        latest = valid[-1]
        if (datetime.now(timezone.utc).date() - _point_date(latest)).days == 0:
            result.update({
                "inflow_btc": _num(latest, "exInBtc"),
                "outflow_btc": _num(latest, "exOutBtc"),
                "netflow_btc": _num(latest, "exNetBtc"),
                "observed_at": _date_text(latest),
                "partial": bool(latest.get("partial", False)),
            })
        last7 = valid[-7:]
        if len(last7) == 7 and _has_consecutive_days(last7) and (datetime.now(timezone.utc).date() - _point_date(last7[-1])).days == 0:
            result["inflow_ma7_btc"] = sum(_num(p, "exInBtc") for p in last7) / 7

    reserve_data = _kote_chart("exchange-reserve", include_partial=False)
    reserve = _latest_point(reserve_data, ["exReserveBtc"], 72)
    if reserve:
        result["reserve_btc"] = _num(reserve, "exReserveBtc")
        result["reserve_observed_at"] = _date_text(reserve)
        reserve_points = [
            p for p in _series(reserve_data)
            if _point_date(p) and _num(p, "exReserveBtc") is not None
        ]
        current_date = _point_date(reserve)
        target = current_date - timedelta(days=7)
        previous = next((p for p in reversed(reserve_points[:-1]) if _point_date(p) <= target), None)
        if previous:
            result["reserve_change_7d_btc"] = result["reserve_btc"] - _num(previous, "exReserveBtc")
    return result


def fetch_whale_metrics():
    result = {
        "tx_count_100_btc": None, "tx_volume_100_btc": None,
        "exchange_deposit_100_btc": None, "exchange_whale_ratio": None,
        "top10_inflow_btc": None, "total_inflow_btc": None,
        "observed_at": None, "source": "Kote Charts",
    }
    tx_data = _kote_chart("whale-tx-volume", include_partial=True)
    tx = _latest_point(tx_data, ["whaleCnt100", "whaleVol100"], 12)
    if tx:
        result["tx_count_100_btc"] = _num(tx, "whaleCnt100")
        result["tx_volume_100_btc"] = _num(tx, "whaleVol100")
        result["observed_at"] = _date_text(tx)

    deposit_data = _kote_chart("whale-to-exchange", include_partial=True)
    deposit = _latest_point(deposit_data, ["whaleToExBtc"], 12)
    if deposit:
        result["exchange_deposit_100_btc"] = _num(deposit, "whaleToExBtc")
        result["deposit_observed_at"] = _date_text(deposit)

    ratio_data = _kote_chart("exchange-whale-ratio", include_partial=True)
    ratio = _latest_point(ratio_data, ["whaleRatio", "exInBtc", "exTop10InBtc"], 12)
    if ratio:
        result["exchange_whale_ratio"] = _num(ratio, "whaleRatio")
        result["total_inflow_btc"] = _num(ratio, "exInBtc")
        result["top10_inflow_btc"] = _num(ratio, "exTop10InBtc")
        result["ratio_observed_at"] = _date_text(ratio)
    return result


def fetch_miner_metrics():
    result = {
        "inflow_btc": None, "outflow_btc": None, "netflow_btc": None,
        "reserve_btc": None, "observed_at": None, "source": "Kote Charts",
    }
    data = _kote_chart("miner-flows", include_partial=True)
    point = _latest_point(data, ["minerInBtc", "minerOutBtc", "minerNetBtc", "minerReserveBtc"], 12)
    if point:
        result.update({
            "inflow_btc": _num(point, "minerInBtc"),
            "outflow_btc": _num(point, "minerOutBtc"),
            "netflow_btc": _num(point, "minerNetBtc"),
            "reserve_btc": _num(point, "minerReserveBtc"),
            "observed_at": _date_text(point),
            "partial": bool(point.get("partial", False)),
        })
    return result


def fetch_mvrv_sopr():
    result = {
        "mvrv_zscore": None, "sopr": None, "sopr_7d": None,
        "mvrv_date": None, "sopr_date": None, "source": "Kote Charts",
        "available": False,
    }
    mvrv_data = _kote_chart("mvrv-z-score", include_partial=False)
    mvrv = _latest_point(mvrv_data, ["mvrvZ"], 72)
    if mvrv:
        result["mvrv_zscore"] = _num(mvrv, "mvrvZ")
        result["mvrv_date"] = _date_text(mvrv)
    # Preserve the complete historical series for the BTC/USD × MVRV chart.
    # Keep only the fields consumed by the chart renderer.
    result["mvrv_series"] = [
        {"t": point.get("t"), "mvrvZ": _num(point, "mvrvZ")}
        for point in _series(mvrv_data)
        if isinstance(point, dict)
        and point.get("t") is not None
        and _num(point, "mvrvZ") is not None
    ]

    sopr_data = _kote_chart("sopr", include_partial=True)
    sopr_points = [
        p for p in _series(sopr_data)
        if _point_date(p) and _num(p, "sopr") is not None
    ]
    if sopr_points and (datetime.now(timezone.utc).date() - _point_date(sopr_points[-1])).days == 0:
        result["sopr"] = _num(sopr_points[-1], "sopr")
        result["sopr_date"] = _date_text(sopr_points[-1])
        last7 = sopr_points[-7:]
        if len(last7) == 7 and _has_consecutive_days(last7):
            result["sopr_7d"] = sum(_num(p, "sopr") for p in last7) / 7
    result["available"] = result["mvrv_zscore"] is not None or result["sopr"] is not None
    return result


def _aggregate_circulating(value):
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict):
        numeric = [float(v) for v in value.values() if isinstance(v, (int, float))]
        return sum(numeric) if numeric else None
    return None


def _timestamp_date(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc).date().isoformat()
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
        except ValueError:
            try:
                return datetime.strptime(value[:10], "%Y-%m-%d").date().isoformat()
            except ValueError:
                return None
    return None


def fetch_stablecoin_liquidity():
    result = {"total_usd": None, "change_30d_pct": None, "source": "DeFiLlama", "available": False, "date": None}
    try:
        series = _get_json(f"{LLAMA_BASE}/stablecoincharts/all")
        if not isinstance(series, list) or len(series) < 2:
            return result
        valid = [
            row for row in series
            if isinstance(row, dict)
            and _aggregate_circulating(row.get("totalCirculating")) is not None
            and _timestamp_date(row.get("date")) is not None
        ]
        if len(valid) < 2:
            return result
        latest = valid[-1]
        latest_date = _timestamp_date(latest.get("date"))
        latest_val = _aggregate_circulating(latest.get("totalCirculating"))
        latest_day = datetime.strptime(latest_date, "%Y-%m-%d").date()
        if (datetime.now(timezone.utc).date() - latest_day).days > 7:
            print(f"[ONCHAIN] Stablecoin data stale: latest observation {latest_date}")
            return result
        target = latest_day - timedelta(days=30)
        prior = min(valid[:-1], key=lambda row: abs(
            (datetime.strptime(_timestamp_date(row.get("date")), "%Y-%m-%d").date() - target).days
        ))
        prior_day = datetime.strptime(_timestamp_date(prior.get("date")), "%Y-%m-%d").date()
        prior_val = _aggregate_circulating(prior.get("totalCirculating"))
        result["total_usd"] = latest_val
        if prior_val and abs((prior_day - target).days) <= 3:
            result["change_30d_pct"] = (latest_val / prior_val - 1) * 100
        result["date"] = latest_date
        result["available"] = True
    except Exception as exc:
        print(f"[ONCHAIN] Stablecoin data indisponível: {exc}")
    return result


def collect_new_metrics():
    """Mantém compatibilidade com o snapshot consumido pelo orquestrador."""
    if not KOTE_KEY:
        print("[ONCHAIN] KOTE_API_KEY ausente: métricas Kote ficarão N/D.")
    return {
        "exchange_flows": fetch_exchange_metrics(),
        "whale_activity": fetch_whale_metrics(),
        "miner_activity": fetch_miner_metrics(),
        "valuation_profitability": fetch_mvrv_sopr(),
        "stablecoin_liquidity": fetch_stablecoin_liquidity(),
    }
