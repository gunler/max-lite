# Kravspec: personlig assistent för Jetson

Arbetsnamn: **MAX Lite**. Etapp 1–6 är byggda och provade av Per. Etapp 8, Webb, och 9, Mail, är byggda och ingår i 1.0.0. Etapp 7, Android, är påbörjad.

## 1. Idé
En liten personlig assistent som bor på en Jetson Orin Nano (8 GB). Per öppnar den i webbläsaren på datorn
eller mobilen och möts av en levande figur i samma stil som MAX-botarna. Den minns Per, läser dokument och
bilder, svarar på frågor och skriver kod som den kan provköra. Allt stannar på Jetson,
utom sökorden när Per själv slår på Webb och, om Per ansluter sin mail, mailen som hämtas och svaren Per skickar.

**Ingår inte:** kalender, kontoret, ljud, flera botar, flera användare, molntjänster, telemetri.

## 2. Funktioner

| Del | Krav |
|---|---|
| Figuren | Stor och i centrum. Visar vad som faktiskt pågår: vilar, lyssnar, letar, läser, tänker, skriver, kör kod, klar, fel |
| Första starten | Per väljer namn, färg, accessoar och ton. Allt går att ändra senare |
| Chatt | Svaret strömmar. Samtal sparas och går att söka i och radera. Går att avbryta |
| Tänk efter | Snabbt svar är standard. En knapp slår på tänkande. Vid kod föreslår appen det |
| Minne | Sparar det Per berättar. Per kan se, ändra och radera allt |
| Dokument | Dra in PDF, Word, text och Markdown i ett bibliotek. Svaret visar källans fil och textstycke |
| Webb | En knapp per fråga, av från början. Appen söker, läser sidorna och visar källorna med länk. Sökorden syns medan den söker |
| Djupsök | Flera sökningar i bakgrunden och en rapport med källor per avsnitt |
| Mail | Inkorgen från Gmail, Hotmail eller en egen mailserver, sorterad efter vad som väntar på Per, med etikett och sammanfattning. Svarsutkast och påminnelser |
| Bilder | Dra in, klistra in eller fota med mobilen. Inskannade PDF-sidor läses som bilder |
| Kod | Visas med kopiera och ladda ner. Python körs i sandlådan först efter Pers ja, varje gång |
| Bakgrundsjobb | En kö. Chatten går före. Figuren visar att ett jobb pågår och säger till när det är klart |

## 3. Modeller

| Uppgift | Val |
|---|---|
| Chatt och bilder | Gemma 4 E2B ultra-uncensored-heretic (ocensurerad, bara på grenen MAX-Lite-007) Q4_K_M med bildtillägg BF16, kontext 36 864 |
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
- Efter installationen gör appen inga egna anrop till internet. Undantaget är Webb, som är av från början: med den på skickas
  sökorden till DuckDuckGo och sidorna i träfflistan hämtas. Frågan, minnet och dokumenten skickas inte.
  Sökorden skrivs av modellen ur samtalet, så något ur det kan följa med. Därför visas de.
- Mail är av tills Per ansluter den. Då hämtar appen inkorgen var tionde minut över IMAP med TLS. Inkorgen öppnas
  skrivskyddad, så inget där kan ändras eller markeras som läst. Mailen sorteras av modellen på Jetson.
- Svar skickas över SMTP med TLS (`outbox.py`), bara när Per trycker på Skicka, och bara till adressen som står på knappen.
  Modellen skriver utkast men kan inte skicka. Samma svar skickas inte två gånger.
- För Gmail tar appen bara emot ett applösenord. För Hotmail loggar Per in hos Microsoft med en kod, så appen ser aldrig
  lösenordet utan får en nyckel som bara gäller mail. Egna servrar måste ha TLS och giltigt certifikat, annars skickas
  inget lösenord. Lösenordet eller nyckeln ligger i `mail.key` med rättigheterna 0600, utanför databasen och
  säkerhetskopian. På Jetson är filen inte krypterad, på en sticka med lösenord är den det.
- Mail är skrivna av främlingar. Modellen får bara sätta etikett, behov och sammanfattning
  och skriva utkast. Vill mailet ha svaret till en annan adress än avsändarens varnar appen. Mailet visas som ren text utan
  länkar och bilder, och avsändarens adress står alltid bredvid namnet.
