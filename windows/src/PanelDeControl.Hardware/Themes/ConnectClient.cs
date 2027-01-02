using System.Globalization;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace PanelDeControl.Hardware.Themes;

/// <summary>
/// <see cref="Code"/> is a refusal of the contract, <c>offline</c>, <c>unavailable</c> or <c>mismatch</c>.
/// <see cref="Reference"/> finds the request in Connect's log.
/// </summary>
public sealed class ConnectException : Exception
{
    public ConnectException(string code, int? retryAfter = null, string? reference = null, Exception? cause = null)
        : base($"Connect refused: {code}", cause)
    {
        Code = code;
        RetryAfter = retryAfter;
        Reference = reference;
    }

    public string Code { get; }

    public int? RetryAfter { get; }

    public string? Reference { get; }
}

/// <summary>The device code is a secret: it never leaves the companion.</summary>
public sealed class ConnectLinkCode
{
    public ConnectLinkCode(string userCode, string url, int expiresIn, int interval, string deviceCode)
    {
        UserCode = userCode;
        Url = url;
        ExpiresIn = expiresIn;
        Interval = interval;
        DeviceCode = deviceCode;
    }

    public string UserCode { get; }

    public string Url { get; }

    public int ExpiresIn { get; }

    public int Interval { get; }

    internal string DeviceCode { get; }
}

public interface IConnectClient
{
    bool Linked { get; }

    /// <summary>Only when there is surely no session: one that cannot be read right now is not one that is gone.</summary>
    bool Unlinked { get; }

    Task<ConnectLinkCode> StartLinkAsync(string deviceName, CancellationToken cancellationToken);

    /// <summary>False while the person has not answered on their phone.</summary>
    Task<bool> FinishLinkAsync(ConnectLinkCode link, Func<bool> wanted, CancellationToken cancellationToken);

    /// <summary>Tells why this device stopped waiting. A Connect that cannot be reached changes nothing.</summary>
    Task EndLinkAsync(ConnectLinkCode link, string reason);

    /// <param name="answered">Gets what finds the request in Connect's log.</param>
    Task<ThemeAccessAnswer> AccessAsync(string product, CancellationToken cancellationToken, Action<string?>? answered = null);

    /// <summary>The bytes of the build, only when they are exactly the published ones.</summary>
    /// <param name="answered">Gets what finds the request in Connect's log.</param>
    Task<byte[]> DownloadAsync(string product, string version, string platform, ReleaseArtifact artifact, CancellationToken cancellationToken, Action<string?>? answered = null);

    Task UnlinkAsync(CancellationToken cancellationToken);

    Task ClosePendingAsync(CancellationToken cancellationToken);
}

/// <summary>
/// The only place that talks to Connect. The rest of Panel de Control asks for a link, an answer or a file, and never
/// sees addresses, sessions or HTTP.
/// </summary>
public sealed class ConnectClient : IConnectClient, IDisposable
{
    public const string Origin = "https://connect.hooandee.dev";

    /// <summary>Another way in to the same Connect, for networks that cut off the first one.</summary>
    public const string SecondOrigin = "https://link.hooandee.dev";

    private const int MaximumAnswerBytes = 4096;
    private const int StorageAttempts = 5;
    private const int StorageRetryMilliseconds = 50;
    private const int DefaultRetrySeconds = 10;
    private const int MaximumRetrySeconds = 24 * 60 * 60;
    private static readonly TimeSpan AnswerTimeout = TimeSpan.FromSeconds(10);
    // Waiting long for an address that is cut off only delays the other one.
    private static readonly TimeSpan ConnectTimeout = TimeSpan.FromSeconds(5);
    private static readonly TimeSpan ProbeTimeout = TimeSpan.FromSeconds(4);
    private static readonly TimeSpan StayOnSecond = TimeSpan.FromMinutes(15);
    private static readonly TimeSpan DownloadTimeout = TimeSpan.FromMinutes(5);
    private static readonly Regex Token = new(@"^[0-9a-f]{64}\z", RegexOptions.CultureInvariant);
    private static readonly Regex RayId = new(@"^[0-9a-f]{16}(?=-|\z)", RegexOptions.CultureInvariant);
    private static readonly HashSet<string> AccessAnswers = new(StringComparer.Ordinal) { "granted", "none", "relink", "unverified" };
    private static readonly HashSet<string> Refusals = new(StringComparer.Ordinal)
    {
        "denied", "expired", "no_access", "relink", "unverified", "not_found", "unlinked", "too_many_requests", "daily_limit",
    };

