import re, math, requests
import streamlit as st
from datetime import datetime, timezone, timedelta
from engine import USD, P, D, S, DERIBIT, WEB, COINS, get_poly_1d, get_iv, calc_prob

STEPS = {"BTC": 0.01, "ETH": 0.1, "SOL": 1.0, "XRP": 10.0, "BNB": 0.1, "DOGE": 100.0, "HYPE": 1.0}
OUT_BASE = P + "outcome" + D + "xyz" + S + "markets" + S + "crypto" + S

def bs_1d(sp, k, iv, hrs, is_call):
    T = max(hrs / 8760.0, 0.0002)
    d1 = (math.log(sp / k) + 0.5 * iv * iv * T) / (iv * math.sqrt(T))
    d2 = d1 - iv * math.sqrt(T)
    n1, n2 = 0.5 * (1.0 + math.erf(d1 / 1.41421356)), 0.5 * (1.0 + math.erf(d2 / 1.41421356))
    return round((sp * n1 - k * n2) if is_call else (k * (1.0 - n2) - sp * (1.0 - n1)), 4)

@st.cache_data(ttl=60, show_spinner=False)
def get_boards_1d():
    now = datetime.now(timezone.utc)
    hdrs = {"User-Agent": "Mozilla/5.0"}
    bybit_u = P + "api" + D + "bybit" + D + "com" + S + "v5" + S + "market" + S + "tickers"
    boards = {}
    for sym in ("BTC", "ETH", "SOL"):
        try:
            r = requests.get(bybit_u, params={"category": "option", "baseCoin": sym}, headers=hdrs, timeout=4).json()
            if r.get("retCode") == 0:
                lst = [( (datetime.strptime(it["symbol"].split("-")[1], "%d%b%y").replace(tzinfo=timezone.utc) + timedelta(hours=8) - now).total_seconds()/3600.0, it["symbol"].split("-")[3], float(it["symbol"].split("-")[2]), float(it["ask1Price"]), it["symbol"].split("-")[1], "Bybit") for it in r["result"]["list"] if len(it["symbol"].split("-"))==4 and float(it.get("ask1Price") or 0)>0]
                lst = [x for x in lst if 1.0 <= x[0] <= 168.0]
                if lst:
                    mdl = min(x[0] for x in lst)
                    boards[sym] = [x for x in lst if abs(x[0] - mdl) < 2.0]
        except Exception: pass
    for sym in ("BTC", "ETH"):
        if sym not in boards:
            try:
                r = requests.get(f"{DERIBIT}/get_book_summary_by_currency", params={"currency": sym, "kind": "option"}, headers=hdrs, timeout=6).json()
                lst = []
                for it in r.get("result", []):
                    pts, ap, up = it.get("instrument_name", "").split("-"), float(it.get("ask_price") or 0), float(it.get("underlying_price") or 0)
                    if len(pts) == 4 and ap > 0 and up > 0:
                        dl = (datetime.strptime(pts[1], "%d%b%y").replace(tzinfo=timezone.utc) + timedelta(hours=8) - now).total_seconds() / 3600.0
                        if 1.0 <= dl <= 168.0: lst.append((dl, pts[3], float(pts[2]), round(ap * up, 2), pts[1], "Deribit"))
                if lst:
                    mdl = min(x[0] for x in lst)
                    boards[sym] = [x for x in lst if abs(x[0] - mdl) < 2.0]
            except Exception: pass
    return boards

@st.cache_data(ttl=90, show_spinner=False)
def get_out_tgs():
    out = {}
    now = datetime.now(timezone.utc)
    t06 = now.replace(hour=6, minute=0, second=0, microsecond=0)
    if now < t06: t06 -= timedelta(days=1)
    st_ms = int(t06.timestamp() * 1000)
    hl_u = P + "api" + D + "hyperliquid" + D + "xyz" + S + "info"
    for sym, sl in [("BTC", "binary-btc-1d"), ("ETH", "binary-eth-1d"), ("SOL", "binary-sol-1d"), ("HYPE", "binary-hype-1d")]:
        try:
            r = requests.post(hl_u, json={"type": "candleSnapshot", "req": {"coin": sym, "interval": "1h", "startTime": st_ms, "endTime": st_ms + 3600000}}, timeout=5).json()
            if isinstance(r, list) and r and "o" in r[0]:
                out[sym] = (float(r[0]["o"]), OUT_BASE + sl)
        except Exception: pass
    return out

        except Exception: pass
    return out

