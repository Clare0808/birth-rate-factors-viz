import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

st.set_page_config(page_title="各縣市人口結構與出生率趨勢", layout="wide")


@st.cache_data
def load_data():
  df = pd.read_csv("可生育女性資料.csv")
  df["fertile_ratio_pct"] = (
      df["fertile_women"] / df["mid_year_population"]
  ) * 100
  df["other_ratio_pct"] = 100 - df["fertile_ratio_pct"]
  return df


df = load_data()

# --- 1. 左側邊欄 ---
with st.sidebar:
  st.header("⚙️ 圖表篩選與顯示設定")
  county_list = sorted(df["county"].unique())
  default_idx = county_list.index("宜蘭縣") if "宜蘭縣" in county_list else 0
  selected_county = st.selectbox("選擇縣市", county_list, index=default_idx)

# --- 2. 篩選資料與計算摘要指標 ---
filtered_df = df[df["county"] == selected_county].sort_values("year")
latest_row = filtered_df.iloc[-1]
first_row = filtered_df.iloc[0]

ratio_diff = (
    latest_row["fertile_ratio_pct"] - first_row["fertile_ratio_pct"]
)
br_diff = (
    latest_row["birth_rate_permille"] - first_row["birth_rate_permille"]
)

# --- 3. 上方 4 個關鍵指標卡 ---
m1, m2, m3, m4 = st.columns(4)
m1.metric("檢視縣市", selected_county)
m2.metric(
    f"{int(latest_row['year'])} 年可生育女性佔比",
    f"{latest_row['fertile_ratio_pct']:.2f} %",
    delta=f"{ratio_diff:+.2f} % (較2016)",
)
m3.metric(
    f"{int(latest_row['year'])} 年粗出生率",
    f"{latest_row['birth_rate_permille']:.2f} ‰",
    delta=f"{br_diff:+.2f} ‰ (較2016)",
)
m4.metric(
    f"{int(latest_row['year'])} 年新生兒數",
    f"{int(latest_row['births']):,} 人",
)

st.write("")

# --- 4. 深色質感圖表（固定顯示折線數值＋完整 0–100% 堆疊區） ---
fig = make_subplots(specs=[[{"secondary_y": True}]])

# 左 Y 軸：可生育女性佔總人口比例（堆疊面積第一層）
fig.add_trace(
    go.Scatter(
        x=filtered_df["year"],
        y=filtered_df["fertile_ratio_pct"],
        name="可生育女性佔總人口比例 (%)",
        mode="lines",
        stackgroup="pop_share",
        fillcolor="rgba(42, 157, 143, 0.38)",
        line=dict(color="#2a9d8f", width=2.5),
    ),
    secondary_y=False,
)

# 左 Y 軸：其他人口佔比（堆疊面積第二層）
fig.add_trace(
    go.Scatter(
        x=filtered_df["year"],
        y=filtered_df["other_ratio_pct"],
        name="其他人口佔比 (%)",
        mode="lines",
        stackgroup="pop_share",
        fillcolor="rgba(255, 255, 255, 0.05)",
        line=dict(color="rgba(255, 255, 255, 0.15)", width=1),
    ),
    secondary_y=False,
)

# 右 Y 軸：出生率折線（固定顯示數值）
fig.add_trace(
    go.Scatter(
        x=filtered_df["year"],
        y=filtered_df["birth_rate_permille"],
        name="出生率 (‰)",
        mode="lines+markers+text",
        text=[f"{v:.2f}" for v in filtered_df["birth_rate_permille"]],
        textposition="top center",
        textfont=dict(color="#f4a261", size=11),
        line=dict(color="#e76f51", width=3),
        marker=dict(
            size=9, color="#e76f51", line=dict(color="#0e1117", width=1.5)
        ),
    ),
    secondary_y=True,
)

fig.update_layout(
    template="plotly_dark",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    title=dict(
        text=f"<b>{selected_county}｜歷年可生育女性人口佔比與出生率趨勢 (2016–2025)</b>",
        font=dict(size=16, color="#fafafa"),
    ),
    hovermode="x unified",
    legend=dict(
        orientation="h",
        yanchor="bottom",
        y=1.02,
        xanchor="right",
        x=1,
        font=dict(size=12, color="#d1d5db"),
    ),
    margin=dict(l=20, r=20, t=70, b=20),
    height=460,
)

fig.update_xaxes(
    title_text="年份",
    dtick=1,
    showgrid=True,
    gridcolor="rgba(255, 255, 255, 0.08)",
    zeroline=False,
)

fig.update_yaxes(
    title_text="人口結構佔比 (%)",
    range=[0, 100],
    title_font=dict(color="#2a9d8f"),
    tickfont=dict(color="#2a9d8f"),
    showgrid=True,
    gridcolor="rgba(255, 255, 255, 0.08)",
    secondary_y=False,
)

fig.update_yaxes(
    title_text="出生率 (‰)",
    title_font=dict(color="#e76f51"),
    tickfont=dict(color="#e76f51"),
    showgrid=False,
    secondary_y=True,
)

st.plotly_chart(fig, use_container_width=True)

# --- 5. 底部折疊明細表 ---
with st.expander(f"📋 檢視 {selected_county} 歷年原始數據表"):
  display_df = filtered_df[
      [
          "year",
          "mid_year_population",
          "fertile_women",
          "fertile_ratio_pct",
          "births",
          "birth_rate_permille",
      ]
  ].copy()
  display_df.columns = [
      "年份",
      "年中總人口",
      "可生育女性人口",
      "可生育女性佔比(%)",
      "出生數",
      "粗出生率(‰)",
  ]
  st.dataframe(display_df, use_container_width=True, hide_index=True)
