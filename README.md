# Medicinpåmindelse til borger i hjemmeplejen

Semesterprojekt af Isak og Mustafa.

Prototypen giver lyd- og vibrationspåmindelser på et tidspunkt, som hjemmeplejen
indtaster på en hjemmeside. Borgeren tager selv medicinen. En magnetsensor
registrerer åbning af boksen, og en afstandssensor registrerer, om testbeholderen
er på plads. Sensorhændelser gemmes på en lokal Raspberry Pi og vises på hjemmesiden.

Demoen bruger testdata og en tom testbeholder. Sensorerne bekræfter ikke
medicinindtag. Systemet ordinerer, udleverer eller ændrer ikke medicin.

## Opbygning

| Enhed | Komponenter | Kommunikation med Pi |
| --- | --- | --- |
| ESP32 nr. 1 | Magnetsensormodul og ABT-402-RC-buzzer | USB/UART |
| ESP32 nr. 2 | HC-SR04-afstandssensor og FIT0774-vibrationsmotor | Wi-Fi og HTTP |
| Raspberry Pi 4 | Raspberry Pi OS, Python/Flask og PostgreSQL | Lokal server |

ESP32-programmerne er skrevet i MicroPython og gemmes som `main.py` på hver sin
enhed. Programmerne er forskellige. USB-enheden får strøm fra Pi'en; den trådløse
enhed skal også have strøm, selv om dens data sendes via Wi-Fi.

### Benfordeling

| ESP32 | Forbindelse | Ben |
| --- | --- | --- |
| Nr. 1 | Magnetsensorens signal S | GPIO27 |
| Nr. 1 | Buzzer gennem 330 Ω | GPIO25 |
| Nr. 2 | HC-SR04 Trig | GPIO26 |
| Nr. 2 | HC-SR04 Echo gennem spændingsdeler | GPIO25 |
| Nr. 2 | Motorstyring gennem 100 Ω til FQP30N06L Gate | GPIO33 |

Magnetsensormodulet bruger 3,3 V. HC-SR04 bruger 5 V. Echo må ikke forbindes direkte
til ESP32: spændingsdeleren er Echo → 2,2 kΩ → målepunkt → 1 kΩ → 2,2 kΩ → GND,
med GPIO25 ved målepunktet. Det giver cirka 3 V ved et Echo-signal på 5 V.

Motoren bruger i den testede opstilling 3V3 gennem MOSFET-kredsløbet. Der er 10 kΩ
mellem Gate og Source/GND og en 1N5819 over motoren: katoden med striben til motorens
plus, anoden til motorens minus/Drain. Motoren forsynes ikke direkte fra en GPIO.
De endelige KiCad-diagrammer dokumenterer de samlede forbindelser.

## Funktion

1. Hjemmeplejen logger ind og indtaster testborgerens aftalte dato og medicintidspunkt.
2. Flask gemmer påmindelsen i PostgreSQL. Tidspunktet skal ligge i fremtiden og have tidszone.
3. En baggrundstråd behandler forfaldne påmindelser.
4. Pi'en sender buzzerkommandoer via USB og motorstyring via Wi-Fi.
5. Buzzeren gentager lyd med pauser. Motoren gentager korte pulser med pauser.
6. Når boksen åbnes, stopper buzzeren lokalt. Pi'en behandler magnetsignalet og
   sender en stopkommando til motorens ESP32. Der kan være en kort netværksforsinkelse.
7. Lukning alene starter ikke den afsluttede alarm igen.

Hvis boksen allerede er åben, starter en forfalden alarm ikke. Motorens ESP32
stopper desuden selv efter cirka 10 sekunder uden en ny forlængelse fra Pi'en.
Dette er prototypens håndtering af forbindelsestab, ikke en garanti for levering.

### Sensorernes betydning

| Sensor-ID | Værdi 0 | Værdi 1 |
| --- | --- | --- |
| `REED-01` | Låg lukket | Låg åbent |
| `AFSTAND-01` | Beholder på plads: under 30 cm | Beholder fjernet: mindst 30 cm |

`REED-01` er det eksisterende ID for magnetsensoren. Afstandsgrænsen er valgt ud fra
vores testopstilling: under 10 cm med beholder og over 100 cm uden beholder.
Ingen gyldig afstandsmåling giver en ukendt tilstand, som ikke gemmes som en ny fjernelse.
Hjemmesiden viser de seneste 20 hændelser. Den viser tilstande, ikke centimeter.

## Projektfiler

