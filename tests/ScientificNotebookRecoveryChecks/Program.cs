using System.Text.Json;
using BatchLauncher;

var root = Path.Combine(Path.GetTempPath(), "devshell-notebook-recovery-" + Guid.NewGuid().ToString("N"));
Directory.CreateDirectory(Path.Combine(root, "runs"));
var started = new DateTimeOffset(2026, 11, 30, 10, 0, 0, TimeSpan.Zero);
var finished = started.AddSeconds(9);

string CreateRun(char character, string profile = "desktop-five", bool mark = true, char? folderCharacter = null)
{
    var id = new string(character, 32);
    var directory = Path.Combine(root, "runs", new string(folderCharacter ?? character, 32));
    Directory.CreateDirectory(directory);
    File.WriteAllText(Path.Combine(directory, "request.json"), JsonSerializer.Serialize(new
    {
        runId = id, profileId = profile, runtimeId = "sage-wsl", recipeId = "sage.notebook-handoff"
    }));
    if (mark) ScientificNotebookRunRecovery.MarkStarted(directory, id, profile, 12345, 67890, started);
    return directory;
}

try
{
    var interrupted = CreateRun('a', folderCharacter: 'f');
    Directory.CreateDirectory(Path.Combine(interrupted, "handoff"));
    File.WriteAllText(Path.Combine(interrupted, "handoff", "executed.ipynb"), "partial notebook");
    var active = CreateRun('b');
    var finishedRun = CreateRun('c');
    File.WriteAllText(Path.Combine(finishedRun, "results.json"), "{\"state\":\"succeeded\"}");
    var mismatched = CreateRun('d');
    File.WriteAllText(Path.Combine(mismatched, "request.json"), "{\"runId\":\"different\"}");
    CreateRun('e', mark: false);

    var recovered = ScientificNotebookRunRecovery.Recover(root,
        (pid, ticks) => pid == 12345 && ticks == 67890 && !File.Exists(Path.Combine(active, "allow-recovery")), finished);
    if (recovered != 0) throw new Exception("A live owner was recovered.");
    File.WriteAllText(Path.Combine(active, "allow-recovery"), "owner exited");
    recovered = ScientificNotebookRunRecovery.Recover(root, (_, _) => false, finished);
    if (recovered != 2) throw new Exception($"Expected two interrupted runs, got {recovered}.");
    using var result = JsonDocument.Parse(File.ReadAllText(Path.Combine(interrupted, "results.json")));
    var value = result.RootElement;
    if (value.GetProperty("runId").GetString() != new string('a', 32)
        || value.GetProperty("state").GetString() != "cancelled"
        || value.GetProperty("stage").GetString() != "restart-recovery"
        || value.GetProperty("durationMs").GetInt64() != 9000
        || value.GetProperty("artifacts").GetArrayLength() != 0
        || value.GetProperty("validatedCapabilities").GetArrayLength() != 0
        || value.GetProperty("recovery").GetProperty("kind").GetString() != "desktop-restart")
        throw new Exception("Recovered run did not preserve an unpromoted interruption record.");
    if (!File.Exists(Path.Combine(interrupted, "handoff", "executed.ipynb")))
        throw new Exception("Recovery removed partial files unexpectedly.");
    if (File.Exists(Path.Combine(mismatched, "results.json")))
        throw new Exception("Mismatched request was recovered.");
    if (File.ReadAllText(Path.Combine(finishedRun, "results.json")) != "{\"state\":\"succeeded\"}")
        throw new Exception("Completed result was changed.");
    if (ScientificNotebookRunRecovery.Recover(root, (_, _) => false, finished) != 0)
        throw new Exception("Recovery is not idempotent.");
    Console.WriteLine("PASS: live owner, interrupted run, partial artifact isolation, request identity and idempotent recovery");
}
finally { Directory.Delete(root, recursive: true); }
