import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Dict, List, Optional


_GREETING_RE = re.compile(
    r'^\s*(ciao|salve|buongiorno|buonasera|ehi|hello|hi|hey|come stai|come va|tutto bene|chi sei|cosa puoi fare|cosa sai fare|grazie|prego|ok|perfetto|bene|d[\'’]accordo)\b'
)

_SMALLTALK_RE = re.compile(
    r'^[\s,\.!\?]*(ciao|salve|buongiorno|buonasera|ehi|hello|hi|hey|come stai|come va|tutto bene|chi sei|cosa puoi fare|cosa sai fare|grazie|prego|ok|perfetto|bene|d[\'’]accordo|e tu|tu come stai|piacere)([\s,\.!\?]+(ciao|salve|buongiorno|buonasera|come stai|come va|tutto bene|chi sei|grazie|e tu|piacere))*[\s,\.!\?]*$'
)

_META_FOLLOWUP_RE = re.compile(
    r'^\s*('
    r'(?:e\s+)?(?:quindi|allora|e\s+poi|ebbene|novit[aà]|vai\s+avanti|continua|approfondisci|rispondi|spiega\s+meglio|dimmi\s+di\s+pi[uù]|fammi\s+sapere|controlla|verifica|cerca(?:\s+(?:online|sul\s+web|su\s+internet))?)'
    r'|(?:ma\s+|s[iì]\s+|no\s+)?(?:che\s+)?(?:tu\s+)?(?:hai|avresti|c[\'’][eè])\s+(?:il\s+)?(?:accesso\s+(?:a|ad)\s+internet|web(?:\s+attivo)?|internet)'
    r'|(?:il\s+web\s+[eè]\s+attivo|usa\s+(?:il\s+)?(?:web|internet)|puoi\s+cercare\s+(?:online|su\s+internet|sul\s+web)|come\s+vedi\s+il\s+web\s+[eè]\s+attivo)'
    r')[\s\?\!\.,]*$',
    re.IGNORECASE,
)


def is_meta_followup_or_web_challenge(user_message: str) -> bool:
    """True per follow-up puri ('quindi?', 'allora?') o obiezioni sull'accesso internet ('si che hai accesso ad internet')."""
    text = (user_message or "").strip()
    if not text:
        return False
    if _META_FOLLOWUP_RE.match(text):
        return True
    lower = text.lower()
    if re.search(
        r'\b(?:si|s[iì])\s+che\s+hai\s+(?:accesso\s+(?:a|ad)\s+)?internet\b|'
        r'\b(?:ma|e)\s+(?:hai|non hai)\s+accesso\s+(?:a|ad)\s+internet\b',
        lower,
    ) and len(lower) <= 80:
        return True
    return False


