"""Build an expanded ETF universe and fetch close prices from iFinD.

This script intentionally uses a curated ETF seed list instead of relying on
iwencai discovery. The MVP needs stable close prices and essential profile
fields; iwencai may return fund share classes or link funds that are not
exchange-traded ETF tickers.

Environment variables:
    IFIND_USERNAME
    IFIND_PASSWORD

Outputs:
    data/cache/etf_universe_expanded.csv
    data/cache/etf_sample_prices.csv
"""

from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / "data" / "cache"
UNIVERSE_OUTPUT = CACHE_DIR / "etf_universe_expanded.csv"
PRICE_OUTPUT = CACHE_DIR / "etf_sample_prices.csv"
DEBUG_OUTPUT = CACHE_DIR / "ifind_seed_fetch_debug.txt"


SEED_ETFS: List[Dict[str, str]] = [
    # 稳健收息型
    {"code": "510880.SH", "name": "红利ETF", "category_level_1": "稳健收息型", "category_level_2": "红利", "portfolio_role": "防御仓位"},
    {"code": "515180.SH", "name": "红利低波ETF", "category_level_1": "稳健收息型", "category_level_2": "红利低波", "portfolio_role": "防御仓位"},
    {"code": "512800.SH", "name": "银行ETF", "category_level_1": "稳健收息型", "category_level_2": "银行", "portfolio_role": "防御仓位"},
    {"code": "512580.SH", "name": "环保ETF", "category_level_1": "稳健收息型", "category_level_2": "公用/环保", "portfolio_role": "防御仓位"},
    # 市场均衡型
    {"code": "510300.SH", "name": "沪深300ETF", "category_level_1": "市场均衡型", "category_level_2": "沪深300", "portfolio_role": "核心仓位"},
    {"code": "510050.SH", "name": "上证50ETF", "category_level_1": "市场均衡型", "category_level_2": "上证50", "portfolio_role": "核心仓位"},
    {"code": "510500.SH", "name": "中证500ETF", "category_level_1": "市场均衡型", "category_level_2": "中证500", "portfolio_role": "核心仓位"},
    {"code": "512100.SH", "name": "中证1000ETF", "category_level_1": "市场均衡型", "category_level_2": "中证1000", "portfolio_role": "核心仓位"},
    {"code": "159915.SZ", "name": "创业板ETF", "category_level_1": "市场均衡型", "category_level_2": "创业板", "portfolio_role": "核心仓位"},
    {"code": "588000.SH", "name": "科创50ETF", "category_level_1": "市场均衡型", "category_level_2": "科创50", "portfolio_role": "核心仓位"},
    # 科技成长进攻型
    {"code": "512480.SH", "name": "半导体ETF", "category_level_1": "科技成长进攻型", "category_level_2": "半导体", "portfolio_role": "卫星进攻仓位"},
    {"code": "515000.SH", "name": "科技ETF", "category_level_1": "科技成长进攻型", "category_level_2": "科技", "portfolio_role": "卫星进攻仓位"},
    {"code": "515790.SH", "name": "光伏ETF", "category_level_1": "科技成长进攻型", "category_level_2": "新能源/光伏", "portfolio_role": "卫星进攻仓位"},
    {"code": "516160.SH", "name": "新能源ETF", "category_level_1": "科技成长进攻型", "category_level_2": "新能源", "portfolio_role": "卫星进攻仓位"},
    {"code": "512660.SH", "name": "军工ETF", "category_level_1": "科技成长进攻型", "category_level_2": "军工", "portfolio_role": "卫星进攻仓位"},
    # 资源周期进攻型
    {"code": "512400.SH", "name": "有色金属ETF", "category_level_1": "资源周期进攻型", "category_level_2": "有色金属", "portfolio_role": "卫星进攻仓位"},
    {"code": "515220.SH", "name": "煤炭ETF", "category_level_1": "资源周期进攻型", "category_level_2": "煤炭", "portfolio_role": "卫星进攻仓位"},
    {"code": "159930.SZ", "name": "能源ETF", "category_level_1": "资源周期进攻型", "category_level_2": "能源", "portfolio_role": "卫星进攻仓位"},
    {"code": "518880.SH", "name": "黄金ETF", "category_level_1": "资源周期进攻型", "category_level_2": "黄金", "portfolio_role": "卫星进攻仓位"},
    {"code": "516020.SH", "name": "化工ETF", "category_level_1": "资源周期进攻型", "category_level_2": "化工", "portfolio_role": "卫星进攻仓位"},
    # 消费医药配置型
    {"code": "510150.SH", "name": "消费ETF", "category_level_1": "消费医药配置型", "category_level_2": "消费", "portfolio_role": "配置型卫星仓位"},
    {"code": "512690.SH", "name": "酒ETF", "category_level_1": "消费医药配置型", "category_level_2": "食品饮料", "portfolio_role": "配置型卫星仓位"},
    {"code": "512010.SH", "name": "医药ETF", "category_level_1": "消费医药配置型", "category_level_2": "医药", "portfolio_role": "配置型卫星仓位"},
    {"code": "512170.SH", "name": "医疗ETF", "category_level_1": "消费医药配置型", "category_level_2": "医疗", "portfolio_role": "配置型卫星仓位"},
    {"code": "159996.SZ", "name": "家电ETF", "category_level_1": "消费医药配置型", "category_level_2": "家电", "portfolio_role": "配置型卫星仓位"},
    # 防御避险型
    {"code": "511010.SH", "name": "国债ETF", "category_level_1": "防御避险型", "category_level_2": "国债", "portfolio_role": "防御仓位"},
    {"code": "511260.SH", "name": "十年国债ETF", "category_level_1": "防御避险型", "category_level_2": "国债", "portfolio_role": "防御仓位"},
    {"code": "511360.SH", "name": "短债ETF", "category_level_1": "防御避险型", "category_level_2": "短债", "portfolio_role": "防御仓位"},
    {"code": "511880.SH", "name": "银华日利ETF", "category_level_1": "防御避险型", "category_level_2": "货币", "portfolio_role": "防御仓位"},
    {"code": "518880.SH", "name": "黄金ETF", "category_level_1": "防御避险型", "category_level_2": "黄金", "portfolio_role": "防御仓位"},
    # 海外配置型
    {"code": "513100.SH", "name": "纳指ETF", "category_level_1": "海外配置型", "category_level_2": "纳指100", "portfolio_role": "分散配置仓位"},
    {"code": "513500.SH", "name": "标普500ETF", "category_level_1": "海外配置型", "category_level_2": "标普500", "portfolio_role": "分散配置仓位"},
    {"code": "513180.SH", "name": "恒生科技ETF", "category_level_1": "海外配置型", "category_level_2": "恒生科技", "portfolio_role": "分散配置仓位"},
    {"code": "159920.SZ", "name": "恒生ETF", "category_level_1": "海外配置型", "category_level_2": "恒生指数", "portfolio_role": "分散配置仓位"},
    {"code": "513050.SH", "name": "中概互联网ETF", "category_level_1": "海外配置型", "category_level_2": "港股互联网", "portfolio_role": "分散配置仓位"},
    {"code": "513520.SH", "name": "日经ETF", "category_level_1": "海外配置型", "category_level_2": "日经", "portfolio_role": "分散配置仓位"},
]


