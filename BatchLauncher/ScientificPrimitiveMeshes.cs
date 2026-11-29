using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;

namespace BatchLauncher;

internal static class ScientificPrimitiveMeshes
{
    internal const int ContractVersion = 1;
    internal sealed record Spec(string Shape, double SizeMm);

    internal static Spec Parse(string shape, double sizeMm)
    {
        if (shape is not ("cube" or "tetrahedron") || !double.IsFinite(sizeMm)
            || sizeMm < 0.25 || sizeMm > 8)
            throw new InvalidOperationException("Choose a cube or tetrahedron with size from 0.25 to 8 mm.");
        return new Spec(shape, sizeMm);
    }

    internal static string Obj(Spec spec)
    {
        var size = spec.SizeMm.ToString("R", CultureInfo.InvariantCulture);
        var lines = new List<string> { $"# DevShell primitive v{ContractVersion}: {spec.Shape}, size {size} mm, world frame" };
        if (spec.Shape == "tetrahedron")
        {
            lines.AddRange(new[] { "v 0 0 0", $"v {size} 0 0", $"v 0 {size} 0", $"v 0 0 {size}",
                "f 1 3 2", "f 1 2 4", "f 2 3 4", "f 3 1 4" });
        }
        else
        {
            lines.AddRange(new[] { "v 0 0 0", $"v {size} 0 0", $"v {size} {size} 0", $"v 0 {size} 0",
                $"v 0 0 {size}", $"v {size} 0 {size}", $"v {size} {size} {size}", $"v 0 {size} {size}",
                "f 1 3 2", "f 1 4 3", "f 5 6 7", "f 5 7 8", "f 1 2 6", "f 1 6 5",
                "f 2 3 7", "f 2 7 6", "f 3 4 8", "f 3 8 7", "f 4 1 5", "f 4 5 8" });
        }
        return string.Join("\n", lines) + "\n";
    }

    internal static string CreateSource(string dataRoot, Spec spec)
    {
        var bytes = Encoding.UTF8.GetBytes(Obj(spec));
        var hash = Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
        var root = Path.Combine(dataRoot, "primitives", "v1");
        var path = ScientificArtifactFiles.ScopedFile(root, $"{hash}/{spec.Shape}.obj");
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        if (File.Exists(path))
        {
            if (new FileInfo(path).Length != bytes.Length || ScientificArtifactFiles.Hash(path) != hash)
                throw new InvalidOperationException("The generated primitive source changed; restore it before reuse.");
            return path;
        }
        var temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            File.WriteAllBytes(temporary, bytes);
            File.Move(temporary, path, false);
        }
        catch (IOException) when (File.Exists(path) && ScientificArtifactFiles.Hash(path) == hash) { }
        finally { if (File.Exists(temporary)) File.Delete(temporary); }
        return path;
    }

    internal static JsonObject Provenance(Spec spec) => new() {
        ["schemaVersion"] = ContractVersion, ["shape"] = spec.Shape, ["sizeMm"] = spec.SizeMm,
        ["lengthUnit"] = "mm", ["frame"] = "world", ["construction"] = "closed-outward-triangle-surface"
    };
}
