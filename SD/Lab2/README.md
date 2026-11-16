# Laboratorul 2 — Cuantificarea citirilor Dashboard-ului

*Personal Investment Dashboard · bursa de referință: London Stock Exchange (LSE)*

## Punct de plecare


- Utilizatorul autentificat este actorul uman direct, iar **Market Data Provider** este sistemul extern.
- Versiunea 1 are șase citiri: **Overview, Filter, Stock price, History, Watchlist, Search**.
- Prețurile vin cu aproximativ 15 minute întârziere și se afișează cu ora furnizorului. Un preț lipsă este „indisponibil”, nu zero.
- Un Utilizator nu poate citi și nu poate modifica Watchlist-ul altui Utilizator.


Alegerile făcute pentru acest laborator:

| Parametru | Alegere | Motiv |
| --- | --- | --- |
| Bursa | London Stock Exchange (LSE), Main Market | un singur calendar și un singur fus orar (Europe/London) |
| Orele de tranzacționare ale Dashboard-ului | **08:00–16:50**, ora Londrei = 8 h 50 min = 530 min/zi | sesiunea continuă 08:00–16:30, licitația de închidere 16:30–16:35 și cele 15 minute de întârziere până când ultimul preț ajunge în Dashboard |
| Zile de tranzacționare în 30 de zile | **22** | 30 de zile calendaristice conțin 21 sau 22 de zile de luni până vineri, în funcție de ziua de start |

## 1. Cerințe de calitate

Fiecare cerință are forma *condiție de funcționare + măsură + țintă*. Un rezultat „indisponibil” sau o eroare **nu** este o citire finalizată corect: poate respecta ținta de latență, dar încalcă disponibilitatea și consistența.

### 1.1 Latența citirilor

**Ce se măsoară.** Latența observată de client: de la trimiterea cererii de către browser până când rezultatul corect este utilizabil pe ecran. Separat se înregistrează și durata din interiorul Dashboard-ului, ca să se vadă cât este rețea și randare și cât este munca sistemului. Percentilele se calculează doar pe citirile cu rezultat corect. O citire care depășește limita de oprire se întrerupe și se afișează „indisponibil”; ea se numără la disponibilitate, nu la latență.

**Condiția de operare.** Deschiderea pieței, la cel mult 1.030 RPS (nivelul de proiectare, secțiunea 3).

| Citire | p50 | p95 | Cutoff | De ce |
| --- | --- | --- | --- | --- |
| Stock price | ≤ 250 ms | ≤ 800 ms | 2 s | trebuie să „pară imediat”; este cerută o dată pe secundă, deci un răspuns de peste 1 s ar rămâne în urma următoarei cereri |
| Search | ≤ 400 ms | ≤ 1,2 s | 2 s | Utilizatorul tastează și așteaptă sugestii; peste \~1 s pare blocat |
| Filter | ≤ 500 ms | ≤ 1,5 s | 3 s | filtrul se schimbă de 3 ori pe minut, deci rezultatele se compară rapid |
| Watchlist | ≤ 600 ms | ≤ 1,5 s | 3 s | lista este mică, dar conține prețuri pentru mai multe Stocks |
| History | ≤ 1 s | ≤ 3 s | 5 s | răspunsul este o serie de puncte: 1D are 102 puncte, 5Y are 1.300; cazul scump rămâne în coadă, nu în mediană |

Exemplu de cerință completă:

> La deschiderea pieței, la cel mult 1.030 RPS de citire (3.000 de Utilizatori concurenți), latența Stock price observată de client trebuie să fie p50 ≤ 250 ms și p95 ≤ 800 ms. O citire care nu a revenit în 2 s se afișează ca „Preț indisponibil”, nu rămâne în încărcare.

### 1.2 Disponibilitate bazată pe timpul de funcționare

**Când este Dashboard-ul utilizabil.** Timpul se împarte în minute. Un minut este **utilizabil** dacă sunt îndeplinite toate condițiile:

1. cel puțin 95% dintre citirile valide din acel minut returnează un rezultat corect (date în limita de vechime sau corect etichetate) înainte de cutoff-ul citirii respective;
2. în orele de tranzacționare, cel puțin 90% dintre Stocks active au un preț cu vechime ≤ 45 de minute;
3. un Utilizator autentificat își poate citi propriul Watchlist.

