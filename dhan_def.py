from dhanhq import dhanhq, marketfeed
import inspect


# print(dir(dhanhq)) 
# help(dhanhq) 

# functions_list = inspect.getmembers(dhanhq, inspect.isfunction)
# print(functions_list) 

# classes_list = inspect.getmembers(dhanhq, inspect.isclass)
# print(classes_list)

['DhanFeed', 'OrderSocket', 
'__builtins__', '__cached__', '__doc__', '__file__', '__loader__', '__name__', '__package__', '__path__', '__spec__', 
'dhanhq', 'marketfeed', 'orderupdate']

client_id = "1107454643" 
access_token = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzUxMiJ9.eyJpc3MiOiJkaGFuIiwicGFydG5lcklkIjoiIiwiZXhwIjoxNzU3MzQ5Mzk2LCJ0b2tlbkNvbnN1bWVyVHlwZSI6IlNFTEYiLCJ3ZWJob29rVXJsIjoiIiwiZGhhbkNsaWVudElkIjoiMTEwNzQ1NDY0MyJ9.kC35SLhpBOz-BwkdXqDHR2e4C4HMdr0Hp5vOklLj-hzxzbi2RRQdROvQ7CuUrlEQNd4VLZ3_-nCxruAXghkc0w"

instruments = [(marketfeed.NSE, "1333", marketfeed.Ticker),
    (marketfeed.NSE, "1333", marketfeed.Quote),
    (marketfeed.NSE, "1333", marketfeed.Depth),
    (marketfeed.NSE, "11915", marketfeed.Ticker),
    (marketfeed.NSE, "11915", marketfeed.Ticker)]

marketfeed.DhanFeed(client_id, access_token, instruments, "v2")
# dhanhq.marketfeed.DhanFeed(client_id, access_token)
