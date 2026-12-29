using PanelDeControl.Core.Telemetry;

namespace PanelDeControl.Hardware;

public sealed class SnapshotCollector : IHardwareSnapshotProvider
{
    private static readonly SensorDefinition[] SensorDefinitions =
    {
        new(
            "cpu.load",
            "CPU",
            "%",
            HardwareKind.Cpu,
            SensorKind.Load,
            new[] { "CPU Total", "CPU Core" }),
        new(
            "cpu.temperature",
            "CPU",
            "°C",
            HardwareKind.Cpu,
            SensorKind.Temperature,
            new[] { "CPU Package", "Core (Tctl/Tdie)", "Core" }),
        new(
            "gpu.load",
            "GPU",
            "%",
            HardwareKind.Gpu,
            SensorKind.Load,
            new[] { "GPU Core", "GPU Total" }),
        new(
            "gpu.temperature",
            "GPU",
            "°C",
            HardwareKind.Gpu,
            SensorKind.Temperature,
            new[] { "GPU Core", "GPU Hot Spot" }),
        new("cpu.package_power", "Potencia del paquete CPU", "W", HardwareKind.Cpu, SensorKind.Power,
            new[] { "CPU Package", "Package" }),
        new("cpu.clock", "Frecuencia de CPU", "MHz", HardwareKind.Cpu, SensorKind.Clock,
            new[] { "Cores (Average)", "Cores (Average Effective)" }),
        new("gpu.clock", "Frecuencia de GPU", "MHz", HardwareKind.Gpu, SensorKind.Clock,
            new[] { "GPU Core" }),
        new("battery.temperature", "Temperatura de batería", "°C", HardwareKind.Battery, SensorKind.Temperature,
            new[] { "Battery Temperature" }),
    };

    private static readonly PowerDefinition[] PowerDefinitions =
    {
        new("battery.level", "Batería", "%"),
        new("power.ac", "Alimentación", "bool"),
        new("power.draw", "Consumo", "W"),
        new("battery.time_remaining", "Autonomía", "min"),
        new("battery.charging", "Cargando", "bool"),
        new("battery.discharging", "Descargando", "bool"),
        new("battery.charge_power", "Potencia de carga", "W"),
        new("power.mode", "Modo de energía", "mode"),
        new("power.mode_effective", "Modo de energía", "mode"),
        new(BatteryHealth.DesignCapacityId, "Capacidad de diseño", "mWh"),
        new(BatteryHealth.FullCapacityId, "Capacidad actual", "mWh"),
        new(BatteryHealth.HealthId, "Salud", "%"),
        new(BatteryHealth.CyclesId, "Ciclos", "cycles"),
    };

    private readonly IClock clock;
    private readonly IDeviceIdentityReader identityReader;
    private readonly IHardwareReader hardwareReader;
    private readonly IPowerStatusReader powerReader;
    private readonly ISensorAccessProbe accessProbe;
    private readonly object identityGate = new();
    private volatile DeviceIdentity? cachedIdentity;
    internal Core.Devices.DeviceProfile? CachedProfile => cachedIdentity?.Profile;

    internal string? ProfileKey => ReadIdentity().Profile?.Key;

    public SnapshotCollector(
        IClock clock,
        IDeviceIdentityReader identityReader,
        IHardwareReader hardwareReader,
        IPowerStatusReader powerReader,
        ISensorAccessProbe accessProbe)
    {
        this.clock = clock;
        this.identityReader = identityReader;
        this.hardwareReader = hardwareReader;
        this.powerReader = powerReader;
        this.accessProbe = accessProbe;
    }

    public HardwareSnapshot Capture()
    {
        var identity = ReadIdentity();
        var readings = new List<TelemetryReading>();
        readings.AddRange(ReadPower());
        readings.AddRange(WindowsMemoryReader.ReadRam());
        readings.AddRange(DxgiProcessMemoryReader.Read());
        readings.AddRange(ReadHardware(identity.IsRecognized));

        return new HardwareSnapshot(clock.UtcNow, identity.DisplayName, readings, identity.Profile?.Limits.TdpMaxCharger);
    }

    private DeviceIdentity ReadIdentity()
    {
        lock (identityGate)
        {
            if (cachedIdentity is not null)
            {
                return cachedIdentity;
            }

            try
            {
                var identity = identityReader.Read();
                if (identity.IsRecognized || identity.ProductName != DeviceIdentity.Unrecognized().ProductName)
                {
                    cachedIdentity = identity;
                }

                return identity;
            }
            catch
            {
                return DeviceIdentity.Unrecognized();
            }
        }
    }

    private IEnumerable<TelemetryReading> ReadPower()
    {
        try
        {
            var readings = powerReader.Read();
            return PowerDefinitions.Select(definition =>
                readings.FirstOrDefault(reading => reading.Id == definition.Id) ??
                TelemetryReading.Unavailable(
                    definition.Id,
                    definition.Label,
                    definition.Unit,
                    ReadingStatus.Unavailable,
                    "power_reading_not_found"));
        }
        catch (UnauthorizedAccessException)
        {
            return UnavailablePower(ReadingStatus.PermissionRequired, "power_permission_required");
        }
        catch
        {
            return UnavailablePower(ReadingStatus.Fault, "power_provider_failed");
        }
    }

