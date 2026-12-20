# Het Wysevision-boek bouwen

Twee boekmaten, elk met twee uitvoeren, uit één bron. `build.py` bouwt ze altijd allebei:

| Bestand | Voor |
|---|---|
| `docs/Wysevision-handleiding.pdf` | Zelf printen of op een scherm lezen. A4, met omslag. |
| `docs/druk/binnenwerk.pdf` | De drukkerij. A4 met 3 mm afloop rondom (216 × 303 mm), gespiegelde marges, hoofdstukken en delen op een rechterpagina. |
| `docs/druk/omslag.pdf` | De drukkerij. Achterkant, rug en voorkant op één vel, met 3 mm afloop. |
| `docs/Wysevision-handleiding-170x240.pdf` | Hetzelfde boek in 17 × 24 cm, om te lezen. |
| `docs/druk-170x240/binnenwerk.pdf` | De drukkerij, 17 × 24 cm met 3 mm afloop (176 × 246 mm). |
| `docs/druk-170x240/omslag.pdf` | Omslag in 17 × 24 cm (het A4-ontwerp verkleind; de verhouding is bijna gelijk). |

In 17 × 24 is de tekst 10 pt in plaats van 10,5 pt, staan de schermafbeeldingen breder in de bladspiegel
(even groot als in A4), krijgen smalle tabelkolommen ruimte voor hun langste woord en breken lange paden na
een `/`. De inhoud is precies dezelfde. De hardcover-omslag (`RUG_MM`) is alleen er voor A4: voor 17 × 24
zijn eerst de maten van de drukker nodig.

## Bouwen (Debian/Ubuntu)

    sudo apt install python3-reportlab python3-fonttools fonts-inter
    python3 docs/handleiding/otf2ttf.py     # Inter omzetten naar TTF voor reportlab (eenmalig)
    python3 docs/handleiding/build.py       # beide uitvoeren
    python3 docs/handleiding/build.py thuis # of alleen de thuisversie

## Voor de drukkerij

- De rugdikte hangt af van het papier. Standaard rekent het script 0,05 mm per pagina (ongeveer 90 g/m²).
  Vraag je drukker de dikte van het papier en bouw opnieuw, bijvoorbeeld:
  `RUG_MM_PER_PAGINA=0.06 python3 docs/handleiding/build.py drukkerij`
- Snijtekens staan er standaard niet op (de meeste online drukkerijen willen ze niet). Wil je drukker ze wel:
  `SNIJTEKENS=1 python3 docs/handleiding/build.py drukkerij`
- De kleuren zijn RGB; de drukkerij zet ze om naar CMYK. Het turkoois kan daardoor iets doffer uitvallen.
- Het binnenwerk wordt aangevuld met lege pagina's tot een veelvoud van 4 (nodig voor de meeste bindwijzen;
  daarvoor is `pypdf` nodig: `sudo apt install python3-pypdf`).

## De inhoud

- `content.py` brengt alles samen; elk deel staat in een eigen bestand (`deel_start.py`, `deel_kijken.py`,
  `deel_opnemen.py`, `deel_apps.py`, `deel_instellen.py`, `deel_beheer.py`, `deel_server.py`, `deel_hulp.py`).
- In de tekst: `**vet**`, `*cursief*`, `` `code` `` en `[[Hoofdstuktitel]]`, wat in het boek "hoofdstuk N"
  wordt, met een link. Een onbekende titel stopt het bouwen.
- De woordenlijst (`GLOSSARY`) en de trefwoorden voor het register (`INDEX_TERMS`) staan in `content.py`.
  Elk trefwoord telt per hoofdstuk één keer: de eerste alinea, lijstregel of tabelcel waarin het voorkomt.
- De schermafbeeldingen staan in `img/` en gebruiken verzonnen zenders en programma's. Opnieuw maken:
  `python3 docs/handleiding/schermen.py /tmp/schermen` (daarna de gewenste PNG's als JPG in `img/` zetten).