**Ferestrele de măsurare** (ora Londrei; 22 de zile de tranzacționare într-un interval de 30 de zile = 43.200 min):

| Fereastră | Calcul | Timp măsurat |
| --- | --- | --- |
| Ore de tranzacționare | 22 × 530 min | 11.660 min (≈ 194 h 20 min) |
| Restul timpului (seri, nopți, weekenduri) | 43.200 − 11.660 | 31.540 min (≈ 525 h 40 min) |

**Ținte și bugete de indisponibilitate:**

| Fereastră | Țintă | Calcul | Buget în 30 de zile |
| --- | --- | --- | --- |
| Ore de tranzacționare | **97%** | 11.660 × 0,03 = 349,8 min | **5 h 49 min 48 s** (≈ 15,9 min pe zi de tranzacționare) |
| Restul timpului | **95%** | 31.540 × 0,05 = 1.577 min | **26 h 17 min** |

> În fiecare interval de 30 de zile, Dashboard-ul trebuie să fie utilizabil cel puțin 97% din timpul măsurat al orelor de tranzacționare și cel puțin 95% din timpul măsurat al restului timpului. Cele două ferestre se raportează separat: 5 ore de indisponibilitate într-o sâmbătă nu consumă bugetul orelor de tranzacționare.

**De ce ținte diferite.** Timpul de funcționare numără fiecare secundă la fel, dar impactul asupra Utilizatorilor este concentrat. Zece minute de indisponibilitate la deschiderea pieței afectează mult mai mulți Utilizatori decât zece minute la 03:00. În afara orelor, prețurile nu se schimbă, iar Utilizatorul poate vedea prețul de închidere etichetat; tot atunci este fereastra naturală pentru mentenanță și pentru încărcarea istoricului zilnic.

**De ce nu ținte mai mari.** Versiunea 1 este doar de citire și nu execută tranzacții, iar datele au oricum \~15 minute întârziere. Când Dashboard-ul nu este disponibil, Utilizatorul verifică mai târziu; nu pierde o tranzacție.

### 1.3 Consistență

**Regula A — Stock price.** Market Data Provider deține valoarea-sursă; Dashboard-ul decide cum o prezintă. Vechimea unui preț este ora curentă minus ora furnizorului. Întârzierea normală de \~15 minute este comportament normal, nu eroare.

> În orele de tranzacționare, o citire Stock price returnează ultimul preț acceptat împreună cu ora furnizorului și eticheta „Întârziat” cât timp vechimea este ≤ 25 de minute. Între 25 și 45 de minute prețul se afișează cu un avertisment vizibil: „Date mai vechi decât de obicei — ultima actualizare HH:MM”. Peste 45 de minute sau fără preț acceptat, rezultatul este „Preț indisponibil”. Nu se afișează niciodată zero și un preț vechi nu se prezintă ca fiind actual.

Pragul de 25 de minute = 15 (întârzierea furnizorului) + 5 (ciclul de sincronizare, secțiunea 4.2) + 5 (un ciclu de sincronizare ratat).

| Vechimea prețului acceptat | Rezultat afișat |
| --- | --- |
| ≤ 25 min | preț + ora furnizorului + „Întârziat” (funcționare normală) |
| 25–45 min | preț + avertisment vizibil |
| > 45 min | „Preț indisponibil” — prețul nu se afișează |
| niciun preț acceptat | „Preț indisponibil” — niciodată zero |

Verificare pe cazuri, la ora 11:00:

| Ora furnizorului | Vechime | Ce se afișează | Respectă regula? |
| --- | --- | --- | --- |
| 10:45 | 15 min | preț + „Întârziat” | Da |
| 10:30 | 30 min | preț + avertisment | Da |
| 10:10 | 50 min | „Preț indisponibil” | Da |
| 10:10 | 50 min | preț fără avertisment | **Nu** — preț vechi prezentat ca actual |
| lipsă | — | 0,00 | **Nu** — lipsa nu este zero |

Două reguli suplimentare specifice LSE:

