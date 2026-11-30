# Laboratorul 4 — Scalează traseul de citire al Dashboard-ului

*Personal Investment Dashboard · bursa de referință: London Stock Exchange (LSE)*

Laboratorul păstrează cerințele de calitate din Laboratorul 2 și limita sistemului din Laboratorul 3. Toate schimbările față de ele sunt adunate în secțiunea 5.

**Date de pornire**

| Sursă | Valoare folosită |
| --- | --- |
| Laboratorul 2 | 3.000 de Utilizatori → **600 RPS** pentru Stock price; Overview 70 RPS în regim stabil și 160 RPS la deschidere; Watchlist 30 RPS în regim stabil și 84 RPS la deschidere; ~1.000 de Stocks |
| Laboratorul 2 | Latență: Stock price p95 ≤ 800 ms, cutoff 2 s; Overview p95 ≤ 2 s, cutoff 3 s |
| Laboratorul 2 | Vechimea prețului: ≤ 25 min normal („Întârziat”), 25–45 min avertisment, peste 45 min sau lipsă = „indisponibil”, niciodată zero |
| Laboratorul 3 | Dashboard Web App, Dashboard Application, Market Data Collector (un singur proces activ), Dashboard Database; Collector este singurul care scrie datele de piață |
| Enunțul acestui laborator | Marjă de capacitate **20%**; o instanță Dashboard duce în siguranță **250 RPS** de Stock price; un nod al bazei duce cel mult **400 RPS** de citiri publice de preț; liderul de scriere nu intră în capacitatea pentru citiri publice |

---

## 1. Scalează serviciul și rutează cererile

### 1.1 Numărul de instanțe Dashboard

```text
Ținta cu marjă               = 600 × 1,20 = 720 RPS
Instanțe pentru sarcină      = ceil(720 / 250) = ceil(2,88) = 3
Cu pierderea unei instanțe   = 3 + 1 = 4 instanțe pregătite
```

Verificare:

```text
4 instanțe pregătite              → 4 × 250 = 1.000 RPS
după oprirea uneia (3 rămase)     → 3 × 250 =   750 RPS ≥ 720   (30 RPS peste țintă)
3 instanțe, după oprirea uneia    → 2 × 250 =   500 RPS < 720   NU ajunge
```

**Rezultat: 4 instanțe Dashboard Application pregătite**, ca minim. Autoscalarea poate adăuga instanțe peste 4, dar nu coboară sub 4. O instanță se numără doar după ce trece verificarea de pregătire.

### 1.2 Distribuirea traficului

**Alegere: nivel L7 (HTTP), metoda round robin**, cu verificări active de pregătire și un distribuitor redundant (un singur punct logic de intrare, cel puțin două noduri sau serviciu gestionat; un singur proxy ar fi el însuși punct unic de defectare).

**De ce se potrivește** 

- Cererile Stock price au cost similar (enunțul), iar cele 4 instanțe sunt identice, deci round robin le împarte egal, fără calcule suplimentare.
- L7 decide **per cerere HTTP**. Un browser care refolosește aceeași conexiune ar rămâne prins la o singură instanță cu L4; L7 distribuie fiecare cerere, verifică pregătirea pe `/ready` și poate reîncerca un `GET` (idempotent) pe altă instanță.
- Instanțele nu au stare locală necesară, deci nu trebuie ca același client să ajungă mereu la aceeași instanță. De aceea **hash după IP-ul clientului nu are sens**: mai mulți Utilizatori din spatele aceluiași NAT ar încărca o singură instanță, iar un Utilizator care își schimbă rețeaua ar fi mutat fără motiv.
- „Cele mai puține conexiuni” ar ajuta dacă duratele cererilor ar fi foarte diferite; aici ipoteza enunțului este contrară.

**Limita principală.** Număr egal de cereri nu înseamnă muncă egală. O instanță pornită la rece (L1 gol) sau încetinită de o pauză de colectare a memoriei primește tot atâtea cereri ca celelalte, până când verificarea de pregătire o scoate din rotație, iar în acest interval p95 poate crește. Se reduce cu verificări frecvente, un timeout pe cerere, o reîncercare a `GET`-urilor pe altă instanță și o limită de cereri simultane pe tip de citire. Observ latența p95 pe instanță și pe tip de citire și scalez după măsurători.

