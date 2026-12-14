import re, math, requests
from datetime import datetime, timezone
from engine import *
from lt_scan import extract_num

def bs_opt(sp, k, iv, days, is_call):
    T = max(days / 365.0, 0.001)
    d1 = (math.log(sp / k) + 0.5 * (iv ** 2) * T) / (iv * math.sqrt(T))
    d2 = d1 - iv * math.sqrt(T)
    n1, n2 = 0.5 * (1.0 + math.erf(d1 / math.sqrt(2.0))), 0.5 * (1.0 + math.erf(d2 / math.sqrt(2.0)))
    return (sp * n1 - k * n2) if is_call else (k * (1.0 - n2) - sp * (1.0 - n1))

def scan_arb_pairs(spots, iv_b=0.67, iv_e=0.71):
    pairs, now = [], datetime.now(timezone.utc)
    targets, seen = [], set()
    try:
        evs = requests.get(f"{POLY}/events?active=true&closed=false&tag_slug=crypto-prices&order=volume24hr&ascending=false&limit=120", timeout=8).json()
    except Exception: evs = []
    if isinstance(evs, list):
        for ev in evs:
            tl, slug = ev.get("title", "").lower(), ev.get("slug", "")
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
                    is_down = any(w in ql for w in ("dip", "below", "under", "less")) or (is_ot and st_val < sp)
                    is_up = not is_down
                    t_key = (sym, round(st_val, 2), edt.date(), is_up)
                    if t_key not in seen:
                        seen.add(t_key)
                        targets.append((sym, sp, iv, days, st_val, round(1.0 - bid, 3), round(ask, 3), is_up, is_ot, f"{edt.day} {MON_UA.get(edt.strftime('%b'), '')}", slug))

    for cid, sym, pair, slug, dv, beta, full_nm in COINS:
        c_tgs = [t for t in targets if t[0] == sym]
        if not c_tgs: continue
        opts = []
        if sym in ("BTC", "ETH", "SOL", "XRP"):
            try:
                for b in requests.get(f"{DERIBIT}/get_book_summary_by_currency?currency={sym}&kind=option", timeout=12).json().get("result", []):
                    pts, ap, up = b.get("instrument_name", "").split("-"), float(b.get("ask_price") or 0), float(b.get("underlying_price") or 0)
                    if len(pts) == 4 and ap > 0 and up > 0:
                        dl = (datetime.strptime(pts[1], "%d%b%y").replace(tzinfo=timezone.utc) - now).total_seconds() / 86400.0
                        if 2.0 <= dl <= 45.0: opts.append((pts[3], float(pts[2]), ap * up, pts[1], "Deribit", dl))
            except Exception: pass
        if not opts and sym not in ("BTC", "ETH"):
            _, sp, iv, days, _, _, _, _, _, _, _ = c_tgs[0]
            step = 1000 if sp > 10000 else (50 if sp > 500 else (5 if sp > 20 else (0.5 if sp > 2 else 0.05)))
            for mult in range(-6, 7):
                ks = round(round(sp / step) * step + mult * step, 4)
                if ks > 0:
                    opts.append(("C", ks, bs_opt(sp, ks, iv, days, True) * 1.05, f"{days:.0f}д", "Модель", days))
                    opts.append(("P", ks, bs_opt(sp, ks, iv, days, False) * 1.05, f"{days:.0f}д", "Модель", days))
        for _, sp, iv, days, tv, p_no, p_yes, is_up, is_ot, dt_s, ev_slug in c_tgs:
            need_no = "C" if is_up else "P"
            for ot_c, kv, ask_u, ex_s, src, dl in opts:
                if dl < (days - 0.5) or ask_u < 0.03: continue
                if 0.50 <= p_no <= 0.97 and ot_c == need_no and ((is_up and kv < tv) or (not is_up and kv > tv)):
                    idx = p_no + (ask_u / abs(tv - kv))
                    if 0.90 <= idx <= 1.05:
                        arr, onm = ("↑" if is_up else "↓"), ("Call" if is_up else "Put")
                        pairs.append((idx, sym, arr, tv, f"No {p_no*100:.0f}¢ ({dt_s})", f"{onm} {USD}{kv:,.2f} ({ex_s})", ask_u, src, f"{sym} {arr} {USD}{tv:,.2f}: No {p_no*100:.0f}¢ + {onm} {USD}{kv:,.2f} ({USD}{ask_u:,.2f} {src}) -> {idx:.3f}", f"{WEB}/{ev_slug}"))
                if (not is_ot) and is_up and 0.50 <= p_yes <= 0.97 and ot_c == "P" and kv > tv:
                    idx = p_yes + (ask_u / abs(kv - tv))
                    if 0.90 <= idx <= 1.05:
                        pairs.append((idx, sym, "↑", tv, f"Yes {p_yes*100:.0f}¢ ({dt_s})", f"Put {USD}{kv:,.2f} ({ex_s})", ask_u, src, f"{sym} ↑ {USD}{tv:,.2f}: Yes {p_yes*100:.0f}¢ + Put {USD}{kv:,.2f} ({USD}{ask_u:,.2f} {src}) -> {idx:.3f}", f"{WEB}/{ev_slug}"))
    return sorted(pairs, key=lambda x: x[0])
