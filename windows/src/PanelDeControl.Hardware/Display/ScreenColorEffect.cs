using System.Collections.Concurrent;
using System.Runtime.InteropServices;

namespace PanelDeControl.Hardware.Display;

public interface IScreenColorEffect
{
    float[]? Read();

    bool Write(float[] matrix);
}

/// <summary>
/// The full-screen colour effect of Windows. It belongs to this process, so Windows removes it by itself when the
/// companion ends, and all its calls must come from the thread that started it.
/// </summary>
public sealed class MagnificationColorEffect : IScreenColorEffect, IDisposable
{
    private static readonly TimeSpan CallTimeout = TimeSpan.FromSeconds(2);

    private readonly BlockingCollection<Action> calls = new();
    private bool ready;

    public MagnificationColorEffect()
    {
        new Thread(Run) { IsBackground = true, Name = "screen-color" }.Start();
    }

    public float[]? Read() => Call(() =>
    {
        var matrix = new float[25];
        return MagGetFullscreenColorEffect(matrix) ? matrix : null;
    });

    public bool Write(float[] matrix) => Call(() => MagSetFullscreenColorEffect(matrix) ? matrix : null) is not null;

    public void Dispose() => calls.CompleteAdding();

    private float[]? Call(Func<float[]?> action)
    {
        var completion = new TaskCompletionSource<float[]?>(TaskCreationOptions.RunContinuationsAsynchronously);
        try
        {
            calls.Add(() => completion.TrySetResult(ready ? action() : null));
        }
        catch (InvalidOperationException)
        {
            return null;
        }

        return completion.Task.Wait(CallTimeout) ? completion.Task.Result : null;
    }

    private static bool Start()
    {
        try
        {
            return OperatingSystem.IsWindows() && MagInitialize();
        }
        catch (DllNotFoundException)
        {
            return false;
        }
    }

    private void Run()
    {
        foreach (var call in calls.GetConsumingEnumerable())
        {
            ready = ready || Start();
            call();
        }

        if (ready)
        {
            MagUninitialize();
        }
    }

    [DllImport("Magnification.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool MagInitialize();

    [DllImport("Magnification.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool MagUninitialize();

    [DllImport("Magnification.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool MagSetFullscreenColorEffect([In] float[] matrix);

    [DllImport("Magnification.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool MagGetFullscreenColorEffect([Out] float[] matrix);
}