### 1.3 Starea după pierderea unei instanțe

| Date | Unde trăiesc | După pierderea unei instanțe |
| --- | --- | --- |
| Watchlist-uri | Dashboard Database, liderul | Rămân. O modificare este confirmată doar după commit |
| Prețuri acceptate, istoric, ora furnizorului, progresul sincronizării | Dashboard Database | Rămân |
| Sesiunea Utilizatorului | **Token semnat**, verificat local de orice instanță (semnătură și expirare). Înregistrările de sesiune din bază se consultă doar la autentificare, la deconectare și la modificările Watchlist-ului | Rămâne. Altfel Utilizatorul ar fi deconectat când instanța dispare |

**Date temporare care pot rămâne în memoria unei instanțe (și pot fi pierdute oricând):** intrările L1, cererile în curs de procesare, starea single-flight (cererile simultane pentru aceeași cheie), contoarele locale și bugetul local de citiri de rezervă. Citirile sunt idempotente și distribuitorul le reîncearcă; o modificare Watchlist neconfirmată dă eroare, iar Utilizatorul o poate relua fără duplicat.

---

## 2. Scalează Dashboard Database (Market Data Store)

### 2.1 Dimensionarea

Cazul cel mai rău pentru stocare este **cache gol** (L1 și Redis): toate cele 720 RPS ajung la sursă. 

```text
Citiri publice de preț la sursă (cache gol) = 720 RPS
Replici pentru sarcină        = ceil(720 / 400) = 2        (2 × 400 = 800 ≥ 720)
Cu pierderea unei replici     = 2 + 1 = 3 replici          (după pierdere: 2 × 400 = 800 ≥ 720)
Lider                         = 1 nod, rezervat pentru scrieri și citiri care cer ultima valoare;
                                NU intră în capacitatea pentru citiri publice

Capacitate publică de citire  = 3 × 400 = 1.200 RPS (toate sănătoase), 800 RPS (una pierdută)
```

**Rezultat: 1 lider + 3 replici de citire = 4 noduri.** Dacă liderul cade și o replică este promovată, rămân 2 replici de citire (800 RPS ≥ 720): ținta se păstrează, dar scrierile (Collector și Watchlist) se opresc pe durata comutării. Collector sare ciclurile ratate, iar prețurile rămân utilizabile: un ciclu ratat dă o vechime maximă de 25 min (încă normal), două cicluri 30 min (avertisment). Modificările Watchlist returnează eroare, fără a raporta succes.

**Notă de domeniu.** Dimensionarea acoperă numai citirile Stock price, cum cere enunțul. Overview cu cache gol ar scana 1.000 de rânduri la fiecare cerere (160 RPS la deschidere), deci nu este acoperit de cifrele de mai sus; el este protejat prin single-flight, cache SWR și bugetul de citiri de rezervă din, nu prin numărul de replici.

### 2.2 Rutarea citirilor și replicarea

| Citire sau scriere | Merge la | Motiv |
| --- | --- | --- |
| Stock price, Overview (publice) | L1, apoi Redis, apoi **replici** | Date publice, tolerează o mică întârziere de replicare |
| Watchlist (citire și scriere), sesiuni | **Liderul**, fără cache | Păstrează „citirea propriilor scrieri” |
| Scrierile Market Data Collector | **Liderul** | Un singur scriitor, o tranzacție per lot |

- Citirile Watchlist la 3.000 de Utilizatori sunt cel mult 30 + 54 = 84 RPS. Merg la lider și nu se numără în cei 1.200 RPS ai replicilor. Este o **ipoteză**: liderul poate duce acest volum alături de scrieri.
- Replicarea este asincronă. Ipoteze: întârzierea normală este sub 2 s; o replică cu întârziere peste 20 s iese din rotație și se numără ca replică pierdută. O replică care dă eroare este marcată nesănătoasă 10 s, iar citirea se reîncearcă o dată pe altă replică, în cadrul cutoff-ului.
- Întârzierea de replicare nu poate face un preț să pară mai nou. Vechimea se calculează din ora furnizorului, deci replicarea întârziată îl face doar să pară mai vechi.

