// Makes or updates a USB stick with MAX Lite, for both Windows and Jetson, on any 64-bit
// Windows 10 or 11. The names come from variant.sh and the engine from motor.txt. Nothing is
// installed and nothing is formatted. The program is inside this file, and the models are
// fetched from the addresses in gemensamt.sh and checked against the same checksums.
// Built by scripts\paketera-installer.ps1 with the compiler in Windows, so only C# 5.
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Management;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

/// <summary>Said to the user as it is.</summary>
class Problem : Exception { public Problem(string text) : base(text) { } }
class Cancelled : Exception { }

/// <summary>A file that is fetched: a model, or a part of the engine for the Jetson.</summary>
class Model
{
    public string Name, Url, Sha, Folder = "modeller", Text;
    public long Bytes;

    public static List<Model> All()
    {
        return Lines("modeller.txt")
            .Select(x => new Model { Name = x[0], Text = x[0], Url = x[1], Sha = x[2], Bytes = long.Parse(x[3]) })
            .Concat(Engine.Parts()).ToList();
    }

    public static List<string[]> Lines(string resource)
    {
        using (var reader = new StreamReader(Resource(resource), Encoding.UTF8))
            return reader.ReadToEnd().Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries)
                .Select(line => line.Split('|')).ToList();
    }

    public static Stream Resource(string name)
    {
        return Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
    }
}

/// <summary>The engine for the Jetson, from the image that an installation there uses. The parts are
/// kept on the stick for installing, and the files in them are what runs from the stick.</summary>
static class Engine
{
    public const string Type = "application/vnd.docker.distribution.manifest.v2+json";
    static readonly List<string[]> lines = Model.Lines("motor.txt");
    public static readonly string Image = lines[0][1], Repository = lines[0][2];
    public static readonly string Host = "https://ghcr.io/";

    /// <summary>The manifest, the settings and then the layers.</summary>
    public static List<Model> Parts()
    {
        return lines.Where(x => x[0] == "blob").Select(x => new Model
        {
            Name = x[1], Sha = x[1], Bytes = long.Parse(x[2]), Folder = @"motor\docker", Text = "motorn till Jetson",
            Url = Host + "v2/" + Repository + "/" + x[3] + "/sha256:" + x[1],
        }).ToList();
    }

    public static List<Model> Files()
    {
        return lines.Where(x => x[0] == "fil").Select(x => new Model { Name = x[1], Sha = x[2], Bytes = long.Parse(x[3]) }).ToList();
    }

    /// <summary>Anyone gets one, for a few minutes, without an account.</summary>
    public static string Token()
    {
        var request = (HttpWebRequest)WebRequest.Create(Host + "token?scope=repository:" + Repository + ":pull");
        request.Timeout = 30000;
        using (var response = request.GetResponse())
        using (var reader = new StreamReader(response.GetResponseStream()))
        {
            var found = System.Text.RegularExpressions.Regex.Match(reader.ReadToEnd(), "\"token\"\\s*:\\s*\"([^\"]+)\"");
            if (!found.Success) throw new IOException("ghcr.io svarade inte som väntat.");
            return found.Groups[1].Value;
        }
    }
}

