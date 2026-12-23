import csv
import json
import os
import anthropic

MAAL_CPA = 80
# Hvor mange gange mål-CPA hver fase må koste (forretningsbeslutning, se forretning.md)
GRAENSE = {"BOFU": 1.0, "MOFU": 2.0}

# 1. LÆS DATA
with open("search_terms.csv", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
for r in rows:
    r["term"] = r["Search term"]
    r["cost"] = float(r["Cost"])
    r["conv"] = float(r["Conv."])
    r["value"] = float(r["Conv. value"])
    r["cpa"] = r["cost"] / r["conv"] if r["conv"] else None

with open("beskyttede_ord.csv", encoding="utf-8") as f:
    beskyttede = [(r["ord"].lower(), r["match"]) for r in csv.DictReader(f)]

with open("eksisterende_negative.csv", encoding="utf-8") as f:
    eksisterende = {r["negativt_soegeord"].lower() for r in csv.DictReader(f)}

with open("forretning.md", encoding="utf-8") as f:
    forretning = f.read()

total = sum(r["cost"] for r in rows)
print(f"{len(rows)} søgninger indlæst, samlet forbrug {total:,.0f}")


def er_beskyttet(term):
    t = term.lower()
    for ord, match in beskyttede:
        if match == "eksakt" and t == ord:
            return True
        if match == "indeholder" and ord in t:
            return True
    return False


# 2. CLAUDE VURDERER FASE OG HENSIGT FOR ALLE SØGNINGER
# Svaret gemmes i vurdering.json, så vi ikke betaler for det igen ved næste kørsel.
if os.path.exists("vurdering.json"):
    with open("vurdering.json", encoding="utf-8") as f:
        vurderinger = json.load(f)
    print("Bruger gemt vurdering fra vurdering.json")
else:
    print("Claude vurderer søgningerne i portioner á 25 ...")
    klient = anthropic.Anthropic()
    vurderinger = []
    for i in range(0, len(rows), 25):
        portion = rows[i:i + 25]
        liste = "\n".join(r["term"] for r in portion)
        prompt = (
            "Du er specialist i Google Ads. Vurder hver søgning ud fra virksomhedens kontekst.\n\n"
            "For hver søgning:\n"
            "- fase: TOFU, MOFU eller BOFU (se konteksten)\n"
            "- relevant: ja, hvis virksomheden kan opfylde hensigten, ellers nej\n"
            "- negativt_ord: hvis relevant er nej, det korte negative søgeord, der fanger mønstret, "
            "fx 'job' eller 'template'. Ellers tom.\n"
            "- begrundelse: højst 10 ord\n\n"
            "Regn ikke på penge. Brug kun konteksten.\n"
            "Svar KUN med JSON: en liste af objekter med felterne soegeord, fase, relevant, negativt_ord, begrundelse.\n\n"
            f"KONTEKST:\n{forretning}\n\nSØGNINGER:\n{liste}"
        )
        svar = klient.messages.create(
            model="claude-haiku-5-5",
            max_tokens=8000,
            messages=[{"role": "user", "content": prompt}],
        )
        tekst = "".join(b.text for b in svar.content if b.type == "text")
        if "[" not in tekst:
            print(f"⚠️ Portion {i // 25 + 1} gav intet JSON (stop: {svar.stop_reason}). Start af svaret: {tekst[:200]!r}")
            continue
        try:
            vurderinger += json.loads(tekst[tekst.find("["): tekst.rfind("]") + 1])
            print(f"  portion {i // 25 + 1} færdig")
        except json.JSONDecodeError:
            print(f"⚠️ Portion {i // 25 + 1} kunne ikke læses (stop: {svar.stop_reason})")
    with open("vurdering.json", "w", encoding="utf-8") as f:
        json.dump(vurderinger, f, ensure_ascii=False, indent=1)

v_map = {v["soegeord"].lower(): v for v in vurderinger}
mangler = 0
for r in rows:
    v = v_map.get(r["term"].lower())
    if not v:
        mangler += 1
        v = {"fase": "?", "relevant": "?", "negativt_ord": "", "begrundelse": "Ikke vurderet"}
    r["fase"] = v["fase"]
    r["relevant"] = str(v["relevant"]).lower()
    r["neg"] = (v.get("negativt_ord") or "").lower().strip()
    r["grund"] = v["begrundelse"]
if mangler:
    print(f"⚠️ {mangler} søgninger blev ikke vurderet af Claude og sendes til et menneske")

# 3. KODEN BESLUTTER UD FRA TAL, FASE OG REGLER
bunker = {k: [] for k in ["maalefejl", "menneske", "negativ", "tofu", "for_tidligt", "tjek_side", "god"]}

for r in rows:
    if r["conv"] > 0 and r["value"] == 0:
        bunker["maalefejl"].append(r)
    elif r["fase"] == "?" or (er_beskyttet(r["term"]) and (r["relevant"] == "nej" or r["conv"] == 0)):
        bunker["menneske"].append(r)
    elif r["relevant"] == "nej" and (r["conv"] == 0 or r["cpa"] > 2 * MAAL_CPA):
        # Irrelevant hensigt, og ingen eller meget dyre konverteringer: negativ
        bunker["negativ"].append(r)
    elif r["relevant"] == "nej":
        # Claude siger irrelevant, men den konverterer billigt. Måske tager Claude fejl.
        r["grund"] = f"Irrelevant ifølge Claude, men CPA {r['cpa']:,.0f}. {r['grund']}"
        bunker["menneske"].append(r)
    elif r["fase"] == "TOFU" and not er_beskyttet(r["term"]):
        bunker["tofu"].append(r)
    elif r["conv"] == 0 and r["cost"] < MAAL_CPA:
        bunker["for_tidligt"].append(r)
    elif r["conv"] == 0:
        bunker["tjek_side"].append(r)
    elif r["cpa"] > GRAENSE.get(r["fase"], 1.0) * MAAL_CPA:
        bunker["tjek_side"].append(r)
    else:
        bunker["god"].append(r)

navne = {
    "maalefejl": "Målefejl: konverteringer uden værdi",
    "menneske": "Et menneske beslutter",
    "negativ": "Negativ: hensigt vi ikke kan opfylde",
    "tofu": "TOFU: flyt til SEO og content",
    "for_tidligt": "For tidligt at vurdere",
    "tjek_side": "Relevant, men for dyr: tjek annonce og side",
    "god": "God",
}
print("\n=== Beslutninger ===")
for k, liste in bunker.items():
    print(f"{navne[k]:<45} {len(liste):>3} søgninger  {sum(r['cost'] for r in liste):>8,.0f}")

# 4. NEGATIVE SØGEORD: SAML, REGN BESPARELSE OG TJEK KONFLIKTER
forslag = {}
for r in bunker["negativ"] + bunker["tofu"]:
    ord = r["neg"] or r["term"].lower()
    forslag.setdefault(ord, []).append(r)

# Gode søgninger = relevante, ikke TOFU og med rigtige konverteringer
gode = [r for r in rows if r["conv"] > 0 and r["value"] > 0 and r["relevant"] == "ja" and r["fase"] != "TOFU"]

print("\n=== Forslag til negative søgeord ===")
samlet = 0
konflikter = []
for ord, ramte in sorted(forslag.items(), key=lambda x: -sum(r["cost"] for r in x[1])):
    besparelse = sum(r["cost"] for r in ramte)
    konflikt = [g["term"] for g in gode if ord in g["term"].lower() and g not in ramte]
    if ord in eksisterende:
        status = "findes"
    elif konflikt or er_beskyttet(ord):
        status = "⛔"
        konflikter.append((ord, konflikt or ["et beskyttet ord"]))
    else:
        status = "✅"
        samlet += besparelse
    print(f"{status}  {ord:<35} {len(ramte):>2} søgn.  {besparelse:>6,.0f}  {ramte[0]['fase']}")

if konflikter:
    print("\n⛔ Ikke foreslået, fordi de ville blokere gode søgninger:")
    for ord, k in konflikter:
        print(f"  '{ord}' rammer: {', '.join(k[:3])}")

print(f"\nMulig besparelse med de godkendte forslag: {samlet:,.0f} af {total:,.0f} ({samlet / total:.0%})")

print("\nRelevant, men for dyr. Tjek annonce, landingsside og rejse:")
for r in sorted(bunker["tjek_side"], key=lambda r: r["cost"], reverse=True):
    cpa = f"CPA {r['cpa']:,.0f}" if r["cpa"] else f"0 konv., {r['cost']:,.0f}"
    print(f"  💸 {r['term']} ({r['fase']}, {cpa})")

print("\nEt menneske beslutter:")
for r in bunker["maalefejl"] + bunker["menneske"]:
    print(f"  🔒 {r['term']} ({r['grund']})")

print("\nBegrænsninger: Ikke analyseret pr. enhed, geografi eller tid.")
