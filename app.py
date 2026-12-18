import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime, timezone, timedelta
from lt_scan import *
from arb_scan import *
from top_view import *
from spread_scan import *
from kb_data import *
from hedge_1d import *
from stats_1h4h1d import *

st.set_page_config(page_title="Polymarket EV & Hedge Scanner", page_icon="📊", layout="wide")
if "overrides" not in st.session_state: st.session_state.overrides = {}
if "portfolio" not in st.session_state: st.session_state.portfolio = []

def play_alert():
    components.html("<script>try{const c=new(window.AudioContext||window.webkitAudioContext)(),o=c.createOscillator(),g=c.createGain();o.type='sine';o.frequency.setValueAtTime(587.33,c.currentTime);o.frequency.setValueAtTime(880,c.currentTime+0.12);g.gain.setValueAtTime(0.15,c.currentTime);g.gain.exponentialRampToValueAtTime(0.001,c.currentTime+0.45);o.connect(g);g.connect(c.destination);o.start();o.stop(c.currentTime+0.45)}catch(e){}</script>", height=0)

ts, ms, hrs = get_win()
iv_b, iv_e = get_iv("BTC"), get_iv("ETH")
sma200, ema200 = get_btc_200w()
kyiv = (datetime.now(timezone.utc) + timedelta(hours=2)).strftime("%H:%M:%S")
spots = {c[1]: get_spot(c[2], ms) for c in COINS}
btc_sp = spots["BTC"][0]
tr_200 = f"🟢 UP-тренд (>200W SMA {USD}{sma200:,.0f})" if (sma200 > 0 and btc_sp >= sma200) else (f"🔴 DOWN-тренд (<200W SMA {USD}{sma200:,.0f})" if sma200 > 0 else "")

c1, c2, c3, c4, c5 = st.columns([2.9, 1.0, 0.7, 0.9, 1.0])
c1.markdown(f"### 📊 Polymarket EV & Hedge Scanner ({kyiv} Київ)")
iv_regime = "🟢 Низька IV" if iv_b < 0.52 else ("🟡 Норм. IV" if iv_b < 0.65 else "🔴 Висока IV")
c1.caption(f"1D до 19:00: **{int(hrs)}г {int((hrs-int(hrs))*60)}хв** | DVOL: BTC **{iv_b*100:.1f}%** ({iv_regime}) | **{tr_200}** (EMA: {USD}{ema200:,.0f})")
total_bank = c2.number_input("Депозит (USD)", min_value=5.0, max_value=100000.0, value=150.0, step=5.0)
locked_usd = sum(p["usd"] for p in st.session_state.portfolio)
bank = max(total_bank - locked_usd, 5.0)
sound_on = c3.toggle("🔔 Звук", value=True)
c4.write("")
tg_btn = c4.button("📲 В Telegram", use_container_width=True)
c5.write("")
if c5.button("🔄 Оновити", use_container_width=True):
    st.cache_data.clear()
    st.rerun()
t_items = [f"<b>{c[1]}:</b> <span style='color:#10b981'>{USD}{spots[c[1]][0]:,.4g}</span>" if spots[c[1]][0] < 10 else f"<b>{c[1]}:</b> <span style='color:#10b981'>{USD}{spots[c[1]][0]:,.2f}</span>" for c in COINS if c[1] in spots]
st.markdown(f"<div style='background:#111827;color:#f9fafb;padding:7px 14px;border-radius:8px;font-size:13px;margin-bottom:8px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px'>{' &nbsp;|&nbsp; '.join(t_items)}</div>", unsafe_allow_html=True)

@st.cache_data(ttl=90, show_spinner="Скануємо ринки та CLOB...")
def load_all_scans(spots_in, iv_b_in, iv_e_in, bank_in):
    rw, _ = scan_lt(spots_in, iv_b_in, iv_e_in, "wk", bank_in)
    rm, _ = scan_lt(spots_in, iv_b_in, iv_e_in, "mo", bank_in)
    ry, _ = scan_lt(spots_in, iv_b_in, iv_e_in, "yr", bank_in)
    al = scan_arb_pairs(spots_in, iv_b_in, iv_e_in)
    sf, sn = scan_call_spreads(spots_in, max(bank_in, 100.0))
    return rw, rm, ry, al, sf, sn

