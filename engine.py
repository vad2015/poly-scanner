import re, math, time, json, requests
from datetime import datetime, timezone, timedelta

BANKROLL, KELLY, MIN_EDGE, MIN_DIST = 50.0, 0.25, 0.04, 0.003
S, D = chr(47), chr(46)
P = "https:" + S + S
BINANCE = P + "data-api" + D + "binance" + D + "vision" + S + "api" + S + "v3"
DERIBIT = P + "www" + D + "deribit" + D + "com" + S + "api" + S + "v2" + S + "public"
POLY = P + "gamma-api" + D + "polymarket" + D + "com"
WEB = P + "polymarket" + D + "com" + S + "event"

COINS = [
    (1, "BTC", "BTCUSDT", "btc", "BTC", 1.00, "bitcoin"),
    (2, "ETH", "ETHUSDT", "eth", "ETH", 1.00, "ethereum"),
    (3, "SOL", "SOLUSDT", "sol", "ETH", 1.25, "solana"),
    (4, "XRP", "XRPUSDT", "xrp", "ETH", 1.30, "xrp"),
    (5, "BNB", "BNBUSDT", "bnb", "BTC", 1.05, "bnb"),
    (6, "DOGE", "DOGEUSDT", "doge", "ETH", 1.50, "dogecoin")
]
NAMES = {"bitcoin": "BTC", "btc": "BTC", "ethereum": "ETH", "eth": "ETH", "solana": "SOL", "sol": "SOL", "xrp": "XRP", "ripple": "XRP", "bnb": "BNB", "dogecoin": "DOGE", "doge": "DOGE"}
META = {c[1]: (c[4], c[5]) for c in COINS}
MON_UA = {"Jan": "січ.", "Feb": "лют.", "Mar": "бер.", "Apr": "квіт.", "May": "трав.", "Jun": "черв.", "Jul": "лип.", "Aug": "серп.", "Sep": "вер.", "Oct": "жовт.", "Nov": "лист.", "Dec": "груд."}

def get_win():
    now = datetime.now(timezone.utc)
    t17 = now.replace(hour=17, minute=0, second=0, microsecond=0)
    st = t17 if now >= t17 else t17 - timedelta(days=1)
    return int(st.timestamp()), int(st.timestamp()*1000), max(((st+timedelta(days=1))-now).total_seconds()/3600.0, 0.01)

def get_spot(pair, ms):
    sp = float(requests.get(f"{BINANCE}/ticker/price?symbol={pair}", timeout=8).json()["price"])
    kl = requests.get(f"{BINANCE}/klines?symbol={pair}&interval=1m&startTime={ms}&limit=1", timeout=8).json()
    return sp, float(kl[0][1]) if isinstance(kl, list) and kl else sp

def get_iv(cur):
    try:
        ms = int(time.time()*1000)
        d = requests.get(f"{DERIBIT}/get_volatility_index_data?currency={cur}&start_timestamp={ms-3600000}&end_timestamp={ms}&resolution=60", timeout=8).json()
        c = d.get("result", {}).get("data", [])
        if c: return float(c[-1][4])/100.0
    except Exception: pass
    return 0.67 if cur == "BTC" else 0.72

def get_poly_1d(slug, ts):
    try:
        r = requests.get(f"{POLY}/events?slug={slug}-updown-1d-{ts}", timeout=8).json()
        if isinstance(r, list) and r and r[0].get("markets"):
            m = r[0]["markets"][0]
            bid, ask = float(m.get("bestBid") or 0), float(m.get("bestAsk") or 0)
            if 0 < bid < ask < 1 and (ask - bid) <= 0.15:
                return round(ask, 3), round(1.0 - bid, 3)
            p = json.loads(m.get("outcomePrices", "[]"))
            if len(p) >= 2: return float(p[0]), float(p[1])
    except Exception: pass
    return None, None

