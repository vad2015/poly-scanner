import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime, timezone, timedelta
from lt_scan import *
from arb_scan import *
from top_view import *
from spread_scan import *
from kb_data import *

st.set_page_config(page_title="Polymarket EV & Hedge Scanner", page_icon="📊", layout="wide")
if "overrides" not in st.session_state: st.session_state.overrides = {}

def play_alert():
    components.html("<script>try{const c=new(window.AudioContext||window.webkitAudioContext)(),o=c.createOscillator(),g=c.createGain();o.type='sine';o.frequency.setValueAtTime(587.33,c.currentTime);o.frequency.setValueAtTime(880,c.currentTime+0.12);g.gain.setValueAtTime(0.15,c.currentTime);g.gain.exponentialRampToValueAtTime(0.001,c.currentTime+0.45);o.connect(g);g.connect(c.destination);o.start();o.stop(c.currentTime+0.45)}catch(e){}</script>", height=0)

ts, ms, hrs = get_win()
iv_b, iv_e = get_iv("BTC"), get_iv("ETH")
kyiv = (datetime.now(timezone.utc) + timedelta(hours=2)).strftime("%H:%M:%S")
spots = {c[1]: get_spot(c[2], ms) for c in COINS}

c1, c2, c3, c4 = st.columns([3.2, 1.1, 0.9, 1.1])
c1.markdown(f"### 📊 Polymarket EV & Hedge Scanner ({kyiv} Київ)")
c1.caption(f"До закриття 1D (19:00): **{int(hrs)}г {int((hrs-int(hrs))*60)}хв** | Deribit DVOL: BTC **{iv_b*100:.1f}%**, ETH **{iv_e*100:.1f}%**")
bank = c2.number_input("Депозит (USD)", min_value=5.0, max_value=100000.0, value=150.0, step=5.0)
sound_on = c3.toggle("🔔 Звук", value=True)
c4.write("")
@st.cache_data(ttl=90, show_spinner="Скануємо ринки...")
def load_all_scans(spots_in, iv_b_in, iv_e_in, bank_in):
    rw, _ = scan_lt(spots_in, iv_b_in, iv_e_in, "wk", bank_in)
    rm, _ = scan_lt(spots_in, iv_b_in, iv_e_in, "mo", bank_in)
    ry, _ = scan_lt(spots_in, iv_b_in, iv_e_in, "yr", bank_in)
    al = scan_arb_pairs(spots_in, iv_b_in, iv_e_in)
    sf, sn = scan_call_spreads(spots_in, max(bank_in, 100.0))
    return rw, rm, ry, al, sf, sn

