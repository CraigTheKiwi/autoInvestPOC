#!/bin/python3

from binance.client import Client
from datetime import datetime, timezone
import os

# api info
try:
    api_key = os.environ["api_key"]
    api_secret = os.environ["api_secret"]
except KeyError:
    print("Error: Missing API credentials in environment variables.")
    exit(1)

# filenames
transactions = "invest/transactions.txt"
settings = "invest/settings.txt"
pot_file = "invest/pot.txt"
testing = True
base_coin = "USDT"

#load settings information from Read Only file
def loadCoins(settings):
    coins_array = []
    try:
        with open(settings) as c:
            content = c.readlines()
    except IOError:
        print("Failed to load in file for coin data")
        return ["IOError"]
    except Exception as e:
        print("General exception triggered: ", e)
        return ["General Error"]

    for line in content:
        if "Coin" in line and len(line.split(":")) == 3 and line.startswith("C"):
            coinInfo = line.split(":")
            coin = {
                "ticker": coinInfo[1].strip('\n'),
                "weighting": coinInfo[2].strip('\n'),
                "active": None,
                "purchase_price": None,
                "MA7": None,
                "MA21": None,
                "coins_purchased": 0
            }
            coins_array.append(coin)
    if testing: print(coins_array)
    return coins_array

def loadPot(coins_array, pot_file):
    content = ""
    pot_total = 0
    try:
        with open(pot_file) as p:
            content = p.readlines()
    except IOError:
        print("Failed to load in file for pot data")
        return coins_array, pot_total
    except Exception as e:
        print("General exception triggered: ", e)
        return coins_array, pot_total

    if content != "":
        for line in content:
            if not line.startswith("#"):
                if line.startswith("Total"):
                    try:
                        pot_total = float(line.split(":")[1].strip("\n"))
                    except Exception:
                        pot_total = 0
                else:
                    coinInfo = line.strip().split(":")
                    if len(coinInfo) >= 6:
                        for coin in coins_array:
                            if coin["ticker"] == coinInfo[0]:
                                coin["active"] = coinInfo[1]
                                try:
                                    coin["purchase_price"] = float(coinInfo[2])
                                except Exception:
                                    coin["purchase_price"] = 0
                                try:
                                    coin["MA7"] = float(coinInfo[3])
                                except Exception:
                                    coin["MA7"] = None
                                try:
                                    coin["MA21"] = float(coinInfo[4])
                                except Exception:
                                    coin["MA21"] = None
                                try:
                                    coin["coins_purchased"] = float(coinInfo[5])
                                except Exception:
                                    coin["coins_purchased"] = 0
    if testing: print(f"Pot total: {pot_total}")
    if testing: print(coins_array)
    return coins_array, pot_total

def checkBinance(ticker, current_time, api_key, api_secret, base_coin):
    api_data = None
    try:
        client = Client(api_key, api_secret)
        # Get the last 22 4H candles to ensure moving averages can be calculated
        api_data = client.get_historical_klines(ticker + base_coin, Client.KLINE_INTERVAL_4HOUR, "22 ago 4 hour UTC")
        if testing: print(api_data)
    except Exception as e:
        if testing: print(f"API failed to respond: {e}")
        api_data = None
    return api_data

def getMovingAverages(api_data, coin_name):
    shortCalc = 7
    longCalc = 21
    maShort = None
    maLong = None
    if api_data and len(api_data) >= longCalc:
        try:
            # Get the last 21 closes for MA21, last 7 closes for MA7
            closes = [float(candle[4]) for candle in api_data[-longCalc:]]
            maShort = sum(closes[-shortCalc:]) / shortCalc
            maLong = sum(closes) / longCalc
        except Exception as e:
            print("Failed to calculate moving averages for: " + coin_name)
            print(e)
            maShort = None
            maLong = None
    else:
        if testing: print(f"Insufficient API data for moving averages for: {coin_name}")
    return maShort, maLong

