import re, math, time, json, requests
from datetime import datetime, timezone, timedelta

BANKROLL, KELLY, MIN_EDGE, MIN_DIST = 50.0, 0.25, 0.04, 0.003
S, D, USD = chr(47), chr(46), chr(36)
P = "https:" + S + S
BINANCE = P + "data-api" + D + "binance" + D + "vision" + S + "api" + S + "v3"
BYBIT = P + "api" + D + "bybit" + D + "com" + S + "v5" + S + "market"
DERIBIT = P + "www" + D + "deribit" + D + "com" + S + "api" + S + "v2" + S + "public"
POLY = P + "gamma-api" + D + "polymarket" + D + "com"
WEB = P + "polymarket" + D + "com" + S + "event"

COINS = [
    (1, "BTC", "BTCUSDT", "btc", "BTC", 1.00, "bitcoin"),
    (2, "ETH", "ETHUSDT", "eth", "ETH", 1.00, "ethereum"),
    (3, "SOL", "SOLUSDT", "sol", "ETH", 1.25, "solana"),
    (4, "XRP", "XRPUSDT", "xrp", "ETH", 1.30, "xrp"),
    (5, "BNB", "BNBUSDT", "bnb", "BTC", 1.05, "bnb"),
    (6, "DOGE", "DOGEUSDT", "doge", "ETH", 1.50, "dogecoin"),
    (7, "HYPE", "HYPEUSDT", "hype", "ETH", 1.65, "hyperliquid")
]
NAMES = {"bitcoin": "BTC", "btc": "BTC", "ethereum": "ETH", "eth": "ETH", "solana": "SOL", "sol": "SOL", "xrp": "XRP", "ripple": "XRP", "bnb": "BNB", "dogecoin": "DOGE", "doge": "DOGE", "hyperliquid": "HYPE", "hype": "HYPE"}
META = {c[1]: (c[4], c[5]) for c in COINS}
MON_UA = {"Jan": "січ.", "Feb": "лют.", "Mar": "бер.", "Apr": "квіт.", "May": "трав.", "Jun": "черв.", "Jul": "лип.", "Aug": "серп.", "Sep": "вер.", "Oct": "жовт.", "Nov": "лист.", "Dec": "груд."}

def get_win():
    now = datetime.now(timezone.utc)
    t17 = now.replace(hour=17, minute=0, second=0, microsecond=0)
    st = t17 if now >= t17 else t17 - timedelta(days=1)
    return int(st.timestamp()), int(st.timestamp()*1000), max(((st+timedelta(days=1))-now).total_seconds()/3600.0, 0.01)

def get_spot(pair, ms):
    try:
        r = requests.get(f"{BINANCE}/ticker/price?symbol={pair}", timeout=6).json()
        if "price" in r:
            sp = float(r["price"])
            kl = requests.get(f"{BINANCE}/klines?symbol={pair}&interval=1m&startTime={ms}&limit=1", timeout=6).json()
            return sp, float(kl[0][1]) if isinstance(kl, list) and kl else sp
    except Exception: pass
    try:
        lst = requests.get(f"{BYBIT}/tickers?category=linear&symbol={pair}", timeout=6).json().get("result", {}).get("list", [])
        if lst: return float(lst[0]["lastPrice"]), float(lst[0]["lastPrice"])
    except Exception: pass
    return 15.0, 15.0

def get_iv(cur):
    try:
        ms = int(time.time()*1000)
        c = requests.get(f"{DERIBIT}/get_volatility_index_data?currency={cur}&start_timestamp={ms-3600000}&end_timestamp={ms}&resolution=60", timeout=8).json().get("result", {}).get("data", [])
        if c: return float(c[-1][4])/100.0
    except Exception: pass
    return 0.67 if cur == "BTC" else 0.71

