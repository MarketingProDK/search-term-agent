# Search-term-agent til Google Ads

*English below.*

En AI-agent, der læser en søgeterm-rapport fra Google Ads, finder spild og foreslår negative søgeord med begrundelse og beregnet besparelse.

Bygget af Jacqueline Petersen, [MarketingPro.dk](https://marketingpro.dk). Dataene er opdigtede og handler om en fiktiv SaaS-virksomhed, Planfjord.

## Idéen: koden regner, AI'en vurderer

| Del | Hvem gør det | Hvorfor |
| --- | --- | --- |
| Forbrug, CPA, besparelse | Python | Tal skal være præcise |
| Beskyttede ord, fx brandet og "free trial" | Python | Det, der aldrig må ske, hører til i koden |
| Hensigt og fase (TOFU, MOFU, BOFU) | Claude | Sprog og hensigt er det, sprogmodeller er gode til |
| Grænser pr. fase og forretningsregler | `forretning.md` | Det er forretningsbeslutninger, ikke AI-beslutninger |
| Tvivlstilfælde | Et menneske | Agenten foreslår, mennesket beslutter |

## Det, agenten gør

1. Læser rapporten og regner forbrug og CPA ud.
2. Claude placerer hver søgning i en fase og vurderer, om virksomheden kan opfylde hensigten.
3. Koden sorterer i bunker: målefejl, negativ, for dyr, god og "et menneske beslutter".
4. Negative søgeord samles, besparelsen beregnes, og koden tjekker, at intet forslag rammer en søgning, der konverterer.

## Eksempler fra testen

- Claude foreslog "free" som negativt søgeord. Koden stoppede det, fordi det ville have blokeret "free trial".
- "login" havde 88 konverteringer, men en værdi på 0. Agenten markerer det som en målefejl, ikke en succes.
- "software for nonprofits" var uden for målgruppen ifølge Claude, men havde en CPA på halvdelen af målet. Den blev sendt til et menneske i stedet for at blive blokeret.

## Begrænsninger

Ikke analyseret pr. enhed, geografi eller tid. Et negativt søgeord gælder alle enheder, så tjek altid, før det bruges.

## Sådan kører du den

```
pip install anthropic
set ANTHROPIC_API_KEY=din-nøgle
python search_agent.py
```

Claudes vurdering gemmes i `vurdering.json`, så næste kørsel er gratis.

---

# Search-term agent for Google Ads

An AI agent that reads a Google Ads search terms report, finds wasted spend and suggests negative keywords with reasoning and calculated savings.

Built by Jacqueline Petersen, [MarketingPro.dk](https://marketingpro.dk). The data is fictional and describes an invented SaaS company, Planfjord.

**The principle:** the code does the maths and the hard rules (protected terms, conflict checks), Claude judges intent and funnel stage (TOFU, MOFU, BOFU), the business rules live in `forretning.md`, and a human decides the unclear cases.

**Limitations:** not analysed by device, location or time.

© Jacqueline Petersen. Shared for viewing. All rights reserved.
