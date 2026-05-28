import feedparser
import httpx
from bs4 import BeautifulSoup
import re
import urllib.parse
from datetime import datetime
import logging
from typing import List, Dict, Any
from app.config import settings

logger = logging.getLogger(__name__)

# Mapping country names/codes to Google News params
GEO_CONFIGS = {
    "brazil": {"hl": "pt-BR", "gl": "BR", "ceid": "BR:pt"},
    "br": {"hl": "pt-BR", "gl": "BR", "ceid": "BR:pt"},
    "mexico": {"hl": "es-MX", "gl": "MX", "ceid": "MX:es"},
    "mx": {"hl": "es-MX", "gl": "MX", "ceid": "MX:es"},
    "india": {"hl": "en-IN", "gl": "IN", "ceid": "IN:en"},
    "in": {"hl": "en-IN", "gl": "IN", "ceid": "IN:en"},
    "russia": {"hl": "ru", "gl": "RU", "ceid": "RU:ru"},
    "ru": {"hl": "ru", "gl": "RU", "ceid": "RU:ru"},
    "usa": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
    "us": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
}


def clean_html(html_content: str) -> str:
    if not html_content:
        return ""
    soup = BeautifulSoup(html_content, "html.parser")
    # remove script and style elements
    for script in soup(["script", "style"]):
        script.decompose()
    text = soup.get_text()
    # break into lines and remove leading and trailing space on each
    lines = (line.strip() for line in text.splitlines())
    # break multi-headlines into a line each
    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
    # drop blank lines
    text = "\n".join(chunk for chunk in chunks if chunk)
    return text[:2000]  # Limit to 2000 chars of body content for LLM input sizing


