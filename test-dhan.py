from dhanhq import dhanhq
import requests


import dhanhq
print(dir(dhanhq)) 

# curl --location 'https://api.dhan.co/v2/profile' \
# --header 'access-token: {JWT}'

# curl --request POST \
# --url https://api.dhan.co/v2/ \
# --header 'Content-Type: application/json' \
# --header 'access-token: JWT' \
# --data '{Request JSON}'

    # curl --request POST \
    # --url https://api.dhan.co/v2/charts/intraday \
    # --header 'Accept: application/json' \
    # --header 'Content-Type: application/json' \
    # --header 'access-token: ' \
    # --data '{}'


DHAN_URL = 'https://api.dhan.co/v2/'
client_id = "1107454643" 
access_token = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzUxMiJ9.eyJpc3MiOiJkaGFuIiwicGFydG5lcklkIjoiIiwiZXhwIjoxNzU3MzQ5Mzk2LCJ0b2tlbkNvbnN1bWVyVHlwZSI6IlNFTEYiLCJ3ZWJob29rVXJsIjoiIiwiZGhhbkNsaWVudElkIjoiMTEwNzQ1NDY0MyJ9.kC35SLhpBOz-BwkdXqDHR2e4C4HMdr0Hp5vOklLj-hzxzbi2RRQdROvQ7CuUrlEQNd4VLZ3_-nCxruAXghkc0w"
PROFILE_URL = DHAN_URL + 'profile'

headers_profile = {
    'access-token': access_token
}


response = requests.get(PROFILE_URL, headers=headers_profile)

print(response.json())

headers = {
    'Accept': 'application/json',
    'access-token': access_token,
    'Content-Type': 'application/json'
}

HISTORICAL_URL = DHAN_URL + 'charts/historical'
INTRADAY_URL = DHAN_URL + 'charts/intraday'

print("HISTORICAL_URL: ", HISTORICAL_URL, "INTRADAY_URL: ", INTRADAY_URL)

response_historical = requests.get(INTRADAY_URL, headers=headers, params={
    'securityId': '2885',
    'exchangeSegment': 'NSE_EQ',
    'instrument': 'EQUITY',
    'fromdate': '2025-08-04',
    'todate': '2025-08-08',
    'expiryCode': 0,
    'oi': 'False',
    'interval': '1'
})
print(response_historical)

import requests
import json

# API endpoint
url = "https://api.dhan.co/v2/charts/historical"

# Replace 'YOUR_JWT_TOKEN' with your actual JWT token
headers = {
    "Content-Type": "application/json",
    "access-token": access_token
}

# Request payload
payload = {
    "securityId": "1333",
    "exchangeSegment": "NSE_EQ",
    "instrument": "EQUITY",
    "expiryCode": 0,
    "oi": False,
    "fromDate": "2022-01-08",
    "toDate": "2022-02-08"
}

# Send POST request
response = requests.post(url, headers=headers, data=json.dumps(payload))

# Print response
print("Status Code:", response.status_code)
print("Response:")
print(response.json())

dhan = dhanhq(client_id,access_token)

dhan_context = DhanContext(client_id, access_token)

instruments = [(1, "1333"),(2,"")]

try:
    response = fulldepth.FullDepth(dhan_context, instruments)
    response.run_forever()
    
    while True:
        response.get_data()
        
        if response.on_close:
            print("Server disconnection detected. Kindly try again.")
            break

except Exception as e:
    print(e)

print("dhan: ", dhan.session)
daily =dhan.historical_daily_data(security_id='2885', 
    exchange_segment='NSE_EQ', 
    instrument_type='EQUITY', 
    from_date='2025-08-04', 
    to_date='2025-08-08',
    expiry_code=0)
intraday = dhan.intraday_minute_data(security_id='2885', 
    exchange_segment='NSE_EQ', 
    instrument_type='EQUITY', 
    from_date='2025-08-04', 
    to_date='2025-08-08',
    interval=1)

print("options chain: ", dhan.option_chain('2885', 'NSE_FNO', '2025-08-28'))
print("daily: ", daily)
print("intraday: ", intraday)
