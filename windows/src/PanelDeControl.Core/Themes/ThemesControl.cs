using System.Collections.Generic;
using System.Linq;
using System.Runtime.Serialization;
using System.Runtime.Serialization.Json;
using System.Text;

namespace PanelDeControl.Core.Themes;

[DataContract]
public enum ThemesOperation
{
    [EnumMember(Value = "get")]
    Get = 0,

    [EnumMember(Value = "refresh_catalog")]
    RefreshCatalog = 1,

    [EnumMember(Value = "install")]
    Install = 2,

    [EnumMember(Value = "set_enabled")]
    SetEnabled = 3,

    [EnumMember(Value = "set_option")]
    SetOption = 4,

    [EnumMember(Value = "enable_steam_debugging")]
    EnableSteamDebugging = 5,

    [EnumMember(Value = "restart_steam")]
    RestartSteam = 6,

    [EnumMember(Value = "install_early")]
    InstallEarly = 7,

    [EnumMember(Value = "uninstall")]
    Uninstall = 8,

    /// <summary>Steam's Home asked from Panel's widget in Game Bar: Game Bar closes and Big Picture comes Home over the game.</summary>
    [EnumMember(Value = "steam_home")]
    SteamHome = 9,

    /// <summary>Game Bar came to the foreground: the Xbox button, which Windows kept from Steam.</summary>
    [EnumMember(Value = "game_bar_shown")]
    GameBarShown = 10,

    /// <summary>Game Bar left the foreground; <see cref="ThemesRequest.Value"/> is how long it was shown, in milliseconds.</summary>
    [EnumMember(Value = "game_bar_hidden")]
    GameBarHidden = 11,

    /// <summary>Stable or Early for one theme; <see cref="ThemesRequest.Value"/> is the channel.</summary>
    [EnumMember(Value = "set_channel")]
    SetChannel = 12,

    /// <summary>Asks for a code to link this device with Patreon; the answer carries <see cref="ThemesResponse.Link"/>.</summary>
    [EnumMember(Value = "start_link")]
    StartLink = 13,

    /// <summary>Whether the person already accepted the code on their phone: <see cref="ThemesResponse.LinkApproved"/>.</summary>
    [EnumMember(Value = "check_link")]
    CheckLink = 14,

    [EnumMember(Value = "cancel_link")]
    CancelLink = 15,

    [EnumMember(Value = "unlink")]
    Unlink = 16,

    /// <summary>Whether the linked account includes the Early builds of a theme: <see cref="ThemesResponse.Access"/>.</summary>
    [EnumMember(Value = "check_access")]
    CheckAccess = 17,
}

/// <summary>Why themes can or cannot reach Steam, as the widget explains it.</summary>
[DataContract]
public enum ThemesConnection
{
    [EnumMember(Value = "steam_not_installed")]
    SteamNotInstalled = 0,

    [EnumMember(Value = "debugging_off")]
    DebuggingOff = 1,

    [EnumMember(Value = "steam_not_running")]
    SteamNotRunning = 2,

    [EnumMember(Value = "restart_required")]
    RestartRequired = 3,

    [EnumMember(Value = "waiting_for_big_picture")]
    WaitingForBigPicture = 4,

    [EnumMember(Value = "connected")]
    Connected = 5,
}

[DataContract]
public enum ThemesResponseStatus
{
    [EnumMember(Value = "ok")]
    Ok = 0,

    [EnumMember(Value = "rejected")]
    Rejected = 1,

    [EnumMember(Value = "fault")]
    Fault = 2,
}

[DataContract]
public sealed class ThemesRequest
{
    public const int MaximumFieldLength = 128;
    public const int MaximumPathLength = 1024;

    private ThemesRequest()
    {
    }

    private ThemesRequest(ThemesOperation operation, string? catalogId = null, string? version = null, string? name = null, bool? enabled = null, string? option = null, string? value = null, string? archivePath = null)
    {
        ArchivePath = archivePath;
        Operation = operation;
        CatalogId = catalogId;
        Version = version;
        Name = name;
        Enabled = enabled;
        Option = option;
        Value = value;
    }

