using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using PanelDeControl.Core.Controls;
using PanelDeControl.Core.Display;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Automation;
using Windows.UI.Xaml.Automation.Peers;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Input;

namespace PanelDeControl.GameBar;

public sealed partial class ControlPanelWidget
{
    private static readonly TimeSpan DisplayDebounceDelay = TimeSpan.FromMilliseconds(150);
    private static readonly TimeSpan DisplayRefreshInterval = TimeSpan.FromSeconds(10);

    private readonly DisplayClient displayClient = new();
    private readonly SemaphoreSlim displayGate = new(1, 1);
    private readonly DebouncedWrite colorDebounce = new();
    private readonly DebouncedWrite warmthDebounce = new();
    private readonly DispatcherTimer previewTimer = new() { Interval = TimeSpan.FromSeconds(1) };
    private readonly List<ColorField> colorFields = new();
    private readonly List<(Button Chip, Func<bool, ColorSettings> Look)> lookChips = new();
    private readonly Dictionary<string, HdrRow> hdrRows = new();
    private DisplayResponse displayState = new() { Status = DisplayStatus.Unavailable, OledPanel = true };
    private DateTimeOffset nextDisplayRefresh;
    private DateTimeOffset previewEnds;
    private DisplayCommand lastDisplayCommand;
    private int displayVisit;
    private bool applyingDisplay;

    private Border oledCard = null!;
    private StackPanel oledBody = null!;
    private StackPanel colorBody = null!;
    private StackPanel colorControls = null!;
    private StackPanel hdrBody = null!;
    private TextBlock hdrStatus = null!;
    private TextBlock colorStatus = null!;
    private Border previewTray = null!;
    private TextBlock previewText = null!;
    private Button previewSave = null!;
    private StackPanel nightBody = null!;
    private ToggleSwitch nightToggle = null!;
    private ToggleSwitch nightScheduleToggle = null!;
    private Slider nightWarmth = null!;
    private TextBlock nightWarmthValue = null!;
    private StackPanel nightTimes = null!;
    private TextBlock nightStart = null!;
    private TextBlock nightEnd = null!;
    private TextBlock nightStatus = null!;

    private sealed class HdrRow
    {
        public HdrRow(StackPanel panel, ToggleSwitch toggle, TextBlock status)
        {
            Panel = panel;
            Toggle = toggle;
            Status = status;
        }

        public StackPanel Panel { get; }

        public ToggleSwitch Toggle { get; }

        public TextBlock Status { get; }
    }

    private sealed class ColorField
    {
        public ColorField(Slider slider, TextBlock value, Func<ColorSettings, int> read, Action<ColorSettings, int> write)
        {
            Slider = slider;
            Value = value;
            Read = read;
            Write = write;
        }

        public Slider Slider { get; }

        public TextBlock Value { get; }

        public Func<ColorSettings, int> Read { get; }

        public Action<ColorSettings, int> Write { get; }
    }

