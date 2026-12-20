# Wysevision

**Tv kijken op een Dell Wyse 3040, met tvheadend als bron.** Versie 1.5.1.

Zet de Wyse aan en je kijkt meteen tv of luistert radio uit tvheadend. Er
draait geen desktop en geen Kodi. mpv speelt direct af op het scherm (DRM) met
hardwaredecoding (VAAPI), en Wysevision tekent de eigen schermen eroverheen:

- **Infobalk** met zenderlogo, nu/straks, beeld- en geluidsinfo en de bron
  (Ziggo of IPTV)
- **Zenderlijst** met tabbladen: Alle, Favorieten, en elke tag uit tvheadend
- **Tv-gids** met live beeld in een kader, opnemen via tvheadend
- **Radio** als aparte modus: eigen scherm, eigen lijst en eigen radiogids;
  toont ook "nu te horen" als een IPTV-radiostream dat meestuurt
- **Instellingen** op de tv zelf (zie hieronder)
- **USB-afstandsbedieningen** werken direct, inclusief mediatoetsen, en
  elke toets kun je zelf aanleren
- **Pauzeren en terugspoelen** van live tv (tot ca. 1 uur met de schijfbuffer)
- **Opnames terugkijken**, verder kijken waar je was, wissen; plus overzicht
  van geplande opnames, serie-opnames en herinneringen
- **Tips voor vanavond** (`tips.py`), alleen in het startscherm Rijen: programma's uit de gids die
  passen bij wat je kijkt en opneemt. De Wyse houdt per minuut bij wat je kijkt (zender, titel, soort,
  uur; elke dag ×0,97), niets gaat naar internet. Uit te zetten bij Uiterlijk → Tips voor vanavond
- **Opnames ordenen** (`recview.py`): series als map, Verder kijken bovenaan,
  nieuw/half/gezien (gezien ook via `playcount` op de server), sorteren
  (Nieuwste, A–Z, Zender, Langste), soorten uit het genre van de gids, zoeken in
  je opnames en de vrije ruimte van de server (via HTSP) met een schatting in uren
- **Radio** met hoesjes van het nummer dat speelt, een sfeerkleur uit hoes of logo, eerder gedraaide nummers en een zenderstrook
- **Kleur van de zender**: infobalk en zenderlijst kleuren mee met het zenderlogo (uit te zetten bij Weergave)
- **Wifi**: netwerken zoeken en verbinden via Instellingen → Verbinding → Netwerk (kabel heeft voorrang)
- **Internetradio** (Apps): tienduizenden zenders via radio-browser.info, tabbladen Favorieten/Nederland/Populair/Genres/Zoeken, afspelen in het radioscherm met hoesjes en radiotekst (DLS)
- **Spotify Connect**: kies ‘Wysevision’ in de Spotify-app (Premium); tv maakt plaats voor een Spotify-scherm met hoes, OK = pauze, ◀ ▶ = vorige/volgende, Terug = tv
- **Programma-info** (twee keer Info, of Info in gids/minigids): titel, aflevering, genre, leeftijd, beschrijving, afbeelding, herhalingen, knoppen voor kijken/opnemen/serie/herinnering
- **Lang indrukken**: tweede functie onder OK, Terug, Info, Geluid uit, Gids, Rood en 0 (Instellingen → Bediening)
- **Keuzevenster bij zoeken en in de tv-gids**: OK op een programma geeft nu kijken (als het loopt), opnemen, hele serie, herinnering en programma-info. Rood/geel/Info werken ook meteen in het venster
- **Handmatig opnemen**: zelf zender, dag, begin en einde kiezen (tijd intypen kan: 2030 = 20:30), eenmalig of elke dag, werkdagen, weekend of elke week. Via Opnames → Gepland → ＋, het snelmenu (Opnemen → Handmatig…), of Opnemen op een zender zonder gids
- **Opname stoppen** als losse knop: koppel "Opname stoppen" aan een toets (Instellingen → Bediening) of aan lang indrukken. Eerste druk vraagt welke opname, tweede druk stopt hem. Ook via het snelmenu (Opnemen → OK) als de zender opneemt
- **Snelmenu** (Opties-toets of Q): audiotaal, ondertitels, beeld vullen/zoomen/rekken (per zender onthouden), slaaptimer ook ‘na dit programma’, opnemen, favoriet
- **Meldingen** van tvheadend rechtsboven: opname gestart/klaar/mislukt, nieuwe aflevering, schijf bijna vol, server weg (Instellingen → Meldingen)
- **Minigids** in de infobalk: ▲ ▼ bladert door zenders, ◀ ▶ door hun programma's, OK kijkt of zet een herinnering
- **Apps** in het startmenu, met als eerste app **YouTube** (zoeken, kanalen volgen, verder kijken)
- **Teletekst** met subpagina's, gekleurde snelkoppelingen en mix-modus
- **Gids:** zoeken met een schermtoetsenbord, herinneringen, hele series
  opnemen, een dag vooruit of terug, en een tabblad "Recent"
- **Startmenu** met alles onder één knop
- **Opstartscherm** met je eigen logo: geen Linux-tekst te zien
- **Automatisch bijwerken** vanuit git, elke nacht of met één knop
- Zender intikken, volume, slaaptimer, stand-by, herverbinden als
  tvheadend even weg is


**Handboek:** [docs/Wysevision-handleiding.pdf](docs/Wysevision-handleiding.pdf), 127 pagina's in acht delen: aan de slag, tv kijken, opnemen, apps, instellen, beheren, tvheadend zelf opzetten en hulp, met woordenlijst en register. Een drukklare versie (afloop, losse omslag met rug) staat in [docs/druk](docs/druk); zie [docs/handleiding/LEESMIJ.md](docs/handleiding/LEESMIJ.md).

## Installeren met de installatiestick (makkelijkst)

1. Zet `wysevision-1.37.3-amd64.iso` (±1,2 GB) op een USB-stick van minstens 2 GB met
   **balenaEtcher** of **Rufus** (in Rufus: "DD-modus" kiezen als hij erom vraagt).