def should_search_web(user_message: str) -> bool:
    """Classificatore di intento: determina se il messaggio richiede una ricerca web."""
    if not user_message or len(user_message.strip()) < 3:
        return False
    text = user_message.lower().strip()

    # 1. ESCLUSIONI CATEGORICHE (Nessuna ricerca web superflua)
    # A. Saluti, convenevoli, chit-chat (inclusi composti tipo "Ciao come stai?")
    if _SMALLTALK_RE.match(text):
        return False
    if _GREETING_RE.search(text):
        remaining = re.sub(
            r'^\s*(ciao|salve|buongiorno|buonasera|ehi|hello|hi|hey|come stai|come va|tutto bene|chi sei|cosa puoi fare|cosa sai fare|grazie|prego|ok|perfetto|bene|d[\'’]accordo)[\s,\.!\?]+',
            '',
            text,
        ).strip()
        if not remaining or len(remaining) < 4 or _SMALLTALK_RE.match(remaining):
            return False

    # B. Calcoli matematici ed espressioni numeriche
    if re.search(r'^\s*(calcola|quanto fa|risolvi)?\s*(ciao\s+)?[\d\s\+\-\*\/\^\(\)\.\,\=]+$', text):
        return False

    # C. Obiezioni, feedback e correzioni conversazionali pure
    if re.search(
        r'^\s*(non ho chiesto|non c[\'’]entra|che c[\'’]entra|cosa c[\'’]entra|ma che dici|non volevo|non intendevo|hai sbagliato|sbagliato|perch[eé] parli di|perch[eé] dici)\b',
        text,
    ):
        return False

    # D. Compiti di coding standard (salvo richiesta esplicita di librerie esterne o repo github)
    is_coding = bool(
        re.search(
            r'^\s*(scrivi|crea|implementa|correggi|ottimizza|debugga|fammi|dammi)\s+(un\s+)?(codice|script|funzione|programma|componente|classe|snippet|query|algoritmo)\b',
            text,
        )
    )
    if is_coding and not any(w in text for w in ['github', 'libreria', 'package', 'repo', 'documentazione', 'api']):
        return False

    # E. Traduzioni e riscritture di testo fornito
    if re.search(r'^\s*(traduci|traduci in|riassumi|fai un riassunto|parafrasa|correggi la grammatica)\b', text):
        return False

    # F. Continuazioni generiche senza domanda informativa
    if re.search(r'^\s*(continua|vai avanti|approfondisci|spiega meglio|dimmi di pi[uù]|fai un esempio)\s*$', text):
        return False

    # G. Richieste locali su PC, file, rete domestica o codice (a meno che non chiedano esplicitamente il web)
    explicit_web_intent = bool(re.search(r'\b(cerca online|sul web|su internet|cerca su google|cerca su duckduckgo)\b', text))
    if not explicit_web_intent and re.search(
        r'\b(mia rete|mio pc|sul pc|nel pc|nel progetto|questo progetto|cartella|leggimi|leggi il file|modifica il file|scrivi il file|esegui|porta \d+|firewall|tailscale|vram|ram|cpu|processi|sicurezza sulla mia)\b',
        text
    ):
        return False

    # H. Domande meta-conversazionali rivolte all'assistente, memoria o cross-chat ("Se ti do un nome te lo ricordi?", "Come mi chiamo?")
    if not explicit_web_intent and re.search(
        r'\b(te lo ricordi|ti ricordi|ricordarti|ricorda che|memorizza|hai (una )?memoria|la tua memoria|come ti chiami|come mi chiamo|chi sono|cosa sai di me|cosa ti ho detto|di cosa parlavamo|nell[\'’]altro progetto|altri progetti|altre chat|che modello sei|se ti do|se ti dico|mi chiamo|secondo te|tu puoi|puoi ricord|sai ricord|riesci a ricord)\b',
        text,
    ):
        return False

    # 2. INCLUSIONI SPECIFICHE (Richieste che beneficiano di dati web)
    # A. Richiesta esplicita di ricerca, piattaforme, media o internet
    if re.search(
        r'\b(cerca|trova|cercami|trovami|guarda online|cerca su internet|cerca sul web|sul web|online|linkami|google|youtube|spotify|soundcloud|bandcamp|wikipedia|su github|repo|repository|video|canzon[ei]|brani|album|film|serie|libro|sito|link|dove (posso|si pu[oò])? (comprare|trovare|acquistare|vedere|ascoltare))\b',
        text,
    ):
        return True

    # B. Attualità, eventi recenti, date, prezzi o esistenza/verifiche reali
    if re.search(
        r'\b(ultim[eo]|notizi[ae]|news|ultimi aggiornamenti|oggi|ieri|meteo|prezzo|quotazione|quanto costa|btc|bitcoin|eth|ethereum|crypto|cripto|uscita|rilasciat[oa]|esiste|esistono|ci sono|hanno fatto|chi sono|cosa sono|che cos[\'’][eè]|chi [eè]|parlami di|conosci|sai qualcosa|2024|2025|2026)\b',
        text,
    ):
        return True

    # B2. Fatti recenti/attualita' con formulazioni colloquiali ("cosa sta succedendo a X?",
    # "perche' tutti gli/le danno del ...?", scandali/polemiche su una persona/evento):
    # senza ricerca sarebbero oltre il taglio di conoscenza del modello.
    # Guardia: possessivi/locali ("nel mio progetto", "sul mio PC") restano fuori.
    if not re.search(r'\b(mio|mia|miei|mie|nostr[oaie]|questo progetto|nel progetto|sul pc|nel pc)\b', text) and re.search(
        r'\b(cosa sta succedendo|che sta succedendo|sta succedendo|cosa succede|che succede|'
        r'perch[eé][ ]+tutti|tutti (gli|le) (danno|dicono)|tutti parlano di|se ne parla|'
        r'scandalo|polemica|che fine ha fatto|cosa e[\'’] successo|e[\'’] successo (a|con)|dicono di lui|dicono di lei)\b',
        text,
    ):
        return True

    # B3. Meteo in qualsiasi formulazione ("che tempo fa/farà/sarà", "piove",
    # "nevica"...): le previsioni si cercano, non si rispondono a memoria.
    if re.search(
        r"\b(meteo|prevision[ei]|tempo|pioggia|piove|pioviggine|neve|nevica|grandine|tempesta)\b",
        text,
    ):
        return True

    # C. Presenza di link o domini web
    if re.search(r'(https?:\/\/|[a-z0-9\-]+\.(com|org|io|net|it|ai|dev))', text):
        return True

    # D. Domande fattuali esterne con '?' (esclude domande rivolte direttamente all'assistente: "puoi...", "ti...", "tuo...")
    if '?' in text and len(text) >= 12:
        directed_at_ai = bool(re.search(r'\b(ti|tu|tuo|tua|tuoi|tue|te lo|ricordi|puoi|sai|riesci|sei|hai|vuoi)\b', text))
        factual_wh = bool(re.search(r'\b(cos[\'’]?[eè]|chi [eè]|quando|dove|quanti|quanto|qual [eè]|chi ha|perch[eé] nel)\b', text))
        if factual_wh and not directed_at_ai:
            return True

    return False


