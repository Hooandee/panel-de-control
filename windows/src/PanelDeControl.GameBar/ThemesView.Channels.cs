using System;
using System.Linq;
using System.Runtime.InteropServices.WindowsRuntime;
using System.Threading.Tasks;
using PanelDeControl.Core.Themes;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Automation;
using Windows.UI.Xaml.Automation.Peers;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Media;
using Windows.UI.Xaml.Media.Imaging;

namespace PanelDeControl.GameBar;

/// <summary>Stable or Early for each theme, and linking this device with Patreon from the phone.</summary>
public sealed partial class ThemesView
{
    private const int QrPixelsPerModule = 8;
    private const double QrSide = 232;

    // Only one theme at a time asks for access; leaving the view drops the question.
    private AccessRequest? accessRequest;
    private Task<ThemesResponse>? linkCheck;

    private void BuildChannel(ThemeCard card)
    {
        var section = card.Channel;
        section.Root.Style = Components.Style("PdcInsetPanelStyle");
        section.Root.Margin = new Thickness(0, 12, 0, 0);
        section.Heading.Style = Components.Style("PdcCaptionStyle");
        section.Heading.Text = Localized("ThemesChannelTitle");
        foreach (var chip in new[] { section.Stable, section.Early })
        {
            chip.Style = Components.Style("PdcSegmentButtonStyle");
            section.Choices.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            Grid.SetColumn(chip, section.Choices.ColumnDefinitions.Count - 1);
            section.Choices.Children.Add(chip);
        }

        section.Stable.Click += (_, _) => _ = PickChannelAsync(card, ThemeChannel.Stable);
        section.Early.Click += (_, _) => _ = PickChannelAsync(card, ThemeChannel.Early);
        section.ChoicesFrame.Style = Components.Style("PdcInsetStyle");
        section.ChoicesFrame.Child = section.Choices;

        section.Problem.Style = Components.Style("PdcWarnTextStyle");
        section.Problem.TextWrapping = TextWrapping.WrapWholeWords;
        AutomationProperties.SetLiveSetting(section.Problem, AutomationLiveSetting.Assertive);
        section.Account.Style = Components.Style("PdcMutedStyle");
        section.Account.TextWrapping = TextWrapping.WrapWholeWords;
        section.Account.VerticalAlignment = VerticalAlignment.Center;
        section.Unlink.Style = Components.Style("PdcLinkButtonStyle");
        section.Unlink.Content = Localized("ThemesChannelUnlink");
        section.Unlink.Click += (_, _) => _ = UnlinkAsync(card);
        var account = new Grid { ColumnSpacing = 12 };
        account.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        account.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        Grid.SetColumn(section.Unlink, 1);
        account.Children.Add(section.Account);
        account.Children.Add(section.Unlink);

        section.ReturnReady.Style = Components.Style("PdcMutedStyle");
        section.ReturnReady.TextWrapping = TextWrapping.WrapWholeWords;
        section.ReturnReady.Text = Localized("ThemesChannelReturnReady");
        section.ReturnAction.Style = Components.Style("PdcActionButtonStyle");
        section.ReturnAction.Content = Localized("ThemesChannelReturnOk");
        section.ReturnAction.Click += (_, _) => AskReturn(card, true);

        var returnTitle = new TextBlock { Style = Components.Style("PdcTitleStyle"), TextWrapping = TextWrapping.WrapWholeWords, Text = Localized("ThemesChannelReturnTitle") };
        var returnDetail = new TextBlock { Style = Components.Style("PdcMutedStyle"), TextWrapping = TextWrapping.WrapWholeWords, Text = Localized("ThemesChannelReturnDesc") };
        section.ReturnConfirm.Style = Components.Style("PdcPrimaryButtonStyle");
        section.ReturnConfirm.Content = Localized("ThemesChannelReturnOk");
        section.ReturnConfirm.Click += (_, _) => _ = ReturnToStableAsync(card);
        section.ReturnCancel.Style = Components.Style("PdcActionButtonStyle");
        section.ReturnCancel.Content = Localized("ThemesChannelReturnCancel");
        section.ReturnCancel.Click += (_, _) => AskReturn(card, false);
        section.Return.Spacing = 8;
        section.Return.Children.Add(returnTitle);
        section.Return.Children.Add(returnDetail);
        section.Return.Children.Add(section.ReturnConfirm);
        section.Return.Children.Add(section.ReturnCancel);

        section.Choosing.Spacing = 8;
        section.Choosing.Children.Add(section.Heading);
        section.Choosing.Children.Add(section.ChoicesFrame);
        section.Choosing.Children.Add(section.Problem);
        section.Choosing.Children.Add(section.ReturnReady);
        section.Choosing.Children.Add(section.ReturnAction);
        section.Choosing.Children.Add(account);

        foreach (var text in new[] { section.HoldTitle, section.HoldDetail })
        {
            text.TextWrapping = TextWrapping.WrapWholeWords;
            section.Hold.Children.Add(text);
        }

        section.HoldTitle.Style = Components.Style("PdcTitleStyle");
        section.HoldTitle.Text = Localized("ThemesHoldTitle");
        section.HoldDetail.Style = Components.Style("PdcMutedStyle");
        section.HoldInstall.Style = Components.Style("PdcPrimaryButtonStyle");
        section.HoldInstall.Click += (_, _) => _ = InstallKeptAsync(card);
        section.HoldRetry.Style = Components.Style("PdcActionButtonStyle");
        section.HoldRetry.Click += (_, _) => _ = WithAccessAsync(card, () => Task.CompletedTask);
        section.Hold.Children.Add(section.HoldInstall);
        section.Hold.Children.Add(section.HoldRetry);
        section.Hold.Spacing = 8;
        section.Choosing.Children.Insert(0, section.Hold);

        section.Access.Spacing = 10;
        section.Root.Child = new StackPanel { Children = { section.Choosing, section.Return, section.Access } };
    }

