using PanelDeControl.Core.Themes;

namespace PanelDeControl.Hardware.Themes;

public static class ThemesResponseBuilder
{
    public static ThemesResponse Build(
        ThemeCatalogState catalog,
        ThemeLibrarySnapshot library,
        IReadOnlyList<ThemeSetting> settings,
        ThemeEngineStatus engine,
        ThemesResponseStatus status = ThemesResponseStatus.Ok,
        string? errorCode = null,
        ThemeChannelService? channels = null,
        bool report = false)
    {
        var entries = new List<ThemeEntry>();
        var listed = channels?.Themes ?? Array.Empty<ReleaseProduct>();
        var names = catalog.Releases.Select(release => release.CssLoaderName)
            .Concat(catalog.Early.Select(release => release.CssLoaderName))
            .Concat(listed.Select(product => product.CssLoaderName!))
            .Concat(library.Themes.Select(theme => theme.Name))
            .Concat(library.Broken.Select(broken => broken.FolderName))
            .Distinct(StringComparer.Ordinal);
        foreach (var name in names)
        {
            var release = catalog.Releases.FirstOrDefault(candidate => candidate.CssLoaderName == name);
            var early = catalog.Early.FirstOrDefault(candidate => candidate.CssLoaderName == name);
            var product = listed.FirstOrDefault(candidate => candidate.CssLoaderName == name);

            var theme = library.Themes.FirstOrDefault(candidate => candidate.Name == name);
            var broken = library.Broken.FirstOrDefault(candidate => candidate.FolderName == name);
            var setting = settings.FirstOrDefault(candidate => candidate.Name == name);
            var enabled = theme is not null && setting?.Enabled == true;
            var application = enabled && engine.Themes.TryGetValue(name, out var applied) ? applied : null;
            var catalogId = theme?.Marker?.CatalogIdentity ?? release?.CatalogId ?? early?.CatalogId ?? product?.Id;
            var channel = Channel(channels, catalogId, name, theme?.Manifest.Version);
            entries.Add(new ThemeEntry
            {
                CatalogId = catalogId,
                OfficialId = theme?.Marker?.CatalogIdentity,
                Name = name,
                DisplayName = release is not null
                    ? Texts(release.DisplayName)
                    : early is not null ? Texts(early.DisplayName)
                    : product is not null ? Texts(product.DisplayName)
                    : theme is not null ? new[] { new LocalizedText("en", theme.Manifest.DisplayName) } : null,
                Description = release is not null ? Texts(release.Description) : early is not null ? Texts(early.Description)
                    : product is not null ? Texts(product.Description) : null,
                EarlyVersion = channel is null ? early?.Version : null,
                Keyboard = ThemeKinds.IsKeyboard(theme, release?.ExclusiveGroup ?? product?.ExclusiveGroup),

                InstalledVersion = theme?.Manifest.Version,
                PublishedVersion = channel is null ? release?.Version : channel.Current == ThemeChannel.Early ? channel.EarlyVersion ?? channel.StableVersion : channel.StableVersion,
                Channel = channel,
                Enabled = enabled,
                Broken = broken?.Reason,
                PagesExpected = application?.PagesExpected ?? 0,
                PagesApplied = application?.PagesApplied ?? 0,
                RuntimeExpected = application?.RuntimeExpected ?? false,
                RuntimeMounted = application?.RuntimeMounted ?? false,
                Options = theme is null ? null : Options(theme, setting).ToArray(),
            });
        }

        var diagnostics = channels?.Diagnostics;
        return new ThemesResponse
        {
            Status = status,
            ErrorCode = errorCode,
            Connection = engine.Connection switch
            {
                SteamThemeConnection.SteamNotInstalled => ThemesConnection.SteamNotInstalled,
                SteamThemeConnection.DebuggingOff => ThemesConnection.DebuggingOff,
                SteamThemeConnection.SteamNotRunning => ThemesConnection.SteamNotRunning,
                SteamThemeConnection.RestartRequired => ThemesConnection.RestartRequired,
                SteamThemeConnection.WaitingForBigPicture => ThemesConnection.WaitingForBigPicture,
                _ => ThemesConnection.Connected,
            },
            CatalogError = catalog.ErrorCode,
            Themes = entries.ToArray(),
            RuntimeErrors = engine.Host.Errors.Count == 0 ? null : engine.Host.Errors.ToArray(),
            GameRunning = engine.Host.GameRunning,
            HostPresent = engine.Host.Present,
            SteamBundler = engine.Build.Bundler,
            SteamClstamp = engine.Build.Clstamp,
            ClassMapStableClstamp = engine.Build.MapStableClstamp,
            ClassMapBetaClstamp = engine.Build.MapBetaClstamp,
            SteamClassesSeen = engine.Coverage.Seen,
            SteamClassesKnown = engine.Coverage.Known,
            ClassMapCoversSteam = engine.Coverage.CoversSteam,
            Linked = diagnostics?.Linked ?? false,
            Releases = diagnostics is null ? null : new ThemesReleases
            {
                Revision = diagnostics.Revision,
                ReadSecondsAgo = diagnostics.ReadSecondsAgo,
                Failure = diagnostics.Failure,
                Access = report ? Access(channels!, library) : null,
            },
        };
    }

