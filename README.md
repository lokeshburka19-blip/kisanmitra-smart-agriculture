# KisanMitra - Smart Agriculture Decision Support System

A farmer-focused Smart Agriculture Decision Support System designed specifically for Indian farmers, combining ML crop suitability prediction, soil analysis, seasonal calendars, organic & chemical fertilizer guidance, nearby fertilizer shop discovery, MySQL-backed 5-year market price history, nearby mandi price comparison with transport-aware selling decision support, and profit/loss estimation — **with zero login walls**.

## Ten Core Farmer Questions Answered
1. **Which crop should I cultivate?** — Practical crop recommendations with plain-language reasons.
2. **Is my soil suitable for that crop?** — NPK, pH, and soil-type suitability check.
3. **What is the best growing season?** — Kharif, Rabi, and Zaid windows by state/district.
4. **Which organic or chemical fertilizers should I use?** — Organic manures, biofertilizers, and chemical doses in 45/50 kg bags.
5. **How much might cultivation cost?** — Seed, fertilizer, labour, irrigation, and other expenses in INR.
6. **How much yield can I potentially obtain?** — Indicative yield ranges (per hectare and per acre).
7. **What is the expected profit or loss?** — Break-even price and estimated net profit/loss.
8. **Which nearby mandi offers a better selling price?** — Distance, stored vs verified live prices, transport cost, and net selling amount.
9. **Where can I purchase fertilizers?** — Nearby KVK, PACS, IFFCO, RBK, and licensed agro dealers.
10. **What are the risks associated with cultivating this crop?** — Weather, disease, pest, and price risks.

> **Disclaimer:** Yields, cultivation expenses, profits, and market prices shown by this system are indicative planning estimates and are **not guaranteed**.

## Navigation Sections
1. Farmer Dashboard
2. Crop Recommendation
3. Crop Information
4. Soil Analysis
5. Fertilizer Recommendations
6. Nearby Fertilizer Shops
7. Market Prices
8. Nearby Mandis
9. Five-Year Price Comparison
10. Profit Estimator
11. Prediction History

## MySQL & Data Source Policy
- **Historical prices, mandis, fertilizer shops, and prediction history** are stored in **MySQL** (`sql/schema.sql`).
- **Live mandi APIs are disabled by default** (`ENABLE_LIVE_MARKET_API=false`). Stored database prices are explicitly labeled as **Latest Stored Price (MySQL)** and are never misrepresented as real-time live prices.
- If MySQL credentials are not yet configured in `.env`, the system can run in local SQLite fallback mode (`ALLOW_SQLITE_FALLBACK=true`), transparently labeled in the UI and `/api/v1/system/status`.

## Setup & Run

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your MYSQL_HOST, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE

# Optional: verify MySQL schema & seed explicitly
python sql/seed_mysql.py

# Start the web application (Farmer UI + FastAPI backend)
uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000` in your browser (supports English, తెలుగు / Telugu, and हिन्दी / Hindi).

## Running Tests

```bash
pytest tests/ -v
```
