import streamlit as st
from datetime import datetime, timezone, timedelta
from engine import *

def render_1d_hedge_tab(spots, ts):
    st.markdown("#### ⏱ 1D-Хедж + Індекс & Таймер 09:45 (Polymarket 19:00 vs Bybit 10:00 Київ)")
    now_kyiv = datetime.now(timezone.utc) + timedelta(hours=2)
    t_0945 = now_kyiv.replace(hour=9, minute=45, second=0, microsecond=0)
    if now_kyiv >= t_0945: t_0945 += timedelta(days=1)
    rem_s = int((t_0945 - now_kyiv).total_seconds())
    st.error(f"⏰ **ОБОВ'ЯЗКОВИЙ ВИХІД ДО 09:45 КИЇВ** (залишилось **{rem_s//3600}г {(rem_s%3600)//60}хв**). О 10:00 опціон Bybit експірується — закривайте обидві ноги синхронно о 09:45 ранку, щоб не залишити ставку Polymarket без захисту до 19:00!")

    c1, c2, c3, c4 = st.columns([1.2, 1.2, 1.0, 1.0])
    coin = c1.selectbox("Актив (1D)", ["BTC", "ETH", "SOL"], key="h1_coin")
    side = c2.selectbox("Напрямок Polymarket", ["UP (+ Put на Bybit)", "DOWN (+ Call на Bybit)"])
    budget = c3.number_input("Бюджет угоди ($)", min_value=10.0, value=100.0, step=10.0, key="h1_bud")
    opt_ask = c4.number_input("Ask опціону Bybit ($)", min_value=0.05, value=250.0 if coin=="BTC" else (7.5 if coin=="ETH" else 0.50), step=0.1)

    sp_now, ptb_def = spots[coin]
    au, ad = get_poly_1d(coin.lower(), ts)
    is_up = "UP" in side
    raw_p = float((au if is_up else ad) or 0.68)
    def_p = min(max(raw_p, 0.05), 0.95)

    c5, c6, c7, c8 = st.columns(4)
    p_ask = c5.number_input("Ціна ставки Ask ($)", min_value=0.01, max_value=0.99, value=def_p, step=0.01, format="%.3f")
    p_opp = c6.number_input("Протилежна ціна ($)", min_value=0.01, max_value=0.99, value=round(1.0 - def_p, 3), step=0.01, format="%.3f")
    target = c7.number_input("Price to Beat / Target ($)", min_value=0.1, value=float(round(ptb_def, 2)), step=1.0)
    strike = c8.number_input("Страйк Bybit K ($)", min_value=0.1, value=float(round(sp_now, 0)), step=1.0)

    spread_c = ((p_ask + p_opp) - 1.0) * 100
    corr = (strike - target) if is_up else (target - strike)
    opt_nm = "Put" if is_up else "Call"

    if corr > 0:
        idx = p_ask + (opt_ask / corr)
        st.info(f"📐 **Коридор перекриття:** `{USD}{corr:,.2f}` (без мертвої зони) | **Індекс вигідності:** **`{idx:.4f}`** {'✅ (Чиста вилка < 0.995!)' if idx < 0.995 else '⚠️ (> 0.995 — використовуємо тактичний хедж до 09:45)'}")
    else:
        dead_z = abs(corr)
        idx_eff = p_ask + (opt_ask / max(sp_now * 0.015, 1.0))
        st.warning(f"⚠️ **Мертва зона між PtB та страйком:** `{USD}{dead_z:,.2f}` (страйк {opt_nm} стоїть далі за PtB). Формальний індекс без перекриття не сходиться — заходимо лише тактично із закриттям о **09:45 Київ**.")

    if spread_c > 2.0:
        st.warning(f"Спред стакана Polymarket **{spread_c:.1f}¢ (> 2¢)** — виставляйте тільки лімітний ордер!")

    step = {"BTC": 0.01, "ETH": 0.1, "SOL": 1.0}[coin]
    shock_p = round(target * (0.975 if is_up else 1.025), 2)
    intr_shock = max(strike - shock_p, 0.0) if is_up else max(shock_p - strike, 0.0)

    rows_md = []
    for title, pct in [("А) Тактичний (~15% в опціон)", 0.15), ("Б) Посилений (~30% в опціон)", 0.30), ("В) Повний щит (~45% в опціон)", 0.45)]:
        raw_lots = (budget * pct) / opt_ask
        lots = max(step, round(round(raw_lots / step) * step, 2))
        opt_usd = round(lots * opt_ask, 2)
        fee = min(round(sp_now * 0.0003 * lots, 2), round(opt_usd * 0.125, 2))
        bet_usd = round(max(budget - opt_usd - fee, 0.0), 2)
        shares = bet_usd / p_ask
        pnl_win = round(shares - budget, 2)
        pnl_shock = round((lots * intr_shock) - budget, 2)
        rows_md.append(f"| **{title}** | **{lots} {opt_nm}** ({USD}{opt_usd:.2f} + ком. {USD}{fee:.2f}) | **{USD}{bet_usd:.2f}** ({shares:.1f} акц.) | **{pnl_win:+.2f}{USD}** | **{pnl_shock:+.2f}{USD}** *(при {USD}{shock_p:,.0f})* |")

    st.markdown(f"| Профіль захисту | Нога Bybit (10:00 Київ) | Нога Polymarket ({p_ask*100:.0f}¢) | Прогноз збувся | Різкий розворот 2.5% |\n|---|---|---|---|---|\n" + "\n".join(rows_md))