### 2.3 Container View actualizat

```mermaid
flowchart LR
    user["Authenticated User"]
    provider["Market Data Provider<br/>External system"]

    subgraph dashboard["Personal Investment Dashboard"]
        web["Dashboard Web App<br/>Runs in the User's browser"]
        lb["Load Balancer<br/>L7, round robin, readiness checks, redundant logical endpoint"]

        subgraph instances["Dashboard Application: 4 ready instances"]
            app1["Instance 1<br/>L1 memory cache"]
            app2["Instance 2<br/>L1 memory cache"]
            app3["Instance 3<br/>L1 memory cache"]
            app4["Instance 4<br/>L1 memory cache"]
        end

        redis[("Redis cache<br/>L2, shared, no persistence")]
        collector["Market Data Collector<br/>Background application, 1 active"]

        subgraph store["Dashboard Database (Market Data Store)"]
            leader[("Write leader<br/>Accepted market data, Watchlists, session records")]
            subgraph replicas["Read replicas: 3 instances"]
                r1[("Replica 1")]
                r2[("Replica 2")]
                r3[("Replica 3")]
            end
        end
    end

    user -->|"Uses the Dashboard"| web
    web -->|"HTTPS requests with signed session token"| lb
    lb -->|"Round robin, ready instances only"| instances
    instances -->|"L2 GET and SET for public reads"| redis
    instances -->|"Public price and Overview reads on cache miss"| replicas
    instances -->|"Watchlist reads and writes, session records"| leader
    collector -->|"Saves accepted market data and progress, one transaction per batch"| leader
    leader -->|"Asynchronous replication"| replicas
    collector -->|"Requests delayed market data with server credentials"| provider
```

Față de Laboratorul 3 apar: Load Balancer, patru instanțe Dashboard Application cu L1 local, Redis și, în loc de o singură bază, un lider cu trei replici. Market Data Collector rămâne un singur proces activ și scrie numai la lider. Datele de autentificare ale furnizorului rămân numai în Collector.

---

## 3. Pune în cache două citiri publice

Cele două cazuri sunt **Stock price** (TTL simplu) și **Overview** (stale-while-revalidate). Ambele sunt publice: nicio cheie sau valoare nu conține identitatea Utilizatorului sau Watchlist-ul lui, deci o intrare servește toți Utilizatorii. Marcajul „în Watchlist” nu intră niciodată într-o valoare din cache; dacă este nevoie de el, se adaugă după citirea valorii partajate.

### 3.1 Cazul A: Stock price

**Munca repetată eliminată.** Un preț acceptat se schimbă cel mult o dată la 5 minute (ciclul Collector), dar este cerut de aproximativ 0,6 ori pe secundă pentru fiecare Stock (600 RPS / 1.000 de Stocks). Fără cache, fiecare cerere ar citi aceeași înregistrare de la o replică și ar serializa aceleași câmpuri. Dimensionarea din secțiunea 2 **nu** se bazează pe această reducere.

| Decizie | Stock price |
| --- | --- |
| Cheie și valoare | Cheie `price:v1:lse:{TICKER}`, de exemplu `price:v1:lse:SHEL` (piața, simbolul normalizat cu majuscule, `v1` = versiunea schemei). Valoare JSON: `ticker`, `price` (șir zecimal), `unit` (`GBX` sau `GBP`), `previous_close`, `provider_time`, `cached_at`, `schema`. **Nu** include eticheta de vechime (se calculează la fiecare citire din `provider_time`) și nicio dată a Utilizatorului |
| Sursă | Ultimul preț acceptat din replicile de citire ale Dashboard Database, scris de Collector. Reconstruiește complet un cache gol |
| Durată de viață L1 | **3 s**, în memoria fiecărei instanțe, cel mult 1.000 de intrări |
| Durată de viață Redis | **20 s** |
| Vechime (TTL simplu) | Proaspăt: până la 3 s în L1 și până la 20 s în Redis. Nu se servește nicio valoare expirată. Expirare: la 20 s intrarea dispare. Întârzierea maximă adăugată de cache: 3 + 20 = **23 s** |
| Rezultat la defectare | L1 gol și Redis indisponibil: citire de la replică, în limita bugetului de citiri de rezervă. Replică indisponibilă și nicio valoare în cache: „Preț indisponibil”, nu zero și nu o valoare dintr-o altă sursă. Bugetul de rezervă epuizat: `503` „temporar indisponibil, reîncearcă” (3.3). Un Stock fără preț acceptat sau un ticker necunoscut nu se pun în cache |