def clean_search_query(user_message: str) -> str:
    """Pulisce la query dai convenevoli e normalizza errori di battitura noti."""
    cleaned = user_message.strip()
    for _ in range(3):
        updated = re.sub(
            r'^(no[,\s]+|no\b|scusa|scusami|ciao|ehi|per favore|intendevo|volevo dire|volevo cercare|dico di|dico|voglio|vorrei|dammi|cerca|trova|trovami|dimmi di|dimmi|parlami di|sai qualcosa di|sai qualcosa su|le news su|news su|le notizie su|notizie su|hai visto|cosa ne pensi di|ultime news su|l[\'’]ultima news su|conosci)\s+',
            '',
            cleaned,
            flags=re.IGNORECASE,
        ).strip()
        if updated == cleaned:
            break
        cleaned = updated
    cleaned = re.sub(r'[\?\.!]+$', '', cleaned).strip()
    cleaned = re.sub(r'\b(s0amr|s0arm|soamr|amr\s*s)[\-_]?100\b', 'SO-ARM100', cleaned, flags=re.IGNORECASE)
    # Nomi noti citati con numero sbagliato dall'utente -> forma canonica cercabile
    # (stesso principio della normalizzazione SO-ARM100 qui sopra).
    cleaned = re.sub(
        r'\bteorema\s+dei\s+(?:3|tre)\s+carabinieri\b',
        'teorema del confronto dei due carabinieri limiti',
        cleaned, flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r'\bteorema\s+dei\s+carabinieri\b',
        'teorema del confronto dei due carabinieri limiti',
        cleaned, flags=re.IGNORECASE,
    )
    return cleaned or user_message


def _extract_topic_from_history(history: List[Dict[str, str]]) -> str:
    """Estrae entità/soggetto principale dai turni recenti per risolvere follow-up con pronomi (es. 'loro', 'ci sono video')."""
    if not history:
        return ""

    # 1. Cerca prima nomi propri tra virgolette nei messaggi recenti (es. "Coscritti di Premana")
    for msg in reversed(history[-4:]):
        content = msg.get("content") or ""
        quoted = re.findall(r'"([^"\n]{3,60})"', content)
        for q in quoted:
            if not q.lower().startswith(("http", "web")):
                return q.strip()

    # 2. Cerca l'ultimo messaggio utente significativo (non saluto / troppo corto / meta follow-up)
    for msg in reversed(history[-8:]):
        if msg.get("role") == "user":
            raw_prev = (msg.get("content") or "").strip()
            if is_meta_followup_or_web_challenge(raw_prev):
                continue
            prev = clean_search_query(raw_prev)
            if len(prev) >= 3 and not _GREETING_RE.match(prev.lower()) and not is_meta_followup_or_web_challenge(prev):
                return prev[:100]

    return ""


def build_contextual_search_query(user_message: str, history: List[Dict[str, str]]) -> str:
    """Costruisce la query di ricerca includendo il soggetto della conversazione se il messaggio è un follow-up."""
    base_query = clean_search_query(user_message)
    text_lower = user_message.lower()

    if is_meta_followup_or_web_challenge(user_message) and history:
        topic = _extract_topic_from_history(history)
        if topic:
            return topic[:140]

    has_self_contained_subject = bool(
        re.search(r'\b(mia|mio|miei|mie|nostr[oaie]|questo progetto|questo file|mia rete|mio pc)\b', text_lower)
    )
    needs_context = (not has_self_contained_subject) and (
        bool(
            re.search(
                r'\b(loro|suo|sua|suoi|sue|lui|lei|quel|quella|quelli|ci sono|esiste|esistono|hanno|fanno|video|canzoni|album|prezzo|link)\b',
                text_lower,
            )
        )
        or len(base_query.split()) <= 2
    )

    if needs_context and history:
        topic = _extract_topic_from_history(history)
        if topic and topic.lower() not in base_query.lower():
            # Estrai solo parole chiave utili dal messaggio corrente (evita frasi discorsive tipo "teoricamente..")
            extra_terms = re.findall(r'\b[a-zA-ZÀ-ÿ0-9]{3,}\b', base_query)
            stopwords = {
                "sono", "teoricamente", "loro", "questo", "questa", "quello", "quella",
                "come", "cosa", "dove", "quando", "perche", "perché", "quale", "quali",
                "hanno", "puoi", "dici", "forse", "allora", "invece", "anche", "solo",
            }
            filtered = [w for w in extra_terms if w.lower() not in stopwords][:5]
            combined = f"{topic} {' '.join(filtered)}".strip()
            return combined[:140]

    return base_query[:140]


