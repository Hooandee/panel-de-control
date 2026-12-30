using PanelDeControl.Core.Telemetry;

namespace PanelDeControl.Core.Hud;

public sealed class HudSample
{
    public double At { get; set; }
    public Dictionary<string, double?> Values { get; set; } = new();
    public string? BatteryStatus { get; set; }
    public double[] Frametime { get; set; } = Array.Empty<double>();
    public double[] Fps { get; set; } = Array.Empty<double>();
}

// One sampler per foreground process. Never interleave intervals from different swap chains.
public sealed class HudSampler
{
    private const int MaxChains = 16;
    private const int MaxFrames = 16384;
    private const double StaleSeconds = 2;
    private const double HistorySeconds = 10;
    private readonly Dictionary<ulong, Queue<double>> chains = new();

    public void Present(ulong chain, double at)
    {
        lock (chains)
        {
            if (!chains.TryGetValue(chain, out var times))
            {
                if (chains.Count >= MaxChains)
                {
                    chains.Remove(chains.OrderBy(pair => pair.Value.Count).First().Key);
                }
                chains[chain] = times = new Queue<double>();
            }
            if (times.Count == MaxFrames)
            {
                times.Dequeue();
            }
            times.Enqueue(at);
        }
    }

    private double[] Dominant(double now)
    {
        lock (chains)
        {
            foreach (var times in chains.Values)
            {
                while (times.Count > 0 && now - times.Peek() > HistorySeconds)
                {
                    times.Dequeue();
                }
            }
            return chains.Values.Where(times => times.Count >= 2 && now - times.Last() <= StaleSeconds)
                .OrderByDescending(times => times.Count(t => now - t <= 1))
                .ThenByDescending(times => times.Count)
                .FirstOrDefault()?.ToArray() ?? Array.Empty<double>();
        }
    }

    public HudSample Snapshot(double now, HardwareSnapshot? sensors)
    {
        var times = Dominant(now);
        var frames = new List<(double At, double Ms)>();
        for (var index = 1; index < times.Length; index++)
        {
            var seconds = times[index] - times[index - 1];
            if (seconds > StaleSeconds)
            {
                frames.Clear();
            }
            else if (seconds > 0)
            {
                frames.Add((times[index], seconds * 1000));
            }
        }

        var history = frames.Select(f => f.Ms).ToArray();
        var stats = HudFrames.Stats(frames.Where(f => now - f.At <= 1).Select(f => f.Ms).ToArray());
        double? Read(string id) => sensors?.Readings.FirstOrDefault(r =>
            r.Id == id && r.Status == ReadingStatus.Available)?.Value;
        const double gib = 1024d * 1024 * 1024;
        var draw = Read("power.draw");
        var battery = Read("battery.level");
        var status = Read("power.ac") switch
        {
            _ when Read("battery.discharging") == 1 => "Discharging",
            1 when Read("battery.charging") == 1 => "Charging",
            1 when battery == 100 => "Full",
            _ => null,
        };
        return new HudSample
        {
            At = now,
            BatteryStatus = status,
            Values = new Dictionary<string, double?>
            {
                ["fps"] = stats.Fps,
                ["frametime"] = stats.FrametimeMs,
                ["low1"] = HudFrames.Stats(history).Low1,
                ["margin_30"] = 1000d / 30 - stats.FrametimeMs,
                ["margin_40"] = 1000d / 40 - stats.FrametimeMs,
                ["margin_60"] = 1000d / 60 - stats.FrametimeMs,
                ["fps_per_watt"] = status == "Discharging" && draw > 0 ? stats.Fps / draw : null,
                ["cpu_load"] = Read("cpu.load"),
                ["gpu_load"] = Read("gpu.load"),
                ["cpu_temp"] = Read("cpu.temperature"),
                ["gpu_temp"] = Read("gpu.temperature"),
                ["power"] = Read("cpu.package_power"),
                ["tdp"] = Read("tdp.applied") ?? Read("cpu.stapm_limit"),
                ["battery_temp"] = Read("battery.temperature"),
                ["battery"] = battery,
                ["battery_compact"] = battery,
                ["battery_power"] = draw ?? Read("battery.charge_power"),
                ["battery_time"] = Read("battery.time_remaining") * 60,
                ["ram"] = Read("ram.used") / gib,
                ["vram"] = Read("vram.used") / gib,
                ["fan"] = new[] { Read("fan.cpu.rpm"), Read("fan.gpu.rpm") }.Max(),
            },
            Frametime = HudFrames.Downsample(history, 90),
            Fps = frames.GroupBy(f => (int)((now - f.At) / 0.5))
                .Select(group => group.Count() * 1000 / group.Sum(f => f.Ms)).ToArray(),
        };
    }
}