r_wk, r_mo, r_yr, arb_list, sp_found, sp_near = load_all_scans(spots, iv_b, iv_e, bank)
top20 = collect_top20(spots, iv_b, iv_e, ts, hrs, bank, r_wk, r_mo, r_yr, arb_list)

if tg_btn:
    tok, cid_tg = st.secrets.get("TELEGRAM_TOKEN", ""), st.secrets.get("TELEGRAM_CHAT_ID", "")
    if not tok or not cid_tg: st.warning("Додайте TELEGRAM_TOKEN та TELEGRAM_CHAT_ID у Settings -> Secrets на Streamlit Cloud.")
    else:
        msg_lines = [f"🏆 <b>ТОП-5 УГОД POLYMARKET ({kyiv} Київ)</b>\nВільний банк: <b>{USD}{bank:.2f}</b>\n"]
        for i, x in enumerate(top20[:5], 1): msg_lines.append(f"{i}. <b>{x[2]}</b> ({x[1]}) по {x[3]} | {x[4]} | {x[5]}\n🔗 <a href='{x[7]}'>Відкрити пул</a>")
        if send_tg_msg(tok, cid_tg, "\n".join(msg_lines)): st.toast("✅ Шпаргалку надіслано в Telegram!")
        else: st.error("Помилка відправки в Telegram")

t0, t1, t2, t3, t4, t5, t6, t7, t8, t9, t10, t11, t12 = st.tabs(["🏆 Топ-20 Угод", "⚡ Сьогодні (1D)", "📆 Тиждень", "🗓 Місяць", "🏛 Рік", "☀️ Скринер Вилок", "⚖️ Спред-Арбітраж", "🛡 Калькулятор", "⏱ 1D Хедж", "📒 Портфель", "📈 Статистика", "📖 База знань", "🛡️ Тактичний Щит (1-2D)"])


with t0:
    st.caption(f"Вільний банк для ставок ¼ Келлі: **{USD}{bank:.2f}** (у позиціях: {USD}{locked_usd:.2f}). Клікніть по назві події, щоб відкрити пул:")
    if not top20: st.info("Зараз сильних перекосів з Edge >= +4% не знайдено.")
    else:
        t_rows = "".join([f'<tr style="background:#f0fdf4"><td><b>{i+1}.</b> {x[1]}</td><td><a href="{x[7]}" target="_blank">{x[2]}</a></td><td>{x[3]}</td><td><b style="color:#059669">{x[4]}</b></td><td><b>{x[5]}</b></td><td style="font-size:12px;color:#374151">{x[6]}</td></tr>' for i, x in enumerate(top20)])
        st.markdown(f'<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#111827;color:#fff"><th style="padding:7px">Горизонт</th><th>Подія (посилання)</th><th>Ціна</th><th>Перевага / Індекс</th><th>Рекомендація</th><th>Опис та глибина CLOB</th></tr></thead><tbody>{t_rows}</tbody></table>', unsafe_allow_html=True)