2. Sluit de Wyse aan op het **netwerk met een kabel**, steek de stick erin en
   zet hem aan. Druk op **F12** voor het opstartmenu en kies de USB-stick.
3. Kies **Wysevision installeren**. Je krijgt één vraag: of de interne schijf
   gewist mag worden. Daarna gaat alles vanzelf (10 à 20 minuten). De pakketten
   staan op de stick; de voortgangsbalk toont elke stap van Wysevision.
4. Bij **Klaar!** kies je Doorgaan en haal je de stick eruit zodra het scherm
   zwart wordt. Het welkomstscherm zoekt je tvheadend-server op het netwerk.

Zelf de ISO bouwen: `./iso/bouw-iso.sh` (zet ook de pakketten klaar met
`iso/bouw-pakketten.sh`; `ZONDER_PAKKETTEN=1` voor een kleine ISO die alles downloadt).

Voor onderhoud via SSH is er de gebruiker **beheer** met wachtwoord
**wysevision**. Bij de eerste keer inloggen moet je dat wachtwoord meteen
veranderen. De computernaam is `wysevision`, dus `ssh beheer@wysevision`.

De stick start nooit vanzelf een installatie: hij wacht altijd op je keuze.

## Installeren op een bestaande Debian

1. Installeer **Debian 13 netinst** op de Wyse, alleen met **SSH-server** en
   **standaard systeemhulpmiddelen**.
2. Kopieer deze map naar de Wyse en draai `sudo ./install.sh`, dan
   `sudo reboot`.

Het adres van tvheadend hoef je niet in te vullen: het welkomstscherm zoekt
hem zelf. Wil je het toch vastzetten, dan kan dat in
`/etc/tvclient/config.toml`. Later wisselen kan via Instellingen →
Tvheadend → Server.

Updaten: kopieer de nieuwe map en draai `sudo ./install.sh` opnieuw, of laat
het automatisch gaan (zie hieronder). Je instellingen en favorieten blijven
bewaard.

## Tvheadend: Ziggo én IPTV

Je hebt in tvheadend twee bronnen: het Ziggo-netwerk (DVB-C) en een
IPTV-netwerk. Er zijn twee manieren om daarmee om te gaan:

- **Eén zender, twee bronnen (aanrader):** koppel in tvheadend de Ziggo- en
  de IPTV-service van dezelfde zender aan **één kanaal**, en geef de service
  met de voorkeur een hogere prioriteit. Tvheadend valt dan zelf terug op de
  andere bron als er een wegvalt. De infobalk toont welke bron er speelt.
- **Aparte lijsten:** geef de kanalen in tvheadend een tag `Ziggo` of
  `IPTV`. Elke tag wordt een tabblad in de zenderlijst. In Instellingen →
  Zenders & gids kun je tabbladen verbergen.

**Radio** wordt ingedeeld zoals tvheadend het zelf doet, via HTSP (poort
9982, hetzelfde protocol als de Kodi-plugin pvr.hts). Daarmee tellen het
DVB-servicetype, een handmatig ingesteld servicetype in tvheadend en
IPTV-streams met alleen geluid allemaal mee. Staat een zender verkeerd, pas
dan in tvheadend het servicetype van die service aan, of geef de zender een
tag met "radio" in de naam. Is HTSP niet bereikbaar, dan valt Wysevision
terug op het DVB-servicetype en de tags. In Instellingen → Verbinding → Tvheadend zie je
welke manier gebruikt wordt.

**Logo's** komen uit tvheadend (Configuratie → Algemeen → Afbeeldingscache aan,
en logo's per kanaal of via een picon-map). Ze worden op de Wyse bewaard.

**Toegang:** maak in tvheadend onder *Configuratie → Gebruikers →
Toegangsrechten* een regel voor het IP-adres van de Wyse, met *Streaming*,
*Video-recorder* en *Webinterface* aan. Dan kun je gebruikersnaam en
wachtwoord in de config leeglaten.

**Streamprofiel:** `pass` stuurt alles ongewijzigd door. Speelt een
IPTV-zender in HEVC 10-bit of 4K? Dat kan de Wyse niet decoderen. Maak dan in
tvheadend een transcodeerprofiel en kies het in Instellingen → Verbinding → Tvheadend.

## Bediening

| Actie | Toetsenbord | Mediaremote |
|---|---|---|
| Startmenu | H | Home / Menu |
| Pauze / verder | spatie | Play/Pause |
| 30 s terug / vooruit | ◀ ▶ | ◀ ▶ |
| 2 min terug / vooruit, in de gids een dag | , . | Rewind / Forward |
| Naar live, opname stoppen | End | Stop |
| Opnames | V | PVR / Video |
| Teletekst (nog eens: mix, nog eens: uit) | X | Text |
| Zoeken | Z | Search, blauw in de gids |
| Herinnering | N | groen in de gids |
| Serie opnemen | E | geel in de gids |
| Zappen | PgUp/PgDn (of ▲ ▼ met ‘Pijltjestoetsen: Zappen’) | Kanaal +/− |
| Minigids: zenders bekijken zonder te zappen | ▲ ▼ | ▲ ▼ |
| Snelmenu | Q | Opties |
| Minigids: later op deze zender | ◀ ▶ (als de infobalk in beeld is) | ◀ ▶ |
| Zenderlijst | Enter | OK |
| Tv-gids / radiogids | G | Gids / EPG |
| Tv ↔ radio | T | TV, Radio, blauw |
| Instellingen | S | Setup |
| Terug | Esc, Backspace | Back / Exit |
| Info | I | Info |
| Opnemen | R | Record, rood |
| Favoriet | F | groen |
| Audiospoor | A | Audio, geel |
| Ondertiteling | O | Subtitle |
| Volume / dempen | + − M | Volume +/−, Mute |
| Stand-by | P | Power, Sleep |
| Zender intikken | 0–9 | 0–9 |
| Wysevision stoppen | Ctrl+Q | |

