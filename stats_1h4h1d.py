import json, requests
import streamlit as st
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from engine import *

def fetch_one_res(slug):
    try:
        r = requests.get(f"{POLY}/events?slug={slug}", timeout=4).json()
        if isinstance(r, list) and r and r[0].get("markets"):
            m = r[0]["markets"][0]
            if not m.get("closed"): return None
            op = json.loads(m.get("outcomePrices", "[]"))
            if len(op) >= 2:
                if float(op[0]) >= 0.95: return "UP"
                if float(op[1]) >= 0.95: return "DOWN"
    except Exception: pass
    return None

@st.cache_data(ttl=3600, show_spinner="Завантажуємо офіційну статистику Polymarket за 90 днів...")
def load_90d_history(slug, days_cnt=90):
    now_utc = datetime.now(timezone.utc)
    base_d = (now_utc - timedelta(days=1)).date() if now_utc.hour >= 17 else (now_utc - timedelta(days=2)).date()
    days_list = [base_d - timedelta(days=i) for i in range(days_cnt)]
    all_slugs = []
    for d in days_list:
        st_ts = int(datetime(d.year, d.month, d.day, 17, 0, tzinfo=timezone.utc).timestamp())
        all_slugs.append(f"{slug}-updown-1d-{st_ts}")
        all_slugs.extend([f"{slug}-updown-4h-{st_ts + 14400 * i}" for i in range(6)])
        all_slugs.extend([f"{slug}-updown-1h-{st_ts + 3600 * i}" for i in range(24)])
    with ThreadPoolExecutor(max_workers=32) as ex:
        res_all = list(ex.map(fetch_one_res, all_slugs))
    parsed = []
    for idx, d in enumerate(days_list):
        chunk = res_all[idx*31 : (idx+1)*31]
        parsed.append((d, chunk[0], chunk[1:7], chunk[7:31]))
    return parsed

def render_day_matrix(day_dt, d_res, r4, r1):
    u1d, d1d = (1 if d_res == "UP" else 0), (1 if d_res == "DOWN" else 0)
    u4h, d4h = r4.count("UP"), r4.count("DOWN")
    u1h, d1h = r1.count("UP"), r1.count("DOWN")
    th_h = "".join([f"<th style='padding:2px;border:1px solid #d1d5db'>{h}</th>" for h in ["1","2","3","4","5","6","7","8","9","10","11","12"]*2])
    up_1h = "".join([f"<td style='background:#bbf7d0;text-align:center;border:1px solid #d1d5db'>{'1' if x=='UP' else ''}</td>" for x in r1])
    dn_1h = "".join([f"<td style='background:#fecaca;text-align:center;border:1px solid #d1d5db'>{'1' if x=='DOWN' else ''}</td>" for x in r1])
    th_4 = "".join([f"<th colspan='4' style='padding:2px;border:1px solid #d1d5db'>{h}</th>" for h in ["4","8","12","4","8","12"]])
    up_4h = "".join([f"<td colspan='4' style='background:#bbf7d0;text-align:center;border:1px solid #d1d5db'>{'1' if x=='UP' else ''}</td>" for x in r4])
    dn_4h = "".join([f"<td colspan='4' style='background:#fecaca;text-align:center;border:1px solid #d1d5db'>{'1' if x=='DOWN' else ''}</td>" for x in r4])
    st.markdown(f"""<table style="width:100%;border-collapse:collapse;font-size:11px;margin-bottom:10px">
      <tr style="background:#e5e7eb"><th style="width:65px;border:1px solid #d1d5db">Daily</th><th colspan="24" style="border:1px solid #d1d5db">{day_dt.strftime('%d.%m.%Y')} (офіційно Polymarket, 19:00–19:00 Київ)</th><th style="width:40px;background:#86efac;border:1px solid #d1d5db">UP</th><th style="width:40px;background:#fca5a5;border:1px solid #d1d5db">DN</th></tr>
      <tr><td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>UP</b></td><td colspan="24" style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>{'1' if u1d else ''}</b></td><td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>{u1d}</b></td><td style="border:1px solid #d1d5db"></td></tr>
      <tr><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>DOWN</b></td><td colspan="24" style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>{'1' if d1d else ''}</b></td><td style="border:1px solid #d1d5db"></td><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>{d1d}</b></td></tr>
      <tr style="background:#e5e7eb"><th style="border:1px solid #d1d5db">4 Hours</th>{th_4}<th style="border:1px solid #d1d5db">UP</th><th style="border:1px solid #d1d5db">DN</th></tr>
      <tr><td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>UP</b></td>{up_4h}<td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>{u4h}</b></td><td style="border:1px solid #d1d5db"></td></tr>
      <tr><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>DOWN</b></td>{dn_4h}<td style="border:1px solid #d1d5db"></td><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>{d4h}</b></td></tr>
      <tr style="background:#e5e7eb"><th style="border:1px solid #d1d5db">1 Hour</th>{th_h}<th style="border:1px solid #d1d5db">UP</th><th style="border:1px solid #d1d5db">DN</th></tr>
      <tr><td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>UP</b></td>{up_1h}<td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>{u1h}</b></td><td style="border:1px solid #d1d5db"></td></tr>
      <tr><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>DOWN</b></td>{dn_1h}<td style="border:1px solid #d1d5db"></td><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>{d1h}</b></td></tr>
      <tr style="background:#f3f4f6"><td colspan="25" style="text-align:right;padding-right:6px;border:1px solid #d1d5db"><b>Разом за добу:</b></td><td style="background:#86efac;text-align:center;border:1px solid #d1d5db"><b>{u1d+u4h+u1h}</b></td><td style="background:#fca5a5;text-align:center;border:1px solid #d1d5db"><b>{d1d+d4h+d1h}</b></td></tr></table>""", unsafe_allow_html=True)

