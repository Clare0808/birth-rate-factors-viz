from pathlib import Path
import html

import altair as alt
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pydeck as pdk
import streamlit as st


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
COUNTIES = [
    "新北市", "臺北市", "桃園市", "臺中市", "臺南市", "高雄市", "基隆市", "新竹市",
    "嘉義市", "新竹縣", "苗栗縣", "彰化縣", "南投縣", "雲林縣", "嘉義縣", "屏東縣",
    "宜蘭縣", "花蓮縣", "臺東縣", "澎湖縣", "金門縣", "連江縣",
]
PAGES = ["首頁", "出生率", "房價", "可生育女性人口", "實質薪資", "結婚率", "各年齡段生育比例"]
COLORS = {"birth": "#E94F92", "fertile": "#8056C8", "house": "#4BB9DD", "wage": "#8B5ACB", "marriage": "#F4A62A"}
C_MARRY = "#8056C8"
C_BIRTH = "#E94F92"
C_THIRD = "#F4A62A"
C_GRAY = "#9AA2B1"
PAPER = "#FFFFFF"
PAGE_BG = "#FCECF4"
INK = "#30384A"
MUTED = "#858B99"
GRID = "#ECEEF3"
FONT = "Noto Sans TC, Microsoft JhengHei, PingFang TC, WenQuanYi Zen Hei, sans-serif"
DRAGON_YEARS = [1976, 1988, 2000, 2012, 2024]

st.set_page_config(page_title="台灣出生率因素整合視覺化", layout="wide")


@st.cache_data
def load_map_data():
    data = pd.read_csv(DATA_DIR / "birth_rate_map_data.csv", encoding="utf-8-sig")
    for column in ("year", "month", "births", "male_births", "female_births"):
        data[column] = pd.to_numeric(data[column], errors="raise")
    for column in ("crude_birth_rate_permille", "longitude", "latitude"):
        data[column] = pd.to_numeric(data[column], errors="raise")
    return data


@st.cache_data
def load_fertile_data():
    data = pd.read_csv(DATA_DIR / "可生育女性資料.csv", encoding="utf-8-sig")
    data["fertile_ratio_pct"] = data["fertile_women"] / data["mid_year_population"] * 100
    data["other_ratio_pct"] = 100 - data["fertile_ratio_pct"]
    return data


@st.cache_data
def load_house_data():
    data = pd.read_csv(DATA_DIR / "106至114年_各縣市房價所得比_長表(Streamlit專用).csv", encoding="utf-8-sig")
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
    path = DATA_DIR / "縣市工資與物價.xlsx"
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
    data = pd.read_csv(DATA_DIR / "fertility_rate.csv", skiprows=9, nrows=8, encoding="utf-8-sig")
    data.columns = ["推估情境", "年齡"] + list(data.columns[2:])
    data = data.iloc[1:].reset_index(drop=True)
    data = data[data["年齡"].notna()].copy()
    data["年齡"] = data["年齡"].astype(str)
    for year in data.columns[2:]:
        data[year] = pd.to_numeric(data[year], errors="coerce")
    return data


@st.cache_data
def load_marriage_data():
    data_dir = DATA_DIR / "marriage_data"
    return (
        pd.read_csv(data_dir / "national_annual.csv"),
        pd.read_csv(data_dir / "birth_legitimacy.csv"),
        pd.read_csv(data_dir / "intl_nonmarital.csv"),
    )


@st.cache_data
def load_marriage_county_data():
    data_dir = DATA_DIR / "marriage_data"
    return (
        pd.read_csv(data_dir / "county_annual.csv"),
        pd.read_csv(data_dir / "county_legitimacy.csv"),
    )


def chart_layout(fig, height=300):
    fig.update_layout(
        height=height,
        margin=dict(l=18, r=14, t=36, b=18),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        hovermode="x unified",
        font=dict(family=FONT, color=INK),
        plot_bgcolor=PAPER,
        paper_bgcolor=PAPER,
    )
    fig.update_xaxes(showgrid=False, linecolor="#E2E5EC", tickfont=dict(color=MUTED), title_font=dict(color=INK))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickfont=dict(color=MUTED), title_font=dict(color=INK))
    return fig


def pink_table_header(styler):
    return styler.set_table_styles(
        [{"selector": "th", "props": [
            ("background-color", COLORS["birth"]),
            ("color", "#FFFFFF"),
            ("font-weight", "600"),
        ]}],
        overwrite=False,
    )


READ_TIP_INDEX = 0


def read_tip_markup(explanation):
    global READ_TIP_INDEX
    READ_TIP_INDEX += 1
    anchor_name = f"--read-tip-{READ_TIP_INDEX}"
    tooltip_text = html.escape(explanation.replace("**", ""))
    return (
        f'<span class="marriage-read-tip" style="anchor-name:{anchor_name};" tabindex="0" role="button" aria-label="怎麼讀">'
        '<span class="marriage-read-tip-icon">?</span>'
        f'<span class="marriage-read-tip-bubble" style="position-anchor:{anchor_name};">'
        f'<strong>怎麼讀：</strong> {tooltip_text}</span>'
        '</span>'
    )


def render_read_tip(explanation):
    st.markdown(
        f'<div class="marriage-chart-heading">{read_tip_markup(explanation)}</div>',
        unsafe_allow_html=True,
    )


def render_home_heading(title, explanation, heading_class="home-map-heading"):
    title = html.escape(title)
    st.markdown(
        f'<div class="home-inline-heading {heading_class}">'
        f'<h4>{title}</h4>'
        f'{read_tip_markup(explanation)}</div>',
        unsafe_allow_html=True,
    )


def county_fertile(county):
    data = load_fertile_data()
    return data[data["county"] == county].sort_values("year")


def county_house(county):
    data = load_house_data()
    return data[data["縣市"] == county].sort_values("西元年")


def county_wages(county):
    path = DATA_DIR / "縣市工資與物價.xlsx"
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
                  color_discrete_sequence=["#4BB9DD", "#F4A62A", "#8B5ACB", COLORS["birth"]])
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


