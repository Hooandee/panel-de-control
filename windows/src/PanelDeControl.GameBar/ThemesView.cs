using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using PanelDeControl.Core.Themes;
using Windows.ApplicationModel.Resources;
using Windows.ApplicationModel.Resources.Core;
using Windows.Storage;
using Windows.Storage.Pickers;
using Windows.UI.Text;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Automation;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Media;
using Windows.UI.Xaml.Media.Imaging;

namespace PanelDeControl.GameBar;

/// <summary>
/// Temas on Windows: the official catalog, install and update, on/off and every option of the
/// theme, with the state Steam reads back.
/// </summary>
public sealed partial class ThemesView : UserControl
{
    private static readonly ResourceLoader Strings = ResourceLoader.GetForViewIndependentUse();

    private readonly ThemesClient client = new();

    /// <summary>Hides the Game Bar overlay so the browser opened next is not left behind it.</summary>
    public Func<Task>? HideOverlay { get; set; }
    private readonly StackPanel root = new() { Spacing = 10 };
    private readonly TextBlock connectionTitle = new();
    private readonly TextBlock connectionDetail = new();
    private readonly Button connectionAction = new();
    private readonly Border connectionCard;
    private readonly TextBlock classMapWarning = new();
    private readonly StackPanel themeList = new() { Spacing = 10 };
    private readonly TextBlock emptyText = new();
    private readonly Dictionary<string, ThemeCard> cards = new(StringComparer.Ordinal);
    private readonly HashSet<string> expanded = new(StringComparer.Ordinal);
    private readonly string language;
    private string structure = string.Empty;
    private bool operationPending;
    private bool refreshing;
    private bool applying;
    private ThemesResponse? last;

    public ThemesView()
    {
        language = UiLanguage();
        connectionTitle.Style = Components.Style("PdcTitleStyle");
        connectionDetail.Style = Components.Style("PdcMutedStyle");
        connectionDetail.Margin = new Thickness(0, 4, 0, 0);
        connectionDetail.TextWrapping = TextWrapping.WrapWholeWords;
        connectionAction.Style = Components.Style("PdcActionButtonStyle");
        connectionAction.Margin = new Thickness(0, 12, 0, 0);
        connectionAction.Click += ConnectionAction_Click;
        connectionCard = new Border
        {
            Style = Components.Style("PdcCardStyle"),
            Child = new StackPanel { Children = { connectionTitle, connectionDetail, connectionAction } },
        };
        classMapWarning.Style = Components.Style("PdcWarnTextStyle");
        classMapWarning.TextWrapping = TextWrapping.WrapWholeWords;
        classMapWarning.Text = Localized("ThemesClassMapStale");
        classMapWarning.Visibility = Visibility.Collapsed;
        emptyText.Style = Components.Style("PdcMutedStyle");
        emptyText.TextWrapping = TextWrapping.WrapWholeWords;
        root.Children.Add(connectionCard);
        root.Children.Add(classMapWarning);
        root.Children.Add(themeList);
        root.Children.Add(emptyText);
        Content = root;
        Unloaded += (_, _) => LeaveAccess();
    }

    public async Task RefreshAsync()
    {
        if (refreshing || operationPending || linkCheck is not null)
        {
            return;
        }

        refreshing = true;
        try
        {
            var response = await client.GetAsync();
            if (!operationPending && linkCheck is null)
            {
                Apply(response, null);
            }
        }
        finally
        {
            refreshing = false;
        }
    }