    [DataMember(Name = "operation", Order = 1, IsRequired = true)]
    public ThemesOperation Operation { get; private set; }

    [DataMember(Name = "catalog_id", Order = 2, EmitDefaultValue = false)]
    public string? CatalogId { get; private set; }

    [DataMember(Name = "version", Order = 3, EmitDefaultValue = false)]
    public string? Version { get; private set; }

    [DataMember(Name = "name", Order = 4, EmitDefaultValue = false)]
    public string? Name { get; private set; }

    [DataMember(Name = "enabled", Order = 5, EmitDefaultValue = false)]
    public bool? Enabled { get; private set; }

    [DataMember(Name = "option", Order = 6, EmitDefaultValue = false)]
    public string? Option { get; private set; }

    [DataMember(Name = "value", Order = 7, EmitDefaultValue = false)]
    public string? Value { get; private set; }

    [DataMember(Name = "archive_path", Order = 8, EmitDefaultValue = false)]
    public string? ArchivePath { get; private set; }

    [DataMember(Name = "section", Order = 9, EmitDefaultValue = false)]
    public string? Section { get; private set; }

    [DataMember(Name = "usage_analytics", Order = 10, EmitDefaultValue = false)]
    public bool? UsageAnalytics { get; private set; }

    [DataMember(Name = "read_usage_analytics", Order = 11, EmitDefaultValue = false)]
    public bool ReadUsageAnalytics { get; private set; }

    public static ThemesRequest GetUsageAnalytics() => new(ThemesOperation.Get) { ReadUsageAnalytics = true, Section = "settings" };

    public static ThemesRequest SetUsageAnalytics(bool enabled) => new(ThemesOperation.Get) { UsageAnalytics = enabled };

    public static ThemesRequest Get(string? section = null) => new(ThemesOperation.Get) { Section = section };

    public static ThemesRequest RefreshCatalog() => new(ThemesOperation.RefreshCatalog);

    public static ThemesRequest Install(string catalogId, string version) => new(ThemesOperation.Install, catalogId: catalogId, version: version);

    public static ThemesRequest SetEnabled(string name, bool enabled) => new(ThemesOperation.SetEnabled, name: name, enabled: enabled);

    public static ThemesRequest SetOption(string name, string option, string value) => new(ThemesOperation.SetOption, name: name, option: option, value: value);

    public static ThemesRequest InstallEarly(string catalogId, string archivePath) => new(ThemesOperation.InstallEarly, catalogId: catalogId, archivePath: archivePath);

    public static ThemesRequest Uninstall(string name) => new(ThemesOperation.Uninstall, name: name);

    public static ThemesRequest SetChannel(string catalogId, string channel) => new(ThemesOperation.SetChannel, catalogId: catalogId, value: channel);

    public static ThemesRequest StartLink() => new(ThemesOperation.StartLink);

    public static ThemesRequest CheckLink() => new(ThemesOperation.CheckLink);

    public static ThemesRequest CancelLink(string reason) => new(ThemesOperation.CancelLink, value: reason);

    public static ThemesRequest Unlink() => new(ThemesOperation.Unlink);

    public static ThemesRequest CheckAccess(string catalogId) => new(ThemesOperation.CheckAccess, catalogId: catalogId);

    public static ThemesRequest EnableSteamDebugging() => new(ThemesOperation.EnableSteamDebugging);

    public static ThemesRequest RestartSteam() => new(ThemesOperation.RestartSteam);

    public static ThemesRequest SteamHome() => new(ThemesOperation.SteamHome);

    public static ThemesRequest GameBarShown() => new(ThemesOperation.GameBarShown);

    public static ThemesRequest GameBarHidden(long shownMilliseconds) =>
        new(ThemesOperation.GameBarHidden, value: System.Math.Max(0, shownMilliseconds).ToString(System.Globalization.CultureInfo.InvariantCulture));

    /// <summary>How long Game Bar was shown, for <see cref="ThemesOperation.GameBarHidden"/>.</summary>
    public long? ShownMilliseconds =>
        Operation == ThemesOperation.GameBarHidden && long.TryParse(Value, System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out var milliseconds)
            ? milliseconds
            : null;

