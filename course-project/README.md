# AgroGest: System Design

## 1. Problema și domeniul

Într-o exploatație agricolă, lucrările din câmp, consumul de resurse și costurile se țin în caiete, iar stocul din caiet nu coincide cu cel din depozit. AgroGest înregistrează fiecare lucrare în momentul execuției. **Fiecare lucrare confirmată scade o singură dată resursele consumate din stoc și adaugă costul ei parcelei și culturii.** Contabilitatea oficială rămâne în sistemul de contabilitate existent.

**Promisiunea produsului:** AgroGest ajută o exploatație agricolă să știe, după fiecare lucrare, ce a rămas în stoc și cât a costat, pe parcelă și pe cultură, astfel încât rentabilitatea să se calculeze din date, nu din caiete.

| Actor | Tip | Interacțiune |
| ----- | --- | ------------ |
| Agronom | Persoană, aplicația web | Creează parcele, planifică culturile pe sezon, administrează utilizatorii și rolurile |
| Operator de câmp | Persoană, aplicația de pe telefon | Înregistrează lucrările făcute și resursele consumate |
| Contabil | Persoană, aplicația web | Înregistrează recepțiile de resurse, citește costurile și rentabilitatea |
| Accounting System | Sistem extern, existent | Primește costul fiecărei lucrări confirmate |

**Obiective**
- Înregistrarea parcelelor și a istoricului culturilor.
- Înregistrarea lucrărilor cu resursele consumate, de pe telefon, în câmp.
- Un sold de stoc corect pentru fiecare resursă.
- Costul fiecărei lucrări și rentabilitatea pe parcelă și pe cultură.
- Acces pe rol și jurnal de audit pentru fiecare modificare.

**În afara domeniului**
- Utilaje, personal și manoperă, vânzări și clienți. Costurile din prima versiune sunt doar costuri de materiale, deci rentabilitatea arătată este rentabilitatea **după costuri materiale**.
- Editarea sau ștergerea unei lucrări confirmate; corecția va fi o înregistrare de stornare, în versiunea următoare.
- Lucrul fără conexiune cu sincronizare ulterioară; telefonul păstrează formularul până la confirmare.

**Restricții principale**
- Operatorii lucrează în câmp, cu conexiune intermitentă; o cerere se poate pierde sau se poate repeta.
- Sezonul este aprilie–octombrie, cu vârf la semănat și la recoltare.
- Exploatația (fictivă): 600 ha, 60 de parcele, 10 de operatori cu telefon, ~12 de utilizatori.
- Moneda este leul moldovenesc (MDL).

## 2. Cerințe funcționale

### MUST

- Lasă Agronomul să creeze parcele și să asocieze pe sezon o cultură; istoricul culturilor fiecărei parcele se păstrează.
- Lasă Operatorul să înregistreze o lucrare (tip, parcelă, dată, resurse consumate) de pe telefon.
- Scade soldul unei resurse o singură dată pentru fiecare lucrare confirmată, chiar dacă cererea se repetă.
- Nu lasă soldul unei resurse să devină negativ.
- Calculează costul fiecărei lucrări la confirmare și arată Contabilului costul și rentabilitatea pe parcelă și pe cultură.
- Trimite costul fiecărei lucrări confirmate în Accounting System, chiar dacă acesta a fost indisponibil.
- Permite accesul pe rol și scrie o intrare de audit pentru fiecare modificare.

### SHOULD

- Arată Operatorului „în curs” când o cerere nu a primit răspuns, ca să nu repete din greșeală.
- Arată Contabilului pentru fiecare cost dacă a fost trimis sau este în așteptare.

### MUST NOT

- Arăta Operatorului costurile și rentabilitatea.
- Accepta de la client identitatea utilizatorului, costul sau starea lucrării.
- Modifica sau șterge o intrare din jurnalul de audit.
- Pierde sau dubla un cost din cauza unei defectări a Accounting System.

## 3. Calitate și volum de lucru

