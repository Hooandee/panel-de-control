using System.Text.Json.Nodes;
using PanelDeControl.Core.Upscalers;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class UserSourceMatchTests : IDisposable
{
    private readonly string folder = Path.Combine(Path.GetTempPath(), "pdc-match-" + Guid.NewGuid().ToString("N"));

    public UserSourceMatchTests() => Directory.CreateDirectory(folder);

    public void Dispose() => Directory.Delete(folder, true);

    private string Make(string name, DateTime written)
    {
        var path = Path.Combine(folder, name);
        File.WriteAllText(path, "x");
        File.SetLastWriteTimeUtc(path, written);
        return path;
    }

    private static readonly string[] Archives = { ".zip", ".7z", ".rar" };

    [Fact]
    public void OnlyAStableDownloadFromThisVisitIsAutomatic()
    {
        var opened = DateTime.UtcNow.AddMinutes(-1);
        UpscalerCandidate FileAt(long size, int seconds) => new()
        {
            Path = "ERSS.zip", Size = size, WrittenUtc = opened.AddSeconds(seconds).Ticks,
        };
        Assert.False(UserSourceMatch.StableDownload(null, FileAt(4, 1), opened));
        Assert.False(UserSourceMatch.StableDownload(FileAt(4, -1), FileAt(4, -1), opened));
        Assert.False(UserSourceMatch.StableDownload(FileAt(4, 1), FileAt(5, 1), opened));
        Assert.False(UserSourceMatch.StableDownload(FileAt(5, 1), FileAt(5, 2), opened));
        Assert.True(UserSourceMatch.StableDownload(FileAt(5, 2), FileAt(5, 2), opened));
    }

    [Fact]
    public void TheEmbeddedPatternsAreTheSharedFile()
    {
        var shared = JsonNode.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "Data", "Upscalers", "user_file_patterns.json")))!.AsObject();
        static Dictionary<string, string[]> Table(JsonNode? node) =>
            node!.AsObject().ToDictionary(item => item.Key, item => item.Value!.AsArray().Select(pattern => pattern!.GetValue<string>()).ToArray());

        Assert.Equal(Table(shared["mods"]).OrderBy(item => item.Key).Select(item => item.Key + "=" + string.Join("|", item.Value)),
            UserSourceMatch.ModPatterns.OrderBy(item => item.Key).Select(item => item.Key + "=" + string.Join("|", item.Value)));
        Assert.Equal(Table(shared["user_files"]).OrderBy(item => item.Key).Select(item => item.Key + "=" + string.Join("|", item.Value)),
            UserSourceMatch.FilePatterns.OrderBy(item => item.Key).Select(item => item.Key + "=" + string.Join("|", item.Value)));
        Assert.Equal(new[] { "ERSS" }, UserSourceMatch.ForMod("1245620"));
        Assert.Equal(new[] { "UpscalerBase", "PDPerf" }, UserSourceMatch.ForDependency("puredark-upscaler-base"));
        Assert.Empty(UserSourceMatch.ForMod("1"));
        Assert.True(UserSourceMatch.ModPatterns.Keys.All(UserMods.Downloads.ContainsKey));
    }

    [Theory]
    [InlineData("ERSS-FG v4.zip", "ERSS", true)]
    [InlineData("my-erss-pack.7z", "ERSS", true)]
    [InlineData("other.zip", "ERSS", false)]
    [InlineData("UpscalerBasePlugin-502-1-1-2.zip", "*upscalerbase*", true)]
    [InlineData("PDPerf.dll", "PD?erf*", true)]
    [InlineData("PDPerf.dll", "PD?erf", false)]
    public void APatternIsACaseInsensitiveSubstringOrAGlob(string name, string pattern, bool expected) =>
        Assert.Equal(expected, UserSourceMatch.Matches(name, new[] { pattern }));

    [Fact]
    public void TheNewestMatchingFileWinsAndNonMatchingOnesAreIgnored()
    {
        var now = DateTime.UtcNow;
        Make("ERSS-old.zip", now.AddDays(-5));
        var newest = Make("ERSS-new.zip", now.AddDays(-1));
        Make("unrelated.zip", now);
        Make("ERSS-notes.txt", now);

        var found = UserSourceMatch.Find(new[] { folder }, new[] { "ERSS" }, Archives, null);

        Assert.Equal(new[] { "ERSS-new.zip", "ERSS-old.zip" }, found.Select(item => item.Filename));
        Assert.Equal(newest, found[0].Path);
        Assert.Empty(UserSourceMatch.Find(new[] { folder }, new[] { "nothing" }, Archives, null));
        Assert.Empty(UserSourceMatch.Find(new[] { folder }, Array.Empty<string>(), Archives, null));
        Assert.Empty(UserSourceMatch.Find(new[] { Path.Combine(folder, "missing") }, new[] { "ERSS" }, Archives, null));
    }

    [Fact]
    public void AFileWrittenAfterThePageWasOpenedIsPreferredOverANewerLookingOldOne()
    {
        var opened = DateTime.UtcNow.AddMinutes(-10);
        Make("ERSS-a.zip", opened.AddMinutes(-30));
        Make("ERSS-b.zip", opened.AddMinutes(2));
        Make("ERSS-c.zip", opened.AddMinutes(5));

        var found = UserSourceMatch.Find(new[] { folder }, new[] { "ERSS" }, Archives, opened);
        Assert.Equal(new[] { "ERSS-c.zip", "ERSS-b.zip", "ERSS-a.zip" }, found.Select(item => item.Filename));

        var none = UserSourceMatch.Find(new[] { folder }, new[] { "ERSS" }, Archives, DateTime.UtcNow.AddDays(1));
        Assert.Equal("ERSS-c.zip", none[0].Filename);
    }

    [Fact]
    public void ThePickFileAndSuggestFileRequestsCarryNoPath()
    {
        Assert.Equal(UpscalersOperation.PickFile, UpscalersWireCodec.DeserializeRequest(UpscalersWireCodec.SerializeRequest(UpscalersRequest.PickFile("1245620", null, "pw", true))).Operation);
        Assert.Equal(UpscalersOperation.SuggestFile, UpscalersWireCodec.DeserializeRequest(UpscalersWireCodec.SerializeRequest(UpscalersRequest.SuggestFile("1245620", "puredark-upscaler-base"))).Operation);
        var withPath = UpscalersWireCodec.SerializeRequest(UpscalersRequest.PickFile("1245620", null, null, true)).Replace("}", ",\"path\":\"C:\\\\a.zip\"}");
        Assert.Throws<InvalidDataException>(() => UpscalersWireCodec.DeserializeRequest(withPath));
    }
}
