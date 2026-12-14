using System;
using System.Diagnostics;
using System.IO;

namespace Morphix
{
    class UpdateLauncher
    {
        static int Main(string[] args)
        {
            Console.Title = "Morphix - Safe Updater";
            Console.OutputEncoding = System.Text.Encoding.UTF8;

            string appDir = AppDomain.CurrentDomain.BaseDirectory;
            Directory.SetCurrentDirectory(appDir);

            string gitExe = ResolveGit(appDir);
            if (string.IsNullOrEmpty(gitExe) || !Directory.Exists(Path.Combine(appDir, ".git")))
            {
                Console.WriteLine("[INFO] Git or .git repository not found. Skipping source update.");
                SyncPythonDeps(appDir);
                return 0;
            }

            // Abort if uncommitted local changes exist
            string statusOut = RunCapture(gitExe, "status --porcelain", appDir);
            if (!string.IsNullOrWhiteSpace(statusOut))
            {
                Console.ForegroundColor = ConsoleColor.Red;
                Console.WriteLine("[ABORT] Uncommitted local changes detected. Please commit or stash them before updating.");
                Console.ResetColor();
                Console.ReadKey();
                return 1;
            }

            string preUpdateSha = RunCapture(gitExe, "rev-parse HEAD", appDir).Trim();
            Console.WriteLine("[1/3] Current commit: " + preUpdateSha);

            Console.WriteLine("[2/3] Pulling fast-forward updates from origin/main...");
            if (RunInteractive(gitExe, "pull --ff-only origin main", appDir) != 0)
            {
                Console.WriteLine("[ERROR] git pull --ff-only failed. Repository left untouched.");
                Console.ReadKey();
                return 1;
            }

            Console.WriteLine("[3/3] Synchronizing dependencies...");
            bool depsOk = SyncPythonDeps(appDir);
            if (!depsOk && !string.IsNullOrEmpty(preUpdateSha))
            {
                Console.ForegroundColor = ConsoleColor.Red;
                Console.WriteLine("[ROLLBACK] Dependency/build step failed. Rolling back to " + preUpdateSha + "...");
                Console.ResetColor();
                RunInteractive(gitExe, "reset --hard " + preUpdateSha, appDir);
                Console.WriteLine("Rolled back successfully. Check your connection or requirements.txt.");
                Console.ReadKey();
                return 1;
            }

            Console.ForegroundColor = ConsoleColor.Green;
            Console.WriteLine("[SUCCESS] Morphix updated safely.");
            Console.ResetColor();
            Console.ReadKey();
            return 0;
        }

        static string ResolveGit(string appDir)
        {
            if (RunSilent("git", "--version", appDir) == 0) return "git";
            string[] candidates = {
                @"C:\Program Files\Git\cmd\git.exe",
                @"C:\Program Files (x86)\Git\cmd\git.exe",
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\Git\cmd\git.exe")
            };
            foreach (var c in candidates)
            {
                if (File.Exists(c)) return c;
            }
            return null;
        }

        static bool SyncPythonDeps(string appDir)
        {
            string venvPython = Path.Combine(appDir, ".venv", "Scripts", "python.exe");
            if (!File.Exists(venvPython)) return true;
            return RunInteractive(venvPython, "-m pip install -r requirements.txt", appDir) == 0;
        }

        static string RunCapture(string file, string args, string workingDir)
        {
            try
            {
                var psi = new ProcessStartInfo
                {
                    FileName = file,
                    Arguments = args,
                    WorkingDirectory = workingDir,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardOutput = true
                };
                using (var p = Process.Start(psi))
                {
                    string outStr = p.StandardOutput.ReadToEnd();
                    p.WaitForExit(10000);
                    return outStr;
                }
            }
            catch { return ""; }
        }

        static int RunInteractive(string file, string args, string workingDir)
        {
            try
            {
                var psi = new ProcessStartInfo { FileName = file, Arguments = args, WorkingDirectory = workingDir, UseShellExecute = false };
                using (var p = Process.Start(psi)) { p.WaitForExit(); return p.ExitCode; }
            }
            catch { return -1; }
        }

        static int RunSilent(string file, string args, string workingDir)
        {
            try
            {
                var psi = new ProcessStartInfo { FileName = file, Arguments = args, WorkingDirectory = workingDir, UseShellExecute = false, CreateNoWindow = true };
                using (var p = Process.Start(psi)) { p.WaitForExit(4000); return p.ExitCode; }
            }
            catch { return -1; }
        }
    }
}