- Websidor är skrivna av främlingar. Modellen får dem bara som text, och appen hämtar aldrig något från hemnätet åt dem.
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
   `MAX-Lite-sticka.exe` och `MAX-Lite-007-sticka.exe` (`scripts/paketera-installer.ps1`, en per gren) gör en sticka för
   både Windows och Jetson på en Windows-dator (beslutat 2026-12-25). Allt som skiljer de två åt står i
   `installation/variant.sh`. Motorn till Jetson tas ur samma bild som installationen använder, och varje fil är låst i
   `installation/motor.txt`.
   `starta-jetson.sh` frågar om MAX Lite ska köras från stickan eller installeras. Installationen tar modeller och motor
   från stickan, utan internet. De två är skilda installationer, och bara en är igång åt gången på Jetson.
   På Windows ligger MAX Lite på port 8760 och 007 på 8767: på en AMD-dator visades llamas egen sida i stället för MAX Lite
   på 8080. På Jetson ligger MAX Lite på 8080 och 007 på 8087.
   Provat 2026-12-23 med `scripts/prov-utan-docker.sh`: modellerna går att köra på Jetson utan Docker, från disken,
   med 25,6 tokens/s. Programmet tar cirka 0,8 GB.

7. **Android.** Allt körs på telefonen. Påbörjad 2026-12-23 på grenen `android`, där planen och mätningarna står.

8. **Webb.** Beslutat 2026-12-23, efter förebild av Odysseus. Bara idéerna: Odysseus är AGPL och MAX Lite är MIT,
   så ingen kod kopieras.
   - **8a. Websök.** Byggd 2026-12-23 (`web.py`). Knappen Webb under rutan. Modellen skriver sökorden, appen söker på
     DuckDuckGo utan nyckel, läser de fyra första sidorna (även PDF) och ger modellen de bästa utdragen. Källorna står
     under svaret med länk. Provad 2026-12-24 med E2B på Jetson, genom en tunnel från Pers dator: 9 av 11
     svar rätt eller ärligt "finns inte i texten", på cirka 8–12 s. E2B misstolkar ibland tabeller, som en lista med
     Pythonversioner eller regn timme för timme. Därför visas källorna alltid.
     Per godkände den 2026-12-24.
   - **8b. Djupsök.** Byggd 2026-12-24 (`research.py`), ett bakgrundsjobb. Med Webb på syns "Djupsök i bakgrunden". Modellen
     delar upp frågan i högst fyra delfrågor, appen söker och modellen svarar på en i taget. Sedan frågar appen vad som
     fattas och söker på högst två till. Appen sätter ihop rapporten: svaret först, ett avsnitt per delfråga med källor,
     och vad den inte hittade. Det som är läst finns kvar efter en omstart. Provad med E2B på Jetson genom en tunnel, cirka
     två minuter. Per godkände den 2026-12-24.
9. **Mail.** Inkorg över IMAP och SMTP med sortering, etiketter, sammanfattningar, påminnelser och svarsutkast. Per valde Gmail
   först. Två delar, med stopp efter varje:
   - **9a. Läsa.** Byggd 2026-12-24 (`mail.py`). De 50 senaste mailen från högst 30 dagar, i grupperna Väntar på dig, Att läsa och
     Reklam. Det som lämnar inkorgen hos Google försvinner här också. Bilagor visas bara med namn. Provad med påhittade mail
     och E2B på Jetson genom en tunnel: behovet rätt på 29 av 32, etiketten på 27.
     Missarna är att hämta, boka och lämna tillbaka, som hamnar i Att läsa. Godkänd av Per 2026-12-24.
   - **9b. Svara och påminna.** Byggd 2026-12-24. Per skriver kort vad svaret ska vara, modellen gör ett utkast, Per ändrar och
     trycker på Skicka. Svaret går bara till en mottagare, utan bilagor. Ett mail kan markeras som klart eller läggas undan till
     en tid. Påminnelsen syns i appen, inte som avisering i telefonen. Provad med påhittad Gmail.
     Modellen får bara Pers egna ord, inte mailet: fick den se mailet hittade E2B på löften, som att moms ingår i priset.
     Därför måste Per säga vad svaret är. Provad med E2B på Jetson. Ett riktigt svar genom Gmail återstår.

   - **9c. Mail i chatten.** Per bad om den 2026-12-24 (`mailchat.py`). Per frågar om inkorgen eller ett mail i chatten, eller trycker
     på Prata om mailet. Appen väljer mailen efter namn och ord, inte modellen. Mailet står vid rutan tills Per tar bort det.
     "Svara att …" ger ett utkast i chatten som Per kan ändra, även med "gör det kortare", och skickar med knappen under.
     Saknas svaret frågar appen. Modellen läser mailet när Per frågar om det, men inte när den skriver utkastet.
     Listan över inkorgen skriver appen själv: E2B tappade hälften av mailen. Efter mail om lösenord och konton varnar appen, för
     E2B förde vidare ett bluffmails uppmaning som sitt eget råd. Provad med E2B på Jetson 2026-12-24, 0,5–4 s per svar.
     Mailens text sparas inte i samtalet, länkar i mail visas inte för modellen, och inget ur ett mail blir sökord för Webb.
   - **9d. Hotmail och egen mailserver.** Per bad om den 2026-12-24 (`mailserver.py`, `microsoft.py`). Ett konto i taget. Egen server
     tar IMAP (993, eller 143 med STARTTLS) och SMTP (465, annars STARTTLS), och båda provas innan något sparas. POP är inte byggt:
     det saknar läst-markering och hållbara nummer på mailen. Microsoft slutade ta emot lösenord 2024, så Hotmail kräver ett
     program-ID som Per registrerar en gång. Det kan byggas in i `microsoft.APP`. Provad med påhittade servrar, och mot Microsofts
     riktiga servrar utan konto. En riktig inloggning återstår.