def _decode_ddg_url(raw_href: str) -> str:
    """Estrae l'URL reale dal redirect /l/?uddg=... di DuckDuckGo."""
    href = html.unescape(raw_href or "").strip()
    if "uddg=" in href:
        try:
            parsed = urllib.parse.urlparse(href)
            qs = urllib.parse.parse_qs(parsed.query)
            if "uddg" in qs and qs["uddg"]:
                return qs["uddg"][0]
        except Exception:
            pass
    if href.startswith("//"):
        return "https:" + href
    return href


_CRYPTO_MAP = {
    "btc": ("bitcoin", "Bitcoin (BTC)"),
    "bitcoin": ("bitcoin", "Bitcoin (BTC)"),
    "eth": ("ethereum", "Ethereum (ETH)"),
    "ethereum": ("ethereum", "Ethereum (ETH)"),
    "sol": ("solana", "Solana (SOL)"),
    "solana": ("solana", "Solana (SOL)"),
    "xrp": ("ripple", "XRP"),
    "ada": ("cardano", "Cardano (ADA)"),
    "doge": ("dogecoin", "Dogecoin (DOGE)"),
    "bnb": ("binancecoin", "BNB"),
}


def _fetch_live_crypto_spot(query: str) -> str:
    """Recupera quotazione spot reale USD/EUR da CoinGecko se la query cita una crypto."""
    tokens = set(re.findall(r"\b[a-z0-9]+\b", (query or "").lower()))
    matched: Dict[str, str] = {}
    for tok in tokens:
        if tok in _CRYPTO_MAP:
            cid, label = _CRYPTO_MAP[tok]
            matched[cid] = label
    if not matched:
        return ""
    try:
        ids_param = ",".join(sorted(matched.keys()))
        url = (
            f"https://api.coingecko.com/api/v3/simple/price?"
            f"ids={ids_param}&vs_currencies=usd,eur&include_24hr_change=true"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "OmniLocal-AI/1.0"})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        lines = [f"### PREZZO SPOT LIVE (CoinGecko - {now_str})"]
        for cid, label in matched.items():
            info = data.get(cid)
            if not isinstance(info, dict):
                continue
            usd = info.get("usd")
            eur = info.get("eur")
            chg = info.get("usd_24h_change")
            chg_str = f" | 24h: {chg:+.2f}%" if isinstance(chg, (int, float)) else ""
            if usd is not None or eur is not None:
                usd_s = f"${usd:,.2f}" if isinstance(usd, (int, float)) else "-"
                eur_s = f"€{eur:,.2f}" if isinstance(eur, (int, float)) else "-"
                lines.append(f"- **{label}**: {usd_s} USD / {eur_s} EUR{chg_str}")
        return "\n".join(lines) if len(lines) > 1 else ""
    except Exception:
        return ""