Dacă toate cele 1.000 de chei sunt cerute, o cheie expirată este reîncărcată de cel mult o dată pe instanță (single-flight local), deci cel mult 4 × 1.000 / 20 = 200 de citiri de sursă pe secundă în regim stabil, față de 600. Este o limită superioară, **nefolosită la dimensionare**.

```mermaid
sequenceDiagram
    participant Web as Dashboard Web App
    participant Price as PriceService
    participant L1 as L1 memory cache
    participant Redis as Redis cache
    participant Replica as Dashboard Database read replica
    participant Freshness as FreshnessPolicy

    Web->>Price: Stock price for a ticker via Load Balancer (identity and input already checked as in Lab 3 B)
    Price->>L1: Look up price key
    alt L1 hit, entry younger than 3 s
        L1-->>Price: Price record
    else L1 miss
        L1-->>Price: Miss
        Price->>Redis: GET price key, timeout 50 ms
        alt Redis hit
            Redis-->>Price: Price record
            Price->>L1: Store for 3 s
        else Redis miss or Redis unavailable
            Redis-->>Price: Miss, error or no answer
            Price->>Price: Join the single in-flight read for this key and take a fallback token
            alt Fallback budget is full
                Price-->>Web: 503 temporarily unavailable, Retry-After 1 s
            else Token taken
                Price->>Replica: Read latest accepted price for the ticker
                alt Replica fails or does not answer in time
                    Replica-->>Price: Error or no answer
                    Price-->>Web: Price unavailable, never zero
                else Ticker is not a supported Stock
                    Replica-->>Price: No such Stock
                    Price-->>Web: Stock not found
                else Stock has no accepted price
                    Replica-->>Price: Stock found, no accepted price
                    Price-->>Web: Price unavailable, never zero
                else Accepted price is read
                    Replica-->>Price: Price, previous close, provider time and unit
                    Price->>L1: Store for 3 s
                    Price->>Redis: SET price key value EX 20, result ignored if Redis is down
                end
            end
        end
    end
    opt A price record was obtained
        Price->>Freshness: Classify age from provider time
        alt Age is 25 minutes or less
            Freshness-->>Price: Normal
            Price-->>Web: Price with provider time, unit and Delayed label
        else Age is over 25 and up to 45 minutes
            Freshness-->>Price: Warning
            Price-->>Web: Price with an age warning
        else Age is over 45 minutes
            Freshness-->>Price: Too old
            Price-->>Web: Price unavailable, no number shown
        end
    end
```

**Ipoteze inițiale.** Identitatea și datele de intrare sunt verificate ca în Laboratorul 3, secvența B, înainte de acest flux. Vechimea se calculează la fiecare răspuns din `provider_time`, nu din `cached_at`, deci cache-ul poate întârzia apariția unui preț mai nou cu cel mult 23 s, dar nu poate face un preț vechi să pară nou. O defectare a lui Redis nu schimbă rezultatul pentru Utilizator, doar latența. Timeout-ul de 50 ms pentru Redis este o ipoteză.

### 3.2 Cazul B: Overview

**Munca repetată eliminată.** Overview cere citirea tuturor celor ~1.000 de prețuri curente și sortarea lor. La deschidere sunt 160 RPS: fără cache, 160 × 1.000 = **160.000 de rânduri citite pe secundă** pentru un rezultat care se schimbă o dată la 5 minute, când se confirmă o sincronizare. Cu un singur rezultat partajat, reconstruirea are loc cel mult o dată pe perioadă proaspătă.

