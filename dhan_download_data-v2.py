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
import pandas as pd


# ---- CONFIG ----
CLIENT_ID = "1107454643"
API_KEY = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzUxMiJ9.eyJpc3MiOiJkaGFuIiwicGFydG5lcklkIjoiIiwiZXhwIjoxNzU1ODg2NzUxLCJ0b2tlbkNvbnN1bWVyVHlwZSI6IlNFTEYiLCJ3ZWJob29rVXJsIjoiIiwiZGhhbkNsaWVudElkIjoiMTEwNzQ1NDY0MyJ9.qJwibbeCPcQm5SW-pjh7vAFIsEA8BQhHYyL9pPm14YSojF2cvW94HOjkrdHxsTIN1rPe8hHnnHX4baFrxSpHHA"
METADATA_FILE = ".\\utils\\symbols_structure_test_v3.json"
# API_KEY = "YOUR_DHAN_API_KEY"
# CLIENT_ID = "YOUR_DHAN_CLIENT_ID"
dhan = dhanhq(CLIENT_ID, API_KEY)

BASE_PATH = Path("data")
LOG_PATH = Path("Logs")
LOG_PATH.mkdir(parents=True, exist_ok=True)

MAX_DAILY_DAYS = 365
MAX_MIN_DAYS = 89
IST = pytz.timezone("Asia/Kolkata")

# =============================
# LOGGING SETUP
# =============================
logger = logging.getLogger("DhanETL")
logger.setLevel(logging.DEBUG)

# File logger with rotation
file_handler = RotatingFileHandler(
    LOG_PATH / "etl.log", maxBytes=5_000_000, backupCount=5
)
file_handler.setLevel(logging.DEBUG)

# Console logger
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
def adjust_weekend(date):
    if date.weekday() == 5:  # Saturday
        return date - timedelta(days=1)
    elif date.weekday() == 6:  # Sunday
        return date + timedelta(days=1)
    return date

def epoch_to_ist_date(epoch_seconds: float) -> str:
    if epoch_seconds is None:
        return None
    utc_dt = datetime.fromtimestamp(float(epoch_seconds), timezone.utc)
    ist_dt = utc_dt.astimezone(IST)
    return ist_dt.strftime("%d-%m-%Y")

def epoch_to_ist_datetime(epoch_seconds: float) -> str:
    if epoch_seconds is None:
        return None
    utc_dt = datetime.fromtimestamp(float(epoch_seconds), timezone.utc)
    ist_dt = utc_dt.astimezone(IST)
    return ist_dt.strftime("%d-%m-%Y %H:%M")

# =============================
# DATA HELPERS
# =============================
def flatten_dhan_response(data):
    """
    Handles both standard list-of-dict and nested struct 'data' format
    """
    if isinstance(data, list) and data and isinstance(data[0], dict) and "data" in data[0]:
        raw = data[0]["data"]
        n = len(raw.get("timestamp", []))
        if n == 0:
            return []
        fields = list(raw.keys())
        return [{field: raw[field][i] for field in fields} for i in range(n)]
    return data

def load_existing_dates(path, fmt="parquet"):
    if path.exists():
        try:
            df = pl.read_parquet(path) if fmt == "parquet" else pl.read_csv(path)
            # print("df[\"date\"].to_list(): ", df["date"].to_list())
            return set(df["date"].to_list())
        except Exception as e:
            logger.error(f"Failed reading existing file {path}: {e}")
    return set()

# def save_dual(df, file_path: Path):

    # columns = ['date', 'open', 'high', 'low', 'close', 'volume']
    # file_path.parent.mkdir(parents=True, exist_ok=True)

    # # print("df in save_dual: ", df)
    # # file_path.parent.mkdir(parents=True, exist_ok=True)

    # # Parquet
    # if file_path.with_suffix(".parquet").exists():
    #     existing = pl.read_parquet(file_path.with_suffix(".parquet"))
    #     df = pl.concat([existing, df]).unique(subset=["date"]).sort("date")
    # df.write_parquet(file_path.with_suffix(".parquet"))

    # # CSV
    # if file_path.with_suffix(".csv").exists():
    #     existing = pl.read_csv(file_path.with_suffix(".csv"))
    #     df = pl.concat([existing, df]).unique(subset=["date"]).sort("date")
    # df.write_csv(file_path.with_suffix(".csv"))

# def save_dual(df, file_path: Path):
    # file_path.parent.mkdir(parents=True, exist_ok=True)
    # parquet_path = file_path.with_suffix(".parquet")
    # csv_path = file_path.with_suffix(".csv")

    # # Parquet
    # if parquet_path.exists():
    #     existing = pl.read_parquet(parquet_path)
    #     df = pl.concat([existing, df]).unique(subset=["date"]).sort("date")
    # df.write_parquet(parquet_path)

    # # CSV
    # if csv_path.exists():
    #     existing = pl.read_csv(csv_path)
    #     df = pl.concat([existing, df]).unique(subset=["date"]).sort("date")
    # df.write_csv(csv_path)
    
    # return df