    private readonly string[] origins;
    private readonly TimeProvider clock;
    private long secondUntil;
    private readonly string sessionPath;
    private readonly HttpClient http;
    private readonly object gate = new();

    /// <param name="handler">Must not follow redirects: the session would travel with them.</param>
    public ConnectClient(string origin, string sessionPath, HttpMessageHandler? handler = null, string? second = null, TimeProvider? clock = null)
    {
        origins = second is null ? new[] { HttpsOrigin(origin) } : new[] { HttpsOrigin(origin), HttpsOrigin(second) };
        this.clock = clock ?? TimeProvider.System;
        this.sessionPath = sessionPath;
        http = new HttpClient(handler ?? new SocketsHttpHandler { AllowAutoRedirect = false, UseCookies = false, ConnectTimeout = ConnectTimeout }) { Timeout = Timeout.InfiniteTimeSpan };
    }

    public bool Linked
    {
        get
        {
            try
            {
                return Session() is not null;
            }
            catch (Exception exception) when (IsStorage(exception))
            {
                CompanionLog.Write("connect.session_read", exception.GetType().Name);
                return false;
            }
        }
    }

    public bool Unlinked
    {
        get
        {
            try
            {
                return Session() is null;
            }
            catch (Exception exception) when (IsStorage(exception))
            {
                return false;
            }
        }
    }

    public async Task<ConnectLinkCode> StartLinkAsync(string deviceName, CancellationToken cancellationToken)
    {
        var answer = await AskAsync(HttpMethod.Post, "/v1/links", new { name = deviceName }, Session(), cancellationToken).ConfigureAwait(false);
        try
        {
            var url = Text(answer, "url");
            if (!origins.Any(origin => url.StartsWith(origin + "/", StringComparison.Ordinal)))
            {
                throw new ConnectException("unavailable");
            }

            return new ConnectLinkCode(
                Text(answer, "userCode"),
                await ForPhoneAsync(url, cancellationToken).ConfigureAwait(false),
                answer.GetProperty("expiresIn").GetInt32(),
                Math.Max(1, answer.GetProperty("interval").GetInt32()),
                Text(answer, "deviceCode"));
        }
        catch (Exception exception) when (exception is KeyNotFoundException or InvalidOperationException or FormatException)
        {
            throw new ConnectException("unavailable", cause: exception);
        }
    }

    /// <summary>False while the person has not answered on their phone, or when this device stopped waiting for it.</summary>
    public async Task<bool> FinishLinkAsync(ConnectLinkCode link, Func<bool> wanted, CancellationToken cancellationToken)
    {
        var answer = await AskAsync(HttpMethod.Post, "/v1/links/token", new { deviceCode = link.DeviceCode }, null, cancellationToken).ConfigureAwait(false);
        if (TextOrNull(answer, "status") == "waiting")
        {
            return false;
        }

        var token = TextOrNull(answer, "token");
        if (token is null || !Token.IsMatch(token))
        {
            throw new ConnectException("unavailable");
        }

        var kept = false;
        Change(sessions =>
        {
            kept = wanted();
            return sessions.Token == token
                ? sessions
                : kept ? new Sessions(token, sessions.WithClosing(sessions.Token)) : new Sessions(sessions.Token, sessions.WithClosing(token));
        });
        await ClosePendingAsync(cancellationToken).ConfigureAwait(false);
        return kept;
    }

    public async Task EndLinkAsync(ConnectLinkCode link, string reason)
    {
        try
        {
            using var response = await SendAsync(HttpMethod.Post, "/v1/links/end", new { deviceCode = link.DeviceCode, reason }, null, CancellationToken.None).ConfigureAwait(false);
        }
        catch (ConnectException)
        {
        }
    }

    public async Task<ThemeAccessAnswer> AccessAsync(string product, CancellationToken cancellationToken, Action<string?>? answered = null)
    {
        var answer = await AskAsync(HttpMethod.Get, "/v1/access?product=" + Uri.EscapeDataString(product), null, RequireSession(), cancellationToken, answered).ConfigureAwait(false);
        return TextOrNull(answer, "access") is { } access && AccessAnswers.Contains(access)
            ? new ThemeAccessAnswer(access, TextOrNull(answer, "installed") ?? "unknown", TextOrNull(answer, "version"), Texts(answer, "theirs"), Texts(answer, "lost"))
            : throw new ConnectException("unavailable");
    }

    private static string[] Texts(JsonElement answer, string field) =>
        answer.TryGetProperty(field, out var list) && list.ValueKind == JsonValueKind.Array
            ? list.EnumerateArray().Where(item => item.ValueKind == JsonValueKind.String).Select(item => item.GetString()!).ToArray()
            : Array.Empty<string>();