    private void Apply(ThemesResponse response, string? operationError)
    {
        applying = true;
        try
        {
            last = response;
            ApplyConnection(response, operationError);
            classMapWarning.Visibility = response.ClassMapCoversSteam ? Visibility.Collapsed : Visibility.Visible;
            // Home and system themes first, then the on-screen keyboard themes under their own heading.
            var installed = response.Themes
                .Where(theme => theme.Installed || theme.PublishedVersion is not null || theme.EarlyVersion is not null)
                .OrderBy(theme => theme.Keyboard)
                .ToArray();
            var signature = string.Join("|", installed.Select(CardSignature));
            if (signature != structure)
            {
                structure = signature;
                themeList.Children.Clear();
                var previous = new Dictionary<string, ThemeCard>(cards, StringComparer.Ordinal);
                cards.Clear();
                var keyboardsHeaded = false;
                foreach (var theme in installed)
                {
                    if (theme.Keyboard && !keyboardsHeaded)
                    {
                        keyboardsHeaded = true;
                        themeList.Children.Add(KeyboardsHeading());
                    }

                    // A card that did not change keeps what it was asking.
                    var card = previous.TryGetValue(theme.Name, out var same) && same.Signature == CardSignature(theme) ? same : BuildCard(theme);
                    cards[theme.Name] = card;
                    themeList.Children.Add(card.Root);
                }
            }

            foreach (var theme in installed)
            {
                UpdateCard(cards[theme.Name], theme);
            }

            // The signed list can still bring some themes while the catalog cannot be read.
            var incomplete = response.CatalogError is not null && !response.Themes.Any(theme => theme.PublishedVersion is not null && theme.Channel is null);
            emptyText.Text = incomplete ? Localized("ThemesCatalogUnavailable")
                : installed.Length == 0 ? Localized("ThemesCatalogLoading") : string.Empty;
            emptyText.Visibility = incomplete || installed.Length == 0 ? Visibility.Visible : Visibility.Collapsed;
        }
        finally
        {
            applying = false;
        }
    }

    private static string CardSignature(ThemeEntry theme) =>
        $"{theme.Name}:{theme.InstalledVersion}:{theme.Broken}:{string.Join(",", (theme.Options ?? new ThemeOption[0]).Select(option => option.Name + "=" + option.Values.Length))}";

    private void ApplyConnection(ThemesResponse response, string? operationError)
    {
        string title;
        string detail;
        string? action = null;
        if (response.Status == ThemesResponseStatus.Fault && response.ErrorCode?.StartsWith("themes_broker", StringComparison.Ordinal) == true)
        {
            title = Localized("ThemesCompanionTitle");
            detail = Localized("ThemesCompanionDetail");
        }
        else
        {
            switch (response.Connection)
            {
                case ThemesConnection.SteamNotInstalled:
                    title = Localized("ThemesSteamMissingTitle");
                    detail = Localized("ThemesSteamMissingDetail");
                    break;
                case ThemesConnection.DebuggingOff:
                case ThemesConnection.RestartRequired:
                    title = Localized("ThemesRestartTitle");
                    detail = Localized("ThemesRestartDetail");
                    action = Localized("ThemesRestartAction");
                    break;
                case ThemesConnection.SteamNotRunning:
                    title = Localized("ThemesSteamClosedTitle");
                    detail = Localized("ThemesSteamClosedDetail");
                    break;
                case ThemesConnection.WaitingForBigPicture:
                    title = Localized("ThemesWaitingTitle");
                    detail = Localized("ThemesWaitingDetail");
                    break;
                default:
                    title = Localized("ThemesConnectedTitle");
                    detail = Localized("ThemesConnectedDetail");
                    break;
            }
        }

        if (operationError is not null)
        {
            detail = string.Format(Localized("ThemesOperationFailed"), operationError);
        }

        connectionTitle.Text = title;
        connectionDetail.Text = detail;
        connectionAction.Content = action;
        connectionAction.Visibility = action is null ? Visibility.Collapsed : Visibility.Visible;
        connectionAction.IsEnabled = !operationPending;
    }

