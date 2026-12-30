using System.Collections.Concurrent;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using PanelDeControl.Hardware.Themes;

namespace PanelDeControl.Hardware.Upscalers;

public sealed partial class InGameOverlayWindow
{
    internal static bool CoversMonitor(IntPtr window)
    {
        var monitor = Place(window).Bounds;
        return GetClientRect(window, out var rect) && rect.Right >= monitor.Right - monitor.Left &&
            rect.Bottom >= monitor.Bottom - monitor.Top;
    }

    [DllImport("user32.dll")]
    private static extern bool GetClientRect(IntPtr window, out Rect rect);

    internal sealed class HudSurface(bool editor, IntPtr target, IntPtr game, Func<bool> gameBarOpen,
        Func<object> initialize, Func<JsonElement, object> save) : IDisposable
    {
        private const string HudClass = "PanelDeControl.Hud";
        private const string Page = "https://hud.panel.invalid/hud.html";
        private const uint Dispatch = 0x8003;
        private const uint WmClose = 0x0010;
        private const uint ColorKey = 0x030201;
        private static readonly WndProc Callback = Handle;
        [ThreadStatic] private static HudSurface? active;
        private readonly ConcurrentQueue<Action> queue = new();
        private readonly SemaphoreSlim backgroundQueue = new(1, 1);
        private Hud.HudBackgrounds? backgrounds;
        private readonly TaskCompletionSource ready = new(TaskCreationOptions.RunContinuationsAsynchronously);
        private readonly TaskCompletionSource closed = new(TaskCreationOptions.RunContinuationsAsynchronously);
        private volatile IntPtr handle;
        private CoreWebView2Controller? controller;
        private volatile bool recording;
        private bool visible;
        private bool initialized;
        private string? latest;
        private Placement placement;
        private long started;
        private long holdFrontUntil;
        private int steadyTicks;
        private int refusedTicks;
        private bool headerClicked;

        internal bool Editor => editor;
        internal bool Recording => recording;
        internal IntPtr Target => target;
        internal Task Closed => closed.Task;
        internal Task Ready => ready.Task;
        internal bool Failed { get; private set; }

        internal void Activate() => Post(() =>
        {
            if (editor && visible)
            {
                BringEditorToFront();
            }
        });

        private void BringEditorToFront()
        {
            holdFrontUntil = Environment.TickCount64 + 3000;
            steadyTicks = refusedTicks = 0;
            headerClicked = false;
            FocusEditor();
        }

        // Game Bar finishes hiding after the editor comes up and Windows hands the focus back to the window it covered;
        // anything else in front was put there by the user. While Game Bar holds the foreground Windows refuses it to
        // the editor, and minimizing the widget does not always close it.
        private void HoldEditorInFront()
        {
            if (!visible || Environment.TickCount64 >= holdFrontUntil)
            {
                return;
            }
            var front = GameBarFocusReturner.GetForegroundWindow();
            if (front == handle)
            {
                if (++steadyTicks >= 5)
                {
                    holdFrontUntil = 0;
                }
            }
            else if (front == target || front == game ||
                GameBarFocusReturner.Classify(front) is ForegroundKind.GameBar or ForegroundKind.Shell)
            {
                steadyTicks = 0;
                WindowOrder.Raise(handle, stayTopmost: false);
                FocusEditor();
                if (GameBarFocusReturner.GetForegroundWindow() == handle || ++refusedTicks < 3)
                {
                    return;
                }
                if (!gameBarOpen())
                {
                    if (!headerClicked)
                    {
                        headerClicked = true;
                        ClickHeader();
                    }
                }
                else if (refusedTicks == 3)
                {
                    CompanionLog.Write("hud.editor", "closing_game_bar");
                    GameBarFocusReturner.CloseGameBar();
                    holdFrontUntil = Environment.TickCount64 + 3000;
                }
            }
            else
            {
                holdFrontUntil = 0;
            }
        }

        private void FocusEditor()
        {
            ShowWindow(handle, 5);
            if (GameBarFocusReturner.GetForegroundWindow() != handle)
            {
                GameBarFocusReturner.AskForeground(handle);
            }
            controller!.MoveFocus(CoreWebView2MoveFocusReason.Programmatic);
        }

        // On the ROG Xbox Ally X the shell's immersive window keeps the foreground after Game Bar closes and refuses
        // every request for it; only input on the window takes it. The middle of the editor's header does nothing.
        private void ClickHeader()
        {
            var b = placement.Bounds;
            var header = new ScreenPoint { X = (b.Left + b.Right) / 2, Y = b.Top + 12 };
            if (GetAncestor(WindowFromPoint(header), 2) != handle || !GetCursorPos(out var cursor)
                || !SetCursorPos(header.X, header.Y))
            {
                return;
            }
            mouse_event(2, 0, 0, 0, UIntPtr.Zero);
            mouse_event(4, 0, 0, 0, UIntPtr.Zero);
            SetCursorPos(cursor.X, cursor.Y);
            CompanionLog.Write("hud.editor", "header_click");
        }

        internal void Start()
        {
            var owner = new Thread(Run) { IsBackground = true, Name = HudClass };
            owner.SetApartmentState(ApartmentState.STA);
            owner.Start();
        }

        private sealed class WindowContext(HudSurface owner) : SynchronizationContext
        {
            public override void Post(SendOrPostCallback d, object? state) => owner.Post(() => d(state));
        }

        private void Post(Action callback)
        {
            queue.Enqueue(callback);
            if (handle != IntPtr.Zero)
            {
                PostMessage(handle, Dispatch, IntPtr.Zero, IntPtr.Zero);
            }
        }

        internal void Send(object message)
        {
            var json = JsonSerializer.Serialize(message);
            Post(() =>
            {
                if (initialized)
                {
                    controller?.CoreWebView2.PostWebMessageAsJson(json);
                }
            });
        }

        internal void Sample(string json)
        {
            if (Interlocked.Exchange(ref latest, json) is null)
            {
                Post(Deliver);
            }
        }

        private void Deliver()
        {
            if (initialized && Interlocked.Exchange(ref latest, null) is string json)
            {
                controller?.CoreWebView2.PostWebMessageAsJson(json);
            }
        }

        public void Dispose() => Post(Close);

        private void Close()
        {
            var window = handle;
            handle = IntPtr.Zero;
            if (window != IntPtr.Zero)
            {
                controller?.Close();
                controller = null;
                DestroyWindow(window);
            }
        }

        private void Run()
        {
            active = this;
            var ole = OleInitialize(IntPtr.Zero);
            try
            {
                Marshal.ThrowExceptionForHR(ole);
                SetThreadDpiAwarenessContext(PerMonitorAwareV2);
                var instance = GetModuleHandle(null);
                var cls = new WndClassEx
                {
                    Size = (uint)Marshal.SizeOf<WndClassEx>(),
                    WndProc = Marshal.GetFunctionPointerForDelegate(Callback),
                    Instance = instance,
                    ClassName = HudClass,
                    Background = CreateSolidBrush(ColorKey),
                    Cursor = LoadCursor(IntPtr.Zero, new IntPtr(32512)),
                };
                if (RegisterClassEx(ref cls) == 0)
                {
                    DeleteObject(cls.Background);
                }
                placement = Place(target);
                var b = placement.Bounds;
                handle = CreateWindowEx(editor ? 0 : OverlayStyle, HudClass, "Panel de Control", WsPopup,
                    b.Left, b.Top, b.Right - b.Left, b.Bottom - b.Top, IntPtr.Zero, IntPtr.Zero, instance, IntPtr.Zero);
                if (handle == IntPtr.Zero)
                {
                    throw new InvalidOperationException("HUD window unavailable");
                }
                if (!editor)
                {
                    SetLayeredWindowAttributes(handle, ColorKey, 0, LwaAlpha | 1);
                    ShowWindow(handle, SwShowNoActivate);
                }
                SynchronizationContext.SetSynchronizationContext(new WindowContext(this));
                started = Environment.TickCount64;
                SetTimer(handle, new IntPtr(1), 200, IntPtr.Zero);
                Post(Initialize);
                while (GetMessage(out var message, IntPtr.Zero, 0, 0) > 0)
                {
                    TranslateMessage(ref message);
                    DispatchMessage(ref message);
                }
            }
            catch (Exception ex)
            {
                Failed = true;
                CompanionLog.Write("hud.window", ex);
            }
            finally
            {
                if (handle != IntPtr.Zero)
                {
                    try
                    {
                        Close();
                    }
                    catch (Exception ex)
                    {
                        CompanionLog.Write("hud.cleanup", ex.GetType().Name);
                    }
                }
                if (ole >= 0)
                {
                    OleUninitialize();
                }
                ready.TrySetCanceled();
                closed.TrySetResult();
                active = null;
            }
        }

        private async void Initialize()
        {
            try
            {
                var folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "PanelDeControl", "HudBrowser");
                var environment = await CoreWebView2Environment.CreateAsync(null, folder);
                if (handle == IntPtr.Zero)
                {
                    return;
                }
                controller = await environment.CreateCoreWebView2ControllerAsync(handle);
                controller.DefaultBackgroundColor = editor ? System.Drawing.Color.FromArgb(21, 24, 30) : System.Drawing.Color.Transparent;
                Resize();
                controller.IsVisible = true;
                var web = controller.CoreWebView2;
                web.Settings.AreDefaultContextMenusEnabled = false;
                web.Settings.AreDevToolsEnabled = false;
                web.Settings.AreBrowserAcceleratorKeysEnabled = false;
                web.Settings.AreHostObjectsAllowed = false;
                web.Settings.IsStatusBarEnabled = false;
                web.Settings.IsZoomControlEnabled = false;
                web.SetVirtualHostNameToFolderMapping("hud.panel.invalid", Path.Combine(AppContext.BaseDirectory, "Hud"),
                    CoreWebView2HostResourceAccessKind.Deny);
                web.NavigationStarting += (_, e) => e.Cancel = e.Uri != Page;
                web.NewWindowRequested += (_, e) => e.Handled = true;
                web.PermissionRequested += (_, e) => e.State = CoreWebView2PermissionState.Deny;
                web.ProcessFailed += (_, e) =>
                {
                    CompanionLog.Write("hud.process", e.ProcessFailedKind.ToString());
                    // WebView2 restarts its GPU and utility processes on its own.
                    if (e.ProcessFailedKind is not (CoreWebView2ProcessFailedKind.BrowserProcessExited or
                        CoreWebView2ProcessFailedKind.RenderProcessExited or
                        CoreWebView2ProcessFailedKind.RenderProcessUnresponsive))
                    {
                        return;
                    }
                    Failed = true;
                    Dispose();
                };
                web.WebMessageReceived += (_, e) =>
                {
                    if (e.Source == Page)
                    {
                        var json = e.WebMessageAsJson;
                        Post(() => Receive(json));
                    }
                };
                web.Navigate(Page);
            }
            catch (Exception ex)
            {
                if (handle != IntPtr.Zero)
                {
                    Failed = true;
                    CompanionLog.Write("hud.webview", ex);
                }
                Dispose();
            }
        }

