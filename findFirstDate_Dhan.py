# from fetch_data import fetch_intraday, fetch_historical, fetch_historical_fno, fetch_intraday_fno
from datetime import datetime, timedelta
import json
from dhanhq import dhanhq
import time
import logging
from pathlib import Path
from logging.handlers import RotatingFileHandler

# =============================
# CONFIG
# =============================
client_id = "1107454643"
access_token = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzUxMiJ9.eyJpc3MiOiJkaGFuIiwicGFydG5lcklkIjoiIiwiZXhwIjoxNzU1ODg2NzUxLCJ0b2tlbkNvbnN1bWVyVHlwZSI6IlNFTEYiLCJ3ZWJob29rVXJsIjoiIiwiZGhhbkNsaWVudElkIjoiMTEwNzQ1NDY0MyJ9.qJwibbeCPcQm5SW-pjh7vAFIsEA8BQhHYyL9pPm14YSojF2cvW94HOjkrdHxsTIN1rPe8hHnnHX4baFrxSpHHA"
dhan = dhanhq(client_id,access_token)
LOG_PATH = Path("Logs")
LOG_PATH.mkdir(parents=True, exist_ok=True)

# =============================
# LOGGING SETUP
# =============================
logger = logging.getLogger("DhanETL")
logger.setLevel(logging.DEBUG)

