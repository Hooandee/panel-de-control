using System.IO.Pipes;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using PanelDeControl.Core.Themes;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class ProductAnalyticsTests
{
    [Fact]
    public async Task SilentRefreshReportsRecoveryOnceWithoutInventingAVisitOrAnEmptyInventory()
    {
        var root = Directory.CreateTempSubdirectory();
        try
        {
            var received = new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously);
            var analytics = new ProductAnalytics(root.FullName, true, (batch, _) =>
            {
                received.TrySetResult(JsonSerializer.Serialize(batch));
                return Task.CompletedTask;
            });
            var response = new ThemesResponse
            {
                Connection = ThemesConnection.Connected,
                ReadbackTimedOut = true,
                Themes = [new() { Name = "loop", OfficialId = "hooandee-loop", InstalledVersion = "1",
                    Enabled = true, PagesExpected = 1, PagesApplied = 1 }],
            };
            analytics.Observe(ThemesRequest.SetEnabled("loop", true), response);
            analytics.Observe(ThemesRequest.Get(), new ThemesResponse { Status = ThemesResponseStatus.Fault });
            response.ReadbackTimedOut = false;
            for (var i = 0; i < 50; i++) analytics.Observe(ThemesRequest.Get(), response);
            analytics.Observe(ThemesRequest.Uninstall("loop"), new ThemesResponse());
            using var batch = JsonDocument.Parse(await received.Task.WaitAsync(TimeSpan.FromSeconds(5)));
            Assert.Equal(new[] { "theme_activated", "theme_state_changed", "theme_uninstalled" },
                batch.RootElement.EnumerateArray().Select(e => e.GetProperty("event").GetString()));
            var recovery = batch.RootElement[1].GetProperty("properties");
            Assert.Equal("applied", recovery.GetProperty("theme_state").GetString());
            Assert.False(recovery.TryGetProperty("section", out _));
        }
        finally
        {
            root.Delete(true);
        }
    }

    [Fact]
    public async Task SettingsBypassesInventoryAndFailedOptOutRemainsVisibleUntilSaved()
    {
        var root = Directory.CreateTempSubdirectory();
        try
        {
            var received = new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously);
            var analytics = new ProductAnalytics(root.FullName, true, (batch, _) =>
            {
                received.TrySetResult(JsonSerializer.Serialize(batch));
                return Task.CompletedTask;
            });
            var name = "pa-" + Guid.NewGuid().ToString("N")[..12];
            var server = new ThemesPipeServer(name, null!, pipe =>
                new NamedPipeServerStream(pipe, PipeDirection.InOut, 1, PipeTransmissionMode.Byte, PipeOptions.Asynchronous))
            {
                Analytics = analytics
            };
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(5));
            async Task<ThemesResponse> Send(ThemesRequest request)
            {
                var serving = server.RunOnceAsync(timeout.Token);
                await using var client = new NamedPipeClientStream(".", name, PipeDirection.InOut, PipeOptions.Asynchronous);
                await client.ConnectAsync(timeout.Token);
                using var reader = new StreamReader(client);
                await client.WriteAsync(Encoding.UTF8.GetBytes(ThemesWireCodec.SerializeRequest(request) + "\n"), timeout.Token);
                var line = await reader.ReadLineAsync(timeout.Token);
                await serving;
                Assert.True(line?.Length < 1024);
                return ThemesWireCodec.DeserializeResponse(line!);
            }

            analytics.Observe(ThemesRequest.Get(), new ThemesResponse
            {
                Themes = [new() { Name = new string('x', ThemesWireCodec.MaximumResponseLength + 1),
                    OfficialId = "hooandee-loop", InstalledVersion = "1" }],
            });
            Assert.True((await Send(ThemesRequest.GetUsageAnalytics())).UsageAnalytics);
            analytics.Observe(ThemesRequest.Install("hooandee-loop", "2"), new ThemesResponse { Status = ThemesResponseStatus.Fault });
            using var batch = JsonDocument.Parse(await received.Task.WaitAsync(timeout.Token));
            Assert.Equal(new[] { "section_viewed", "theme_update_failed" },
                batch.RootElement.EnumerateArray().Select(e => e.GetProperty("event").GetString()));
            Assert.Equal("settings", batch.RootElement[0].GetProperty("properties").GetProperty("section").GetString());
            Assert.DoesNotContain("installed_themes", batch.RootElement.GetRawText());
            Assert.DoesNotContain("theme_state", batch.RootElement.GetRawText());

            var marker = Directory.CreateDirectory(Path.Combine(root.FullName, "analytics-disabled"));
            foreach (var request in new[] { ThemesRequest.SetUsageAnalytics(false), ThemesRequest.GetUsageAnalytics() })
            {
                var response = await Send(request);
                Assert.Equal(ThemesResponseStatus.Rejected, response.Status);
                Assert.False(response.UsageAnalytics);
                Assert.False(response.PendingUsageAnalytics);
                Assert.False(analytics.Enabled);
            }
            marker.Delete();
            await Send(ThemesRequest.SetUsageAnalytics(false));
            var saved = await Send(ThemesRequest.GetUsageAnalytics());
            Assert.Equal(ThemesResponseStatus.Ok, saved.Status);
            Assert.False(saved.UsageAnalytics);
            Assert.Null(saved.PendingUsageAnalytics);
            Assert.True(File.Exists(marker.FullName));
        }
        finally
        {
            root.Delete(true);
        }
    }

    [Fact]
    public async Task ReactivationHasIndependentDeliveryAndSessionButKeepsIdentityAndLateReceipt()
    {
        var root = Directory.CreateTempSubdirectory();
        var release = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        try
        {
            var batches = System.Threading.Channels.Channel.CreateUnbounded<JsonElement>();
            string? receipt = null;
            var deliveries = 0;
            var analytics = new ProductAnalytics(root.FullName, true, (batch, _) =>
            {
                var number = Interlocked.Increment(ref deliveries);
                batches.Writer.TryWrite(JsonSerializer.SerializeToElement(batch));
                return number == 2 ? release.Task : Task.CompletedTask;
            }, readInstall: () => (receipt, "1.0.0.0"));
            async Task<JsonElement> Visit(string section)
            {
                analytics.Observe(ThemesRequest.Get(section), new ThemesResponse());
                var batch = await batches.Reader.ReadAsync().AsTask().WaitAsync(TimeSpan.FromSeconds(5));
                var view = Assert.Single(batch.EnumerateArray());
                Assert.Equal("section_viewed", view.GetProperty("event").GetString());
                return view.GetProperty("properties");
            }
            var first = await Visit("system");
            Assert.False(first.TryGetProperty("install_kind", out _));
            receipt = $"1.0.0.0|2026-12|repair|{Guid.NewGuid()}";
            var old = await Visit("themes");
            Assert.Equal("repair", old.GetProperty("install_kind").GetString());
            analytics.Observe(ThemesRequest.Get("audio"), new ThemesResponse());
            analytics.SetEnabled(false);
            analytics.SetEnabled(true);
            var current = await Visit("system");
            Assert.Equal(first.GetProperty("distinct_id").GetString(), current.GetProperty("distinct_id").GetString());
            Assert.NotEqual(first.GetProperty("$session_id").GetString(), current.GetProperty("$session_id").GetString());
            Assert.False(current.TryGetProperty("install_kind", out _));
            release.SetResult();
            var next = await Visit("themes");
            Assert.Equal(current.GetProperty("$session_id").GetString(), next.GetProperty("$session_id").GetString());
            Assert.False(next.TryGetProperty("install_kind", out _));
        }
        finally
        {
            release.TrySetResult();
            root.Delete(true);
        }
    }

    [Fact]
    public async Task InstallWhileDisabledStaysDiscardedAcrossRestartButNextUpdateIsReported()
    {
        var root = Directory.CreateTempSubdirectory();
        try
        {
            var identity = Guid.NewGuid().ToString();
            File.WriteAllText(Path.Combine(root.FullName, "analytics-id"), identity);
            File.WriteAllText(Path.Combine(root.FullName, "analytics-disabled"), "");
            var batches = System.Threading.Channels.Channel.CreateUnbounded<JsonElement>();
            var version = "1.0.0.0";
            var receipt = $"{version}|2026-12|update|{Guid.NewGuid()}";
            ProductAnalytics Start() => new(root.FullName, true, (batch, _) =>
            {
                batches.Writer.TryWrite(JsonSerializer.SerializeToElement(batch));
                return Task.CompletedTask;
            }, readInstall: () => (receipt, version));
            async Task<JsonElement> Open(ProductAnalytics analytics, string section = "system")
            {
                analytics.Observe(ThemesRequest.Get(section), new ThemesResponse());
                var batch = await batches.Reader.ReadAsync().AsTask().WaitAsync(TimeSpan.FromSeconds(5));
                var properties = batch[0].GetProperty("properties");
                Assert.Equal(identity, properties.GetProperty("distinct_id").GetString());
                return properties;
            }

            var disabled = Start();
            Assert.False(disabled.Enabled);
            disabled.SetEnabled(true);
            Assert.False((await Open(disabled)).TryGetProperty("install_kind", out _));
            Assert.False((await Open(Start())).TryGetProperty("install_kind", out _));
            version = "2.0.0.0";
            receipt = $"{version}|2026-12|update|{Guid.NewGuid()}";
            var updated = Start();
            Assert.Equal("update", (await Open(updated)).GetProperty("install_kind").GetString());
            Assert.False((await Open(updated, "themes")).TryGetProperty("install_kind", out _));
        }
        finally
        {
            root.Delete(true);
        }
    }

    [Fact]
    public async Task OptOutCancelsDeliveryAndSurvivesRestart()
    {
        var root = Directory.CreateTempSubdirectory();
        try
        {
            var sending = new TaskCompletionSource<CancellationToken>(TaskCreationOptions.RunContinuationsAsynchronously);
            ProductAnalytics Start() => new(root.FullName, true, (_, token) =>
            {
                sending.TrySetResult(token);
                return Task.Delay(Timeout.Infinite, token);
            });
            var analytics = Start();
            Assert.True(analytics.Enabled);
            analytics.Observe(ThemesRequest.Get("system"), new ThemesResponse());
            var token = await sending.Task.WaitAsync(TimeSpan.FromSeconds(5));
            var wire = ThemesWireCodec.SerializeRequest(ThemesRequest.SetUsageAnalytics(false));
            analytics.SetEnabled(ThemesWireCodec.DeserializeRequest(wire).UsageAnalytics!.Value);
            Assert.True(token.IsCancellationRequested);
            Assert.Null(analytics.SupportRef);
            Assert.False(Start().Enabled);
            var response = new ThemesResponse { UsageAnalytics = analytics.Enabled };
            Assert.False(ThemesWireCodec.DeserializeResponse(ThemesWireCodec.SerializeResponse(response)).UsageAnalytics);
        }
        finally
        {
            root.Delete(true);
        }
    }

    [Theory]
    [InlineData("0.111.0.0|2026-12|fresh", "fresh")]
    [InlineData("0.111.0.0|2026-12|update", "update")]
    [InlineData("0.111.0.0|2026-12|reinstall", "reinstall")]
    [InlineData("0.110.0.0|2026-12|fresh", null)]
    [InlineData("0.111.0.0|2026-13|fresh", null)]
    [InlineData("0.111.0.0|2026-12|private", null)]
    public void OnlyTheRunningPackagesValidatedReceiptIsExported(string receipt, string? expected)
    {
        var result = ProductAnalytics.ParseInstall($"{receipt}|{Guid.NewGuid()}", "0.111.0.0", null);
        Assert.Equal(expected, result?.Kind);
        Assert.Equal(expected is null ? null : "2026-12", result?.Month);
    }

    [Fact]
    public void RepeatedRepairInOneMonthIsDistinctFromReopeningTheSameInstall()
    {
        var reported = Guid.NewGuid().ToString();
        const string repair = "0.111.0.0|2026-12|repair";
        Assert.Null(ProductAnalytics.ParseInstall($"{repair}|{reported}", "0.111.0.0", reported));
        Assert.Equal("repair", ProductAnalytics.ParseInstall($"{repair}|{Guid.NewGuid()}", "0.111.0.0", reported)?.Kind);
    }

    [Fact]
    public async Task LateDeviceIdentificationUpdatesTheProfileWithoutInventingAViewOrThemeChange()
    {
        var root = Directory.CreateTempSubdirectory();
        try
        {
            var profile = DeviceCatalogResource.TryLoad()!.Profiles.First();
            var known = false;
            var received = new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously);
            var analytics = new ProductAnalytics(root.FullName, true, (batch, _) =>
            {
                received.SetResult(JsonSerializer.Serialize(batch));
                return Task.CompletedTask;
            }, () => known ? profile : null);
            analytics.Observe(ThemesRequest.Get("system"), new ThemesResponse());
            await received.Task.WaitAsync(TimeSpan.FromSeconds(5));
            known = true;
            received = new(TaskCreationOptions.RunContinuationsAsynchronously);
            analytics.Observe(ThemesRequest.Get("system"), new ThemesResponse());
            using var batch = JsonDocument.Parse(await received.Task.WaitAsync(TimeSpan.FromSeconds(5)));
            var update = batch.RootElement.EnumerateArray().Single();
            Assert.Equal("profile_updated", update.GetProperty("event").GetString());
            var properties = update.GetProperty("properties");
            Assert.False(properties.TryGetProperty("section", out _));
            Assert.Equal(profile.Key, properties.GetProperty("$set").GetProperty("device_profile").GetString());
        }
        finally
        {
            root.Delete(true);
        }
    }

    [Fact]
    public async Task AppliedPagesDoNotProveTheRuntimeMounted()
    {
        var root = Directory.CreateTempSubdirectory();
        try
        {
            var received = new TaskCompletionSource<string>();
            var analytics = new ProductAnalytics(root.FullName, true, (batch, _) =>
            {
                received.SetResult(JsonSerializer.Serialize(batch));
                return Task.CompletedTask;
            });
            foreach (var (mounted, timeout) in new[] { (false, false), (true, false), (true, true) })
            {
                analytics.Observe(ThemesRequest.Get("themes"), new ThemesResponse
                {
                    Connection = ThemesConnection.Connected,
                    ReadbackTimedOut = timeout,
                    Themes = [new() { OfficialId = "hooandee-loop", InstalledVersion = "1", Enabled = true,
                        PagesExpected = 4, PagesApplied = 4, RuntimeExpected = true, RuntimeMounted = mounted }],
                });
            }
            using var batch = JsonDocument.Parse(await received.Task.WaitAsync(TimeSpan.FromSeconds(5)));
            Assert.Equal(new[] { "runtime_pending", "applied", "readback_timeout" }, batch.RootElement.EnumerateArray()
                .Select(e => e.GetProperty("properties").GetProperty("theme_state").GetString()));
            Assert.Equal(new[] { "section_viewed", "theme_state_changed", "theme_state_changed" },
                batch.RootElement.EnumerateArray().Select(e => e.GetProperty("event").GetString()));
        }
        finally
        {
            root.Delete(true);
        }
    }

    [Fact]
    public async Task ReusesInstallationIdAndDistinguishesFailedUpdatesFromInstalls()
    {
        var root = Directory.CreateTempSubdirectory();
        try
        {
            var id = Guid.NewGuid();
            File.WriteAllText(Path.Combine(root.FullName, "analytics-id"), JsonSerializer.Serialize(id));
            var received = new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously);
            var analytics = new ProductAnalytics(root.FullName, true, (batch, _) =>
            {
                received.TrySetResult(JsonSerializer.Serialize(batch));
                return Task.CompletedTask;
            });
            var response = new ThemesResponse
            {
                Themes = [new() { OfficialId = "hooandee-bubble", InstalledVersion = "1" }],
            };
            analytics.Observe(ThemesRequest.Get("private-section"), response);
            response.Status = ThemesResponseStatus.Rejected;
            analytics.Observe(ThemesRequest.Install("hooandee-bubble", "2"), response);
            analytics.Observe(ThemesRequest.Install("hooandee-cover", "1"), response);
            var body = await received.Task.WaitAsync(TimeSpan.FromSeconds(5));
            Assert.DoesNotContain("private-section", body);
            Assert.Contains(id.ToString(), body);
            Assert.Contains("theme_update_failed", body);
            Assert.Contains("theme_install_failed", body);
        }
        finally
        {
            root.Delete(true);
        }
    }

    [Fact]
    public async Task OnlyOfficialIdsLeaveThePipeAndReportsNeverWaitForDelivery()
    {
        var root = Directory.CreateTempSubdirectory();
        var received = new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously);
        var release = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        try
        {
            File.WriteAllText(Path.Combine(root.FullName, "analytics-id"), "\"interrupted");
            var analytics = new ProductAnalytics(root.FullName, true, (batch, _) =>
            {
                received.TrySetResult(JsonSerializer.Serialize(batch));
                return release.Task;
            });
            Assert.Null(analytics.SupportRef);
            var response = new ThemesResponse
            {
                Themes =
                [
                    new() { Name = "private-name", OfficialId = "hooandee-bubble", InstalledVersion = "1", Enabled = true },
                    new() { Name = "local", OfficialId = "private-id", InstalledVersion = "2", Enabled = true },
                    new() { Name = "copy", CatalogId = "hooandee-cover", InstalledVersion = "1" },
                ],
            };
            analytics.Observe(ThemesRequest.Get("themes"), response);
            analytics.Observe(ThemesRequest.Get("themes"), response);
            analytics.Observe(ThemesRequest.SetOption("private-name", "private-key", "private-value"), response);
            analytics.Observe(ThemesRequest.InstallEarly("private-id", "private-path.zip"), response);
            analytics.Observe(ThemesRequest.Uninstall("private-name"), new ThemesResponse());
            var body = await received.Task.WaitAsync(TimeSpan.FromSeconds(5));
            Assert.DoesNotContain("private", body);
            Assert.DoesNotContain("hooandee-cover", body);
            using var batch = JsonDocument.Parse(body);
            var events = batch.RootElement.EnumerateArray().ToArray();
            Assert.Equal(new[] { "section_viewed", "theme_option_changed", "theme_uninstalled" },
                events.Select(item => item.GetProperty("event").GetString()));
            var props = events[1].GetProperty("properties");
            Assert.Equal("test", props.GetProperty("environment").GetString());
            Assert.Equal("hooandee-bubble", events[0].GetProperty("properties").GetProperty("active_themes")[0].GetString());
            Assert.False(props.TryGetProperty("installed_themes", out _));
            Assert.False(props.TryGetProperty("game_running", out _));
            Assert.Equal(0, events[2].GetProperty("properties").GetProperty("installed_themes").GetArrayLength());
            var id = props.GetProperty("distinct_id").GetString()!;
            var expected = "pdc_" + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(id)))[..32].ToLowerInvariant();
            Assert.Equal(expected, analytics.SupportRef);
            Assert.Null(analytics.LastDeliveredSession);
            release.TrySetResult();
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(5));
            while (analytics.LastDeliveredSession is null) await Task.Delay(10, timeout.Token);
            var session = events[^1].GetProperty("properties").GetProperty("$session_id").GetString()!;
            Assert.Equal("session_" + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(session)))[..32].ToLowerInvariant(), analytics.LastDeliveredSession);
            Assert.Equal("test", analytics.AnalyticsEnvironment);
            Assert.Equal(expected, props.GetProperty("support_ref").GetString());
            Assert.Equal('7', props.GetProperty("$session_id").GetString()![14]);
            Assert.True(props.GetProperty("$process_person_profile").GetBoolean());
            var profile = events[^1].GetProperty("properties").GetProperty("$set");
            Assert.False(profile.TryGetProperty("name", out _));
            Assert.False(profile.TryGetProperty("device_profile", out _));
            var initial = events[^1].GetProperty("properties").GetProperty("$set_once");
            Assert.Equal($"Windows · {expected[4..12]}", initial.GetProperty("name").GetString());
            Assert.Equal(expected, profile.GetProperty("support_ref").GetString());
            Assert.Equal(0, profile.GetProperty("installed_themes").GetArrayLength());
            Assert.True(props.GetProperty("$geoip_disable").GetBoolean());
            Assert.Equal(JsonValueKind.Null, props.GetProperty("$ip").ValueKind);
        }
        finally
        {
            release.TrySetResult();
            root.Delete(true);
        }
    }
}
