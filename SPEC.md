# Kravspec: personlig assistent för Jetson

Arbetsnamn: **MAX Lite**. Etapp 1–6 är byggda och provade av Per.

## 1. Idé
En liten personlig assistent som bor på en Jetson Orin Nano (8 GB). Per öppnar den i webbläsaren på datorn
eller mobilen och möts av en levande figur i samma stil som MAX-botarna. Den minns Per, läser dokument och
bilder, svarar på frågor och skriver kod som den kan provköra. Allt stannar på Jetson.

**Ingår inte:** mail, kalender, kontoret, ljud, flera botar, flera användare, molntjänster, telemetri.

## 2. Funktioner

| Del | Krav |
|---|---|
| Figuren | Stor och i centrum. Visar vad som faktiskt pågår: vilar, lyssnar, letar, läser, tänker, skriver, kör kod, klar, fel |
| Första starten | Per väljer namn, färg, accessoar och ton. Allt går att ändra senare |
| Chatt | Svaret strömmar. Samtal sparas och går att söka i och radera. Går att avbryta |
| Tänk efter | Snabbt svar är standard. En knapp slår på tänkande. Vid kod föreslår appen det |
| Minne | Sparar det Per berättar. Per kan se, ändra och radera allt |
| Dokument | Dra in PDF, Word, text och Markdown i ett bibliotek. Svaret visar källans fil och textstycke |
| Bilder | Dra in, klistra in eller fota med mobilen. Inskannade PDF-sidor läses som bilder |
| Kod | Visas med kopiera och ladda ner. Python körs i sandlådan först efter Pers ja, varje gång |
| Bakgrundsjobb | En kö. Chatten går före. Figuren visar att ett jobb pågår och säger till när det är klart |

## 3. Modeller

| Uppgift | Val |
|---|---|
| Chatt och bilder | Nemotron 3.5 Bolt E2B Q4_K_M med bildtillägg Q8, kontext 36 864 |
| Dokumentsökning | BGE-M3 Q4_K_M, kombinerat med nyckelord |
| Motor | llama.cpp i Docker, låst till den containerversion som provades |

Per valde BGE-M3 för dokumentsökningen 2026-12-23. Med provdokumenten kom rätt stycke först för 19 av 19 frågor, mot 14 av 19 med EmbeddingGemma 2. EmbeddingGemma 2 klarar även bild och ljud, och kan läggas till om sådan sökning behövs.

## 4. Teknik
- **Backend:** Python, FastAPI och SQLite, som tjänst i systemd.
- **Gränssnitt:** React och TypeScript. Byggs i förväg, så Jetson behöver inte Node.
- **Figuren** kopieras från MAX (`src/island/Mascot.tsx` och `src/island/mascot`).
- **Eget repo.** Delar från MAX kopieras, och rättningar följer inte med automatiskt.
- **Minnesmål:** minst 1 GB ledigt med allt igång. Uppmätt med modellerna laddade: 2,1 GB.

### Lärdomar från proven
- Högst ett tiotal verktyg med enkla argument.
- Svarar modellen med tom text visar appen verktygets kvitto.
- Temperatur 0,2 utan tänkande.
- E2B säger gärna att något är gjort utan att ha använt verktyget, eller skriver anropet som text. Därför
  bestämmer appen när något ska göras och ställer en egen fråga med fast svarsformat (`memory.find`).
- Prova alltid på E2B på Jetson. E4B på datorn klarade minnet när E2B inte gjorde det.
- Exakta koder och siffror kan bli fel. Därför visas alltid källan bredvid svaret.

## 5. Säkerhet
- Modellservrarna lyssnar bara på `127.0.0.1`. Endast webbgränssnittet nås från nätverket.
- Varje enhet kopplas en gång med en engångskod som visas på Jetson. Enheter går att koppla bort.
- Trafiken är okrypterad HTTP i första versionen, så den ska bara användas på ett nätverk Per litar på.
- Sandlådan: inget nätverk, ingen åtkomst till filer, låst minne, låst tid och inga rättigheter.
- Backend får inte styra Docker, för det ger i praktiken höga rättigheter på Jetson. Sandlådan startas i stället
  av systemd när backend ansluter till en socket. Kod från modellen körs aldrig utanför sandlådan. Klarar
  sandlådan inte provet vid installationen är den avstängd.
