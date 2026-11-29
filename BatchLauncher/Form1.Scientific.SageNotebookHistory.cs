using System.Diagnostics;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace BatchLauncher;

public partial class Form1
{
    private JsonObject ScientificNotebookHistoryEvidence(string directory)
    {
        JsonObject State(string state, string detail) => new() { ["state"] = state, ["detail"] = detail };
        try
        {
            var project = _workspace.Projects?.FirstOrDefault(item => item.Id == "jupyter-studio");
            if (project?.Service?.Kind != "jupyter") return State("unknown", "The active profile has no Jupyter service.");
            var python = ExpandProjectValue(project, project.Service.Python);
            if (!Path.IsPathFullyQualified(python) || !File.Exists(python))
                return State("unknown", "The configured Jupyter interpreter is unavailable.");
            var output = Path.Combine(directory, "handoff");
            foreach (var name in new[] { "results.json", "sage-result.json", "sage-request.json", "source.ipynb", "executed.ipynb", "kernels/sage-handoff/kernel.json" })
            {
                var file = Path.Combine(output, name.Replace('/', Path.DirectorySeparatorChar));
                if (!File.Exists(file) || new FileInfo(file).Length > 2097152)
                    return State("stale", "A saved notebook evidence file is missing or too large: " + name);
            }
            var script = Path.Combine(ScientificSourceRoot, "tools", "sage_jupyter_handoff.py");
            if (!File.Exists(script)) return State("stale", "The pinned notebook verifier is missing.");
            var start = new ProcessStartInfo(python) { UseShellExecute = false, CreateNoWindow = true,
                WorkingDirectory = ScientificSourceRoot, RedirectStandardOutput = true, RedirectStandardError = true };
            foreach (var argument in new[] { script, "verify", "--output-root", output }) start.ArgumentList.Add(argument);
            start.Environment.Remove("PYTHONPATH");
            start.Environment["PYTHONNOUSERSITE"] = "1";
            using var process = new Process { StartInfo = start };
            if (!process.Start()) return State("unknown", "The configured Jupyter verifier did not start.");
            var stdout = process.StandardOutput.ReadToEndAsync();
            var stderr = process.StandardError.ReadToEndAsync();
            if (!process.WaitForExit(30000))
            {
                process.Kill(entireProcessTree: true);
                return State("unknown", "The saved notebook check exceeded 30 seconds.");
            }
            Task.WaitAll(stdout, stderr);
            if (process.ExitCode != 0)
            {
                var line = stderr.Result.Split('\n', StringSplitOptions.RemoveEmptyEntries).LastOrDefault()?.Trim() ?? "verification failed";
                return State("stale", line.Length > 300 ? line[..300] : line);
            }
            using var verdict = JsonDocument.Parse(stdout.Result);
            if (verdict.RootElement.GetProperty("verdict").GetString() != "verified-typed-handoff")
                return State("stale", "The saved notebook verifier returned a different verdict.");
            return State("current", "Saved Sage input, notebook, kernel, source and interpreter verified after reopen.");
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException
            or JsonException or System.ComponentModel.Win32Exception or AggregateException)
        {
            return State("unknown", error.Message.Length > 300 ? error.Message[..300] : error.Message);
        }
    }
}