    private static ThemesAccess[] Access(ThemeChannelService channels, ThemeLibrarySnapshot library) => channels
        .AccessDiagnostics(name => library.Themes.FirstOrDefault(theme => theme.Name == name)?.Manifest.Version)
        .Select(theme => new ThemesAccess
        {
            Theme = theme.ThemeId,
            Chosen = theme.Chosen,
            Installed = theme.Installed,
            Access = theme.Answer?.Access,
            Confirmed = theme.Answer?.Confirmed,
            Changed = theme.Answer?.Changed,
            Reference = theme.Answer?.Reference,
            Keeps = theme.Keep?.Installed,
            KeptVersion = theme.Keep?.Version,
            Lost = theme.Keep?.Lost is { Length: > 0 } lost ? lost : null,
        })
        .ToArray();

    private static ThemeChannel? Channel(ThemeChannelService? channels, string? catalogId, string name, string? installed)
    {
        if (channels is null || catalogId is null || channels.Theme(catalogId) is not { } product || product.CssLoaderName != name)
        {
            return null;
        }

        var state = channels.Describe(product, installed);
        return new ThemeChannel
        {
            Current = state.Offer.Channel,
            StableVersion = state.Stable,
            EarlyVersion = state.Early,
            Action = state.Offer.Action,
            Version = state.Offer.Build?.Version,
            NeedsAccess = state.Offer.Source == "connect",
            Hold = state.Hold,
            KeptVersion = state.Kept,
        };
    }

    private static IEnumerable<ThemeOption> Options(InstalledTheme theme, ThemeSetting? setting)
    {
        var catalogId = theme.Marker?.CatalogIdentity;
        var grouped = theme.Manifest.Patches
            .Select(patch => (patch, group: ThemePatchGroups.GroupOf(patch, catalogId, theme.Marker)))
            .Where(item => item.group is not null)
            .OrderBy(item => ThemePatchGroups.Order.ToList().IndexOf(item.group!));
        foreach (var (patch, group) in grouped)
        {
            ThemeManifestLabels(theme, patch.Name, out var name, out var values);
            var value = patch.Resolve(setting?.Patches.GetValueOrDefault(patch.Name)).Value;
            yield return new ThemeOption(
                patch.Name,
                name.Count > 0 ? name : new[] { new LocalizedText("en", patch.Name) },
                patch.Type.ToString().ToLowerInvariant(),
                value,
                patch.DefaultValue,
                patch.Options.Select(option => new ThemeOptionValue(
                    option.Value,
                    values.TryGetValue(option.Value, out var label) ? label : Array.Empty<LocalizedText>())).ToArray())
            {
                Group = group,
            };
        }
    }

    private static void ThemeManifestLabels(
        InstalledTheme theme,
        string patch,
        out IReadOnlyList<LocalizedText> name,
        out IReadOnlyDictionary<string, IReadOnlyList<LocalizedText>> values)
    {
        if (theme.Marker?.Labels.TryGetValue(patch, out var label) == true)
        {
            name = Texts(label.Name);
            values = label.Values.ToDictionary(pair => pair.Key, pair => (IReadOnlyList<LocalizedText>)Texts(pair.Value), StringComparer.Ordinal);
            return;
        }

        name = Array.Empty<LocalizedText>();
        values = new Dictionary<string, IReadOnlyList<LocalizedText>>();
    }

    private static LocalizedText[] Texts(IReadOnlyDictionary<string, string> text) =>
        text.Select(pair => new LocalizedText(pair.Key, pair.Value)).ToArray();
}
