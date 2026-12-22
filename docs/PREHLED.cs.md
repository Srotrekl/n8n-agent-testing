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
| Ollama, model `qwen2.5:3b` | lokální jazykový model |
| Docker Compose | spuštění n8n a Ollamy jen na vlastním počítači |
| Python 3.11+, pytest, requests | testy volající agenta přes webhook (HTTP adresu) |
| JSON Schema | pevný tvar odpovědi agenta a testovacích dat |
| Node.js | offline testy JavaScriptu v uzlu workflow |
| ruff, pre-commit, gitleaks | kontrola kódu a hledání tajných klíčů |
| GitHub Actions, Dependabot | automatické offline kontroly a hlídání verzí |

## Stav
- **Hotovo:** testovací framework, kontroly v CI, dokumentace, slabý agent V1 a testy
  rozhodnutí, nástrojů a zápisu do tabulky.
- **Plánováno:** testovací útoky, zabezpečený agent V2, opakovaná měření a report.
- **Výsledky odolnosti proti útokům zatím nejsou.**

## Jak byla použita AI
Kód, testy, dokumentaci, n8n workflow a ukázkové testovací případy napsala AI na zadání autora.

Všechna firma, osoby i data jsou fiktivní. Spuštění popisuje [README](../README.md#how-to-run).
