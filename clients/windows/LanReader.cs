using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Net.Http;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Automation;
using System.Windows.Forms;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]
[assembly: AssemblyTitle("LanReader")]
[assembly: AssemblyVersion("1.0.0.0")]

namespace LanReader
{
    internal static class Selection
    {
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out int pid);
        [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
        [DllImport("user32.dll")] static extern uint GetClipboardSequenceNumber();
        [DllImport("user32.dll")] static extern IntPtr GetClipboardOwner();

        // UIA calls run on an MTA worker. Never read the entire focused field.
        static string AccessibleSelection(IntPtr target)
        {
            try
            {
                if (GetForegroundWindow() != target) return "";
                var element = AutomationElement.FocusedElement;
                if (element == null || element.Current.IsPassword) return "";
                for (int depth = 0; depth < 8 && element != null; depth++)
                {
                    object raw;
                    if (element.TryGetCurrentPattern(TextPattern.Pattern, out raw))
                    {
                        var pattern = (TextPattern)raw;
                        if (pattern.SupportedTextSelection == SupportedTextSelection.None) return "";
                        var parts = new List<string>();
                        foreach (var range in pattern.GetSelection())
                            parts.Add(range.GetText(100001));
                        return string.Join("\n", parts);
                    }
                    element = TreeWalker.ControlViewWalker.GetParent(element);
                }
            }
            catch (Exception) { /* Apps can close or lack an accessible text provider. */ }
            return "";
        }

        public static async Task<string> Capture(CancellationToken token)
        {
            IntPtr target = GetForegroundWindow();
            int pid;
            GetWindowThreadProcessId(target, out pid);
            var query = Task.Run(() => AccessibleSelection(target));
            if (await Task.WhenAny(query, Task.Delay(1000, token)) == query &&
                !String.IsNullOrWhiteSpace(query.Result) && GetForegroundWindow() == target)
                return query.Result;

            // Limit the Ctrl+C fallback to browsers. In a shell Ctrl+C may terminate work.
            token.ThrowIfCancellationRequested();
            string name;
            using (var process = Process.GetProcessById(pid)) name = process.ProcessName.ToLowerInvariant();
            if (Array.IndexOf(new[] { "chrome", "firefox", "msedge", "brave", "opera", "vivaldi" }, name) >= 0)
            {
                for (int i = 0; i < 60; i++)
                {
                    token.ThrowIfCancellationRequested();
                    if (GetForegroundWindow() != target) break;
                    if (((GetAsyncKeyState(17) | GetAsyncKeyState(18) | GetAsyncKeyState(82)) & 0x8000) == 0)
                    {
                        uint before = GetClipboardSequenceNumber();
                        SendKeys.SendWait("^c");
                        for (int j = 0; j < 30; j++)
                        {
                            await Task.Delay(30, token);
                            int owner;
                            GetWindowThreadProcessId(GetClipboardOwner(), out owner);
                            uint now = GetClipboardSequenceNumber();
                            if (now == before || owner != pid) continue;
                            try
                            {
                                string value = Clipboard.GetText();
                                if (!String.IsNullOrWhiteSpace(value) &&
                                    GetClipboardSequenceNumber() == now && GetForegroundWindow() == target)
                                    return value;
                            }
                            catch (ExternalException) { /* Clipboard is temporarily locked. */ }
                        }
                        break;
                    }
                    await Task.Delay(30, token);
                }
            }
            throw new InvalidOperationException("Copy text manually, then press Ctrl + Alt + C.");
        }
    }

    internal sealed class ReaderForm : Form
    {
        [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr hwnd, int id, uint mods, uint key);
        [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr hwnd, int id);
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

        private static readonly Color Teal = Color.FromArgb(0,117,100);
        private static readonly Color Ink = Color.FromArgb(23,45,55);
        private static readonly Color Rust = Color.FromArgb(158,63,12);
        private readonly TextBox address = new TextBox(), key = new TextBox(), text = new TextBox();
        private readonly NumericUpDown speed = new NumericUpDown();
        private readonly Label status = new Label(), hint = new Label();
        private readonly NotifyIcon tray = new NotifyIcon();
        private readonly Button pause, stop;
        private readonly Keys[] shortcuts = { Keys.R, Keys.C, Keys.Space, Keys.S };
        private CancellationTokenSource active;
        private Wave player;
        private bool quit;

        [STAThread]
        static void Main()
        {
            bool first;
            using (var mutex = new Mutex(true, @"Local\LanReader.CM4.Reader", out first))
            {
                if (!first)
                {
                    MessageBox.Show("LanReader is already running. Open its icon in the system tray.", "LanReader");
                    return;
                }
                SetProcessDPIAware();
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new ReaderForm());
            }
        }

