from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="結婚率與出生率", page_icon="👶", layout="wide")

DATA = Path(__file__).parent / "marriage_data"
C_MARRY = "#257de0"   # 結婚：藍
C_BIRTH = "#f47230"   # 出生：橘
C_THIRD = "#00b894"   # 第三條線：綠松
FONT = "Noto Sans TC, Microsoft JhengHei, PingFang TC, WenQuanYi Zen Hei, sans-serif"
DRAGON_YEARS = [1976, 1988, 2000, 2012, 2024]


@st.cache_data
def load():
    return (pd.read_csv(DATA / "national_annual.csv"), pd.read_csv(DATA / "birth_legitimacy.csv"),
            pd.read_csv(DATA / "intl_nonmarital.csv"))


nat, legit, intl = load()


def style(fig, height=430, legend=True):
    fig.update_layout(
        height=height, font=dict(family=FONT, size=14), margin=dict(l=10, r=10, t=30, b=10),
        plot_bgcolor="white", hovermode="x unified" if legend else "closest",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""),
    )
    fig.update_xaxes(showgrid=False, linecolor="#cccccc")
    fig.update_yaxes(gridcolor="#eeeeee", zeroline=False)
    return fig


def chart(no, kind, title, fig, how_to_read, table=None, key=None):
    st.markdown(f"#### 圖 {no}｜{title}")
    st.caption(f"圖表類型：**{kind}**")
    st.plotly_chart(fig, width="stretch", key=key or f"fig{no}",
                    config={"displaylogo": False})
    st.markdown(f"> **怎麼讀：** {how_to_read}")
    if table is not None:
        with st.expander("查看本圖資料表"):
            st.dataframe(table, hide_index=True)


st.title("結婚率與出生率：精選圖表")

# ---------------- 圖 7 ----------------
d = legit
yr = st.slider("年份範圍", 1976, 2025, (1976, 2025), key="q3yr")
d = d[d.year.between(*yr)]
fig = go.Figure()
fig.add_scatter(x=d.year, y=d.marital, name="婚生", stackgroup="one", line=dict(color=C_MARRY, width=0.5),
                fillcolor="rgba(37,125,224,0.75)", hovertemplate="%{y:,.0f} 人")
fig.add_scatter(x=d.year, y=d.nonmarital, name="非婚生", stackgroup="one", line=dict(color=C_BIRTH, width=0.5),
                fillcolor="rgba(244,114,48,0.9)", hovertemplate="%{y:,.0f} 人")
fig.update_yaxes(title="出生數（人）", tickformat=",")
chart(7, "區域圖（堆疊）", "出生數：婚生 vs 非婚生", style(fig),
      "整塊面積是每年總出生數，藍色是婚生、橘色是非婚生。總出生數從 40 萬人以上降到約 10 萬人，"
      "但橘色始終只是薄薄一層——出生數的減少幾乎全部來自婚生子女的減少。",
      d[["year", "total", "marital", "nonmarital", "abandoned"]].rename(columns={
          "year": "年", "total": "出生數", "marital": "婚生", "nonmarital": "非婚生", "abandoned": "無依兒童"}))
st.caption("資料為「按登記日期」統計（此表按發生日期只從 1998 年開始）；2025 年按登記出生數 107,812 人，與按發生的 105,676 人略有差異。")

# ---------------- 圖 9 ----------------
st.divider()
oecd_avg = intl[intl.country_en == "OECD average"].iloc[-1]
world = (intl[intl.country_en != "OECD average"].sort_values("year").groupby("country").tail(1)
         .query("year >= 2018").sort_values("nonmarital_share"))  # 最新資料早於 2018 年的不畫
world["label"] = world.country + "（" + world.year.astype(str) + "）"
latest = world.set_index("country").nonmarital_share
groups = {"台灣": (["台灣"], C_BIRTH), "日本、南韓": (["日本", "南韓"], C_THIRD)}
named = [c for cs, _ in groups.values() for c in cs]
groups["其他國家"] = (world.loc[~world.country.isin(named), "country"].tolist(), "#c4c4c4")
fig = go.Figure()
for name, (cs, color) in groups.items():
    g = world[world.country.isin(cs)]
    fig.add_bar(x=g.nonmarital_share, y=g.label, orientation="h", name=name, marker_color=color,
                customdata=g[["source"]], hovertemplate="%{y}：%{x:.1f}%<br>來源：%{customdata[0]}<extra></extra>")
