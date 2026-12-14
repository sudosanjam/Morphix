using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading;

namespace Morphix
{
    class RunLauncher
    {
        static Process serverProcess = null;

        static int Main(string[] args)
        {
            Console.Title = "Morphix - Local Media Engine";
            Console.OutputEncoding = System.Text.Encoding.UTF8;

            string appDir = AppDomain.CurrentDomain.BaseDirectory;
            Directory.SetCurrentDirectory(appDir);

            Console.CancelKeyPress += (s, e) => { KillServerProcess(); };
            AppDomain.CurrentDomain.ProcessExit += (s, e) => { KillServerProcess(); };

            string venvPython = Path.Combine(appDir, ".venv", "Scripts", "python.exe");
            if (!File.Exists(venvPython))
            {
                Console.WriteLine("Virtual environment (.venv) not found. Please run setup.exe first.");
                Console.ReadKey();
                return 1;
            }

            int port = 7474;
            if (IsPortListening("127.0.0.1", port))
            {
                if (IsMorphixRunning("127.0.0.1", port))
                {
                    OpenBrowser("http://127.0.0.1:" + port);
                    Thread.Sleep(1000);
                    return 0;
                }
                Console.WriteLine("[ERROR] Port " + port + " is already in use by another application.");
                Console.ReadKey();
                return 1;
            }

            var psi = new ProcessStartInfo
            {
                FileName = venvPython,
                Arguments = "-m app.cli.main serve --tray",
                WorkingDirectory = appDir,
                UseShellExecute = false
            };

            serverProcess = Process.Start(psi);
            ThreadPool.QueueUserWorkItem(_ => WaitForPortAndOpenBrowser("127.0.0.1", port));
            serverProcess.WaitForExit();
            return 0;
        }

        static bool IsMorphixRunning(string host, int port)
        {
            try
            {
                var req = (HttpWebRequest)WebRequest.Create("http://" + host + ":" + port + "/api/health");
                req.Timeout = 1000;
                req.Method = "GET";
                using (var resp = (HttpWebResponse)req.GetResponse())
                {
                    return resp.StatusCode == HttpStatusCode.OK;
                }
            }
            catch { return false; }
        }

        static bool IsPortListening(string host, int port)
        {
            try
            {
                using (var client = new TcpClient())
                {
                    var result = client.BeginConnect(host, port, null, null);
                    return result.AsyncWaitHandle.WaitOne(300) && client.Connected;
                }
            }
            catch { return false; }
        }

        static void OpenBrowser(string url)
        {
            try { Process.Start(new ProcessStartInfo { FileName = url, UseShellExecute = true }); } catch { }
        }

        static void WaitForPortAndOpenBrowser(string host, int port)
        {
            for (int i = 0; i < 60; i++)
            {
                if (serverProcess != null && serverProcess.HasExited) return;
                Thread.Sleep(300);
                if (IsPortListening(host, port))
                {
                    OpenBrowser("http://" + host + ":" + port);
                    return;
                }
            }
        }

        static void KillServerProcess()
        {
            try
            {
                if (serverProcess != null && !serverProcess.HasExited) serverProcess.Kill();
            }
            catch { }
        }
    }
}