with t1:
    with st.expander("🛠 Ручна корекція стакана або PtB"):
        col1, col2, col3, col4, col5 = st.columns([1.2, 1.5, 1.5, 1, 1])
        sym = col1.selectbox("Монета", [c[1] for c in COINS])
        key = col2.selectbox("Параметр", ["up", "down", "ptb"], format_func=lambda x: {"up": "UP Ask (¢)", "down": "DOWN Ask (¢)", "ptb": "PtB"}[x])
        val = col3.text_input("Значення", placeholder="Напр. 27 або 47310.50")
        if col4.button("ОК", use_container_width=True) and val:
            try:
                v = float(val.replace(",", "."))
                if key == "ptb": st.session_state.overrides.setdefault(sym, {})["ptb"] = v
                else:
                    p = v / 100.0 if v > 1 else v
                    st.session_state.overrides.setdefault(sym, {})[key] = p
                    st.session_state.overrides[sym]["down" if key == "up" else "up"] = round(1.0 - p, 2)
                st.rerun()
            except ValueError: st.error("Невірне число")
        if col5.button("Скинути", use_container_width=True): st.session_state.overrides.clear(); st.rerun()
    rows = []
    for cid, sym, pair, slug, dv, beta, _ in COINS:
        sp, ptb = spots[sym]
        ov = st.session_state.overrides.get(sym, {})
        ptb = ov.get("ptb", ptb)
        pu, pd = calc_prob(sp, ptb, (iv_b if dv == "BTC" else iv_e) * beta, hrs)
        au, ad = ov.get("up", get_poly_1d(slug, ts)[0]), ov.get("down", get_poly_1d(slug, ts)[1])
        if "up" in ov and "down" not in ov: ad = round(1.0 - au, 2)
        if "down" in ov and "up" not in ov: au = round(1.0 - ad, 2)
        dist, alt = (sp - ptb) / ptb, sym not in ("BTC", "ETH")
        for side, p, a in [("UP", pu, au), ("DOWN", pd, ad)]:
            nm = f'<a href="{WEB}/{slug}-updown-1d-{ts}" target="_blank">{cid}. {sym} (1D)</a>' if side == "UP" else f"<b>{cid}. {sym} (1D)</b>"
            bg = ""
            if a is None: ac, mc, ec, oc = "Немає даних", f"{p*100:.1f}%", "-", "Уточніть ціну"
            else:
                ed, ev = p - a, (p / a) - 1.0
                sh, usd = calc_kelly(p, a, alt, bank)
                ac, mc = f"{USD}{a:.3f} ({a*100:.0f}%)", f"{p*100:.1f}%"
                ec = f'<span style="color:{"#059669" if ed >= MIN_EDGE else "#dc2626"};font-weight:bold">Edge {ed*100:+.1f}% / EV {ev*100:+.1f}%</span>'
                if ("ptb" not in ov) and (abs(dist) > 0.0045) and (0.45 <= a <= 0.55): oc = '<span style="color:#d97706;font-weight:bold">⚠️ Звір PtB на Polymarket</span>'
                elif abs(dist) < MIN_DIST: oc = f"Пропуск (запас {abs(dist)*100:.2f}% < 0.3%)"
                elif ed < MIN_EDGE: oc = "Пропуск (Edge < +4%)"
                elif sh >= 1: bg, oc = "background:#ecfdf5", f'<b style="color:#059669">BUY {USD}{usd:.2f}</b> ({sh} акц., макс {USD}{p-0.04:.2f})'
                else: oc = "Пропуск (малий обсяг)"
            rows.append(f'<tr style="{bg}"><td>{nm}</td><td><b>{side}</b></td><td>{USD}{ptb:,.4f} vs {USD}{sp:,.4f} ({dist*100:+.2f}%)</td><td>{ac}</td><td>{mc}</td><td>{ec}</td><td>{oc}</td></tr>')
    st.markdown(f'<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#111827;color:#fff"><th style="padding:7px">Актив</th><th>Напрямок</th><th>PtB vs Спот</th><th>Polymarket</th><th>Deribit</th><th>Edge / EV</th><th>Ордер 1/4 Келлі ({USD}{bank:.0f})</th></tr></thead><tbody>{"".join(rows)}</tbody></table>', unsafe_allow_html=True)

for tab_obj, r_lt in [(t2, r_wk), (t3, r_mo), (t4, r_yr)]:
    with tab_obj:
        if not r_lt: st.info("На цьому горизонті активних пулів зараз не знайдено.")
        else: st.markdown(f'<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#111827;color:#fff"><th style="padding:7px">Подія та дата</th><th>Рівень</th><th>Контракт</th><th>Polymarket</th><th>Модель</th><th>Edge / EV</th><th>Ордер 1/4 Келлі ({USD}{bank:.0f})</th></tr></thead><tbody>{"".join(r_lt)}</tbody></table>', unsafe_allow_html=True)

with t5:
    prof_cnt = sum(1 for x in arb_list if x[0] < 0.995)
    top3_txt = "\n".join([f"{i+1}. {x[8]}" for i, x in enumerate(arb_list[:3])]) or "Близьких пар зараз не знайдено."
    st.code(f"☀️ Ранковий звіт: Скринер активний\nДжерело: Deribit + Модель | Близьких пар (≤1.05): {len(arb_list)} | Вигідних: {prof_cnt}\n\nТоп-3 найближчі пари:\n{top3_txt}", language="text")
    if arb_list:
        a_rows = "".join([f'<tr style="{"background:#ecfdf5" if x[0]<0.995 else ""}"><td><a href="{x[9]}" target="_blank">{x[1]} {x[2]} {USD}{x[3]:,.2f}</a></td><td>{x[4]}</td><td>{x[5]}</td><td>{USD}{x[6]:,.2f} <i>({x[7]})</i></td><td><b style="color:{"#059669" if x[0]<0.995 else "#111827"}">{x[0]:.3f}</b></td></tr>' for x in arb_list[:35]])
        st.markdown(f'<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#111827;color:#fff"><th style="padding:7px">Ціль Polymarket (посилання)</th><th>Ставка</th><th>Опціон</th><th>Ask (Джерело)</th><th>Індекс</th></tr></thead><tbody>{a_rows}</tbody></table>', unsafe_allow_html=True)