# File logger with rotation
file_handler = RotatingFileHandler(
    LOG_PATH / "findFirstDate_Dhan.log", maxBytes=5_000_000, backupCount=5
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

def adjust_weekend_date(date: datetime) -> datetime:
    """
    Adjusts the input date if it's a weekend:
    - If Saturday, return the previous Friday.
    - If Sunday, return the following Monday.
    - Otherwise, return the date unchanged.
    
    Parameters:
        date (datetime): The date to check and adjust.
        
    Returns:
        datetime: The adjusted date.
    """
    weekday = date.weekday()  # Monday=0, Sunday=6
    
    if weekday == 5:  # Saturday
        return date - timedelta(days=1)
    elif weekday == 6:  # Sunday
        return date + timedelta(days=1)
    else:
        return date

def find_first_intraday_date(security_id, segment, instrument, interval, max_lookback_days, expiryCode=None, oi=None):
    today = datetime.now()
    low = today - timedelta(days=max_lookback_days)
    high = today
    chunk_days = 4
    # 'historical_daily_data'
    # 'intraday_minute_data'

    def has_data(start_date):
        end_date = start_date + timedelta(days=chunk_days - 1)
        print(start_date, end_date, security_id, segment, instrument, interval)
        if expiryCode is not None:
            data = dhan.intraday_minute_data(
                security_id,
                segment,
                instrument,
                start_date.strftime("%Y-%m-%d"),
                end_date.strftime("%Y-%m-%d"),
                interval=1
                # expiry_code=0,
                # oi=True
            )
        else:
            data = dhan.intraday_minute_data(
                security_id,
                segment,
                instrument,
                start_date.strftime("%Y-%m-%d"),
                end_date.strftime("%Y-%m-%d"),
                interval=1
            )
        # print(data.keys(), data.get("status"), data.get("remarks"))
        # exit(0)
        # if the call failed, payload["status"] might be "failure"
        if data.get("status") != "success":
            return False

        # check that there *is* at least one data point
        data_points = data.get("data")  
        return bool(data_points)

    # Binary search
    result_date = None
    while (high - low).days > chunk_days:
        mid = low + (high - low) // 2
        mid = adjust_weekend_date(mid)
        # print(f"Trying range: {mid.strftime('%Y-%m-%d')} to {(mid + timedelta(days=chunk_days - 1)).strftime('%Y-%m-%d')}")
        # print("has_data(mid): ", mid)
        if has_data(mid):
            high = mid
            result_date = mid
            # print("result_date in if : ", result_date)
        else:
            low = mid + timedelta(days=1)
        time.sleep(0.2)
        # print("result_date: ", result_date)
    if result_date is None:
        result_date = mid - timedelta(days=1)
    result_date = adjust_weekend_date(result_date)
    # print("Final result_date: ", result_date)

    # Linear scan on last chunk window
    # print("Doing final linear scan...")
    # for i in range(chunk_days):
    #     check_date = low + timedelta(days=i)
    #     if has_data(check_date):
    #         return check_date.strftime("%Y-%m-%d")
    #     time.sleep(0.2)

    return result_date.date().isoformat() if result_date else None

def filter_by_series(obj):
    """
    Recursively filters the JSON to keep only dicts that have
    'series' in allowed_series. If 'series' isn't found, deeper
    structures are processed.
    """
    if isinstance(obj, dict):
        # Direct match?
        # obj["segment"]
        if "series" in obj and obj["series"] in allowed_series:
            return obj
        
        # Otherwise, try filtering child elements
        new_dict = {}
        for k, v in obj.items():
            filtered = filter_by_series(v)
            if filtered:
                new_dict[k] = filtered
        return new_dict if new_dict else None

    elif isinstance(obj, list):
        filtered_list = []
        for item in obj:
            filtered = filter_by_series(item)
            if filtered:
                filtered_list.append(filtered)
        return filtered_list if filtered_list else None

    # Not dict or list → leave untouched
    return None


def find_first_daily_date(security_id, segment, instrument, max_lookback_days, expiryCode=None, oi=None):
    # print("expiryCode: ", expiryCode)
    today = datetime.now()
    low = today - timedelta(days=max_lookback_days)
    high = today
    chunk_days = 4

    def has_data(start_date):
      end_date = start_date + timedelta(days=chunk_days - 1)
      print(start_date, end_date, security_id, segment, instrument)
      # fetch_historical_options(security_id, segment, instrument, expiryCode, from_date, to_date)
      if expiryCode is not None:
        # print("expiryCode: ", expiryCode)
        data = dhan.historical_daily_data(
          security_id,
          segment,
          instrument,
          start_date.strftime("%Y-%m-%d"),
          end_date.strftime("%Y-%m-%d"),
          expiry_code=0
        )
      else: 
        data = dhan.historical_daily_data(
          security_id,
          segment, 
          instrument,
          start_date.strftime("%Y-%m-%d"), 
          end_date.strftime("%Y-%m-%d")
        )
      # data = fetch_intraday(
          #     security_id,
          #     segment,
          #     instrument,
          #     interval,
          #     start_date.strftime("%Y-%m-%d"),
          #     end_date.strftime("%Y-%m-%d")
          # )
          # print(data)
      # return bool(data.get("status"))
      # print(data.get("status"))
      if data.get("status") != "success":
        return False

      # check that there *is* at least one data point
      data_points = data.get("data")  
      return bool(data_points)

    # Binary search
    result_date = None
    while (high - low).days > chunk_days:
      # print("low: ", low)
      # print("high: ", high)
      mid = low + (high - low) // 2
      mid = adjust_weekend_date(mid)
      # print(f"Trying range: {mid.strftime('%Y-%m-%d')} to {(mid + timedelta(days=chunk_days - 1)).strftime('%Y-%m-%d')}")
      if has_data(mid):
        high = mid
        result_date = mid
      else:
        low = mid + timedelta(days=1)
      time.sleep(0.2)
      # print("result_date: ", result_date)
    # print("Final result_date: ", result_date)
    return result_date.date().isoformat() if result_date != None else None
  # Linear scan on last chunk window
    # print("Doing final linear scan...")
    # for i in range(chunk_days):
    #     check_date = low + timedelta(days=i)
    #     if has_data(check_date):
    #         return check_date.strftime("%Y-%m-%d")
    #     else:
    #         check_date = low - timedelta(days=i)
    #         return check_date.strftime("%Y-%m-%d")
    #     time.sleep(0.2)

    return result_date.strftime("%Y-%m-%d") if result_date else None

def update_dates_in_json(big_json):
  # For each symbol

  for symbol, data in big_json.items():
    
    # print("symbol: ", symbol, "data: ", data)

    # --- E Q U I T Y ---
    if 'exchanges' in data:
      for exch_name, exch_data in data['exchanges'].items():
        if 'equity' in exch_data:
          eq = exch_data['equity']
          print(symbol)
          logger.info(f"Starting equity: {symbol}")
          # Get dates
          if not eq['intraday_from_date'] or eq['intraday_from_date'] in ["Null", "", "2025-08-04"]:
            date = find_first_intraday_date(eq['security_id'], eq['segment'], eq['instrument'], '1', 3650)
            eq['intraday_from_date'] = date
            # print("eq['intraday_from_date']: ", eq['intraday_from_date'])
            logger.info(f"{symbol} intraday_from_date: {eq['intraday_from_date']}")
          if not eq['daily_from_date'] or eq['daily_from_date'] in ["Null", "", "2025-08-04"]:
            daily_date = find_first_daily_date(eq['security_id'], eq['segment'], eq['instrument'], 12775)
            eq['daily_from_date'] = daily_date
            # print("eq['daily_from_date']: ", eq['daily_from_date'])
            logger.info(f"{symbol} daily_from_date: {eq['daily_from_date']}")
          logger.info(f"Finished equity: {symbol}")

    # --- I N D E X ---
    if 'exchanges' in data:
      for exch_name, exch_data in data['exchanges'].items():
        if 'index' in exch_data:
          inx = exch_data['index']
          logger.info(f"Starting index: {symbol}")
          # Get dates
          if not inx['intraday_from_date'] or inx['intraday_from_date'] in ["Null", "", "2025-08-04"]:
            date = find_first_intraday_date(inx['security_id'], inx['segment'], inx['instrument'], '1', 3650)
            inx['intraday_from_date'] = date
            # print("eq['intraday_from_date']: ", eq['intraday_from_date'])
            logger.info(f"{symbol} intraday_from_date: {inx['intraday_from_date']}")
          if not inx['daily_from_date'] or inx['daily_from_date'] in ["Null", "", "2025-08-04"]:
            daily_date = find_first_daily_date(inx['security_id'], inx['segment'], inx['instrument'], 12775)
            inx['daily_from_date'] = daily_date
            # print("eq['daily_from_date']: ", eq['daily_from_date'])
            logger.info(f"{symbol} daily_from_date: {inx['daily_from_date']}")
          logger.info(f"Finished index: {symbol}")

    # --- F U T U R E S ---
    if 'exchanges' in data:
      for exch_name, exch_data in data['exchanges'].items():
        if 'futures' in exch_data:
          fut = exch_data['futures']
          print("fut: ", fut)
          for exp in fut.get('expiries', []):
            print("exp: ", exp)
            expiry_date = exp.get('expiry_date')
            logger.info(f"Starting futures: {symbol} expiry_date: {expiry_date}")
            # input("Press Enter to continue...")
            if not exp['intraday_from_date'] or exp['intraday_from_date'] in ["null", "Null", "", "2025-08-04"]:
              date = find_first_intraday_date(exp['security_id'], fut['segment'], fut['instrument'], '1', 365, expiry_date)
              exp['intraday_from_date'] = date
              # print("exp['intraday_from_date']: ", exp['intraday_from_date'])
              logger.info(f"{exp.get('name')} intraday_from_date: {exp['intraday_from_date']}")
            if not exp['daily_from_date'] or exp['daily_from_date'] in ["null", "Null", "", "2025-08-04"]:
              daily_date = find_first_daily_date(exp['security_id'], fut['segment'], fut['instrument'], 365, expiry_date)
              exp['daily_from_date'] = daily_date
              # print("exp['daily_from_date']: ", exp['daily_from_date'])
              logger.info(f"{exp.get('name')} daily_from_date: {exp['daily_from_date']}")
          logger.info(f"Finished futures: {symbol} expiry_date: {expiry_date}")
        logger.info(f"Finished futures: {symbol}")

    # --- O P T I O N S ---
    if 'exchanges' in data:
      for exch_name, exch_data in data['exchanges'].items(): 
        if 'options' in exch_data:
          opt = exch_data['options']
          for exp in opt.get('expiries', []):
            expiry_date = exp.get('expiry_date')
            # print("expiry_date: ", expiry_date)
            for strike, contracts in exp.get('contracts', {}).items():
              for contract in contracts:
                logger.info(f"Starting options: {contract['name']} expiry_date: {expiry_date} strike: {strike}")
                if not contract['intraday_options_from_date'] or contract['intraday_options_from_date'] in ["null", "Null", "", "2025-08-04"]:
                  date = find_first_intraday_date(
                    contract['security_id'], opt['segment'], opt['instrument'], '1', 150, expiry_date
                  )
                  contract['intraday_options_from_date'] = date
                  logger.info(f"{contract['name']} intraday_options_from_date: {contract['intraday_options_from_date']}")
                  # print(contract['intraday_options_from_date'])
                if not contract['daily_options_from_date'] or contract['daily_options_from_date'] in ["null", "Null", "", "2025-08-04"]:
                  daily_date = find_first_daily_date(contract['security_id'], opt['segment'], opt['instrument'], 150, expiry_date)
                  contract['daily_options_from_date'] = daily_date
                  # print(contract['daily_options_from_date'])
                  logger.info(f"{contract['name']} daily_options_from_date: {contract['daily_options_from_date']}")
                logger.info(f"Finished options: {symbol} expiry_date: {expiry_date} strike: {strike}")
              logger.info(f"Finished options: {symbol} expiry_date: {expiry_date}")
  return big_json

input_file = ".\\utils\\symbols_structure_test_v2.json"
allowed_series = {'A', 'B', 'EQ', 'X', 'NA'}


with open(input_file, 'r', encoding='utf-8') as f:
    big_json = json.load(f)

filtered_data = filter_by_series(big_json)
print("filtered_data: ", filtered_data)
# input("Press Enter to continue...")
symbol_json = update_dates_in_json(big_json)

output_file = ".\\utils\\symbols_structure_test_v3.json"
try:
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(symbol_json, f, indent=2)
    print(f"JSON data successfully written to {output_file}")
except Exception as e:
    print(f"Error writing JSON to file: {e}")


# intraday_bse_equity = find_first_intraday_date("523301", "BSE_EQ", "EQUITY", '1', 3650)
  # intraday_nse_equity = find_first_intraday_date("184", "NSE_EQ", "EQUITY", '1', 3650)
  # intraday_bse_fno_optstk = find_first_intraday_date("1108056", "BSE_FNO", "OPTSTK", '1', 150)
  # intraday_bse_fno_futstk = find_first_intraday_date("1108056", "BSE_FNO", "FUTSTK", '1', 365)
  # intraday_nse_fno_optstk = find_first_intraday_date("131185", "NSE_FNO", "OPTSTK", '1', 150)
  # intraday_nse_fno_futstk = find_first_intraday_date("53460", "NSE_FNO", "FUTSTK", '1', 365)

  # daily_bse_equity = find_first_daily_date("519091", "BSE_EQ", "EQUITY", 12775)
  # daily_nse_equity = find_first_daily_date("20092", "NSE_EQ", "EQUITY", 12775)
  # daily_bse_fno_optstk = find_first_daily_date("1108056", "BSE_FNO", "OPTSTK", 150, 1)
  # daily_bse_fno_futstk = find_first_daily_date("1108056", "BSE_FNO", "FUTSTK", 365, 1)
  # daily_nse_fno_optstk = find_first_daily_date("131185", "NSE_FNO", "OPTSTK", 150, 1)
  # daily_nse_fno_futstk = find_first_daily_date("53460", "NSE_FNO", "FUTSTK", 365, 1)

  # print("intraday_bse_equity: ", intraday_bse_equity)
  # print("intraday_nse_equity: ", intraday_nse_equity)
  # print("intraday_bse_fno_optstk: ", intraday_bse_fno_optstk)
  # print("intraday_bse_fno_futstk: ", intraday_bse_fno_futstk)
  # print("intraday_nse_fno_optstk: ", intraday_nse_fno_optstk)
  # print("intraday_nse_fno_futstk: ", intraday_nse_fno_futstk)

  # print("daily_bse_equity: ", daily_bse_equity)
  # print("daily_nse_equity: ", daily_nse_equity)
  # print("daily_bse_fno_optstk: ", daily_bse_fno_optstk)
  # print("daily_bse_fno_futstk: ", daily_bse_fno_futstk)
  # print("daily_nse_fno_optstk: ", daily_nse_fno_optstk)
  # print("daily_nse_fno_futstk: ", daily_nse_fno_futstk)

  # print(dhan.historical_daily_data(
  #     "519091", "BSE_EQ", "EQUITY",
  #     "2025-08-01", "2025-08-07"
  # ))

  # resp = dhan.historical_daily_data(
  #     "523301",         # security_id
  #     "BSE_EQ",         # segment
  #     "EQUITY",         # instrument (type)
  #     "2022-01-01",     # from date
  #     "2022-01-05"      # to   date
  # )
  # print(resp)
  # ex

# {
  #   "status": "success", 
  #   "remarks": "", 
  #   "data": {
  #     "open": [
  #       3529.9, 
  #       3450.0, 
  #       3426.3,
  #     ],
  #     "high": [
  #       3529.9, 
  #       3450.0, 
  #       3426.3,
  #     ],
  #     "low": [
  #       3529.9, 
  #       3450.0, 
  #       3426.3,
  #     ],
  #     "close": [
  #       3529.9, 
  #       3450.0, 
  #       3426.3,
  #     ],
  #     "volume": [
  #       3529.9, 
  #       3450.0, 
  #       3426.3,
  #     ],
  #     "timestamp": [
  #       '2025-07-10', 
  #       '2025-07-11', 
  #       '2025-07-12',
  #     ],
  #     "open_interest": [
  #       3529.9, 
  #       3450.0, 
  #       3426.3,
  #     ]
  #   }
  # }

# def find_first_intraday_date(security_id, segment, instrument, interval, max_lookback_days, expiryCode=None, oi=None):
# def find_first_daily_date(security_id, segment, instrument, max_lookback_days, expiryCode=None, oi=None):
    #       "BSE": {
    #         "equity": {
    #           "segment": "BSE_EQ",
    #           "security_id": 523301,
    #           "instrument": "EQUITY",
    #           "lot_size": 1,
    #           "tick_size": 5.0,
    #           "daily_data_start": "",
    #           "daily_data_end": "",
    #           "intraday_data_start": "",
    #           "intraday_data_end": ""
    #         }
    #       },
    #       "NSE": {
    #         "equity": {
    #           "segment": "NSE_EQ",
    #           "security_id": 184,
    #           "instrument": "EQUITY",
    #           "lot_size": 1,
    #           "tick_size": 10.0,
    #           "daily_data_start": "",
    #           "daily_data_end": "",
    #           "intraday_data_start": "",
    #           "intraday_data_end": ""
    #         }
    #       }
          
    #           "segment": "BSE_FNO",
    #           "instrument": "OPTSTK",
    #           "lot_size": 175,
    #           "tick_size": 5.0,
    #           "expiries": [
    #             {
    #               "date": "2025-07-10",
    #               "contracts": [
    #                 {
    #                   "strike": 3280.0,
    #                   "type": "CE",
    #                   "security_id": 1108056,
    #                   "name": "TCS-2025-07-3280-CE",
    #                   "display_name": "TCS 10 JUL 3280 CALL"
    #                 },
                    
    #           "segment": "BSE_FNO",
    #           "instrument": "FUTSTK",
    #           "lot_size": 175,
    #           "expiries": [
    #             {
    #               "date": "2025-07-10",
    #               "security_id": 1113346,

    #         "options": {
    #           "segment": "NSE_FNO",
    #           "instrument": "OPTSTK",
    #           "lot_size": 175,
    #           "tick_size": 5.0,
    #           "expiries": [
    #             {
    #               "date": "2025-07-31",
    #               "contracts": [
    #                 {
    #                   "strike": 2080.0,
    #                   "type": "CE",
    #                   "security_id": 131185,
    #                   "name": "TCS-2025-07-2080-CE",
    #                   "display_name": "TCS 31 JUL 2080 CALL"
    #                 },
                  
    #         "futures": {
    #           "segment": "NSE_FNO",
    #           "instrument": "FUTSTK",
    #           "lot_size": 175,
    #           "expiries": [
    #             {
    #               "date": "2025-07-31",
    #               "security_id": 53460,
                  
    # find_first_intraday_date("523301", "BSE_EQ", "EQUITY", 1, 5)
    # find_first_intraday_date("184", "NSE_EQ", "EQUITY", 1, 5)
    # find_first_intraday_date("1108056", "BSE_FNO", "OPTSTK", 1, 5, 0, "ture")
    # find_first_intraday_date("1108056", "BSE_FNO", "FUTSTK", 1, 5, 0, "true")
    # find_first_intraday_date("131185", "NSE_FNO", "OPTSTK", 1, 5, 0, "ture")
    # find_first_intraday_date("53460", "NSE_FNO", "FUTSTK", 1, 5, 0, "true")

    # find_first_intraday_date("523301", "BSE_EQ", "EQUITY", 1, 5)
    # find_first_intraday_date("184", "NSE_EQ", "EQUITY", 1, 5)
    # find_first_intraday_date("1108056", "BSE_FNO", "OPTSTK", 1, 5, 0, "ture")
    # find_first_intraday_date("1108056", "BSE_FNO", "FUTSTK", 1, 5, 0, "true")
    # find_first_intraday_date("131185", "NSE_FNO", "OPTSTK", 1, 5, 0, "ture")
    # find_first_intraday_date("53460", "NSE_FNO", "FUTSTK", 1, 5, 0, "true")