- Efter installationen görs inga anrop till internet.
- Stickans data kan låsas med ett lösenord (byggt 2026-12-23): databasen med SQLCipher, filerna med AES-GCM. Nyckeln
  är slumpad och låst med lösenordet genom scrypt. Installationen på Jetson har inget lösenord, för den startar av sig själv.
- Det som raderas skrivs över i databasen (`secure_delete`).

## 6. Installation
Ett kommando på en Jetson med JetPack 7.2.1:
1. kontrollerar JetPack, minne, disk och Docker
2. hämtar container, modeller, backend och gränssnitt, och kontrollerar filerna mot kontrollsummor
3. startar allt och ser till att det startar automatiskt
4. skriver ut adressen och engångskoden

Samma kommando ska gå att köra igen för att laga eller uppdatera, utan att röra samtal, minne och dokument.
Det finns också ett kommando för att avinstallera. Körning från USB-sticka beskrivs i avsnitt 7.

## 7. Etapper
Stopp efter varje etapp för Pers OK.

1. **Figur och chatt.** Repo, installation, enhetskoppling, figuren och strömmande chatt på Jetson.
2. **Personlighet.** Första starten, utseende, ton och minne.
3. **Dokument och bilder.** Bibliotek, sökning med källor och bildfrågor.
4. **Kod.** Tänk efter, kodblock och sandlåda. Sandlådan ska gå att byta ut, för stickan kan inte räkna med Docker.
5. **Bakgrundsjobb.** Kö, förlopp och besked när det är klart. Två slags jobb: sammanfatta ett helt dokument, och
   en fråga med Tänk efter. Skriver Per i chatten avbryts jobbets steg och görs om när chatten är tyst.
6. **USB-sticka.** Byggs när Per är nöjd med funktionerna på Jetson (beslutat 2026-12-23). Program, modeller och
   data ligger på stickan, och inget installeras på datorn. Jetson först, sedan laptop med Windows, utan GPU eller
   med GPU från AMD, Intel eller Nvidia. Installationen på Jetson finns kvar bredvid stickan.
   Jetson-delen är byggd (`max-lite sticka` och `starta-jetson.sh`) och Per har provat den på en riktig sticka: 25 tokens/s, samma som installerad.
   Windows-delen är byggd (`scripts/paketera-windows.ps1`, `Starta-Windows.cmd`): llama.cpp med Vulkan, med processorn
   som reserv. Provad från stickan på Pers dator (Intel Arc B570)
   med chatt, bild och dokument, och av Per på Nvidia, AMD och bara processor.
   Sandlådan på Windows (`winbox.py`) är Windows egen appisolering, AppContainer av det striktaste slaget, utan
   administratör. Koden får ett eget Python i en tillfällig mapp på datorn och når varken nätverk, filer, skärm,
   urklipp eller andra program. Den kan läsa Windows register, men inte ändra det, för annars startar inte Python.
   Den provas vid varje start med en betesfil på stickan. Den håller även mot stickan, trots att exFAT saknar filrättigheter.
   `MAX-Lite-sticka.exe` (`scripts/paketera-installer.ps1`) gör en sticka på en Windows-dator utan Jetson. Programmet
   ligger i filen, modellerna hämtas från samma låsta adresser som på Jetson. Jetsons motor (1 GB) är inte med: den lägger
   `max-lite sticka` till.
   På Windows ligger MAX Lite på port 8760: på en AMD-dator visades llamas egen sida i stället för MAX Lite på 8080.
   Provat 2026-12-23 med `scripts/prov-utan-docker.sh`: modellerna går att köra på Jetson utan Docker, från disken,
   med 25,6 tokens/s. Programmet tar cirka 0,8 GB.

## 8. Klart när
- Installationen fungerar på en nyinstallerad Jetson med ett kommando.
- Första ordet kommer inom 5 s i ett pågående samtal.
- Minst 80 % rätt i provens uppgifter, körda genom den färdiga appen.
- Ett dygns drift utan omstart och med minst 1 GB ledigt minne.