# def save_yearly_csv(df, base_path, base_filename, timeframe):
    # if df.height == 0:
    #     return

    # # Parse date based on timeframe
    # if timeframe in ['1min', '5min', '15min', 'hour']:
    #     df = df.with_columns(
    #         pl.col("date").str.strptime(pl.Datetime, "%d-%m-%Y %H:%M:%S").alias("dt")
    #     )
    # else:  # daily and above
    #     df = df.with_columns(
    #         pl.col("date").str.strptime(pl.Date, "%d-%m-%Y").alias("dt")
    #     )

    # # Extract year and group
    # df = df.with_columns(pl.col("dt").dt.year().alias("year"))
    # years = df["year"].unique().to_list()
    
    # for year in years:
    #     year_df = df.filter(pl.col("year") == year).drop("year", "dt")
    #     year_dir = base_path / str(year)
    #     year_dir.mkdir(parents=True, exist_ok=True)
    #     csv_path = year_dir / f"{base_filename}-{timeframe}.csv"
        
    #     if csv_path.exists():
    #         try:
    #             existing = pl.read_csv(csv_path)
    #             combined = pl.concat([existing, year_df]).unique(subset=["date"]).sort("date")
    #             combined.write_csv(csv_path)
    #         except Exception as e:
    #             logger.error(f"Error combining yearly CSV {csv_path}: {e}")
    #             year_df.write_csv(csv_path)
    #     else:
    #         year_df.write_csv(csv_path)

# this works but the issue is if there are missing data it fails completely

# def save_dual(df, file_path: Path, timeframe=None):
#     file_path.parent.mkdir(parents=True, exist_ok=True)
#     parquet_path = file_path.with_suffix(".parquet")
#     csv_path = file_path.with_suffix(".csv")

#     # if "date" in df.columns:
#         # if timeframe in ['daily', 'weekly', 'monthly', 'yearly']:
#         #     df = df.with_columns(
#         #         pl.col("date").str.strptime(pl.Date, format="%d-%m-%Y").alias("date")
#         #     )
#         # else:                                               # 15-09-2017 14:00:00
#         #     df = df.with_columns(
#         #         pl.col("date").str.strptime(pl.Datetime, format="%d-%m-%Y %H:%M:%S").alias("date")
#         #     )
#         # # Move 'date' column to the beginning if it's not already
#         # if df.columns[0] != "date": 
#         #     cols = ["date"] + [col for col in df.columns if col != "date"]
#         #     df = df.select(cols)
#         # print("df Dual: ", df)

#     # print("df Dual: ", df)
#     # Parquet
#     if parquet_path.exists():
#         existing = pl.read_parquet(parquet_path)
#         # print("existing: ", existing)
#         df = pl.concat([existing, df]).unique(subset=["date"]).sort("date")
#         # print("df Parquet: ", df)
#     df.write_parquet(parquet_path)

#     # CSV
#     if timeframe in ['weekly', 'monthly', 'yearly']:
#         if csv_path.exists():
#             existing = pl.read_csv(csv_path)
#             df = pl.concat([existing, df]).unique(subset=["date"]).sort("date")
#             # print("df CSV: ", df)
#         df.write_csv(csv_path)
#     return df

# def save_yearly_csv(df, base_path, base_filename, timeframe, exchange):
#     if df.height == 0:
#         return

#     # Parse date based on timeframe
#     # if timeframe in ['1min', '05min', '15min', 'hour']:
#     #     df.columns["date"]
#     #     df = df.with_columns(
#     #         pl.col("date").str.strptime(pl.Datetime, "%d-%m-%Y %H:%M:%S").alias("dt")
#     #     )
#     # else:  # daily and above
#     #     df = df.with_columns(
#     #         pl.col("date").str.strptime(pl.Date, "%d-%m-%Y").alias("dt")
#     #     )

#     # Check dtype of the "date" column
#     if df["date"].dtype == pl.Utf8:  # if string
#         print("Converting date to datetime" + df["date"])
#         df = df.with_columns(
#             pl.col("date").str.strptime(pl.Datetime, format="%d-%m-%Y %H:%M:%S").alias("date")
#         )
    
#     # Extract year and group
#     df = df.with_columns(pl.col("date").dt.year().alias("year"))
#     years = df["year"].unique().to_list()
    
#     for year in years:
#         year_df = df.filter(pl.col("year") == year).drop("year")
#         year_dir = base_path / str(year)
#         year_dir.mkdir(parents=True, exist_ok=True)
        
#         # Add exchange to filename for weekly/monthly/yearly
#         if timeframe in ['weekly', 'monthly', 'yearly']:
#             csv_path = year_dir / f"{base_filename}-{exchange}-{timeframe}.csv"
#         else:
#             csv_path = year_dir / f"{base_filename}-{exchange}-{timeframe}.csv"
        
