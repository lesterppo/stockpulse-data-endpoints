package example.stockpulse;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Detailed article extraction from raw HTML (no JS execution), ported from
 * the public stockpulse-data-endpoints repo (stock_data.py --article).
 * Extracts title, description, author, dates, section, keywords, headings,
 * full body text (JSON-LD articleBody or HTML paragraphs with boilerplate
 * filtered), word count and images. Paywalled/JS-only pages yield metadata
 * plus opening paragraphs at most; low wordCount is the completeness signal.
 * Respect site terms; never circumvent paywalls or bot blocks.
 */
public final class ArticleParser {
    private ArticleParser() {}

    public static class Article {
        public String url = "", title = "", description = "", author = "";
        public String published = "", modified = "", section = "", keywords = "";
        public String image = "", bodyText = "", bodySource = "";
        public List<String> headings = new ArrayList<>();
        public List<String> paragraphs = new ArrayList<>();
        public List<String> images = new ArrayList<>();
        public int wordCount = 0;
        public double readingMinutes = 0;
    }

    private static final String[] BOILERPLATE = {
            "livestream menu", "sign in create free account", "skip to content",
            "subscribe", "cookie", "all rights reserved", "terms of use",
            "privacy policy", "advertisement", "connecting decision makers",
            "search live tv markets"};

    private static final Pattern SCRIPT_RE =
            Pattern.compile("<(script|style|noscript)[^>]*>.*?</\\1>",
                    Pattern.CASE_INSENSITIVE | Pattern.DOTALL);
    private static final Pattern TAG_RE = Pattern.compile("<[^>]+>");
    private static final Pattern TITLE_RE =
            Pattern.compile("<title[^>]*>(.*?)</title>", Pattern.CASE_INSENSITIVE | Pattern.DOTALL);
    private static final Pattern LD_RE =
            Pattern.compile("<script[^>]+application/ld\\+json[^>]*>(.*?)</script>",
                    Pattern.CASE_INSENSITIVE | Pattern.DOTALL);
    private static final Pattern P_RE =
            Pattern.compile("<p[^>]*>(.*?)</p>", Pattern.CASE_INSENSITIVE | Pattern.DOTALL);
    private static final Pattern IMG_RE =
            Pattern.compile("<img[^>]+>", Pattern.CASE_INSENSITIVE);

    public static String stripText(String html) {
        if (html == null) return "";
        String body = SCRIPT_RE.matcher(html).replaceAll(" ");
        String text = TAG_RE.matcher(body).replaceAll(" ");
        text = decodeEntities(text);
        return text.replaceAll("\\s+", " ").trim();
    }

    static String decodeEntities(String s) {
        if (s == null) return "";
        s = s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                .replace("&quot;", "\"").replace("&#39;", "'").replace("&apos;", "'")
                .replace("&nbsp;", " ");
        Matcher m = Pattern.compile("&#(\\d+);").matcher(s);
        StringBuffer sb = new StringBuffer();
        while (m.find()) {
            int code = Integer.parseInt(m.group(1));
            m.appendReplacement(sb, Matcher.quoteReplacement(
                    code > 0 && code < 0x110000 ? String.valueOf((char) code) : " "));
        }
        m.appendTail(sb);
        return sb.toString();
    }

    private static String meta(String page, String prop) {
        Pattern[] pats = {
                Pattern.compile("<meta[^>]+(?:property|name)=[\"']" + Pattern.quote(prop)
                        + "[\"'][^>]+content=[\"']([^\"']+)", Pattern.CASE_INSENSITIVE),
                Pattern.compile("<meta[^>]+content=[\"']([^\"']+)[\"'][^>]+(?:property|name)=[\"']"
                        + Pattern.quote(prop) + "[\"']", Pattern.CASE_INSENSITIVE)};
        for (Pattern p : pats) {
            Matcher m = p.matcher(page);
            if (m.find()) return decodeEntities(m.group(1)).trim();
        }
        return "";
    }

    private static void walkLd(Object obj, List<JSONObject> found) {
        if (obj instanceof JSONObject) {
            JSONObject o = (JSONObject) obj;
            String type = o.optString("@type", "");
            if (o.has("articleBody") || "NewsArticle".equals(type)
                    || "Article".equals(type) || "BlogPosting".equals(type)) {
                found.add(o);
            }
            JSONArray names = o.names();
            if (names != null) {
                for (int i = 0; i < names.length(); i++) walkLd(o.opt(names.optString(i)), found);
            }
        } else if (obj instanceof JSONArray) {
            JSONArray a = (JSONArray) obj;
            for (int i = 0; i < a.length(); i++) walkLd(a.opt(i), found);
        }
    }