    public async Task<byte[]> DownloadAsync(string product, string version, string platform, ReleaseArtifact artifact, CancellationToken cancellationToken, Action<string?>? answered = null)
    {
        var path = "/v1/builds/" + string.Join('/', new[] { product, version, platform }.Select(Uri.EscapeDataString));
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        deadline.CancelAfter(DownloadTimeout);
        using var response = await SendAsync(HttpMethod.Get, path, null, RequireSession(), cancellationToken, answered).ConfigureAwait(false);
        var bytes = await ReadAsync(response, artifact.Size, deadline.Token, cancellationToken).ConfigureAwait(false);
        if (bytes.LongLength < artifact.Size)
        {
            throw new ConnectException("offline");
        }

        return bytes.LongLength == artifact.Size && Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant() == artifact.Sha256
            ? bytes
            : throw new ConnectException("mismatch");
    }

    /// <summary>Done for this device at once, even offline; Connect hears about it as soon as it can be reached.</summary>
    public async Task UnlinkAsync(CancellationToken cancellationToken)
    {
        Change(sessions => new Sessions(null, sessions.WithClosing(sessions.Token)));
        await ClosePendingAsync(cancellationToken).ConfigureAwait(false);
    }

    /// <summary>Closes the sessions this device no longer uses, so they do not keep places in the account.</summary>
    public async Task ClosePendingAsync(CancellationToken cancellationToken)
    {
        try
        {
            await CloseAsync(cancellationToken).ConfigureAwait(false);
        }
        catch (Exception exception) when (IsStorage(exception))
        {
            CompanionLog.Write("connect.close_pending", exception.GetType().Name);
        }
    }

    private async Task CloseAsync(CancellationToken cancellationToken)
    {
        foreach (var token in ReadSessions().Closing)
        {
            try
            {
                using var response = await SendAsync(HttpMethod.Delete, "/v1/device", null, token, cancellationToken).ConfigureAwait(false);
            }
            catch (ConnectException exception)
            {
                if (exception.Code != "unlinked")
                {
                    return;
                }
            }

            Change(sessions => sessions with { Closing = sessions.Closing.Where(old => old != token).ToArray() });
        }
    }

    public void Dispose() => http.Dispose();

    private static string Text(JsonElement answer, string field) => answer.GetProperty(field).GetString() ?? throw new FormatException(field);