| ID | Țintă | Condiție |
| -- | ----- | -------- |
| QR-1 | O lucrare este confirmată în cel mult 2 s, p95 | Conexiune de cel puțin 1 Mbps; 15 utilizatori concurenți |
| QR-2 | Soldul nu devine negativ niciodată | Cereri simultane pe aceeași resursă |
| QR-3 | Raportul de rentabilitate se afișează în cel mult 5 s, p95 | Datele unui sezon întreg |
| QR-4 | O cerere repetată cu aceeași cheie dă același rezultat | Timeout pe telefon |
| QR-5 | Un cost ajunge în Accounting System în cel mult 15 min după ce acesta revine, p95 | Accounting System indisponibil temporar |

**Volum de lucru**

| Intrare | Valoare | Sursă sau motiv |
| ------- | ------- | --------------- |
| Utilizatori concurenți la vârf | 10 (8 operatori, 1 agronomi, 1 contabili) | Ipoteză pentru o exploatație de 600 ha |
| Înregistrare de lucrare | 1 la 10 min per operator, la sfârșit de tură | Ipoteză |
| Citiri | operator 1 la 2 min; agronom 1 pe minut; raport 1 la 5 min | Ipoteză |
| Lucrări pe an | 16.000 (10 operatori × 4 pe zi × 200 de zile) | Ipoteză |

```text
scrieri  = 10 / 600 s                  = 0,017 RPS
citiri   = 10/120 + 3/60 + 2/300       = 0,083 + 0,050 + 0,007 = 0,140 RPS
total                                  ≈ 0,16 RPS   (≈ 1,6 RPS la o creștere de 10 ori)

vârf de sfârșit de tură: 10 scrieri în același minut, posibil pe aceeași resursă
```

**Presiunea asupra proiectării.** Volumul nu creează presiune: aproximativ 0,16 RPS sunt la îndemâna unui singur serviciu și a unei singure baze de date, deci o proiectare simplă este suficientă. Presiunea vine din corectitudine: doi operatori pot consuma simultan același stoc, telefonul repetă cererea după un timeout în câmp, iar Accounting System poate fi indisponibil când o lucrare se confirmă. 

**Ipoteze**
- Utilizatorii și frecvențele sunt estimări; se măsoară după un sezon pilot.
- Lucrările se introduc, în medie, la sfârșitul turei, deci scrierile vin în rafale scurte.

## 4. Arhitectura

### System View

```mermaid
flowchart LR
    agronom["Agronom<br/>Planifică și administrează"]
    operator["Operator de câmp<br/>Introduce lucrări din câmp"]
    contabil["Contabil<br/>Recepții, costuri, rentabilitate"]
    sys["AgroGest"]
    acc["Accounting System<br/>Sistem extern"]

    agronom -->|"Creează parcele și culturi, administrează utilizatori"| sys
    operator -->|"Înregistrează lucrări cu resursele consumate"| sys
    contabil -->|"Înregistrează recepții, citește costuri și rentabilitate"| sys
    sys -->|"Trimite costul fiecărei lucrări confirmate"| acc
```

### Container View

```mermaid
flowchart LR
    agronom["Agronom"]
    operator["Operator de câmp"]
    contabil["Contabil"]
    acc["Accounting System<br/>Sistem extern"]

    subgraph system["AgroGest"]
        web["Web App<br/>Browser"]
        field["Field App<br/>Telefon"]
        app["Application Service"]
        worker["Export Worker<br/>Proces de fundal"]
        db[("Farm Database")]

        web -->|"Planifică, citește rapoarte, administrează utilizatori"| app
        field -->|"Trimite lucrări cu o cheie de cerere"| app
        app -->|"Citește și scrie în tranzacții"| db
        worker -->|"Citește exporturile în așteptare, le marchează trimise"| db
    end

    agronom -->|"Folosește"| web
    contabil -->|"Folosește"| web
    operator -->|"Folosește"| field
    worker -->|"Trimite costuri, cu reîncercări"| acc
```