- Prețul se afișează întotdeauna cu unitatea (GBX sau GBP). Multe acțiuni britanice se cotează în pence, iar confuzia dintre pence și lire înseamnă o eroare de 100 de ori.
- În afara orelor de tranzacționare regula de vechime nu se aplică. Se afișează prețul de închidere al ultimei sesiuni, etichetat „La închidere, data”.

**Regula B — Watchlist: citirea propriilor scrieri și autorizare.**

> Numai Utilizatorul autentificat care deține un Watchlist îl poate citi sau modifica. După ce o modificare (adăugarea sau eliminarea unui Stock) este confirmată, următoarea citire a Watchlist-ului de către același Utilizator trebuie să includă modificarea. Dacă Dashboard-ul nu poate garanta acest lucru, returnează „Watchlist indisponibil momentan”, nu lista veche prezentată ca actuală. O modificare neconfirmată nu se afișează ca reușită.

Patru rezultate care trebuie să rămână distincte:

| Situația | Rezultat afișat |
| --- | --- |
| Proprietarul citește după o modificare confirmată | conținutul actualizat |
| Alt Utilizator încearcă să citească sau să modifice | acces interzis — **nu** o listă goală |
| Watchlist-ul este într-adevăr gol | o stare goală specifică |
| Watchlist-ul nu poate fi încărcat | eroare clară — **nu** o listă goală |

Dacă toate trei cazurile negative s-ar afișa ca „fără elemente”, Utilizatorul nu le-ar putea deosebi. Aici nu este nevoie de consistență puternică globală, pentru că nimeni altcineva nu citește această listă; regula protejează vederea Utilizatorului care a făcut modificarea. Prețurile din Watchlist urmează Regula A.

### 1.4 Debit

> La deschiderea pieței, Dashboard-ul finalizează cel puțin 103 / 1.030 / 10.296 de citiri acceptabile pe secundă (pentru 300 / 3.000 / 30.000 de Utilizatori concurenți), iar țintele de latență, disponibilitate și consistență continuă să fie respectate.

O citire este **acceptabilă** dacă returnează un rezultat corect înainte de cutoff. Citirile expirate sau „indisponibile” nu intră în debit: un server care răspunde la 1.030 de cereri pe secundă, dintre care multe sunt expirări, nu a atins ținta.

## 2. Estimări RPS în regim stabil

```text
RPS = Utilizatori concurenți × pondere participantă × acțiuni per Utilizator / secunde
```

Ipoteze: fiecare acțiune a Utilizatorului este o cerere către Dashboard; toate intervalele sunt convertite în secunde înainte de împărțire; procentele sunt medii, iar fluxurile au loc simultan; reîncercările și activitatea din fundal nu sunt incluse; rândurile nu se rotunjesc (se rotunjește doar ținta finală din secțiunea 3).

| Citire | Calcul pentru 300 de Utilizatori | 300 | 3.000 | 30.000 |
| --- | --- | --- | --- | --- |
| Overview | 300 × 0,70 × 1 / 30 | 7 | 70 | 700 |
| Filter | 300 × 0,50 × 3 / 60 | 7,5 | 75 | 750 |
| Stock price | 300 × 0,20 × 1 / 1 | 60 | 600 | 6.000 |
| History | 300 × 0,20 × 1 / 300 | 0,2 | 2 | 20 |
| Watchlist | 300 × 0,60 × 1 / 60 | 3 | 30 | 300 |
| Search | 300 × 0,10 × 3 / 60 | 1,5 | 15 | 150 |
| **Total în regim stabil** | 7 + 7,5 + 60 + 0,2 + 3 + 1,5 | **79,2 RPS** | **792 RPS** | **7.920 RPS** |

Modelul este liniar: fiecare nivel este de 10 ori precedentul, pentru că toate ipotezele de comportament rămân neschimbate. Este un rezultat al formulei, nu o garanție că la 30.000 de Utilizatori comportamentul rămâne același.

## 3. Estimări RPS la deschiderea pieței

La deschidere, peste traficul stabil, care continuă neschimbat:

- 30% dintre Utilizatori reîmprospătează Overview o dată într-un interval de 10 secunde;
- 60% din acest grup reîmprospătează și Watchlist (adică 18% din toți Utilizatorii, nu 60% din toți).

