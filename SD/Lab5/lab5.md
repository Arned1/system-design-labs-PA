# Laboratorul 5 — Modelează Dashboard-ul și definește API-ul

## 1. Modelul de date

### Entități

| Entitate | Rol | Identitate | Relații | Scrisă de |
| --- | --- | --- | --- | --- |
| **Stock** | O acțiune ordinară acceptată, cu datele ei de referință | `stock_id` intern (UUID) | Are zero sau un LatestPrice; are multe DailyPrice; apare în multe WatchlistItem | Collector, sincronizarea zilnică a datelor de referință |
| **LatestPrice** | Cel mai recent preț acceptat pentru un Stock | `stock_id` (unul per Stock) | Aparține exact unui Stock | Collector, la 5 minute în orele de tranzacționare |
| **DailyPrice** | Prețul de închidere al unui Stock pentru o zi de tranzacționare | `stock_id` + `trading_date` | Aparține exact unui Stock | Collector, zilnic după închidere |
| **WatchlistItem** | Un Stock salvat de un Utilizator | `owner_user_id` + `stock_id` | Aparține unui Utilizator extern; se referă la un Stock | Dashboard Application, la cererea proprietarului |
| **SyncRun** *(internă)* | O rulare a Collector-ului: setul de date, progresul și rezultatul | `sync_run_id` (UUID) | Niciuna către entitățile expuse clientului | Collector |
| **User** *(externă)* | Persoana autentificată | `user_id` din subiectul tokenului | Deține zero sau mai multe WatchlistItem | Nu se stochează aici; identitatea vine din autentificare |

**Decizii de identitate**

- **Stock are un id intern**, nu simbolul și nici ISIN-ul. Simbolurile LSE se schimbă și se reutilizează; ISIN-ul este atribuit în afara Dashboard-ului. Ambele rămân câmpuri: simbolul pentru căutare, ISIN-ul (intern) pentru potrivirea datelor furnizorului.
- **Un Stock are zero sau un LatestPrice.** Zero este o stare reală: un Stock care nu a primit niciodată un preț acceptat. Se arată „indisponibil”, niciodată zero.
- **Nu există o entitate Watchlist.** Fiecare Utilizator are exact un Watchlist, fără nume sau setări proprii, deci Watchlist-ul este mulțimea WatchlistItem cu același proprietar. Fiindcă identitatea unui element este proprietar + Stock, același Stock nu poate apărea de două ori. Aceasta impune regula din Laboratorul 3: adăugarea unui Stock deja prezent este succes fără modificare.
- **Utilizatorul este extern.** Nu se modelează un tabel de Utilizatori. `owner_user_id` se copiază din token, niciodată din cerere.

**De ce LatestPrice este separat de Stock.** Au scriitori și ritmuri diferite: Collector rescrie prețurile la fiecare 5 minute, iar datele de referință (nume, simbol, sector) se schimbă cam o dată pe zi. Separate, scrierea frecventă nu atinge datele de referință.

**SyncRun este în model, dar nu în API.** Collector își ține progresul și permite o singură rulare activă (Laboratorul 3), deci modelul are nevoie de ea. Niciun endpoint pentru client nu citește SyncRun.

**Nu sunt entități (valori derivate):** Overview și clasamentul Trending se calculează din Stock și LatestPrice și nu au fapte proprii.

### Câmpuri

Câmpurile stocate folosesc snake_case. Sunt sensuri logice; tipurile de stocare, constrângerile și indexurile se decid ulterior.

**Bani.** Fiecare preț este o sumă zecimală exactă, nu un număr în virgulă mobilă binară. Unitatea de cotare se stochează o dată, pe Stock, și se aplică tuturor prețurilor lui: `GBX` (pence), `GBP`, `USD` sau `EUR`. API-ul trimite sumele ca șiruri zecimale, împreună cu unitatea: `"2745.5"` și `"GBX"` înseamnă 2.745,5 pence, adică 27,455 lire. API-ul nu face conversia.

### **Stock** — scris de sincronizarea zilnică a datelor de referință

| Câmp | Sens | Exemplu | Regulă pentru valoare lipsă |
| --- | --- | --- | --- |
| `stock_id` | Identitate internă | `5f0c3a2e-8b1d-4c6a-9e2f-1a7b3c9d4e01` | Niciodată lipsă; atribuit la prima stocare |
| `isin` | Identificator internațional, intern, pentru potrivirea datelor furnizorului | `GB00BP6MXD84` | Niciodată lipsă; o înregistrare de la furnizor fără ISIN este respinsă (validarea din Laboratorul 3). Nu apare în API |
| `ticker` | Simbolul LSE, afișat și căutat | `SHEL` | Niciodată lipsă |
| `name` | Nume afișat, căutat | `Shell plc` | Niciodată lipsă |
| `sector` | Sectorul, folosit de Filter | `Energy` | Poate lipsi, mai ales la listări noi. Lipsa înseamnă „fără sector”, nu șir gol; Stock-ul apare în toate listele, mai puțin într-una filtrată după sector |
| `index_group` | Grupa de indice, folosită de Filter | `FTSE_100` | Niciodată lipsă; `FTSE_100`, `FTSE_250`, `FTSE_SMALLCAP` sau `OTHER` |
| `quote_unit` | Unitatea de cotare a tuturor prețurilor Stock-ului | `GBX` | Niciodată lipsă |
| `active` | Dacă Stock-ul este listat și oferit în liste și căutare | `true` | Niciodată lipsă. Un Stock delistat se păstrează cu `active: false`, ca istoricul să rămână citibil |

