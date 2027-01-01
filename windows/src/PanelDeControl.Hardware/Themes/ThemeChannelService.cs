using System.Net.Http;

namespace PanelDeControl.Hardware.Themes;

public sealed record ThemeChannelState(string? Stable, string? Early, ReleaseOffer Offer);

/// <summary>From memory and settings alone; never the session or anything about the account.</summary>
public sealed record ThemeChannelDiagnostics(int? Revision, int? ReadSecondsAgo, string? Failure, bool Linked);

public sealed record ThemeAccessDiagnostics(string ThemeId, string? Chosen, string? Installed, ThemeAccessEntry? Answer);

/// <summary>Stable and Early for each theme: what this device should be offered, and downloading it from where it is kept.</summary>
public sealed class ThemeChannelService
{
    private static readonly TimeSpan Freshness = TimeSpan.FromMinutes(15);
    private static readonly TimeSpan Retry = TimeSpan.FromMinutes(1);

    private readonly IThemeCatalogSource pages;
    private readonly IConnectClient connect;
    private readonly ChannelChoices choices;
    private readonly NewestReleaseList newest;
    private readonly ThemeAccessRecord record;
    private readonly Func<string?> panelVersion;
    private readonly Func<string?> deviceName;
    private readonly TimeProvider clock;
    private readonly SemaphoreSlim refreshing = new(1, 1);
    private DateTimeOffset? askedAt;
    private DateTimeOffset? readAt;
    private string? failure;
    private ConnectLinkCode? link;

    public ThemeChannelService(
        IThemeCatalogSource pages,
        IConnectClient connect,
        ChannelChoices choices,
        NewestReleaseList newest,
        ThemeAccessRecord record,
        Func<string?> panelVersion,
        Func<string?> deviceName,
        TimeProvider? clock = null)
    {
        this.pages = pages;
        this.connect = connect;
        this.choices = choices;
        this.newest = newest;
        this.record = record;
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
        return (newest.Known?.Products.Keys ?? Enumerable.Empty<string>())
            .Select(Theme)
            .OfType<ReleaseProduct>()
            .Select(product => new ThemeAccessDiagnostics(
                product.Id, choices.Get(product.Id), installedVersion(product.CssLoaderName!), answers.GetValueOrDefault(product.Id)))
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

    /// <summary>Also true while it cannot be known, so nothing the signed list names is installed without it.</summary>
    public bool Lists(string themeId) => !newest.Readable || Theme(themeId) is not null;

    /// <summary>Whoever came to early before there were channels stays in it once that build is the stable one.</summary>
    public void KeepChannels(Func<string, string?> installedVersion)
    {
        foreach (var product in (newest.Known?.Products.Keys ?? Enumerable.Empty<string>()).Select(Theme).OfType<ReleaseProduct>())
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
        ReleaseChannels.Resolve(product, choices.Get(product.Id), installed, PanelMeets));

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
            throw new ThemeInstallException(exception is FormatException ? "catalog_invalid" : "catalog_unavailable", "Release list is unavailable");
        }

        var product = ThemeIn(published, themeId) ?? throw new ThemeInstallException("unknown_theme", "Theme is not in the release list");
        var offer = Describe(product, installedVersion(product.CssLoaderName!)).Offer;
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

    public Task<byte[]> DownloadAsync(ThemeRelease release, bool early, CancellationToken cancellationToken) => early
        ? NotedAsync(
            release.CatalogId,
            answered => connect.DownloadAsync(
                release.CatalogId,
                release.Version,
                ReleaseList.ThemePlatform,
                new ReleaseArtifact(release.Artifact.Size, release.Artifact.Sha256, null),
                cancellationToken,
                answered),
            _ => "granted")
        : pages.ArtifactAsync(release, cancellationToken);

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

    public Task<string> AccessAsync(string themeId, CancellationToken cancellationToken) =>
        NotedAsync(themeId, answered => connect.AccessAsync(themeId, cancellationToken, answered), answer => answer);

    /// <summary>The secret half of the code stays here; the screen only gets what the person has to see.</summary>
    public async Task<ConnectLinkCode> StartLinkAsync(CancellationToken cancellationToken)
    {
        var started = await connect.StartLinkAsync(deviceName() ?? "Panel de Control (Windows)", cancellationToken).ConfigureAwait(false);
        Volatile.Write(ref link, started);
        return started;
    }

    public async Task<bool> FinishLinkAsync(CancellationToken cancellationToken)
    {
        var current = Volatile.Read(ref link) ?? throw new ConnectException("expired");
        var done = await connect.FinishLinkAsync(current, () => ReferenceEquals(Volatile.Read(ref link), current), cancellationToken).ConfigureAwait(false);
        if (done)
        {
            Interlocked.CompareExchange(ref link, null, current);
        }

        return done;
    }

    public void CancelLink() => Volatile.Write(ref link, null);

    public async Task UnlinkAsync(CancellationToken cancellationToken)
    {
        await connect.UnlinkAsync(cancellationToken).ConfigureAwait(false);
        record.Unlinked();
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