    private void UpdateChannel(ThemeCard card, ThemeEntry theme)
    {
        var section = card.Channel;
        var channel = theme.Channel;
        section.Root.Visibility = Shown(channel?.EarlyVersion is not null);
        if (channel is null)
        {
            return;
        }

        section.ConfirmingReturn &= theme.Installed && channel.StableVersion is not null;
        var asking = accessRequest?.Card == card;
        section.Access.Visibility = Shown(asking);
        section.Return.Visibility = Shown(!asking && section.ConfirmingReturn);
        section.Choosing.Visibility = Shown(!asking && !section.ConfirmingReturn);

        UpdateHold(section, theme, channel);
        section.ChoicesFrame.Visibility = Shown(channel.StableVersion is not null);
        section.Stable.Content = $"{Localized("ThemesChannelStable")} {channel.StableVersion}";
        section.Early.Content = $"{Localized("ThemesChannelEarly")} {channel.EarlyVersion}";
        Components.MarkChoice(section.Stable, channel.Current == ThemeChannel.Stable);
        Components.MarkChoice(section.Early, channel.Current == ThemeChannel.Early);

        var problem = section.ProblemText ?? (channel.Action == "needs_panel" ? Localized("ThemesNeedsPanel") : null);
        section.Problem.Text = problem ?? string.Empty;
        section.Problem.Visibility = Shown(problem is not null);
        var linked = last?.Linked == true;
        section.Account.Text = Localized(linked ? "ThemesChannelLinked" : "ThemesChannelDesc");
        section.Unlink.Visibility = Shown(linked);
        section.ReturnReady.Visibility = section.ReturnAction.Visibility = Shown(channel.Action == "return");
    }

    /// <summary>Why an early build is off and how to have it back, or the one this person can still install.</summary>
    private static void UpdateHold(ChannelSection section, ThemeEntry theme, ThemeChannel channel)
    {
        var held = channel.Hold is not null;
        var kept = channel.KeptVersion is { } version && version != theme.InstalledVersion && (held || (!theme.Installed && version != channel.Version));
        section.Hold.Visibility = Shown(held || kept);
        section.HoldTitle.Visibility = section.HoldRetry.Visibility = Shown(held);
        section.HoldDetail.Text = Localized(!held ? "ThemesHoldKept" : channel.Hold == "no_access" ? "ThemesHoldNoAccess" : "ThemesHoldLink");
        section.HoldInstall.Visibility = Shown(kept);
        section.HoldInstall.Content = string.Format(Localized("ThemesHoldInstall"), channel.KeptVersion);
        section.HoldRetry.Content = Localized(channel.Hold == "no_access" ? "ThemesConnectRetry" : "ThemesConnectTitle");
    }

    private async Task InstallKeptAsync(ThemeCard card)
    {
        if (operationPending || card.Entry is not { CatalogId: { } catalogId, Channel.KeptVersion: { } version })
        {
            return;
        }

        await InstallVersionAsync(card, catalogId, version);
        FocusChannel(card, card.Entry?.Channel?.Current);
    }

