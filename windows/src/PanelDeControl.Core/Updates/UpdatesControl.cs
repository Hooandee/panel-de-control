using System;
using System.IO;
using System.Linq;
using System.Runtime.Serialization;
using System.Runtime.Serialization.Json;
using System.Text;
using System.Text.RegularExpressions;

namespace PanelDeControl.Core.Updates;

/// <summary>A release version as <c>major.minor.patch</c>; the package's fourth part is always 0.</summary>
public readonly struct ReleaseVersion : IComparable<ReleaseVersion>
{
    private static readonly Regex Trailing = new(@"(\d+)\.(\d+)\.(\d+)(?:\.\d+)?$", RegexOptions.CultureInvariant);

    public ReleaseVersion(int major, int minor, int patch)
    {
        Major = major;
        Minor = minor;
        Patch = patch;
    }

    public int Major { get; }

    public int Minor { get; }

    public int Patch { get; }

    /// <summary>Reads a tag such as <c>panel-de-control-v0.107.0</c> or a package version such as <c>0.107.0.0</c>.</summary>
    public static bool TryParse(string? text, out ReleaseVersion version)
    {
        version = default;
        var match = text is null ? null : Trailing.Match(text.Trim());
        if (match is null || !match.Success ||
            !int.TryParse(match.Groups[1].Value, out var major) ||
            !int.TryParse(match.Groups[2].Value, out var minor) ||
            !int.TryParse(match.Groups[3].Value, out var patch))
        {
            return false;
        }

        version = new ReleaseVersion(major, minor, patch);
        return true;
    }

    public int CompareTo(ReleaseVersion other) =>
        Major != other.Major ? Major.CompareTo(other.Major)
        : Minor != other.Minor ? Minor.CompareTo(other.Minor)
        : Patch.CompareTo(other.Patch);

    public override string ToString() => $"{Major}.{Minor}.{Patch}";
}

/// <summary>The Windows installer of one published release, with the SHA-256 GitHub computed when it was uploaded.</summary>
public sealed class UpdateRelease
{
    public UpdateRelease(ReleaseVersion version, string pageUrl, string assetName, string assetUrl, long assetSize, string sha256, string? notes = null)
    {
        Notes = notes;
        Version = version;
        PageUrl = pageUrl;
        AssetName = assetName;
        AssetUrl = assetUrl;
        AssetSize = assetSize;
        Sha256 = sha256;
    }

    public ReleaseVersion Version { get; }

    public string PageUrl { get; }

    public string AssetName { get; }

    public string AssetUrl { get; }

    public long AssetSize { get; }

    /// <summary>Lower-case hex.</summary>
    public string Sha256 { get; }

    /// <summary>The release body (Markdown, every language), cut to <see cref="ReleaseNotes.MaximumLength"/>.</summary>
    public string? Notes { get; }
}

/// <summary>Reads <c>GET /repos/{owner}/{repo}/releases/latest</c>.</summary>
public static class GitHubReleaseParser
{
    public const string LatestReleaseUrl = "https://api.github.com/repos/Hooandee/panel-de-control/releases/latest";

    private const string ReleaseHost = "https://github.com/Hooandee/panel-de-control/releases/";
    private static readonly DataContractJsonSerializer Serializer = new(typeof(GitHubRelease));
    private static readonly Regex Digest = new("^sha256:([0-9a-fA-F]{64})$", RegexOptions.CultureInvariant);