    private void BuildDisplayBlocks()
    {
        previewTimer.Tick += PreviewTimer_Tick;
        BuildPreviewTray();

        (oledCard, oledBody) = DisplayCard("display.oled", "BlockOledTitle", "BlockOledDesc");
        oledBody.Children.Add(ButtonRow(
            DisplayButton("DisplayApply", "PdcPrimaryButtonStyle", () => PreviewColorAsync(ColorLooks.Oled, oledBody)),
            DisplayButton("DisplayNative", "PdcChipButtonStyle", ResetColorAsync)));

        (_, colorBody) = DisplayCard("display.color", "BlockColorTitle", "DisplayColorScope");
        colorControls = new StackPanel { Spacing = 10 };
        var looks = new StackPanel { Spacing = 4 };
        looks.Children.Add(ButtonRow(
            LookChip("DisplayNative", _ => new ColorSettings()),
            LookChip("DisplayLookCine", ColorLooks.Cine)));
        looks.Children.Add(ButtonRow(
            LookChip("DisplayLookVivo", ColorLooks.Vivid),
            LookChip("DisplayLookComodo", ColorLooks.Comfort)));
        colorControls.Children.Add(new Border { Child = looks, Style = Components.Style("PdcInsetStyle") });
        colorControls.Children.Add(ColorSlider("DisplaySaturation", 0, 200, color => color.Saturation, (color, value) => color.Saturation = value));
        var advanced = new StackPanel { Spacing = 10, Visibility = Visibility.Collapsed };
        advanced.Children.Add(ColorSlider("DisplayContrast", -60, 60, color => color.Contrast, (color, value) => color.Contrast = value));
        advanced.Children.Add(ColorSlider("DisplayBlack", -100, 100, color => color.Black, (color, value) => color.Black = value));
        advanced.Children.Add(ColorSlider("DisplayTemperature", -100, 100, color => color.Temperature, (color, value) => color.Temperature = value));
        advanced.Children.Add(ColorSlider("DisplayHue", -100, 100, color => color.Hue, (color, value) => color.Hue = value));
        advanced.Children.Add(ColorSlider("DisplayRed", 50, 150, color => color.GainRed, (color, value) => color.GainRed = value));
        advanced.Children.Add(ColorSlider("DisplayGreen", 50, 150, color => color.GainGreen, (color, value) => color.GainGreen = value));
        advanced.Children.Add(ColorSlider("DisplayBlue", 50, 150, color => color.GainBlue, (color, value) => color.GainBlue = value));
        var disclosure = new Button { Content = Localized("DisplayAdvanced"), Style = Components.Style("PdcInlineDisclosureButtonStyle") };
        disclosure.Click += (_, _) => advanced.Visibility = advanced.Visibility == Visibility.Visible ? Visibility.Collapsed : Visibility.Visible;
        colorControls.Children.Add(disclosure);
        colorControls.Children.Add(advanced);
        colorBody.Children.Add(colorControls);
        colorBody.Children.Add(colorStatus = StatusLine());

        // A preview from before the widget was reopened is still running and needs its buttons.
        colorBody.Children.Add(previewTray);

        (_, hdrBody) = DisplayCard("display.hdr", "BlockHdrTitle", "BlockHdrDesc");
        hdrBody.Children.Add(hdrStatus = StatusLine());

        BuildNightBlock();
        ShowDisplay();
    }

    private void BuildNightBlock()
    {
        (_, nightBody) = DisplayCard("display.night", "BlockNightTitle", "BlockNightDesc");
        nightBody.Children.Add(SwitchRow(Localized("BlockNightTitle"), out nightToggle));
        nightToggle.Toggled += (_, _) => ChangeNight(night => night.Enabled = nightToggle.IsOn);

        nightWarmthValue = new TextBlock { Style = Components.Style("PdcValueSmallStyle") };
        nightWarmth = new Slider { Minimum = 0, Maximum = 100, StepFrequency = 5, SmallChange = 5, IsTabStop = true, Style = Components.Style("PdcSliderStyle") };
        AutomationProperties.SetName(nightWarmth, Localized("NightWarmth"));
        nightWarmth.PreviewKeyDown += Slider_PreviewKeyDown;
        nightWarmth.ValueChanged += NightWarmth_ValueChanged;
        nightBody.Children.Add(LabeledSlider("NightWarmth", nightWarmthValue, nightWarmth));

        nightBody.Children.Add(SwitchRow(Localized("NightSchedule"), out nightScheduleToggle));
        nightScheduleToggle.Toggled += (_, _) => ChangeNight(night => night.ScheduleEnabled = nightScheduleToggle.IsOn);

        nightTimes = new StackPanel { Spacing = 8 };
        nightTimes.Children.Add(TimeRow("NightStart", out nightStart, (night, minutes) => night.Start = NightSchedule.Step(night.Start, minutes)));
        nightTimes.Children.Add(TimeRow("NightEnd", out nightEnd, (night, minutes) => night.End = NightSchedule.Step(night.End, minutes)));
        nightBody.Children.Add(nightTimes);
        nightBody.Children.Add(nightStatus = StatusLine());
    }

