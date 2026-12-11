from pathlib import Path
import html

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pydeck as pdk
import streamlit as st


ROOT = Path(__file__).resolve().parent
COUNTIES = [
    "新北市", "臺北市", "桃園市", "臺中市", "臺南市", "高雄市", "基隆市", "新竹市",
    "嘉義市", "新竹縣", "苗栗縣", "彰化縣", "南投縣", "雲林縣", "嘉義縣", "屏東縣",
    "宜蘭縣", "花蓮縣", "臺東縣", "澎湖縣", "金門縣", "連江縣",
]
PAGES = ["首頁", "出生率", "房價", "可生育女性人口", "實質薪資", "結婚率", "各年齡段生育比例"]
COLORS = {"birth": "#e76f51", "fertile": "#2a9d8f", "house": "#457b9d", "wage": "#7353ba", "marriage": "#f4a261"}
C_MARRY = "#257de0"
C_BIRTH = "#f47230"
C_THIRD = "#00b894"
C_GRAY = "#9c9c9c"
BLUE_SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
FONT = "Noto Sans TC, Microsoft JhengHei, PingFang TC, WenQuanYi Zen Hei, sans-serif"
DRAGON_YEARS = [1976, 1988, 2000, 2012, 2024]

st.set_page_config(page_title="台灣出生率因素整合視覺化", page_icon="📊", layout="wide")


@st.cache_data
def load_map_data():
    data = pd.read_csv(ROOT / "birth_rate_map_data.csv", encoding="utf-8-sig")
    for column in ("year", "month", "births", "male_births", "female_births"):
        data[column] = pd.to_numeric(data[column], errors="raise")
    for column in ("crude_birth_rate_permille", "longitude", "latitude"):
        data[column] = pd.to_numeric(data[column], errors="raise")
    return data


@st.cache_data
def load_fertile_data():
    data = pd.read_csv(ROOT / "可生育女性資料.csv", encoding="utf-8-sig")
    data["fertile_ratio_pct"] = data["fertile_women"] / data["mid_year_population"] * 100
    data["other_ratio_pct"] = 100 - data["fertile_ratio_pct"]
    return data


@st.cache_data
def load_house_data():
    data = pd.read_csv(ROOT / "106至114年_各縣市房價所得比_長表(Streamlit專用).csv", encoding="utf-8-sig")
    data["西元年"] = pd.to_numeric(data["西元年"], errors="coerce")
    return data


@st.cache_data
def load_house_birth_data():
    house = load_house_data().query("縣市 != '全國'")
    birth = load_fertile_data().rename(columns={
        "year": "西元年", "county": "縣市", "births": "annual_births",
        "birth_rate_permille": "annual_cbr",
    })[["西元年", "縣市", "annual_births", "annual_cbr"]]
    sex = (load_map_data().groupby(["year", "county"], as_index=False)
           .agg(annual_births_map=("births", "sum"), annual_cbr_map=("crude_birth_rate_permille", "mean"),
                male_births=("male_births", "sum"), female_births=("female_births", "sum"))
           .rename(columns={"year": "西元年", "county": "縣市"}))
    data = house.merge(birth, on=["西元年", "縣市"], how="left")
    data = data.merge(sex, on=["西元年", "縣市"], how="left")
    data["annual_births"] = data["annual_births"].fillna(data["annual_births_map"])
    data["annual_cbr"] = data["annual_cbr"].fillna(data["annual_cbr_map"])
    data["sex_ratio"] = data["male_births"] / data["female_births"] * 100
    six_municipalities = {"新北市", "臺北市", "桃園市", "臺中市", "臺南市", "高雄市"}
    data["行政區分類"] = data["縣市"].map(lambda value: "六都" if value in six_municipalities else "其他縣市")
    return data.sort_values(["西元年", "縣市"])


@st.cache_data
def load_wage_data(modified_time):
    path = ROOT / "縣市工資與物價.xlsx"
    wages = pd.read_excel(path, sheet_name="縣市提繳工資", usecols="A:C")
    wages.columns = ["年度", "縣市", "名目工資"]
    prices = pd.read_excel(path, sheet_name="年度CPI", usecols="A:B")
    prices.columns = ["年度", "CPI"]
    data = wages.merge(prices, on="年度", how="left", validate="many_to_one")
    if data["CPI"].isna().any() or (data["CPI"] <= 0).any():
        raise ValueError("部分年度缺少有效的 CPI。")
    data["實質工資"] = (data["名目工資"] * 100 / data["CPI"]).round().astype(int)
    return data.sort_values(["縣市", "年度"])


@st.cache_data
def load_age_data():
    data = pd.read_csv(ROOT / "fertility_rate.csv", skiprows=9, nrows=8, encoding="utf-8-sig")
    data.columns = ["推估情境", "年齡"] + list(data.columns[2:])
    data = data.iloc[1:].reset_index(drop=True)
    data = data[data["年齡"].notna()].copy()
    data["年齡"] = data["年齡"].astype(str)
    for year in data.columns[2:]:
        data[year] = pd.to_numeric(data[year], errors="coerce")
    return data


@st.cache_data
def load_marriage_data():
    data_dir = ROOT / "marriage_data"
    return (
        pd.read_csv(data_dir / "national_annual.csv"),
        pd.read_csv(data_dir / "birth_legitimacy.csv"),
        pd.read_csv(data_dir / "intl_nonmarital.csv"),
    )


def chart_layout(fig, height=300):
    fig.update_layout(
        height=height,
        margin=dict(l=18, r=14, t=36, b=18),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        hovermode="x unified",
        plot_bgcolor="white",
        paper_bgcolor="white",
    )
    fig.update_xaxes(showgrid=False, linecolor="#d8dee8")
    fig.update_yaxes(gridcolor="#edf0f4", zeroline=False)
    return fig


