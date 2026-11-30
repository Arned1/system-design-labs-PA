# Laboratorul 3 — Desenează limita Dashboard-ului

*Personal Investment Dashboard · bursa de referință: London Stock Exchange (LSE)*

Proiectarea pornește de la țintele din Laboratorul 2:

| Din Laboratorul 2 | Valoare folosită aici |
| --- | --- |
| Nivel de proiectare | 3.000 de Utilizatori concurenți, 1.030 RPS la deschiderea pieței (la 30.000: 10.296 RPS) |
| Domeniu | ~1.000 de Stocks de pe LSE Main Market; prețuri curente ≈ 32.000 B; istoric ≈ 55 MiB |
| Latență | Stock price p95 ≤ 800 ms, cutoff 2 s; celelalte citiri p95 ≤ 2 s (History ≤ 3 s) |
| Vechimea prețului | ≤ 25 min normal („Întârziat”); 25–45 min avertisment; peste 45 min sau lipsă = „indisponibil”, niciodată zero |
| Sincronizare | prețuri la 5 minute în 08:00–16:50 (ora Londrei); istoric zilnic după închidere; date de referință o dată pe zi, înainte de deschidere |
| Watchlist | doar proprietarul îl citește sau îl modifică; următoarea citire după o modificare confirmată o include |

---

## 1. Diagrama System Context

Dashboard-ul este tratat ca un singur sistem. Apar actorul uman direct și singurul sistem extern; părțile interne de execuție sunt ascunse. Market Data Provider este controlat separat: poate returna date invalide, poate limita cererile sau poate fi indisponibil.

```mermaid
flowchart LR
    user["Authenticated User<br/>Person using the Dashboard"]
    dashboard["Personal Investment Dashboard<br/>System of interest"]
    provider["Market Data Provider<br/>External system"]

    user -->|"Browses and filters Stocks, reads prices and history, manages a private Watchlist"| dashboard
    dashboard -->|"Requests delayed prices, history and Stock reference data with server credentials"| provider
```

---

## 2. Diagrama Container

Limita se deschide, iar actorul și furnizorul rămân în exterior. Un container este o aplicație sau o stocare de date; nu este neapărat un container Docker.

```mermaid
flowchart LR
    user["Authenticated User"]
    provider["Market Data Provider<br/>External system"]

    subgraph dashboard["Personal Investment Dashboard"]
        web["Dashboard Web App<br/>Runs in the User's browser"]
        app["Dashboard Application<br/>Server application for User requests"]
        collector["Market Data Collector<br/>Background application"]
        db[("Dashboard Database<br/>Accounts, Watchlists, Stock data, prices, history, sync progress")]

        web -->|"Sends User requests with session credential"| app
        app -->|"Reads sessions and market data, reads and writes Watchlists"| db
        collector -->|"Reads sync progress, saves accepted market data and progress together"| db
    end

    user -->|"Uses the Dashboard"| web
    collector -->|"Requests delayed market data with server credentials"| provider
```

| Container | Responsabilitate | De ce este necesar |
| --- | --- | --- |
| Dashboard Web App | Afișează prețul cu ora furnizorului, unitatea (GBX sau GBP) și eticheta „Întârziat” sau avertismentul; afișează graficele History și Watchlist-ul; trimite cererile cu credențialul de sesiune | Utilizatorul lucrează într-un browser, iar stările „indisponibil”, „acces interzis” și „listă goală” trebuie arătate distinct |
| Dashboard Application | Verifică identitatea și datele de intrare; servește cele șase citiri și modificările Watchlist-ului; verifică permisiunea; aplică regula de vechime a prețului; nu apelează niciodată furnizorul | Regulile de acces și de prospețime nu pot fi lăsate pe seama clientului |
| Market Data Collector | Pornește sincronizările programate; limitează cererile către furnizor; validează înregistrările; salvează datele acceptate și progresul; este singurul care deține datele de autentificare ale furnizorului | Separat de aplicație pentru că (1) sincronizarea are nevoie de un singur proces activ, în timp ce 1.030 RPS pot cere mai multe instanțe de Dashboard Application; (2) latența și defectările furnizorului nu intră pe traseul citirilor; (3) rulează la fiecare 5 minute și când nu există trafic |
| Dashboard Database | Păstrează conturile și sesiunile, Watchlist-urile, datele de referință ale Stocks, prețurile curente, cele trei serii de istoric și progresul sincronizării | Datele trebuie să supraviețuiască repornirilor; este locul unde se întâlnesc scrierile Collector-ului și citirile aplicației |

