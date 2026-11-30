using System.Diagnostics;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace BatchLauncher;

public partial class Form1
{
    private const string SageCandidates = "for candidate in /usr/bin/sage /usr/local/bin/sage \"$HOME/miniforge3/envs/sage/bin/sage\" \"$HOME/mambaforge/envs/sage/bin/sage\" \"$HOME/miniconda3/envs/sage/bin/sage\"; do if test -x \"$candidate\"; then ";
    private const string SageMissing = "fi; done; echo 'SageMath is missing in the selected WSL distribution. Install Sage in a conda environment named sage.' >&2; exit 127";
    private const string SageSmokeCode = "from sage.all import PolynomialRing, QQ; R = PolynomialRing(QQ, \"x\"); x = R.gen(); result = (x*x - 1).factor(); assert str(result) == \"(x - 1) * (x + 1)\"; print(\"verified: \" + str(result))";
    private const string SageIdentity = "if command -v sha256sum >/dev/null 2>&1; then printf '[fingerprint] sage=' >&2; sha256sum \"$candidate\" | cut -d' ' -f1 >&2; prefix=\"${candidate%/bin/sage}\"; if test -f \"$prefix/conda-meta/history\"; then printf '[fingerprint] condaHistory=' >&2; sha256sum \"$prefix/conda-meta/history\" | cut -d' ' -f1 >&2; fi; set -- \"$prefix\"/conda-meta/*.json; if test -f \"$1\"; then printf '[fingerprint] condaPackages=' >&2; (cd \"$prefix/conda-meta\" && for record in *.json; do printf '%s\\0' \"$record\"; sha256sum \"$record\" | cut -d' ' -f1; done) | sha256sum | cut -d' ' -f1 >&2; fi; if command -v dpkg-query >/dev/null 2>&1; then printf '[fingerprint] systemPackages=' >&2; dpkg-query -W -f='${binary:Package}\\t${Version}\\n' 2>/dev/null | LC_ALL=C sort | sha256sum | cut -d' ' -f1 >&2; fi; for tool in /bin/sh /usr/bin/timeout; do if test -f \"$tool\"; then if test \"$tool\" = /bin/sh; then printf '[fingerprint] wslShell=' >&2; else printf '[fingerprint] wslTimeout=' >&2; fi; sha256sum \"$tool\" | cut -d' ' -f1 >&2; fi; done; fi; ";
    private static string? ScientificSageCurrentEvidence(int timeoutMs = 30000)
    {
        try
        {
            var start = new ProcessStartInfo("wsl.exe") { UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, RedirectStandardError = true };
            foreach (var argument in new[] { "-d", ScientificSageDistro(), "--exec", "/bin/sh", "-c",
                SageCandidates + SageIdentity + "exit 0; " + SageMissing }) start.ArgumentList.Add(argument);
            using var process = new Process { StartInfo = start };
            if (!process.Start()) return null;
            var stdout = process.StandardOutput.ReadToEndAsync();
            var stderr = process.StandardError.ReadToEndAsync();
            if (!process.WaitForExit(timeoutMs)) { process.Kill(entireProcessTree: true); return null; }
            Task.WaitAll(stdout, stderr);
            return process.ExitCode == 0 ? stderr.Result : null;
        }
        catch (Exception exception) when (exception is IOException or InvalidOperationException or System.ComponentModel.Win32Exception or AggregateException)
        {
            return null;
        }
    }
    private static string ScientificSageDistro()
    {
        var distro = Environment.GetEnvironmentVariable("MATH3D_WSL_DISTRO") ?? "Ubuntu";
        if (!Regex.IsMatch(distro, "^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")) throw new InvalidOperationException("Invalid MATH3D_WSL_DISTRO name.");
        return distro;
    }

