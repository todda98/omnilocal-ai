"""
OmniLocal AI - Dati meteo reali via Open-Meteo (gratis, senza API key).

La ricerca web generica (Google News + web) non restituisce le previsioni del
giorno, per questo l'assistente a volte rispondeva di "non avere accesso alle
previsioni". Questo modulo take una domanda tipo "che tempo fa a Preganziolo?"
e restituisce un blocco di testo con meteo attuale + 3 giorni, pronto per il
prompt. Se tutto fallisce (no rete, citta' non trovata) ritorna stringa vuota
e la chat continua come prima.
"""
import json
import re
import urllib.parse
import urllib.request

_UA = {"User-Agent": "OmniLocal-AI/1.0 (meteo sidecar)"}
_TIMEOUT = 8

# Parole da rimuovere per isolare il nome della citta' dalla domanda.
_STOPWORDS = re.compile(
    r"\b(che|com'?e|com'?[eè]|il|la|fa|far[àa]|sar[àa]|prevend[ea]|oggi|domani|dopo|fra|tra|prossim[oi]|"
    r"meteo|tempo|prevision[ei]|previsioni|dimmi|dammi|ho|chiesto|chiesti|vuoi|sapere|"
    r"qual[eè]|come|d[']?accordo|[eè]|a|di|per|su|in|d|del|della|dei|delle)\b",
    re.IGNORECASE,
)

# Codici WMO -> descrizione in italiano.
_WMO_CODES = {
    0: "sereno",
    1: "poco nuvoloso",
    2: "parzialmente nuvoloso",
    3: "coperto",
    45: "nebbia",
    48: "nebbia con brina",
    51: "pioggia leggera (poggiolino)",
    53: "pioggia leggera",
    55: "pioggia intensa debole",
    56: "pioggia gelata leggera",
    57: "pioggia gelata",
    61: "pioggia debole",
    63: "pioggia moderata",
    65: "pioggia forte",
    66: "pioggia gelata",
    67: "pioggia gelata forte",
    71: "neve debole",
    73: "neve moderata",
    75: "neve forte",
    77: "granelli di neve",
    80: "rovesci deboli",
    81: "rovesci moderati",
    82: "rovesci violenti",
    85: "roveschi di neve deboli",
    86: "roveschi di neve forti",
    95: "temporale",
    96: "temporale con grandine debole",
    99: "temporale con grandine forte",
}


def _http_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def extract_city(query: str) -> str:
    """Isola il nome della citta' da una domanda meteo ('meteo a Preganziolo' -> 'Preganziolo')."""
    cleaned = _STOPWORDS.sub(" ", query or "")
    cleaned = re.sub(r"[^\w\s'\-]", " ", cleaned)
    return " ".join(cleaned.split()).strip()


def _geocode(city: str):
    """Ritorna (nome, paese, lat, lon) preferendo i risultati italiani."""
    q = urllib.parse.quote(city)
    data = _http_json(
        f"https://geocoding-api.open-meteo.com/v1/search?name={q}&count=5&language=it&format=json"
    )
    results = data.get("results") or []
    if not results:
        return None
    for r in results:
        if (r.get("country_code") or "").upper() == "IT":
            return (r.get("name") or city, r.get("country") or "IT", r["latitude"], r["longitude"])
    r = results[0]
    return (r.get("name") or city, r.get("country") or "", r["latitude"], r["longitude"])


def _forecast_text(name: str, country: str, lat: float, lon: float) -> str:
    data = _http_json(
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m"
        "&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code,precipitation_probability_max"
        "&forecast_days=4&timezone=Europe/Rome"
    )
    cur = data.get("current") or {}
    daily = data.get("daily") or {}
    lines = [f"LUOGO: {name}{', ' + country if country else ''}"]
    if cur:
        desc = _WMO_CODES.get(int(cur.get("weather_code", -1)), "condizioni variabili")
        lines.append(
            f"ADESSO: {desc}, {cur.get('temperature_2m')}°C (percepiti {cur.get('apparent_temperature')}°C), "
            f"umidità {cur.get('relative_humidity_2m')}%, vento {cur.get('wind_speed_10m')} km/h, "
            f"precipitazioni {cur.get('precipitation')} mm"
        )
    days = daily.get("time") or []
    if days:
        lines.append("PREVISIONI:")
        for i, day in enumerate(days):
            ddesc = _WMO_CODES.get(int((daily.get("weather_code") or ["-1"])[i]), "condizioni variabili")
            pmax = (daily.get("precipitation_probability_max") or [None])[i]
            ptxt = f", probabilità pioggia {pmax}%" if pmax is not None else ""
            lines.append(
                f"- {day}: {ddesc}, max {daily['temperature_2m_max'][i]}°C / min {daily['temperature_2m_min'][i]}°C, "
                f"pioviggine totale {daily['precipitation_sum'][i]} mm{ptxt}"
            )
    return "\n".join(lines)


def get_weather_context(query: str) -> str:
    """Blocco meteo per il prompt; '' se non disponibile."""
    city = extract_city(query)
    candidates = []
    if city and len(city) >= 2:
        candidates.append(city)
        words = city.split()
        if len(words) > 1:
            # Fallback: le stopwords a volte lasciano verbi/pronomi appiccicati
            # ("farà Preganziol"): proviamo le ultime due poi l'ultima parola.
            candidates.append(" ".join(words[-2:]))
            candidates.append(words[-1])
    if not candidates:
        raw = (query or "").strip()
        if raw:
            candidates.append(raw)
    for cand in candidates:
        try:
            placed = _geocode(cand)
        except Exception:
            placed = None
        if not placed:
            continue
        name, country, lat, lon = placed
        try:
            return _forecast_text(name, country, lat, lon)
        except Exception:
            continue
    return ""


if __name__ == "__main__":
    import sys

    q = sys.argv[1] if len(sys.argv) > 1 else "che tempo fa a Preganziolo?"
    print(get_weather_context(q) or "(nessun dato)")