    internal void Validate()
    {
        bool Present(string? field) => !string.IsNullOrWhiteSpace(field) && field!.Length <= MaximumFieldLength;
        bool Absent(string? field) => field is null;
        var pathValid = ArchivePath is null || (ArchivePath.Length is > 0 and <= MaximumPathLength && ArchivePath.EndsWith(".zip", System.StringComparison.OrdinalIgnoreCase));
        var pathExpected = Operation == ThemesOperation.InstallEarly;
        var valid = Operation switch
        {
            ThemesOperation.Get or ThemesOperation.RefreshCatalog or ThemesOperation.EnableSteamDebugging or ThemesOperation.RestartSteam
                or ThemesOperation.SteamHome or ThemesOperation.GameBarShown
                or ThemesOperation.StartLink or ThemesOperation.CheckLink or ThemesOperation.Unlink =>
                Absent(CatalogId) && Absent(Version) && Absent(Name) && Enabled is null && Absent(Option) && Absent(Value),
            ThemesOperation.CancelLink => ThemesLinkEnd.Known(Value) && Absent(CatalogId) && Absent(Version) && Absent(Name) && Enabled is null && Absent(Option),
            ThemesOperation.GameBarHidden => ShownMilliseconds is not null && Absent(CatalogId) && Absent(Version) && Absent(Name) && Enabled is null && Absent(Option),
            ThemesOperation.Install => Present(CatalogId) && Present(Version) && Absent(Name) && Enabled is null && Absent(Option) && Absent(Value),
            ThemesOperation.CheckAccess => Present(CatalogId) && Absent(Version) && Absent(Name) && Enabled is null && Absent(Option) && Absent(Value),
            ThemesOperation.SetChannel => Present(CatalogId) && (Value is ThemeChannel.Stable or ThemeChannel.Early)
                && Absent(Version) && Absent(Name) && Enabled is null && Absent(Option),
            ThemesOperation.InstallEarly => Present(CatalogId) && ArchivePath is not null && Absent(Version) && Absent(Name) && Enabled is null && Absent(Option) && Absent(Value),
            ThemesOperation.Uninstall => Present(Name) && Enabled is null && Absent(CatalogId) && Absent(Version) && Absent(Option) && Absent(Value),
            ThemesOperation.SetEnabled => Present(Name) && Enabled is not null && Absent(CatalogId) && Absent(Version) && Absent(Option) && Absent(Value),
            ThemesOperation.SetOption => Present(Name) && Present(Option) && Present(Value) && Absent(CatalogId) && Absent(Version) && Enabled is null,
            _ => false,
        };
        if (!valid || !pathValid || (ArchivePath is not null) != pathExpected ||
            (UsageAnalytics.HasValue && (Operation != ThemesOperation.Get || Section is not null)) ||
            (ReadUsageAnalytics && Section != "settings") ||
            (Section is not null && (Operation != ThemesOperation.Get || !Present(Section))))
        {
            throw new InvalidDataException("Themes request is invalid.");
        }
    }
}

[DataContract]
public sealed class LocalizedText
{
    public LocalizedText(string language, string text)
    {
        Language = language;
        Text = text;
    }

    [DataMember(Name = "lang", Order = 1, IsRequired = true)]
    public string Language { get; private set; }

    [DataMember(Name = "text", Order = 2, IsRequired = true)]
    public string Text { get; private set; }

    /// <summary>The text for a UI language: exact tag, then its base language, then English.</summary>
    public static string? Pick(IReadOnlyList<LocalizedText>? texts, string language)
    {
        if (texts is null || texts.Count == 0)
        {
            return null;
        }

        var baseLanguage = language.Split('-')[0];
        return texts.FirstOrDefault(text => string.Equals(text.Language, language, System.StringComparison.OrdinalIgnoreCase))?.Text
            ?? texts.FirstOrDefault(text => string.Equals(text.Language.Split('-')[0], baseLanguage, System.StringComparison.OrdinalIgnoreCase))?.Text
            ?? texts.FirstOrDefault(text => text.Language == "en")?.Text
            ?? texts[0].Text;
    }
}

