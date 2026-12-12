# 台灣出生率因素整合視覺化

以台灣縣市與年度資料呈現出生率及相關人口、房價、薪資與婚姻趨勢的互動式資料視覺化平台。使用者可切換主題、縣市與年份範圍，並透過地圖及圖表比較資料變化。

<img src="./data/screenshot.png" width="800" alt="台灣出生率因素整合視覺化首頁" />

## 核心功能

- 首頁互動地圖：切換資料年月、點選縣市，查看出生數、粗出生率及男女出生數
- 縣市出生率：預設顯示全台灣，可切換縣市與年份範圍
- 房價：檢視縣市房價所得比，支援年度與時間範圍比較
- 可生育女性人口：比較人口結構與出生率的年度變化
- 實質薪資：選擇縣市，比較經 CPI 調整後的實質月提繳工資
- 結婚率：檢視粗結婚率、粗出生率及相關出生資料
- 各年齡段生育比例：比較不同年齡層與年度的生育率分布
- 右側出生率面板：可在房價、實質薪資、各年齡段生育比例頁面開啟，方便對照出生率趨勢
- 圖表提供互動提示、滑鼠資訊及資料範圍選擇

## 技術架構

### 應用程式

- Python
- Streamlit

### 資料處理與視覺化

- Pandas
- Plotly
- PyDeck
- OpenPyXL

## 安裝與執行

### 1. 環境需求

- Python 3.10 或更新版本

### 2. 建立虛擬環境（建議）

Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS / Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. 安裝套件

```bash
python -m pip install -r requirements.txt
```

### 4. 啟動平台

在專案根目錄執行：

```bash
streamlit run app.py
```

Streamlit 啟動後會在終端機顯示本機網址，通常是 `http://localhost:8501`。