| Decizie | Overview |
| --- | --- |
| Cheie și valoare | Cheie `overview:v1:lse-main:top3` (piața, numărul de elemente, versiunea schemei; metrica este fixată de schemă). Valoare JSON: `market`, `top_n`, `metric`, `gainers` și `losers` (fiecare element cu `ticker`, `name`, `price`, `unit`, `previous_close`, `change_pct`, `provider_time`), `oldest_provider_time`, `newest_provider_time`, `computed_at`, `schema`. Nicio dată a Utilizatorului |
| Sursă | Prețurile curente și închiderile anterioare ale Stocks active, din replicile de citire (≈ 32.000 B), scrise de Collector |
| Durată de viață L1 | **10 s** în fiecare instanță |
| Durată de viață Redis | Expirare tare **180 s** (`EX 180`) |
| Vechime (stale-while-revalidate) | **Proaspăt:** până la 60 s de la `computed_at`. **Învechit permis:** de la 60 s până la 180 s; se servește imediat și pornește o singură reîmprospătare în fundal (blocare `SET lock:overview:v1:lse-main NX EX 20`). **Expirare:** la 180 s cheia dispare. Întârzierea maximă adăugată: 10 + 180 = **190 s** |
| Rezultat la defectare | Reîmprospătare eșuată: se servește valoarea învechită până la expirare, iar o nouă încercare are loc după expirarea blocării (20 s). Redis indisponibil: fiecare instanță reconstruiește local, cu single-flight, cel mult o dată la 10 s. Sursă indisponibilă și nicio valoare utilizabilă: „Overview indisponibil”. Buget de rezervă epuizat: se preferă valoarea învechită; fără ea, `503` |
| Etichete | Eticheta fiecărui element se calculează la răspuns din propriul `provider_time`; un element cu preț mai vechi de 45 de minute este omis din listă |

**De ce stale-while-revalidate aici.** Clasamentul se schimbă o dată la 5 minute, iar un clasament vechi de 1–3 minute nu ascunde o mișcare de piață pe care Utilizatorul ar putea acționa într-un produs doar pentru citire, cu date oricum întârziate cu 15 minute. Utilizatorul primește imediat un răspuns și nu așteaptă o reconstruire de 1.000 de rânduri. 

```mermaid
sequenceDiagram
    participant Web as Dashboard Web App
    participant Price as PriceService
    participant L1 as L1 memory cache
    participant Redis as Redis cache
    participant Replica as Dashboard Database read replica
    participant Freshness as FreshnessPolicy

    Web->>Price: Overview via Load Balancer (identity checked as in Lab 3)
    Price->>L1: Look up overview key
    alt L1 hit, entry younger than 10 s
        L1-->>Price: Overview value
    else L1 miss
        L1-->>Price: Miss
        Price->>Redis: GET overview key, timeout 50 ms
        alt Redis hit, fresh (up to 60 s since computed_at)
            Redis-->>Price: Overview value
            Price->>L1: Store for 10 s
        else Redis hit, stale (over 60 s and up to 180 s)
            Redis-->>Price: Overview value
            Price->>L1: Store for 10 s
            Price->>Freshness: Classify the age of each listed price
            Freshness-->>Price: Class per entry
            Price-->>Web: Allowed stale Overview, sent now with labels
            Price->>Redis: SET lock key NX EX 20
            alt Lock acquired
                Redis-->>Price: OK
                Price->>Replica: Background read of latest prices of active Stocks
                alt Background refresh succeeds
                    Replica-->>Price: Latest prices and previous closes
                    Price->>Redis: SET overview key value EX 180
                else Background refresh fails
                    Replica-->>Price: Error or no answer
                    Note over Price,Redis: Keep the stale value until it expires at 180 s and retry after the lock expires
                end
            else Lock not acquired
                Redis-->>Price: Another refresh is running
            end
        else Redis miss or Redis unavailable
            Redis-->>Price: Miss, error or no answer
            Price->>Price: Join the single in-flight rebuild and take a fallback token
            alt Fallback budget is full
                Price-->>Web: 503 temporarily unavailable, Retry-After 1 s
            else Token taken
                Price->>Replica: Read latest prices of active Stocks
                alt Source fails or does not answer in time
                    Replica-->>Price: Error or no answer
                    Price-->>Web: Overview unavailable
                else Source is read
                    Replica-->>Price: Latest prices and previous closes
                    Price->>Price: Rank top 3 gainers and top 3 losers
                    Price->>L1: Store for 10 s
                    Price->>Redis: SET overview key value EX 180, result ignored if Redis is down
                end
            end
        end
    end
    opt Value obtained without an allowed stale hit
        Price->>Freshness: Classify the age of each listed price from its provider time
        Freshness-->>Price: Class per entry
        Price-->>Web: Overview with labels, entries over 45 minutes left out
    end
```