    private IEnumerable<TelemetryReading> ReadHardware(bool isRecognized)
    {
        if (!isRecognized)
        {
            return UnavailableHardware(
                ReadingStatus.Unavailable,
                "device_not_supported");
        }

        IReadOnlyList<SensorCandidate> candidates;
        try
        {
            candidates = SensorSelector.SelectActiveGpu(hardwareReader.Read());
        }
        catch (UnauthorizedAccessException)
        {
            return UnavailableHardware(
                ReadingStatus.PermissionRequired,
                "sensor_permission_required");
        }
        catch
        {
            return UnavailableHardware(ReadingStatus.Fault, "sensor_provider_failed");
        }

        var missingAccess = MissingTemperatureAccess();
        return SensorDefinitions.Select(definition =>
        {
            if (definition.HardwareKind == HardwareKind.Cpu &&
                definition.SensorKind is SensorKind.Temperature or SensorKind.Power &&
                missingAccess is not null)
            {
                return TelemetryReading.Unavailable(
                    definition.Id,
                    definition.Label,
                    definition.Unit,
                    ReadingStatus.PermissionRequired,
                    missingAccess);
            }

            var selected = SensorSelector.Select(
                candidates,
                definition.HardwareKind,
                definition.SensorKind,
                definition.PreferredNames);
            if (selected is null && definition.Id == "cpu.clock")
            {
                return CpuCoreClock(candidates);
            }
            if (selected is not null)
            {
                return TelemetryReading.Available(
                    definition.Id,
                    definition.Label,
                    selected.Value!.Value,
                    definition.Unit,
                    selected.Source);
            }

            var onlyImplausible = candidates.Any(candidate =>
                candidate.HardwareKind == definition.HardwareKind &&
                candidate.SensorKind == definition.SensorKind &&
                candidate.Value.HasValue &&
                definition.PreferredNames.Contains(candidate.Name, StringComparer.OrdinalIgnoreCase));
            return TelemetryReading.Unavailable(
                definition.Id,
                definition.Label,
                definition.Unit,
                ReadingStatus.Unavailable,
                onlyImplausible ? "sensor_implausible" : "sensor_not_found");
        }).Concat(WindowsMemoryReader.ReadVram(candidates));
    }

    private static TelemetryReading CpuCoreClock(IEnumerable<SensorCandidate> candidates)
    {
        var coreClocks = candidates.Where(candidate =>
            candidate.HardwareKind == HardwareKind.Cpu &&
            candidate.SensorKind == SensorKind.Clock &&
            (candidate.Name == "CPU Core" ||
                candidate.Name.StartsWith("CPU Core #", StringComparison.Ordinal) ||
                candidate.Name.StartsWith("P-Core #", StringComparison.Ordinal) ||
                candidate.Name.StartsWith("E-Core #", StringComparison.Ordinal) ||
                (candidate.Name.StartsWith("Core #", StringComparison.Ordinal) &&
                    !candidate.Name.EndsWith(" (Effective)", StringComparison.Ordinal))) &&
            SensorPlausibility.IsPlausible(SensorKind.Clock, candidate.Value)).ToArray();
        return coreClocks.Length > 0
            ? TelemetryReading.Available("cpu.clock", "Frecuencia de CPU",
                coreClocks.Average(candidate => candidate.Value!.Value), "MHz", "librehardwaremonitor/core-clock-average")
            : TelemetryReading.Unavailable("cpu.clock", "Frecuencia de CPU", "MHz", ReadingStatus.Unavailable, "sensor_not_found");
    }

    private string? MissingTemperatureAccess()
    {
        SensorAccess access;
        try
        {
            access = accessProbe.Probe();
        }
        catch
        {
            return "sensor_permission_required";
        }

        if (!access.HasSensorDriver)
        {
            return "sensor_driver_missing";
        }

        return access.IsElevated ? null : "sensor_elevation_required";
    }

    private static IEnumerable<TelemetryReading> UnavailablePower(
        ReadingStatus status,
        string errorCode)
    {
        return PowerDefinitions.Select(definition => TelemetryReading.Unavailable(
            definition.Id,
            definition.Label,
            definition.Unit,
            status,
            errorCode));
    }

    private static IEnumerable<TelemetryReading> UnavailableHardware(
        ReadingStatus status,
        string errorCode)
    {
        return SensorDefinitions.Select(definition => TelemetryReading.Unavailable(
            definition.Id,
            definition.Label,
            definition.Unit,
            status,
            errorCode)).Concat(WindowsMemoryReader.UnavailableVram(status, errorCode));
    }

    private sealed record SensorDefinition(
        string Id,
        string Label,
        string Unit,
        HardwareKind HardwareKind,
        SensorKind SensorKind,
        IReadOnlyList<string> PreferredNames);

    private sealed record PowerDefinition(string Id, string Label, string Unit);
}
