#!/usr/bin/env python3
"""Privacy-safe, API-first market data CLI for AI agents. No keys, no accounts.
Primary endpoints distilled from the StockPulse app. Stdlib only.
Usage:
  ./stock_data.py quote NVDA AAPL 0700.HK BTC-USD
  ./stock_data.py chart NVDA --interval 5m --range 5d
  ./stock_data.py analyst NVDA
  ./stock_data.py news NVDA,SPY
  ./stock_data.py calendar earnings 2026-12-08
  ./stock_data.py scrape NVDA        # Finviz + StockAnalysis + OpenInsider HTML
  ./stock_data.py fetch-html <url> --text
  ./stock_data.py sites              # financial news site registry + status
  ./stock_data.py headlines bbc      # RSS headlines (or section extraction)
  ./stock_data.py endpoints
"""
import argparse, html as html_mod, json, re, sys, urllib.parse, urllib.request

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


# --- HTML fetching (scraping supplements; API-first rule: only where no API exists) ---
def fetch_html(url):
    return get(url, {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36",
                     "Accept-Language": "en-US,en;q=0.9", "Accept": "text/html,*/*"})

def strip_text(html):
    body = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", body)
    return re.sub(r"\s+", " ", html_mod.unescape(text)).strip()

def is_us_ticker(sym):
    return bool(re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", sym.upper()))

def scrape_finviz(sym):
    """Finviz quote snapshot table (US): Recom, target, ownership, short float, RSI, performance."""
    if not is_us_ticker(sym): return {"symbol": sym, "source": "finviz", "error": "US tickers only"}
    page = fetch_html("https://finviz.com/quote.ashx?t=" + sym.upper())
    cells = [c.strip() for c in re.findall(r"snapshot-td2[^>]*>(?:<[^>]+>)*([^<]{1,60})", page)]
    snap = {cells[i]: cells[i + 1] for i in range(0, len(cells) - 1, 2) if cells[i]}
    keys = ["Recom", "Target Price", "Insider Own", "Inst Own", "Short Float", "RSI (14)",
            "Perf Week", "Perf Month", "Perf Quarter", "Beta", "ATR", "Volatility"]
    return {"symbol": sym, "source": "finviz-html",
            "snapshot": {k: snap[k] for k in keys if snap.get(k) not in (None, "", "-")},
            "all_fields": snap}

def scrape_stockanalysis(sym):
    """StockAnalysis forecast page (US/HK): analyst rating distribution + average target."""
    s = sym.upper()
    if s.endswith(".HK"):
        try: url = "https://stockanalysis.com/quote/hkg/%04d/forecast/" % int(s[:-3])
        except ValueError: return {"symbol": sym, "source": "stockanalysis", "error": "bad HK symbol"}
    elif is_us_ticker(s):
        url = f"https://stockanalysis.com/stocks/{s.lower()}/forecast/"
    else:
        return {"symbol": sym, "source": "stockanalysis", "error": "US/HK only"}
    text = strip_text(fetch_html(url))
    out = {"symbol": sym, "source": "stockanalysis-html", "url": url}
    m = re.search(r"Strong Buy\s+(\d+)\s+Buy\s+(\d+)\s+Hold\s+(\d+)\s+Sell\s+(\d+)\s+Strong Sell\s+(\d+)", text)
    if m:
        out["analysts"] = dict(zip(["strong_buy", "buy", "hold", "sell", "strong_sell"], map(int, m.groups())))
    t = re.search(r"(?i)average price target[^$]{0,40}\$([0-9,]+\.?[0-9]*)", text)
    if t: out["avg_target"] = t.group(1)
    m2 = re.search(r'average analyst rating[^"]*"([^"]+)"', text)
    if m2: out["avg_rating"] = m2.group(1)
    m3 = re.search(r"According to (\d+)", text)
    if m3: out["analyst_count"] = int(m3.group(1))
    m4 = re.search(r"lowest is \$([0-9,]+\.?[0-9]*).*?highest is \$([0-9,]+\.?[0-9]*)", text)
    if m4: out["low_target"], out["high_target"] = m4.group(1), m4.group(2)
    if "analysts" not in out and "avg_target" not in out and "avg_rating" not in out:
        out["error"] = "no analyst distribution found (page layout may have changed)"
    return out

def scrape_openinsider(sym, limit=5):
    """OpenInsider search page (US): latest Form 4 insider trades."""
    if not is_us_ticker(sym): return {"symbol": sym, "source": "openinsider", "error": "US tickers only"}
    page = fetch_html("http://openinsider.com/search?q=" + sym.upper())
    rows = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, flags=re.S):
        text = strip_text(row)
        if re.search(r"\d{4}-\d{2}-\d{2}", text):
            rows.append(text[:180])
        if len(rows) >= limit: break
    return {"symbol": sym, "source": "openinsider-html", "trades": rows}