def county_fertile(county):
    data = load_fertile_data()
    return data[data["county"] == county].sort_values("year")


def county_house(county):
    data = load_house_data()
    return data[data["縣市"] == county].sort_values("西元年")


def county_wages(county):
    path = ROOT / "縣市工資與物價.xlsx"
    if not path.exists():
        return pd.DataFrame()
    data = load_wage_data(path.stat().st_mtime_ns)
    return data[data["縣市"] == county].sort_values("年度")


def age_rate_fig(height=230):
    data = load_age_data()
    years = ["1980", "2000", "2020", "2026"]
    years = [year for year in years if year in data.columns]
    long = data.melt(id_vars="年齡", value_vars=years, var_name="年份", value_name="生育率")
    fig = px.line(long, x="年齡", y="生育率", color="年份", markers=True,
                  color_discrete_sequence=["#9dc8f7", "#6aabf1", "#2370cd", "#e76f51"])
    fig.update_yaxes(title="每千名婦女（‰）")
    fig.update_xaxes(title="年齡層")
    return chart_layout(fig, height)


def marriage_fig(height=230, data=None):
    data = load_marriage_data()[0] if data is None else data
    fig = go.Figure()
    fig.add_scatter(x=data["year"], y=data["cmr"], name="粗結婚率", line=dict(color=COLORS["marriage"], width=2))
    fig.add_scatter(x=data["year"], y=data["cbr"], name="粗出生率", line=dict(color=COLORS["birth"], width=2))
    fig.update_yaxes(title="每千人口（‰）", rangemode="tozero")
    fig.update_xaxes(title="年份")
    return chart_layout(fig, height)


def county_fertile_fig(county, height=230, year_range=None):
    data = county_fertile(county)
    if year_range is not None:
        data = data[data["year"].between(*year_range)]
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Scatter(
            x=data["year"], y=data["fertile_ratio_pct"],
            name="可生育女性佔總人口比例 (%)", mode="lines", stackgroup="pop_share",
            fillcolor="rgba(42, 157, 143, 0.38)", line=dict(color="#2a9d8f", width=2.5),
        ), secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=data["year"], y=data["other_ratio_pct"], name="其他人口佔比 (%)",
            mode="lines", stackgroup="pop_share", fillcolor="rgba(255, 255, 255, 0.05)",
            line=dict(color="rgba(255, 255, 255, 0.15)", width=1),
        ), secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=data["year"], y=data["birth_rate_permille"], name="出生率 (‰)",
            mode="lines+markers+text", text=[f"{value:.2f}" for value in data["birth_rate_permille"]],
            textposition="top center", textfont=dict(color="#f4a261", size=11),
            line=dict(color="#e76f51", width=3),
            marker=dict(size=9, color="#e76f51", line=dict(color="#0e1117", width=1.5)),
        ), secondary_y=True,
    )
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        title=dict(text=f"<b>{county}｜歷年可生育女性人口佔比與出生率趨勢 (2016–2025)</b>",
                   font=dict(size=1, color="#fafafa")),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                    font=dict(size=12, color="#d1d5db")),
        margin=dict(l=20, r=20, t=70, b=20), height=height,
    )
    fig.update_xaxes(title_text="年份", dtick=1, showgrid=True,
                     gridcolor="rgba(255, 255, 255, 0.08)", zeroline=False)
    fig.update_yaxes(title_text="人口結構佔比 (%)", range=[0, 100],
                     title_font=dict(color="#2a9d8f"), tickfont=dict(color="#2a9d8f"),
                     showgrid=True, gridcolor="rgba(255, 255, 255, 0.08)", secondary_y=False)
    fig.update_yaxes(title_text="出生率 (‰)", title_font=dict(color="#e76f51"),
                     tickfont=dict(color="#e76f51"), showgrid=False, secondary_y=True)
    return fig


def wage_chart_spec(selected, height=380):
    return {
        "mark": {"type": "line", "point": True},
        "height": height,
        "encoding": {
            "x": {"field": "年度", "type": "ordinal", "title": "年度"},
            "y": {"field": "實質工資", "type": "quantitative",
                  "title": "元／月（2021 年幣值）", "scale": {"zero": False}},
            "color": {"field": "縣市", "type": "nominal", "sort": selected},
            "tooltip": [
                {"field": "縣市", "type": "nominal"},
                {"field": "年度", "type": "ordinal"},
                {"field": "實質工資", "type": "quantitative", "format": ",d", "title": "實質月提繳工資（元）"},
                {"field": "名目工資", "type": "quantitative", "format": ",d", "title": "名目月提繳工資（元）"},
            ],
        },
    }


def get_selected_county(event):
    """Return the county value from Streamlit's PyDeck selection event, if any."""
    try:
        objects = event.selection.objects
        for records in objects.values():
            if records and records[0].get("county"):
                return records[0]["county"]
    except (AttributeError, TypeError):
        pass
    return None


