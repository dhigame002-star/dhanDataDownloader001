import polars as pl
import json

# Filepath of CSV (change as needed or accept via args)
CSV_FILE = ".\\utils\\api-scrip-master-detailed.csv"

# Columns as defined by you previously (order critical)
COLUMNS = [
    "EXCH_ID", "SEGMENT", "SECURITY_ID", "ISIN", "INSTRUMENT", "UNDERLYING_SECURITY_ID", "UNDERLYING_SYMBOL",
    "SYMBOL_NAME", "DISPLAY_NAME", "INSTRUMENT_TYPE", "SERIES", "LOT_SIZE", "SM_EXPIRY_DATE", "STRIKE_PRICE",
    "OPTION_TYPE", "TICK_SIZE", "EXPIRY_FLAG", "BRACKET_FLAG", "COVER_FLAG", "ASM_GSM_FLAG", "ASM_GSM_CATEGORY",
    "BUY_SELL_INDICATOR", "BUY_CO_MIN_MARGIN_PER", "SELL_CO_MIN_MARGIN_PER", "BUY_CO_SL_RANGE_MAX_PERC",
    "SELL_CO_SL_RANGE_MAX_PERC", "BUY_CO_SL_RANGE_MIN_PERC", "SELL_CO_SL_RANGE_MIN_PERC", "BUY_BO_MIN_MARGIN_PER",
    "SELL_BO_MIN_MARGIN_PER", "BUY_BO_SL_RANGE_MAX_PERC", "SELL_BO_SL_RANGE_MAX_PERC", "BUY_BO_SL_RANGE_MIN_PERC",
    "SELL_BO_SL_MIN_RANGE", "BUY_BO_PROFIT_RANGE_MAX_PERC", "SELL_BO_PROFIT_RANGE_MAX_PERC", "BUY_BO_PROFIT_RANGE_MIN_PERC",
    "SELL_BO_PROFIT_RANGE_MIN_PERC", "MTF_LEVERAGE"
]

# Exchanges and Instruments filters per your specs
VALID_EXCHANGES = {"BSE", "NSE"}
VALID_INSTRUMENTS = {"EQUITY", "INDEX", "FUTSTK", "FUTIDX", "OPTSTK", "OPTIDX"}
VALID_EXCHANGES_COMODITY = {"MCX"}
VALID_INSTRUMENTS_COMODITY = {"FUTCOM", "OPTCOM", "FUTIDX"}
VALID_INSTRUMENTS_CURRENCY = {"FUTCUR", "OPTCUR"}
VALID_INSTRUMENTS_TYPE_CURRENCY = {"IDX", "INDEX", "FUT", "CUROP", "OPTCUR", "FUTCUR"}

def empty_option_dates():
    """Initial empty option date fields."""
    return {
        "intraday_from_date": None,
        "daily_from_date": None,
        "intraday_to_date": None,
        "daily_to_date": None,
    }


def safely_get(d, key, default=""):
    """Get dict-like item safely with default."""
    # print("safely_get key: ", d, key)
    # print("safely_get d[0, key]: ", d[0, key])
    try:
        val = d[0, key]
        if val is None or val == "null":
            if key in ["SECURITY_ID", "LOT_SIZE", "TICK_SIZE", "STRIKE_PRICE"]:
                return None
            return None
        return val
    except:
        return None


def safe_get(d, key, default=""):
    # print("safe_get key: ", d, key)
    return d.get(key, default) if d else default