[DataContract]
public sealed class ThemeOptionValue
{
    public ThemeOptionValue(string value, IReadOnlyList<LocalizedText> label)
    {
        Value = value;
        Label = label.ToArray();
    }

    [DataMember(Name = "value", Order = 1, IsRequired = true)]
    public string Value { get; private set; }

    [DataMember(Name = "label", Order = 2, EmitDefaultValue = false)]
    public LocalizedText[] Label { get; private set; }
}

[DataContract]
public sealed class ThemeOption
{
    public ThemeOption(string name, IReadOnlyList<LocalizedText> label, string type, string value, string defaultValue, IReadOnlyList<ThemeOptionValue> values)
    {
        Name = name;
        Label = label.ToArray();
        Type = type;
        Value = value;
        DefaultValue = defaultValue;
        Values = values.ToArray();
    }

    [DataMember(Name = "name", Order = 1, IsRequired = true)]
    public string Name { get; private set; }

    [DataMember(Name = "label", Order = 2, EmitDefaultValue = false)]
    public LocalizedText[] Label { get; private set; }

    /// <summary><c>dropdown</c>, <c>checkbox</c>, <c>slider</c> or <c>none</c> (a section title).</summary>
    [DataMember(Name = "type", Order = 3, IsRequired = true)]
    public string Type { get; private set; }

    [DataMember(Name = "value", Order = 4, IsRequired = true)]
    public string Value { get; private set; }

    [DataMember(Name = "default", Order = 5, IsRequired = true)]
    public string DefaultValue { get; private set; }

    [DataMember(Name = "values", Order = 6, IsRequired = true)]
    public ThemeOptionValue[] Values { get; private set; }

    /// <summary>appearance, grid, animations, performance, compatibility, sections or extra.</summary>
    [DataMember(Name = "group", Order = 7, EmitDefaultValue = false)]
    public string? Group { get; set; }
}

/// <summary>What the signed release list offers this device for a theme.</summary>
[DataContract]
public sealed class ThemeChannel
{
    public const string Stable = "stable";
    public const string Early = "early";

    /// <summary><see cref="Stable"/> or <see cref="Early"/>.</summary>
    [DataMember(Name = "current", Order = 1, IsRequired = true)]
    public string Current { get; set; } = Stable;

    [DataMember(Name = "stable_version", Order = 2, EmitDefaultValue = false)]
    public string? StableVersion { get; set; }

    [DataMember(Name = "early_version", Order = 3, EmitDefaultValue = false)]
    public string? EarlyVersion { get; set; }

    /// <summary>none, install, update, return (to an older stable build) or needs_panel.</summary>
    [DataMember(Name = "action", Order = 4, IsRequired = true)]
    public string Action { get; set; } = "none";

    [DataMember(Name = "version", Order = 5, EmitDefaultValue = false)]
    public string? Version { get; set; }

    /// <summary>The offered build needs a linked account that includes Early.</summary>
    [DataMember(Name = "needs_access", Order = 6, EmitDefaultValue = false)]
    public bool NeedsAccess { get; set; }

    /// <summary>Why the installed early build may not be on: no_access, relink or unlinked.</summary>
    [DataMember(Name = "hold", Order = 7, EmitDefaultValue = false)]
    public string? Hold { get; set; }

    /// <summary>The early build this person may install again without access to the newer ones.</summary>
    [DataMember(Name = "kept_version", Order = 8, EmitDefaultValue = false)]
    public string? KeptVersion { get; set; }
}

/// <summary>What the person has to see to link this device from their phone. The secret half stays in the companion.</summary>
[DataContract]
public sealed class ThemesLink
{
    [DataMember(Name = "user_code", Order = 1, IsRequired = true)]
    public string UserCode { get; set; } = string.Empty;

    /// <summary>Rows of the QR code, quiet zone included: 1 is dark.</summary>
    [DataMember(Name = "qr", Order = 2, IsRequired = true)]
    public string[] Qr { get; set; } = new string[0];

    [DataMember(Name = "expires_in", Order = 3, IsRequired = true)]
    public int ExpiresIn { get; set; }

