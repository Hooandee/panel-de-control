using PanelDeControl.Core.Upscalers;
using PanelDeControl.Hardware.Upscalers;
using Xunit;
using static PanelDeControl.TestSupport.TestTree;

namespace PanelDeControl.Hardware.Tests;

public sealed partial class UpscalerServiceTests
{
    private sealed class FakePicker : IFilePicker
    {
        public string? Choice { get; set; }

        public List<FilePickRequest> Asked { get; } = new();

        public string? Pick(FilePickRequest request)
        {
            Asked.Add(request);
            return Choice;
        }
    }

    [Fact]
    public async Task PickFileKeepsWhatTheUserChoosesInTheDialogAndReportsCancel()
    {
        AddGame("1245620", "Elden");
        Directory.CreateDirectory(Downloads);
        var picker = new FakePicker();
        var service = Service(picker: picker);

        Assert.Equal("cancelled", (await Send(service, UpscalersRequest.PickFile("1245620", null, null, true))).ErrorCode);
        var asked = Assert.Single(picker.Asked);
        Assert.Equal(Downloads, asked.InitialFolder);
        Assert.Equal(new[] { ".zip", ".7z", ".rar" }, asked.Extensions);

        picker.Choice = ModZip(Downloads);
        var added = await Send(service, UpscalersRequest.PickFile("1245620", null, null, true));
        Assert.Equal(UpscalersResponseStatus.Ok, added.Status);
        Assert.Equal("ERSS-FG 1.2.zip", added.Game!.Mod!.Filename);
    }

    private sealed class LockedArchive : IUserArchive
    {
        public ArchiveListing List(string path, string? password) => new(new[] { new ArchiveEntry("mod.dll", 3) }, string.IsNullOrEmpty(password));

        public void Extract(string path, IReadOnlyList<KeyValuePair<string, string>> wanted, string destination, string? password)
        {
            foreach (var pair in wanted)
            {
                Write(destination, pair.Key, "the mod");
            }
        }
    }

    [Fact]
    public async Task PickFileReturnsThePickedPathWhenTheArchiveNeedsAPassword()
    {
        AddGame("1245620", "Elden");
        Directory.CreateDirectory(Downloads);
        Write(Downloads, "locked.7z", "x");
        var chosen = Path.Combine(Downloads, "locked.7z");
        var service = Service(archive: new LockedArchive(), picker: new FakePicker { Choice = chosen });

        var locked = await Send(service, UpscalersRequest.PickFile("1245620", null, null, true));
        Assert.Equal("mod_password", locked.ErrorCode);
        Assert.Equal(chosen, locked.Path);
        Assert.Equal(chosen, UpscalersWireCodec.DeserializeResponse(UpscalersWireCodec.SerializeResponse(locked)).Path);

        var added = await Send(service, UpscalersRequest.AddMod("1245620", chosen, "free", true));
        Assert.Equal(UpscalersResponseStatus.Ok, added.Status);
        Assert.Null(added.Path);
    }

    [Fact]
    public async Task PickFileForADependencyOffersDllsAndAppliesTheSameChecksAsAddUserFile()
    {
        var data = UserFileData();
        LumaGame();
        var picker = new FakePicker { Choice = Zip(Downloads, "wrong.zip", ("other.dll", "x")) };
        var service = Service(prepare: PrepareCache, data: data, picker: picker);

        Assert.Equal("user_file_wrong", (await Send(service, UpscalersRequest.PickFile("1462040", "puredark-upscaler-base", null, true))).ErrorCode);
        Assert.Contains(".dll", Assert.Single(picker.Asked).Extensions);

        picker.Choice = Zip(Downloads, "UpscalerBasePlugin-502-1-1-2-1700000000.zip", ("PDPerfPlugin.dll", "MZ plugin"));
        Assert.Equal(UpscalersResponseStatus.Ok, (await Send(service, UpscalersRequest.PickFile("1462040", "puredark-upscaler-base", null, true))).Status);
        Assert.Equal("experimental_required", (await Send(service, UpscalersRequest.PickFile("1462040", "puredark-upscaler-base", null, false))).ErrorCode);
        Assert.Equal("unknown_dependency", (await Send(service, UpscalersRequest.PickFile("1462040", "luma-ff7", null, true))).ErrorCode);
    }

    [Fact]
    public void APickFileRequestCannotCarryAPath()
    {
        var wire = UpscalersWireCodec.SerializeRequest(UpscalersRequest.PickFile("1245620", null, null, true));
        Assert.Equal(UpscalersOperation.PickFile, UpscalersWireCodec.DeserializeRequest(wire).Operation);

        var withPath = wire.Replace("}", ",\"path\":\"C:\\\\Users\\\\x\\\\Downloads\\\\a.zip\"}");
        Assert.Throws<InvalidDataException>(() => UpscalersWireCodec.DeserializeRequest(withPath));
        Assert.Throws<InvalidDataException>(() => UpscalersWireCodec.SerializeRequest(UpscalersRequest.PickFile("1462040", "puredark-upscaler-base", "secret", true)));
        var suggestWithPath = UpscalersWireCodec.SerializeRequest(UpscalersRequest.SuggestFile("1245620", null)).Replace("}", ",\"path\":\"C:\\\\a.zip\"}");
        Assert.Throws<InvalidDataException>(() => UpscalersWireCodec.DeserializeRequest(suggestWithPath));
    }

    [Fact]
    public async Task SuggestFileOffersOnlyTheNewestMatchingDownloadAndPrefersOneWrittenSinceThePageWasOpened()
    {
        AddGame("1245620", "Elden");
        var opened = new List<Uri>();
        var service = Service(openPage: opened.Add);
        static async Task<string?> Suggested(UpscalerService service) =>
            (await service.HandleAsync(UpscalersRequest.SuggestFile("1245620", null), default)).Candidates!.Candidates.SingleOrDefault()?.Filename;

        Assert.Null(await Suggested(service));

        var older = ModZip(Downloads, "ERSS-FG 1.1.zip");
        File.SetLastWriteTimeUtc(older, DateTime.UtcNow.AddDays(-2));
        var newer = ModZip(Downloads, "erss-fg-v4.zip");
        File.SetLastWriteTimeUtc(newer, DateTime.UtcNow.AddDays(-1));
        var unrelated = ModZip(Downloads, "something-else.zip");
        File.SetLastWriteTimeUtc(unrelated, DateTime.UtcNow);
        Assert.Equal("erss-fg-v4.zip", await Suggested(service));

        Assert.Equal(UpscalersResponseStatus.Ok, (await Send(service, UpscalersRequest.OpenPage("1245620", UserMods.Downloads["1245620"]))).Status);
        Assert.Equal("erss-fg-v4.zip", await Suggested(service));
    }

    [Fact]
    public async Task SuggestFileForADependencyOffersOnlyAFileTheRecipeAccepts()
    {
        var data = UserFileData();
        LumaGame();
        var service = Service(prepare: PrepareCache, data: data);
        async Task<string?> Suggested() =>
            (await service.HandleAsync(UpscalersRequest.SuggestFile("1462040", "puredark-upscaler-base"), default)).Candidates!.Candidates.SingleOrDefault()?.Filename;

        Zip(Downloads, "UpscalerBase-wrong.zip", ("other.dll", "x"));
        Assert.Null(await Suggested());
        Zip(Downloads, "PDPerf-502-1-1-2-1700000000.zip", ("PDPerfPlugin.dll", "MZ plugin"));
        Assert.Equal("PDPerf-502-1-1-2-1700000000.zip", await Suggested());
    }
}