        private void Receive(string json)
        {
            using var message = JsonDocument.Parse(json);
            var data = message.RootElement;
            switch (data.GetProperty("type").GetString())
            {
                case "ready":
                    initialized = true;
                    controller!.CoreWebView2.PostWebMessageAsJson(JsonSerializer.Serialize(initialize()));
                    Deliver();
                    break;
                case "painted" when !visible:
                    if (editor)
                    {
                        BringEditorToFront();
                    }
                    else
                    {
                        SetLayeredWindowAttributes(handle, ColorKey, Opacity, LwaAlpha | 1);
                    }
                    visible = true;
                    ready.TrySetResult();
                    break;
                case "recordShortcut" when editor:
                    recording = data.GetProperty("active").GetBoolean();
                    break;
                case "save" when editor:
                    Send(save(data));
                    break;
                case "backgroundCatalog" or "backgroundImage" when editor:
                    _ = RespondAsync(data.Clone());
                    break;
                case "close" when editor:
                    Close();
                    break;
            }
        }

        private async Task RespondAsync(JsonElement request)
        {
            await backgroundQueue.WaitAsync().ConfigureAwait(false);
            try
            {
                if (!Closed.IsCompleted)
                {
                    Send(await Task.Run(() => (backgrounds ??= new Hud.HudBackgrounds()).Respond(request)).ConfigureAwait(false));
                }
            }
            catch (Exception ex)
            {
                CompanionLog.Write("hud.background", ex.GetType().Name);
            }
            finally
            {
                backgroundQueue.Release();
            }
        }

