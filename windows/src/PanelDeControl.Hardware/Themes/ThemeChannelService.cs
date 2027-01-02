using System.Net.Http;

namespace PanelDeControl.Hardware.Themes;

/// <param name="Hold">Why the installed early build may not be on: no_access, relink or unlinked.</param>
/// <param name="Kept">The early build this person may install again without access to the newer ones.</param>
public sealed record ThemeChannelState(string? Stable, string? Early, ReleaseOffer Offer, string? Hold, string? Kept);

/// <summary>From memory and settings alone; never the session or anything about the account.</summary>
public sealed record ThemeChannelDiagnostics(int? Revision, int? ReadSecondsAgo, string? Failure, bool Linked);

public sealed record ThemeAccessDiagnostics(string ThemeId, string? Chosen, string? Installed, ThemeAccessEntry? Answer, ThemeKeep? Keep);

/// <summary>Stable and Early for each theme: what this device should be offered, and downloading it from where it is kept.</summary>
public sealed class ThemeChannelService
{
    private static readonly TimeSpan Freshness = TimeSpan.FromMinutes(15);
    // Connect looks at each charge every day, so asking more often tells nothing new.
    private static readonly TimeSpan Review = TimeSpan.FromHours(6);
    private static readonly TimeSpan Retry = TimeSpan.FromMinutes(1);

    private readonly IThemeCatalogSource pages;
    private readonly IConnectClient connect;
    private readonly ChannelChoices choices;
    private readonly NewestReleaseList newest;
    private readonly ThemeAccessRecord record;
    private readonly ThemeKeeps keeps;
    private readonly Func<string?> panelVersion;
    private readonly Func<string?> deviceName;
    private readonly TimeProvider clock;
    private readonly SemaphoreSlim refreshing = new(1, 1);
    private DateTimeOffset? askedAt;
    private DateTimeOffset? readAt;
    private string? failure;
    private ConnectLinkCode? link;
    private long linkStarted;
    private int linkChecks;

    public ThemeChannelService(
        IThemeCatalogSource pages,
        IConnectClient connect,
        ChannelChoices choices,
        NewestReleaseList newest,
        ThemeAccessRecord record,
        ThemeKeeps keeps,
        Func<string?> panelVersion,
        Func<string?> deviceName,
        TimeProvider? clock = null)
    {
        this.pages = pages;
        this.connect = connect;
        this.choices = choices;
        this.newest = newest;
        this.record = record;
        this.keeps = keeps;
        this.panelVersion = panelVersion;
        this.deviceName = deviceName;
        this.clock = clock ?? TimeProvider.System;
    }

    public bool Linked => connect.Linked;

    public ThemeChannelDiagnostics Diagnostics => new(
        newest.Known?.Revision,
        readAt is { } read ? (int)Math.Max(0, (clock.GetUtcNow() - read).TotalSeconds) : null,
        failure,
        connect.Linked);

    /// <summary>For reports: from memory and settings alone, and never the session or anything about the account.</summary>
    public IReadOnlyList<ThemeAccessDiagnostics> AccessDiagnostics(Func<string, string?> installedVersion)
    {
        var answers = record.Read();
        var kept = keeps.Read();
        return Themes
            .Select(product => new ThemeAccessDiagnostics(
                product.Id, choices.Get(product.Id), installedVersion(product.CssLoaderName!), answers.GetValueOrDefault(product.Id), kept.GetValueOrDefault(product.Id)))
            .ToArray();
    }

    /// <summary>Until a first signed list is seen, Panel keeps working from the stable catalog alone.</summary>
    public async Task RefreshAsync(bool force, CancellationToken cancellationToken)
    {
        if (!await refreshing.WaitAsync(force ? Timeout.InfiniteTimeSpan : TimeSpan.Zero, cancellationToken).ConfigureAwait(false))
        {
            return;
        }

        try
        {
            if (!force && askedAt is { } asked && clock.GetUtcNow() - asked < (failure is null ? Freshness : Retry))
            {
                return;
            }

            await FetchAsync(cancellationToken).ConfigureAwait(false);
            await connect.ClosePendingAsync(cancellationToken).ConfigureAwait(false);
        }
        catch (Exception exception) when (IsUnavailable(exception))
        {
            cancellationToken.ThrowIfCancellationRequested();
            CompanionLog.Write("themes.releases", exception is FormatException ? exception.Message : exception.GetType().Name);
        }
        finally
        {
            refreshing.Release();
        }
    }

