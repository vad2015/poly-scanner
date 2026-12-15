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
def get_live_boards():
    now = datetime.now(timezone.utc)
    hdrs = {"User-Agent": "Mozilla/5.0"}
    bybit_u = P + "api" + D + "bybit" + D + "com" + S + "v5" + S + "market" + S + "tickers"
    boards = {}
    for sym in ("BTC", "ETH", "SOL"):
        try:
            r = requests.get(bybit_u, params={"category": "option", "baseCoin": sym}, headers=hdrs, timeout=4).json()
            if r.get("retCode") == 0:
                lst = []
                for it in r["result"]["list"]:
                    pts, ask = it["symbol"].split("-"), float(it.get("ask1Price") or 0)
                    if len(pts) == 4 and ask > 0:
                        dl = (datetime.strptime(pts[1], "%d%b%y").replace(tzinfo=timezone.utc) + timedelta(hours=8) - now).total_seconds() / 3600.0
                        if 1.0 <= dl <= 168.0: lst.append((dl, pts[3], float(pts[2]), ask, pts[1], "Bybit"))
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
def get_outcome_targets():
    out = {}
    hdrs = {"User-Agent": "Mozilla/5.0"}
    for sym, sl in [("BTC", "binary-btc-1d"), ("ETH", "binary-eth-1d"), ("SOL", "binary-sol-1d"), ("HYPE", "binary-hype-1d")]:
        try:
            txt = requests.get(OUT_BASE + sl, headers=hdrs, timeout=5).text
            m = re.search(r"Target\s*\$?([\d,]+(?:\.\d+)?)", txt)
            if m: out[sym] = (float(m.group(1).replace(",", "")), sl)
        except Exception: pass
    return out

def build_cards(items, link_fn, budget):
    medals = {1: "🥇 #1", 2: "🥈 #2", 3: "🥉 #3"}
    for i, it in enumerate(items, 1):
        is_good = (0.50 <= it["pa"] <= 0.74 and it["wa"] > 0)
        brd, bg = ("#10b981", "#f0fdf4") if is_good else ("#d1d5db", "#ffffff")
        dist = (it["sp"] - it["ptb"]) / it["ptb"] * 100
        z_b = "✅ Оптимальна зона (50¢–72¢)" if 0.50 <= it["pa"] <= 0.72 else ("⚠️ Задорогий вхід (>80¢)" if it["pa"] > 0.80 else "ℹ️ Поза зоною 50¢–72¢")
        b_u = "2px solid #16a34a" if it["dir"] == "UP" else "1px solid #bbf7d0"
        b_d = "2px solid #dc2626" if it["dir"] == "DOWN" else "1px solid #fecaca"
        u_b = f"<span style='background:#dcfce7;color:#166534;padding:3px 8px;border-radius:6px;border:{b_u}'><b>UP {it['au']*100:.0f}¢</b></span>"
        d_b = f"<span style='background:#fee2e2;color:#991b1b;padding:3px 8px;border-radius:6px;border:{b_d}'><b>DOWN {it['ad']*100:.0f}¢</b></span>"
        url = link_fn(it)
        m_lbl = medals.get(i, f"#{i}")
        card_html = (
            f"<div style='border:2px solid {brd};background:{bg};border-radius:10px;padding:11px;margin-bottom:9px'>"
            f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:5px'>"
            f"<span style='font-size:15px'><b>{m_lbl} <a href='{url}' target='_blank'>{it['sym']}</a></b> — Спот <b>{USD}{it['sp']:g}</b> vs Target <b>{USD}{it['ptb']:g}</b> (<b>{dist:+.2f}%</b>)</span>"
            f"<span>{u_b} &nbsp; {d_b} &nbsp; <small>{z_b}</small></span></div>"
            f"<div style='font-size:13px;color:#1f2937'>"
            f"<b>🟢 Профіль А (~15%):</b> Купити <b>{it['la']} {it['onm']} {USD}{it['k']:g}</b> ({USD}{it['oa']:.2f}, <i>{it['src']} {it['exp']}</i>) + <b>{USD}{it['ba']:.2f}</b> ({it['sa']:.1f} акц. <b>{it['dir']}</b>) &rarr; Успіх: <b style='color:#059669'>{it['wa']:+.2f}{USD}</b> | Розворот 2.5%: <b>{it['sap']:+.2f}{USD}</b><br>"
            f"<b>🔵 Профіль Б (~30%):</b> Купити <b>{it['lb']} {it['onm']} {USD}{it['k']:g}</b> ({USD}{it['ob']:.2f}) + <b>{USD}{it['bb']:.2f}</b> ({it['sb']:.1f} акц. <b>{it['dir']}</b>) &rarr; Успіх: <b style='color:#059669'>{it['wb']:+.2f}{USD}</b> | Розворот 2.5%: <b>{it['sbp']:+.2f}{USD}</b>"
            f"</div></div>"
        )
        st.markdown(card_html, unsafe_allow_html=True)