        private void Resize()
        {
            var b = placement.Bounds;
            controller!.Bounds = new Rectangle(0, 0, b.Right - b.Left, b.Bottom - b.Top);
        }

        private void Tick()
        {
            if (!visible && Environment.TickCount64 - started > 15000)
            {
                CompanionLog.Write("hud", "First paint timed out");
                Failed = true;
                Close();
                return;
            }
            if (editor)
            {
                HoldEditorInFront();
                return;
            }
            if (GameBarFocusReturner.GetForegroundWindow() != target || ExclusiveFullscreen())
            {
                Close();
                return;
            }
            var next = Place(target);
            if (next != placement || OverlayZOrder.GameIsAbove(handle, target, window => GetWindow(window, 3)))
            {
                placement = next;
                var b = next.Bounds;
                SetWindowPos(handle, HwndTopmost, b.Left, b.Top, b.Right - b.Left, b.Bottom - b.Top, SwpNoActivate);
                if (controller is not null)
                {
                    Resize();
                    controller.NotifyParentWindowPositionChanged();
                }
            }
        }

        private static IntPtr Handle(IntPtr window, uint message, IntPtr wParam, IntPtr lParam)
        {
            if (active is not { } self)
            {
                return DefWindowProc(window, message, wParam, lParam);
            }
            try
            {
                switch (message)
                {
                    case WmNcHitTest when !self.Editor: return new IntPtr(-1);
                    case WmMouseActivate when !self.Editor: return new IntPtr(3);
                    case WmClose when self.Editor && self.visible:
                        self.Send(new { type = "dismiss" });
                        return IntPtr.Zero;
                    case WmDestroy:
                        PostQuitMessage(0);
                        return IntPtr.Zero;
                    case WmTimer:
                        self.Tick();
                        return IntPtr.Zero;
                    case Dispatch:
                        while (self.handle != IntPtr.Zero && self.queue.TryDequeue(out var work))
                        {
                            work();
                        }
                        return IntPtr.Zero;
                }
            }
            catch (Exception ex)
            {
                CompanionLog.Write("hud.dispatch", ex);
                self.Failed = true;
                PostQuitMessage(1);
                return IntPtr.Zero;
            }
            return DefWindowProc(window, message, wParam, lParam);
        }

        [DllImport("ole32.dll")]
        private static extern int OleInitialize(IntPtr reserved);
        [DllImport("ole32.dll")]
        private static extern void OleUninitialize();
        [StructLayout(LayoutKind.Sequential)]
        private struct ScreenPoint
        {
            public int X, Y;
        }
        [DllImport("user32.dll")]
        private static extern IntPtr WindowFromPoint(ScreenPoint point);
        [DllImport("user32.dll")]
        private static extern IntPtr GetAncestor(IntPtr window, uint flags);
        [DllImport("user32.dll")]
        private static extern bool GetCursorPos(out ScreenPoint point);
        [DllImport("user32.dll")]
        private static extern bool SetCursorPos(int x, int y);
        [DllImport("user32.dll")]
        private static extern void mouse_event(uint flags, uint x, uint y, uint data, UIntPtr extra);
        [DllImport("user32.dll", EntryPoint = "LoadCursorW")]
        private static extern IntPtr LoadCursor(IntPtr instance, IntPtr cursor);
    }
}