    private void BuildPreviewTray()
    {
        previewText = new TextBlock { Style = Components.Style("PdcMutedStyle"), TextWrapping = TextWrapping.WrapWholeWords };
        previewSave = DisplayButton("DisplaySave", "PdcPrimaryButtonStyle", SaveShownColorAsync);
        var body = new StackPanel { Spacing = 8 };
        body.Children.Add(new TextBlock { Text = Localized("DisplayUnsavedTitle"), Style = Components.Style("PdcBodyStrongStyle") });
        body.Children.Add(previewText);
        body.Children.Add(previewSave);
        body.Children.Add(DisplayButton("DisplayDiscard", "PdcChipButtonStyle", DiscardColorAsync));
        previewTray = new Border { Child = body, Visibility = Visibility.Collapsed, Style = Components.Style("PdcInsetPanelStyle") };
    }

    private (Border Card, StackPanel Body) DisplayCard(string tag, string title, string description)
    {
        var body = new StackPanel { Spacing = 10 };
        body.Children.Add(new TextBlock { Text = Localized(title), Style = Components.Style("PdcTitleStyle") });
        body.Children.Add(new TextBlock { Text = Localized(description), TextWrapping = TextWrapping.WrapWholeWords, Style = Components.Style("PdcMutedStyle") });
        var card = new Border { Tag = tag, Child = body, Style = Components.Style("PdcCardStyle") };
        BlockLibrary.Children.Add(card);
        return (card, body);
    }

    private static TextBlock StatusLine()
    {
        var line = new TextBlock { Visibility = Visibility.Collapsed, TextWrapping = TextWrapping.WrapWholeWords, Style = Components.Style("PdcCaptionStyle") };
        AutomationProperties.SetLiveSetting(line, AutomationLiveSetting.Polite);
        return line;
    }

    private static void ShowLine(TextBlock line, string? text)
    {
        line.Text = text ?? string.Empty;
        line.Visibility = text is null ? Visibility.Collapsed : Visibility.Visible;
    }

    private static Button DisplayButton(string label, string style, Func<Task> action)
    {
        var button = new Button { Content = Localized(label), Style = Components.Style(style), HorizontalAlignment = HorizontalAlignment.Stretch };
        button.Click += async (_, _) => await action();
        return button;
    }

    private static Grid ButtonRow(params Button[] buttons)
    {
        var row = new Grid { ColumnSpacing = 8 };
        foreach (var button in buttons)
        {
            Grid.SetColumn(button, row.ColumnDefinitions.Count);
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            row.Children.Add(button);
        }

        return row;
    }

    private static Grid SwitchRow(string label, out ToggleSwitch toggle)
    {
        toggle = new ToggleSwitch { IsTabStop = true, Style = Components.Style("PdcToggleStyle") };
        AutomationProperties.SetName(toggle, label);
        return LabeledRow(label, toggle);
    }

    private static Grid LabeledRow(string label, FrameworkElement value)
    {
        var row = new Grid { ColumnSpacing = 12 };
        row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        row.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        row.Children.Add(new TextBlock { Text = label, VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.WrapWholeWords, Style = Components.Style("PdcBodyStyle") });
        Grid.SetColumn(value, 1);
        row.Children.Add(value);
        return row;
    }

    private static StackPanel LabeledSlider(string label, TextBlock value, Slider slider)
    {
        var panel = new StackPanel();
        panel.Children.Add(LabeledRow(Localized(label), value));
        panel.Children.Add(slider);
        return panel;
    }

    private Button LookChip(string label, Func<bool, ColorSettings> look)
    {
        var chip = DisplayButton(label, "PdcSegmentButtonStyle", () => PreviewColorAsync(look(displayState.OledPanel), colorBody));
        lookChips.Add((chip, look));
        return chip;
    }

    private StackPanel ColorSlider(string label, int minimum, int maximum, Func<ColorSettings, int> read, Action<ColorSettings, int> write)
    {
        var value = new TextBlock { Style = Components.Style("PdcValueSmallStyle") };
        var slider = new Slider { Minimum = minimum, Maximum = maximum, StepFrequency = 1, SmallChange = 5, IsTabStop = true, Style = Components.Style("PdcSliderStyle") };
        AutomationProperties.SetName(slider, Localized(label));
        slider.PreviewKeyDown += Slider_PreviewKeyDown;
        slider.ValueChanged += ColorSlider_ValueChanged;
        colorFields.Add(new ColorField(slider, value, read, write));
        return LabeledSlider(label, value, slider);
    }

