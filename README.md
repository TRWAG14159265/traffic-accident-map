# 北北基宜桃 易肇事路口熱點地圖（A1＋A2）

交叉視覺化 **內政部警政署** 近 3 年 A1（死亡）／ A2（受傷）道路交通事故：
- **雙層切換**：聚合圓點（A1 深紅、A2 橘色、**大小＝件數**）⇄ **熱力圖**
- **Top 20 易肇事路口**：點擊定位＋ **Google Maps 街景連結**
- **24 小時肇事時段分布**

## 資料下載

前往 `data.gov.tw` 下載警政署 A1 / A2 事故 CSV 放入 `data/raw/`：
- 即時 A1：https://data.gov.tw/dataset/12818
- 即時 A2：https://data.gov.tw/dataset/13139
- 或搜尋「**傷亡道路交通事故資料**」下載近 3 年年度 CSV（如 112、113、114 年）

## 執行

```powershell
cd C:\Users\William\.gemini\antigravity\scratch\traffic-accident-map
python parse_accidents.py
python build_dashboard.py
```
