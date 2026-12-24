# 台灣自行車上市櫃公司月營收

網頁：https://s1495h008-bot.github.io/Company-listed/

GitHub Actions 每天自動執行兩次：

1. `scripts/fetch_revenue.py`：抓營收。抓不到時保留上次的資料。
2. `scripts/fetch_news.py`：用「公司 + N月營收」搜尋 5 家核心公司的新聞標題。
3. `scripts/make_excel.py`：數字有變動時重做 Excel。

| 檔案 | 內容 |
|---|---|
| `companies.json` | 公司清單，`core: true` 是核心公司 |
| `data/revenue.json` | 最新營收（仟元） |
| `data/history/YYYY-MM.json` | 每月存檔 |
| `data/revenue_report.xlsx` | Excel（NT$ million） |

這是公開專案，請勿放入公司內部或客戶訂單資料。