def county_fertile_fig(county, height=230, year_range=None, show_legend=True, show_title=True):
    data = county_fertile(county)
    if year_range is not None:
        data = data[data["year"].between(*year_range)]
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Scatter(
            x=data["year"], y=data["fertile_ratio_pct"],
            name="可生育女性佔總人口比例 (%)", mode="lines", stackgroup="pop_share",
            fillcolor="rgba(128, 86, 200, 0.28)", line=dict(color=COLORS["fertile"], width=2.5),
        ), secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=data["year"], y=data["other_ratio_pct"], name="其他人口佔比 (%)",
            mode="lines", stackgroup="pop_share", fillcolor="rgba(75, 185, 221, 0.08)",
            line=dict(color="rgba(75, 185, 221, 0.20)", width=1),
        ), secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=data["year"], y=data["birth_rate_permille"], name="出生率 (‰)",
            mode="lines+markers+text", text=[f"{value:.2f}" for value in data["birth_rate_permille"]],
            textposition="top center", textfont=dict(color="#C43F79", size=11),
            line=dict(color=COLORS["birth"], width=3),
            marker=dict(size=9, color=COLORS["birth"], line=dict(color=PAPER, width=1.5)),
        ), secondary_y=True,
    )
    fig.update_layout(
        template="plotly_white", paper_bgcolor=PAPER, plot_bgcolor=PAPER,
        title=(dict(text=f"<b>{county}｜歷年可生育女性人口佔比與出生率趨勢 (2016–2025)</b>",
                    font=dict(size=1, color=INK)) if show_title else None),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                    font=dict(size=12, color=MUTED)),
        showlegend=show_legend,
        margin=dict(l=20, r=20, t=70 if show_title else 16, b=20), height=height,
    )
    fig.update_xaxes(title_text="年份", dtick=1, showgrid=True,
                     gridcolor=GRID, zeroline=False, tickfont=dict(color=MUTED), title_font=dict(color=INK))
    fig.update_yaxes(title_text="人口結構佔比 (%)", range=[0, 100],
                     title_font=dict(color=COLORS["fertile"]), tickfont=dict(color=COLORS["fertile"]),
                     showgrid=True, gridcolor=GRID, secondary_y=False)
    fig.update_yaxes(title_text="出生率 (‰)", title_font=dict(color=COLORS["birth"]),
                     tickfont=dict(color=COLORS["birth"]), showgrid=False, secondary_y=True)
    return fig


def wage_chart_spec(selected, height=380, show_legend=True, county_colors=None):
    # 固定縣市與顏色的對應，只在圖例列出已選縣市。首頁沿用原本的紫色。
    colors = [county_colors[name] for name in selected] if county_colors else [COLORS["wage"]]
    return {
        "mark": {"type": "line", "point": True},
        "height": height,
        "encoding": {
            "x": {"field": "年度", "type": "ordinal", "title": "年度"},
            "y": {"field": "實質工資", "type": "quantitative",
                  "title": "元／月（2021 年幣值）", "scale": {"zero": False}},
            "color": {"field": "縣市", "type": "nominal", "sort": selected,
                      "scale": {"domain": selected, "range": colors},
                      "legend": {} if show_legend else None},
            "tooltip": [
                {"field": "縣市", "type": "nominal"},
                {"field": "年度", "type": "ordinal"},
                {"field": "實質工資", "type": "quantitative", "format": ",d", "title": "實質月提繳工資（元）"},
                {"field": "名目工資", "type": "quantitative", "format": ",d", "title": "名目月提繳工資（元）"},
            ],
        },
        "config": {
            "background": PAPER,
            "view": {"fill": PAPER, "stroke": None},
            "font": FONT,
            "axis": {"labelColor": MUTED, "titleColor": INK, "domainColor": "#E2E5EC", "gridColor": GRID},
            "legend": {"labelColor": INK, "titleColor": INK},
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
    series = [("出生人數", "births", [233, 79, 146], -0.018),
              ("男性出生人數", "male_births", [75, 185, 221], 0),
              ("女性出生人數", "female_births", [244, 166, 42], 0.018)]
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
                 "style": {"backgroundColor": "#30384A", "color": "#FFFFFF"}},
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
            map_explanation = (
                "上方年月滑桿可切換資料月份；每個縣市的三根柱分別代表出生人數、男嬰數與女嬰數，柱高代表人數，滑鼠停留可看詳細數值。"
                "點選縣市後，右側會切換為該縣市的可生育女性人口與實質薪資圖表。"
            )
            selected_on_map, map_month, period_label = render_map(st.session_state["map_period"])
            if selected_on_map in COUNTIES:
                st.session_state["selected_county"] = selected_on_map
            county = st.session_state.get("selected_county", "臺北市")

            with controls:
                render_home_heading(f"目前檢視縣市：{county}", map_explanation)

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
        with st.container(height=600, border=False, key="home_topic_scroll_v2"):
            with st.container(key="home_fertile_card"):
                render_home_heading(
                    "可生育女性人口",
                    "橫軸是年份；紫色區域顯示可生育女性佔總人口比例，粉紅線顯示粗出生率。"
                    "左側縱軸為人口比例（%），右側縱軸為粗出生率（‰），兩者刻度不同，請分別看趨勢。",
                    heading_class="home-chart-heading",
                )
                st.plotly_chart(county_fertile_fig(county, height=360, show_legend=False, show_title=False), use_container_width=True,
                                config={"displayModeBar": False})
            with st.container(key="home_wage_card"):
                render_home_heading(
                    "實質薪資",
                    "橫軸是年度，縱軸是實質月提繳工資（2021 年幣值，元／月）。名目工資已依全國 CPI 換算，"
                    "調整物價變動後可比較不同年度的實質工資水準。",
                    heading_class="home-chart-heading",
                )
                wage_data = county_wages(county)
                if wage_data.empty:
                    st.info(f"沒有 {county} 的實質薪資資料。")
                else:
                    st.vega_lite_chart(wage_data, wage_chart_spec([county], height=240, show_legend=False),
                                       use_container_width=True)


def render_birthrate(key_prefix="", show_summary=True, show_table=True):
    st.markdown(f"## 台灣各縣市出生率變動趨勢")
    # st.caption("以全台灣為預設，可切換查看單一縣市；粗出生率單位為每千人。")
    data = load_fertile_data()
    counties = ["全台灣"] + sorted(data["county"].unique())
    county_col, year_col = st.columns(2)
    with county_col:
        county = st.selectbox("選擇縣市", counties, index=0, key=f"{key_prefix}birthrate_county",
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
                               key=f"{key_prefix}birthrate_year_range", label_visibility="collapsed")
    view = county_data[county_data["year"].between(start, end)]
    if show_summary:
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
    with st.container(border=False, key="birthrate_chart_panel"):
        read_tip = (
            "折線上的點代表各年度；橫軸是年份，縱軸是粗出生率（每千人）。上方可選縣市與年份範圍，數據卡顯示所選範圍最後一年的統計值。"
            if show_summary else
            "折線上的點代表各年度；橫軸是年份，縱軸是粗出生率（每千人）。上方可選縣市與年份範圍，圖表會依選取的期間更新。"
        )
        render_read_tip(
            read_tip + "選擇全台灣時，數據採全國年度統計。"
        )
        st.plotly_chart(chart_layout(fig, 400), use_container_width=True)

    if show_table:
        with st.expander("檢視數據明細"):
            table_columns = ["year", "births", "mid_year_population", "birth_rate_permille"]
            if "fertile_women" in view.columns:
                table_columns.insert(3, "fertile_women")
            display_table = view[table_columns].rename(columns={
                "year": "年份", "births": "出生數", "mid_year_population": "年中人口",
                "fertile_women": "可生育女性人口", "birth_rate_permille": "粗出生率（‰）",
            })
            centered_table = pink_table_header(display_table.style.set_properties(**{"text-align": "center"}).set_table_styles(
                [{"selector": "th", "props": [("text-align", "center")]}]
            ))
            st.dataframe(centered_table, use_container_width=True, hide_index=True)


def render_house():
    st.markdown(f"## 台灣各縣市房價變動趨勢")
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
            animation_frame="西元年", animation_group="縣市", hover_name="縣市",text="縣市",
            size_max=48, color_discrete_map={"六都": COLORS["house"], "其他縣市": COLORS["birth"]},
            hover_data={"行政區分類": True, "annual_births": ":,.0f", "male_births": ":,.0f",
                        "female_births": ":,.0f", "sex_ratio": ":.1f", "西元年": False},
            labels={"年平均房價所得比": "年平均房價所得比（倍）", "annual_cbr": "年粗出生率（‰）",
                    "annual_births": "新生兒數", "male_births": "男嬰數", "female_births": "女嬰數",
                    "sex_ratio": "新生兒性別比", "行政區分類": "行政區分類"},
        )
        fig.update_traces(
            textposition="top center",
            textfont=dict(size=11, color=INK),
        )
        fig.update_layout(hovermode="closest")
    else:
        fig = go.Figure()
        max_births = max(float(plot_df["annual_births"].max()), 1)
        size_ref = 2 * max_births / (48 ** 2)
        color_by_group = {"六都": COLORS["house"], "其他縣市": COLORS["birth"]}
        for group, rows in plot_df.groupby("行政區分類", sort=False):
            custom = rows[["統計期間", "annual_births", "male_births", "female_births", "sex_ratio", "統計年數"]].to_numpy()
            fig.add_trace(go.Scatter(
                x=rows["年平均房價所得比"], y=rows["annual_cbr"], text=rows["縣市"],
                customdata=custom, mode="markers+text", name=group,
                textposition="top center",
                textfont=dict(size=11, color="#1A202C"),
                marker=dict(size=rows["annual_births"], sizemode="area", sizeref=size_ref, sizemin=8,
                            color=color_by_group.get(group, COLORS["fertile"]), opacity=0.82,
                            line=dict(color=PAPER, width=1)),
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
                line=dict(color=C_GRAY, width=2, dash="dash"), hoverinfo="skip",
            ))

    fig.update_layout(
        height=420, template="plotly_white", hovermode="closest",
        font=dict(family=FONT, color=INK), paper_bgcolor=PAPER, plot_bgcolor=PAPER,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title_text=""),
        xaxis=dict(showgrid=True, gridcolor=GRID, zeroline=False, tickfont=dict(color=MUTED), title_font=dict(color=INK)),
        yaxis=dict(showgrid=True, gridcolor=GRID, zeroline=False, tickfont=dict(color=MUTED), title_font=dict(color=INK)),
        margin=dict(l=40, r=30, t=80, b=50),
    )
    with st.container(border=False, key="house_chart_panel"):
        render_read_tip(
            "每個點代表一個縣市：橫軸是房價所得比，縱軸是年粗出生率，泡泡大小代表新生兒數，顏色區分六都與其他縣市。"
            "指定年度與多年平均模式會依勾選狀態顯示全臺線性趨勢；歷年動態播放模式可用播放列觀察各縣市逐年變化。"
            "趨勢呈現相關性，不能單獨解讀為因果。"
        )
        st.plotly_chart(fig, use_container_width=True)

    with st.expander("檢視數據明細"):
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
        st.dataframe(pink_table_header(centered), use_container_width=True, hide_index=True)