with t6:
    all_sp = sp_found + sp_near
    if not all_sp: st.info("Зараз чистих спред-вилок із ROI ≥ -5% не знайдено (великий спред у стаканах Deribit).")
    else:
        for item in all_sp[:5]:
            if item[0] > 0: st.success(item[8] + f"\n🔗 {item[9]}")
            else: st.warning(item[8] + f"\n🔗 {item[9]}")

with t7:
    st.caption("Введіть усі параметри у потрібну форму та натисніть «🧮 Розрахувати» — сторінка не перезавантажуватиметься під час набору цифр.")
    def_presets = [("BTC", 100.0, 0.920, 57500.0, 53000.0, 260.0), ("ETH", 100.0, 0.900, 1000.0, 1200.0, 32.0), ("SOL", 100.0, 0.850, 40.0, 45.0, 0.85), ("BTC", 100.0, 0.860, 55000.0, 50000.0, 625.0), ("ETH", 100.0, 0.960, 1900.0, 1700.0, 7.0)]
    for idx_f, (d_c, d_b, d_p, d_t, d_k, d_a) in enumerate(def_presets, 1):
        with st.form(key=f"calc_form_{idx_f}"):
            fc1, fc2, fc3, fc4, fc5, fc6, fc7 = st.columns([0.9, 1.0, 0.9, 1.1, 1.1, 1.0, 1.0])
            h_coin = fc1.selectbox(f"#{idx_f} Актив", [c[1] for c in COINS], index=[c[1] for c in COINS].index(d_c))
            h_budget = fc2.number_input("Бюджет ($)", min_value=10.0, value=d_b, step=10.0)
            h_p = fc3.number_input("No / Yes", min_value=0.01, max_value=0.99, value=d_p, step=0.01, format="%.3f")
            h_t = fc4.number_input("Ціль T", min_value=0.001, value=d_t, step=1.0, format="%.2f")
            h_k = fc5.number_input("Страйк K", min_value=0.001, value=d_k, step=1.0, format="%.2f")
            h_ask = fc6.number_input("Ask опц.", min_value=0.001, value=d_a, step=0.1, format="%.2f")
            fc7.write("")
            sub = fc7.form_submit_button("🧮 Розрахувати", use_container_width=True)
            corridor = abs(h_t - h_k)
            step_lot = {"BTC": 0.01, "ETH": 0.1, "SOL": 1.0, "XRP": 10.0, "BNB": 0.1, "DOGE": 100.0, "HYPE": 1.0}[h_coin]
            sp_now = spots[h_coin][0]
            if corridor > 0:
                idx = h_p + (h_ask / corridor)
                exact_c = (h_budget / idx) / corridor
                lots_up = max(step_lot, round((int(exact_c / step_lot) + (1 if exact_c % step_lot > 0 else 0)) * step_lot, 2))
                opt_cost = round(lots_up * h_ask, 2)
                bet_usd = round(max(h_budget - opt_cost, 0), 2)
                shares_no = bet_usd / h_p
                fee_bybit = round(sp_now * 0.0003 * lots_up, 2)
                pnl_flat = shares_no - h_budget - fee_bybit
                pnl_break = (lots_up * corridor) - h_budget - fee_bybit
                st.info(f"**#{idx_f} {h_coin} | Індекс = {idx:.4f}** | Коридор: **{USD}{corridor:,.2f}** | Біржа: **{lots_up} лотів ({USD}{opt_cost:.2f})** | Polymarket: **{USD}{bet_usd:.2f} ({shares_no:.1f} акц.)** | Флет: **{pnl_flat:+.2f}** | Пробій: **{pnl_break:+.2f}**")

with t8:
    render_1d_hedge_tab(spots, ts)

