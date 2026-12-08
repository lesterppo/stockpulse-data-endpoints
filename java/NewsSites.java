package example.stockpulse;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

/**
 * Financial news site registry (32 sites, live-tested 2026-12-08) synced with
 * the public stockpulse-data-endpoints repo. htmlStatus: ok = article/section
 * extraction works; partial* = headings/metadata/paywall/JS shell;
 * blocked* = 401/402/403/reset to plain HTML fetching (RSS-only).
 * Prefer RSS for headlines; ArticleParser for article body where allowed.
 * Never circumvent paywalls or bot blocks.
 */
public final class NewsSites {
    private NewsSites() {}

    public static class Site {
        public final String name, section, rss, htmlStatus;
        Site(String name, String section, String rss, String htmlStatus) {
            this.name = name; this.section = section; this.rss = rss; this.htmlStatus = htmlStatus;
        }
    }

    public static final Site[] SITES = {
        new Site("cnbc", "https://www.cnbc.com/world/?region=world", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114", "ok"),
        new Site("bloomberg", "https://www.bloomberg.com/markets", "https://feeds.bloomberg.com/markets/news.rss", "partial-paywall"),
        new Site("economist", "https://www.economist.com/finance-and-economics", "https://www.economist.com/finance-and-economics/rss.xml", "blocked-403"),
        new Site("bbc", "https://www.bbc.com/news/business", "https://feeds.bbci.co.uk/news/business/rss.xml", "ok"),
        new Site("guardian", "https://www.theguardian.com/business", "https://www.theguardian.com/business/rss", "partial-headings"),
        new Site("scmp", "https://www.scmp.com/business", "https://www.scmp.com/rss/2/feed", "partial-headings"),
        new Site("fortune", "https://fortune.com/finance/", "https://fortune.com/feed/fortune-feeds/?id=3230629", "ok"),
        new Site("forbes", "https://www.forbes.com/money/", null, "ok"),
        new Site("businessinsider", "https://www.businessinsider.com/markets", null, "partial"),
        new Site("morningstar", "https://www.morningstar.com/markets", null, "ok"),
        new Site("nikkei", "https://asia.nikkei.com/Business/Markets", null, "ok"),
        new Site("barrons", "https://www.barrons.com/market-data", null, "partial"),
        new Site("kiplinger", "https://www.kiplinger.com/investing", "https://www.kiplinger.com/feed/all", "ok"),
        new Site("seekingalpha", "https://seekingalpha.com/market-news", "https://seekingalpha.com/market_currents.xml", "partial-headings"),
        new Site("motleyfool", "https://www.fool.com/investing/", "https://www.fool.com/feeds/index.aspx", "ok"),
        new Site("nasdaq", "https://www.nasdaq.com/market-activity/stocks/nvda/news-headlines", null, "partial"),
        new Site("tradingview", "https://www.tradingview.com/news/", null, "partial"),
        new Site("benzinga", "https://www.benzinga.com/markets", "https://www.benzinga.com/feed", "blocked-403"),
        new Site("investing", "https://www.investing.com/news/stock-market-news", "https://www.investing.com/rss/news_25.rss", "blocked-403"),
        new Site("thestreet", "https://www.thestreet.com/markets", "https://www.thestreet.com/.rss/full/", "blocked-403"),
        new Site("ft", "https://www.ft.com/markets", "https://www.ft.com/markets?format=rss", "blocked-403"),
        new Site("wsj", "https://www.wsj.com/finance", "https://feeds.a.dj.com/rss/RSSMarketsMain.xml", "blocked-401"),
        new Site("marketwatch", "https://www.marketwatch.com/investing", "https://feeds.content.dowjones.io/public/rss/mw_topstories", "blocked-401"),
        new Site("reuters", "https://www.reuters.com/markets/", null, "blocked-401"),
        new Site("ap", "https://apnews.com/hub/financial-markets", null, "blocked"),
        new Site("investopedia", "https://www.investopedia.com/markets-4427704", null, "blocked-402"),
        new Site("tipranks", "https://www.tipranks.com/news", null, "blocked-403"),
        new Site("yahoofinance", "https://finance.yahoo.com/news/", "https://feeds.finance.yahoo.com/rss/2.0/headline?s=^GSPC&region=US&lang=en-US", "blocked-reset"),
        new Site("aastocks", "https://www.aastocks.com/en/stocks/news/aafn", null, "partial-js"),
        new Site("hkexnews", "https://www.hkexnews.hk/index.htm", null, "partial-js"),
        new Site("eastmoney", "https://finance.eastmoney.com/", null, "partial-js"),
        new Site("zacks", "https://www.zacks.com/stock/news/", null, "partial-js"),
    };

    public static Site byName(String name) {
        for (Site s : SITES) if (s.name.equalsIgnoreCase(name)) return s;
        return null;
    }

    public static List<Site> withRss() {
        List<Site> out = new ArrayList<>();
        for (Site s : SITES) if (s.rss != null) out.add(s);
        return out;
    }

    static String httpGet(String url) throws Exception {
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        conn.setConnectTimeout(10000);
        conn.setReadTimeout(20000);
        conn.setRequestProperty("User-Agent",
                "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36");
        conn.setRequestProperty("Accept-Language", "en-US,en;q=0.9");
        conn.setRequestProperty("Accept", "text/html,application/rss+xml,application/xml,*/*");
        int code = conn.getResponseCode();
        InputStream in = code >= 200 && code < 300 ? conn.getInputStream() : conn.getErrorStream();
        StringBuilder sb = new StringBuilder();
        if (in != null) {
            BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));
            String line;
            while ((line = br.readLine()) != null) sb.append(line).append('\n');
            br.close();
        }
        conn.disconnect();
        if (code < 200 || code >= 300) throw new Exception("HTTP " + code);
        return sb.toString();
    }

    /** Headlines for one site: RSS when available, else section extraction. */
    public static List<MarketDataApi.NewsItem> fetchHeadlines(String siteName, int limit) {
        Site site = byName(siteName);
        List<MarketDataApi.NewsItem> out = new ArrayList<>();
        if (site == null) return out;
        try {
            if (site.rss != null) {
                out = MarketDataApi.parseRss(httpGet(site.rss));
                for (MarketDataApi.NewsItem it : out) {
                    if (it.publisher == null || it.publisher.isEmpty()) it.publisher = site.name;
                }
            } else {
                ArticleParser.Article a = ArticleParser.parse(httpGet(site.section), site.section);
                for (String h : a.headings) {
                    MarketDataApi.NewsItem it = new MarketDataApi.NewsItem();
                    it.title = h; it.publisher = site.name; it.link = site.section;
                    out.add(it);
                }
            }
        } catch (Exception ignored) {}
        return out.size() > limit ? new ArrayList<>(out.subList(0, limit)) : out;
    }

    /**
     * Market headlines from every working RSS feed in parallel (17 sites),
     * capped per feed, deduped and time-sorted by caller.
     */
    public static List<MarketDataApi.NewsItem> fetchAllRssHeadlines(int perFeedCap) {
        List<Site> sites = withRss();
        ExecutorService pool = Executors.newFixedThreadPool(Math.min(8, sites.size()));
        List<Future<List<MarketDataApi.NewsItem>>> futures = new ArrayList<>();
        for (Site s : sites) {
            final String name = s.name;
            futures.add(pool.submit(() -> fetchHeadlines(name, perFeedCap)));
        }
        List<MarketDataApi.NewsItem> out = new ArrayList<>();
        for (Future<List<MarketDataApi.NewsItem>> f : futures) {
            try {
                List<MarketDataApi.NewsItem> part = f.get(25, TimeUnit.SECONDS);
                if (part != null) out.addAll(part);
            } catch (Exception ignored) {}
        }
        pool.shutdownNow();
        return out;
    }
}