def metric_text(column, label, value, delta=None):
    delta_html = ""
    if delta is not None:
        amount, text = delta
        color = "#CB3F7D" if amount < 0 else "#5D9A70"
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


def render_fertile():
    st.markdown(f"## 台灣各縣市人口結構與出生率趨勢")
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
    with st.container(border=False, key="fertile_chart_panel"):
        render_read_tip(
            "橫軸為年份。左側縱軸顯示人口結構比例，可生育女性與其他人口合計為 100%；右側縱軸顯示粗出生率（‰）。"
            "紫色區域代表可生育女性佔比，粉紅線代表出生率。兩者使用不同刻度，請分別觀察各自的變化趨勢。"
        )
        st.plotly_chart(county_fertile_fig(county, height=400, year_range=(start, end)), use_container_width=True)

    with st.expander("檢視數據明細"):
        display_df = view[["year", "mid_year_population", "fertile_women", "fertile_ratio_pct", "births",
                            "birth_rate_permille"]].copy()
        display_df.columns = ["年份", "年中總人口", "可生育女性人口", "可生育女性佔比(%)", "出生數", "粗出生率(‰)"]
        centered = display_df.style.set_properties(**{"text-align": "center"}).set_table_styles(
            [{"selector": "th", "props": [("text-align", "center")]}]
        )
        st.dataframe(pink_table_header(centered), use_container_width=True, hide_index=True)