/// <summary>The work itself, without a window.</summary>
class Maker
{
    const long ProgramRoom = 600L * 1000 * 1000;
    readonly string stick;
    readonly Action<string, double> report;
    public volatile bool Cancel;
    /// <summary>Other places to look for the models, for a computer without internet.</summary>
    public string Nearby = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "modeller");
    /// <summary>Instead of the real addresses, in tests.</summary>
    public string Server;

    public Maker(string target, Action<string, double> report)
    {
        stick = Path.Combine(target, Variant.Folder);
        this.report = report;
    }

    /// <summary>How much is left to fetch. Files that are there are checked later.</summary>
    public long Missing()
    {
        return Model.All().Sum(m => Size(At(m)) == m.Bytes ? 0 : m.Bytes - Math.Min(m.Bytes, Size(At(m) + ".del")));
    }

    string At(Model model) { return Path.Combine(stick, model.Folder, model.Name); }

    static long Size(string file) { return File.Exists(file) ? new FileInfo(file).Length : 0; }

    public void Run()
    {
        Native.SetThreadExecutionState(0x80000001);  // the computer stays awake
        try
        {
            NotInUse();
            var free = new DriveInfo(Path.GetPathRoot(Path.GetFullPath(stick))).AvailableFreeSpace;
            var need = Missing() + ProgramRoom + (EngineIsThere() ? 0 : Engine.Files().Sum(x => x.Bytes));
            if (free < need)
                throw new Problem(string.Format("Det finns {0:0.0} GB ledigt på stickan men det behövs {1:0.0} GB.", free / 1e9, need / 1e9));
            Directory.CreateDirectory(Path.Combine(stick, "modeller"));
            Directory.CreateDirectory(Path.Combine(stick, "motor", "docker"));
            // The models first: until the program is swapped, an old stick works as before.
            foreach (var model in Model.All()) Fetch(model);
            UnpackEngine();
            Unpack();
            report("Klart!", 1);
        }
        catch (UnauthorizedAccessException err) { throw new Problem("Det går inte att skriva på stickan. " + err.Message); }
        catch (IOException err) { throw new Problem("Något gick fel med stickan. Sitter den i? " + err.Message); }
        finally { Native.SetThreadExecutionState(0x80000000); }
    }

    void NotInUse()
    {
        var python = Path.Combine(stick, "windows", "python", "python.exe");
        if (!File.Exists(python)) return;
        try { File.Open(python, FileMode.Open, FileAccess.ReadWrite, FileShare.None).Dispose(); }
        catch (IOException) { throw new Problem(Variant.Name + " körs från stickan. Stoppa det med Ctrl+C i fönstret och försök igen."); }
    }

    void Fetch(Model model)
    {
        string target = At(model), part = target + ".del", near = Path.Combine(Nearby, model.Name);
        if (Size(target) == model.Bytes && Sum(target, "Kontrollerar " + model.Text, model.Bytes) == model.Sha) return;
        if (Size(part) > model.Bytes) File.Delete(part);
        if (Size(near) == model.Bytes)
        {
            using (var from = File.OpenRead(near))
            using (var to = File.Create(part))
                Copy(from, to, 0, model, "Kopierar ");
        }
        else Download(model, part);
        // Read from the stick itself: a worn or fake stick gives back something else.
        if (Sum(part, "Kontrollerar " + model.Text, model.Bytes) != model.Sha)
        {
            File.Delete(part);
            throw new Problem(model.Text + " blev skadad på vägen. Försök igen, eller prova en annan sticka.");
        }
        if (File.Exists(target)) File.Delete(target);
        File.Move(part, target);
    }

    string EngineAt(string end) { return Path.Combine(stick, "motor", "jetson" + end); }

    bool EngineIsThere()
    {
        var version = Path.Combine(EngineAt(""), "version.txt");
        return File.Exists(version) && File.ReadAllText(version).Trim() == Engine.Image
            && Engine.Files().All(x => Size(Path.Combine(EngineAt(""), x.Name)) == x.Bytes);
    }

    /// <summary>Takes the files out of the layers. They are known by their checksums, not their names.</summary>
    void UnpackEngine()
    {
        const string Checking = "Kontrollerar motorn till Jetson";
        var files = Engine.Files();
        if (EngineIsThere() && files.All(x => Sum(Path.Combine(EngineAt(""), x.Name), Checking, x.Bytes) == x.Sha)) return;
        string fresh = EngineAt(".ny"), old = EngineAt(".bort"), work = Path.Combine(fresh, "del");
        Remove(fresh);
        Directory.CreateDirectory(fresh);
        var left = files.GroupBy(x => x.Sha).ToDictionary(x => x.Key, x => x.ToList());
        foreach (var layer in Engine.Parts().Skip(2))
        {
            using (var packed = File.OpenRead(At(layer)))
            using (var tar = new GZipStream(packed, CompressionMode.Decompress))
            {
                var head = new byte[512];
                while (Fill(tar, head, 512) == 512)
                {
                    Stop();
                    report("Packar upp motorn till Jetson ...", (double)packed.Position / layer.Bytes);
                    var digits = Encoding.ASCII.GetString(head, 124, 12).Trim('\0', ' ');
                    long size = digits == "" ? 0 : Convert.ToInt64(digits, 8);
                    bool wanted = (head[156] == '0' || head[156] == 0) && left.Values.Any(x => x[0].Bytes == size);
                    var sha = Take(tar, size, wanted ? work : null, packed, layer.Bytes);
                    Take(tar, (512 - size % 512) % 512, null, packed, layer.Bytes);
                    List<Model> found;
                    if (sha == null || !left.TryGetValue(sha, out found)) continue;
                    foreach (var x in found) File.Copy(work, Path.Combine(fresh, x.Name));
                    left.Remove(sha);
                }
            }
        }
        File.Delete(work);
        if (left.Count > 0) throw new Problem("Motorn till Jetson är inte hel. Försök igen.");
        foreach (var x in files)
            if (Sum(Path.Combine(fresh, x.Name), Checking, x.Bytes) != x.Sha)
                throw new Problem("Motorn till Jetson blev skadad på stickan. Försök igen, eller prova en annan sticka.");
        File.WriteAllText(Path.Combine(fresh, "version.txt"), Engine.Image + "\n");
        Remove(old);
        if (Directory.Exists(EngineAt(""))) Directory.Move(EngineAt(""), old);
        Directory.Move(fresh, EngineAt(""));
        Remove(old);
    }

    /// <summary>Reads past so many bytes. With a file they are saved, and their checksum returned.</summary>
    string Take(Stream from, long bytes, string file, Stream packed, long all)
    {
        var buffer = new byte[1 << 20];
        using (var sha = file == null ? null : SHA256.Create())
        using (var to = file == null ? Stream.Null : File.Create(file))
        {
            while (bytes > 0)
            {
                Stop();
                int got = from.Read(buffer, 0, (int)Math.Min(buffer.Length, bytes));
                if (got == 0) throw new Problem("Motorn till Jetson tog slut för tidigt. Försök igen.");
                bytes -= got;
                if (sha == null) continue;
                to.Write(buffer, 0, got);
                sha.TransformBlock(buffer, 0, got, null, 0);
                report("Packar upp motorn till Jetson ...", (double)packed.Position / all);
            }
            if (sha == null) return null;
            ((FileStream)to).Flush(true);
            sha.TransformFinalBlock(buffer, 0, 0);
            return BitConverter.ToString(sha.Hash).Replace("-", "").ToLowerInvariant();
        }
    }

    static int Fill(Stream from, byte[] buffer, int count)
    {
        int done = 0, got;
        while (done < count && (got = from.Read(buffer, done, count - done)) > 0) done += got;
        return done;
    }

    void Download(Model model, string part)
    {
        for (int failed = 0; ; )
        {
            long before = Size(part);
            if (before == model.Bytes) return;
            Stop();
            string why;
            try
            {
                var request = (HttpWebRequest)WebRequest.Create(Server == null ? model.Url : Server + model.Name);
                request.Timeout = 30000;
                request.ReadWriteTimeout = 60000;
                if (before > 0) request.AddRange(before);
                if (Server == null && model.Url.StartsWith(Engine.Host))
                {
                    // Not sent on to where the file really is: .NET leaves it out when it is redirected.
                    request.Headers["Authorization"] = "Bearer " + Engine.Token();
                    request.Accept = Engine.Type;
                }
                using (var response = (HttpWebResponse)request.GetResponse())
                using (var from = response.GetResponseStream())
                {
                    bool goesOn = before > 0 && response.StatusCode == HttpStatusCode.PartialContent;
                    using (var to = new FileStream(part, goesOn ? FileMode.Append : FileMode.Create))
                        Copy(from, to, goesOn ? before : 0, model, "Hämtar ");
                }
                if (Size(part) == model.Bytes) return;
                why = "Anslutningen bröts.";
            }
            catch (WebException err) { why = err.Message; }
            catch (IOException err)
            {
                if (!Directory.Exists(Path.GetDirectoryName(part)) || (err.HResult & 0xFFFF) == 112) throw;
                why = err.Message;
            }
            if (Size(part) > model.Bytes) File.Delete(part);
            failed = Size(part) > before ? 1 : failed + 1;  // it gets further each time
            if (failed > 5) throw new Problem("Hämtningen misslyckades. Det som är hämtat finns kvar, så försök igen när internet fungerar.\n\n" + why);
            report("Anslutningen bröts. Försöker igen ...", -1);
            for (int i = 0; i < failed * 10; i++) { Stop(); Thread.Sleep(200); }
        }
    }

    void Copy(Stream from, FileStream to, long done, Model model, string what)
    {
        var buffer = new byte[1 << 20];
        int got;
        long begun = done;
        var clock = Stopwatch.StartNew();
        while ((got = from.Read(buffer, 0, buffer.Length)) > 0)
        {
            Stop();
            to.Write(buffer, 0, got);
            done += got;
            double speed = (done - begun) / Math.Max(1, clock.Elapsed.TotalSeconds);
            report(string.Format("{0}{1}: {2:0.0} av {3:0.0} GB, cirka {4} kvar", what, model.Text, done / 1e9, model.Bytes / 1e9,
                Left((model.Bytes - done) / Math.Max(1, speed))), (double)done / model.Bytes);
        }
        to.Flush(true);
    }

    static string Left(double seconds)
    {
        return seconds < 90 ? "en minut" : string.Format("{0:0} minuter", seconds / 60);
    }

    void Unpack()
    {
        var parts = new[] { "windows", "program" }.Select(x => Path.Combine(stick, x)).ToList();
        foreach (var part in parts) Remove(part + ".ny");
        using (var zip = new ZipArchive(Model.Resource("paket.zip"), ZipArchiveMode.Read))
        {
            int done = 0;
            foreach (var entry in zip.Entries)
            {
                Stop();
                report("Lägger in programmet ...", (double)done++ / zip.Entries.Count);
                if (entry.FullName.EndsWith("/")) continue;
                var name = entry.FullName.Replace('/', '\\');
                int slash = name.IndexOf('\\');
                var target = Path.Combine(stick, slash < 0 ? name + ".ny" : name.Substring(0, slash) + ".ny" + name.Substring(slash));
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                using (var from = entry.Open())
                using (var to = File.Create(target))
                {
                    from.CopyTo(to);
                    if (to.Length != entry.Length) throw new Problem("Programmet blev skadat på stickan. Försök igen.");
                    to.Flush(true);
                }
            }
        }
        // Whole and beside the old one: pulled out here, the stick still has one that works.
        NotInUse();
        foreach (var part in parts)
        {
            Remove(part + ".bort");
            if (Directory.Exists(part)) Directory.Move(part, part + ".bort");
            Directory.Move(part + ".ny", part);
        }
        foreach (var file in Directory.GetFiles(stick, "*.ny"))
        {
            var target = file.Substring(0, file.Length - 3);
            File.Delete(target);
            File.Move(file, target);
        }
        foreach (var part in parts) Remove(part + ".bort");
    }

    static void Remove(string folder) { if (Directory.Exists(folder)) Directory.Delete(folder, true); }

    void Stop() { if (Cancel) throw new Cancelled(); }

    /// <summary>The checksum of what is on the stick, past what Windows remembers of the copy.</summary>
    string Sum(string file, string what, long bytes)
    {
        const int Block = 1 << 20;
        var handle = Native.CreateFile(file, 0x80000000, 1, IntPtr.Zero, 3, 0x20000000 | 0x08000000, IntPtr.Zero);
        if (handle.IsInvalid) throw new IOException(new Win32Exception(Marshal.GetLastWin32Error()).Message);
        var memory = Native.VirtualAlloc(IntPtr.Zero, (UIntPtr)Block, 0x3000, 4);  // on a page, as Windows wants it
        if (memory == IntPtr.Zero) throw new Problem("Datorns minne räcker inte till. Stäng andra program.");
        try
        {
            using (handle)
            using (var sha = SHA256.Create())
            {
                var buffer = new byte[Block];
                long done = 0;
                int got;
                while (true)
                {
                    Stop();
                    if (!Native.ReadFile(handle, memory, Block, out got, IntPtr.Zero))
                    {
                        int error = Marshal.GetLastWin32Error();
                        if (error == 38) break;  // the end
                        throw new IOException(new Win32Exception(error).Message);
                    }
                    if (got == 0) break;
                    Marshal.Copy(memory, buffer, 0, got);
                    sha.TransformBlock(buffer, 0, got, null, 0);
                    done += got;
                    report(what + " ...", (double)done / bytes);
                }
                sha.TransformFinalBlock(buffer, 0, 0);
                return BitConverter.ToString(sha.Hash).Replace("-", "").ToLowerInvariant();
            }
        }
        finally { Native.VirtualFree(memory, UIntPtr.Zero, 0x8000); }
    }
}

