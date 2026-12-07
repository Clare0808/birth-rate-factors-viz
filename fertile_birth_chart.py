import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

st.set_page_config(
    page_title="各縣市可生育女性佔比與出生率趨勢", layout="wide"
)
st.title("各縣市可生育女性人口佔比與出生率趨勢")


@st.cache_data
def load_data():
  df = pd.read_csv("可生育女性資料.csv")
  # 計算可生育女性佔總人口比例（%）與其他人口佔比（%）
  df["fertile_ratio_pct"] = (
      df["fertile_women"] / df["mid_year_population"]
  ) * 100
  df["other_ratio_pct"] = 100 - df["fertile_ratio_pct"]
  return df


df = load_data()

# --- 1. 選擇縣市的 selectbox ---
county_list = sorted(df["county"].unique())
selected_county = st.selectbox("選擇縣市", county_list, index=0)

# --- 2. 篩選該縣市歷年資料 ---
filtered_df = df[df["county"] == selected_county].sort_values("year")

# --- 3. 繪製「堆疊面積圖（可生育女性佔比）」＋「出生率折線圖（紅色）」 ---
fig = make_subplots(specs=[[{"secondary_y": True}]])

# 左 Y 軸：可生育女性佔總人口比例（堆疊面積圖）
fig.add_trace(
    go.Scatter(
        x=filtered_df["year"],
        y=filtered_df["fertile_ratio_pct"],
        name="可生育女性佔總人口比例 (%)",
        mode="lines",
        stackgroup="pop_share",
        fillcolor="rgba(31, 119, 180, 0.45)",
        line=dict(color="#1f77b4", width=2),
    ),
    secondary_y=False,
)

# 左 Y 軸堆疊第二層：其他人口佔比
fig.add_trace(
    go.Scatter(
        x=filtered_df["year"],
        y=filtered_df["other_ratio_pct"],
        name="其他人口佔比 (%)",
        mode="lines",
        stackgroup="pop_share",
        fillcolor="rgba(180, 199, 220, 0.25)",
        line=dict(color="#8faadc", width=1),
    ),
    secondary_y=False,
)

# 右 Y 軸：出生率（紅色折線圖）
fig.add_trace(
    go.Scatter(
        x=filtered_df["year"],
        y=filtered_df["birth_rate_permille"],
        name="出生率 (‰)",
        mode="lines+markers",
        line=dict(color="#d62728", width=3),
        marker=dict(size=8),
    ),
    secondary_y=True,
)

fig.update_layout(
    title=f"{selected_county} 歷年可生育女性人口佔比（堆疊面積）與出生率（折線）",
    hovermode="x unified",
    legend=dict(
        orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1
    ),
    margin=dict(l=20, r=20, t=70, b=20),
)

fig.update_xaxes(title_text="年份", dtick=1)

fig.update_yaxes(
    title_text="人口結構佔比 (%)",
    range=[0, 100],
    title_font=dict(color="#1f77b4"),
    tickfont=dict(color="#1f77b4"),
    secondary_y=False,
)

fig.update_yaxes(
    title_text="出生率 (‰)",
    title_font=dict(color="#d62728"),
    tickfont=dict(color="#d62728"),
    secondary_y=True,
)

st.plotly_chart(fig, use_container_width=True)
