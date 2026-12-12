.0f} 人（男 %{customdata[3]:,.0f} / 女"
        " %{customdata[4]:,.0f}）<br>"
        + "新生兒性別比：%{customdata[5]:.1f}<br>"
        + "統計年數：%{customdata[6]} 年"
        + "<extra></extra>"
    ),
)

# 靜態模式下加入整體線性趨勢線
if show_trendline and time_mode != "歷年動態播放 (2017→2025)" and len(plot_df) >= 2:
    x_vals = plot_df["年平均房價所得比"].to_numpy()
    y_vals = plot_df["annual_cbr"].to_numpy()
    slope, intercept = np.polyfit(x_vals, y_vals, 1)
    x_line = np.linspace(x_vals.min() - 0.3, x_vals.max() + 0.3, 100)
    y_line = slope * x_line + intercept

    fig.add_trace(
        go.Scatter(
            x=x_line,
            y=y_line,
            mode="lines",
            name=f"全臺線性趨勢線 (r = {corr_r:.2f})",
            line=dict(color="#4A5568", width=2, dash="dash"),
            hoverinfo="skip",
        )
    )

fig.update_layout(
    height=640,
    template="plotly_white",
    hovermode="closest",
    legend=dict(
        orientation="h",
        yanchor="bottom",
        y=1.02,
        xanchor="right",
        x=1,
        title_text="",
    ),
    xaxis=dict(showgrid=True, gridcolor="#EDF2F7", zeroline=False),
    yaxis=dict(showgrid=True, gridcolor="#EDF2F7", zeroline=False),
    margin=dict(l=40, r=30, t=80, b=50),
)

st.plotly_chart(fig, use_container_width=True)

# --- 展開檢視數據明細 ---
with st.expander("📋 檢視目前圖表對應的 21 縣市數據明細"):
    display_df = (
        plot_df[[
            "county",
            "行政區分類",
            "年平均房價所得比",
            "annual_cbr",
            "annual_births",
            "male_births",
            "female_births",
            "sex_ratio",
        ]]
        .rename(
            columns={
                "county": "縣市",
                "年平均房價所得比": "房價所得比 (倍)",
                "annual_cbr": "年粗出生率 (‰)",
                "annual_births": "新生兒總數 (人)",
                "male_births": "男嬰數 (人)",
                "female_births": "女嬰數 (人)",
                "sex_ratio": "性別比",
            }
        )
        .sort_values("房價所得比 (倍)", ascending=False)
    )

    st.dataframe(
        display_df.style.format({
            "房價所得比 (倍)": "{:.2f}",
            "年粗出生率 (‰)": "{:.2f}",
            "新生兒總數 (人)": "{:,.0f}",
            "男嬰數 (人)": "{:,.0f}",
            "女嬰數 (人)": "{:,.0f}",
            "性別比": "{:.1f}",
        }),
        use_container_width=True,
        hide_index=True,
    )
      hide_index=True,
  )