def get_poly_1d(slug, ts):
    try:
        r = requests.get(f"{POLY}/events?slug={slug}-updown-1d-{ts}", timeout=6).json()
        if isinstance(r, list) and r and r[0].get("markets"):
            m = r[0]["markets"][0]
            bid, ask = float(m.get("bestBid") or 0), float(m.get("bestAsk") or 0)
            if 0 < bid < ask < 1 and (ask - bid) <= 0.15: return round(ask, 3), round(1.0 - bid, 3)
            p = json.loads(m.get("outcomePrices", "[]"))
            if len(p) >= 2: return float(p[0]), float(p[1])
    except Exception: pass
    return None, None

def calc_prob(sp, st, iv, hrs, ot=False, below=False):
    T = hrs / 8760.0
    if T <= 0 or iv <= 0: return (1.0, 0.0) if ((sp < st) if below else (sp >= st)) else (0.0, 1.0)
    sig_t, disc = iv * math.sqrt(T), (math.exp(-0.045 * T) if hrs > 1440 else 1.0)
    if ot:
        if (st > sp and sp >= st) or (st < sp and sp <= st): return 1.0, 0.0
        d = (abs(math.log(st / sp)) + 0.58 * iv * math.sqrt(1.0 / 525600.0)) / sig_t
        ph = min(max(2.0 * (0.5 * (1.0 - math.erf(d / math.sqrt(2.0)))), 0.005), 0.995)
        return ph * disc, (1.0 - ph) * disc
    drift = 0.0 if hrs <= 240 else 0.5 * (iv ** 2) * T
    pa = 0.5 * (1.0 + math.erf(((math.log(sp / st) - drift) / sig_t) / math.sqrt(2.0)))
    p = (1.0 - pa) if below else pa
    return p * disc, (1.0 - p) * disc

def calc_kelly(p, ask, alt, bank=BANKROLL):
    if ask <= 0.01 or ask >= 0.99 or p <= ask: return 0, 0.0
    b = (1.0 - ask) / ask
    st = min(bank * ((b*p - (1.0-p))/b) * KELLY * (0.75 if alt else 1.0), bank*0.10)
    sh = int(st // ask)
    return sh, round(sh * ask, 2)
CLOB = P + "clob" + D + "polymarket" + D + "com"

def get_clob_ask(token_id):
    try:
        r = requests.get(f"{CLOB}/book", params={"token_id": token_id}, timeout=5).json()
        asks = r.get("asks", [])
        if asks:
            asks.sort(key=lambda x: float(x["price"]))
            return float(asks[0]["price"]), float(asks[0]["size"])
    except Exception: pass
    return None, 0.0
TG_API = P + "api" + D + "telegram" + D + "org" + S + "bot"

def send_tg_msg(token, chat_id, text):
    if not token or not chat_id: return False
    try:
        r = requests.post(f"{TG_API}{token}/sendMessage", json={"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}, timeout=8)
        return r.status_code == 200
    except Exception: return False

def get_deribit_chains(sym):
    try:
        r = requests.get(f"{DERIBIT}/get_book_summary_by_currency", params={"currency": sym, "kind": "option"}, timeout=6).json()
        exps = {}
        for it in r.get("result", []):
            pts = it.get("instrument_name", "").split("-")
            if len(pts) != 4 or pts[3] != "C": continue
            b, a, u = float(it.get("bid_price") or 0), float(it.get("ask_price") or 0), float(it.get("underlying_price") or 0)
            if b > 0 and a > 0 and u > 0:
                exps.setdefault(pts[1], {})[float(pts[2])] = ((b + a) / 2.0) * u
        return exps
    except Exception: return {}
def get_btc_200w():
    try:
        kl = requests.get(f"{BINANCE}/klines?symbol=BTCUSDT&interval=1w&limit=200", timeout=6).json()
        closes = [float(x[4]) for x in kl if isinstance(x, list) and len(x) > 4]
        if len(closes) >= 50:
            sma = sum(closes) / len(closes)
            ema, k = closes[0], 2.0 / (len(closes) + 1.0)
            for c in closes[1:]: ema = c * k + ema * (1.0 - k)
            return round(sma, 0), round(ema, 0)
    except Exception: pass
    return 0.0, 0.0
