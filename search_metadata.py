import json

input_file = ".\\utils\\symbols_structure_v2.json"

def filter_by_series(obj):
    """
    Recursively filters the JSON to keep only dicts that have
    'series' in allowed_series. If 'series' isn't found, deeper
    structures are processed.
    """
    if isinstance(obj, dict):
        # Direct match?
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


def find_series(obj, results=None):
    if results is None:
        results = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "series":
                results.add(v)
            else:
                find_series(v, results)
    elif isinstance(obj, list):
        for item in obj:
            find_series(item, results)
    return results


# Read the JSON file
with open(input_file, 'r', encoding='utf-8') as f:
    symbol_json = json.load(f)

allowed_series = {'A', 'B', 'EQ', 'X'}
filtered_data = filter_by_series(symbol_json)

unique_series = find_series(filtered_data)
print(unique_series)

# Update your JSON if you have that function implemented
# symbol_json = update_dates_in_json(big_json)

# Extract unique 'series' values (case: inside 'equity' list)
unique_series = set()

# If your structure has equity as a list of items
if "equity" in symbol_json:
    for item in symbol_json["equity"]:
        if "series" in item:
            unique_series.add(item["series"])

# Print unique series
print(unique_series)
