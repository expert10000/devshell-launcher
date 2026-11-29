using System.Diagnostics;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace BatchLauncher;

public partial class Form1
{
    private sealed class TypedStageParent
    {
        internal required string Stage { get; init; }
        internal required string ParentRunId { get; init; }
        internal required string ParentDirectory { get; init; }
        internal required JsonElement ParentResult { get; init; }
        internal required string InputPath { get; init; }
        internal required string BooleanRunId { get; init; }
        internal required string BooleanSurface { get; init; }
        internal required string BooleanSurfaceSha256 { get; init; }
        internal required string OperandA { get; init; }
        internal required string OperandB { get; init; }
        internal required string SourceSnapshotSha256 { get; init; }
        internal required string SourceCommit { get; init; }
        internal JsonObject? Prior { get; init; }
    }

    private static JsonElement ScientificTypedStageDefinition(string sourceRoot, string stage)
    {
        var path = Path.Combine(sourceRoot, "schemas", "scientific-typed-stage-actions.v2.json");
        if (!File.Exists(path) || new FileInfo(path).Length > 65536)
            throw new InvalidOperationException("Typed stage catalog is missing or too large.");
        using var document = JsonDocument.Parse(File.ReadAllText(path));
        if (document.RootElement.GetProperty("schemaVersion").GetInt32() != 2
            || document.RootElement.GetProperty("kind").GetString() != "scientific.typed-stage-actions")
            throw new InvalidDataException("Unsupported typed stage catalog.");
        var entry = document.RootElement.GetProperty("stages").EnumerateArray()
            .FirstOrDefault(item => item.GetProperty("id").GetString() == stage);
        if (entry.ValueKind != JsonValueKind.Object || stage is not ("gmsh" or "vtk" or "scipy" or "math3d"))
            throw new InvalidOperationException("Unknown typed stage.");
        return entry.Clone();
    }

