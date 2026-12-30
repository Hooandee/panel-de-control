using System.Diagnostics;
using System.Globalization;
using System.Runtime.Versioning;
using System.Text;
using System.Text.Json;
using PanelDeControl.Core.Hud;
using PanelDeControl.Hardware.Themes;
using PanelDeControl.Hardware.Upscalers;
using HudSurface = PanelDeControl.Hardware.Upscalers.InGameOverlayWindow.HudSurface;

namespace PanelDeControl.Hardware.Hud;

[SupportedOSPlatform("windows")]
internal sealed class HudController(HudSettingsStore store, HudGameReader games, HudFrameGen frameGen,
    HudBackgrounds backgrounds, Func<bool> gameBarOpen)
{
    private readonly HudInput input = new();
    private readonly AllyMacroButtons macroButtons = new();
    private volatile int foregroundGame;
    private readonly object gate = new();
    private readonly PackagedWidgetClientValidator client = new();
    private volatile HudSurface? surface;
    private string locale = CultureInfo.CurrentUICulture.Name;
    private long retryAt;

    internal async Task ServeAsync(CancellationToken token)
    {
        while (!token.IsCancellationRequested)
        {
            await using var pipe = await PipeInstances.CreateAsync(
                PackageNamedPipeServerFactory.CreateControl, @"LOCAL\PanelDeControl.Hud", token);
            using var clientRelease = PipeClientRelease.For(pipe);
            await pipe.WaitForConnectionAsync(token);
            if (!client.IsTrusted(pipe))
            {
                continue;
            }
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(token);
            timeout.CancelAfter(TimeSpan.FromSeconds(5));
            try
            {
                byte[] buffer = new byte[64];
                for (int i = 0; i < buffer.Length; i++)
                {
                    await pipe.ReadExactlyAsync(buffer.AsMemory(i, 1), timeout.Token);
                    if (buffer[i] == 10)
                    {
                        var command = Encoding.ASCII.GetString(buffer, 0, i);
                        if (command.StartsWith("edit ", StringComparison.Ordinal))
                        {
                            timeout.CancelAfter(TimeSpan.FromSeconds(16));
                        }
                        var reply = await CommandAsync(command, timeout.Token);
                        await pipe.WriteAsync(Encoding.ASCII.GetBytes(reply + "\n"), timeout.Token);
                        // Disconnecting drops a reply the client has not read yet; it closes once it has.
                        timeout.CancelAfter(TimeSpan.FromSeconds(1));
                        _ = await pipe.ReadAsync(buffer.AsMemory(0, 1), timeout.Token);
                        break;
                    }
                }
            }
            catch (Exception ex) when (ex is IOException or OperationCanceledException or UnauthorizedAccessException)
            {
                CompanionLog.Write("hud.pipe", ex.GetType().Name);
            }
        }
    }

    internal async Task<string> CommandAsync(string command, CancellationToken token)
    {
        if (command == "edit" || command.StartsWith("edit ", StringComparison.Ordinal))
        {
            HudSurface editor;
            lock (gate)
            {
                if (command.Length > 5)
                {
                    locale = command[5..];
                }
                if (surface is { Editor: true } current && !current.Closed.IsCompleted)
                {
                    editor = current;
                    editor.Activate();
                }
                else
                {
                    editor = Open(true, GameBarFocusReturner.GetForegroundWindow());
                }
            }
            try
            {
                await editor.Ready.WaitAsync(token);
            }
            catch (OperationCanceledException)
            {
                editor.Dispose();
                return "error";
            }
        }
        else if (command is "on" or "off")
        {
            lock (gate)
            {
                if (surface is { Editor: true } active && !active.Closed.IsCompleted)
                {
                    active.Activate();
                    return "error";
                }
                var settings = store.SetEnabled(command == "on");
                surface?.Send(new { type = "settings", settings = settings.Json, locale });
            }
        }
        else if (command != "get")
        {
            return "error";
        }
        if (store.Current.Enabled && Environment.TickCount64 < Interlocked.Read(ref retryAt))
        {
            return "error";
        }
        return store.Current.Enabled ? "on" : "off";
    }

    private HudSurface Open(bool editor, IntPtr window)
    {
        surface?.Dispose();
        var view = new HudSurface(editor, window, games.RunningGame?.Window ?? IntPtr.Zero, gameBarOpen,
            () => new { type = "init", mode = editor ? "editor" : "overlay", settings = store.Current.Json, locale,
                macroButtons = editor && AllyMacroButtons.Present() },
            Save, backgrounds.Respond);
        surface = view;
        view.Start();
        return view;
    }

    private object Save(JsonElement message)
    {
        int requestId = message.GetProperty("requestId").GetInt32();
        try
        {
            var next = store.Save(message.GetProperty("settings").GetRawText());
            return new { type = "settings", requestId, settings = next.Json, locale };
        }
        catch (Exception ex)
        {
            CompanionLog.Write("hud.save", ex.GetType().Name);
            return new { type = "saveError", requestId };
        }
    }

    internal async Task RunAsync(CancellationToken token)
    {
        using var lifetime = CancellationTokenSource.CreateLinkedTokenSource(token);
        try
        {
            var monitor = MonitorAsync(lifetime.Token);
            var shortcuts = ShortcutsAsync(lifetime.Token);
            await Task.WhenAny(monitor, shortcuts);
            lifetime.Cancel();
            await Task.WhenAll(monitor, shortcuts);
        }
        finally
        {
            macroButtons.Release();
            lock (gate)
            {
                surface?.Dispose();
                surface = null;
            }
        }
    }

    private async Task ShortcutsAsync(CancellationToken token)
    {
        while (!token.IsCancellationRequested)
        {
            var settings = store.Current;
            var editor = surface is { Editor: true } view && !view.Closed.IsCompleted ? view : null;
            // Recording can only tell M1 from M2 while both send their own key.
            macroButtons.Keep(editor?.Recording == true
                ? MacroButton.M1 | MacroButton.M2 : AllyMacroButtons.In(settings.Shortcut), foregroundGame);
            if (input.Pressed(settings.Shortcut))
            {
                lock (gate)
                {
                    if (surface is { Editor: true } open)
                    {
                        open.Activate();
                    }
                    else
                    {
                        try
                        {
                            store.SetEnabled(!store.Current.Enabled);
                        }
                        catch (Exception ex)
                        {
                            CompanionLog.Write("hud.toggle", ex.GetType().Name);
                        }
                    }
                }
            }
            await Task.Delay(settings.Shortcut is null && editor is null ? 500 : 32, token);
        }
    }

    private async Task MonitorAsync(CancellationToken token)
    {
        HudSurface? subscribed = null;
        int rate = 0;
        int? process = null;
        long lookedAt = 0;
        CancellationTokenSource? stream = null;
        Task? reader = null;
        try
        {
            while (!token.IsCancellationRequested)
            {
                await Task.Delay(200, token);
                HudGame? game = null;
                // With the HUD off, a slower look still tells the editor which game it was opened from.
                if (store.Current.Enabled || Environment.TickCount64 - lookedAt >= 1000)
                {
                    lookedAt = Environment.TickCount64;
                    try
                    {
                        game = games.Read();
                        foregroundGame = game?.Pid ?? 0;
                    }
                    catch (Exception ex)
                    {
                        CompanionLog.Write("hud.foreground", ex.GetType().Name);
                    }
                }

                HudSurface? view;
                lock (gate)
                {
                    if (surface is { } old && old.Closed.IsCompleted)
                    {
                        if (old.Failed)
                        {
                            retryAt = Environment.TickCount64 + 15000;
                        }
                        surface = null;
                    }
                    if (surface?.Editor == true)
                    {
                        game = games.RunningGame;
                    }
                    else if (!store.Current.Enabled || game is null || surface?.Target != game.Window)
                    {
                        surface?.Dispose();
                        surface = null;
                        if (game is not null && store.Current.Enabled && Environment.TickCount64 >= retryAt)
                        {
                            Open(false, game.Window);
                        }
                    }
                    view = surface;
                }

                if (subscribed == view && (view is null || (rate == store.Current.Rate &&
                    game?.Pid == process && reader?.IsCompleted == false)))
                {
                    continue;
                }
                if (stream is not null)
                {
                    stream.Cancel();
                    await reader!;
                    stream.Dispose();
                    stream = null;
                }
                subscribed = view;
                process = game?.Pid;
                if (view is not null)
                {
                    rate = store.Current.Rate;
                    stream = CancellationTokenSource.CreateLinkedTokenSource(token);
                    var stop = stream.Token;
                    reader = Task.Run(() => SubscribeAsync(view, game, rate, stop));
                }
            }
        }
        finally
        {
            stream?.Cancel();
            stream?.Dispose();
        }
    }

    private static double Now => (double)Stopwatch.GetTimestamp() / Stopwatch.Frequency;

    private async Task SubscribeAsync(HudSurface view, HudGame? game, int rate, CancellationToken token)
    {
        var capabilities = new Dictionary<string, bool>();
        var failures = 0;
        void Publish(HudSample sample)
        {
            var elapsed = game is null ? (double?)null : Math.Round(Math.Max(0, HudGameReader.AwakeSeconds - game.Started));
            sample.Values["session"] = elapsed;
            sample.Values["playtime"] = game?.PlayedMinutes * 60d + elapsed;
            HudCapabilities.Update(capabilities, sample, view.Editor);
            var generator = game is null ? null : frameGen.Read(game.Image, game.Pid);
            view.Sample(JsonSerializer.Serialize(new
            {
                type = "snapshot",
                capabilities,
                snapshot = new
                {
                    at = sample.At,
                    appid = game?.AppId,
                    values = sample.Values,
                    series = new { fps = sample.Fps, frametime = sample.Frametime },
                    sources = new { fps = sample.Frametime.Length > 0 ? "etw" : "missing" },
                    batteryDetail = new { status = sample.BatteryStatus, seconds = sample.Values.GetValueOrDefault("battery_time") },
                    framegen = generator is null ? null : new { model = generator },
                },
            }));
        }
        while (!token.IsCancellationRequested)
        {
            try
            {
                await HudStream.ReceiveAsync(game?.Pid ?? 0, rate, sample =>
                {
                    failures = 0;
                    Publish(sample);
                }, token);
            }
            catch (Exception ex) when (!token.IsCancellationRequested)
            {
                CompanionLog.Write("hud.stream", ex.GetType().Name);
                // The service may still be letting go of the previous subscription.
                var retry = ++failures == 1;
                if (!retry)
                {
                    Publish(new HudSampler().Snapshot(Now, null));
                }
                await Task.WhenAny(Task.Delay(retry ? 250 : 2000, token), view.Closed);
                if (view.Closed.IsCompleted)
                {
                    return;
                }
            }
            catch (Exception) when (token.IsCancellationRequested)
            {
                return;
            }
        }
    }
}