**Ipoteze inițiale.** Eticheta de vechime a fiecărui preț din listă vine din propriul `provider_time`, deci vârsta clasamentului (`computed_at`) nu ascunde vechimea datelor din el. Blocarea din Redis evită ca patru instanțe să reconstruiască simultan; dacă Redis este indisponibil, ele reconstruiesc local, cel mult 4 reconstruiri la 10 s, adică ≈ 400 de rânduri citite pe secundă față de 160.000 fără cache.

### 3.3 Încărcare în avans și acces de rezervă la sursă

**Setul încălzit (mărginit).** Cheia Overview plus cheile Stock price ale celor ~100 de Stocks din `index_group = FTSE_100`: **101 chei**, în jur de 30 KB. Ipoteză, de verificat din jurnale: cererea este concentrată pe indicele principal. Nu se încălzesc toate cele 1.000 de chei, nici istoric.

| Moment | Ce se face |
| --- | --- |
| Înainte de deschidere | O singură instanță (blocare `SET warmup:lse-main:{data} NX EX 10`) rulează la fiecare 10 s între 07:58:00 și 08:00:30, cel mult 16 rulări. Fiecare rulare: o interogare grupată la o replică pentru cele 101 chei (nu 101 interogări) și `SET ... NX EX` pentru cheile absente. Valorile conțin prețul de închidere anterior, etichetat „La închidere” (5) |
| După recuperare (Redis repornit sau instanță nouă) | Aceeași rulare, imediat, cel mult o dată la 60 s, doar între 07:55 și 16:55 |
| Limite | Concurență 1; se oprește dacă citirea de la replică eșuează (nu reîncearcă înainte de următoarea rulare programată); nu scrie nimic în afară de cele 101 chei |

Încărcarea în avans nu menține cache-ul cald: traficul normal o face. Ea elimină doar vârful de la rece din primele secunde după 08:00.

**Bugetul de citiri de rezervă.** Fiecare instanță poate începe cel mult **180 de citiri de sursă pe secundă** (găleată de jetoane), cu single-flight pe cheie. Cele 4 instanțe totalizează 4 × 180 = 720 RPS, adică ținta cu marjă, și rămân sub cei 800 RPS ai celor două replici rămase după o pierdere.

| Situație | Ce vede Utilizatorul |
| --- | --- |
| Încărcare incompletă (chei nefierbinți sau în afara setului) | Rezultat normal, cu latență mai mare în primele secunde. Dacă nu sosește în 2 s: „Preț indisponibil”, nu zero |
| Bugetul de rezervă epuizat, nicio valoare în cache | `503` „temporar indisponibil”, cu `Retry-After: 1`. Aplicația păstrează pe ecran ultimul preț cu ora lui și eticheta și reîncearcă după 1 s; dacă nu are un preț anterior, arată „Preț temporar indisponibil” |
| Bugetul epuizat, Overview cu valoare învechită (≤ 180 s) | Valoarea învechită, fără eroare |
| Redis indisponibil | Nicio schimbare vizibilă în afară de latență; sursa este protejată de bugetul de rezervă |
| Replicile indisponibile | Prețuri din cache până la expirare (3 s și 20 s), apoi „Preț indisponibil”. Overview, valoare învechită până la 180 s, apoi „Overview indisponibil” |