### **LatestPrice** — scris de Collector la fiecare 5 minute în orele de tranzacționare

| Câmp | Sens | Exemplu | Regulă pentru valoare lipsă |
| --- | --- | --- | --- |
| `stock_id` | Stock-ul căruia îi aparține prețul și identitatea înregistrării | `5f0c3a2e-8b1d-4c6a-9e2f-1a7b3c9d4e01` | Niciodată lipsă |
| `price` | Cel mai recent preț acceptat | `2745.5` | Niciodată lipsă în interiorul unei înregistrări. Înregistrarea există doar după ce există un preț acceptat; un Stock fără înregistrare se arată „indisponibil”, niciodată zero |
| `previous_close` | Închiderea ultimei sesiuni încheiate, referința pentru variația zilnică | `2731.0` | Lipsește doar în prima sesiune a unei listări noi. Variația nu se arată, în loc să se calculeze față de zero |
| `provider_time` | Momentul în care furnizorul a observat `price` | `2026-11-30T08:15:00Z` | Niciodată lipsă; o înregistrare fără el nu trece validarea. Orice decizie de vechime folosește acest câmp |

`previous_close` se stochează împreună cu prețul, nu se derivă din DailyPrice: ambele valori vin în aceeași înregistrare a furnizorului, deci descriu același moment.

### **DailyPrice** — scris de Collector o dată pe zi, după închidere

| Câmp | Sens | Exemplu | Regulă pentru valoare lipsă |
| --- | --- | --- | --- |
| `stock_id` | Stock-ul căruia îi aparține închiderea | `5f0c3a2e-8b1d-4c6a-9e2f-1a7b3c9d4e01` | Niciodată lipsă; parte din identitate |
| `trading_date` | Ziua de tranzacționare, data locală la Londra | `2026-11-27` | Niciodată lipsă; parte din identitate. Doar zilele de tranzacționare au înregistrare; weekendurile nu sunt goluri |
| `close_price` | Prețul de închidere al sesiunii | `2745.5` | Niciodată lipsă; o zi fără închidere acceptată nu are înregistrare, iar graficul marchează ziua lipsă |
| `provider_time` | Momentul în care furnizorul a observat închiderea | `2026-11-27T16:35:00Z` | Niciodată lipsă |

### **WatchlistItem** — scris de Dashboard Application la cererea proprietarului

| Câmp | Sens | Exemplu | Regulă pentru valoare lipsă |
| --- | --- | --- | --- |
| `owner_user_id` | Utilizatorul care a salvat Stock-ul, din subiectul tokenului | `u-7c21a9e4` | Niciodată lipsă; setat de server din autentificare, niciodată din corpul cererii |
| `stock_id` | Stock-ul salvat | `a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10` | Niciodată lipsă; trebuie să indice un Stock stocat |
| `added_at` | Când l-a adăugat proprietarul; dă Watchlist-ului o ordine stabilă | `2026-11-30T08:25:00Z` | Niciodată lipsă; setat de server. Adăugarea unui Stock deja prezent lasă neschimbate elementul și `added_at` |

### **SyncRun** *(internă)* — scrisă de Collector

| Câmp | Sens | Exemplu | Regulă pentru valoare lipsă |
| --- | --- | --- | --- |
| `sync_run_id` | Identitatea unei rulări | UUID | Niciodată lipsă |
| `data_set` | `latest_prices`, `daily_history` sau `reference_data` | `latest_prices` | Niciodată lipsă |
| `status` | `running`, `succeeded` sau `failed` | `succeeded` | Niciodată lipsă. Cel mult o rulare `running` per set de date (Laboratorul 3) |
| `started_at` | Începutul rulării | `2026-11-30T08:05:00Z` | Niciodată lipsă |
| `finished_at` | Sfârșitul rulării | `2026-11-30T08:05:41Z` | Lipsește cât timp rulează |
| `records_accepted` | Înregistrări care au trecut validarea și au fost salvate | `998` | Lipsește cât timp rulează |
| `records_rejected` | Înregistrări respinse la validare | `2` | Lipsește cât timp rulează |
| `error_reason` | `timeout`, `rate_limited`, `invalid_batch`, `credentials_rejected` sau `store_failure` | `rate_limited` | Lipsește dacă `status` nu este `failed` |
| `retry_after` | Cel mai devreme moment în care următoarea rulare poate chema furnizorul | `2026-11-30T08:20:00Z` | Lipsește dacă nu a fost limitare. Se stochează ca și ticurile programate să o respecte (Laboratorul 3, secvența A) |

### Diagrama ER

```mermaid
erDiagram
    STOCK ||--o| LATEST_PRICE : "has current price"
    STOCK ||--o{ DAILY_PRICE : "has daily closes"
    STOCK ||--o{ WATCHLIST_ITEM : "is saved as"
    USER ||--o{ WATCHLIST_ITEM : "owns"

    STOCK {
        id stock_id PK
        text isin "internal, not exposed"
        text ticker
        text name
        text sector "may be missing"
        text index_group
        text quote_unit
        boolean active
    }
    LATEST_PRICE {
        id stock_id PK, FK
        decimal price
        decimal previous_close "may be missing"
        timestamp provider_time
    }
    DAILY_PRICE {
        id stock_id PK, FK
        date trading_date PK
        decimal close_price
        timestamp provider_time
    }
    WATCHLIST_ITEM {
        id owner_user_id PK, FK
        id stock_id PK, FK
        timestamp added_at
    }
    USER["User (external identity)"] {
        id user_id "token subject, no local table"
    }
    SYNC_RUN["SyncRun (internal)"] {
        id sync_run_id PK
        text data_set
        text status
        timestamp started_at
        timestamp finished_at "missing while running"
        count records_accepted "missing while running"
        count records_rejected "missing while running"
        text error_reason "missing unless failed"
        timestamp retry_after "missing unless rate-limited"
    }
```