    [DataMember(Name = "interval", Order = 4, IsRequired = true)]
    public int Interval { get; set; }

    /// <summary>What the QR code says, to open it on this device or type its address by hand.</summary>
    [DataMember(Name = "url", Order = 5, EmitDefaultValue = false)]
    public string? Url { get; set; }
}

/// <summary>Why this device stopped waiting for the phone, as Connect knows it.</summary>
public static class ThemesLinkEnd
{
    public const string Cancelled = "cancelled";

    /// <summary>The screen went away with nobody closing it.</summary>
    public const string Gone = "gone";

    public const string Expired = "expired";

    public const string Failed = "failed";

    public static bool Known(string? reason) => reason is Cancelled or Gone or Expired or Failed;
}

/// <summary>For reports: how the signed release list is doing on this device.</summary>
[DataContract]
public sealed class ThemesReleases
{
    [DataMember(Name = "revision", Order = 1, EmitDefaultValue = false)]
    public int? Revision { get; set; }

    [DataMember(Name = "read_seconds_ago", Order = 2, EmitDefaultValue = false)]
    public int? ReadSecondsAgo { get; set; }

    [DataMember(Name = "failure", Order = 3, EmitDefaultValue = false)]
    public string? Failure { get; set; }

    /// <summary>Only in reports.</summary>
    [DataMember(Name = "access", Order = 4, EmitDefaultValue = false)]
    public ThemesAccess[]? Access { get; set; }
}

/// <summary>For reports: the channel, the build and what Connect last answered about a theme.</summary>
[DataContract]
public sealed class ThemesAccess
{
    [DataMember(Name = "theme", Order = 1, IsRequired = true)]
    public string Theme { get; set; } = string.Empty;

    [DataMember(Name = "chosen", Order = 2, EmitDefaultValue = false)]
    public string? Chosen { get; set; }

    [DataMember(Name = "installed", Order = 3, EmitDefaultValue = false)]
    public string? Installed { get; set; }

    /// <summary>granted, no_access, relink or unlinked.</summary>
    [DataMember(Name = "access", Order = 4, EmitDefaultValue = false)]
    public string? Access { get; set; }

    [DataMember(Name = "confirmed", Order = 5, EmitDefaultValue = false)]
    public string? Confirmed { get; set; }

    [DataMember(Name = "changed", Order = 6, EmitDefaultValue = false)]
    public string? Changed { get; set; }

    [DataMember(Name = "reference", Order = 7, EmitDefaultValue = false)]
    public string? Reference { get; set; }

    /// <summary>keeps, while_linked or stops.</summary>
    [DataMember(Name = "keeps", Order = 8, EmitDefaultValue = false)]
    public string? Keeps { get; set; }

    [DataMember(Name = "kept_version", Order = 9, EmitDefaultValue = false)]
    public string? KeptVersion { get; set; }

    [DataMember(Name = "lost", Order = 10, EmitDefaultValue = false)]
    public string[]? Lost { get; set; }
}

[DataContract]
public sealed class ThemeEntry
{
    // Companion only: CatalogId can also come from a catalog name match without an installed marker.
    public string? OfficialId { get; set; }

    [DataMember(Name = "catalog_id", Order = 1, EmitDefaultValue = false)]
    public string? CatalogId { get; set; }

    [DataMember(Name = "name", Order = 2, IsRequired = true)]
    public string Name { get; set; } = string.Empty;

    [DataMember(Name = "display_name", Order = 3, EmitDefaultValue = false)]
    public LocalizedText[]? DisplayName { get; set; }

    [DataMember(Name = "description", Order = 4, EmitDefaultValue = false)]
    public LocalizedText[]? Description { get; set; }

    [DataMember(Name = "installed_version", Order = 5, EmitDefaultValue = false)]
    public string? InstalledVersion { get; set; }

    [DataMember(Name = "published_version", Order = 6, EmitDefaultValue = false)]
    public string? PublishedVersion { get; set; }

    [DataMember(Name = "enabled", Order = 7)]
    public bool Enabled { get; set; }

    [DataMember(Name = "broken", Order = 8, EmitDefaultValue = false)]
    public string? Broken { get; set; }