def render_map(selected_period):
    data = load_map_data()
    period = data[["year", "month"]].drop_duplicates().sort_values(["year", "month"])
    labels = [f"{row.year}-{row.month:02d}" for row in period.itertuples(index=False)]
    label = st.select_slider("選擇年月", options=labels, value=selected_period,
                             key="map_period", label_visibility="collapsed")
    year, month = (int(part) for part in label.split("-"))
    month_data = data[(data["year"] == year) & (data["month"] == month)].copy()

    bar_frames = []
    series = [("出生人數", "births", [231, 111, 81], -0.018),
              ("男性出生人數", "male_births", [54, 117, 136], 0),
              ("女性出生人數", "female_births", [244, 114, 69], 0.018)]
    for name, column, color, offset in series:
        bars = month_data.copy()
        bars["bar_type"] = name
        bars["metric_value"] = bars[column]
        bars["bar_color"] = [color] * len(bars)
        bars["longitude"] += offset
        bar_frames.append(bars)
    map_data = pd.concat(bar_frames, ignore_index=True)

    columns = pdk.Layer(
        "ColumnLayer", id="county-birth-columns", data=map_data,
        get_position="[longitude, latitude]", get_elevation="metric_value", elevation_scale=18,
        radius=500, get_fill_color="bar_color", pickable=True, auto_highlight=True,
        extruded=True, coverage=0.85,
    )
    labels_layer = pdk.Layer(
        "TextLayer", data=month_data, get_position="[longitude, latitude]", get_text="county",
        get_size=13, get_color=[28, 39, 56, 255], get_pixel_offset=[0, -8],
        size_units="pixels", pickable=False,
    )
    deck = pdk.Deck(
        layers=[columns, labels_layer],
        initial_view_state=pdk.ViewState(latitude=23.8, longitude=120.9, zoom=5.5, pitch=45, bearing=-12),
        map_style="https://basemaps.cartocdn.com/gl/positron-nolabels-gl-style/style.json",
        tooltip={"html": "<b>{county}</b><br/>年月：{year}-{month}<br/>{bar_type}：{metric_value}",
                 "style": {"backgroundColor": "#14213d", "color": "#fff"}},
    )
    event = st.pydeck_chart(deck, use_container_width=True, height=360,
                            on_select="rerun", selection_mode="single-object", key="birth_map")
    return get_selected_county(event), month_data, label


def render_home():
    data = load_map_data()
    periods = data[["year", "month"]].drop_duplicates().sort_values(["year", "month"])
    latest = periods.iloc[-1]
    latest_label = f"{int(latest.year)}-{int(latest.month):02d}"
    if "selected_county" not in st.session_state:
        st.session_state["selected_county"] = "臺北市"
    if "map_period" not in st.session_state:
        st.session_state["map_period"] = latest_label

    map_col, chart_col = st.columns([1.2, 1.1], gap="medium")
    with map_col:
        with st.container(key="home_map_panel"):
            controls = st.container()
            selected_on_map, map_month, period_label = render_map(st.session_state["map_period"])
            if selected_on_map in COUNTIES:
                st.session_state["selected_county"] = selected_on_map
            county = st.session_state.get("selected_county", "臺北市")

            with controls:
                st.markdown(f"#### 目前檢視縣市：{county}")
                st.caption("點選中間地圖的縣市，右側會同步顯示適用於該縣市的圖表。")

            chosen_month = map_month[map_month["county"] == county]
            if not chosen_month.empty:
                row = chosen_month.iloc[0]
                with controls:
                    metrics = st.columns(3)
                    metrics[0].metric(f"{period_label} 出生數", f"{int(row['births']):,} 人")
                    metrics[1].metric("粗出生率", f"{row['crude_birth_rate_permille']:.2f}‰")
                    metrics[2].metric("男／女出生數", f"{int(row['male_births']):,}／{int(row['female_births']):,}")

    with chart_col:
        county = st.session_state.get("selected_county", "臺北市")
        st.markdown("<div style='height: 1.5rem'></div>", unsafe_allow_html=True)
        with st.container(height=560, border=False, key="home_topic_scroll_v2"):
            st.markdown("**可生育女性人口**")
            st.plotly_chart(county_fertile_fig(county, height=300), use_container_width=True,
                            config={"displayModeBar": False})
            st.markdown("**實質薪資**")
            wage_data = county_wages(county)
            if wage_data.empty:
                st.info(f"沒有 {county} 的實質薪資資料。")
            else:
                st.vega_lite_chart(wage_data, wage_chart_spec([county], height=220),
                                   use_container_width=True)


