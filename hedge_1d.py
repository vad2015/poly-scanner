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
    step = {"BTC": 0.01, "ETH": 0.1, "SOL": 1.0}[coin]
    shock_p = round(target * (0.975 if is_up else 1.025), 2)
    intr_shock = max(strike - shock_p, 0.0) if is_up else max(shock_p - strike, 0.0)

    rows_md, res_list = [], []
    for title, pct in [("А) Тактичний (~15% в опціон)", 0.15), ("Б) Посилений захист (~30% в опціон)", 0.30)]:
        raw_lots = (budget * pct) / opt_ask
        lots = max(step, round(round(raw_lots / step) * step, 2))
        opt_usd = round(lots * opt_ask, 2)
        fee = min(round(sp_now * 0.0003 * lots, 2), round(opt_usd * 0.125, 2))
        bet_usd = round(max(budget - opt_usd - fee, 0.0), 2)
        shares = bet_usd / p_ask
        pnl_win = round(shares - budget, 2)
        pnl_shock = round((lots * intr_shock) - budget, 2)
        res_list.append((lots, opt_usd, fee, bet_usd, shares, pnl_win, pnl_shock))
        rows_md.append(f"| **{title}** | **{lots} {opt_nm}** ({USD}{opt_usd:.2f} + ком. {USD}{fee:.2f}) | **{USD}{bet_usd:.2f}** ({shares:.1f} акц.) | **{pnl_win:+.2f}{USD}** | **{pnl_shock:+.2f}{USD}** *(при {USD}{shock_p:,.0f})* |")

    st.markdown(f"| Профіль захисту | Нога Bybit (10:00 Київ) | Нога Polymarket ({p_ask*100:.0f}¢) | Прогноз збувся | Різкий розворот 2.5% |\n|---|---|---|---|---|\n" + "\n".join(rows_md))

    dist_pct = (sp_now - target) / target * 100
    dir_txt, shock_nm = ("Up", "дамп") if is_up else ("Down", "памп")
    zone_txt = "входить в оптимальну зону 50¢–72¢" if 0.50 <= p_ask <= 0.72 else ("задорога (> 80¢, вузький коридор)" if p_ask > 0.80 else "поза зоною 50¢–72¢")
    if corr > 0:
        idx = p_ask + (opt_ask / corr)
        corr_txt = f"Страйк **{opt_nm} {USD}{strike:,.2f}** (Ask = {USD}{opt_ask:.2f}) перекриває цільовий рівень {USD}{target:,.2f} із запасом у **{USD}{corr:.2f}** (Індекс = **{idx:.4f}**)."
    else:
        corr_txt = f"Страйк **{opt_nm} {USD}{strike:,.2f}** (Ask = {USD}{opt_ask:.2f}) стоїть далі за цільовий рівень {USD}{target:,.2f} (мертва зона **{USD}{abs(corr):.2f}**)."

    a, b = res_list[0], res_list[1]
    report_md = f"""---
### 📋 Автоматичний розбір та висновок аналітика

**1. Вхідні дані та перевірка фільтрів**
* **Ринок Polymarket:** *{coin} Up or Down Daily* (`Price to Beat`: **{USD}{target:,.2f}**, закриття о **19:00 за Києвом**).
* **Поточна ціна та спот:** спот **{USD}{sp_now:,.2f}** (`{dist_pct:+.2f}%` від рівня старту), ставка **`{dir_txt}` = {p_ask*100:.0f}¢ ({USD}{p_ask:.3f})** — {zone_txt}, спред стакана `{spread_c:.1f}¢`.
* **Критичне попередження щодо часу (10:00 Київ vs 19:00 Київ):** експірація 1D-опціону на Bybit відбувається о **10:00 за Києвом** (за 9 годин до розрахунку Polymarket о 19:00). **Обов’язково закрийте обидві ноги одночасно о 09:45 за Києвом** або візьміть опціон на наступний день для захисту до вечора.

**2. Розрахунок пропорцій під бюджет {USD}{budget:.0f} (крок {step} {coin}, комісія Bybit)**
* {corr_txt}
* **Варіант А (Тактичний):** **{a[0]} лоти {opt_nm} {USD}{strike:,.2f}** (`{USD}{a[1]:.2f}` + ком. `{USD}{a[2]:.2f}`) + **{USD}{a[3]:.2f}** (`{a[4]:.1f}` акцій `{dir_txt}`) -> при успіху **{a[5]:+.2f}{USD}** (`{a[5]/budget*100:+.1f}%`), при розвороті на 2.5% (`{USD}{shock_p:,.0f}`) **{a[6]:+.2f}{USD}**.
* **Варіант Б (Посилений):** **{b[0]} лоти {opt_nm} {USD}{strike:,.2f}** (`{USD}{b[1]:.2f}` + ком. `{USD}{b[2]:.2f}`) + **{USD}{b[3]:.2f}** (`{b[4]:.1f}` акцій `{dir_txt}`) -> при успіху **{b[5]:+.2f}{USD}** (`{b[5]/budget*100:+.1f}%`), при розвороті на 2.5% **{b[6]:+.2f}{USD}**.
* *(Висновок: оптимальним є **Профіль А**, який залишає **{a[5]:+.2f}{USD}** прибутку за трендом і обрізає основний збиток при різкому розвороті ринку).*"""
    st.markdown(report_md)
