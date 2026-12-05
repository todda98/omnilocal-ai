import html
import re
import urllib.parse
import urllib.request
from typing import Dict, List


_GREETING_RE = re.compile(
    r'^\s*(ciao|salve|buongiorno|buonasera|ehi|hello|hi|hey|come stai|come va|chi sei|cosa puoi fare|grazie|prego|ok|perfetto|bene|d[\'’]accordo)\b'
)


def should_search_web(user_message: str) -> bool:
    """Classificatore di intento: determina se il messaggio richiede una ricerca web."""
    if not user_message or len(user_message.strip()) < 3:
        return False
    text = user_message.lower().strip()

    # 1. ESCLUSIONI CATEGORICHE (Nessuna ricerca web superflua)
    # A. Saluti, convenevoli, chit-chat
    if _GREETING_RE.search(text):
        remaining = re.sub(
            r'^\s*(ciao|salve|buongiorno|buonasera|ehi|hello|hi|hey|come stai|come va|chi sei|cosa puoi fare|grazie|prego|ok|perfetto|bene|d[\'’]accordo)[\s,\.!\?]+',
            '',
            text,
        ).strip()
        if not remaining or len(remaining) < 4:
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

    # C. Presenza di link o domini web
    if re.search(r'(https?:\/\/|[a-z0-9\-]+\.(com|org|io|net|it|ai|dev))', text):
        return True

    # D. Domande informative dirette (quando l'utente ha attivato Web On)
    if '?' in text and len(text) >= 10:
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

    # 2. Cerca l'ultimo messaggio utente significativo (non saluto / troppo corto)
    for msg in reversed(history[-6:]):
        if msg.get("role") == "user":
            prev = clean_search_query(msg.get("content") or "")
            if len(prev) >= 3 and not _GREETING_RE.match(prev.lower()):
                return prev[:100]

    return ""


def build_contextual_search_query(user_message: str, history: List[Dict[str, str]]) -> str:
    """Costruisce la query di ricerca includendo il soggetto della conversazione se il messaggio è un follow-up."""
    base_query = clean_search_query(user_message)
    text_lower = user_message.lower()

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


def search_web(query: str, max_results: int = 5) -> str:
    """Esegue una ricerca web su DuckDuckGo HTML restituendo titoli, URL reali e snippet puliti."""
    if not query or not query.strip():
        return ""
    try:
        encoded = urllib.parse.quote_plus(query.strip())
        url = f"https://html.duckduckgo.com/html/?q={encoded}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            raw_html = resp.read().decode("utf-8", errors="ignore")

        # Estrai blocchi risultato completi (titolo + link + snippet)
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

        items: List[str] = []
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

            if title and link and snippet:
                items.append(f"- **{title}** ({link}): {snippet}")
            elif title and link:
                items.append(f"- **{title}** ({link})")
            elif snippet and len(snippet) > 15:
                items.append(f"- {snippet}")

            if len(items) >= max_results:
                break

        if items:
            return "\n".join(items)
    except Exception as e:
        print(f"[WebSearch] Errore durante la ricerca: {e}")
    return ""