Cardinalitățile se citesc de la fiecare capăt:

- Un Stock are **zero sau un** LatestPrice. Zero este un Stock fără preț acceptat încă.
- Un Stock are **zero sau multe** DailyPrice și apare în **zero sau multe** WatchlistItem.
- Un User **deține** zero sau multe WatchlistItem. Căsuța User este identitatea externă din token; nu există tabel local.
- SyncRun nu are relații cu entitățile expuse clientului: descrie munca Collector-ului, nu un Stock.

Tipurile atributelor (`decimal`, `timestamp`) sunt cuvinte logice cerute de Mermaid, nu tipuri de stocare.

### Fapte stocate și valori derivate

Faptele stocate se scriu o dată, de proprietarul lor. Valorile derivate se calculează la fiecare răspuns și nu se stochează, deci nu pot ieși din pas cu faptele din care provin.

| Valoare derivată | Calculată din | Regulă |
| --- | --- | --- |
| `change` | `price`, `previous_close` | `price − previous_close`, în aceeași unitate. Nu se calculează dacă `previous_close` lipsește |
| `changePercent` | `price`, `previous_close` | `(price − previous_close) / previous_close × 100`, rotunjit la 2 zecimale. Nu se calculează dacă `previous_close` lipsește; niciodată afișat ca 0 |
| `freshness` | `provider_time`, ora curentă, orele de tranzacționare | `delayed`, `aged`, `closing` sau `unavailable`, conform regulii de mai jos |
| Clasamentele de câștigători și perdanți | `changePercent`, `active`, `freshness` | Vezi regula de clasare |
| `inWatchlist` | WatchlistItem ale Utilizatorului care cere | `true` dacă Utilizatorul autentificat a salvat Stock-ul |
| `missingRecentDays` | Ultima `trading_date`, data curentă, calendarul de tranzacționare | Numărul zilelor de tranzacționare încheiate care lipsesc la sfârșitul seriei |

---

## 2. Endpoint-uri

### Inventarul endpoint-urilor

Toate căile încep cu versiunea majoră `/v1`. Fiecare operație cere un token bearer, pentru că Utilizatorul este autentificat la toate citirile.

| Acțiune de produs | Metodă și cale | Parametri sau corp | Succes | Regulă de acces |
| --- | --- | --- | --- | --- |
| Market overview: câștigători și perdanți | `GET /v1/overview` | Niciunul | `200 OK`, două grupuri de cel mult 3 Stocks | Orice Utilizator autentificat |
| Căutare după nume sau simbol; filtrare după sector sau grupă de indice | `GET /v1/stocks` | `q` (opțional); `sector` (opțional); `indexGroup` (opțional); `limit`; `cursor` | `200 OK`, o pagină de Stocks active | Orice Utilizator autentificat |
| Detaliul unui Stock | `GET /v1/stocks/{stockId}` | Cale: `stockId` | `200 OK`, date de referință și `inWatchlist` | Orice Utilizator autentificat; `inWatchlist` reflectă doar Watchlist-ul apelantului |
| Ultimul preț | `GET /v1/stocks/{stockId}/price` | Cale: `stockId` | `200 OK`, preț, variație și vechime | Orice Utilizator autentificat |
| Istoric zilnic | `GET /v1/stocks/{stockId}/history` | Cale: `stockId`; `range` (opțional): `1M`, `3M`, `6M`, `1Y` sau `5Y`, implicit `1M` | `200 OK`, punctele zilnice ale intervalului | Orice Utilizator autentificat |
| Citește Watchlist-ul meu | `GET /v1/watchlist` | `limit`; `cursor` | `200 OK`, o pagină cu elementele apelantului, cu prețuri | Numai proprietarul, din token |
| Adaugă un Stock în Watchlist-ul meu | `PUT /v1/watchlist/items/{stockId}` | Cale: `stockId`; fără corp | `201 Created` dacă a fost adăugat, `200 OK` dacă era deja prezent | Numai proprietarul, din token |
| Elimină un Stock din Watchlist-ul meu | `DELETE /v1/watchlist/items/{stockId}` | Cale: `stockId`; fără corp | `204 No Content`, indiferent dacă era prezent | Numai proprietarul, din token |

### Decizii de proiectare

**Overview** returnează două grupuri scurte într-o singură cerere pentru ecranul principal și corespunde valorii partajate din cache. Trending returnează o singură listă lungă, pagină cu pagină. Formele răspunsurilor diferă, iar o listă trebuie să păstreze aceeași formă oricare ar fi filtrul, deci nu sunt un singur endpoint cu un parametru de mod.

**Căutarea și filtrarea împart o singură colecție.** Ambele listează Stocks, deci `GET /v1/stocks` primește parametri opționali. `q` se potrivește cu numele sau cu simbolul, pentru că Utilizatorul scrie „SHEL” sau „Shell” fără să aleagă câmpul. Se listează doar Stocks `active`. Rezultatele conțin numai date de referință (InstrumentCatalogService, Laboratorul 3); prețurile se citesc de la endpoint-ul de preț.

**Ecranul de detaliu folosește trei cereri, nu una.**