def require_credentials() -> Tuple[str, str]:
    username = os.environ.get("IFIND_USERNAME")
    password = os.environ.get("IFIND_PASSWORD")
    if not username or not password:
        raise RuntimeError("Missing IFIND_USERNAME or IFIND_PASSWORD.")
    return username, password


def import_ifind() -> Any:
    try:
        import iFinDPy as ifind
    except ImportError as exc:
        raise RuntimeError("iFinDPy is not installed. Run: python -m pip install iFinDAPI") from exc
    return ifind


def ensure_ok(result: Any, action: str) -> None:
    error_code = getattr(result, "errorcode", result)
    if error_code != 0:
        raise RuntimeError(f"{action} failed, errorcode={error_code}, result={result!r}")


def result_to_frame(result: Any) -> pd.DataFrame:
    if isinstance(result, pd.DataFrame):
        return result
    data = getattr(result, "data", None)
    if isinstance(data, pd.DataFrame):
        return data
    if isinstance(data, list):
        return pd.DataFrame(data)
    if isinstance(data, dict):
        return pd.DataFrame(data)
    return pd.DataFrame()


def normalize_price_frame(df: pd.DataFrame, code: str) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    out = df.copy()
    out = out.rename(columns={column: str(column).lower() for column in out.columns})
    date_col = next((column for column in ["time", "date", "datetime", "trade_date", "ths_tradedate_stock"] if column in out.columns), None)
    close_col = next((column for column in ["close", "ths_close_price_stock", "closeprice", "收盘价"] if column in out.columns), None)
    if date_col is None:
        date_col = out.columns[0]
    if close_col is None:
        numeric_cols = [column for column in out.columns if pd.to_numeric(out[column], errors="coerce").notna().any()]
        close_col = numeric_cols[-1] if numeric_cols else None
    if close_col is None:
        return pd.DataFrame()
    prices = pd.DataFrame(
        {
            "code": code,
            "date": pd.to_datetime(out[date_col], errors="coerce"),
            "close": pd.to_numeric(out[close_col], errors="coerce"),
        }
    )
    return prices.dropna(subset=["date", "close"]).sort_values("date")


