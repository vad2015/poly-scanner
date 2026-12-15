import math, requests
import streamlit as st
from datetime import datetime, timezone, timedelta
from engine import USD, DERIBIT, get_poly_1d, get_iv

def bs_1d_opt(sp, k, iv, hrs, is_call):
    T = max(hrs / 8760.0, 0.0002)
    d1 = (math.log(sp / k) + 0.5 * (iv ** 2) * T) / (iv * math.sqrt(T))
    d2 = d1 - iv * math.sqrt(T)
    n1 = 0.5 * (1.0 + math.erf(d1 / math.sqrt(2.0)))
    n2 = 0.5 * (1.0 + math.erf(d2 / math.sqrt(2.0)))
    return round((sp * n1 - k * n2) if is_call else (k * (1.0 - n2) - sp * (1.0 - n1)), 2)

@st.cache_data(ttl=60, show_spinner="Завантажуємо живу дошку опціонів...")
def fetch_1d_option_board(coin, sp_now):
    now = datetime.now(timezone.utc)
    board = []
    hdrs = {"User-Agent": "Mozilla/5.0"}
    bybit_url = "https://" + "https://bybit.com"
    try:
        r = requests.get(bybit_url, params={"category": "option", "baseCoin": coin}, headers=hdrs, timeout=5).json()
        if r.get("retCode") == 0:
            for it in r["result"]["list"]:
                pts = it["symbol"].split("-")
                ask = float(it.get("ask1Price") or 0)
                if len(pts) == 4 and ask > 0:
                    dl = (datetime.strptime(pts[1], "%d%b%y").replace(tzinfo=timezone.utc) + timedelta(hours=8) - now).total_seconds() / 3600.0
                    if 1.0 <= dl <= 168.0:
                        board.append((dl, pts[3], float(pts[2]), ask, pts[1], "Bybit"))
    except Exception:
        pass

    if not board and coin in ("BTC", "ETH"):
        try:
            r = requests.get(f"{DERIBIT}/get_book_summary_by_currency", params={"currency": coin, "kind": "option"}, headers=hdrs, timeout=12).json()
            for it in r.get("result", []):
                pts = it.get("instrument_name", "").split("-")
                ap, up = float(it.get("ask_price") or 0), float(it.get("underlying_price") or 0)
                if len(pts) == 4 and ap > 0 and up > 0:
                    dl = (datetime.strptime(pts[1], "%d%b%y").replace(tzinfo=timezone.utc) + timedelta(hours=8) - now).total_seconds() / 3600.0
                    if 1.0 <= dl <= 168.0:
                        board.append((dl, pts[3], float(pts[2]), round(ap * up, 2), pts[1], "Deribit"))
        except Exception:
            pass

    if not board:
        iv = get_iv(coin)
        step = 250.0 if coin == "BTC" else 10.0
        t_08 = now.replace(hour=8, minute=0, second=0, microsecond=0)
        if now >= t_08:
            t_08 += timedelta(days=1)
        hrs_left = (t_08 - now).total_seconds() / 3600.0
        exp_lbl = t_08.strftime("%d%b%y").upper()
        base_k = round(sp_now / step) * step
        for m in range(-6, 7):
            k = base_k + m * step
            if k > 0:
                board.append((hrs_left, "P", k, max(0.5, bs_1d_opt(sp_now, k, iv, hrs_left, False)), exp_lbl, "Модель"))
                board.append((hrs_left, "C", k, max(0.5, bs_1d_opt(sp_now, k, iv, hrs_left, True)), exp_lbl, "Модель"))

    min_dl = min(x[0] for x in board)
    near = [x for x in board if abs(x[0] - min_dl) < 2.0]
    return near, near[0][4], near[0][5]

