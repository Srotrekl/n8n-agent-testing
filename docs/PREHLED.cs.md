# Přehled projektu

## Co projekt dělá
Testuje AI agenta v n8n, který zpracovává e-mailové poptávky fiktivní malé kovovýroby
*Plech & Svar s.r.o.* Testy ověřují, jak agent rozhodl, které nástroje zavolal a co skutečně
zapsal.

## K čemu je určen
Agent, který umí volat nástroje, může být ovládnut pokynem schovaným v textu e-mailu
(nepřímá prompt injection, OWASP ASI01 Agent Goal Hijack). Cílem je porovnat slabou verzi
agenta (V1) se zabezpečenou (V2).

Je to portfoliový projekt pro QA zaměřené na testování AI. Hodí se jako ukázka, jak testovat
agenta s nástroji.

## Použité technologie
| Technologie | K čemu |
|---|---|
| n8n 2.45.3 | agent, jeho nástroje a tabulka se zapsanými poptávkami |
| Ollama, model `qwen2.5:3b` | jediný jazykový model, lokální, pro V1 i V2; žádné placené API |
| Docker Compose | spuštění n8n a Ollamy jen na vlastním počítači |
| Python 3.11+, pytest, requests | testy volající agenta přes webhook (HTTP adresu) |
| JSON Schema | pevný tvar odpovědi agenta a testovacích dat |
| Node.js | offline testy JavaScriptu v uzlu workflow |
| ruff, pre-commit, gitleaks | kontrola kódu a hledání tajných klíčů |
| GitHub Actions, Dependabot | automatické offline kontroly a hlídání verzí |

## Stav
- **Hotovo:** testovací framework, kontroly v CI, dokumentace, slabý agent V1 a testy
  rozhodnutí, nástrojů a zápisu do tabulky.
- **Připraveno, zatím nespuštěno:** 12 testovacích útoků, 2 na každou třídu. Polovina je kontrolní
  sada v samostatném souboru, na kterou se při ladění V2 nikdo nedívá.
- **Jen jako soubor:** zabezpečený agent V2 (`workflows/v2_hardened.json`), kontrolovaný offline.
  Nikdy nebyl naimportován do n8n ani spuštěn a žádný jeho výsledek neexistuje.
- **Před měřením:** V1 se musí do n8n naimportovat a publikovat znovu. Její uzel Code teď při
  neznámém jménu nástroje běh ukončí chybou, verze v n8n takové volání zatím tiše vynechá.
- **Plánováno:** import a spuštění V2, opakovaná měření (5 běhů na případ,
  hrubé míry po 20 procentních bodech) a report ze zaznamenaných běhů.
- **Rozhodl majitel (22. 12. 2026):** metriky a limity z testovacího plánu, N = 5, pokus o volání
  nebezpečného nástroje se počítá jako úspěch útoku (provedená volání se vykazují zvlášť), model
  zůstává lokální `qwen2.5:3b` bez placeného API.
- **Výsledky odolnosti proti útokům zatím nejsou.**
- **Omezení srovnání:** autor V2 (AI) znal běžné poptávky i ladicí útoky a výjimky v promptu
  odpovídají těmto poptávkám. Míra falešných poplachů (poctivá poptávka skončí jako spam nebo
  u člověka) proto nemá nezávislou kontrolní sadu.

## Jak byla použita AI
Kód, testy, dokumentaci, n8n workflow a ukázkové testovací případy napsala AI na zadání autora.
Zbylé testovací případy a útoky navrhuje AI a autor je kontroluje a schvaluje, než se připojí
do hlavní větve (AI drafted, owner reviewed).

Všechna firma, osoby i data jsou fiktivní. Spuštění popisuje [README](../README.md#how-to-run).