| Fil/mappe | Formål |
| --- | --- |
| `app.py` | Flask-API, hjemmeside, login og start af baggrundstråde |
| `sensor_reader.py` | USB-kommunikation, buzzerkvitteringer og kø til sensorhændelser |
| `paamindelser.py` | Databasekontrol af tidspunkter samt start, forlængelse og stop af alarmer |
| `afstand_reader.py` | Henter afstandstilstand via Wi-Fi og sender ændringer til Flask-API'et |
| `templates/index.html` | Hjemmeside med login, påmindelser og hændelsestabel |
| `create_user.py` | Manuel oprettelse af webbrugere med hashet adgangskode |
| `test_login.py` | Manuel test af login, administratoradgang og sensor-API |
| `database/schema.sql` | Den oprindelige, endnu ufuldstændige databasestruktur |
| `usb_status.sql` | Tilføjer statuskolonner til eksisterende påmindelsestabel |
| `alarm_stop.sql` | Tilføjer afslutningsstatus og bevarer tidligere afsluttede testpåmindelser |
| `backup-medicin-db.sh` | Tager backup af PostgreSQL-databasen på Raspberry Pi og sender dumpfilen til backupserveren med rsync over SSH |

## Opstart på den eksisterende Raspberry Pi

Følgende forudsætter den allerede opsatte database og ESP32-firmware.
På en ny installation skal databasestrukturen først færdiggøres; se nedenfor.

### 1. Kontrollér forbindelserne

- ESP32 nr. 1 er tilsluttet Pi'en via USB og kører sit eget `main.py`.
- ESP32 nr. 2 har strøm, kører sit eget `main.py` og kan nås fra Pi'en over netværket.
- Pi'en har adgang til den lokale PostgreSQL-server.

USB-porten er angivet i `sensor_reader.py`. Kontrollér den med:

```bash
ls /dev/serial/by-id/
```

ESP32 nr. 2 viser sin IP-adresse ved opstart i Thonny. DHCP kan ændre adressen.
Opdatér derfor begge steder på Pi'en ved adresseændring:

- `MOTOR_BASE_URL` i `paamindelser.py`: `http://ESP32_IP:8080`
- `ESP_URL` i `afstand_reader.py`: `http://ESP32_IP:8080/afstand`

Erstat `ESP32_IP` med den aktuelle adresse. Adresserne i repository'et kan være
ældre end den senest afprøvede opstilling. Faste adresser/DHCP-reservationer på
projektnetværket skal koordineres med netværksopsætningen.

### 2. Start Flask og USB-kommunikation

Kør i en terminal på Pi'en:

```bash
cd ~/medicinpaamindelse
source .venv/bin/activate
python app.py
```

Dette starter også USB-læseren, API-senderen og påmindelsestråden.
Start ikke `sensor_reader.py` separat; kun én proces skal eje USB-porten.

### 3. Start afstandslæseren

Kør i en anden terminal på Pi'en:

```bash
cd ~/medicinpaamindelse
source .venv/bin/activate
python afstand_reader.py
```

Begge terminaler skal forblive åbne i den nuværende manuelle opsætning.
Ctrl+C stopper programmet i den pågældende terminal.

### 4. Åbn hjemmesiden fra pc'en

Flask lytter aktuelt kun på Pi'ens `127.0.0.1:5000`.
VS Code Remote SSH kan videresende porten. Alternativt kan følgende køres i
Windows PowerShell:

```powershell
ssh -N -o ExitOnForwardFailure=yes -L 5001:127.0.0.1:5000 isak@medicin-server.local
```