10. **UNO Q med egen server** (grenen `uno-q-007`, bestämd av Per 2026-12-28). MAX Lite 007 på en Arduino UNO Q. Inga modeller
    körs på kortet: Per väljer en server med OpenAI:s API, till exempel Ollama eller LM Studio. Därför gäller inte avsnitt 3, och
    inte regeln om `127.0.0.1`, på den här grenen. Samtal, dokument och mail skickas till servern Per har valt.
    - **10a. Valfri server.** Adress, nyckel, chattmodell och sökmodell väljs i appen (`server.py`). Nyckeln ligger i
      `server.key` (0600), följer inte med i kopior och visas aldrig. Utan sökmodell söks dokumenten bara på ord. Servrarna
      skiljer sig åt, så `llm.py` provar några sätt att fråga och minns det som gick. Bygger på: bge-m3 som sökmodell, för
      gränsen `MIN_LIKENESS` är mätt med den.
    - **10b. Installation på UNO Q.** Ett kommando på kortets Debian, utan Docker, modeller och krav på Jetson. Python-delarna
      är byggda för kortets Python 3.13 (Debian 13). `scripts/paketera.ps1` gör `dist/max-lite-uno-q.tar.gz`, 25 MB. Skripten för
      sticka, Windows och Jetson används inte på den här grenen. Provat på Pers kort (4 GB) 2026-12-28 utan installation, mot en
      låtsasserver: chatt och dokument fungerar, start på 7 s, programmet tar 68 MB. Sandlådan och tjänsten återstår, för de
      kräver administratörsrätt.
    - **10c. Prov på kortet.** Installerat på Pers kort 2026-12-28: sandlådan håller tätt, tjänsten tar cirka 50 MB och 2,9 GB är
      ledigt. Med `max-007:32k` och bge-m3 i Ollama på Jetson fungerar chatt, tänkande, bilder, dokument och kod. Instruktionen om
      att vara ocensurerad fick modellen att bortse från minnet. Nu påminner appen om det bredvid frågor som handlar om
      användaren (`prompt.RECALL`), och det gav rätt svar 125 av 126 gånger. README är skriven.
      Webbsökningen fungerar inte från kortet: DuckDuckGo svarar 202 (robotkontroll) fem gånger av fem, men 200 från en
      Windows-dator på samma nätverk, med samma anrop och även med Python 3.13. Appen ska inte maskeras för att ta sig förbi.
      Webb och mail återstår.
    - **10d. Ansiktet på LED-matrisen.** 13 x 8 punkter med hatt och glasögon visar det som verkligen pågår, som figuren i appen:
      vilar, tänker, letar, granskar bild, skriver (munnen följer texten), kör kod, jobbar i bakgrunden, klar, fel, servern borta.
      Bilderna ritas i `matrix.py` och skickas genom Arduinos router till skissen i `installation/ansikte`, som installationen
      bygger på kortet. Rättvänt med USB-C åt höger, `max-lite-007 ansikte vand` vänder. Fel där stoppar inget annat.
      Provat på Pers kort 2026-12-28: fungerar, och hela tjänsten tar i vila cirka 2 % av en kärna och 72 MB.
    - **10e. Bättre minne (1.4.0).** Per bad om den 2026-12-31. Minnet sparar inte längre det som snart är över, som "just nu" och
      "idag", om Per inte ber om det. Motorbytet på Jetson berör inte kortet. Inte provat på kortet än.

## 8. Klart när
- Installationen fungerar på en nyinstallerad Jetson med ett kommando.
- Första ordet kommer inom 5 s i ett pågående samtal.
- Minst 80 % rätt i provens uppgifter, körda genom den färdiga appen.
- Ett dygns drift utan omstart och med minst 1 GB ledigt minne.