    private async Task PickChannelAsync(ThemeCard card, string next)
    {
        if (operationPending || card.Entry is not { CatalogId: { } catalogId, Channel: { } channel } theme || channel.Current == next)
        {
            return;
        }

        if (next == ThemeChannel.Early)
        {
            await WithAccessAsync(card, () => SetChannelAsync(card, catalogId, next));
        }
        else if (theme.NewerThanStable)
        {
            AskReturn(card, true);
        }
        else
        {
            await SetChannelAsync(card, catalogId, next);
        }
    }

    private async Task SetChannelAsync(ThemeCard card, string catalogId, string channel)
    {
        await AskAsync(card, () => client.SetChannelAsync(catalogId, channel));
        FocusChannel(card, channel);
    }

    private async Task UnlinkAsync(ThemeCard card)
    {
        await AskAsync(card, () => client.UnlinkAsync());
        FocusChannel(card, card.Entry?.Channel?.Current);
    }

    // Installing rebuilds the card, so the one on screen may be another. Without a stable build there is nothing to choose.
    private void FocusChannel(ThemeCard card, string? channel)
    {
        var shown = cards.TryGetValue(card.Name, out var current) ? current : card;
        Control target = shown.Entry?.Channel?.StableVersion is null ? shown.Action : channel == ThemeChannel.Early ? shown.Channel.Early : shown.Channel.Stable;
        target.Focus(FocusState.Programmatic);
    }

    private void AskReturn(ThemeCard card, bool asking)
    {
        if (operationPending || card.Entry is null)
        {
            return;
        }

        card.Channel.ConfirmingReturn = asking;
        UpdateCard(card, card.Entry);
        if (asking)
        {
            Reveal(card.Channel, card.Channel.ReturnCancel);
        }
        else
        {
            FocusChannel(card, card.Entry.Channel?.Current);
        }
    }

    private async Task ReturnToStableAsync(ThemeCard card)
    {
        if (operationPending || card.Entry is not { CatalogId: { } catalogId, Channel.StableVersion: { } version })
        {
            return;
        }

        card.Channel.ConfirmingReturn = false;
        if (await AskAsync(card, () => client.SetChannelAsync(catalogId, ThemeChannel.Stable)) is { Status: ThemesResponseStatus.Ok })
        {
            await InstallVersionAsync(card, catalogId, version);
        }

        FocusChannel(card, ThemeChannel.Stable);
    }

    private async Task InstallVersionAsync(ThemeCard card, string catalogId, string version)
    {
        card.Installing = true;
        try
        {
            await AskAsync(card, () => client.InstallAsync(catalogId, version));
        }
        finally
        {
            card.Installing = false;
            Redraw();
        }
    }

    /// <summary>One request on behalf of a card, which explains there why it could not be done.</summary>
    private async Task<ThemesResponse?> AskAsync(ThemeCard card, Func<Task<ThemesResponse>> request)
    {
        if (operationPending)
        {
            return null;
        }

        card.Channel.ProblemText = null;
        var response = await SendAsync(request);
        if (response.Status != ThemesResponseStatus.Ok)
        {
            card.Channel.ProblemText = ErrorText(response.ErrorCode);
        }

        Redraw();
        return response;
    }

    private async Task<ThemesResponse> SendAsync(Func<Task<ThemesResponse>> request)
    {
        operationPending = true;
        Redraw();
        ThemesResponse response;
        try
        {
            // The companion answers one request at a time.
            if (linkCheck is { } running)
            {
                await running;
            }

            response = await request();
        }
        finally
        {
            operationPending = false;
        }

        Keep(response);
        return response;
    }

    // A companion that did not answer says nothing about the themes, so what is on screen stays.
    private void Keep(ThemesResponse response)
    {
        if (response.Status == ThemesResponseStatus.Fault)
        {
            Redraw();
        }
        else
        {
            Apply(response, null);
        }
    }

    private void Redraw()
    {
        if (last is not null)
        {
            Apply(last, null);
        }
    }

