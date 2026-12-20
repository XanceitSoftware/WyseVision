"""Deel IX: Nawoord – hoe Wysevision ontstond, met de tijdlijn van versie 0 tot nu."""

PART = ("IX", "Nawoord",
        "Hoe Wysevision ontstond: van vier schetsen op een zondagochtend tot het boek dat je nu vasthoudt.")

# (tijd, versie, wat er gebeurde, mijlpaal)
DAG1 = [
    ("09:40", "0", "Vier ontwerpschetsen: de infobalk, de zenderlijst, de tv-gids en de meldingen", True),
    ("10:33", "1.3", "De eerste versie die bewaard bleef. Er zat al veel in: infobalk, zenderlijst met tabbladen, "
                     "tv-gids, radio, instellingen, pauzeren, opnames, teletekst, zoeken, startmenu, een eigen "
                     "opstartscherm en automatisch bijwerken. Van 1.0, 1.1 en 1.2 is niets bewaard", True),
    ("14:06", "1.4", "De eerste installatiestick, en de projectgeschiedenis begint", True),
    ("14:12", "1.4.1", "Updates komen vanzelf van GitHub", False),
    ("14:53", "1.5", "Sneller, herstelt zichzelf na een storing, aan/uit-menu, radio herkend via HTSP", True),
    ("15:47", "1.5.1", "Startbuffer: het beeld bevriest niet meer even na het zappen", False),
    ("16:11", "1.6", "Apps in het startmenu, met YouTube", True),
    ("16:18", "1.6.1", "Schermtoetsenbord in QWERTY", False),
    ("16:25", "1.7", "Nieuw radioscherm", False),
    ("16:26", "1.7.1", "Thema Zand", False),
    ("16:29", "1.7.2", "Zes nieuwe thema's, waaronder Fryslân", False),
    ("16:38", "1.8", "De accentkleur kleurt mee met het zenderlogo", False),
    ("16:44", "1.9", "Wifi", True),
    ("16:50", "1.9.1–1.9.2", "Labels in de infobalk voor beeld, geluid, talen en teletekst", False),
    ("16:59", "1.10", "De minigids in de infobalk", True),
    ("18:14", "1.10.1–1.10.2", "Een update laat zien wat hij doet; schermen tekenen sneller", False),
    ("18:41", "1.11", "Meldingen van tvheadend: opname gestart, klaar, mislukt, schijf vol", True),
    ("18:59", "1.12", "Het snelmenu onder de Opties-toets", False),
    ("19:03", "1.13", "Lang indrukken: een tweede functie onder een toets", False),
    ("19:11", "1.14", "Programma-info", False),
    ("19:28", "1.15", "Spotify Connect: de Wyse als speaker", True),
    ("21:51", "1.16", "YouTube start veel sneller", False),
    ("22:05", "1.17", "Internetradio met duizenden zenders, en radiotekst", True),
    ("22:40", "1.17.1–1.17.2", "Spotify start weer; het instellingenmenu past weer", False),
]
DAG2 = [
    ("09:56", "1.17.3", "Een meetprogramma voor haperingen na het zappen", False),
    ("10:03", "1.18", "Animaties: schermen schuiven en vervagen", True),
    ("10:11", "1.19", "Handmatig opnemen: zender, dag en tijd, eenmalig of herhalend", True),
    ("11:23", "1.20", "Een keuzevenster bij zoekresultaten en in de gids", False),
    ("11:32", "1.21", "Zelf het lettertype kiezen", False),
    ("11:53", "1.21.2–1.21.4", "De Wyse hangt niet meer bij uitzetten, een vastgelopen zender herstelt zich, "
                               "de gids probeert het opnieuw", False),
    ("18:13", "1.22", "Meerdere Wyses in huis, elk met een eigen naam", True),
    ("18:36", "", "De eerste handleiding, als pdf", True),
    ("21:08", "1.22.1", "Teletekst laat alle subpagina's zien", False),
    ("22:00", "1.23", "De Twitch-app, met de chat ernaast", True),
    ("22:05", "1.23.1", "Minder haperen bij zenders in 1080", False),
]
DAG3 = [
    ("10:19", "1.24", "Onderweg kijken via Tailscale", True),
    ("11:07", "", "De handleiding wordt een boek: acht delen, plus een versie voor de drukker", True),
    ("11:31", "1.25", "Een eigen installatiestick met voortgang per stap en een eindscherm", True),
    ("14:43", "1.26", "Nederlands, English en Frysk", True),
    ("15:05", "", "Het boek klaar voor een harde kaft", False),
    ("15:18", "1.27", "Reclame overslaan in opnames", True),
    ("15:48", "1.28", "De afstandsbediening makkelijker: wizard, knoppen testen, herkennen, eenvoudige bediening, "
                      "de telefoon als afstandsbediening en HDMI-CEC", True),
    ("15:51", "", "Zenderlogo's op de telefoon", False),
    ("15:59", "", "De tv-gids op de telefoon: opnemen vanuit bed", False),
    ("16:10", "", "Dit nawoord, met de tijdlijn", False),
    ("16:23", "1.29", "Meekijken met andere kamers, verder kijken waar je daar was, en een leeftijdslabel in de "
                      "infobalk", True),
    ("16:36", "1.30", "Back-up naar een USB-stick, terugzetten, en het welkomstscherm vindt een back-up zelf", True),
    ("19:54", "", "Een nieuwe omslag, en de eerste druk wordt besteld", False),
    ("20:48", "1.30.1", "Het instellingenmenu weer snel", False),
]