        T Put<T>(T control, int x, int y, int width, int height) where T : Control
        {
            control.SetBounds(x, y, width, height);
            Controls.Add(control);
            return control;
        }

        Label Caption(string name, int x, int y, int width)
        {
            return Put(new Label {Text = name}, x, y, width, 25);
        }

        Button ActionButton(string name, int x, int y, int width, bool primary, EventHandler handler)
        {
            var button = new Button {Text = name, FlatStyle = FlatStyle.Flat, Cursor = Cursors.Hand,
                BackColor = primary ? Teal : Color.White, ForeColor = primary ? Color.White : Ink};
            button.FlatAppearance.BorderColor = primary ? Teal : Color.FromArgb(186,203,199);
            button.Click += handler;
            return Put(button, x, y, width, 36);
        }

        public ReaderForm()
        {
            SuspendLayout();
            Text = "LanReader";
            Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            StartPosition = FormStartPosition.CenterScreen;
            MaximizeBox = false;
            AutoScaleDimensions = new SizeF(96,96);
            AutoScaleMode = AutoScaleMode.Dpi;
            Font = new Font("Segoe UI", 10f);
            ClientSize = new Size(586, 505);
            BackColor = Color.FromArgb(247,248,244);
            ForeColor = Ink;
            Put(new PictureBox { Image = Icon.ToBitmap(), SizeMode = PictureBoxSizeMode.Zoom }, 24, 21, 36, 36);
            Put(new Label { Text = "LanReader", Font = new Font(Font.FontFamily, 19f, FontStyle.Bold) },
                69, 17, 215, 43);
            ActionButton("Save settings", 426, 21, 136, false, SaveSettings);
            Caption("Server", 24, 76, 235);
            Caption("API key", 270, 76, 180);
            Caption("Speed", 468, 76, 94);
            address.Text = "http://tts.local:8000";
            address.AccessibleName = "Server address";
            key.UseSystemPasswordChar = true;
            key.AccessibleName = "API key";
            speed.DecimalPlaces = 2;
            speed.Minimum = 0.75m;
            speed.Maximum = 1.50m;
            speed.Increment = 0.05m;
            speed.Value = 1.00m;
            speed.AccessibleName = "Speech speed";
            Put(address, 24, 101, 235, 29);
            Put(key, 270, 101, 186, 29);
            Put(speed, 468, 101, 94, 29);
            Caption("Text to read", 24, 148, 284);
            text.AccessibleName = "Text to read";
            text.Multiline = true;
            text.ScrollBars = ScrollBars.Vertical;
            text.MaxLength = 100001;
            text.AcceptsReturn = true;
            text.Font = new Font(Font.FontFamily, 11f);
            Put(text, 24, 174, 538, 151);
            ActionButton("Read text", 24, 342, 132, true, (s,e) => Read(0));
            ActionButton("Read clipboard", 166, 342, 151, false, (s,e) => Read(2));
            pause = ActionButton("Pause", 327, 342, 119, false, (s,e) => TogglePause());
            stop = ActionButton("Stop", 456, 342, 106, false, (s,e) => Stop());
            pause.Enabled = stop.Enabled = false;
            Put(status, 24, 393, 540, 47);
            hint.Text = "Ctrl + Alt +    R  selection      C  clipboard      Space  pause / resume      S  stop";
            hint.Font = new Font(Font.FontFamily, 9.25f);
            Put(hint, 24, 443, 540, 25);
            var note = Caption("Closing this window keeps LanReader in the system tray.", 24, 469, 540);
            note.ForeColor = Color.FromArgb(77,99,103);
            note.Font = hint.Font;
            ResumeLayout(true);

            var menu = new ContextMenuStrip();
            menu.Items.Add("Open LanReader", null, (s,e) => Restore());
            menu.Items.Add("Read clipboard", null, (s,e) => Read(2));
            menu.Items.Add("Pause / resume", null, (s,e) => TogglePause());
            menu.Items.Add("Stop", null, (s,e) => Stop());
            menu.Items.Add("Quit", null, (s,e) => { quit = true; Close(); });
            tray.Icon = Icon;
            tray.Text = "LanReader";
            tray.ContextMenuStrip = menu;
            tray.DoubleClick += (s,e) => Restore();
            tray.Visible = true;
            try
            {
                var config = Settings.Load();
                if (config == null) Report("Enter your Pi's API key and save settings. Use HTTP on a trusted LAN only.");
                else
                {
                    address.Text = config.Address;
                    key.Text = config.Key;
                    speed.Value = config.Speed;
                    Report("Ready. Select text in a browser and press Ctrl + Alt + R.");
                }
            }
            catch (Exception) { Report("Could not open saved settings. Enter the server and key again.", true); }
            address.TextChanged += (s,e) => {
                key.Clear();
                Report("Paste your API key for this server and save settings.");
            };
            Shown += (s,e) => {
                var conflicts = new List<string>();
                for (int i = 0; i < shortcuts.Length; i++)
                    if (!RegisterHotKey(Handle, i + 1, 0x4003, (uint)shortcuts[i]))
                        conflicts.Add(shortcuts[i].ToString());
                if (conflicts.Count > 0)
                {
                    hint.Text = "Hotkeys in use by another app    Ctrl + Alt + " + string.Join(", ", conflicts);
                    hint.ForeColor = Rust;
                }
                else if (key.Text.Length > 0 && Array.IndexOf(Environment.GetCommandLineArgs(), "--tray") >= 0)
                    Hide();
            };
        }