BOILERPLATE = ("livestream menu", "sign in create free account", "skip to content",
               "subscribe", "cookie", "all rights reserved", "terms of use",
               "privacy policy", "advertisement", "connecting decision makers", "search live tv markets")

def _walk_ld(obj, found):
    if isinstance(obj, dict):
        if obj.get("articleBody") or obj.get("@type") in ("NewsArticle", "Article", "BlogPosting"):
            found.append(obj)
        for v in obj.values(): _walk_ld(v, found)
    elif isinstance(obj, list):
        for v in obj: _walk_ld(v, found)

def extract_article(page, url=""):
    """Detailed article extraction from raw HTML (no JS execution): title,
    description, author, dates, section, keywords, headings, full body text,
    word count, images. Works where content is server-rendered or embedded
    (JSON-LD articleBody); paywalled/JS-only pages yield metadata + opening
    paragraphs at most. RSS/XML input is parsed into detailed items.
    Respect site terms; do not circumvent paywalls."""
    if page.lstrip().startswith("<?xml") or "<rss" in page[:2000] or "<feed" in page[:2000]:
        return extract_rss(page, url)
    def meta(prop):
        m = re.search(r'<meta[^>]+(?:property|name)=["\']' + re.escape(prop) +
                      r'["\'][^>]+content=["\']([^"\']+)', page, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']' +
                          re.escape(prop) + r'["\']', page, re.I)
        return html_mod.unescape(m.group(1)).strip() if m else None
    title = meta("og:title")
    if not title:
        m = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
        title = strip_text(m.group(1)) if m else None
    out = {"url": url, "title": title,
           "description": meta("og:description") or meta("description"),
           "published": meta("article:published_time"),
           "modified": meta("article:modified_time"),
           "section": meta("article:section"),
           "image": meta("og:image")}
    # JSON-LD (recursive: handles @graph)
    articles, ld = [], []
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.I | re.S):
        try: _walk_ld(json.loads(block), articles)
        except Exception: pass
    for it in articles:
        ld.append({k: it.get(k) for k in ("@type", "headline", "description", "datePublished", "dateModified") if it.get(k)})
        if it.get("author") and not out.get("author"):
            a = it["author"]; a = a[0] if isinstance(a, list) and a else a
            out["author"] = a.get("name") if isinstance(a, dict) else a
        if it.get("articleSection") and not out.get("section"): out["section"] = it["articleSection"]
        if it.get("keywords") and not out.get("keywords"): out["keywords"] = it["keywords"]
        if it.get("datePublished") and not out.get("published"): out["published"] = it["datePublished"]
        if it.get("dateModified") and not out.get("modified"): out["modified"] = it["dateModified"]
        if it.get("articleBody") and not out.get("body_text"):
            out["body_text"] = strip_text(it["articleBody"]) if "<" in it["articleBody"] else it["articleBody"].strip()
            out["body_source"] = "json-ld articleBody"
    if ld: out["json_ld"] = ld[:5]
    if not out.get("author"):
        out["author"] = meta("author") or meta("article:author")
    heads = []
    for tag in ("h1", "h2", "h3"):
        for h in re.findall(r"<%s[^>]*>(.*?)</%s>" % (tag, tag), page, re.I | re.S):
            t = strip_text(h)
            if 15 <= len(t) <= 220 and t not in heads: heads.append(t)
    out["headings"] = heads[:30]
    paras = []
    for para in re.findall(r"<p[^>]*>(.*?)</p>", page, re.I | re.S):
        t = strip_text(para)
        low = t.lower()
        if len(t) >= 60 and t not in paras and not any(b in low for b in BOILERPLATE):
            paras.append(t)
    out["paragraphs"] = paras[:200]
    if not out.get("body_text") and paras:
        out["body_text"] = "\n\n".join(paras)
        out["body_source"] = "html paragraphs"
    body = out.get("body_text") or ""
    out["word_count"] = len(body.split())
    out["reading_minutes"] = round(out["word_count"] / 200, 1) if body else 0
    out["paragraph_count"] = len(paras)
    imgs = []
    for tag in re.findall(r"<img[^>]+>", page, re.I):
        src = re.search(r'(?:src|data-src)=["\']([^"\']+)', tag, re.I)
        alt = re.search(r'alt=["\']([^"\']*)', tag, re.I)
        if src and src.group(1).startswith("http") and "logo" not in src.group(1).lower():
            item = {"src": src.group(1), "alt": html_mod.unescape(alt.group(1)) if alt else ""}
            if item not in imgs: imgs.append(item)
    out["images"] = imgs[:10]
    return out

