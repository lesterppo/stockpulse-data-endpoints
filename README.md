# stockpulse-data-endpoints

Primary (API-first) market data endpoints used by the StockPulse app, packaged for AI agents and developers. **No API keys, no accounts, no personal data.**

- [`endpoints.json`](endpoints.json) — machine-readable catalog of 40 endpoints (36 API + 4 HTML-fetching): realtime quotes, OHLCV, analyst ratings/targets, short interest, insider trades, options, screeners, SEC EDGAR/XBRL, news, calendars, crypto, macro.
- [`stock_data.py`](stock_data.py) — stdlib-only Python CLI implementing the core endpoints.
- [`AGENTS.md`](AGENTS.md) — operating rules for AI agents using these endpoints.

## Quick start

```bash
./stock_data.py quote NVDA AAPL 0700.HK BTC-USD
./stock_data.py chart NVDA --interval 5m --range 5d
./stock_data.py analyst NVDA
./stock_data.py news NVDA,SPY,QQQ
./stock_data.py calendar earnings 2026-12-08
./stock_data.py scrape NVDA        # Finviz + StockAnalysis + OpenInsider HTML
./stock_data.py fetch-html <url> --text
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