    private object ScientificSageStart(string profileId, string runtimeId, JsonElement request)
    {
        if (runtimeId != "sage-wsl") throw new InvalidOperationException("Select SageMath / WSL Ubuntu.");
        var recipe = request.GetProperty("recipeId").GetString() ?? "";
        if (recipe is not ("sage.version" or "sage.factor-smoke" or "sage.qualify-exact" or "sage.exact.v1" or "sage.notebook-handoff")) throw new InvalidOperationException("Sage recipe is not registered.");
        var operation = recipe == "sage.exact.v1" ? request.GetProperty("operation").GetString() ?? "" : "";
        if (recipe == "sage.exact.v1" && operation is not ("rational.add" or "polynomial.factor" or "matrix.solve" or "number-field.quadratic.inspect"))
            throw new InvalidOperationException("Sage exact operation is not registered.");
        var parameters = recipe is "sage.exact.v1" or "sage.notebook-handoff" ? request.GetProperty("parameters") : default;
        if (recipe == "sage.exact.v1" && (parameters.ValueKind != JsonValueKind.Object || parameters.GetRawText().Length > 8192))
            throw new InvalidOperationException("Sage exact parameters must be a bounded JSON object.");
        if (recipe == "sage.notebook-handoff" && (parameters.ValueKind != JsonValueKind.Object || parameters.GetRawText().Length > 4096))
            throw new InvalidOperationException("Notebook handoff needs bounded path parameters.");
        if (!_scientificGate.Wait(0)) throw new InvalidOperationException("Another Scientific job is running; stop or wait for it.");
        try
        {
            var directory = Path.Combine(ScientificDataRoot, "runs", Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(directory);
            var job = new ScientificJob { ProfileId = profileId, RuntimeId = runtimeId, RecipeId = recipe, Directory = directory };
            _scientificJobs[profileId + ":" + runtimeId] = job;
            var outputs = recipe == "sage.exact.v1"
                ? new System.Text.Json.Nodes.JsonArray(
                    new System.Text.Json.Nodes.JsonObject { ["path"] = "exact/results.json", ["mediaType"] = "application/json" },
                    new System.Text.Json.Nodes.JsonObject { ["path"] = "exact/worker-request.json", ["mediaType"] = "application/json" })
                : recipe == "sage.notebook-handoff"
                    ? new System.Text.Json.Nodes.JsonArray(
                        new System.Text.Json.Nodes.JsonObject { ["path"] = "handoff/executed.ipynb", ["mediaType"] = "application/x-ipynb+json" },
                        new System.Text.Json.Nodes.JsonObject { ["path"] = "handoff/sage-result.json", ["mediaType"] = "application/json" },
                        new System.Text.Json.Nodes.JsonObject { ["path"] = "handoff/results.json", ["mediaType"] = "application/json" })
                    : null;
            ScientificWriteRequest(job, recipe is "sage.exact.v1" or "sage.notebook-handoff" ? parameters : null,
                additionalOutputs: outputs,
                timeoutSeconds: recipe == "sage.qualify-exact" ? 600 : recipe == "sage.notebook-handoff" ? 180 : 120);
            if (recipe == "sage.notebook-handoff")
                ScientificNotebookRunRecovery.MarkStarted(directory, job.Id, profileId);
            if (recipe == "sage.exact.v1")
            {
                File.WriteAllText(Path.Combine(directory, "exact-operation.json"),
                    JsonSerializer.Serialize(new { operation, parameters }, ScientificJson), Encoding.UTF8);
            }
            _ = ScientificRunSageAsync(job);
            return ScientificJobSnapshot(job);
        }
        catch { _scientificGate.Release(); throw; }
    }