def build_json_structure(df):
    """
    Given Polars df, build the complex JSON as designed,
    processing equities, indices, futures and options for NSE, BSE with expiries and strikes.
    """

    result = {}

    # Define the filter conditions
    valid_instruments = ["EQUITY", "INDEX"]
    valid_instrument_types = ["ES", "IDX", "INDEX", "FUTSTK", "FUTIDX", "OPTSTK", "OPTIDX", "OP", "FUT"]
    
    # Extract all unique underlying symbols where instrument is valid and exchange is NSE or BSE
    filtered_df = df.filter(
        (pl.col("EXCH_ID").is_in(VALID_EXCHANGES)) &
        (pl.col("INSTRUMENT").is_in(VALID_INSTRUMENTS)) &
        (pl.col("INSTRUMENT_TYPE").is_in(valid_instrument_types))
    )

    if filtered_df.height == 0:
        # Nothing to process, return empty dict
        return result

    unique_symbols = filtered_df.select("UNDERLYING_SYMBOL").unique().sort("UNDERLYING_SYMBOL").to_series().to_list()

    for symbol in unique_symbols:
        # Find company name: first matching non-empty SYMBOL_NAME for this symbol across all exchanges
        print("symbol: ", symbol)
        name_rows = filtered_df.filter(
            (pl.col("UNDERLYING_SYMBOL") == symbol) &
            (~pl.col("SYMBOL_NAME").is_null()) &
            (pl.col("SYMBOL_NAME") != "")
        )
        company_name = ""
        if name_rows.height > 0:
            company_name = name_rows[0, "SYMBOL_NAME"]

        symbol_dict = {
            "symbol": symbol,
            "company_name": company_name,
            "exchanges": {}
        }

        # Process per exchange
        for exch in VALID_EXCHANGES:
            exch_filter = (pl.col("EXCH_ID") == exch) & (pl.col("UNDERLYING_SYMBOL") == symbol)
            exch_rows = filtered_df.filter(exch_filter)

            if exch_rows.height == 0:
                continue  # skip exchange if none

            exchange_data = {}

            # --- EQUITY ---
            equity_rows = exch_rows.filter(pl.col("INSTRUMENT") == "EQUITY")
            if equity_rows.height > 0:
                eq = equity_rows[0]
                if str(equity_rows[0, "EXCH_ID"]) == "BSE": 
                    segment = "BSE_EQ" 
                else: 
                    segment = "NSE_EQ"
                exchange_data["equity"] = {
                    "segment": segment,
                    "instrument": "EQUITY",
                    "security_id": safely_get(eq, "SECURITY_ID"),
                    "series": safely_get(eq, "SERIES"),
                    "isin": safely_get(eq, "ISIN"),
                    "symbol_name": safely_get(eq, "SYMBOL_NAME"),
                    "display_name": safely_get(eq, "DISPLAY_NAME"),
                    **empty_option_dates()
                }

            # --- INDEX ---
            index_rows = exch_rows.filter(pl.col("INSTRUMENT") == "INDEX")
            if index_rows.height > 0:
                idx = index_rows[0]
                exchange_data["index"] = {
                    "segment": "IDX_I",
                    "instrument": "INDEX",
                    "security_id": safely_get(idx, "SECURITY_ID"),
                    "series": safely_get(idx, "SERIES"),
                    "isin": safely_get(idx, "ISIN"),
                    "symbol_name": safely_get(idx, "SYMBOL_NAME"),
                    "display_name": safely_get(idx, "DISPLAY_NAME"),
                    **empty_option_dates()
                }

            # --- FUTURES (FUTSTK, FUTIDX) ---
            futures_rows = exch_rows.filter(pl.col("INSTRUMENT").is_in(["FUTSTK", "FUTIDX"]))
            if futures_rows.height > 0:
                first_fut = futures_rows[0]
                if str(futures_rows[0, "EXCH_ID"]) == "BSE": 
                    segment = "BSE_FNO" 
                else: 
                    segment = "NSE_FNO"
                futures_entry = {
                    "segment": segment,
                    "instrument": safely_get(first_fut, "INSTRUMENT"),
                    "expiries": []
                }

                # Group by expiry date
                grouped_expiry = futures_rows.group_by("SM_EXPIRY_DATE")
                for grp in grouped_expiry:
                    expiry_date = grp[0]
                    group_df = grp[1]
                    for row in group_df.iter_rows(named=True):
                        futures_entry["expiries"].append({
                            "expiry_date": safe_get(row, "SM_EXPIRY_DATE"),
                            "security_id": safe_get(row, "SECURITY_ID"),
                            "series": safe_get(row, "SERIES"),
                            "name": safe_get(row, "SYMBOL_NAME"),
                            "display_name": safe_get(row, "DISPLAY_NAME"),
                            "lot_size": safe_get(row, "LOT_SIZE"),
                            **empty_option_dates()
                        })

                exchange_data["futures"] = futures_entry

            # --- OPTIONS (OPTSTK, OPTIDX) ---
            options_rows = exch_rows.filter(pl.col("INSTRUMENT").is_in(["OPTSTK", "OPTIDX"])).sort("STRIKE_PRICE")

            if options_rows.height > 0:
                first_opt = options_rows[0]
                segment = "BSE_FNO" if str(options_rows[0, "EXCH_ID"]) == "BSE" else "NSE_FNO"

                options_entry = {
                    "segment": segment,
                    "instrument": safely_get(first_opt, "INSTRUMENT"),
                    "tick_size": safely_get(first_opt, "TICK_SIZE"),
                    "lot_size": safely_get(first_opt, "LOT_SIZE"),
                    "expiries": []
                }

                # Group by expiry date
                expiry_dates = options_rows.select("SM_EXPIRY_DATE").unique().to_series().to_list()

                for expiry_date in expiry_dates:
                    exp_df = options_rows.filter(pl.col("SM_EXPIRY_DATE") == expiry_date)

                    contracts_by_strike = {}

                    # Extract unique strike prices
                    strike_prices = (
                        exp_df.select("STRIKE_PRICE")
                        .unique()
                        .sort("STRIKE_PRICE")
                        .to_series()
                        .to_list()
                    )

                    for strike in strike_prices:
                        strike_rows = exp_df.filter(pl.col("STRIKE_PRICE") == strike)
                        contracts = []

                        for opt_type in ["CE", "PE"]:
                            opt_type_rows = strike_rows.filter(pl.col("OPTION_TYPE") == opt_type)
                            for opt_row in opt_type_rows.iter_rows(named=True):
                                contracts.append({
                                    "type": opt_type,
                                    "security_id": safe_get(opt_row, "SECURITY_ID"),
                                    "series": safe_get(opt_row, "SERIES"),
                                    "name": safe_get(opt_row, "SYMBOL_NAME"),
                                    "display_name": safe_get(opt_row, "DISPLAY_NAME"),
                                    "lot_size": safe_get(opt_row, "LOT_SIZE"),
                                    **empty_option_dates()
                                })

                        # Only add strike if there are contracts
                        if contracts:
                            contracts_by_strike[str(strike)] = contracts

                    options_entry["expiries"].append({
                        "expiry_date": expiry_date,
                        "contracts": contracts_by_strike
                    })

                exchange_data["options"] = options_entry
                # print("exchange_data: ", exchange_data)
            # Attach to symbol dict
            if exchange_data:
                symbol_dict["exchanges"][exch] = exchange_data
                # print("symbol_dict: ", symbol_dict)

        # Final add symbol entry to result only if there are exchanges present
        if symbol_dict["exchanges"]:
            result[symbol] = symbol_dict
            # print("result: ", result)
            # input("Press Enter to continue...")

    return result


def main():
    # Read CSV without header, assign columns as given
    try:
        df = pl.read_csv(CSV_FILE, has_header=False, new_columns=COLUMNS)
    except Exception as e:
        print(f"Failed to read CSV file {CSV_FILE}: {e}")
        return

    # Build the JSON structure
    symbol_json = build_json_structure(df)

    # Fail-fast: if no data available, do not write output
    if not symbol_json:
        print("No valid data available to write JSON.")
        return

    # Write to output file
    output_file = ".\\utils\\symbols_structure_test_v10.json"
    try:
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(symbol_json, f, indent=2)
        print(f"JSON data successfully written to {output_file}")
    except Exception as e:
        print(f"Error writing JSON to file: {e}")


if __name__ == "__main__":
    main()