def extract_rss(page, url=""):
    """Detailed RSS/Atom items: title, description, link, date, guid."""
    items = []
    for block in re.findall(r"<item>(.*?)</item>", page, re.S) or re.findall(r"<entry>(.*?)</entry>", page, re.S):
        def field(tag):
            m = re.search(r"<%s[^>]*>(.*?)</%s>" % (tag, tag), block, re.S)
            if m:
                inner = re.sub(r"<!\[CDATA\[|\]\]>", "", m.group(1))
                return strip_text(inner)
            return strip_text(m.group(1)) if m else None
        items.append({"title": field("title"), "description": field("description") or field("summary"),
                      "link": field("link"), "published": field("pubDate") or field("published") or field("updated"),
                      "guid": field("guid") or field("id")})
    chan = re.search(r"<channel>.*?<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", page, re.S)
    return {"url": url, "feed_title": strip_text(chan.group(1)) if chan else None,
            "item_count": len(items), "items": items[:50]}

def cmd_scrape(sym):
    out = []
    for fn in (scrape_finviz, scrape_stockanalysis, scrape_openinsider):
        try: out.append(fn(sym))
        except Exception as e: out.append({"symbol": sym, "source": fn.__name__, "error": str(e)})
    print(json.dumps(out, indent=2))


# --- Financial news site registry (live-tested 2026-12-08) ---
# html: ok = article/section extraction works, partial = metadata/headings only,
#       blocked = 401/402/403/connection reset to plain HTML fetching.
# rss: working feed URL or None. Prefer RSS for headlines; --article for body.
SITES = {
 "cnbc":            {"section": "https://www.cnbc.com/world/?region=world", "rss": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114", "html": "ok"},
 "bloomberg":       {"section": "https://www.bloomberg.com/markets", "rss": "https://feeds.bloomberg.com/markets/news.rss", "html": "partial-paywall"},
 "economist":       {"section": "https://www.economist.com/finance-and-economics", "rss": "https://www.economist.com/finance-and-economics/rss.xml", "html": "blocked-403"},
 "bbc":             {"section": "https://www.bbc.com/news/business", "rss": "https://feeds.bbci.co.uk/news/business/rss.xml", "html": "ok"},
 "guardian":        {"section": "https://www.theguardian.com/business", "rss": "https://www.theguardian.com/business/rss", "html": "partial-headings"},
 "scmp":            {"section": "https://www.scmp.com/business", "rss": "https://www.scmp.com/rss/2/feed", "html": "partial-headings"},
 "fortune":         {"section": "https://fortune.com/finance/", "rss": "https://fortune.com/feed/fortune-feeds/?id=3230629", "html": "ok"},
 "forbes":          {"section": "https://www.forbes.com/money/", "rss": None, "html": "ok"},
 "businessinsider": {"section": "https://www.businessinsider.com/markets", "rss": None, "html": "partial"},
 "morningstar":     {"section": "https://www.morningstar.com/markets", "rss": None, "html": "ok"},
 "nikkei":          {"section": "https://asia.nikkei.com/Business/Markets", "rss": None, "html": "ok"},
 "barrons":         {"section": "https://www.barrons.com/market-data", "rss": None, "html": "partial"},
 "kiplinger":       {"section": "https://www.kiplinger.com/investing", "rss": "https://www.kiplinger.com/feed/all", "html": "ok"},
 "seekingalpha":    {"section": "https://seekingalpha.com/market-news", "rss": "https://seekingalpha.com/market_currents.xml", "html": "partial-headings"},
 "motleyfool":      {"section": "https://www.fool.com/investing/", "rss": "https://www.fool.com/feeds/index.aspx", "html": "ok"},
 "nasdaq":          {"section": "https://www.nasdaq.com/market-activity/stocks/nvda/news-headlines", "rss": None, "html": "partial"},
 "tradingview":     {"section": "https://www.tradingview.com/news/", "rss": None, "html": "partial"},
 "benzinga":        {"section": "https://www.benzinga.com/markets", "rss": "https://www.benzinga.com/feed", "html": "blocked-403"},
 "investing":       {"section": "https://www.investing.com/news/stock-market-news", "rss": "https://www.investing.com/rss/news_25.rss", "html": "blocked-403"},
 "thestreet":       {"section": "https://www.thestreet.com/markets", "rss": "https://www.thestreet.com/.rss/full/", "html": "blocked-403"},
 "ft":              {"section": "https://www.ft.com/markets", "rss": "https://www.ft.com/markets?format=rss", "html": "blocked-403"},
 "wsj":             {"section": "https://www.wsj.com/finance", "rss": "https://feeds.a.dj.com/rss/RSSMarketsMain.xml", "html": "blocked-401"},
 "marketwatch":     {"section": "https://www.marketwatch.com/investing", "rss": "https://feeds.content.dowjones.io/public/rss/mw_topstories", "html": "blocked-401"},
 "reuters":         {"section": "https://www.reuters.com/markets/", "rss": None, "html": "blocked-401"},
 "ap":              {"section": "https://apnews.com/hub/financial-markets", "rss": None, "html": "blocked"},
 "investopedia":    {"section": "https://www.investopedia.com/markets-4427704", "rss": None, "html": "blocked-402"},
 "tipranks":        {"section": "https://www.tipranks.com/news", "rss": None, "html": "blocked-403"},
 "yahoofinance":    {"section": "https://finance.yahoo.com/news/", "rss": "https://feeds.finance.yahoo.com/rss/2.0/headline?s=^GSPC&region=US&lang=en-US", "html": "blocked-reset"},
 "aastocks":        {"section": "https://www.aastocks.com/en/stocks/news/aafn", "rss": None, "html": "partial-js"},
 "hkexnews":        {"section": "https://www.hkexnews.hk/index.htm", "rss": None, "html": "partial-js"},
 "eastmoney":       {"section": "https://finance.eastmoney.com/", "rss": None, "html": "partial-js"},
 "zacks":           {"section": "https://www.zacks.com/stock/news/", "rss": None, "html": "partial-js"},
}

def cmd_headlines(site, limit=20):
    info = SITES.get(site.lower())
    if not info:
        print(json.dumps({"error": f"unknown site {site}", "sites": sorted(SITES)})); return
    url = info["rss"] or info["section"]
    try:
        result = extract_article(fetch_html(url), url)
    except Exception as e:
        print(json.dumps({"site": site, "url": url, "html_status": info["html"], "error": str(e)})); return
    if result.get("items"):
        result["items"] = result["items"][:limit]
    result["site"] = site; result["html_status"] = info["html"]
    print(json.dumps(result, indent=2))

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("quote"); q.add_argument("symbols", nargs="+")
    c = sub.add_parser("chart"); c.add_argument("symbol"); c.add_argument("--interval", default="1d"); c.add_argument("--range", default="6mo")
    a = sub.add_parser("analyst"); a.add_argument("symbol")
    n = sub.add_parser("news"); n.add_argument("symbols", help="comma-separated")
    cal = sub.add_parser("calendar"); cal.add_argument("kind", choices=["earnings", "dividends"]); cal.add_argument("date")
    sc = sub.add_parser("scrape"); sc.add_argument("symbol")
    fh = sub.add_parser("fetch-html"); fh.add_argument("url"); fh.add_argument("--text", action="store_true", help="strip tags to plain text")
    fh.add_argument("--article", action="store_true", help="extract title/meta/headings/paragraphs as JSON")
    hl = sub.add_parser("headlines"); hl.add_argument("site"); hl.add_argument("--limit", type=int, default=20)
    sub.add_parser("sites")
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
    elif args.cmd == "scrape": cmd_scrape(args.symbol)
    elif args.cmd == "fetch-html":
        try:
            page = fetch_html(args.url)
        except Exception as e:
            print(json.dumps({"url": args.url, "error": str(e),
                              "hint": "blocked/paywalled/JS-only: try the site RSS feed (see endpoints.json) instead of circumventing"}))
            sys.exit(1)
        if args.article: print(json.dumps(extract_article(page, args.url), indent=2))
        else: print(strip_text(page) if args.text else page)
    elif args.cmd == "headlines": cmd_headlines(args.site, args.limit)
    elif args.cmd == "sites": print(json.dumps(SITES, indent=2))
    elif args.cmd == "endpoints":
        import os
        print(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "endpoints.json")).read())

if __name__ == "__main__":
    main()