def render_1d_hedge_tab(spots, ts):
    st.markdown("#### ⏱ Авто-сканер 1D-хеджів (Polymarket 19:00 + Жива дошка Bybit / Deribit 10:00 Київ)")
    now_kyiv = datetime.now(timezone.utc) + timedelta(hours=2)
    t_0945 = now_kyiv.replace(hour=9, minute=45, second=0, microsecond=0)
    if now_kyiv >= t_0945:
        t_0945 += timedelta(days=1)
    rem_s = int((t_0945 - now_kyiv).total_seconds())
    st.error(f"⏰ **ОБОВ'ЯЗКОВИЙ ВИХІД ДО 09:45 КИЇВ** (залишилось **{rem_s//3600}г {(rem_s%3600)//60}хв**). О 10:00 опціон експірується — закривайте обидві ноги синхронно о 09:45 ранку!")

    c1, c2, c3 = st.columns([1.1, 1.3, 1.0])
    coin = c1.selectbox("Актив (1D)", ["BTC", "ETH"], key="h1_coin")
    sp_now, ptb_def = spots[coin]
    au, ad = get_poly_1d(coin.lower(), ts)
    auto_up = (sp_now >= ptb_def)
    side = c2.selectbox("Напрямок (автовибір за спотом)", ["UP (+ Put страховка)", "DOWN (+ Call страховка)"], index=0 if auto_up else 1)
    budget = c3.number_input("Бюджет угоди ($)", min_value=10.0, value=100.0, step=10.0, key="h1_bud")

    is_up = "UP" in side
    need_t = "P" if is_up else "C"
    opt_nm = "Put" if is_up else "Call"
    board, exp_code, src_nm = fetch_1d_option_board(coin, sp_now)
    filt = sorted([x for x in board if x[1] == need_t and 0.93 * sp_now <= x[2] <= 1.07 * sp_now], key=lambda x: x[2])

    p_ask = float((au if is_up else ad) or 0.65)
    best_opt = min(filt, key=lambda x: abs(x[2] - ptb_def))
    opts_lbl = [f"{opt_nm} {USD}{x[2]:,.0f} — Ask {USD}{x[3]:,.2f} ({x[5]} {x[4]})" for x in filt]
    sel_ix = st.selectbox("Жива дошка опціонів (автопідбір найближчого до PtB страйку):", range(len(filt)), index=filt.index(best_opt), format_func=lambda i: opts_lbl[i])
    _, _, strike, opt_ask, exp_code, src_nm = filt[sel_ix]

    corr = (strike - ptb_def) if is_up else (ptb_def - strike)
    step = 0.01 if coin == "BTC" else 0.1
    shock_p = round(ptb_def * (0.975 if is_up else 1.025), 2)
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
        rows_md.append(f"| **{title}** | **{lots} {opt_nm} {USD}{strike:,.0f}** ({USD}{opt_usd:.2f} + ком. {USD}{fee:.2f}) | **{USD}{bet_usd:.2f}** ({shares:.1f} акц.) | **{pnl_win:+.2f}{USD}** | **{pnl_shock:+.2f}{USD}** *(при {USD}{shock_p:,.0f})* |")

    st.markdown(f"| Профіль захисту | Нога біржі ({src_nm} {exp_code}, 10:00 Київ) | Нога Polymarket ({p_ask*100:.0f}¢) | Прогноз збувся | Різкий розворот 2.5% |\n|---|---|---|---|---|\n" + "\n".join(rows_md))

    dist_pct = (sp_now - ptb_def) / ptb_def * 100
    dir_txt = "Up" if is_up else "Down"
    zone_txt = "входить в оптимальну зону 50¢–72¢" if 0.50 <= p_ask <= 0.72 else ("задорога (> 80¢, вузький коридор)" if p_ask > 0.80 else "поза зоною 50¢–72¢")
    if corr > 0:
        idx = p_ask + (opt_ask / corr)
        corr_txt = f"Страйк **{opt_nm} {USD}{strike:,.0f}** (Ask **{USD}{opt_ask:.2f}** на {src_nm} `{exp_code}`) перекриває ціль {USD}{ptb_def:,.2f} із запасом **{USD}{corr:.2f}** (**Індекс = {idx:.4f}**)."
    else:
        corr_txt = f"Страйк **{opt_nm} {USD}{strike:,.0f}** (Ask **{USD}{opt_ask:.2f}** на {src_nm} `{exp_code}`) стоїть далі за ціль {USD}{ptb_def:,.2f} (мертва зона **{USD}{abs(corr):.2f}**)."

    a, b = res_list[0], res_list[1]
    st.markdown(f"""---
### 📋 Автоматичний розбір та висновок аналітика
* **Ринок Polymarket:** *{coin} Up or Down Daily* (`Price to Beat`: **{USD}{ptb_def:,.2f}**, спот **{USD}{sp_now:,.2f}**, відхилення `{dist_pct:+.2f}%`). Ставка **`{dir_txt}` = {p_ask*100:.0f}¢ ({USD}{p_ask:.3f})** — {zone_txt}.
* **Синхронізація часу:** експірація опціону `{exp_code}` відбувається о **10:00 за Києвом** (за 9 годин до закриття Polymarket о 19:00). **Обов’язково закрийте обидві ноги одночасно о 09:45 за Києвом.**
* **Розрахунок під бюджет {USD}{budget:.0f}:** {corr_txt}
  * **Варіант А (Тактичний):** **{a[0]} лоти {opt_nm} {USD}{strike:,.0f}** (`{USD}{a[1]:.2f}`) + **{USD}{a[3]:.2f}** (`{a[4]:.1f}` акцій `{dir_txt}`) -> при успіху **{a[5]:+.2f}{USD}** (`{a[5]/budget*100:+.1f}%`), при розвороті на 2.5% **{a[6]:+.2f}{USD}**.
  * **Варіант Б (Посилений):** **{b[0]} лоти {opt_nm} {USD}{strike:,.0f}** (`{USD}{b[1]:.2f}`) + **{USD}{b[3]:.2f}** (`{b[4]:.1f}` акцій `{dir_txt}`) -> при успіху **{b[5]:+.2f}{USD}** (`{b[5]/budget*100:+.1f}%`), при розвороті на 2.5% **{b[6]:+.2f}{USD}**.
* *(Висновок: оптимальним є **Профіль А**, який залишає **{a[5]:+.2f}{USD}** прибутку за трендом і обрізає основний збиток при різкому розвороті ринку).*""")