    private TypedStageParent ScientificTypedStageParent(string profileId, string stage, string parentId,
        string selectedArtifact, JsonElement definition)
    {
        var (parentDirectory, parent) = ScientificHistoryFind(profileId, parentId);
        if (parent.GetProperty("state").GetString() != "succeeded")
            throw new InvalidOperationException("Select a successful saved parent run.");
        var expectedRecipe = stage == "gmsh" ? "cgal.boolean" : "scientific.typed-stage";
        if (parent.GetProperty("recipeId").GetString() != expectedRecipe || parent.GetProperty("runtimeId").GetString() != "cgal-win-conda")
            throw new InvalidOperationException("The selected run is not the required parent stage.");
        JsonObject? prior = null;
        var booleanId = parentId;
        if (stage != "gmsh")
        {
            prior = JsonNode.Parse(parent.GetRawText())?["typedStage"] as JsonObject
                ?? throw new InvalidDataException("Parent has no typed stage record.");
            if (prior["stage"]?.GetValue<string>() != definition.GetProperty("parentStage").GetString())
                throw new InvalidOperationException("The selected parent stage is out of order.");
            booleanId = prior["sourceBooleanRunId"]?.GetValue<string>()
                ?? throw new InvalidDataException("Parent lost its Boolean source.");
            var parentSnapshot = ScientificSourceSnapshot.Verify(parentDirectory,
                parent.GetProperty("sourceSnapshotSha256").GetString() ?? "");
            if (ScientificSourceSnapshot.Assess(parentSnapshot)["state"]?.GetValue<string>() != "current")
                throw new InvalidOperationException("Parent stage source is stale; rerun it at the current source.");
        }
        var (booleanDirectory, boolean) = stage == "gmsh" ? (parentDirectory, parent) : ScientificHistoryFind(profileId, booleanId);
        if (boolean.GetProperty("recipeId").GetString() != "cgal.boolean" || boolean.GetProperty("state").GetString() != "succeeded")
            throw new InvalidOperationException("The source Boolean is unavailable or unsuccessful.");
        var operands = boolean.GetProperty("inputArtifacts");
        if (operands.GetArrayLength() != 2 || operands[0].GetProperty("sha256").GetString() == operands[1].GetProperty("sha256").GetString())
            throw new InvalidOperationException("Two distinct Boolean input hashes are required.");
        foreach (var role in new[] { "a", "b" })
        {
            var path = ScientificScopedFile(booleanDirectory, $"validation-{role}/results.json");
            using var validation = JsonDocument.Parse(File.ReadAllText(path));
            var index = role == "a" ? 0 : 1;
            if (validation.RootElement.GetProperty("state").GetString() != "succeeded"
                || !validation.RootElement.GetProperty("after").GetProperty("closed").GetBoolean()
                || validation.RootElement.GetProperty("inputArtifacts")[0].GetProperty("sha256").GetString() != operands[index].GetProperty("sha256").GetString())
                throw new InvalidOperationException($"Boolean input {role.ToUpperInvariant()} lacks matching closed-topology validation.");
        }
        if (boolean.GetProperty("boolean").GetProperty("empty").GetBoolean())
            throw new InvalidOperationException("The Boolean result is empty.");
        var exportRelative = boolean.GetProperty("boolean").GetProperty("outputArtifact").GetString() ?? "";
        if (Path.GetExtension(exportRelative).ToLowerInvariant() != ".m3dm")
            throw new InvalidDataException("Boolean export identity is missing.");
        var surface = ScientificArtifactFiles.ResolveRegistered(booleanDirectory, boolean, Path.ChangeExtension(exportRelative, ".obj"));
        var snapshotSha = boolean.GetProperty("sourceSnapshotSha256").GetString() ?? "";
        var snapshot = ScientificSourceSnapshot.Verify(booleanDirectory, snapshotSha);
        if (ScientificSourceSnapshot.Assess(snapshot)["state"]?.GetValue<string>() != "current")
            throw new InvalidOperationException("Boolean source is stale; rerun it at the current source.");
        var commit = snapshot["repositories"]?["devshell"]?["commit"]?.GetValue<string>()
            ?? throw new InvalidDataException("Boolean source commit is missing.");
        if (prior != null && (prior["sourceCommit"]?.GetValue<string>() != commit
            || prior["sourceSnapshotSha256"]?.GetValue<string>() != snapshotSha
            || prior["booleanSurfaceSha256"]?.GetValue<string>() != ScientificArtifactFiles.Hash(surface)))
            throw new InvalidDataException("Parent stage lost Boolean source identity.");
        var input = stage == "gmsh" ? surface : ScientificArtifactFiles.ResolveRegistered(parentDirectory, parent,
            definition.GetProperty("inputArtifact").GetString() ?? "");
        var expected = stage == "gmsh" ? Path.GetFileName(surface) : definition.GetProperty("inputArtifact").GetString();
        if (selectedArtifact != expected)
            throw new InvalidOperationException("The selected artifact is not the input for this stage.");
        return new TypedStageParent {
            Stage = stage, ParentRunId = parentId, ParentDirectory = parentDirectory, ParentResult = parent,
            InputPath = input, BooleanRunId = booleanId, BooleanSurface = surface,
            BooleanSurfaceSha256 = ScientificArtifactFiles.Hash(surface),
            OperandA = operands[0].GetProperty("sha256").GetString()!, OperandB = operands[1].GetProperty("sha256").GetString()!,
            SourceSnapshotSha256 = snapshotSha, SourceCommit = commit, Prior = prior
        };
    }

