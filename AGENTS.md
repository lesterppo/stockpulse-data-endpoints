# AGENTS.md — using these endpoints

You are an AI agent consuming `endpoints.json` / `stock_data.py`.

- Start with `./stock_data.py quote <symbols>` for prices; it already races Tencent → Nasdaq → Yahoo (Coinbase for `*-USD`) and fails soft.
- For technical analysis, pull `./stock_data.py chart <SYM> --interval 1d --range 1y` (daily) and `--interval 5m --range 5d` (intraday incl. pre/post-market). Compute indicators yourself; check the last bar timestamp and timezone before calling anything "realtime".
- Prior close: use the last daily bar, never Yahoo `meta.chartPreviousClose`.
- Analyst context: `./stock_data.py analyst <SYM>` (Nasdaq ratings, target, short interest, insiders). Targets are 12-month; after a crash the low target may equal spot.
- Catalysts: `./stock_data.py calendar earnings <YYYY-MM-DD>` and the `econ-calendar` endpoint (filter `country=USD`, `impact=High` for FOMC/CPI).
- Never commit cookies, crumbs, tokens, or account data. The Yahoo crumb is runtime-only.
- Back off on 429/403. Do not parallel-hammer a single provider; batch where supported (Tencent).
- Report source + timestamp with every price. Market data is not financial advice.
- HTML supplements: `./stock_data.py scrape <SYM>` (Finviz snapshot, StockAnalysis forecast, OpenInsider Form 4) and `./stock_data.py fetch-html <url> --text`. Scraping is last resort: cache, low rate, expect layout changes, fail soft.
- News sites: CNBC articles extract fully with `fetch-html --article`; Bloomberg gives title/description/opening only; Economist/Reuters/FT/WSJ/MarketWatch block plain HTML (401/403) — use their RSS feeds from endpoints.json. Never circumvent paywalls/bot blocks.
- Detailed articles: `fetch-html <url> --article` returns full `body_text`, author, dates, section, keywords, headings, word count, images; RSS URLs return detailed items. Check `word_count`/`body_source` to judge completeness (paywall truncation shows as low word count).
- 32-site registry: `./stock_data.py sites`, then `./stock_data.py headlines <site>` (RSS first, section extraction fallback). For article body, follow the item link with `fetch-html --article` only where html status is ok/partial; blocked sites stay RSS-only.