def render_birthrate():
    st.markdown(f"## 出生率")
    # st.caption("以全台灣為預設，可切換查看單一縣市；粗出生率單位為每千人。")
    data = load_fertile_data()
    counties = ["全台灣"] + sorted(data["county"].unique())
    county_col, year_col = st.columns(2)
    with county_col:
        county = st.selectbox("選擇縣市", counties, index=0, key="birthrate_county",
                              label_visibility="collapsed")
    if county == "全台灣":
        # Use the source's nationwide totals so the two cities absent from the
        # county table are included. Population is inferred from births / CBR.
        national = load_marriage_data()[0]
        county_data = national[["year", "births", "cbr"]].rename(
            columns={"births": "births", "cbr": "birth_rate_permille"}
        ).copy()
        county_data["mid_year_population"] = (
            county_data["births"] * 1000 / county_data["birth_rate_permille"]
        )
        county_data = county_data[county_data["year"].between(data["year"].min(), data["year"].max())]
    else:
        county_data = data[data["county"] == county].sort_values("year").copy()
    with year_col:
        start, end = st.slider("年份範圍", int(county_data["year"].min()), int(county_data["year"].max()),
                               (int(county_data["year"].min()), int(county_data["year"].max())),
                               key="birthrate_year_range", label_visibility="collapsed")
    view = county_data[county_data["year"].between(start, end)]
    latest = view.iloc[-1]
    metrics = st.columns(4 if "fertile_women" in county_data.columns else 3, gap="large")

    def centered_birthrate_value(column, label, value):
        column.markdown(
            f'<div style="width:100%;min-height:5rem;display:flex;flex-direction:column;'
            f'align-items:center;justify-content:center;text-align:center;">'
            f'<div style="width:100%;font-size:0.95rem;line-height:1.4;">{label}</div>'
            f'<div style="width:100%;font-size:2.2rem;font-weight:600;line-height:1.25;">{value}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    centered_birthrate_value(metrics[0], f"{int(latest['year'])} 年出生數",
                             f"{int(latest['births']):,} 人")
    population_label = "推估年中人口" if county == "全台灣" else "年中人口"
    centered_birthrate_value(metrics[1], f"{int(latest['year'])} 年{population_label}",
                             f"{int(latest['mid_year_population']):,} 人")
    centered_birthrate_value(metrics[2], f"{int(latest['year'])} 年粗出生率",
                             f"{latest['birth_rate_permille']:.2f} ‰")
    if "fertile_women" in latest.index:
        centered_birthrate_value(metrics[3], f"{int(latest['year'])} 年可生育女性",
                                 f"{int(latest['fertile_women']):,} 人")

    fig = px.line(view, x="year", y="birth_rate_permille", markers=True,
                  labels={"year": "年份", "birth_rate_permille": "粗出生率（‰）"},
                  color_discrete_sequence=[COLORS["birth"]])
    st.plotly_chart(chart_layout(fig, 400), use_container_width=True)
    table_columns = ["year", "births", "mid_year_population", "birth_rate_permille"]
    if "fertile_women" in view.columns:
        table_columns.insert(3, "fertile_women")
    display_table = view[table_columns].rename(columns={
        "year": "年份", "births": "出生數", "mid_year_population": "年中人口",
        "fertile_women": "可生育女性人口", "birth_rate_permille": "粗出生率（‰）",
    })
    centered_table = display_table.style.set_properties(**{"text-align": "center"}).set_table_styles(
        [{"selector": "th", "props": [("text-align", "center")]}]
    )
    st.dataframe(centered_table, use_container_width=True, hide_index=True)


def render_house():
    st.markdown(f"## 房價")
    st.caption("比較各縣市房價所得比與年粗出生率；泡泡大小代表新生兒數。")
    data = load_house_birth_data()
    years = sorted(data["西元年"].dropna().astype(int).unique().tolist())
    mode_col, period_col = st.columns(2)
    with mode_col:
        time_mode = st.selectbox(
            "時間模式", ["指定年度", "多年平均", "歷年動態播放 (2017-2025)"],
            key="house_time_mode", label_visibility="collapsed",
        )
    with period_col:
        if time_mode == "指定年度":
            selected_year = st.select_slider("選擇年度", options=years, value=years[-1],
                                              key="house_year", label_visibility="collapsed")
        elif time_mode == "多年平均":
            start, end = st.slider("平均期間", min_value=years[0], max_value=years[-1],
                                   value=(years[0], years[-1]), key="house_average_years",
                                   label_visibility="collapsed")
        else:
            st.caption("使用圖表播放列切換年度")
    show_trendline = st.checkbox("顯示全臺線性趨勢線", value=True, key="house_show_trendline")

    if time_mode == "指定年度":
        selected = data[data["西元年"] == selected_year].copy()
        plot_df = (selected.groupby(["縣市", "行政區分類"], as_index=False)
                   .agg({"年平均房價所得比": "mean", "annual_cbr": "mean", "annual_births": "mean",
                         "male_births": "mean", "female_births": "mean", "sex_ratio": "mean"}))
        plot_df["統計年數"] = 1
        plot_df["統計期間"] = str(selected_year)
        animated_data = None
    elif time_mode == "多年平均":
        selected = data[data["西元年"].between(start, end)].copy()
        plot_df = (selected.groupby(["縣市", "行政區分類"], as_index=False)
                   .agg({"年平均房價所得比": "mean", "annual_cbr": "mean", "annual_births": "mean",
                         "male_births": "mean", "female_births": "mean", "sex_ratio": "mean",
                         "西元年": "nunique"})
                   .rename(columns={"西元年": "統計年數"}))
        plot_df["統計期間"] = f"{start}–{end}"
        animated_data = None
    else:
        selected = data.copy()
        plot_df = data[data["西元年"] == years[-1]].copy()
        animated_data = data.copy()

    if time_mode == "歷年動態播放 (2017-2025)":
        fig = px.scatter(
            animated_data,
            x="年平均房價所得比", y="annual_cbr", color="行政區分類", size="annual_births",
            animation_frame="西元年", animation_group="縣市", hover_name="縣市",
            size_max=48, color_discrete_map={"六都": "#3182ce", "其他縣市": "#ed8936"},
            hover_data={"行政區分類": True, "annual_births": ":,.0f", "male_births": ":,.0f",
                        "female_births": ":,.0f", "sex_ratio": ":.1f", "西元年": False},
            labels={"年平均房價所得比": "年平均房價所得比（倍）", "annual_cbr": "年粗出生率（‰）",
                    "annual_births": "新生兒數", "male_births": "男嬰數", "female_births": "女嬰數",
                    "sex_ratio": "新生兒性別比", "行政區分類": "行政區分類"},
        )
        fig.update_layout(hovermode="closest")
    else:
        fig = go.Figure()
        max_births = max(float(plot_df["annual_births"].max()), 1)
        size_ref = 2 * max_births / (48 ** 2)
        color_by_group = {"六都": "#3182ce", "其他縣市": "#ed8936"}
        for group, rows in plot_df.groupby("行政區分類", sort=False):
            custom = rows[["統計期間", "annual_births", "male_births", "female_births", "sex_ratio", "統計年數"]].to_numpy()
            fig.add_trace(go.Scatter(
                x=rows["年平均房價所得比"], y=rows["annual_cbr"], text=rows["縣市"],
                customdata=custom, mode="markers", name=group,
                marker=dict(size=rows["annual_births"], sizemode="area", sizeref=size_ref, sizemin=8,
                            color=color_by_group.get(group, "#718096"), opacity=0.78,
                            line=dict(color="white", width=1)),
                hovertemplate=(
                    "<b>%{text}</b><br>行政區分類：" + group + "<br>統計期間：%{customdata[0]}<br>"
                    "房價所得比：%{x:.2f} 倍<br>年粗出生率：%{y:.2f} ‰<br>"
                    "新生兒數：%{customdata[1]:,.0f} 人（男 %{customdata[2]:,.0f} / 女 %{customdata[3]:,.0f}）<br>"
                    "新生兒性別比：%{customdata[4]:.1f}<br>統計年數：%{customdata[5]} 年<extra></extra>"
                ),
            ))

        corr_r = plot_df["年平均房價所得比"].corr(plot_df["annual_cbr"])
        if show_trendline and len(plot_df) >= 2 and plot_df["年平均房價所得比"].nunique() > 1:
            x_vals = plot_df["年平均房價所得比"].to_numpy()
            y_vals = plot_df["annual_cbr"].to_numpy()
            slope, intercept = np.polyfit(x_vals, y_vals, 1)
            x_line = np.linspace(x_vals.min() - 0.3, x_vals.max() + 0.3, 100)
            fig.add_trace(go.Scatter(
                x=x_line, y=slope * x_line + intercept, mode="lines",
                name=f"全臺線性趨勢線 (r = {corr_r:.2f})",
                line=dict(color="#4A5568", width=2, dash="dash"), hoverinfo="skip",
            ))

    fig.update_layout(
        height=420, template="plotly_white", hovermode="closest",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title_text=""),
        xaxis=dict(showgrid=True, gridcolor="#EDF2F7", zeroline=False),
        yaxis=dict(showgrid=True, gridcolor="#EDF2F7", zeroline=False),
        margin=dict(l=40, r=30, t=80, b=50),
    )
    st.plotly_chart(fig, use_container_width=True)

    display_df = plot_df[["縣市", "行政區分類", "年平均房價所得比", "annual_cbr", "annual_births",
                            "male_births", "female_births", "sex_ratio"]].rename(columns={
        "縣市": "縣市", "年平均房價所得比": "房價所得比 (倍)", "annual_cbr": "年粗出生率 (‰)",
        "annual_births": "新生兒總數 (人)", "male_births": "男嬰數 (人)",
        "female_births": "女嬰數 (人)", "sex_ratio": "性別比",
    }).sort_values("房價所得比 (倍)", ascending=False)
    centered = display_df.style.format({
        "房價所得比 (倍)": "{:.2f}", "年粗出生率 (‰)": "{:.2f}",
        "新生兒總數 (人)": "{:,.0f}", "男嬰數 (人)": "{:,.0f}",
        "女嬰數 (人)": "{:,.0f}", "性別比": "{:.1f}",
    }).set_properties(**{"text-align": "center"}).set_table_styles(
        [{"selector": "th", "props": [("text-align", "center")] }]
    )
    st.dataframe(centered, use_container_width=True, hide_index=True)