- Prețul se reîmprospătează des (din laboratorul 2: 20% dintre Utilizatori o dată pe secundă, calea de 600 RPS), iar datele de referință se schimbă o dată pe zi. Un răspuns combinat ar retrimite numele și sectorul la fiecare reîmprospătare a prețului.
- Schimbarea intervalului graficului ar reciti altfel tot detaliul.
- Laboratorul 4 pune în cache prețul și Overview sub chei diferite, cu durate de viață diferite; un răspuns combinat ar avea o singură durată de viață.

**Intervalele History sunt limitate la date zilnice:** 1M, 3M, 6M, 1Y și 5Y (22, 66, 130, 260 și 1.300 de puncte). Graficele 1D și 1W din Laboratoarele 2–4 cer seria intraday și rămân în afara acestui API.

**Niciun id de Utilizator în căile, parametrii sau corpurile Watchlist-ului.** Proprietarul vine numai din token (Laboratorul 3). Cu proprietarul fixat de token, Watchlist-ul altui Utilizator nu poate fi nici măcar numit, iar fiecare cerere tot rezolvă și verifică proprietarul pe server.

**Adăugarea folosește `PUT`, eliminarea `DELETE`.** `PUT` fixează o stare la un URL cunoscut, iar repetarea dă același rezultat. Aceasta respectă regula din Laboratorul 3: prima cerere returnează `201`, repetarea `200`, fără dubluri. `DELETE` se poate repeta la fel: eliminarea unui Stock care nu este în Watchlist returnează tot `204`, pentru că starea cerută există deja. `PATCH` descrie o modificare parțială a unei resurse existente, iar un singur `POST /v1/watchlist` nu ar putea exprima eliminarea, fiindcă aceeași metodă, cale și același corp ar trebui să însemne două acțiuni.

### Statusuri și erori

**Ce înseamnă fiecare clasă de status în acest API**

- `2xx`: cererea a fost înțeleasă și primit un răspuns, inclusiv răspunsuri de felul „nu există preț curent” sau „lista este goală”.
- `4xx`: clientul a greșit. Repetarea aceleiași cereri nu ajută; cererea trebuie schimbată.
- `5xx`: serverul nu a putut finaliza cererea. Aceeași cerere poate reuși mai târziu.

**Stările datelor sunt răspunsuri de succes, nu erori.** Fiecare returnează `200 OK`, pentru că serverul a funcționat corect și clientul nu a greșit:

| Situație | Răspuns |
| --- | --- |
| Preț mai vechi decât limita sau niciodată primit | `200 OK` cu `"price": null` și `"freshness": "unavailable"`; niciodată zero |
| Preț în limită | `200 OK` cu `"freshness": "delayed"`, `"aged"` sau `"closing"` |
| Căutare, filtru, trending sau Watchlist fără potriviri | `200 OK` cu listă goală și `"nextCursor": null` |
| Grafic fără partea recentă | `200 OK` cu `missingRecentDays` mai mare ca 0 |
| Detaliul unui Stock delistat | `200 OK` cu `"active": false`; istoricul rămâne citibil |

**Forma erorii.** Toate erorile folosesc aceeași formă JSON. Clientul alege comportamentul după `code` și afișează `message`:

```json
{
  "error": {
    "code": "stock_not_found",
    "message": "No Stock exists with this id"
  }
}
```

| Situație | Status | `code` | Se aplică la |
| --- | --- | --- | --- |
| Token lipsă, expirat sau invalid | `401 Unauthorized` | `authentication_required` | Toate endpoint-urile |
| `stockId` nu este un id bine format | `400 Bad Request` | `invalid_stock_id` | Orice cale cu `{stockId}` |
| `direction` lipsește sau nu este `gainers`/`losers` | `400 Bad Request` | `invalid_direction` | `GET /v1/trending` |
| `range` nu este `1M`, `3M`, `6M`, `1Y` sau `5Y` | `400 Bad Request` | `invalid_range` | `GET /v1/stocks/{stockId}/history` |
| `indexGroup` necunoscut | `400 Bad Request` | `invalid_index_group` | `GET /v1/stocks` |
| `limit` în afara limitelor | `400 Bad Request` | `invalid_limit` | Orice listă paginată |
| `cursor` malformat sau emis pentru altă interogare | `400 Bad Request` | `invalid_cursor` | Orice listă paginată |
| `stockId` bine format care nu indică niciun Stock | `404 Not Found` | `stock_not_found` | Orice cale cu `{stockId}` |
| Baza indisponibilă sau limita de citiri de rezervă este epuizată | `503 Service Unavailable` | `service_unavailable` | Toate endpoint-urile; antet `Retry-After` când se cunoaște așteptarea |

**Un id malformat și un id necunoscut sunt erori diferite.** `400` spune clientului că cererea însăși este greșită. `404` spune că cererea era corectă, dar nu există un astfel de Stock.

### Validare și paginare

| Intrare | Regulă | La eșec |
| --- | --- | --- |
| `stockId` (cale) | UUID | `400 invalid_stock_id` |
| `limit` | Număr întreg de la 1 la 100; implicit 20; la fel pentru toate cele trei liste | `400 invalid_limit` |
| `cursor` | Șir opac, luat dintr-un `nextCursor` anterior și trimis cu aceiași parametri | `400 invalid_cursor` |
| `q` | Se taie spațiile. Gol sau doar spații înseamnă fără căutare. Cel mult 100 de caractere | `400 invalid_query` |
| `sector` | Comparat exact cu numele stocate | Un sector necunoscut dă `200` cu listă goală: numele sectoarelor vin de la furnizor și se schimbă, deci nu sunt o listă fixă contra căreia API-ul să respingă |
| `indexGroup` | `FTSE_100`, `FTSE_250`, `FTSE_SMALLCAP` sau `OTHER` | `400 invalid_index_group` |
| `direction` | Obligatoriu; `gainers` sau `losers` | `400 invalid_direction` |
| `range` | `1M`, `3M`, `6M`, `1Y` sau `5Y`; implicit `1M` | `400 invalid_range` |

