<div align="center">

<img src="frontend/public/ikon.svg" width="96" alt="">

# MAX Lite 007 för Arduino UNO Q

**Din egen hemliga agent på ett litet kretskort, med ett ansikte på LED-matrisen.**

Kortet kör appen. Modellen kör du där du vill, i Ollama, LM Studio eller en annan server med OpenAI:s API.<br>
Ingen telemetri.

[Ladda ner](https://github.com/gunler/max-lite/releases/tag/v1.3.0-uno-q) · [Installera](#installera-eller-uppdatera) · [Servern](#servern-med-modellen) · [Ansiktet](#ansiktet-på-led-matrisen) · [Kommandon](#kommandon-på-kortet) · [Kravspec](SPEC.md)

<img src="docs/bilder/chatt.png" width="860" alt="MAX 007 i hatt, solglasögon och trenchcoat svarar på en fråga om ett dokument och visar källorna under svaret">

</div>

Det här är UNO Q-versionen av [MAX Lite 007](https://github.com/gunler/max-lite/tree/MAX-Lite-007). Den versionen har modellen i samma dator, en Jetson Orin Nano eller en USB-sticka. Här ligger modellen på en annan dator i nätverket.

> [!WARNING]
> Den modell som rekommenderas är ocensurerad. Den avböjer sällan en fråga och varnar inte. Svaren kan vara olämpliga, farliga eller helt fel. Du ansvarar själv för hur du använder dem, och 007 passar inte för barn.

> [!IMPORTANT]
> Det du skriver, dina minnen, dokument och mail skickas till servern du väljer, okrypterat om adressen börjar med `http://`. Använd en server och ett nätverk du litar på.

## Vad den kan

| | |
|---|---|
| **Ansikte på kortet** | LED-matrisen visar vad som faktiskt pågår: tänker, letar, skriver, kör kod, klar eller fel |
| **Valfri modell** | Välj server, modell för samtal och modell för dokumentsökning i appen, och byt när du vill |
| **Minne** | Sparar det du berättar. Du ser, ändrar och raderar allt |
| **Dokument med källor** | PDF, Word, text och Markdown. Under svaret står filen och textstycket det bygger på |
| **Webb och Djupsök** | Söker på DuckDuckGo och svarar med länkar. Fungerade inte i provet på kortet, se [Läge](#läge) |
| **Mail** | Visar vad som väntar på dig, sammanfattar och skriver utkast, som du själv skickar |
| **Bilder** | Dra in, klistra in eller fota med mobilen. Kräver en modell med bildstöd |
| **Kod i sandlåda** | Python körs på kortet utan nätverk och utan dina filer, och bara när du trycker på **Kör** |
| **Bakgrundsjobb** | Sammanfattar långa dokument medan du chattar vidare |
| **Säkerhetskopia** | Ett kommando sparar allt i en fil, ett annat hämtar tillbaka det |

## Så hänger det ihop

```mermaid
flowchart LR
    enhet["Dator eller mobil"] -->|"hemnätverket"| app
    subgraph kort["Arduino UNO Q"]
        app["MAX Lite 007<br>FastAPI och React"] --> data[("SQLite<br>samtal, minne, dokument")]
        app -->|"socket"| lada["Sandlåda<br>inget nätverk, inga filer"]
        app -->|"Arduinos router"| led["Mikrokontrollern<br>ansiktet på LED-matrisen"]
    end
    app -->|"OpenAI:s API"| server["Din server<br>Ollama eller LM Studio"]
```

## Läge
Version 1.3. Provat på ett UNO Q med 4 GB och Ollama på en annan dator i nätverket:

- **Fungerar:** installation, chatt, Tänk efter, minne, bilder, dokument, kod i sandlådan och ansiktet på matrisen.
- **Webb:** fungerade inte i provet. DuckDuckGo svarade kortet med en robotkontroll varje gång, men tog emot samma sökning från en Windows-dator på samma nätverk. Orsaken är inte känd. Djupsök använder samma söktjänst.
- **Inte provat på kortet:** Mail, Djupsök, säkerhetskopian och LM Studio.
- **Litet:** appen tar cirka 70 MB minne, och i vila cirka 2 % av en processorkärna. Hur snabbt svaren kommer beror på din server.

Lita inte på minnet när det är viktigt, till exempel om en allergi. Modellen använde det i 62 av 63 provade svar, men inte alltid.

## Installera eller uppdatera
Du behöver ett Arduino UNO Q med Debian 13, 500 MB ledigt utrymme och en server med en modell. Kortet behöver inte Docker, pip eller Node.

Kör det här på kortet, till exempel via SSH:

```bash
curl -fL https://github.com/gunler/max-lite/releases/download/v1.3.0-uno-q/max-lite-uno-q.tar.gz | tar xz && bash max-lite-uno-q/installera.sh
```

Skriptet frågar efter kortets lösenord och skriver ut adressen, som slutar på `:8087`, och en engångskod. Första gången tar det ett par minuter extra, för då bygger kortet skissen till ansiktet. **Den ersätter den skiss som ligger på mikrokontrollern.** Saknas något av Arduinos bibliotek på kortet kan det hämtas från internet då.

Samma steg uppdaterar eller lagar en befintlig installation. Samtal, minne, dokument, utseende och valet av server rörs inte. Den förra versionen behålls tills den nya har svarat. Startar den nya inte, eller avbryts installationen, tas den förra tillbaka av sig själv. Vad som gick fel står då i `~/.local/share/max-lite-007/misslyckad-uppdatering.txt`.

## Servern med modellen
Appen frågar efter servern första gången. Skriv adressen, till exempel `192.168.1.20:11434`, tryck på **Hämta modeller** och välj. Du ändrar det senare under **Anpassa**.

Servern måste ta emot anrop från nätverket, och modellen bör ha minst 32 000 tokens i kontext. Annars kapas långa samtal.

### Ollama
Starta servern med `OLLAMA_HOST=0.0.0.0`. Hämta sedan modellerna, ungefär 5 GB:

```bash
ollama pull hf.co/llmfan46/gemma-4-E2B-it-ultra-uncensored-heretic-GGUF:Q4_K_M
```

```bash
ollama pull hf.co/gpustack/bge-m3-GGUF:Q4_K_M
```

Ge den första rätt kontext och stöd för **Tänk efter**. Spara det här som `Modelfile`:

```text
FROM hf.co/llmfan46/gemma-4-E2B-it-ultra-uncensored-heretic-GGUF:Q4_K_M
RENDERER gemma4
PARSER gemma4
PARAMETER num_ctx 32768
```

```bash
ollama create max-007:32k -f Modelfile
```

Välj `max-007:32k` för samtal och bge-m3 för dokumentsökning.

### LM Studio
Slå på **Serve on Local Network**, ladda modellen med minst 32 000 tokens i kontext och skriv adressen med porten, oftast `:1234`.

### Annat
- Andra servrar med OpenAI:s API kan fungera. Kräver servern en nyckel skriver du den i appen. Den sparas i en egen fil på kortet, visas aldrig igen och följer inte med i säkerhetskopian.
- Utan sökmodell söks dokumenten bara på ord. Appen är utprovad med bge-m3. Byter du sökmodell läses dokumenten om.
- Saknar modellen bildstöd säger appen till när du skickar en bild.

## Ansiktet på LED-matrisen
<img src="docs/bilder/ansikten.png" width="560" alt="Ansiktet i elva lägen, från redo till att servern är borta, med hatt och glasögon ritade i 13 gånger 8 punkter">

- Det är rättvänt när USB-C sitter åt höger. Sitter kortet åt andra hållet: `max-lite-007 ansikte vand`.
- Munnen följer texten medan svaret skrivs. När svaret är klart lyfter agenten på hatten.
- Efter tio minuter utan att något händer dämpas ljuset.
- Startar du en annan Arduino-app med en egen skiss försvinner ansiktet. Lägg tillbaka det med `max-lite-007 ansikte`.
- Går ansiktet inte att lägga in fungerar allt annat ändå.

## Kommandon på kortet

| Kommando | Vad det gör |
|---|---|
| `max-lite-007 kod` | Ny engångskod för att koppla en enhet |
| `max-lite-007 status` | Visar om allt är igång, ledigt minne och adresserna |
| `max-lite-007 ansikte` | Lägger tillbaka ansiktet på LED-matrisen |
| `max-lite-007 ansikte vand` | Vänder ansiktet upp och ner |
| `max-lite-007 logg` | De senaste raderna i loggen |
| `max-lite-007 sandlada` | Provar att sandlådan för kod håller tätt |
| `max-lite-007 stoppa` / `starta` | Stänger av, även efter omstart, och startar igen |
| `max-lite-007 version` | Visar versionen |
| `max-lite-007 kopia` | Sparar samtal, minne, dokument, bilder och utseende i en fil. Skriv en mapp efter för att välja plats |
| `max-lite-007 aterstall FIL` | Hämtar tillbaka allt från en sådan fil |
| `max-lite-007 avinstallera` | Tar bort allt utom samtal, minne och dokument |

## Säkerhetskopia
- Kör `max-lite-007 kopia /sökväg/till/en/annan/disk`. Utan mapp hamnar filen i din hemmapp. Det går bra medan MAX Lite är igång.
- Kör `max-lite-007 aterstall FIL` för att hämta tillbaka allt. Hela kopian kontrolleras först, och inget ändras om den är skadad.
- Kopian ersätter det du har. Det gamla flyttas till en egen mapp, `data-fore-…` i `~/.local/share/max-lite-007`, som du själv tar bort när allt ser rätt ut.
- Kopplade enheter och serverns nyckel är inte med i kopian. De som är kopplade när du återställer förblir kopplade. På ett nytt kort kopplar du dem med `max-lite-007 kod`.
- Kopian är inte krypterad. Den som har filen kan läsa allt.

## Personlighet och minne
- Första gången frågar figuren vad den ska heta, hur den ska se ut och hur den ska låta. Allt går att ändra under **Anpassa**, och gäller på alla enheter.
- Den sparar det du ber den komma ihåg och varaktiga saker du berättar. Kvittot **Sparat i minnet** syns i chatten, med en knapp för att ångra.
- Under **Anpassa** ser, ändrar och raderar du minnena. Assistenten kan bara lägga till, inte ta bort.
- Appen letar efter något att spara innan svaret, när du skriver något om dig själv. Svaret börjar därför lite senare då.
- Allt i minnet skickas med i varje fråga. Därför ryms högst 6 000 tecken.
- Det du raderar skrivs över i databasen, och går inte att läsa ur filen efteråt. Säkerhetskopior du redan gjort har det kvar.
- Text du redan skrivit i ett samtal finns kvar där även om minnet raderas.

## Dokument och bilder
- Dra in filen i fönstret, klistra in den, eller tryck på **+**. På mobilen kan du fota direkt.
- Biblioteket tar PDF, Word (.docx), text och Markdown, högst 50 MB och 1 000 sidor. Högst 100 sidor får vara inskannade, för de läses en i taget som bilder.
- Appen letar i biblioteket vid varje fråga, utom när du skickar en bild. Tryck på **Fråga** vid ett dokument för att bara fråga om det.
- Följdfrågor som "berätta mer om det" söker också på det du frågade innan. Byter du ämne söker appen bara på den nya frågan.
- Under svaret finns **källor** med fil, sida och textstycke. Appen väljer dem genom att jämföra svaret med dokumenten, så ibland är någon med i onödan. Jämför siffror och koder där, för modellen kan läsa fel.
- Ett dokument på högst ungefär fem sidor läses helt när du har valt det. I längre dokument läses bara de fem stycken som passar bäst, så använd **Sammanfatta** för en lång fil.
- Högst fyra bilder per fråga. De sparas i samtalet och raderas med det.
- Raderar du ett dokument finns textstycken som redan använts kvar som källor i samtalen.

## Kod
- Slå på **Tänk efter** när du ber om kod. Appen föreslår det. Svaret tar längre tid men blir oftare rätt.
- Varje kodblock går att kopiera och ladda ner. Python går också att köra. Inget körs förrän du trycker på **Kör**, varje gång.
- Koden körs i en låst sandlåda på kortet: utan nätverk, utan dina filer, högst 20 sekunder och med 300 MB minne. Bara Pythons standardbibliotek finns där, och inget sparas efteråt.
- Kraschar koden kan du trycka på **Be om rättning**. Assistenten får se vad koden skrev ut när du ställer nästa fråga.
- Installationen provar att sandlådan håller tätt. Gör den inte det stängs den av, och då går kod inte att köra alls.
- Att koden körs utan fel betyder inte att den räknar rätt. Kontrollera resultatet.

## Bakgrundsjobb
- **Sammanfatta** vid ett dokument läser hela filen, del för del. Hur lång tid det tar beror på din server. Enstaka uppgifter kan falla bort, så sök i dokumentet när en detalj är viktig.
- **Skicka i bakgrunden** syns när **Tänk efter** är på. Svaret kommer när det är klart, och du kan chatta i ett annat samtal så länge.
- Ett jobb körs åt gången, och högst 20 får vänta. Chatten går alltid före: jobbets pågående steg avbryts och görs om när chatten är tyst.
- Förloppet syns under figuren. När ett jobb är klart säger figuren till, och fliken visar antalet, till exempel "(1) Max". Mobilen får ingen notis när sidan är stängd.
- Jobb fortsätter efter en omstart. Stoppar du ett jobb försvinner också frågan.

## Bra att veta
- Appen nås med okrypterad HTTP. Använd den bara på ett nätverk du litar på.
- Samtal, minne, dokument och bilder ligger på kortet, i `~/.local/share/max-lite-007/data`.
- Appen anropar servern du valt. Till internet går den bara när du slår på Webb eller Djupsök, eller ansluter din mail. Med Webb skickas sökorden till DuckDuckGo och sidorna i träfflistan hämtas. Frågan, minnet och dokumenten skickas inte dit.
- Ansluter du din mail hämtas inkorgen var tionde minut, krypterat och skrivskyddat. Mailen läses av modellen på din server. Svar går genom din mailleverantör när du trycker på Skicka. Lösenordet ligger i en egen fil på kortet och följer inte med i säkerhetskopian.

## Ansluta mail
Ett konto i taget. Öppna **Mail** i appen och välj:

- **Gmail:** skapa ett applösenord hos Google. Länken finns i appen.
- **Annan mail:** skriv leverantörens servrar för IMAP och SMTP. Anslutningen måste vara krypterad. POP fungerar inte.
  Svar du skickar syns i appen, men kanske inte i Skickat hos leverantören.
- **Hotmail, Outlook.com, Live och MSN:** Microsoft tar inte emot lösenord från mailprogram. Du loggar in hos Microsoft med
  en kod från appen, och appen måste vara registrerad där. Det gör du en gång:
  1. Logga in på [entra.microsoft.com](https://entra.microsoft.com). Microsoft kan kräva att du först skaffar ett Azure-konto.
  2. Välj App registrations, New registration. Skriv ett namn och välj **Personal accounts only**.
  3. Öppna Authentication och slå på **Allow public client flows**.
  4. Öppna API permissions och lägg till **IMAP.AccessAsUser.All** och **SMTP.Send** som Delegated permissions. De finns under
     Office 365 Exchange Online. Hittar du dem inte, prova utan.
  5. Kopiera **Application (client) ID** och klistra in det som Program-ID i appen. Det är inte hemligt.
  6. Slå på IMAP på outlook.com: Inställningar, E-post, Vidarebefordran och IMAP.

## Utveckla
Backend i `backend/` (Python 3.12 eller 3.13, FastAPI), gränssnitt i `frontend/` (React), installation i `installation/`.

```powershell
cd backend; uv run pytest -n 4
```

```powershell
cd frontend; npm test
```

Bygg paketet på en Windows-dator med Node och uv, kopiera det till kortet och installera som ovan:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\paketera.ps1
```

```powershell
scp dist\max-lite-uno-q.tar.gz arduino@192.168.1.50:
```

Prova installation och återgång utan ett kort, i Git Bash:

```bash
bash scripts/prov-uppdatering.sh
```

| Fil eller mapp | Innehåll |
|---|---|
| `backend/src/max_lite/llm.py` | Pratar med servern, `server.py` sparar valet |
| `backend/src/max_lite/matrix.py` | Ritar ansiktet och skickar det till skissen |
| `installation/ansikte/` | Skissen på mikrokontrollern, som bara visar det den får |
| `frontend/` | Webbgränssnittet och figuren |
| `scripts/paketera.ps1` | Bygger paketet |

Skripten för USB-stickan, Windows och Jetson finns kvar i repot men används inte på den här grenen.

## Licens
Koden i det här repot har [MIT-licensen](LICENSE). Modellerna, motorn, Python och de andra öppna program som hämtas eller följer med i paketen har egna licenser.
