#!/usr/bin/env python3
"""Privacy-safe, API-first market data CLI for AI agents. No keys, no accounts.
Primary endpoints distilled from the StockPulse app. Stdlib only.
Usage:
  ./stock_data.py quote NVDA AAPL 0700.HK BTC-USD
  ./stock_data.py chart NVDA --interval 5m --range 5d
  ./stock_data.py analyst NVDA
  ./stock_data.py news NVDA,SPY
  ./stock_data.py calendar earnings 2026-12-08
  ./stock_data.py endpoints
"""
import argparse, json, sys, urllib.parse, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
      "Accept": "application/json, text/plain, */*"}

def get(url, headers=None, encoding="utf-8"):
    h = dict(UA); h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=15) as r:
        return r.read().decode(encoding, "ignore")

def get_json(url, headers=None):
    return json.loads(get(url, headers))

def tencent_code(sym):
    s = sym.upper()
    if s == "^HSI": return "hkHSI"
    if s == "^HSCE": return "hkHSCEI"
    if s.endswith(".HK"):
        try: return "hk%05d" % int(s[:-3])
        except ValueError: return None
    if s.endswith(".SS"): return "sh" + s[:-3]
    if s.endswith(".SZ"): return "sz" + s[:-3]
    if s.replace(".", "").replace("-", "").isalnum() and not s.endswith("-USD"):
        return "us" + s.replace(".", "-")
    return None

def quote_tencent(symbols):
    codes = {tencent_code(s): s for s in symbols if tencent_code(s)}
    out = {}
    if not codes: return out
    body = get("https://qt.gtimg.cn/q=" + ",".join(codes),
               {"Referer": "https://gu.qq.com/"}, encoding="gbk")
    for line in body.split(";"):
        if "=" not in line: continue
        key, payload = line.split("=", 1)
        key = key.strip().removeprefix("v_")
        f = payload.strip().strip('"').split("~")
        if key in codes and len(f) >= 35:
            out[codes[key]] = {"symbol": codes[key], "source": "tencent", "price": float(f[3]),
                "prev_close": float(f[4]), "open": float(f[5]), "volume": float(f[6]),
                "time": f[30], "change_pct": float(f[32]), "day_high": float(f[33]), "day_low": float(f[34])}
    return out

def quote_nasdaq(sym):
    j = get_json(f"https://api.nasdaq.com/api/quote/{sym}/info?assetclass=stocks",
                 {"Referer": "https://www.nasdaq.com/"})
    d = j.get("data") or {}; p = d.get("primaryData") or {}; s = d.get("secondaryData") or {}
    return {"symbol": sym, "source": "nasdaq", "price": p.get("lastSalePrice"),
            "change": p.get("netChange"), "change_pct": p.get("percentageChange"),
            "time": p.get("lastTradeTimestamp"), "volume": p.get("volume"),
            "prev_close": s.get("lastSalePrice"), "prev_close_time": s.get("lastTradeTimestamp")}

def chart(sym, interval="1d", range_="6mo", prepost=True):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}"
           f"?interval={interval}&range={range_}&includePrePost={str(prepost).lower()}")
    try: j = get_json(url)
    except Exception: j = get_json(url.replace("query1.", "query2."))
    r = j["chart"]["result"][0]; q = r["indicators"]["quote"][0]
    bars = [{"ts": t, "open": o, "high": h, "low": l, "close": c, "volume": v}
            for t, o, h, l, c, v in zip(r["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"]) if c is not None]
    return {"symbol": sym, "source": "yahoo-chart", "meta": r["meta"], "bars": bars}

def quote_yahoo(sym):
    c = chart(sym, "5m", "5d"); m = c["meta"]
    return {"symbol": sym, "source": "yahoo-chart", "price": c["bars"][-1]["close"] if c["bars"] else None,
            "regular_market_price": m.get("regularMarketPrice"), "day_high": m.get("regularMarketDayHigh"),
            "day_low": m.get("regularMarketDayLow"), "volume": m.get("regularMarketVolume"),
            "fifty_two_week_high": m.get("fiftyTwoWeekHigh"), "fifty_two_week_low": m.get("fiftyTwoWeekLow"),
            "exchange": m.get("exchangeName"), "currency": m.get("currency")}

def quote_crypto(sym):
    j = get_json(f"https://api.exchange.coinbase.com/products/{sym.upper()}/ticker")
    return {"symbol": sym, "source": "coinbase", "price": float(j["price"]),
            "volume": float(j.get("volume", 0)), "time": j.get("time"),
            "bid": j.get("bid"), "ask": j.get("ask")}

def cmd_quote(symbols):
    results = {}
    try: results.update(quote_tencent(symbols))
    except Exception as e: print(f"# tencent failed: {e}", file=sys.stderr)
    for s in symbols:
        if s in results: continue
        for fn in ([quote_crypto] if s.upper().endswith("-USD") else [quote_nasdaq, quote_yahoo]):
            try:
                r = fn(s)
                if r.get("price"): results[s] = r; break
            except Exception as e:
                print(f"# {s} {fn.__name__} failed: {e}", file=sys.stderr)
    print(json.dumps([results.get(s, {"symbol": s, "error": "all sources failed"}) for s in symbols], indent=2))

def cmd_analyst(sym):
    out = {"symbol": sym}
    for name, url in [("ratings", f"https://api.nasdaq.com/api/analyst/{sym}/ratings"),
                      ("target_price", f"https://api.nasdaq.com/api/analyst/{sym}/targetprice"),
                      ("short_interest", f"https://api.nasdaq.com/api/quote/{sym}/short-interest?assetclass=stocks"),
                      ("insider_trades", f"https://api.nasdaq.com/api/company/{sym}/insider-trades?limit=15&type=all&sortColumn=lastDate&sortOrder=DESC")]:
        try: out[name] = get_json(url, {"Referer": "https://www.nasdaq.com/"}).get("data")
        except Exception as e: out[name] = {"error": str(e)}
    print(json.dumps(out, indent=2)[:12000])

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("quote"); q.add_argument("symbols", nargs="+")
    c = sub.add_parser("chart"); c.add_argument("symbol"); c.add_argument("--interval", default="1d"); c.add_argument("--range", default="6mo")
    a = sub.add_parser("analyst"); a.add_argument("symbol")
    n = sub.add_parser("news"); n.add_argument("symbols", help="comma-separated")
    cal = sub.add_parser("calendar"); cal.add_argument("kind", choices=["earnings", "dividends"]); cal.add_argument("date")
    sub.add_parser("endpoints")
    args = p.parse_args()
    if args.cmd == "quote": cmd_quote(args.symbols)
    elif args.cmd == "chart": print(json.dumps(chart(args.symbol, args.interval, args.range), indent=2))
    elif args.cmd == "analyst": cmd_analyst(args.symbol.upper())
    elif args.cmd == "news":
        print(get(f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={urllib.parse.quote(args.symbols)}&region=US&lang=en-US"))
    elif args.cmd == "calendar":
        print(json.dumps(get_json(f"https://api.nasdaq.com/api/calendar/{args.kind}?date={args.date}",
                                  {"Referer": "https://www.nasdaq.com/"}), indent=2)[:12000])
    elif args.cmd == "endpoints":
        import os
        print(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "endpoints.json")).read())

if __name__ == "__main__":
    main()
