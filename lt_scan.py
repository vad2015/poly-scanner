import re, json, requests
from datetime import datetime, timezone
from engine import *

def extract_num(text):
    clean = re.sub(r"\b202[4-9]\b", "", text)
    return [float(x.replace(",", "")) for x in re.findall(r"([0-9][0-9,]*(?:\.[0-9]+)?)", clean)]

def scan_lt(spots, iv_b, iv_e, mode, bank=BANKROLL):
    now = datetime.now(timezone.utc)
    rows, top, seen_ev, seen_row = [], [], set(), set()
    d_min, d_max = (0.3, 10.5) if mode == "wk" else ((10.5, 45.0) if mode == "mo" else (0.5, 9999.0))
    chains = {"BTC": get_deribit_chains("BTC"), "ETH": get_deribit_chains("ETH")} if mode in ("wk", "mo") else {}
    evs = []
    if mode == "yr":
        for yr_target in (now.year + 1, now.year + 2):
            for _, _, _, _, _, _, full_nm in COINS:
                sl = f"what-price-will-{full_nm}-hit-before-{yr_target}"
                try:
                    res = requests.get(f"{POLY}/events?slug={sl}", timeout=6).json()
                    if isinstance(res, list): evs.extend(res)
                except Exception: pass
    else:
        for tag_s, off in [("crypto-prices", 0), ("crypto", 0), ("crypto", 150)]:
            try:
                res = requests.get(f"{POLY}/events?active=true&closed=false&tag_slug={tag_s}&order=volume24hr&ascending=false&limit=150&offset={off}", timeout=8).json()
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
            if m.get("closed"): continue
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
            if (not is_ot) and sym in chains and chains[sym]:
                be = min(chains[sym].keys(), key=lambda e: abs((datetime.strptime(e, "%d%b%y").replace(tzinfo=timezone.utc) - edt).days))
                if abs((datetime.strptime(be, "%d%b%y").replace(tzinfo=timezone.utc) - edt).days) <= 2:
                    ks = sorted(chains[sym][be].keys())
                    if strike in ks and 0 < ks.index(strike) < len(ks) - 1:
                        ix = ks.index(strike)
                        bf_y = max(0.01, min(0.99, (chains[sym][be][ks[ix-1]] - chains[sym][be][ks[ix+1]]) / (ks[ix+1] - ks[ix-1])))
                        py = round(0.25 * py + 0.75 * (1.0 - bf_y if is_below else bf_y), 4)
                        pn = round(1.0 - py, 4)
            ids = json.loads(m.get("clobTokenIds", "[]"))
            tid_y, tid_n = (ids[0], ids[1]) if len(ids) >= 2 else ("", "")
            kind = "торкнеться до" if is_ot else ("нижче на" if is_below else "вище на")
            lbl = f"{sym}: {kind} {edt.day} {MON_UA.get(edt.strftime('%b'), edt.strftime('%b'))}{yr} ({days:.0f}д)"
            for side, p, a, tid in [("YES", py, ay, tid_y), ("NO", pn, an, tid_n)]:
                rkey = (sym, round(strike, 2), edt.date(), is_ot, is_below, side)
                if rkey in seen_row: continue
                seen_row.add(rkey)
                ed, ev = p - a, (p/a) - 1.0
                if ed < -0.15: continue
                sh, usd = calc_kelly(p, a, sym not in ("BTC", "ETH"), bank)
                bg = "background:#ecfdf5" if (ed >= MIN_EDGE and sh >= 1) else ""
                oc = f'<b style="color:#059669">BUY {USD}{usd:.2f}</b> ({sh} акц., макс {USD}{p-0.03:.2f})' if bg else "Спостерігати"
                rows.append((ed, f'<tr data-tid="{tid}" style="{bg}"><td><a href="{WEB}/{ev_slug}" target="_blank">{lbl}</a></td><td><b>{USD}{strike:,.2f}</b> ({(strike-sp)/sp*100:+.1f}%)</td><td><b>{side}</b></td><td>{USD}{a:.3f}</td><td>{p*100:.1f}%</td><td style="color:{"#059669" if bg else "#6b7280"}"><b>Edge {ed*100:+.1f}%</b> / EV {ev*100:+.1f}%</td><td>{oc}</td></tr>'))
    return [x[1] for x in sorted(rows, reverse=True, key=lambda x: x[0])[:35]], top