    /// <summary>
    /// The installer of the latest release, or null with a reason: <c>update_no_version</c> (unreadable tag),
    /// <c>update_no_installer</c> (no Windows setup attached yet) or <c>update_no_digest</c> (cannot be verified).
    /// </summary>
    public static UpdateRelease? Parse(string json, out string? errorCode)
    {
        errorCode = null;
        GitHubRelease? release;
        try
        {
            using var stream = new MemoryStream(Encoding.UTF8.GetBytes(json));
            release = Serializer.ReadObject(stream) as GitHubRelease;
        }
        catch (SerializationException)
        {
            release = null;
        }

        if (release is null || release.Draft || release.Prerelease || !ReleaseVersion.TryParse(release.TagName, out var version))
        {
            errorCode = "update_no_version";
            return null;
        }

        var expected = $"PanelDeControl-Windows-Setup-{version}.exe";
        var asset = release.Assets?.FirstOrDefault(candidate => string.Equals(candidate.Name, expected, StringComparison.OrdinalIgnoreCase));
        if (asset?.DownloadUrl is null || !asset.DownloadUrl.StartsWith(ReleaseHost, StringComparison.Ordinal) || asset.Size <= 0)
        {
            errorCode = "update_no_installer";
            return null;
        }

        var digest = asset.Digest is null ? null : Digest.Match(asset.Digest);
        if (digest is null || !digest.Success)
        {
            errorCode = "update_no_digest";
            return null;
        }

        var page = release.HtmlUrl is not null && release.HtmlUrl.StartsWith(ReleaseHost, StringComparison.Ordinal)
            ? release.HtmlUrl
            : ReleaseHost + "latest";
        var notes = release.Body is { Length: > ReleaseNotes.MaximumLength } body ? body.Substring(0, ReleaseNotes.MaximumLength) : release.Body;
        return new UpdateRelease(version, page, expected, asset.DownloadUrl, asset.Size, digest.Groups[1].Value.ToLowerInvariant(), notes);
    }

    [DataContract]
    private sealed class GitHubRelease
    {
        [DataMember(Name = "tag_name")]
        public string? TagName { get; set; }

        [DataMember(Name = "html_url")]
        public string? HtmlUrl { get; set; }

        [DataMember(Name = "body")]
        public string? Body { get; set; }

        [DataMember(Name = "draft")]
        public bool Draft { get; set; }

        [DataMember(Name = "prerelease")]
        public bool Prerelease { get; set; }

        [DataMember(Name = "assets")]
        public GitHubAsset[]? Assets { get; set; }
    }

    [DataContract]
    private sealed class GitHubAsset
    {
        [DataMember(Name = "name")]
        public string? Name { get; set; }

        [DataMember(Name = "browser_download_url")]
        public string? DownloadUrl { get; set; }

        [DataMember(Name = "size")]
        public long Size { get; set; }

        [DataMember(Name = "digest")]
        public string? Digest { get; set; }
    }
}

public static class UpdateSchedule
{
    public static readonly TimeSpan Interval = TimeSpan.FromDays(1);

    /// <summary>A clock that moved backwards counts as due, so a bad timestamp never stops the daily check.</summary>
    public static bool IsDue(DateTimeOffset? lastCheck, DateTimeOffset now) =>
        lastCheck is null || now - lastCheck.Value >= Interval || lastCheck.Value > now;
}

[DataContract]
public enum UpdatePhase
{
    [EnumMember(Value = "idle")]
    Idle = 0,

    [EnumMember(Value = "checking")]
    Checking = 1,

    [EnumMember(Value = "available")]
    Available = 2,

    [EnumMember(Value = "downloading")]
    Downloading = 3,

    [EnumMember(Value = "installing")]
    Installing = 4,
}

[DataContract]
public enum UpdateCommand
{
    [EnumMember(Value = "status")]
    Status = 0,

    [EnumMember(Value = "check")]
    Check = 1,

    [EnumMember(Value = "install")]
    Install = 2,

    [EnumMember(Value = "set_auto")]
    SetAuto = 3,
}

[DataContract]
public sealed class UpdateRequest
{
    private UpdateRequest()
    {
    }

    public UpdateRequest(UpdateCommand command, bool? auto = null)
    {
        Command = command;
        Auto = auto;
    }

    [DataMember(Name = "command", Order = 1, IsRequired = true)]
    public UpdateCommand Command { get; private set; }

    [DataMember(Name = "auto", Order = 2, EmitDefaultValue = false)]
    public bool? Auto { get; private set; }

    public void Validate()
    {
        if (!Enum.IsDefined(typeof(UpdateCommand), Command))
        {
            throw new InvalidDataException("update_command_unknown");
        }

        if (Command == UpdateCommand.SetAuto && Auto is null)
        {
            throw new InvalidDataException("update_auto_missing");
        }
    }
}

[DataContract]
public sealed class UpdateResponse
{
    private UpdateResponse()
    {
    }