    /// <summary>The signed list decides for the themes it names; the others keep coming from the catalog and the early list.</summary>
    public ReleaseProduct? Theme(string themeId) => ThemeIn(newest.Known, themeId);

    /// <summary>Every theme the signed list names, also the ones no catalog has.</summary>
    public IReadOnlyList<ReleaseProduct> Themes =>
        (newest.Known?.Products.Keys ?? Enumerable.Empty<string>()).Select(Theme).OfType<ReleaseProduct>().ToArray();

    /// <summary>Also true while it cannot be known, so nothing the signed list names is installed without it.</summary>
    public bool Lists(string themeId) => !newest.Readable || Theme(themeId) is not null;

    /// <summary>Whoever came to early before there were channels stays in it once that build is the stable one.</summary>
    public void KeepChannels(Func<string, string?> installedVersion)
    {
        foreach (var product in Themes)
        {
            if (!product.Channels.ContainsKey(ReleaseChannels.Stable)
                || choices.Get(product.Id) is not null
                || ReleaseChannels.Current(product, null, installedVersion(product.CssLoaderName!)) != ReleaseChannels.Early)
            {
                continue;
            }

            try
            {
                choices.Set(product.Id, ReleaseChannels.Early);
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
            {
                CompanionLog.Write("themes.channel_keep", exception.GetType().Name);
            }
        }
    }

    public ThemeChannelState Describe(ReleaseProduct product, string? installed) => new(
        product.Channels.GetValueOrDefault(ReleaseChannels.Stable),
        product.Channels.GetValueOrDefault(ReleaseChannels.Early),
        ReleaseChannels.Resolve(product, choices.Get(product.Id), installed, PanelMeets),
        // With a stable version to go back to there is nothing to turn off.
        product.Channels.ContainsKey(ReleaseChannels.Stable) ? null : keeps.Hold(product.Id, installed, connect.Unlinked),
        Kept(product) is { } kept && (connect.Linked || keeps.HasCopy(product.Id, kept)) ? kept : null);

    /// <summary>Asks about the early builds that have no stable one to go back to.</summary>
    public async Task ReviewAsync(Func<string, string?> installedVersion, CancellationToken cancellationToken, bool now = false)
    {
        if (connect.Unlinked)
        {
            keeps.Unlinked();
            return;
        }

        foreach (var product in Themes)
        {
            if (product.Channels.ContainsKey(ReleaseChannels.Stable) || installedVersion(product.CssLoaderName!) is null || !(now || keeps.Due(product.Id, Review)))
            {
                continue;
            }

            try
            {
                await AccessAsync(product.Id, cancellationToken).ConfigureAwait(false);
            }
            catch (ConnectException refusal)
            {
                CompanionLog.Write("connect.review", refusal.Code);
                return;
            }
        }
    }

    /// <summary>Decided from what is published right now, never from what was known.</summary>
    public async Task<(ThemeRelease Release, bool Early)> OfferedAsync(
        string themeId,
        string version,
        Func<string, string?> installedVersion,
        CancellationToken cancellationToken)
    {
        ReleaseList published;
        try
        {
            published = await FetchAsync(cancellationToken).ConfigureAwait(false);
        }
        catch (Exception exception) when (IsUnavailable(exception))
        {
            cancellationToken.ThrowIfCancellationRequested();
            // The list was signed by us and the copy is checked against it, so this one needs no connection.
            if (exception is not FormatException && Theme(themeId) is { } known && Kept(known) == version && CopyOf(known, version) is not null)
            {
                return KeptRelease(known, version);
            }

            throw new ThemeInstallException(exception is FormatException ? "catalog_invalid" : "catalog_unavailable", "Release list is unavailable");
        }

        var product = ThemeIn(published, themeId) ?? throw new ThemeInstallException("unknown_theme", "Theme is not in the release list");
        var offer = Describe(product, installedVersion(product.CssLoaderName!)).Offer;
        if (Kept(product) == version && offer.Build?.Version != version)
        {
            // Theirs already: neither the channel nor what is new has a say.
            return KeptRelease(product, version);
        }

        if (offer.Action == ReleaseOffer.NeedsPanel)
        {
            throw new ThemeInstallException("incompatible_panel", "Theme needs a newer Panel");
        }

        if (!offer.Installable || offer.Build!.Version != version)
        {
            throw new ThemeInstallException("publication_changed", "The offered version changed after confirmation");
        }

        return (Release(product, offer.Build), !offer.Build.IsPublic);
    }

    private (ThemeRelease Release, bool Early) KeptRelease(ReleaseProduct product, string version)
    {
        var build = product.Builds[version];
        return PanelMeets(build.MinimumPanel) ? (Release(product, build), true) : throw new ThemeInstallException("incompatible_panel", "Theme needs a newer Panel");
    }

    public Task<byte[]> DownloadAsync(ThemeRelease release, bool early, CancellationToken cancellationToken) =>
        early ? ConnectedAsync(release, cancellationToken) : pages.ArtifactAsync(release, cancellationToken);

    private async Task<byte[]> ConnectedAsync(ThemeRelease release, CancellationToken cancellationToken)
    {
        var kept = Theme(release.CatalogId) is { } product && Kept(product) == release.Version;
        if (kept && keeps.Copy(release.CatalogId, release.Version, release.Artifact.Size, release.Artifact.Sha256) is { } copy)
        {
            return copy;
        }

        var archive = await NotedAsync(
            release.CatalogId,
            answered => connect.DownloadAsync(
                release.CatalogId,
                release.Version,
                ReleaseList.ThemePlatform,
                new ReleaseArtifact(release.Artifact.Size, release.Artifact.Sha256, null),
                cancellationToken,
                answered),
            _ => kept ? "kept" : "granted").ConfigureAwait(false);
        keeps.Delivered(release.CatalogId, release.Version, archive);
        return archive;
    }

    private string? Kept(ReleaseProduct product) =>
        keeps.Version(product.Id) is { } version && product.Builds.TryGetValue(version, out var build) && !build.IsPublic ? version : null;

    private byte[]? CopyOf(ReleaseProduct product, string version)
    {
        var artifact = product.Builds[version].Artifacts[ReleaseList.ThemePlatform];
        return keeps.Copy(product.Id, version, artifact.Size, artifact.Sha256);
    }

    public bool Accepts(string themeId, long size, string sha256) => newest.Readable && (Theme(themeId) is not { } product
        || product.Builds.Values.Select(build => build.Artifacts[ReleaseList.ThemePlatform]).Any(artifact => artifact.Size == size && artifact.Sha256 == sha256));

    public void Choose(string themeId, string channel)
    {
        if (Theme(themeId)?.Channels.ContainsKey(channel) != true)
        {
            throw new ThemeInstallException("unknown_theme", "Theme does not have that channel");
        }

        choices.Set(themeId, channel);
        CompanionLog.Write("themes.channel", $"{themeId} {channel}");
    }

    public async Task<string> AccessAsync(string themeId, CancellationToken cancellationToken)
    {
        var answer = await NotedAsync(themeId, answered => connect.AccessAsync(themeId, cancellationToken, answered), answer => answer.Access).ConfigureAwait(false);
        keeps.Note(themeId, answer);
        return answer.Access;
    }

    /// <summary>The secret half of the code stays here; the screen only gets what the person has to see.</summary>
    public async Task<ConnectLinkCode> StartLinkAsync(CancellationToken cancellationToken)
    {
        var started = await connect.StartLinkAsync(deviceName() ?? "Panel de Control (Windows)", cancellationToken).ConfigureAwait(false);
        linkStarted = clock.GetTimestamp();
        Volatile.Write(ref linkChecks, 0);
        Volatile.Write(ref link, started);
        return started;
    }

    public async Task<bool> FinishLinkAsync(CancellationToken cancellationToken)
    {
        var current = Volatile.Read(ref link) ?? throw new ConnectException("expired");
        Interlocked.Increment(ref linkChecks);
        var done = await connect.FinishLinkAsync(current, () => ReferenceEquals(Volatile.Read(ref link), current), cancellationToken).ConfigureAwait(false);
        if (done)
        {
            Interlocked.CompareExchange(ref link, null, current);
        }

        return done;
    }

    /// <summary>How the wait ended, for the log, the first time it is told. Nobody waits for Connect to hear it.</summary>
    public string? CancelLink(string reason)
    {
        if (Interlocked.Exchange(ref link, null) is not { } ended)
        {
            return null;
        }

        _ = connect.EndLinkAsync(ended, reason);
        return $"{reason} after {(int)clock.GetElapsedTime(linkStarted).TotalSeconds} s, {Volatile.Read(ref linkChecks)} checks";
    }

    public async Task UnlinkAsync(Func<string, string?> installedVersion, CancellationToken cancellationToken)
    {
        // The month may have been completed since the last answer, and nobody can ask afterwards.
        await ReviewAsync(installedVersion, cancellationToken, now: true).ConfigureAwait(false);
        await connect.UnlinkAsync(cancellationToken).ConfigureAwait(false);
        record.Unlinked();
        keeps.Unlinked();
    }

    private async Task<T> NotedAsync<T>(string themeId, Func<Action<string?>, Task<T>> ask, Func<T, string> meaning)
    {
        string? reference = null;
        try
        {
            var answer = await ask(found => reference = found).ConfigureAwait(false);
            record.Note(themeId, meaning(answer), reference);
            return answer;
        }
        catch (ConnectException refusal)
        {
            record.Note(themeId, refusal.Code, refusal.Reference);
            if (refusal.Code == "unlinked")
            {
                keeps.Unlinked();
            }

            throw;
        }
    }

    private static ReleaseProduct? ThemeIn(ReleaseList? list, string themeId) =>
        list?.Products.GetValueOrDefault(themeId) is { Kind: "theme" } product
        && product.Builds.Values.All(build => build.Artifacts.ContainsKey(ReleaseList.ThemePlatform))
            ? product
            : null;

    private static ThemeRelease Release(ReleaseProduct product, ReleaseBuild build)
    {
        var artifact = build.Artifacts[ReleaseList.ThemePlatform];
        return new ThemeRelease(
            product.Id,
            product.CssLoaderName!,
            build.Version,
            product.DisplayName,
            product.Description,
            product.Author,
            new ThemeArtifact(artifact.Url ?? ThemeCatalog.ReleasesUrl, artifact.Size, artifact.Sha256),
            product.ExclusiveGroup);
    }

    private static bool IsUnavailable(Exception exception) =>
        exception is HttpRequestException or OperationCanceledException or FormatException or InvalidDataException or IOException or UnauthorizedAccessException;

    // Packages built outside a release carry 0.1.0: they have no published version to compare.
    private bool PanelMeets(string minimum)
    {
        if (panelVersion() is not { } version)
        {
            return false;
        }

        var running = string.Join('.', version.Split('.').Take(3));
        return running == "0.1.0" || (ReleaseList.IsVersion(running) && ReleaseList.CompareVersions(running, minimum) >= 0);
    }

    private async Task<ReleaseList> FetchAsync(CancellationToken cancellationToken)
    {
        askedAt = clock.GetUtcNow();
        try
        {
            var known = newest.Offer(await pages.ReleasesAsync(cancellationToken).ConfigureAwait(false));
            readAt = clock.GetUtcNow();
            failure = null;
            return known;
        }
        catch (Exception exception) when (IsUnavailable(exception))
        {
            failure = exception is FormatException ? exception.Message : "offline";
            throw;
        }
    }
}