#         if csv_path.exists():
#             try:
#                 existing = pl.read_csv(csv_path)
#                 # print("existing: ", existing)
#                 if timeframe in ['daily', 'weekly', 'monthly', 'yearly']:
#                     existing = existing.with_columns([
#                         pl.col("date").str.strptime(pl.Date, format="%Y-%m-%d").alias("date"),
#                         pl.col("open").cast(pl.Float64),
#                         pl.col("high").cast(pl.Float64),
#                         pl.col("low").cast(pl.Float64),
#                         pl.col("close").cast(pl.Float64),
#                         pl.col("volume").cast(pl.Int64)
#                     ])
#                     if 'open_interest' in existing.columns:
#                         existing = existing.with_columns(pl.col("open_interest").cast(pl.Int64))
#                 else:
#                     # logger.info(f"Timeframe {timeframe}")
#                     existing = existing.with_columns([
#                         pl.col("date").str.strptime(pl.Datetime, format="%Y-%m-%dT%H:%M:%S.%f").alias("date"),
#                         pl.col("open").cast(pl.Float64),
#                         pl.col("high").cast(pl.Float64),
#                         pl.col("low").cast(pl.Float64),
#                         pl.col("close").cast(pl.Float64),
#                         pl.col("volume").cast(pl.Int64)
#                     ])
#                     if 'open_interest' in existing.columns:
#                         existing = existing.with_columns(pl.col("open_interest").cast(pl.Int64))
#                 combined = pl.concat([existing, year_df]).unique(subset=["date"]).sort("date")
#                 combined.write_csv(csv_path)
#             except Exception as e:
#                 logger.error(f"Error combining yearly CSV {csv_path}: {e}")
#                 year_df.write_csv(csv_path)
#         else:
#             year_df.write_csv(csv_path)

# def resample_ohlc(df, freq, is_intraday=None):
#     dt_col = "date"
#     # if is_intraday:
#     #     # df = df.with_columns(pl.col(dt_col).map_elements(lambda x: datetime.fromtimestamp(x, IST), return_dtype=pl.Datetime).alias("dt"))
#     #     df = df.with_columns(pl.col(dt_col).str.strptime(pl.Datetime, "%d-%m-%Y %H:%M:%S").alias("dt"))
#     # else:
#     #     df = df.with_columns(pl.col("date").str.strptime(pl.Date, "%d-%m-%Y").alias("dt"))
#     df = df.sort(dt_col)
#     grouped = df.group_by_dynamic(dt_col, every=freq, closed="left").agg([
#         pl.col("open").first().alias("open"),
#         pl.col("high").max().alias("high"),
#         pl.col("low").min().alias("low"),
#         pl.col("close").last().alias("close"),
#         pl.col("volume").sum().alias("volume")
#     ])
#     if is_intraday:
#         grouped = grouped.with_columns(pl.col(dt_col).dt.strftime("%d-%m-%Y %H:%M:%S")) 
#     else:
#         grouped = grouped.with_columns(pl.col(dt_col).dt.strftime("%d-%m-%Y")) 
#     return grouped

#using Numpy and pandas

def save_dual(data: dict, file_path: Path, timeframe=None):
    """
    Save data using NumPy arrays, with Parquet and CSV sync.
    Assumes 'data' is a dict of lists/arrays, including a 'date' field.
    """

    file_path.parent.mkdir(parents=True, exist_ok=True)
    parquet_path = file_path.with_suffix(".parquet")
    csv_path = file_path.with_suffix(".csv")

    # --- Convert input dict to structured NumPy array ---
    df = pd.DataFrame(data)

    # --- Handle date parsing ---
    if "date" in df.columns:
        if timeframe in ["daily", "weekly", "monthly", "yearly"]:
            df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce")
        else:  # intraday
            df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y %H:%M:%S", errors="coerce")

        # Move 'date' to front
        cols = ["date"] + [c for c in df.columns if c != "date"]
        df = df[cols]

    # --- Merge with existing Parquet if exists ---
    if parquet_path.exists():
        existing = pq.read_table(parquet_path).to_pandas()
        df = pd.concat([existing, df], ignore_index=True)
        df = df.drop_duplicates(subset=["date"]).sort_values("date")

    # Save to Parquet
    table = pa.Table.from_pandas(df)
    pq.write_table(table, parquet_path)

    # --- CSV saving (only for higher timeframes) ---
    if timeframe in ["weekly", "monthly", "yearly"]:
        if csv_path.exists():
            existing = pd.read_csv(csv_path, parse_dates=["date"])
            df = pd.concat([existing, df], ignore_index=True)
            df = df.drop_duplicates(subset=["date"]).sort_values("date")

        df.to_csv(csv_path, index=False)

    # --- Convert back to NumPy structured array for return ---
    return df.to_records(index=False)