    /// <summary>Runs <paramref name="granted"/> once this device may download the theme's early builds, asking for whatever is missing.</summary>
    private async Task WithAccessAsync(ThemeCard card, Func<Task> granted)
    {
        if (operationPending || card.Entry?.CatalogId is not { } catalogId)
        {
            return;
        }

        var request = new AccessRequest(card, catalogId, granted);
        if (last?.Linked != true)
        {
            await LinkAsync(request);
            return;
        }

        card.Channel.ProblemText = null;
        var response = await SendAsync(() => client.CheckAccessAsync(catalogId));
        switch (Answer(response))
        {
            case "granted":
                await granted();
                break;
            case "none":
                request.Linked = true;
                ShowMessage(request, "ThemesConnectNoAccessTitle", Localized("ThemesConnectNoAccessDesc"), noAccess: true);
                break;
            case "relink":
            case "unlinked":
                await LinkAsync(request);
                break;
            case var code:
                card.Channel.ProblemText = RefusalText(code);
                Redraw();
                break;
        }
    }

    private static string? Answer(ThemesResponse response) =>
        response.Status == ThemesResponseStatus.Ok ? response.Access : response.ErrorCode;

    private async Task CheckAccessAsync(AccessRequest request)
    {
        if (operationPending)
        {
            return;
        }

        var response = await SendAsync(() => client.CheckAccessAsync(request.CatalogId));
        if (accessRequest != request)
        {
            return;
        }

        var answer = Answer(response);
        if (answer == "granted")
        {
            CloseAccess(request);
            await request.Granted();
        }
        else if (answer == "none")
        {
            ShowMessage(request, "ThemesConnectNoAccessTitle", Localized("ThemesConnectNoAccessDesc"), noAccess: true);
        }
        else
        {
            request.Linked = answer is not ("relink" or "unlinked");
            ShowMessage(request, "ThemesConnectTitle", RefusalText(request.Linked ? answer : "expired"));
        }
    }

    private async Task LinkAsync(AccessRequest request)
    {
        if (operationPending)
        {
            return;
        }

        ShowMessage(request, "ThemesConnectTitle", Localized("ThemesConnectStarting"), starting: true);
        var response = await SendAsync(() => client.StartLinkAsync());
        if (accessRequest != request)
        {
            _ = client.CancelLinkAsync(request.End);
            return;
        }

        if (response.Status != ThemesResponseStatus.Ok || response.Link is not { } link)
        {
            ShowMessage(request, "ThemesConnectTitle", RefusalText(response.ErrorCode));
            return;
        }

        var waiting = ShowCode(request, link);
        var endsAt = DateTimeOffset.UtcNow.AddSeconds(link.ExpiresIn);
        var interval = TimeSpan.FromSeconds(Math.Max(1, link.Interval));
        var askAt = DateTimeOffset.UtcNow + interval;
        DateTimeOffset? giveUpAt = null;
        while (accessRequest == request)
        {
            var left = endsAt - DateTimeOffset.UtcNow;
            var last = left <= TimeSpan.Zero;
            left = last ? TimeSpan.Zero : left;
            waiting.Text = string.Format(Localized("ThemesConnectWaiting"), $"{(int)left.TotalMinutes}:{left.Seconds:00}");
            // Once more when time runs out: it may have been approved while this device slept.
            if (((last && giveUpAt is null) || DateTimeOffset.UtcNow >= askAt) && !operationPending)
            {
                var answer = await CheckLinkAsync();
                if (accessRequest != request)
                {
                    return;
                }

                if (answer.LinkApproved)
                {
                    request.Linked = true;
                    await CheckAccessAsync(request);
                    return;
                }

                // A pause that asks to wait is not the end of the link: the next question just comes later.
                var paused = answer.Status != ThemesResponseStatus.Ok;
                if (answer.Status == ThemesResponseStatus.Rejected && answer.ErrorCode is not ("offline" or "unavailable" or "too_many_requests"))
                {
                    _ = client.CancelLinkAsync(answer.ErrorCode == "expired" ? ThemesLinkEnd.Expired : ThemesLinkEnd.Failed);
                    ShowMessage(request, "ThemesConnectTitle", RefusalText(answer.ErrorCode));
                    return;
                }

                // A device that wakes up after the time ran out needs a moment to get its network back.
                if (last && paused)
                {
                    giveUpAt ??= DateTimeOffset.UtcNow.AddSeconds(60);
                }

                if (last && (!paused || DateTimeOffset.UtcNow >= giveUpAt))
                {
                    _ = client.CancelLinkAsync(ThemesLinkEnd.Expired);
                    ShowMessage(request, "ThemesConnectTitle", RefusalText("expired"));
                    return;
                }

                var pause = TimeSpan.FromSeconds(answer.RetryAfter ?? 0);
                askAt = DateTimeOffset.UtcNow + (pause > interval ? pause : interval);
            }

            await Task.Delay(TimeSpan.FromMilliseconds(500));
        }
    }