def fetch_close_prices(ifind: Any, codes: Iterable[str], days: int = 365) -> pd.DataFrame:
    start = (date.today() - timedelta(days=days)).strftime("%Y-%m-%d")
    end = date.today().strftime("%Y-%m-%d")
    frames: List[pd.DataFrame] = []
    debug_lines: List[str] = []
    for code in codes:
        try:
            result = ifind.THS_HQ(code, "open,high,low,close", "Currency:MHB,fill:Omit", start, end)
            frame = normalize_price_frame(result_to_frame(result), code)
            debug_lines.append(f"{code}: rows={len(frame)}")
            if not frame.empty:
                frames.append(frame)
        except Exception as exc:
            debug_lines.append(f"{code}: ERROR={exc}")
            print(f"WARN: failed to fetch close prices for {code}: {exc}", file=sys.stderr)
    DEBUG_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    DEBUG_OUTPUT.write_text("\n".join(debug_lines), encoding="utf-8")
    if not frames:
        raise RuntimeError("No close price rows returned by iFinD THS_HQ.")
    return pd.concat(frames, ignore_index=True)


def build_universe() -> pd.DataFrame:
    universe = pd.DataFrame(SEED_ETFS)
    universe = universe.drop_duplicates(subset=["code", "category_level_1"]).reset_index(drop=True)
    universe["category"] = universe["category_level_1"]
    universe["source"] = "curated_seed"
    return universe


def main() -> int:
    username, password = require_credentials()
    ifind = import_ifind()
    login_result = ifind.THS_iFinDLogin(username, password)
    ensure_ok(login_result, "iFinD login")

    try:
        universe = build_universe()
        prices = fetch_close_prices(ifind, universe["code"].drop_duplicates())
    finally:
        if hasattr(ifind, "THS_iFinDLogout"):
            ifind.THS_iFinDLogout()

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    universe.to_csv(UNIVERSE_OUTPUT, index=False, encoding="utf-8-sig")
    prices.to_csv(PRICE_OUTPUT, index=False, encoding="utf-8-sig")

    print(f"Saved {len(universe)} ETF profile rows to {UNIVERSE_OUTPUT}")
    print(f"Saved {len(prices)} close price rows to {PRICE_OUTPUT}")
    print(universe.groupby("category_level_1").size().to_string())
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