def render_wage_scatter(wages, county_colors):
    st.markdown("### 實質薪資與粗出生率")
    # 年度人口表未分列新竹市、嘉義市，統一用完整 12 個月的粗出生率估算。
    annual = (
        load_map_data().groupby(["year", "county"], as_index=False)
        .agg(月份數=("month", "nunique"), 筆數=("month", "size"),
             粗出生率=("crude_birth_rate_permille", lambda rates: rates.sum(min_count=12)))
        .query("月份數 == 12 and 筆數 == 12")
        .rename(columns={"year": "年度", "county": "縣市"})
    )
    paired = wages.merge(annual, on=["年度", "縣市"], validate="one_to_one").dropna(
        subset=["實質工資", "粗出生率"]
    )
    if paired.empty:
        st.info("目前沒有可配對的薪資與出生率資料。")
        return
    mode = st.radio("比較方式", ["同一年比較各縣市", "同一縣市比較歷年"],
                    horizontal=True, key="wage_scatter_mode")
    by_year = mode == "同一縣市比較歷年"
    options = sorted(paired["縣市"].unique())
    if by_year:
        county = st.selectbox("比較縣市", options, index=options.index("臺北市") if "臺北市" in options else 0,
                              key="wage_scatter_county")
        history = paired[paired["縣市"] == county].sort_values("年度")
        years = history["年度"].tolist()
        start, end = st.select_slider("比較年份範圍", options=years, value=(years[0], years[-1]),
                                      key="wage_scatter_period")
        view = history[history["年度"].between(start, end)]
        scope = f"{county} · {start}–{end} 年 · 每個點代表一個年度，顏色越深代表年份越近。"
        question = f"在{county}，實質薪資較高的年份，粗出生率是否也較高？"
        color = {"field": "年度", "type": "ordinal", "scale": {"scheme": {"name": "purples", "extent": [0.35, 1]}},
                 "legend": {"orient": "bottom", "title": "年度"}}
    else:
        years = sorted(paired["年度"].unique().tolist())
        year = st.select_slider("比較年度", options=years, value=years[-1], key="wage_scatter_year")
        counties = st.multiselect("篩選縣市（留空顯示全部）", options, key="wage_scatter_counties")
        view = paired[paired["年度"] == year]
        if counties:
            view = view[view["縣市"].isin(counties)]
        names = view["縣市"].tolist()
        scope = f"{year} 年 · 每個點代表一個縣市。{len(names)} 個縣市等權平均，年增減以相同縣市比較。"
        question = f"{year} 年實質薪資較高的縣市，粗出生率是否也較高？"
        color = {"field": "縣市", "type": "nominal", "legend": None,
                 "scale": {"domain": names, "range": [county_colors[name] for name in names]}}
    if view.empty:
        st.info("所選縣市在此年度沒有可比較的資料。")
        return

    x, y = view["實質工資"], view["粗出生率"]
    layers = []
    if len(view) >= 3 and x.nunique() > 1 and y.nunique() > 1:
        layers.append({
            "transform": [{"regression": "粗出生率", "on": "實質工資"}],
            "mark": {"type": "line", "color": INK, "strokeDash": [6, 4], "strokeWidth": 2},
        })
        correlation = x.corr(y)
    else:
        correlation = None

    st.caption(scope)
    wage_delta = birth_delta = None
    if by_year:
        label, wage, rate = f"{end} 年", x.iloc[-1], y.iloc[-1]
        if start != end:
            wage_change, birth_change = wage - x.iloc[0], rate - y.iloc[0]
            wage_delta = (wage_change, f"較 {start} 年 {wage_change:+,.0f} 元")
            birth_delta = (birth_change, f"較 {start} 年 {birth_change:+.2f} ‰")
    else:
        label, wage, rate = "平均", x.mean(), y.mean()
        previous = paired[(paired["年度"] == year - 1) & paired["縣市"].isin(names)]
        if len(previous) == len(view):
            wage_change = wage - previous["實質工資"].mean()
            birth_change = rate - previous["粗出生率"].mean()
            wage_delta = (wage_change, f"較上年 {wage_change:+,.0f} 元")
            birth_delta = (birth_change, f"較上年 {birth_change:+.2f} ‰")

    metrics = st.columns(3, gap="large")
    metric_text(metrics[0], f"{label}實質月提繳工資", f"{wage:,.0f} 元", wage_delta)
    metric_text(metrics[1], f"{label}估計粗出生率", f"{rate:.2f} ‰", birth_delta)
    unit = "年度" if by_year else "縣市"
    metric_text(metrics[2], f"{unit}間皮爾森相關係數 r", f"{correlation:.2f}" if correlation is not None else "—")
    if correlation is None:
        st.caption(f"至少需 3 個{unit}，且兩項數值各有變化，才顯示相關係數與趨勢線。")
    else:
        strength = abs(correlation)
        degree = "強" if strength >= .7 else "中度" if strength >= .4 else "弱"
        direction = "正" if correlation > 0 else "負"
        meaning = f"呈{degree}{direction}相關" if strength >= .1 else "幾乎沒有線性相關"
        st.caption(f"所選{unit}的實質薪資與粗出生率{meaning}。相關性無法證明因果關係。")
    layers.append({
        "mark": {"type": "circle", "size": 150, "opacity": 0.9, "stroke": PAPER},
        "encoding": {
            "color": color,
            "tooltip": [
                {"field": "縣市", "type": "nominal"},
                {"field": "年度", "type": "ordinal"},
                {"field": "實質工資", "type": "quantitative", "format": ",d", "title": "實質月提繳工資（元）"},
                {"field": "粗出生率", "type": "quantitative", "format": ".2f", "title": "估計粗出生率（‰）"},
            ],
        },
    })
    with st.container(key="wage_scatter_panel"):
        render_read_tip(
            f"{question}越往右，實質月提繳工資越高；越往上，粗出生率越高。"
            "虛線是線性趨勢線。r 越接近 1 或 −1，正向或負向線性關係越強。相關不代表因果。"
        )
        st.vega_lite_chart(view, {
            "height": 360,
            "encoding": {
                "x": {"field": "實質工資", "type": "quantitative", "scale": {"zero": False},
                      "title": "實質月提繳工資（2021 年幣值，元／月）", "axis": {"format": ",d"}},
                "y": {"field": "粗出生率", "type": "quantitative", "scale": {"zero": False},
                      "title": "估計全年粗出生率（‰）"},
            },
            "layer": layers,
            "config": {"font": FONT, "axis": {"gridColor": GRID}, "view": {"stroke": None}},
        }, use_container_width=True)
        st.caption(
            "移到圓點上可查看縣市與數值。全年粗出生率以 12 個月的粗出生率加總估算，"
            "因人口基數變動與四捨五入，可能與出生率頁的年度統計不同。"
        )


def render_wages():
    county_colors = {
        "新北市": "#1769AA", "臺北市": "#8B5ACB", "桃園市": "#E67E00", "臺中市": "#008577",
        "臺南市": "#C43F79", "高雄市": "#C6352B", "基隆市": "#58758D", "新竹市": "#009BC2",
        "嘉義市": "#78512E", "新竹縣": "#3646A2", "苗栗縣": "#76A32B", "彰化縣": "#AD8600",
        "南投縣": "#186638", "雲林縣": "#913B98", "嘉義縣": "#E17468", "屏東縣": "#842446",
        "宜蘭縣": "#37B598", "花蓮縣": "#475167", "臺東縣": "#B44E15", "澎湖縣": "#6299E0",
        "金門縣": "#D55AC2", "連江縣": "#60522A",
    }
    st.markdown(f"## 台灣各縣市實質月提繳工資")
    path = DATA_DIR / "縣市工資與物價.xlsx"
    if not path.exists():
        st.error("找不到資料檔「data/縣市工資與物價.xlsx」。")
        return
    data = load_wage_data(path.stat().st_mtime_ns)
    default_counties = [name for name in ["臺北市", "新竹市"] if name in data["縣市"].unique()]
    selected = st.multiselect("選擇縣市（可複選）", data["縣市"].unique().tolist(),
                              default=default_counties, key="wage_counties", label_visibility="collapsed")
    if not selected:
        st.info("請選擇至少一個縣市以顯示折線圖。")
    else:
        render_wage_lines(data, selected, county_colors)
    render_wage_scatter(data, county_colors)


def render_wage_lines(data, selected, county_colors):
    view = data[data["縣市"].isin(selected)]
    annual = view.groupby("年度")["實質工資"].mean().sort_index()
    start, end = annual.index[0], annual.index[-1]
    first, latest = annual.iloc[0], annual.iloc[-1]
    change = latest - first
    scope = selected[0] if len(selected) == 1 else f"所選 {len(selected)} 個縣市的等權平均"
    st.caption(f"{scope} · 實質月提繳工資（2021 年幣值）")
    metrics = st.columns(3, gap="large")
    metric_text(metrics[0], f"{start} 年", f"{first:,.0f} 元")
    metric_text(metrics[1], f"{end} 年", f"{latest:,.0f} 元")
    metric_text(metrics[2], f"{start}–{end} 年累計變動", f"{change:+,.0f} 元",
                (change, f"較 {start} 年 {change / first:+.2%}") if first else None)
    with st.container(border=False, key="wage_main_chart_panel"):
        render_read_tip(
            "橫軸是年度，縱軸是以 2021 年幣值計算的實質月提繳工資（元／月）。"
            "實質月提繳工資＝名目月提繳工資 × 100 ÷ 當年全國消費者物價指數（CPI）。"
            "折線上升表示扣除物價變動後，該縣市的月提繳工資購買力提高。"
        )
        st.vega_lite_chart(view, wage_chart_spec(selected, county_colors=county_colors), use_container_width=True)
        st.caption(
            "每個縣市都有固定顏色，可在上方複選比較。將游標移到資料點上，可查看當年的名目與實質月提繳工資。"
            "縣市依登記地分類，月提繳工資不等於實領薪資。"
        )