| Container | Responsabilitate |
| --------- | ---------------- |
| Web App | Rulează în browser. Parcele, culturi, recepții, rapoarte și administrarea utilizatorilor, pentru Agronom și Contabil |
| Field App | Rulează pe telefon. Colectează formularul lucrării, generează o cheie de cerere pentru fiecare lucrare, păstrează formularul până la confirmare și retrimite cu aceeași cheie |
| Application Service | Verifică identitatea, rolul și datele de intrare; aplică regulile de stoc și de cost; scrie lucrarea, stocul, costul, exportul și auditul într-o singură tranzacție; calculează rapoartele |
| Export Worker | Proces separat. Trimite costurile în așteptare în Accounting System, reîncearcă cu pauze crescătoare și marchează ce a fost trimis. Separat, ca defectările sistemului extern să nu intre pe traseul înregistrării unei lucrări |
| Farm Database | Bază relațională. Păstrează parcele, culturi, lucrări, stocuri, costuri, utilizatori, jurnal de audit și exporturile în așteptare |

**O singură instanță de Application Service este suficientă** la volumul planificat: aproximativ 0,16 RPS, 1,6 RPS la o creștere de 10 ori. Application Service primește un token semnat, iar rolul se citește din cont, nu din cerere.

### Înregistrările care stabilesc fiecare fapt important

| Fapt | Stabilit de | Supraviețuiește unei reporniri? |
| ---- | ----------- | ------------------------------- |
| Parcele și cultura pe sezon | Înregistrările de parcelă și de cultură din Farm Database | Da |
| Ce lucrare s-a făcut, de cine și cu ce resurse | Înregistrarea lucrării și liniile ei, scrise o singură dată, la confirmare | Da |
| Cât stoc a rămas dintr-o resursă | Soldul resursei, modificat numai în tranzacția care scrie și mișcarea corespunzătoare | Da |
| Costul unei lucrări | Înregistrarea de cost, calculată la confirmare din costul unitar de atunci; o schimbare ulterioară de preț nu o rescrie | Da |
| Dacă un cost a fost trimis în Accounting System | Starea exportului din Farm Database | Da; la repornire, exporturile în așteptare se reiau |
| Cine are ce rol, ce s-a modificat și de cine | Conturile de utilizator și jurnalul de audit, scris în aceeași tranzacție cu modificarea | Da |

## 5. Fluxul principal și eșecurile

Parcursul la limita sistemului: un Operator înregistrează o lucrare, costul ajunge în Accounting System, iar Contabilul citește rentabilitatea.

```mermaid
sequenceDiagram
    actor Op as Operator de câmp
    participant AG as AgroGest
    participant AS as Accounting System
    actor Cont as Contabil
    Op->>AG: Înregistrează o lucrare cu resursele consumate
    alt Stoc suficient pentru toate liniile
        AG->>AG: Confirmă lucrarea, scade stocul și calculează costul într-o singură tranzacție
        AG-->>Op: Lucrare confirmată, export în așteptare
    else Stoc insuficient
        AG-->>Op: Respinsă, stoc insuficient, nimic nu s-a modificat
    end
    AG->>AS: Exportă costul lucrării, asincron
    alt Accounting System răspunde
        AS-->>AG: Primit
    else Indisponibil sau fără răspuns la timp
        AG->>AG: Păstrează exportul în așteptare și reîncearcă mai târziu
    end
    Cont->>AG: Cere raportul de rentabilitate pe parcelă și cultură
    AG-->>Cont: Costuri, rentabilitate și starea exporturilor
```

**Puncte de succes**
- **O lucrare** este reușită când tranzacția a fost confirmată în Farm Database: lucrarea, scăderea stocului, costul, exportul în așteptare și auditul se salvează împreună. Numai atunci Operatorul primește confirmarea.
- **Exportul** nu face parte din succesul lucrării: o lucrare confirmată rămâne confirmată chiar dacă exportul eșuează.

**Rezultate vizibile la eșec**

| Eșec | Ce văd utilizatorii |
| ---- | ------------------- |
| Timeout pe telefon după trimitere | Operatorul vede „în curs”, retrimite cu aceeași cheie și primește același rezultat: o singură lucrare, un singur consum |
| Doi operatori consumă aceeași resursă simultan | Unul primește confirmarea; celălalt, „stoc insuficient”, cu soldul rămas. Soldul nu devine negativ |
| Farm Database indisponibilă | Operatorul vede „serviciu indisponibil, încearcă din nou”; nimic nu s-a salvat, iar formularul rămâne pe telefon |
| Application Service repornește | Cererile în curs primesc o eroare; telefonul retrimite în siguranță cu aceeași cheie |
| Accounting System indisponibil | Lucrările se confirmă normal; Contabilul vede „export în așteptare” până la revenire |
| Export Worker se oprește | Lucrările și rapoartele nu sunt afectate; exporturile în așteptare se reiau la repornire |

