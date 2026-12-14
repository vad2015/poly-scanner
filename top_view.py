import re
from engine import *

def collect_top20(spots, iv_b, iv_e, ts, hrs, bank, r_wk, r_mo, r_yr, arb_list):
    items = []
    for cid, sym, pair, slug, dv, beta, _ in COINS:
        sp, ptb = spots[sym]
        pu, pd = calc_prob(sp, ptb, (iv_b if dv == "BTC" else iv_e) * beta, hrs)
        au, ad = get_poly_1d(slug, ts)
        dist, alt = (sp - ptb) / ptb, sym not in ("BTC", "ETH")
        for side, p, a in [("UP", pu, au), ("DOWN", pd, ad)]:
            if a is None or abs(dist) < MIN_DIST: continue
            if abs(dist) > 0.0045 and 0.45 <= a <= 0.55: continue
            ed, ev = p - a, (p / a) - 1.0
            sh, usd = calc_kelly(p, a, alt, bank)
            if ed >= MIN_EDGE and sh >= 1:
                desc = f"Сьогоднішній денний пул (до 19:00). Спот відійшов від PtB на {dist*100:+.2f}%, модель дає {p*100:.1f}% проти ринкових {a*100:.0f}%. Ліміт до {USD}{p-0.04:.2f}."
                items.append((ed * 100, "⚡ 1D Сьогодні", f"{sym} {side}", f"{USD}{a:.3f}", f"+{ed*100:.1f}% (EV +{ev*100:.0f}%)", f"BUY {USD}{usd:.2f} ({sh} акц.)", desc, f"{WEB}/{slug}-updown-1d-{ts}"))

    for tag_nm, rows_html in [("📆 Тиждень", r_wk), ("🗓 Місяць", r_mo), ("🏛 Рік", r_yr)]:
        for h in rows_html:
            if "background:#ecfdf5" not in h: continue
            m_lnk = re.search(r'href="([^"]+)"[^>]*>([^<]+)</a>', h)
            tds = re.findall(r'<td[^>]*>(.*?)</td>', h)
            m_ed = re.search(r'Edge ([+-]?[0-9.]+)% / EV ([+-]?[0-9.]+)%', h)
            if m_lnk and len(tds) >= 7 and m_ed:
                url, title = m_lnk.group(1), m_lnk.group(2)
                lvl = re.sub(r'<[^>]+>', '', tds[1])
                side = re.sub(r'<[^>]+>', '', tds[2])
                ask_s, mod_s = tds[3], tds[4]
                ord_s = re.sub(r'<[^>]+>', '', tds[6])
                ed_v, ev_v = float(m_ed.group(1)), float(m_ed.group(2))
                desc = f"Рівень {lvl}. Ймовірність моделі {mod_s} вища за ціну стакана {ask_s}. Математичне очікування EV {ev_v:+.1f}%."
                items.append((ed_v, tag_nm, f"{title} ({side})", ask_s, f"+{ed_v:.1f}% (EV {ev_v:+.0f}%)", ord_s, desc, url))

    for x in arb_list[:6]:
        idx, sym, arr, tv, st_txt, opt_txt, ask_u, src, line, url = x
        edge_eq = (1.0 - idx) * 100
        desc = f"Реверсивний хедж: {st_txt} на Polymarket + {opt_txt} ({src}). Спочатку купіть опціон, потім ставку. Беззбиток при індексі < 0.995."
        items.append((edge_eq + 12.0, "☀️ Арбітраж-Вилка", f"{sym} {arr} {USD}{tv:,.0f}", st_txt, f"Індекс {idx:.3f}", f"Опціон {USD}{ask_u:.2f}", desc, url))

    return sorted(items, reverse=True, key=lambda x: x[0])[:20]
