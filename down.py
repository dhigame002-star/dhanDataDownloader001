import os
import json
import time
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytz
import polars as pl
from dhanhq import dhanhq
import numpy as np

# =============================
# ---- CONFIG ----
# =============================
CLIENT_ID = "1107454643"
API_KEY = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzUxMiJ9.eyJpc3MiOiJkaGFuIiwicGFydG5lcklkIjoiIiwiZXhwIjoxNzU1ODg2NzUxLCJ0b2tlbkNvbnN1bWVyVHlwZSI6IlNFTEYiLCJ3ZWJob29rVXJsIjoiIiwiZGhhbkNsaWVudElkIjoiMTEwNzQ1NDY0MyJ9.qJwibbeCPcQm5SW-pjh7vAFIsEA8BQhHYyL9pPm14YSojF2cvW94HOjkrdHxsTIN1rPe8hHnnHX4baFrxSpHHA"
METADATA_FILE = ".\\utils\\symbols_structure_v3.json"

# Instantiate SDK
# NOTE: Update to your real credentials for production use.
dhan = dhanhq(CLIENT_ID, API_KEY)

# Storage roots (Windows-safe paths)
BASE_PATH = Path("data")
LOG_PATH = Path("Logs")
LOG_PATH.mkdir(parents=True, exist_ok=True)

# Limits
MAX_DAILY_DAYS = 365
MAX_MIN_DAYS = 89
IST = pytz.timezone("Asia/Kolkata")

# =============================
# LOGGING SETUP
# =============================
logger = logging.getLogger("DhanETL")
logger.setLevel(logging.DEBUG)

file_handler = RotatingFileHandler(
    LOG_PATH / "etl.log", maxBytes=5_000_000, backupCount=5
)
file_handler.setLevel(logging.DEBUG)

console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)

formatter = logging.Formatter(
    "[%(asctime)s] %(levelname)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
)
file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

logger.addHandler(file_handler)
logger.addHandler(console_handler)

# =============================
# TIME HELPERS
# =============================

def adjust_weekend(date: datetime) -> datetime:
    if date.weekday() == 5:  # Saturday -> prev Friday
        return date - timedelta(days=1)
    if date.weekday() == 6:  # Sunday -> next Monday
        return date + timedelta(days=1)
    return date


def format_timestamp(ts: float) -> str:
    """Convert epoch seconds to IST string.
    If time is 00:00:00 -> return dd-mm-YYYY
    else -> dd-mm-YYYY HH:MM
    """
    dt_ist = datetime.fromtimestamp(float(ts), timezone.utc).astimezone(IST)
    if dt_ist.hour == 0 and dt_ist.minute == 0 and dt_ist.second == 0:
        return dt_ist.strftime("%d-%m-%Y")
    return dt_ist.strftime("%d-%m-%Y %H:%M")

# =============================
# DATA HELPERS
# =============================

def cast_ohlcv_types(df: pl.DataFrame) -> pl.DataFrame:
    """Cast OHLC to Float64, volume/open_interest to Int64, keep date as Utf8."""
    casts = []
    for c in df.columns:
        lc = c.lower()
        if lc in {"open_interest"}:
            casts.append(pl.col(c).cast(pl.Int64))
        elif lc not in {"date", "timestamp", "symbol", "exchange", "timeframe", "asset_class", "expiry", "strike"}:
            # numeric prices
            casts.append(pl.col(c).cast(pl.Float64))
    if casts:
        df = df.with_columns(casts)
    return df


