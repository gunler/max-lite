<div align="center">

<img src="frontend/public/ikon.svg" width="96" alt="">

# MAX Lite 007

**Din egen hemliga agent, på en Jetson Orin Nano eller en USB-sticka.**

Samma assistent som [MAX Lite](https://github.com/gunler/max-lite), med en ocensurerad modell och i förklädnad.<br>
Allt körs lokalt. Inget moln, ingen telemetri.

[Installera](#installera-eller-uppdatera) · [Kommandon](#kommandon-på-din-jetson) · [USB-sticka](#usb-sticka) · [Kravspec](SPEC.md)

<img src="docs/bilder/chatt.png" width="860" alt="MAX 007 i hatt, solglasögon och trenchcoat svarar på en fråga om ett dokument och visar källorna under svaret">

</div>

## Vad som skiljer den från MAX Lite

| | MAX Lite | MAX Lite 007 |
|---|---|---|
| **Modell** | Nemotron 3.5 Bolt E2B | Gemma 4 E2B, ocensurerad |
| **Utseende** | Sjömän och andra figurer, ljust och mörkt | Spioner i förklädnad, bara mörkt |
| **Nedladdning** | Färdig under [Releases](https://github.com/gunler/max-lite/releases/latest) | [MAX Lite 007 1.3.0](https://github.com/gunler/max-lite/releases/tag/v1.3.0-007) |
| **Kommando på Jetson** | `max-lite` | `max-lite-007` |

> [!WARNING]
> Modellen avböjer sällan en fråga och varnar inte. Svaren kan vara olämpliga, farliga eller helt fel. Du ansvarar själv för hur du använder dem, och 007 passar inte för barn.

Funktionerna är desamma, och de två kan ligga bredvid varandra på samma sticka och samma Jetson.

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
| **Säkerhetskopia** | Ett kommando sparar allt i en fil, ett annat hämtar tillbaka det |

## Så ser den ut

<table>
  <tr>
    <td width="50%"><img src="docs/bilder/kod.png" alt="Ett svar med ett kodblock som krypterar ett meddelande"><br><b>Kod</b> att kopiera eller ladda ner</td>
    <td width="50%"><img src="docs/bilder/anpassa.png" alt="Panelen Anpassa med namn, färg och förklädnad"><br><b>Anpassa</b> namn, färg, förklädnad och ton</td>
  </tr>
  <tr>
    <td><img src="docs/bilder/dokument.png" alt="Dokumentbiblioteket"><br><b>Dokument</b> att fråga om eller sammanfatta</td>
    <td align="center"><img src="docs/bilder/mobil.png" width="50%" alt="MAX 007 i mobilen"><br><b>Mobilen</b> med samma samtal och minne</td>
  </tr>
</table>

<sub>Bilderna är tagna på en Windows-dator med påhittade data. Svaren kommer från samma modell som på Jetson.</sub>

## Så hänger det ihop

```mermaid
flowchart LR
    enhet["Dator eller mobil"] -->|"hemnätverket"| app
    subgraph jetson["Jetson Orin Nano, 8 GB"]
        app["MAX Lite 007<br>FastAPI och React"] --> data[("SQLite<br>samtal, minne, dokument")]
        app -->|"bara 127.0.0.1"| chatt["Gemma 4 E2B, ocensurerad<br>chatt och bilder"]
        app -->|"bara 127.0.0.1"| sok["BGE-M3<br>dokumentsökning"]
        app -->|"socket"| lada["Sandlåda<br>inget nätverk, inga filer"]
    end
```

- **Privat:** modellerna nås bara från datorn själv, och inget skickas till internet om du inte slår på Webb för en fråga. Ansluter du din mail hämtas inkorgen från leverantören, men mailen läses av modellen hemma hos dig. Svar skickas bara när du trycker på Skicka.
- **Kopplade enheter:** varje dator och mobil kopplas en gång med en engångskod.
- **Snabb nog:** cirka 25 tokens per sekund på Jetson.

**Läge:** version 1.3. Webb, Djupsök och Mail är provade med modellen på Jetson. Gmail är provat med ett riktigt konto. Hotmail och egen mailserver är bara provade med påhittade konton. USB-stickan är provad på Jetson, även för att installera från den, och på Windows med Intel, Nvidia, AMD och bara processor. Säkerhetskopian är ännu inte provad på Jetson.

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

Vid en uppdatering behålls den förra versionen tills den nya har svarat. Startar den nya inte, eller avbryts installationen, tas den förra tillbaka av sig själv. Vad som gick fel står då i `~/.local/share/max-lite-007/misslyckad-uppdatering.txt`.

## Kommandon på din Jetson

| Kommando | Vad det gör |
|---|---|
| `max-lite-007 kod` | Ny engångskod för att koppla en enhet |
| `max-lite-007 status` | Visar om allt är igång, ledigt minne och adresserna |
| `max-lite-007 logg` | De senaste raderna i loggen |
| `max-lite-007 sandlada` | Provar att sandlådan för kod håller tätt |
| `max-lite-007 stoppa` / `starta` | Stänger av och frigör minnet, även efter omstart, och startar igen |
| `max-lite-007 kopia` | Sparar samtal, minne, dokument, bilder och utseende i en fil. Skriv en mapp efter för att välja plats |
| `max-lite-007 aterstall FIL` | Hämtar tillbaka allt från en sådan fil |
| `max-lite-007 sticka` | Gör eller uppdaterar en USB-sticka som kör utan installation |
| `max-lite-007 avinstallera` | Tar bort allt utom samtal, minne och dokument |

## Säkerhetskopia
- Kör `max-lite-007 kopia /sökväg/till/en/annan/disk`. Utan mapp hamnar filen i din hemmapp. Det går bra medan MAX Lite är igång.
- Kör `max-lite-007 aterstall FIL` för att hämta tillbaka allt. Hela kopian kontrolleras först, och inget ändras om den är skadad.
- Kopian ersätter det du har. Det gamla flyttas till en egen mapp, `data-fore-…` i `~/.local/share/max-lite-007`, som du själv tar bort när allt ser rätt ut.
- Kopplade enheter är inte med i kopian. De som är kopplade när du återställer förblir kopplade. På en ny Jetson kopplar du dem med `max-lite-007 kod`.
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
Stickan kör MAX Lite 007 på en dator med Windows eller en Jetson med JetPack 7, utan att något installeras. Program, modeller och data ligger på stickan. På en Jetson kan du också installera från den.

MAX Lite kan ligga på samma sticka, i mappen `MAX-Lite`, och vara installerad på samma Jetson. De har egna data, portar, inloggningar och sandlådor. På Windows kan båda vara igång samtidigt om minnet räcker, på Jetson en i taget.

### Skapa stickan på Windows
Ladda ner `MAX-Lite-007-sticka.exe` från [släppet av 007](https://github.com/gunler/max-lite/releases/tag/v1.3.0-007). Det är gjort för datorer med Windows 10 eller 11 (64 bitar), och kräver varken installation eller administratör.

1. Sätt i en sticka på minst 16 GB, helst snabb USB 3 och formaterad som exFAT.
2. Starta programmet, välj stickan och tryck på **Skapa stickan**. Modellerna och motorn till Jetson hämtas från huggingface.co och ghcr.io och kontrolleras, ungefär 5,7 GB. Bryts det fortsätter det där det var nästa gång.
3. Klart. Samma sticka fungerar på både Windows och Jetson, och tar cirka 6,7 GB.

- Programmet formaterar inte och rör inget annat på stickan. Finns MAX Lite 007 redan där uppdateras både Windows- och Jetson-delen, och samtal och dokument finns kvar.
- Programmet är inte signerat, så Windows kan varna första gången. Välj **Mer information** och sedan **Kör ändå**. Kontrollsumman står vid nedladdningen.
- Saknar datorn internet lägger du de tre modellfilerna i en mapp som heter `modeller` bredvid programmet, tillsammans med motorns delar från `motor\docker` på en annan sticka.

### På Windows
Dubbelklicka på `Starta-Windows` i mappen `MAX-Lite-007` på stickan och välj ett lösenord. Grafikkort från AMD, Intel eller Nvidia används om det går, annars processorn. Bara den egna datorn når MAX Lite 007, om du inte startar med `--natverk`. Sandlådan för kod provas av sig själv vid varje start och stängs av om den inte håller tätt. Den behöver ingen administratör. Program som använder `asyncio`, `tkinter` eller `ctypes` går inte att köra i den.

### På Jetson
Starta med `bash /sökväg/till/stickan/MAX-Lite-007/starta-jetson.sh` och välj:

1. **Kör från stickan.** Inget installeras. För att köra kod behövs administratörslösenordet vid varje start. Sandlådan läggs in tillfälligt och tas bort vid stopp. Stoppa med Ctrl+C, vänta på "Stoppat" och mata ut stickan.
2. **Installera på den här datorn.** Modellerna och motorn kopieras från stickan, så inget internet behövs. Du får frågan om samtal, minne och dokument på stickan ska följa med. De läggs utan lösenord på datorn, och ändras inte på stickan. Är MAX Lite 007 redan installerad uppdateras den, och samtalen där är orörda.

- Installationen får adressen `:8087` och kommandot `max-lite-007`. Är MAX Lite igång stoppas den, för båda får inte plats i minnet. Byt med `max-lite-007 starta` och `max-lite starta`: den som startas stoppar den andra.
- Vill du hoppa över frågan: `--kor` eller `--installera`.
- Stickan har egna enheter och egna data. Inget synkas med installationen.
- `max-lite-007 sticka` på en Jetson gör eller uppdaterar också en sticka, men utan motorn för installation. Installerar du från en sådan hämtas motorn från internet.

**Lösenord på stickan.** Första gången du startar från stickan, eller gör en ny, kan du välja ett lösenord. Då krypteras samtal, minne, dokument och bilder, och lösenordet behövs vid varje start.

- Glömmer du lösenordet går inget att få tillbaka. Fyra ord som inte hör ihop är lätta att minnas och svåra att gissa.
- Byt med `starta-jetson.sh --byt-losenord` eller `Starta-Windows.cmd --byt-losenord`.
- Program, modeller, loggar och filnamnens slumpade nummer är inte krypterade.
- Har stickan använts utan lösenord kan rester av det gamla finnas kvar i minneskretsarna. Är det känsligt börjar du med en ny sticka.
- Uppdatera stickan innan du väljer ett lösenord. En äldre version kan inte öppna krypterade data.
- Trycker du bara på Enter är stickan utan lösenord, och den som hittar den kan läsa allt.

## Android-telefon
En app som kör allt på telefonen, utan Jetson. Chatt, minne, bilder, dokument och bakgrundsjobb fungerar utan internet. Det enda som saknas är att köra kod.

Du behöver Android 11 eller nyare, 64-bitars processor, minst 8 GB minne och 6 GB ledigt utrymme. Har telefonen mindre än 12 GB minne kan det bli trångt med bilder och dokument.

1. Bygg appen på Windows-datorn. Den hamnar i `dist-android\MAX-Lite-007.apk`:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\paketera-android.ps1
   ```

2. Kopiera filen till telefonen, öppna den och tillåt installation från den appen.
3. Öppna MAX Lite 007 och tryck på **Hämta**. Modellerna är på 4,9 GB, så använd wifi. Bryts hämtningen fortsätter den där den var. Vill du spara utrymme väljer du **Bara chatt** (3,4 GB). Då kan du lägga till bilder och dokument senare, längst ner under **☰**.

Tryck på **+** för att ta ett foto eller välja bilder och dokument.

Första gången mäter appen om processorn eller grafikkretsen är snabbast på din telefon och väljer den. Det tar några minuter. Resultatet står längst ner under **☰**. Den gör om provet när appen eller Android har uppdaterats.

Appen kan ligga bredvid den vanliga MAX Lite, med egna samtal och egen modell. Stäng av den ena innan du startar den andra, för båda får knappast plats i minnet samtidigt.

Stäng av med **Stäng av** i notisen, eller svep bort appen. Då blir minnet ledigt. Samtal och minne finns bara i appen och försvinner om du avinstallerar den.

Bygget kräver Node, uv, JDK 17 eller nyare, Rust med `aarch64-linux-android` och mappen `D:\android-verktyg` (välj en annan med `-Verktyg`) med:
- `sdk`: Android SDK med `platforms;android-36`, `build-tools;36.0.0` och `ndk;29.0.14206865`
- `gradle-9.9.4`

Första bygget gör också delarna för grafikkretsen. Det tar några minuter och kräver Visual Studio Build Tools med C++ och CMake.

Appen signeras med `.android\debug.keystore` i din hemmapp. Spara en kopia av den: utan samma nyckel går det inte att uppdatera appen utan att avinstallera den först.

## Bra att veta
- Trafiken är okrypterad HTTP. Använd den bara på ett nätverk du litar på.
- Samtal, minne, dokument och bilder ligger i `~/.local/share/max-lite-007/data`.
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

Prova uppdatering och återgång utan en Jetson, i Git Bash:

```bash
bash scripts/prov-uppdatering.sh
```

| Mapp | Innehåll |
|---|---|
| `backend/` | Chatt, minne, dokument, jobb och sandlåda |
| `frontend/` | Webbgränssnittet och figuren |
| `android/` | Appen för Android |
| `installation/` | Installation, kommandot `max-lite` och USB-stickan |
| `scripts/` | Bygger paketen, och prov för Jetson |
| `testmaterial/` | Påhittade dokument och testfrågor |

Figuren i `frontend/src/figure` är kopierad från MAX Stabsassistent. Rättningar följer inte med automatiskt.

## Licens
Koden i det här repot har [MIT-licensen](LICENSE). Modellerna, motorn, Python och de andra öppna program som hämtas eller följer med i paketen har egna licenser. Texterna för Windows-delen står i `LICENSER.txt` på stickan. Bygget skapar filen och stoppar om någon text saknas.
