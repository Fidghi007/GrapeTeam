# Dorm-to-Flat Assistant (5-GrapeTeam)

Prototyp pre výzvu **Challenge 5: Make It Disappear**.

Pomáha študentovi na Slovensku pri sťahovaní z internátu zhromaždiť podmienky prenájmu z viacerých poznámok, odkazov na inzeráty alebo súborov zmluvy, označiť chýbajúce alebo nejasné údaje a pripraviť kontrolný zoznam a návrh správy pre prenajímateľa (`Draft`) na kontrolu človekom.

## Požiadavky
- Python 3.10+
- Prístup k PERUN API (`https://api.telit-hackathon2026.com/v1`)
- Knižnice pre prácu so súbormi zmlúv a odkazmi: `pypdf`, `python-docx`, `beautifulsoup4` (súčasť `requirements.txt`)

## Spustenie v termináli (VS Code)
1. Nainštalujte závislosti:
   ```bash
   py -m pip install -r requirements.txt
   # alebo (na Windows, ak príkaz pip nie je v PATH):
   py -m pip install streamlit requests pypdf python-docx beautifulsoup4
   # Príkaz na spustenie programu
   py -m streamlit run app.py
