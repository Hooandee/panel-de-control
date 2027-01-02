using PanelDeControl.Core.Controls;
using PanelDeControl.Core.Devices;
using PanelDeControl.Hardware;
using PanelDeControl.Hardware.Capabilities;

namespace PanelDeControl.Service;

public enum AcPowerState
{
    Unknown,
    Battery,
    External,
}

public interface IAcPowerSource
{
    AcPowerState Read();
}

public interface IArmouryCrateGuard
{
    bool IsRunning();
}

public sealed class ArmouryCrateGuard : IArmouryCrateGuard
{
    private static readonly string[] ServiceNames =
    {
        "ArmouryCrateSEService",
        "AsusAppService",
        "ArmouryCrateControlInterface",
    };

    private readonly ISoftwareInventory inventory;

    public ArmouryCrateGuard(ISoftwareInventory inventory)
    {
        this.inventory = inventory;
    }

    public bool IsRunning()
    {
        try
        {
            return ServiceNames.Any(inventory.IsServiceRunning);
        }
        catch
        {
            return true;
        }
    }
}

public interface ITdpControlEndpoint
{
    TdpControlResponse Get();

    TdpControlResponse EnableExperimental();

    TdpControlResponse DisableExperimental();

    TdpControlResponse Set(int requestedWatts);
}

public sealed class TdpControlService : ITdpControlEndpoint
{
    private static readonly AsusTdpRegister[] Registers =
    {
        AsusTdpRegister.Pl1Spl,
        AsusTdpRegister.Sppt,
        AsusTdpRegister.Fppt,
    };

    private readonly object gate = new();
    private readonly IDeviceIdentityReader identityReader;
    private readonly IAcPowerSource powerSource;
    private readonly IArmouryCrateGuard armouryCrate;
    private readonly IAsusTdpTransport transport;
    private bool experimentalEnabled;
    private int? writtenWatts;

    /// <summary>A change stopped halfway, and until another one is seen complete nobody knows what the limits are.</summary>
    private bool halfWritten;

    /// <summary>The last change that read back whole. Once it stops matching it is gone until the next change.</summary>
    private int? appliedWatts;

    public TdpControlService(
        IDeviceIdentityReader identityReader,
        IAcPowerSource powerSource,
        IArmouryCrateGuard armouryCrate,
        IAsusTdpTransport transport)
    {
        this.identityReader = identityReader;
        this.powerSource = powerSource;
        this.armouryCrate = armouryCrate;
        this.transport = transport;
    }

    public TdpControlResponse Get()
    {
        lock (gate)
        {
            return ReadAvailableState(manufacturerRecoveryUnverified: false);
        }
    }

    public TdpControlResponse EnableExperimental()
    {
        lock (gate)
        {
            var profile = ReadSupportedProfile();
            if (profile is null)
            {
                return TdpControlResponse.Unavailable(
                    experimentalEnabled,
                    "tdp_profile_unsupported");
            }

            experimentalEnabled = true;
            return ReadAvailableState(
                profile,
                manufacturerRecoveryUnverified: false);
        }
    }

    public TdpControlResponse DisableExperimental()
    {
        lock (gate)
        {
            experimentalEnabled = false;
            writtenWatts = null;
            halfWritten = false;
            appliedWatts = null;
            return ReadAvailableState(manufacturerRecoveryUnverified: true);
        }
    }

