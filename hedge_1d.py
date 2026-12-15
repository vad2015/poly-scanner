import math, requests
import streamlit as st
from datetime import datetime, timezone, timedelta
from engine import USD, P, D, S, DERIBIT, WEB, COINS, get_poly_1d, get_iv

STEPS = {"BTC": 0.01, "ETH": 0.1, "SOL": 1.0, "XRP": 10.0, "BNB": 0.1, "DOGE": 100.0, "HYPE": 1.0}

def bs_1d(sp, k, iv, hrs, is_call):
    T = max(hrs / 8760.0, 0.0002)
    d1 = (math.log(sp / k) + 0.5 * iv * iv * T) / (iv * math.sqrt(T))
    d2 = d1 - iv * math.sqrt(T)
    n1, n2 = 0.5 * (1.0 + math.erf(d1 / 1.41421356)), 0.5 * (1.0 + math.erf(d2 / 1.41421356))
    return round((sp * n1 - k * n2) if is_call else (k * (1.0 - n2) - sp * (1.0 - n1)), 4)

@st.cache_data(ttl=60, show_spinner="Скануємо 1D-хеджі по всіх 7 монетах...")
def scan_1d_all(spots, ts, budget):
    now = datetime.now(timezone.utc)
    iv_b, iv_e = get_iv("BTC"), get_iv("ETH")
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
                r = requests.get(f"{DERIBIT}/get_book_summary_by_currency", params={"currency": sym, "kind": "option"}, headers=hdrs, timeout=8).json()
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

    t08 = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if now >= t08: t08 += timedelta(days=1)
    hrs_l, exp_d = (t08 - now).total_seconds() / 3600.0, t08.strftime("%d%b%y").upper()

    res = []
    for cid, sym, pair, slug, dv, beta, _ in COINS:
        if sym not in spots: continue
        sp, ptb = spots[sym]
        au, ad = get_poly_1d(slug, ts)
        if not au or not ad: continue
        is_up = sp >= ptb
        p_ask, d_txt, o_nm, need_t = float(au if is_up else ad), ("UP" if is_up else "DOWN"), ("Put" if is_up else "Call"), ("P" if is_up else "C")
        iv = (iv_b if dv == "BTC" else iv_e) * beta

        cands = [x for x in boards.get(sym, []) if x[1] == need_t and 0.9 * sp <= x[2] <= 1.1 * sp]
        if cands:
            _, _, k, o_ask, exp_c, src = min(cands, key=lambda x: abs(x[2] - ptb))
        else:
            st_k = 250.0 if sym == "BTC" else (10.0 if sym == "ETH" else (1.0 if sym in ("SOL", "BNB") else (0.5 if sym == "HYPE" else (0.02 if sym == "XRP" else 0.005))))
            k, exp_c, src = round(round(ptb / st_k) * st_k, 4), exp_d, "Модель"
            o_ask = max(0.005, bs_1d(sp, k, iv, hrs_l, not is_up))

        stp = STEPS[sym]
        la = max(stp, round(round((budget * 0.15) / o_ask / stp) * stp, 2))
        oa = round(la * o_ask, 2)
        fa = min(round(sp * 0.0003 * la, 2), round(oa * 0.125, 2))
        ba = round(max(budget - oa - fa, 0.0), 2)
        wa = round((ba / p_ask) - budget, 2)

        lb = max(stp, round(round((budget * 0.30) / o_ask / stp) * stp, 2))
        ob = round(lb * o_ask, 2)
        fb = min(round(sp * 0.0003 * lb, 2), round(ob * 0.125, 2))
        bb = round(max(budget - ob - fb, 0.0), 2)
        wb = round((bb / p_ask) - budget, 2)

        sh_p = round(ptb * (0.975 if is_up else 1.025), 4)
        intr = max(k - sh_p, 0.0) if is_up else max(sh_p - k, 0.0)
        sap, sbp = round((la * intr) - budget, 2), round((lb * intr) - budget, 2)
        sc = (wa / budget * 100) + (sap / budget * 40) + (15.0 if 0.50 <= p_ask <= 0.72 else (-25.0 if p_ask > 0.82 else 0.0)) + (5.0 if src != "Модель" else 0.0)
        res.append({"sc": sc, "sym": sym, "slug": slug, "sp": sp, "ptb": ptb, "au": au, "ad": ad, "dir": d_txt, "pa": p_ask, "onm": o_nm, "k": k, "oa_p": o_ask, "exp": exp_c, "src": src, "la": la, "oa": oa, "ba": ba, "sa": ba/p_ask, "wa": wa, "sap": sap, "lb": lb, "ob": ob, "bb": bb, "sb": bb/p_ask, "wb": wb, "sbp": sbp, "shp": sh_p})
    return sorted(res, key=lambda x: x["sc"], reverse=True)