---

## 4. Implementează traseul cache-ului Redis prin comenzi

Comenzile au fost rulate efectiv, cu Redis 7.2.5 compilat local, fără persistență, iar sursa durabilă este o bază SQLite cu 12 Stocks **sintetice** (`make_fixture.py`, `build_values.py`, `run_transcript.sh` și `transcript.txt` sunt atașate). Fără terminal interactiv, `redis-cli` scrie un rând gol pentru o cheie absentă; în sesiunea interactivă apare `(nil)`.

```text
$ redis-cli PING
PONG
```

### 4.1 Cazul A: Stock price (`EX 20`)

```text
$ redis-cli GET price:v1:lse:SHEL
(nil)                                   # miss: rând gol în rularea neinteractivă

$ python3 build_values.py price 2026-11-30T09:46:10Z SHEL    # citește latest_price din SQLite
{"ticker":"SHEL","price":"2745.5","unit":"GBX","previous_close":"2731.0","provider_time":"2026-11-30T09:30:00Z","cached_at":"2026-11-30T09:46:10Z","schema":1}

$ redis-cli SET price:v1:lse:SHEL '{"ticker":"SHEL","price":"2745.5","unit":"GBX","previous_close":"2731.0","provider_time":"2026-11-30T09:30:00Z","cached_at":"2026-11-30T09:46:10Z","schema":1}' EX 20
OK

$ redis-cli GET price:v1:lse:SHEL
{"ticker":"SHEL","price":"2745.5","unit":"GBX","previous_close":"2731.0","provider_time":"2026-11-30T09:30:00Z","cached_at":"2026-11-30T09:46:10Z","schema":1}

$ redis-cli TTL price:v1:lse:SHEL
17                                      # rulat la 3 s după SET
```

`cached_at` (momentul scrierii în cache) și `provider_time` (momentul în care furnizorul a observat prețul) sunt câmpuri separate. Eticheta de vechime se calculează din `provider_time`: la 09:46:10 vârsta este 16 min 10 s, deci „Întârziat”.

### 4.2 Cazul B: Overview (`EX 180`)

```text
$ redis-cli GET overview:v1:lse-main:top3
(nil)                                   # miss

$ python3 build_values.py overview 2026-11-30T09:46:10Z      # citește latest_price din SQLite
{"market":"LSE_MAIN","top_n":3,"metric":"change_pct_vs_previous_close","gainers":[{"ticker":"BARC","name":"Barclays PLC","price":"287.6","unit":"GBX","previous_close":"283.0","change_pct":"1.63","provider_time":"2026-11-30T09:30:00Z"},{"ticker":"LLOY","name":"Lloyds Banking Group plc","price":"58.9","unit":"GBX","previous_close":"58.1","change_pct":"1.38","provider_time":"2026-11-30T09:30:00Z"},{"ticker":"AZN","name":"AstraZeneca plc","price":"11020.0","unit":"GBX","previous_close":"10890.0","change_pct":"1.19","provider_time":"2026-11-30T09:30:00Z"}],"losers":[{"ticker":"VOD","name":"Vodafone Group Plc","price":"71.2","unit":"GBX","previous_close":"72.6","change_pct":"-1.93","provider_time":"2026-11-30T09:30:00Z"},{"ticker":"BP.","name":"BP p.l.c.","price":"455.3","unit":"GBX","previous_close":"461.9","change_pct":"-1.43","provider_time":"2026-11-30T09:30:00Z"},{"ticker":"ULVR","name":"Unilever plc","price":"4310.0","unit":"GBX","previous_close":"4352.0","change_pct":"-0.97","provider_time":"2026-11-30T09:30:00Z"}],"oldest_provider_time":"2026-11-30T09:30:00Z","newest_provider_time":"2026-11-30T09:30:00Z","computed_at":"2026-11-30T09:46:10Z","schema":1}

$ redis-cli SET overview:v1:lse-main:top3 '{...valoarea de mai sus, neschimbată...}' EX 180
OK

$ redis-cli GET overview:v1:lse-main:top3
{...aceeași valoare, returnată identic...}

$ redis-cli TTL overview:v1:lse-main:top3
177                                     # rulat la 3 s după SET
```