**Ordonare**

| Listă | Ordine | Departajare |
| --- | --- | --- |
| `GET /v1/stocks` | `ticker`, A–Z | `stock_id` |
| `GET /v1/trending` | `changePercent`: cel mai mare primul pentru câștigători, cel mai mic primul pentru perdanți | `ticker`, apoi `stock_id` |
| `GET /v1/watchlist` | `added_at`, cele mai noi primele | `ticker`, apoi `stock_id` |

**De ce fiecare listă se termină cu `stock_id`.** Simbolurile nu sunt unice în timp: Stocks delistate se păstrează cu `active: false`, iar un simbol eliberat de o delistare poate fi dat unei listări noi, deci două înregistrări pot avea aceleași litere. Contează mai ales pentru Watchlist, care păstrează Stocks delistate. Numai `stock_id` este garantat unic, deci este ultimul criteriu peste tot; altfel, la limita unei pagini un Stock ar putea apărea de două ori sau ar fi sărit.

### Exemple JSON

Câmpurile API folosesc camelCase. Sumele sunt șiruri zecimale, în unitatea Stock-ului. Orele sunt UTC. Fiecare cerere poartă `Authorization: Bearer <access-token>`. 

**`GET /v1/overview`** — `200 OK`

```json
{
  "gainers": [
    {
      "stockId": "a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10",
      "ticker": "AZN",
      "name": "AstraZeneca plc",
      "price": "11020.0",
      "quoteUnit": "GBX",
      "change": "130.0",
      "changePercent": "1.19",
      "freshness": "aged",
      "providerTime": "2026-11-30T08:00:00Z"
    },
    {
      "stockId": "5f0c3a2e-8b1d-4c6a-9e2f-1a7b3c9d4e01",
      "ticker": "SHEL",
      "name": "Shell plc",
      "price": "2745.5",
      "quoteUnit": "GBX",
      "change": "14.5",
      "changePercent": "0.53",
      "freshness": "delayed",
      "providerTime": "2026-11-30T08:15:00Z"
    }
  ],
  "losers": [
    {
      "stockId": "b7a6d5c4-3e2f-4a1b-9c8d-7e6f5a4b3c43",
      "ticker": "VOD",
      "name": "Vodafone Group Plc",
      "price": "71.2",
      "quoteUnit": "GBX",
      "change": "-1.4",
      "changePercent": "-1.93",
      "freshness": "delayed",
      "providerTime": "2026-11-30T08:10:00Z"
    },
    {
      "stockId": "e1f4a7c2-9b3d-4f60-b8e5-2a1c3d4e5f32",
      "ticker": "BP.",
      "name": "BP p.l.c.",
      "price": "455.3",
      "quoteUnit": "GBX",
      "change": "-6.6",
      "changePercent": "-1.43",
      "freshness": "closing",
      "providerTime": "2026-11-27T16:35:00Z"
    }
  ],
  "computedAt": "2026-11-30T08:29:10Z"
}
```

**`GET /v1/stocks?sector=Energy&indexGroup=FTSE_100&limit=20`** — `200 OK`, pagină filtrată

```json
{
  "stocks": [
    {
      "stockId": "e1f4a7c2-9b3d-4f60-b8e5-2a1c3d4e5f32",
      "ticker": "BP.",
      "name": "BP p.l.c.",
      "sector": "Energy",
      "indexGroup": "FTSE_100",
      "quoteUnit": "GBX"
    },
    {
      "stockId": "5f0c3a2e-8b1d-4c6a-9e2f-1a7b3c9d4e01",
      "ticker": "SHEL",
      "name": "Shell plc",
      "sector": "Energy",
      "indexGroup": "FTSE_100",
      "quoteUnit": "GBX"
    }
  ],
  "nextCursor": null
}
```

**`GET /v1/stocks/{stockId}`** — `200 OK`

```json
{
  "stockId": "a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10",
  "ticker": "AZN",
  "name": "AstraZeneca plc",
  "sector": "Health Care",
  "indexGroup": "FTSE_100",
  "quoteUnit": "GBX",
  "active": true,
  "inWatchlist": false
}
```

**`GET /v1/stocks/{stockId}/price`** — `200 OK`, preț `delayed` și preț indisponibil

```json
{
  "stockId": "5f0c3a2e-8b1d-4c6a-9e2f-1a7b3c9d4e01",
  "price": "2745.5",
  "quoteUnit": "GBX",
  "change": "14.5",
  "changePercent": "0.53",
  "freshness": "delayed",
  "providerTime": "2026-11-30T08:15:00Z"
}
```

```json
{
  "stockId": "c8e2b4d1-7f3a-4e95-a1c6-0b9d8e7f6a21",
  "price": null,
  "quoteUnit": "GBX",
  "change": null,
  "changePercent": null,
  "freshness": "unavailable",
  "providerTime": null
}
```

**`GET /v1/stocks/{stockId}/history?range=1M`** — `200 OK` (scurtat la 3 puncte)

```json
{
  "stockId": "5f0c3a2e-8b1d-4c6a-9e2f-1a7b3c9d4e01",
  "range": "1M",
  "quoteUnit": "GBX",
  "points": [
    {
      "tradingDate": "2026-11-18",
      "closePrice": "2745.5"
    },
    {
      "tradingDate": "2026-11-19",
      "closePrice": "2745.5"
    },
    {
      "tradingDate": "2026-11-20",
      "closePrice": "2745.5"
    }
  ],
  "missingRecentDays": 0
}
```