def render_marriage():
    st.markdown(f"## 台灣結婚率變動趨勢")
    nat, legit, intl = load_marriage_data()
    county_rates, county_legit = load_marriage_county_data()

    # 地區選單的選項：折線圖和區域圖各有一個選單，互不影響
    areas = ["全國"] + county_legit["county"].unique().tolist()

    def style(fig, height=430, legend=True):
        fig.update_layout(
            height=height, margin=dict(l=10, r=10, t=30, b=10),
            plot_bgcolor=PAPER, paper_bgcolor=PAPER, hovermode="x unified" if legend else "closest",
            font=dict(family=FONT, size=14, color=INK),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""),
        )
        fig.update_xaxes(showgrid=False, linecolor="#E2E5EC", tickfont=dict(color=MUTED), title_font=dict(color=INK))
        fig.update_yaxes(gridcolor=GRID, zeroline=False, tickfont=dict(color=MUTED), title_font=dict(color=INK))
        return fig

    def show_chart(number, kind, title, fig, explanation, table=None, key=None):
        with st.container(border=False, key=f"marriage_chart_{number}_panel"):
            render_read_tip(explanation)
            st.plotly_chart(fig, width="stretch", key=key, config={"displaylogo": False})
        if table is not None:
            with st.expander("查看本圖資料表"):
                st.dataframe(pink_table_header(table.style), hide_index=True, use_container_width=True)

    def st_version_toggle(name):
        """在圖下方放一顆按鈕：按一下展開 Streamlit 版，再按一下收回。回傳目前是否展開。"""
        state_key = f"{name}_show_st"

        def flip():
            st.session_state[state_key] = not st.session_state.get(state_key, False)

        is_open = st.session_state.get(state_key, False)
        st.button("收起 Streamlit 版" if is_open else "顯示 Streamlit 版",
                  icon=":material/expand_less:" if is_open else ":material/expand_more:",
                  key=f"{name}_st_toggle", on_click=flip)
        return is_open

    # 圖 1：粗結婚率與粗出生率（全國從 1975 年開始，縣市從 2010 年開始）
    st.markdown("#### 粗結婚率 vs 粗出生率")
    area = st.selectbox("選擇地區", areas, key="marriage_area", label_visibility="collapsed")
    if area != "全國":
        nat = county_rates[county_rates["county"] == area]
        st.caption("縣市資料從 2010 年開始（五都改制後統計範圍才一致）。")
    first_year, last_year = int(nat["year"].min()), int(nat["year"].max())
    years = st.slider("年份範圍", first_year, last_year, (first_year, last_year),
                      key="marriage_national_years" if area == "全國" else "marriage_county_years",
                      label_visibility="collapsed")
    d = nat[nat["year"].between(*years)]
    fig = go.Figure()
    fig.add_scatter(x=d.year, y=d.cmr, name="粗結婚率", line=dict(color=C_MARRY, width=2),
                    hovertemplate="%{y:.2f}‰")
    fig.add_scatter(x=d.year, y=d.cbr, name="粗出生率", line=dict(color=C_BIRTH, width=2),
                    hovertemplate="%{y:.2f}‰")
    for year in DRAGON_YEARS:
        if years[0] <= year <= years[1]:
            fig.add_vline(x=year, line=dict(color="#D8C9BB", dash="dot", width=1))
            fig.add_annotation(x=year, y=1, yref="paper", text="龍年", showarrow=False,
                                font=dict(size=11, color=MUTED), yanchor="bottom")
    fig.update_yaxes(title="每千人口（‰）", rangemode="tozero")
    table = d[["year", "marriages", "cmr", "births", "cbr"]].rename(columns={
        "year": "年", "marriages": "結婚對數", "cmr": "粗結婚率‰", "births": "出生數", "cbr": "粗出生率‰"})
    explanation_1 = ("兩條線單位相同（每千人口），可直接比較。注意兩線越來越接近：1975 年出生率是結婚率的 2.4 倍，"
                     "到 2025 年幾乎相等，表示「每對結婚對應的出生數」也在減少。")
    if area != "全國":
        first, last = d.iloc[0], d.iloc[-1]
        explanation_1 = (f"{area} {years[0]} 年到 {years[1]} 年，粗結婚率從 {first.cmr:.2f}‰ 變為 {last.cmr:.2f}‰，"
                         f"粗出生率從 {first.cbr:.2f}‰ 變為 {last.cbr:.2f}‰。兩條線單位相同（每千人口），可直接比較。")
    show_chart(1, "折線圖", f"粗結婚率與粗出生率（{area}）", style(fig), explanation_1, key="marriage_chart_1")

    # Streamlit 版（st.altair_chart），按按鈕才顯示
    if st_version_toggle("marriage_chart_1"):
        line_data = d.melt(id_vars="year", value_vars=["cmr", "cbr"], var_name="指標", value_name="每千人口")
        line_data["指標"] = line_data["指標"].map({"cmr": "粗結婚率", "cbr": "粗出生率"})
        year_x = alt.X("year:Q", title="年", scale=alt.Scale(domain=list(years), zero=False, nice=False),
                       axis=alt.Axis(format="d", grid=False))
        lines = alt.Chart(line_data).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=18)).encode(
            x=year_x,
            # 上方多留 15% 空白，讓「龍年」字樣不會壓到線
            y=alt.Y("每千人口:Q", title="每千人口（‰）",
                    scale=alt.Scale(domain=[0, line_data["每千人口"].max() * 1.15], nice=False)),
            color=alt.Color("指標:N", scale=alt.Scale(domain=["粗結婚率", "粗出生率"], range=[C_MARRY, C_BIRTH]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=[alt.Tooltip("year:Q", title="年", format="d"), alt.Tooltip("指標:N"),
                     alt.Tooltip("每千人口:Q", title="每千人口（‰）", format=".2f")],
        )
        # 龍年：垂直虛線＋文字
        dragon = pd.DataFrame({"year": [y for y in DRAGON_YEARS if years[0] <= y <= years[1]]})
        dragon_rules = alt.Chart(dragon).mark_rule(color="#D8C9BB", strokeDash=[3, 3]).encode(x=year_x)
        dragon_labels = alt.Chart(dragon).mark_text(text="龍年", baseline="top", dy=4, fontSize=11, color=MUTED).encode(
            x=year_x, y=alt.value(0))
        with st.container(border=False, key="marriage_chart_1_st_panel"):
            render_read_tip(explanation_1 + "灰色虛線標示龍年。")
            st.altair_chart((dragon_rules + dragon_labels + lines).properties(height=430),
                            key="marriage_chart_1_st")

    with st.expander("查看粗結婚率與粗出生率資料表"):
        st.dataframe(pink_table_header(table.style), hide_index=True, use_container_width=True)

    # 圖 7：婚生與非婚生出生數
    st.divider()
    st.markdown("#### 婚生 vs 非婚生")
    legit_area = st.selectbox("選擇地區", areas, key="marriage_legit_area", label_visibility="collapsed")
    if legit_area == "全國":
        st.caption("資料為「按登記日期」統計（此表按發生日期只從 1998 年開始）；2025 年按登記出生數 107,812 人，與按發生的 105,676 人略有差異。")
    else:
        legit = county_legit[county_legit["county"] == legit_area]
        st.caption("資料為「按登記日期」統計，縣市資料從 1998 年開始。來源：內政部「出生人數婚生狀況─按區域別分」。")
    first_year, last_year = int(legit["year"].min()), int(legit["year"].max())
    year_range = st.slider("年份範圍", first_year, last_year, (first_year, last_year),
                           key="marriage_legitimacy_years" if legit_area == "全國" else "marriage_county_legitimacy_years",
                           label_visibility="collapsed")
    d = legit[legit["year"].between(*year_range)]
    fig = go.Figure()
    fig.add_scatter(x=d.year, y=d.marital, name="婚生", stackgroup="one",
                    line=dict(color=C_MARRY, width=0.5), fillcolor="rgba(128,86,200,0.72)",
                    hovertemplate="%{y:,.0f} 人")
    fig.add_scatter(x=d.year, y=d.nonmarital, name="非婚生", stackgroup="one",
                    line=dict(color=C_BIRTH, width=0.5), fillcolor="rgba(233,79,146,0.84)",
                    hovertemplate="%{y:,.0f} 人")
    fig.update_yaxes(title="出生數（人）", tickformat=",")
    style(fig)
    explanation = ("整塊面積是每年總出生數，紫色是婚生、粉紅色是非婚生。總出生數從 40 萬人以上降到約 10 萬人，"
                   "但粉紅色始終只是薄薄一層——出生數的減少幾乎全部來自婚生子女的減少。")
    if legit_area != "全國":
        first, last = d.iloc[0], d.iloc[-1]
        explanation = (f"整塊面積是每年總出生數，紫色是婚生、粉紅色是非婚生。{legit_area} {year_range[0]} 年到 {year_range[1]} 年，"
                       f"總出生數從 {first.total:,.0f} 人變為 {last.total:,.0f} 人，"
                       f"非婚生比例從 {first.nonmarital / first.total:.1%} 變為 {last.nonmarital / last.total:.1%}。")
    table = d[["year", "total", "marital", "nonmarital", "abandoned"]].rename(columns={
        "year": "年", "total": "出生數", "marital": "婚生", "nonmarital": "非婚生", "abandoned": "無依兒童"})
    show_chart(7, "區域圖（堆疊）", "出生數：婚生 vs 非婚生", fig, explanation, key="marriage_chart_7")

    # Streamlit 版（st.area_chart），按按鈕才顯示
    if st_version_toggle("marriage_chart_7"):
        chart_data = d[["year", "marital", "nonmarital"]].rename(
            columns={"year": "年", "marital": "婚生", "nonmarital": "非婚生"})
        # 轉成日期，橫軸才會顯示 1976 而不是 1,976
        chart_data["年"] = pd.to_datetime(chart_data["年"].astype(str), format="%Y")
        with st.container(border=False, key="marriage_chart_7_st_panel"):
            render_read_tip(explanation)
            st.area_chart(
                chart_data, x="年", y=["非婚生", "婚生"], stack=True,  # y 的順序決定堆疊：排前面的疊在上方
                color=[C_BIRTH, C_MARRY], x_label="年", y_label="出生數（人）", height=430,
                alt=f"{legit_area}每年出生數：婚生遠多於非婚生",
            )
    with st.expander("查看本圖資料表"):
        st.dataframe(pink_table_header(table.style), hide_index=True, use_container_width=True)

    # 跨國非婚生比例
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
    groups["其他國家"] = (world.loc[~world.country.isin(named), "country"].tolist(), "#C8BDB4")
    fig = go.Figure()
    for name, (countries, color) in groups.items():
        group_data = world[world.country.isin(countries)]
        fig.add_bar(x=group_data.nonmarital_share, y=group_data.label, orientation="h", name=name,
                    marker_color=color, customdata=group_data[["source"]],
                    hovertemplate="%{y}：%{x:.1f}%<br>來源：%{customdata[0]}<extra></extra>")
    fig.add_vline(x=oecd_avg.nonmarital_share, line=dict(color="#A0958C", dash="dash", width=1.5))
    for row in world.itertuples():
        fig.add_annotation(x=row.nonmarital_share, y=row.label, text=f"{row.nonmarital_share:.1f}",
                            showarrow=False, xanchor="left", xshift=2, bgcolor=PAPER, borderpad=0,
                            font=dict(size=12, color=INK))
    fig.add_annotation(x=oecd_avg.nonmarital_share, y=1.5, xanchor="left", xshift=6, showarrow=False,
                        text=f"OECD 平均 {oecd_avg.nonmarital_share:.1f}%（{oecd_avg.year}）",
                        font=dict(size=13, color=INK))
    style(fig, 1020)
    fig.update_layout(hovermode="closest", bargap=0.25)
    fig.update_xaxes(title="非婚生占全部出生數的比例（%）", range=[0, 95], showgrid=True, gridcolor=GRID)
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
    st.markdown(f"## 台灣各年齡段生育比例")
    st.markdown("<div style='height: 0.5rem'></div>", unsafe_allow_html=True)

    data = load_age_data()
    years = list(data.columns[2:])
    selected_years = st.multiselect("請選擇年份", years,
                                    default=["1970", "1980", "1990", "2000", "2010", "2020"],
                                    key="age_selected_years", label_visibility="collapsed")
    stack_style = st.selectbox("Stack Style", ["layered", "center", "normalize"], key="age_stack_style", label_visibility="collapsed")
    if not selected_years:
        st.info("請至少選擇一個年份以顯示圖表。")
        return

    age_palette = ["#8B5ACB", "#E94F92", "#4BB9DD", "#F4A62A", "#8354C7", "#E982B1", "#69C9E0"]
    with st.container(border=False, key="age_chart_panel"):
        render_read_tip(
            "橫軸為年齡層，縱軸為每千名婦女生育率（‰），不同顏色代表所選年份。Layered 顯示實際生育率；Center 將面積置於中心線上下，適合觀察形狀變化；"
            "Normalize 會把各年齡層的年份數值標準化為比例，適合比較相對分布，數值不再是實際生育率。"
        )
        st.area_chart(data, x="年齡", y=selected_years, stack=stack_style,
                      color=age_palette[:len(selected_years)])


st.session_state.setdefault("right_birthrate_drawer_open", False)

with st.sidebar:
    st.markdown(
        """<style>
        :root {
            --ui-page: #FCECF4;
            --ui-paper: #FFFFFF;
            --ui-surface: #FBFCFE;
            --ui-sidebar: #FFFFFF;
            --ui-ink: #30384A;
            --ui-muted: #858B99;
            --ui-primary: #E94F92;
            --ui-primary-dark: #CB3F7D;
            --ui-border: #ECEEF3;
            --ui-shadow: 0 10px 28px rgba(50, 58, 78, 0.08);
        }
        [data-testid="stAppViewContainer"],
        [data-testid="stMain"] {
            background: var(--ui-page) !important;
            color: var(--ui-ink) !important;
        }
        [data-testid="stHeader"] {
            background: rgba(252, 236, 244, 0.92) !important;
        }
        .st-key-right_birthrate_drawer_trigger {
            position: fixed !important;
            top: 5rem !important;
            right: 1.5rem !important;
            z-index: 10000 !important;
            width: fit-content !important;
            max-width: calc(100vw - 3rem) !important;
        }
        .st-key-right_birthrate_drawer_trigger [data-testid="stBaseButton-secondary"] {
            border: 1px solid #D95599 !important;
            border-radius: 999px !important;
            background: #E94F92 !important;
            color: #FFFFFF !important;
            box-shadow: 0 6px 18px rgba(50, 58, 78, 0.16);
        }
        .st-key-right_birthrate_drawer_panel {
            position: fixed !important;
            top: 8.25rem !important;
            right: 1.5rem !important;
            bottom: 1.5rem !important;
            left: auto !important;
            width: var(--right-birthrate-drawer-width, min(560px, 44vw)) !important;
            max-width: calc(100vw - 2rem) !important;
            min-width: 0 !important;
            box-sizing: border-box !important;
            z-index: 9999 !important;
            padding: 20px;
            background: var(--ui-paper);
            border: 1px solid var(--ui-border);
            border-radius: 1rem !important;
            box-shadow: var(--ui-shadow);
            overflow-y: auto !important;
        }
        .st-key-right_birthrate_drawer_panel h2 {
            margin-bottom: 0.5rem !important;
            font-size: 1.35rem !important;
            line-height: 1.35 !important;
        }
        .st-key-right_birthrate_drawer_panel .st-key-birthrate_chart_panel {
            margin-top: 0.5rem !important;
        }
        [data-testid="stMainBlockContainer"] {
            color: var(--ui-ink) !important;
        }
        [data-testid="stMainBlockContainer"] h1,
        [data-testid="stMainBlockContainer"] h2,
        [data-testid="stMainBlockContainer"] h3,
        [data-testid="stMainBlockContainer"] h4 {
            color: var(--ui-ink) !important;
            letter-spacing: -0.025em;
        }
        [data-testid="stMainBlockContainer"] [data-testid="stCaptionContainer"],
        [data-testid="stMainBlockContainer"] small {
            color: var(--ui-muted) !important;
        }
        section[data-testid="stSidebar"] > div {
            background: var(--ui-sidebar) !important;
            border-right: 1px solid var(--ui-border);
        }
        section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
        section[data-testid="stSidebar"] [data-testid="stWidgetLabel"],
        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] p {
            color: var(--ui-ink) !important;
        }
        section[data-testid="stSidebar"] h1 {
            font-weight: 700;
            letter-spacing: -0.035em;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label {
            border-radius: 0.8rem !important;
            color: #646B7A !important;
            transition: background-color 140ms ease, color 140ms ease;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
            background: #FFF0F6 !important;
            color: var(--ui-primary-dark) !important;
            box-shadow: inset 3px 0 0 var(--ui-primary), 0 3px 10px rgba(50, 58, 78, 0.06);
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
            background: #FFF7FA !important;
        }
        [data-testid="stWidgetLabel"] p,
        [data-testid="stWidgetLabel"] label {
            color: var(--ui-muted) !important;
        }
        div[data-baseweb="select"] > div,
        div[data-baseweb="input"] > div,
        div[data-baseweb="textarea"] > div {
            background: var(--ui-paper) !important;
            border-color: var(--ui-border) !important;
            border-radius: 0.8rem !important;
            color: var(--ui-ink) !important;
        }
        div[data-baseweb="select"] span,
        div[data-baseweb="select"] input,
        div[data-baseweb="input"] input {
            color: var(--ui-ink) !important;
        }
        div[data-testid="stSlider"] [data-baseweb="slider"] [role="slider"] {
            background: var(--ui-primary) !important;
            border-color: var(--ui-primary) !important;
        }
        div[data-testid="stCheckbox"] label,
        div[data-testid="stRadio"] label {
            color: var(--ui-ink) !important;
        }
        [data-testid="stBaseButton-secondary"],
        [data-testid="stBaseButton-primary"] {
            border-radius: 0.75rem !important;
        }
        [data-testid="stBaseButton-secondary"] {
            background: var(--ui-paper) !important;
            border-color: var(--ui-border) !important;
            color: var(--ui-primary-dark) !important;
        }
        [data-testid="stBaseButton-primary"] {
            background: linear-gradient(110deg, #E94F92, #8B5ACB) !important;
            border-color: #D95599 !important;
            color: #FFFFFF !important;
        }
        [data-testid="stMetric"] {
            background: var(--ui-paper) !important;
            border: 1px solid var(--ui-border) !important;
            border-radius: 1rem !important;
            box-shadow: inset 0 3px 0 var(--ui-primary), var(--ui-shadow);
        }
        [data-testid="stMetricLabel"],
        [data-testid="stMetricLabel"] p {
            color: var(--ui-muted) !important;
        }
        [data-testid="stMetricValue"] {
            color: var(--ui-ink) !important;
        }
        .st-key-home_map_panel [data-testid="stMetric"] {
            box-sizing: border-box !important;
            padding: 10px !important;
        }
        .st-key-home_map_panel [data-testid="stMetricLabel"],
        .st-key-home_map_panel [data-testid="stMetricLabel"] p {
            font-size: 0.65rem !important;
            line-height: 1.05 !important;
        }
        .st-key-home_map_panel [data-testid="stMetricValue"] {
            font-size: 1.35rem !important;
            line-height: 1.25 !important;
        }
        [data-testid="stDataFrame"],
        [data-testid="stTable"] {
            border: 1px solid var(--ui-border) !important;
            border-radius: 0.9rem !important;
            overflow: hidden !important;
            box-shadow: 0 5px 18px rgba(50, 58, 78, 0.06);
        }
        [data-testid="stDataFrame"] [role="columnheader"],
        [data-testid="stTable"] thead th {
            background: var(--ui-primary) !important;
            color: #FFFFFF !important;
        }
        [data-testid="stExpander"] {
            background: rgba(255, 255, 255, 0.88) !important;
            border: 1px solid var(--ui-border) !important;
            border-radius: 0.9rem !important;
        }
        [data-testid="stAlert"] {
            border-radius: 0.9rem !important;
        }
        hr {
            border-color: var(--ui-border) !important;
        }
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
        .st-emotion-cache-10p9htt { height: 0.8rem !important; }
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
            padding-top: 1.5rem !important;
        }
        .st-key-home_topic_scroll_v2,
        .st-key-home_topic_scroll_v2 * {
            scrollbar-width: none !important;
            -ms-overflow-style: none !important;
        }
        .st-key-home_topic_scroll_v2::-webkit-scrollbar,
        .st-key-home_topic_scroll_v2 *::-webkit-scrollbar {
            display: none !important;
            width: 0 !important;
            height: 0 !important;
        }
        .st-key-birth_map iframe { max-width: 100% !important; }
        .st-key-home_map_panel,
        .st-key-home_topic_scroll_v2,
        .st-key-home_fertile_card,
        .st-key-home_wage_card,
        .st-key-wage_main_chart_panel,
        .st-key-wage_scatter_panel {
            box-sizing: border-box !important;
            min-width: 0 !important;
            max-width: 100% !important;
        }
        [data-testid="stMainBlockContainer"] :is(
            [data-testid="stPlotlyChart"],
            [data-testid="stVegaLiteChart"],
            [data-testid="stArrowVegaLiteChart"],
            [data-testid="stAreaChart"]
        ) {
            display: block;
            box-sizing: border-box !important;
            width: 100% !important;
            min-width: 0 !important;
            max-width: 100% !important;
        }
        [data-testid="stMainBlockContainer"] :is(
            [data-testid="stPlotlyChart"],
            [data-testid="stVegaLiteChart"],
            [data-testid="stArrowVegaLiteChart"],
            [data-testid="stAreaChart"]
        ) iframe {
            width: 100% !important;
            min-width: 0 !important;
            max-width: 100% !important;
        }
        [data-testid="stMainBlockContainer"] :is(
            [data-testid="stPlotlyChart"],
            [data-testid="stVegaLiteChart"],
            [data-testid="stArrowVegaLiteChart"],
            [data-testid="stAreaChart"]
        ) svg,
        [data-testid="stMainBlockContainer"] :is(
            [data-testid="stPlotlyChart"],
            [data-testid="stVegaLiteChart"],
            [data-testid="stArrowVegaLiteChart"],
            [data-testid="stAreaChart"]
        ) canvas {
            max-width: 100% !important;
        }
        .st-key-home_map_panel {
            background: var(--ui-paper);
            border: 1px solid var(--ui-border);
            border-radius: 1.15rem;
            box-shadow: var(--ui-shadow);
            padding: 20px;
        }
        .st-key-home_topic_scroll_v2 {
            background: transparent !important;
            border: 0 !important;
            border-radius: 0 !important;
            box-shadow: none !important;
            padding: 0 !important;
        }
        .st-key-home_fertile_card,
        .st-key-home_wage_card {
            background: var(--ui-paper);
            border: 1px solid var(--ui-border);
            border-radius: 1.15rem;
            box-shadow: var(--ui-shadow);
            box-sizing: border-box;
            margin-bottom: 16px;
            padding: 20px;
        }
        .st-key-wage_main_chart_panel,
        .st-key-wage_scatter_panel {
            background: var(--ui-paper);
            border: 1px solid var(--ui-border);
            border-radius: 1.15rem;
            box-shadow: var(--ui-shadow);
            box-sizing: border-box;
            padding: 20px;
        }
        .st-key-birthrate_chart_panel,
        .st-key-house_chart_panel,
        .st-key-fertile_chart_panel,
        .st-key-marriage_chart_1_panel,
        .st-key-marriage_chart_1_st_panel,
        .st-key-marriage_chart_7_st_panel,
        .st-key-marriage_chart_7_panel,
        .st-key-marriage_chart_9_panel,
        .st-key-age_chart_panel {
            background: var(--ui-paper);
            border: 1px solid var(--ui-border);
            border-radius: 1.15rem;
            box-shadow: var(--ui-shadow);
            box-sizing: border-box;
            width: 100% !important;
            min-width: 0 !important;
            max-width: 100% !important;
            padding: 20px;
        }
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
        .home-inline-heading {
            width: 100%;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.75rem;
            margin: 0 0 0.35rem;
        }
        .home-inline-heading h4 {
            min-width: 0;
            margin: 0;
            line-height: 1.4;
        }
        .home-map-heading h4 { font-size: 1.2rem; }
        .home-chart-heading h4 { font-size: 1rem; }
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
            border: 1px solid #E8C7D5;
            border-radius: 50%;
            color: #CB3F7D;
            font-size: 0.9rem;
            font-weight: 700;
            cursor: help;
        }
        .marriage-read-tip-bubble {
            visibility: hidden;
            opacity: 0;
            position: absolute;
            z-index: 2147483647;
            left: auto;
            right: 0;
            top: calc(100% + 0.55rem);
            bottom: auto;
            box-sizing: border-box;
            width: min(32rem, calc(100vw - 2rem));
            max-width: calc(100vw - 2rem);
            max-height: calc(100vh - 2rem);
            overflow-y: auto;
            padding: 0.8rem 1rem;
            border-radius: 0.55rem;
            background: #30384A;
            color: #FFFFFF;
            font-size: 0.9rem;
            font-weight: 400;
            line-height: 1.55;
            white-space: normal;
            box-shadow: 0 8px 24px rgba(50, 58, 78, 0.20);
            transition: opacity 120ms ease;
            pointer-events: none;
        }
        @supports (position-anchor: --read-tip-test) and (position-area: top span-right) {
            .marriage-read-tip-bubble {
                position: fixed;
                position-area: bottom span-right;
                position-try-order: most-height;
                position-try-fallbacks: flip-block, flip-inline;
                top: auto;
                right: auto;
            }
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
    right_birthrate_pages = {"房價", "實質薪資", "各年齡段生育比例"}
    if page not in right_birthrate_pages:
        st.session_state["right_birthrate_drawer_open"] = False
    if st.session_state["right_birthrate_drawer_open"] and page in right_birthrate_pages:
        st.markdown(
            """<style>
            :root { --right-birthrate-drawer-width: min(560px, 44vw); }
            section[data-testid="stSidebar"] { display: none !important; }
            [data-testid="stSidebarCollapsedControl"] { display: none !important; }
            [data-testid="stAppViewContainer"] [data-testid="stMain"] {
                width: calc(100% - var(--right-birthrate-drawer-width) - 3rem) !important;
                max-width: calc(100% - var(--right-birthrate-drawer-width) - 3rem) !important;
                min-width: 0 !important;
                flex: 0 0 calc(100% - var(--right-birthrate-drawer-width) - 3rem) !important;
                margin-left: 0 !important;
                margin-right: auto !important;
                box-sizing: border-box !important;
            }
            [data-testid="stMainBlockContainer"] {
                width: 100% !important;
                max-width: 100% !important;
                overflow: visible !important;
            }
            @media (max-width: 900px) {
                :root { --right-birthrate-drawer-width: min(360px, 45vw); }
            }
            </style>""",
            unsafe_allow_html=True,
        )

if page in right_birthrate_pages:
    with st.container(key="right_birthrate_drawer_trigger"):
        is_drawer_open = st.session_state["right_birthrate_drawer_open"]
        if st.button(
            "出生率" if is_drawer_open else "出生率",
            icon=":material/close:" if is_drawer_open else ":material/query_stats:",
            key="right_birthrate_drawer_toggle",
        ):
            st.session_state["right_birthrate_drawer_open"] = not is_drawer_open
            st.rerun()
    if st.session_state["right_birthrate_drawer_open"]:
        with st.container(key="right_birthrate_drawer_panel"):
            render_birthrate(key_prefix="right_drawer_", show_summary=False, show_table=False)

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
