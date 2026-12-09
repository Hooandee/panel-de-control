using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

namespace PanelDeControl.Hardware.Themes;

internal static class CssIdentifiers
{
    // A class token after a dot: plain identifier characters (digit or dash starts included) and CSS escapes.
    public static readonly Regex ClassToken = new(
        @"\.((?:[_a-zA-Z0-9\-]|[^\x00-\x7F]|\\[0-9a-fA-F]{1,6}[ \t\r\n\f]?|\\[^\r\n\f0-9a-fA-F])+)",
        RegexOptions.CultureInvariant | RegexOptions.Compiled);

    public static readonly Regex ClassTokenAt = new(
        @"\G" + ClassToken.ToString(),
        RegexOptions.CultureInvariant | RegexOptions.Compiled);

    public static bool IsPlain(char value) => value is '_' or '-' or (>= 'a' and <= 'z') or (>= 'A' and <= 'Z') or (>= '0' and <= '9') || value >= 0x80;

    public static string Decode(string token)
    {
        if (token.IndexOf('\\') < 0)
        {
            return token;
        }

        var result = new StringBuilder(token.Length);
        for (var index = 0; index < token.Length; index++)
        {
            if (token[index] != '\\' || index + 1 >= token.Length)
            {
                result.Append(token[index]);
                continue;
            }

            var digits = 0;
            while (digits < 6 && index + 1 + digits < token.Length && Uri.IsHexDigit(token[index + 1 + digits]))
            {
                digits++;
            }

            if (digits == 0)
            {
                result.Append(token[++index]);
                continue;
            }

            var code = int.Parse(token.AsSpan(index + 1, digits), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            index += digits;
            if (index + 1 < token.Length && token[index + 1] is ' ' or '\t' or '\r' or '\n' or '\f')
            {
                index++;
            }

            result.Append(code is 0 or > 0x10FFFF || (code >= 0xD800 && code <= 0xDFFF) ? "�" : char.ConvertFromUtf32(code));
        }

        return result.ToString();
    }

    public static string Escape(string name)
    {
        var result = new StringBuilder(name.Length + 4);
        for (var index = 0; index < name.Length; index++)
        {
            var value = name[index];
            var digit = value is >= '0' and <= '9';
            if ((digit && (index == 0 || (index == 1 && name[0] == '-'))) || value < 0x20 || value == 0x7F)
            {
                result.Append('\\').Append(((int)value).ToString("x", CultureInfo.InvariantCulture)).Append(' ');
            }
            else if (IsPlain(value))
            {
                result.Append(value);
            }
            else
            {
                result.Append('\\').Append(value);
            }
        }

        return result.ToString();
    }
}
