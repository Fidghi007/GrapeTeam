# GrapeTeam
## Inspiration
Ako študenti na Slovensku poznáme stres z rýchleho sťahovania z internátu. Podmienky prenájmu sú roztrúsené v správach, inzerátoch a poznámkach, takže v zhone ľahko prehliadnete chýbajúce energie, výšku kaucie alebo podmienky výpovede. V rámci **Challenge #5: Make It Disappear** sme chceli tento manuálny proces zjednodušiť pre **jednu konkrétnu úlohu**: overenie podmienok prenájmu pred podpisom zmluvy.

## What It Does
Náš prototyp spracuje oznámenie z internátu, správy od prenajímateľa a poznámky študenta v jednom kroku:
- **Zhromaždí kľúčové fakty:** nájom, energie, kauciu a dôležité termíny.
- **Označí nejasnosti (_Non-ideal case_):** namiesto domýšľania otvorene upozorní na chýbajúce alebo nejednoznačné údaje.
- **Pripraví návrhy (_Draft_):** vytvorí kontrolný zoznam otázok pred podpisom a návrh správy prenajímateľovi na kontrolu človekom.
- **Zobrazí _Hassle Receipt_:** porovná pôvodné manuálne kroky s novým postupom (s jasným označením odhadovaných a simulovaných hodnôt).

Úsporu manuálnych krokov a transparentnosť kontroly vyjadrujeme v našom prehľade pomocou jednoduchého vzťahu:

$$\Delta S = S_{\text{manual}} - S_{\text{AI}}, \qquad C = \frac{F_{\text{verified}}}{F_{\text{total}}}$$

kde \(\Delta S\) predstavuje ušetrené kroky oproti ručnému overovaniu a \(C\) vyjadruje mieru úplnosti overených faktov \(F_{\text{verified}}\) z celkového počtu povinných bodov \(F_{\text{total}}\).

## How We Built It
Prototyp sme vytvorili vo **VS Code** ako jednoduchý _thin slice_:
1. Pripravili sme syntetické testovacie súbory pre bežný aj neúplný scenár.
2. Vytvorili sme modul analýzy, ktorý spojí vstupné texty a cez LLM so striktnými pravidlami vráti štruktúrovaný výstup.
3. Logiku sme prepojili s prehľadným rozhraním na kontrolu neistôt a úpravu návrhu správy pred jej odoslaním.

## Challenges We Ran Into
- **Zabránenie halucináciám:** Najväčšou výzvou bolo nastaviť AI tak, aby nevymýšľala chýbajúce sumy či termíny, ale otvorene priznala neistotu.
- **Zúženie rozsahu:** Museli sme zúžiť pôvodný široký nápad na jeden konkrétny, overiteľný krok pred podpisom zmluvy.
- **Tímová synchronizácia:** Zosúladenie práce v tíme, vetiev a prvých commitov cez GitHub v krátkom čase.

## Accomplishments That We're Proud Of
Postavili sme funkčný prototyp od roztrúsených poznámok až po použiteľný kontrolný zoznam a návrh správy, ktorý necháva finálne rozhodnutie na človeku a otvorene pracuje s chýbajúcimi údajmi.

## What We Learned
- Pri AI nástrojoch pre bežný život je najdôležitejšia **transparentnosť** — používateľ potrebuje jasne vidieť, čo je overený fakt, čo chýba a čo si musí overiť sám.
- Prakticky sme si osvojili tímovú prácu s Gitom, GitHubom a meranie úspory krokov (_Hassle Receipt_). 