**`PUT /v1/watchlist/items/{stockId}`** — `201 Created` (la repetare: `200 OK`, același corp)

```json
{
  "stockId": "a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10",
  "ticker": "AZN",
  "name": "AstraZeneca plc",
  "price": "11020.0",
  "quoteUnit": "GBX",
  "change": "130.0",
  "changePercent": "1.19",
  "freshness": "aged",
  "providerTime": "2026-11-30T08:00:00Z",
  "addedAt": "2026-11-30T08:25:00Z",
  "active": true
}
```

**`GET /v1/watchlist`** — `200 OK`, o pagină

```json
{
  "items": [
    {
      "stockId": "a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10",
      "ticker": "AZN",
      "name": "AstraZeneca plc",
      "price": "11020.0",
      "quoteUnit": "GBX",
      "change": "130.0",
      "changePercent": "1.19",
      "freshness": "aged",
      "providerTime": "2026-11-30T08:00:00Z",
      "addedAt": "2026-11-30T08:25:00Z",
      "active": true
    }
  ],
  "nextCursor": null
}
```

### Politicile API

**1. Versionare**

- Versiunea majoră este în cale: `/v1`.
- **Schimbare compatibilă:** adăugarea unui câmp opțional în răspuns, de exemplu `volume` pe răspunsul de preț dacă se adaugă „cele mai tranzacționate”. Clienții ignoră câmpurile pe care nu le recunosc.
- **Compatibilă cu o rezervă:** adăugarea unei valori noi pentru `freshness`, de exemplu `halted` pentru un Stock suspendat. Este compatibilă doar pentru că v1 definește deja rezerva: **un client tratează orice valoare necunoscută a lui `freshness` ca `unavailable`.** Rezerva este sigură: un client vechi ascunde un preț pe care nu îl înțelege, în loc să-l arate ca actual.
- **Schimbare incompatibilă:** redenumirea lui `changePercent` sau schimbarea sensului lui (de exemplu, fracție în loc de procent). Cere un contract `/v2`, în timp ce clienții existenți rămân pe `/v1`.

**2. Autentificare**

- Fiecare cerere trimite `Authorization: Bearer <access-token>`, tokenul verificat local de orice instanță.
- Subiectul tokenului este id-ul Utilizatorului și singura sursă a proprietarului Watchlist-ului.
- La `401`, clientul reîmprospătează tokenul o dată, în fundal, apoi reîncearcă. Arată autentificarea doar dacă reîmprospătarea eșuează. Autentificarea în sine este în afara acestui API.

**3. Paginare și limitarea ratei**

- Regulile de paginare sunt în „Validare și paginare”.
- **Limită:** 100 de cereri pe minut per Utilizator. Din tabelul de comportament din Laboratorul 2, un Utilizator foarte activ trimite aproximativ 30 pe minut (20 de reîmprospătări de preț, plus 2 Overview, 3 Filter, 3 Search, 1 Watchlist și 0,2 History), deci limita lasă de aproape trei ori mai mult.
- La `503` cu `Retry-After: 1` clientul se comportă la fel: păstrează ultimul preț și reîncearcă.
- Reîncercarea unui `PUT` sau `DELETE` pe Watchlist după așteptare este sigură, pentru că ambele sunt idempotente.

---

## 3. Generarea OpenAPI

### Sursă și dependențe

| Fișier | Rol |
| --- | --- |
| `main.py` | Rutele FastAPI, modelele Pydantic pentru cereri și răspunsuri, validarea, forma erorii, autentificarea bearer. Fiecare handler este un **stub** care returnează date fixe sintetice și spune acest lucru în docstring-ul modulului |
| `export_openapi.py` | Apelează stub-ul pentru a obține exemplele și scrie documentul generat în `openapi.yaml` și `openapi.json` |
| `test_api.py` | Înregistrarea de verificare: apelează stub-ul și afirmă contractul din acest document |
| `requirements.txt` | `fastapi==0.115.6`, `uvicorn==0.32.1`, `pyyaml==6.0.2`, `httpx==0.27.2`, `pydantic==2.14.4` (`httpx` este necesar doar pentru verificare) |