    private async Task<ThemesResponse> CheckLinkAsync()
    {
        linkCheck = client.CheckLinkAsync();
        try
        {
            var response = await linkCheck;
            if (!operationPending)
            {
                Keep(response);
            }

            return response;
        }
        finally
        {
            linkCheck = null;
        }
    }

    private void CancelAccess(AccessRequest request)
    {
        var card = request.Card;
        request.End = ThemesLinkEnd.Cancelled;
        CloseAccess(request);
        FocusChannel(card, card.Entry?.Channel?.Current);

        if (!request.Linked)
        {
            _ = CancelLinkAsync(request);
        }
    }

    private async Task CancelLinkAsync(AccessRequest request)
    {
        while (operationPending)
        {
            await Task.Delay(TimeSpan.FromMilliseconds(100));
        }

        if (accessRequest is not null)
        {
            return;
        }

        var underWay = linkCheck;
        await SendAsync(() => client.CancelLinkAsync(request.End));

        // The question that was under way may have brought the approval of what was just cancelled.
        if (underWay is not null && (await underWay).LinkApproved)
        {
            await SendAsync(() => client.UnlinkAsync());
        }
    }

    private void LeaveAccess()
    {
        if (accessRequest is { Linked: false } request)
        {
            _ = client.CancelLinkAsync(request.End);
        }

        accessRequest = null;
    }

    private void CloseAccess(AccessRequest request)
    {
        if (accessRequest == request)
        {
            accessRequest = null;
            request.Card.Channel.Access.Children.Clear();
            Redraw();
        }
    }

    private void ShowMessage(AccessRequest request, string titleKey, string detail, bool noAccess = false, bool starting = false)
    {
        var onStable = request.Card.Entry?.Channel?.Current == ThemeChannel.Stable;
        var close = AccessButton(starting ? "ThemesRemoveCancel" : noAccess && onStable ? "ThemesConnectStay" : "ThemesConnectClose", () => CancelAccess(request));
        var content = new System.Collections.Generic.List<UIElement> { AccessTitle(titleKey), AccessText(detail) };
        if (!starting)
        {
            content.Add(request.Linked
                ? AccessButton("ThemesConnectRetry", () => _ = CheckAccessAsync(request))
                : AccessButton("ThemesConnectAgain", () => _ = LinkAsync(request)));
        }

        content.Add(close);
        ShowAccess(request, close, content.ToArray());
    }

    private TextBlock ShowCode(AccessRequest request, ThemesLink link)
    {
        var waiting = AccessText(string.Empty);
        var cancel = AccessButton("ThemesRemoveCancel", () => CancelAccess(request));
        var page = Uri.TryCreate(link.Url, UriKind.Absolute, out var url) && url.Scheme == Uri.UriSchemeHttps ? url : null;
        var browser = AccessButton("ThemesConnectBrowser", () => OpenInBrowser(page!));
        browser.Visibility = page is null ? Visibility.Collapsed : Visibility.Visible;
        ShowAccess(
            request,
            cancel,
            AccessTitle("ThemesConnectTitle"),
            AccessText("1. " + Localized("ThemesConnectStepScan")),
            Qr(link.Qr),
            new TextBlock { Style = Components.Style("PdcMutedStyle"), HorizontalAlignment = HorizontalAlignment.Center, Text = page?.Authority ?? string.Empty },
            AccessText("2. " + Localized("ThemesConnectStepCode")),
            new TextBlock { Style = Components.Style("PdcValueMediumStyle"), HorizontalAlignment = HorizontalAlignment.Center, Text = link.UserCode },
            AccessText("3. " + Localized("ThemesConnectStepLogin")),
            waiting,
            browser,
            cancel);
        return waiting;
    }

    /// <summary>Signs in with this device's own browser. The code stays on screen and keeps waiting behind it.</summary>
    private async void OpenInBrowser(Uri page)
    {
        try
        {
            if (await Windows.System.Launcher.LaunchUriAsync(page) && HideOverlay is { } hide)
            {
                await hide();
            }
        }
        catch (Exception)
        {
        }
    }