def makeTradeDecision(ma7, ma21):
    if ma7 is None or ma21 is None:
        return None
    return ma7 > ma21  # Buy if short MA crosses above long MA

def executeTrade(coin, tradeType, coin_price, pot_total):
    if tradeType == "buy":
        amount_to_invest = pot_total * float(coin["weighting"])
        coin["active"] = "Active"
        coin["purchase_price"] = coin_price
        coin["coins_purchased"] = amount_to_invest / coin_price if coin_price else 0
        return coin, pot_total
    elif tradeType == "sell":
        coins_p = coin["coins_purchased"]
        coins_w = float(coin["weighting"])
        # Add the value of the coins back to the pot, minus the initial investment
        pot_total += (float(coin_price) * coins_p) - (pot_total * coins_w)
        coin["active"] = "None"
        coin["purchase_price"] = 0
        coin["coins_purchased"] = 0
        return coin, pot_total
    return coin, pot_total

def recordTransaction(transaction_file, date, coin, transaction_type):
    try:
        with open(transaction_file, "a") as t:
            t.write(f"{date} , {coin['ticker']} , {transaction_type} , {coin['purchase_price']} , {coin['coins_purchased']}\n")
        return True
    except Exception as e:
        print(f"Failed to record transaction: {e}")
        return False

def savePot(coins_array, pot, pot_total):
    try:
        with open(pot, "w") as p:
            p.write("### Current Pot - this file edited automatically ###\n")
            p.write("### <Coin Ticker>:Active/None:<coin purchase price>:MA7:MA21:<Coins Purchased>\n")
            p.write("Total:" + str(pot_total) + "\n")
            for coin in coins_array:
                p.write(
                    f"{coin['ticker']}:{coin['active']}:{coin['purchase_price']}:{coin['MA7']}:{coin['MA21']}:{coin['coins_purchased']}\n"
                )
        return True
    except Exception as e:
        print(f"Failed to save pot: {e}")
        return False

def entry():
    current_time = datetime.now(timezone.utc).strftime("%Y/%m/%d")  # UTC date YYYY/MM/DD
    coins = loadCoins(settings)
    if coins == ["IOError"] or coins == ["General Error"]:
        exit(1)
    coins, pot_total = loadPot(coins, pot_file)
    for coin in coins:
        api_data = checkBinance(coin["ticker"], current_time, api_key, api_secret, base_coin)
        ma7, ma21 = getMovingAverages(api_data, coin["ticker"])
        # Store previous MA values
        prev_ma7 = coin.get("MA7", None)
        prev_ma21 = coin.get("MA21", None)
        trade_date = datetime.now(timezone.utc).isoformat()
        if ma7 is not None and ma21 is not None:
            ma7_above_ma21 = makeTradeDecision(ma7, ma21)
            prev_ma7_above_ma21 = makeTradeDecision(prev_ma7, prev_ma21)
            latest_price = float(api_data[-1][4]) if api_data else None
            # Buy if MA7 crosses above MA21 and not already in a trade
            if ma7_above_ma21 and (not coin["active"] or coin["active"] == "None"):
                if testing: print("Buy Trade recommended for coin: " + coin["ticker"])
                coin, pot_total = executeTrade(coin, "buy", latest_price, pot_total)
                recordTransaction(transactions, trade_date, coin, "buy")
            # Sell if MA7 crosses below MA21 and currently in a trade
            elif (prev_ma7_above_ma21 and not ma7_above_ma21) and coin["active"] == "Active":
                if testing: print("Sell Trade recommended for coin: " + coin["ticker"])
                coin, pot_total = executeTrade(coin, "sell", latest_price, pot_total)
                recordTransaction(transactions, trade_date, coin, "sell")
        coin["MA7"] = ma7
        coin["MA21"] = ma21
    savePot(coins, pot_file, pot_total)
    return True

if __name__ == "__main__":
    entry()