def render_cards(items):
    medals = {1: "🥇 #1", 2: "🥈 #2", 3: "🥉 #3"}
    for i, (sc, sym, url, sp, ptb, au, ad, d_txt, pa, o_nm, k, la, oa, ba, wa, sap, lb, ob, bb, wb, sbp, exp_c, src) in enumerate(items, 1):
        is_good = (0.50 <= pa <= 0.74 and wa > 0)
        brd, bg = ("#10b981", "#f0fdf4") if is_good else ("#d1d5db", "#ffffff")
        dist = (sp - ptb) / ptb * 100
        z_b = "✅ Оптимальна зона (50¢–72¢)" if 0.50 <= pa <= 0.72 else ("⚠️ Задорогий вхід (>80¢)" if pa > 0.80 else "ℹ️ Поза зоною 50¢–72¢")
        u_b = f"<span style='background:#dcfce7;color:#166534;padding:3px 8px;border-radius:6px;border:{'2px solid #16a34a' if d_txt=='UP' else '1px solid #bbf7d0'}'><b>UP {au*100:.0f}¢</b></span>"
        d_b = f"<span style='background:#fee2e2;color:#991b1b;padding:3px 8px;border-radius:6px;border:{'2px solid #dc2626' if d_txt=='DOWN' else '1px solid #fecaca'}'><b>DOWN {ad*100:.0f}¢</b></span>"
        st.markdown(
            f"<div style='border:2px solid {brd};background:{bg};border-radius:10px;padding:11px;margin-bottom:9px'>"
            f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:5px'>"
            f"<span style='font-size:15px'><b>{medals.get(i, f'#{i}')} <a href='{url}' target='_blank'>{sym}</a></b> — Спот <b>{USD}{sp:g}</b> vs Target <b>{USD}{ptb:g}</b> (<b>{dist:+.2f}%</b>)</span>"
            f"<span>{u_b} &nbsp; {d_b} &nbsp; <small>{z_b}</small></span></div>"
            f"<div style='font-size:13px;color:#1f2937'>"
            f"<b>🟢 Профіль А (~15%):</b> Купити <b>{la} {o_nm} {USD}{k:g}</b> ({USD}{oa:.2f}, <i>{src} {exp_c}</i>) + <b>{USD}{ba:.2f}</b> ({ba/pa:.1f} акц. <b>{d_txt}</b>) &rarr; Успіх: <b style='color:#059669'>{wa:+.2f}{USD}</b> | Розворот 2.5%: <b>{sap:+.2f}{USD}</b><br>"
            f"<b>🔵 Профіль Б (~30%):</b> Купити <b>{lb} {o_nm} {USD}{k:g}</b> ({USD}{ob:.2f}) + <b>{USD}{bb:.2f}</b> ({bb/pa:.1f} акц. <b>{d_txt}</b>) &rarr; Успіх: <b style='color:#059669'>{wb:+.2f}{USD}</b> | Розворот 2.5%: <b>{sbp:+.2f}{USD}</b>"
            f"</div></div>", unsafe_allow_html=True
        )