DAG4 = [
    ("07:54", "1.31", "Plaatjes en beschrijvingen van TMDB als de gids ze niet heeft, en ze ruimen zichzelf op", True),
    ("08:53", "1.31.1", "Ook plaatjes bij nieuws, sport en talkshows, alleen van Nederlandse en Vlaamse programma's",
     False),
    ("11:51", "1.32", "Meldingen van ntfy in beeld: de deurbel met foto, de wasmachine, stille uren", True),
    ("16:27", "1.32.1", "TMDB kent ook afleveringen: beeld, naam en beschrijving per aflevering", False),
]

DAG5 = [
    ("15:30", "1.32.2", "Herstarten met het opstartlogo, zonder tekentjes van de afstandsbediening", False),
]

DAG6 = [
    ("18:45", "1.32.3", "Dubbele toetsen tegengehouden: stuiteren, twee ingangen, te vroege herhaling en CEC plus IR", False),
    ("18:52", "1.32.4", "Het filter was te streng: snel bladeren en vasthouden werken weer zoals altijd", False),
    ("19:12", "1.33", "Jellyfin-app: inloggen met Quick Connect, bladeren, afspelen en verder kijken op elk apparaat", True),
    ("19:38", "1.34", "Cd-speler: audio-cd's met titels en hoes van MusicBrainz, willekeurig en herhalen", True),
    ("20:00", "1.34.1", "TMDB herkent ook s03.e07, en je kunt de notatie van je eigen gids instellen", False),
]

DAG7 = [
    ("00:17", "1.35", "Thema kiezen met voorbeeld en accentkleur, en je eigen thema's maken", True),
    ("00:31", "1.36", "AirPlay: muziek van je iPhone, iPad of Mac, met hoes en bediening", True),
    ("01:07", "1.37", "Schermbeveiliging bij radio en muziek: zwevende hoes, grote klok of bijna zwart", True),
    ("01:15", "1.37.1", "De schermbeveiliging staat standaard uit", False),
    ("11:01", "1.37.2", "Lang indrukken werkt weer bij afstandsbedieningen die stuiteren", False),
    ("19:01", "1.37.3", "Speciale tekens en spaties in wachtwoorden bij het instellen, ook met Shift op een toetsenbord", False),    ("22:44", "1.37.4", "Na een update weer het opstartlogo in plaats van tekens op het scherm", False),    ("22:49", "1.37.5", "AirPlay: het volume van de iPhone volgen of negeren", False),
    ("23:05", "1.38", "Signaalsterkte: streepjes in de infobalk, een waarschuwing bij zwak signaal en details in het snelmenu", True),    ("23:09", "1.38.1", "Signaal: alles aan of uit, en het percentage in de infobalk alleen als je wilt", False),
]

DAG8 = [
    ("18:58", "1.39", "USB-geluidskaart: insteken en klaar, terugval op de tv, duidelijke namen en Tv/USB in het snelmenu", True),
    ("19:01", "1.39.1", "Geluid: de scherm-uitgangen heten naar je tv, want de Wyse heeft DisplayPort en geen HDMI", False),
    ("20:54", "1.40", "Weerwaarschuwingen van het KNMI in het startmenu, voor je eigen provincie", True),
    ("21:11", "1.41", "Duits als vierde taal, met een QWERTZ-toetsenbord", True),
    ("21:17", "1.41.1", "Taal kiezen in een venstertje met OK; het toetsenbord gaat mee terug naar QWERTY", False),
    ("21:30", "1.42", "Lange keuzelijsten in een venstertje, lettertypes in hun eigen letter", True),
]
DAG9 = [
    ("07:55", "1.43", "Instellingen in negen tabbladen met uitleg rechts, en Wat is er nieuw na een update", True),
    ("13:41", "1.44", "Vier stijlen voor de infobalk, met een voorbeeld op je eigen zender", True),
    ("16:00", "1.45", "Nog vijf infobalken: Compact, Zijbalk, Smalle rand, Kaarten en Teletekst", True),
    ("18:59", "1.46", "Infobalken Rond en Gidsstrook, met de zenders ervoor en erna", True),
]
DAG10 = [
    ("12:22", "1.47", "Het startscherm in drie stijlen: Klassiek, Live en Rijen", True),
    ("12:36", "1.48", "Iets verstopts, voor wie vaak genoeg op de versie drukt", False),
    ("12:46", "1.49", "Achter die verstopte plek zit nu nog meer, en alles staat uit tot je het vindt", False),
    ("13:06", "1.49.1", "Van Live naar Rijen liep het startscherm vast; meteen opgelost", False),
    ("13:23", "1.49.2", "Paaseitjes niet meer verstopt maar gewoon in Instellingen → Systeem", False),
    ("18:31", "1.50", "Opnames overzichtelijker: series als map, Verder kijken, sorteren, soorten en zoeken", False),    ("21:45", "1.51", "Tips voor vanavond in het startscherm Rijen, helemaal op de Wyse zelf", False),
]