    [DataMember(Name = "pages_expected", Order = 9)]
    public int PagesExpected { get; set; }

    [DataMember(Name = "pages_applied", Order = 10)]
    public int PagesApplied { get; set; }

    [DataMember(Name = "runtime_expected", Order = 11)]
    public bool RuntimeExpected { get; set; }

    [DataMember(Name = "runtime_mounted", Order = 12)]
    public bool RuntimeMounted { get; set; }

    [DataMember(Name = "options", Order = 13, EmitDefaultValue = false)]
    public ThemeOption[]? Options { get; set; }

    /// <summary>Newest early version published in <c>early.json</c>, when the theme has one.</summary>
    [DataMember(Name = "early_version", Order = 14, EmitDefaultValue = false)]
    public string? EarlyVersion { get; set; }

    /// <summary>An on-screen keyboard theme: listed apart, and never counted against a Home theme's runtime.</summary>
    [DataMember(Name = "keyboard", Order = 15, EmitDefaultValue = false)]
    public bool Keyboard { get; set; }

    /// <summary>Set when the signed release list covers this theme: what to install then comes from here.</summary>
    [DataMember(Name = "channel", Order = 16, EmitDefaultValue = false)]
    public ThemeChannel? Channel { get; set; }

    public bool Installed => InstalledVersion is not null;

    public bool UpdateAvailable => Channel is not null
        ? Channel.Action == "update"
        : InstalledVersion is not null && PublishedVersion is not null && Broken is null && CompareVersions(PublishedVersion, InstalledVersion) > 0;

    /// <summary>Going back to stable means installing an older version, so it is asked first.</summary>
    public bool NewerThanStable =>
        InstalledVersion is not null && Channel?.StableVersion is not null && CompareVersions(InstalledVersion, Channel.StableVersion) > 0;

    /// <summary>Applied means every targeted Steam page read back complete and the runtime mounted.</summary>
    public bool Applied =>
        Enabled && PagesExpected > 0 && PagesApplied == PagesExpected && (!RuntimeExpected || RuntimeMounted);

    private static int CompareVersions(string left, string right)
    {
        var a = left.Split('.');
        var b = right.Split('.');
        for (var index = 0; index < 3 && index < a.Length && index < b.Length; index++)
        {
            if (int.TryParse(a[index], out var x) && int.TryParse(b[index], out var y) && x != y)
            {
                return x.CompareTo(y);
            }
        }

        return 0;
    }
}

[DataContract]
public sealed class ThemesResponse
{
    [DataMember(Name = "usage_analytics", Order = 15, EmitDefaultValue = false)]
    public bool? UsageAnalytics { get; set; }

    [DataMember(Name = "pending_usage_analytics", Order = 16, EmitDefaultValue = false)]
    public bool? PendingUsageAnalytics { get; set; }

    /// <summary>This device is linked with a Patreon account.</summary>
    [DataMember(Name = "linked", Order = 17, EmitDefaultValue = false)]
    public bool Linked { get; set; }

    [DataMember(Name = "link", Order = 18, EmitDefaultValue = false)]
    public ThemesLink? Link { get; set; }

    [DataMember(Name = "link_approved", Order = 19, EmitDefaultValue = false)]
    public bool LinkApproved { get; set; }

    /// <summary>granted, none, relink or unverified.</summary>
    [DataMember(Name = "access", Order = 20, EmitDefaultValue = false)]
    public string? Access { get; set; }

    /// <summary>Seconds to wait before asking again, when the refusal is only a pause.</summary>
    [DataMember(Name = "retry_after", Order = 21, EmitDefaultValue = false)]
    public int? RetryAfter { get; set; }

    [DataMember(Name = "releases", Order = 22, EmitDefaultValue = false)]
    public ThemesReleases? Releases { get; set; }

    [IgnoreDataMember]
    public bool ReadbackTimedOut { get; set; }

    [IgnoreDataMember]
    public bool HostPresent { get; set; }

    [DataMember(Name = "status", Order = 1, IsRequired = true)]
    public ThemesResponseStatus Status { get; set; }

    [DataMember(Name = "error_code", Order = 2, EmitDefaultValue = false)]
    public string? ErrorCode { get; set; }