    private object ScientificTypedStageStart(string profileId, string runtimeId, JsonElement request)
    {
        if (runtimeId != "cgal-win-conda") throw new InvalidOperationException("Select CGAL's typed journey workspace.");
        var stage = request.GetProperty("stage").GetString() ?? "";
        var parentId = request.GetProperty("jobId").GetString() ?? "";
        var selectedArtifact = request.GetProperty("artifactPath").GetString() ?? "";
        var definition = ScientificTypedStageDefinition(ScientificSourceRoot, stage);
        var hasOptions = definition.TryGetProperty("options", out var allowed);
        if (stage != "math3d" && !hasOptions)
            throw new InvalidDataException("Typed stage catalog has no guarded options for this stage.");
        var meshSize = stage == "gmsh" && request.TryGetProperty("meshSizeMm", out var requestedSize)
            ? requestedSize.GetDouble() : 0.5;
        var previewStyle = stage == "vtk" && request.TryGetProperty("previewStyle", out var requestedStyle)
            ? requestedStyle.GetString() ?? "" : "solid";
        var measurementKind = stage == "scipy" && request.TryGetProperty("measurementKind", out var requestedKind)
            ? requestedKind.GetString() ?? "" : "surface-area";
        if (request.TryGetProperty("meshSizeMm", out _) && stage != "gmsh"
            || request.TryGetProperty("previewStyle", out _) && stage != "vtk"
            || request.TryGetProperty("measurementKind", out _) && stage != "scipy"
            || stage == "gmsh" && (!double.IsFinite(meshSize) || !allowed.GetProperty("meshSizeMm").EnumerateArray().Any(item => item.GetDouble() == meshSize))
            || stage == "vtk" && !allowed.GetProperty("previewStyle").EnumerateArray().Any(item => item.GetString() == previewStyle)
            || stage == "scipy" && !allowed.GetProperty("measurementKind").EnumerateArray().Any(item => item.GetString() == measurementKind))
            throw new InvalidOperationException("Typed stage choice is outside the versioned catalog.");
        var parent = ScientificTypedStageParent(profileId, stage, parentId, selectedArtifact, definition);
        var gmshPrefix = ScientificPrefix("gmsh-win-conda");
        var vtkPrefix = stage is "vtk" or "math3d" ? ScientificPrefix("vtk-win-conda") : "";
        var checkout = stage == "math3d" ? ScientificL7Checkout() : "";
        var node = stage == "math3d" ? Math3DNode : "";
        var consumerCommit = "";
        if (stage == "math3d")
        {
            if (!File.Exists(Path.Combine(checkout, "renderer", "node_modules", "vite", "package.json")))
                throw new InvalidOperationException("Pulled MATH3D renderer dependencies are missing.");
            var consumer = ScientificSourceSnapshot.Capture(checkout)["repositories"]?["devshell"];
            if (consumer?["state"]?.GetValue<string>() != "captured" || consumer["dirty"]?.GetValue<bool>() != false)
                throw new InvalidOperationException("MATH3D must be a clean, hash-verified Git checkout.");
            consumerCommit = consumer["commit"]?.GetValue<string>() ?? throw new InvalidDataException("MATH3D commit is missing.");
        }
        if (!_scientificGate.Wait(0)) throw new InvalidOperationException("A Scientific recipe is already running.");
        try
        {
            var directory = Path.Combine(ScientificDataRoot, "runs", Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(directory);
            var job = new ScientificJob { ProfileId = profileId, RuntimeId = runtimeId,
                RecipeId = stage == "math3d" ? "scientific.typed-journey" : "scientific.typed-stage", Directory = directory,
                SourceSnapshot = ScientificSourceSnapshot.Capture(ScientificSourceRoot, stage == "math3d" ? checkout : null) };
            var outputs = new JsonArray();
            if (stage != "gmsh")
            {
                foreach (var artifact in parent.ParentResult.GetProperty("artifacts").EnumerateArray())
                {
                    var relative = artifact.GetProperty("path").GetString() ?? "";
                    var verified = ScientificArtifactFiles.ResolveRegistered(parent.ParentDirectory, parent.ParentResult, relative);
                    var destination = ScientificScopedFile(directory, relative);
                    Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
                    File.Copy(verified, destination);
                    outputs.Add(new JsonObject { ["path"] = relative });
                }
            }
            foreach (var item in definition.GetProperty("outputs").EnumerateArray())
                outputs.Add(new JsonObject { ["path"] = item.GetString() });
            var input = new JsonObject { ["path"] = parent.InputPath, ["sha256"] = ScientificArtifactFiles.Hash(parent.InputPath),
                ["bytes"] = new FileInfo(parent.InputPath).Length, ["mediaType"] = ScientificMediaType(parent.InputPath) };
            var parameters = JsonSerializer.SerializeToElement(new { stage, parentRunId = parentId,
                sourceBooleanRunId = parent.BooleanRunId, sourceCommit = parent.SourceCommit,
                sourceSnapshotSha256 = parent.SourceSnapshotSha256, consumerCommit,
                lengthUnit = "mm", frame = "world", meshSize, previewStyle, measurementKind, stageCatalogVersion = 2 });
            ScientificWriteRequest(job, parameters, additionalInputs: new JsonArray(input), additionalOutputs: outputs, timeoutSeconds: 600);
            _scientificJobs[profileId + ":" + runtimeId] = job;
            ScientificSend(new { type = "scientific.runtime.job", job = ScientificJobSnapshot(job) });
            _ = ScientificTypedStageRunAsync(job, parent, gmshPrefix, vtkPrefix, node, checkout, consumerCommit,
                meshSize, previewStyle, measurementKind);
            return ScientificJobSnapshot(job);
        }
        catch { _scientificGate.Release(); throw; }
    }