Reguli de acces între containere:

- Datele de autentificare ale furnizorului rămân numai în Market Data Collector. Browserul și Dashboard Application nu le primesc.
- Collector scrie numai date de piață și progres și nu citește conturi sau Watchlist-uri. Dashboard Application citește datele de piață și scrie numai Watchlist-uri.
- Nicio săgeată nu merge de la Dashboard Application la Market Data Provider: o citire a Utilizatorului nu creează o cerere către furnizor.

---

## 3. Diagrama Component

Se deschide numai Dashboard Application. Containerele care comunică direct cu ea sunt Dashboard Web App și Dashboard Database; Market Data Collector și Market Data Provider nu apar, pentru că nu comunică direct cu această aplicație.

```mermaid
flowchart LR
    web["Dashboard Web App"]
    db[("Dashboard Database")]

    subgraph app["Dashboard Application"]
        guard["RequestGuard"]
        identity["IdentityService"]
        catalog["InstrumentCatalogService"]
        price["PriceService"]
        freshness["FreshnessPolicy"]
        historySvc["HistoryService"]
        watchlistSvc["WatchlistService"]

        guard -->|"Checks session identity"| identity
        guard -->|"Routes validated Search and Filter requests"| catalog
        guard -->|"Routes validated Stock price and Overview requests"| price
        guard -->|"Routes validated History requests"| historySvc
        guard -->|"Routes validated Watchlist requests with identity"| watchlistSvc
        watchlistSvc -->|"Requests prices for watched Stocks"| price
        price -->|"Asks for the age class of each price"| freshness
    end

    web -->|"Sends all User requests"| guard
    identity -->|"Reads session records"| db
    catalog -->|"Reads Stock reference data"| db
    price -->|"Reads latest prices and previous close"| db
    historySvc -->|"Reads price history series"| db
    watchlistSvc -->|"Reads and writes the owner's Watchlist"| db
```

| Componentă | Responsabilitate |
| --- | --- |
| RequestGuard | Punctul de intrare: cere verificarea identității, validează datele de intrare (formatul ticker-ului, intervalul History, acțiunea pe Watchlist), respinge cererile invalide înainte de logica de produs și trimite cererile valide, cu identitatea, componentei potrivite |
| IdentityService | Verifică credențialul de sesiune și returnează identitatea Utilizatorului |
| InstrumentCatalogService | Servește Search și Filter pe datele de referință ale Stocks (ticker, nume, sector, grup de indice) |
| PriceService | Servește Stock price și Overview: citește prețul curent, închiderea anterioară, ora furnizorului și unitatea |
| FreshnessPolicy | Aplică regula de vechime (≤ 25 min, 25–45 min, peste 45 min sau lipsă) într-un singur loc, pentru toate prețurile afișate |
| HistoryService | Servește History: alege seria potrivită intervalului cerut (5 minute, orară sau zilnică) |
| WatchlistService | Citește și modifică Watchlist-ul; verifică permisiunea proprietarului înainte de orice citire sau scriere; cere prețurile Stocks urmărite de la PriceService |

---

## 4. Diagrame de secvență

### A. Sincronizează datele de piață