    public TdpControlResponse Set(int requestedWatts)
    {
        lock (gate)
        {
            var profile = ReadSupportedProfile();
            if (profile is null)
            {
                return TdpControlResponse.Unavailable(
                    experimentalEnabled,
                    "tdp_profile_unsupported");
            }

            if (!experimentalEnabled)
            {
                return RejectedBeforeWrite(
                    profile,
                    requestedWatts,
                    "experimental_tdp_disabled");
            }

            if (armouryCrate.IsRunning())
            {
                return RejectedBeforeWrite(
                    profile,
                    requestedWatts,
                    "armoury_crate_running");
            }

            var power = powerSource.Read();
            if (power == AcPowerState.Unknown)
            {
                return TdpControlResponse.Unavailable(
                    experimentalEnabled,
                    "power_source_unknown");
            }

            var target = TdpLimitPolicy.CreateTarget(
                profile,
                requestedWatts,
                power == AcPowerState.External);
            var previous = writtenWatts;
            var before = ReadLimits();

            // Until the limits are seen as they were, they may be half changed and every later reading has to say so.
            writtenWatts = target.TargetWatts;
            var wasHalfWritten = halfWritten;
            halfWritten = true;
            appliedWatts = null;
            for (var index = 0; index < Registers.Length; index++)
            {
                if (powerSource.Read() != power)
                {
                    if (index == 0)
                    {
                        (writtenWatts, halfWritten) = (previous, wasHalfWritten);
                    }

                    return PowerSourceChanged(profile, target);
                }

                var result = transport.Write(Registers[index], target.TargetWatts);
                if (result == AsusTdpWriteResult.Rejected)
                {
                    var restored = index == 0 || RestoreLimits(before, index, target);
                    if (restored)
                    {
                        (writtenWatts, halfWritten) = (previous, wasHalfWritten);
                    }

                    return restored
                        ? AttemptRejected(profile, target, "firmware_rejected")
                        : AttemptUnverifiable(
                            profile,
                            target,
                            "firmware_partially_applied");
                }

                if (result == AsusTdpWriteResult.Fault)
                {
                    if (RestoreLimits(before, index + 1, target))
                    {
                        (writtenWatts, halfWritten) = (previous, wasHalfWritten);
                    }

                    return AttemptUnverifiable(
                        profile,
                        target,
                        "firmware_io_failed");
                }
            }

            var readbacks = Registers
                .Select(transport.Read)
                .ToArray();
            if (readbacks.Any(result => !result.HasValue))
            {
                return AttemptUnverifiable(
                    profile,
                    target,
                    "readback_unavailable");
            }

            if (readbacks.Any(result => result.Watts != target.TargetWatts))
            {
                return AttemptUnverifiable(
                    profile,
                    target,
                    "readback_mismatch");
            }

            // Unplugging during the last write leaves the charger watts in place, however well they read back.
            if (powerSource.Read() != power)
            {
                return PowerSourceChanged(profile, target);
            }

            halfWritten = false;
            appliedWatts = target.TargetWatts;
            return TdpControlResponse.Applied(
                experimentalEnabled,
                target.RequestedWatts,
                target.TargetWatts,
                target.TargetWatts,
                target.MinimumWatts,
                target.MaximumWatts,
                profile.Limits.TdpPresets,
                target.ExternalPower);
        }
    }

    internal int? ReadAppliedWatts()
    {
        lock (gate)
        {
            if (appliedWatts is not int watts)
            {
                return null;
            }
            if (Registers.Any(register => transport.Read(register) != AsusTdpReadResult.Value(watts)))
            {
                appliedWatts = null;
            }
            return appliedWatts;
        }
    }

    private TdpControlResponse ReadAvailableState(
        bool manufacturerRecoveryUnverified)
    {
        var profile = ReadSupportedProfile();
        return profile is null
            ? TdpControlResponse.Unavailable(
                experimentalEnabled,
                "tdp_profile_unsupported")
            : ReadAvailableState(profile, manufacturerRecoveryUnverified);
    }

