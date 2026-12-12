import os
import pandas as pd
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="MatchPulse Dashboard", layout="wide")
st.title("MatchPulse — Аналітичний дашборд")


def fetch_api(endpoint: str, params: dict | None = None) -> dict:
    url = f"{API_URL}{endpoint}"
    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as exc:
        st.error(f"Помилка звернення до API ({endpoint}): {exc}")
        return {}


kpi = fetch_api("/api/v1/kpi")
if kpi:
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Карт", kpi.get("maps_count", 0))
    c2.metric("Гравців", kpi.get("players_count", 0))
    c3.metric("Зброї", kpi.get("weapons_count", 0))
    c4.metric("Сесій", kpi.get("sessions_count", 0))
    c5.metric("Середній рейтинг", kpi.get("avg_cs_rating", 0))

st.divider()

st.sidebar.header("Фільтри")
min_play_rate = st.sidebar.slider("Мін. популярність карти (%)", 0.0, 100.0, 0.0, 1.0)
min_hs_pct = st.sidebar.slider("Мін. HS% зброї", 0.0, 100.0, 0.0, 1.0)
min_rating = st.sidebar.number_input("Мін. рейтинг гравця", min_value=0, value=0, step=500)
only_wins = st.sidebar.checkbox("Лише виграні сесії", value=False)

col_left, col_right = st.columns(2)

with col_left:
    st.subheader("Карти та баланс сторін CT / T")
    maps_data = fetch_api("/api/v1/maps", {"min_play_rate": min_play_rate})
    maps_df = pd.DataFrame(maps_data.get("items", []))
    if not maps_df.empty:
        st.dataframe(maps_df, use_container_width=True)
        if {"map_name", "ct_win_pct", "t_win_pct"}.issubset(maps_df.columns):
            st.bar_chart(maps_df.set_index("map_name")[["ct_win_pct", "t_win_pct"]])
    else:
        st.info("Немає даних по картах за обраними фільтрами.")

with col_right:
    st.subheader("Ефективність зброї")
    weapons_data = fetch_api("/api/v1/weapons", {"min_hs_pct": min_hs_pct, "limit": 15})
    weapons_df = pd.DataFrame(weapons_data.get("items", []))
    if not weapons_df.empty:
        st.dataframe(weapons_df, use_container_width=True)
        if {"weapon_name", "total_kills"}.issubset(weapons_df.columns):
            st.bar_chart(weapons_df.set_index("weapon_name")[["total_kills"]])
    else:
        st.info("Немає даних по зброї за обраними фільтрами.")

st.divider()

col_p, col_s = st.columns(2)

with col_p:
    st.subheader("Гравці")
    players_data = fetch_api("/api/v1/players", {"min_rating": int(min_rating), "limit": 50})
    players_df = pd.DataFrame(players_data.get("items", []))
    if not players_df.empty:
        st.dataframe(players_df, use_container_width=True)
    else:
        st.info("Немає гравців за обраними фільтрами.")

with col_s:
    st.subheader("Ігрові сесії та комбінації")
    sessions_data = fetch_api("/api/v1/sessions", {"only_wins": only_wins, "limit": 100})
    sessions_df = pd.DataFrame(sessions_data.get("items", []))
    if not sessions_df.empty:
        st.dataframe(sessions_df, use_container_width=True)
    else:
        st.info("Немає сесій за обраними фільтрами.")

st.divider()

st.subheader("Перевірка якості даних")
dq_data = fetch_api("/api/v1/data-quality")
if dq_data:
    st.write(f"**Статус:** `{dq_data.get('status')}` | **Знайдено проблем:** {dq_data.get('total_issues', 0)}")
    issues_df = pd.DataFrame(dq_data.get("issues", []))
    if not issues_df.empty:
        st.dataframe(issues_df, use_container_width=True)