if c4.button("🔄 Оновити", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

r_wk, r_mo, r_yr, arb_list, sp_found, sp_near = load_all_scans(spots, iv_b, iv_e, bank)
top20 = collect_top20(spots, iv_b, iv_e, ts, hrs, bank, r_wk, r_mo, r_yr, arb_list)


t0, t1, t2, t3, t4, t5, t6, t7, t8 = st.tabs(["🏆 Топ-20 Угод", "⚡ Сьогодні (1D)", "📆 Тиждень", "🗓 Місяць", "🏛 Рік", "☀️ Скринер Вилок", "⚖️ Спред-Арбітраж", "🛡 Калькулятор", "📖 База знань"])
found_green = (len(top20) > 0) or (len(sp_found) > 0)

with t0:
    st.caption("Зведений рейтинг найкращих можливостей з усіх горизонтів (клікніть по назві події, щоб відкрити пул на Polymarket):")
    if not top20: st.info("Зараз сильних перекосів з Edge >= +4% не знайдено — перевірте ручні корекції у вкладці 1D.")
    else:
        t_rows = "".join([f'<tr style="background:#f0fdf4"><td><b>{i+1}.</b> {x[1]}</td><td><a href="{x[7]}" target="_blank">{x[2]}</a></td><td>{x[3]}</td><td><b style="color:#059669">{x[4]}</b></td><td><b>{x[5]}</b></td><td style="font-size:12px;color:#374151">{x[6]}</td></tr>' for i, x in enumerate(top20)])
        st.markdown(f'<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#111827;color:#fff"><th style="padding:7px">Горизонт</th><th>Подія (посилання)</th><th>Ціна</th><th>Перевага / Індекс</th><th>Рекомендація</th><th>Короткий опис угоди</th></tr></thead><tbody>{t_rows}</tbody></table>', unsafe_allow_html=True)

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
    st.caption(f"Пошук безризикових зв'язок Bull / Bear Call Spread (Deribit) + живий стакан CLOB (Polymarket) на бюджет {USD}{max(bank,100):.0f}:")
    all_sp = sp_found + sp_near
    if not all_sp: st.info("Зараз чистих спред-вилок із ROI ≥ -5% не знайдено (великий спред у стаканах Deribit).")
    else:
        for item in all_sp[:5]:
            if item[0] > 0: st.success(item[8] + f"\n🔗 {item[9]}")
            else: st.warning(item[8] + f"\n🔗 {item[9]}")

with t7:
    hc1, hc2, hc3, hc4, hc5 = st.columns(5)
    h_coin = hc1.selectbox("Актив", [c[1] for c in COINS])
    h_budget = hc2.number_input("Бюджет угоди", min_value=10.0, value=100.0, step=10.0)
    h_p = hc3.number_input("Ціна No / Yes", min_value=0.01, max_value=0.99, value=0.91, step=0.01, format="%.3f")
    h_t = hc4.number_input("Ціль Polymarket T", min_value=0.1, value=60000.0 if h_coin=="BTC" else (2000.0 if h_coin=="ETH" else 80.0), step=1.0)
    h_k = hc5.number_input("Страйк біржі K", min_value=0.1, value=55000.0 if h_coin=="BTC" else (1850.0 if h_coin=="ETH" else 71.0), step=1.0)
    hc6, _ = st.columns([1, 3])
    h_ask = hc6.number_input("Ask опціону", min_value=0.01, value=380.0 if h_coin=="BTC" else (12.0 if h_coin=="ETH" else 0.70), step=0.1)
    corridor = abs(h_t - h_k)
    step_lot = {"BTC": 0.01, "ETH": 0.1, "SOL": 1.0, "XRP": 10.0, "BNB": 0.1, "DOGE": 100.0, "HYPE": 1.0}[h_coin]
    sp_now = spots[h_coin][0]
    if corridor > 0:
        idx = h_p + (h_ask / corridor)
        exact_c = (h_budget / idx) / corridor
        lots_up = max(step_lot, round((int(exact_c / step_lot) + (1 if exact_c % step_lot > 0 else 0)) * step_lot, 2))
        opt_cost, bet_usd = round(lots_up * h_ask, 2), round(max(h_budget - round(lots_up * h_ask, 2), 0), 2)
        shares_no, fee_bybit = bet_usd / h_p, round(sp_now * 0.0003 * lots_up, 2)
        st.info(f"**Індекс = {idx:.4f}** | Коридор: **{USD}{corridor:,.2f}** | Нога біржі: **{lots_up} лотів ({USD}{opt_cost:.2f})** | Нога Polymarket: **{USD}{bet_usd:.2f} ({shares_no:.1f} акцій)** | Флет: **{shares_no - h_budget - fee_bybit:+.2f}** | Пробій: **{(lots_up * corridor) - h_budget - fee_bybit:+.2f}**")

with t8:
                        st.markdown(f'<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#111827;color:#fff"><th style="padding:7px">Ціль Polymarket (посилання)</th><th>Ставка</th><th>Опціон</th><th>Ask (Джерело)</th><th>Індекс</th></tr></thead><tbody>{a_rows}</tbody></table>', unsafe_allow_html=True)

with t6:
    st.caption(f"Пошук безризикових зв'язок Bull / Bear Call Spread (Deribit) + живий стакан CLOB (Polymarket) на бюджет {USD}{max(bank,100):.0f}:")
    all_sp = sp_found + sp_near
    if not all_sp: st.info("Зараз чистих спред-вилок із ROI ≥ -5% не знайдено (великий спред у стаканах Deribit).")
    else:
        for item in all_sp[:5]:
            if item[0] > 0: st.success(item[8] + f"\n🔗 {item[9]}")
            else: st.warning(item[8] + f"\n🔗 {item[9]}")

with t7:
    hc1, hc2, hc3, hc4, hc5 = st.columns(5)
    h_coin = hc1.selectbox("Актив", [c[1] for c in COINS])
    h_budget = hc2.number_input("Бюджет угоди", min_value=10.0, value=100.0, step=10.0)
    h_p = hc3.number_input("Ціна No / Yes", min_value=0.01, max_value=0.99, value=0.91, step=0.01, format="%.3f")
    h_t = hc4.number_input("Ціль Polymarket T", min_value=0.1, value=60000.0 if h_coin=="BTC" else (2000.0 if h_coin=="ETH" else 80.0), step=1.0)
    h_k = hc5.number_input("Страйк біржі K", min_value=0.1, value=55000.0 if h_coin=="BTC" else (1850.0 if h_coin=="ETH" else 71.0), step=1.0)
    hc6, _ = st.columns([1, 3])
    h_ask = hc6.number_input("Ask опціону", min_value=0.01, value=380.0 if h_coin=="BTC" else (12.0 if h_coin=="ETH" else 0.70), step=0.1)
    corridor = abs(h_t - h_k)
    step_lot = {"BTC": 0.01, "ETH": 0.1, "SOL": 1.0, "XRP": 10.0, "BNB": 0.1, "DOGE": 100.0, "HYPE": 1.0}[h_coin]
    sp_now = spots[h_coin][0]
    if corridor > 0:
        idx = h_p + (h_ask / corridor)
        exact_c = (h_budget / idx) / corridor
        lots_up = max(step_lot, round((int(exact_c / step_lot) + (1 if exact_c % step_lot > 0 else 0)) * step_lot, 2))
        opt_cost, bet_usd = round(lots_up * h_ask, 2), round(max(h_budget - round(lots_up * h_ask, 2), 0), 2)
        shares_no, fee_bybit = bet_usd / h_p, round(sp_now * 0.0003 * lots_up, 2)
        st.info(f"**Індекс = {idx:.4f}** | Коридор: **{USD}{corridor:,.2f}** | Нога біржі: **{lots_up} лотів ({USD}{opt_cost:.2f})** | Нога Polymarket: **{USD}{bet_usd:.2f} ({shares_no:.1f} акцій)** | Флет: **{shares_no - h_budget - fee_bybit:+.2f}** | Пробій: **{(lots_up * corridor) - h_budget - fee_bybit:+.2f}**")

with t8:
    st.markdown(KB_FULL)

if sound_on and found_green: play_alert()
