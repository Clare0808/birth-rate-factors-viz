from pathlib import Path

import pandas as pd
import streamlit as st


WORKBOOK = Path(__file__).with_name("縣市工資與物價.xlsx")


@st.cache_data
def load_wages(path, modified_time):
    wages = pd.read_excel(path, sheet_name="縣市提繳工資", usecols="A:C")
    wages.columns = ["年度", "縣市", "名目工資"]
    prices = pd.read_excel(path, sheet_name="年度CPI", usecols="A:B")
    prices.columns = ["年度", "CPI"]
    data = wages.merge(prices, on="年度", how="left", validate="many_to_one")
    if data["CPI"].isna().any() or (data["CPI"] <= 0).any():
        raise ValueError("部分年度缺少有效的 CPI。")
    data["實質工資"] = (data["名目工資"] * 100 / data["CPI"]).round().astype(int)
    return data.sort_values(["縣市", "年度"])


st.set_page_config(page_title="台灣縣市實質工資", layout="wide")
st.title("台灣各縣市實質月提繳工資")
st.caption("2016–2025 年｜勞退新制平均月提繳工資，以全國 CPI 換算為 2021 年新台幣。")
if not WORKBOOK.exists():
    st.error("請將「縣市工資與物價.xlsx」放在 app.py 的同一個資料夾。")
    st.stop()

data = load_wages(WORKBOOK, WORKBOOK.stat().st_mtime_ns)
selected = st.multiselect("選擇縣市（可複選）", data["縣市"].unique().tolist(),
                          default=["臺北市", "新竹市"])
if not selected:
    st.info("請選擇至少一個縣市以顯示折線圖。")
    st.stop()

view = data[data["縣市"].isin(selected)]
st.vega_lite_chart(view, {
    "mark": {"type": "line", "point": True},
    "height": 380,
    "encoding": {
        "x": {"field": "年度", "type": "ordinal", "title": "年度"},
        "y": {"field": "實質工資", "type": "quantitative",
              "title": "元／月（2021 年幣值）", "scale": {"zero": False}},
        "color": {"field": "縣市", "type": "nominal", "sort": selected},
        "tooltip": [
            {"field": "縣市", "type": "nominal"},
            {"field": "年度", "type": "ordinal"},
            {"field": "實質工資", "type": "quantitative", "format": ",d", "title": "實質月提繳工資（元）"},
            {"field": "名目工資", "type": "quantitative", "format": ",d", "title": "名目月提繳工資（元）"}
        ]
    }
}, use_container_width=True)
