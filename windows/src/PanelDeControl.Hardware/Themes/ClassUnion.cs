using System.Text;
using System.Text.RegularExpressions;

namespace PanelDeControl.Hardware.Themes;

public sealed record ClassUnionResult(string Css, IReadOnlyList<string> Keys);

/// <summary>
/// Rewrites every class selector <c>.H</c> whose name <c>H</c> is a stable Steam class into
/// <c>:is(.H,.B)</c> with <c>B</c> the beta name, so one sheet matches both Steam builds.
/// Only selector preludes are touched: comments, strings, <c>url()</c>, attribute selectors
/// other than <c>[class...]</c>, at-rule preludes and declarations are copied verbatim.
/// </summary>
public static class ClassUnion
{
    private const int MinFragment = 8;

    private static readonly Regex ClassAttribute = new(
        """^\[\s*class\s*(\*=|\^=|\$=|~=|\|=|=)\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)'|([^\s"'\]]+))\s*(?:[iIsS]\s*)?\]$""",
        RegexOptions.CultureInvariant | RegexOptions.Compiled | RegexOptions.Singleline);

    public static ClassUnionResult Apply(string css, SteamClassMap map)
    {
        var keys = new List<string>();
        if (map.Count == 0 || css.Length == 0)
        {
            return new ClassUnionResult(css, keys);
        }

        var seen = new HashSet<string>(StringComparer.Ordinal);
        var output = new StringBuilder(css.Length + css.Length / 8);
        var index = 0;
        while (index < css.Length)
        {
            var end = StatementEnd(css, index);
            var text = css.AsSpan(index, end - index);
            if (end < css.Length && css[end] == '{' && !IsAtRule(text))
            {
                output.Append(Selector(text.ToString(), map, seen, keys));
            }
            else
            {
                output.Append(text);
            }

            if (end < css.Length)
            {
                output.Append(css[end]);
            }

            index = end + 1;
        }

        return new ClassUnionResult(output.ToString(), keys);
    }

    private static bool IsAtRule(ReadOnlySpan<char> text)
    {
        var index = 0;
        while (index < text.Length)
        {
            if (char.IsWhiteSpace(text[index]))
            {
                index++;
            }
            else if (text[index] == '/' && index + 1 < text.Length && text[index + 1] == '*')
            {
                var close = text[(index + 2)..].IndexOf("*/", StringComparison.Ordinal);
                if (close < 0)
                {
                    return false;
                }

                index += close + 4;
            }
            else
            {
                return text[index] == '@';
            }
        }

        return false;
    }

    // The statement ends at the first ; { } outside comments, strings and brackets.
    private static int StatementEnd(string css, int from)
    {
        var depth = 0;
        for (var index = from; index < css.Length; index++)
        {
            var value = css[index];
            switch (value)
            {
                case '/' when index + 1 < css.Length && css[index + 1] == '*':
                    index = CommentEnd(css, index);
                    break;
                case '"' or '\'':
                    index = StringEnd(css, index);
                    break;
                case '\\':
                    index++;
                    break;
                case '(' or '[':
                    depth++;
                    break;
                case ')' or ']':
                    if (depth > 0)
                    {
                        depth--;
                    }

                    break;
                case ';' or '{' or '}' when depth == 0:
                    return index;
            }
        }

        return css.Length;
    }

    private static string Selector(string text, SteamClassMap map, HashSet<string> seen, List<string> keys)
    {
        var output = new StringBuilder(text.Length + 64);
        var index = 0;
        while (index < text.Length)
        {
            var value = text[index];
            if (value == '/' && index + 1 < text.Length && text[index + 1] == '*')
            {
                var end = CommentEnd(text, index);
                output.Append(text, index, end - index + 1);
                index = end + 1;
            }
            else if (value is '"' or '\'')
            {
                var end = StringEnd(text, index);
                output.Append(text, index, end - index + 1);
                index = end + 1;
            }
            else if (value == '[')
            {
                var end = BracketEnd(text, index);
                output.Append(Attribute(text.Substring(index, end - index + 1), map));
                index = end + 1;
            }
            else if (value == '\\' && index + 1 < text.Length)
            {
                output.Append(value).Append(text[index + 1]);
                index += 2;
            }
            else if (value is 'u' or 'U' && IsUrlStart(text, index))
            {
                var end = text.IndexOf(')', index);
                end = end < 0 ? text.Length - 1 : end;
                output.Append(text, index, end - index + 1);
                index = end + 1;
            }
            else if (value == '.' && CssIdentifiers.ClassTokenAt.Match(text, index) is { Success: true } token)
            {
                var raw = token.Groups[1].Value;
                var name = CssIdentifiers.Decode(raw);
                if (map.TryGetBeta(name, out var beta))
                {
                    output.Append(":is(.").Append(raw).Append(",.").Append(CssIdentifiers.Escape(beta)).Append(')');
                    if (seen.Add(name))
                    {
                        keys.Add(name);
                    }
                }
                else
                {
                    output.Append(token.Value);
                }

                index += token.Length;
            }
            else
            {
                output.Append(value);
                index++;
            }
        }

        return output.ToString();
    }

    private static string Attribute(string text, SteamClassMap map)
    {
        var match = ClassAttribute.Match(text);
        if (!match.Success)
        {
            return text;
        }

        var value = match.Groups[2].Success ? match.Groups[2].Value
            : match.Groups[3].Success ? match.Groups[3].Value
            : match.Groups[4].Value;
        string beta;
        if (!map.TryGetBeta(value, out beta)
            && !(match.Groups[1].Value == "*=" && value.Length >= MinFragment && map.TryGetBetaByFragment(value, out beta)))
        {
            return text;
        }

        if (beta == value)
        {
            return text;
        }

        var escaped = beta.Replace("\\", "\\\\", StringComparison.Ordinal).Replace("\"", "\\\"", StringComparison.Ordinal);
        return $":is({text},[class*=\"{escaped}\"])";
    }

    private static bool IsUrlStart(string text, int index) =>
        index + 3 < text.Length
        && string.Compare(text, index, "url(", 0, 4, StringComparison.OrdinalIgnoreCase) == 0
        && (index == 0 || !CssIdentifiers.IsPlain(text[index - 1]));

    private static int CommentEnd(string text, int index)
    {
        var close = text.IndexOf("*/", index + 2, StringComparison.Ordinal);
        return close < 0 ? text.Length - 1 : close + 1;
    }

    private static int StringEnd(string text, int index)
    {
        var quote = text[index];
        for (var position = index + 1; position < text.Length; position++)
        {
            if (text[position] == '\\')
            {
                position++;
            }
            else if (text[position] == quote || text[position] is '\n')
            {
                return position;
            }
        }

        return text.Length - 1;
    }

    private static int BracketEnd(string text, int index)
    {
        for (var position = index + 1; position < text.Length; position++)
        {
            switch (text[position])
            {
                case '"' or '\'':
                    position = StringEnd(text, position);
                    break;
                case '\\':
                    position++;
                    break;
                case ']':
                    return position;
            }
        }

        return text.Length - 1;
    }
}