with t9:
    st.markdown("#### 📒 Журнал активних позицій (автоматично коригує вільний банк для 1/4 Келлі)")
    pc1, pc2, pc3, pc4 = st.columns([2.5, 1, 1.2, 1])
    p_name = pc1.text_input("Подія та напрямок", placeholder="Напр. XRP дотик $0.80 YES")
    p_usd = pc2.number_input("Вкладено (USD)", min_value=1.0, value=10.0, step=1.0)
    p_exp = pc3.date_input("Дата закриття")
    pc4.write("")
    if pc4.button("➕ Додати", use_container_width=True) and p_name:
        st.session_state.portfolio.append({"name": p_name, "usd": p_usd, "exp": str(p_exp)})
        st.rerun()
    if st.session_state.portfolio:
        for idx_p, item in enumerate(st.session_state.portfolio):
            d_rem = (datetime.strptime(item["exp"], "%Y-%m-%d").date() - datetime.now(timezone.utc).date()).days
            theta_tip = "🔥 Пора фіксувати прибуток по Theta!" if 0 <= d_rem <= 6 else f"залишилось {d_rem} дн."
            col_a, col_b = st.columns([4, 1])
            col_a.write(f"**{idx_p+1}. {item['name']}** — **{USD}{item['usd']:.2f}** (до {item['exp']}, *{theta_tip}*)")
            if col_b.button("✖ Закрити", key=f"del_{idx_p}"):
                st.session_state.portfolio.pop(idx_p)
                st.rerun()
    else:
        st.info("Поки що активних угод у журналі немає — увесь депозит вільний.")

with t10:
    render_stats_tab()
