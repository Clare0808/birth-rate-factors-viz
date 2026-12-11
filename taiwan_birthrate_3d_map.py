from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st


st.set_page_config(
    page_title="台灣縣市出生人數 3D 地圖",
    layout="wide",
)

DATA_PATH = Path(__file__).with_name("birth_rate_map_data.csv")
EXPECTED_COUNTIES = {
    "新北市", "臺北市", "桃園市", "臺中市", "臺南市", "高雄市",
    "基隆市", "新竹市", "嘉義市", "新竹縣", "苗栗縣", "彰化縣",
    "南投縣", "雲林縣", "嘉義縣", "屏東縣", "宜蘭縣", "花蓮縣",
    "臺東縣", "澎湖縣", "金門縣", "連江縣",
}
BAR_SERIES = (
    ("出生人數", "births", [45, 108, 196, 225], -0.018),
    ("男性出生人數", "male_births", [35, 160, 125, 225], 0),
    ("女性出生人數", "female_births", [225, 105, 120, 225], 0.018),
)


@st.cache_data
def load_data():
    data = pd.read_csv(DATA_PATH, encoding="utf-8-sig")
    for column in ("year", "month", "births", "male_births", "female_births"):
        data[column] = pd.to_numeric(data[column], errors="raise").astype(int)
    for column in (
        "crude_birth_rate_permille", "longitude", "latitude"
    ):
        data[column] = pd.to_numeric(data[column], errors="raise")

    if data.duplicated(["year", "month", "county"]).any():
        raise ValueError("出生資料出現重複的年月與縣市組合。")
    return data


data = load_data()
periods = sorted(
    data[["year", "month"]]
    .drop_duplicates()
    .itertuples(index=False, name=None)
)
period_labels = [f"{year}-{month:02d}" for year, month in periods]

st.title("台灣各縣市出生人數 3D 地圖")
st.caption(
    "每個縣市以三根柱表示出生總人數、男性出生人數與女性出生人數；"
    "選擇年月可查看 2017–2025 年各月份資料。"
)

selected_period = st.select_slider(
    "選擇年月",
    options=period_labels,
    value=period_labels[-1],
)
selected_year, selected_month = map(int, selected_period.split("-"))
month_data = data.loc[
    (data["year"] == selected_year) & (data["month"] == selected_month)
].copy()

missing_counties = sorted(EXPECTED_COUNTIES - set(month_data["county"].unique()))
if missing_counties:
    st.warning(f"{selected_period} 缺少縣市資料：" + "、".join(missing_counties))

metrics = st.columns(4)
metrics[0].metric("資料年月", selected_period)
metrics[1].metric("出生人數", f"{month_data['births'].sum():,}")
metrics[2].metric("男性出生人數", f"{month_data['male_births'].sum():,}")
metrics[3].metric("女性出生人數", f"{month_data['female_births'].sum():,}")

bar_frames = []
for label, value_column, color, longitude_offset in BAR_SERIES:
    bars = month_data.copy()
    bars["bar_type"] = label
    bars["metric_value"] = bars[value_column]
    bars["bar_color"] = [color] * len(bars)
    bars["longitude"] = bars["longitude"] + longitude_offset
    bars["births_display"] = bars["births"].map(lambda value: f"{value:,}")
    bars["male_display"] = bars["male_births"].map(lambda value: f"{value:,}")
    bars["female_display"] = bars["female_births"].map(lambda value: f"{value:,}")
    bar_frames.append(bars)

map_data = pd.concat(bar_frames, ignore_index=True)
layer = pdk.Layer(
    "ColumnLayer",
    data=map_data,
    get_position="[longitude, latitude]",
    get_elevation="metric_value",
    elevation_scale=18,
    radius=500,
    get_fill_color="bar_color",
    pickable=True,
    auto_highlight=True,
    extruded=True,
    coverage=0.85,
)

county_labels = month_data[["county", "longitude", "latitude"]].copy()
county_labels["latitude"] += 0.035
label_layer = pdk.Layer(
    "TextLayer",
    data=county_labels,
    get_position="[longitude, latitude]",
    get_text="county",
    get_size=14,
    get_color=[28, 39, 56, 255],
    get_pixel_offset=[0, -8],
    size_units="pixels",
    pickable=False,
)

deck = pdk.Deck(
    layers=[layer, label_layer],
    initial_view_state=pdk.ViewState(
        latitude=23.8,
        longitude=120.9,
        zoom=5.5,
        pitch=55,
        bearing=-12,
    ),
    map_style=(
        "https://basemaps.cartocdn.com/gl/"
        "positron-nolabels-gl-style/style.json"
    ),
    tooltip={
        "html": (
            "<b>{county}</b><br/>"
            "年月：{year}-{month}<br/>"
            "柱狀類別：{bar_type}<br/>"
            "出生人數：{births_display}<br/>"
            "男性出生人數：{male_display}<br/>"
            "女性出生人數：{female_display}<br/>"
            "粗出生率：{crude_birth_rate_permille} ‰"
        ),
        "style": {
            "backgroundColor": "#14213d",
            "color": "#ffffff",
            "fontSize": "13px",
        },
    },
)

st.pydeck_chart(deck, use_container_width=True, height=680)
