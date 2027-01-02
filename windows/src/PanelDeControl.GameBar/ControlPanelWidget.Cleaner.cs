using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using PanelDeControl.Core.Cleaner;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Automation;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Input;

namespace PanelDeControl.GameBar;

public sealed partial class ControlPanelWidget
{
    private readonly CleanerClient cleanerClient = new();
    private readonly Dictionary<string, (Grid Row, TextBlock Size, Button Clean)> cacheRows = new();
    private StackPanel cleanerBody = null!;
    private StackPanel cacheList = null!;
    private TextBlock cleanerStatus = null!;
    private bool cleanerBusy;
    private Border cleanerConfirm = null!;
    private TextBlock cleanerConfirmTitle = null!;
    private TextBlock cleanerConfirmText = null!;
    private Button cleanerCancel = null!;
    private string? confirmingCache;

    private void BuildCleanerBlock()
    {
        (_, cleanerBody) = DisplayCard("cleaner.steamCache", "BlockSteamCacheTitle", "BlockSteamCacheDesc");
        cacheList = new StackPanel { Spacing = 10 };
        cleanerBody.Children.Add(cacheList);
        cleanerBody.Children.Add(cleanerStatus = StatusLine());

        cleanerConfirmTitle = new TextBlock { TextWrapping = TextWrapping.WrapWholeWords, Style = Components.Style("PdcBodyStrongStyle") };
        cleanerConfirmText = new TextBlock { TextWrapping = TextWrapping.WrapWholeWords, Style = Components.Style("PdcMutedStyle") };
        cleanerCancel = DisplayButton("CleanerCancel", "PdcChipButtonStyle", () => { CloseCacheConfirmation(); return Task.CompletedTask; });
        var confirm = new StackPanel { Spacing = 8 };
        confirm.Children.Add(cleanerConfirmTitle);
        confirm.Children.Add(cleanerConfirmText);
        confirm.Children.Add(DisplayButton("CleanerClean", "PdcDangerButtonStyle", CleanConfirmedCacheAsync));
        confirm.Children.Add(cleanerCancel);
        cleanerConfirm = new Border { Child = confirm, Style = Components.Style("PdcInsetPanelStyle") };
    }

    /// <summary>A cache every game shares is much bigger than it looks from one row, so it is asked first.</summary>
    private void ConfirmCache(string id, string name)
    {
        if (cleanerBusy)
        {
            return;
        }

        cacheList.Children.Remove(cleanerConfirm);
        confirmingCache = id;
        cleanerConfirmTitle.Text = string.Format(Localized("CleanerConfirmTitle"), name);
        cleanerConfirmText.Text = string.Format(Localized("CleanerConfirmDesc"), cacheRows[id].Size.Text);
        cacheList.Children.Insert(cacheList.Children.IndexOf(cacheRows[id].Row) + 1, cleanerConfirm);
        cacheList.UpdateLayout();
        cleanerCancel.Focus(FocusState.Programmatic);
    }

    private string? CloseCacheConfirmation()
    {
        var id = confirmingCache;
        confirmingCache = null;
        if (id is not null && cacheRows.TryGetValue(id, out var row))
        {
            row.Clean.Focus(FocusState.Programmatic);
        }

        cacheList.Children.Remove(cleanerConfirm);
        return id;
    }

    private Task CleanConfirmedCacheAsync() => CloseCacheConfirmation() is { } id ? CleanCacheAsync(id) : Task.CompletedTask;

    private Task CleanCacheAsync(string id) =>
        SendCleanerAsync(new CleanerRequest { Command = CleanerCommand.Clean, Ids = new[] { id } }, "CleanerCleaning");

    private Task ScanCachesAsync() => SendCleanerAsync(new CleanerRequest { Command = CleanerCommand.Scan }, "CleanerScanning");

