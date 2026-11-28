# Pacchetti stagione

Un **pacchetto stagione** (season pack) è una cartella di soli dati, senza codice, che descrive una stagione storica:
club, rose, campionato e coppe. `tools/mkseason.py` li compila dentro la mod (file squadre + tabelle dell'exe). Il
compilatore è **deterministico**: lo stesso pacchetto dà sempre gli stessi byte. Il primo pacchetto è `ddr-1988-89`
(la DDR 1988-89 della 2.6, menu STAG. STORICHE).

Controllare un pacchetto (verifica e riepilogo, non scrive nulla):

```bash
python3 tools/mkseason.py check packs/ddr-1988-89
```

I pacchetti che entrano nella build sono elencati in `mkseason.ENABLED`.

*English: [README.md](README.md).*

**Un intero mondo storico da giocare in carriera** (più nazioni, divisioni, coppe europee, tante stagioni)?
Vedi [CAREERS.it.md](CAREERS.it.md).

**Un torneo storico** (un Mondiale, un Europeo, una vecchia coppa con gironi, eliminazione diretta, ripetizioni) in
COMP. PREDEFINITA > TORNEI STORICI? Vedi [TOURNEYS.it.md](TOURNEYS.it.md).

## Costruisci la tua stagione

Chiunque può preparare una stagione e mandarcela: noi la controlliamo, completiamo la parte tecnica e la inseriamo in
una release.

1. Copia la cartella [`_template`](_template) e rinominala (per esempio `italia-1984-85`). È un piccolo esempio
   valido (campionato a 4 squadre, coppa a 8): sostituisci le sue righe con i tuoi dati.
2. Compila `clubs.csv`, `players.csv` e `ties.csv` (con Excel o un altro foglio di calcolo: salva come "CSV UTF-8"),
   poi in `pack.json` il testo del pulsante, le competizioni (nomi, regole, turni) e le fonti.
3. Facoltativo, se hai Python 3: `python3 tools/mkseason.py check packs/<tua cartella>` ti dice cosa non va.
4. Mandacela: apri una issue su questo repository con la cartella compressa (oppure pubblicala nei gruppi SWOS dove
   ci trovi).

Non devi preoccuparti di `files` (numeri dei file e numeri globali), degli `id` delle competizioni, di `squads` e di
`dates_from`: li assegniamo noi quando il pacchetto entra nella build. Va bene anche un foglio di calcolo con le
stesse colonne, o l'esportazione di un database (per esempio di Championship Manager): dicci da dove viene.

## I file

| File | Contenuto |
|---|---|
| `pack.json` | testo del pulsante, file squadre, costruzione delle rose, competizioni e regole, chi gioca quale coppa europea |
| `clubs.csv` | una riga per club |
| `players.csv` | una riga per giocatore, in ordine di rosa |
| `ties.csv` | una riga per ogni accoppiamento di ogni coppa (il tabellone) |
| `raw/` | facoltativa: i dati delle fonti così come scaricati (solo documentazione, il compilatore non li legge) |

I CSV sono in UTF-8, separati da virgole, con una riga di intestazione (in Excel: "CSV UTF-8").

### clubs.csv

| Colonna | Significato |
|---|---|
| `key` | identificativo breve e unico usato dagli altri file (per esempio `dresden`) |
| `name` | nome del club come appare nel gioco: maiuscolo, al massimo 16 caratteri |
| `coach` | nome dell'allenatore (vuoto = nessuno) |
| `country` | codice della nazione (`GDR`, `FRG`, `ITA`, `ESP`…: vedi `mkseason.COUNTRY`) |
| `file` | il file squadre in cui va il club: una chiave di `files` in `pack.json` |
| `template`, `target`, `kit` | costruzione della rosa, vedi sotto |
| `source` | il nome del club nella fonte (documentazione) |

L'ordine dei club in ogni file conta: per il file del campionato è l'ordine mostrato nel gioco (per esempio la
classifica finale della stagione).

### players.csv

`club` (una chiave di club), `name`, `role` (`G` portiere, `D` difensore, `M` centrocampista, `A` attaccante). Elenca
i giocatori in ordine di importanza (per esempio minuti giocati), con 2 portieri. Ogni club ha 16 giocatori: il
compilatore riempie ciascuno dei 16 posti della rosa con il prossimo giocatore del ruolo di quel posto (o di un ruolo
vicino quando quello è finito). `?` come nome = giocatore sconosciuto: ne viene inventato uno. Colonna facoltativa
`nat`: la nazionalità del giocatore (il numero del gioco, per esempio 18 Italia, 15 Ungheria, 68 Argentina,
76 Uruguay), altrimenti la `nationality` della rosa.

### ties.csv

`competition` (la chiave di una coppa di `pack.json`), `round` (1, 2, …), `home`, `away`, `winner` (chiavi di club).

- Turno 1: tutti gli accoppiamenti in ordine di tabellone; un club **esentato** (entra direttamente al turno 2, come
  il detentore di una coppa) è una riga con `away` vuoto e se stesso come `winner`, dopo le altre righe del turno 1.
- Turni successivi: gli accoppiamenti reali, prima la squadra di casa. Ogni club deve aver vinto il turno precedente.
- La finale non ha vincitore (si gioca nel gioco).

Il compilatore ne ricava il sorteggio fisso di ogni turno: se vincono le stesse squadre della realtà, il gioco
ripropone il tabellone vero.

### tactics.csv (facoltativo, 4.3)

Il modulo vero delle squadre di un pacchetto storico, una riga per squadra: `club` (la chiave di clubs.csv), `formation`,
`xi`, `source`. `formation` è il sistema di gioco come lo chiamano le fonti dell'epoca: `sistema` / `WM` / `3-2-2-3` e
`metodo` / `2-3-2-3` / `piramide` / `2-3-5` danno 3-4-3 (SWOS non ha tattiche con due difensori), `mezzo sistema` /
`vianema` / `catenaccio` / `libero` danno SWEEP, un modulo moderno (`4-4-2`, `3-5-2` ...) la sua tattica; vuota = la squadra
tiene la sua tattica. `xi` sono gli undici titolari: 11 nomi separati da `;` (una formazione vera), `apps` (il portiere e i
10 giocatori di movimento con più `apps` in players.csv), `order` (lo stesso nell'ordine di players.csv, quando la fonte
elenca i giocatori per presenze); vuota = la squadra tiene i suoi undici. Possono partire titolari solo i 16 che il gioco
ha in rosa. `source` è obbligatoria e deve contenere un anno (una fonte datata per squadra). Cambiano solo la tattica e la
formazione (i numeri di maglia la seguono quando pack.json dice `"numbers": "place"`); una squadra senza riga tiene tutto,
e la compilazione la elenca.

### pack.json

```json
{
  "format": 1,
  "id": "ddr-1988-89",
  "button": "DDR 1988-89",
  "continent": "europe",
  "sources": ["..."],
  "files": {"league": {"file": 92, "base": 1786}, "cuponly": {"file": 93, "base": 1800}, "cc": {"file": 94, "base": 1850}},
  "shared_base_files": ["cc"],
  "squads": [ ... ],
  "competitions": [ ... ],
  "season": {"league": "oberliga", "cup": "pokal", "europe": {"bfc": "cc"}, "europe_placeholder": "cc"}
}
```

- `button`: il testo del pulsante della nazione in STAG. STORICHE (uguale in tutte le lingue).
- `numbers` (facoltativo, dalla 3.3.4): `"place"` per le stagioni prima dei numeri fissi di rosa (prima del
  1993-95): i titolari vestono 1–11 e le riserve 12–16. Un giocatore tiene il suo `number` se rientra nel suo
  gruppo e nessun compagno del gruppo lo ha già (Franco Baresi il 6 nel Milan); gli altri prendono i numeri liberi
  del gruppo in ordine di formazione. Lo usano tutti i pacchetti della mod (DDR 1988-89, Italia 1947-48, Mondiale
  1934, Europa 1984-85).
- `files`: i file squadre del pacchetto (`file` = numero del file, TEAM.0nn) e il primo **numero globale** di
  ciascuno (l'identificativo di un club nel gioco, 0–1999: base + posizione nel file). Il campionato deve stare da
  solo nel suo file (il gioco conta i club di una nazione da queste basi), quindi i club che giocano solo la coppa
  hanno un file a parte. `shared_base_files`: file che possono riusare gli stessi numeri (in una stagione ne gira
  uno solo, per esempio le squadre straniere di ogni coppa europea).
- `squads`: come si costruiscono i record, una voce per gruppo di file:
  - `calibrate`: ogni club sul record `template` (posizione) di un file squadre `source` (ruoli, maglia, abilità);
    `kit` = un altro record di quel file per i colori; abilità spostate verso `target` (valore medio dei giocatori);
    i giocatori trovati per nome nella fonte tengono le sue abilità (per i file in `reuse_ratings`). `ratings_from`
    `[{"source", "clubs"}]`: i giocatori di quei club trovati per nome in un altro file squadre (o in un
    `CUSTOMS.EDT` di SWOS 2020) tengono quel record (Italia 1947-48: il Torino dal 1900s Retro Pack). Le colonne
    facoltative `kit1` / `kit2` di clubs.csv (5 numeri, come per `explicit`) fissano i colori.
  - `game`: ogni club sul proprio record del gioco 1996-97 quando c'è, altrimenti su un club della sua nazione; i
    giocatori già presenti nel gioco tengono le loro abilità.
  - `explicit`: ogni byte viene dal pacchetto (nessun file di partenza, niente stimato). `clubs.csv` aggiunge
    `tactic` (0–15), `kit1` e `kit2` (5 numeri ciascuno: tipo di maglia, colori di maglia, strisce, pantaloncini,
    calzettoni; colori 0 grigio, 1 bianco, 2 nero, 3 arancio, 4 rosso, 5 blu, 6 amaranto, 7 azzurro, 8 verde,
    9 giallo, 10 viola dalla 3.3.0) e `lineup` (16 numeri 0–15: quale giocatore occupa ogni posto della formazione). Dalla 4.2 la colonna facoltativa `tactic_src` dice da dove viene la tattica: `coach` (il modulo reale
    dell'allenatore), `record` (il byte di un database storico), `squad` (la divisione difensori / centrocampisti /
    attaccanti della rosa) o `spread` (estratta dai moduli degli allenatori del paese); senza la colonna vale `"tactic_src"`
    di pack.json; una cella vuota vale `squad`. I dati di prima della 4.2 (senza colonna né chiave nel pack) si compilano
    ancora, senza controllo, ma una build di release li rifiuta. Fra le tattiche `squad` e `spread` di 40 o più club nessuna può superare il 70% (la
    compilazione si ferma). `players.csv` elenca
    esattamente 16 giocatori per club nell'ordine del record e aggiunge `position` (`G RB LB D RW LW M A`, coerente
    con il ruolo), `number`, `nat` (il numero di nazionalità del gioco), `skin` (`light` chiara, `dark` scura,
    `ginger` rossa, dalla 3.3.0 `darkblond`: pelle scura e capelli biondi), le 7 abilità `pa ve he ta co sp fi` (passaggio, tiro, colpo di testa, contrasto, controllo di
    palla, velocità, finalizzazione: 0–7, un `*` finale indica un'abilità chiave) e `price` (prezzo, 0–49).
    **Rose più grandi in carriera**: `"extra": 14` (1–14, fino a 30 giocatori) nella voce di squads permette a un club di elencare fino a
    16 + 9 giocatori; dalla riga 17 in poi vanno in `XTRA.nnn` (accanto a `TEAM.nnn`) e il club gestito in carriera
    parte con tutti loro invece delle 10 riserve che il gioco inventa per un club nuovo (i club del computer giocano
    sempre con i 16 del record). I numeri fuori da 1–99 o già usati nel club diventano un numero libero da 17. Un
    extra non è mai migliore del più debole dei 16 del club (per non favorire il club gestito): prezzo del portiere
    al massimo il prezzo minimo dei portieri, abilità di movimento abbassate fino al prezzo minimo dei giocatori di
    movimento (prezzo = somma delle abilità). Gli extra prendono lo stipendio delle riserve del gioco (66%) ma restano
    giocatori normali: non se ne vanno da soli.
  - `seed`: il seme casuale dei giocatori inventati (fa parte del determinismo).

### Abilità: tre strade, nessuna obbligatoria

1. **Nessuna abilità**: solo nomi e ruoli; le abilità vengono stimate dalla forza del club (`calibrate`, `game`).
2. **Abilità SWOS scritte a mano**: le colonne di `explicit` qui sopra.
3. **Da un altro database** (Championship Manager, SWOS 2020, qualsiasi database con valutazioni dei giocatori): un
   piccolo convertitore lo traduce nelle colonne di `explicit`. Il compilatore non dipende mai dalla provenienza dei
   dati; un convertitore è solo un'opzione, da usare con il permesso degli autori del database e citandoli.
- `competitions`: in ordine.
  - campionato: `id` (identificativo della competizione, esadecimale), `clubs` (la chiave del suo file),
    `dates_from` (nazione di cui copia il calendario), `games` (2 = andata e ritorno), `win_points`, `relegated`,
    `classic_tourney` (il campionato anche in TORNEI STORICI; una coppa o un torneo:
    [TOURNEYS.it.md](TOURNEYS.it.md)), `names`.
  - coppa: `id`, `layout` (struttura `national` o `european`), `dates_from` (per `national`), `rounds` (uno per
    turno: `two_legs` andata e ritorno, `single` partita secca, `single_et` partita secca con supplementari e
    rigori), `names`.
  - `names`: per lingua (`it`, `en`, `fr`, `de`, oppure `*` per tutte): `[nome lungo, nome corto]`, in maiuscolo,
    nome corto al massimo 16 caratteri.
- `season`: cosa gioca un club in modalità Stagione: il campionato (`league`), la coppa nazionale (`cup`) e in
  `europe` quale club del campionato gioca quale coppa europea (`europe_placeholder`: una qualsiasi di quelle coppe,
  sostituita durante il gioco). Senza `cup` = una stagione con il solo campionato (Italia 1947-48: niente Coppa
  Italia dal 1943 al 1958); le coppe europee richiedono una coppa nazionale.

### Bozze da it.wikipedia

`tools/itwiki_season.py` prepara `clubs.csv` e `players.csv` di una stagione del campionato italiano da it.wikipedia:
la pagina della stagione (classifica finale, partecipanti) e la pagina stagionale di ogni club (rosa, presenze in
campionato, allenatori, divisa). `packs/<id>/itwiki.json` contiene ciò che le pagine non dicono (vedi l'intestazione
dello strumento); le pagine restano in `raw/itwiki`. `python3 tools/itwiki_season.py fetch packs/<id>`, poi
`draft packs/<id>`.

## Cosa ci serve da chi contribuisce

Il minimo per una nuova stagione: la classifica del campionato (club in ordine finale), le rose (almeno 16 giocatori
per club con il ruolo, meglio se in ordine di presenze), gli allenatori e i tabelloni delle coppe con le vincitrici.
Le abilità sono facoltative (vengono calibrate sulla forza del club); abilità reali prese da un altro database si
possono usare con il permesso del suo autore e citandolo.

## Limiti

- Un solo campionato nazionale per pacchetto, a una divisione (i pacchetti carriera possono averne di più:
  [CAREERS.it.md](CAREERS.it.md)).
- File squadre: li assegniamo noi. Occupati oggi: fino al 96, 97-99 (menu), 101-145 e 180-185 (Europa 1984-85),
  146-148 (pacchetti torneo), 153-155 (nazionalità); dal 200 in su le voci dei mondi nei menu. I pacchetti possono
  condividere i numeri globali, perché due pacchetti non giocano mai nella stessa stagione.