def _fetch_google_news_rss(query: str, max_items: int = 5) -> str:
    """Recupera notizie aggiornate con data di pubblicazione reale tramite Google News RSS."""
    if not query or not query.strip():
        return ""
    try:
        encoded = urllib.parse.quote_plus(query.strip())
        url = f"https://news.google.com/rss/search?q={encoded}&hl=it&gl=IT&ceid=IT:it"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; OmniLocal-AI/1.0)"},
        )
        with urllib.request.urlopen(req, timeout=4.5) as resp:
            xml_bytes = resp.read(200_000)
        root = ET.fromstring(xml_bytes)
        items = root.findall(".//item")[:max_items]
        lines: List[str] = []
        for item in items:
            title = (item.findtext("title") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            link = (item.findtext("link") or "").strip()
            src_el = item.find("source")
            source = (src_el.text or "").strip() if src_el is not None else ""
            if title:
                meta = " | ".join(p for p in (source, pub_date) if p)
                lines.append(f"- **{title}** ({meta})\n  URL: {link}")
        if not lines:
            return ""
        return "### ULTIME NOTIZIE (Google News RSS)\n" + "\n".join(lines)
    except Exception:
        return ""


def _fetch_ddg_structured(query: str, max_results: int = 5) -> List[Dict[str, str]]:
    """Interroga DuckDuckGo HTML restituendo risultati strutturati."""
    results: List[Dict[str, str]] = []
    if not query or not query.strip():
        return results
    try:
        encoded = urllib.parse.quote_plus(query.strip())
        url = f"https://html.duckduckgo.com/html/?q={encoded}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=5.5) as resp:
            raw_html = resp.read().decode("utf-8", errors="ignore")

        titles_links = re.findall(
            r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
            raw_html,
            re.DOTALL,
        )
        snippets = re.findall(
            r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>',
            raw_html,
            re.DOTALL,
        )

        count = max(len(titles_links), len(snippets))
        for idx in range(count):
            title = ""
            link = ""
            snippet = ""
            if idx < len(titles_links):
                link = _decode_ddg_url(titles_links[idx][0])
                title = html.unescape(re.sub(r'<[^>]+>', '', titles_links[idx][1]))
                title = re.sub(r'\s+', ' ', title).strip()
            if idx < len(snippets):
                snippet = html.unescape(re.sub(r'<[^>]+>', '', snippets[idx]))
                snippet = re.sub(r'\s+', ' ', snippet).strip()
            if title or snippet:
                results.append({"title": title, "url": link, "snippet": snippet})
            if len(results) >= max_results:
                break
    except Exception as e:
        print(f"[WebSearch] Errore DuckDuckGo: {e}")
    return results


def _fetch_page_excerpt(url: str, max_chars: int = 1300) -> str:
    """Scarica un estratto leggibile dalla prima fonte web valida (senza js/captcha)."""
    if not url or not (url.startswith("http://") or url.startswith("https://")):
        return ""
    lower = url.lower()
    if any(b in lower for b in ("youtube.com", "youtu.be", "x.com", "twitter.com", "instagram.com", "tiktok.com", ".pdf")):
        return ""
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36",
                "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype and "text" not in ctype:
                return ""
            raw = resp.read(90_000).decode("utf-8", errors="ignore")
        body = re.sub(r"<(script|style|noscript|nav|header|footer)[^>]*>.*?</\1>", " ", raw, flags=re.DOTALL | re.IGNORECASE)
        body = re.sub(r"<[^>]+>", " ", body)
        body = html.unescape(re.sub(r"\s+", " ", body)).strip()
        if len(body) < 160 or any(w in body[:400].lower() for w in ("enable javascript", "just a moment", "cloudflare", "captcha")):
            return ""
        return body[:max_chars] + ("..." if len(body) > max_chars else "")
    except Exception:
        return ""


def search_web(query: str, max_results: int = 5, deep: bool = True) -> str:
    """Ricerca ibrida parallela: Spot Crypto Live + Google News RSS (con pubDate) + DuckDuckGo + lettura prima pagina."""
    if not query or not query.strip():
        return ""
    q = query.strip()
    is_news_or_market = bool(re.search(
        r"\b(news|notizie|ultim[eo]|oggi|prezzo|quotazione|btc|bitcoin|eth|ethereum|crypto|cripto|borsa|azioni|mercato|2026)\b",
        q.lower(),
    ))

    with ThreadPoolExecutor(max_workers=3) as pool:
        fut_ddg = pool.submit(_fetch_ddg_structured, q, max_results)
        fut_news = pool.submit(_fetch_google_news_rss, q, min(5, max_results)) if is_news_or_market else None
        fut_crypto = pool.submit(_fetch_live_crypto_spot, q)

        ddg_rows = fut_ddg.result()
        news_block = fut_news.result() if fut_news else ""
        crypto_block = fut_crypto.result()

    sections: List[str] = []
    if crypto_block:
        sections.append(crypto_block)
    if news_block:
        sections.append(news_block)

    if ddg_rows:
        ddg_lines = ["### RISULTATI WEB (DuckDuckGo)"]
        for r in ddg_rows:
            t, u, s = r["title"], r["url"], r["snippet"]
            if t and u and s:
                ddg_lines.append(f"- **{t}** ({u}): {s}")
            elif t and u:
                ddg_lines.append(f"- **{t}** ({u})")
            elif s:
                ddg_lines.append(f"- {s}")
        sections.append("\n".join(ddg_lines))

        if deep:
            for r in ddg_rows[:2]:
                excerpt = _fetch_page_excerpt(r["url"])
                if excerpt:
                    sections.append(f"### ESTRATTO ARTICOLO ({r['url']})\n{excerpt}")
                    break

    return "\n\n".join(sections)