def render_fertile():
    st.markdown(f"## 各縣市人口結構與出生率趨勢")
    data = load_fertile_data()
    counties = sorted(data["county"].unique())
    default_idx = counties.index("宜蘭縣") if "宜蘭縣" in counties else 0
    county_col, year_col = st.columns(2)
    with county_col:
        county = st.selectbox("選擇縣市", counties, index=default_idx, key="fertile_county",
                              label_visibility="collapsed")
    county_data = data[data["county"] == county].sort_values("year")
    with year_col:
        start, end = st.slider("年份範圍", int(county_data["year"].min()), int(county_data["year"].max()),
                               (int(county_data["year"].min()), int(county_data["year"].max())),
                               key="fertile_year_range", label_visibility="collapsed")
    view = county_data[county_data["year"].between(start, end)]
    latest = view.iloc[-1]
    first = view.iloc[0]
    ratio_diff = latest["fertile_ratio_pct"] - first["fertile_ratio_pct"]
    birth_diff = latest["birth_rate_permille"] - first["birth_rate_permille"]

    def metric_text(column, label, value, delta=None):
        delta_html = ""
        if delta is not None:
            amount, text = delta
            color = "#b23a48" if amount < 0 else "#14804a"
            delta_html = (
                f'<div style="margin-top:0.35rem;color:{color};font-size:0.9rem;">'
                f'{text}</div>'
            )
        column.markdown(
            f'<div style="width:100%;min-height:6rem;display:flex;flex-direction:column;'
            f'align-items:center;justify-content:center;text-align:center;">'
            f'<div style="width:100%;font-size:0.95rem;line-height:1.4;">{label}</div>'
            f'<div style="width:100%;font-size:2.2rem;font-weight:600;line-height:1.25;">{value}</div>'
            f'{delta_html}</div>',
            unsafe_allow_html=True,
        )

    metric_columns = st.columns(3, gap="large")
    metric_text(metric_columns[0], f"{int(latest['year'])} 年可生育女性佔比",
                f"{latest['fertile_ratio_pct']:.2f} %",
                (ratio_diff, f"{ratio_diff:+.2f} % (較{int(first['year'])})"))
    metric_text(metric_columns[1], f"{int(latest['year'])} 年粗出生率",
                f"{latest['birth_rate_permille']:.2f} ‰",
                (birth_diff, f"{birth_diff:+.2f} ‰ (較{int(first['year'])})"))
    metric_text(metric_columns[2], f"{int(latest['year'])} 年新生兒數",
                f"{int(latest['births']):,} 人")

    st.write("")
    st.plotly_chart(county_fertile_fig(county, height=400, year_range=(start, end)), use_container_width=True)
    
    display_df = view[["year", "mid_year_population", "fertile_women", "fertile_ratio_pct", "births",
                        "birth_rate_permille"]].copy()
    display_df.columns = ["年份", "年中總人口", "可生育女性人口", "可生育女性佔比(%)", "出生數", "粗出生率(‰)"]
    centered = display_df.style.set_properties(**{"text-align": "center"}).set_table_styles(
        [{"selector": "th", "props": [("text-align", "center")]}]
    )
    st.dataframe(centered, use_container_width=True, hide_index=True)