def save_yearly_csv(data: dict, base_path: Path, base_filename: str, timeframe: str, exchange: str):
    """
    Save yearly CSVs using NumPy arrays instead of Polars.
    
    Parameters:
        data: dict containing "date", "open", "high", "low", "close", "volume", (optional) "open_interest"
        base_path: Path where year folders will be created
        base_filename: Symbol name
        timeframe: str -> '1min', '05min', '15min', 'hour', 'daily', 'weekly', 'monthly', 'yearly'
        exchange: str -> e.g. 'NSE'
    """
    if len(data.get("date", [])) == 0:
        return

    # --- Convert to structured array ---
    df = pd.DataFrame(data)

    # --- Date parsing ---
    if timeframe in ["1min", "05min", "15min", "hour"]:
        df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y %H:%M:%S", errors="coerce")
    else:
        df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce")

    # Drop NaT rows if any parse errors
    df = df.dropna(subset=["date"])

    # --- Extract year ---
    years = df["date"].dt.year.unique()

    for year in years:
        year_df = df[df["date"].dt.year == year].copy()

        # Ensure correct dtypes
        year_df = year_df.astype({
            "open": "float64",
            "high": "float64",
            "low": "float64",
            "close": "float64",
            "volume": "int64"
        })
        if "open_interest" in year_df.columns:
            year_df["open_interest"] = year_df["open_interest"].astype("int64")

        # Build year directory
        year_dir = base_path / str(year)
        year_dir.mkdir(parents=True, exist_ok=True)

        # File naming (same rule for now)
        csv_path = year_dir / f"{base_filename}-{exchange}-{timeframe}.csv"

        # --- Merge with existing if present ---
        if csv_path.exists():
            try:
                existing = pd.read_csv(csv_path, parse_dates=["date"])
                combined = pd.concat([existing, year_df], ignore_index=True)
                combined = combined.drop_duplicates(subset=["date"]).sort_values("date")
                combined.to_csv(csv_path, index=False)
            except Exception as e:
                logger.error(f"Error combining yearly CSV {csv_path}: {e}")
                year_df.to_csv(csv_path, index=False)
        else:
            year_df.to_csv(csv_path, index=False)

def resample_ohlc(data: dict, freq: str, is_intraday: bool = None):
    """
    Resample OHLCV data using NumPy + Pandas bridge.

    Parameters:
        data: dict containing 'date','open','high','low','close','volume'
        freq: str, pandas offset alias ('5T','15T','1H','1D','1W','1M')
        is_intraday: bool -> whether data is intraday or daily+

    Returns:
        NumPy structured array with resampled OHLCV
    """
    # --- Convert dict to pandas for datetime handling ---
    print("data in resample_ohlc: ", data)
    df = pd.DataFrame(data)

    # --- Parse datetime based on type ---
    if is_intraday:
        df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y %H:%M:%S", errors="coerce")
    else:
        df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce")

    df = df.dropna(subset=["date"]).sort_values("date")

    # --- Resample OHLCV ---
    df = df.set_index("date").resample(freq).agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum"
    }).dropna(how="any")  # drop incomplete periods

    # --- Format datetime column back ---
    df = df.reset_index()
    if is_intraday:
        df["date"] = df["date"].dt.strftime("%d-%m-%Y %H:%M:%S")
    else:
        df["date"] = df["date"].dt.strftime("%d-%m-%Y")

    # --- Return as NumPy structured array ---
    return df.to_records(index=False)            

# Convert timestamps to IST formatted strings
def format_timestamp(ts):
    dt_ist = datetime.fromtimestamp(ts, timezone.utc) + timedelta(hours=5, minutes=30)
    if dt_ist.hour == 0 and dt_ist.minute == 0 and dt_ist.second == 0:
        return dt_ist.strftime("%d-%m-%Y")
    # print("dt_ist: ", dt_ist)
    return dt_ist.strftime("%d-%m-%Y %H:%M:%S")

# =============================
# FETCH FUNCTIONS
# =============================
def rate_limit_safe_call(func, *args, **kwargs):
    retries = 5
    for attempt in range(retries):
        try:
            time.sleep(.2)
            return func(*args, **kwargs)
        except Exception as e:
            err_msg = str(e)
            if "DH-904" in err_msg or "Rate_Limit" in err_msg:
                wait = 2
                logger.warning(f"Rate limit hit. Retry {attempt+1}/{retries} after {wait}s")
                time.sleep(wait)
            else:
                raise

