import json, time, requests
import streamlit as st
from datetime import datetime, timezone
from engine import *

def fetch_tf_stats(pair, interval, limit):
    try:
        kl = requests.get(f"{BINANCE}/klines?symbol={pair}&interval={interval}&limit={limit+1}", timeout=6).json()
        if not isinstance(kl, list) or len(kl) < 5: return None
        closed = kl[:-1]
        res = ["UP" if float(c[4]) >= float(c[1]) else "DOWN" for c in closed]
        ups = res.count("UP")
        downs = len(res) - ups
        last_dir = res[-1]
        streak = 0
        for x in reversed(res):
            if x == last_dir: streak += 1
            else: break
        rows = []
        for c in reversed(closed[-15:]):
            dt = datetime.fromtimestamp(c[0]/1000, tz=timezone.utc).strftime("%d.%m %H:%M UTC")
            op, cl = float(c[1]), float(c[4])
            chg = (cl - op) / op * 100
            rows.append({"Час": dt, "ТФ": interval.upper(), "Open": op, "Close": cl, "Зміна %": round(chg, 2), "Результат": "🟢 UP" if cl >= op else "🔴 DOWN"})
        return {"ups": ups, "downs": downs, "tot": len(res), "streak_dir": last_dir, "streak": streak, "rows": rows}
    except Exception: return None

def render_stats_tab():
    st.markdown("#### 📈 Автоматична статистика закритих пулів Polymarket (1H / 4H / 1D)")
    c1, c2 = st.columns([1, 3])
    sym = c1.selectbox("Актив для статистики", ["BTC", "ETH"], key="st_coin")
    pair = f"{sym}USDT"

    st_1h = fetch_tf_stats(pair, "1h", 48)
    st_4h = fetch_tf_stats(pair, "4h", 42)
    st_1d = fetch_tf_stats(pair, "1d", 30)

    cols = st.columns(3)
    for col, title, data in [(cols[0], "⏱ 1 Година (ост. 48 год)", st_1h), (cols[1], "🕓 4 Години (ост. 7 днів)", st_4h), (cols[2], "📅 1 День (ост. 30 днів)", st_1d)]:
        if data:
            up_pct = data["ups"] / data["tot"] * 100
            st_ico = "🟢" if data["streak_dir"] == "UP" else "🔴"
            col.metric(title, f"UP {data['ups']} ({up_pct:.0f}%) / DOWN {data['downs']}", f"Серія зараз: {st_ico} {data['streak']}× {data['streak_dir']}")

    all_rows = []
    for d in (st_1h, st_4h, st_1d):
        if d: all_rows.extend(d["rows"])

    if all_rows:
        st.dataframe(all_rows, use_container_width=True, hide_index=True)
        csv_lines = ["Time,TF,Open,Close,Change_Pct,Result"] + [f"{r['Час']},{r['ТФ']},{r['Open']},{r['Close']},{r['Зміна %']},{r['Результат'].split()[-1]}" for r in all_rows]
        st.download_button("📥 Завантажити CSV для Google Таблиць", "\n".join(csv_lines), file_name=f"polymarket_{sym}_stats.csv", mime="text/csv")