    private static string? TextOrNull(JsonElement answer, string field) =>
        answer.TryGetProperty(field, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() : null;

    private string? Session() => ReadSessions().Token;

    private string RequireSession() => Session() ?? throw new ConnectException("unlinked");

    /// <summary>Only a missing or damaged file means no sessions. One that cannot be read right now is an error, or it would be overwritten.</summary>
    private Sessions ReadSessions()
    {
        lock (gate)
        {
            try
            {
                if (ReadFile() is { Length: <= 64 * 1024 } content)
                {
                    using var document = JsonDocument.Parse(content);
                    var root = document.RootElement;
                    var closing = root.TryGetProperty("closing", out var list) && list.ValueKind == JsonValueKind.Array
                        ? list.EnumerateArray().Where(item => item.ValueKind == JsonValueKind.String).Select(item => item.GetString()!).Where(token => Token.IsMatch(token)).ToArray()
                        : Array.Empty<string>();
                    return new Sessions(TextOrNull(root, "token") is { } token && Token.IsMatch(token) ? token : null, closing);
                }
            }
            catch (Exception exception) when (exception is JsonException or InvalidOperationException)
            {
                CompanionLog.Write("connect.session_read", exception.GetType().Name);
            }

            return Sessions.Empty;
        }
    }

    private byte[]? ReadFile() => Persist(() =>
    {
        try
        {
            return File.ReadAllBytes(sessionPath);
        }
        catch (Exception exception) when (exception is FileNotFoundException or DirectoryNotFoundException)
        {
            return null;
        }
    });

    // An antivirus holds a file for a moment after it changes.
    private static T Persist<T>(Func<T> operation)
    {
        for (var attempt = 1; ; attempt++)
        {
            try
            {
                return operation();
            }
            catch (Exception exception) when (attempt < StorageAttempts && IsStorage(exception))
            {
                Thread.Sleep(StorageRetryMilliseconds);
            }
        }
    }

    private static bool IsStorage(Exception exception) => exception is IOException or UnauthorizedAccessException;

    // It lives in the user's own profile folder, which Windows keeps from other accounts.
    private void Change(Func<Sessions, Sessions> change)
    {
        lock (gate)
        {
            var next = change(ReadSessions());
            if (next.Token is null && next.Closing.Count == 0)
            {
                Persist(() =>
                {
                    if (File.Exists(sessionPath))
                    {
                        File.Delete(sessionPath);
                    }

                    return true;
                });
                return;
            }

            var content = new Dictionary<string, object>();
            if (next.Token is not null)
            {
                content["token"] = next.Token;
            }

            if (next.Closing.Count > 0)
            {
                content["closing"] = next.Closing;
            }

            Persist(() =>
            {
                AtomicFile.Write(sessionPath, JsonSerializer.SerializeToUtf8Bytes(content));
                return true;
            });
        }
    }

    private async Task<JsonElement> AskAsync(HttpMethod method, string path, object? body, string? token, CancellationToken cancellationToken, Action<string?>? answered = null)
    {
        using var response = await SendAsync(method, path, body, token, cancellationToken, answered).ConfigureAwait(false);
        return await DecodeAsync(response, cancellationToken).ConfigureAwait(false);
    }

    private static async Task<JsonElement> DecodeAsync(HttpResponseMessage response, CancellationToken cancellationToken)
    {
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        timeout.CancelAfter(AnswerTimeout);
        var bytes = await ReadAsync(response, MaximumAnswerBytes, timeout.Token, cancellationToken).ConfigureAwait(false);
        try
        {
            using var document = JsonDocument.Parse(bytes);
            if (bytes.Length <= MaximumAnswerBytes && document.RootElement.ValueKind == JsonValueKind.Object)
            {
                return document.RootElement.Clone();
            }
        }
        catch (JsonException)
        {
        }

        throw new ConnectException("unavailable");
    }

    /// <summary>At most one byte more than <paramref name="maximum"/>, enough to know that there was too much.</summary>
    private static async Task<byte[]> ReadAsync(HttpResponseMessage response, long maximum, CancellationToken deadline, CancellationToken cancellationToken)
    {
        try
        {
            await using var stream = await response.Content.ReadAsStreamAsync(deadline).ConfigureAwait(false);
            using var buffer = new MemoryStream();
            var chunk = new byte[64 * 1024];
            int read;
            while (buffer.Length <= maximum
                && (read = await stream.ReadAsync(chunk.AsMemory(0, (int)Math.Min(chunk.Length, maximum - buffer.Length + 1)), deadline).ConfigureAwait(false)) > 0)
            {
                buffer.Write(chunk, 0, read);
            }

            return buffer.ToArray();
        }
        catch (Exception exception) when (IsOffline(exception, cancellationToken))
        {
            throw new ConnectException("offline", cause: exception);
        }
    }

    private static bool IsOffline(Exception exception, CancellationToken cancellationToken) =>
        exception is HttpRequestException or IOException || (exception is OperationCanceledException && !cancellationToken.IsCancellationRequested);

    private async Task<HttpResponseMessage> SendAsync(HttpMethod method, string path, object? body, string? token, CancellationToken cancellationToken, Action<string?>? answered = null)
    {
        var response = await ReachAsync(method, path, body, token, cancellationToken).ConfigureAwait(false);
        var ray = RayId.Match(Header(response, "CF-Ray") ?? string.Empty);
        var found = ray.Success ? ray.Value : null;
        answered?.Invoke(found);
        if (response.IsSuccessStatusCode)
        {
            return response;
        }

        using (response)
        {
            throw await RefusalAsync(response, token, found, cancellationToken).ConfigureAwait(false);
        }
    }

    /// <summary>The phone may be on a network that cuts off the first address while this device is not: the second serves both.</summary>
    private async Task<string> ForPhoneAsync(string url, CancellationToken cancellationToken)
    {
        if (origins.Length == 1 || !url.StartsWith(origins[0] + "/", StringComparison.Ordinal))
        {
            return url;
        }

        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        timeout.CancelAfter(ProbeTimeout);
        try
        {
            using var request = Ask(HttpMethod.Get, origins[1] + "/link", null, null);
            using var page = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, timeout.Token).ConfigureAwait(false);
            return page.StatusCode == HttpStatusCode.OK ? origins[1] + url[origins[0].Length..] : url;
        }
        catch (Exception exception) when (IsOffline(exception, cancellationToken))
        {
            return url;
        }
    }