    public static Article parse(String page, String url) {
        Article out = new Article();
        out.url = url == null ? "" : url;
        if (page == null) page = "";
        out.title = meta(page, "og:title");
        if (out.title.isEmpty()) {
            Matcher m = TITLE_RE.matcher(page);
            if (m.find()) out.title = stripText(m.group(1));
        }
        out.description = meta(page, "og:description");
        if (out.description.isEmpty()) out.description = meta(page, "description");
        out.published = meta(page, "article:published_time");
        out.modified = meta(page, "article:modified_time");
        out.section = meta(page, "article:section");
        out.image = meta(page, "og:image");
        out.author = meta(page, "author");

        List<JSONObject> articles = new ArrayList<>();
        Matcher ld = LD_RE.matcher(page);
        while (ld.find()) {
            try {
                String block = ld.group(1).trim();
                Object obj = block.startsWith("[") ? new JSONArray(block) : new JSONObject(block);
                walkLd(obj, articles);
            } catch (Exception ignored) {}
        }
        for (JSONObject it : articles) {
            if (out.author.isEmpty() && it.has("author")) {
                Object a = it.opt("author");
                if (a instanceof JSONArray && ((JSONArray) a).length() > 0) a = ((JSONArray) a).opt(0);
                out.author = a instanceof JSONObject ? ((JSONObject) a).optString("name", "")
                        : String.valueOf(a);
            }
            if (out.section.isEmpty()) out.section = it.optString("articleSection", "");
            if (out.keywords.isEmpty()) out.keywords = it.optString("keywords", "");
            if (out.published.isEmpty()) out.published = it.optString("datePublished", "");
            if (out.modified.isEmpty()) out.modified = it.optString("dateModified", "");
            String body = it.optString("articleBody", "");
            if (out.bodyText.isEmpty() && !body.isEmpty()) {
                out.bodyText = body.contains("<") ? stripText(body) : body.trim();
                out.bodySource = "json-ld articleBody";
            }
        }

        for (String tag : new String[]{"h1", "h2", "h3"}) {
            Matcher m = Pattern.compile("<" + tag + "[^>]*>(.*?)</" + tag + ">",
                    Pattern.CASE_INSENSITIVE | Pattern.DOTALL).matcher(page);
            while (m.find()) {
                String t = stripText(m.group(1));
                if (t.length() >= 15 && t.length() <= 220 && !out.headings.contains(t)) {
                    out.headings.add(t);
                }
            }
        }
        if (out.headings.size() > 30) out.headings = new ArrayList<>(out.headings.subList(0, 30));

        Matcher pm = P_RE.matcher(page);
        while (pm.find()) {
            String t = stripText(pm.group(1));
            String low = t.toLowerCase(java.util.Locale.US);
            boolean boiler = false;
            for (String b : BOILERPLATE) if (low.contains(b)) { boiler = true; break; }
            if (t.length() >= 60 && !boiler && !out.paragraphs.contains(t)) out.paragraphs.add(t);
            if (out.paragraphs.size() >= 200) break;
        }
        if (out.bodyText.isEmpty() && !out.paragraphs.isEmpty()) {
            StringBuilder sb = new StringBuilder();
            for (String para : out.paragraphs) {
                if (sb.length() > 0) sb.append("\n\n");
                sb.append(para);
            }
            out.bodyText = sb.toString();
            out.bodySource = "html paragraphs";
        }
        out.wordCount = out.bodyText.isEmpty() ? 0 : out.bodyText.split("\\s+").length;
        out.readingMinutes = out.wordCount / 200.0;

        Matcher im = IMG_RE.matcher(page);
        while (im.find() && out.images.size() < 10) {
            Matcher src = Pattern.compile("(?:src|data-src)=[\"']([^\"']+)",
                    Pattern.CASE_INSENSITIVE).matcher(im.group());
            if (src.find() && src.group(1).startsWith("http")
                    && !src.group(1).toLowerCase(java.util.Locale.US).contains("logo")
                    && !out.images.contains(src.group(1))) {
                out.images.add(src.group(1));
            }
        }
        return out;
    }

    /** Fetch + parse one article URL. Throws on HTTP block (401/403/...). */
    public static Article fetch(String url) throws Exception {
        return parse(NewsSites.httpGet(url), url);
    }
}
