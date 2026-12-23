// Talk to the Python service over JSON lines (game_ai.bridge, docs/PROTOCOL.md): one request
// line in, one reply line out. Build requests with your own JSON library (or Json.Quote) and
// read replies with it; this class only owns the child process and the line framing.
using System;
using System.Diagnostics;
using System.IO;
using System.Text;

namespace GameAi
{
    public sealed class Bridge : IDisposable
    {
        readonly Process process;
        readonly StreamWriter input;
        readonly StreamReader output;
        readonly object gate = new object();

        /// <param name="python">python executable, e.g. "python" or a bundled path</param>
        /// <param name="arguments">extra arguments, e.g. "--pack town=build/ko"</param>
        public Bridge(string python = "python", string arguments = "", string workingDirectory = null)
        {
            var info = new ProcessStartInfo(python, ("-m game_ai.bridge " + arguments).Trim())
            {
                UseShellExecute = false,
                RedirectStandardInput = true,
                RedirectStandardOutput = true,
                RedirectStandardError = false,
                CreateNoWindow = true,
                StandardOutputEncoding = new UTF8Encoding(false),
            };
            if (workingDirectory != null) info.WorkingDirectory = workingDirectory;
            info.Environment["PYTHONIOENCODING"] = "utf-8";
            process = Process.Start(info) ?? throw new InvalidOperationException("bridge did not start");
            input = new StreamWriter(process.StandardInput.BaseStream, new UTF8Encoding(false)) { AutoFlush = true, NewLine = "\n" };
            output = process.StandardOutput;
        }

        /// <summary>Send one JSON request (no newlines) and return the JSON reply line.</summary>
        public string Call(string requestJson)
        {
            if (requestJson.IndexOf('\n') >= 0) throw new ArgumentException("one line per request");
            lock (gate)
            {
                input.WriteLine(requestJson);
                return output.ReadLine() ?? throw new IOException("bridge closed");
            }
        }

        public void Dispose()
        {
            try { input.Close(); } catch (IOException) { }
            if (!process.WaitForExit(3000)) process.Kill();
            process.Dispose();
        }
    }
}