    public UpdateResponse(
        UpdatePhase phase,
        string? current,
        string? latest,
        string? pageUrl,
        bool auto,
        string? lastCheck,
        int progress,
        string? errorCode,
        string? installedFrom,
        string? notes = null)
    {
        Notes = notes;
        Phase = phase;
        Current = current;
        Latest = latest;
        PageUrl = pageUrl;
        Auto = auto;
        LastCheck = lastCheck;
        Progress = progress;
        ErrorCode = errorCode;
        InstalledFrom = installedFrom;
    }

    [DataMember(Name = "phase", Order = 1, IsRequired = true)]
    public UpdatePhase Phase { get; private set; }

    /// <summary>Installed version, <c>major.minor.patch</c>.</summary>
    [DataMember(Name = "current", Order = 2, EmitDefaultValue = false)]
    public string? Current { get; private set; }

    /// <summary>Newest published version known, when it is newer than <see cref="Current"/>.</summary>
    [DataMember(Name = "latest", Order = 3, EmitDefaultValue = false)]
    public string? Latest { get; private set; }

    [DataMember(Name = "page_url", Order = 4, EmitDefaultValue = false)]
    public string? PageUrl { get; private set; }

    [DataMember(Name = "auto", Order = 5)]
    public bool Auto { get; private set; }

    /// <summary>Round-trip ISO 8601 time of the last check that reached GitHub.</summary>
    [DataMember(Name = "last_check", Order = 6, EmitDefaultValue = false)]
    public string? LastCheck { get; private set; }

    /// <summary>Download progress, 0-100.</summary>
    [DataMember(Name = "progress", Order = 7)]
    public int Progress { get; private set; }

    [DataMember(Name = "error_code", Order = 8, EmitDefaultValue = false)]
    public string? ErrorCode { get; private set; }

    /// <summary>Set once after an in-app update finished: the version that was replaced.</summary>
    [DataMember(Name = "installed_from", Order = 9, EmitDefaultValue = false)]
    public string? InstalledFrom { get; private set; }

    /// <summary>Release notes of <see cref="Latest"/>, Markdown with every language; the widget picks one.</summary>
    [DataMember(Name = "notes", Order = 10, EmitDefaultValue = false)]
    public string? Notes { get; private set; }

    public static UpdateResponse Rejected(string errorCode) =>
        new(UpdatePhase.Idle, null, null, null, false, null, 0, errorCode, null);

    public void Validate()
    {
        if (!Enum.IsDefined(typeof(UpdatePhase), Phase))
        {
            throw new InvalidDataException("Unknown update phase.");
        }

        if (Progress is < 0 or > 100)
        {
            throw new InvalidDataException("Update progress out of range.");
        }

        if (Phase == UpdatePhase.Available && string.IsNullOrWhiteSpace(Latest))
        {
            throw new InvalidDataException("An available update needs its version.");
        }
    }
}

public static class UpdateWireCodec
{
    public const int MaximumRequestLength = 1024;

    private static readonly DataContractJsonSerializer RequestSerializer = new(typeof(UpdateRequest));
    private static readonly DataContractJsonSerializer ResponseSerializer = new(typeof(UpdateResponse));

    public static string SerializeRequest(UpdateRequest request)
    {
        request.Validate();
        return Write(RequestSerializer, request);
    }

    public static UpdateRequest DeserializeRequest(string payload)
    {
        var request = Read(RequestSerializer, payload) as UpdateRequest
            ?? throw new InvalidDataException("update_request_invalid");
        request.Validate();
        return request;
    }

    public static string SerializeResponse(UpdateResponse response)
    {
        response.Validate();
        return Write(ResponseSerializer, response);
    }

    public static UpdateResponse DeserializeResponse(string payload)
    {
        var response = Read(ResponseSerializer, payload) as UpdateResponse
            ?? throw new InvalidDataException("Payload did not contain an update response.");
        response.Validate();
        return response;
    }

    private static string Write(DataContractJsonSerializer serializer, object value)
    {
        using var stream = new MemoryStream();
        serializer.WriteObject(stream, value);
        return Encoding.UTF8.GetString(stream.ToArray());
    }

    private static object? Read(DataContractJsonSerializer serializer, string payload)
    {
        using var stream = new MemoryStream(Encoding.UTF8.GetBytes(payload));
        return serializer.ReadObject(stream);
    }
}
