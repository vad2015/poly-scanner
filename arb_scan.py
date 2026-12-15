import re, math, requests
from datetime import datetime, timezone, timedelta
from engine import *
from lt_scan import extract_num

def bs_opt(sp, k, iv, days, is_call):
    T = max(days / 365.0, 0.0005)
    d1 = (math.log(sp / k) + 0.5 * (iv ** 2) * T) / (iv * math.sqrt(T))
    d2 = d1 - iv * math.sqrt(T)
    n1, n2 = 0.5 * (1.0 + math.erf(d1 / math.sqrt(2.0))), 0.5 * (1.0 + math.erf(d2 / math.sqrt(2.0)))
    return (sp * n1 - k * n2) if is_call else (k * (1.0 - n2) - sp * (1.0 - n1))

def scan_arb_pairs(spots, iv_b=0.67, iv_e=0.71):
    pairs, now = [], datetime.now(timezone.utc)
    targets, seen, seen_pairs, evs = [], set(), set(), []
    for tag_s, off in [("crypto-prices", 0), ("crypto", 0), ("crypto", 150)]:
        try:
            r = requests.get(f"{POLY}/events?active=true&closed=false&tag_slug={tag_s}&order=volume24hr&ascending=false&limit=150&offset={off}", timeout=8).json()
            if isinstance(r, list): evs.extend(r)
        except Exception: pass
    for yr_t in (now.year + 1, now.year + 2):
        for _, _, _, _, _, _, fnm in COINS:
            try:
                r = requests.get(f"{POLY}/events?slug=what-price-will-{fnm}-hit-before-{yr_t}", timeout=5).json()
                if isinstance(r, list): evs.extend(r)
            except Exception: pass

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
        if not (0.15 <= days <= 420.0): continue
        hz = "1D" if days <= 1.5 else ("Тиж" if days <= 10.5 else ("Міс" if days <= 45.0 else "Рік"))
        for m in ev.get("markets", []):
            if m.get("closed"): continue
            grp = m.get("groupItemTitle", "")
            if any(ch in grp for ch in ("-", "–", "<", ">")): continue
            q = (grp + " " + m.get("question", "")).strip()
            ql = q.lower()
            if "between" in ql: continue
            st_val = next((n for n in extract_num(q) if 0.35 * sp <= n <= 1.95 * sp), 0)
            bid, ask = float(m.get("bestBid") or 0), float(m.get("bestAsk") or 0)
            if st_val > 0 and bid > 0.01 and ask < 0.99 and (ask - bid) <= 0.12:
                is_down = any(w in ql for w in ("dip", "below", "under", "less")) or (is_ot and st_val < sp)
                is_up = not is_down
                t_key = (sym, round(st_val, 2), edt.date(), is_up)
                if t_key not in seen:
                    seen.add(t_key)
                    targets.append((sym, sp, iv, days, st_val, round(1.0 - bid, 3), round(ask, 3), is_up, is_ot, f"{edt.day} {MON_UA.get(edt.strftime('%b'), '')}", slug, hz))

    bybit_u = P + "api" + D + "bybit" + D + "com" + S + "v5" + S + "market" + S + "tickers"
    for cid, sym, pair, slug, dv, beta, full_nm in COINS:
        c_tgs = [t for t in targets if t[0] == sym]
        if not c_tgs: continue
        opts = []
        if sym in ("BTC", "ETH", "SOL"):
            try:
                r = requests.get(bybit_u, params={"category": "option", "baseCoin": sym}, headers={"User-Agent": "Mozilla/5.0"}, timeout=5).json()
                if r.get("retCode") == 0:
                    for it in r["result"]["list"]:
                        pts, ap = it["symbol"].split("-"), float(it.get("ask1Price") or 0)
                        if len(pts) == 4 and ap > 0:
                            dl = (datetime.strptime(pts[1], "%d%b%y").replace(tzinfo=timezone.utc) + timedelta(hours=8) - now).total_seconds() / 86400.0
                            if 0.15 <= dl <= 420.0: opts.append((pts[3], float(pts[2]), ap, pts[1], "Bybit", dl))
            except Exception: pass
        if not opts and sym in ("BTC", "ETH"):
            try:
                for b in requests.get(f"{DERIBIT}/get_book_summary_by_currency?currency={sym}&kind=option", timeout=10).json().get("result", []):
                    pts, ap, up = b.get("instrument_name", "").split("-"), float(b.get("ask_price") or 0), float(b.get("underlying_price") or 0)
                    if len(pts) == 4 and ap > 0 and up > 0:
                        dl = (datetime.strptime(pts[1], "%d%b%y").replace(tzinfo=timezone.utc) + timedelta(hours=8) - now).total_seconds() / 86400.0
                        if 0.15 <= dl <= 420.0: opts.append((pts[3], float(pts[2]), ap * up, pts[1], "Deribit", dl))
            except Exception: pass

        for _, sp, iv, days, tv, p_no, p_yes, is_up, is_ot, dt_s, ev_slug, hz in c_tgs:
            cur_opts = list(opts)
            if not cur_opts:
                step = 1000 if sp > 10000 else (50 if sp > 500 else (5 if sp > 20 else (0.5 if sp > 2 else (0.05 if sp > 0.2 else 0.005))))
                for mult in range(-7, 8):
                    ks = round(round(sp / step) * step + mult * step, 4)
                    if ks > 0:
                        cur_opts.append(("C", ks, bs_opt(sp, ks, iv, days, True) * 1.05, f"{days:.0f}д", "Модель", days))
                        cur_opts.append(("P", ks, bs_opt(sp, ks, iv, days, False) * 1.05, f"{days:.0f}д", "Модель", days))
            need_no = "C" if is_up else "P"
            for ot_c, kv, ask_u, ex_s, src, dl in sorted(cur_opts, key=lambda x: x[5]):
                if dl < (days - 0.5) or ask_u < 0.01: continue
                if 0.50 <= p_no <= 0.97 and ot_c == need_no and ((is_up and kv < tv) or (not is_up and kv > tv)):
                    pk = (sym, round(tv, 2), dt_s, "No", round(kv, 2))
                    if pk in seen_pairs: continue
                    seen_pairs.add(pk)
                    idx = p_no + (ask_u / abs(tv - kv))
                    if 0.90 <= idx <= 1.15:
                        arr, onm = ("↑" if is_up else "↓"), ("Call" if is_up else "Put")
                        pairs.append((idx, sym, arr, tv, f"[{hz}] No {p_no*100:.0f}¢ ({dt_s})", f"{onm} {USD}{kv:,.4g} ({ex_s})", ask_u, src, f"[{hz}] {sym} {arr} {USD}{tv:,.4g}: No {p_no*100:.0f}¢ + {onm} {USD}{kv:,.4g} ({USD}{ask_u:,.2f} {src}) -> {idx:.3f}", f"{WEB}/{ev_slug}"))
                if (not is_ot) and is_up and 0.50 <= p_yes <= 0.97 and ot_c == "P" and kv > tv:
                    pk = (sym, round(tv, 2), dt_s, "Yes", round(kv, 2))
                    if pk in seen_pairs: continue
                    seen_pairs.add(pk)
                    idx = p_yes + (ask_u / abs(kv - tv))
                    if 0.90 <= idx <= 1.15:
                        pairs.append((idx, sym, "↑", tv, f"[{hz}] Yes {p_yes*100:.0f}¢ ({dt_s})", f"Put {USD}{kv:,.4g} ({ex_s})", ask_u, src, f"[{hz}] {sym} ↑ {USD}{tv:,.4g}: Yes {p_yes*100:.0f}¢ + Put {USD}{kv:,.4g} ({USD}{ask_u:,.2f} {src}) -> {idx:.3f}", f"{WEB}/{ev_slug}"))
    return sorted(pairs, key=lambda x: x[0])