static class Native
{
    [DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern Microsoft.Win32.SafeHandles.SafeFileHandle CreateFile(string name, uint access, uint share, IntPtr security, uint how, uint flags, IntPtr template);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool ReadFile(Microsoft.Win32.SafeHandles.SafeFileHandle file, IntPtr buffer, int size, out int got, IntPtr overlapped);
    [DllImport("kernel32.dll")] public static extern IntPtr VirtualAlloc(IntPtr at, UIntPtr size, uint how, uint protect);
    [DllImport("kernel32.dll")] public static extern bool VirtualFree(IntPtr at, UIntPtr size, uint how);
}

class Stick
{
    public string Root, Text;
    public override string ToString() { return Text; }

    /// <summary>Only what is connected with USB, never a disk inside the computer.</summary>
    public static List<Stick> All()
    {
        var usb = new HashSet<char>();
        try
        {
            var scope = new ManagementScope(@"root\Microsoft\Windows\Storage");
            var disks = new HashSet<uint>();
            using (var found = new ManagementObjectSearcher(scope, new ObjectQuery("SELECT Number, BusType, IsBoot, IsSystem FROM MSFT_Disk")))
                foreach (ManagementObject x in found.Get())
                    if (Convert.ToInt32(x["BusType"]) == 7 && !(bool)x["IsBoot"] && !(bool)x["IsSystem"]) disks.Add((uint)x["Number"]);
            using (var found = new ManagementObjectSearcher(scope, new ObjectQuery("SELECT DiskNumber, DriveLetter FROM MSFT_Partition")))
                foreach (ManagementObject x in found.Get())
                    if (disks.Contains((uint)x["DiskNumber"])) usb.Add((char)x["DriveLetter"]);
        }
        catch (Exception) { usb.Clear(); }  // then only what Windows itself calls removable
        var all = new List<Stick>();
        foreach (var drive in DriveInfo.GetDrives())
        {
            try
            {
                if (!drive.IsReady || drive.DriveType != DriveType.Removable && !usb.Contains(drive.Name[0])) continue;
                if (drive.Name == Path.GetPathRoot(Environment.SystemDirectory)) continue;
                bool has = Directory.Exists(Path.Combine(drive.Name, Variant.Folder, "windows"));
                all.Add(new Stick
                {
                    Root = drive.Name,
                    Text = string.Format("{0} {1} – {2:0} GB, {3:0.0} GB ledigt{4}", drive.Name.TrimEnd('\\'), drive.VolumeLabel,
                        drive.TotalSize / 1e9, drive.AvailableFreeSpace / 1e9, has ? " (har " + Variant.Name + ")" : ""),
                });
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
        return all;
    }
}

class Window : Form
{
    readonly ComboBox sticks = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Dock = DockStyle.Fill, AccessibleName = "USB-sticka" };
    readonly Button again = new Button { Text = "Sök igen", AutoSize = true };
    readonly Button go = new Button { Text = "Skapa stickan", AutoSize = true, Anchor = AnchorStyles.Right };
    readonly ProgressBar bar = new ProgressBar { Dock = DockStyle.Fill, Maximum = 1000 };
    readonly Label status = new Label { AutoSize = true, MaximumSize = new Size(500, 0) };
    Maker maker;
    long shown;

    public Window()
    {
        var version = Assembly.GetExecutingAssembly().GetName().Version;
        Text = Variant.Name + " " + version.ToString(3) + " – skapa USB-sticka";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Font = new Font("Segoe UI", 10);
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoScaleDimensions = new SizeF(96, 96);
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        AutoSize = true;
        AutoSizeMode = AutoSizeMode.GrowAndShrink;
        var grid = new TableLayoutPanel { AutoSize = true, ColumnCount = 2, Padding = new Padding(20), Dock = DockStyle.Fill };
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 400));
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        var title = new Label { Text = "Din egen assistent på en USB-sticka", Font = new Font("Segoe UI Semibold", 15), AutoSize = true };
        var text = new Label
        {
            Text = "Sätt i en sticka på minst 16 GB, helst snabb USB 3 och formaterad som exFAT. Den fungerar sedan på både Windows och Jetson. "
                + "Inget formateras, och det som redan finns på stickan rörs inte. Har den redan " + Variant.Name + " uppdateras programmet, och samtal och dokument finns kvar.",
            AutoSize = true, MaximumSize = new Size(500, 0), Margin = new Padding(3, 8, 3, 14),
        };
        grid.Controls.Add(title); grid.SetColumnSpan(title, 2);
        grid.Controls.Add(text); grid.SetColumnSpan(text, 2);
        grid.Controls.Add(sticks); grid.Controls.Add(again);
        bar.Margin = new Padding(3, 16, 3, 6);
        grid.Controls.Add(bar); grid.SetColumnSpan(bar, 2);
        status.MinimumSize = new Size(500, 44);
        grid.Controls.Add(status); grid.SetColumnSpan(status, 2);
        grid.Controls.Add(go); grid.SetColumnSpan(go, 2);
        Controls.Add(grid);
        AcceptButton = go;
        again.Click += delegate { Find(); };
        go.Click += delegate { if (maker == null) Begin(); else { maker.Cancel = true; go.Enabled = false; status.Text = "Avbryter ..."; } };
        FormClosing += (sender, e) =>
        {
            if (maker == null) return;
            e.Cancel = true;
            MessageBox.Show(this, "Tryck på Avbryt först.", Text);
        };
        Load += delegate { Find(); };
    }