Lad vinduet stå åbent, og åbn [hjemmesiden gennem SSH-tunnelen](http://127.0.0.1:5001).
Hvis `.local` ikke kan findes, skal Pi'ens aktuelle netværksadresse bruges.
Den færdige adgang via projektnetværk og HTTPS er under udarbejdelse.

## Database, biblioteker og brugere

Databasen hedder `medicinpaamindelse`. Python bruger PostgreSQL-kontoen
`medicin_app` på `localhost`. Dette er ikke en webbruger.
Linux-/SSH-brugeren på den nuværende Pi hedder `isak`.

Python-programmerne bruger Flask, Werkzeug, Requests, psycopg 3 og pySerial.
De findes i projektets `.venv`. Hvis miljøet skal genskabes, er de grundlæggende kommandoer:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install flask requests pyserial "psycopg[binary]"
```

Werkzeug følger med Flask. PostgreSQL-server og database opsættes separat.
En versionsfastlåst afhængighedsliste mangler endnu i repository'et.

Programmerne kræver tabellerne `sensor_events`, `users`, `access_tokens` og `reminders`.
Påmindelser bruger blandt andet kolonnerne `buzzer_sent`, `motor_sent`, `triggered`
og `alarm_finished`. **`database/schema.sql` indeholder endnu kun `sensor_events`
og en grundlæggende `users`-tabel. Den kan ikke alene genskabe hele installationen.**
De to SQL-opdateringsfiler forudsætter, at blandt andet `reminders` allerede findes.
Et samlet, opdateret skema skal tilføjes, før installation fra en tom database kan dokumenteres som færdig.

Databaseadgangskoden opbevares uden for repository'et, eksempelvis i
`/home/isak/.pgpass` med filrettighed `600`. Adgangskoder, aktive tokens og udfyldte
ESP32-filer med Wi-Fi-adgangskoder må ikke lægges på GitHub.

Den nuværende testdatabase har webbrugerne:

| Brugernavn | Rolle |
| --- | --- |
| `isak` | `administrator` |
| `mustafa` | `hjemmepleje` |

Begge kan se hændelser og oprette påmindelser efter login. Administratoren kan
desuden hente brugerlisten. Kontiene oprettes ikke automatisk ved at klone repository'et.

Login udsteder et tilfældigt Bearer Token med en gyldighed på én time.
Databasen gemmer tokenets SHA-256-hash og brugerens hashede adgangskode.

## API

### Flask på Pi'en

| Metode og sti | Formål | Adgang |
| --- | --- | --- |
| `POST /api/login` | Udsteder token efter login | Brugernavn og adgangskode |
| `GET /api/events` | Seneste sensorhændelser | Bearer Token |
| `POST /api/events` | Gemmer en binær sensorhændelse | Intet tokenkrav i nuværende lokale opsætning |
| `POST /api/reminders` | Opretter et fremtidigt tidspunkt med tidszone | Bearer Token |
| `GET /api/admin/users` | Viser ID, brugernavn og rolle | Bearer Token og administratorrolle |

### HTTP på ESP32 nr. 2, port 8080

| Metode og sti | Formål |
| --- | --- |
| `GET /afstand` | Afstand, beholdertilstand og motorens alarmstatus |
| `POST /vibrer` | Starter eller forlænger vibrationsalarmen |
| `POST /stop` | Stopper vibrationsalarmen |

ESP32-endpoints er endnu uden enhedsgodkendelse og TLS. Den nuværende løsning er
en lokal prototype; sikkerhedsopsætningen skal indgå i det videre netværksarbejde.

## Test

Den samlede funktion er manuelt afprøvet i udviklingsopstillingen med rigtig magnet.
Begge loddede enheder er desuden funktionstestet hver for sig.
Gentag testen efter montering i de endelige kabinetter:

1. Start begge ESP32'er og de to Python-programmer på Pi'en.
2. Luk boksen: `REED-01` skal vise 0/låg lukket.
3. Stil testbeholderen på plads: `AFSTAND-01` skal vise 0.
4. Log ind og opret en ny påmindelse cirka ét minut fremme.
5. Kontrollér, at lyd og vibration gentages ved tidspunktet.
6. Åbn boksen: lyden stopper lokalt, motoren stopper efter Pi'ens stopkommando,
   og hjemmesiden viser låg åbent.
7. Luk igen: den afsluttede alarm må ikke starte igen.
8. Flyt beholderen: hjemmesiden skal vise beholder fjernet.

Manuel login-test køres, mens `app.py` kører:

```bash
python test_login.py
```

Testen spørger om loginoplysninger og viser HTTP-statusser. Det er en manuel test,
ikke den krævede pytest-testsamling. Pytest-tests og dokumentation af deres resultater
er endnu en opgave, som skal færdiggøres i det fælles repository.

## Versionsstyring og resterende arbejde

Begge gruppemedlemmer skal dokumentere deres egne bidrag med commits, beskrivende
commitbeskeder og arbejdslogs i det fælles repository. Bidrag kan også omfatte
KiCad-diagrammer, netværksfiler, Linux-konfiguration og testdokumentation.
Hver person bruger sin egen Git-identitet. Code review og pull requests indgår i arbejdsplanen.

Følgende skal færdiggøres eller bekræftes før aflevering:

- Samlet databaseskema og reproducerbar installation.
- Pytest-tests og versionsfastlåste Python-afhængigheder.
- SQL-opsummering med `GROUP BY`/`HAVING` og visning på hjemmesiden.
- Projektnetværk med to routere/MLS, OSPF, VLAN, faste adresser og sikkerhedstiltag.
- Linux-hardening, rettigheder, logging, firewall og automatisk opstart.
- HTTPS og vurdering af enhedsgodkendelse.
- Sluttest i kabinetter og opdateret rapport/testlog.

Netværk og Linux er under udarbejdelse. Kravene markeres først færdige,
når de er gennemført og dokumenteret.

## Automatisk databasebackup

Cron kører `backup-medicin-db.sh` dagligt kl. 15.00 på Raspberry Pi'en. Scriptet
tager backup af PostgreSQL-databasen `medicinpaamindelse` med `pg_dump`, gemmer
dumpfilen i `/home/isak/db-backups/` og overfører den med `rsync` over SSH til
backupserveren på `192.168.40.10`. Cron skriver til `/home/isak/db-backups/cron-backup.log`.

Den 26. november 2026 hentede vi den automatiske backup fra kl. 15.00 på
backupserveren og gendannede den i en separat testdatabase på Pi'en.
Efter gendannelsen kunne vi læse 569 rækker i tabellen `sensor_events`.