| Calcul la deschiderea pieței | Calcul pentru 300 de Utilizatori | 300 | 3.000 | 30.000 |
| --- | --- | --- | --- | --- |
| Trafic stabil de citire | din secțiunea 2 | 79,2 | 792 | 7.920 |
| Flux suplimentar Overview | 300 × 0,30 × 1 / 10 | 9 | 90 | 900 |
| Flux suplimentar Watchlist | 300 × 0,30 × 0,60 × 1 / 10 | 5,4 | 54 | 540 |
| **Subtotal la deschidere** | 79,2 + 9 + 5,4 | **93,6** | **936** | **9.360** |
| Marjă de capacitate 10% | 93,6 × 0,10 | 9,36 | 93,6 | 936 |
| Subtotal × 1,10 |  | 102,96 | 1.029,6 | 10.296 |
| **Țintă rotunjită în sus** |  | **103 RPS** | **1.030 RPS** | **10.296 RPS** |

Deschiderea adaugă (9 + 5,4) / 79,2 ≈ 18,2% față de regimul stabil, înainte de marjă. La 3.000 de Utilizatori, Overview crește de la 70 la 160 RPS (de \~2,3 ori), iar Watchlist de la 30 la 84 RPS (de 2,8 ori). Stock price rămâne cel mai mare flux, dar Overview și Watchlist sunt cele care „sar” la 08:00. Marja de 10% dă spațiu peste estimare, dar nu acoperă o ipoteză greșită de comportament.

## 4. Estimări de stocare

### 4.1 Definim ce este „Stock” pentru acest Dashboard

> Un **Stock** este o acțiune ordinară (*ordinary share*, echivalentul britanic al *common stock*) a unei companii sau a unei companii de investiții, admisă pe Main Market al LSE, identificată prin ticker și având un preț publicat de Market Data Provider.

| Decizie | Alegere | Motiv |
| --- | --- | --- |
| Piață | doar LSE Main Market | un singur calendar și un singur fus orar |
| Incluse | acțiuni ordinare, câte o linie principală per companie | ceea ce caută un Utilizator când spune „acțiunea Shell” |
| Excluse | ETF/ETP, obligațiuni, certificate de depozit, acțiuni preferențiale, warranturi | Tipurile au o altă logică de preț |
| Monedă | moneda de cotare, cu unitatea afișată obligatoriu | multe acțiuni se cotează în pence (GBX), nu în lire |
| Delistate | nu apar în Search, Filter sau Overview | istoricul lor este exclus din estimare (vezi nota de la 4.4) |

**Numărul de Stocks.** Pagina Main Market a LSE indică 907 companii și fonduri, date la 25.10.2026. Adaug \~10% pentru listări noi și companii cu mai multe linii:

```text
907 observate → 1.000 de Stocks (valoare de planificare)
```

### 4.2 Date sincronizate

Se stochează doar ce folosesc citirile din Laboratorul 1; nu se copiază tot ce oferă furnizorul.

| Citire | Câmpuri stocate | Motiv |
| --- | --- | --- |
| Search | `instrument_id`, `ticker`, `name` | potrivire cu textul tastat |
| Filter | `sector`, `index_group` (FTSE 100 / 250 / SmallCap / altele) | toate instrumentele sunt de pe LSE, deci țara nu discriminează; sectorul și apartenența la indice da |
| Overview | `instrument_id`, `ticker`, `name`, `price`, `previous_close`, `provider_time` | câștigători/perdanți cer prețul curent și un preț de referință, plus ora furnizorului |
| Stock price | `instrument_id`, `price`, `previous_close`, `provider_time`, `currency` | ora este obligatorie pentru eticheta „Întârziat”; moneda/unitatea este obligatorie (GBX sau GBP) |
| History | `instrument_id`, `timestamp`, `price` | seria din spatele graficelor |
| Watchlist | `user_id`, `instrument_id` | date ale Utilizatorului, nu date de piață; nu intră în sincronizare |

