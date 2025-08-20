import os
import json
import time
import logging
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from pathlib import Path

import pytz
import numpy as np
import pandas as pd

from dhanhq import dhanhq

# ==== CONFIG ====
# CLIENT_ID = "YOUR_DHAN_CLIENT_ID"
# API_KEY = "YOUR_DHAN_API_KEY"

CLIENT_ID = "1107454643"
API_KEY = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzUxMiJ9.eyJpc3MiOiJkaGFuIiwicGFydG5lcklkIjoiIiwiZXhwIjoxNzU1ODg2NzUxLCJ0b2tlbkNvbnN1bWVyVHlwZSI6IlNFTEYiLCJ3ZWJob29rVXJsIjoiIiwiZGhhbkNsaWVudElkIjoiMTEwNzQ1NDY0MyJ9.qJwibbeCPcQm5SW-pjh7vAFIsEA8BQhHYyL9pPm14YSojF2cvW94HOjkrdHxsTIN1rPe8hHnnHX4baFrxSpHHA"

METADATA_FILE = "./utils/symbols_structure_v3.json"

BASE_PATH = Path("data")
LOG_PATH = Path("Logs")
LOG_PATH.mkdir(parents=True, exist_ok=True)

MAX_DAILY_DAYS = 365
MAX_MIN_DAYS = 89
IST = pytz.timezone("Asia/Kolkata")