    private async Task ScientificRunSageAsync(ScientificJob job)
    {
        var timer = Stopwatch.StartNew();
        try
        {
            if (job.RecipeId == "sage.qualify-exact")
            {
                await ScientificExecuteSageQualificationAsync(job);
                job.Stage = "completed"; job.State = "succeeded";
                return;
            }
            if (job.RecipeId == "sage.exact.v1")
            {
                await ScientificExecuteSageExactAsync(job);
                job.Stage = "completed"; job.State = "succeeded";
                return;
            }
            if (job.RecipeId == "sage.notebook-handoff")
            {
                await ScientificExecuteSageNotebookAsync(job);
                job.Stage = "completed"; job.State = "succeeded";
                return;
            }
            job.Stage = "wsl-start";
            // Sage in a WSL Conda environment can take over 30 seconds just to import.
            // Keep a bounded inner timeout, but do not treat normal startup as a failed test.
            var script = SageCandidates + SageIdentity + (job.RecipeId == "sage.version"
                ? "echo '[stage] SageMath starting' >&2; exec /usr/bin/timeout --kill-after=1s 75s \"$candidate\" --version; "
                : "echo '[stage] SageMath starting' >&2; exec /usr/bin/timeout --kill-after=1s 75s \"$candidate\" -c '" + SageSmokeCode + "'; ") + SageMissing;
            var start = new ProcessStartInfo("wsl.exe")
            {
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
            };
            var distro = ScientificSageDistro();
            foreach (var argument in new[] { "-d", distro, "--exec", "/bin/sh", "-c", script }) start.ArgumentList.Add(argument);
            job.ExecutedFiles.Add(ScientificRunFingerprint.ExecutedFile(Path.Combine(Environment.SystemDirectory, "wsl.exe"), "wsl-transport"));
            job.ExecutedFiles.Add(ScientificRunFingerprint.CommandIdentity(job.RecipeId, script));
            ScientificLog(job, job.RecipeId == "sage.version" ? "$ wsl Ubuntu / SageMath --version\n" : "$ wsl Ubuntu / SageMath exact factorization smoke test\n");
            using var process = new Process { StartInfo = start };
            using var owner = new OwnedProcessJob();
            using var cancellation = CancellationTokenSource.CreateLinkedTokenSource(job.Cancellation.Token, _scientificLifetime.Token);
            cancellation.CancelAfter(TimeSpan.FromSeconds(120));
            if (!process.Start()) throw new InvalidOperationException("Could not start WSL.");
            owner.Add(process);
            var output = new StringBuilder();
            var fingerprintOutput = new StringBuilder();
            async Task Drain(StreamReader reader, bool capture)
            {
                var buffer = new char[1024]; int count;
                while ((count = await reader.ReadAsync(buffer.AsMemory())) > 0)
                {
                    var chunk = new string(buffer, 0, count);
                    if (!capture && chunk.Contains("[stage] SageMath starting", StringComparison.Ordinal)) job.Stage = "sage-start";
                    if (capture && output.Length < 4096) output.Append(chunk.AsSpan(0, Math.Min(count, 4096 - output.Length)));
                    if (!capture && fingerprintOutput.Length < 4096) fingerprintOutput.Append(chunk.AsSpan(0, Math.Min(count, 4096 - fingerprintOutput.Length)));
                    ScientificLog(job, chunk);
                }
            }
            var stdout = Drain(process.StandardOutput, true);
            var stderr = Drain(process.StandardError, false);
            try { await process.WaitForExitAsync(cancellation.Token); }
            catch (OperationCanceledException)
            {
                owner.Stop(); await process.WaitForExitAsync(); await Task.WhenAll(stdout, stderr);
                if (job.FingerprintComponents != null) ScientificRunFingerprint.RecordWslEvidence(job.FingerprintComponents, job.ExecutedFiles, fingerprintOutput.ToString());
                if (job.Cancellation.IsCancellationRequested || _scientificLifetime.IsCancellationRequested) throw;
                throw new TimeoutException("SageMath WSL test exceeded 120 seconds.");
            }
            await Task.WhenAll(stdout, stderr);
            if (job.FingerprintComponents != null) ScientificRunFingerprint.RecordWslEvidence(job.FingerprintComponents, job.ExecutedFiles, fingerprintOutput.ToString());
            job.ExitCode = process.ExitCode;
            if (process.ExitCode == 124) throw new TimeoutException("SageMath did not respond within 75 seconds after WSL started. See the job log.");
            if (process.ExitCode != 0) throw new InvalidOperationException($"SageMath test exited {process.ExitCode}. See the job log.");
            var text = output.ToString().Trim();
            if (job.RecipeId == "sage.version" && !text.Contains("10.", StringComparison.Ordinal) && !text.Contains("SageMath", StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("SageMath version response was not recognized.");
            if (job.RecipeId == "sage.factor-smoke" && text != "verified: (x - 1) * (x + 1)")
                throw new InvalidOperationException("Exact factorization result did not match the expected value.");
            File.WriteAllText(Path.Combine(job.Directory, "results.json"), JsonSerializer.Serialize(new
            {
                versions = job.RecipeId == "sage.version" ? new Dictionary<string, string> { ["sage"] = text } : new Dictionary<string, string>(),
                validatedCapabilities = job.RecipeId == "sage.factor-smoke" ? new[] { "math.symbolic" } : Array.Empty<string>(),
                diagnostics = new[] { new { severity = "info", message = text } },
                evidence = new { distro, test = job.RecipeId, output = text }
            }, ScientificJson), Encoding.UTF8);
            job.Stage = "completed"; job.State = "succeeded";
        }
        catch (OperationCanceledException) { job.State = "cancelled"; job.Error = "Only this owned Sage test was stopped."; }
        catch (TimeoutException exception) { job.State = "timed-out"; job.Error = exception.Message; }
        catch (Exception exception) { job.State = "failed"; job.Error = exception.Message; }
        finally
        {
            job.DurationMs = timer.ElapsedMilliseconds;
            try { ScientificFinish(job); ScientificLog(job, $"\n[{job.State}] {job.DurationMs} ms {job.Error}\n"); }
            catch (Exception exception) { Debug.WriteLine($"Sage test finalization failed: {exception}"); }
            finally { ScientificSend(new { type = "scientific.runtime.job", job = ScientificJobSnapshot(job) }); _scientificGate.Release(); }
        }
    }

    private async Task ScientificExecuteSageExactAsync(ScientificJob job)
    {
        var source = ScientificSourceRoot;
        var adapter = Path.Combine(source, "tools", "scientific-sage-wsl.py");
        var worker = Path.Combine(source, "tools", "scientific-sage-worker.py");
        if (!File.Exists(adapter) || !File.Exists(worker)) throw new FileNotFoundException("Sage exact adapter or worker is missing.");
        var identity = await Task.Run(() => ScientificSageCurrentEvidence(90000), job.Cancellation.Token);
        if (identity == null || job.FingerprintComponents == null) throw new InvalidOperationException("Sage WSL identity is unavailable.");
        ScientificRunFingerprint.RecordWslEvidence(job.FingerprintComponents, job.ExecutedFiles, identity);
        var python = ScientificExecutable("python.exe");
        foreach (var path in new[] { python, adapter, worker })
            job.ExecutedFiles.Add(ScientificRunFingerprint.ExecutedFile(path, path == python ? "executable" : "argument"));
        using var operation = JsonDocument.Parse(File.ReadAllText(Path.Combine(job.Directory, "exact-operation.json")));
        var child = Path.Combine(job.Directory, "exact");
        Directory.CreateDirectory(child);
        File.WriteAllText(Path.Combine(child, "request.json"), JsonSerializer.Serialize(new
        {
            schemaVersion = 1, runId = job.Id, runtimeId = "sage-wsl", recipeId = "sage.exact.v1",
            operation = operation.RootElement.GetProperty("operation").GetString(),
            parameters = operation.RootElement.GetProperty("parameters")
        }, ScientificJson), new UTF8Encoding(false));
        var start = new ProcessStartInfo(python) { WorkingDirectory = source, UseShellExecute = false,
            CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
        foreach (var argument in new[] { adapter, "--distro", ScientificSageDistro(), "run", "--request", Path.Combine(child, "request.json") })
            start.ArgumentList.Add(argument);
        start.Environment.Remove("PYTHONPATH");
        start.Environment["PYTHONNOUSERSITE"] = "1";
        job.Stage = "sage-exact-worker";
        using var process = new Process { StartInfo = start };
        using var owner = new OwnedProcessJob();
        using var cancellation = CancellationTokenSource.CreateLinkedTokenSource(job.Cancellation.Token, _scientificLifetime.Token);
        cancellation.CancelAfter(TimeSpan.FromSeconds(150));
        if (!process.Start()) throw new InvalidOperationException("Could not start the Sage exact adapter.");
        owner.Add(process);
        var stdout = process.StandardOutput.ReadToEndAsync();
        var stderr = process.StandardError.ReadToEndAsync();
        try { await process.WaitForExitAsync(cancellation.Token); }
        catch (OperationCanceledException)
        {
            owner.Stop(); await process.WaitForExitAsync();
            if (job.Cancellation.IsCancellationRequested || _scientificLifetime.IsCancellationRequested) throw;
            throw new TimeoutException("Sage exact operation exceeded 150 seconds.");
        }
        ScientificLog(job, (await stdout) + (await stderr));
        job.ExitCode = process.ExitCode;
        var resultPath = Path.Combine(child, "results.json");
        if (!File.Exists(resultPath) || new FileInfo(resultPath).Length > 1048576)
            throw new InvalidDataException("Sage exact result is missing or too large.");
        using var result = JsonDocument.Parse(File.ReadAllText(resultPath));
        if (result.RootElement.GetProperty("runId").GetString() != job.Id)
            throw new InvalidDataException("Sage result identity does not match the managed job.");
        File.Copy(resultPath, Path.Combine(job.Directory, "results.json"));
        if (process.ExitCode != 0 || result.RootElement.GetProperty("state").GetString() != "succeeded")
            throw new InvalidOperationException("Sage rejected the bounded request. Open the typed result for diagnostics.");
    }
}