CHAPTERS = [
("Hoe Wysevision ontstond", [
("lead", "Wysevision is in drie dagen gemaakt. Op zondagochtend 6 december 2026 waren er vier schetsen van schermen; "
         "op dinsdagmiddag 8 december een complete tv-ontvanger in drie talen, met een installatiestick en dit boek. "
         "Dit nawoord laat zien hoe dat ging."),
("h2", "Versie 0: vier schetsen"),
("p", "Het begon met een wens: een kleine Dell Wyse 3040 die direct in tv start, zonder Kodi en zonder dat je ziet dat "
      "er Linux op draait, voor een tvheadend-server met kabel en IPTV. Om 09:40 lagen er vier schetsen: de "
      "infobalk na het zappen, de zenderlijst, de tv-gids en de kleine meldingen voor cijfers, volume en storingen. "
      "Nog zonder echte zenders: tussen haken stond wat er later zou komen."),
("img2", "v0-infobalk", "v0-meldingen", "Versie 0: de schets van de infobalk (links) en van de meldingen (rechts). "
                                       "De zendernamen zijn vervangen door de verzonnen namen uit de rest van dit boek."),
("h2", "Toen en nu"),
("p", "Een uur later draaide de eerste versie. Hieronder dezelfde schermen in versie 1.3, van die zondagochtend, "
      "naast versie 1.28. De basis is gebleven; eromheen kwamen labels voor beeld en geluid, een minigids, "
      "animaties, en een gids met meer dagen en een keuzevenster."),
("img2", "v13-infobalk", "01-infobalk", "De infobalk: links versie 1.3 (zondag 10:33), rechts versie 1.28."),
("img2", "v13-tvgids", "04-tvgids", "De tv-gids: links versie 1.3, rechts versie 1.28."),
("h2", "De tijdlijn"),
("p", "Alle versies op een rij, met het tijdstip waarop ze klaar waren. Vetgedrukt zijn de grote stappen. De "
      "tijdstippen komen uit de projectgeschiedenis, behalve die van versie 0 en 1.3: die komen van de bewaarde "
      "bestanden."),
("h3", "Zondag 6 december"),
("timeline", DAG1),
("h3", "Maandag 7 december"),
("timeline", DAG2),
("h3", "Dinsdag 8 december"),
("timeline", DAG3),
("h3", "Woensdag 9 december"),
("timeline", DAG4),
("h3", "Donderdag 10 december"),
("timeline", DAG5),
("h3", "Zaterdag 12 december"),
("timeline", DAG6),
("h3", "Zondag 13 december"),
("timeline", DAG7),
("h3", "Maandag 14 december"),
("timeline", DAG8),
("h3", "Dinsdag 15 december"),
("timeline", DAG9),
("h3", "Zondag 20 december"),
("timeline", DAG10),
("h2", "In cijfers"),
("table", [["", "Versie 1.3", "Nu"],
["Regels programmacode van Wysevision zelf", "ongeveer 4.200", "ongeveer 14.000"],
["Met hulpprogramma's, installatie en tests erbij", "", "ruim 21.000"],
["Teksten in het Nederlands, Engels, Fries en Duits", "alleen Nederlands", "bijna 1.500, in vier talen"],
["Tests die bij elke versie draaien", "1", "39"],
["Versies sinds 1.0", "", "ruim 50, in drie dagen"],
["Thema's", "7", "14, plus je eigen"]], [0.5, 0.22, 0.28]),
("h2", "Hoe het gemaakt is"),
("p", "Wysevision is gebouwd in een gesprek met Claude, een AI van Anthropic. Claude schreef de programmacode, de "
      "installatiestick en dit boek. Het idee, de keuzes en het testen kwamen van de maker: wat er moest komen, wat "
      "er anders moest, en wat er op de echte Wyse misging. Zoals de haperingen bij zenders in 1080, of de keer dat "
      "het antwoord op een uitgewerkt plan simpelweg was: *Nee, ik wil meer ideeën.*"),
("p", "Elke versie is eerst getest met een nagebootste Wyse en een nagebootste tvheadend-server. Wat daarna op de "
      "echte Wyse bij de tv niet goed ging, werd de volgende versie."),
]),
]
