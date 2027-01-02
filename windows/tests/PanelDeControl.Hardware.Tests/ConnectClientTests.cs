using System.Net;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using PanelDeControl.Hardware.Themes;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class ConnectClientTests : IDisposable
{
    private const string Origin = "https://connect.test";
    private static readonly string Token = new('a', 64);
    private static readonly string Other = new('b', 64);
    private static readonly byte[] Zip = Encoding.UTF8.GetBytes(string.Concat(Enumerable.Repeat("zip bytes", 100)));
    private static readonly ReleaseArtifact Build = new(Zip.Length, Convert.ToHexString(SHA256.HashData(Zip)).ToLowerInvariant(), null);
    private static readonly ConnectLinkCode Link = new("BCDF-GHJK", Origin + "/link?code=BCDFGHJK", 600, 3, "device-secret");

    private readonly string root = Directory.CreateTempSubdirectory("pdc-connect-").FullName;

    private string Session => Path.Combine(root, "connect.json");

    public static TheoryData<string> AnswerNames
    {
        get
        {
            var names = new TheoryData<string>();
            foreach (var answer in ChannelContract.Read("connect")["answers"]!.AsArray())
            {
                names.Add(answer!["name"]!.GetValue<string>());
            }

            return names;
        }
    }

    public void Dispose() => Directory.Delete(root, recursive: true);

    private static string Told(ThemeAccessAnswer answer) =>
        string.Join("|", answer.Access, answer.Installed, answer.Version, string.Join(",", answer.Theirs), string.Join(",", answer.Lost));

    [Theory]
    [MemberData(nameof(AnswerNames))]
    public async Task UnderstandsEveryDocumentedAnswer(string name)
    {
        var answer = ChannelContract.Read("connect")["answers"]!.AsArray().Single(item => item!["name"]!.GetValue<string>() == name)!;
        var (connect, _) = Linked(Documented(answer));
        Func<Task<object?>> call = answer["request"]!.GetValue<string>() switch
        {
            "POST /v1/links" => async () => (await connect.StartLinkAsync("Ally", default)).UserCode,
            "POST /v1/links/token" => async () => await connect.FinishLinkAsync(Link, () => true, default),
            "POST /v1/links/end" => async () =>
            {
                await connect.EndLinkAsync(Link, "cancelled");
                return null;
            },
            "GET /v1/access" => async () => Told(await connect.AccessAsync("hooandee-gallery", default)),
            "GET /v1/builds" => async () => await connect.DownloadAsync("hooandee-gallery", "1.0.0", "any", Build, default),
            "DELETE /v1/device" => async () =>
            {
                await connect.UnlinkAsync(default);
                return null;
            },
            var request => throw new InvalidOperationException(request),
        };

        if (answer["status"]!.GetValue<int>() < 400)
        {
            object? expected = name switch
            {
                "link started" => Link.UserCode,
                "link waiting" => false,
                "link approved" => true,
                "build delivered" => Zip,
                "link ended" or "console unlinked" => null,
                _ => string.Join("|", new[] { "access", "installed", "version", "theirs", "lost" }.Select(field => answer["body"]![field]?.ToJsonString().Trim('"', '[', ']'))),
            };
            Assert.Equal(expected, await call());
        }
        else
        {
            var refusal = await Assert.ThrowsAsync<ConnectException>(call);
            var error = answer["body"]!["error"]!.GetValue<string>();
            Assert.Equal(error == "invalid_name" ? "unavailable" : error, refusal.Code);
            Assert.Equal(answer["retryAfter"]?.GetValue<int>(), refusal.RetryAfter);
        }

        Assert.Equal(answer["console"]!.GetValue<string>() != "forget_session", connect.Linked);
    }

    [Fact]
    public async Task TheSessionOnlyTravelsInItsHeader()
    {
        var server = new Server(Reply("{\"token\":\"" + Token + "\"}"), Reply("{\"access\":\"granted\"}"));
        var connect = new ConnectClient(Origin, Session, server);
        Assert.False(connect.Linked);
        Assert.True(await connect.FinishLinkAsync(Link, () => true, default));

        await connect.AccessAsync("a b&c", default);

        Assert.Equal($"GET {Origin}/v1/access?product=a%20b%26c Bearer {Token}", server.Requests[1]);
        Assert.Equal($"POST {Origin}/v1/links/token ", server.Requests[0]);
    }

    [Fact]
    public async Task AnApprovalThatComesAfterCancellingLinksNothing()
    {
        var server = new Server(Reply("{\"token\":\"" + Token + "\"}"), Reply("{}"));
        var connect = new ConnectClient(Origin, Session, server);

        Assert.False(await connect.FinishLinkAsync(Link, () => false, default));

        Assert.False(connect.Linked);
        Assert.Equal($"DELETE {Origin}/v1/device Bearer {Token}", server.Requests[1]);
    }

    [Fact]
    public async Task AFileHeldByAnotherProgramKeepsItsSessions()
    {
        var kept = "{\"token\":\"" + Token + "\",\"closing\":[\"" + Other + "\"]}";
        FileStream? held = null;
        var server = new Server(new HttpResponseMessage(HttpStatusCode.NoContent), Reply("{\"error\":\"unlinked\"}", 401));
        server.Asked = () => held = new FileStream(Session, FileMode.Open, FileAccess.ReadWrite, FileShare.None);
        File.WriteAllText(Session, kept);
        var connect = new ConnectClient(Origin, Session, server);

        await connect.ClosePendingAsync(default);
        await Assert.ThrowsAsync<IOException>(() => connect.UnlinkAsync(default));
        await Assert.ThrowsAsync<IOException>(() => connect.StartLinkAsync("PC", default));
        held!.Dispose();
        Assert.Equal(kept, File.ReadAllText(Session));

        Assert.Equal("unlinked", (await Assert.ThrowsAsync<ConnectException>(() => connect.AccessAsync("a-theme", default))).Code);
        held.Dispose();
        Assert.Equal(kept, File.ReadAllText(Session));
    }

    [Fact]
    public async Task AFileHeldForAMomentIsWaitedFor()
    {
        var (connect, server) = Linked(new HttpRequestException("offline"));
        var held = new FileStream(Session, FileMode.Open, FileAccess.ReadWrite, FileShare.None);
        using var release = new Timer(_ => held.Dispose(), null, 60, Timeout.Infinite);

        await connect.UnlinkAsync(default);

        Assert.Equal((null, Token), Stored());
    }

    [Fact]
    public void PrintingTheSecretsShowsNoneOfThem()
    {
        var secret = new string('a', 64);
        Assert.DoesNotContain(secret, new ConnectClient.Sessions(secret, new[] { secret }).ToString());
        Assert.DoesNotContain(secret, new ConnectLinkCode("BCDF-GHJK", "https://connect.test/link", 600, 3, secret).ToString());
    }

    [Fact]
    public async Task LinkingAgainClosesTheOldSessionOnlyAfterKeepingTheNewOne()
    {
        var (connect, server) = Linked(Reply("{\"token\":\"" + Other + "\"}"), new HttpRequestException("offline"));

        Assert.True(await connect.FinishLinkAsync(Link, () => true, default));

        Assert.Equal((Other, Token), Stored());
        Assert.Equal($"DELETE {Origin}/v1/device Bearer {Token}", server.Requests[1]);
    }

    [Fact]
    public async Task ALateRefusalDoesNotEraseANewerSession()
    {
        var (connect, server) = Linked(Reply("{\"error\":\"unlinked\"}", 401));
        server.Asked = () => Keep(Other);

        await Assert.ThrowsAsync<ConnectException>(() => connect.AccessAsync("hooandee-gallery", default));

        Assert.Equal(Other, Stored().Token);
    }

    [Fact]
    public async Task UnlinkingOfflineIsFinishedLater()
    {
        var (connect, server) = Linked(
            new HttpRequestException("offline"), Reply("{\"error\":\"unavailable\"}", 500), Reply("{\"error\":\"unlinked\"}", 401));
        await connect.UnlinkAsync(default);
        Assert.False(connect.Linked);

        await connect.ClosePendingAsync(default);
        Assert.True(File.Exists(Session));
        await connect.ClosePendingAsync(default);
        await connect.ClosePendingAsync(default);

        Assert.False(File.Exists(Session));
        Assert.Equal(3, server.Requests.Count);
        Assert.All(server.Requests, request => Assert.EndsWith("Bearer " + Token, request, StringComparison.Ordinal));
    }

    [Theory]
    [InlineData("offline", null, 0)]
    [InlineData("unavailable", "{}", 302)]
    [InlineData("unavailable", "<html>", 502)]
    [InlineData("unavailable", "<html>", 200)]
    [InlineData("unavailable", "{\"access\":\"maybe\"}", 200)]
    [InlineData("unavailable", "[]", 200)]
    public async Task AnythingUnexpectedChangesNothing(string code, string? body, int status)
    {
        var (connect, server) = Linked(body is null ? new HttpRequestException("no route") : Reply(body, status));

        var refusal = await Assert.ThrowsAsync<ConnectException>(() => connect.AccessAsync("hooandee-gallery", default));

        Assert.Equal(code, refusal.Code);
        Assert.True(connect.Linked);
        Assert.Single(server.Requests);
    }

    [Fact]
    public async Task AnAnswerThatNeverEndsIsRefused()
    {
        var (connect, _) = Linked(Reply("{\"access\":\"granted\"" + new string(' ', 9000) + "}"));
        Assert.Equal("unavailable", (await Assert.ThrowsAsync<ConnectException>(() => connect.AccessAsync("a-theme", default))).Code);
    }

    [Theory]
    [InlineData(1, 0, "mismatch")]
    [InlineData(-1, 0, "offline")]
    [InlineData(0, 1, "mismatch")]
    public async Task OnlyThePublishedBuildIsAccepted(int longer, int flip, string code)
    {
        var body = longer > 0 ? Zip.Append((byte)0).ToArray() : Zip[..(Zip.Length + longer)];
        body[^1] ^= (byte)flip;
        var (connect, _) = Linked(new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(body) });

        var refusal = await Assert.ThrowsAsync<ConnectException>(() => connect.DownloadAsync("a-theme", "1.0.0", "any", Build, default));

        Assert.Equal(code, refusal.Code);
    }

    [Fact]
    public async Task ACodeThatPointsElsewhereIsRefused()
    {
        var (connect, _) = Linked(Reply(
            "{\"deviceCode\":\"d\",\"userCode\":\"u\",\"url\":\"https://connect.test.evil.test/link\",\"expiresIn\":600,\"interval\":3}", 201));
        await Assert.ThrowsAsync<ConnectException>(() => connect.StartLinkAsync("Ally", default));
    }

    [Theory]
    [InlineData("http://connect.test")]
    [InlineData("https://connect.test/path")]
    [InlineData("https://user@connect.test")]
    public void OnlyAcceptsASecureAddress(string address) =>
        Assert.Throws<ArgumentException>(() => new ConnectClient(address, Session, new Server()));

    [Theory]
    [InlineData("a6efe63b3cb1ec9b-MAD", "a6efe63b3cb1ec9b")]
    [InlineData("nothing useful", null)]
    public async Task ARefusalCarriesWhatFindsItInTheLog(string ray, string? expected)
    {
        var answer = Reply("{\"error\":\"no_access\"}", 403);
        answer.Headers.TryAddWithoutValidation("CF-Ray", ray);
        var (connect, _) = Linked(answer);
        Assert.Equal(expected, (await Assert.ThrowsAsync<ConnectException>(() => connect.AccessAsync("a-theme", default))).Reference);
    }

    [Fact]
    public async Task ASuccessfulAnswerAlsoCarriesIt()
    {
        var answer = Reply("{\"access\":\"granted\"}");
        answer.Headers.TryAddWithoutValidation("CF-Ray", "a6efe63b3cb1ec9b-MAD");
        string? reference = null;
        await Linked(answer).Item1.AccessAsync("a-theme", default, found => reference = found);
        Assert.Equal("a6efe63b3cb1ec9b", reference);
    }

    [Fact]
    public async Task AnotherWayInWhenTheNetworkCutsOffTheFirst()
    {
        const string second = "https://second.test";
        Keep(Token);
        var clock = new Clock();
        var server = new Server("cut", Granted(), Granted(), Granted(), Granted());
        using var connect = new ConnectClient(Origin, Session, server, second, clock);
        await connect.AccessAsync("a-theme", default);
        await connect.AccessAsync("a-theme", default);
        clock.Now += TimeSpan.FromMinutes(15);
        await connect.AccessAsync("a-theme", default);
        await connect.AccessAsync("a-theme", default);
        Assert.Equal(new[] { Origin, second, second, Origin, Origin }, server.Requests.Select(request => request.Split(' ')[1].Split("/v1")[0]));

        static HttpResponseMessage Granted() => Reply("{\"access\":\"granted\"}");
    }

    [Fact]
    public async Task ARefusalIsAnAnswerAndBothWaysCutOffIsOffline()
    {
        Keep(Token);
        var refused = new Server(Refused());
        using var answered = new ConnectClient(Origin, Session, refused, "https://second.test");
        Assert.Equal("relink", (await Assert.ThrowsAsync<ConnectException>(() => answered.AccessAsync("a-theme", default))).Code);
        Assert.Single(refused.Requests);

        var somebodyElse = new Server(Reply("<html>", 503), Refused());
        using var moved = new ConnectClient(Origin, Session, somebodyElse, "https://second.test");
        Assert.Equal("relink", (await Assert.ThrowsAsync<ConnectException>(() => moved.AccessAsync("a-theme", default))).Code);

        var cut = new Server("cut", "cut");
        using var offline = new ConnectClient(Origin, Session, cut, "https://second.test");
        Assert.Equal("offline", (await Assert.ThrowsAsync<ConnectException>(() => offline.AccessAsync("a-theme", default))).Code);
        Assert.Equal(2, cut.Requests.Count);

        static HttpResponseMessage Refused() => new(HttpStatusCode.Forbidden) { Content = new StringContent("{\"error\":\"relink\"}", Encoding.UTF8, "application/json") };
    }

    [Theory]
    [InlineData(200, "https://second.test")]
    [InlineData(503, Origin)]
    public async Task ThePhoneGetsTheAddressThatWorksOnEveryNetwork(int page, string shown)
    {
        var started = "{\"deviceCode\":\"d\",\"userCode\":\"u\",\"url\":\"" + Origin + "/link?code=u\",\"expiresIn\":600,\"interval\":3}";
        using var connect = new ConnectClient(Origin, Session, new Server(Reply(started, 201), Reply(string.Empty, page)), "https://second.test");
        Assert.Equal(shown + "/link?code=u", (await connect.StartLinkAsync("Claw", default)).Url);
    }

    private sealed class Clock : TimeProvider
    {
        public DateTimeOffset Now { get; set; } = new(2027, 1, 1, 0, 0, 0, TimeSpan.Zero);

        public override DateTimeOffset GetUtcNow() => Now;
    }

    private static HttpResponseMessage Reply(string body, int status = 200) => new((HttpStatusCode)status) { Content = new StringContent(body) };

    private static HttpResponseMessage Documented(JsonNode answer)
    {
        if (answer["name"]!.GetValue<string>() == "build delivered")
        {
            return new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(Zip) };
        }

        var body = answer["body"]?.DeepClone().AsObject() ?? new JsonObject();
        foreach (var (field, value) in new[] { ("deviceCode", "device-secret"), ("userCode", Link.UserCode), ("url", Link.Url), ("token", Token) })
        {
            if (body.ContainsKey(field))
            {
                body[field] = value;
            }
        }

        var reply = Reply(body.ToJsonString(), answer["status"]!.GetValue<int>());
        if (answer["retryAfter"] is { } wait)
        {
            reply.Headers.TryAddWithoutValidation("Retry-After", wait.ToJsonString());
        }

        return reply;
    }

    private (ConnectClient Connect, Server Server) Linked(params object[] answers)
    {
        Keep(Token);
        var server = new Server(answers);
        return (new ConnectClient(Origin, Session, server), server);
    }

    private void Keep(string token) => File.WriteAllText(Session, "{\"token\":\"" + token + "\"}");

    private (string? Token, string? Closing) Stored()
    {
        var stored = JsonNode.Parse(File.ReadAllText(Session))!;
        return (stored["token"]?.GetValue<string>(), stored["closing"]?[0]?.GetValue<string>());
    }

    private sealed class Server : HttpMessageHandler
    {
        private readonly Queue<object> answers;

        public Server(params object[] answers) => this.answers = new Queue<object>(answers);

        public List<string> Requests { get; } = new();

        public Action? Asked { get; set; }

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            Requests.Add($"{request.Method} {request.RequestUri!.AbsoluteUri} {request.Headers.Authorization}");
            Asked?.Invoke();
            return answers.Dequeue() is HttpResponseMessage answer
                ? Task.FromResult(answer)
                : Task.FromException<HttpResponseMessage>(new HttpRequestException("offline"));
        }
    }
}