def align_schemas(existing: pl.DataFrame, new: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Align dtypes between existing & new frames to avoid concat SchemaError."""
    # Cast new to canonical types first
    new = cast_ohlcv_types(new)
    # Ensure existing has same dtypes for overlapping columns
    for c in new.columns:
        if c in existing.columns and existing.schema.get(c) != new.schema.get(c):
            existing = existing.with_columns(pl.col(c).cast(new.schema[c]))
    return existing, new


def save_dual(
    df: pl.DataFrame,
    file_path: Path,
    key_col: str = "date",
    consolidate: dict | None = None,
):
    """Save df to both parquet & csv at file_path; merge if existing.
       Also append to a consolidated parquet if `consolidate` is provided:
       consolidate = {
          "asset_class": "equity|index|futures|options",
          "exchange": "nse|bse",
          "symbol": str,
          "timeframe": "1min|5min|15min|hour|daily|weekly|monthly|yearly",
          # optional
          "expiry": str | None,
          "strike": str | None,
       }
    """
    file_path.parent.mkdir(parents=True, exist_ok=True)

    # Ensure canonical types & sort
    df = cast_ohlcv_types(df)
    if key_col in df.columns:
        df = df.unique(subset=[key_col]).sort(key_col)

    # --- Parquet ---
    pq_path = file_path.with_suffix(".parquet")
    if pq_path.exists():
        existing = pl.read_parquet(pq_path)
        existing, df = align_schemas(existing, df)
        df = pl.concat([existing, df]).unique(subset=[key_col]).sort(key_col)
    df.write_parquet(pq_path)

    # --- CSV ---
    csv_path = file_path.with_suffix(".csv")
    if csv_path.exists():
        existing = pl.read_csv(csv_path)
        # schema-align with df
        existing, df2 = align_schemas(existing, df)
        df2 = pl.concat([existing, df2]).unique(subset=[key_col]).sort(key_col)
        df2.write_csv(csv_path)
    else:
        df.write_csv(csv_path)

    # --- Consolidated parquet per asset class ---
    if consolidate:
        cons_name = f"{consolidate['asset_class']}.parquet"
        cons_path = BASE_PATH / cons_name
        # Attach metadata columns
        meta_cols = {
            "asset_class": consolidate.get("asset_class"),
            "exchange": consolidate.get("exchange"),
            "symbol": consolidate.get("symbol"),
            "timeframe": consolidate.get("timeframe"),
        }
        if consolidate.get("expiry") is not None:
            meta_cols["expiry"] = consolidate["expiry"]
        if consolidate.get("strike") is not None:
            meta_cols["strike"] = consolidate["strike"]

        cons_df = df.with_columns([pl.lit(v).alias(k) for k, v in meta_cols.items()])
        # reorder for readability
        order = [
            *[c for c in ["asset_class", "exchange", "symbol", "expiry", "strike", "timeframe"] if c in cons_df.columns],
            *[c for c in [key_col, "open", "high", "low", "close", "volume", "open_interest"] if c in cons_df.columns],
        ]
        cons_df = cons_df.select([c for c in order if c in cons_df.columns])

        if cons_path.exists():
            existing = pl.read_parquet(cons_path)
            existing, cons_df = align_schemas(existing, cons_df)
            cons_df = pl.concat([existing, cons_df]).unique(
                subset=["asset_class", "exchange", "symbol", "timeframe", key_col] + (["expiry"] if "expiry" in cons_df.columns else []) + (["strike"] if "strike" in cons_df.columns else [])
            ).sort(["asset_class", "exchange", "symbol", "timeframe", key_col])
        cons_df.write_parquet(cons_path)


def resample_ohlc(df: pl.DataFrame, every: str, is_intraday: bool = True) -> pl.DataFrame:
    """Resample OHLCV; input df must have string 'date' column in dd-mm-YYYY or dd-mm-YYYY HH:MM.
       Output is sorted by real datetime.
    """
    if is_intraday:
        # parse datetime with time
        parsed = df.with_columns(
            pl.col("date").str.strptime(pl.Datetime, "%d-%m-%Y %H:%M", strict=False).alias("dt")
        )
    else:
        parsed = df.with_columns(
            pl.col("date").str.strptime(pl.Date, "%d-%m-%Y").alias("dt")
        )

    grouped = parsed.group_by_dynamic("dt", every=every, closed="left").agg([
        pl.col("open").first().alias("open"),
        pl.col("high").max().alias("high"),
        pl.col("low").min().alias("low"),
        pl.col("close").last().alias("close"),
        pl.col("volume").sum().alias("volume"),
        *(pl.col("open_interest").sum().alias("open_interest") if "open_interest" in df.columns else [])
    ])
    grouped = grouped.sort("dt")

    # format back to strings
    if is_intraday:
        grouped = grouped.with_columns(pl.col("dt").dt.strftime("%d-%m-%Y %H:%M").alias("date"))
    else:
        grouped = grouped.with_columns(pl.col("dt").dt.strftime("%d-%m-%Y").alias("date"))

    return grouped.drop("dt")

# =============================
# API HELPERS
# =============================

def rate_limit_safe_call(func, *args, **kwargs):
    retries = 5
    for attempt in range(retries):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            err = str(e)
            if "DH-904" in err or "Rate_Limit" in err:
                wait = (attempt + 1) * 2
                logger.warning(f"Rate limit hit. Retry {attempt+1}/{retries} after {wait}s")
                time.sleep(wait)
            else:
                raise


def fetch_daily(symbol_info: dict, s: datetime, e: datetime) -> pl.DataFrame | None:
    try:
        s, e = adjust_weekend(s), adjust_weekend(e)
        kwargs = {}
        if symbol_info.get("expiryCode") is not None:  # derivative
            kwargs["expiry_code"] = 0

        data_dict = rate_limit_safe_call(
            dhan.historical_daily_data,
            symbol_info["security_id"],
            symbol_info["segment"],
            symbol_info["instrument"],
            s.strftime("%Y-%m-%d"),
            e.strftime("%Y-%m-%d"),
            **kwargs,
        )

        raw = data_dict.get("data", {})
        if not raw or "timestamp" not in raw or not raw["timestamp"]:
            logger.warning(f"No daily data for {symbol_info.get('symbol')} {s}..{e}")
            return None

        timestamps = np.array([format_timestamp(ts) for ts in raw["timestamp"]])
        cols = ["date", "open", "high", "low", "close", "volume"]
        arrays = [
            timestamps,
            np.array(raw["open"]),
            np.array(raw["high"]),
            np.array(raw["low"]),
            np.array(raw["close"]),
            np.array(raw["volume"]),
        ]
        if "open_interest" in raw:
            cols.append("open_interest")
            arrays.append(np.array(raw["open_interest"]))

        arr = np.column_stack(arrays)
        df = pl.DataFrame(arr, schema=list(zip(cols, [pl.Utf8] * len(cols))))
        df = cast_ohlcv_types(df)
        return df
    except Exception as ex:
        logger.error(f"Daily fetch failed for {symbol_info.get('symbol')} — {ex}")
        return None


def fetch_intraday(symbol_info: dict, s: datetime, e: datetime) -> pl.DataFrame | None:
    try:
        s, e = adjust_weekend(s), adjust_weekend(e)
        data_dict = rate_limit_safe_call(
            dhan.intraday_minute_data,
            symbol_info["security_id"],
            symbol_info["segment"],
            symbol_info["instrument"],
            s.strftime("%Y-%m-%d"),
            e.strftime("%Y-%m-%d"),
            1,
        )
        raw = data_dict.get("data", {})
        if not raw or "timestamp" not in raw or not raw["timestamp"]:
            logger.warning(f"No intraday data for {symbol_info.get('symbol')} {s}..{e}")
            return None

        timestamps = np.array([format_timestamp(ts) for ts in raw["timestamp"]])
        cols = ["date", "open", "high", "low", "close", "volume"]
        arrays = [
            timestamps,
            np.array(raw["open"]),
            np.array(raw["high"]),
            np.array(raw["low"]),
            np.array(raw["close"]),
            np.array(raw["volume"]),
        ]
        if "open_interest" in raw:
            cols.append("open_interest")
            arrays.append(np.array(raw["open_interest"]))

        arr = np.column_stack(arrays)
        df = pl.DataFrame(arr, schema=list(zip(cols, [pl.Utf8] * len(cols))))
        df = cast_ohlcv_types(df)
        return df
    except Exception as ex:
        logger.error(f"Intraday fetch failed for {symbol_info.get('symbol')} — {ex}")
        return None

# =============================
# PATH BUILDERS (Windows-safe)
# =============================

def timeframe_file_basename(symbol: str, timeframe: str, exchange: str | None = None,
                             expiry: str | None = None, strike: str | None = None) -> str:
    """Return filename base without extension following required schema."""
    # Equity/Index: symbol-[timeframe], plus optional exchange tag for weekly/monthly/yearly CSVs
    if expiry is None and strike is None:
        if timeframe in {"weekly", "monthly", "yearly"} and exchange:
            return f"{symbol}-{exchange.lower()}-{timeframe}"
        return f"{symbol}-{timeframe}"

    # Futures
    if expiry is not None and strike is None:
        return f"{symbol}-{expiry}-{timeframe}"

    # Options
    if expiry is not None and strike is not None:
        return f"{symbol}-{expiry}-{strike}-{timeframe}"

    return f"{symbol}-{timeframe}"


def build_paths(asset_class: str, exchange: str, symbol: str, timeframe: str,
                expiry: str | None = None, strike: str | None = None,
                year: str | None = None) -> Path:
    """Return the path (without extension) where to save this timeframe.
       For CSVs of intraday/daily we will add year folders outside via caller.
    """
    asset_root = BASE_PATH / asset_class / exchange.lower()
    name = timeframe_file_basename(symbol, timeframe, exchange, expiry, strike)
    return asset_root / name


# =============================
# MAIN SCRIPT
# =============================
if __name__ == "__main__":
    logger.info("===== DHAN ETL STARTED =====")

    with open(METADATA_FILE, "r") as f:
        symbols_meta = json.load(f)

    # symbols_meta structure expected:
    # {
    #   SYMBOL: {
    #       "exchanges": {
    #           "NSE": {
    #               "equity": { ... },
    #               "index": { ... },
    #               "futures": { "expiry": "27-11-2036", ... },
    #               "options": { "expiry": "27-11-2036", "strike": "2400CE", ... }
    #           },
    #           "BSE": { ... }
    #       },
    #       "daily_from_date": "YYYY-mm-dd",
    #       "intraday_from_date": "YYYY-mm-dd",
    #   }
    # }

    today = datetime.today()

    for sym, ex_data in symbols_meta.items():
        # For each exchange (NSE/BSE)
        for exch, segs in ex_data.get("exchanges", {}).items():
            # Process all asset classes present under this exchange
            for asset_class in ["equity", "index", "futures", "options"]:
                if asset_class not in segs:
                    continue

                sym_info = segs[asset_class]
                sym_info["symbol"] = sym

                # DAILY LOOP -------------------------------------------------
                d_from = sym_info.get("daily_from_date") or ex_data.get("daily_from_date")
                if d_from:
                    d_start = datetime.strptime(d_from, "%Y-%m-%d")
                    d_end = today
                    while d_start <= d_end:
                        s, e = d_start, min(d_start + timedelta(days=MAX_DAILY_DAYS - 1), d_end)

                        daily_df = fetch_daily(sym_info, s, e)
                        if daily_df is not None and daily_df.height > 0:
                            # Save 1D
                            fpath = build_paths(asset_class, exch, sym, "daily",
                                                expiry=sym_info.get("expiry"), strike=sym_info.get("strike"))
                            save_dual(
                                daily_df,
                                fpath,
                                key_col="date",
                                consolidate={
                                    "asset_class": asset_class,
                                    "exchange": exch.lower(),
                                    "symbol": sym,
                                    "timeframe": "daily",
                                    "expiry": sym_info.get("expiry"),
                                    "strike": sym_info.get("strike"),
                                },
                            )

                            # Weekly / Monthly / Yearly (root per symbol)
                            for tf, every in [("weekly", "1w"), ("monthly", "1mo"), ("yearly", "1y")]:
                                df_tf = resample_ohlc(daily_df, every, is_intraday=False)
                                # Root per symbol naming includes exchange tag as requested
                                fpath_tf = build_paths(asset_class, exch, sym, tf,
                                                       expiry=sym_info.get("expiry"), strike=sym_info.get("strike"))
                                save_dual(
                                    df_tf,
                                    fpath_tf,
                                    key_col="date",
                                    consolidate={
                                        "asset_class": asset_class,
                                        "exchange": exch.lower(),
                                        "symbol": sym,
                                        "timeframe": tf,
                                        "expiry": sym_info.get("expiry"),
                                        "strike": sym_info.get("strike"),
                                    },
                                )

                            # Also write year-based CSVs for daily under data/<asset>/<exch>/<YYYY>/
                            # We'll slice by year and call save_dual with paths including the year folder
                            years = set(daily_df["date"].str.slice(6, 4).to_list())  # extract YYYY from dd-mm-YYYY
                            for y in sorted(years):
                                sub = daily_df.filter(pl.col("date").str.ends_with(y))
                                year_dir = BASE_PATH / asset_class / exch.lower() / y
                                year_dir.mkdir(parents=True, exist_ok=True)
                                year_file = year_dir / timeframe_file_basename(sym, "daily",
                                                                               exchange=exch,
                                                                               expiry=sym_info.get("expiry"),
                                                                               strike=sym_info.get("strike"))
                                save_dual(sub, year_file, key_col="date")

                        d_start = e + timedelta(days=1)

                # INTRADAY LOOP ---------------------------------------------
                m_from = sym_info.get("intraday_from_date") or ex_data.get("intraday_from_date")
                if m_from:
                    m_start = datetime.strptime(m_from, "%Y-%m-%d")
                    m_end = today
                    while m_start <= m_end:
                        s, e = m_start, min(m_start + timedelta(days=MAX_MIN_DAYS - 1), m_end)

                        minute_df = fetch_intraday(sym_info, s, e)
                        if minute_df is not None and minute_df.height > 0:
                            # 1min base
                            tf_min = "1min"
                            fpath = build_paths(asset_class, exch, sym, tf_min,
                                                expiry=sym_info.get("expiry"), strike=sym_info.get("strike"))
                            save_dual(
                                minute_df,
                                fpath,
                                key_col="date",
                                consolidate={
                                    "asset_class": asset_class,
                                    "exchange": exch.lower(),
                                    "symbol": sym,
                                    "timeframe": tf_min,
                                    "expiry": sym_info.get("expiry"),
                                    "strike": sym_info.get("strike"),
                                },
                            )

                            # 5m / 15m / 60m
                            for tf, every in [("05min", "05m"), ("15min", "15m"), ("hour", "1h")]:
                                df_tf = resample_ohlc(minute_df, every, is_intraday=True)
                                fpath_tf = build_paths(asset_class, exch, sym, tf,
                                                       expiry=sym_info.get("expiry"), strike=sym_info.get("strike"))
                                save_dual(
                                    df_tf,
                                    fpath_tf,
                                    key_col="date",
                                    consolidate={
                                        "asset_class": asset_class,
                                        "exchange": exch.lower(),
                                        "symbol": sym,
                                        "timeframe": tf,
                                        "expiry": sym_info.get("expiry"),
                                        "strike": sym_info.get("strike"),
                                    },
                                )

                            # Year-based CSVs for 1min under data/<asset>/<exch>/<YYYY>/
                            years = set(minute_df["date"].str.slice(6, 4).to_list())
                            for y in sorted(years):
                                sub = minute_df.filter(pl.col("date").str.ends_with(y))
                                year_dir = BASE_PATH / asset_class / exch.lower() / y
                                year_dir.mkdir(parents=True, exist_ok=True)
                                year_file = year_dir / timeframe_file_basename(sym, tf_min,
                                                                               exchange=exch,
                                                                               expiry=sym_info.get("expiry"),
                                                                               strike=sym_info.get("strike"))
                                save_dual(sub, year_file, key_col="date")

                        m_start = e + timedelta(days=1)

    logger.info("===== DHAN ETL FINISHED =====")