```mermaid
sequenceDiagram
    participant Collector as Market Data Collector
    participant Provider as Market Data Provider
    participant DB as Dashboard Database

    Note over Collector: Scheduled tick every 5 minutes (08:00-16:50 UK time)
    Collector->>Collector: Register one active sync for this provider and data set
    alt A sync for this key is already active
        Note over Collector: Skip this tick, no duplicate run and no extra provider request
    else No sync is active
        Collector->>DB: Read saved sync progress and latest accepted provider times
        alt Progress cannot be read
            DB-->>Collector: Error or no answer
            Note over Collector: Stop without claiming completion, accepted data stay unchanged
        else Progress is read
            DB-->>Collector: Saved position and accepted provider times
            Collector->>Provider: Request next batch with server credentials within the request deadline
            alt Provider returns a batch
                Provider-->>Collector: Records, provider times and next position
                Collector->>Collector: Validate and normalize records
                alt Batch is valid
                    Collector->>DB: Commit accepted records and next position atomically
                    alt Commit is confirmed
                        DB-->>Collector: Commit confirmed
                        Note over Collector,DB: Accepted data are available to later reads only from this point
                    else Commit is not confirmed
                        Note over Collector,DB: Outcome unknown, stop the run and report no success
                        Note over Collector: The next run reads saved progress and repeats the batch safely
                    end
                else Batch is invalid
                    Note over Collector: Reject the whole batch, record the failure, do not advance progress
                    Note over Collector: Needs correction, not fast retries
                end
            else Provider rate-limits the request
                Provider-->>Collector: Rate limit with optional Retry-After
                Note over Collector: No batch to save, wait until Retry-After or the backoff with jitter
            else Provider does not answer before the deadline
                Note over Collector,Provider: Request deadline expires, no usable response
                Note over Collector: Retry within the retry budget using backoff with jitter
            else Provider rejects the credentials
                Provider-->>Collector: Authentication failure
                Note over Collector: Stop retries and raise an alert, the credentials need correction
            end
        end
    end
    Note over Collector,DB: After any failure, previously accepted data and saved progress stay unchanged
```

**Ipoteze inițiale**

- **Ce pornește sincronizarea.** Un tic programat din Market Data Collector la fiecare 5 minute în 08:00–16:50, ora Londrei. Rulările zilnice pentru istoric și pentru datele de referință folosesc aceeași schemă. O citire a Utilizatorului nu pornește niciodată o sincronizare: la 600 RPS pentru Stock price, citirile ar consuma cota furnizorului, iar latența furnizorului ar intra în ținta p95 ≤ 800 ms.
- **O singură rulare pe cheie.** Cheia este furnizorul plus setul de date (prețuri curente, istoric sau referință). Există un singur proces Collector activ, iar un tic care găsește o rulare activă este sărit.
- **Datele de autentificare** ale furnizorului sunt configurare de server și există numai în Collector.
- **Verificarea datelor.** Un lot este acceptat doar dacă Stock-ul este cunoscut, câmpurile obligatorii sunt prezente, valorile sunt numerice, prețul este pozitiv (un preț lipsă nu este zero), unitatea este GBX sau GBP, iar ora furnizorului nu este în viitor și este mai nouă decât cea stocată. Un lot invalid se respinge integral: este simplu, dar o înregistrare greșită poate întârzia datele bune.
- **Scrierea.** Ultimul preț se actualizează numai când observația este mai nouă, iar comparația face parte din scriere. Istoricul are identitate stabilă (Stock, interval, ora furnizorului), deci repetarea unui lot nu produce dubluri. Lotul și progresul se salvează într-o singură operație atomică. Se presupune că Dashboard Database oferă scriere atomică și o citire a progresului care reflectă starea salvată; acest lucru trebuie verificat.
- **Cereri către furnizor.** Termen de 20 s per cerere și cel mult 2 reîncercări cu pauze crescătoare și jitter, oprite la următorul tic. Dacă furnizorul trimite `Retry-After`, nu se reîncearcă mai devreme, iar ticul programat nu poate ocoli întârzierea. Cota furnizorului nu este cunoscută; se presupune că permite cel puțin o cerere de lot la 5 minute pentru ~1.000 de Stocks (de verificat).
- **Când devin datele disponibile.** Numai după confirmarea comiterii. Dashboard Application citește din aceeași bază, deci citirile următoare le văd imediat.
- **Ce se întâmplă cu datele acceptate la eșec.** Rămân neschimbate; nu se șterg și nu se prezintă ca fiind mai noi. Vechimea lor crește conform regulii din Laboratorul 2: în funcționare normală vechimea maximă este 20 de minute, după un ciclu ratat 25 (încă normal), după două 30 (avertisment), iar după 6 cicluri ratate (~30 de minute) trece de 45 și prețul devine „indisponibil”.