**Afstandsbediening:** elke USB-afstandsbediening die zich als toetsenbord of
mediaremote aanmeldt werkt meteen, net als IR-ontvangers zoals FLIRC of een
MCE-ontvanger. In Instellingen → Bediening zie je welke apparaten er
zijn en welke toets je het laatst hebt ingedrukt. Je kunt er ook elke actie
aan een andere toets koppelen: kies de actie, druk op OK en dan op de toets.

**Aan/uit:** kort drukken op de aan/uit-knop (van de Wyse of de
afstandsbediening) zet Wysevision in stand-by. **Vasthouden** (ruim een
seconde) opent het aan/uit-menu: stand-by, uitschakelen of opnieuw
opstarten. Dat menu zit ook in het startmenu onder **Aan/uit**. Na
uitschakelen zet je de Wyse weer aan met de knop op het apparaat.

**Gekleurde toetsen** werken zoals op een gewone ontvanger: in de gids
rood = opnemen, groen = herinnering, geel = serie, blauw = zoeken. In
teletekst springen ze naar de pagina's onderaan het scherm. In Opnames wist
rood (twee keer drukken), sorteert groen, toont geel alleen wat je nog niet
zag en kiest blauw een soort.

## Cd-speler

Apps → **Cd-speler** speelt audio-cd's met een USB-cd/dvd-speler (gebruiker in groep `cdrom`).

- Schijf en inhoudsopgave via de cdrom-ioctl's van Linux; disc-ID zoals MusicBrainz die berekent.
- Titels, artiest, jaar en hoes van MusicBrainz en de Cover Art Archive (uit te zetten); anders CD-Text
  (`cd-info`, pakket `libcdio-utils`); anders "Nummer 1, 2, …".
- Afspelen met mpv (`cdda://`, hele schijf, dus zonder stilte tussen nummers); volgende/vorige, cijfers,
  willekeurig, herhalen (cd of nummer), uitwerpen. Een melding met "OK om af te spelen" als je een cd plaatst.

## Jellyfin

Apps → **Jellyfin** speelt films en series van je eigen Jellyfin-server (10.9 of nieuwer).

- **Inloggen:** de Wyse zoekt servers op het netwerk (UDP 7359) of je typt het adres; daarna Quick Connect
  (code op de tv, goedkeuren in Jellyfin) of naam en wachtwoord. Het wachtwoord wordt niet bewaard; de
  Wyse krijgt een eigen sleutel (Authorization-kop `MediaBrowser`).
- **Bladeren:** verder kijken, volgende afleveringen, bibliotheken (sorteren op naam, nieuw of jaar),
  series met seizoenen, zoeken (ook met de telefoon), gezien/niet gezien.
- **Afspelen** via mpv met hervatten; de voortgang gaat elke 10 s naar de server.
- **Wat de Wyse zelf kan:** H.264 en HEVC 8-bit tot 1080p rechtstreeks. 4K, HEVC 10-bit, AV1 en VP9 zet
  de server om naar H.264 (HLS).
- Instellingen → **Jellyfin**: server kiezen, uitloggen. Een back-up neemt het serveradres mee, niet de sleutel.

## Meldingen van ntfy