    private Grid TimeRow(string label, out TextBlock shown, Action<NightSettings, int> step)
    {
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6 };
        shown = new TextBlock { VerticalAlignment = VerticalAlignment.Center, Style = Components.Style("PdcValueSmallStyle") };
        buttons.Children.Add(TimeStep(label, "−", "NightEarlier", -NightTimeStep, step));
        buttons.Children.Add(shown);
        buttons.Children.Add(TimeStep(label, "+", "NightLater", NightTimeStep, step));
        return LabeledRow(Localized(label), buttons);
    }

    private const int NightTimeStep = 15;

    private Button TimeStep(string label, string sign, string name, int minutes, Action<NightSettings, int> step)
    {
        var button = new Button { Content = sign, Style = Components.Style("PdcChipButtonStyle"), MinWidth = 44 };
        AutomationProperties.SetName(button, string.Format(Localized(name), Localized(label)));
        button.Click += (_, _) => ChangeNight(night => step(night, minutes));
        return button;
    }

    private async void ColorSlider_ValueChanged(object sender, Windows.UI.Xaml.Controls.Primitives.RangeBaseValueChangedEventArgs args)
    {
        if (disposed || applyingDisplay)
        {
            return;
        }

        var color = ShownColor();
        foreach (var field in colorFields)
        {
            field.Value.Text = field.Read(color).ToString();
        }

        if (await colorDebounce.SettleAsync(DisplayDebounceDelay))
        {
            await PreviewColorAsync(color, colorBody);
        }
    }

    private async void NightWarmth_ValueChanged(object sender, Windows.UI.Xaml.Controls.Primitives.RangeBaseValueChangedEventArgs args)
    {
        if (disposed || applyingDisplay)
        {
            return;
        }

        var warmth = (int)Math.Round(args.NewValue);
        nightWarmthValue.Text = warmth.ToString();
        displayState.Night.Warmth = warmth;
        if (await warmthDebounce.SettleAsync(DisplayDebounceDelay))
        {
            await SendDisplayAsync(new DisplayRequest { Command = DisplayCommand.SetNight, Night = displayState.Night });
        }
    }

    private async void ChangeNight(Action<NightSettings> change)
    {
        if (disposed || applyingDisplay || displayState.Status == DisplayStatus.Unavailable)
        {
            return;
        }

        change(displayState.Night);
        warmthDebounce.Cancel();
        ShowDisplay();
        await SendDisplayAsync(new DisplayRequest { Command = DisplayCommand.SetNight, Night = displayState.Night });
    }

    private ColorSettings ShownColor()
    {
        var color = new ColorSettings();
        foreach (var field in colorFields)
        {
            field.Write(color, (int)Math.Round(field.Slider.Value));
        }

        return color;
    }

    private Task PreviewColorAsync(ColorSettings color, StackPanel host)
    {
        colorDebounce.Cancel();
        if (previewTray.Parent != host)
        {
            (previewTray.Parent as Panel)?.Children.Remove(previewTray);
            host.Children.Add(previewTray);
        }

        return SendDisplayAsync(new DisplayRequest { Command = DisplayCommand.PreviewColor, Color = color });
    }

    private Task ResetColorAsync() => SaveColorAsync(new ColorSettings());

    private Task SaveShownColorAsync() => SaveColorAsync(ShownColor());

    private Task SaveColorAsync(ColorSettings color)
    {
        colorDebounce.Cancel();
        return SendDisplayAsync(new DisplayRequest { Command = DisplayCommand.SaveColor, Color = color });
    }

    private Task DiscardColorAsync()
    {
        colorDebounce.Cancel();
        return SendDisplayAsync(new DisplayRequest { Command = DisplayCommand.DiscardColor });
    }

    private Task RefreshDisplayAsync()
    {
        if (DateTimeOffset.UtcNow < nextDisplayRefresh || displayGate.CurrentCount == 0 || colorDebounce.IsWaiting || warmthDebounce.IsWaiting)
        {
            return Task.CompletedTask;
        }

        return SendDisplayAsync(new DisplayRequest { Command = DisplayCommand.Get });
    }

    private void FlushDisplay()
    {
        colorDebounce.Cancel();
        warmthDebounce.Flush();
        previewTimer.Stop();
        nextDisplayRefresh = DateTimeOffset.MinValue;
        displayVisit++;
    }

    private async Task SendDisplayAsync(DisplayRequest request)
    {
        var visit = displayVisit;
        DisplayResponse response;
        await displayGate.WaitAsync();
        try
        {
            response = await displayClient.SendAsync(request);
        }
        catch (Exception exception)
        {
            CrashLog.Write("display", exception);
            response = DisplayResponse.Failed(DisplayStatus.Unavailable, "display_failed");
        }
        finally
        {
            displayGate.Release();
        }

        // A newer change is already on its way: showing this answer would move the slider under the person's finger.
        if (disposed || visit != displayVisit || displayGate.CurrentCount == 0 || colorDebounce.IsWaiting || warmthDebounce.IsWaiting)
        {
            return;
        }

        if (response.Status == DisplayStatus.Unavailable)
        {
            response.OledPanel = displayState.OledPanel;
        }

        nextDisplayRefresh = DateTimeOffset.UtcNow + DisplayRefreshInterval;
        lastDisplayCommand = request.Command;
        displayState = response;
        if (response.PreviewSeconds is int seconds)
        {
            previewEnds = DateTimeOffset.UtcNow.AddSeconds(seconds);
            previewTimer.Start();
        }
        else
        {
            previewTimer.Stop();
        }

        ShowDisplay();
    }

    private async void PreviewTimer_Tick(object sender, object args)
    {
        ShowPreviewCountdown();
        if (DateTimeOffset.UtcNow >= previewEnds)
        {
            previewTimer.Stop();
            await SendDisplayAsync(new DisplayRequest { Command = DisplayCommand.Get });
        }
    }

    private void ShowPreviewCountdown() =>
        previewText.Text = string.Format(Localized("DisplayUnsavedDesc"), Math.Max(0, (int)Math.Ceiling((previewEnds - DateTimeOffset.UtcNow).TotalSeconds)));

    private void ShowDisplay()
    {
        var state = displayState;
        var reachable = state.Status != DisplayStatus.Unavailable;
        applyingDisplay = true;
        try
        {
            ShowColor(state, reachable && state.ColorAvailable);
            ShowHdr(state, reachable);
            ShowNight(state, reachable && state.ColorAvailable);
        }
        finally
        {
            applyingDisplay = false;
        }
    }

    private void ShowColor(DisplayResponse state, bool enabled)
    {
        oledCard.Visibility = state.OledPanel ? Visibility.Collapsed : Visibility.Visible;
        SetEnabled(oledBody, enabled);
        SetEnabled(colorBody, enabled);
        foreach (var field in colorFields)
        {
            var value = field.Read(state.Color);
            field.Slider.Value = value;
            field.Value.Text = enabled ? value.ToString() : "—";
        }

        foreach (var (chip, look) in lookChips)
        {
            Components.MarkOption(chip, enabled && ColorLooks.Same(state.Color, look(state.OledPanel)));
        }

        var previewing = enabled && state.PreviewSeconds is not null;
        if (!previewing && previewTray.Visibility == Visibility.Visible &&
            FocusManager.GetFocusedElement() is DependencyObject focused && IsInside(focused, previewTray))
        {
            // Hiding a focused button leaves the gamepad with nothing selected.
            lookChips[0].Chip.Focus(FocusState.Programmatic);
        }

        previewTray.Visibility = previewing ? Visibility.Visible : Visibility.Collapsed;
        if (previewing)
        {
            ShowPreviewCountdown();
        }

        ShowLine(colorStatus, !enabled ? Localized("DisplayUnavailable")
            : state.ColorHeld ? Localized("DisplayColorHeld")
            : lastDisplayCommand != DisplayCommand.SetNight && state.ErrorCode is "color_not_confirmed" or "display_not_saved" ? Localized("DisplayNotApplied")
            : null);
    }

    private void ShowHdr(DisplayResponse state, bool enabled)
    {
        foreach (var gone in new List<string>(hdrRows.Keys))
        {
            if (enabled && state.ScreensKnown && !Array.Exists(state.Screens, screen => screen.Id == gone))
            {
                hdrBody.Children.Remove(hdrRows[gone].Panel);
                hdrRows.Remove(gone);
            }
        }

        foreach (var row in hdrRows.Values)
        {
            row.Toggle.IsEnabled = enabled && state.ScreensKnown;
        }

        foreach (var screen in state.Screens)
        {
            if (!hdrRows.TryGetValue(screen.Id, out var row))
            {
                hdrRows[screen.Id] = row = AddHdrRow(screen);
            }

            row.Toggle.IsOn = screen.Enabled;
            ShowLine(row.Status, screen.Enabled && !screen.Active ? Localized("HdrHeldBack") : null);
        }

        ShowLine(hdrStatus, !enabled || !state.ScreensKnown ? Localized("DisplayUnavailable")
            : state.Screens.Length == 0 ? Localized("HdrNone")
            : state.ErrorCode is "hdr_rejected" or "hdr_not_confirmed" ? Localized("DisplayNotApplied")
            : null);
    }

    private HdrRow AddHdrRow(HdrScreen screen)
    {
        var id = screen.Id;
        var panel = new StackPanel { Spacing = 4 };
        var status = StatusLine();
        panel.Children.Add(SwitchRow(screen.Name.Length > 0 ? screen.Name : Localized("HdrUnnamed"), out var toggle));
        panel.Children.Add(status);
        toggle.Toggled += (sender, _) => ChangeHdr(id, ((ToggleSwitch)sender).IsOn);
        hdrBody.Children.Insert(hdrBody.Children.IndexOf(hdrStatus), panel);
        return new HdrRow(panel, toggle, status);
    }

    private async void ChangeHdr(string screen, bool enabled)
    {
        if (disposed || applyingDisplay)
        {
            return;
        }

        // The switch stays enabled: turning it off would take the focus away from the gamepad.
        ShowLine(hdrRows[screen].Status, Localized("StatusApplying"));
        await SendDisplayAsync(new DisplayRequest { Command = DisplayCommand.SetHdr, Screen = screen, Enabled = enabled });
    }

    private void ShowNight(DisplayResponse state, bool enabled)
    {
        var night = state.Night;
        SetEnabled(nightBody, enabled);
        nightToggle.IsOn = night.Enabled;
        nightScheduleToggle.IsOn = night.ScheduleEnabled;
        nightWarmth.Value = night.Warmth;
        nightWarmthValue.Text = enabled ? night.Warmth.ToString() : "—";
        nightStart.Text = NightSchedule.Clock(night.Start);
        nightEnd.Text = NightSchedule.Clock(night.End);
        nightTimes.Visibility = night.ScheduleEnabled ? Visibility.Visible : Visibility.Collapsed;
        ShowLine(nightStatus, !enabled ? Localized("DisplayUnavailable")
            : !night.Enabled ? null
            : state.ColorHeld ? Localized("DisplayColorHeld")
            : lastDisplayCommand == DisplayCommand.SetNight && state.ErrorCode is not null ? Localized("DisplayNotApplied")
            : night.Warmth == 0 ? null
            : Localized(state.NightActive ? "NightOnNow" : "NightOffNow"));
    }

    private void SetEnabled(Panel panel, bool enabled)
    {
        foreach (var child in panel.Children)
        {
            switch (child)
            {
                case Control control:
                    control.IsEnabled = enabled;
                    break;
                case Panel inner:
                    SetEnabled(inner, enabled);
                    break;
                case Border { Child: Panel framed } border when border != previewTray:
                    SetEnabled(framed, enabled);
                    break;
            }
        }
    }
}
