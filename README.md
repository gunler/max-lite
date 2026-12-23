# MAX Lite

En personlig assistent som bor på en Jetson Orin Nano (8 GB). Allt körs lokalt. Kraven finns i [SPEC.md](SPEC.md).

**Läge:** alla sex etapper är klara. Alla funktioner finns. USB-stickan fungerar på Jetson. Windows-delen fungerar från stickan på Intel Arc B570, Nvidia, AMD och bara processor. Sandlådan för Windows håller från stickan.

## Installera eller uppdatera
Du behöver JetPack 7, 8 GB minne och upp till 19 GB ledigt utrymme.

1. Bygg paketet på Windows-datorn (kräver Node och uv):

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\paketera.ps1
   ```

2. Kopiera det till din Jetson:

   ```powershell
   scp dist\max-lite.tar.gz max@jetson:
   ```

3. Installera på din Jetson:

   ```bash
   tar xzf max-lite.tar.gz && bash max-lite/installera.sh
   ```

Skriptet skriver ut adressen och en engångskod. Samma steg uppdaterar eller lagar en befintlig installation. Samtal, minne, dokument och utseende rörs inte.

## Kommandon på din Jetson

| Kommando | Vad det gör |
|---|---|
| `max-lite kod` | Ny engångskod för att koppla en enhet |
| `max-lite status` | Visar om allt är igång, ledigt minne och adresserna |
| `max-lite logg` | De senaste raderna i loggen |
| `max-lite sandlada` | Provar att sandlådan för kod håller tätt |
| `max-lite stoppa` / `starta` | Stänger av och frigör minnet, även efter omstart, och startar igen |
| `max-lite kopia` | Sparar samtal, minne, dokument, bilder och utseende i en fil. Skriv en mapp efter för att välja plats |
| `max-lite aterstall FIL` | Hämtar tillbaka allt från en sådan fil |
| `max-lite sticka` | Gör eller uppdaterar en USB-sticka som kör utan installation |
| `max-lite avinstallera` | Tar bort allt utom samtal, minne och dokument |

## Säkerhetskopia
- Kör `max-lite kopia /sökväg/till/en/annan/disk`. Utan mapp hamnar filen i din hemmapp. Det går bra medan MAX Lite är igång.
- Kör `max-lite aterstall FIL` för att hämta tillbaka allt. Hela kopian kontrolleras först, och inget ändras om den är skadad.
- Kopian ersätter det du har. Det gamla flyttas till en egen mapp, `data-fore-…` i `~/.local/share/max-lite`, som du själv tar bort när allt ser rätt ut.
- Kopplade enheter är inte med i kopian. De som är kopplade när du återställer förblir kopplade. På en ny Jetson kopplar du dem med `max-lite kod`.
- Kopian är inte krypterad. Den som har filen kan läsa allt.

## Personlighet och minne
- Första gången frågar figuren vad den ska heta, hur den ska se ut och hur den ska låta. Allt går att ändra under **Anpassa**, och gäller på alla enheter.
- Den sparar det du ber den komma ihåg och varaktiga saker du berättar. Kvittot **Sparat i minnet** syns i chatten, med en knapp för att ångra.
- Under **Anpassa** ser, ändrar och raderar du minnena. Assistenten kan bara lägga till, inte ta bort.
- Appen letar efter något att spara innan svaret, när du skriver något om dig själv. Svaret börjar därför lite senare då.
- Allt i minnet skickas med i varje fråga. Därför ryms högst 6 000 tecken.
- Text du redan skrivit i ett samtal finns kvar där även om minnet raderas.

## Dokument och bilder
- Dra in filen i fönstret, klistra in den, eller tryck på **+**. På mobilen kan du fota direkt.
- Biblioteket tar PDF, Word (.docx), text och Markdown, högst 50 MB och 1 000 sidor. Högst 100 sidor får vara inskannade, för de läses en i taget som bilder.
- Appen letar i biblioteket vid varje fråga, utom när du skickar en bild. Tryck på **Fråga** vid ett dokument för att bara fråga om det.
- Under svaret finns **källor** med fil, sida och textstycke. Appen väljer dem genom att jämföra svaret med dokumenten, så ibland är någon med i onödan. Jämför siffror och koder där, för modellen kan läsa fel.
- Ett dokument på högst ungefär fem sidor läses helt när du har valt det. I längre dokument läses bara de fem stycken som passar bäst, så använd **Sammanfatta** för en lång fil.
- Högst fyra bilder per fråga. De sparas i samtalet och raderas med det.
- Raderar du ett dokument finns textstycken som redan använts kvar som källor i samtalen.

## Kod
- Slå på **Tänk efter** när du ber om kod. Appen föreslår det. Svaret tar längre tid men blir oftare rätt.
- Varje kodblock går att kopiera och ladda ner. Python går också att köra. Inget körs förrän du trycker på **Kör**, varje gång.
- Koden körs i en låst sandlåda på din Jetson: utan nätverk, utan dina filer, högst 20 sekunder och med 300 MB minne. Bara Pythons standardbibliotek finns där, och inget sparas efteråt.
- Kraschar koden kan du trycka på **Be om rättning**. Assistenten får se vad koden skrev ut när du ställer nästa fråga.
- Installationen provar att sandlådan håller tätt. Gör den inte det stängs den av, och då går kod inte att köra alls.
- Att koden körs utan fel betyder inte att den räknar rätt. Kontrollera resultatet.

## Bakgrundsjobb
- **Sammanfatta** vid ett dokument läser hela filen, del för del. Räkna med ungefär 15–20 sekunder för varje del på 12 000 tecken. Enstaka uppgifter kan falla bort, så sök i dokumentet när en detalj är viktig.
- **Skicka i bakgrunden** syns när **Tänk efter** är på. Svaret kommer när det är klart, och du kan chatta i ett annat samtal så länge.
- Ett jobb körs åt gången, och högst 20 får vänta. Chatten går alltid före: jobbets pågående steg avbryts och görs om när chatten är tyst.
- Förloppet syns under figuren. När ett jobb är klart säger figuren till, och fliken visar antalet, till exempel "(1) Max". Mobilen får ingen notis när sidan är stängd.
- Jobb fortsätter efter en omstart. Stoppar du ett jobb försvinner också frågan.

## USB-sticka
Stickan kör MAX Lite på en Jetson med JetPack 7, eller en dator med Windows, utan att något installeras. Program, modeller och data ligger på stickan.

1. Använd en sticka på minst 16 GB, helst snabb USB 3, formaterad som exFAT.
2. Sätt i den i en Jetson där MAX Lite är installerat, och kör `max-lite sticka`. Den formaterar inte, och annat på stickan rörs inte.
3. Starta med `bash /sökväg/till/stickan/MAX-Lite/starta-jetson.sh`. Är MAX Lite igång på datorn, kör `max-lite stoppa` först.
4. Stoppa med Ctrl+C, vänta på "Stoppat" och mata ut stickan.

**Lägg till Windows på stickan.** Sätt i den i Windows-datorn och byt `F:` mot stickans bokstav:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\paketera-windows.ps1 -Sticka F:
```

