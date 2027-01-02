using System;
using System.Runtime.Serialization;

namespace PanelDeControl.Core.Cleaner;

[DataContract]
public enum CleanerCommand
{
    [EnumMember] Scan = 0,
    [EnumMember] Clean = 1,
}

[DataContract]
public enum CleanerStatus
{
    [EnumMember] Ready = 0,
    [EnumMember] Cleaned = 1,
    [EnumMember] Rejected = 2,
    [EnumMember] Unavailable = 3,
}

[DataContract]
public enum CacheKind
{
    /// <summary>Shaders the graphics driver compiled, for every game.</summary>
    [EnumMember] Driver = 0,

    /// <summary>Shaders Windows keeps for DirectX, for every game.</summary>
    [EnumMember] DirectX = 1,

    /// <summary>Shaders Steam keeps for one game.</summary>
    [EnumMember] Steam = 2,
}

[DataContract]
public sealed class CacheItem
{
    /// <summary>Names the cache; the companion finds its folders again, so no path ever comes from outside.</summary>
    [DataMember(Name = "id")] public string Id { get; set; } = string.Empty;

    [DataMember(Name = "kind")] public CacheKind Kind { get; set; }

    /// <summary>Graphics maker or game name; empty when Steam no longer knows the game.</summary>
    [DataMember(Name = "name")] public string Name { get; set; } = string.Empty;

    [DataMember(Name = "bytes")] public long Bytes { get; set; }
}

[DataContract]
public sealed class CleanerRequest
{
    [DataMember(Name = "command")] public CleanerCommand Command { get; set; }

    [DataMember(Name = "ids", EmitDefaultValue = false)] public string[]? Ids { get; set; }
}

[DataContract]
public sealed class CleanerResponse
{
    [DataMember(Name = "status")] public CleanerStatus Status { get; set; }

    [DataMember(Name = "items")] public CacheItem[] Items { get; set; } = Array.Empty<CacheItem>();

    [DataMember(Name = "game_running")] public bool GameRunning { get; set; }

    [DataMember(Name = "removed_bytes")] public long RemovedBytes { get; set; }

    /// <summary>Files another program had open, which stay where they were.</summary>
    [DataMember(Name = "kept_files")] public int KeptFiles { get; set; }

    [DataMember(Name = "error_code", EmitDefaultValue = false)] public string? ErrorCode { get; set; }

    [OnDeserialized]
    private void FillMissing(StreamingContext context) => Items ??= Array.Empty<CacheItem>();

    public static CleanerResponse Failed(CleanerStatus status, string errorCode) => new() { Status = status, ErrorCode = errorCode };
}