În rularea efectivă comanda `SET` a primit valoarea completă, pe un singur rând; aici este prescurtată doar pentru lizibilitate (fișierul `transcript.txt` o conține integral). `GET` a returnat exact același șir. Pentru SWR, vârsta se citește din `computed_at`, nu din TTL: valoarea este proaspătă cât `computed_at` are cel mult 60 s, învechită între 60 s și 180 s, iar la 180 s Redis o șterge.

### 4.3 De ce TTL-ul Redis nu dovedește actualitatea sursei

TTL-ul numără timpul **de la scrierea în cache**, nu de la momentul în care furnizorul a observat prețul. O reîncărcare dintr-o sursă veche repornește ceasul TTL cu o valoare veche. Demonstrația rulată:

```text
$ redis-cli SET price:v1:lse:VOD '{"ticker":"VOD","price":"71.2","unit":"GBX","previous_close":"72.6","provider_time":"2026-11-30T08:55:00Z","cached_at":"2026-11-30T09:46:10Z","schema":1}' EX 20
OK
$ redis-cli TTL price:v1:lse:VOD
20
```

Redis arată 20 s rămase, dar `provider_time` este cu 51 min 10 s în urma lui `cached_at`, deci prețul este de peste 45 de minute și trebuie arătat ca „indisponibil”. De aceea eticheta se calculează la fiecare răspuns din `provider_time`, iar TTL-ul limitează doar cât timp poate întârzia cache-ul apariția unui preț mai nou.

### 4.4 Alegerea persistenței: fără persistență

```text
$ redis-cli CONFIG GET save
save
(șir gol: fără RDB)
$ redis-cli CONFIG GET appendonly
appendonly
no
```

**Alegere: nici RDB, nici AOF.** Valorile se pot reconstrui integral din replici, iar durata lor de viață este de cel mult 180 s: un instantaneu încărcat după repornire ar conține în cea mai mare parte chei deja expirate, iar cele rămase ar putea fi mai vechi decât cele din sursă. Discul ar adăuga scrieri și risc, fără câștig. Rularea efectivă după repornire:

```text
$ redis-cli DBSIZE
3
$ redis-cli SHUTDOWN NOSAVE
... repornire redis-server ...
$ redis-cli DBSIZE
0
$ redis-cli GET price:v1:lse:SHEL
(nil)                                   # cache gol după repornire
```

După repornire Redis este gol: rulările de încărcare în avans (3.3) și calea normală de miss îl reumplu, iar sursa este protejată de bugetul de citiri de rezervă. Dimensionarea din secțiunea 2 acoperă deja acest caz (cache gol, 720 RPS).

---

## Listă de verificare

- [x] Calculul instanțelor Dashboard include marja de 20% și pierderea unei instanțe: 4 instanțe.
- [x] Am ales L7 și round robin, cu motivul și limita lor.
- [x] Container View actualizat arată Load Balancer, instanțele de serviciu și instanțele bazei (lider și 3 replici). Starea necesară supraviețuiește pierderii unei instanțe.
- [x] Două cazuri de cache (Stock price, Overview), fiecare cu un contract și o secvență care arată L1, Redis și sursa durabilă.
- [x] Cheile și valorile din cache nu conțin date private ale Utilizatorului.
- [x] Secvențele arată hit-uri, miss-uri, defectarea sursei, rezultat învechit permis și reîmprospătare eșuată (Overview).
- [x] Încărcarea în avans este mărginită (101 chei), iar încărcarea incompletă și bugetul de rezervă epuizat au un rezultat explicit pentru Utilizator.
- [x] Fiecare transcriere Redis arată `GET` miss, `SET ... EX`, `GET` hit și `TTL`, cu valoare JSON și alegerea persistenței.
- [x] Am explicat de ce TTL-ul Redis nu dovedește actualitatea datelor sursei.
- [x] Diagramele Mermaid sunt verificate sintactic.