    private void ShowAccess(AccessRequest request, Control focus, params UIElement[] content)
    {
        accessRequest = request;
        var panel = request.Card.Channel.Access;
        panel.Children.Clear();
        foreach (var element in content)
        {
            panel.Children.Add(element);
        }

        Redraw();
        Reveal(request.Card.Channel, focus);
    }

    // What just appeared makes the card taller, usually below what is on screen.
    private static void Reveal(ChannelSection section, Control focus)
    {
        section.Root.UpdateLayout();
        focus.Focus(FocusState.Programmatic);
        section.Root.StartBringIntoView(new BringIntoViewOptions { VerticalAlignmentRatio = 0.5 });
    }

    private static TextBlock AccessTitle(string key) =>
        new() { Style = Components.Style("PdcTitleStyle"), TextWrapping = TextWrapping.WrapWholeWords, Text = Localized(key) };

    private static TextBlock AccessText(string text) =>
        new() { Style = Components.Style("PdcMutedStyle"), TextWrapping = TextWrapping.WrapWholeWords, Text = text };

    private static Button AccessButton(string key, Action pressed)
    {
        var button = new Button { Style = Components.Style("PdcActionButtonStyle"), Content = Localized(key) };
        button.Click += (_, _) => pressed();
        return button;
    }

    /// <summary>Always black on white, whatever the skin: phones do not read an inverted code reliably.</summary>
    private static FrameworkElement Qr(string[] rows)
    {
        var side = rows.Length * QrPixelsPerModule;
        var pixels = new byte[side * side * 4];
        for (var index = 0; index < side * side; index++)
        {
            var dark = rows[index / side / QrPixelsPerModule][index % side / QrPixelsPerModule] == '1';
            pixels[index * 4] = pixels[(index * 4) + 1] = pixels[(index * 4) + 2] = dark ? byte.MinValue : byte.MaxValue;
            pixels[(index * 4) + 3] = byte.MaxValue;
        }

        var bitmap = new WriteableBitmap(side, side);
        pixels.CopyTo(bitmap.PixelBuffer);
        var image = new Image { Source = bitmap, Stretch = Stretch.Uniform };
        AutomationProperties.SetName(image, "QR");
        return new Border
        {
            Style = Components.Style("PdcMediaFrameStyle"),
            Width = QrSide,
            Height = QrSide,
            HorizontalAlignment = HorizontalAlignment.Center,
            Child = image,
        };
    }

    private static string RefusalText(string? code) => code switch
    {
        "denied" => Localized("ThemesConnectDenied"),
        "expired" => Localized("ThemesConnectExpired"),
        "offline" => Localized("ThemesConnectOffline"),
        "daily_limit" => Localized("ThemesConnectDailyLimit"),
        "unverified" => Localized("ThemesConnectUnverified"),
        _ => Localized("ThemesConnectUnavailable"),
    };

    private static Visibility Shown(bool shown) => shown ? Visibility.Visible : Visibility.Collapsed;

    private sealed class AccessRequest
    {
        public AccessRequest(ThemeCard card, string catalogId, Func<Task> granted)
        {
            Card = card;
            CatalogId = catalogId;
            Granted = granted;
        }

        public ThemeCard Card { get; }

        public string CatalogId { get; }

        public string End { get; set; } = ThemesLinkEnd.Gone;

        public Func<Task> Granted { get; }

        public bool Linked { get; set; }
    }

    private sealed class ChannelSection
    {
        public Border Root { get; } = new();

        public StackPanel Choosing { get; } = new();

        public TextBlock Heading { get; } = new();

        public Border ChoicesFrame { get; } = new();

        public Grid Choices { get; } = new() { ColumnSpacing = 4 };

        public Button Stable { get; } = new();

        public Button Early { get; } = new();

        public TextBlock Problem { get; } = new();

        public string? ProblemText { get; set; }

        public TextBlock Account { get; } = new();

        public Button Unlink { get; } = new();

        public TextBlock ReturnReady { get; } = new();

        public Button ReturnAction { get; } = new();

        public StackPanel Return { get; } = new();

        public Button ReturnConfirm { get; } = new();

        public Button ReturnCancel { get; } = new();

        public bool ConfirmingReturn { get; set; }

        public StackPanel Access { get; } = new();

        public StackPanel Hold { get; } = new();

        public TextBlock HoldTitle { get; } = new();

        public TextBlock HoldDetail { get; } = new();

        public Button HoldInstall { get; } = new();

        public Button HoldRetry { get; } = new();
    }
}