    /// <summary>
    /// Any answer of Connect counts, also a refusal: only an address that cannot be reached, or where something else answers
    /// for it, is left for the other. One that is slow to answer is not: it may be halfway through the work.
    /// </summary>
    private async Task<HttpResponseMessage> ReachAsync(HttpMethod method, string path, object? body, string? token, CancellationToken cancellationToken)
    {
        var staying = clock.GetUtcNow().UtcTicks < Interlocked.Read(ref secondUntil);
        var order = staying ? origins.Reverse().ToArray() : origins;
        for (var index = 0; ; index++)
        {
            var last = index == order.Length - 1;
            using var request = Ask(method, order[index] + path, body, token);
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
            timeout.CancelAfter(AnswerTimeout);
            try
            {
                var response = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, timeout.Token).ConfigureAwait(false);
                if (!FromConnect(response))
                {
                    if (last)
                    {
                        return response;
                    }

                    response.Dispose();
                    continue;
                }

                if (order[index] == origins[0])
                {
                    Interlocked.Exchange(ref secondUntil, 0);
                }
                else if (!staying)
                {
                    Interlocked.Exchange(ref secondUntil, (clock.GetUtcNow() + StayOnSecond).UtcTicks);
                }

                return response;
            }
            catch (Exception exception) when (IsOffline(exception, cancellationToken))
            {
                if (last || timeout.IsCancellationRequested)
                {
                    throw new ConnectException("offline", cause: exception);
                }
            }
        }
    }

    private static bool FromConnect(HttpResponseMessage response) =>
        (int)response.StatusCode < 400 || response.Content.Headers.ContentType?.MediaType == "application/json";

    private static string HttpsOrigin(string origin)
    {
        var address = new Uri(origin);
        return address.Scheme == Uri.UriSchemeHttps && address.PathAndQuery == "/" && address.Fragment.Length == 0 && address.UserInfo.Length == 0
            ? address.GetLeftPart(UriPartial.Authority)
            : throw new ArgumentException("Connect address must be an HTTPS origin", nameof(origin));
    }

    private static HttpRequestMessage Ask(HttpMethod method, string address, object? body, string? token)
    {
        var request = new HttpRequestMessage(method, address);
        request.Headers.Accept.ParseAdd("application/json, application/zip");
        request.Headers.UserAgent.ParseAdd("Panel-de-Control/1 (Windows)");
        if (token is not null)
        {
            request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
        }

        if (body is not null)
        {
            request.Content = new ByteArrayContent(JsonSerializer.SerializeToUtf8Bytes(body));
            request.Content.Headers.ContentType = new MediaTypeHeaderValue("application/json");
        }

        return request;
    }

    private async Task<ConnectException> RefusalAsync(HttpResponseMessage response, string? token, string? found, CancellationToken cancellationToken)
    {
        string? code = null;
        try
        {
            code = TextOrNull(await DecodeAsync(response, cancellationToken).ConfigureAwait(false), "error");
        }
        catch (ConnectException)
        {
        }

        if (code is null || !Refusals.Contains(code) || (int)response.StatusCode is < 400 or >= 600)
        {
            code = "unavailable";
        }

        if (code == "unlinked" && token is not null)
        {
            try
            {
                // Only that session: a new link may have replaced it meanwhile.
                Change(sessions => sessions.Token == token ? sessions with { Token = null } : sessions);
            }
            catch (Exception exception) when (IsStorage(exception))
            {
                CompanionLog.Write("connect.session_forget", exception.GetType().Name);
            }
        }

        var pauses = response.StatusCode is HttpStatusCode.TooManyRequests or HttpStatusCode.InternalServerError or HttpStatusCode.ServiceUnavailable;
        return new ConnectException(code, pauses ? RetryAfter(response) : null, found);
    }

    private static int RetryAfter(HttpResponseMessage response) =>
        int.TryParse(Header(response, "Retry-After"), NumberStyles.None, CultureInfo.InvariantCulture, out var seconds)
            ? Math.Clamp(seconds, 1, MaximumRetrySeconds)
            : DefaultRetrySeconds;

    private static string? Header(HttpResponseMessage response, string name) =>
        response.Headers.TryGetValues(name, out var values) ? values.First() : null;

    /// <summary>The session in use and those Connect still has to hear are over.</summary>
    internal sealed record Sessions(string? Token, IReadOnlyList<string> Closing)
    {
        public static Sessions Empty { get; } = new(null, Array.Empty<string>());

        public IReadOnlyList<string> WithClosing(string? token) =>
            token is null || Closing.Contains(token) ? Closing : Closing.Append(token).ToArray();

        // A record would print its values, and these are secrets.
        public override string ToString() => nameof(Sessions);
    }
}
