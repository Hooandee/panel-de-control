using System.Security.Cryptography;
using System.Text;
using PanelDeControl.Core.Data;
using static PanelDeControl.Core.Upscalers.InstallPaths;

namespace PanelDeControl.Core.Upscalers;

/// <summary>
/// Puts an upscaler's files into a game folder and takes them out again, leaving the game's own files exactly as they
/// were. Same steps and manifest as the Linux backend (<c>_apply_files</c>, <c>_remove_files</c>, <c>_recover_orphan</c>).
/// </summary>
public static class GameFiles
{
    public const string IniName = "OptiScaler.ini";
    public const string HelixMarker = "helixsr.json";

    /// <summary>Written by OptiScaler while the game runs: Panel saves the game's copy and drops its own.</summary>
    public static readonly IReadOnlyList<string> Generated = new[] { "OptiScaler.log" };

    /// <summary>Configs Panel seeds for a recipe tool (REFramework); on removal only the keys Panel set go back.</summary>
    private static readonly IReadOnlyList<string> Seeded = new[] { ReframeworkConfig.FileName };

    private static readonly UTF8Encoding Utf8 = new(false);

    /// <param name="sources">Where each file goes, relative to <paramref name="target"/>, and the file it is copied from.</param>
    /// <param name="iniText">OptiScaler.ini as Panel writes it; null for the DLL mode, which only swaps FidelityFX DLLs.</param>
    /// <param name="copy">The file copy, replaceable so a test can fail it halfway.</param>
    /// <param name="protect">Leaves Panel's libraries and the saved originals read-only (a recipe's <c>protect_dlls</c>).</param>
    /// <param name="configuration">Keys Panel set per configuration file, journaled so removal puts back only those.</param>
    /// <param name="owned">Files that are Panel's whatever their hash later (a user's mod the game rewrites); removal takes them out regardless.</param>
    public static GameManifest Apply(string target, IReadOnlyList<KeyValuePair<string, string>> sources, string? iniText,
        Action<string, string>? copy = null, bool protect = false,
        IReadOnlyDictionary<string, IReadOnlyDictionary<string, string>>? configuration = null, IEnumerable<string>? owned = null,
        GameCarry? carry = null)
    {
        copy ??= (source, destination) => File.Copy(source, destination, false);
        var meta = Path.Combine(target, GameManifest.Folder);
        if (IsLink(meta))
        {
            throw new UpscalerException("unsafe_folder");
        }
        var backup = Path.Combine(meta, "backup");
        Directory.CreateDirectory(meta);
        var manifest = new GameManifest { Incomplete = true, Engine = iniText is null ? "dll" : null };
        if (owned is not null)
        {
            manifest.Owned.AddRange(owned.Distinct(StringComparer.Ordinal));
        }
        if (configuration is { Count: > 0 })
        {
            manifest.Configuration = new DataObject(configuration.Select(file => new KeyValuePair<string, DataValue>(file.Key,
                new DataObject(file.Value.Select(change => new KeyValuePair<string, DataValue>(change.Key, new DataString(change.Value))).ToList()))).ToList());
        }
        var journal = Path.Combine(meta, GameManifest.FileName);
        if (carry is not null)
        {
            manifest.Carried.AddRange(carry.Files.Where(IsIniName));
            manifest.Dirs.AddRange(ValidDirs(target, carry.Dirs).Where(name => Directory.Exists(Join(target, name))));
            manifest.Preexisting = carry.Preexisting?.ToList();
        }
        if (manifest.Preexisting is null && sources.Any(pair => IsReframeworkName(pair.Key) || IsReshadeName(pair.Key)))
        {
            manifest.Preexisting = RuntimeNames(target);
        }
        // Every move is journaled before it happens, so an install killed mid-copy leaves a manifest that restores the
        // game's originals instead of mistaking Panel's own files for them on the next attempt.
        try
        {
            foreach (var pair in sources)
            {
                manifest.Set(pair.Key, null);
                Place(target, pair.Key, manifest, backup, journal);
                copy(pair.Value, Join(target, pair.Key));
                manifest.Set(pair.Key, Sha256(Join(target, pair.Key)));
            }
            if (iniText is not null)
            {
                manifest.Set(IniName, null);
                Place(target, IniName, manifest, backup, journal);
                File.WriteAllText(Join(target, IniName), iniText, Utf8);
                foreach (var generated in Generated)
                {
                    if (Exists(Join(target, generated)))
                    {
                        Place(target, generated, manifest, backup, journal);
                    }
                }
            }
        }
        catch (Exception error)
        {
            Save(journal, manifest);
            RemoveFiles(target, false);
            if (error is IOException or UnauthorizedAccessException)
            {
                throw Translate(error);
            }
            throw;
        }
        manifest.Incomplete = false;
        manifest.ReadOnly = protect;
        Save(journal, manifest);
        if (protect)
        {
            ReadOnlyLibraries(target, manifest);
        }
        return manifest;
    }