    void Find()
    {
        sticks.Items.Clear();
        sticks.Items.AddRange(Stick.All().ToArray());
        if (sticks.Items.Count > 0) sticks.SelectedIndex = 0;
        go.Enabled = sticks.Items.Count > 0;
        status.Text = go.Enabled ? "Välj stickan i listan." : "Hittar ingen USB-sticka. Sätt i en och tryck på Sök igen.";
    }

    void Begin()
    {
        var stick = (Stick)sticks.SelectedItem;
        var work = new Maker(stick.Root, Report);
        var missing = work.Missing();
        var question = Variant.Name + " läggs i " + stick.Root + Variant.Folder + ". Annat på stickan rörs inte.\n\n"
            + (missing > 0 ? string.Format("Upp till {0:0.0} GB hämtas från huggingface.co och ghcr.io. Bryts det fortsätter det nästa gång.\n\n", missing / 1e9) : "")
            + "Vill du fortsätta?";
        if (MessageBox.Show(this, question, Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
        maker = work;
        go.Text = "Avbryt";
        sticks.Enabled = again.Enabled = false;
        new Thread(() =>
        {
            string failed = null;
            bool cancelled = false;
            try { work.Run(); }
            catch (Cancelled) { cancelled = true; }
            catch (Exception err) { failed = err is Problem ? err.Message : "Något gick fel: " + err.Message; }
            BeginInvoke((Action)(() => End(stick, failed, cancelled)));
        }) { IsBackground = true }.Start();
    }

    void End(Stick stick, string failed, bool cancelled)
    {
        maker = null;
        go.Text = "Skapa stickan";
        go.Enabled = sticks.Enabled = again.Enabled = true;
        if (cancelled) { bar.Value = 0; status.Text = "Avbrutet. Det som är hämtat finns kvar till nästa gång."; return; }
        if (failed != null) { bar.Value = 0; status.Text = "Det blev inte klart."; MessageBox.Show(this, failed, Text, MessageBoxButtons.OK, MessageBoxIcon.Warning); return; }
        bar.Value = bar.Maximum;
        status.Text = "Klart! Öppna mappen " + Variant.Folder + " på stickan och dubbelklicka på Starta-Windows.";
        var question = "Stickan är klar.\n\nPå Windows: starta med Starta-Windows i mappen " + Variant.Folder + ".\nPå Jetson: kör starta-jetson.sh i samma mapp. "
            + "Där kan du också välja att installera.\n\nFörsta gången får du välja ett lösenord. "
            + "Mata ut stickan i Windows innan du drar ur den.\n\nVill du öppna mappen nu?";
        if (MessageBox.Show(this, question, Text, MessageBoxButtons.YesNo, MessageBoxIcon.Information) == DialogResult.Yes)
            Process.Start("explorer.exe", "\"" + Path.Combine(stick.Root, Variant.Folder) + "\"");
    }

    /// <summary>From the thread that works, many times a second.</summary>
    void Report(string text, double part)
    {
        long now = Environment.TickCount;
        if (Math.Abs(now - shown) < 150 && part >= 0 && part < 1) return;
        shown = now;
        BeginInvoke((Action)(() =>
        {
            if (maker == null || maker.Cancel) return;
            status.Text = text;
            if (part >= 0) bar.Value = (int)(Math.Min(part, 1) * bar.Maximum);
        }));
    }
}

static class Start
{
    [STAThread]
    static int Main(string[] args)
    {
        ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
        if (args.Length >= 3 && args[0] == "--prov") return Test(args);
        if (!Environment.Is64BitOperatingSystem || Environment.OSVersion.Version.Major < 10)
        {
            MessageBox.Show("MAX Lite behöver Windows 10 eller 11 med 64 bitar.", "MAX Lite");
            return 1;
        }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Window());
        return 0;
    }

    /// <summary>--prov FOLDER LOG [SERVER] [CANCEL AFTER THIS TEXT]: without a window.</summary>
    static int Test(string[] args)
    {
        using (var log = new StreamWriter(args[2], false, new UTF8Encoding(false)) { AutoFlush = true })
        {
            string last = "";
            Maker maker = null;
            maker = new Maker(args[1], (text, part) =>
            {
                var what = text.Split(':')[0];
                if (what != last) log.WriteLine(last = what);
                if (args.Length > 4 && text.StartsWith(args[4]) && part > 0.4) maker.Cancel = true;
            });
            if (args.Length > 3 && args[3] != "-") maker.Server = args[3];
            try { maker.Run(); return 0; }
            catch (Cancelled) { log.WriteLine("AVBRUTET"); return 2; }
            catch (Problem err) { log.WriteLine("STOPP: " + err.Message); return 1; }
        }
    }
}
