using System.Runtime.Serialization;

namespace PanelDeControl.Core.Upscalers;

[DataContract]
public sealed class UpscalerCorrectionOptions
{
    public UpscalerCorrectionOptions(string? optiScalerRelease = null, bool vulkanNative = false)
    {
        OptiScalerRelease = string.IsNullOrEmpty(optiScalerRelease) ? "recommended" : optiScalerRelease!;
        VulkanNative = vulkanNative;
    }

    [DataMember(Name = "optiscaler_release", IsRequired = true)]
    public string OptiScalerRelease { get; private set; }

    [DataMember(Name = "vulkan_native", IsRequired = true)]
    public bool VulkanNative { get; private set; }
}

[DataContract]
public sealed class UpscalerAutoCorrection
{
    private UpscalerAutoCorrection(UpscalerCorrectionOptions from, UpscalerCorrectionOptions to, string reason)
    {
        From = from;
        To = to;
        Reason = reason;
    }

    [DataMember(Name = "from", IsRequired = true)]
    public UpscalerCorrectionOptions From { get; private set; }

    [DataMember(Name = "to", IsRequired = true)]
    public UpscalerCorrectionOptions To { get; private set; }

    [DataMember(Name = "reason", IsRequired = true)]
    public string Reason { get; private set; }

    [DataMember(Name = "state", IsRequired = true)]
    public string State { get; private set; } = "pending";

    public static UpscalerAutoCorrection? Decide(string engine, bool protectedGame, string? addon, int generation,
        UpscalerCorrectionOptions options, bool failed, string? fallback, bool vulkanNativeAvailable,
        IReadOnlyCollection<string> attempted, Func<string, bool> allowsRelease)
    {
        if (engine != "optiscaler" || protectedGame || UpscalerPlanner.IsFrameGenAddon(addon))
        {
            return null;
        }

        if (fallback == "vulkan_textures" && vulkanNativeAvailable && !options.VulkanNative)
        {
            return attempted.Contains(fallback) ? null : new UpscalerAutoCorrection(options,
                new UpscalerCorrectionOptions(options.OptiScalerRelease, vulkanNative: true), fallback);
        }

        var reason = fallback is "fsr3_active" or "backend_changed" ? fallback : failed ? "short_session" : null;
        if (reason is null || attempted.Contains(reason))
        {
            return null;
        }

        var release = generation >= 10 ? "stable" : "nightly";
        return allowsRelease(release)
            ? new UpscalerAutoCorrection(options, new UpscalerCorrectionOptions(release, options.VulkanNative), reason)
            : null;
    }
}
