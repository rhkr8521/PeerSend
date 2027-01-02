// Windows의 창과 작업 표시줄 아이콘. PeerSend.exe가 켜고, 지시와 소식을 표준 입출력으로 주고받는다 (desktop/__init__.py).
// Windows에 들어 있는 .NET Framework의 csc로 만든다. C# 5까지만 쓸 수 있다.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Win32;

[assembly: AssemblyTitle("PeerSend")]
[assembly: AssemblyProduct("PeerSend")]
[assembly: AssemblyCompany("rhkr8521")]

static class Program
{
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)] static extern int SetCurrentProcessExplicitAppUserModelID(string id);

    [STAThread]
    static int Main(string[] arguments)
    {
        if (arguments.Length == 0)
        {
            // 작업 표시줄에 고정한 아이콘을 누르면 이 파일이 바로 실행된다
            Process.Start(Path.GetFullPath(Path.Combine(Application.StartupPath, @"..\..\PeerSend.exe")));
            return 0;
        }
        try { CoreWebView2Environment.GetAvailableBrowserVersionString(); }
        catch (WebView2RuntimeNotFoundException) { return 3; }
        SetCurrentProcessExplicitAppUserModelID("rhkr8521.PeerSend");
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Shell());
        return Shell.ExitCode;
    }
}

class Shell : ApplicationContext
{
    public static int ExitCode;
    const int PopupWidth = 390, Margin = 16;
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly Stream output = Console.OpenStandardOutput();
    readonly Control ui = new Control();
    readonly NotifyIcon tray = new NotifyIcon();
    readonly Icon icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
    Task<CoreWebView2Environment> browser;
    string url, key;
    Form window, popup;
    Size size = new Size(980, 720);

    public Shell()
    {
        ui.CreateControl();
        var handle = ui.Handle;
        tray.Icon = icon;
        tray.Text = "PeerSend";
        tray.MouseClick += delegate(object sender, MouseEventArgs e) { if (e.Button == MouseButtons.Left) Tell("menu", "id", "open"); };
        var reader = new Thread(Read) { IsBackground = true };
        reader.Start();
    }

