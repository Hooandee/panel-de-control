using System.Runtime.Serialization;

namespace PanelDeControl.Core.Controls;

[DataContract]
public enum VolumeControlOperation
{
    [EnumMember]
    Get = 0,

    [EnumMember]
    Set = 1,

    [EnumMember]
    SetMute = 2,
}

[DataContract]
public sealed class VolumeControlRequest
{
    private VolumeControlRequest()
    {
    }

    private VolumeControlRequest(
        VolumeControlOperation operation,
        double? requestedLevel,
        bool? requestedMuted,
        string? endpoint = null)
    {
        Endpoint = endpoint;
        Operation = operation;
        RequestedLevel = requestedLevel;
        RequestedMuted = requestedMuted;
    }

    [DataMember(Name = "operation", Order = 1, IsRequired = true)]
    public VolumeControlOperation Operation { get; private set; }

    [DataMember(Name = "requested_level", Order = 2, EmitDefaultValue = false)]
    public double? RequestedLevel { get; private set; }

    [DataMember(Name = "requested_muted", Order = 3, EmitDefaultValue = false)]
    public bool? RequestedMuted { get; private set; }

    [DataMember(Name = "endpoint", Order = 4, EmitDefaultValue = false)]
    public string? Endpoint { get; private set; }

    public static VolumeControlRequest Get()
    {
        return new VolumeControlRequest(VolumeControlOperation.Get, null, null);
    }

    public static VolumeControlRequest Set(double requestedLevel, string? endpoint = null)
    {
        if (!IsValidLevel(requestedLevel))
        {
            throw new ArgumentOutOfRangeException(nameof(requestedLevel));
        }

        return new VolumeControlRequest(VolumeControlOperation.Set, requestedLevel, null, endpoint);
    }

    public static VolumeControlRequest SetMute(bool requestedMuted, string? endpoint = null)
    {
        return new VolumeControlRequest(
            VolumeControlOperation.SetMute,
            null,
            requestedMuted,
            endpoint);
    }

    internal void Validate()
    {
        if (!Enum.IsDefined(typeof(VolumeControlOperation), Operation))
        {
            throw new InvalidDataException("Volume operation is invalid.");
        }

        if (Operation == VolumeControlOperation.Get &&
            (RequestedLevel.HasValue || RequestedMuted.HasValue))
        {
            throw new InvalidDataException("A get request cannot include a requested value.");
        }

        if (Operation == VolumeControlOperation.Set &&
            (!RequestedLevel.HasValue ||
            !IsValidLevel(RequestedLevel.Value) ||
            RequestedMuted.HasValue))
        {
            throw new InvalidDataException("A set request requires a level from zero to one.");
        }

        if (Operation == VolumeControlOperation.SetMute &&
            (!RequestedMuted.HasValue || RequestedLevel.HasValue))
        {
            throw new InvalidDataException("A mute request requires only a requested mute state.");
        }
    }

    private static bool IsValidLevel(double level)
    {
        return !double.IsNaN(level) &&
            !double.IsInfinity(level) &&
            level >= 0 &&
            level <= 1;
    }
}
