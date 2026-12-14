import re, math, json, requests
from datetime import datetime, timezone, timedelta
from engine import *

def extract_num(text):
    clean = re.sub(r"\b202[4-9]\b", "", text)
    return [float(x.replace(",", "")) for x in re.findall(r"([0-9][0-9,]*(?:\.[0-9]+)?)", clean)]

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
            lim = 2.5 if mode == "yr" else 0.65
            strike = next((n for n in extract_num(raw_q) if (1.0 - min(lim, 0.90)) * sp <= n <= (1.0 + lim) * sp), 0)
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
                oc = f'<b style="color:#059669">BUY {USD}{usd:.2f}</b> ({sh} акц., макс {USD}{p-0.03:.2f})' if bg else "Спостерігати"
                if bg: top.append((ev, f"{lbl} ({USD}{strike:,.2f}) — **{side}** по {USD}{a:.2f} (EV {ev*100:+.1f}%)"))
                rows.append((ed, f'<tr style="{bg}"><td><a href="{WEB}/{ev_slug}" target="_blank">{lbl}</a></td><td><b>{USD}{strike:,.2f}</b> ({(strike-sp)/sp*100:+.1f}%)</td><td><b>{side}</b></td><td>{USD}{a:.3f}</td><td>{p*100:.1f}%</td><td style="color:{"#059669" if bg else "#6b7280"}"><b>Edge {ed*100:+.1f}%</b> / EV {ev*100:+.1f}%</td><td>{oc}</td></tr>'))
    def scan_arb_pairs(spots, iv_b=0.67, iv_e=0.71):
    pairs, now = [], datetime.now(timezone.utc)
    targets, seen = [], set()
    try:
        evs = requests.get(f"{POLY}/events?active=true&closed=false&tag_slug=crypto-prices&order=volume24hr&ascending=false&limit=120", timeout=8).json()
    except Exception:
        evs = []
    if isinstance(evs, list):
        for ev in evs:
            tl = ev.get("title", "").lower()
            if not any(w in tl for w in ("above", "below", "hit", "reach", "dip")): continue
            sym = next((v for k, v in NAMES.items() if re.search(rf"\b{k}\b", tl)), None)
            if not sym or sym not in spots: continue
            sp, (dv, beta) = spots[sym][0], META[sym]
            iv = (iv_b if dv == "BTC" else iv_e) * beta
            is_ot = any(w in tl for w in ("hit", "reach", "dip", "before"))
            try: edt = datetime.fromisoformat(ev.get("endDate", "").replace("Z", "+00:00"))
            except Exception: continue
            days = (edt - now).total_seconds() / 86400.0
            if not (2.0 <= days <= 45.0): continue
            for m in ev.get("markets", []):
                grp = m.get("groupItemTitle", "")
                if any(ch in grp for ch in ("-", "–", "<", ">")): continue
                q = (grp + " " + m.get("question", "")).strip()
                ql = q.lower()
                if "between" in ql: continue
                st_val = next((n for n in extract_num(q) if 0.35 * sp <= n <= 1.75 * sp), 0)
                bid, ask = float(m.get("bestBid") or 0), float(m.get("bestAsk") or 0)
                if st_val > 0 and bid > 0.01 and ask < 0.99 and (ask - bid) <= 0.12:
                    is_up = (st_val > sp) and ("dip" not in ql) and ("below" not in ql)
                    t_key = (sym, round(st_val, 2), edt.date(), is_up)
                    if t_key not in seen:
                        seen.add(t_key)
                        targets.append((sym, sp, iv, days, st_val, round(1.0 - bid, 3), round(ask, 3), is_up, is_ot, f"{edt.day} {MON_UA.get(edt.strftime('%b'), '')}"))

    for cid, sym, pair, slug, dv, beta, full_nm in COINS:
        c_tgs = [t for t in targets if t[0] == sym]
        if not c_tgs: continue
        opts = []
        if sym in ("BTC", "ETH", "SOL", "XRP"):
            try:
                for b in requests.get(f"{DERIBIT}/get_book_summary_by_currency?currency={sym}&kind=option", timeout=6).json().get("result", []):
                    pts, ap, up = b.get("instrument_name", "").split("-"), float(b.get("ask_price") or 0), float(b.get("underlying_price") or 0)
                    if len(pts) == 4 and ap > 0 and up > 0:
                        dl = (datetime.strptime(pts[1], "%d%b%y").replace(tzinfo=timezone.utc) - now).total_seconds() / 86400.0
                        if 2.0 <= dl <= 45.0: opts.append((pts[3], float(pts[2]), ap * up, pts[1], "Deribit"))
            except Exception: pass
        if not opts:
            _, sp, iv, days, _, _, _, _, _, _ = c_tgs[0]
            step = 1000 if sp > 10000 else (50 if sp > 500 else (5 if sp > 20 else (0.5 if sp > 2 else 0.05)))
            for mult in range(-6, 7):
                ks = round(round(sp / step) * step + mult * step, 4)
                if ks > 0:
                    opts.append(("C", ks, bs_opt(sp, ks, iv, days, True) * 1.05, f"{days:.0f}д", "Модель"))
                    opts.append(("P", ks, bs_opt(sp, ks, iv, days, False) * 1.05, f"{days:.0f}д", "Модель"))
        for _, sp, iv, days, tv, p_no, p_yes, is_up, is_ot, dt_s in c_tgs:
            need_no = "C" if is_up else "P"
            for ot_c, kv, ask_u, ex_s, src in opts:
                if ot_c == need_no and ((is_up and kv < tv) or (not is_up and kv > tv)):
                    idx = p_no + (ask_u / abs(tv - kv))
                    if idx <= 1.12:
                        arr, onm = ("↑" if is_up else "↓"), ("Call" if is_up else "Put")
                        pairs.append((idx, sym, arr, tv, f"No {p_no*100:.0f}¢ ({dt_s})", f"{onm} {USD}{kv:,.2f} ({ex_s})", ask_u, src, f"{sym} {arr} {USD}{tv:,.2f}: No {p_no*100:.0f}¢ + {onm} {USD}{kv:,.2f} ({USD}{ask_u:,.2f} {src}) -> {idx:.3f}"))
                if (not is_ot) and is_up and ot_c == "P" and kv > tv:
                    idx = p_yes + (ask_u / abs(kv - tv))
                    if idx <= 1.12:
                        pairs.append((idx, sym, "↑", tv, f"Yes {p_yes*100:.0f}¢ ({dt_s})", f"Put {USD}{kv:,.2f} ({ex_s})", ask_u, src, f"{sym} ↑ {USD}{tv:,.2f}: Yes {p_yes*100:.0f}¢ + Put {USD}{kv:,.2f} ({USD}{ask_u:,.2f} {src}) -> {idx:.3f}"))
    return sorted(pairs, key=lambda x: x[0])

                    opts.append(("P", ks, bs_opt(sp, ks, iv, days, False) * 1.05, f"{days:.0f}д", "Модель"))
        for _, sp, iv, days, tv, p_no, p_yes, is_up, is_ot in c_tgs:
            need_no = "C" if is_up else "P"
            for ot_c, kv, ask_u, ex_s, src in opts:
                if ot_c == need_no and ((is_up and kv < tv) or (not is_up and kv > tv)):
                    idx = p_no + (ask_u / abs(tv - kv))
                    if idx <= 1.05:
                        arr, onm = ("↑" if is_up else "↓"), ("Call" if is_up else "Put")
                        pairs.append((idx, sym, arr, tv, f"No {p_no*100:.0f}¢", f"{onm} {USD}{kv:,.2f} ({ex_s})", ask_u, src, f"{sym} {arr} {USD}{tv:,.2f}: No {p_no*100:.0f}¢ + {onm} {USD}{kv:,.2f} ({USD}{ask_u:,.2f} {src}) -> {idx:.3f}"))
                if (not is_ot) and is_up and ot_c == "P" and kv > tv:
                    idx = p_yes + (ask_u / abs(kv - tv))
                    if idx <= 1.05:
                        pairs.append((idx, sym, "↑", tv, f"Yes {p_yes*100:.0f}¢", f"Put {USD}{kv:,.2f} ({ex_s})", ask_u, src, f"{sym} ↑ {USD}{tv:,.2f}: Yes {p_yes*100:.0f}¢ + Put {USD}{kv:,.2f} ({USD}{ask_u:,.2f} {src}) -> {idx:.3f}"))
    return sorted(pairs, key=lambda x: x[0])