    private async Task ScientificTypedStageRunAsync(ScientificJob job, TypedStageParent parent,
        string gmshPrefix, string vtkPrefix, string node, string checkout, string consumerCommit,
        double meshSize, string previewStyle, string measurementKind)
    {
        await Task.Yield();
        var timer = Stopwatch.StartNew();
        try
        {
            var stage = parent.Stage;
            var evidence = parent.Prior?.DeepClone() as JsonObject ?? new JsonObject {
                ["sourceBooleanRunId"] = parent.BooleanRunId, ["sourceCommit"] = parent.SourceCommit,
                ["sourceSnapshotSha256"] = parent.SourceSnapshotSha256,
                ["booleanSourceASha256"] = parent.OperandA, ["booleanSourceBSha256"] = parent.OperandB,
                ["booleanSurfaceSha256"] = parent.BooleanSurfaceSha256
            };
            evidence["stage"] = stage;
            evidence["parentRunId"] = parent.ParentRunId;
            evidence["stageCatalogVersion"] = 2;
            if (stage == "gmsh")
            {
                var gmsh = await ScientificTypedStageAsync(job, "gmsh", "gmsh.mesh", "boolean-surface", parent.BooleanRunId,
                    parent.SourceCommit, parent.SourceSnapshotSha256, parent.InputPath, parent.ParentDirectory,
                    gmshPrefix, "scientific-gmsh-boolean-volume.py", "volume.msh", 180, meshSize);
                var boundary = await ScientificTypedStageAsync(job, "boundary", "gmsh.extract-boundary", "gmsh-mesh", gmsh.Id,
                    parent.SourceCommit, parent.SourceSnapshotSha256, gmsh.Output, job.Directory,
                    gmshPrefix, "scientific-gmsh-boundary-extract.py", "boundary.obj", 120);
                if (gmsh.Result["dimension"]?.GetValue<int>() != 3
                    || gmsh.Result["tetrahedra"]?.GetValue<int>() <= 0
                    || gmsh.Result["tetrahedralVolume"]?.GetValue<double>() <= 0
                    || gmsh.Result["physicalGroups"]?["BooleanVolume"]?["dimension"]?.GetValue<int>() != 3
                    || gmsh.Result["physicalGroups"]?["InputBoundary"]?["dimension"]?.GetValue<int>() != 2
                    || boundary.Result["dimension"]?.GetValue<int>() != 2
                    || boundary.Result["triangles"]?.GetValue<int>() <= 0)
                    throw new InvalidDataException("Gmsh volume and extracted boundary dimensions or physical groups differ.");
                evidence["gmsh"] = gmsh.Result.DeepClone();
                evidence["meshSizeMm"] = meshSize;
                evidence["boundary"] = boundary.Result.DeepClone();
            }
            else if (stage == "vtk")
            {
                var boundaryId = evidence["boundary"]?["runId"]?.GetValue<string>() ?? throw new InvalidDataException("Boundary run is missing.");
                var vtk = await ScientificTypedStageAsync(job, "vtk", "mesh.inspect", "gmsh-boundary", boundaryId,
                    parent.SourceCommit, parent.SourceSnapshotSha256, Path.Combine(job.Directory, "boundary", "boundary.obj"),
                    job.Directory, vtkPrefix, "scientific-vtk-boundary-inspect.py", "analysis.vtp", 120,
                    previewStyle: previewStyle);
                if (vtk.Result["preview"]?["sha256"]?.GetValue<string>() != ScientificArtifactFiles.Hash(Path.Combine(job.Directory, "vtk", "preview.png")))
                    throw new InvalidDataException("VTK preview hash changed.");
                var vtkArea = vtk.Result["surfaceArea"]?.GetValue<double>() ?? 0;
                var vtkVolume = vtk.Result["enclosedVolume"]?.GetValue<double>() ?? 0;
                var gmshVolume = evidence["gmsh"]?["tetrahedralVolume"]?.GetValue<double>() ?? 0;
                if (vtk.Result["triangles"]?.GetValue<int>() <= 0 || !double.IsFinite(vtkArea) || vtkArea <= 0
                    || !double.IsFinite(vtkVolume) || vtkVolume <= 0 || gmshVolume <= 0
                    || Math.Abs(vtkVolume - gmshVolume) > gmshVolume * 0.02)
                    throw new InvalidDataException("VTK surface facts disagree with the Gmsh volume boundary.");
                evidence["vtk"] = vtk.Result.DeepClone();
                evidence["previewStyle"] = previewStyle;
            }
            else if (stage == "scipy")
            {
                var vtkId = evidence["vtk"]?["runId"]?.GetValue<string>() ?? throw new InvalidDataException("VTK run is missing.");
                var scipy = await ScientificTypedStageAsync(job, "scipy", "scipy.measure", "vtk-analysis", vtkId,
                    parent.SourceCommit, parent.SourceSnapshotSha256, Path.Combine(job.Directory, "vtk", "analysis.vtp"),
                    job.Directory, gmshPrefix, "scientific-scipy-surface-measure.py", "measurement.json", 120,
                    measurement: true, measurementKind: measurementKind);
                var measurement = scipy.Result["measurement"];
                var measured = measurement?["value"]?.GetValue<double>() ?? double.NaN;
                var independent = measurement?["independentValue"]?.GetValue<double>() ?? double.NaN;
                var tolerance = measurement?["tolerance"]?.GetValue<double>() ?? double.NaN;
                var vtkArea = evidence["vtk"]?["surfaceArea"]?.GetValue<double>() ?? double.NaN;
                if (measurement?["unit"]?.GetValue<string>() != "mm2" || measurement["frame"]?.GetValue<string>() != "world"
                    || measurement["sourceArtifactSha256"]?.GetValue<string>() != ScientificArtifactFiles.Hash(Path.Combine(job.Directory, "vtk", "analysis.vtp"))
                    || !double.IsFinite(measured) || !double.IsFinite(independent) || !double.IsFinite(tolerance)
                    || tolerance < 0 || measured <= 0 || Math.Abs(measured - independent) > tolerance
                    || Math.Abs(measured - vtkArea) > tolerance)
                    throw new InvalidDataException("SciPy measurement disagrees with the selected VTK surface or its unit and frame.");
                evidence["scipy"] = scipy.Result.DeepClone();
                evidence["measurementKind"] = measurementKind;
            }
            else
            {
                await ScientificTypedStageMath3DAsync(job, parent, evidence, gmshPrefix, vtkPrefix, node, checkout, consumerCommit);
            }
            var result = JsonNode.Parse(File.Exists(Path.Combine(job.Directory, "results.json"))
                ? File.ReadAllText(Path.Combine(job.Directory, "results.json")) : "{}") as JsonObject ?? new JsonObject();
            result["sourceRunId"] = parent.BooleanRunId;
            result["typedStage"] = evidence;
            result["validatedCapabilities"] = new JsonArray();
            File.WriteAllText(Path.Combine(job.Directory, "results.json"), result.ToJsonString(), new UTF8Encoding(false));
            job.Cancellation.Token.ThrowIfCancellationRequested();
            job.State = "succeeded";
            job.Stage = "completed";
        }
        catch (OperationCanceledException) { job.State = "cancelled"; job.Stage = "stopped"; job.Error = "Only this owned stage was stopped."; }
        catch (TimeoutException error) { job.State = "timed-out"; job.Stage = "timed-out"; job.Error = error.Message; }
        catch (Exception error) { job.State = "failed"; job.Stage = "failed"; job.Error = error.Message; }
        finally
        {
            job.DurationMs = timer.ElapsedMilliseconds;
            try { ScientificFinish(job); ScientificLog(job, $"\n[{job.State}] typed {parent.Stage} / {job.DurationMs} ms {job.Error}\n"); }
            catch (Exception error) { Debug.WriteLine($"Typed stage finalization failed: {error}"); }
            finally { ScientificSend(new { type = "scientific.runtime.job", job = ScientificJobSnapshot(job) }); _scientificGate.Release(); }
        }
    }

