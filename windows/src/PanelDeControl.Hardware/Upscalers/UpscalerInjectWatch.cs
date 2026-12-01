using PanelDeControl.Core.Upscalers;

namespace PanelDeControl.Hardware.Upscalers;

public sealed partial class UpscalerService
{
    /// <summary>Raised when an install or uninstall has finished, so the injector reads its watch list again.</summary>
    public event Action? InstallsChanged;

    /// <summary>The installs whose OptiScaler is loaded into the game as it starts rather than through a proxy DLL.</summary>
    public IReadOnlyList<InjectTarget> InjectTargets()
    {
        var targets = new List<InjectTarget>();
        foreach (var appId in store.InstalledAppIds)
        {
            var install = store.Install(appId)?.Install;
            if (install is null || install.Engine != "optiscaler" || !string.Equals(install.Proxy, OptiScalerInstaller.InjectedName, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            if (steam.Find(appId) is { } app && Recipe(app)?.Inject is { } exe)
            {
                targets.Add(new InjectTarget(appId, app.Root, install.Target, exe));
            }
        }

        return targets;
    }

    private void NotifyInstallsChanged(string action, string state)
    {
        if (state == "done" && action is "install" or "uninstall")
        {
            InstallsChanged?.Invoke();
        }
    }
}
