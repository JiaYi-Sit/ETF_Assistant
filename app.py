"""ETF investment assistant demo v2.

Run with:
    streamlit run app.py --browser.gatherUsageStats false
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd
import plotly.express as px
import requests
import streamlit as st


BASE_DIR = Path(__file__).resolve().parent
EXCEL_PATH = BASE_DIR / "上证ETF(1).xlsx"
CACHE_DIR = BASE_DIR / "data" / "cache"
PROFILE_CACHE = CACHE_DIR / "etf_sample_profile.csv"
PRICE_CACHE = CACHE_DIR / "etf_sample_prices.csv"
EXPANDED_UNIVERSE_CACHE = CACHE_DIR / "etf_universe_expanded.csv"
SAMPLE_SIZE = 10

DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash")


HELP_TEXT = {
    "宽基": "宽基ETF通常跟踪沪深300、上证50、中证500这类大盘或综合指数，买的是一篮子股票，更适合作为长期配置的核心仓位。",
    "红利": "红利ETF偏向高分红、现金流较稳定的公司，常被保守投资者关注，但也会受利率、周期和行业集中影响。",
    "行业主题": "行业主题ETF集中投向某个行业或主题，例如消费、金融、半导体。机会更集中，波动和回撤通常也更大。",
    "回撤": "回撤可以理解为从阶段高点跌下来多少。比如最大回撤-30%，意味着过去某段时间里最高点买入会一度亏约30%。",
    "波动率": "波动率衡量价格上下震荡的剧烈程度。波动率高不等于一定不好，但更考验持有耐心和仓位控制。",
    "费率": "费率是长期持有时持续付出的管理费、托管费。单年看不大，但多年复利下来会影响实际收益。",
    "规模": "规模越大通常流动性和稳定性更好。规模很小的ETF要额外关注成交不活跃或清盘风险。",
    "流动性": "流动性指买卖是否方便、价差是否大。流动性差时，买入或卖出可能付出额外隐性成本。",
}


@dataclass
class UserProfile:
    experience: str
    risk_level: str
    horizon: str
    goal: str
    preference: str
    amount: float
    scope: str = "先从国内市场开始"


@dataclass
class DomainRecommendation:
    name: str
    match_score: float
    role: str
    plain_intro: str
    suitable_for: str
    return_source: str
    key_risks: str
    common_mistake: str
    category_keywords: Tuple[str, ...]
    risk_hint: str
    system_label: str


DOMAIN_LIBRARY: Dict[str, DomainRecommendation] = {
    "稳健收息型": DomainRecommendation(
        name="稳健收息型",
        match_score=0,
        role="防御型底仓",
        plain_intro="更关注分红、现金流和相对低波动，目标是让组合没那么颠簸。",
        suitable_for="适合保守型、新手、重视分红或希望降低组合波动的投资者。",
        return_source="主要来自股息、低估值修复和相对稳定的企业盈利。",
        key_risks="不是保本产品，成长风格强势时可能跑输，部分红利资产也会受行业周期影响。",
        common_mistake="把高股息率直接理解成高收益，忽略股价下跌可能抵消分红。",
        category_keywords=("红利", "低波", "高股息", "银行", "公用", "金融", "价值"),
        risk_hint="适合做防御或稳健底仓，但仍要看估值、行业集中和分红可持续性。",
        system_label="稳健收息",
    ),
    "市场均衡型": DomainRecommendation(
        name="市场均衡型",
        match_score=0,
        role="核心仓位",
        plain_intro="用代表性宽基指数作为组合底座，不把胜负押在单一行业上。",
        suitable_for="适合长期配置、想跟随市场整体表现、希望先建立核心仓位的投资者。",
        return_source="主要来自市场整体增长、指数成分股盈利改善和估值修复。",
        key_risks="仍承担股票市场系统性风险，中小盘和成长宽基波动可能明显高于大盘蓝筹。",
        common_mistake="以为宽基就不会大跌，或只根据短期排名在不同宽基之间频繁切换。",
        category_keywords=("沪深300", "上证50", "中证A500", "中证500", "中证1000", "创业板", "科创50", "国企", "宽基", "核心"),
        risk_hint="更适合作为核心仓位，但仍要接受股票市场整体回撤。",
        system_label="市场底座",
    ),
    "科技成长进攻型": DomainRecommendation(
        name="科技成长进攻型",
        match_score=0,
        role="卫星仓位",
        plain_intro="集中捕捉产业趋势，弹性更高，但价格波动和估值波动也更明显。",
        suitable_for="适合高风险偏好、理解行业周期、愿意小仓位参与成长机会的投资者。",
        return_source="主要来自技术进步、产业景气、盈利增长预期、估值扩张和政策支持。",
        key_risks="波动率高，最大回撤可能较大，估值容易过热，不适合重仓单一方向。",
        common_mistake="因为概念热或近期涨幅高就追入，却没有仓位上限和退出纪律。",
        category_keywords=("半导体", "芯片", "人工智能", "机器人", "云计算", "信创", "新能源", "创新药", "军工", "科技"),
        risk_hint="适合作为进攻型卫星仓位，不建议作为全部仓位。",
        system_label="高弹性成长",
    ),
    "资源周期进攻型": DomainRecommendation(
        name="资源周期进攻型",
        match_score=0,
        role="卫星进攻仓位",
        plain_intro="围绕商品价格、供需周期和通胀预期寻找机会，周期属性很强。",
        suitable_for="适合能理解商品周期和宏观变量、愿意接受快速涨跌的投资者。",
        return_source="主要来自大宗商品价格、库存周期、美元指数、实际利率和供给约束。",
        key_risks="商品价格反转时可能快速下跌，传统行业不等于低风险。",
        common_mistake="看到低估值就认为安全，却忽略周期下行时盈利可能同步下滑。",
        category_keywords=("有色", "稀土", "煤炭", "石油", "化工", "钢铁", "黄金", "资源", "周期"),
        risk_hint="适合作为周期弹性资产，仓位不宜过度集中。",
        system_label="周期弹性",
    ),
    "消费医药配置型": DomainRecommendation(
        name="消费医药配置型",
        match_score=0,
        role="配置型卫星仓位",
        plain_intro="配置长期需求行业，兼具一定成长性和防御性。",
        suitable_for="适合希望关注长期消费、医疗需求，但不想纯押科技周期的投资者。",
        return_source="主要来自居民消费、医疗需求、品牌力、产品创新和盈利改善。",
        key_risks="医药受政策影响较大，消费受收入预期和经济周期影响，也可能估值过高。",
        common_mistake="把消费医药简单理解成稳定行业，忽略估值和政策变化。",
        category_keywords=("消费", "食品饮料", "医药", "医疗", "家电", "养殖"),
        risk_hint="可作为长期配置观察方向，但需要同时看估值和政策环境。",
        system_label="长期需求",
    ),
    "防御避险型": DomainRecommendation(
        name="防御避险型",
        match_score=0,
        role="防御仓位",
        plain_intro="目标是降低组合波动，承担现金管理或避险功能。",
        suitable_for="适合短期限、低风险偏好或希望降低组合波动的投资者。",
        return_source="主要来自票息、利率变化、避险情绪或现金管理收益。",
        key_risks="债券ETF受利率变化影响，黄金ETF受美元、实际利率和避险情绪影响。",
        common_mistake="把防御资产理解成不会亏损，忽略利率和商品价格波动。",
        category_keywords=("债", "国债", "政金债", "短债", "货币", "黄金", "避险"),
        risk_hint="适合降低组合波动，但防御不等于保本。",
        system_label="防御避险",
    ),
    "海外配置型": DomainRecommendation(
        name="海外配置型",
        match_score=0,
        role="分散配置仓位",
        plain_intro="通过海外或港股资产分散单一市场风险。",
        suitable_for="适合希望加入港股、美股或全球资产，接受汇率和跨市场风险的投资者。",
        return_source="主要来自海外市场增长、汇率变化、全球行业龙头表现和区域估值修复。",
        key_risks="可能存在汇率风险、QDII溢价风险和交易时间差异，港股波动不一定低。",
        common_mistake="只看海外指数长期收益，忽略汇率、溢价和不同市场交易制度。",
        category_keywords=("纳指", "标普", "恒生", "港股", "日经", "海外", "QDII", "美股"),
        risk_hint="适合分散市场风险，但需要关注汇率和溢价。",
        system_label="海外分散",
    ),
}


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    mapping = {
        "证券代码": "code",
        "证券名称": "name",
        "基金类型": "fund_type",
        "单位净值\n[交易日期] 最新[单位]元": "nav",
        "基金份额\n[交易日期] 最新\n[单位]  份": "shares",
        "投资风格\n[年度] 2023\n[报告期] 中报": "style",
        "基金管理人": "manager",
        "基金托管人": "custodian",
        "管理费率[单位]%": "management_fee",
        "托管费率[单位]%": "custody_fee",
        "基金经理(现任)": "fund_manager",
        "基金存续期[单位]年": "duration_years",
        "基金成立日": "inception_date",
        "基金到期日": "maturity_date",
    }
    return df.rename(columns=mapping)


def parse_inception(value: Any) -> Optional[pd.Timestamp]:
    if pd.isna(value):
        return None
    text = str(value).split(".")[0].strip()
    if len(text) != 8:
        return None
    parsed = pd.to_datetime(text, format="%Y%m%d", errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed


def classify_etf_detail(row: pd.Series) -> Dict[str, str]:
    text = f"{row.get('name', '')} {row.get('style', '')}"
    rules = [
        ("防御避险型", "黄金", "防御仓位", ["黄金"]),
        ("防御避险型", "债券/货币", "防御仓位", ["国债", "政金债", "短债", "债", "货币"]),
        ("海外配置型", "海外/港股", "分散配置仓位", ["纳指", "标普", "恒生", "港股", "日经", "海外", "QDII"]),
        ("科技成长进攻型", "科技成长", "卫星进攻仓位", ["半导体", "芯片", "人工智能", "机器人", "云计算", "信创", "新能源", "创新药", "军工", "科技"]),
        ("资源周期进攻型", "资源周期", "卫星进攻仓位", ["有色", "稀土", "煤炭", "石油", "化工", "钢铁", "资源"]),
        ("消费医药配置型", "消费医药", "配置型卫星仓位", ["消费", "食品饮料", "医药", "医疗", "家电", "养殖"]),
        ("稳健收息型", "红利/金融", "防御型底仓", ["红利", "低波", "高股息", "银行", "金融", "公用", "价值"]),
        ("市场均衡型", "宽基指数", "核心仓位", ["沪深300", "上证50", "中证A500", "中证500", "中证1000", "创业板", "科创50", "国企"]),
    ]
    for level_1, level_2, role, keywords in rules:
        if any(key in text for key in keywords):
            return {
                "category_level_1": level_1,
                "category_level_2": level_2,
                "portfolio_role": role,
                "category": level_1,
            }
    return {
        "category_level_1": "市场均衡型",
        "category_level_2": "其他宽基/待确认",
        "portfolio_role": "核心仓位",
        "category": "市场均衡型",
    }


def classify_etf(row: pd.Series) -> str:
    return classify_etf_detail(row)["category"]


def apply_etf_classification(df: pd.DataFrame) -> pd.DataFrame:
    classified = pd.DataFrame([classify_etf_detail(row) for _, row in df.iterrows()])
    for column in classified.columns:
        df[column] = classified[column].values
    return df


def load_profile_from_excel() -> pd.DataFrame:
    df = pd.read_excel(EXCEL_PATH).head(SAMPLE_SIZE)
    df = normalize_columns(df)
    keep = [
        "code",
        "name",
        "fund_type",
        "nav",
        "shares",
        "style",
        "manager",
        "custodian",
        "management_fee",
        "custody_fee",
        "fund_manager",
        "inception_date",
    ]
    df = df[keep].copy()
    df["inception"] = df["inception_date"].apply(parse_inception)
    df["age_years"] = df["inception"].apply(
        lambda x: np.nan if x is None else max((pd.Timestamp.today() - x).days / 365.25, 0)
    )
    df["total_fee"] = pd.to_numeric(df["management_fee"], errors="coerce").fillna(0) + pd.to_numeric(
        df["custody_fee"], errors="coerce"
    ).fillna(0)
    df["scale_proxy"] = pd.to_numeric(df["nav"], errors="coerce") * pd.to_numeric(df["shares"], errors="coerce")
    df = apply_etf_classification(df)
    return df


def load_or_create_profile(refresh: bool = False) -> pd.DataFrame:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if EXPANDED_UNIVERSE_CACHE.exists() and not refresh:
        df = pd.read_csv(EXPANDED_UNIVERSE_CACHE)
        return enrich_profile_columns(df)
    if PROFILE_CACHE.exists() and not refresh:
        df = pd.read_csv(PROFILE_CACHE)
        if "inception" in df.columns:
            df["inception"] = pd.to_datetime(df["inception"], errors="coerce")
        required = {"category", "category_level_1", "category_level_2", "portfolio_role"}
        if not required.issubset(df.columns):
            df = apply_etf_classification(df)
        return df
    df = load_profile_from_excel()
    df.to_csv(PROFILE_CACHE, index=False, encoding="utf-8-sig")
    return df


def enrich_profile_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    defaults = {
        "fund_type": "",
        "nav": np.nan,
        "shares": np.nan,
        "style": "",
        "manager": "",
        "custodian": "",
        "management_fee": np.nan,
        "custody_fee": np.nan,
        "fund_manager": "",
        "inception_date": np.nan,
        "inception": pd.NaT,
        "age_years": np.nan,
        "total_fee": np.nan,
        "scale_proxy": np.nan,
        "category": "",
        "category_level_1": "",
        "category_level_2": "",
        "portfolio_role": "",
    }
    for column, default in defaults.items():
        if column not in out.columns:
            out[column] = default
    missing_class = out["category_level_1"].fillna("").eq("")
    if missing_class.any():
        classified = pd.DataFrame([classify_etf_detail(row) for _, row in out[missing_class].iterrows()])
        for column in ["category", "category_level_1", "category_level_2", "portfolio_role"]:
            out.loc[missing_class, column] = classified[column].values
    return out


def import_ifind() -> Any:
    try:
        import iFinDPy as ifind
    except ImportError:
        return None
    return ifind


def credentials_available() -> bool:
    return bool(os.environ.get("IFIND_USERNAME") and os.environ.get("IFIND_PASSWORD"))


def ensure_success(result: Any, action: str) -> None:
    error_code = getattr(result, "errorcode", result)
    if error_code != 0:
        raise RuntimeError(f"{action} failed: errorcode={error_code}")


def extract_ifind_dataframe(result: Any) -> pd.DataFrame:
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
        return df
    out = df.copy()
    out = out.rename(columns={col: str(col).lower() for col in out.columns})

    date_candidates = ["time", "date", "datetime", "trade_date", "ths_tradedate_stock"]
    close_candidates = ["close", "ths_close_price_stock", "closeprice", "收盘价"]
    date_col = next((col for col in date_candidates if col in out.columns), None)
    close_col = next((col for col in close_candidates if col in out.columns), None)

    if date_col is None:
        date_col = out.columns[0]
    if close_col is None:
        numeric_cols = [col for col in out.columns if pd.to_numeric(out[col], errors="coerce").notna().any()]
        close_col = numeric_cols[-1] if numeric_cols else None
    if close_col is None:
        return pd.DataFrame()

    result = pd.DataFrame(
        {
            "code": code,
            "date": pd.to_datetime(out[date_col], errors="coerce"),
            "close": pd.to_numeric(out[close_col], errors="coerce"),
        }
    )
    return result.dropna(subset=["date", "close"]).sort_values("date")


def fetch_prices_from_ifind(codes: Iterable[str]) -> Tuple[pd.DataFrame, Optional[str]]:
    if not credentials_available():
        return pd.DataFrame(), "未设置 IFIND_USERNAME 或 IFIND_PASSWORD，暂未调用 iFinD。"
    ifind = import_ifind()
    if ifind is None:
        return pd.DataFrame(), "当前 Python 环境未安装 iFinDPy。"

    username = os.environ["IFIND_USERNAME"]
    password = os.environ["IFIND_PASSWORD"]
    start = (date.today() - timedelta(days=365)).strftime("%Y-%m-%d")
    end = date.today().strftime("%Y-%m-%d")
    frames: List[pd.DataFrame] = []

    try:
        login_result = ifind.THS_iFinDLogin(username, password)
        ensure_success(login_result, "iFinD login")
        for code in codes:
            result = ifind.THS_HQ(code, "open,high,low,close", "Currency:MHB,fill:Omit", start, end)
            frame = normalize_price_frame(extract_ifind_dataframe(result), code)
            if not frame.empty:
                frames.append(frame)
    except Exception as exc:
        return pd.DataFrame(), f"iFinD 拉取失败：{exc}"
    finally:
        if hasattr(ifind, "THS_iFinDLogout"):
            try:
                ifind.THS_iFinDLogout()
            except Exception:
                pass

    if not frames:
        return pd.DataFrame(), "iFinD 未返回可用行情数据。"
    prices = pd.concat(frames, ignore_index=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    prices.to_csv(PRICE_CACHE, index=False, encoding="utf-8-sig")
    return prices, None


def load_prices(codes: Iterable[str], refresh: bool = False) -> Tuple[pd.DataFrame, Optional[str]]:
    requested_codes = {str(code) for code in codes}
    if PRICE_CACHE.exists() and not refresh:
        prices = pd.read_csv(PRICE_CACHE)
        prices["date"] = pd.to_datetime(prices["date"], errors="coerce")
        cached_codes = set(prices["code"].astype(str).unique()) if "code" in prices.columns else set()
        missing_count = len(requested_codes - cached_codes)
        if missing_count:
            return prices, f"行情缓存缺少 {missing_count} 只ETF。需要补齐时，请设置 iFinD 环境变量后点击“重新拉取 iFinD 行情”。"
        return prices, None
    return fetch_prices_from_ifind(codes)


def max_drawdown(close: pd.Series) -> float:
    close = close.dropna()
    if close.empty:
        return np.nan
    drawdown = close / close.cummax() - 1
    return float(drawdown.min())


def annual_volatility(close: pd.Series) -> float:
    returns = close.pct_change().dropna()
    if returns.empty:
        return np.nan
    return float(returns.std() * np.sqrt(252))


def one_year_return(close: pd.Series) -> float:
    close = close.dropna()
    if len(close) < 2:
        return np.nan
    return float(close.iloc[-1] / close.iloc[0] - 1)


def trailing_return(frame: pd.DataFrame, days: int) -> float:
    if frame.empty:
        return np.nan
    ordered = frame.dropna(subset=["date", "close"]).sort_values("date")
    if len(ordered) < 2:
        return np.nan
    end_date = ordered["date"].max()
    start_cutoff = end_date - pd.Timedelta(days=days)
    window = ordered[ordered["date"] >= start_cutoff]
    if len(window) < 2:
        return np.nan
    return float(window["close"].iloc[-1] / window["close"].iloc[0] - 1)


def add_metrics(profile: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    df = profile.copy()
    metric_rows = []
    for code in df["code"]:
        price_frame = prices.loc[prices["code"] == code, ["date", "close"]].copy() if not prices.empty else pd.DataFrame()
        close = price_frame["close"] if not price_frame.empty else pd.Series(dtype=float)
        metric_rows.append(
            {
                "code": code,
                "return_1m": trailing_return(price_frame, 30),
                "return_3m": trailing_return(price_frame, 90),
                "return_6m": trailing_return(price_frame, 180),
                "max_drawdown": max_drawdown(close),
                "volatility": annual_volatility(close),
                "one_year_return": one_year_return(close),
                "price_points": int(close.dropna().shape[0]),
            }
        )
    df = df.merge(pd.DataFrame(metric_rows), on="code", how="left")
    scores = pd.DataFrame([score_etf(row) for _, row in df.iterrows()])
    return pd.concat([df.reset_index(drop=True), scores], axis=1)


def score_size(scale: float) -> float:
    if pd.isna(scale):
        return 8
    if scale >= 50_000_000_000:
        return 25
    if scale >= 10_000_000_000:
        return 22
    if scale >= 1_000_000_000:
        return 16
    if scale >= 100_000_000:
        return 9
    return 4


def score_fee(total_fee: float) -> float:
    if pd.isna(total_fee):
        return 8
    if total_fee <= 0.20:
        return 20
    if total_fee <= 0.30:
        return 17
    if total_fee <= 0.60:
        return 12
    if total_fee <= 1.00:
        return 7
    return 3


def score_age(age: float) -> float:
    if pd.isna(age):
        return 6
    if age >= 5:
        return 20
    if age >= 3:
        return 16
    if age >= 1:
        return 10
    if age >= 0.5:
        return 6
    return 3


def score_risk(drawdown: float, volatility: float) -> float:
    if pd.isna(drawdown) or pd.isna(volatility):
        return 8
    score = 20
    if drawdown < -0.35:
        score -= 8
    elif drawdown < -0.25:
        score -= 5
    elif drawdown < -0.15:
        score -= 2
    if volatility > 0.35:
        score -= 7
    elif volatility > 0.25:
        score -= 4
    elif volatility > 0.18:
        score -= 2
    return max(score, 3)


def score_data(points: int, static_missing: int) -> float:
    score = 15
    if points < 120:
        score -= 6
    elif points < 220:
        score -= 3
    score -= min(static_missing * 2, 6)
    return max(score, 3)


def score_etf(row: pd.Series) -> Dict[str, float]:
    static_cols = ["nav", "shares", "management_fee", "custody_fee", "inception"]
    static_missing = sum(pd.isna(row.get(col)) for col in static_cols)
    size = score_size(row.get("scale_proxy"))
    fee = score_fee(row.get("total_fee"))
    age = score_age(row.get("age_years"))
    risk = score_risk(row.get("max_drawdown"), row.get("volatility"))
    data = score_data(int(row.get("price_points", 0) or 0), static_missing)
    return {
        "quality_score": round(size + fee + age + risk + data, 1),
        "size_score": size,
        "fee_score": fee,
        "age_score": age,
        "risk_score": risk,
        "data_score": data,
    }


def infer_risk_level(risk_answer: str, experience: str, horizon: str) -> str:
    if "不确定" in risk_answer:
        if experience == "我是新手" or horizon == "1年以内":
            return "低风险"
        return "中风险"
    if "不太能接受" in risk_answer:
        return "低风险"
    if "阶段性波动" in risk_answer:
        return "中风险"
    return "高风险"


def recommend_domains(user: UserProfile) -> List[DomainRecommendation]:
    scores = {name: 40.0 for name in DOMAIN_LIBRARY}

    if user.risk_level == "低风险":
        scores["稳健收息型"] += 26
        scores["防御避险型"] += 22
        scores["市场均衡型"] += 16
        scores["科技成长进攻型"] -= 18
        scores["资源周期进攻型"] -= 14
    elif user.risk_level == "中风险":
        scores["市场均衡型"] += 22
        scores["消费医药配置型"] += 12
        scores["稳健收息型"] += 10
        scores["海外配置型"] += 6
    else:
        scores["科技成长进攻型"] += 24
        scores["资源周期进攻型"] += 18
        scores["消费医药配置型"] += 8
        scores["市场均衡型"] += 6

    if user.experience == "我是新手":
        scores["市场均衡型"] += 16
        scores["稳健收息型"] += 12
        scores["防御避险型"] += 8
        scores["科技成长进攻型"] -= 8
        scores["资源周期进攻型"] -= 6
    if user.horizon == "1年以内":
        scores["防御避险型"] += 20
        scores["稳健收息型"] += 12
        scores["科技成长进攻型"] -= 16
        scores["资源周期进攻型"] -= 12
        scores["海外配置型"] -= 6
    elif user.horizon == "1-3年":
        scores["市场均衡型"] += 10
        scores["消费医药配置型"] += 8
    elif user.horizon == "3年以上":
        scores["市场均衡型"] += 14
        scores["消费医药配置型"] += 8
        scores["海外配置型"] += 8
        scores["科技成长进攻型"] += 5

    if user.goal == "希望稳一点，少一些大起大落":
        scores["稳健收息型"] += 22
        scores["防御避险型"] += 16
        scores["科技成长进攻型"] -= 10
    elif user.goal == "长期配置，慢慢积累":
        scores["市场均衡型"] += 22
        scores["海外配置型"] += 8
    elif user.goal == "想抓住某些行业机会":
        scores["科技成长进攻型"] += 18
        scores["资源周期进攻型"] += 12
        scores["消费医药配置型"] += 8
    elif user.goal == "稳健收息":
        scores["稳健收息型"] += 24
    elif user.goal == "捕捉周期和资源品机会":
        scores["资源周期进攻型"] += 24
    elif user.goal == "分散资产配置":
        scores["海外配置型"] += 18
        scores["防御避险型"] += 10
        scores["市场均衡型"] += 8

    if user.preference == "我想先要一个稳一点的底座":
        scores["市场均衡型"] += 16
    elif user.preference == "我更关注分红和稳健":
        scores["稳健收息型"] += 16
        scores["防御避险型"] += 8
    elif user.preference == "我想了解行业主题机会":
        scores["科技成长进攻型"] += 12
        scores["资源周期进攻型"] += 8
    elif user.preference == "我想看看消费医药这类长期需求":
        scores["消费医药配置型"] += 16

    scope = getattr(user, "scope", "先从国内市场开始")
    if scope == "可以加入港股机会":
        scores["海外配置型"] += 10
    elif scope == "可以加入美股/海外市场":
        scores["海外配置型"] += 18
    elif scope == "希望系统帮我自动分散配置":
        scores["市场均衡型"] += 8
        scores["稳健收息型"] += 6
        scores["防御避险型"] += 6
        scores["海外配置型"] += 10
    elif scope == "我不确定，请先解释差异":
        scores["市场均衡型"] += 10
        scores["稳健收息型"] += 8

    result = []
    for name, base in DOMAIN_LIBRARY.items():
        item = DomainRecommendation(**{**base.__dict__, "match_score": round(scores[name], 1)})
        result.append(item)
    return sorted(result, key=lambda item: item.match_score, reverse=True)


def etf_matches_domain(row: pd.Series, domain: DomainRecommendation) -> bool:
    text = f"{row.get('name', '')} {row.get('style', '')} {row.get('category', '')} {row.get('category_level_1', '')} {row.get('category_level_2', '')}"
    return any(keyword in text for keyword in domain.category_keywords)


def safe_metric(value: Any, default: float = 0.0) -> float:
    if pd.isna(value):
        return default
    return float(value)


def candidate_score(row: pd.Series, user: UserProfile, domain: DomainRecommendation, sort_mode: str = "性价比优先") -> float:
    score = float(row["quality_score"])
    if etf_matches_domain(row, domain):
        score += 18
    if user.risk_level == "低风险":
        if row.get("total_fee", 99) <= 0.20:
            score += 8
        if pd.notna(row.get("max_drawdown")) and row.get("max_drawdown") < -0.25:
            score -= 12
        if pd.notna(row.get("volatility")) and row.get("volatility") > 0.25:
            score -= 10
        if "进攻" in str(row.get("category_level_1", "")):
            score -= 6
    elif user.risk_level == "高风险" and "进攻" in str(row.get("category_level_1", "")):
        score += 5
    if user.horizon == "1年以内" and pd.notna(row.get("volatility")) and row.get("volatility") > 0.25:
        score -= 8

    if sort_mode == "动量优先":
        score += safe_metric(row.get("return_1m")) * 35 + safe_metric(row.get("return_3m")) * 25
        score += min(safe_metric(row.get("scale_proxy")) / 10_000_000_000, 1) * 10
    elif sort_mode == "趋势确认优先":
        score += safe_metric(row.get("return_3m")) * 30 + safe_metric(row.get("return_6m")) * 15
        score -= max(safe_metric(row.get("volatility")) - 0.25, 0) * 20
    else:
        score += (1 - min(max(safe_metric(row.get("volatility"), 0.25), 0), 0.6)) * 10
        score += max(0.8 - safe_metric(row.get("total_fee"), 0.8), 0) * 8
    return round(score, 1)


def rank_candidates(df: pd.DataFrame, user: UserProfile, domain: DomainRecommendation, sort_mode: str = "性价比优先") -> pd.DataFrame:
    ranked = df.copy()
    ranked["candidate_score"] = ranked.apply(lambda row: candidate_score(row, user, domain, sort_mode), axis=1)
    ranked["domain_match"] = ranked.apply(lambda row: etf_matches_domain(row, domain), axis=1)
    ranked = ranked.sort_values(["domain_match", "candidate_score"], ascending=[False, False])
    return ranked.head(3)


def risk_flags(row: pd.Series) -> List[str]:
    flags = []
    if row.get("age_years", 99) < 1:
        flags.append("成立时间较短，成立以来收益率参考价值有限。")
    if row.get("total_fee", 0) > 0.60:
        flags.append("费率相对偏高，长期持有时成本会持续累积。")
    if row.get("scale_proxy", np.inf) < 1_000_000_000:
        flags.append("规模代理偏小，需关注流动性和清盘风险。")
    if pd.notna(row.get("max_drawdown")) and row.get("max_drawdown") < -0.25:
        flags.append("近一年最大回撤较大，需要先确认能否承受波动。")
    if pd.notna(row.get("volatility")) and row.get("volatility") > 0.25:
        flags.append("近一年波动率较高，不适合作为保守型核心仓位。")
    if not flags:
        flags.append("未发现特别突出的单项风险，但仍需结合自身期限和仓位控制。")
    return flags


def self_check_questions(row: pd.Series, domain: Optional[DomainRecommendation] = None) -> List[str]:
    category = domain.name if domain else row.get("category", "这类 ETF")
    return [
        f"我是否理解这只ETF为什么被归到“{category}”，主要风险来源是什么？",
        "如果短期回撤20%-30%，我是否还能按原计划持有？",
        "我买入它是长期配置需要，还是被近期涨幅或热度吸引？",
        "我是否比较过同类ETF的规模、费率、成立时间和流动性？",
        "这只ETF在我的总资产中应该是核心仓位还是小比例卫星仓位？",
    ]


def explain_etf(row: pd.Series, domain: Optional[DomainRecommendation] = None) -> Tuple[str, str, List[str]]:
    seen = (
        f"{row['name']} 当前质量分 {row['quality_score']:.1f}/100，"
        f"费率合计约 {row.get('total_fee', np.nan):.2f}%，"
        f"成立约 {row.get('age_years', np.nan):.1f} 年，"
        f"规模代理约 {format_money(row.get('scale_proxy'))}。"
    )
    ignored = "；".join(risk_flags(row))
    return seen, ignored, self_check_questions(row, domain)


def build_fallback_narrative(
    user: UserProfile,
    domain: DomainRecommendation,
    candidates: pd.DataFrame,
) -> str:
    matched = candidates[candidates["domain_match"]] if "domain_match" in candidates.columns else candidates
    names = "、".join(matched["name"].head(3).tolist()) if not matched.empty else "当前10只样本里暂无直接代表"
    return (
        f"根据你的风险承受能力和持有期限，当前更适合先从“{domain.name}”看起。"
        f"这个方向的定位是{domain.role}：{domain.plain_intro}"
        f"在当前样本池里，可以先重点比较：{names}。"
        f"需要注意，推荐只是帮助你缩小观察范围，不是买入建议；真正决策前还要看回撤、费率、规模和自己能否长期持有。"
    )


def deepseek_available() -> bool:
    return bool(os.environ.get("DEEPSEEK_API_KEY"))


def call_deepseek(payload: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        return None, "未设置 DEEPSEEK_API_KEY，使用规则模板文案。"

    system_prompt = (
        "你是一个谨慎的ETF投资教育助手。你只能基于用户提供的结构化事实写解释，"
        "不得编造数据，不得预测收益，不得给出买入、卖出、保证收益等投资建议。"
        "请用中文输出，面向新手，但保留必要专业词并解释。"
    )
    user_prompt = (
        "请把以下事实润色成一段适合展示在ETF投资助手页面里的解释。"
        "结构：1）为什么先看这个方向；2）候选ETF怎么比较；3）风险和自查提醒。"
        "控制在180字以内。\n\n"
        + json.dumps(to_jsonable(payload), ensure_ascii=False)
    )
    try:
        response = requests.post(
            f"{DEEPSEEK_BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": DEEPSEEK_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.3,
                "max_tokens": 500,
            },
            timeout=20,
        )
        response.raise_for_status()
        data = response.json()
        text = data["choices"][0]["message"]["content"].strip()
        return text, None
    except Exception as exc:
        return None, f"DeepSeek 调用失败，已回退模板：{exc}"


def to_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_jsonable(item) for item in value]
    if isinstance(value, tuple):
        return [to_jsonable(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        if pd.isna(value):
            return None
        return float(value)
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d")
    if pd.isna(value):
        return None
    return value


def make_narrative(user: UserProfile, domain: DomainRecommendation, candidates: pd.DataFrame) -> Tuple[str, Optional[str]]:
    candidate_facts = []
    for _, row in candidates.head(3).iterrows():
        candidate_facts.append(
            {
                "code": row["code"],
                "name": row["name"],
                "quality_score": row["quality_score"],
                "fee": row.get("total_fee"),
                "age_years": row.get("age_years"),
                "max_drawdown": row.get("max_drawdown"),
                "volatility": row.get("volatility"),
                "risk_flags": risk_flags(row),
            }
        )
    payload = {
        "user_profile": user.__dict__,
        "domain": {
            "name": domain.name,
            "role": domain.role,
            "intro": domain.plain_intro,
            "suitable_for": domain.suitable_for,
            "return_source": domain.return_source,
            "key_risks": domain.key_risks,
            "common_mistake": domain.common_mistake,
        },
        "candidates": candidate_facts,
        "guardrail": "仅用于学习和决策辅助，不构成投资建议。",
    }
    text, warning = call_deepseek(payload)
    if text:
        return text, None
    return build_fallback_narrative(user, domain, candidates), warning


def format_percent(value: Any) -> str:
    if pd.isna(value):
        return "暂无"
    return f"{value * 100:.2f}%"


def format_money(value: Any) -> str:
    if pd.isna(value):
        return "暂无"
    value = float(value)
    if value >= 100_000_000:
        return f"{value / 100_000_000:.1f} 亿元"
    if value >= 10_000:
        return f"{value / 10_000:.1f} 万元"
    return f"{value:.0f} 元"


def show_header() -> None:
    st.set_page_config(page_title="ETF 投资助手 Demo", layout="wide")
    st.title("ETF 投资助手 Demo v2")
    st.caption("先理解适合自己的ETF方向，再比较具体产品。仅用于学习和决策辅助，不构成投资建议。")


def sidebar_controls() -> Tuple[bool, bool, bool]:
    with st.sidebar:
        st.header("数据与模型")
        has_credentials = credentials_available()
        if has_credentials:
            st.success("已检测到 iFinD 环境变量")
        else:
            st.warning("未设置 IFIND_USERNAME / IFIND_PASSWORD，将优先使用本地样本和缓存。")

        if deepseek_available():
            st.success(f"已检测到 DeepSeek：{DEEPSEEK_MODEL}")
        else:
            st.info("未设置 DEEPSEEK_API_KEY，解释文案使用规则模板。")

        refresh_prices = st.button("重新拉取 iFinD 行情", disabled=not has_credentials)
        refresh_profile = st.button("重建ETF静态缓存")
        st.caption("缓存路径：data/cache。免费版建议少量、低频调用。")
        return has_credentials, refresh_prices, refresh_profile


def render_profile_form() -> UserProfile:
    st.subheader("投资者偏好问卷")
    st.write("尽量用自己的真实感受来选，不需要先懂专业术语。")

    left, right = st.columns(2)
    with left:
        experience = st.selectbox(
            "你的投资经验",
            ["我是新手", "有一些经验", "比较熟悉ETF"],
            help="这个选项会影响系统解释的详细程度，也会影响是否优先推荐更稳健的方向。",
        )
        risk_answer = st.selectbox(
            "如果账户短期亏损，你的感受更接近哪一种？",
            ["我不太能接受亏损", "能接受阶段性波动", "愿意承受较大波动换取机会", "我不确定"],
            help=f"{HELP_TEXT['回撤']} 系统会把“我不确定”默认按更保守的方式处理。",
        )
        horizon = st.selectbox(
            "这笔钱预计多久不用？",
            ["1年以内", "1-3年", "3年以上"],
            help="投资期限越短，越不适合承受高波动ETF。短钱不适合拿来押行业主题。",
        )
    with right:
        goal = st.selectbox(
            "你更接近哪种目标？",
            ["希望稳一点，少一些大起大落", "稳健收息", "长期配置，慢慢积累", "想抓住某些行业机会", "捕捉周期和资源品机会", "分散资产配置", "还没想清楚"],
            help="目标不同，适合的ETF方向不同。稳健、长期、主题机会不是同一种问题。",
        )
        preference = st.selectbox(
            "你现在更想先了解什么？",
            ["我想先要一个稳一点的底座", "我更关注分红和稳健", "我想了解行业主题机会", "我想看看消费医药这类长期需求", "我不确定"],
            help=f"底座通常接近{HELP_TEXT['宽基']} 分红和稳健通常接近{HELP_TEXT['红利']}",
        )
        scope = st.selectbox(
            "你希望投资范围怎么设定？",
            ["先从国内市场开始", "可以加入港股机会", "可以加入美股/海外市场", "希望系统帮我自动分散配置", "我不确定，请先解释差异"],
            help="海外或港股ETF可以分散单一市场风险，但也会带来汇率、溢价和交易时间差异。",
        )
        amount = st.number_input(
            "计划投入金额（元）",
            min_value=1000.0,
            value=50000.0,
            step=1000.0,
            help="demo暂不直接给仓位建议，只用金额判断解释口径。实际投资还要看总资产和现金流。",
        )

    risk_level = infer_risk_level(risk_answer, experience, horizon)
    user = UserProfile(
        experience=experience,
        risk_level=risk_level,
        horizon=horizon,
        goal=goal,
        preference=preference,
        amount=amount,
        scope=scope,
    )
    st.session_state["user_profile"] = user
    st.info(f"系统识别的风险层级：{risk_level}。这只用于推荐排序和风险提示，不代表正式风险测评。")
    return user


def render_domain_recommendations(user: UserProfile) -> List[DomainRecommendation]:
    domains = recommend_domains(user)
    st.subheader("适合你的ETF方向")
    st.write("第一步先看方向，而不是直接跳到某一只ETF。方向对了，后面的产品比较才有意义。")

    cols = st.columns(4)
    for col, domain in zip(cols, domains[:4]):
        with col:
            st.metric(domain.name, f"{domain.match_score:.0f}分", help=domain.risk_hint)
            st.write(f"定位：{domain.role}")
            st.write(domain.plain_intro)
            st.caption(domain.risk_hint)

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "ETF方向": domain.name,
                    "匹配分": domain.match_score,
                    "组合角色": domain.role,
                    "系统标签": domain.system_label,
                    "主要风险": domain.key_risks,
                }
                for domain in domains
            ]
        ),
        use_container_width=True,
    )

    top_domain = domains[0]
    with st.expander(f"为什么优先看：{top_domain.name}", expanded=True):
        c1, c2 = st.columns(2)
        c1.write(f"**适合人群：** {top_domain.suitable_for}")
        c1.write(f"**收益来源：** {top_domain.return_source}")
        c2.write(f"**主要风险：** {top_domain.key_risks}")
        c2.write(f"**常见误区：** {top_domain.common_mistake}")
    return domains


def trend_label(row: pd.Series) -> str:
    r1 = safe_metric(row.get("return_1m"), np.nan)
    r3 = safe_metric(row.get("return_3m"), np.nan)
    if pd.isna(r1) and pd.isna(r3):
        return "暂无"
    if r1 > 0.05 and r3 > 0.08:
        return "强"
    if r1 > 0.02 or r3 > 0.04:
        return "较强"
    if r1 < -0.03 and r3 < -0.05:
        return "偏弱"
    return "震荡/修复中"


def valuation_label(row: pd.Series) -> str:
    fee = safe_metric(row.get("total_fee"), np.nan)
    age = safe_metric(row.get("age_years"), np.nan)
    if pd.isna(fee):
        return "待补充"
    if fee <= 0.20 and not pd.isna(age) and age >= 5:
        return "基础条件较好"
    if fee >= 0.60:
        return "费率偏高"
    return "待接入估值"


def risk_label(row: pd.Series) -> str:
    drawdown = row.get("max_drawdown")
    volatility = row.get("volatility")
    if pd.isna(drawdown) or pd.isna(volatility):
        return "待补充"
    if drawdown < -0.30 or volatility > 0.30:
        return "很高"
    if drawdown < -0.20 or volatility > 0.22:
        return "高"
    if drawdown < -0.12 or volatility > 0.16:
        return "中"
    return "较低"


def liquidity_label(row: pd.Series) -> str:
    scale = row.get("scale_proxy")
    if pd.isna(scale):
        return "待补充"
    if scale >= 10_000_000_000:
        return "高"
    if scale >= 1_000_000_000:
        return "中高"
    if scale >= 100_000_000:
        return "中"
    return "偏低"


def prosperity_label(domain: DomainRecommendation) -> str:
    mapping = {
        "科技成长进攻型": "待接入产业景气",
        "资源周期进攻型": "待接入商品周期",
        "消费医药配置型": "待接入消费/政策数据",
        "海外配置型": "待接入海外市场数据",
        "防御避险型": "待接入利率/美元数据",
    }
    return mapping.get(domain.name, "不适用/待补充")


def build_track_ranking(df: pd.DataFrame, user: UserProfile, domains: List[DomainRecommendation], sort_mode: str) -> pd.DataFrame:
    rows = []
    for domain in domains:
        candidates = rank_candidates(df, user, domain, sort_mode=sort_mode)
        matched = candidates[candidates["domain_match"]] if not candidates.empty else pd.DataFrame()
        if matched.empty:
            rows.append(
                {
                    "ETF方向": domain.name,
                    "代表ETF": "样本池暂无",
                    "近期趋势": "暂无",
                    "估值位置": "待补充",
                    "波动风险": "待补充",
                    "流动性": "待补充",
                    "景气状态": prosperity_label(domain),
                    "系统标签": domain.system_label,
                    "组合角色": domain.role,
                    "综合分": round(domain.match_score * 0.45, 1),
                }
            )
            continue
        top = matched.iloc[0]
        rows.append(
            {
                "ETF方向": domain.name,
                "代表ETF": top["name"],
                "近期趋势": trend_label(top),
                "估值位置": valuation_label(top),
                "波动风险": risk_label(top),
                "流动性": liquidity_label(top),
                "景气状态": prosperity_label(domain),
                "系统标签": domain.system_label,
                "组合角色": top.get("portfolio_role", domain.role),
                "综合分": round(domain.match_score * 0.45 + top["candidate_score"] * 0.55, 1),
            }
        )
    table = pd.DataFrame(rows).sort_values("综合分", ascending=False).reset_index(drop=True)
    table.insert(0, "排名", range(1, len(table) + 1))
    return table


def render_track_ranking(df: pd.DataFrame, user: UserProfile, domains: List[DomainRecommendation]) -> str:
    st.subheader("ETF赛道排序")
    st.write("这里展示的是数据排序，不是买入建议。排序越靠前，只代表它更符合当前画像和所选排序模式。")
    sort_mode = st.radio(
        "排序模式",
        ["性价比优先", "动量优先", "趋势确认优先"],
        horizontal=True,
        help="动量优先更看近期强弱；性价比优先更重视风险、费率和基础条件；趋势确认优先更偏右侧信号。",
    )
    table = build_track_ranking(df, user, domains, sort_mode)
    st.dataframe(
        table[["排名", "ETF方向", "代表ETF", "近期趋势", "估值位置", "波动风险", "流动性", "景气状态", "系统标签", "组合角色"]],
        use_container_width=True,
    )
    top = table.iloc[0]
    st.info(
        f"{top['ETF方向']}当前排名靠前，主要因为它与用户画像匹配度较高，并且代表ETF在“{sort_mode}”模式下综合分靠前。"
        "该结果仅基于历史数据和当前可得指标，不代表未来收益。"
    )
    return sort_mode


def render_candidates(df: pd.DataFrame, user: UserProfile, domains: List[DomainRecommendation]) -> None:
    st.subheader("该方向下的具体ETF候选")
    sort_mode = st.session_state.get("sort_mode", "性价比优先")
    domain_names = [domain.name for domain in domains]
    selected_name = st.selectbox("选择一个方向查看ETF候选", domain_names, help="先选方向，再在同方向内比较规模、费率、回撤和流动性。")
    domain = next(item for item in domains if item.name == selected_name)
    candidates = rank_candidates(df, user, domain, sort_mode=sort_mode)
    matched = candidates[candidates["domain_match"]]
    narrative, warning = make_narrative(user, domain, candidates)
    if warning:
        st.caption(warning)

    st.markdown("#### 方向解释")
    st.write(narrative)
    if matched.empty:
        st.warning("当前10只ETF样本池里没有与该方向直接匹配的代表ETF。下方展示的是最接近的替代观察样本，不应理解为该方向的正式代表。")

    cols = st.columns(3)
    for col, (_, row) in zip(cols, candidates.iterrows()):
        with col:
            st.metric(row["name"], f"{row['quality_score']:.1f}/100", help=row["code"])
            st.write(f"候选分：{row['candidate_score']:.1f}")
            st.write(f"类型：{row['category_level_1']} / {row['category_level_2']}")
            st.write(f"费率：{row.get('total_fee', np.nan):.2f}%")
            st.write(f"规模代理：{format_money(row.get('scale_proxy'))}")
            st.write(f"最大回撤：{format_percent(row.get('max_drawdown'))}")
            st.caption(risk_flags(row)[0])

    st.dataframe(
        candidates[
            [
                "code",
                "name",
                "category_level_1",
                "category_level_2",
                "portfolio_role",
                "quality_score",
                "candidate_score",
                "domain_match",
                "return_1m",
                "return_3m",
                "total_fee",
                "age_years",
                "max_drawdown",
                "volatility",
            ]
        ],
        use_container_width=True,
    )


def render_quality_detail(df: pd.DataFrame, prices: pd.DataFrame, domains: List[DomainRecommendation]) -> None:
    st.subheader("单只ETF质量评估")
    selected = st.selectbox("选择ETF", df["code"] + " - " + df["name"], help="质量分不是买卖建议，只是帮你系统检查规模、费率、成立时间、风险和数据完整性。")
    code = selected.split(" - ")[0]
    row = df.loc[df["code"] == code].iloc[0]
    domain = domains[0] if domains else None
    seen, ignored, questions = explain_etf(row, domain)

    top = st.columns([1, 1, 1, 1])
    top[0].metric("质量总分", f"{row['quality_score']:.1f}/100")
    top[1].metric("最大回撤", format_percent(row.get("max_drawdown")), help=HELP_TEXT["回撤"])
    top[2].metric("年化波动率", format_percent(row.get("volatility")), help=HELP_TEXT["波动率"])
    top[3].metric("近一年收益", format_percent(row.get("one_year_return")), help="过去一年表现不代表未来收益，也可能受起止日期影响。")

    score_df = pd.DataFrame(
        {
            "维度": ["规模", "费率", "成立时间", "历史风险", "数据完整性"],
            "得分": [row["size_score"], row["fee_score"], row["age_score"], row["risk_score"], row["data_score"]],
            "满分": [25, 20, 20, 20, 15],
        }
    )
    st.plotly_chart(px.bar(score_df, x="维度", y="得分", text="得分", range_y=[0, 25]), use_container_width=True)

    price_df = prices[prices["code"] == code].copy() if not prices.empty else pd.DataFrame()
    if not price_df.empty:
        st.plotly_chart(px.line(price_df, x="date", y="close", title="近一年收盘价"), use_container_width=True)
    else:
        st.info("暂无历史行情缓存。设置 iFinD 账号后点击侧边栏“重新拉取 iFinD 行情”。")

    st.markdown("### 三段式解释")
    st.write(f"**你看到的指标：** {seen}")
    st.write(f"**容易忽略的问题：** {ignored}")
    st.write("**投资前自查问题：**")
    for question in questions:
        st.write(f"- {question}")


def render_terms() -> None:
    st.subheader("术语小抄")
    cols = st.columns(2)
    for idx, (term, desc) in enumerate(HELP_TEXT.items()):
        with cols[idx % 2]:
            st.write(f"**{term}**：{desc}")


def render_universe(df: pd.DataFrame) -> None:
    st.subheader("10只ETF样本池")
    display = df[
        [
            "code",
            "name",
            "category_level_1",
            "category_level_2",
            "portfolio_role",
            "style",
            "quality_score",
            "return_1m",
            "return_3m",
            "total_fee",
            "age_years",
            "scale_proxy",
            "price_points",
        ]
    ].copy()
    display["scale_proxy"] = display["scale_proxy"].apply(format_money)
    st.dataframe(display, use_container_width=True)


def main() -> None:
    show_header()
    _, refresh_prices, refresh_profile = sidebar_controls()

    profile = load_or_create_profile(refresh=refresh_profile)
    prices, price_warning = load_prices(profile["code"], refresh=refresh_prices)
    df = add_metrics(profile, prices)

    if price_warning:
        st.warning(price_warning)

    default_user = UserProfile("我是新手", "低风险", "3年以上", "长期配置，慢慢积累", "我想先要一个稳一点的底座", 50000.0)
    user = st.session_state.get("user_profile", default_user)
    domains = recommend_domains(user)

    tab_profile, tab_domain, tab_track, tab_candidates, tab_detail, tab_data = st.tabs(
        ["偏好问卷", "领域推荐", "赛道排序", "ETF候选", "质量评估", "数据与术语"]
    )

    with tab_profile:
        user = render_profile_form()
        domains = recommend_domains(user)

    with tab_domain:
        domains = render_domain_recommendations(user)

    with tab_track:
        st.session_state["sort_mode"] = render_track_ranking(df, user, domains)

    with tab_candidates:
        render_candidates(df, user, domains)

    with tab_detail:
        render_quality_detail(df, prices, domains)

    with tab_data:
        render_universe(df)
        render_terms()
        st.caption("数据来源：本地Excel样本 + iFinD行情缓存。仅用于demo，不构成投资建议。")


if __name__ == "__main__":
    main()