    private async Task ScientificTypedStageMath3DAsync(ScientificJob job, TypedStageParent parent, JsonObject evidence,
        string gmshPrefix, string vtkPrefix, string node, string checkout, string consumerCommit)
    {
        var vtk = Path.Combine(job.Directory, "vtk", "analysis.vtp");
        var measurement = Path.Combine(job.Directory, "scipy", "measurement.json");
        var converted = Path.Combine(job.Directory, "converted.obj");
        job.Stage = "math3d-convert";
        await ScientificProcessAsync(job, vtkPrefix, Path.Combine(vtkPrefix, "python.exe"),
            [Path.Combine(ScientificSourceRoot, "tools", "scientific-workbench-math3d-convert.py"),
                "--source", vtk, "--expected-sha", ScientificArtifactFiles.Hash(vtk), "--output", converted], job.Directory, 120);
        var conversion = JsonNode.Parse(File.ReadAllText(Path.Combine(job.Directory, "conversion.json"))) as JsonObject
            ?? throw new InvalidDataException("VTK conversion is missing.");
        var convertedHash = ScientificArtifactFiles.Hash(converted);
        if (conversion["objSha256"]?.GetValue<string>() != convertedHash) throw new InvalidDataException("Converted OBJ hash changed.");
        var provenance = new JsonObject { ["schemaVersion"] = 1, ["kind"] = "scientific.typed-journey",
            ["sourceCommit"] = parent.SourceCommit, ["sourceSnapshotSha256"] = parent.SourceSnapshotSha256,
            ["math3dCommit"] = consumerCommit, ["convertedObjSha256"] = convertedHash,
            ["vtkArtifactSha256"] = ScientificArtifactFiles.Hash(vtk), ["measurementSha256"] = ScientificArtifactFiles.Hash(measurement),
            ["booleanSourceASha256"] = parent.OperandA, ["booleanSourceBSha256"] = parent.OperandB,
            ["booleanSurfaceSha256"] = parent.BooleanSurfaceSha256,
            ["gmshMeshSha256"] = ScientificArtifactFiles.Hash(Path.Combine(job.Directory, "gmsh", "volume.msh")),
            ["gmshBoundarySha256"] = ScientificArtifactFiles.Hash(Path.Combine(job.Directory, "boundary", "boundary.obj")),
            ["lengthUnit"] = "mm", ["frame"] = "world", ["geometryGeneration"] = 4,
            ["measurementGeneration"] = 5, ["consumerGeneration"] = 6,
            ["measurement"] = evidence["scipy"]?["measurement"]?.DeepClone() };
        var provenancePath = Path.Combine(job.Directory, "typed-provenance.json");
        File.WriteAllText(provenancePath, provenance.ToJsonString(), new UTF8Encoding(false));
        var productDirectory = Path.Combine(job.Directory, "product");
        job.Stage = "math3d-save";
        await ScientificProcessAsync(job, vtkPrefix, node,
            [Path.Combine(ScientificSourceRoot, "tools", "math3d-vtk-read-product.mjs"), "--checkout", checkout,
                "--source", converted, "--expected-sha", convertedHash, "--provenance", provenancePath,
                "--provenance-sha", ScientificArtifactFiles.Hash(provenancePath), "--measurement", measurement,
                "--measurement-sha", ScientificArtifactFiles.Hash(measurement), "--output", productDirectory], job.Directory, 180);
        var coldPath = Path.Combine(job.Directory, "cold-reopen.json");
        job.Stage = "cold-reopen";
        await ScientificProcessAsync(job, vtkPrefix, node,
            [Path.Combine(ScientificSourceRoot, "tools", "math3d-typed-cold-reopen.mjs"), "--checkout", checkout,
                "--product", productDirectory, "--provenance", provenancePath, "--output", coldPath], job.Directory, 180);
        job.Stage = "independent-verification";
        var output = new StringBuilder();
        await ScientificProcessAsync(job, gmshPrefix, Path.Combine(gmshPrefix, "python.exe"),
            [Path.Combine(ScientificSourceRoot, "tools", "scientific-broker", "verify_typed_product.py"),
                "--product", productDirectory, "--provenance", provenancePath, "--measurement", measurement,
                "--vtk", vtk, "--obj", converted, "--cold", coldPath, "--math3d", checkout],
            job.Directory, 120, stdoutCapture: chunk => output.Append(chunk));
        var verified = JsonNode.Parse(output.ToString()) as JsonObject;
        if (verified?["verdict"]?.GetValue<string>() != "verified-typed-product-relations")
            throw new InvalidDataException("Independent typed product verification failed.");
        File.WriteAllText(Path.Combine(job.Directory, "verification.json"), verified.ToJsonString(), new UTF8Encoding(false));
        var product = JsonNode.Parse(File.ReadAllText(Path.Combine(productDirectory, "product.json"))) as JsonObject;
        var cold = JsonNode.Parse(File.ReadAllText(coldPath)) as JsonObject;
        File.WriteAllText(Path.Combine(job.Directory, "results.json"), new JsonObject {
            ["typedJourney"] = new JsonObject { ["verdict"] = "passed",
                ["gmsh"] = evidence["gmsh"]?.DeepClone(), ["boundary"] = evidence["boundary"]?.DeepClone(),
                ["vtk"] = evidence["vtk"]?.DeepClone(), ["scipy"] = evidence["scipy"]?.DeepClone(),
                ["product"] = product?.DeepClone(), ["coldReopen"] = cold?.DeepClone(),
                ["verification"] = verified.DeepClone(), ["provenanceSha256"] = ScientificArtifactFiles.Hash(provenancePath) }
        }.ToJsonString(), new UTF8Encoding(false));
    }
}
