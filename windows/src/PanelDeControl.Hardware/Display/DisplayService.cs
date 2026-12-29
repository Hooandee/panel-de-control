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
    private float[]? written;
    private float[]? foreign;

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
            switch (request.Command)
            {
                case DisplayCommand.PreviewColor:
                    preview = request.Color!.Clamped();
                    previewEnd = now() + PreviewTime;
                    break;
                case DisplayCommand.SaveColor:
                    if (preview is null)
                    {
                        return Describe(DisplayStatus.Rejected, "color_preview_expired");
                    }

                    if (!Save(new Stored { Color = preview, Night = settings.Night }))
                    {
                        return Describe(DisplayStatus.Rejected, "display_not_saved");
                    }

                    preview = null;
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
                    return Describe(DisplayStatus.Available);
            }

            var applied = Apply(chosenNow: request.Command is DisplayCommand.PreviewColor or DisplayCommand.SetNight);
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
        var matrix = Wanted();

        if (effect.Read() is not { } current)
        {
            return false;
        }

        var ours = written is not null && Same(current, written);
        if (!ours && !Same(current, Neutral))
        {
            // Someone else's filter: it stays until the person asks for a colour here, and comes back when they stop.
            if (!chosenNow || Same(matrix, Neutral))
            {
                return Same(matrix, Neutral);
            }

            foreign = current;
        }

        var target = Same(matrix, Neutral) ? foreign ?? Neutral : matrix;
        if (!Same(current, target))
        {
            effect.Write(target);
            if (effect.Read() is not { } after || !Same(after, target))
            {
                // What is on the screen is still ours, so the next turn tries again.
                return false;
            }
        }

        if (Same(matrix, Neutral))
        {
            foreign = null;
            written = null;
        }
        else
        {
            written = matrix;
        }

        return true;
    }

    private float[] Wanted()
    {
        var settings = Load();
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
            var current = effect.Read();
            return new DisplayResponse
            {
                Status = status,
                ErrorCode = errorCode,
                Screens = screens?.ToArray() ?? [],
                OledPanel = oledPanel,
                ColorAvailable = current is not null,
                Color = preview ?? settings.Color,
                PreviewSeconds = preview is null ? null : Math.Max(1, (int)Math.Ceiling((previewEnd - now()).TotalSeconds)),
                Night = settings.Night,
                NightActive = NightActive(settings.Night),
                ColorHeld = current is not null && Wanted() is var wanted && !Same(wanted, Neutral) && !Same(current, wanted),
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
        if (stored is null)
        {
            // The saved choices could not be read; writing now would replace them with the default ones.
            return false;
        }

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
