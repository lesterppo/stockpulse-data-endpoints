# stockpulse-data-endpoints

Primary (API-first) market data endpoints used by the StockPulse app, packaged for AI agents and developers. **No API keys, no accounts, no personal data.**

- [`endpoints.json`](endpoints.json) — machine-readable catalog of 45 entries (36 API + 9 HTML/RSS news, incl. 32-site registry): realtime quotes, OHLCV, analyst ratings/targets, short interest, insider trades, options, screeners, SEC EDGAR/XBRL, news, calendars, crypto, macro.
- [`stock_data.py`](stock_data.py) — stdlib-only Python CLI implementing the core endpoints.
- [`AGENTS.md`](AGENTS.md) — operating rules for AI agents using these endpoints.
- [`java/`](java/) — Android/Java reference implementation (`NewsSites` 32-site registry + `ArticleParser` detailed extraction), as integrated into StockPulse v16.4. Package renamed to `example.stockpulse`; `NewsSites` expects a `MarketDataApi.NewsItem`/`parseRss` equivalent in your app.

## Quick start

```bash
./stock_data.py quote NVDA AAPL 0700.HK BTC-USD
./stock_data.py chart NVDA --interval 5m --range 5d
./stock_data.py analyst NVDA
./stock_data.py news NVDA,SPY,QQQ
./stock_data.py calendar earnings 2026-12-08
./stock_data.py sites
./stock_data.py headlines economist
./stock_data.py scrape NVDA        # Finviz + StockAnalysis + OpenInsider HTML
./stock_data.py fetch-html <url> --text
./stock_data.py fetch-html <article-url> --article   # detailed: title/author/dates/section/keywords/headings/full body_text/word_count/images; RSS URLs -> detailed items
./stock_data.py endpoints
```

## Design rules (learned in production)

1. **API first.** Official or site-internal JSON endpoints before any HTML scraping. HTML scraping supplements (Finviz, StockAnalysis, OpenInsider) are included as working code, used only where no API exists, displayed below API lines, fail-soft, one page per symbol.
2. **Price = single best source.** Race Tencent / Sina / Nasdaq / Coinbase / Kraken / Yahoo, score by freshness > reliability > latency, display one price with its source and timestamp. Never average.
3. **News/analyst = parallel, all shown.** They don't conflict; load together, each fails soft.
4. **Validate before accept.** Price > 0, sane timestamp; early-exit the race after the first valid quote plus a short grace window (~700 ms).
5. **Cache slow data, never the realtime price.** Sparklines/fundamentals/analyst for minutes; price fetched live every tick.
6. **Yahoo trap:** `meta.chartPreviousClose` is the close before the requested range, not yesterday's close. Derive prior close from daily bars. The last 5-minute bar with `includePrePost=true` is the pre/post-market price.

## Privacy

This repo contains no credentials, cookies, tokens, account identifiers, watchlists, or user data. The Yahoo crumb flow is documented as a procedure only — obtain your own anonymous session cookie at runtime and never commit it.

## Caveats

Most endpoints are unofficial and can change or rate-limit without notice. Respect each provider's terms, cache aggressively, back off on 429/403, and keep request rates near ordinary app use (price/book ~3 s in-app, options ~21 s, widgets ~120 s). SEC EDGAR requires a declared User-Agent and ≤10 req/s. Market data is not financial advice; verify timestamps/timezones before acting.

## License

MIT

## News-site HTML test matrix (live-verified 2026-12-08)

| Site | HTML article | Section page | RSS |
|---|---|---|---|
| CNBC | ✅ full body + JSON-LD | headlines in text | ✅ |
| Bloomberg | ⚠️ title/description/opening, then paywall | JS shell, meta only | ✅ markets feed |
| The Economist | ❌ 403 | ❌ 403 | ✅ finance-and-economics |
| Reuters / FT / WSJ / MarketWatch | ❌ 401/403 | ❌ 401/403 | MarketWatch ✅ |
| Yahoo Finance quote page | ❌ connection reset | — | use chart API instead |

Rule: try `--article`; on 401/403/paywall, fall back to the site's RSS feed in `endpoints.json`. Never circumvent paywalls or bot blocks.

Detailed article fields: `title, description, author, published, modified, section, keywords, headings, paragraphs, body_text, body_source (json-ld articleBody | html paragraphs), word_count, reading_minutes, images`. Boilerplate (nav/sign-in/subscribe/cookie) is filtered. Example live results 2026-12-08: CNBC article = 1,672 words / 46 paragraphs / author + section extracted; Bloomberg article = 159 words before paywall truncation; Economist RSS = 300 detailed items (title/description/link/date).

## Financial news site registry (32 sites, live-tested 2026-12-08)

`./stock_data.py sites` lists every site with section URL, RSS URL, and HTML status. `./stock_data.py headlines <site>` returns detailed RSS items when a feed works, else section-page extraction.

- **HTML extraction OK:** CNBC, BBC, Fortune, Forbes, Morningstar, Nikkei, Kiplinger, Motley Fool
- **Partial** (headings/metadata/paywall/JS shell): Bloomberg, Guardian, SCMP, Business Insider, Barron's, Seeking Alpha, Nasdaq, TradingView, AAStocks, HKEXnews, Eastmoney, Zacks
- **Blocked to plain HTML** (401/402/403/reset): Economist, Reuters, FT, WSJ, MarketWatch, AP, Investopedia, Benzinga, Investing.com, TheStreet, TipRanks, Yahoo Finance
- **Working RSS (17):** CNBC, Bloomberg, Economist, BBC, Guardian, SCMP, Fortune, Kiplinger, Seeking Alpha, Motley Fool, Benzinga, Investing.com, TheStreet, FT, WSJ, MarketWatch, Yahoo Finance

## App integration (StockPulse v16.4, 2026-12-09)

The StockPulse Android app now uses this catalog directly: market news loads all 17 working RSS feeds in parallel (capped per feed, deduped, time-sorted), and tapping a headline runs the detailed `ArticleParser` (author/section/word-count meta line + full body, AI summarize on top). Java live test matched the Python parser exactly on a CNBC article (1,672 words, 46 paragraphs).
