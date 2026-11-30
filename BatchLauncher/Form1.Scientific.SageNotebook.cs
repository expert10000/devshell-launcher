using System.Diagnostics;
using System.Text;
using System.Text.Json;

namespace BatchLauncher;

public partial class Form1
{
    private async Task ScientificExecuteSageNotebookAsync(ScientificJob job)
    {
        var parameters = job.Request?.GetProperty("parameters") ?? throw new InvalidDataException("Notebook parameters are missing.");
        var python = parameters.GetProperty("jupyterPython").GetString() ?? "";
        var sageResult = parameters.GetProperty("sageResultPath").GetString() ?? "";
        if (!Path.IsPathFullyQualified(python) || !File.Exists(python)
            || !Path.IsPathFullyQualified(sageResult) || !File.Exists(sageResult))
            throw new InvalidOperationException("Select existing absolute Jupyter Python and Sage result paths.");
        var script = Path.Combine(ScientificSourceRoot, "tools", "sage_jupyter_handoff.py");
        if (new FileInfo(sageResult).Length > 65536) throw new InvalidDataException("Sage result exceeds 64 KiB.");
        using var sageDocument = JsonDocument.Parse(File.ReadAllText(sageResult));
        var operation = sageDocument.RootElement.GetProperty("operation").GetString();
        var notebookName = operation switch
        {
            "rational.add" => "sage_exact_handoff.ipynb",
            "polynomial.factor" => "sage_polynomial_handoff.ipynb",
            "matrix.solve" => "sage_matrix_handoff.ipynb",
            _ => throw new InvalidOperationException("Only rational.add, polynomial.factor and matrix.solve notebook handoffs are supported.")
        };
        var notebook = Path.Combine(ScientificSourceRoot, "JupyterWorkspace", "notebooks", notebookName);
        if (!File.Exists(script) || !File.Exists(notebook)) throw new FileNotFoundException("Pinned notebook handoff source is missing.");
        foreach (var path in new[] { python, script, notebook, sageResult })
            job.ExecutedFiles.Add(ScientificRunFingerprint.ExecutedFile(path, path == python ? "executable" : "argument"));
        var output = Path.Combine(job.Directory, "handoff");
        var start = new ProcessStartInfo(python) { WorkingDirectory = ScientificSourceRoot,
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
            RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
        foreach (var argument in new[] { script, "run", "--sage-result", sageResult,
            "--output-root", output, "--run-id", job.Id }) start.ArgumentList.Add(argument);
        start.Environment.Remove("PYTHONPATH");
        start.Environment["PYTHONNOUSERSITE"] = "1";
        job.Stage = "jupyter-kernel";
        using var process = new Process { StartInfo = start };
        using var owner = new OwnedProcessJob();
        using var cancellation = CancellationTokenSource.CreateLinkedTokenSource(job.Cancellation.Token, _scientificLifetime.Token);
        cancellation.CancelAfter(TimeSpan.FromSeconds(180));
        if (!process.Start()) throw new InvalidOperationException("Could not start the pinned notebook runner.");
        owner.Add(process);
        var stdout = process.StandardOutput.ReadToEndAsync();
        var stderr = process.StandardError.ReadToEndAsync();
        try { await process.WaitForExitAsync(cancellation.Token); }
        catch (OperationCanceledException)
        {
            owner.Stop(); await process.WaitForExitAsync();
            if (job.Cancellation.IsCancellationRequested || _scientificLifetime.IsCancellationRequested) throw;
            throw new TimeoutException("Pinned notebook execution exceeded 180 seconds.");
        }
        ScientificLog(job, (await stdout) + (await stderr));
        job.ExitCode = process.ExitCode;
        var resultPath = Path.Combine(output, "results.json");
        if (process.ExitCode != 0 || !File.Exists(resultPath))
            throw new InvalidOperationException("Pinned notebook execution failed. Open the managed log.");
        using var result = JsonDocument.Parse(File.ReadAllText(resultPath));
        if (result.RootElement.GetProperty("runId").GetString() != job.Id
            || result.RootElement.GetProperty("state").GetString() != "succeeded")
            throw new InvalidDataException("Notebook result identity or state is invalid.");
        File.Copy(resultPath, Path.Combine(job.Directory, "results.json"));
    }
}
