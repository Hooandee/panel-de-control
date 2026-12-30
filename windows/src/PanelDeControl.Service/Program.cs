using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using PanelDeControl.Hardware;
using PanelDeControl.Hardware.Capabilities;
using PanelDeControl.Service.Hud;

namespace PanelDeControl.Service;

public static class Program
{
    public const string ServiceName = "PanelDeControlService";

    public static int Main(string[] args)
    {
        if (!OperatingSystem.IsWindows())
        {
            return 1;
        }

        // The elevated installer calls this right after it installs the widget package.
        if (args is ["--trust-broker", var brokerDirectory, ..] && args.Length <= 3)
        {
            var development = args.Length == 3 && args[2] == "--development";
            if (args.Length == 3 && !development)
            {
                return 2;
            }

            TrustedBrokerStore.Record(Path.Combine(AppContext.BaseDirectory, TrustedBrokerStore.FileName), brokerDirectory, development);
            Console.WriteLine("trusted " + brokerDirectory);
            return 0;
        }

        var clock = new SystemClock();
        var identityReader = new DeviceIdentityReader(DeviceCatalogResource.TryLoad());
        var sensorAccess = new WindowsSensorAccessProbe();
        var softwareInventory = new WindowsSoftwareInventory();
        var collector = new SnapshotCollector(
            clock,
            identityReader,
            new LibreHardwareReader(),
            new PowerStatusReader(),
            sensorAccess);
        var tdpControl = new TdpControlService(
            identityReader,
            new WindowsAcPowerSource(),
            new ArmouryCrateGuard(softwareInventory),
            new AsusAtkTdpTransport());
        var sensors = new HudSensorCache(new AsusSensorSnapshotProvider(
            collector, identityReader, new AsusAtkSensorTransport(), clock,
            readPowerLimits: RyzenPowerReader.Read, readTdp: tdpControl.ReadAppliedWatts), TimeProvider.System);
        var inventory = new CapabilityInventoryCollector(
            clock,
            identityReader,
            new CapabilityProbeCatalog(
                new WindowsWmiClassCatalog(),
                new WindowsDevicePathProbe(),
                softwareInventory,
                sensorAccess));
        var server = new SnapshotPipeServer(
            ServicePipeSecurity.PipeName,
            sensors,
            ServicePipeSecurity.Create,
            inventoryProvider: inventory);
        var broker = new PackagedTdpClientValidator(TrustedBrokerStore.NextToService());
        var tdpServer = new TdpServicePipeServer(
            TdpServicePipeSecurity.PipeName,
            tdpControl,
            TdpServicePipeSecurity.Create,
            broker);

        Host.CreateDefaultBuilder(args)
            .UseWindowsService(options => options.ServiceName = ServiceName)
            .ConfigureServices(services =>
            {
                services.AddHostedService(
                    _ => new SnapshotServiceWorker(server));
                services.AddHostedService(
                    _ => new TdpServiceWorker(tdpServer));
                services.AddHostedService(_ => new CompanionLaunchWorker());
                services.AddSingleton<IHostedService>(provider => new SnapshotServiceWorker(
                    new HudPipeServer(sensors, broker, provider.GetRequiredService<ILogger<HudPipeServer>>())));
            })
            .Build()
            .Run();
        return 0;
    }
}