    // Same covers as the Decky theme cards (src/assets), linked into the package by the project file.
    // Height over width of each cover, so the whole picture shows at any card width.
    private static readonly Dictionary<string, (string File, double Ratio)> Covers = new(StringComparer.Ordinal)
    {
        ["Hooandee Blades"] = ("blades-cover.jpg", 457.0 / 960),
        ["Hooandee Crossbar"] = ("crossbar-cover.jpg", 308.0 / 1280),
        ["Hooandee Duo"] = ("duo-cover.jpg", 340.0 / 960),
        ["Hooandee Eclipse"] = ("eclipse-cover.jpg", 240.0 / 960),
        ["Hooandee Gallery"] = ("hooandee-cover.jpg", 240.0 / 960),
        ["Hooandee Loop"] = ("loop-cover.jpg", 240.0 / 960),
        ["Hooandee Luminous Atlas"] = ("luminous-atlas-cover.jpg", 240.0 / 960),
        ["Hooandee Terciopelo"] = ("terciopelo-cover.jpg", 240.0 / 960),
        ["Hooandee Lobo Blanco"] = ("lobo-blanco-cover.jpg", 240.0 / 960),
        ["Hooandee Neon"] = ("neon-cover.jpg", 340.0 / 960),
        ["Hooandee Vapor"] = ("vapor-cover.jpg", 340.0 / 960),
        ["Hooandee Deko"] = ("deko-cover.jpg", 340.0 / 960),
    };

    private static FrameworkElement? BuildCover(string themeName)
    {
        if (!Covers.TryGetValue(themeName, out var entry))
        {
            return null;
        }

        var image = new Image
        {
            Stretch = Stretch.UniformToFill,
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
            Source = new BitmapImage(new Uri("ms-appx:///Assets/ThemeCovers/" + entry.File)) { DecodePixelWidth = 960 },
        };
        var cover = new Border
        {
            Margin = new Thickness(0, 0, 0, 14),
            Style = Components.Style("PdcMediaFrameStyle"),
            Child = image,
        };
        image.ImageFailed += (_, _) => cover.Visibility = Visibility.Collapsed;
        cover.SizeChanged += (_, args) =>
        {
            var height = Math.Round(args.NewSize.Width * entry.Ratio);
            if (Math.Abs(cover.Height - height) >= 1 || double.IsNaN(cover.Height))
            {
                cover.Height = height;
            }
        };
        AutomationProperties.SetAccessibilityView(cover, Windows.UI.Xaml.Automation.Peers.AccessibilityView.Raw);
        return cover;
    }

