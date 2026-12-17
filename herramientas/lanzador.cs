// Grabless.exe: un doble clic y listo.
//  - Si ya está instalado, abre Grabless (sin ventana negra).
//  - Si no, abre el instalador con ventana; si falta Python, ofrece instalarlo con winget.
// Se compila con el compilador de C# que ya trae Windows (herramientas/compilar_lanzador.bat); no descarga nada.
using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("Grabless")]
[assembly: System.Reflection.AssemblyProduct("Grabless")]

static class Lanzador
{
    static readonly bool EN = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName != "es";

    [STAThread]
    static void Main()
    {
        string raiz = AppDomain.CurrentDomain.BaseDirectory;
        string pyw = PythonDelEntorno(raiz);
        if (pyw != null && File.Exists(Path.Combine(raiz, "config_local.py")))
        {
            Abrir(pyw, "grabless.pyw", raiz);
            return;
        }
        string sistema = PythonDelSistema();
        if (sistema == null)
        {
            var r = MessageBox.Show(EN
                ? "Grabless needs Python 3.11 or newer, which isn't installed.\n\nInstall it now with Windows' own installer (winget)? A window will ask you to confirm."
                : "Grabless necesita Python 3.11 o más nuevo y no está instalado.\n\n¿Instalarlo ahora con el instalador de Windows (winget)? Se abrirá una ventana para que confirmes.",
                "Grabless", MessageBoxButtons.YesNo, MessageBoxIcon.Question);
            if (r != DialogResult.Yes) return;
            try
            {
                var p = Process.Start(new ProcessStartInfo("winget", "install -e --id Python.Python.3.12 --scope user") { UseShellExecute = true });
                p.WaitForExit();
            }
            catch (Exception) { }
            sistema = PythonDelSistema();
            if (sistema == null)
            {
                MessageBox.Show(EN ? "Couldn't find Python. Install it from python.org and open Grabless again."
                                   : "No encontré Python. Instálalo desde python.org y vuelve a abrir Grabless.",
                                "Grabless", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
        }
        Abrir(sistema, "instalador.pyw", raiz);
    }

    static string PythonDelEntorno(string raiz)
    {
        foreach (var d in new[] { ".venv", Path.Combine("..", ".venv") })
        {
            string p = Path.GetFullPath(Path.Combine(raiz, d, "Scripts", "pythonw.exe"));
            if (File.Exists(p)) return p;
        }
        return null;
    }

    // Busca un pythonw.exe 3.11+ con Tk: el lanzador "py", el PATH y la carpeta donde lo deja winget.
    static string PythonDelSistema()
    {
        foreach (var cmd in new[] { "py", "python" })
        {
            string exe = Preguntar(cmd, (cmd == "py" ? "-3 " : "") +
                "-c \"import sys,tkinter;assert sys.version_info>=(3,11);print(sys.executable)\"");
            if (exe != null)
            {
                string w = Path.Combine(Path.GetDirectoryName(exe), "pythonw.exe");
                if (File.Exists(w)) return w;
            }
        }
        string base_ = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "Python");
        if (Directory.Exists(base_))
        {
            var dirs = Directory.GetDirectories(base_, "Python3*");
            Array.Sort(dirs);
            Array.Reverse(dirs);
            foreach (var d in dirs)
            {
                string w = Path.Combine(d, "pythonw.exe");
                if (File.Exists(w)) return w;
            }
        }
        return null;
    }

    static string Preguntar(string exe, string args)
    {
        try
        {
            var p = Process.Start(new ProcessStartInfo(exe, args)
            {
                UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true, CreateNoWindow = true
            });
            string salida = p.StandardOutput.ReadToEnd().Trim();
            p.WaitForExit(15000);
            return p.ExitCode == 0 && File.Exists(salida) ? salida : null;
        }
        catch (Exception) { return null; }
    }

    static void Abrir(string python, string script, string raiz)
    {
        Process.Start(new ProcessStartInfo(python, "\"" + Path.Combine(raiz, script) + "\"")
        {
            WorkingDirectory = raiz, UseShellExecute = false
        });
    }
}