| Date | Frecvență de sincronizare | Motiv |
| --- | --- | --- |
| Cele mai recente prețuri | la 5 minute, în 08:00–16:50 | vârsta maximă la citire = 15 + 5 = 20 min, sub limita de 25 min; un ciclu ratat dă 25 min, tot în limită. Un ciclu la 15 minute ar da 30 min și ar scoate prețurile din starea normală |
| History intraday și orar | din același ciclu de 5 minute; bara orară se închide la finalul fiecărei ore | nu cere o sincronizare separată |
| History zilnic | o dată pe zi, după sosirea prețului de închidere (după 16:50) | valoarea zilnică este finală după licitația de închidere |
| Date de referință | o dată pe zi, înainte de deschidere | ticker, nume și sector se schimbă rar |

### 4.3 Seriile History

Graficele 6M, 1Y și 5Y folosesc toate puncte zilnice, deci sunt servite din **aceeași** serie zilnică, tăiată la lungimi diferite. Rezultă trei serii stocate:

| Serie | Interval | Păstrare | Servește | Puncte/instrument/zi | Puncte/instrument păstrate |
| --- | --- | --- | --- | --- | --- |
| Intraday | 5 min | 5 zile de tranzacționare | 1D, 1W | 510 / 5 = 102 | 102 × 5 = 510 |
| Orară | 1 h | 66 de zile (3 luni × 22) | 1M, 3M | 9 | 9 × 66 = 594 |
| Zilnică | 1 zi | 1.300 de zile (5 ani × 260) | 6M, 1Y, 5Y | 1 | 1 × 1.300 = 1.300 |
| **Total** |  |  |  | **112** | **2.404** |

Ipoteze: sesiunea continuă are 8,5 h = 510 min; o zi are 9 bare orare (opt întregi și una de jumătate de oră); păstrarea se numără în zile de tranzacționare, iar un an are 260 de zile de tranzacționare (52 × 5).

### 4.4 Calculul stocării

```text
stocare brută = număr de înregistrări × octeți medii per înregistrare
număr de înregistrări History = Stocks × puncte per Stock = 1.000 × 2.404 = 2.404.000
```

Se presupune stocare binară compactă, fără repetarea numelor de câmpuri. Conversie: 1 MiB = 1.048.576 B; 1 GiB = 1.073.741.824 B.

| Set de date | Decizie și păstrare | Număr de înregistrări | Octeți/înregistrare | Stocare brută |
| --- | --- | --- | --- | --- |
| Date de referință | 1.000 de Stocks active | 1.000 | 144 B | 144.000 B ≈ 0,14 MiB |
| Cele mai recente prețuri | un preț per Stock, suprascris la fiecare ciclu | 1.000 | 32 B | 32.000 B ≈ 0,03 MiB |
| Price history | trei serii, păstrare conform 4.3 | 2.404.000 | 24 B | 57.696.000 B ≈ 55,02 MiB |
| Alte date | niciuna (Watchlist este stare a Utilizatorului) | — | — | — |
| **Total** |  |  |  | **57.872.000 B ≈ 55,19 MiB ≈ 0,054 GiB** |

Octeți per înregistrare:

- referință: `id` 4 + `ticker` 8 + `name` 80 + `sector` 32 + `index_group` 4 + `currency` 4 + `status` 4 = 136, plus 8 pentru prefixele de lungime ale textelor = **144 B**;
- preț curent: `id` 4 + `price` 8 + `previous_close` 8 + `provider_time` 8 = 28, rotunjit la **32 B** pentru aliniere;
- History: `id` 4 + `timestamp` 8 + `price` 8 = 20, rotunjit la **24 B**.

| Indicator | Valoare | Ce înseamnă |
| --- | --- | --- |
| Stocare inițială | ≈ 55,19 MiB | presupune backfill la lansare: 5 ani zilnic, 66 de zile orar, 5 zile la 5 minute, necesar pentru graficul 5Y din prima zi |
| Ingest zilnic | 1.000 × 112 = 112.000 înregistrări × 24 B = 2.688.000 B ≈ **2,56 MiB/zi** | istoric nou scris pe zi de tranzacționare |
| Ingest pe un an | 2.688.000 × 260 = 698.880.000 B ≈ **666,5 MiB ≈ 0,65 GiB** | istoric total *scris* într-un an |
| Stocat după un an | ≈ **55,19 MiB** | istoric total *păstrat*: seriile au perioadă de păstrare, deci volumul rămâne constant |