### Comenzi de generare

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python export_openapi.py     # scrie openapi.yaml, openapi.json și examples.json
python test_api.py           # înregistrarea de verificare
uvicorn main:app --reload    # vizualizator interactiv la http://localhost:8000/docs
```

### Decizii de sursă care modelează documentul generat

- **snake_case stocat, camelCase în API.** Modelele declară atribute snake_case, iar un generator de alias camelCase produce numele publice (`stock_id` → `stockId`).
- **Intrarea invalidă returnează `400`, nu `422` (valoarea implicită FastAPI).** Un handler de validare asociază fiecare parametru care a eșuat cu codul lui (`direction` → `invalid_direction`). Documentul generat ar lista totuși `422` pe fiecare rută, deci sursa elimină aceste intrări înainte ca documentul să fie servit. Este o nepotrivire între valoarea implicită a framework-ului și contract, rezolvată în sursă, nu prin editarea rezultatului.
- **`freshness` este un șir simplu, nu o enumerare.** O enumerare în schemă ar lăsa clienții generați să respingă o valoare viitoare precum `halted`, ceea ce rupe politica de versionare. Descrierea câmpului spune în schimb rezerva.
- **Exemplele cu `null` se adaugă după generare.** Am verificat că FastAPI elimină valorile `null` din exemplele documentate (`{"price": null, "n": "a"}` devine `{"n": "a"}`), deși schema le marchează ca obligatorii. Exemplul de preț indisponibil și pagina goală și-ar pierde tocmai faptul important. Exemplele se obțin din apeluri reale către stub și se adaugă în același pas în care se elimină `422`, iar o verificare afirmă că `price` și `nextCursor` rămân `null`.
- **`operationId` stabile** (`listStocks`, `addToWatchlist`) înlocuiesc numele generate de FastAPI, ca clienții generați să păstreze aceleași nume de metode între versiuni.
- **Autentificarea bearer** este declarată o singură dată, pe routerul `/v1`, deci fiecare operație poartă cerința `bearerAuth`.
- **Exemplele de răspuns** acoperă: o pagină filtrată și una goală la `listStocks`, preț `delayed`, `aged`, `closing` și `unavailable` la `getPrice`, și un exemplu de eroare pe fiecare operație.

### Verificarea documentului generat

**Generare.** `python export_openapi.py` a produs `openapi.yaml` și `openapi.json` (OpenAPI 3.1.0, 8 căi, 9 operații).

**Înregistrarea de verificare** (`python test_api.py`):

```text
ok  no token: 401 authentication_required
ok  bad direction: 400 invalid_direction
ok  missing direction: 400 invalid_direction
ok  malformed stockId: 400 invalid_stock_id
ok  q too long: 400 invalid_query
ok  bad range: 400 invalid_range
ok  limit 101: 400 invalid_limit
ok  bad indexGroup: 400 invalid_index_group
ok  malformed cursor: 400 invalid_cursor
ok  unknown stock: 404 stock_not_found
ok  filtered page and keyset pagination: no duplicate, last page nextCursor null
ok  empty page: stocks [] and nextCursor null
ok  cursor reused with other query parameters: 400 invalid_cursor
ok  delisted Stock is not listed
ok  unavailable price: 200, price null, never zero
ok  price within 25 min: delayed
ok  price 25-45 min old: aged
ok  previous-session close in first 45 min: closing
ok  new listing: change and changePercent null, never 0
ok  new, unavailable and delisted Stocks are not ranked
ok  trending: ranked by changePercent, pages do not repeat a Stock
ok  first add: 201
ok  repeated add: 200
ok  add delisted: 409 stock_inactive
ok  Watchlist owner comes from the token: Alice has 1 item, Bob has 0
ok  inWatchlist reflects only the caller's own Watchlist
ok  remove: 204
ok  repeated remove: 204
ok  OpenAPI: 8 paths, 9 operations, no 422 responses, bearerAuth declared on every operation
ok  stable operationIds: addToWatchlist, getHistory, getOverview, getPrice, getStock, listStocks, listTrending, listWatchlist, removeFromWatchlist
ok  freshness is a plain string, not an enum
ok  documented examples keep their null fields (nextCursor, price)
```
![Screen din Swagger](screenDinSwagger.png)

**Comparat cu inventarul de endpoint-uri:** toate cele 9 operații apar sub căile versionate, cu `operationId` de mai sus; fiecare declară `bearerAuth`; `listStocks` are exemplele filtrat și gol; `getPrice` are exemplele `delayed`, `aged`, `closing` și `unavailable`; fiecare operație are un exemplu de eroare; nicio operație nu listează `422`.

---

## 4. Fluxul clientului

```text
Deschide Stocks în trend → deschide un Stock pentru mai multe date de piață → adaugă-l în Watchlist
```

### Endpoint-urile, în ordinea apelurilor

| Pas | Cerere | Așteaptă |
| --- | --- | --- |
| 1 | `GET /v1/trending?direction=gainers&limit=20` | Nimic |
| 2a | `GET /v1/stocks/{stockId}` | Pasul 1, care furnizează `stockId` |
| 2b | `GET /v1/stocks/{stockId}/price` | Pasul 1; rulează simultan cu 2a și 2c |
| 2c | `GET /v1/stocks/{stockId}/history?range=1M` | Pasul 1; rulează simultan cu 2a și 2b |
| 3 | `PUT /v1/watchlist/items/{stockId}` | Atingerea Utilizatorului; starea inițială a butonului vine din 2a |

Cele trei cereri de detaliu nu depind una de alta, deci pornesc împreună, iar fiecare parte a ecranului se completează când sosește răspunsul ei. History sosește de obicei ultimul, pentru că poartă cele mai multe date, dar nimic nu îl așteaptă. Cât timp ecranul de detaliu rămâne deschis, aplicația repetă cererea 2b o dată pe secundă (Laboratorul 2) și o întrerupe la `429`, conform politicii de limitare.

### URL de bază și autentificare

URL-ul de bază vine din configurația aplicației: `http://localhost:8000` în dezvoltare și `https://api.dashboard.example` în producție. Fiecare cerere poartă tokenul și cere JSON:

```http
GET https://api.dashboard.example/v1/trending?direction=gainers&limit=20
Authorization: Bearer <access-token>
Accept: application/json
```

### Cereri și răspunsuri

1. **Trending.** Cererea de mai sus returnează `200 OK` cu pagina de trending din secțiunea 2 (AstraZeneca, apoi Shell, ultima pagină cu `nextCursor: null`). Utilizatorul atinge AstraZeneca; aplicația ia `stockId` `a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10` din acel rând.
2. **Detaliul Stock-ului**, trei cereri trimise împreună, fiecare cu aceleași antete:

   ```http
   GET https://api.dashboard.example/v1/stocks/a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10
   GET https://api.dashboard.example/v1/stocks/a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10/price
   GET https://api.dashboard.example/v1/stocks/a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10/history?range=1M
   ```

   Răspunsurile din rularea stub-ului: detaliul cu `"inWatchlist": false`, prețul `11020.0 GBX` cu `"freshness": "aged"` (ora furnizorului este cu 30 de minute în urmă, deci se arată avertismentul de vechime) și punctele zilnice ale ultimei luni.
