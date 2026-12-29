using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.Serialization;
using System.Runtime.Serialization.Json;
using System.Text;

namespace PanelDeControl.Core.Display;

[DataContract]
public enum DisplayCommand
{
    [EnumMember] Get = 0,
    [EnumMember] SetHdr = 1,
    [EnumMember] PreviewColor = 2,
    [EnumMember] SaveColor = 3,
    [EnumMember] DiscardColor = 4,
    [EnumMember] SetNight = 5,
}

[DataContract]
public enum DisplayStatus
{
    [EnumMember] Available = 0,
    [EnumMember] Applied = 1,
    [EnumMember] Unverifiable = 2,
    [EnumMember] Rejected = 3,
    [EnumMember] Unavailable = 4,
}

[DataContract]
public sealed class ColorSettings
{
    [DataMember(Name = "saturation")] public int Saturation { get; set; } = 100;

    [DataMember(Name = "temperature")] public int Temperature { get; set; }

    [DataMember(Name = "contrast")] public int Contrast { get; set; }

    [DataMember(Name = "hue")] public int Hue { get; set; }

    [DataMember(Name = "black")] public int Black { get; set; }

    [DataMember(Name = "gain_r")] public int GainRed { get; set; } = 100;

    [DataMember(Name = "gain_g")] public int GainGreen { get; set; } = 100;

    [DataMember(Name = "gain_b")] public int GainBlue { get; set; } = 100;

    [OnDeserializing]
    private void SetNeutral(StreamingContext context)
    {
        Saturation = GainRed = GainGreen = GainBlue = 100;
    }

    public ColorLook ToLook() => new(new Dictionary<string, int>
    {
        ["saturation"] = Saturation,
        ["temperature"] = Temperature,
        ["contrast"] = Contrast,
        ["hue"] = Hue,
        ["black"] = Black,
        ["gain_r"] = GainRed,
        ["gain_g"] = GainGreen,
        ["gain_b"] = GainBlue,
    });

    public ColorSettings Clamped()
    {
        var look = ToLook();
        return new ColorSettings
        {
            Saturation = look["saturation"],
            Temperature = look["temperature"],
            Contrast = look["contrast"],
            Hue = look["hue"],
            Black = look["black"],
            GainRed = look["gain_r"],
            GainGreen = look["gain_g"],
            GainBlue = look["gain_b"],
        };
    }
}

[DataContract]
public sealed class NightSettings
{
    public const int DefaultWarmth = 40;
    public const int DefaultStart = 22 * 60;
    public const int DefaultEnd = 7 * 60;

    [DataMember(Name = "warmth")] public int Warmth { get; set; } = DefaultWarmth;

    [DataMember(Name = "enabled")] public bool Enabled { get; set; }

    [DataMember(Name = "schedule_enabled")] public bool ScheduleEnabled { get; set; }

    [DataMember(Name = "start")] public int Start { get; set; } = DefaultStart;

    [DataMember(Name = "end")] public int End { get; set; } = DefaultEnd;

    [OnDeserializing]
    private void SetDefaults(StreamingContext context)
    {
        Warmth = DefaultWarmth;
        Start = DefaultStart;
        End = DefaultEnd;
    }

    public NightSettings Clamped() => new()
    {
        Warmth = Math.Max(0, Math.Min(100, Warmth)),
        Enabled = Enabled,
        ScheduleEnabled = ScheduleEnabled,
        Start = NightSchedule.ClampMinute(Start),
        End = NightSchedule.ClampMinute(End),
    };
}

[DataContract]
public sealed class HdrScreen
{
    [DataMember(Name = "id", IsRequired = true)] public string Id { get; set; } = string.Empty;

    [DataMember(Name = "name")] public string Name { get; set; } = string.Empty;

    /// <summary>What the person asked Windows for.</summary>
    [DataMember(Name = "enabled")] public bool Enabled { get; set; }

    /// <summary>What the screen is really showing: Windows can hold HDR back, for example on battery.</summary>
    [DataMember(Name = "active")] public bool Active { get; set; }
}

[DataContract]
public sealed class DisplayRequest
{
    [DataMember(Name = "command", IsRequired = true)] public DisplayCommand Command { get; set; }

    [DataMember(Name = "screen", EmitDefaultValue = false)] public string? Screen { get; set; }

    [DataMember(Name = "enabled", EmitDefaultValue = false)] public bool? Enabled { get; set; }

    [DataMember(Name = "color", EmitDefaultValue = false)] public ColorSettings? Color { get; set; }

    [DataMember(Name = "night", EmitDefaultValue = false)] public NightSettings? Night { get; set; }

    public bool IsValid => Command switch
    {
        DisplayCommand.Get or DisplayCommand.SaveColor or DisplayCommand.DiscardColor => true,
        DisplayCommand.SetHdr => !string.IsNullOrEmpty(Screen) && Enabled.HasValue,
        DisplayCommand.PreviewColor => Color is not null,
        DisplayCommand.SetNight => Night is not null,
        _ => false,
    };
}

[DataContract]
public sealed class DisplayResponse
{
    [DataMember(Name = "status", IsRequired = true)] public DisplayStatus Status { get; set; }

    [DataMember(Name = "error", EmitDefaultValue = false)] public string? ErrorCode { get; set; }

    /// <summary>False when Windows did not say which screens there are.</summary>
    [DataMember(Name = "screens_known")] public bool ScreensKnown { get; set; }

    [DataMember(Name = "screens")] public HdrScreen[] Screens { get; set; } = Array.Empty<HdrScreen>();

    /// <summary>The device's own screen is OLED, so there is no OLED look to offer and the looks are gentler.</summary>
    [DataMember(Name = "oled_panel")] public bool OledPanel { get; set; }

    [DataMember(Name = "color_available")] public bool ColorAvailable { get; set; }

    /// <summary>Another program's colour filter is on the screen instead of ours.</summary>
    [DataMember(Name = "color_held")] public bool ColorHeld { get; set; }

    [DataMember(Name = "color")] public ColorSettings Color { get; set; } = new();

    /// <summary>Seconds left before an unsaved colour goes back; absent when nothing is being previewed.</summary>
    [DataMember(Name = "preview_seconds", EmitDefaultValue = false)] public int? PreviewSeconds { get; set; }

    [DataMember(Name = "night")] public NightSettings Night { get; set; } = new();

    [DataMember(Name = "night_active")] public bool NightActive { get; set; }

    [OnDeserialized]
    private void FillMissing(StreamingContext context)
    {
        Screens ??= Array.Empty<HdrScreen>();
        Color ??= new ColorSettings();
        Night ??= new NightSettings();
    }

    public static DisplayResponse Failed(DisplayStatus status, string errorCode) => new() { Status = status, ErrorCode = errorCode };
}

public static class DisplayWireCodec
{
    public const int MaximumLength = 4096;

    public static string Serialize<T>(T value)
    {
        using var stream = new MemoryStream();
        new DataContractJsonSerializer(typeof(T)).WriteObject(stream, value);
        return Encoding.UTF8.GetString(stream.ToArray());
    }

    public static T Deserialize<T>(string payload)
    {
        using var stream = new MemoryStream(Encoding.UTF8.GetBytes(payload));
        return (T)(new DataContractJsonSerializer(typeof(T)).ReadObject(stream) ?? throw new InvalidDataException("display_payload_empty"));
    }
}