### B. Citește prețul unui Stock

```mermaid
sequenceDiagram
    actor User as Authenticated User
    participant Web as Dashboard Web App
    participant Guard as RequestGuard
    participant Identity as IdentityService
    participant Price as PriceService
    participant Freshness as FreshnessPolicy
    participant DB as Dashboard Database

    User->>Web: Open the price of a Stock
    Web->>Guard: Request Stock price for a ticker with session credential
    Guard->>Identity: Check session identity
    alt Identity is not valid
        Identity-->>Guard: Not authenticated
        Guard-->>Web: Reject, sign-in required
        Web-->>User: Show sign-in required
    else Identity is valid
        Identity-->>Guard: User identity
        Guard->>Guard: Validate input (ticker format and length)
        alt Input is not valid
            Guard-->>Web: Reject invalid request
            Web-->>User: Show invalid request
        else Input is valid
            Guard->>Price: Route request with identity
            Price->>DB: Read latest accepted price, previous close, provider time and unit
            alt Storage fails or does not answer in time
                DB-->>Price: Error or no answer
                Price-->>Guard: Price unavailable
                Guard-->>Web: Return unavailable
                Web-->>User: Show Price unavailable, never zero
            else Ticker is not a supported Stock
                DB-->>Price: No such Stock
                Price-->>Guard: Stock not found
                Guard-->>Web: Return not found
                Web-->>User: Show Stock not found
            else Stock has no accepted price
                DB-->>Price: Stock found, no accepted price
                Price-->>Guard: Price unavailable
                Guard-->>Web: Return unavailable
                Web-->>User: Show Price unavailable, never zero
            else Accepted price is found
                DB-->>Price: Price, previous close, provider time and unit
                Price->>Freshness: Classify price age from provider time
                Note over Price,Freshness: Age is current time minus provider time
                alt Age is 25 minutes or less
                    Freshness-->>Price: Normal
                    Price-->>Guard: Price with provider time, unit and Delayed label
                    Guard-->>Web: Return price
                    Web-->>User: Show price, provider time and Delayed label
                else Age is over 25 and up to 45 minutes
                    Freshness-->>Price: Warning
                    Price-->>Guard: Price with provider time, unit and age warning
                    Guard-->>Web: Return price with warning
                    Web-->>User: Show price with a visible age warning
                else Age is over 45 minutes
                    Freshness-->>Price: Too old
                    Price-->>Guard: Price unavailable
                    Guard-->>Web: Return unavailable
                    Web-->>User: Show Price unavailable, no number shown
                end
            end
        end
    end
```

**Ipoteze inițiale**

- **Nu este nevoie de nicio cerere nouă către furnizor.** Citirea folosește numai datele acceptate din Dashboard Database; Dashboard Application nu are nicio legătură cu Market Data Provider. Prețul poate fi cel mult atât de nou cât ultima sincronizare reușită.
- **Regula de vechime** este cea din Laboratorul 2: vechimea se calculează din ora furnizorului, nu din ora preluării, deci preluarea repetată a aceluiași preț vechi nu îl face să pară mai nou. Până la 25 de minute prețul este normal și se afișează cu ora furnizorului, unitatea și eticheta „Întârziat”; între 25 și 45 de minute se afișează cu un avertisment vizibil; peste 45 de minute sau fără preț acceptat rezultatul este „indisponibil”, fără niciun număr și niciodată zero.
- **Identitate.** Fără sesiune validă nu se citește nimic. Prețurile nu sunt private, dar produsul le oferă numai Utilizatorilor autentificați.
- **Defectarea stocării sau depășirea cutoff-ului de 2 s** dă „indisponibil”, nu zero și nu o valoare dintr-o altă sursă. Un rezultat „indisponibil” returnat rapid respectă ținta de latență, dar se numără la disponibilitate (Laboratorul 2).
- **Un Stock necunoscut** (nu există în lista acceptată) este diferit de un Stock cunoscut fără preț și are propriul mesaj.
- Aceeași regulă de vechime se aplică, prin FreshnessPolicy, prețurilor din Overview și din Watchlist.