## 6. Soluții și decizie

### A. Un serviciu, o bază de date, o tranzacție unică

Application Service scrie lucrarea, scăderea stocului, costul, exportul în așteptare și auditul într-o singură tranzacție în Farm Database. Exportul către Accounting System se face în afara tranzacției, de Export Worker.

- **Beneficii:** corectitudinea este garantată de baza de date, inclusiv la cereri simultane și la reporniri; un singur serviciu de testat; suficient la 0,16 RPS.
- **Cost:** o defectare a bazei oprește toate scrierile; separarea ulterioară pe servicii este mai grea.

### B. Servicii separate pentru stoc și costuri, legate prin mesaje

Un serviciu al lucrărilor cere unui serviciu al stocurilor să scadă consumul, apoi unui serviciu al costurilor să calculeze costul, fiecare cu baza lui.

- **Beneficii:** fiecare serviciu poate fi scalat separat.
- **Cost:** lucrarea, stocul și costul nu se mai salvează atomic; o defectare la mijloc poate lăsa stoc scăzut fără cost și cere compensări; mai multe procese de testat, fără nevoie la acest volum.

### Comparație

| Criteriu | A. Un serviciu, o bază, tranzacție unică | B. Servicii separate, mesaje |
| -------- | ---------------------------------------- | ---------------------------- |
| Stoc negativ imposibil (QR-2) | Garantat de baza de date | Cere compensări la defectare |
| Stoc, cost și lucrare în pas | Atomic | Eventual |
| Volum (0,16 RPS) | Suficient | Mult peste necesar |
| Defectarea Accounting System | Izolată de Export Worker | Izolată de Export Worker |
| Defectarea bazei | Oprește toate scrierile | Oprește doar serviciul afectat |
| Procese de testat | Două | Cel puțin trei |

### Decizie (ADR)

| Câmp | Înregistrare |
| ---- | ------------ |
| Stare | Propus |
| Context | Volumul este mic, dar un consum simultan al aceluiași stoc, o cerere repetată din câmp sau o defectare a Accounting System nu trebuie să strice stocul sau costul. |
| Decizie | **A: un Application Service, o Farm Database și o tranzacție unică** pentru lucrare, stoc, cost, export și audit, cu Export Worker separat pentru Accounting System. |
| Alternativă | B: servicii separate pentru stoc și costuri, legate prin mesaje. |
| Motiv determinant | Corectitudinea stocului și a costului este garantată de baza de date, nu de coordonarea între servicii, iar volumul nu cere separarea. |
| Consecință negativă | Baza de date este un punct unic de defectare pentru scrieri. Se acceptă pentru prima versiune; se cer copii de siguranță zilnice și restaurare testată. |

## 7. Riscuri și întrebări deschise

| Risc | Efect | Răspuns | Responsabil |
| ---- | ----- | ------- | ----------- |
| Farm Database cade sau se corupe | Nu se mai pot înregistra lucrări | Copii de siguranță zilnice; restaurare testată înainte de sezon | Administrator IT |
| Conexiune slabă în câmp | Operatorul nu poate trimite imediat | Formularul rămâne pe telefon; retrimitere sigură cu aceeași cheie | Agronom |
| Accounting System indisponibil mult timp | Costurile se acumulează în așteptare | Lucrările și rapoartele continuă; exportul se reia singur | Contabil |
| Rentabilitatea arată numai costuri materiale | Profitul pare mai mare decât este | Etichetă pe raport: „după costuri materiale” | Agronom |

| Întrebare deschisă | Pasul următor | Responsabil | Răspuns necesar |
| ------------------ | ------------- | ----------- | --------------- |
| Care este formatul exportului din Accounting System și poate deduplica după identificator? | Obține specificația de export | Contabil | Înainte de acceptarea designului |
| Cum se calculează costul unitar (mediu ponderat sau altfel)? | Alege metoda | Contabil | Înainte de implementare |
| Cum se corectează o lucrare confirmată? | Definește regula de stornare | Agronom | Înainte de versiunea următoare |