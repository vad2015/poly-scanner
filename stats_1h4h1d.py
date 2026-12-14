import requests
import streamlit as st
from datetime import datetime, timezone, timedelta
from engine import *

def get_candles_map(pair, interval, limit):
    try:
        kl = requests.get(f"{BINANCE}/klines?symbol={pair}&interval={interval}&limit={limit}", timeout=6).json()
        return {int(c[0]): ("UP" if float(c[4]) >= float(c[1]) else "DOWN") for c in kl[:-1] if isinstance(kl, list)}
    except Exception: return {}

def render_day_matrix(day_dt, m1h, m4h, m1d):
    st_utc = datetime(day_dt.year, day_dt.month, day_dt.day, 17, 0, tzinfo=timezone.utc)
    d_res = m1d.get(int(st_utc.timestamp() * 1000))
    u1d, d1d = (1 if d_res == "UP" else 0), (1 if d_res == "DOWN" else 0)

    r4 = [m4h.get(int((st_utc + timedelta(hours=4*i)).timestamp() * 1000)) for i in range(6)]
    u4h, d4h = r4.count("UP"), r4.count("DOWN")

    r1 = [m1h.get(int((st_utc + timedelta(hours=i)).timestamp() * 1000)) for i in range(24)]
    u1h, d1h = r1.count("UP"), r1.count("DOWN")

    hrs_lbl = ["1","2","3","4","5","6","7","8","9","10","11","12"] * 2
    th_h = "".join([f"<th style='padding:3px;border:1px solid #d1d5db'>{h}</th>" for h in hrs_lbl])
    up_1h = "".join([f"<td style='background:#bbf7d0;text-align:center;border:1px solid #d1d5db'>{'1' if x=='UP' else ''}</td>" for x in r1])
    dn_1h = "".join([f"<td style='background:#fecaca;text-align:center;border:1px solid #d1d5db'>{'1' if x=='DOWN' else ''}</td>" for x in r1])

    lbl_4h = ["4","8","12","4","8","12"]
    th_4 = "".join([f"<th colspan='4' style='padding:3px;border:1px solid #d1d5db'>{h}</th>" for h in lbl_4h])
    up_4h = "".join([f"<td colspan='4' style='background:#bbf7d0;text-align:center;border:1px solid #d1d5db'>{'1' if x=='UP' else ''}</td>" for x in r4])
    dn_4h = "".join([f"<td colspan='4' style='background:#fecaca;text-align:center;border:1px solid #d1d5db'>{'1' if x=='DOWN' else ''}</td>" for x in r4])

    html = f"""
    <table style="width:100%;border-collapse:collapse;font-size:12px;margin-bottom:14px">
      <tr style="background:#e5e7eb"><th style="width:70px;border:1px solid #d1d5db">Daily</th><th colspan="24" style="border:1px solid #d1d5db">{day_dt.strftime('%d.%m.%Y')} (цикл 19:00–19:00 Київ)</th><th style="width:45px;background:#86efac;border:1px solid #d1d5db">UP</th><th style="width:45px;background:#fca5a5;border:1px solid #d1d5db">DN</th></tr>
      <tr><td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>UP</b></td><td colspan="24" style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>{'1' if u1d else ''}</b></td><td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>{u1d}</b></td><td style="border:1px solid #d1d5db"></td></tr>
      <tr><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>DOWN</b></td><td colspan="24" style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>{'1' if d1d else ''}</b></td><td style="border:1px solid #d1d5db"></td><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>{d1d}</b></td></tr>
      <tr style="background:#e5e7eb"><th style="border:1px solid #d1d5db">4 Hours</th>{th_4}<th style="border:1px solid #d1d5db">UP</th><th style="border:1px solid #d1d5db">DN</th></tr>
      <tr><td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>UP</b></td>{up_4h}<td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>{u4h}</b></td><td style="border:1px solid #d1d5db"></td></tr>
      <tr><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>DOWN</b></td>{dn_4h}<td style="border:1px solid #d1d5db"></td><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>{d4h}</b></td></tr>
      <tr style="background:#e5e7eb"><th style="border:1px solid #d1d5db">1 Hour</th>{th_h}<th style="border:1px solid #d1d5db">UP</th><th style="border:1px solid #d1d5db">DN</th></tr>
      <tr><td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>UP</b></td>{up_1h}<td style="background:#bbf7d0;text-align:center;border:1px solid #d1d5db"><b>{u1h}</b></td><td style="border:1px solid #d1d5db"></td></tr>
      <tr><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>DOWN</b></td>{dn_1h}<td style="border:1px solid #d1d5db"></td><td style="background:#fecaca;text-align:center;border:1px solid #d1d5db"><b>{d1h}</b></td></tr>
      <tr style="background:#f3f4f6"><td colspan="25" style="text-align:right;padding-right:8px;border:1px solid #d1d5db"><b>Разом за добу:</b></td><td style="background:#86efac;text-align:center;border:1px solid #d1d5db"><b>{u1d+u4h+u1h}</b></td><td style="background:#fca5a5;text-align:center;border:1px solid #d1d5db"><b>{d1d+d4h+d1h}</b></td></tr>
    </table>"""
    st.markdown(html, unsafe_allow_html=True)

def render_stats_tab():
    st.markdown("#### 📈 Матриця статистики Polymarket: Daily / 4 Hours / 1 Hour (заповнюється автоматично)")
    sym = st.selectbox("Оберіть монету", ["BTC", "ETH", "SOL", "XRP"], key="st_coin")
    pair = f"{sym}USDT"
    m1h = get_candles_map(pair, "1h", 120)
    m4h = get_candles_map(pair, "4h", 40)
    m1d = get_candles_map(pair, "1d", 10)
    now_utc = datetime.now(timezone.utc)
    base_d = now_utc.date() if now_utc.hour >= 17 else (now_utc - timedelta(days=1)).date()
    for shift in range(4):
        render_day_matrix(base_d - timedelta(days=shift), m1h, m4h, m1d)