# ==== LOGGING ====
logger = logging.getLogger("DhanMainETL")
logger.setLevel(logging.DEBUG)
ch = logging.StreamHandler()
ch.setLevel(logging.INFO)
formatter = logging.Formatter("[%(asctime)s] %(levelname)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
ch.setFormatter(formatter)
logger.addHandler(ch)

# ==== INIT CLIENT ====
dhan = dhanhq(CLIENT_ID, API_KEY)

# ==== TIME HELPERS ====
def adjust_weekend(date):
    if date.weekday() == 5:  # Saturday
        return date - timedelta(days=1)
    elif date.weekday() == 6:  # Sunday
        return date + timedelta(days=1)
    return date

def epoch_to_ist_datetime(epoch_seconds):
    if epoch_seconds is None:
        return None
    utc_dt = datetime.fromtimestamp(float(epoch_seconds), timezone.utc)
    ist_dt = utc_dt.astimezone(IST)
    return ist_dt

# ==== DATA HELPERS ====
# def flatten_dhan_response(data):
#     """Handles both list-of-dict and nested format"""
#     if isinstance(data, list) and data and isinstance(data[0], dict) and "data" in data[0]:
#         raw = data[0]["data"]
#         n = len(raw.get("timestamp", []))
#         if n == 0:
#             return []
#         fields = list(raw.keys())
#         return [{field: raw[field][i] for field in fields} for i in range(n)]
#     return data

def flatten_dhan_response(data):
    """
    Handles Dhan API formats:
    1. List of dicts [{...}, {...}]
    2. [{'data': {...}}] nesting
    3. Dict with 'data' containing parallel arrays (columnar format)
    """
    # Case 3: dict with 'data' containing arrays
    if isinstance(data, dict) and "data" in data and isinstance(data["data"], dict):
        print("i am in Case 3")
        raw = data["data"]
        n = len(raw.get("timestamp", []))
        if n == 0:
            return []
        fields = list(raw.keys())
        # Convert column arrays into row dicts
        return [{field: raw[field][i] for field in fields} for i in range(n)]

    # Case 2: list with nested dict under 'data'
    if isinstance(data, list) and data and isinstance(data[0], dict) and "data" in data[0]:
        print("i am in Case 2")
        raw = data[0]["data"]
        n = len(raw.get("timestamp", []))
        if n == 0:
            return []
        fields = list(raw.keys())
        return [{field: raw[field][i] for field in fields} for i in range(n)]

    # Case 1: already list of dicts
    if isinstance(data, list):
        print("i am in Case 1")
        return data

    return []

def json_to_numpy(data, is_intraday=False):
    """Convert flattened JSON to numpy structured array in IST"""
    print("data in json_to_numpy", data)
    rows = flatten_dhan_response(data)
    print("rows", rows)
    if not rows:
        return None
    timestamps = []
    open_, high_, low_, close_, volume = [], [], [], [], []

    for r in rows:
        ts = epoch_to_ist_datetime(r["timestamp"])
        timestamps.append(ts)
        open_.append(float(r["open"]))
        high_.append(float(r["high"]))
        low_.append(float(r["low"]))
        close_.append(float(r["close"]))
        volume.append(int(r["volume"]))

    # Create structured numpy array
    dtype = [
        ('datetime', 'datetime64[ns]'),
        ('open', 'f8'),
        ('high', 'f8'),
        ('low', 'f8'),
        ('close', 'f8'),
        ('volume', 'i8')
    ]
    arr = np.zeros(len(timestamps), dtype=dtype)
    arr['datetime'] = np.array(timestamps, dtype='datetime64[ns]')
    arr['open'] = open_
    arr['high'] = high_
    arr['low'] = low_
    arr['close'] = close_
    arr['volume'] = volume
    print("arr in json_to_numpy", arr)
    return arr

def save_csv_numpy(ndarray, filepath):
    """Save numpy structured array to CSV"""
    df = pd.DataFrame(ndarray)
    if os.path.exists(filepath):
        df_existing = pd.read_csv(filepath, parse_dates=['datetime'])
        df_combined = pd.concat([df_existing, df]).drop_duplicates(subset=['datetime']).sort_values('datetime')
        df_combined.to_csv(filepath, index=False)
    else:
        df.sort_values('datetime').to_csv(filepath, index=False)

def resample_numpy(ndarray, freq):
    """Resample numpy structured array using pandas for simplicity"""
    df = pd.DataFrame(ndarray).set_index('datetime')
    ohlc_dict = {
        'open': 'first',
        'high': 'max',
        'low': 'min',
        'close': 'last',
        'volume': 'sum'
    }
    df_resampled = df.resample(freq, label='left', closed='left').apply(ohlc_dict).dropna()
    return df_resampled.reset_index().to_records(index=False)

# ==== API CALL HELPERS ====
def rate_limit_safe_call(func, *args, **kwargs):
    retries = 5
    for attempt in range(retries):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            if "DH-904" in str(e) or "Rate_Limit" in str(e):
                wait = (attempt + 1) * 2
                logger.warning(f"Rate limit hit. Retry {attempt+1}/{retries} after {wait}s")
                time.sleep(wait)
            else:
                raise

def fetch_daily(symbol_info, s, e):
    s, e = adjust_weekend(s), adjust_weekend(e)
    kwargs = {}
    if symbol_info.get("expiryCode") is not None:
        kwargs["expiry_code"] = 0
    data = rate_limit_safe_call(
        dhan.historical_daily_data,
        symbol_info["security_id"],
        symbol_info["segment"],
        symbol_info["instrument"],
        s.strftime("%Y-%m-%d"),
        e.strftime("%Y-%m-%d"),
        **kwargs
    )
    return json_to_numpy(data, is_intraday=False)

def fetch_intraday(symbol_info, s, e):
    s, e = adjust_weekend(s), adjust_weekend(e)
    data = rate_limit_safe_call(
        dhan.intraday_minute_data,
        symbol_info["security_id"],
        symbol_info["segment"],
        symbol_info["instrument"],
        s.strftime("%Y-%m-%d"),
        e.strftime("%Y-%m-%d"),
        1  # 1 min interval
    )
    return json_to_numpy(data, is_intraday=True)

# ==== MAIN LOGIC ====
if __name__ == "__main__":
    logger.info("===== DHAN MAIN ETL (NUMPY) STARTED =====")

    with open(METADATA_FILE, "r") as f:
        symbols_meta = json.load(f)

    today = datetime.now(IST)

    for sym, ex_data in symbols_meta.items():
        for exch, segs in ex_data["exchanges"].items():
            for seg_type, sym_info in segs.items():
                sym_info["symbol"] = sym
                logger.info(f"Processing {sym} ({exch} - {seg_type})")

                # DAILY
                # d_start = datetime.strptime(sym_info["daily_from_date"], "%Y-%m-%d")
                # d_end = today

                today = datetime.now(IST)

                # Make start date IST-aware
                d_start = IST.localize(datetime.strptime(sym_info["daily_from_date"], "%Y-%m-%d"))
                d_end = today

                while d_start <= d_end:
                    s, e = d_start, min(d_start + timedelta(days=MAX_DAILY_DAYS-1), d_end)
                    arr = fetch_daily(sym_info, s, e)
                    print("arr", arr)
                    if arr is not None:
                        daily_path = BASE_PATH + "\\EQUITY\\" + f"{sym}-daily.csv"
                        print("daily_path", daily_path)
                        save_csv_numpy(arr, daily_path)

                        save_csv_numpy(resample_numpy(arr, "W"), BASE_PATH + "\\EQUITY\\" + f"{sym}-weekly.csv")
                        save_csv_numpy(resample_numpy(arr, "M"), BASE_PATH + "\\EQUITY\\" + f"{sym}-monthly.csv")
                        save_csv_numpy(resample_numpy(arr, "Y"), BASE_PATH + "\\EQUITY\\" + f"{sym}-yearly.csv")
                    d_start = e + timedelta(days=1)

                # INTRADAY
                today = datetime.now(IST)
                m_start = IST.localize(datetime.strptime(sym_info["intraday_from_date"], "%Y-%m-%d"))
                m_end = today

                while m_start <= m_end:
                    s, e = m_start, min(m_start + timedelta(days=MAX_MIN_DAYS-1), m_end)
                    arr = fetch_intraday(sym_info, s, e)
                    if arr is not None:
                        save_csv_numpy(arr, BASE_PATH + "\\EQUITY\\" + f"{sym}-1min.csv")
                        save_csv_numpy(resample_numpy(arr, "5T"), BASE_PATH + "\\EQUITY\\" + f"{sym}-5min.csv")
                        save_csv_numpy(resample_numpy(arr, "15T"), BASE_PATH + "\\EQUITY\\" + f"{sym}-15min.csv")
                        save_csv_numpy(resample_numpy(arr, "60T"), BASE_PATH + "\\EQUITY\\" + f"{sym}-hourly.csv")
                    m_start = e + timedelta(days=1)

    logger.info("===== DHAN MAIN ETL (NUMPY) FINISHED =====")