fig.add_vline(x=oecd_avg.nonmarital_share, line=dict(color="#555555", dash="dash", width=1.5))
for r in world.itertuples():  # 數值標籤用白底，OECD 虛線才不會穿過數字
    fig.add_annotation(x=r.nonmarital_share, y=r.label, text=f"{r.nonmarital_share:.1f}", showarrow=False,
                       xanchor="left", xshift=2, bgcolor="white", borderpad=0, font=dict(size=12, color="#333333"))
# 標在下方空白處（東亞的長條很短），才不會壓到其他國家的長條
fig.add_annotation(x=oecd_avg.nonmarital_share, y=1.5, xanchor="left", xshift=6, showarrow=False,
                   text=f"OECD 平均 {oecd_avg.nonmarital_share:.1f}%（{oecd_avg.year}）",
                   font=dict(size=13, color="#444444"))
style(fig, 1020)
fig.update_layout(hovermode="closest", bargap=0.25)
fig.update_xaxes(title="非婚生占全部出生數的比例（%）", range=[0, 95], showgrid=True, gridcolor="#eeeeee")
fig.update_yaxes(categoryorder="array", categoryarray=world.label.tolist(), showgrid=False,
                 tickfont=dict(size=12), dtick=1)
low = world[(world.nonmarital_share < 10) & ~world.country.isin(named)]
low_text = "、".join(f"{r.country} {r.nonmarital_share:.1f}%" for r in low[::-1].itertuples())
chart(9, "水平長條圖", f"台灣 vs 其他國家：非婚生子女比例（{len(world)} 國，各國最新年份）", fig,
      f"東亞三國都不到 6%（台灣 {latest['台灣']:.1f}%、日本 {latest['日本']:.1f}%、南韓 {latest['南韓']:.1f}%）；"
      f"歐美大多在 20–60%，{len(world)} 國中有 {(latest >= 40).sum()} 國在 40% 以上。"
      "在歐美，不結婚也常生小孩，結婚變少不一定等於出生變少；在東亞，婚姻幾乎是生育的前提，所以結婚變少，出生也跟著變少。"
      f"但低比例並非東亞獨有，{low_text} 也很低。"
      "另外，歐美的「非婚生」很大一部分是同居伴侶一起生育（OECD），**不等於單親**。",
      world[::-1][["country", "year", "nonmarital_share", "source"]].round(1).rename(columns={
          "country": "國家", "year": "年份", "nonmarital_share": "非婚生比例%", "source": "資料來源"}))
st.caption("各國最新年份不同（標在國名旁），比較時請留意。美國採 CDC 數字，分母是全部出生數。"
           "台灣、日本、南韓取同一年（2025）。以色列主要為猶太裔婦女的數字（OECD 註）。")

# ---------------- 圖 1 ----------------
st.divider()
yr = st.slider("年份範圍", 1975, 2025, (1975, 2025), key="q1yr")
d = nat[nat.year.between(*yr)]

fig = go.Figure()
fig.add_scatter(x=d.year, y=d.cmr, name="粗結婚率", line=dict(color=C_MARRY, width=2),
                hovertemplate="%{y:.2f}‰")
fig.add_scatter(x=d.year, y=d.cbr, name="粗出生率", line=dict(color=C_BIRTH, width=2),
                hovertemplate="%{y:.2f}‰")
for y in DRAGON_YEARS:
    if yr[0] <= y <= yr[1]:
        fig.add_vline(x=y, line=dict(color="#cccccc", dash="dot", width=1))
        fig.add_annotation(x=y, y=1, yref="paper", text="龍年", showarrow=False,
                           font=dict(size=11, color="#666"), yanchor="bottom")
fig.update_yaxes(title="每千人口（‰）", rangemode="tozero")
chart(1, "折線圖", "粗結婚率與粗出生率（全國）", style(fig),
      "兩條線單位相同（每千人口），可直接比較。注意兩線越來越接近：1975 年出生率是結婚率的 2.4 倍，"
      "到 2025 年幾乎相等，表示「每對結婚對應的出生數」也在減少。",
      d[["year", "marriages", "cmr", "births", "cbr"]].rename(columns={
          "year": "年", "marriages": "結婚對數", "cmr": "粗結婚率‰", "births": "出生數", "cbr": "粗出生率‰"}))
