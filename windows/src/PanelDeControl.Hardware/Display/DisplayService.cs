using System.Runtime.Serialization;
using PanelDeControl.Core.Display;

namespace PanelDeControl.Hardware.Display;

/// <summary>Owns the screen settings: the "Use HDR" switch of each screen, the colour of the picture and the night warmth.</summary>
public sealed class DisplayService(
    IHdrScreens hdr,
    IScreenColorEffect effect,
    string storePath,
    Func<DateTime> now,
    Func<TimeSpan, CancellationToken, Task>? wait = null,
    bool oledPanel = false)
{
    public static readonly TimeSpan PreviewTime = TimeSpan.FromSeconds(15);

    private const int HdrChecks = 10;
    private const float MatrixTolerance = 0.001f;
    private static readonly TimeSpan HdrCheckInterval = TimeSpan.FromMilliseconds(200);
    private static readonly TimeSpan IdleInterval = TimeSpan.FromSeconds(15);
    private static readonly float[] Neutral = new ColorLook().ToMatrix();

    private readonly object gate = new();
    private readonly SemaphoreSlim wake = new(0, 1);
    private readonly Func<TimeSpan, CancellationToken, Task> wait = wait ?? Task.Delay;
    private Stored? stored;
    private ColorSettings? preview;
    private DateTime previewEnd;

    /// <summary>The colours put on the screen since the last one Windows confirmed, that one included.</summary>
    private readonly List<float[]> sent = [];

    /// <summary>The filter of another program that ours replaced.</summary>
    private float[]? covered;
    private bool coveredByPreview;

    public async Task<DisplayResponse> HandleAsync(DisplayRequest request, CancellationToken cancellationToken)
    {
        if (!request.IsValid)
        {
            return DisplayResponse.Failed(DisplayStatus.Rejected, "display_request_invalid");
        }

        return request.Command == DisplayCommand.SetHdr
            ? await SetHdrAsync(request.Screen!, request.Enabled!.Value, cancellationToken).ConfigureAwait(false)
            : Color(request);
    }

    /// <summary>Keeps the saved picture on: at start, when the night begins or ends and when a preview runs out.</summary>
    public async Task RunAsync(CancellationToken cancellationToken)
    {
        while (true)
        {
            TimeSpan next;
            lock (gate)
            {
                ExpirePreview();
                Apply();
                next = preview is null ? IdleInterval : previewEnd - now();
            }

            await wake.WaitAsync(next > TimeSpan.Zero ? next : TimeSpan.Zero, cancellationToken).ConfigureAwait(false);
        }
    }

    private async Task<DisplayResponse> SetHdrAsync(string screen, bool enabled, CancellationToken cancellationToken)
    {
        if (!hdr.Set(screen, enabled))
        {
            return Describe(DisplayStatus.Rejected, "hdr_rejected");
        }

        for (var check = 0; check < HdrChecks; check++)
        {
            if (hdr.Read()?.FirstOrDefault(item => item.Id == screen) is { } state && state.Enabled == enabled && state.Active == enabled)
            {
                return Describe(DisplayStatus.Applied);
            }

            await wait(HdrCheckInterval, cancellationToken).ConfigureAwait(false);
        }

        return Describe(DisplayStatus.Unverifiable, "hdr_not_confirmed");
    }

    private DisplayResponse Color(DisplayRequest request)
    {
        lock (gate)
        {
            ExpirePreview();
            var settings = Load();
            if (stored is null && request.Command != DisplayCommand.Get)
            {
                return Describe(DisplayStatus.Rejected, "display_not_saved");
            }

            switch (request.Command)
            {
                case DisplayCommand.PreviewColor:
                    preview = request.Color!.Clamped();
                    previewEnd = now() + PreviewTime;
                    break;
                case DisplayCommand.SaveColor:
                    if ((request.Color?.Clamped() ?? preview) is not { } chosen)
                    {
                        return Describe(DisplayStatus.Rejected, "color_preview_expired");
                    }

                    if (!Save(new Stored { Color = chosen, Night = settings.Night }))
                    {
                        return Describe(DisplayStatus.Rejected, "display_not_saved");
                    }

                    preview = null;
                    coveredByPreview = false;
                    break;
                case DisplayCommand.DiscardColor:
                    preview = null;
                    break;
                case DisplayCommand.SetNight:
                    if (!Save(new Stored { Color = settings.Color, Night = request.Night!.Clamped() }))
                    {
                        return Describe(DisplayStatus.Rejected, "display_not_saved");
                    }

                    break;
                default:
                    Apply();
                    return Describe(DisplayStatus.Available);
            }

            var applied = Apply(chosenNow: request.Command is not DisplayCommand.DiscardColor);
            if (wake.CurrentCount == 0)
            {
                wake.Release();
            }

            return applied ? Describe(DisplayStatus.Applied) : Describe(DisplayStatus.Unverifiable, "color_not_confirmed");
        }
    }

    private void ExpirePreview()
    {
        if (preview is not null && now() >= previewEnd)
        {
            preview = null;
        }
    }

    /// <param name="chosenNow">The person just asked for it, so it replaces a filter set outside Panel de Control.</param>
    private bool Apply(bool chosenNow = false)
    {
        var matrix = Wanted(Load());
        if (stored is null || effect.Read() is not { } current)
        {
            return false;
        }

        if (!Same(current, Neutral) && !sent.Any(own => Same(current, own)))
        {
            // Someone else's filter: it stays until the person asks for a colour here.
            sent.Clear();
            covered = null;
            if (!chosenNow || Same(matrix, Neutral))
            {
                return Same(matrix, Neutral);
            }

            covered = current;
            coveredByPreview = preview is not null;
        }

        // It comes back when there is no colour of ours left, or when the one that covered it was not kept.
        var givesBack = covered is not null && (Same(matrix, Neutral) || (coveredByPreview && preview is null));
        var target = givesBack ? covered! : matrix;
        if (!Same(current, target))
        {
            if (!givesBack && !Same(target, Neutral))
            {
                sent.Add(target);
            }

            effect.Write(target);
            if (effect.Read() is not { } after || !Same(after, target))
            {
                // Everything sent is remembered until one is seen, so the next turn still knows it as ours.
                return false;
            }
        }

        sent.Clear();
        if (givesBack)
        {
            covered = null;
        }
        else if (!Same(target, Neutral))
        {
            sent.Add(target);
        }

        return true;
    }

    private float[] Wanted(Stored settings)
    {
        var look = (preview ?? settings.Color).ToLook();
        return (NightActive(settings.Night) ? look.Warmer(settings.Night.Warmth) : look).ToMatrix();
    }

    private bool NightActive(NightSettings night)
    {
        var time = now();
        return NightSchedule.IsActive((time.Hour * 60) + time.Minute, night.Enabled, night.ScheduleEnabled, night.Start, night.End);
    }

    private DisplayResponse Describe(DisplayStatus status, string? errorCode = null)
    {
        var screens = hdr.Read();
        lock (gate)
        {
            var settings = Load();
            var known = stored is not null;
            var current = effect.Read();
            var wanted = Wanted(settings);
            var shown = current is not null && Same(current, wanted);
            return new DisplayResponse
            {
                Status = status,
                ErrorCode = errorCode,
                ScreensKnown = screens is not null,
                Screens = screens?.ToArray() ?? [],
                OledPanel = oledPanel,
                ColorAvailable = current is not null && known,
                Color = preview ?? settings.Color,
                PreviewSeconds = preview is null ? null : Math.Max(1, (int)Math.Ceiling((previewEnd - now()).TotalSeconds)),
                Night = settings.Night,
                NightActive = shown && NightActive(settings.Night) && !Same(wanted, (preview ?? settings.Color).ToLook().ToMatrix()),
                ColorHeld = current is not null && !shown && !Same(wanted, Neutral) && !Same(current, Neutral) && !sent.Any(own => Same(current, own)),
            };
        }
    }

    private Stored Load()
    {
        if (stored is not null)
        {
            return stored;
        }

        try
        {
            var read = DisplayWireCodec.Deserialize<Stored>(File.ReadAllText(storePath));
            return stored = new Stored { Color = (read.Color ?? new()).Clamped(), Night = (read.Night ?? new()).Clamped() };
        }
        catch (Exception exception) when (exception is FileNotFoundException or DirectoryNotFoundException)
        {
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            // Not cached: a file that is busy now is still the user's choice on the next read.
            CompanionLog.Write("display.load", exception.GetType().Name);
            return new Stored();
        }
        catch (Exception exception) when (exception is SerializationException or InvalidDataException or FormatException)
        {
            CompanionLog.Write("display.load", exception.GetType().Name);
        }

        return stored = new Stored();
    }

    private bool Save(Stored settings)
    {
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(storePath)!);
            var temporary = storePath + ".tmp";
            File.WriteAllText(temporary, DisplayWireCodec.Serialize(settings));
            File.Move(temporary, storePath, overwrite: true);
            stored = settings;
            return true;
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            CompanionLog.Write("display.save", exception.GetType().Name);
            return false;
        }
    }

    private static bool Same(float[] left, float[] right)
    {
        for (var index = 0; index < left.Length; index++)
        {
            if (Math.Abs(left[index] - right[index]) > MatrixTolerance)
            {
                return false;
            }
        }

        return true;
    }

    [DataContract]
    internal sealed class Stored
    {
        [DataMember(Name = "color")] public ColorSettings Color { get; set; } = new();

        [DataMember(Name = "night")] public NightSettings Night { get; set; } = new();
    }
}
