import streamlit as st
from engine import *

def render_1d_hedge_tab(spots, ts):
    st.markdown("#### ⏱ Калькулятор короткострокових 1D-хеджів (Polymarket / Outcome.xyz + Bybit 10:00 Київ)")
    c1, c2, c3, c4 = st.columns([1.2, 1.3, 1.0, 1.0])
    plat = c1.selectbox("Платформа", ["Polymarket (19:00 Київ)", "Outcome.xyz (08:00 Київ)"])
    coin = c2.selectbox("Актив (1D)", ["BTC", "ETH", "SOL"], key="h1_coin")
    side = c3.selectbox("Напрямок ставки", ["UP (беремо + Put)", "DOWN (беремо + Call)"])
    budget = c4.number_input("Бюджет угоди (USD)", min_value=10.0, value=100.0, step=10.0, key="h1_bud")

    sp_now, ptb_def = spots[coin]
    au, ad = get_poly_1d(coin.lower(), ts)
    raw_p = float((au if "UP" in side else ad) or 0.60)
    def_p = min(max(raw_p, 0.05), 0.95)

    c5, c6, c7, c8 = st.columns(4)
    p_ask = c5.number_input("Ціна ставки Ask ($)", min_value=0.01, max_value=0.99, value=def_p, step=0.01, format="%.3f")
    p_opp = c6.number_input("Протилежна ціна ($)", min_value=0.01, max_value=0.99, value=round(1.0 - def_p, 3), step=0.01, format="%.3f")
    target = c7.number_input("Target / PtB ($)", min_value=0.1, value=float(round(ptb_def, 2)), step=1.0)
    strike = c8.number_input("Страйк Bybit K ($)", min_value=0.1, value=float(round(sp_now, 0)), step=1.0)

    c9, _ = st.columns([1, 3])
    opt_ask = c9.number_input("Ask опціону Bybit ($)", min_value=0.05, value=15.0 if coin=="BTC" else (2.5 if coin=="ETH" else 0.40), step=0.1)

    spread_c = ((p_ask + p_opp) - 1.0) * 100
    if "Outcome" in plat:
        st.info("🕒 **Синхронізація Outcome.xyz:** розрахунок о **08:00 Київ**, експірація Bybit о **10:00 Київ**. О **08:05 ранку** закрийте опціон вручну, забравши 2 години залишкової вартості (Theta).")
    else:
        st.warning("🕒 **Синхронізація Polymarket:** розрахунок о **19:00 Київ**. Обов'язково беріть опціон на **наступний ранок (10:00 Київ)**, щоб не залишитися без захисту вдень, або фіксуйте обидві ноги о 10:00 ранку.")

    warns = []
    if spread_c > 2.0: warns.append(f"Спред стакана **{spread_c:.1f}¢ (> 2¢)** — заходьте лише лімітним ордером!")
    if p_ask > 0.80: warns.append(f"Фаворит задорогий (**{p_ask*100:.0f}¢ > 80¢**) — повний хедж не сходиться через вузький коридор.")
    elif not (0.50 <= p_ask <= 0.72): warns.append(f"Ціна **{p_ask*100:.0f}¢** поза оптимальною зоною (50¢–72¢).")
    if warns: st.error("⚠️ " + " | ".join(warns))

    step = {"BTC": 0.01, "ETH": 0.1, "SOL": 1.0}[coin]
    is_up = "UP" in side
    opt_nm = "Put" if is_up else "Call"
    shock_p = round(target * (0.975 if is_up else 1.025), 2)
    intr_shock = max(strike - shock_p, 0.0) if is_up else max(shock_p - strike, 0.0)

    rows_md = []
    for title, pct in [("А) Тактичний (~15% в опціон)", 0.15), ("Б) Посилений захист (~30% в опціон)", 0.30)]:
        raw_lots = (budget * pct) / opt_ask
        lots = max(step, round(round(raw_lots / step) * step, 2))
        opt_usd = round(lots * opt_ask, 2)
        fee = round(sp_now * 0.0003 * lots, 2)
        bet_usd = round(max(budget - opt_usd - fee, 0.0), 2)
        shares = bet_usd / p_ask
        pnl_win = round(shares - budget, 2)
        pnl_loss_shock = round((lots * intr_shock) - budget, 2)
        rows_md.append(f"| **{title}** | **{lots} {opt_nm}** ({USD}{opt_usd:.2f} + ком. {USD}{fee:.2f}) | **{USD}{bet_usd:.2f}** ({shares:.1f} акц.) | **{pnl_win:+.2f}{USD}** | **{pnl_loss_shock:+.2f}{USD}** *(при {USD}{shock_p:,.0f})* |")

    st.markdown(f"| Профіль захисту | Нога Bybit (10:00 Київ) | Нога Ставки ({p_ask*100:.0f}¢) | Прогноз збувся | Різкий відкат на 2.5% |\n|---|---|---|---|---|\n" + "\n".join(rows_md))
