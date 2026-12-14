import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime, timezone, timedelta
from engine import *

st.set_page_config(page_title="Polymarket EV Scanner", page_icon="📊", layout="wide")

if "overrides" not in st.session_state:
    st.session_state.overrides = {}

def play_alert():
    components.html("""<script>
    try {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(587.33, ctx.currentTime);
        osc.frequency.setValueAtTime(880.00, ctx.currentTime + 0.12);
        gain.gain.setValueAtTime(0.15, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.45);
        osc.connect(gain); gain.connect(ctx.destination);
        osc.start(); osc.stop(ctx.currentTime + 0.45);
    } catch(e) {}
    </script>""", height=0)

ts, ms, hrs = get_win()
iv_b, iv_e = get_iv("BTC"), get_iv("ETH")
kyiv = (datetime.now(timezone.utc) + timedelta(hours=2)).strftime("%H:%M:%S")
spots = {c[1]: get_spot(c[2], ms) for c in COINS}

c1, c2, c3, c4 = st.columns([3.2, 1.1, 0.9, 1.1])
with c1:
    st.markdown(f"### 📊 Polymarket EV Scanner ({kyiv} Київ)")
    st.caption(f"До закриття 1D (19:00): **{int(hrs)}г {int((hrs-int(hrs))*60)}хв** | Deribit DVOL: BTC **{iv_b*100:.1f}%**, ETH **{iv_e*100:.1f}%**")
with c2:
    bank = st.number_input("Депозит ($)", min_value=5.0, max_value=100000.0, value=float(BANKROLL), step=5.0)
with c3:
    sound_on = st.toggle("🔔 Звук", value=True)
with c4:
    st.write("")
    if st.button("🔄 Оновити", use_container_width=True):
        st.rerun()

t1, t2, t3, t4 = st.tabs(["⚡ Сьогодні (1D)", "📆 Дні / Тиждень", "🗓 Місяць", "🏛 Рік"])
found_green = False

with t1:
    with st.expander("🛠 Ручна корекція стакана або PtB"):
        col1, col2, col3, col4, col5 = st.columns([1.2, 1.5, 1.5, 1, 1])
        sym = col1.selectbox("Монета", [c[1] for c in COINS])
        key = col2.selectbox("Параметр", ["up", "down", "ptb"], format_func=lambda x: {"up": "UP Ask (¢)", "down": "DOWN Ask (¢)", "ptb": "PtB ($)"}[x])
        val = col3.text_input("Значення", placeholder="Напр. 27 або 47310.50")
        if col4.button("ОК", use_container_width=True) and val:
            try:
                v = float(val.replace(",", "."))
                if key == "ptb":
                    st.session_state.overrides.setdefault(sym, {})["ptb"] = v
                else:
                    p = v / 100.0 if v > 1 else v
                    st.session_state.overrides.setdefault(sym, {})[key] = p
                    st.session_state.overrides[sym]["down" if key == "up" else "up"] = round(1.0 - p, 2)
                st.rerun()
            except ValueError:
                st.error("Невірне число")
        if col5.button("Скинути", use_container_width=True):
            st.session_state.overrides.clear()
            st.rerun()

    rows, top = [], []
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
            if a is None:
                ac, mc, ec, oc = "Немає даних", f"{p*100:.1f}%", "-", "Уточніть ціну"
            else:
                ed, ev = p - a, (p / a) - 1.0
                sh, usd = calc_kelly(p, a, alt, bank)
                ac, mc = f"${a:.3f} ({a*100:.0f}%)", f"{p*100:.1f}%"
                clr = "#059669" if ed >= MIN_EDGE else "#dc2626"
                ec = f'<span style="color:{clr};font-weight:bold">Edge {ed*100:+.1f}% / EV {ev*100:+.1f}%</span>'
                oracle_mismatch = ("ptb" not in ov) and (abs(dist) > 0.0045) and (0.45 <= a <= 0.55)
                if oracle_mismatch:
                    oc = '<span style="color:#d97706;font-weight:bold">⚠️ Звір PtB на Polymarket</span>'
                elif abs(dist) < MIN_DIST:
                    oc = f"Пропуск (запас {abs(dist)*100:.2f}% < 0.3%)"
                elif ed < MIN_EDGE:
                    oc = "Пропуск (Edge < +4%)"
                elif sh >= 1:
                    bg, found_green = "background:#ecfdf5", True
                    oc = f'<b style="color:#059669">BUY ${usd:.2f}</b> ({sh} акц., макс ${p-0.04:.2f})'
                    top.append((ev, f"**{sym} {side}** по ${a:.2f} ({sh} акц. / ${usd:.2f}, EV {ev*100:+.1f}%)"))
                else:
                    oc = "Пропуск (малий обсяг)"
            rows.append(f'<tr style="{bg}"><td>{nm}</td><td><b>{side}</b></td><td>${ptb:,.4f} vs ${sp:,.4f} ({dist*100:+.2f}%)</td><td>{ac}</td><td>{mc}</td><td>{ec}</td><td>{oc}</td></tr>')

    st.markdown(f'<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#111827;color:#fff"><th style="padding:7px">Актив</th><th>Напрямок</th><th>PtB vs Спот</th><th>Polymarket</th><th>Deribit</th><th>Edge / EV</th><th>Ордер ¼ Келлі (${bank:.0f})</th></tr></thead><tbody>{"".join(rows)}</tbody></table>', unsafe_allow_html=True)
    st.success("**🎯 Вердикт:** " + ("; ".join([x for _, x in sorted(top, reverse=True)[:3]]) if top else "Сильних перекосів зараз немає — тримаємо кеш."))

for tab_obj, mode in [(t2, "wk"), (t3, "mo"), (t4, "yr")]:
    with tab_obj:
        r_lt, t_lt = scan_lt(spots, iv_b, iv_e, mode, bank)
        if not r_lt:
            st.info("На цьому горизонті активних пулів зараз не знайдено.")
        else:
            if t_lt: found_green = True
            st.markdown(f'<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#111827;color:#fff"><th style="padding:7px">Подія та дата</th><th>Рівень</th><th>Контракт</th><th>Polymarket</th><th>Модель</th><th>Edge / EV</th><th>Ордер ¼ Келлі (${bank:.0f})</th></tr></thead><tbody>{"".join(r_lt)}</tbody></table>', unsafe_allow_html=True)
            if t_lt:
                st.success("**🎯 Топ-угоди:** " + "; ".join([x for _, x in sorted(t_lt, reverse=True)[:3]]))

if sound_on and found_green:
    play_alert()
