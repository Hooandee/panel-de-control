using System.Numerics;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using PanelDeControl.Hardware.Themes;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class ReleaseChannelTests : IDisposable
{
    private readonly string root = Directory.CreateTempSubdirectory("pdc-channels-").FullName;

    public static TheoryData<string> CaseNames
    {
        get
        {
            var names = new TheoryData<string>();
            foreach (var item in ChannelContract.Read("channel-cases")["cases"]!.AsArray())
            {
                names.Add(item!["name"]!.GetValue<string>());
            }

            return names;
        }
    }

    public void Dispose() => Directory.Delete(root, recursive: true);

    [Theory]
    [MemberData(nameof(CaseNames))]
    public void OffersWhatTheContractSays(string name)
    {
        var contract = ChannelContract.Read("channel-cases");
        var item = contract["cases"]!.AsArray().Single(candidate => candidate!["name"]!.GetValue<string>() == name)!;
        var panel = contract["panel"]!.GetValue<string>();

        var offer = ReleaseChannels.Resolve(
            Parse(Published())[item["product"]!.GetValue<string>()],
            item["saved"]?.GetValue<string>(),
            item["installed"]?.GetValue<string>(),
            minimum => ReleaseList.CompareVersions(panel, minimum) >= 0);

        var expected = item["expected"]!;
        Assert.Equal(expected["channel"]!.GetValue<string>(), offer.Channel);
        Assert.Equal(expected["action"]!.GetValue<string>(), offer.Action);
        Assert.Equal(expected["version"]?.GetValue<string>(), offer.Build?.Version);
        Assert.Equal(expected["source"]?.GetValue<string>(), offer.Source);
    }

    [Fact]
    public void AThemeThatDidNotComeFromUsIsLeftAlone() =>
        Assert.Equal("none", ReleaseChannels.Resolve(Parse(Published())["both-channels"], null, "v3-custom", _ => true).Action);

    [Fact]
    public void TheListCanGrowWithoutBreakingThisVersion()
    {
        var list = Published();
        list["signedAt"] = "later";
        var product = ChannelContract.Product(list, "both-channels");
        product["badge"] = new JsonObject { ["new"] = true };
        product["releases"]![0]!["artifacts"]!["android"] = new JsonObject { ["anything"] = 1 };
        list["products"]!.AsArray().Add(new JsonObject { ["id"] = "future", ["kind"] = "launcher" });

        Assert.Equal(Parse(Published()).Keys.Order(), Parse(list).Keys.Order());
    }

    [Theory]
    [InlineData("url", "\"https://evil.test/theme.zip\"")]
    [InlineData("sha256", "\"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\"")]
    [InlineData("size", "0")]
    [InlineData("version", "\"99999999999999999999999999999999999.0.0\"")]
    [InlineData("version", "\"1.0.0\\n\"")]
    [InlineData("access", "\"early\"")]
    public void AProductThatCannotBeTrustedIsLeftOutAlone(string field, string value)
    {
        var list = Published();
        var build = ChannelContract.Product(list, "stable-only")["releases"]![0]!;
        var target = field is "version" or "access" ? build : build["artifacts"]!["any"]!;
        target[field] = JsonNode.Parse(value);

        Assert.DoesNotContain("stable-only", Parse(list).Keys);
        Assert.Contains("both-channels", Parse(list).Keys);
    }

    [Fact]
    public void AnEarlyBuildNeverBringsAnAddress()
    {
        var list = Published();
        ChannelContract.Product(list, "both-channels")["releases"]![0]!["artifacts"]!["any"]!["url"] = "https://evil.test/theme.zip";

        Assert.Null(Parse(list)["both-channels"].Builds["1.1.0"].Artifacts["any"].Url);
    }

    [Theory]
    [InlineData("v0.120.0/panel-de-control.zip", true)]
    [InlineData("../../../../evil/app/releases/download/v1/a.zip", false)]
    [InlineData("v1/%2e%2e/a.zip", false)]
    [InlineData("v1/a.zip?x=1", false)]
    [InlineData("v1/a.zip#x", false)]
    [InlineData("a.zip", false)]
    public void AnAppAddressCannotLeaveOurReleases(string tail, bool trusted)
    {
        var list = Published();
        var app = ChannelContract.Product(list, "stable-only");
        app["kind"] = "app";
        var artifact = app["releases"]![0]!["artifacts"]!["any"]!.DeepClone();
        artifact["url"] = "https://github.com/Hooandee/panel-de-control/releases/download/" + tail;
        app["releases"]![0]!["artifacts"] = new JsonObject { ["windows"] = artifact };

        Assert.Equal(trusted, Parse(list).ContainsKey("stable-only"));
    }

    [Theory]
    [InlineData("{\"schemaVersion\":3,\"revision\":1,\"products\":[]}")]
    [InlineData("{\"schemaVersion\":2,\"revision\":0,\"products\":[]}")]
    [InlineData("{\"schemaVersion\":2,\"revision\":1,\"products\":null}")]
    [InlineData("[]")]
    [InlineData("")]
    public void AnUnknownListIsRefused(string text) =>
        Assert.Throws<FormatException>(() => ReleaseList.Parse(Encoding.UTF8.GetBytes(text)));

    [Fact]
    public void ReadsWhatThePublishingToolSigns()
    {
        var signed = ChannelContract.Read("signed")["signed"]!;
        var payload = signed["payload"]!.GetValue<string>();

        Assert.Equal(payload, Encoding.UTF8.GetString(Open(signed)));
        Assert.Equal(payload, Encoding.UTF8.GetString(Open(signed, new string('f', 768), ChannelContract.Keys[0])));
        Assert.Throws<FormatException>(() => Open(signed, new string('f', 768)));
        Assert.Throws<FormatException>(() => ReleaseSignature.Open(ChannelContract.Bytes(signed), Array.Empty<string>(), ReleaseList.MaximumSignedBytes));
    }

    [Fact]
    public void RefusesAnythingElse()
    {
        var signed = ChannelContract.Read("signed")["signed"]!.AsObject();
        var payload = signed["payload"]!.GetValue<string>();
        var signature = Convert.FromBase64String(signed["signature"]!.GetValue<string>());
        var flipped = signature.ToArray();
        flipped[^1] ^= 1;
        var beyond = (new BigInteger(signature, isUnsigned: true, isBigEndian: true) + ChannelContract.Hex(ChannelContract.Keys[0]))
            .ToByteArray(isUnsigned: true, isBigEndian: true);
        var changes = new (string Field, JsonNode? Value)[]
        {
            ("payload", payload.Replace('7', '8')),
            ("payload", payload + " "),
            ("payload", null),
            ("payload", 7),
            ("signature", Convert.ToBase64String(new byte[384])),
            ("signature", Convert.ToBase64String(flipped)),
            ("signature", Convert.ToBase64String(beyond)),
            ("signature", Convert.ToBase64String(signature.Prepend((byte)0).ToArray())),
            ("signature", "?"),
            ("signature", "ñ"),
            ("signature", null),
            ("extra", "é"),
        };
        foreach (var (field, value) in changes)
        {
            var changed = signed.DeepClone();
            changed[field] = value;
            Assert.Throws<FormatException>(() => Open(changed));
        }

        Assert.Throws<FormatException>(() => Open(JsonNode.Parse(payload)!));
        foreach (var hostile in new[] { new string('[', 100_000), "", "{\"payload\":\"\\ud800\",\"signature\":\"\"}" })
        {
            Assert.Throws<FormatException>(() => ReleaseSignature.Open(Encoding.UTF8.GetBytes(hostile), ChannelContract.Keys, ReleaseList.MaximumSignedBytes));
        }
    }

    [Fact]
    public void TheKeysInUseAreStrongEnough()
    {
        Assert.Equal(2, ReleaseSignature.Keys.Count);
        Assert.All(ReleaseSignature.Keys, key => Assert.Equal(3072, ChannelContract.Hex(key).GetBitLength()));
    }

    [Fact]
    public void AnOlderListNeverReplacesANewerOneEvenAfterRestarting()
    {
        var path = Path.Combine(root, "releases.json");
        var first = new NewestReleaseList(path, ChannelContract.Keys);
        Assert.Null(first.Known);
        Assert.Equal(5, first.Offer(Listed(5)).Revision);
        Assert.Equal(5, first.Offer(Listed(4)).Revision);

        var again = new NewestReleaseList(path, ChannelContract.Keys);
        Assert.Equal(5, again.Known!.Revision);
        Assert.Equal(5, again.Offer(Listed(4)).Revision);
        Assert.Equal(6, again.Offer(Listed(6)).Revision);
    }

    [Fact]
    public void AListThatCannotBeReadRightNowIsNotForgotten()
    {
        var path = Path.Combine(root, "releases.json");
        new NewestReleaseList(path, ChannelContract.Keys).Offer(Listed(5));
        var again = new NewestReleaseList(path, ChannelContract.Keys);
        using (new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.None))
        {
            Assert.Null(again.Known);
            Assert.Throws<FormatException>(() => again.Offer(Listed(4)));
        }

        Assert.Equal(5, again.Known!.Revision);
    }

    [Fact]
    public void WhatIsStoredIsNotTrustedEither()
    {
        var path = Path.Combine(root, "releases.json");
        var forged = JsonNode.Parse(Listed(5))!;
        forged["payload"] = forged["payload"]!.GetValue<string>().Replace('5', '9');
        foreach (var stored in new[] { Array.Empty<byte>(), Encoding.UTF8.GetBytes("{}"), ChannelContract.Bytes(forged) })
        {
            File.WriteAllBytes(path, stored);
            Assert.Null(new NewestReleaseList(path, ChannelContract.Keys).Known);
        }
    }

    [Theory]
    [InlineData("")]
    [InlineData("[]")]
    [InlineData("{")]
    [InlineData("{\"a-theme\": \"beta\", \"Bad Id\": \"early\"}")]
    public void ADamagedChoicesFileCountsAsNothingChosen(string content)
    {
        var path = Path.Combine(root, "channels.json");
        File.WriteAllText(path, content);
        var choices = new ChannelChoices(path);
        Assert.Null(choices.Get("a-theme"));

        choices.Set("a-theme", "early");

        Assert.Equal("early", new ChannelChoices(path).Get("a-theme"));
        Assert.Throws<ArgumentException>(() => choices.Set("a-theme", "beta"));
    }

    private static JsonObject Published() => ChannelContract.Read("releases");

    private static IReadOnlyDictionary<string, ReleaseProduct> Parse(JsonObject list) => ReleaseList.Parse(ChannelContract.Bytes(list)).Products;

    private static byte[] Listed(int revision) =>
        ChannelContract.Sign(JsonSerializer.Serialize(new { schemaVersion = 2, revision, products = Array.Empty<object>() }));

    private static byte[] Open(JsonNode envelope, params string[] keys) =>
        ReleaseSignature.Open(ChannelContract.Bytes(envelope), keys.Length == 0 ? ChannelContract.Keys : keys, ReleaseList.MaximumSignedBytes);
}