    private void BuildRemoval(ThemeCard card)
    {
        card.RemoveButton.Style = Components.Style("PdcLinkButtonStyle");
        card.RemoveButton.Margin = new Thickness(0, 6, 0, 0);
        card.RemoveButton.Click += (_, _) => SetRemovalConfirmation(card, true);

        card.RemoveTitle.Style = Components.Style("PdcTitleStyle");
        card.RemoveTitle.TextWrapping = TextWrapping.WrapWholeWords;
        card.RemoveDescription.Style = Components.Style("PdcMutedStyle");
        card.RemoveDescription.TextWrapping = TextWrapping.WrapWholeWords;
        card.RemoveDescription.Margin = new Thickness(0, 4, 0, 0);
        card.RemoveConfirmButton.Style = Components.Style("PdcDangerButtonStyle");
        card.RemoveConfirmButton.Click += (_, _) => _ = RemoveAsync(card);
        card.RemoveCancelButton.Style = Components.Style("PdcActionButtonStyle");
        card.RemoveCancelButton.Click += (_, _) => SetRemovalConfirmation(card, false);

        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Margin = new Thickness(0, 12, 0, 0) };
        buttons.Children.Add(card.RemoveConfirmButton);
        buttons.Children.Add(card.RemoveCancelButton);
        card.RemoveConfirm.Style = Components.Style("PdcInsetPanelStyle");
        card.RemoveConfirm.Margin = new Thickness(0, 10, 0, 0);
        card.RemoveConfirm.Child = new StackPanel { Children = { card.RemoveTitle, card.RemoveDescription, buttons } };
    }

    private void SetRemovalConfirmation(ThemeCard card, bool confirming)
    {
        if (applying || operationPending || card.Entry is null)
        {
            return;
        }

        card.ConfirmingRemoval = confirming;
        UpdateCard(card, card.Entry);
        if (confirming)
        {
            card.RemoveCancelButton.Focus(FocusState.Programmatic);
        }
    }

    private async Task RemoveAsync(ThemeCard card)
    {
        if (applying || card.Entry is null || !card.Entry.Installed)
        {
            return;
        }

        card.Removing = true;
        try
        {
            await RunAsync(() => client.UninstallAsync(card.Name));
        }
        finally
        {
            card.Removing = false;
            card.ConfirmingRemoval = false;
            expanded.Remove(card.Name);
            if (last is not null)
            {
                Apply(last, null);
            }
        }
    }


    private ThemeCard BuildCard(ThemeEntry theme)
    {
        var card = new ThemeCard(theme.Name) { Signature = CardSignature(theme) };
        card.Title.Style = Components.Style("PdcTitleStyle");
        card.Description.Style = Components.Style("PdcMutedStyle");
        card.Description.TextWrapping = TextWrapping.WrapWholeWords;
        card.Description.MaxLines = 3;
        card.Description.TextTrimming = TextTrimming.WordEllipsis;
        card.Description.Margin = new Thickness(0, 4, 0, 0);
        card.State.Style = Components.Style("PdcCaptionStyle");
        card.State.Margin = new Thickness(0, 10, 0, 0);
        card.State.TextWrapping = TextWrapping.WrapWholeWords;
        card.Toggle.Style = Components.Style("PdcToggleStyle");
        card.Toggle.Toggled += (_, _) => _ = ToggleThemeAsync(card);
        card.Action.Style = Components.Style("PdcPrimaryButtonStyle");
        card.Action.Margin = new Thickness(0, 12, 0, 0);
        card.Action.Click += (_, _) => _ = InstallAsync(card);
        card.EarlyAction.Style = Components.Style("PdcActionButtonStyle");
        card.EarlyAction.Margin = new Thickness(0, 12, 0, 0);
        card.EarlyAction.Click += (_, _) => _ = InstallEarlyFromFileAsync(card);
        card.OptionsButton.Style = Components.Style("PdcInlineDisclosureButtonStyle");
        card.OptionsButton.Margin = new Thickness(0, 8, 0, 0);
        card.OptionsButton.Click += (_, _) =>
        {
            if (!expanded.Remove(card.Name))
            {
                expanded.Add(card.Name);
            }

            if (card.Entry is not null)
            {
                applying = true;
                try
                {
                    UpdateCard(card, card.Entry);
                }
                finally
                {
                    applying = false;
                }
            }
        };
        card.Options.Spacing = 14;
        card.Options.Margin = new Thickness(0, 8, 0, 4);
        BuildRemoval(card);
        BuildChannel(card);

        var header = new Grid();
        header.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        header.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        header.Children.Add(card.Title);
        Grid.SetColumn(card.Toggle, 1);
        header.Children.Add(card.Toggle);

        string? currentGroup = null;
        foreach (var option in theme.Options ?? new ThemeOption[0])
        {
            if (option.Group is { } group && group != currentGroup)
            {
                currentGroup = group;
                card.Options.Children.Add(GroupHeading(group));
            }

            card.Options.Children.Add(BuildOption(card, option));
        }

        card.Root.Style = Components.Style("PdcCardStyle");
        var content = new StackPanel
        {
            Children = { header, card.Description, card.State, card.Action, card.EarlyAction, card.Channel.Root, card.OptionsButton, card.Options, card.RemoveButton, card.RemoveConfirm },
        };
        if (BuildCover(theme.Name) is { } cover)
        {
            content.Children.Insert(0, cover);
        }

        card.Root.Child = content;
        return card;
    }

    private static FrameworkElement KeyboardsHeading() => new TextBlock
    {
        Text = Localized("ThemesKeyboardsHeading").ToUpperInvariant(),
        Style = Components.Style("PdcCaptionStyle"),
        CharacterSpacing = 60,
        Margin = new Thickness(0, 12, 0, 0),
    };

    private static FrameworkElement GroupHeading(string group)
    {
        var key = "ThemesGroup_" + group;
        var heading = new StackPanel { Margin = new Thickness(0, 8, 0, -4), Spacing = 2 };
        heading.Children.Add(new TextBlock
        {
            Text = Localized(key).ToUpperInvariant(),
            Style = Components.Style("PdcCaptionStyle"),
            CharacterSpacing = 60,
        });
        var description = Strings.GetString(key + "_Desc");
        if (!string.IsNullOrEmpty(description))
        {
            heading.Children.Add(new TextBlock
            {
                Text = description,
                Style = Components.Style("PdcMutedStyle"),
                TextWrapping = TextWrapping.WrapWholeWords,
            });
        }

        return heading;
    }

    private FrameworkElement BuildOption(ThemeCard card, ThemeOption option)
    {
        var label = LocalizedText.Pick(option.Label, language) ?? option.Name;
        string ValueLabel(ThemeOptionValue value) => LocalizedText.Pick(value.Label, language) ?? value.Value;
        switch (option.Type)
        {
            case "none":
                return new TextBlock
                {
                    Text = label.ToUpperInvariant(),
                    Style = Components.Style("PdcCaptionStyle"),
                    Margin = new Thickness(0, 6, 0, -6),
                    CharacterSpacing = 60,
                };
            case "checkbox":
                var toggle = new ToggleSwitch { Style = Components.Style("PdcToggleStyle"), Tag = option.Name };
                AutomationProperties.SetName(toggle, label);
                toggle.Toggled += (_, _) =>
                {
                    var on = option.Values.FirstOrDefault(value => value.Value == "Yes")?.Value ?? option.Values.Last().Value;
                    var off = option.Values.FirstOrDefault(value => value.Value == "No")?.Value ?? option.Values.First().Value;
                    _ = SetOptionAsync(card, option.Name, toggle.IsOn ? on : off);
                };
                card.OptionControls[option.Name] = toggle;
                var toggleRow = new Grid { ColumnSpacing = 12 };
                toggleRow.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
                toggleRow.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
                var toggleLabel = new TextBlock { Text = label, VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.Wrap, Style = Components.Style("PdcBodyStyle") };
                Grid.SetColumn(toggle, 1);
                toggleRow.Children.Add(toggleLabel);
                toggleRow.Children.Add(toggle);
                return toggleRow;
            case "slider" when option.Values.Length <= 4:
                var segments = new Grid { ColumnSpacing = 4, Tag = option.Name };
                foreach (var value in option.Values)
                {
                    segments.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
                    var chip = new Button { Content = ValueLabel(value), Tag = value.Value, Style = Components.Style("PdcSegmentButtonStyle") };
                    AutomationProperties.SetName(chip, $"{label}: {ValueLabel(value)}");
                    chip.Click += (_, _) => _ = SetOptionAsync(card, option.Name, value.Value);
                    Grid.SetColumn(chip, segments.ColumnDefinitions.Count - 1);
                    segments.Children.Add(chip);
                }

                card.OptionControls[option.Name] = segments;
                return new StackPanel
                {
                    Spacing = 6,
                    Children = { new TextBlock { Text = label, Style = Components.Style("PdcBodyStyle") }, new Border { Style = Components.Style("PdcInsetStyle"), Child = segments } },
                };
            default:
                var combo = new ComboBox { Header = label, HorizontalAlignment = HorizontalAlignment.Stretch, Tag = option.Name };
                foreach (var value in option.Values)
                {
                    combo.Items.Add(new ComboBoxItem { Content = ValueLabel(value), Tag = value.Value });
                }

                combo.SelectionChanged += (_, _) =>
                {
                    if (combo.SelectedItem is ComboBoxItem { Tag: string value })
                    {
                        _ = SetOptionAsync(card, option.Name, value);
                    }
                };
                card.OptionControls[option.Name] = combo;
                return combo;
        }
    }

    private void UpdateCard(ThemeCard card, ThemeEntry theme)
    {
        card.Entry = theme;
        card.Title.Text = LocalizedText.Pick(theme.DisplayName, language) ?? theme.Name;
        card.Description.Text = LocalizedText.Pick(theme.Description, language) ?? string.Empty;
        card.Description.Visibility = card.Description.Text.Length == 0 ? Visibility.Collapsed : Visibility.Visible;
        card.Toggle.Visibility = theme.Installed && theme.Broken is null ? Visibility.Visible : Visibility.Collapsed;
        card.Toggle.IsOn = theme.Enabled;
        card.Toggle.IsEnabled = !operationPending && (theme.Enabled || theme.Channel?.Hold is null);
        AutomationProperties.SetName(card.Toggle, card.Title.Text);

        // A keyboard theme's runtime lives next to a Home theme's; only two of the same kind fight.
        var runtimeConflict = last?.Themes.Count(candidate => candidate.Enabled && candidate.RuntimeExpected && candidate.Keyboard == theme.Keyboard) > 1;
        var (state, brush) = StateText(theme, runtimeConflict);
        card.State.Text = state;
        card.State.Foreground = Resource<Brush>(brush);

        UpdateChannel(card, theme);
        string? action = null;
        if (theme.Channel is { } channel)
        {
            action = channel.Action switch
            {
                "install" => string.Format(Localized("ThemesInstallAction"), channel.Version),
                "update" => string.Format(Localized("ThemesUpdateAction"), channel.Version),
                _ => null,
            };
        }
        else if (theme.Broken is not null || !theme.Installed)
        {
            action = theme.PublishedVersion is null ? null : string.Format(Localized("ThemesInstallAction"), theme.PublishedVersion);
        }
        else if (theme.UpdateAvailable)
        {
            action = string.Format(Localized("ThemesUpdateAction"), theme.PublishedVersion);
        }

        card.Action.Content = card.Installing ? Localized("ThemesInstalling") : action;
        card.Action.Visibility = action is null && !card.Installing ? Visibility.Collapsed : Visibility.Visible;
        card.Action.IsEnabled = !operationPending;
        card.EarlyAction.Content = card.ImportingEarly ? Localized("ThemesInstalling") : Localized("ThemesInstallFromFile");
        card.EarlyAction.Visibility = theme.EarlyVersion is null ? Visibility.Collapsed : Visibility.Visible;
        card.EarlyAction.IsEnabled = !operationPending;

        card.ConfirmingRemoval &= theme.Installed;
        card.RemoveButton.Content = card.Removing ? Localized("ThemesRemoving") : Localized("ThemesRemove");
        card.RemoveButton.Visibility = theme.Installed && !card.ConfirmingRemoval ? Visibility.Visible : Visibility.Collapsed;
        card.RemoveButton.IsEnabled = !operationPending;
        card.RemoveConfirm.Visibility = card.ConfirmingRemoval ? Visibility.Visible : Visibility.Collapsed;
        card.RemoveTitle.Text = string.Format(Localized("ThemesRemoveTitle"), card.Title.Text);
        card.RemoveDescription.Text = Localized("ThemesRemoveDescription");
        card.RemoveConfirmButton.Content = card.Removing ? Localized("ThemesRemoving") : Localized("ThemesRemoveConfirm");
        card.RemoveConfirmButton.IsEnabled = !operationPending;
        card.RemoveCancelButton.Content = Localized("ThemesRemoveCancel");
        card.RemoveCancelButton.IsEnabled = !operationPending;

        var hasOptions = theme.Installed && theme.Broken is null && (theme.Options?.Any(option => option.Type != "none") ?? false);
        card.OptionsButton.Visibility = hasOptions ? Visibility.Visible : Visibility.Collapsed;
        card.OptionsButton.Content = (expanded.Contains(theme.Name) ? "▴  " : "▾  ") + Localized("ThemesOptions");
        card.Options.Visibility = hasOptions && expanded.Contains(theme.Name) ? Visibility.Visible : Visibility.Collapsed;

        foreach (var option in theme.Options ?? new ThemeOption[0])
        {
            if (!card.OptionControls.TryGetValue(option.Name, out var control))
            {
                continue;
            }

            control.IsHitTestVisible = !operationPending;
            switch (control)
            {
                case ToggleSwitch toggle:
                    toggle.IsOn = option.Value == "Yes";
                    break;
                case ComboBox combo:
                    combo.SelectedItem = combo.Items.OfType<ComboBoxItem>().FirstOrDefault(item => (string)item.Tag == option.Value);
                    break;
                case Grid segments:
                    foreach (var chip in segments.Children.OfType<Button>())
                    {
                        Components.MarkChoice(chip, (string)chip.Tag == option.Value);
                    }

                    break;
            }
        }
    }

    private (string Text, string Brush) StateText(ThemeEntry theme, bool runtimeConflict)
    {
        if (theme.Broken is not null)
        {
            return (Localized("ThemesStateBroken"), "PdcDangerBrush");
        }

        if (!theme.Installed)
        {
            return theme.EarlyVersion is not null
                ? (string.Format(Localized("ThemesEarlyAvailable"), theme.EarlyVersion), "PdcTextMutedBrush")
                : (Localized("ThemesStateNotInstalled"), "PdcTextMutedBrush");
        }

        var version = string.Format(Localized("ThemesVersion"), theme.InstalledVersion);
        if (theme.Channel is { } channel
            ? theme.InstalledVersion == channel.EarlyVersion && channel.EarlyVersion != channel.StableVersion
            : theme.EarlyVersion is not null && theme.PublishedVersion is null)
        {
            version = $"{Localized("ThemesEarlyTag")} · {version}";
        }
        if (!theme.Enabled)
        {
            return (version, "PdcTextMutedBrush");
        }

        if (theme.Applied)
        {
            return ($"{version} · {string.Format(Localized("ThemesStateApplied"), theme.PagesApplied)}", "PdcOkBrush");
        }

        if (theme.PagesExpected == 0)
        {
            return ($"{version} · {Localized("ThemesStatePending")}", "PdcTextMutedBrush");
        }

        if (theme.PagesApplied < theme.PagesExpected)
        {
            return ($"{version} · {string.Format(Localized("ThemesStatePartial"), theme.PagesApplied, theme.PagesExpected)}", "PdcWarnBrush");
        }

        return runtimeConflict
            ? ($"{version} · {Localized("ThemesStateRuntimeConflict")}", "PdcWarnBrush")
            : ($"{version} · {Localized("ThemesStateRuntimeMissing")}", "PdcWarnBrush");
    }

    private async void ConnectionAction_Click(object sender, RoutedEventArgs args)
    {
        await RunAsync(() => client.RestartSteamAsync());
    }

    private async Task ToggleThemeAsync(ThemeCard card)
    {
        if (applying || card.Entry is null || card.Toggle.IsOn == card.Entry.Enabled)
        {
            return;
        }

        var enabled = card.Toggle.IsOn;
        await RunAsync(() => client.SetEnabledAsync(card.Name, enabled));
    }

    private async Task InstallAsync(ThemeCard card)
    {
        if (applying || card.Entry?.CatalogId is not { } catalogId || card.Entry.PublishedVersion is not { } version)
        {
            return;
        }

        if (card.Entry.Channel is { } channel)
        {
            Task Install() => InstallVersionAsync(card, catalogId, channel.Version ?? version);
            await (channel.NeedsAccess && channel.Version != channel.KeptVersion ? WithAccessAsync(card, Install) : Install());
            return;
        }

        card.Installing = true;
        try
        {
            await RunAsync(() => client.InstallAsync(catalogId, version));
        }
        finally
        {
            card.Installing = false;
            if (last is not null)
            {
                Apply(last, null);
            }
        }
    }

    // Same as Decky: the user picks the zip, and only an archive published in early.json installs.
    private async Task InstallEarlyFromFileAsync(ThemeCard card)
    {
        if (applying || operationPending || card.Entry?.CatalogId is not { } catalogId)
        {
            return;
        }

        StorageFile? picked;
        try
        {
            var picker = new FileOpenPicker
            {
                SuggestedStartLocation = PickerLocationId.Downloads,
                ViewMode = PickerViewMode.List,
            };
            picker.FileTypeFilter.Add(".zip");
            picked = await picker.PickSingleFileAsync();
        }
        catch (Exception exception)
        {
            CrashLog.Write("themes.early_picker", exception);
            if (last is not null)
            {
                Apply(last, Localized("ThemesPickerUnavailable"));
            }

            return;
        }

        if (picked is null)
        {
            return;
        }

        card.ImportingEarly = true;
        try
        {
            await RunAsync(async () =>
            {
                var copy = await picked.CopyAsync(
                    ApplicationData.Current.TemporaryFolder,
                    $"early-{Guid.NewGuid():N}.zip",
                    NameCollisionOption.ReplaceExisting);
                return await client.InstallEarlyAsync(catalogId, copy.Path);
            });
        }
        finally
        {
            card.ImportingEarly = false;
            if (last is not null)
            {
                Apply(last, null);
            }
        }
    }

    private async Task SetOptionAsync(ThemeCard card, string option, string value)
    {
        if (applying)
        {
            return;
        }

        var current = card.Entry?.Options?.FirstOrDefault(candidate => candidate.Name == option);
        if (current?.Value == value)
        {
            return;
        }

        await RunAsync(() => client.SetOptionAsync(card.Name, option, value));
    }

    private async Task RunAsync(Func<Task<ThemesResponse>> operation)
    {
        if (operationPending)
        {
            return;
        }

        operationPending = true;
        if (last is not null)
        {
            Apply(last, null);
        }

        ThemesResponse response;
        try
        {
            response = await operation();
        }
        finally
        {
            operationPending = false;
        }

        Apply(response, response.Status == ThemesResponseStatus.Ok ? null : ErrorText(response.ErrorCode));
    }

    private static string ErrorText(string? code) => code switch
    {
        "artifact_hash_mismatch" or "artifact_size_mismatch" or "invalid_archive" or "unsafe_archive" or "invalid_package" or "identity_mismatch" =>
            Localized("ThemesErrorPackage"),
        "catalog_unavailable" or "catalog_invalid" or "publication_changed" or "not_found" => Localized("ThemesErrorCatalog"),
        "mismatch" => Localized("ThemesErrorPackage"),
        "incompatible_panel" => Localized("ThemesNeedsPanel"),
        "no_access" => Localized("ThemesConnectNoAccessTitle"),
        "relink" or "unlinked" => Localized("ThemesErrorRelink"),
        "offline" or "unavailable" or "unverified" or "daily_limit" or "too_many_requests" => RefusalText(code),
        "early_archive_unpublished" or "unknown_theme" => Localized("ThemesErrorEarlyUnpublished"),
        "themes_timeout" or "themes_response_unavailable" => Localized("ThemesErrorTimeout"),
        _ => Localized("ThemesErrorGeneric"),
    };

    private static string UiLanguage()
    {
        try
        {
            return ResourceContext.GetForViewIndependentUse().QualifierValues["Language"].Split(';')[0];
        }
        catch
        {
            return "en";
        }
    }

    private static T Resource<T>(string key) => (T)Application.Current.Resources[key];

    private static string Localized(string key) => Strings.GetString(key);

    private sealed class ThemeCard
    {
        public ThemeCard(string name)
        {
            Name = name;
        }

        public string Name { get; }

        public string Signature { get; set; } = string.Empty;

        public ThemeEntry? Entry { get; set; }

        public ChannelSection Channel { get; } = new();

        public bool Installing { get; set; }

        public bool ImportingEarly { get; set; }

        public Button EarlyAction { get; } = new();

        public Border Root { get; } = new();

        public TextBlock Title { get; } = new();

        public TextBlock Description { get; } = new();

        public TextBlock State { get; } = new();

        public ToggleSwitch Toggle { get; } = new();

        public Button Action { get; } = new();

        public Button OptionsButton { get; } = new();

        public StackPanel Options { get; } = new();

        public Dictionary<string, FrameworkElement> OptionControls { get; } = new(StringComparer.Ordinal);

        public bool ConfirmingRemoval { get; set; }

        public bool Removing { get; set; }

        public Button RemoveButton { get; } = new();

        public Border RemoveConfirm { get; } = new();

        public TextBlock RemoveTitle { get; } = new();

        public TextBlock RemoveDescription { get; } = new();

        public Button RemoveConfirmButton { get; } = new();

        public Button RemoveCancelButton { get; } = new();
    }
}