def render_wages():
    st.markdown(f"## 台灣各縣市實質月提繳工資")
    st.caption("2016–2025 年｜勞退新制平均月提繳工資，以全國 CPI 換算為 2021 年新台幣。")
    path = ROOT / "縣市工資與物價.xlsx"
    if not path.exists():
        st.error("請將「縣市工資與物價.xlsx」放在 app.py 的同一個資料夾。")
        return
    data = load_wage_data(path.stat().st_mtime_ns)
    default_counties = [name for name in ["臺北市", "新竹市"] if name in data["縣市"].unique()]
    selected = st.multiselect("選擇縣市（可複選）", data["縣市"].unique().tolist(),
                              default=default_counties, key="wage_counties", label_visibility="collapsed")
    if not selected:
        st.info("請選擇至少一個縣市以顯示折線圖。")
        return
    view = data[data["縣市"].isin(selected)]
    st.markdown("<div style='height: 2rem'></div>", unsafe_allow_html=True)
    st.vega_lite_chart(view, wage_chart_spec(selected, height=380), use_container_width=True)


def render_marriage():
    st.markdown(f"## 結婚率與出生率")
    nat, legit, intl = load_marriage_data()

    def style(fig, height=430, legend=True):
        fig.update_layout(
            height=height, font=dict(family=FONT, size=14), margin=dict(l=10, r=10, t=30, b=10),
            plot_bgcolor="white", hovermode="x unified" if legend else "closest",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""),
        )
        fig.update_xaxes(showgrid=False, linecolor="#cccccc")
        fig.update_yaxes(gridcolor="#eeeeee", zeroline=False)
        return fig

    def show_chart(number, kind, title, fig, explanation, table=None, key=None):
        tooltip_text = html.escape(explanation.replace("**", ""))
        st.markdown(
            f'<div class="marriage-chart-heading">'
            '<span class="marriage-read-tip" tabindex="0" role="button" aria-label="怎麼讀">'
            '<span class="marriage-read-tip-icon">?</span>'
            f'<span class="marriage-read-tip-bubble"><strong>怎麼讀：</strong> {tooltip_text}</span>'
            '</span></div>',
            unsafe_allow_html=True,
        )
        st.plotly_chart(fig, width="stretch", key=key, config={"displaylogo": False})
        if table is not None:
            with st.expander("查看本圖資料表"):
                st.dataframe(table, hide_index=True, use_container_width=True)

    def corr_text(r):
        absolute = abs(r)
        strength = ("非常強" if absolute >= .8 else "強" if absolute >= .6 else
                    "中等" if absolute >= .4 else "弱" if absolute >= .2 else "幾乎沒有")
        return f"r = {r:.2f}（{strength}的{'正' if r >= 0 else '負'}相關）" if absolute >= .2 else f"r = {r:.2f}（幾乎沒有相關）"

    def trendline(x, y):
        slope, intercept = np.polyfit(x, y, 1)
        xs = np.linspace(min(x), max(x), 50)
        return xs, slope * xs + intercept

    # 圖 1 與圖 2 共用全國年份範圍
    st.markdown("#### 粗結婚率 vs 粗出生率")
    years = st.slider("年份範圍", 1975, 2025, (1975, 2025), key="marriage_national_years", label_visibility="collapsed")
    d = nat[nat.year.between(*years)]
    fig = go.Figure()
    fig.add_scatter(x=d.year, y=d.cmr, name="粗結婚率", line=dict(color=C_MARRY, width=2),
                    hovertemplate="%{y:.2f}‰")
    fig.add_scatter(x=d.year, y=d.cbr, name="粗出生率", line=dict(color=C_BIRTH, width=2),
                    hovertemplate="%{y:.2f}‰")
    for year in DRAGON_YEARS:
        if years[0] <= year <= years[1]:
            fig.add_vline(x=year, line=dict(color="#cccccc", dash="dot", width=1))
            fig.add_annotation(x=year, y=1, yref="paper", text="龍年", showarrow=False,
                                font=dict(size=11, color="#666"), yanchor="bottom")
    fig.update_yaxes(title="每千人口（‰）", rangemode="tozero")
    table = d[["year", "marriages", "cmr", "births", "cbr"]].rename(columns={
        "year": "年", "marriages": "結婚對數", "cmr": "粗結婚率‰", "births": "出生數", "cbr": "粗出生率‰"})
    show_chart(1, "折線圖", "粗結婚率與粗出生率（全國）", style(fig),
                "兩條線單位相同（每千人口），可直接比較。注意兩線越來越接近：1975 年出生率是結婚率的 2.4 倍，"
                "到 2025 年幾乎相等，表示「每對結婚對應的出生數」也在減少。",
                key="marriage_chart_1")

    r = d.cmr.corr(d.cbr)
    fig = px.scatter(d, x="cmr", y="cbr", color="year", color_continuous_scale=BLUE_SEQ[1:],
                        hover_data={"year": True, "cmr": ":.2f", "cbr": ":.2f"},
                        labels={"cmr": "粗結婚率（‰）", "cbr": "粗出生率（‰）", "year": "年"})
    fig.update_traces(marker=dict(size=10, line=dict(width=1, color="white")))
    if len(d) >= 2:
        xs, ys = trendline(d.cmr, d.cbr)
        fig.add_scatter(x=xs, y=ys, mode="lines", line=dict(color=C_GRAY, dash="dash", width=2),
                        name="趨勢線", hoverinfo="skip", showlegend=False)
    for year in [1976, 2000, 2012, 2025]:
        if year in d.year.values:
            row = d[d.year == year].iloc[0]
            fig.add_annotation(x=row.cmr, y=row.cbr, text=str(year), showarrow=False,
                                yshift=12, font=dict(size=11, color="#444"))
    r_text = corr_text(r) if pd.notna(r) else "相關係數無法計算"
    show_chart(2, f"散點圖", f"每一年的粗結婚率 vs 粗出生率（{years[0]}–{years[1]}，{r_text}）",
                style(fig, legend=False),
                "每個點是一年，顏色越深代表年份越近。點大致沿著灰色趨勢線排列，代表結婚率高的年份，出生率通常也高。"
                "但相關不等於因果：兩者都可能同時受到經濟、人口結構等因素影響。",
                key="marriage_chart_2")
    with st.expander("查看粗結婚率與粗出生率資料表"):
        st.dataframe(table, hide_index=True, use_container_width=True)

    # 圖 7：婚生與非婚生出生數
    st.divider()
    st.markdown("#### 婚生 vs 非婚生")
    st.caption("資料為「按登記日期」統計（此表按發生日期只從 1998 年開始）；2025 年按登記出生數 107,812 人，與按發生的 105,676 人略有差異。")
    year_range = st.slider("年份範圍", 1976, 2025, (1976, 2025), key="marriage_legitimacy_years", label_visibility="collapsed")
    d = legit[legit.year.between(*year_range)]
    fig = go.Figure()
    fig.add_scatter(x=d.year, y=d.marital, name="婚生", stackgroup="one",
                    line=dict(color=C_MARRY, width=0.5), fillcolor="rgba(37,125,224,0.75)",
                    hovertemplate="%{y:,.0f} 人")
    fig.add_scatter(x=d.year, y=d.nonmarital, name="非婚生", stackgroup="one",
                    line=dict(color=C_BIRTH, width=0.5), fillcolor="rgba(244,114,48,0.9)",
                    hovertemplate="%{y:,.0f} 人")
    fig.update_yaxes(title="出生數（人）", tickformat=",")
    style(fig)
    explanation = ("整塊面積是每年總出生數，藍色是婚生、橘色是非婚生。總出生數從 40 萬人以上降到約 10 萬人，"
                   "但橘色始終只是薄薄一層——出生數的減少幾乎全部來自婚生子女的減少。")
    table = d[["year", "total", "marital", "nonmarital", "abandoned"]].rename(columns={
        "year": "年", "total": "出生數", "marital": "婚生", "nonmarital": "非婚生", "abandoned": "無依兒童"})
    show_chart(7, "區域圖（堆疊）", "出生數：婚生 vs 非婚生", fig, explanation, table, "marriage_chart_7")

    # 圖 9：跨國非婚生比例
    st.divider()
    st.markdown("#### 跨國非婚生比例")
    st.caption("各國最新年份不同（標在國名旁），比較時請留意。美國採 CDC 數字，分母是全部出生數。"
                    "台灣、日本、南韓取同一年（2025）。以色列主要為猶太裔婦女的數字（OECD 註）。")
    oecd_avg = intl[intl.country_en == "OECD average"].iloc[-1]
    world = (intl[intl.country_en != "OECD average"].sort_values("year").groupby("country").tail(1)
                .query("year >= 2018").sort_values("nonmarital_share").copy())
    world["label"] = world.country + "（" + world.year.astype(str) + "）"
    latest = world.set_index("country").nonmarital_share
    groups = {"台灣": (["台灣"], C_BIRTH), "日本、南韓": (["日本", "南韓"], C_THIRD)}
    named = [country for countries, _ in groups.values() for country in countries]
    groups["其他國家"] = (world.loc[~world.country.isin(named), "country"].tolist(), "#c4c4c4")
    fig = go.Figure()
    for name, (countries, color) in groups.items():
        group_data = world[world.country.isin(countries)]
        fig.add_bar(x=group_data.nonmarital_share, y=group_data.label, orientation="h", name=name,
                    marker_color=color, customdata=group_data[["source"]],
                    hovertemplate="%{y}：%{x:.1f}%<br>來源：%{customdata[0]}<extra></extra>")
    fig.add_vline(x=oecd_avg.nonmarital_share, line=dict(color="#555555", dash="dash", width=1.5))
    for row in world.itertuples():
        fig.add_annotation(x=row.nonmarital_share, y=row.label, text=f"{row.nonmarital_share:.1f}",
                            showarrow=False, xanchor="left", xshift=2, bgcolor="white", borderpad=0,
                            font=dict(size=12, color="#333333"))
    fig.add_annotation(x=oecd_avg.nonmarital_share, y=1.5, xanchor="left", xshift=6, showarrow=False,
                        text=f"OECD 平均 {oecd_avg.nonmarital_share:.1f}%（{oecd_avg.year}）",
                        font=dict(size=13, color="#444444"))
    style(fig, 1020)
    fig.update_layout(hovermode="closest", bargap=0.25)
    fig.update_xaxes(title="非婚生占全部出生數的比例（%）", range=[0, 95], showgrid=True, gridcolor="#eeeeee")
    fig.update_yaxes(categoryorder="array", categoryarray=world.label.tolist(), showgrid=False,
                        tickfont=dict(size=12), dtick=1)
    low = world[(world.nonmarital_share < 10) & ~world.country.isin(named)]
    low_text = "、".join(f"{row.country} {row.nonmarital_share:.1f}%" for row in low[::-1].itertuples())
    explanation = (
        f"東亞三國都不到 6%（台灣 {latest['台灣']:.1f}%、日本 {latest['日本']:.1f}%、南韓 {latest['南韓']:.1f}%）；"
        f"歐美大多在 20–60%，{len(world)} 國中有 {(latest >= 40).sum()} 國在 40% 以上。"
        "在歐美，不結婚也常生小孩，結婚變少不一定等於出生變少；在東亞，婚姻幾乎是生育的前提，所以結婚變少，出生也跟著變少。"
        f"但低比例並非東亞獨有，{low_text} 也很低。"
        "另外，歐美的「非婚生」很大一部分是同居伴侶一起生育（OECD），**不等於單親**。"
    )
    table = world[::-1][["country", "year", "nonmarital_share", "source"]].round(1).rename(columns={
        "country": "國家", "year": "年份", "nonmarital_share": "非婚生比例%", "source": "資料來源"})
    show_chart(9, "水平長條圖", f"台灣 vs 其他國家：非婚生子女比例（{len(world)} 國，各國最新年份）",
                fig, explanation, table, "marriage_chart_9")