    /// <summary>Take an install out; <paramref name="final"/> is true only when the user uninstalls and nothing is about to be installed again. Returns the files left in place because something else changed them since.</summary>
    public static IReadOnlyList<string> Remove(string target, bool final = false) => Remove(target, final, out _);

    /// <param name="carry">What a non-final removal kept that Panel created, for the install that follows; null after a final one.</param>
    public static IReadOnlyList<string> Remove(string target, bool final, out GameCarry? carry)
    {
        carry = null;
        GameManifest? removed = null;
        try
        {
            var kept = RemoveFiles(target, true, final, manifest => removed = manifest);
            if (!final && kept.Count == 0 && removed is not null)
            {
                carry = CarryOf(target, removed);
            }
            return kept;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            throw Translate(error);
        }
    }

    /// <summary>Clear what no install claims: an interrupted install, or a removal that kept files the game replaced.</summary>
    public static void RecoverOrphan(string target, Func<string, bool> claimed, bool final = false)
    {
        var meta = Path.Combine(target, GameManifest.Folder);
        if (IsLink(meta) || !Directory.Exists(meta) || Exists(Path.Combine(meta, HelixMarker)) || claimed(target))
        {
            return;
        }
        try
        {
            if (File.Exists(Path.Combine(meta, GameManifest.FileName)))
            {
                var failed = new List<Exception>();
                RemoveFiles(target, final: final, failed: failed);
                if (failed.Count > 0)
                {
                    // A file that would not come out may still be Panel's over a backed-up original: the backup stays with it.
                    throw failed[0] is UpscalerException known ? known : Translate(failed[0]);
                }
            }
            else
            {
                var backup = Path.Combine(meta, "backup");
                if (Directory.Exists(backup) && !IsLink(backup))
                {
                    var root = Path.GetFullPath(target);
                    foreach (var saved in Directory.GetFileSystemEntries(backup, "*", SearchOption.AllDirectories)
                                 .OrderByDescending(path => path, StringComparer.Ordinal))
                    {
                        if (!File.Exists(saved) || IsLink(saved))
                        {
                            continue;
                        }
                        var destination = Path.Combine(target, saved.Substring(backup.Length + 1));
                        if (!IsLink(destination) && Inside(Path.GetFullPath(destination), root))
                        {
                            Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
                            Writable(saved);
                            Writable(destination);
                            Replace(saved, destination);
                        }
                    }
                }
            }
            DeleteTree(meta);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            throw Translate(error);
        }
    }

    public static GameManifest? ReadManifest(string target)
    {
        try
        {
            return GameManifest.Parse(File.ReadAllText(Path.Combine(target, GameManifest.Folder, GameManifest.FileName), Utf8));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return null;
        }
    }