Dubbelklicka sedan på `Starta-Windows` i mappen `MAX-Lite` på stickan. Grafikkort från AMD, Intel eller Nvidia används om det går, annars processorn. Bara den egna datorn når MAX Lite, om du inte startar med `--natverk`. Sandlådan för kod provas av sig själv vid varje start och stängs av om den inte håller tätt. Den behöver ingen administratör. Program som använder `asyncio`, `tkinter` eller `ctypes` går inte att köra i den.

- Kör `max-lite sticka` igen för att uppdatera. Stickans samtal, minne och dokument rörs inte.
- Stickan har egna enheter och egna data. Inget synkas med installationen.
- För att köra kod behövs administratörslösenordet vid varje start. Sandlådan läggs in tillfälligt och tas bort vid stopp.
- Stickan är inte krypterad. Den som hittar den kan läsa allt på den.

## Bra att veta
- Trafiken är okrypterad HTTP. Använd den bara på ett nätverk du litar på.
- Samtal, minne, dokument och bilder ligger i `~/.local/share/max-lite/data`.
- Efter installationen görs inga anrop till internet.

## Utveckla
Backend i `backend/` (Python 3.12, FastAPI), gränssnitt i `frontend/` (React), installation i `installation/`.

```powershell
cd backend; uv run pytest -n 4
```

```powershell
cd frontend; npm test
```

Figuren i `frontend/src/figure` är kopierad från MAX Stabsassistent. Rättningar följer inte med automatiskt.
