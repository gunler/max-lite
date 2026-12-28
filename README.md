<div align="center">

<img src="frontend/public/ikon.svg" width="96" alt="">

# MAX Lite

**En personlig assistent som bor hemma hos dig, på en Jetson Orin Nano.**

Den minns dig, läser dina dokument och bilder, svarar på frågor och skriver kod.<br>
Allt körs lokalt. Inget moln, ingen telemetri.

[Installera](#installera-eller-uppdatera) · [Kommandon](#kommandon-på-din-jetson) · [USB-sticka](#usb-sticka) · [Mac](#mac) · [Android](https://github.com/gunler/max-lite/releases/tag/v1.4.1-android) · [UNO Q](https://github.com/gunler/max-lite/releases/tag/v1.3.0-uno-q) · [007](#max-lite-007) · [Kravspec](SPEC.md)

<a href="docs/film/max-lite.mp4"><img src="docs/film/max-lite.gif" width="640" alt="Klipp ur reklamfilmen för MAX Lite"></a>

[Se filmen med ljud](docs/film/max-lite.mp4) (38 sekunder)

<img src="docs/bilder/chatt.png" width="860" alt="MAX Lite svarar på en fråga om ett dokument och visar källorna under svaret">

</div>

## Vad den kan

| | |
|---|---|
| **Levande figur** | Visar vad som faktiskt pågår: lyssnar, letar, läser, tänker, skriver eller kör kod |
| **Minne** | Sparar det du berättar. Du ser, ändrar och raderar allt |
| **Dokument med källor** | PDF, Word, text och Markdown. Under svaret står filen och textstycket det bygger på |
| **Webb** | Slå på Webb under rutan, så söker appen på DuckDuckGo, läser sidorna och svarar med länkar till källorna |
| **Djupsök** | Delar upp en större fråga, söker flera gånger i bakgrunden och skriver en rapport med källor. Du kan chatta så länge |
| **Mail** | Hämtar inkorgen från Gmail, Hotmail eller en egen mailserver, visar vad som väntar på dig och sammanfattar varje mail. Skriver utkast till svar, som du själv skickar, och påminner dig. Fråga om mailen i chatten, eller skriv "svara Anna att jag kommer" |
| **Bilder** | Dra in, klistra in eller fota med mobilen. Inskannade sidor läses också |
| **Kod i sandlåda** | Python körs utan nätverk och utan dina filer, och bara när du trycker på **Kör** |
| **Bakgrundsjobb** | Sammanfattar långa dokument medan du chattar vidare |
| **USB-sticka** | Samma assistent på Jetson eller Windows, utan att något installeras |
| **Android** | [Appen för Android](https://github.com/gunler/max-lite/releases/tag/v1.4.1-android) kör allt på telefonen, utan Jetson. Chatt, minne, bilder, dokument, webb och mail finns med, men inte att köra kod |
| **Säkerhetskopia** | Ett kommando sparar allt i en fil, ett annat hämtar tillbaka det |

## Så ser den ut

<table>
  <tr>
    <td width="50%"><img src="docs/bilder/kod.png" alt="Ett svar med ett kodblock i ljust läge"><br><b>Kod</b> att kopiera eller ladda ner</td>
    <td width="50%"><img src="docs/bilder/anpassa.png" alt="Panelen Anpassa med namn, färg och accessoar"><br><b>Anpassa</b> namn, färg, accessoar och ton</td>
  </tr>
  <tr>
    <td><img src="docs/bilder/dokument.png" alt="Dokumentbiblioteket"><br><b>Dokument</b> att fråga om eller sammanfatta</td>
    <td align="center"><img src="docs/bilder/mobil-ljus.png" width="50%" alt="MAX Lite i mobilen"><br><b>Mobilen</b> med samma samtal och minne</td>
  </tr>
</table>

<sub>Bilderna är tagna på en Windows-dator med påhittade data. Svaren kommer från den större modellen Nemotron 3.5 Bolt E4B. På Jetson används E2B, så svaren där kan bli annorlunda.</sub>

## Så hänger det ihop

```mermaid
flowchart LR
    enhet["Dator eller mobil"] -->|"hemnätverket"| app
    subgraph jetson["Jetson Orin Nano, 8 GB"]
        app["MAX Lite<br>FastAPI och React"] --> data[("SQLite<br>samtal, minne, dokument")]
        app -->|"bara 127.0.0.1"| chatt["Nemotron 3.5 Bolt E2B<br>chatt och bilder"]
        app -->|"bara 127.0.0.1"| sok["BGE-M3<br>dokumentsökning"]
        app -->|"socket"| lada["Sandlåda<br>inget nätverk, inga filer"]
    end
```

- **Privat:** modellerna nås bara från datorn själv, och inget skickas till internet om du inte slår på Webb för en fråga. Ansluter du din mail hämtas inkorgen från leverantören, men mailen läses av modellen hemma hos dig. Svar skickas bara när du trycker på Skicka.
- **Kopplade enheter:** varje dator och mobil kopplas en gång med en engångskod.
- **Snabb nog:** cirka 25 tokens per sekund på Jetson.

**Läge:** version 1.3. Webb, Djupsök och Mail är provade med modellen på Jetson. Gmail är provat med ett riktigt konto. Hotmail och egen mailserver är bara provade med påhittade konton. USB-stickan är provad på Jetson, även för att installera från den, och på Windows med Intel, Nvidia, AMD och bara processor. Säkerhetskopian är ännu inte provad på Jetson.

## MAX Lite 007
Det finns också en annan version, **[MAX Lite 007](https://github.com/gunler/max-lite/tree/MAX-Lite-007)**. Den har samma funktioner, men med en ocensurerad modell (Gemma 4 E2B) och ett utseende med spioner och inkognitotema.

- Modellen avböjer sällan en fråga och varnar inte. Svaren kan vara olämpliga eller fel, så du får själv bedöma dem.
- Den har egna samtal, inloggningar och kommandon, och kan ligga bredvid MAX Lite på samma [USB-sticka](#usb-sticka) och samma Jetson.
- Ladda ner `MAX-Lite-007-sticka.exe` från [släppet av 007](https://github.com/gunler/max-lite/releases/tag/v1.3.1-007). Koden finns på grenen `MAX-Lite-007`.
- Den finns också som [app för Android](https://github.com/gunler/max-lite/releases/tag/v1.4.1-android-007). Koden till den finns på grenen `android-007`.
- Den finns även för [Arduino UNO Q](https://github.com/gunler/max-lite/releases/tag/v1.3.0-uno-q), med ett ansikte på kortets LED-matris. Där körs modellen på en annan dator, i till exempel Ollama eller LM Studio. Koden finns på grenen [`uno-q-007`](https://github.com/gunler/max-lite/tree/uno-q-007).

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

Vid en uppdatering behålls den förra versionen tills den nya har svarat. Startar den nya inte, eller avbryts installationen, tas den förra tillbaka av sig själv. Vad som gick fel står då i `~/.local/share/max-lite/misslyckad-uppdatering.txt`.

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
Stickan kör MAX Lite på en dator med Windows eller en Jetson med JetPack 7, utan att något installeras. Program, modeller och data ligger på stickan. På en Jetson kan du också installera från den.

MAX Lite 007 kan ligga på samma sticka, i mappen `MAX-Lite-007`, och vara installerad på samma Jetson. De har egna data, portar, inloggningar och sandlådor. På Windows kan båda vara igång samtidigt om minnet räcker, på Jetson en i taget.

### Skapa stickan på Windows
Ladda ner `MAX-Lite-sticka.exe` från [Releases](https://github.com/gunler/max-lite/releases/latest). Det är gjort för datorer med Windows 10 eller 11 (64 bitar), och kräver varken installation eller administratör.

1. Sätt i en sticka på minst 16 GB, helst snabb USB 3 och formaterad som exFAT.
2. Starta programmet, välj stickan och tryck på **Skapa stickan**. Modellerna och motorn till Jetson hämtas från huggingface.co och ghcr.io och kontrolleras, ungefär 5,7 GB. Bryts det fortsätter det där det var nästa gång.
3. Klart. Samma sticka fungerar på både Windows och Jetson, och tar cirka 6,9 GB.

- Programmet formaterar inte och rör inget annat på stickan. Finns MAX Lite redan där uppdateras både Windows- och Jetson-delen, och samtal och dokument finns kvar.
- Programmet är inte signerat, så Windows kan varna första gången. Välj **Mer information** och sedan **Kör ändå**. Kontrollsumman står vid nedladdningen.
- Saknar datorn internet lägger du de tre modellfilerna i en mapp som heter `modeller` bredvid programmet, tillsammans med motorns delar från `motor\docker` på en annan sticka.

### På Windows
Dubbelklicka på `Starta-Windows` i mappen `MAX-Lite` på stickan och välj ett lösenord. Grafikkort från AMD, Intel eller Nvidia används om det går, annars processorn. Bara den egna datorn når MAX Lite, om du inte startar med `--natverk`. Sandlådan för kod provas av sig själv vid varje start och stängs av om den inte håller tätt. Den behöver ingen administratör. Program som använder `asyncio`, `tkinter` eller `ctypes` går inte att köra i den.

### På Jetson
Starta med `bash /sökväg/till/stickan/MAX-Lite/starta-jetson.sh` och välj:

1. **Kör från stickan.** Inget installeras. För att köra kod behövs administratörslösenordet vid varje start. Sandlådan läggs in tillfälligt och tas bort vid stopp. Stoppa med Ctrl+C, vänta på "Stoppat" och mata ut stickan.
2. **Installera på den här datorn.** Modellerna och motorn kopieras från stickan, så inget internet behövs. Du får frågan om samtal, minne och dokument på stickan ska följa med. De läggs utan lösenord på datorn, och ändras inte på stickan. Är MAX Lite redan installerad uppdateras den, och samtalen där är orörda.

- Installationen får adressen `:8080` och kommandot `max-lite`. Är MAX Lite 007 igång stoppas den, för båda får inte plats i minnet. Byt med `max-lite starta` och `max-lite-007 starta`: den som startas stoppar den andra.
- Vill du hoppa över frågan: `--kor` eller `--installera`.
- Stickan har egna enheter och egna data. Inget synkas med installationen.
- `max-lite sticka` på en Jetson gör eller uppdaterar också en sticka, men utan motorn för installation. Installerar du från en sådan hämtas motorn från internet.

**Lösenord på stickan.** Första gången du startar från stickan, eller gör en ny, kan du välja ett lösenord. Då krypteras samtal, minne, dokument och bilder, och lösenordet behövs vid varje start.

- Glömmer du lösenordet går inget att få tillbaka. Fyra ord som inte hör ihop är lätta att minnas och svåra att gissa.
- Byt med `starta-jetson.sh --byt-losenord` eller `Starta-Windows.cmd --byt-losenord`.
- Program, modeller, loggar och filnamnens slumpade nummer är inte krypterade.
- Har stickan använts utan lösenord kan rester av det gamla finnas kvar i minneskretsarna. Är det känsligt börjar du med en ny sticka.
- Uppdatera stickan innan du väljer ett lösenord. En äldre version kan inte öppna krypterade data.
- Trycker du bara på Enter är stickan utan lösenord, och den som hittar den kan läsa allt.

## Mac
För Mac med Apple-chip (M1 eller senare), macOS 13.3 eller senare och minst 8 GB minne, helst 16. Öppna Terminal och kör:

```bash
curl -fL https://github.com/gunler/max-lite/releases/download/v1.3.1-mac/MAX-Lite-mac.tar.gz | tar xz -C ~ && ~/MAX-Lite/Starta-Mac.command
```

Första gången hämtas modellerna från huggingface.co, cirka 5 GB, och kontrolleras. Bryts det fortsätter det där det var. Sedan öppnas webbläsaren, och engångskoden står i fönstret. Nästa gång dubbelklickar du på `Starta-Mac` i mappen `MAX-Lite` i din hemmapp. Stoppa med Ctrl+C.

- Allt ligger i `~/MAX-Lite`: program, modeller, samtal och dokument. Inget läggs någon annanstans. Släng mappen för att ta bort MAX Lite.
- Uppdatera genom att stoppa och köra kommandot för en nyare version, som står vid [släppet](https://github.com/gunler/max-lite/releases/tag/v1.3.1-mac). Samtal, minne, dokument och modeller finns kvar.
- Grafikdelen i Apple-chippet används genom Metal.
- Bara den egna datorn når MAX Lite, om du inte startar med `--natverk`. Du kan välja ett lösenord, som på stickan.
- Hämta med kommandot och inte med webbläsaren. MAX Lite är inte signerat hos Apple, så macOS stoppar det som hämtats med webbläsaren.
- Kod körs i Seatbelt, sandlådan i macOS. Den provas vid varje start och stängs av om den inte håller tätt.

## Bra att veta
- Trafiken är okrypterad HTTP. Använd den bara på ett nätverk du litar på.
- Samtal, minne, dokument och bilder ligger i `~/.local/share/max-lite/data`.
- Efter installationen gör appen inga egna anrop till internet. Undantaget är Webb, som är av från början: med den på skickas
  sökorden till DuckDuckGo och sidorna i träfflistan hämtas. Frågan, minnet och dokumenten skickas inte.
- Ansluter du din mail hämtas inkorgen var tionde minut, krypterat och skrivskyddat. Svar går genom din mailleverantör när du trycker på Skicka. Lösenordet eller nyckeln ligger i en egen fil på din
  Jetson och följer inte med i säkerhetskopian.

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
Backend i `backend/` (Python 3.12, FastAPI), gränssnitt i `frontend/` (React), installation i `installation/`.

```powershell
cd backend; uv run pytest -n 4
```

```powershell
cd frontend; npm test
```

Bygg programmet som skapar stickor. Det hamnar i `dist-installer`:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\paketera-installer.ps1
```

Bygg paketet för Mac. Det går på Windows, Mac och Linux och hamnar i `dist-mac`:

```powershell
cd backend; uv run python ../scripts/paketera-mac.py
```

Prova uppdatering och återgång utan en Jetson, i Git Bash:

```bash
bash scripts/prov-uppdatering.sh
```

| Mapp | Innehåll |
|---|---|
| `backend/` | Chatt, minne, dokument, jobb och sandlåda |
| `frontend/` | Webbgränssnittet och figuren |
| `installation/` | Installation, kommandot `max-lite` och USB-stickan |
| `scripts/` | Bygger paketen, och prov för Jetson |
| `testmaterial/` | Påhittade dokument och testfrågor |

Figuren i `frontend/src/figure` är kopierad från MAX Stabsassistent. Rättningar följer inte med automatiskt.

## Licens
Koden i det här repot har [MIT-licensen](LICENSE). Modellerna, motorn, Python och de andra öppna program som hämtas eller följer med i paketen har egna licenser. Texterna för Windows-delen står i `LICENSER.txt` på stickan, och för Mac i `mac/LICENSER.txt`. Bygget skapar filen och stoppar om någon text saknas.