def render_stats_tab():
    st.markdown("#### 📈 Офіційна статистика Polymarket за 90 днів (Daily / 4 Hours / 1 Hour)")
    c1, c2, c3 = st.columns([1, 1, 2])
    sym = c1.selectbox("Монета", ["BTC", "ETH", "SOL", "XRP"], key="st_coin")
    show_days = c2.selectbox("Показати матриць на екрані", [5, 15, 30, 90], index=0)
    hist = load_90d_history(sym.lower(), 90)
    u1d_t = sum(1 for _, d, _, _ in hist if d == "UP")
    d1d_t = sum(1 for _, d, _, _ in hist if d == "DOWN")
    u4h_t = sum(r4.count("UP") for _, _, r4, _ in hist)
    d4h_t = sum(r4.count("DOWN") for _, _, r4, _ in hist)
    u1h_t = sum(r1.count("UP") for _, _, _, r1 in hist)
    d1h_t = sum(r1.count("DOWN") for _, _, _, r1 in hist)
    m1, m2, m3 = st.columns(3)
    m1.metric("📅 Daily (90 днів)", f"UP {u1d_t} ({u1d_t/max(u1d_t+d1d_t,1)*100:.0f}%) / DN {d1d_t}")
    m2.metric("🕓 4 Hours (90 днів)", f"UP {u4h_t} ({u4h_t/max(u4h_t+d4h_t,1)*100:.0f}%) / DN {d4h_t}")
    m3.metric("⏱ 1 Hour (90 днів)", f"UP {u1h_t} ({u1h_t/max(u1h_t+d1h_t,1)*100:.0f}%) / DN {d1h_t}")
    csv_rows = ["Date,Daily,4H_UP,4H_DN,1H_UP,1H_DN,Total_UP,Total_DN"]
    for d, dr, r4, r1 in hist:
        u1, d1 = (1 if dr=="UP" else 0), (1 if dr=="DOWN" else 0)
        csv_rows.append(f"{d},{dr or ''},{r4.count('UP')},{r4.count('DOWN')},{r1.count('UP')},{r1.count('DOWN')},{u1+r4.count('UP')+r1.count('UP')},{d1+r4.count('DOWN')+r1.count('DOWN')}")
    c3.write("")
    c3.download_button("📥 Завантажити базу за 90 днів (.CSV для Google Таблиць)", "\n".join(csv_rows), file_name=f"polymarket_{sym}_90d.csv", mime="text/csv", use_container_width=True)
    for d, dr, r4, r1 in hist[:show_days]:
        render_day_matrix(d, dr, r4, r1)