def render_1d_hedge_tab(spots, ts):
    st.markdown("#### ⏱ Топ 1D-хеджів: усі 7 монет від найвигіднішої до менш вигідної")
    nk = datetime.now(timezone.utc) + timedelta(hours=2)
    t945 = nk.replace(hour=9, minute=45, second=0, microsecond=0)
    if nk >= t945: t945 += timedelta(days=1)
    rs = int((t945 - nk).total_seconds())
    c1, c2 = st.columns([3.2, 1.0])
    c1.error(f"⏰ **ОБОВ'ЯЗКОВИЙ ВИХІД ДО 09:45 КИЇВ** (залишилось **{rs//3600}г {(rs%3600)//60}хв**). О 10:00 опціон експірується — закривайте обидві ноги синхронно о 09:45!")
    budget = c2.number_input("Бюджет угоди ($)", min_value=10.0, value=100.0, step=10.0, key="h1_bud")

    items = scan_1d_all(spots, ts, budget)
    if not items:
        st.warning("Не вдалося завантажити ціни 1D-пулів — натисніть «🔄 Оновити».")
        return

    medals = {1: "🥇 #1", 2: "🥈 #2", 3: "🥉 #3"}
    for i, it in enumerate(items, 1):
        is_good = (0.50 <= it["pa"] <= 0.74 and it["wa"] > 0)
        brd = "#10b981" if is_good else "#d1d5db"
        bg = "#f0fdf4" if is_good else "#ffffff"
        dist = (it["sp"] - it["ptb"]) / it["ptb"] * 100
        z_badge = "✅ Оптимальна зона (50¢–72¢)" if 0.50 <= it["pa"] <= 0.72 else ("⚠️ Задорогий вхід (>80¢)" if it["pa"] > 0.80 else "ℹ️ Поза зоною 50¢–72¢")
        u_box = f"<span style='background:#dcfce7;color:#166534;padding:3px 8px;border-radius:6px;border:{'2px solid #16a34a' if it['dir']=='UP' else '1px solid #bbf7d0'}'><b>UP {it['au']*100:.0f}¢</b></span>"
        d_box = f"<span style='background:#fee2e2;color:#991b1b;padding:3px 8px;border-radius:6px;border:{'2px solid #dc2626' if it['dir']=='DOWN' else '1px solid #fecaca'}'><b>DOWN {it['ad']*100:.0f}¢</b></span>"
        card = f"<div style='border:2px solid {brd};background:{bg};border-radius:10px;padding:12px;margin-bottom:10px'><div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:6px'><span style='font-size:16px'><b>{medals.get(i, f'#{i}')} <a href='{WEB}/{it['slug']}-updown-1d-{ts}' target='_blank'>{it['sym']}</a></b> — Спот <b>{USD}{it['sp']:g}</b> vs PtB <b>{USD}{it['ptb']:g}</b> (<b>{dist:+.2f}%</b>)</span><span>{u_box} &nbsp; {d_box} &nbsp; <small>{z_badge}</small></span></div><div style='font-size:13px;color:#1f2937'><b>🟢 Профіль А (~15%):</b> Купити <b>{it['la']} {it['onm']} {USD}{it['k']:g}</b> ({USD}{it['oa']:.2f}, <i>{it['src']} {it['exp']}</i>) + <b>{USD}{it['ba']:.2f}</b> ({it['sa']:.1f} акц. <b>{it['dir']}</b>) &rarr; Успіх: <b style='color:#059669'>{it['wa']:+.2f}{USD}</b> | Розворот -2.5%: <b>{it['sap']:+.2f}{USD}</b><br><b>🔵 Профіль Б (~30%):</b> Купити <b>{it['lb']} {it['onm']} {USD}{it['k']:g}</b> ({USD}{it['ob']:.2f}) + <b>{USD}{it['bb']:.2f}</b> ({it['sb']:.1f} акц. <b>{it['dir']}</b>) &rarr; Успіх: <b style='color:#059669'>{it['wb']:+.2f}{USD}</b> | Розворот -2.5%: <b>{it['sbp']:+.2f}{USD}</b></div></div>"
        st.markdown(card, unsafe_allow_html=True)
