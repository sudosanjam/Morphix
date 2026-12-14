using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace Morphix
{
    public class SetupWizardForm : Form
    {
        private readonly string _appDir;
        private int _pageIndex = 0;

        // Navigation
        private Panel _sidebar;
        private Panel _contentHost;
        private Button _btnBack;
        private Button _btnNext;
        private Button _btnCancel;

        // Pages
        private Panel _pageWelcome;
        private Panel _pageOptions;
        private Panel _pageInstall;
        private Panel _pageFinish;

        // Options
        private CheckBox _chkDesktop;
        private CheckBox _chkStartMenu;
        private CheckBox _chkStartup;
        private CheckBox _chkLaunchAfter;

        // Progress
        private ProgressBar _progressBar;
        private Label _lblPercent;
        private Label _lblEta;
        private Label _lblStatus;
        private TextBox _logBox;
        private DateTime _installStart;
        private int _currentPct = 0;
        private bool _installSucceeded = false;

        public SetupWizardForm()
        {
            _appDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            Text = "Morphix Setup Wizard";
            Size = new Size(680, 470);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.FromArgb(24, 24, 30);
            ForeColor = Color.White;

            string setupIco = Path.Combine(_appDir, "morphix-app", "assets", "icons", "setup.ico");
            if (File.Exists(setupIco))
            {
                try { Icon = new Icon(setupIco); } catch { }
            }

            BuildLayout();
            ShowPage(0);
        }

        private void BuildLayout()
        {
            _sidebar = new Panel
            {
                Dock = DockStyle.Left,
                Width = 175,
                BackColor = Color.FromArgb(16, 16, 22)
            };
            _sidebar.Paint += Sidebar_Paint;

            var lblBrand = new Label
            {
                Text = "MORPHIX",
                Font = new Font("Segoe UI", 14, FontStyle.Bold),
                ForeColor = Color.FromArgb(129, 140, 248),
                Location = new Point(20, 195),
                Size = new Size(135, 30),
                UseMnemonic = false
            };
            var lblTag = new Label
            {
                Text = "Universal Offline\nFile Converter",
                Font = new Font("Segoe UI", 9),
                ForeColor = Color.FromArgb(160, 165, 180),
                Location = new Point(20, 230),
                Size = new Size(135, 40),
                UseMnemonic = false
            };
            _sidebar.Controls.Add(lblBrand);
            _sidebar.Controls.Add(lblTag);

            var footer = new Panel
            {
                Dock = DockStyle.Bottom,
                Height = 54,
                BackColor = Color.FromArgb(20, 20, 26)
            };

            _btnBack = new Button
            {
                Text = "< Back",
                Size = new Size(85, 30),
                Location = new Point(375, 12),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(42, 42, 54),
                ForeColor = Color.White
            };
            _btnBack.Click += (s, e) => { if (_pageIndex == 1) ShowPage(0); };

            _btnNext = new Button
            {
                Text = "Next >",
                Size = new Size(95, 30),
                Location = new Point(468, 12),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(99, 102, 241),
                ForeColor = Color.White
            };
            _btnNext.Click += BtnNext_Click;

            _btnCancel = new Button
            {
                Text = "Cancel",
                Size = new Size(85, 30),
                Location = new Point(571, 12),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(42, 42, 54),
                ForeColor = Color.White
            };
            _btnCancel.Click += (s, e) => Close();

            footer.Controls.Add(_btnBack);
            footer.Controls.Add(_btnNext);
            footer.Controls.Add(_btnCancel);

            _contentHost = new Panel
            {
                Dock = DockStyle.Fill,
                Padding = new Padding(24)
            };

            BuildWelcomePage();
            BuildOptionsPage();
            BuildInstallPage();
            BuildFinishPage();

            _contentHost.Controls.Add(_pageWelcome);
            _contentHost.Controls.Add(_pageOptions);
            _contentHost.Controls.Add(_pageInstall);
            _contentHost.Controls.Add(_pageFinish);

            Controls.Add(_contentHost);
            Controls.Add(_sidebar);
            Controls.Add(footer);
        }

        private void Sidebar_Paint(object sender, PaintEventArgs e)
        {
            e.Graphics.InterpolationMode = InterpolationMode.NearestNeighbor;
            e.Graphics.PixelOffsetMode = PixelOffsetMode.Half;

            string setupIco = Path.Combine(_appDir, "morphix-app", "assets", "icons", "setup.ico");
            string appIco = Path.Combine(_appDir, "morphix-app", "assets", "icons", "morphix.ico");

            if (File.Exists(setupIco))
            {
                try
                {
                    using (var ico = new Icon(setupIco, 64, 64))
                    using (var bmp = ico.ToBitmap())
                    {
                        e.Graphics.DrawImage(bmp, new Rectangle(24, 30, 64, 64));
                    }
                }
                catch { }
            }
            if (File.Exists(appIco))
            {
                try
                {
                    using (var ico = new Icon(appIco, 64, 64))
                    using (var bmp = ico.ToBitmap())
                    {
                        e.Graphics.DrawImage(bmp, new Rectangle(86, 98, 64, 64));
                    }
                }
                catch { }
            }
        }

        private void BuildWelcomePage()
        {
            _pageWelcome = new Panel { Dock = DockStyle.Fill };
            var title = new Label
            {
                Text = "Welcome to Morphix Setup",
                Font = new Font("Segoe UI", 16, FontStyle.Bold),
                Location = new Point(10, 15),
                Size = new Size(440, 34),
                UseMnemonic = false
            };
            var desc = new Label
            {
                Text = "This wizard will set up Morphix on your computer as a standard user.\n\n" +
                       "Morphix is a 100% offline, local-only file conversion suite for images, " +
                       "audio, documents, spreadsheets, and archives.\n\n" +
                       "- Creates an isolated Python virtual environment (.venv)\n" +
                       "- Installs required local dependencies\n" +
                       "- Compiles morphix.exe and update.exe launchers\n" +
                       "- No administrator privileges or firewall changes required",
                Font = new Font("Segoe UI", 10),
                ForeColor = Color.FromArgb(205, 210, 222),
                Location = new Point(10, 65),
                Size = new Size(440, 260),
                UseMnemonic = false
            };
            _pageWelcome.Controls.Add(title);
            _pageWelcome.Controls.Add(desc);
        }

        private void BuildOptionsPage()
        {
            _pageOptions = new Panel { Dock = DockStyle.Fill };
            var title = new Label
            {
                Text = "Installation Options",
                Font = new Font("Segoe UI", 15, FontStyle.Bold),
                Location = new Point(10, 15),
                Size = new Size(440, 32),
                UseMnemonic = false
            };

            _chkDesktop = new CheckBox
            {
                Text = "Create Desktop shortcut (Morphix.lnk)",
                Checked = true,
                Location = new Point(14, 70),
                Size = new Size(420, 28),
                Font = new Font("Segoe UI", 10),
                UseMnemonic = false
            };
            _chkStartMenu = new CheckBox
            {
                Text = "Create Start Menu shortcut (Programs\\Morphix)",
                Checked = true,
                Location = new Point(14, 108),
                Size = new Size(420, 28),
                Font = new Font("Segoe UI", 10),
                UseMnemonic = false
            };
            _chkStartup = new CheckBox
            {
                Text = "Launch automatically on Windows startup",
                Checked = false,
                Location = new Point(14, 146),
                Size = new Size(420, 28),
                Font = new Font("Segoe UI", 10),
                UseMnemonic = false
            };
            _chkLaunchAfter = new CheckBox
            {
                Text = "Launch Morphix after setup completes",
                Checked = true,
                Location = new Point(14, 184),
                Size = new Size(420, 28),
                Font = new Font("Segoe UI", 10),
                UseMnemonic = false
            };

            _pageOptions.Controls.Add(title);
            _pageOptions.Controls.Add(_chkDesktop);
            _pageOptions.Controls.Add(_chkStartMenu);
            _pageOptions.Controls.Add(_chkStartup);
            _pageOptions.Controls.Add(_chkLaunchAfter);
        }

        private void BuildInstallPage()
        {
            _pageInstall = new Panel { Dock = DockStyle.Fill };
            _lblStatus = new Label
            {
                Text = "Preparing installation...",
                Font = new Font("Segoe UI", 12, FontStyle.Bold),
                Location = new Point(10, 12),
                Size = new Size(440, 26),
                UseMnemonic = false
            };
            _progressBar = new ProgressBar
            {
                Location = new Point(10, 48),
                Size = new Size(440, 22),
                Minimum = 0,
                Maximum = 100,
                Style = ProgressBarStyle.Continuous
            };
            _lblPercent = new Label
            {
                Text = "0%",
                Font = new Font("Segoe UI", 9, FontStyle.Bold),
                Location = new Point(10, 76),
                Size = new Size(100, 20),
                UseMnemonic = false
            };
            _lblEta = new Label
            {
                Text = "Calculating...",
                Font = new Font("Segoe UI", 9),
                ForeColor = Color.FromArgb(170, 175, 190),
                TextAlign = ContentAlignment.TopRight,
                Location = new Point(200, 76),
                Size = new Size(250, 20),
                UseMnemonic = false
            };
            _logBox = new TextBox
            {
                Multiline = true,
                ReadOnly = true,
                ScrollBars = ScrollBars.Vertical,
                BackColor = Color.FromArgb(14, 14, 18),
                ForeColor = Color.FromArgb(200, 220, 200),
                Font = new Font("Consolas", 8.5f),
                Location = new Point(10, 104),
                Size = new Size(440, 240)
            };

            _pageInstall.Controls.Add(_lblStatus);
            _pageInstall.Controls.Add(_progressBar);
            _pageInstall.Controls.Add(_lblPercent);
            _pageInstall.Controls.Add(_lblEta);
            _pageInstall.Controls.Add(_logBox);
        }

        private void BuildFinishPage()
        {
            _pageFinish = new Panel { Dock = DockStyle.Fill };
            var title = new Label
            {
                Text = "Morphix Setup Complete",
                Font = new Font("Segoe UI", 16, FontStyle.Bold),
                ForeColor = Color.FromArgb(74, 222, 128),
                Location = new Point(10, 20),
                Size = new Size(440, 34),
                UseMnemonic = false
            };
            var desc = new Label
            {
                Text = "Morphix has been installed and verified.\n\n" +
                       "You can launch Morphix anytime using morphix.exe, your Desktop shortcut, " +
                       "or Start Menu.\n\n" +
                       "Click Finish to close this wizard.",
                Font = new Font("Segoe UI", 10),
                Location = new Point(10, 75),
                Size = new Size(440, 200),
                UseMnemonic = false
            };
            _pageFinish.Controls.Add(title);
            _pageFinish.Controls.Add(desc);
        }

        private void ShowPage(int idx)
        {
            _pageIndex = idx;
            _pageWelcome.Visible = idx == 0;
            _pageOptions.Visible = idx == 1;
            _pageInstall.Visible = idx == 2;
            _pageFinish.Visible = idx == 3;

            _btnBack.Enabled = idx == 1;
            _btnNext.Visible = idx != 2;
            _btnNext.Text = idx == 0 ? "Next >" : idx == 1 ? "Install" : "Finish";
            _btnCancel.Enabled = idx != 3;
        }

        private void BtnNext_Click(object sender, EventArgs e)
        {
            if (_pageIndex == 0)
            {
                ShowPage(1);
            }
            else if (_pageIndex == 1)
            {
                ShowPage(2);
                StartInstallation();
            }
            else if (_pageIndex == 3)
            {
                if (_installSucceeded && _chkLaunchAfter.Checked)
                {
                    string exe = Path.Combine(_appDir, "morphix.exe");
                    if (File.Exists(exe))
                    {
                        try { Process.Start(exe); } catch { }
                    }
                }
                Close();
            }
        }

        private void StartInstallation()
        {
            _installStart = DateTime.UtcNow;
            string scriptPath = Path.Combine(_appDir, "morphix-app", "scripts", "setup.ps1");
            if (!File.Exists(scriptPath))
            {
                AppendLog("[ERROR] setup.ps1 not found at: " + scriptPath);
                _lblStatus.Text = "Setup script missing.";
                return;
            }

            string args = string.Format(
                "-NoProfile -ExecutionPolicy Bypass -File \"{0}\"{1}{2}{3}",
                scriptPath,
                _chkDesktop.Checked ? " -DesktopShortcut" : "",
                _chkStartMenu.Checked ? " -StartMenuShortcut" : "",
                _chkStartup.Checked ? " -StartupShortcut" : ""
            );

            var psi = new ProcessStartInfo
            {
                FileName = "powershell.exe",
                Arguments = args,
                WorkingDirectory = _appDir,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true
            };

            var proc = new Process { StartInfo = psi, EnableRaisingEvents = true };
            proc.OutputDataReceived += (s, ev) => { if (ev.Data != null) HandleOutput(ev.Data); };
            proc.ErrorDataReceived += (s, ev) => { if (ev.Data != null) HandleOutput("[stderr] " + ev.Data); };
            proc.Exited += (s, ev) =>
            {
                BeginInvoke((Action)(() =>
                {
                    _installSucceeded = proc.ExitCode == 0;
                    if (_installSucceeded)
                    {
                        UpdateProgress(100, "Installation complete.");
                        ShowPage(3);
                    }
                    else
                    {
                        _lblStatus.Text = "Installation failed (exit code " + proc.ExitCode + ").";
                        _btnCancel.Enabled = true;
                    }
                }));
            };

            proc.Start();
            proc.BeginOutputReadLine();
            proc.BeginErrorReadLine();
        }

        private void HandleOutput(string line)
        {
            BeginInvoke((Action)(() =>
            {
                var m = Regex.Match(line, @"^\[STEP:(\d+)\]\s*(.*)$");
                if (m.Success)
                {
                    int pct = Math.Min(100, Math.Max(0, int.Parse(m.Groups[1].Value)));
                    UpdateProgress(pct, m.Groups[2].Value);
                }
                AppendLog(line);
            }));
        }

        private void UpdateProgress(int pct, string status)
        {
            _currentPct = pct;
            _progressBar.Value = pct;
            _lblPercent.Text = pct + "%";
            if (!string.IsNullOrEmpty(status)) _lblStatus.Text = status;

            if (pct > 5 && pct < 100)
            {
                double elapsed = (DateTime.UtcNow - _installStart).TotalSeconds;
                double remaining = elapsed * (100 - pct) / pct;
                int remSec = Math.Max(1, (int)Math.Round(remaining));
                if (remSec >= 60)
                    _lblEta.Text = string.Format("~{0}m {1}s remaining", remSec / 60, remSec % 60);
                else
                    _lblEta.Text = string.Format("~{0}s remaining", remSec);
            }
            else if (pct >= 100)
            {
                _lblEta.Text = "Done";
            }
        }

        private void AppendLog(string line)
        {
            _logBox.AppendText(line + Environment.NewLine);
        }

        [STAThread]
        public static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupWizardForm());
        }
    }
}