    [DataMember(Name = "connection", Order = 3, IsRequired = true)]
    public ThemesConnection Connection { get; set; }

    [DataMember(Name = "catalog_error", Order = 4, EmitDefaultValue = false)]
    public string? CatalogError { get; set; }

    [DataMember(Name = "themes", Order = 5, IsRequired = true)]
    public ThemeEntry[] Themes { get; set; } = new ThemeEntry[0];

    [DataMember(Name = "runtime_errors", Order = 6, EmitDefaultValue = false)]
    public string[]? RuntimeErrors { get; set; }

    /// <summary>Steam runs a game behind its UI; the widget then offers Steam's Home.</summary>
    [DataMember(Name = "game_running", Order = 7, EmitDefaultValue = false)]
    public bool GameRunning { get; set; }

    /// <summary>"webpack" (stable Steam), "vite" (Steam client beta) or "unknown".</summary>
    [DataMember(Name = "steam_bundler", Order = 8, EmitDefaultValue = false)]
    public string? SteamBundler { get; set; }

    [DataMember(Name = "steam_clstamp", Order = 9, EmitDefaultValue = false)]
    public string? SteamClstamp { get; set; }

    [DataMember(Name = "class_map_stable_clstamp", Order = 10, EmitDefaultValue = false)]
    public string? ClassMapStableClstamp { get; set; }

    [DataMember(Name = "class_map_beta_clstamp", Order = 11, EmitDefaultValue = false)]
    public string? ClassMapBetaClstamp { get; set; }

    /// <summary>Hashed Steam class tokens sampled from the pages, and how many of them the class map knows.</summary>
    [DataMember(Name = "steam_classes_seen", Order = 12, EmitDefaultValue = false)]
    public int SteamClassesSeen { get; set; }

    [DataMember(Name = "steam_classes_known", Order = 13, EmitDefaultValue = false)]
    public int SteamClassesKnown { get; set; }

    /// <summary>False when most sampled Steam classes are unknown to the map: Steam changed them and the map is stale.</summary>
    [DataMember(Name = "class_map_covers_steam", Order = 14)]
    public bool ClassMapCoversSteam { get; set; } = true;

    [OnDeserializing]
    private void DefaultsBeforeRead(StreamingContext context) => ClassMapCoversSteam = true;

    internal void Validate()
    {
        var valid = (Status == ThemesResponseStatus.Ok) == (ErrorCode is null)
            && Themes is not null
            && Themes.All(theme => !string.IsNullOrWhiteSpace(theme.Name))
            && Themes.Select(theme => theme.Name).Distinct().Count() == Themes.Length;
        if (!valid)
        {
            throw new InvalidDataException("Themes response is invalid.");
        }
    }
}

public static class ThemesWireCodec
{
    public const int MaximumRequestLength = 1024;
    public const int MaximumResponseLength = 512 * 1024;

    private static readonly DataContractJsonSerializer RequestSerializer = new(typeof(ThemesRequest));
    private static readonly DataContractJsonSerializer ResponseSerializer = new(typeof(ThemesResponse));

    public static string SerializeRequest(ThemesRequest request)
    {
        request.Validate();
        return Write(RequestSerializer, request);
    }

    public static ThemesRequest DeserializeRequest(string payload)
    {
        var request = Read(RequestSerializer, payload) as ThemesRequest
            ?? throw new InvalidDataException("Payload did not contain a themes request.");
        request.Validate();
        return request;
    }

    public static string SerializeResponse(ThemesResponse response)
    {
        response.Validate();
        return Write(ResponseSerializer, response);
    }

    public static ThemesResponse DeserializeResponse(string payload)
    {
        var response = Read(ResponseSerializer, payload) as ThemesResponse
            ?? throw new InvalidDataException("Payload did not contain a themes response.");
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
        if (string.IsNullOrWhiteSpace(payload))
        {
            throw new System.ArgumentException("Payload must not be empty.", nameof(payload));
        }

        using var stream = new MemoryStream(Encoding.UTF8.GetBytes(payload));
        return serializer.ReadObject(stream);
    }
}