    private TdpControlResponse ReadAvailableState(
        DeviceProfile profile,
        bool manufacturerRecoveryUnverified)
    {
        var power = powerSource.Read();
        if (power == AcPowerState.Unknown)
        {
            return TdpControlResponse.Unavailable(
                experimentalEnabled,
                "power_source_unknown");
        }

        var external = power == AcPowerState.External;
        if (armouryCrate.IsRunning())
        {
            return TdpControlResponse.Rejected(
                experimentalEnabled,
                requestedWatts: null,
                targetWatts: null,
                profile.Limits.TdpMin,
                external
                    ? profile.Limits.TdpMaxCharger
                    : profile.Limits.TdpMax,
                profile.Limits.TdpPresets,
                external,
                "armoury_crate_running");
        }

        // The firmware moves these limits by itself, for example when the charger is unplugged.
        var maximum = external ? profile.Limits.TdpMaxCharger : profile.Limits.TdpMax;
        if (writtenWatts is int watts && (halfWritten || watts <= maximum))
        {
            return watts <= maximum && ReadLimits() is { } limits && limits.All(limit => limit == watts)
                ? TdpControlResponse.Applied(
                    experimentalEnabled,
                    watts,
                    watts,
                    watts,
                    profile.Limits.TdpMin,
                    maximum,
                    profile.Limits.TdpPresets,
                    external)
                : TdpControlResponse.Unverifiable(
                    experimentalEnabled,
                    watts,
                    watts,
                    profile.Limits.TdpMin,
                    maximum,
                    profile.Limits.TdpPresets,
                    external,
                    "readback_mismatch");
        }

        return TdpControlResponse.Available(
            experimentalEnabled,
            profile.Limits.TdpMin,
            external
                ? profile.Limits.TdpMaxCharger
                : profile.Limits.TdpMax,
            profile.Limits.TdpPresets,
            external,
            manufacturerRecoveryUnverified);
    }

    private int[]? ReadLimits()
    {
        var limits = Registers.Select(transport.Read).ToArray();
        return limits.All(limit => limit.HasValue)
            ? limits.Select(limit => limit.Watts).ToArray()
            : null;
    }

    private bool RestoreLimits(int[]? before, int count, TdpTarget target)
    {
        if (before is null ||
            before.Any(limit => limit < target.MinimumWatts || limit > target.MaximumWatts))
        {
            return false;
        }

        var expected = target.ExternalPower ? AcPowerState.External : AcPowerState.Battery;
        for (var index = 0; index < count; index++)
        {
            // The charger can be unplugged at any moment: what was right before is then too much.
            if (powerSource.Read() != expected || armouryCrate.IsRunning())
            {
                return false;
            }

            transport.Write(Registers[index], before[index]);
        }

        return ReadLimits() is { } after && after.SequenceEqual(before);
    }

    private DeviceProfile? ReadSupportedProfile()
    {
        var profile = identityReader.Read().Profile;
        return string.Equals(
            profile?.Key,
            TdpLimitPolicy.SupportedProfileKey,
            StringComparison.Ordinal)
            ? profile
            : null;
    }

    private TdpControlResponse RejectedBeforeWrite(
        DeviceProfile profile,
        int requestedWatts,
        string errorCode)
    {
        var power = powerSource.Read();
        bool? external = power == AcPowerState.Unknown
            ? null
            : power == AcPowerState.External;
        return TdpControlResponse.Rejected(
            experimentalEnabled,
            requestedWatts,
            null,
            profile.Limits.TdpMin,
            external == true
                ? profile.Limits.TdpMaxCharger
                : profile.Limits.TdpMax,
            profile.Limits.TdpPresets,
            external,
            errorCode);
    }

    private TdpControlResponse AttemptRejected(
        DeviceProfile profile,
        TdpTarget target,
        string errorCode)
    {
        return TdpControlResponse.Rejected(
            experimentalEnabled,
            target.RequestedWatts,
            target.TargetWatts,
            target.MinimumWatts,
            target.MaximumWatts,
            profile.Limits.TdpPresets,
            target.ExternalPower,
            errorCode);
    }

    private TdpControlResponse PowerSourceChanged(DeviceProfile profile, TdpTarget target)
    {
        var external = powerSource.Read() == AcPowerState.External;
        return TdpControlResponse.Unverifiable(
            experimentalEnabled,
            target.RequestedWatts,
            target.TargetWatts,
            target.MinimumWatts,
            external ? profile.Limits.TdpMaxCharger : profile.Limits.TdpMax,
            profile.Limits.TdpPresets,
            external,
            "power_source_changed");
    }

    private TdpControlResponse AttemptUnverifiable(
        DeviceProfile profile,
        TdpTarget target,
        string errorCode)
    {
        return TdpControlResponse.Unverifiable(
            experimentalEnabled,
            target.RequestedWatts,
            target.TargetWatts,
            target.MinimumWatts,
            target.MaximumWatts,
            profile.Limits.TdpPresets,
            target.ExternalPower,
            errorCode);
    }
}