    private async Task SendCleanerAsync(CleanerRequest request, string progress)
    {
        if (cleanerBusy || disposed)
        {
            return;
        }

        cleanerBusy = true;
        ShowLine(cleanerStatus, Localized(progress));
        CleanerResponse response;
        try
        {
            response = await cleanerClient.SendAsync(request);
        }
        catch (Exception exception)
        {
            CrashLog.Write("cleaner", exception);
            response = CleanerResponse.Failed(CleanerStatus.Unavailable, "cleaner_failed");
        }
        finally
        {
            cleanerBusy = false;
        }

        if (!disposed)
        {
            ShowCaches(response);
        }
    }

    private void ShowCaches(CleanerResponse response)
    {
        if (response.Status != CleanerStatus.Unavailable)
        {
            ShowCacheRows(response.Items);
        }

        var freed = SizeText(response.RemovedBytes);
        ShowLine(cleanerStatus, response.Status == CleanerStatus.Unavailable ? Localized("CleanerUnavailable")
            : response.GameRunning ? Localized("CleanerGameRunning")
            : response.ErrorCode == "cleaner_list_changed" ? Localized("CleanerListChanged")
            : response.ErrorCode == "cleaner_unfinished" ? string.Format(Localized("CleanerUnfinished"), freed)
            : response.Status == CleanerStatus.Cleaned ? string.Format(Localized(response.KeptFiles > 0 ? "CleanerKept" : "CleanerFreed"), freed)
            : response.Items.Length == 0 ? Localized("CleanerEmpty")
            : null);
    }

    private void ShowCacheRows(CacheItem[] items)
    {
        if (confirmingCache is not null)
        {
            CloseCacheConfirmation();
        }

        var focusLost = false;
        foreach (var gone in cacheRows.Keys.Except(items.Select(item => item.Id)).ToArray())
        {
            focusLost |= ReferenceEquals(FocusManager.GetFocusedElement(), cacheRows[gone].Clean);
            cacheList.Children.Remove(cacheRows[gone].Row);
            cacheRows.Remove(gone);
        }

        foreach (var item in items)
        {
            if (!cacheRows.TryGetValue(item.Id, out var row))
            {
                cacheRows[item.Id] = row = AddCacheRow(item);
            }

            row.Size.Text = SizeText(item.Bytes);
        }

        if (focusLost)
        {
            // The cleaned row is gone, and the gamepad needs somewhere to stay.
            (cacheRows.Values.Select(row => row.Clean).FirstOrDefault() ?? RefreshButton).Focus(FocusState.Programmatic);
        }
    }

    private (Grid Row, TextBlock Size, Button Clean) AddCacheRow(CacheItem item)
    {
        var id = item.Id;
        var name = item.Kind switch
        {
            CacheKind.Driver => string.Format(Localized("CleanerDriver"), item.Name),
            CacheKind.DirectX => Localized("CleanerDirectX"),
            _ => item.Name.Length > 0 ? item.Name : Localized("CleanerUnknownGame"),
        };
        var size = new TextBlock { VerticalAlignment = VerticalAlignment.Center, Style = Components.Style("PdcValueSmallStyle") };
        var clean = DisplayButton("CleanerClean", "PdcChipButtonStyle", () =>
        {
            if (item.Kind == CacheKind.Steam)
            {
                return CleanCacheAsync(id);
            }

            ConfirmCache(id, name);
            return Task.CompletedTask;
        });
        AutomationProperties.SetName(clean, string.Format(Localized("CleanerCleanName"), name));
        var values = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 12 };
        values.Children.Add(size);
        values.Children.Add(clean);
        var row = LabeledRow(name, values);
        cacheList.Children.Add(row);
        return (row, size, clean);
    }

    private static string SizeText(long bytes) =>
        bytes >= 1_000_000_000 ? $"{bytes / 1e9:0.#} GB" : bytes >= 1_000_000 ? $"{bytes / 1e6:0} MB" : $"{Math.Ceiling(bytes / 1e3):0} KB";
}