RULES_MD = """
### Стратегія 1: Квантовий EV-сканер (Deribit DVOL + 1/4 Келлі)
- **Модель:** для 1D — цифровий опціон без дрейфу; для One-Touch — бар'єрна модель із поправкою Броуді-Глассермана на 1m-свічки Binance; для річних (>60 дн.) — дисконтування під 4.5% річних.
- **Ризик:** 1/4 Келлі (корекція -25% для альткоїнів), макс. 10% банкролу на угоду, вхід при Edge >= +4% та спреді <= 12¢.
- **Правило 1D:** перед входом звіряйте Price to Beat зі сторінкою Polymarket (оракул Chainlink фіксує старт о 19:00 Київ); з 18:30 до 19:00 нові 1D-угоди не відкриваємо.

### Стратегія 2: Реверсивні хеджі (Polymarket Buy No/Yes + Bybit/Deribit Call/Put)
- **Формула Індексу:** `Index = p + (Ask_опціону / |T - K|)`. Чистий плюс — при `Index < 0.995` (з урахуванням комісії Bybit 0.03% від споту).
- **Порядок виконання:** завжди спочатку купуйте менш ліквідний опціон на біржі (бажано лімітним ордером по Bid), і лише після виконання — акції на Polymarket.
- **Достроковий вихід:** на місячних угодах оптимально закриватися за 5–7 днів до експірації, коли опціон розпався по Theta, а ставка No коштує 98¢–99¢.
"""