def fetch_daily(symbol_info, s, e):
    try:
        s, e = adjust_weekend(s), adjust_weekend(e)

        kwargs = {}

        if symbol_info.get("expiryCode") is not None:  # only for derivatives
            kwargs["expiry_code"] = 0

        data_dict = rate_limit_safe_call(
            dhan.historical_daily_data,
            symbol_info["security_id"],
            symbol_info["segment"],
            symbol_info["instrument"],
            s.strftime("%Y-%m-%d"),
            e.strftime("%Y-%m-%d"),
            **kwargs
        )

        # Extract data
        # raw_data = data_dict["data"]
        raw_data = data_dict.get("data", {})
        if not raw_data and "timestamp" not in raw_data and not raw_data["timestamp"]:
            logger.warning(f"No daily data for {symbol_info.get('symbol')} {s} to {e}")
            return None
        # Check for open_interest
        has_open_interest = "open_interest" in raw_data
        # print("raw_data: ", raw_data)
        timestamps = np.array([format_timestamp(ts) for ts in raw_data["timestamp"]])


        # Build NumPy array
        if has_open_interest:
            arr = np.column_stack((
                timestamps,
                np.array(raw_data["open"]),
                np.array(raw_data["high"]),
                np.array(raw_data["low"]),
                np.array(raw_data["close"]),
                np.array(raw_data["volume"]),
                np.array(raw_data["open_interest"]) if "open_interest" in raw_data else np.array([0] * len(timestamps))
            ))
            columns = ["date", "open", "high", "low", "close", "volume", "open_interest"]
        else:
            arr = np.column_stack((
                timestamps,
                np.array(raw_data["open"]),
                np.array(raw_data["high"]),
                np.array(raw_data["low"]),
                np.array(raw_data["close"]),
                np.array(raw_data["volume"])
            ))
            columns = ["date", "open", "high", "low", "close", "volume"]

        # Show result
        # print(columns)
        # print("arr in daily: ", arr)

        if arr.size == 0:
            return None
        else:
            # If input is NumPy array, convert to Polars DataFrame
            # arr = arr.sort("date")
            if isinstance(arr, np.ndarray):
                if columns is None:
                    raise ValueError("Column names must be provided when passing NumPy array")
                # print("arr in daily: ", arr)
                df = pl.DataFrame(
                    arr,
                    schema=list(zip(columns, [pl.Utf8] * len(columns)))
                )

                # print("df in daily: ", df)
                # input("Press Enter to continue...")
            # print("df in daily: ", df)
            for col in df.columns:
                # print("col: ", col)
                if col.lower() in ["date", "timestamp"]:
                    # Cast date & timestamp to Date
                    df = df.with_columns(pl.col(col).str.strptime(pl.Date, format="%d-%m-%Y").alias("date"))
                elif col.lower() in ["open_interest"]:
                    # Cast volume & open_interest to Int64
                    df = df.with_columns(pl.col(col).cast(pl.Int64))
                elif col.lower() in ["volume"]:
                    # Cast volume & open_interest to Int64
                    df = df.with_columns(pl.col(col).cast(pl.Float64).cast(pl.Int64))
                else:
                    # Cast numeric price columns to Float64
                    try:
                        df = df.with_columns(pl.col(col).cast(pl.Float64))
                    except Exception:
                        pass  # Skip if column is not numeric
            # print("df in daily after cast: ", df)
            return df

    except Exception as ex:
        logger.error(f"Daily fetch failed for {symbol_info.get('symbol')} | {ex}")
        return None