    public static string Sha256(string path)
    {
        using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 18);
        using var digest = SHA256.Create();
        var hash = digest.ComputeHash(stream);
        var text = new StringBuilder(hash.Length * 2);
        foreach (var value in hash)
        {
            text.Append(value.ToString("x2", System.Globalization.CultureInfo.InvariantCulture));
        }
        return text.ToString();
    }

    /// <param name="strict">False for a rollback, where an entry that points outside the game was never placed.</param>
    /// <param name="failed">Collects the errors that kept a file in place, apart from the files kept because the game changed them.</param>
    private static IReadOnlyList<string> RemoveFiles(string target, bool strict = true, bool final = false, Action<GameManifest>? read = null,
        List<Exception>? failed = null)
    {
        var meta = Path.Combine(target, GameManifest.Folder);
        if (IsLink(meta) || IsLink(Path.Combine(meta, "backup")))
        {
            throw new UpscalerException("unsafe_folder");
        }
        var manifest = ReadManifest(target);
        if (manifest is null)
        {
            return Array.Empty<string>();
        }
        read?.Invoke(manifest);
        var record = Path.Combine(meta, PanelInstallRecord.FileName);
        try
        {
            if (File.Exists(record) && !IsLink(record))
            {
                File.Delete(record);
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
        }
        // One file that will not come out must not leave the game's backed-up originals out of it: each step is best
        // effort and a failure counts as kept, so the manifest stays for another attempt.
        var kept = new List<string>();
        var errors = failed ?? new List<Exception>();
        UpscalerException? refused = null;
        foreach (var pair in manifest.Files)
        {
            try
            {
                if (!RemoveOne(target, meta, manifest, pair, final))
                {
                    kept.Add(pair.Key);
                }
            }
            catch (UpscalerException error) when (error.Code == "unsafe_folder")
            {
                refused ??= error;
            }
            catch (Exception error)
            {
                kept.Add(pair.Key);
                errors.Add(error);
            }
        }
        if (manifest.Engine != "dll")
        {
            foreach (var generated in Generated)
            {
                try
                {
                    if (File.Exists(Join(target, generated)) && !manifest.Backups.Contains(generated))
                    {
                        File.Delete(Join(target, generated));
                    }
                }
                catch (Exception)
                {
                }
            }
        }
        RemoveStorageCopies(target, manifest);
        if (final)
        {
            foreach (var name in manifest.Carried)
            {
                try
                {
                    var path = Join(target, name);
                    if (!manifest.Owns(name) && !manifest.Backups.Contains(name, GameManifest.PathComparer) && File.Exists(path) && !IsLink(path))
                    {
                        Writable(path);
                        File.Delete(path);
                    }
                }
                catch (Exception)
                {
                }
            }
        }
        if (manifest.Preexisting is not null)
        {
            // REFramework's runtime folder holds its settings: a reinstall or a build switch keeps it.
            var reframework = final && manifest.Owns(ReframeworkConfig.FileName);
            var reshade = manifest.Files.Any(pair => IsReshadeName(pair.Key)) || manifest.Carried.Count > 0;
            if (reframework || reshade)
            {
                RemoveRuntime(target, manifest, reframework, reshade);
            }
            if (final && reshade)
            {
                RemoveLumaCaches(target, manifest);
            }
        }
        foreach (var directory in manifest.Dirs.Where(name => name.Contains("custom/") && name.EndsWith("/dlssg", StringComparison.Ordinal)))
        {
            // ANR FG writes a log per launch beside its provider.
            try
            {
                var folder = Join(target, directory);
                if (Directory.Exists(folder) && !IsLink(folder))
                {
                    foreach (var log in Directory.GetFiles(folder, "nr_fg-*.log"))
                    {
                        File.Delete(log);
                    }
                }
            }
            catch (UpscalerException error) when (error.Code == "unsafe_folder")
            {
                refused ??= error;
            }
            catch (Exception)
            {
            }
        }
        foreach (var relative in manifest.Backups)
        {
            try
            {
                var saved = Join(Path.Combine(meta, "backup"), relative);
                if (Exists(saved) && !Exists(Join(target, relative)))
                {
                    Writable(saved);
                    Replace(saved, Join(target, relative));
                }
            }
            catch (UpscalerException error) when (error.Code == "unsafe_folder")
            {
                refused ??= error;
            }
            catch (Exception error)
            {
                errors.Add(error);
                if (!kept.Contains(relative))
                {
                    kept.Add(relative);
                }
            }
        }
        foreach (var directory in manifest.Dirs.OrderByDescending(name => name.Length))
        {
            try
            {
                var created = Join(target, directory);
                if (IsLink(created))
                {
                    continue;
                }

                if (final && !kept.Any(name => name.StartsWith(directory + "/", StringComparison.OrdinalIgnoreCase)))
                {
                    RemoveRuntimeLeftovers(created);
                }
                Directory.Delete(created, false);
            }
            catch (UpscalerException error) when (error.Code == "unsafe_folder")
            {
                refused ??= error;
            }
            catch (Exception)
            {
            }
        }
        if (refused is not null && strict)
        {
            throw refused;
        }
        if (kept.Count == 0)
        {
            DeleteTree(meta);
        }
        else if (final && errors.Count == 0 && refused is null)
        {
            // A file the game or another tool replaced is theirs now: only an error leaves something for a final removal to retry.
            SetOriginalsAside(meta);
        }
        return kept;
    }

    /// <summary>Whether Panel's folder belongs to an install or an interrupted one, not just to originals set aside.</summary>
    public static bool HoldsInstall(string target)
    {
        var meta = Path.Combine(target, GameManifest.Folder);
        return Exists(Path.Combine(meta, GameManifest.FileName)) || Exists(Path.Combine(meta, HelixMarker))
            || Exists(Path.Combine(meta, "backup"));
    }

    /// <summary>
    /// Ends an install whose files were replaced since. The game's own copies stay recoverable by hand, under a name
    /// that the next install does not put back over the files that replaced Panel's.
    /// </summary>
    private static void SetOriginalsAside(string meta)
    {
        try
        {
            var backup = Path.Combine(meta, "backup");
            var originals = Path.Combine(meta, "originals");
            if (Directory.Exists(backup) && !IsLink(backup))
            {
                if (IsLink(originals))
                {
                    Directory.Delete(originals, false);
                }
                DeleteTree(originals);
                Directory.Move(backup, originals);
            }
            foreach (var entry in Directory.GetFileSystemEntries(meta))
            {
                if (Directory.Exists(entry))
                {
                    if (IsLink(entry))
                    {
                        Directory.Delete(entry, false);
                    }
                    else if (!GameManifest.PathComparer.Equals(Path.GetFileName(entry), "originals"))
                    {
                        DeleteTree(entry);
                    }
                    continue;
                }
                Writable(entry);
                File.Delete(entry);
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
        }
    }

    private static bool IsReframeworkName(string relative) => GameManifest.PathComparer.Equals(relative, ReframeworkConfig.FileName);

    private static bool IsIniName(string relative) => GameManifest.PathComparer.Equals(relative, "ReShade.ini");

    private static GameCarry? CarryOf(string target, GameManifest manifest)
    {
        var files = manifest.Files.Select(pair => pair.Key).Concat(manifest.Carried)
            .Where(name => IsIniName(name) && !manifest.Backups.Contains(name, GameManifest.PathComparer) && File.Exists(Join(target, name)))
            .Distinct(GameManifest.PathComparer).ToList();
        var dirs = ValidDirs(target, manifest.Dirs).Where(name => Directory.Exists(Join(target, name))).ToList();
        return files.Count == 0 && dirs.Count == 0 ? null : new GameCarry(files, dirs, manifest.Preexisting);
    }

    /// <summary>The manifest's folders that stay inside the game folder and are not links; the manifest is editable by anyone.</summary>
    private static List<string> ValidDirs(string target, IEnumerable<string> dirs)
    {
        var valid = new List<string>();
        foreach (var name in dirs)
        {
            try
            {
                if (!IsLink(Join(target, name)))
                {
                    valid.Add(name);
                }
            }
            catch (UpscalerException)
            {
            }
        }
        return valid;
    }

    /// <summary>What a mod writes into the folder Panel created while it runs: logs and ImGui layouts. Anything else there is the user's.</summary>
    private static void RemoveRuntimeLeftovers(string folder)
    {
        if (!Directory.Exists(folder))
        {
            return;
        }
        foreach (var file in Directory.EnumerateFiles(folder).ToList())
        {
            var name = Path.GetFileName(file);
            var leftover = name.EndsWith(".log", StringComparison.OrdinalIgnoreCase)
                || name.StartsWith("imgui", StringComparison.OrdinalIgnoreCase) && name.EndsWith(".ini", StringComparison.OrdinalIgnoreCase);
            if (leftover && !IsLink(file))
            {
                Writable(file);
                File.Delete(file);
            }
        }
    }

    private static bool IsReshadeName(string relative) =>
        GameManifest.PathComparer.Equals(relative, "ReShade.ini") || GameManifest.PathComparer.Equals(relative, "ReShade64.dll");

    /// <summary>The files and folders REFramework and ReShade create in the game folder while they run; null when the folder could not be read.</summary>
    private static List<string>? RuntimeNames(string target)
    {
        var names = new List<string>();
        try
        {
            foreach (var entry in new DirectoryInfo(target).EnumerateFileSystemInfos())
            {
                var name = entry.Name;
                var folder = (entry.Attributes & FileAttributes.Directory) != 0;
                var match = folder
                    ? name.Equals("_storage_", StringComparison.OrdinalIgnoreCase) || name.Equals("reframework", StringComparison.OrdinalIgnoreCase)
                    : name.Equals("ref_ui.ini", StringComparison.OrdinalIgnoreCase) || name.Equals("ReShade.log", StringComparison.OrdinalIgnoreCase)
                        || (name.EndsWith(".txt", StringComparison.OrdinalIgnoreCase) && (name.IndexOf("_framework_log", StringComparison.OrdinalIgnoreCase) >= 0
                            || name.StartsWith("reframework_", StringComparison.OrdinalIgnoreCase)))
                        || (name.EndsWith(".dmp", StringComparison.OrdinalIgnoreCase) && name.StartsWith("reframework_", StringComparison.OrdinalIgnoreCase));
                if (match)
                {
                    names.Add(name);
                }
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return null;
        }
        return names;
    }

    /// <summary>Takes out what REFramework and ReShade generated during this install; anything the game folder had before stays.</summary>
    private static void RemoveRuntime(string target, GameManifest manifest, bool reframework, bool reshade)
    {
        foreach (var name in RuntimeNames(target) ?? new List<string>())
        {
            try
            {
                if (name.Equals("ReShade.log", StringComparison.OrdinalIgnoreCase) ? !reshade : !reframework)
                {
                    continue;
                }
                if (manifest.Preexisting!.Contains(name, GameManifest.PathComparer) || manifest.Owns(name) || manifest.Backups.Contains(name, GameManifest.PathComparer))
                {
                    continue;
                }
                var path = Join(target, name);
                // Scripts and plugins in REFramework's folder are the user's own: the folder only goes while it holds none.
                if (Directory.Exists(path) && string.Equals(name, "_storage_", StringComparison.OrdinalIgnoreCase)
                    && Directory.EnumerateFiles(path, "*.dll", SearchOption.AllDirectories).Any())
                {
                    continue;
                }
                if (Directory.Exists(path) && string.Equals(name, "reframework", StringComparison.OrdinalIgnoreCase)
                    && Directory.EnumerateFiles(path, "*", SearchOption.AllDirectories).Any(file => file.EndsWith(".lua", StringComparison.OrdinalIgnoreCase) || file.EndsWith(".dll", StringComparison.OrdinalIgnoreCase)))
                {
                    continue;
                }
                if (IsLink(path))
                {
                    continue;
                }
                if (Directory.Exists(path))
                {
                    DeleteTree(path);
                }
                else if (File.Exists(path))
                {
                    Writable(path);
                    File.Delete(path);
                }
            }
            catch (Exception)
            {
            }
        }
    }

    /// <summary>RE Engine games copy every library they load into <c>_storage_</c>, Panel's included; a copy identical to what Panel installed goes, the game's own stay.</summary>
    private static void RemoveStorageCopies(string target, GameManifest manifest)
    {
        try
        {
            var storage = Join(target, "_storage_");
            if (!Directory.Exists(storage) || IsLink(storage))
            {
                return;
            }
            foreach (var pair in manifest.Files.Where(pair => pair.Value is not null))
            {
                try
                {
                    var copy = Path.Combine(storage, pair.Key.Substring(pair.Key.LastIndexOf('/') + 1));
                    if (File.Exists(copy) && !IsLink(copy) && string.Equals(Sha256(copy), pair.Value, StringComparison.Ordinal))
                    {
                        Writable(copy);
                        File.Delete(copy);
                    }
                }
                catch (Exception)
                {
                }
            }
        }
        catch (Exception)
        {
        }
    }

    /// <summary>Luma compiles its shaders into .cso files inside the folder Panel's install created; those and the folders they leave empty go.</summary>
    private static void RemoveLumaCaches(string target, GameManifest manifest)
    {
        foreach (var directory in manifest.Dirs.Where(name => name.Equals("Luma", StringComparison.OrdinalIgnoreCase)
                     || name.StartsWith("Luma/", StringComparison.OrdinalIgnoreCase)))
        {
            try
            {
                var folder = Join(target, directory);
                if (!Directory.Exists(folder) || IsLink(folder))
                {
                    continue;
                }
                foreach (var cache in Directory.EnumerateFiles(folder, "*.cso", SearchOption.AllDirectories))
                {
                    var relative = Path.GetFullPath(cache).Substring(Path.GetFullPath(target).TrimEnd('\\', '/').Length + 1).Replace('\\', '/');
                    if (!IsLink(cache) && !manifest.Owns(relative) && !manifest.Backups.Contains(relative, GameManifest.PathComparer))
                    {
                        Writable(cache);
                        File.Delete(cache);
                    }
                }
                foreach (var child in Directory.EnumerateDirectories(folder, "*", SearchOption.AllDirectories)
                             .OrderByDescending(path => path.Length).ToList())
                {
                    if (!IsLink(child) && !Directory.EnumerateFileSystemEntries(child).Any())
                    {
                        Directory.Delete(child, false);
                    }
                }
            }
            catch (Exception)
            {
            }
        }
    }

    /// <summary>Takes one manifest file out; false when it stays because something else changed it since.</summary>
    private static bool RemoveOne(string target, string meta, GameManifest manifest, KeyValuePair<string, string?> pair, bool final)
    {
        var path = Join(target, pair.Key);
        if (!File.Exists(path))
        {
            return true;
        }
        var saved = Join(Path.Combine(meta, "backup"), pair.Key);
        if (manifest.Backups.Contains(pair.Key) && !Exists(saved) && (pair.Value is null || Sha256(path) != pair.Value))
        {
            // An earlier attempt already gave the game its original back.
            return true;
        }
        var seeded = Seeded.Contains(pair.Key);
        if (pair.Value is null || manifest.Owned.Contains(pair.Key) || Sha256(path) == pair.Value || (seeded && !manifest.Backups.Contains(pair.Key)))
        {
            Writable(path);
            File.Delete(path);
        }
        else if (final && manifest.Configuration is DataObject created && created.Get(pair.Key) is DataObject && !manifest.Backups.Contains(pair.Key))
        {
            // Final removal of a file Panel created to seed its keys: what is left is what the tool wrote while it ran.
            Writable(path);
            File.Delete(path);
        }
        else if (manifest.Configuration is DataObject configuration && configuration.Get(pair.Key) is DataObject changes)
        {
            AutomaticRecipe.RestoreConfiguration(path, saved, changes.Members
                .Where(change => change.Value is DataString)
                .ToDictionary(change => change.Key, change => ((DataString)change.Value).Value, StringComparer.Ordinal));
        }
        else if (seeded)
        {
            // REFramework rewrote its config while installed: only the keys Panel set go back to the user's.
            var original = File.Exists(saved) && !IsLink(saved) ? File.ReadAllText(saved, Utf8) : "";
            var current = File.ReadAllText(path, Utf8);
            File.WriteAllText(path, ReframeworkConfig.WithKeys(current, ReframeworkConfig.Keys(original, ReframeworkConfig.AllKeys)), Utf8);
            if (File.Exists(saved))
            {
                Writable(saved);
                File.Delete(saved);
            }
        }
        else
        {
            return false;
        }
        return true;
    }

    /// <summary>Panel's own libraries and the game's backed-up originals; one Panel put over the game's stays writable for the updater.</summary>
    private static void ReadOnlyLibraries(string target, GameManifest manifest)
    {
        var paths = manifest.Files.Where(pair => !manifest.Backups.Contains(pair.Key)).Select(pair => Join(target, pair.Key)).ToList();
        var backup = Path.Combine(target, GameManifest.Folder, "backup");
        if (Directory.Exists(backup) && !IsLink(backup))
        {
            paths.AddRange(Directory.GetFiles(backup, "*", SearchOption.AllDirectories));
        }
        foreach (var path in paths.Where(path => string.Equals(Path.GetExtension(path), ".dll", StringComparison.OrdinalIgnoreCase)))
        {
            try
            {
                if (File.Exists(path) && !IsLink(path))
                {
                    File.SetAttributes(path, File.GetAttributes(path) | FileAttributes.ReadOnly);
                }
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
            }
        }
    }

    private static void Writable(string path)
    {
        try
        {
            if (File.Exists(path) && (File.GetAttributes(path) & FileAttributes.ReadOnly) != 0)
            {
                File.SetAttributes(path, File.GetAttributes(path) & ~FileAttributes.ReadOnly);
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
        }
    }

    private static void Place(string target, string relative, GameManifest manifest, string backup, string journal)
    {
        var parts = relative.Split('/');
        for (var depth = 1; depth < parts.Length; depth++)
        {
            var parent = string.Join("/", parts, 0, depth);
            if (IsLink(Join(target, parent)))
            {
                throw new UpscalerException("unsafe_folder", "linked folder in the game");
            }
            if (!Exists(Join(target, parent)))
            {
                manifest.Dirs.Add(parent);
                Save(journal, manifest);
                Directory.CreateDirectory(Join(target, parent));
            }
        }
        var destination = Join(target, relative);
        if (manifest.Carried.Contains(relative, GameManifest.PathComparer) && File.Exists(destination) && !IsLink(destination))
        {
            // Panel's own file from the install this one replaces: nothing of the user's to save.
            Save(journal, manifest);
            Writable(destination);
            File.Delete(destination);
        }
        else if (Exists(destination))
        {
            var saved = Join(backup, relative);
            if (!manifest.Backups.Contains(relative))
            {
                manifest.Backups.Add(relative);
            }
            Save(journal, manifest);
            Directory.CreateDirectory(Path.GetDirectoryName(saved)!);
            if (Exists(saved))
            {
                // The oldest copy is the game's original; whatever sits in the game now came later.
                File.Delete(destination);
            }
            else
            {
                File.Move(destination, saved);
            }
        }
        else
        {
            Save(journal, manifest);
        }
    }

    private static void Save(string journal, GameManifest manifest)
    {
        var temporary = Path.Combine(Path.GetDirectoryName(journal)!, "." + GameManifest.FileName + "." + Guid.NewGuid().ToString("N") + ".tmp");
        try
        {
            File.WriteAllText(temporary, manifest.ToJson(), Utf8);
            Replace(temporary, journal);
        }
        finally
        {
            if (File.Exists(temporary))
            {
                File.Delete(temporary);
            }
        }
    }

    /// <summary>Python's <c>os.replace</c>: move over an existing file.</summary>
    private static void Replace(string source, string destination)
    {
        if (File.Exists(destination))
        {
            File.Replace(source, destination, null);
        }
        else
        {
            File.Move(source, destination);
        }
    }

    private static void DeleteTree(string folder)
    {
        try
        {
            if (Directory.Exists(folder))
            {
                foreach (var file in Directory.EnumerateFiles(folder, "*", SearchOption.AllDirectories))
                {
                    Writable(file);
                }
                Directory.Delete(folder, true);
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
        }
    }

    /// <summary>A DLL the running game holds open cannot be replaced on Windows; a protected folder is never Panel's.</summary>
    private static Exception Translate(Exception error)
    {
        const int sharingViolation = 32;
        const int lockViolation = 33;
        const int virusInfected = 225;
        const int virusDeleted = 226;
        var code = error.HResult & 0xFFFF;
        if (error is IOException && (code == sharingViolation || code == lockViolation))
        {
            return new UpscalerException("running", error.GetType().Name);
        }
        if (error is IOException && (code == virusInfected || code == virusDeleted))
        {
            return new UpscalerException("antivirus", error.Message.Length > 200 ? error.Message.Substring(0, 200) : error.Message);
        }
        if (error is UnauthorizedAccessException)
        {
            return new UpscalerException("protected_folder", error.GetType().Name);
        }
        var detail = error.GetType().Name + ": " + error.Message;
        return new UpscalerException("write_failed", detail.Length > 200 ? detail.Substring(0, 200) : detail);
    }

    /// <summary>
    /// A manifest entry under <paramref name="root"/>. The manifest sits in a folder anyone can edit, so an absolute
    /// path or a <c>..</c> in it would make Panel delete or move files elsewhere.
    /// </summary>
    private static string Join(string root, string relative)
    {
        var parts = relative.Split('/', '\\');
        if (relative.Length == 0 || Path.IsPathRooted(relative) || relative.Contains(':') || parts.Any(part => part is "" or "." or ".."))
        {
            throw new UpscalerException("unsafe_folder", "manifest path outside the game folder");
        }
        var full = Path.Combine(root, string.Join(Path.DirectorySeparatorChar.ToString(), parts));
        if (!Inside(Path.GetFullPath(full), Path.GetFullPath(root)))
        {
            throw new UpscalerException("unsafe_folder", "manifest path outside the game folder");
        }
        // A junction or symlink between the game folder and the file would carry it somewhere else.
        var folder = root;
        for (var depth = 0; depth < parts.Length - 1; depth++)
        {
            folder = Path.Combine(folder, parts[depth]);
            if (IsLink(folder))
            {
                throw new UpscalerException("unsafe_folder", "linked folder in the game");
            }
        }
        return full;
    }

    private static bool Exists(string path) => File.Exists(path) || Directory.Exists(path) || IsLink(path);

}

public sealed class UpscalerException : Exception
{
    public UpscalerException(string code, string detail = "")
        : base(code)
    {
        Code = code;
        Detail = detail;
    }

    public string Code { get; }

    public string Detail { get; }
}