def calc_list(rows_in, boards, iv_b, iv_e, budget, hrs_opt, exp_d):
    res = []
    for sym, slug, dv, beta, sp, ptb, au, ad in rows_in:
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
        fa = min(round(sp * 0.0003 * la, 2), round(oa * 0.125, 2))
        ba = round(max(budget - oa - fa, 0.0), 2)
        wa = round((ba / pa) - budget, 2)
        lb = max(stp, round(round((budget * 0.30) / o_ask / stp) * stp, 2))
        ob = round(lb * o_ask, 2)
        fb = min(round(sp * 0.0003 * lb, 2), round(ob * 0.125, 2))
        bb = round(max(budget - ob - fb, 0.0), 2)
        wb = round((bb / pa) - budget, 2)
        sh_p = round(ptb * (0.975 if is_up else 1.025), 4)
        intr = max(k - sh_p, 0.0) if is_up else max(sh_p - k, 0.0)
        sap, sbp = round((la * intr) - budget, 2), round((lb * intr) - budget, 2)
        sc = (wa / budget * 100) + (sap / budget * 40) + (15.0 if 0.50 <= pa <= 0.72 else (-25.0 if pa > 0.82 else 0.0)) + (5.0 if src != "Модель" else 0.0)
        res.append({"sc": sc, "sym": sym, "slug": slug, "sp": sp, "ptb": ptb, "au": au, "ad": ad, "dir": d_txt, "pa": pa, "onm": o_nm, "k": k, "oa": oa, "ba": ba, "sa": ba/pa, "wa": wa, "sap": sap, "lb": lb, "ob": ob, "bb": bb, "sb": bb/pa, "wb": wb, "sbp": sbp, "exp": exp_c, "src": src})
    return sorted(res, key=lambda x: x["sc"], reverse=True)

def render_1d_hedge_tab(spots, ts):
    now = datetime.now(timezone.utc)
    nk = now + timedelta(hours=2)
    t945 = nk.replace(hour=9, minute=45, second=0, microsecond=0)
    if nk >= t945: t945 += timedelta(days=1)
    rs = int((t945 - nk).total_seconds())
    c1, c2 = st.columns([3.2, 1.0])
    c1.error(f"⏰ **Опціони Bybit/Deribit експіруються о 10:00 Київ** (до 09:45 залишилось **{rs//3600}г {(rs%3600)//60}хв**).")
    budget = c2.number_input("Бюджет угоди ($)", min_value=10.0, value=100.0, step=10.0, key="h1_bud")

    boards = get_live_boards()
    iv_b, iv_e = get_iv("BTC"), get_iv("ETH")
    t08 = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if now >= t08: t08 += timedelta(days=1)
    hrs_opt, exp_d = (t08 - now).total_seconds() / 3600.0, t08.strftime("%d%b%y").upper()

    st.markdown("### 🟦 1. Polymarket — Денні хеджі 1D (розрахунок о 19:00 Київ, закриття ніг о 09:45 ранку)")
    poly_in = []
    for _, sym, _, slug, dv, beta, _ in COINS:
        if sym in spots:
            au, ad = get_poly_1d(slug, ts)
            if au and ad: poly_in.append((sym, slug, dv, beta, spots[sym][0], spots[sym][1], au, ad))
    poly_items = calc_list(poly_in, boards, iv_b, iv_e, budget, hrs_opt, exp_d)
    if poly_items:
        build_cards(poly_items, lambda it: f"{WEB}/{it['slug']}-updown-1d-{ts}", budget)

    st.markdown("---")
    st.markdown("### 🟪 2. Outcome.xyz — Денні хеджі 1D (розрахунок о 08:00 Київ / 06:00 UTC, продаж опціону о 08:05)")
    t06 = now.replace(hour=6, minute=0, second=0, microsecond=0)
    if now >= t06: t06 += timedelta(days=1)
    hrs_out = max((t06 - now).total_seconds() / 3600.0, 0.2)
    tgs = get_outcome_targets()
    out_in = []
    for _, sym, _, _, dv, beta, _ in COINS:
        if sym in spots and sym in tgs:
            sp = spots[sym][0]
            tgt, sl_o = tgs[sym]
            iv = (iv_b if dv == "BTC" else iv_e) * beta
            pu, pd = calc_prob(sp, tgt, iv, hrs_out)
            out_in.append((sym, sl_o, dv, beta, sp, tgt, round(min(pu + 0.01, 0.98), 2), round(min(pd + 0.01, 0.98), 2)))
    out_items = calc_list(out_in, boards, iv_b, iv_e, budget, hrs_opt, exp_d)
    if out_items:
        build_cards(out_items, lambda it: OUT_BASE + it["slug"], budget)
    else:
        st.info("Не вдалося автоматично зчитати Target зі сторінок Outcome.xyz — перевірте з'єднання.")
