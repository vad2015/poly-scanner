import re, json, requests
from datetime import datetime, timezone
from engine import *

def scan_call_spreads(spots, budget=200.0):
    now = datetime.now(timezone.utc)
    found, near = [], []
    for sym, full_nm, step, dec in [("BTC", "bitcoin", 0.01, 2), ("ETH", "ethereum", 0.1, 1)]:
        sp = spots[sym][0]
        try:
            r = requests.get(f"{DERIBIT}/get_book_summary_by_currency", params={"currency": sym, "kind": "option"}, timeout=6).json()
            exps = {}
            for it in r.get("result", []):
                pts = it.get("instrument_name", "").split("-")
                if len(pts) != 4 or pts[3] != "C": continue
                b, a, u = float(it.get("bid_price") or 0), float(it.get("ask_price") or 0), float(it.get("underlying_price") or 0)
                if b > 0 and a > 0 and u > 0:
                    exps.setdefault(pts[1], {})[float(pts[2])] = {"bid": round(b * u, 2), "ask": round(a * u, 2)}
        except Exception: continue
        if not exps: continue

        try:
            evs = requests.get(f"{POLY}/events?active=true&closed=false&tag_slug=crypto-prices&order=volume24hr&ascending=false&limit=40", timeout=6).json()
        except Exception: evs = []
        for ev in (evs if isinstance(evs, list) else []):
            tl, slug = ev.get("title", "").lower(), ev.get("slug", "")
            if full_nm not in tl or "above" not in tl: continue
            try: edt = datetime.fromisoformat(ev.get("endDate", "").replace("Z", "+00:00"))
            except Exception: continue
            if not (3600 < (edt - now).total_seconds() <= 35 * 86400): continue
            best_e = min(exps.keys(), key=lambda e: abs((datetime.strptime(e, "%d%b%y").replace(tzinfo=timezone.utc) - edt).days))
            if abs((datetime.strptime(best_e, "%d%b%y").replace(tzinfo=timezone.utc) - edt).days) > 3: continue
            calls = exps[best_e]
            strikes = sorted(calls.keys())

            for m in ev.get("markets", []):
                if m.get("closed"): continue
                mt = re.search(r"above\s*\$?([\d,.]+)", m.get("question", ""), re.I)
                if not mt: continue
                t = float(mt.group(1).replace(",", ""))
                if t not in strikes or not (0.80 * sp <= t <= 1.25 * sp): continue
                idx = strikes.index(t)
                ids = json.loads(m.get("clobTokenIds", "[]"))
                if len(ids) < 2: continue
                ya, _ = get_clob_ask(ids[0])
                na, _ = get_clob_ask(ids[1])
                if not (ya and na): continue

                if idx > 0 and 0.05 <= na <= 0.95:
                    k1, k2 = strikes[idx - 1], t
                    w, sc = k2 - k1, calls[k1]["ask"] - calls[k2]["bid"]
                    if sc > 0:
                        qty = round((budget / (na + sc / w)) / w, dec)
                        if qty >= step:
                            sh = int(round(qty * w))
                            fee = min(sp * 0.0002 * qty, calls[k1]["ask"] * 0.125 * qty) + min(sp * 0.0002 * qty, calls[k2]["bid"] * 0.125 * qty)
                            tot = sh * na + qty * sc + fee
                            prof = float(sh) - tot
                            roi = (prof / tot) * 100
                            card = f"🚨 АРБІТРАЖ {sym}! (Спот: {USD}{sp:,.2f}) | 📅 Експірація: {best_e} (10:00 Київ)\n📌 {m.get('question','')}\n1️⃣ Polymarket: {sh} NO по {USD}{na:.3f} = {USD}{sh*na:.2f}\n2️⃣ Bull Call ({k1:g}/{k2:g}): Buy {qty} C{k1:g} ({USD}{calls[k1]['ask']}) / Sell {qty} C{k2:g} ({USD}{calls[k2]['bid']}) = {USD}{qty*sc:.2f} + комісія {USD}{fee:.2f}\n💰 Вкладено: {USD}{tot:.2f} | Виплата: {USD}{sh:.2f} | ✅ ПРИБУТОК: {USD}{prof:+.2f} ({roi:+.1f}%)"
                            if prof > 0: found.append((roi, sym, f"{t:g} NO", best_e, f"Bull Call {k1:g}/{k2:g}", tot, prof, roi, card, f"{WEB}/{slug}"))
                            elif roi >= -5.0: near.append((roi, sym, f"{t:g} NO", best_e, f"Bull Call {k1:g}/{k2:g}", tot, prof, roi, card, f"{WEB}/{slug}"))

                if idx < len(strikes) - 1 and 0.05 <= ya <= 0.95:
                    k1, k2 = t, strikes[idx + 1]
                    w, cr = k2 - k1, calls[k1]["bid"] - calls[k2]["ask"]
                    if cr > 0:
                        qty = round((budget / (ya + (w - cr) / w)) / w, dec)
                        if qty >= step:
                            sh = int(round(qty * w))
                            fee = min(sp * 0.0002 * qty, calls[k1]["bid"] * 0.125 * qty) + min(sp * 0.0002 * qty, calls[k2]["ask"] * 0.125 * qty)
                            tot = sh * ya + (sh - qty * cr) + fee
                            prof = float(sh) - tot
                            roi = (prof / tot) * 100
                            card = f"🚨 АРБІТРАЖ {sym}! (Спот: {USD}{sp:,.2f}) | 📅 Експірація: {best_e} (10:00 Київ)\n📌 {m.get('question','')}\n1️⃣ Polymarket: {sh} YES по {USD}{ya:.3f} = {USD}{sh*ya:.2f}\n2️⃣ Bear Call ({k1:g}/{k2:g}): Sell {qty} C{k1:g} ({USD}{calls[k1]['bid']}) / Buy {qty} C{k2:g} ({USD}{calls[k2]['ask']}) = маржа {USD}{sh-qty*cr:.2f} + комісія {USD}{fee:.2f}\n💰 Задіяно: {USD}{tot:.2f} | Виплата: {USD}{sh:.2f} | ✅ ПРИБУТОК: {USD}{prof:+.2f} ({roi:+.1f}%)"
                            if prof > 0: found.append((roi, sym, f"{t:g} YES", best_e, f"Bear Call {k1:g}/{k2:g}", tot, prof, roi, card, f"{WEB}/{slug}"))
                            elif roi >= -5.0: near.append((roi, sym, f"{t:g} YES", best_e, f"Bear Call {k1:g}/{k2:g}", tot, prof, roi, card, f"{WEB}/{slug}"))
    return sorted(found, reverse=True), sorted(near, reverse=True)