def simple_title_dedup(articles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    unique_articles = []
    seen_words_sets = []
    for art in articles:
        title = art["title"]
        # Strip publisher suffix at the end (e.g., " - Fox News", " | Bloomberg", " - López-Dóriga Digital")
        title_clean = re.sub(r"\s+[-|]\s+[^|-]+$", "", title).strip()

        # Tokenize and normalize title to lowercase alphanumeric words
        words = set(re.findall(r"[a-z0-9а-яё]+", title_clean.lower()))
        if not words:
            continue

        # Jaccard similarity check to skip near-duplicate coverage
        is_dup = False
        for seen_words in seen_words_sets:
            intersection = len(words.intersection(seen_words))
            union = len(words.union(seen_words))
            if (
                union > 0 and (intersection / union) > 0.55
            ):  # 55% word overlap threshold
                is_dup = True
                break
        if not is_dup:
            seen_words_sets.append(words)
            art["title"] = title_clean  # Save the nice cleaned title
            unique_articles.append(art)
    return unique_articles


async def fetch_article_content(client: httpx.AsyncClient, url: str) -> str:
    try:
        # User agent is critical to avoid being blocked by news sites
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        # Follow redirects, wait up to 5 seconds
        response = await client.get(
            url, headers=headers, follow_redirects=True, timeout=5.0
        )
        if response.status_code == 200:
            return clean_html(response.text)
    except Exception as e:
        logger.warning(f"Failed to fetch content for {url}: {str(e)}")
    return ""


DEFAULT_LOCALIZED_QUERIES = {
    "pt": [
        "economia OR finanças OR imposto OR banco OR salário OR preços OR inflação OR dívida OR dinheiro OR aposentadoria",
        "escândalo OR celebridade OR crime OR corrupção OR fraude OR prisão OR processo",
        "viral OR trend OR fofoca OR rede social OR TikTok OR Twitter OR Reddit",
        "crise OR protesto OR greve OR medo OR desemprego OR perda OR pobreza OR emergência",
        "",
    ],
    "es": [
        "economía OR finanzas OR impuesto OR banco OR salario OR precios OR inflación OR deuda OR dinero OR jubilación",
        "escándalo OR celebridad OR crimen OR corrupción OR fraude OR arresto OR demanda",
        "viral OR trend OR chisme OR red social OR TikTok OR Twitter OR Reddit",
        "crisis OR protesta OR huelga OR miedo OR desempleo OR pérdida OR pobreza OR emergencia",
        "",
    ],
    "ru": [
        "экономика OR финансы OR налоги OR банк OR зарплата OR цены OR инфляция OR долг OR деньги OR пенсия",
        "скандал OR звезда OR знаменитость OR криминал OR коррупция OR мошенничество OR арест OR суд",
        "вирусный OR тренд OR слухи OR соцсети OR TikTok OR Twitter OR Telegram",
        "кризис OR протест OR забастовка OR страх OR безработица OR бедность OR ЧП",
        "",
    ],
    "en": [
        "finance OR economy OR tax OR bank OR salary OR prices OR inflation OR debt OR money OR pension",
        "scandal OR celebrity OR crime OR corruption OR fraud OR arrest OR lawsuit",
        "viral OR trend OR gossip OR social media OR TikTok OR Twitter OR Reddit",
        "crisis OR protest OR strike OR fear OR layoff OR loss OR poverty OR emergency",
        "",
    ],
}


SUBREDDITS_BY_COUNTRY = {
    "brazil": ["brasil", "investimentos", "brazil"],
    "br": ["brasil", "investimentos", "brazil"],
    "mexico": ["mexico", "MexicoFinanciero"],
    "mx": ["mexico", "MexicoFinanciero"],
    "india": ["india", "IndiaFinance"],
    "in": ["india", "IndiaFinance"],
    "russia": ["pikabu"],
    "ru": ["pikabu"],
}


async def collect_reddit_news(country: str, limit: int = 15) -> List[Dict[str, Any]]:
    country_lower = country.lower().strip()
    subreddits = SUBREDDITS_BY_COUNTRY.get(country_lower, ["news", "worldnews"])
    articles = []

    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    async with httpx.AsyncClient() as client:
        for sub in subreddits:
            url = f"https://www.reddit.com/r/{sub}/new/.rss"
            try:
                logger.info(f"Fetching Reddit RSS for /r/{sub}...")
                response = await client.get(url, headers=headers, timeout=8.0)
                if response.status_code == 200:
                    feed = feedparser.parse(response.text)
                    for entry in feed.entries:
                        pub_date = None
                        if hasattr(entry, "updated_parsed") and entry.updated_parsed:
                            pub_date = datetime(*entry.updated_parsed[:6])
                        else:
                            pub_date = datetime.utcnow()

                        articles.append(
                            {
                                "title": entry.title,
                                "source_url": entry.link,
                                "source_type": f"Reddit-тренд (/r/{sub})",
                                "news_date": pub_date.date()
                                if pub_date
                                else datetime.utcnow().date(),
                                "pub_date_str": pub_date.strftime("%Y-%m-%d")
                                if pub_date
                                else "unknown",
                                "summary": entry.summary
                                if hasattr(entry, "summary")
                                else "",
                                "body": "",
                            }
                        )
            except Exception as e:
                logger.warning(f"Failed to fetch Reddit RSS for /r/{sub}: {str(e)}")

    return articles[:limit]


async def collect_gnews(
    country: str, query: str, language: str, limit: int = 10
) -> List[Dict[str, Any]]:
    apikey = getattr(settings, "GNEWS_API_KEY", None)
    if not apikey:
        return []

    config = GEO_CONFIGS.get(country.lower().strip()) or {"hl": "en", "gl": "US"}
    lang = language or config.get("hl", "en")
    gl = config.get("gl", "US")

    encoded_q = urllib.parse.quote(query)
    url = f"https://gnews.io/api/v4/search?q={encoded_q}&lang={lang}&country={gl}&max={limit}&apikey={apikey}"

    articles = []
    try:
        logger.info(f"Querying GNews API for: {query}")
        async with httpx.AsyncClient() as client:
            response = await client.get(url, timeout=10.0)
            if response.status_code == 200:
                data = response.json()
                for art in data.get("articles", []):
                    pub_date = None
                    pub_str = art.get("publishedAt")
                    if pub_str:
                        try:
                            pub_date = datetime.strptime(pub_str, "%Y-%m-%dT%H:%M:%SZ")
                        except Exception:
                            pub_date = datetime.utcnow()

                    articles.append(
                        {
                            "title": art.get("title", ""),
                            "source_url": art.get("url", ""),
                            "source_type": f"GNews API ({art.get('source', {}).get('name', 'СМИ')})",
                            "news_date": pub_date.date()
                            if pub_date
                            else datetime.utcnow().date(),
                            "pub_date_str": pub_date.strftime("%Y-%m-%d")
                            if pub_date
                            else "unknown",
                            "summary": art.get("description", ""),
                            "body": art.get("content", ""),
                        }
                    )
    except Exception as e:
        logger.error(f"Error querying GNews API: {str(e)}")

    return articles


async def collect_newsapi(
    query: str, language: str, limit: int = 10
) -> List[Dict[str, Any]]:
    apikey = getattr(settings, "NEWSAPI_API_KEY", None)
    if not apikey:
        return []

    lang = language or "en"
    encoded_q = urllib.parse.quote(query)
    url = f"https://newsapi.org/v2/everything?q={encoded_q}&language={lang}&pageSize={limit}&apiKey={apikey}"

    articles = []
    try:
        logger.info(f"Querying NewsAPI.org for: {query}")
        async with httpx.AsyncClient() as client:
            response = await client.get(url, timeout=10.0)
            if response.status_code == 200:
                data = response.json()
                for art in data.get("articles", []):
                    pub_date = None
                    pub_str = art.get("publishedAt")
                    if pub_str:
                        try:
                            pub_date = datetime.strptime(
                                pub_str[:19], "%Y-%m-%dT%H:%M:%S"
                            )
                        except Exception:
                            pub_date = datetime.utcnow()

                    articles.append(
                        {
                            "title": art.get("title", ""),
                            "source_url": art.get("url", ""),
                            "source_type": f"NewsAPI ({art.get('source', {}).get('name', 'СМИ')})",
                            "news_date": pub_date.date()
                            if pub_date
                            else datetime.utcnow().date(),
                            "pub_date_str": pub_date.strftime("%Y-%m-%d")
                            if pub_date
                            else "unknown",
                            "summary": art.get("description", ""),
                            "body": art.get("content", ""),
                        }
                    )
    except Exception as e:
        logger.error(f"Error querying NewsAPI.org: {str(e)}")

    return articles


async def collect_news(
    country: str,
    custom_rss_list: List[str] = None,
    search_queries: List[str] = None,
    language: str = "en",
    limit: int = 30,
) -> List[Dict[str, Any]]:
    articles = []

    # 1. Determine queries based on user queries or default localized queries matching TZ criteria
    lang_key = (language or "en").lower().strip()
    queries = (
        search_queries
        if (search_queries and len(search_queries) > 0)
        else DEFAULT_LOCALIZED_QUERIES.get(lang_key, DEFAULT_LOCALIZED_QUERIES["en"])
    )

    # 2. Query GNews / NewsAPI if credentials are available
    if getattr(settings, "GNEWS_API_KEY", None):
        for q in queries[:2]:
            if q:
                gnews_res = await collect_gnews(country, q, lang_key, limit=10)
                articles.extend(gnews_res)

    if getattr(settings, "NEWSAPI_API_KEY", None):
        for q in queries[:2]:
            if q:
                newsapi_res = await collect_newsapi(q, lang_key, limit=10)
                articles.extend(newsapi_res)

    # 3. Fetch Reddit news
    reddit_res = await collect_reddit_news(country, limit=10)
    articles.extend(reddit_res)

    # 4. Determine RSS sources
    urls_to_parse = custom_rss_list or []

    if not urls_to_parse:
        # Use Google News RSS as fallback
        country_lower = country.lower().strip()
        config = GEO_CONFIGS.get(country_lower) or {
            "hl": "en",
            "gl": "US",
            "ceid": "US:en",
        }

        for q in queries:
            if q:
                encoded_q = urllib.parse.quote(q)
                rss_url = f"https://news.google.com/rss/search?q={encoded_q}+when:7d&hl={config['hl']}&gl={config['gl']}&ceid={config['ceid']}"
            else:
                rss_url = f"https://news.google.com/rss?hl={config['hl']}&gl={config['gl']}&ceid={config['ceid']}"
            urls_to_parse.append(rss_url)

    # 2. Parse feeds
    for url in urls_to_parse:
        try:
            logger.info(f"Parsing feed: {url}")
            feed = feedparser.parse(url)
            for entry in feed.entries:
                pub_date = None
                if hasattr(entry, "published_parsed") and entry.published_parsed:
                    pub_date = datetime(*entry.published_parsed[:6])
                elif hasattr(entry, "updated_parsed") and entry.updated_parsed:
                    pub_date = datetime(*entry.updated_parsed[:6])
                else:
                    pub_date = datetime.utcnow()

                # Source type extraction
                source_type = "СМИ"
                source_name = "Google News"
                if hasattr(entry, "source") and entry.source:
                    source_name = entry.source.get("title", "СМИ")

                # Check for popular social platforms in titles/links to classify source_type
                link = entry.link
                if "twitter.com" in link or "x.com" in link:
                    source_type = "Twitter-тренд"
                elif "tiktok.com" in link:
                    source_type = "TikTok"
                elif "t.me" in link or "telegram" in link:
                    source_type = "Telegram-канал"
                elif "reddit.com" in link or "forum" in link:
                    source_type = "форум"
                elif "tabloid" in link or "scandal" in link:
                    source_type = "локальный таблоид"
                else:
                    source_type = "топовое СМИ"

                articles.append(
                    {
                        "title": entry.title,
                        "source_url": entry.link,
                        "source_type": f"{source_type} ({source_name})",
                        "news_date": pub_date.date()
                        if pub_date
                        else datetime.utcnow().date(),
                        "pub_date_str": pub_date.strftime("%Y-%m-%d")
                        if pub_date
                        else "unknown",
                        "summary": entry.summary if hasattr(entry, "summary") else "",
                        "body": "",
                    }
                )
        except Exception as e:
            logger.error(f"Error parsing feed {url}: {str(e)}")

    # 3. Sort by date (newest first) then deduplicate
    articles.sort(
        key=lambda x: x.get("news_date", datetime.utcnow().date()), reverse=True
    )
    articles = simple_title_dedup(articles)

    # 4. Limit the initial list
    articles = articles[:limit]

    # 5. Fetch body content (asynchronously) to provide richer LLM context
    # Note: We do this concurrently, but restrict total articles to speed up
    async with httpx.AsyncClient() as client:
        for art in articles[:10]:  # Only fetch bodies for top 10 to speed up
            body = await fetch_article_content(client, art["source_url"])
            if body:
                art["body"] = body
            else:
                art["body"] = art["summary"]

    return articles