    void Read()
    {
        using (var input = new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false)))
        {
            string line;
            while ((line = input.ReadLine()) != null)
            {
                var message = json.Deserialize<Dictionary<string, object>>(line);
                ui.BeginInvoke((Action)delegate { Do(message); });
            }
        }
        ui.BeginInvoke((Action)Quit);  // 프로그램이 꺼졌다
    }

    void Tell(string name, string key = null, object value = null)
    {
        var message = new Dictionary<string, object> { { "event", name } };
        if (key != null) message[key] = value;
        var bytes = Encoding.UTF8.GetBytes(json.Serialize(message) + "\n");
        try { output.Write(bytes, 0, bytes.Length); output.Flush(); }
        catch (IOException) { Quit(); }
    }

    void Quit()
    {
        tray.Visible = false;
        tray.Dispose();
        ExitThread();
    }

    void Fail(Exception error)
    {
        ExitCode = 4;
        Quit();
    }

    static string Text(Dictionary<string, object> from, string name)
    {
        object value;
        return from.TryGetValue(name, out value) && value != null ? value.ToString() : "";
    }

    void Do(Dictionary<string, object> message)
    {
        switch (Text(message, "do"))
        {
            case "start":
                url = Text(message, "url");
                key = Text(message, "key");
                var folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PeerSend", "WebView2");
                browser = CoreWebView2Environment.CreateAsync(null, folder, null);
                break;
            case "open": Open(); break;
            case "popup": Popup(message["height"] as int?); break;
            case "menu": Menu(message); break;
            case "copy":
                try { Clipboard.SetDataObject(Text(message, "text"), true, 5, 100); }
                catch (ExternalException) { }
                break;
        }
    }

    // ===== 창 =====
    void Open()
    {
        if (window == null)
        {
            var form = new Form { Text = "PeerSend", Icon = icon, AutoScaleMode = AutoScaleMode.None, StartPosition = FormStartPosition.Manual, BackColor = Look.Background };
            window = form;
            float scale = Look.Scale(form);
            form.ClientSize = new Size((int)(size.Width * scale), (int)(size.Height * scale));
            form.MinimumSize = new Size((int)(400 * scale), (int)(520 * scale));
            // 화면보다 크면 줄이고 가운데에 둔다
            var area = Screen.FromPoint(Cursor.Position).WorkingArea;
            form.Size = new Size(Math.Min(form.Width, area.Width), Math.Min(form.Height, area.Height));
            form.Location = new Point(area.X + (area.Width - form.Width) / 2, area.Y + (area.Height - form.Height) / 2);
            Look.Title(form);
            form.Activated += delegate { Tell("active", "on", true); };
            form.Deactivate += delegate { Tell("active", "on", false); };
            form.FormClosed += delegate
            {
                if (form.WindowState == FormWindowState.Normal) size = new Size((int)(form.ClientSize.Width / scale), (int)(form.ClientSize.Height / scale));
                window = null;
                Tell("closed");
            };
            Fill(form, "/");
            form.Show();
        }
        if (window.WindowState == FormWindowState.Minimized) window.WindowState = FormWindowState.Normal;
        window.TopMost = true;  // 다른 창 뒤에 열리지 않게 한다
        window.Activate();
        window.TopMost = false;
    }

    // 높이가 없으면 화면을 준비하고, 0이면 닫고, 그 밖에는 그 높이로 보여 준다
    void Popup(int? height)
    {
        if (height == null || height == 0)
        {
            if (popup != null) { popup.Dispose(); popup = null; }
            if (height == null)
            {
                popup = new QuietForm { Icon = icon, Text = "PeerSend", BackColor = Look.Background };
                popup.Size = new Size((int)(PopupWidth * Look.Scale(popup)), 10);
                Fill(popup, "/popup");
            }
            return;
        }
        if (popup == null) return;
        float scale = Look.Scale(popup);
        var area = Screen.PrimaryScreen.WorkingArea;
        int width = (int)(PopupWidth * scale), tall = (int)Math.Ceiling(height.Value * scale), gap = (int)(Margin * scale);
        popup.SetBounds(area.Right - width - gap, area.Bottom - tall - gap, width, tall);
        if (!popup.Visible) { Look.Round(popup); popup.Show(); }
    }

    async void Fill(Form form, string path)
    {
        try
        {
            var view = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = Look.Background, TabStop = form != popup };  // 작은 창은 쓰던 창의 키보드를 가져가지 않는다
            form.Controls.Add(view);
            var handle = form.Handle;
            var environment = await browser;
            if (form.IsDisposed) return;
            var options = environment.CreateCoreWebView2ControllerOptions();
            options.IsInPrivateModeEnabled = true;  // 아무것도 저장하지 않는다
            await view.EnsureCoreWebView2Async(environment, options);
            if (form.IsDisposed) return;
            var core = view.CoreWebView2;
            core.Settings.AreDevToolsEnabled = core.Settings.AreDefaultContextMenusEnabled = core.Settings.AreBrowserAcceleratorKeysEnabled = false;
            core.Settings.IsStatusBarEnabled = core.Settings.IsZoomControlEnabled = core.Settings.IsGeneralAutofillEnabled = core.Settings.IsPasswordAutosaveEnabled = false;
            core.Settings.AreHostObjectsAllowed = core.Settings.IsWebMessageEnabled = false;
            core.NavigationStarting += delegate(object sender, CoreWebView2NavigationStartingEventArgs e)
            {
                if (!e.Uri.StartsWith(url + "/", StringComparison.Ordinal)) { e.Cancel = true; Outside(e.Uri); }
            };
            core.NewWindowRequested += delegate(object sender, CoreWebView2NewWindowRequestedEventArgs e) { e.Handled = true; Outside(e.Uri); };
            core.ProcessFailed += delegate(object sender, CoreWebView2ProcessFailedEventArgs e)
            {
                if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited) Fail(null);
                else if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) core.Navigate(url + path + "#" + key);
            };
            core.Navigate(url + path + "#" + key);
        }
        catch (ObjectDisposedException) { }
        catch (Exception error) { if (!form.IsDisposed) Fail(error); }
    }

    // 다른 사이트는 이 창이 아니라 브라우저로 연다
    static void Outside(string address)
    {
        if (address.StartsWith("https://", StringComparison.OrdinalIgnoreCase)) Process.Start(new ProcessStartInfo(address) { UseShellExecute = true });
    }

    // ===== 작업 표시줄 =====
    void Menu(Dictionary<string, object> message)
    {
        var menu = new ContextMenuStrip();
        menu.Items.Add(new ToolStripMenuItem(Label(Text(message, "status"))) { Enabled = false });
        menu.Items.Add(new ToolStripSeparator());
        foreach (var entry in (IEnumerable)message["items"])
        {
            var item = entry as Dictionary<string, object>;
            if (item == null) { menu.Items.Add(new ToolStripSeparator()); continue; }
            var id = Text(item, "id");
            var line = new ToolStripMenuItem(Label(Text(item, "label"))) { ShortcutKeyDisplayString = Text(item, "note"), Checked = Text(item, "checked") == "True" };
            if (id == "open") line.Font = new Font(line.Font, FontStyle.Bold);
            line.Click += delegate { Tell("menu", "id", id); };
            menu.Items.Add(line);
        }
        var old = tray.ContextMenuStrip;
        tray.ContextMenuStrip = menu;
        if (old != null && !old.Visible) old.Dispose();
        if (!tray.Visible) { tray.Visible = true; Tell("tray", "on", true); }
    }

    static string Label(string text) { return text.Replace("&", "&&"); }
}

// 쓰던 창을 방해하지 않고 맨 위에 뜨는 창
class QuietForm : Form
{
    public QuietForm()
    {
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.Manual;
        AutoScaleMode = AutoScaleMode.None;
        ShowInTaskbar = false;
        TopMost = true;
    }
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams
    {
        get { var p = base.CreateParams; p.ExStyle |= 0x08000088; p.ClassStyle |= 0x20000; return p; }  // NOACTIVATE, TOOLWINDOW, TOPMOST, 그림자
    }
}

static class Look
{
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr window);

    static bool Dark
    {
        get { return 0.Equals(Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme", 1)); }
    }
    public static Color Background { get { return Dark ? Color.FromArgb(13, 23, 36) : Color.FromArgb(244, 247, 251); } }
    public static float Scale(Form form)
    {
        try { return GetDpiForWindow(form.Handle) / 96f; }
        catch (EntryPointNotFoundException) { using (var screen = form.CreateGraphics()) return screen.DpiX / 96f; }  // Windows 10의 첫 버전
    }
    public static void Title(Form form) { int on = Dark ? 1 : 0; DwmSetWindowAttribute(form.Handle, 20, ref on, 4); }
    public static void Round(Form form) { int round = 2; DwmSetWindowAttribute(form.Handle, 33, ref round, 4); }  // Windows 11
}