def render_age():
    st.markdown(f"## 各年齡段生育比例")
    st.markdown("<div style='height: 1.5rem'></div>", unsafe_allow_html=True)

    data = load_age_data()
    years = list(data.columns[2:])
    selected_years = st.multiselect("請選擇年份", years,
                                    default=["1970", "1980", "1990", "2000", "2010", "2020"],
                                    key="age_selected_years", label_visibility="collapsed")
    stack_style = st.selectbox("Stack Style", ["layered", "center", "normalize"], key="age_stack_style", label_visibility="collapsed")
    if not selected_years:
        st.info("請至少選擇一個年份以顯示圖表。")
        return

    st.markdown("<div style='height: 2.5rem'></div>", unsafe_allow_html=True)
    st.area_chart(data, x="年齡", y=selected_years, stack=stack_style)


with st.sidebar:
    st.markdown(
        """<style>
        [data-testid="stMainBlockContainer"] {
            padding-top: 3.5rem !important;
            padding-left: 2rem !important;
            padding-right: 2rem !important;
            width: 100% !important;
            max-width: 100% !important;
            min-width: 0 !important;
            box-sizing: border-box !important;
            overflow-x: hidden !important;
        }
        div[data-testid="column"] { min-width: 0 !important; }
        section[data-testid="stSidebar"] { width: 220px !important; min-width: 220px !important; }
        section[data-testid="stSidebar"] > div { width: 220px !important; }
        .st-key-home_map_panel,
        .st-key-home_topic_scroll,
        .st-key-birth_map {
            min-width: 0 !important;
            max-width: 100% !important;
            box-sizing: border-box !important;
        }
        .home_topic_scroll_v2 {
            padding-top: 3rem !important;
        }
        .st-key-birth_map iframe { max-width: 100% !important; }
        .marriage-chart-heading {
            width: 100%;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            margin: 0.8rem 0 0.35rem;
        }
        .marriage-chart-heading h4 {
            margin: 0;
            font-size: 1.2rem;
            line-height: 1.4;
        }
        .marriage-read-tip {
            position: relative;
            display: inline-flex;
            flex: 0 0 auto;
            margin-left: auto;
            vertical-align: middle;
        }
        .marriage-read-tip-icon {
            width: 1.35rem;
            height: 1.35rem;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            border: 1px solid #64748b;
            border-radius: 50%;
            color: #475569;
            font-size: 0.9rem;
            font-weight: 700;
            cursor: help;
        }
        .marriage-read-tip-bubble {
            visibility: hidden;
            opacity: 0;
            position: absolute;
            z-index: 9999;
            left: auto;
            right: 0;
            bottom: calc(100% + 0.55rem);
            width: min(32rem, calc(100vw - 3rem));
            max-width: calc(100vw - 3rem);
            max-height: calc(100vh - 2rem);
            overflow-y: auto;
            padding: 0.8rem 1rem;
            border-radius: 0.55rem;
            background: #1f2937;
            color: white;
            font-size: 0.9rem;
            font-weight: 400;
            line-height: 1.55;
            white-space: normal;
            box-shadow: 0 6px 20px rgba(0, 0, 0, 0.2);
            transition: opacity 120ms ease;
            pointer-events: none;
        }
        .marriage-read-tip:hover .marriage-read-tip-bubble,
        .marriage-read-tip:focus .marriage-read-tip-bubble,
        .marriage-read-tip:focus-within .marriage-read-tip-bubble {
            visibility: visible;
            opacity: 1;
        }
        </style>""",
        unsafe_allow_html=True,
    )
    st.title("台灣出生率因素")
    page = st.radio("導覽", PAGES, label_visibility="collapsed")

if page == "首頁":
    render_home()
elif page == "出生率":
    render_birthrate()
elif page == "房價":
    render_house()
elif page == "可生育女性人口":
    render_fertile()
elif page == "實質薪資":
    render_wages()
elif page == "結婚率":
    render_marriage()
else:
    render_age()
