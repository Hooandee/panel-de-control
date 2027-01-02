using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace PanelDeControl.Hardware.Themes;

/// <summary>Whether a release list was signed by us. Nothing else in the list means anything until this has passed.</summary>
public static class ReleaseSignature
{
    private const string SignedAs = "panel-de-control/releases/2\n";
    private const int KeyBytes = 384;
    private static readonly byte[] Exponent = { 1, 0, 1 };
    private static readonly UTF8Encoding StrictUtf8 = new(encoderShouldEmitUTF8Identifier: false, throwOnInvalidBytes: true);

    /// <summary>Moduli of the keys that may sign: the one in use and its spare.</summary>
    public static IReadOnlyList<string> Keys { get; } = new[]
    {
        "b086a1d717d595f7a2a13cbb666fa748ec792a2f1cd2c5a18cda0a16e65e05c738254b8a06fdb19b29ac7c726d3c9c34" +
            "a1a3145783b28b3306cf068050b04ea1760970085b8850f63fad0d01331a0579fb7906b9c36ecb1cd901591cc8c77bd7" +
            "e2e486c574afb3c104cd49f288878f5cc6bc448e9d554f702b8b3786b45e464e9e99472f65f53aa2953a4cfdf259b749" +
            "affa62a69f345815e5289b88da0114b508597f94feafde80b339ad9a16915dc7ef273afe3f895ebc840f13fb463a6725" +
            "8ce050e73e44fd665e1642d2c56d52a0bd8bd82c751c55187ac9b602c1ee1188f96e28e86814fe395c8d564f5bd8f770" +
            "0cc30c7fb9dd06391ba7d6fff56f3b30562d83382ae062d732aebd8fdffefaf6af71a0ce77dcb8fa530e593e1d034a9a" +
            "38f698dbb132be1214e469f5d2f19e990332aee854d94eb107f622b19f124e21d9c2bbde70e8323a0dc656afaecab853" +
            "dc72d19d2debb491b61f9421f643641746bebc1b33de1f577323810748145007b4888c0f67576eaebca3345101ebf201",
        "c69b2116ba916111e95db3cc07df2ea0dcd9187f81c82c9ff88535aa4bc400508e1b171e8489da5eeab536e0f4fbedb9" +
            "dae01651283ef572d976e25928fdc0f0187410801a5f65f6a3b8960a2a24ea45582a3a59ccbc21ad3ff08960eabac723" +
            "9814064b28aef546827bcd16c2f38910e6daffe600ca8cab4865aad9bc27d68e00e98419d5085f55c91eb7ed9ae9e41b" +
            "99f703e091e9ec34d12c8cc84baade9c8b5e83bdc663cf14fe8dddde3b4704eeecda1bcafada87bda6ec5d980b8fdcc1" +
            "e2f2c664359d244b5b97d265ccac86e9e668aaee3b73f3f2203d2a5162864900f4e35db8a06250c71b63f12510b564f1" +
            "8ec1576fcf6e1dbd3fc1361670a4273e8a7d5acfa07d1395a0eca1953f074199df58ff51356d3f0a9b42345416c4d951" +
            "d3726e0cb1359dda02858fe2290c01adf809d7f39a6e5f91e3b4532f56dfb7fcd718ef5e25f71a3a726eb95389c12fb3" +
            "26a7803d4f049ae29b439f12b73aceeb8642bb3600edc06c06df4020ad8b21bec17bfe6a62c8ac5a823f90c14c72e26f",
    };

    /// <exception cref="FormatException">The envelope is unreadable or was not signed by one of the keys.</exception>
    public static byte[] Open(byte[] envelope, IReadOnlyList<string> keys, int maximum)
    {
        if (envelope.Length == 0 || envelope.Length > maximum)
        {
            throw new FormatException("Signed list size is invalid");
        }

        byte[] text;
        byte[] proof;
        try
        {
            using var document = JsonDocument.Parse(envelope);
            var fields = document.RootElement.EnumerateObject().Select(field => field.Name).Order(StringComparer.Ordinal);
            if (!fields.SequenceEqual(new[] { "payload", "signature" }))
            {
                throw new FormatException("Signed list has fields nobody signed");
            }

            text = StrictUtf8.GetBytes(document.RootElement.GetProperty("payload").GetString() ?? throw new FormatException("Signed list is incomplete"));
            proof = Convert.FromBase64String(document.RootElement.GetProperty("signature").GetString() ?? throw new FormatException("Signed list is incomplete"));
        }
        catch (Exception exception) when (exception is JsonException or InvalidOperationException or ArgumentException)
        {
            throw new FormatException("Signed list is unreadable", exception);
        }

        var signed = StrictUtf8.GetBytes(SignedAs).Concat(text).ToArray();
        if (proof.Length != KeyBytes || !keys.Any(key => SignedWith(key, proof, signed)))
        {
            throw new FormatException("Signed list was not signed by us");
        }

        return text;
    }

    private static bool SignedWith(string modulus, byte[] proof, byte[] signed)
    {
        try
        {
            using var key = RSA.Create(new RSAParameters { Modulus = Convert.FromHexString(modulus), Exponent = Exponent });
            return key.VerifyData(signed, proof, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        }
        catch (CryptographicException)
        {
            return false;
        }
    }
}
