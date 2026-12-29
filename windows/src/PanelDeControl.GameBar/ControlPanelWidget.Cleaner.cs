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

    private void BuildCleanerBlock()
    {
        (_, cleanerBody) = DisplayCard("cleaner.steamCache", "BlockSteamCacheTitle", "BlockSteamCacheDesc");
        cacheList = new StackPanel { Spacing = 10 };
        cleanerBody.Children.Add(cacheList);
        cleanerBody.Children.Add(cleanerStatus = StatusLine());
    }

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
            : response.Status == CleanerStatus.Cleaned ? string.Format(Localized(response.KeptFiles > 0 ? "CleanerKept" : "CleanerFreed"), freed)
            : response.Items.Length == 0 ? Localized("CleanerEmpty")
            : null);
    }

    private void ShowCacheRows(CacheItem[] items)
    {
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
        var clean = DisplayButton("CleanerClean", "PdcChipButtonStyle", () => SendCleanerAsync(new CleanerRequest { Command = CleanerCommand.Clean, Ids = new[] { id } }, "CleanerCleaning"));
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