def calc_items(rows_in, boards, iv_b, iv_e, budget, hrs_opt, exp_d):
    res = []
    for sym, url, dv, beta, sp, ptb, au, ad in rows_in:
        is_up = sp >= ptb
        pa, d_txt, o_nm, need_t = float(au if is_up else ad), ("UP" if is_up else "DOWN"), ("Put" if is_up else "Call"), ("P" if is_up else "C")
        iv = (iv_b if dv == "BTC" else iv_e) * beta
        cands = [x for x in boards.get(sym, []) if x[1] == need_t and 0.9 * sp <= x[2] <= 1.1 * sp]
        if cands:
            _, _, k, o_ask, exp_c, src = min(cands, key=lambda x: abs(x[2] - ptb))
        else:
            st_k = 250.0 if sym == "BTC" else (10.0 if sym == "ETH" else (1.0 if sym in ("SOL", "BNB") else (0.5 if sym == "HYPE" else (0.02 if sym == "XRP" else 0.005))))
            k, exp_c, src = round(round(ptb / st_k) * st_k, 4), exp_d, "Модель"
            o_ask = max(0.005, bs_1d(sp, k, iv, hrs_opt, not is_up))
        stp = STEPS[sym]
        la = max(stp, round(round((budget * 0.15) / o_ask / stp) * stp, 2))
        oa = round(la * o_ask, 2)
        ba = round(max(budget - oa - min(round(sp * 0.0003 * la, 2), round(oa * 0.125, 2)), 0.0), 2)
        wa = round((ba / pa) - budget, 2)
        lb = max(stp, round(round((budget * 0.30) / o_ask / stp) * stp, 2))
        ob = round(lb * o_ask, 2)
        bb = round(max(budget - ob - min(round(sp * 0.0003 * lb, 2), round(ob * 0.125, 2)), 0.0), 2)
        wb = round((bb / pa) - budget, 2)
        sh_p = round(ptb * (0.975 if is_up else 1.025), 4)
        intr = max(k - sh_p, 0.0) if is_up else max(sh_p - k, 0.0)
        sap, sbp = round((la * intr) - budget, 2), round((lb * intr) - budget, 2)
        sc = (wa / budget * 100) + (sap / budget * 40) + (15.0 if 0.50 <= pa <= 0.72 else (-25.0 if pa > 0.82 else 0.0)) + (5.0 if src != "Модель" else 0.0)
        res.append((sc, sym, url, sp, ptb, au, ad, d_txt, pa, o_nm, k, la, oa, ba, wa, sap, lb, ob, bb, wb, sbp, exp_c, src))
    return sorted(res, key=lambda x: x[0], reverse=True)

def render_1d_hedge_tab(spots, ts):
    now = datetime.now(timezone.utc)
    nk = now + timedelta(hours=2)
    t945 = nk.replace(hour=9, minute=45, second=0, microsecond=0)
    if nk >= t945: t945 += timedelta(days=1)
    rs = int((t945 - nk).total_seconds())
    c1, c2 = st.columns([3.2, 1.0])
    c1.error(f"⏰ **Опціони Bybit/Deribit експіруються о 10:00 Київ** (до 09:45 залишилось **{rs//3600}г {(rs%3600)//60}хв**).")
    budget = c2.number_input("Бюджет угоди ($)", min_value=10.0, value=100.0, step=10.0, key="h1_bud")

    boards, (iv_b, iv_e) = get_boards_1d(), (get_iv("BTC"), get_iv("ETH"))
    t08 = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if now >= t08: t08 += timedelta(days=1)
    hrs_opt, exp_d = (t08 - now).total_seconds() / 3600.0, t08.strftime("%d%b%y").upper()

    st.markdown("### 🟦 1. Polymarket — Денні хеджі 1D (розрахунок о 19:00 Київ, закриття ніг о 09:45 ранку)")
    poly_in = [(sym, f"{WEB}/{slug}-updown-1d-{ts}", dv, beta, spots[sym][0], spots[sym][1], *get_poly_1d(slug, ts)) for _, sym, _, slug, dv, beta, _ in COINS if sym in spots]
    poly_items = calc_items([x for x in poly_in if x[6] and x[7]], boards, iv_b, iv_e, budget, hrs_opt, exp_d)
    if poly_items: render_cards(poly_items)

    st.markdown("---")
    st.markdown("### 🟪 2. Outcome.xyz — Денні хеджі 1D (розрахунок о 08:00 Київ / 06:00 UTC, продаж опціону о 08:05)")
    t06 = now.replace(hour=6, minute=0, second=0, microsecond=0)
    if now >= t06: t06 += timedelta(days=1)
    hrs_out = max((t06 - now).total_seconds() / 3600.0, 0.2)
    tgs = get_out_tgs()
    out_in = [(sym, tgs[sym][1], dv, beta, spots[sym][0], tgs[sym][0], round(min(calc_prob(spots[sym][0], tgs[sym][0], (iv_b if dv=="BTC" else iv_e)*beta, hrs_out)[0]+0.01, 0.98), 2), round(min(calc_prob(spots[sym][0], tgs[sym][0], (iv_b if dv=="BTC" else iv_e)*beta, hrs_out)[1]+0.01, 0.98), 2)) for _, sym, _, _, dv, beta, _ in COINS if sym in spots and sym in tgs]
    out_items = calc_items(out_in, boards, iv_b, iv_e, budget, hrs_opt, exp_d)
    if out_items: render_cards(out_items)