def calc_prob(sp, st, iv, hrs, ot=False, below=False):
    T = hrs / 8760.0
    if T <= 0 or iv <= 0:
        win = (sp < st) if below else (sp >= st)
        return (1.0, 0.0) if win else (0.0, 1.0)
    sig_t = iv * math.sqrt(T)
    disc = math.exp(-0.045 * T) if hrs > 1440 else 1.0
    if ot:
        if (st > sp and sp >= st) or (st < sp and sp <= st): return 1.0, 0.0
        d = (abs(math.log(st / sp)) + 0.58 * iv * math.sqrt(1.0 / 525600.0)) / sig_t
        ph = min(max(2.0 * (0.5 * (1.0 - math.erf(d / math.sqrt(2.0)))), 0.005), 0.995)
        return ph * disc, (1.0 - ph) * disc
    drift = 0.0 if hrs <= 240 else 0.5 * (iv ** 2) * T
    p_above = 0.5 * (1.0 + math.erf(((math.log(sp / st) - drift) / sig_t) / math.sqrt(2.0)))
    p = (1.0 - p_above) if below else p_above
    return p * disc, (1.0 - p) * disc

def calc_kelly(p, ask, alt, bank=BANKROLL):
    if ask <= 0.01 or ask >= 0.99 or p <= ask: return 0, 0.0
    b = (1.0 - ask) / ask
    st = min(bank * ((b*p - (1.0-p))/b) * KELLY * (0.75 if alt else 1.0), bank*0.10)
    sh = int(st // ask)
    return sh, round(sh * ask, 2)

def scan_lt(spots, iv_b, iv_e, mode, bank=BANKROLL):
    now = datetime.now(timezone.utc)
    rows, top, seen_ev, seen_row = [], [], set(), set()
    d_min, d_max = (0.3, 10.5) if mode == "wk" else ((10.5, 45.0) if mode == "mo" else (45.0, 9999.0))
    evs = []
    for tag_s in ("crypto-prices", "crypto"):
        try:
            res = requests.get(f"{POLY}/events?active=true&closed=false&tag_slug={tag_s}&order=volume24hr&ascending=false&limit=150", timeout=8).json()
            if isinstance(res, list): evs.extend(res)
        except Exception: pass
    for ev_obj in evs:
        eid = ev_obj.get("id")
        if eid in seen_ev: continue
        seen_ev.add(eid)
        title = ev_obj.get("title", "")
        tl = title.lower()
        if not any(w in tl for w in ("above", "below", "hit", "reach", "dip")): continue
        sym = next((v for k, v in NAMES.items() if re.search(rf"\b{k}\b", tl)), None)
        if not sym or sym not in spots: continue
        sp, (dv, beta) = spots[sym][0], META[sym]
        iv = (iv_b if dv == "BTC" else iv_e) * beta
        is_ot = any(w in tl for w in ("hit", "reach", "dip", "before"))
        ev_slug = ev_obj.get("slug", "")
        try: edt = datetime.fromisoformat(ev_obj.get("endDate", "").replace("Z", "+00:00"))
        except Exception: continue
        hrs = max((edt - now).total_seconds() / 3600.0, 1.0)
        days = hrs / 24.0
        if not (d_min <= days <= d_max): continue
        yr = f" {edt.year}" if mode == "yr" else ""
        for m in ev_obj.get("markets", []):
            grp = m.get("groupItemTitle", "")
            if any(ch in grp for ch in ("-", "–", "<", ">")): continue
            raw_q = (grp + " " + m.get("question", "")).strip() or title
            ql = raw_q.lower()
            if "between" in ql: continue
            is_below = any(w in ql for w in ("below", "under", "less than"))
            clean_q = re.sub(r"\b202[4-9]\b", "", raw_q)
            nums = [float(x.replace(",", "")) for x in re.findall(r"\$?([0-9][0-9,]*(?:\.[0-9]+)?)", clean_q)]
            lim = 2.5 if mode == "yr" else 0.65
            strike = next((n for n in nums if (1.0 - min(lim, 0.90)) * sp <= n <= (1.0 + lim) * sp), 0)
            bid, ask = float(m.get("bestBid") or 0), float(m.get("bestAsk") or 0)
            if strike <= 0 or bid <= 0.01 or ask >= 0.99 or (ask - bid) > 0.12: continue
            ay, an = round(ask, 3), round(1.0 - bid, 3)
            if is_ot and ((strike > sp and "dip" in ql) or (strike < sp and "reach" in ql)): continue
            py, pn = calc_prob(sp, strike, iv, hrs, ot=is_ot, below=is_below)
            kind = "торкнеться до" if is_ot else ("нижче на" if is_below else "вище на")
            lbl = f"{sym}: {kind} {edt.day} {MON_UA.get(edt.strftime('%b'), edt.strftime('%b'))}{yr} ({days:.0f}д)"
            for side, p, a in [("YES", py, ay), ("NO", pn, an)]:
                rkey = (sym, round(strike, 2), edt.date(), is_ot, is_below, side)
                if rkey in seen_row: continue
                seen_row.add(rkey)
                ed, ev = p - a, (p/a) - 1.0
                if ed < -0.15: continue
                sh, usd = calc_kelly(p, a, sym not in ("BTC", "ETH"), bank)
                bg = "background:#ecfdf5" if (ed >= MIN_EDGE and sh >= 1) else ""
                oc = f'<b style="color:#059669">BUY ${usd:.2f}</b> ({sh} акц., макс ${p-0.03:.2f})' if bg else "Спостерігати"
                if bg: top.append((ev, f"{lbl} (${strike:,.0f}) — **{side}** по ${a:.2f} (EV {ev*100:+.1f}%)"))
                rows.append((ed, f'<tr style="{bg}"><td><a href="{WEB}/{ev_slug}" target="_blank">{lbl}</a></td><td><b>${strike:,.2f}</b> ({(strike-sp)/sp*100:+.1f}%)</td><td><b>{side}</b></td><td>${a:.3f}</td><td>{p*100:.1f}%</td><td style="color:{"#059669" if bg else "#6b7280"}"><b>Edge {ed*100:+.1f}%</b> / EV {ev*100:+.1f}%</td><td>{oc}</td></tr>'))
    return [x[1] for x in sorted(rows, reverse=True, key=lambda x: x[0])[:35]], top
RULES_MD = """
### Стратегія 1: Квантовий EV-сканер (Deribit DVOL + 1/4 Келлі)
- **Модель:** для 1D-ринків — цифровий опціон без дрейфу; для One-Touch — бар'єрна модель із поправкою Броуді-Глассермана на 1m-свічки Binance; для річних (>60 дн.) — дисконтування під 4.5% річних.
- **Ризик:** 1/4 Келлі (корекція -25% для альткоїнів), макс. 10% банкролу на угоду, вхід при Edge >= +4% та спреді <= 12¢.
- **Правило 1D:** перед входом звіряйте Price to Beat зі сторінкою Polymarket (оракул Chainlink фіксує старт о 19:00 Київ); з 18:30 до 19:00 нові 1D-угоди не відкриваємо.

---

### Стратегія 2: Реверсивні хеджі (Polymarket Buy No + Bybit Call/Put)
- **Формула Індексу:** `Index = p + (Ask_опціону / |T - K|)`. Чистий плюс — при `Index < 0.995` (з урахуванням комісії Bybit 0.03% від споту).
- **Порядок виконання:** завжди **спочатку** купуйте менш ліквідний опціон на Bybit (бажано лімітним ордером по Bid), і лише після виконання — акції No на Polymarket.
- **Достроковий вихід:** на місячних угодах оптимально закриватися за 5–7 днів до експірації, коли опціон розпався по Theta, а No коштує 98¢–99¢.
"""