def run_tactical_shield_scanner(sh_budget, sh_min_p, sh_max_p, sh_ratio):
    from datetime import timedelta
    now_utc = datetime.now(timezone.utc)
    candidates = []
    seen_ids = set()
    hdrs = {"User-Agent": "Mozilla/5.0"}

    h_pm_api = "".join(["https://", "gamma-api.", "polymarket", ".com"])
    h_pm_web = "".join(["https://", "polymarket", ".com"])
    h_db_api = "".join(["https://", "www.", "deribit", ".com/api/v2/public/"])
    h_bb_api = "".join(["https://", "api.", "bybit", ".com/v5/market/tickers?category=option&baseCoin="])

    day_slugs = [(now_utc + timedelta(days=d)).strftime("%B-%d").lower() for d in (0, 1, 2)]
    slug_urls = [
        f"{h_pm_api}/events?slug=what-price-will-{c_name}-hit-on-{d_s}"
        for c_name in ["bitcoin", "ethereum", "solana"]
        for d_s in day_slugs
    ]

    ev_list = []
    for q_url in slug_urls + [
        f"{h_pm_api}/events?active=true&closed=false&limit=150&tag_slug=crypto",
        f"{h_pm_api}/events?active=true&closed=false&limit=200"
    ]:
        try:
            res = requests.get(q_url, headers=hdrs, timeout=8).json()
            if isinstance(res, list):
                ev_list.extend(res)
        except Exception:
            pass

    for ev in ev_list:
        title = ev.get("title", "").lower()
        slug = ev.get("slug", "")
        if "bitcoin" in title or "btc" in title:
            asset = "BTC"
        elif "ethereum" in title or "eth" in title:
            asset = "ETH"
        elif "solana" in title or "sol" in title:
            asset = "SOL"
        else:
            asset = None

        if not asset or asset not in spots:
            continue

        spot = spots[asset][0]
        for m in ev.get("markets", []):
            m_id = m.get("id")
            if m_id in seen_ids or m.get("closed") or not m.get("active") or not m.get("endDate"):
                continue
            seen_ids.add(m_id)

            try:
                end_dt = datetime.fromisoformat(m["endDate"].replace("Z", "+00:00"))
                hrs = (end_dt - now_utc).total_seconds() / 3600.0
            except Exception:
                continue
            if not (2.0 <= hrs <= 54.0):
                continue

            q = f"{m.get('question', '')} {m.get('groupItemTitle', '')}"
            is_up = any(w in q.lower() for w in ["reach", "above", "hit", "↑"])
            is_down = any(w in q.lower() for w in ["dip", "below", "drop", "↓"])
            if not (is_up or is_down):
                continue

            nums = re.findall(r"\$?([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]+)?|[0-9]+(?:\.[0-9]+)?)", q)
            target = None
            for n in nums:
                val = float(n.replace(",", ""))
                if 0.5 * spot <= val <= 1.5 * spot and val not in (2025, 2026, 2027):
                    target = val
                    break
            if not target:
                continue

            dist_pct = abs(target - spot) / spot * 100.0
            if (is_up and target <= spot * 1.015) or (is_down and target >= spot * 0.985):
                continue

            try:
                no_price = float(json.loads(m.get("outcomePrices", "[]"))[1])
            except Exception:
                continue

            if sh_min_p <= no_price <= sh_max_p:
                ev_url = f"{h_pm_web}/event/{slug}" if slug else h_pm_web
                candidates.append({
                    "asset": asset,
                    "spot": spot,
                    "is_up": is_up,
                    "dir": "↑ Reach" if is_up else "↓ Dip",
                    "target": target,
                    "dist_pct": dist_pct,
                    "no_price": no_price,
                    "hours": hrs,
                    "url": ev_url
                })

    shield_rows = []
    step_map = {"BTC": 0.01, "ETH": 0.1, "SOL": 1.0}
    opt_cache = {}

    for asset in set(c["asset"] for c in candidates):
        opts_list = []
        try:
            bb_res = requests.get(f"{h_bb_api}{asset}", headers=hdrs, timeout=7).json().get("result", {}).get("list", [])
            for item in bb_res:
                sym = item.get("symbol", "")
                parts = sym.split("-")
                if len(parts) < 4:
                    continue
                ask_str = item.get("ask1Price", "")
                if not ask_str or float(ask_str) <= 0:
                    continue
                try:
                    exp_dt = datetime.strptime(parts[1] + " 08:00", "%d%b%y %H:%M").replace(tzinfo=timezone.utc)
                    exp_hrs = (exp_dt - now_utc).total_seconds() / 3600.0
                except Exception:
                    continue
                if 2.0 <= exp_hrs <= 76.0:
                    opts_list.append({
                        "ex": "Bybit",
                        "name": sym,
                        "type": "call" if parts[3] == "C" else "put",
                        "strike": float(parts[2]),
                        "ask_usd": float(ask_str),
                        "exp_hrs": exp_hrs
                    })
        except Exception:
            pass

        try:
            insts = requests.get(f"{h_db_api}get_instruments?currency={asset}&kind=option&expired=false", headers=hdrs, timeout=6).json().get("result", [])
            for inst in insts:
                exp_hrs = (inst["expiration_timestamp"] / 1000.0 - now_utc.timestamp()) / 3600.0
                if 2.0 <= exp_hrs <= 76.0:
                    opts_list.append({
                        "ex": "Deribit",
                        "name": inst["instrument_name"],
                        "type": inst.get("option_type"),
                        "strike": float(inst["strike"]),
                        "ask_usd": None,
                        "exp_hrs": exp_hrs
                    })
        except Exception:
            pass
        opt_cache[asset] = opts_list

    for c in sorted(candidates, key=lambda x: x["hours"]):
        asset = c["asset"]
        spot = c["spot"]
        target = c["target"]
        no_p = c["no_price"]
        opt_type = "call" if c["is_up"] else "put"
        step_lot = step_map[asset]
        best_opt = None

        for o in opt_cache.get(asset, []):
            if o["type"] != opt_type:
                continue
            if not (c["hours"] - 1.5 <= o["exp_hrs"] <= 76.0):
                continue
            strike = o["strike"]
            if (c["is_up"] and not (spot * 0.94 <= strike < target)) or (not c["is_up"] and not (target < strike <= spot * 1.06)):
                continue
            corridor = abs(target - strike)
            if corridor <= 0:
                continue

            ask_usd = o["ask_usd"]
            if ask_usd is None:
                try:
                    ob = requests.get(f"{h_db_api}get_order_book?instrument_name={o['name']}&depth=1", headers=hdrs, timeout=4).json().get("result", {})
                    ask_coin = ob.get("best_ask_price")
                    if not ask_coin:
                        continue
                    ask_usd = float(ask_coin) * spot
                    o["ask_usd"] = ask_usd
                except Exception:
                    continue

            full_idx = no_p + (ask_usd / corridor)
            raw_shares = sh_budget / (no_p + sh_ratio * (ask_usd / corridor))
            lots = max(step_lot, round(round(((raw_shares / corridor) * sh_ratio) / step_lot) * step_lot, 2))
            opt_cost = round(lots * ask_usd, 2)
            fee_est = round(spot * 0.0003 * lots, 2)
            bet_usd = round(max(sh_budget - opt_cost - fee_est, 0), 2)
            if bet_usd < 10.0:
                continue

            shares = bet_usd / no_p
            total_spent = bet_usd + opt_cost + fee_est
            pnl_flat = shares - total_spent
            roi_flat = (pnl_flat / total_spent) * 100.0
            be_price = (strike + total_spent / lots) if c["is_up"] else (strike - total_spent / lots)

            if best_opt is None or roi_flat > best_opt["roi_flat"]:
                best_opt = {
                    "label": f"{o['ex']}: {o['name']} ({USD}{ask_usd:.1f})",
                    "full_idx": full_idx,
                    "lots": lots,
                    "opt_cost": opt_cost,
                    "shares": round(shares, 1),
                    "bet_usd": bet_usd,
                    "pnl_flat": pnl_flat,
                    "roi_flat": roi_flat,
                    "be_price": be_price
                }

        if best_opt:
            shield_rows.append({
                "Актив": f"{asset} ({USD}{spot:,.1f})",
                "Ціль (1–2D)": f"{c['dir']} {USD}{target:,.0f}",
                "Запас": f"{c['dist_pct']:.1f}%",
                "Час": f"{c['hours']:.1f} год.",
                "No (PM)": f"{no_p*100:.1f}¢",
                "Опціон Щита (Біржа)": best_opt["label"],
                "Індекс": f"{best_opt['full_idx']:.3f}",
                "Пропорція": f"{best_opt['shares']} No ({USD}{best_opt['bet_usd']:.1f}) + {best_opt['lots']} лот ({USD}{best_opt['opt_cost']:.1f})",
                "Флет": f"{USD}{best_opt['pnl_flat']:+.2f} ({best_opt['roi_flat']:+.1f}%)",
                "Беззбиток": f"{USD}{best_opt['be_price']:,.0f}",
                "Посилання": c["url"],
                "_roi": best_opt["roi_flat"]
            })

    shield_rows.sort(key=lambda x: x["_roi"], reverse=True)
    for r in shield_rows:
        r.pop("_roi", None)
    return shield_rows, len(candidates)


                "Актив": f"{asset} ({USD}{spot:,.1f})",
                "Ціль (1–2D)": f"{c['dir']} {USD}{target:,.0f}",
                "Запас": f"{c['dist_pct']:.1f}%",
                "Час": f"{c['hours']:.1f} год.",
                "No (PM)": f"{no_p*100:.1f}¢",
                "Опціон Щита (Біржа)": best_opt["label"],
                "Індекс": f"{best_opt['full_idx']:.3f}",
                "Пропорція": f"{best_opt['shares']} No ({USD}{best_opt['bet_usd']:.1f}) + {best_opt['lots']} лот ({USD}{best_opt['opt_cost']:.1f})",
                "Флет": f"+{USD}{best_opt['pnl_flat']:.2f} (+{best_opt['roi_flat']:.1f}%)",
                "Беззбиток": f"{USD}{best_opt['be_price']:,.0f}",
                "Посилання": c["url"]
            })

    return shield_rows

