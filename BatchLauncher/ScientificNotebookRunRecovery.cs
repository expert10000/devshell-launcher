using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace BatchLauncher;

internal static class ScientificNotebookRunRecovery
{
    private const string Recipe = "sage.notebook-handoff";
    private const string MarkerName = "notebook-pending.json";
    private static readonly Regex RunId = new("^[0-9a-f]{32}$", RegexOptions.CultureInvariant);
    private static readonly object Sync = new();

    internal static void MarkStarted(string directory, string runId, string profileId,
        int? ownerPid = null, long? ownerStartUtcTicks = null, DateTimeOffset? startedAtUtc = null)
    {
        if (!RunId.IsMatch(runId)
            || !RunId.IsMatch(Path.GetFileName(directory.TrimEnd(Path.DirectorySeparatorChar)))
            || string.IsNullOrWhiteSpace(profileId) || profileId.Length > 128)
            throw new InvalidDataException("Invalid managed notebook run identity.");
        using var owner = Process.GetCurrentProcess();
        var marker = new
        {
            schemaVersion = 1,
            kind = "scientific.notebook.pending",
            runId,
            profileId,
            runtimeId = "sage-wsl",
            recipeId = Recipe,
            ownerPid = ownerPid ?? owner.Id,
            ownerStartUtcTicks = ownerStartUtcTicks ?? owner.StartTime.ToUniversalTime().Ticks,
            startedAtUtc = startedAtUtc ?? DateTimeOffset.UtcNow
        };
        var path = Path.Combine(directory, MarkerName);
        using var stream = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None);
        JsonSerializer.Serialize(stream, marker);
        stream.Flush(true);
    }

    private static bool OwnerAlive(int pid, long startTicks)
    {
        try
        {
            using var owner = Process.GetProcessById(pid);
            return owner.StartTime.ToUniversalTime().Ticks == startTicks && !owner.HasExited;
        }
        catch (Exception error) when (error is ArgumentException or InvalidOperationException)
        {
            return false;
        }
        catch (System.ComponentModel.Win32Exception)
        {
            // If the owner cannot be inspected, preserve its pending run.
            return true;
        }
    }

    internal static int Recover(string dataRoot, Func<int, long, bool>? ownerAlive = null,
        DateTimeOffset? now = null)
    {
        var runs = Path.Combine(dataRoot, "runs");
        if (!Directory.Exists(runs)) return 0;
        ownerAlive ??= OwnerAlive;
        var recovered = 0;
        lock (Sync)
        {
            foreach (var directory in Directory.EnumerateDirectories(runs))
            {
                var folderId = Path.GetFileName(directory);
                if (!RunId.IsMatch(folderId)) continue;
                try
                {
                    if (IsLink(directory)) continue;
                    var markerPath = Path.Combine(directory, MarkerName);
                    var resultPath = Path.Combine(directory, "results.json");
                    if (!File.Exists(markerPath) || File.Exists(resultPath)) continue;
                    if (IsLink(markerPath) || new FileInfo(markerPath).Length is <= 0 or > 65536)
                        continue;
                    using var markerDocument = JsonDocument.Parse(File.ReadAllText(markerPath));
                    var marker = markerDocument.RootElement;
                    var runId = marker.GetProperty("runId").GetString();
                    if (marker.GetProperty("schemaVersion").GetInt32() != 1
                        || marker.GetProperty("kind").GetString() != "scientific.notebook.pending"
                        || runId == null || !RunId.IsMatch(runId)
                        || marker.GetProperty("runtimeId").GetString() != "sage-wsl"
                        || marker.GetProperty("recipeId").GetString() != Recipe)
                        continue;
                    var profileId = marker.GetProperty("profileId").GetString();
                    var pid = marker.GetProperty("ownerPid").GetInt32();
                    var startTicks = marker.GetProperty("ownerStartUtcTicks").GetInt64();
                    var started = marker.GetProperty("startedAtUtc").GetDateTimeOffset();
                    if (string.IsNullOrWhiteSpace(profileId) || profileId.Length > 128 || pid <= 0 || startTicks <= 0
                        || ownerAlive(pid, startTicks)) continue;
                    var requestPath = Path.Combine(directory, "request.json");
                    if (!File.Exists(requestPath) || IsLink(requestPath)
                        || new FileInfo(requestPath).Length is <= 0 or > 1048576) continue;
                    using var requestDocument = JsonDocument.Parse(File.ReadAllText(requestPath));
                    var request = requestDocument.RootElement;
                    if (request.GetProperty("runId").GetString() != runId
                        || request.GetProperty("profileId").GetString() != profileId
                        || request.GetProperty("runtimeId").GetString() != "sage-wsl"
                        || request.GetProperty("recipeId").GetString() != Recipe) continue;
                    var finished = now ?? DateTimeOffset.UtcNow;
                    var message = "DevShell exited before the notebook action completed. Partial files were not promoted.";
                    var result = new
                    {
                        schemaVersion = 1, runId, profileId, runtimeId = "sage-wsl", recipeId = Recipe,
                        operation = Recipe, state = "cancelled", stage = "restart-recovery",
                        exitCode = (int?)null, durationMs = Math.Max(0, (long)(finished - started).TotalMilliseconds),
                        error = message, logReference = "full.log", artifacts = Array.Empty<object>(),
                        validatedCapabilities = Array.Empty<object>(),
                        diagnostics = new[] { new { severity = "warning", code = "desktop-interrupted", message } },
                        recovery = new { kind = "desktop-restart", requestSha256 = Hash(requestPath),
                            markerSha256 = Hash(markerPath), recoveredAtUtc = finished }
                    };
                    var temporary = Path.Combine(directory, $".recovered-{Guid.NewGuid():N}.tmp");
                    try
                    {
                        File.WriteAllText(temporary, JsonSerializer.Serialize(result), new UTF8Encoding(false));
                        File.Move(temporary, resultPath);
                        File.AppendAllText(Path.Combine(directory, "full.log"), "\n[restart-recovery] " + message + "\n", Encoding.UTF8);
                        recovered++;
                    }
                    finally { if (File.Exists(temporary)) File.Delete(temporary); }
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException
                    or InvalidOperationException or ArgumentException or KeyNotFoundException or FormatException)
                {
                    Debug.WriteLine($"Skipping invalid pending notebook folder {folderId}: {error.Message}");
                }
            }
        }
        return recovered;
    }

    private static bool IsLink(string path) => (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0;
    private static string Hash(string path)
    {
        using var stream = File.OpenRead(path);
        return Convert.ToHexString(SHA256.HashData(stream)).ToLowerInvariant();
    }
}