def fetch_intraday(symbol_info, s, e):
    try:
        s, e = adjust_weekend(s), adjust_weekend(e)
    
        kwargs = {}

        if symbol_info.get("expiryCode") is not None:  # only for derivatives
            kwargs["expiry_code"] = 0
        data_dict = rate_limit_safe_call(
            dhan.intraday_minute_data,
            symbol_info["security_id"],
            symbol_info["segment"],
            symbol_info["instrument"],
            s.strftime("%Y-%m-%d"),
            e.strftime("%Y-%m-%d"),
            1,  # interval in minutes
	        **kwargs
        )

        # Extract data
        # raw_data = data_dict["data"]
        raw_data = data_dict.get("data", {})
        # print("raw_data: ", raw_data)
        if not raw_data and "timestamp" not in raw_data and not raw_data["timestamp"]:
            logger.warning(f"No intraday data for {symbol_info.get('symbol')} {s} to {e}")
            return None
        # Check for open_interest
        has_open_interest = "open_interest" in raw_data
        # print("raw_data: ", raw_data["timestamp"])
        timestamps = np.array([format_timestamp(ts) for ts in raw_data["timestamp"]])
        # print("timestamps: ", timestamps)
        # Build NumPy array
        if has_open_interest:
            arr = np.column_stack((
                timestamps,
                np.array(raw_data["open"]),
                np.array(raw_data["high"]),
                np.array(raw_data["low"]),
                np.array(raw_data["close"]),
                np.array(raw_data["volume"]),
                np.array(raw_data["open_interest"])
            ))
            columns = ["date", "open", "high", "low", "close", "volume", "open_interest"]
        else:
            arr = np.column_stack((
                timestamps,
                np.array(raw_data["open"]),
                np.array(raw_data["high"]),
                np.array(raw_data["low"]),
                np.array(raw_data["close"]),
                np.array(raw_data["volume"])
            ))
            columns = ["date", "open", "high", "low", "close", "volume"]

        # Show result
        # print(columns)
        # print("arr in intraday: ", arr)

        # print("Intraday Data: ", data)

        # input("Press Enter to continue...")
        # print("arr in intraday: ", arr.size)
        if arr.size == 0:
            return None
        else:
            # print("arr in intraday: ", arr)
            # If input is NumPy array, convert to Polars DataFrame
            # arr = arr.sort("date")
            if isinstance(arr, np.ndarray):
                if columns is None:
                    raise ValueError("Column names must be provided when passing NumPy array")
                df = pl.DataFrame(
                    arr,
                    schema=list(zip(columns, [pl.Utf8] * len(columns)))
                )
                # df.columns = columns
            # print("df in intraday: ", df.columns, df)
            for col in df.columns:
                # logger.info(f"Column: {col}")
                # print("col: ", col)
                if col.lower() in ["date", "timestamp"]:
                    # Cast date & timestamp to Datetime
                    df = df.with_columns(pl.col(col).str.strptime(pl.Datetime(), format="%d-%m-%Y %H:%M:%S", strict=False).alias("date"))
                    logger.info(f"Cast date & timestamp to Datetime for {symbol_info['symbol']} ({asset_type}/{exchange_lower})")
                elif col.lower() in ["open_interest"]:
                    # Cast volume & open_interest to Int64
                    df = df.with_columns(pl.col(col).cast(pl.Int64))
                    logger.info(f"Cast open_interest to Int64 for {symbol_info['symbol']} ({asset_type}/{exchange_lower})")
                elif col.lower() in ["volume"]:
                    # Cast volume & open_interest to Int64
                    df = df.with_columns(pl.col(col).cast(pl.Float64).cast(pl.Int64))
                    logger.info(f"Cast volume to Int64 for {symbol_info['symbol']} ({asset_type}/{exchange_lower})")
                else:
                    # Cast numeric price columns to Float64
                    try:
                        df = df.with_columns(pl.col(col).cast(pl.Float64))
                        logger.info(f"Cast {col} to Float64 for {symbol_info['symbol']} ({asset_type}/{exchange_lower})")
                    except Exception:
                        pass  # Skip if column is not numeric
            # print("df in intraday after cast: ", df)
            return df

        # if "date" in arr.dtype.names:
        #     # arr = arr.with_columns(
        #     #     pl.col("timestamp").map_elements(epoch_to_ist_datetime, return_dtype=pl.Utf8).alias("date")
        #     # )
        #     return arr
        # else:
        #     logger.error(f"'timestamp' column missing for {symbol_info['symbol']} — skipping date mapping")
        #     return None

        # df = df.with_columns(pl.col("timestamp").map_elements(epoch_to_ist_datetime, return_dtype=pl.Utf8).alias("date"))
        # return df
    except Exception as ex:
        logger.error(f"Intraday fetch failed for {symbol_info.get('symbol')} | {ex}")
        return None

# =============================
# MAIN SCRIPT
# =============================
logger.info("===== DHAN ETL STARTED =====")

with open(METADATA_FILE, "r") as f:
    symbols_meta = json.load(f)