with t11:
    st.markdown(KB_FULL)

with t12:
    st.markdown("#### 🛡️ Сканер Тактичного Щита на 1–2 дні (`54¢ – 87¢` | Bybit + Deribit)")
    st.caption("Автоматично шукає короткі ринки Polymarket (від 3 до 48 год.) із ціною No 54¢–87¢, підбирає частковий опціон на Bybit / Deribit і додає пряме посилання на пул.")

    sc1, sc2, sc3, sc4 = st.columns(4)
    sh_budget = sc1.number_input("Бюджет ($)", min_value=20.0, max_value=2000.0, value=100.0, step=10.0, key="sh_bud")
    sh_min_p = sc2.slider("Мін. No (¢)", 50, 75, 54, key="sh_min") / 100.0
    sh_max_p = sc3.slider("Макс. No (¢)", 76, 92, 87, key="sh_max") / 100.0
    sh_ratio = sc4.slider("Частка опціону (%)", 30, 70, 45, step=5, key="sh_rat") / 100.0

        if st.button("🔍 Знайти 1–2D Тактичний Щит (Bybit + Deribit)", type="primary", use_container_width=True, key="btn_shield_scan"):
        with st.spinner("Скануємо короткі пули Polymarket (до 48 год.) та стакани опціонів Bybit і Deribit..."):
            shield_rows, cand_count = run_tactical_shield_scanner(sh_budget, sh_min_p, sh_max_p, sh_ratio)
            st.caption(f"Знайдено активних 1–2D рівнів Polymarket у вибраному діапазоні цін: **{cand_count}**.")
            if shield_rows:
                st.success(f"Сформовано {len(shield_rows)} конфігурацій Тактичного Щита (відсортовано від найкращого прибутку у флеті):")
                st.dataframe(
                    pd.DataFrame(shield_rows),
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "Посилання": st.column_config.LinkColumn("Пул Polymarket", display_text="🔗 Відкрити")
                    }
                )
            else:
                st.info("Зараз на коротких 1–2D пулах Polymarket немає відкритих рівнів у цьому ціновому коридорі.")

                st.dataframe(
                    pd.DataFrame(shield_rows),
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "Посилання": st.column_config.LinkColumn("Пул Polymarket", display_text="🔗 Відкрити")
                    }
                )
            else:
                st.info("Зараз на 1–2D пулах немає спредів із ROI у флеті > -5.0%. Спробуйте розширити діапазон No до 88¢–90¢.")

    st.divider()
    st.markdown("##### 🧮 Ручний калькулятор Тактичного Щита (для перевірки котирувань Bybit / Deribit)")
    with st.form("manual_shield_form"):
        mc1, mc2, mc3, mc4, mc5, mc6, mc7 = st.columns([0.9, 1.0, 0.9, 1.1, 1.1, 1.0, 1.0])
        m_coin = mc1.selectbox("Актив", ["BTC", "ETH", "SOL"], key="m_sh_c")
        m_bud = mc2.number_input("Бюджет ($)", min_value=10.0, value=90.0, step=10.0, key="m_sh_b")
        m_p = mc3.number_input("Ціна No", min_value=0.40, max_value=0.95, value=0.78, step=0.01, format="%.3f", key="m_sh_p")
        m_t = mc4.number_input("Ціль T", min_value=0.1, value=43000.0, step=10.0, format="%.2f", key="m_sh_t")
        m_k = mc5.number_input("Страйк K", min_value=0.1, value=43500.0, step=10.0, format="%.2f", key="m_sh_k")
        m_ask = mc6.number_input("Ask опц.", min_value=0.01, value=225.0, step=1.0, format="%.2f", key="m_sh_a")
        m_lots = mc7.number_input("Лотів опц.", min_value=0.01, value=0.05, step=0.01, format="%.2f", key="m_sh_l")
        st.form_submit_button("🛡️ Розрахувати сценарії Щита", use_container_width=True)

        m_corridor = abs(m_t - m_k)
        if m_corridor > 0:
            m_sp = spots[m_coin][0]
            m_opt_cost = round(m_lots * m_ask, 2)
            m_fee = round(m_sp * 0.0003 * m_lots, 2)
            m_bet = round(max(m_bud - m_opt_cost - m_fee, 0), 2)
            m_sh = m_bet / m_p
            m_spent = m_bet + m_opt_cost + m_fee
            m_pnl_flat = m_sh - m_spent
            m_pnl_gold = m_sh + (m_lots * m_corridor) - m_spent
            m_be = (m_k + m_spent / m_lots) if m_t > m_k else (m_k - m_spent / m_lots)
            st.info(
                f"**{m_coin} | Індекс: {m_p + m_ask/m_corridor:.3f}** | "
                f"PM: **{m_sh:.1f} No ({USD}{m_bet:.2f})** + Біржа: **{m_lots} лот ({USD}{m_opt_cost:.2f})** | "
                f"🟢 Флет: **{m_pnl_flat:+.2f}$ ({m_pnl_flat/m_spent*100:+.1f}%)** | "
                f"🔥 Золота середина: **{m_pnl_gold:+.2f}$** | "
                f"🛡️ Беззбиток: **{USD}{m_be:,.1f}**"
            )

found_green = (len(top20) > 0) or (len(sp_found) > 0)
if sound_on and found_green:
    play_alert()