Ingest-ul arată presiunea de scriere, iar volumul stocat arată capacitatea; ele răspund la întrebări diferite. Estimarea este pentru **date brute**: nu include indexuri, replici, jurnale, copii de siguranță, copii temporare și nici istoricul instrumentelor delistate.

**Concluzie.** Istoricul reprezintă \~99,7% din volum, dar totalul este mic, sub 0,1 GiB. Setul citit cel mai des, prețurile curente, are doar 32.000 B. Rezultă că problema principală nu va fi volumul stocat, ci frecvența cu care sunt citite și actualizate prețurile.

## 5. Posibile blocaje

Fiecare rând este o ipoteză de testat, nu o cauză dovedită. Un RPS ridicat este un motiv să investighezi o cale, nu dovada că ea limitează performanța. Cifrele sunt la nivelul de proiectare de 3.000 de Utilizatori.

| Calitate | Posibil blocaj | Dovezi din laborator | Efect posibil | Ce trebuie măsurat în continuare |
| --- | --- | --- | --- | --- |
| Latență | Calea de citire Stock price | 600 din 792 RPS stabil (75,8%) și \~600 din 1.030 RPS la deschidere; cea mai strictă țintă (p95 ≤ 800 ms); cele 1.000 de prețuri curente ocupă doar 32.000 B, iar fiecare este citit în medie de \~0,6 ori pe secundă (600 / 1.000) | aceeași muncă se repetă pentru aceleași instrumente; p95 depășește 800 ms și prețul „pare blocat” | p50 și p95 pentru Stock price la 600 și la 1.030 RPS; cât din munca de citire este repetată pentru aceleași instrumente |
| Consistență | Sincronizarea prețurilor: un singur ciclu actualizează toate cele 1.000 de prețuri | vârsta maximă este 15 + 5 = 20 min față de limita normală de 25 min; un ciclu ratat dă 25 min, două cicluri ratate dau 30 min; după 6 cicluri ratate (\~30 min) prețurile trec de 45 min | două cicluri ratate scot simultan toate prețurile din starea normală; Overview poate calcula câștigători și perdanți din prețuri de momente diferite | durata și rata de succes a ciclului; vechimea prețului per instrument; dacă toate prețurile unui calcul Overview provin din același ciclu |
| Debit | Deschiderea pieței pe Overview și Watchlist | la 3.000 de Utilizatori traficul urcă de la 792 la 936 RPS (înainte de marjă) într-o fereastră de 10 s: Overview 70 → 160 RPS (\~2,3 ori), Watchlist 30 → 84 RPS (2,8 ori) | coadă sau expirări la 3 s exact la vârf; citirile expirate nu intră în debit | citiri acceptabile pe secundă într-un test cu salt direct la 1.030 RPS; p95 pentru Overview și Watchlist în primele 10 s |
| Disponibilitate | Market Data Provider, singura dependență externă | prețul devine indisponibil la vârstă > 45 min, deci furnizorul poate lipsi \~30 min (45 − 15) înainte ca minutele să devină nefolosibile; bugetul din orele de tranzacționare este de 349,8 min | o oprire de 60 min consumă 30 min (8,6%) din buget; \~6 h 20 min (30 + 349,8 min) consumă tot bugetul lunar, deși serverele Dashboard-ului funcționează | disponibilitatea și latența furnizorului; durata golurilor din fluxul de prețuri; procentul citirilor cu rezultat „indisponibil”; ce rămâne utilizabil fără furnizor (Search, Filter, Watchlist) |


## Listă de verificare

- [x] Cerințe măsurabile pentru latență, disponibilitate, consistență și debit.
- [x] Ținte de disponibilitate separate (97% și 95%) pentru orele de tranzacționare și restul timpului, cu buget calculat pe 30 de zile (22 de zile de tranzacționare, verificare la 21).
- [x] RPS stabil și RPS la deschiderea pieței pentru 300, 3.000 și 30.000 de Utilizatori; marja de 10% aplicată după subtotal, rotunjire doar la țintă.
- [x] Domeniul Stock definit pentru LSE; datele sincronizate sunt legate de citirile din laborator.
- [x] Stocare brută inițială, zilnică și pe un an, cu ipoteze, unități și perioade de păstrare.
- [x] Un posibil blocaj analizat pentru fiecare calitate principală.