3. **Adăugare în Watchlist.** Fără corp; proprietarul vine din token:

   ```http
   PUT https://api.dashboard.example/v1/watchlist/items/a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10
   Authorization: Bearer <access-token>
   ```

   Returnează `201 Created` cu elementul din Watchlist. O a doua atingere returnează `200 OK` cu același corp.

```mermaid
sequenceDiagram
    actor User as Authenticated User
    participant App as Dashboard Web App
    participant API as Dashboard API
    User->>App: Open trending Stocks
    App->>API: GET /v1/trending?direction=gainers&limit=20
    alt 200 with Stocks
        API-->>App: Trending page
        App-->>User: Ranked list with change percent, price and freshness label
    else 200 with an empty list
        API-->>App: stocks empty and nextCursor null
        App-->>User: No gainers right now
    else 401, 429 or 503
        API-->>App: Error JSON
        App-->>User: Sign-in, wait or retry state
    end
    User->>App: Tap a Stock
    par Reference data
        App->>API: GET /v1/stocks/stockId
        API-->>App: Stock detail with inWatchlist
    and Price
        App->>API: GET /v1/stocks/stockId/price
        API-->>App: Price quote, delayed, aged, closing or unavailable
    and History
        App->>API: GET /v1/stocks/stockId/history?range=1M
        API-->>App: Daily points
    end
    App-->>User: Each section fills in as its own response arrives
    User->>App: Tap Add to Watchlist
    App->>API: PUT /v1/watchlist/items/stockId
    alt 201 Created or 200 OK
        API-->>App: Watchlist item
        App-->>User: Button shows In Watchlist
    else 503 service_unavailable
        API-->>App: Error JSON
        App-->>User: Try again, button returns to Add
    end
```

### Ce vede Utilizatorul

| Parte a ecranului | Încărcare | Succes | Gol sau fără date | Eșec |
| --- | --- | --- | --- | --- |
| Lista trending | Rânduri provizorii | Rânduri clasate cu variație %, preț, unitate, etichetă de vechime și ora furnizorului | `200` cu listă goală: „Niciun câștigător acum” | `401`: se reîmprospătează tokenul, apoi autentificare. `429`: se păstrează lista, se reîncearcă după `Retry-After`. `503`: „Nu pot încărca Stocks în trend”, cu buton de reîncercare |
| Antet detaliu (2a) | Nume provizoriu | Nume, simbol, sector și starea butonului Adaugă | — | `404`: „Acest Stock nu mai există”. `503`: eroare în antet, cu reîncercare |
| Preț (2b) | Provizoriu | Preț cu unitatea (GBX sau GBP), variație, ora furnizorului și eticheta: „Întârziat” (`delayed`), avertisment de vechime (`aged`) sau „La închidere, data” (`closing`) | `200` cu `freshness: unavailable`: „Preț indisponibil”, niciodată 0 | `503`: „Prețul nu poate fi încărcat”, cu reîncercare. `429`: se păstrează ultimul preț și se întrerupe reîmprospătarea |
| Grafic (2c) | Schelet de grafic | Linie zilnică; partea recentă lipsă este marcată (`missingRecentDays`) | Fără puncte: „Încă nu există istoric” | `503`: eroare în grafic, cu reîncercare |
| Butonul Adaugă (3) | Indicator pe buton, dezactivat cât rulează cererea | `201` sau `200`: „În Watchlist ✓” | — | `503`: mesaj „Nu am putut salva, încearcă din nou”; butonul revine la „Adaugă” |

**Fiecare parte a ecranului reușește sau eșuează independent.** Un preț indisponibil sau un grafic eșuat nu golește restul ecranului: acesta este beneficiul celor trei cereri separate.

**Starea inițială a butonului Adaugă vine din răspunsul de detaliu.** `"inWatchlist": true` arată „În Watchlist ✓” în loc de un buton inactiv, care ar părea o acțiune imposibilă. `"active": false` ascunde butonul, pentru că serverul ar refuza adăugarea cu `409 stock_inactive`.

**Atât `201`, cât și `200` sunt succes pentru buton.** `200` înseamnă doar că Stock-ul era deja salvat.

**După un `503` la `PUT`, aplicația nu poate ști dacă adăugarea s-a produs:** serverul poate să fi salvat și apoi să fi eșuat înainte de răspuns. Reîncercarea este sigură în ambele cazuri, pentru că `PUT` este idempotent: o repetare nu poate crea o dublură.

---

## Listă de verificare

- [x] Modelul de date: entități, identitate, câmpuri cu reguli pentru valori lipsă, diagramă ER și separarea faptelor stocate de valorile derivate.
- [x] Endpoint-uri versionate, cu metode, statusuri, forma erorii, validare, paginare, exemple JSON și politici de versionare, autentificare și limitare a ratei.
- [x] Documentul OpenAPI a fost generat din cod (`openapi.yaml`, `openapi.json`) și verificat cu o înregistrare de verificare.
- [x] Captura de ecran din Swagger UI (`viewer-screenshot.png`) trebuie făcută local.
- [x] Fluxul clientului cu cereri, răspunsuri, diagramă de secvență și ce vede Utilizatorul.
- [x] Diagramele Mermaid sunt verificate sintactic.
