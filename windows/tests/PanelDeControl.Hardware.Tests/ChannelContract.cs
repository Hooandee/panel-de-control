using System.Globalization;
using System.Numerics;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace PanelDeControl.Hardware.Tests;

/// <summary>The cases Linux and Windows share, and the test key behind signed.json. That key protects nothing.</summary>
internal static class ChannelContract
{
    private const string TestExponent =
        "0f81f1ae1ae91d61b0791a9780dc7d9242f9182cd5b6cf7a07f3e8a0f5391660040e9b8872528819c944d5ca7d4cc2a6" +
        "ab006af861341dbd637e9f7dcae52c33836ae0a26a720db18201edc906a2001857b31d4403214e96c66ebe93c260eb8c" +
        "e887cfd40f4804b0daf81bc39d8cdaf843eb7b2d2a625fa3afd246fa6c80a535a9c6ca3d06f5ae0eda3119fa6b09ab5d" +
        "6f38f1d74914f0991bebf8182700908b29950c49cf1f68550834795b1b9f792d384c33d36c4f39350ab2bf3c8a5efe01" +
        "57ad961e38d74c8bfff6014e27c4e61b8ee3b51ad4011d5640a8b42480d9f90230230dc927d21a11d559afb2abfa282c" +
        "e9050f19885b08ed876cb0ccfb0e897e9571bc420af0fb436cd0dbcf444e6db0b74ea6f8e50bd8beed1de9300b3fdc0b" +
        "564d0448e2ea145824b0b1cd7e501860c674ecc84c1070b3c178439f29aadfa0c62dbb774199017fed7b466f4b6a6831" +
        "421b1ebbc9c8a87cebf86f95c305bd468fd01d6fd922c6097e23317fdfd55f881ecfb32336124cf9292f8796475dbff5";

    public static JsonObject Read(string name) =>
        JsonNode.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "Channels", name + ".json")))!.AsObject();

    public static string[] Keys { get; } = { Read("signed")["modulus"]!.GetValue<string>() };

    public static byte[] Bytes(JsonNode node) => Encoding.UTF8.GetBytes(node.ToJsonString());

    public static byte[] Sign(JsonNode list) => Sign(list.ToJsonString());

    public static byte[] Sign(string text)
    {
        var digest = SHA256.HashData(Encoding.UTF8.GetBytes("panel-de-control/releases/2\n" + text));
        var tail = Convert.FromHexString("3031300d060960864801650304020105000420").Concat(digest).ToArray();
        var block = new byte[] { 0, 1 }.Concat(Enumerable.Repeat((byte)0xFF, 384 - tail.Length - 3)).Append((byte)0).Concat(tail).ToArray();
        var signature = BigInteger.ModPow(new BigInteger(block, isUnsigned: true, isBigEndian: true), Hex(TestExponent), Hex(Keys[0]))
            .ToByteArray(isUnsigned: true, isBigEndian: true);
        var padded = new byte[384 - signature.Length].Concat(signature).ToArray();
        return JsonSerializer.SerializeToUtf8Bytes(new { signature = Convert.ToBase64String(padded), payload = text });
    }

    public static JsonObject Product(JsonObject list, string id) =>
        list["products"]!.AsArray().Select(product => product!.AsObject()).Single(product => product["id"]!.GetValue<string>() == id);

    public static BigInteger Hex(string value) => BigInteger.Parse("0" + value, NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture);
}