### C. Modifică un Watchlist privat

```mermaid
sequenceDiagram
    actor User as Authenticated User
    participant Web as Dashboard Web App
    participant Guard as RequestGuard
    participant Identity as IdentityService
    participant Watchlist as WatchlistService
    participant DB as Dashboard Database

    User->>Web: Add or remove a Stock in a Watchlist
    Web->>Guard: Submit Watchlist change with target Watchlist, ticker, action and session credential
    Guard->>Identity: Check session identity
    alt Identity is not valid
        Identity-->>Guard: Not authenticated
        Guard-->>Web: Reject, sign-in required
        Web-->>User: Show sign-in required
    else Identity is valid
        Identity-->>Guard: User identity
        Guard->>Guard: Validate input (action is add or remove, ticker format)
        alt Input is not valid
            Guard-->>Web: Reject invalid request
            Web-->>User: Show invalid request
        else Input is valid
            Guard->>Watchlist: Route change with identity
            Watchlist->>Watchlist: Check permission, the Watchlist owner must be the requesting User
            alt Not the owner (unauthorized attempt)
                Watchlist-->>Guard: Reject, access forbidden
                Note over Watchlist,DB: Nothing is read or changed
                Guard-->>Web: Return forbidden
                Web-->>User: Show access forbidden
            else Requesting User is the owner
                Watchlist->>DB: Store the change in the owner's Watchlist
                alt Storage fails or the change is not confirmed
                    DB-->>Watchlist: Error or no confirmation
                    Watchlist-->>Guard: Change not confirmed
                    Guard-->>Web: Return error
                    Web-->>User: Show error, success is not reported
                else Change is stored and confirmed
                    DB-->>Watchlist: Change confirmed
                    Note over Watchlist,DB: Success can be reported only from this point
                    Watchlist-->>Guard: Change accepted
                    Guard-->>Web: Return success
                    Web-->>User: Show success
                end
            end
        end
    end
```

**Ipoteze inițiale**

- **Ordinea verificărilor:** identitate, date de intrare, permisiune și abia apoi scrierea. Fiecare verificare eșuată oprește cererea înainte de a atinge Dashboard Database.
- **Proprietarul.** Watchlist-ul țintă este identificat prin proprietarul lui, iar WatchlistService îl compară cu identitatea verificată de IdentityService, nu cu un câmp pe care clientul îl poate falsifica.
- **Încercare neautorizată.** Un Utilizator autentificat care vizează Watchlist-ul altcuiva primește „acces interzis”, nu o listă goală (Regula B din Laboratorul 2), iar nimic nu se citește și nu se modifică.
- **Punctul de succes** este confirmarea scrierii de la Dashboard Database. Înainte de el, aplicația nu raportează succes. Dacă scrierea eșuează sau nu este confirmată, Utilizatorul vede o eroare și poate reîncerca; nu se presupune că modificarea s-a produs.
- **Operațiile sunt idempotente:** adăugarea unui Stock deja prezent nu creează o dublură, iar eliminarea unuia absent nu produce eroare.
- **Următoarea citire a aceluiași Utilizator** trebuie să arate conținutul anterior plus Stock-ul adăugat sau minus cel eliminat. Se citește din același Dashboard Database, fără o copie întârziată a Watchlist-ului. Dacă Dashboard-ul nu poate garanta acest lucru, arată „Watchlist indisponibil momentan”, nu lista veche prezentată ca actuală. Un Watchlist gol are o stare specifică, iar o eroare de încărcare nu se arată niciodată ca listă goală.

---

## Listă de verificare

- [x] O diagramă System Context, una Container și una Component.
- [x] Cele trei diagrame de secvență cerute: sincronizarea datelor de piață, citirea prețului unui Stock și modificarea unui Watchlist privat.
- [x] Toate cele șase blocuri Mermaid sunt scrise în blocuri de cod `mermaid`.
- [x] Diagrama Component deschide numai Dashboard Application.
- [x] Fluxurile arată rezultate normale, acțiuni respinse și rezultate în caz de defectare.
- [x] Proiectarea acoperă citirile normale, datele private, preluarea datelor de la furnizor și defectările.