        void Restore()
        {
            Show();
            WindowState = FormWindowState.Normal;
            Activate();
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            if (WindowState == FormWindowState.Minimized) Hide();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (!quit && e.CloseReason == CloseReason.UserClosing)
            {
                Hide();
                e.Cancel = true;
                return;
            }
            if (active != null) active.Cancel();
            for (int i = 0; i < shortcuts.Length; i++) UnregisterHotKey(Handle, i + 1);
            tray.Dispose();
            base.OnFormClosing(e);
        }

        protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
        {
            if (keyData == (Keys.Control | Keys.Enter))
            {
                Read(0);
                return true;
            }
            if (keyData == Keys.Escape)
            {
                Stop();
                return true;
            }
            return base.ProcessCmdKey(ref msg, keyData);
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x0312)
            {
                int id = m.WParam.ToInt32();
                if (id == 1 || id == 2) Read(id);
                else if (id == 3) TogglePause();
                else if (id == 4) Stop();
                return;
            }
            base.WndProc(ref m);
        }

        void Report(string message, bool error = false)
        {
            status.Text = message;
            status.ForeColor = error ? Rust : Teal;
            tray.Text = active == null ? "LanReader" : (player.Paused ? "LanReader - paused" : "LanReader - reading");
            if (!Visible && error) tray.ShowBalloonTip(5000, "LanReader", message, ToolTipIcon.Warning);
        }

        Settings Current()
        {
            return new Settings(address.Text, key.Text, speed.Value);
        }

        void SaveSettings(object sender, EventArgs e)
        {
            try
            {
                Current().Save();
                Report("Settings saved for this Windows account.");
            }
            catch (ArgumentException ex) { Report(ex.Message, true); }
            catch (Exception) { Report("Cannot save settings to your Windows profile.", true); }
        }

        void TogglePause()
        {
            if (active == null) return;
            player.Paused = !player.Paused;
            pause.Text = player.Paused ? "Resume" : "Pause";
            Report(player.Paused ? "Paused." : "Resuming playback...");
        }

        void Stop()
        {
            if (active == null) return;
            active.Cancel();
            active = null;
            pause.Enabled = stop.Enabled = false;
            pause.Text = "Pause";
            Report("Stopped.");
        }

        async void Read(int source)
        {
            Stop();
            var operation = active = new CancellationTokenSource();
            var token = operation.Token;
            var speaker = player = new Wave();
            stop.Enabled = pause.Enabled = true;
            string error = null;
            try
            {
                var settings = Current();
                Report("Getting text...");
                string input;
                if (source == 1) input = await Selection.Capture(token);
                else if (source == 2) input = Clipboard.GetText();
                else input = text.Text;
                token.ThrowIfCancellationRequested();
                var parts = Speech.Split(input);
                var next = Speech.Fetch(settings, parts[0], token);
                for (int i = 0; i < parts.Count; i++)
                {
                    if (!speaker.Paused) Report("Preparing part " + (i + 1) + " of " + parts.Count + "...");
                    byte[] wav = await next;
                    token.ThrowIfCancellationRequested();
                    if (!speaker.Paused) Report("Reading part " + (i + 1) + " of " + parts.Count + ".");
                    var playback = Task.Run(() => speaker.Play(wav, token), token);
                    if (i + 1 < parts.Count) next = Speech.Fetch(settings, parts[i + 1], token);
                    await playback;
                    token.ThrowIfCancellationRequested();
                }
            }
            catch (OperationCanceledException) { if (!token.IsCancellationRequested) error = "Timed out. Check the Pi and try again."; }
            catch (HttpRequestException) { error = "Cannot reach the Pi. Check the address or try its LAN IP."; }
            catch (ExternalException) { error = "Clipboard unavailable. Try again or paste text into the app."; }
            catch (Exception ex) { error = ex.Message; }
            finally
            {
                operation.Cancel();
                if (active == operation)
                {
                    active = null;
                    pause.Enabled = stop.Enabled = false;
                    pause.Text = "Pause";
                    Report(error ?? "Finished reading.", error != null);
                }
                operation.Dispose();
            }
        }
    }
}
