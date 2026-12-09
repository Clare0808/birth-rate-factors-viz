import pandas as pd
import streamlit as st

file_path = "fertility_rate.csv"
df = pd.read_csv(file_path, skiprows=9, nrows=8, encoding="utf-8-sig")

df.columns = ["推估情境", "年齡"] + list(df.columns[2:])
df = df.iloc[1:].reset_index(drop=True)

year = list(df.columns[2:])
for col in year:
    df[col] = pd.to_numeric(df[col], errors="coerce")

st.subheader("台灣各年齡層生育率演變(1970-2026年)")

selected_years = st.multiselect("請選擇年份", year, default=["1970", "1980", "1990", "2000", "2010", "2020"])

options = st.selectbox("Stack Style", ["layered", "center", "normalize"])

if selected_years:
    st.area_chart(
        df,
        x="年齡",
        y=selected_years,
        stack=options
    )
else:
    st.warning("請至少選擇一個年份")