Wysevision kan berichten van [ntfy](https://ntfy.sh) in beeld zetten: de deurbel, de wasmachine, je
server. Instellingen → **ntfy**: server (ntfy.sh of je eigen), een of meer topics, eventueel een
toegangstoken. Standaard staat het uit.

| Prioriteit | In beeld |
|---|---|
| 1–2 | klein rechtsboven, 4 seconden |
| 3 | gewone melding, 8 seconden |
| 4 | groot bovenin, blijft tot OK of Terug |
| 5 | als 4, in het rood, en het beeld pauzeert (uit te zetten) |

Een plaatje als bijlage komt in de melding; een link (`Click` of een `view`-knop) opent met OK als het een
videostream is (rtsp, m3u8, mjpeg). Instelbaar: welke meldingen tijdens het kijken mogen komen en stille
uren (dan alleen prioriteit 5). Grote meldingen komen één voor één; andere toetsen werken gewoon door.

```sh
curl -H "Title: Deurbel" -H "Priority: 5" -H "Click: rtsp://deurbel.local/stream1" \
     -H "Attach: http://deurbel.local/snapshot.jpg" -d "Er staat iemand voor de deur" ntfy.sh/deurbel-k7q2
```

Op ntfy.sh is de topicnaam het enige slot: kies een naam die niemand raadt, of gebruik een eigen server met
een token. Alles wat binnenkomt staat zichtbaar op de tv.

## Plaatjes van TMDB

Heeft de gids bij een programma geen plaatje, dan kan Wysevision er een opzoeken bij
[The Movie Database](https://www.themoviedb.org) (TMDB). Standaard staat dit uit.

1. Vraag gratis een API-sleutel aan op themoviedb.org (Instellingen → API, versie 3, 32 tekens).
2. Instellingen → **Programma-info** → **TMDB-sleutel**: intypen met de afstandsbediening, een
   toetsenbord of je telefoon. **Sleutel testen** controleert hem.
3. Zet **Plaatjes van TMDB** aan.

Een plaatje komt er alleen bij een zekere match op titel en jaartal: bij twijfel blijft het weg. Bij
nieuws, sport en talkshows (vaak algemene titels zoals *Journaal*) telt alleen een Nederlands of
Vlaams programma als match. Het plaatje van de gids gaat altijd voor.
Als de gids geen beschrijving heeft, komt die ook van TMDB (in het Nederlands). Staan seizoen en
aflevering in de gids (los, of als `S17E04`, `17x04`, "seizoen 17, aflevering 4"), dan komen beeld, naam
en beschrijving van die aflevering; zonder beeld van de aflevering het beeld van de serie. Ook `s03.e07`
en `S03 - E07` worden herkend; een eigen notatie stel je in met `{S}` en `{E}` (Instellingen →
Programma-info → Notatie seizoen en aflevering), met een voorbeeld uit je eigen gids erbij.

Alles wordt bewaard in `~/.local/state/tvclient/tmdb` en ruimt zichzelf op: na 14 dagen zonder
uitzending of gebruik gaat een programma eruit, behalve als er een opname van is, en de map wordt nooit
groter dan 50 MB. **Opgeslagen plaatjes wissen** haalt alles in één keer weg.

Let op: met deze functie aan stuurt de Wyse de titels van programma's naar TMDB.
Dit product gebruikt de TMDB API maar is niet goedgekeurd of gecertificeerd door TMDB.

## Back-up naar USB-stick

Instellingen → Systeem → **Back-up naar USB-stick** zet één bestand in de map `Wysevision-backup`
op de stick (FAT32, exFAT, NTFS of ext4): instellingen, server, toetsen, favorieten, herinneringen,
eigen lettertypes, Twitch-sleutel en vertalingen. Niet mee: kamernaam, Tailscale, Spotify-inlog,
telefoon-koppelcode. **Terugzetten van USB-stick** kiest een back-up en start Wysevision opnieuw.
Zit er bij de eerste start een stick met een back-up in, dan biedt het welkomstscherm die direct na
de taal aan. Koppelen gaat via `/usr/local/sbin/wysevision-usb` (sudo, alleen USB, noexec).
Let op: het wachtwoord voor tvheadend staat in de back-up.

## Leeftijdslabel

Stuurt de zender een leeftijd mee in de gids, dan staat die als label (12+, 16+) in de infobalk.

## Pauzeren en terugspoelen

Live tv wordt gebufferd terwijl je kijkt. Kies in Instellingen → Tv kijken
hoeveel: in het geheugen (ca. 5 minuten) of op de eMMC (2 of 4 GB, ca. 30
minuten of een uur). Bij zappen begint de buffer opnieuw. Kijk je
uitgesteld, dan staat linksboven hoeveel je achterloopt.

## Reclame overslaan in opnames

Laat tvheadend na elke opname Comskip draaien (Post-processor command,
bijvoorbeeld `/usr/bin/comskip --ini=/config/comskip/comskip.ini "%f"` in het
linuxserver.io-image). Wysevision haalt de gemarkeerde blokken via HTSP op,
toont ze oranje op de voortgangsbalk en springt er vanzelf overheen. Met ◀
ga je terug als hij te veel oversloeg. Instellingen → Tv kijken → Reclame in
opnames: Automatisch overslaan, Vragen (OK slaat over) of Uit.

## Apps en YouTube

In het startmenu staat de tegel **Apps** (teletekst blijft gewoon onder de
Text-toets, of X op een toetsenbord). Daarin zit nu YouTube; er is ruimte voor
meer apps.

- **Zoeken**: met het schermtoetsenbord (QWERTY, of ABC via Instellingen → Uiterlijk → Schermtoetsenbord), of typ op een USB-toetsenbord.
- **Kanalen volgen**: groene toets op een video. Zo'n kanaal komt in
  *Gevolgd* (nieuwste video's) en *Kanalen*. Rode toets in *Kanalen* = niet meer volgen.
- **Verder kijken**: wat je bekeek, met een balkje tot waar je was. Rode toets haalt
  een video uit de lijst.
- Afspelen werkt als bij opnames: pauze, ◀ ▶ 30 s, ▲ ▼ 10 min, Terug = stoppen.

Er is geen Google-account nodig: gevolgde kanalen en de kijkgeschiedenis staan
alleen op de Wyse. Video's komen in H.264 tot 1080p, zodat de Wyse ze in
hardware decodeert.

Onder de motorkap: `yt-dlp` (van PyPI, in `/opt/wysevision-ytdlp`) met Deno als
JavaScript-runtime (QuickJS als reserve), die YouTube sinds eind 2025 nodig heeft.
yt-dlp blijft warm draaien (`tools/ytresolver.py`) en zoekt de video waar je op staat
alvast op, zodat OK meteen afspeelt. Instellingen → Apps → YouTube: 720p of 1080p. yt-dlp wordt elke
nacht bijgewerkt, want YouTube verandert vaak. Werkt een video niet, kies dan
Instellingen → Systeem → Updates → Nu zoeken; dat werkt ook yt-dlp bij.

## Afstandsbediening

Instellingen → Bediening:

- **Afstandsbediening instellen**: wizard die 14 belangrijke knoppen één voor één aanleert
  (met plaatje; 10 s niets = overslaan). Drie onbekende knoppen kort na elkaar = wizard
  wordt vanzelf aangeboden.
- **Wat doet deze knop?**: druk een knop en zie wat hij doet; houd OK vast om te wijzigen,
  Terug vasthouden om te stoppen.
- Koppel je een knop die al iets doet, dan vraagt Wysevision eerst of je wilt vervangen
  (en waarschuwt als bv. Terug daarna geen knop meer heeft).
- **Soort afstandsbediening**: FLIRC (Kodi-indeling), MCE-ontvangers en air-mice (G20 e.d.)
  worden herkend aan hun apparaatnaam.
- **Bediening → Eenvoudig**: alleen zappen, volume, OK, Terug, Info, gids en cijfers.
  Terug 5 s vasthouden opent Instellingen.
- **Telefoon als afstandsbediening** (standaard uit): webserver op poort 8080, QR-code met
  koppelcode; knoppen, zenderlijst en typen in zoekschermen. Andere Wyses kunnen via deze
  server (UDP 8339) de toetsindeling overnemen: **Toetsen ophalen van andere Wyse**.
- **Tv-afstandsbediening (HDMI-CEC)**: met een USB-CEC-adapter (bv. Pulse-Eight) en
  `cec-utils`; Mee uit met de tv zet Wysevision in stand-by als de tv uitgaat.

## Meerdere Wyses in huis

Elke Wyse krijgt een eigen netwerknaam: Instellingen → Systeem → Naam van dit apparaat
(kamer kiezen of zelf typen). De Wyse heet dan bijvoorbeeld `wysevision-woonkamer`:
inloggen en WinSCP via `wysevision-woonkamer` of `wysevision-woonkamer.local` (avahi), en in
Spotify heet hij "Wysevision Woonkamer". Een nieuwe Wyse vraagt de kamer bij de eerste installatie.

**Samen met andere Wyses** (Instellingen → Systeem, standaard aan): onderaan het startmenu staat
*In huis* met wat er in de andere kamers speelt; OK neemt het over (zender, of opname op dezelfde plek).
Stop je een opname, dan horen de andere Wyses waar je was, zodat je in een andere kamer verder kijkt.
Alleen in het eigen netwerk, UDP-poort 8340, alleen lezen.

## Lettertype

Instellingen → Uiterlijk → Lettertype: Inter (standaard), Open Sans, IBM Plex Sans,
Atkinson Hyperlegible (extra leesbaar van afstand), Montserrat of Roboto. Alleen
lettertypes die op de Wyse geïnstalleerd zijn verschijnen in de lijst.

**Eigen lettertype**: zet de .ttf- of .otf-bestanden in `/var/lib/tvclient/fonts`, bijvoorbeeld
met WinSCP (SFTP, gebruiker beheer, host wysevision) of `scp MijnFont-*.otf beheer@wysevision:/var/lib/tvclient/fonts/`.
Binnen een halve minuut staat de familie in de lijst. Heeft het lettertype alleen
Regular, dan worden vette teksten iets aangedikt; tekens die het mist (▲ ▼ ◀ ▶ ✓)
komen uit Inter. Let op: Wysevision levert geen lettertypes mee waarvan de licentie
dat niet toestaat; zorg zelf dat je het lettertype mag gebruiken.

## Animaties

Instellingen → Uiterlijk → Animaties:

- **Subtiel**: panelen schuiven in en uit beeld: de infobalk van onderen, de zenderlijst
  van links, het snelmenu, meldingen en het volume van rechts. Schermvullende menu's
  komen met een klein beetje beweging op.
- **Vol** (standaard): daarnaast vervagen schermvullende menu's in en uit, valt
  stand-by langzaam in het zwart en komt het beeld daarna rustig terug.
- **Uit**: alles staat er meteen.

De snelheid (Rustig, Normaal, Vlot) staat eronder. Een animatie houdt nooit iets op: een
toets breekt hem af, en haalt de Wyse een stapje niet, dan springt hij naar het eindbeeld.
Schuiven kost bijna niets: het paneel wordt één keer getekend en mpv krijgt daarna
alleen een nieuwe positie.

## Talen

Nederlands, English, Frysk en Deutsch: Instellingen → Uiterlijk → Taal (en de eerste stap van het welkomstscherm).
Wysevision vertaalt bij het tekenen; de teksten staan in `tvclient/talen/teksten.txt` (per tekst een blok
`nl:` / `en:` / `fy:` / `de:`, met `{a}`-plaatshouders voor wat wisselt). Eigen verbeteringen in
`/var/lib/tvclient/talen/teksten.txt` op de Wyse gaan voor en blijven bij updates staan.
Bij Deutsch hoort het schermtoetsenbord QWERTZ (Ö Ä Ü ß op de lettertoetsen); het welkomstscherm zet dat
meteen goed, en Instellingen ook (bij een andere taal weer QWERTY; een eigen keuze voor ABC blijft).
In Instellingen opent OK op **Taal** een venstertje met alle talen.

## Instellingen in tabbladen

`settingsview.py` legt over `build_menu` (de onderdelen en hun regels) een indeling van negen tabbladen
(`TABS`): Uiterlijk, Beeld, Geluid, Tv kijken, Bediening, Apps, Meldingen, Verbinding en Systeem. De
onderdelen zijn kopjes binnen hun tabblad; Signaal verhuist naar Tv kijken (`MOVES`). Lange groepen
hebben een eigen scherm (`SUBPAGES`): Toetsen aanpassen, Lang op … en Over deze Wyse. Een onderdeel dat
niet in `TABS` staat, komt onderaan Systeem: er kan niets verdwijnen (`tests/test_tabbladen.py` controleert
elke regel). Aan/uit-keuzes zijn schakelaars; rechts staat de uitleg van de gekozen regel.
`settings_goto(onderdeel, id)` springt naar een regel, ook in een eigen scherm; `open_settings_at`,
`set_sec` en `set_item` blijven werken.

## Paaseitjes

Alles staat standaard uit. In Instellingen → Systeem → **Paaseitjes** zet je elk paaseitje los aan of uit
(`eggs.py`). Zeven keer OK, of OK drie seconden vasthouden, op een regel **Versie** brengt je er ook.

- **Zapruis**: bij het zappen sneeuwt het tot het beeld er is (minstens 0,8 en hooguit 3 seconden), met de
  infobalk erboven. Zes sneeuwbeelden worden één keer gemaakt en daarna alleen over het beeld gelegd (`zapruis.py`).
- **Kanaal 999**: tik 9 9 9. Een zwart scherm met een stuiterend Wysevision-logo dat bij elke botsing van kleur
  wisselt; raakt het precies een hoek, dan feest. Het geluid gaat zolang uit.
- **Aftiteling**: houd 0 vijf seconden vast. Alle versies uit `wijzigingen.txt` rollen als aftiteling voorbij.
  Korter lang drukken op 0 doet gewoon de lange functie (vorige zender).
- **Testbeeld**: tik 0 0 0 0. Een testbeeld met kleurbalken, grijstrap, cirkel en hoekmarkeringen en een lopende
  klok; ook handig om overscan af te stellen.
- **Pixelmodus**: ▲ ▲ ▼ ▼ ◀ ▶ ◀ ▶ OK. Het hele scherm wordt blokkerig; nog eens de code zet het terug.
- **Seizoensgrapjes**: pepernoten op het startscherm op 5 december, een oranje accentkleur op 27 april, op
  31 december om 23:59 een aftelklok en de eerste minuten van het nieuwe jaar vuurwerk.

## Stijlen van het startscherm

Instellingen → Uiterlijk → Startscherm (`home_style`): Klassiek (standaard, `extras.draw/key_home`), Live en
Rijen (`homestyles.py`, tekenen in `homestyles_ui.py`). Live zet het tv-beeld met `video_box` in het kader van
*Nu op tv*; Rijen toont favorieten, opnames (verder kijken uit `resume`, anders de nieuwste) en apps. Beide
houden de weerwaarschuwing en *In huis* als eigen rij. `tests/test_startscherm.py`.

## Stijlen van de infobalk

Instellingen → Uiterlijk → Stijl infobalk (`infobar_style`): Klassiek (standaard, `ui.draw_infobar`),
Op het beeld, Twee lagen, Tijdlijn, Compact, Zijbalk, Smalle rand, Kaarten, Teletekst, Rond en Gidsstrook (`infobar_ui.py`; Gidsstrook krijgt `strip` met de
zender ervoor en erna,
Zijbalk en Kaarten gebruiken ook `after`, het programma ná straks). Het venster toont eronder de infobalk van de
huidige zender in de stijl waar je op staat. Elke stijl tekent dezelfde gegevens; `tests/test_infobalk.py`
tekent elke stijl in zeven situaties, vier talen en een licht en donker thema.

## Wat is er nieuw

`tvclient/wijzigingen.txt` (nieuwste bovenaan) met per versie `## versie · datum`, grote veranderingen
(`+ titel | onderdeel/regel` plus uitleg) en kleine (`- tekst`). Na een update geeft `announce_update` een
melding; OK binnen 25 seconden opent het overzicht sinds de vorige versie. OK op een regel springt naar
de instelling. Altijd te vinden in Instellingen → Systeem → Wat is er nieuw. Bij elke versie bijwerken,
met vertalingen in `teksten.txt`.

## Keuzevensters

Instellingen met een lijst namen openen met OK een venstertje (`open_picker`): Taal, Lettertype (elke naam in
zijn eigen letter), Weerwaarschuwingen, Soort afstandsbediening, Lang op … en Naam van dit apparaat
(`LIST_CHOICES` in `app.py`). Pas OK in het venster verandert iets; Terug laat alles staan. Getallen zoals
Audiovertraging houden ◀ ▶ en OK als stap, zodat je het effect meteen hoort. ◀ ▶ werkt overal.

## Onderweg kijken (Tailscale)

Instellingen → Verbinding → Onderweg → Koppelen toont een QR-code; inloggen met je telefoon koppelt de Wyse aan
je (gratis) Tailscale-netwerk. Wysevision zoekt daarna zelf de tvheadend-server tussen je
Tailscale-apparaten (zelfde poort als thuis). Het thuisadres gaat altijd voor; alleen als dat niet
bereikbaar is, neemt Wysevision het Tailscale-adres ("ONDERWEG" in de infobalk) en na een paar minuten
thuis weer het gewone adres. De stream zelf verandert niet. Hotel-wifi met een inlogpagina wordt
herkend en gemeld. install.sh zet tailscaled er standaard op (gebruiker tv is operator); zonder
koppeling doet het niets. Op de server zelf: `curl -fsSL https://tailscale.com/install.sh | sh` en
`sudo tailscale up`, met hetzelfde account.

## Twitch

Startmenu → Apps → Twitch: gevolgde kanalen (live bovenaan, met voorbeeldbeeld), kijken met de
chat ernaast (anoniem meelezen; ◀ ▶ zet de chat aan/uit, ▲ ▼ naar het volgende live kanaal) en een
melding als een gevolgd kanaal live gaat. Werkt zonder account via yt-dlp (tools/twitchtool.py).
Voor Populair, Categorieën en zoeken in heel Twitch: een gratis sleutel van dev.twitch.tv in
`/var/lib/tvclient/twitch/sleutel.json` (`{"client_id": "…", "client_secret": "…"}`).

## Spotify Connect

De Wyse verschijnt als speaker in de Spotify-app (Spotify Premium nodig). Let op: bij
sommige accounts weigert Spotify zelf de afspeelsleutel voor librespot ("refused the
audio key (code 1)"); dan slaat hij elk nummer over en is er geen omweg. Kies hem
en de tv maakt plaats voor een Spotify-scherm: hoes, titel, artiest, tijdbalk en het
volgende nummer. OK = pauze, ◀ ▶ = vorige/volgende, volume werkt gewoon, Terug of
een zendertoets = terug naar tv.

Onder de motorkap: [go-librespot](https://github.com/devgianlu/go-librespot) als
dienst `wysevision-spotify`. Het geluid gaat als ruwe PCM via een FIFO naar de mpv van
Wysevision (geen gevecht om de HDMI-uitgang), de status komt van de lokale API op
poort 3678. go-librespot wordt elke nacht bijgewerkt.

Instellingen → Apps → Spotify: aan/uit, naam in de Spotify-app, en of hij meteen
overschakelt of eerst vraagt.

## Weerwaarschuwingen

Instellingen → Apps → Weer → kies je provincie (standaard uit). Wysevision leest elke 10 minuten de
MeteoAlarm-feed voor Nederland (KNMI, geen account of sleutel nodig) en laat code geel, oranje of
rood voor die provincie zien als strook onder de tegels in het startmenu, niet op het tv-beeld.
OK op de strook opent het overzicht met de uitleg van het KNMI (uit het CAP-bericht). **Tonen vanaf**
kiest de laagste code; **Proefwaarschuwing tonen** laat twee minuten een verzonnen waarschuwing zien.

## USB-geluidskaart

Steek een USB-geluidskaart of USB-koptelefoon in, ook terwijl de Wyse aan staat: Wysevision kijkt
elke 3 seconden in `/proc/asound`. Instellingen → Geluid → Audio-uitgang: **Automatisch (de tv)**,
**USB als die er is, anders de tv**, of een vaste uitgang met een duidelijke naam (Scherm: SAMSUNG,
USB: …, Koptelefoon). De drie "HDMI"-pijpen van de geluidschip (de Wyse heeft twee DisplayPorts)
krijgen de naam van het aangesloten scherm uit de ELD, of "(geen scherm)". Is een vaste uitgang weg,
dan valt het geluid terug op de tv in plaats van stil te vallen. Elke wissel geeft een melding. Met een USB-kaart aangesloten staat in het
snelmenu **Geluid via: TV / USB**.

## Signaalsterkte

Kijk je via een tuner (kabel, antenne, satelliet), dan staan er in het bronlabel van de
infobalk streepjes met een percentage, uit `/api/status/inputs` van tvheadend. Groen is
goed, geel matig, rood zwak. Blijft het signaal zwak, dan komt er een melding. In het
snelmenu staat de regel **Signaal**: OK opent een paneel met sterkte, kwaliteit (SNR),
bitrate, fouten in de laatste minuut en een lijntje van twee minuten. Met ▲ ▼ zap je
terwijl het paneel openblijft. Instellingen → Uiterlijk: Signaal meten (alles aan/uit, bijvoorbeeld
bij alleen IPTV), Percentage in de infobalk (standaard uit) en Waarschuwen bij zwak signaal.

## Schermbeveiliging

Speelt er alleen geluid (radio, internetradio, Spotify, AirPlay of een cd) en druk je
een paar minuten niets in, dan komt er een rustig scherm: een **zwevende hoes**, een
**grote klok** of **bijna zwart**. Alles verschuift langzaam, dus niets brandt in. Een
nieuw nummer verschijnt een paar seconden als kaartje. De eerste toets maakt alleen
wakker; volume werkt gewoon. 's Avonds kan hij vanzelf naar een donkerdere stijl.
Staat standaard uit: zet hem aan in Instellingen → Uiterlijk → Schermbeveiliging, met **Nu bekijken**
om het meteen te zien.

## AirPlay

Kies op je iPhone, iPad of Mac in het AirPlay-menu **Wysevision** (of de kamernaam) en
de tv maakt plaats voor een AirPlay-scherm: hoes, titel, artiest, van welk apparaat het
komt en de voortgang. OK = pauze, ◀ ▶ = vorige/volgende (als de app dat toestaat),
Terug of een zender = terug naar tv. Stopt de iPhone, dan gaat de Wyse vanzelf terug.

Onder de motorkap: [Shairport Sync](https://github.com/mikebrady/shairport-sync) als
dienst `wysevision-airplay`, met nqptp voor AirPlay 2 als Debian dat pakket heeft (anders
klassieke AirPlay, met zo'n twee seconden vertraging). Het geluid gaat net als bij
Spotify als ruwe PCM via een FIFO naar mpv; titels en hoes komen via de metadata-pipe,
pauze en volgende gaan via D-Bus terug naar de iPhone.

Instellingen → Apps → AirPlay: aan/uit, naam, meteen overschakelen of eerst vragen, het volume van
de iPhone volgen of negeren (dan altijd vol en regel je het met de afstandsbediening), en of
het AirPlay 2 is.

## Wifi

Instellingen → **Netwerk** → **Wifi**: kies een netwerk, typ het wachtwoord
(het toetsenbord heeft ook een pagina met tekens: `#+=`) en Wysevision verbindt.
Het netwerk wordt onthouden. Rode toets op een opgeslagen netwerk = vergeten.
Vindt het welkomstscherm geen netwerk, dan staat daar ook **Wifi instellen**.

- Werkt met de ingebouwde wifikaart van de 3040 (Marvell, als die in de fabriek is
  ingebouwd) en met gangbare USB-wifisticks (MediaTek, Realtek, Atheros).
- Zit er ook een kabel in, dan gaat het verkeer via de kabel.
- Installeren met de installatiestick gaat nog via de kabel; daarna kan hij eruit.
- Kies bij voorkeur 5 GHz: een HD-zender is 8–15 Mbit/s.

## Opstartscherm

Na het aanzetten zie je alleen het Dell-logo van de Wyse zelf (dat zit in
de BIOS en kan niet weg), daarna je eigen logo met drie rustige puntjes, en
dan direct tv. Geen GRUB-menu, geen kernelregels, geen inlogprompt.

- Standaard staat er het Wysevision-logo. Een andere naam onder het
  beeldmerk stel je in met `boot_name` in de config.
- Eigen logo: zet een PNG met doorzichtige achtergrond (ca. 1200 × 500) als
  `/etc/tvclient/bootlogo.png` en draai `sudo ./install.sh` opnieuw.
- Tip: zet in de BIOS van de Wyse (F2) *Fastboot* op *Minimal*; dan staat
  het Dell-logo korter in beeld.

## Automatisch bijwerken

Wysevision haalt nieuwe versies uit
[github.com/XanceitSoftware/WyseVision](https://github.com/XanceitSoftware/WyseVision).
Dat adres zit ingebouwd; een andere bron kun je instellen onder `[update]` in
`/etc/tvclient/config.toml`. Elke nacht rond 04:30
kijkt de Wyse of er een nieuwe versie is, installeert die en start de
Wysevision opnieuw. Via Instellingen → Systeem → Updates kun je ook meteen zoeken, of
het automatisch bijwerken uitzetten. Lukt een update niet, dan blijft de
oude versie draaien; details staan in `/var/lib/tvclient/update.log`.

## Thema's

Kies in Instellingen → Uiterlijk → Thema uit Nacht, Grafiet, Oceaan, Wadden,
Retro, Bos, Aubergine, Koffie, Fryslân, Licht, Zand, Mint, Roze en Hoog contrast. Dat opent een eigen
scherm: rechts zie je een voorbeeld van gids en infobalk in het thema waar je op staat, met ◀ ▶ kies je de
accentkleur, OK gebruikt het en Terug laat alles zoals het was.

Onderaan de lijst maak je een **eigen thema**: kies een naam, een kleur (grijs, blauw, petrol, groen,
wijnrood ...), de helderheid (bijna zwart tot licht), de accentkleur, hoe doorzichtig de panelen zijn en hoe
fel de tekst is. De overige kleuren rekent Wysevision zelf uit, zodat het leesbaar blijft. Groen bewerkt,
geel maakt een kopie, twee keer rood verwijdert. Je kunt er zes hebben. Het menu, de gids en alle andere
schermen veranderen meteen mee. Het opstartscherm volgt zodra je de instellingen
sluit (dat duurt op de achtergrond even).

## Instellingen (toets S, of via het startmenu)

- **Weergave:** thema en accentkleur (met voorbeeld, ook eigen thema's), menu's snel of scherp tekenen, hoe lang de infobalk blijft staan, klok altijd
  in beeld, logo's en zendernummers aan of uit
- **Beeld:** hardwaredecoding, deinterlacing, beeldverhouding, inzoomen,
  plus wat de decoder nu doet
- **Geluid:** audiospoor, ondertiteling, audio-uitgang (HDMI/DP),
  startvolume, audiovertraging, nachtmodus
- **Kijken:** grootte van de pauzebuffer, hoe vroeg een herinnering komt,
  tekenset van teletekst
- **Zenders & gids:** startzender, zappen door alle zenders of alleen je
  favorieten (tv en radio apart), hoe ver vooruit de gids gaat, welke tags
  tabbladen zijn, verversen, favorieten wissen
- **Tvheadend:** server, verbinding, aantallen, bronnen, streamprofiel,
  gidsstatus
- **Afstandsbediening:** apparaten, laatste toets, toetsen leren of
  terugzetten
- **Updates:** versie, bron, status, automatisch aan/uit, nu zoeken
- **Systeem:** slaaptimer, stand-by, IP-adres, temperatuur, geheugen,
  Wysevision of de Wyse herstarten, uitschakelen

Instellingen worden bewaard in `~tv/.local/state/tvclient/settings.json`.

## Snelheid en haperende zenders

- Menu's worden op 720p getekend en door de grafische chip naar het scherm
  vergroot. Dat is veel sneller op de Atom. Liever extra scherp? Kies in
  Instellingen → Uiterlijk → Menu's tekenen → Scherp.
- Bij het zappen bouwt mpv eerst 1,5 seconde buffer op. Zonder die buffer
  bevriest het beeld vaak een paar seconden na het starten even. Instelbaar
  onder Instellingen → Tv kijken → Startbuffer bij zappen.
- Bevriest het beeld of valt het geluid weg zonder foutmelding, dan merkt
  Wysevision dat binnen ongeveer 10 seconden en verbindt hij zelf opnieuw.

## Controleren en problemen oplossen

- **Herstarten blijft op zwart hangen**: bekend probleem van de Wyse 3040 (DMA-driver van de
  HS-UART). install.sh zet daarom `dw_dmac`/`dw_dmac_core` uit in
  `/etc/modprobe.d/wysevision-wyse3040.conf`. Na het plaatsen nog één keer de stekker eruit;
  daarna werken herstarten en uitzetten gewoon.

- Hardwaredecoder: `LIBVA_DRIVER_NAME=i965 vainfo` moet H264 en MPEG2 tonen.
- Handmatig starten via SSH: `sudo systemctl stop getty@tty1`, dan
  `sudo -u tv /opt/tvclient/run.sh`.
- Schermen bekijken zonder tv: `python3 demo.py uitvoer` maakt PNG's van
  alle schermen met nepgegevens.
- Logboek van Wysevision: `~tv/.local/state/tvclient/tvclient.log`.

## Installatie-ISO bouwen

`./iso/bouw-iso.sh` (Linux of WSL) maakt `iso/wysevision-<versie>-amd64.iso`
uit de officiële Debian-netinst-ISO, met de versie van Wysevision uit deze
repository erin. In `iso/` staan ook de antwoorden voor het
installatieprogramma (`overlay/preseed.cfg`) en het opstartmenu van de stick.

## Bestanden

- `tvclient/tvh.py`: API van tvheadend (zenders, tags, bronnen, EPG, opnames, logo's)
- `tvclient/player.py`: start en bestuurt mpv via de IPC-socket
- `tvclient/keys.py`: toetsenborden en afstandsbedieningen via evdev
- `tvclient/icons.py`: logo's ophalen en bewaren
- `tvclient/settings.py`: instellingen en het instellingenmenu
- `tvclient/ui.py`: tekent de schermen
- `tvclient/extras.py`: pauzeren, opnames, teletekst, zoeken, herinneringen, startmenu
- `tvclient/radio.py`: hoesjes (iTunes-zoekdienst), sfeerkleur en nummerherkenning voor radio
- `tvclient/wifi.py`, `tvclient/wifiscreen.py`: wifi via NetworkManager en het wifi-scherm
- `tvclient/spotify.py`: Spotify Connect (go-librespot) en het Spotify-scherm
- `tvclient/apps.py`: het Apps-scherm en de YouTube-app
- `tvclient/teletext.py`: eigen teletekstdecoder (MPEG-TS → pagina's)
- `tvclient/setup.py`: welkomstscherm, tvheadend zoeken en koppelen
- `tvclient/app.py`: de logica
- `update.sh`, `system/`: automatisch bijwerken
- `tvclient/brand.py`: het Wysevision-logo, getekend in de themakleuren
- `tvclient/themes.py`: de thema's
- `boot/`, `tools/`: het opstartscherm
- `iso/`: de installatie-ISO bouwen
- `input.conf`: toetsen voor de terugval zonder evdev
- `config.example.toml`: voorbeeld-instellingen

## Over de naam

Wysevision: de software draait op een Dell Wyse en maakt er een
tv-ontvanger van. Intern heten de mappen nog `tvclient` (`/opt/tvclient`,
`/etc/tvclient`), zodat updates en bestaande installaties gewoon blijven
werken.