for sym, ex_data in symbols_meta.items():
    for exch, segs in ex_data["exchanges"].items():
        for seg_type, sym_info in segs.items():
            sym_info["symbol"] = sym

            # Determine asset type and base filename
            segment = sym_info["segment"]
            instrument = sym_info["instrument"]
            exchange_lower = exch.lower()
            
            if segment in ["NSE_EQ", "BSE_EQ"]:
                if instrument == "EQUITY":
                    asset_type = "equity"
                base_filename = sym
            elif segment in ["IDX_I"]:
                if instrument == "INDEX":
                    asset_type = "index"
                # else:
                #     logger.warning(f"Unknown instrument {instrument} for {sym}, skipping")
                #     continue
                base_filename = sym
            elif segment in ["NSE_FNO", "BSE_FNO"]:
                if instrument in ["FUTIDX", "FUTSTK"]:
                    asset_type = "futures"
                    expiry = sym_info.get("expiry", "unknown")
                    base_filename = f"{sym}-{expiry}"
                elif instrument in ["OPTIDX", "OPTSTK"]:
                    asset_type = "options"
                    option_type = sym_info.get("type", "unknown")
                    expiry = sym_info.get("expiry", "unknown")
                    strike = sym_info.get("strike", "unknown")
                    base_filename = f"{sym}-{expiry}-{strike}-{option_type}"
                else:
                    logger.warning(f"Unknown instrument {instrument} for {sym}, skipping")
                    continue
            else:
                logger.warning(f"Unknown segment {segment} for {sym}, skipping")
                continue

            logger.info(f"Start Processing {sym} ({asset_type}/{exchange_lower})")

            today = datetime.today()
            print("daily_from_date: ", sym_info.get("daily_from_date"))
            # DAILY
            if sym_info.get("daily_from_date") not in ["Null", "null", "", None]:
                logger.info(f"Start Processing Daily Data for {sym} ({asset_type}/{exchange_lower})")
                d_start = datetime.strptime(sym_info.get("daily_from_date"), "%Y-%m-%d")
                d_end = today
                daily_file = BASE_PATH / asset_type / exchange_lower / f"{base_filename}-daily"
                print("daily_file: ", daily_file)
                while d_start <= d_end:
                    s, e = d_start, min(d_start + timedelta(days=MAX_DAILY_DAYS-1), d_end)
                    # file_path = BASE_PATH / "equity" / exch.lower() / f"{sym}-daily"
                    logger.info(f"Looping Daily Data for {sym} from {s} to {e} ({asset_type}/{exchange_lower})")
                    existing_dates = load_existing_dates(daily_file.with_suffix(".parquet"))
                    date_range = {(d_start + timedelta(days=i)).strftime("%d-%m-%Y") for i in range((e - d_start).days+1)}
                    if date_range.issubset(existing_dates):
                        logger.info(f"Skipping daily {sym} {s} to {e} — already in filesystem")
                    else:
                        daily_df = fetch_daily(sym_info, s, e)
                        if daily_df is not None:
                            # save_dual(daily_df, file_path)
                            # save_dual(resample_ohlc(daily_df, "1w", is_intraday=False), BASE_PATH / "equity" / exch.lower() / f"{sym}-weekly")
                            # save_dual(resample_ohlc(daily_df, "1mo", is_intraday=False), BASE_PATH / "equity" / exch.lower() / f"{sym}-monthly")
                            # save_dual(resample_ohlc(daily_df, "1y", is_intraday=False), BASE_PATH / "equity" / exch.lower() / f"{sym}-yearly")
                            combined_daily = save_dual(daily_df, daily_file, "daily")
                            print("daily_file: ", daily_file, "base_filename: ", base_filename)
                            save_yearly_csv(combined_daily, daily_file.parent, base_filename, "daily", exchange_lower)
                    d_start = e + timedelta(days=1)
                    logger.info(f"End Looping Daily Data for {sym} from {s} to {e} ({asset_type}/{exchange_lower})")
                logger.info(f"End Daily Data for {sym} ({asset_type}/{exchange_lower})")
                # Resample daily to weekly/monthly/yearly after all chunks
                daily_parquet = daily_file.with_suffix(".parquet")
                if daily_parquet.exists():
                    daily_data = pl.read_parquet(daily_parquet)
                    # Weekly
                    logger.info(f"Start Resampling Weekly Data for {sym} ({asset_type}/{exchange_lower})")
                    weekly_df = resample_ohlc(daily_data, "1w", False)
                    # print("weekly df: ", weekly_df)
                    weekly_file_joined = os.path.join(BASE_PATH, asset_type, exchange_lower, f"{base_filename}-weekly")
                    weekly_file = Path(weekly_file_joined)
                    # print("weekly file: ", weekly_file)
                    combined_weekly = save_dual(weekly_df, weekly_file, "weekly")
                    # print("weekly combined: ", combined_weekly)
                    logger.info(f"End Resampling Weekly Data for {sym} ({asset_type}/{exchange_lower})")
                    # save_yearly_csv(combined_weekly, weekly_file.parent, base_filename, "weekly", exchange_lower)
                    # Monthly
                    logger.info(f"Start Resampling Monthly Data for {sym} ({asset_type}/{exchange_lower})")
                    monthly_df = resample_ohlc(daily_data, "1mo", False)
                    monthly_file = os.path.join(BASE_PATH, asset_type, exchange_lower, f"{base_filename}-monthly")
                    monthly_file = Path(monthly_file)
                    combined_monthly = save_dual(monthly_df, monthly_file, "monthly")
                    logger.info(f"End Resampling Monthly Data for {sym} ({asset_type}/{exchange_lower})")
                    # save_yearly_csv(combined_monthly, monthly_file.parent, base_filename, "monthly", exchange_lower)
                    
                    # Yearly
                    logger.info(f"Start Resampling Yearly Data for {sym} ({asset_type}/{exchange_lower})")
                    yearly_df = resample_ohlc(daily_data, "1y", False)
                    yearly_file = BASE_PATH / asset_type / exchange_lower / f"{base_filename}-yearly"
                    combined_yearly = save_dual(yearly_df, yearly_file, "yearly")
                    logger.info(f"End Resampling Yearly Data for {sym} ({asset_type}/{exchange_lower})")
                    # save_yearly_csv(combined_yearly, yearly_file.parent, base_filename, "yearly", exchange_lower)
                logger.info(f"Daily data saved for {sym}")
            else:
                logger.warning(f"Daily data not available for {sym}, skipping")
            # time.sleep(.2)
            # INTRADAY
            print("intraday_from_date: ", sym_info.get("intraday_from_date"))
            if sym_info.get("intraday_from_date") not in ["Null", "null", "", None]:
                logger.info(f"Start Processing Intraday Data of 1min for {sym} ({asset_type}/{exchange_lower})")
                m_start = datetime.strptime(sym_info.get("intraday_from_date"), "%Y-%m-%d")
                m_end = today

                intraday_file = BASE_PATH / asset_type / exchange_lower / f"{base_filename}-1min"

                while m_start <= m_end:
                    s, e = m_start, min(m_start + timedelta(days=MAX_MIN_DAYS-1), m_end)
                    # file_path = BASE_PATH / "equity" / exch.lower() / f"{sym}-1min"
                    # existing_dates = load_existing_dates(file_path.with_suffix(".parquet"))
                    logger.info(f"Looping Intraday Data of 1 min for {sym} from {s} to {e} ({asset_type}/{exchange_lower})")
                    existing_dates = load_existing_dates(intraday_file.with_suffix(".parquet"))
                    date_range = {(m_start + timedelta(days=i)).strftime("%d-%m-%Y %H:%M") for i in range((e - m_start).days+1)}
                    if date_range.issubset(existing_dates):
                        logger.info(f"Skipping intraday {sym} {s} to {e}")
                    else:
                        minute_df = fetch_intraday(sym_info, s, e)
                        if minute_df is not None:
                            # save_dual(minute_df, file_path)
                            # save_dual(resample_ohlc(minute_df, "5m"), BASE_PATH / "equity" / exch.lower() / f"{sym}-5min")
                            # save_dual(resample_ohlc(minute_df, "15m"), BASE_PATH / "equity" / exch.lower() / f"{sym}-15min")
                            # save_dual(resample_ohlc(minute_df, "1h"), BASE_PATH / "equity" / exch.lower() / f"{sym}-hour")
                            combined_1min = save_dual(minute_df, intraday_file)
                            save_yearly_csv(combined_1min, intraday_file.parent, base_filename, "1min", exchange_lower)

                    m_start = e + timedelta(days=1)
                    logger.info(f"End Looping Intraday Data of 1 min for {sym} from {s} to {e} ({asset_type}/{exchange_lower})")
                # time.sleep(.2)
                logger.info(f"End Processing Intraday Data of 1 min for {sym} ({asset_type}/{exchange_lower})")
                # Resample intraday after all chunks
                intraday_parquet = intraday_file.with_suffix(".parquet")
                logger.info(f"Start Resampling Intraday Data of 5 min for {sym} ({asset_type}/{exchange_lower})")
                if intraday_parquet.exists():
                    intraday_data = pl.read_parquet(intraday_parquet)
                    
                    # 5min
                    logger.info(f"Start Resampling Intraday Data of 5 min for {sym} ({asset_type}/{exchange_lower})")
                    df_5min = resample_ohlc(intraday_data, "05m", is_intraday=True)
                    file_5min = BASE_PATH / asset_type / exchange_lower / f"{base_filename}-05min"
                    combined_5min = save_dual(df_5min, file_5min)
                    save_yearly_csv(combined_5min, file_5min.parent, base_filename, "05min", exchange_lower)
                    logger.info(f"End Resampling Intraday Data of 5 min for {sym} ({asset_type}/{exchange_lower})")

                    # 15min
                    logger.info(f"Start Resampling Intraday Data of 15 min for {sym} ({asset_type}/{exchange_lower})")
                    df_15min = resample_ohlc(intraday_data, "15m", is_intraday=True)
                    file_15min = BASE_PATH / asset_type / exchange_lower / f"{base_filename}-15min"
                    combined_15min = save_dual(df_15min, file_15min)
                    save_yearly_csv(combined_15min, file_15min.parent, base_filename, "15min", exchange_lower)
                    logger.info(f"End Resampling Intraday Data of 15 min for {sym} ({asset_type}/{exchange_lower})")
                    
                    # 60min
                    logger.info(f"Start Resampling Intraday Data of 60 min for {sym} ({asset_type}/{exchange_lower})")
                    df_60min = resample_ohlc(intraday_data, "1h", is_intraday=True)
                    file_60min = BASE_PATH / asset_type / exchange_lower / f"{base_filename}-hour"
                    combined_60min = save_dual(df_60min, file_60min)
                    save_yearly_csv(combined_60min, file_60min.parent, base_filename, "hour", exchange_lower)
                    logger.info(f"End Resampling Intraday Data of 60 min for {sym} ({asset_type}/{exchange_lower})")
                logger.info(f"Intraday data saved for {sym}")
            else:
                logger.warning(f"Intraday data not available for {sym}, skipping")

logger.info("===== DHAN ETL FINISHED =====")