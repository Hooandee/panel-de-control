using PanelDeControl.Hardware.Themes;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class ClassUnionTests
{
    private static SteamClassMap Map(params (string Stable, string Beta)[] pairs) =>
        new(pairs.ToDictionary(pair => pair.Stable, pair => pair.Beta, StringComparer.Ordinal), "1", "2");

    private static string Apply(string css, params (string Stable, string Beta)[] pairs) => ClassUnion.Apply(css, Map(pairs)).Css;

    [Fact]
    public void AddsTheBetaNameBesideTheStableOne()
    {
        Assert.Equal(":is(.Aaa,.bbb-){color:red}", Apply(".Aaa{color:red}", ("Aaa", "bbb-")));
    }

    [Fact]
    public void EscapesBetaNamesThatStartWithADigitOrADashAndADigit()
    {
        Assert.Equal(":is(.Aaa,.\\31 abc-){x:y}", Apply(".Aaa{x:y}", ("Aaa", "1abc-")));
        Assert.Equal(":is(.Aaa,.-\\31 abc){x:y}", Apply(".Aaa{x:y}", ("Aaa", "-1abc")));
        Assert.Equal(":is(.Aaa,.-abc){x:y}", Apply(".Aaa{x:y}", ("Aaa", "-abc")));
        Assert.Equal(":is(.Aaa,._1abc){x:y}", Apply(".Aaa{x:y}", ("Aaa", "_1abc")));
    }

    [Fact]
    public void ReadsStableNamesWrittenWithDashesOrEscapedDigits()
    {
        var result = ClassUnion.Apply(".-AETe .\\31 Abc>.x{x:y}", Map(("-AETe", "b1-"), ("1Abc", "b2-")));

        Assert.Equal(":is(.-AETe,.b1-) :is(.\\31 Abc,.b2-)>.x{x:y}", result.Css);
        Assert.Equal(new[] { "-AETe", "1Abc" }, result.Keys);
    }

    [Fact]
    public void LeavesCommentsStringsUrlsAttributesAndValuesAlone()
    {
        var css = "/* .Aaa */ [data-x=\".Aaa\"], [class*=\"zzz\"], a{content:\".Aaa\";background:url(.Aaa.png);margin:.5em;--x:.Aaa}";

        Assert.Equal(css, Apply(css, ("Aaa", "bbb-")));
    }

    [Theory]
    [InlineData("[class=\"Aaa\"]{x:y}", ":is([class=\"Aaa\"],[class*=\"bbb-\"]){x:y}")]
    [InlineData("[class~='Aaa']{x:y}", ":is([class~='Aaa'],[class*=\"bbb-\"]){x:y}")]
    [InlineData("[class^=Aaa]{x:y}", ":is([class^=Aaa],[class*=\"bbb-\"]){x:y}")]
    [InlineData("[class=\"zzz\"]{x:y}", "[class=\"zzz\"]{x:y}")]
    public void AddsABetaVariantToClassAttributeSelectors(string css, string expected)
    {
        Assert.Equal(expected, Apply(css, ("Aaa", "bbb-")));
    }

    [Fact]
    public void ClassAttributeSubstringsNeedExactlyOneLongStableKey()
    {
        var map = Map(("longstablekey1", "b1"), ("longstablekey2", "b2"), ("uniquepartkey", "q\"x\\"));

        Assert.Equal(":is([class*=\"uniquepart\"],[class*=\"q\\\"x\\\\\"]){}", ClassUnion.Apply("[class*=\"uniquepart\"]{}", map).Css);
        Assert.Equal("[class*=\"longstablekey\"]{}", ClassUnion.Apply("[class*=\"longstablekey\"]{}", map).Css);
        Assert.Equal("[class*=\"unique\"]{}", ClassUnion.Apply("[class*=\"unique\"]{}", map).Css);
        Assert.Equal("[class^=\"uniquepart\"]{}", ClassUnion.Apply("[class^=\"uniquepart\"]{}", map).Css);
    }

    [Fact]
    public void ChangesSelectorsEvenWhenAnAttributeOrCommentSharesThePrelude()
    {
        Assert.Equal("[data-x=\".Aaa\"] :is(.Aaa,.bbb-) /* .Aaa */{x:y}", Apply("[data-x=\".Aaa\"] .Aaa /* .Aaa */{x:y}", ("Aaa", "bbb-")));
    }

    [Fact]
    public void HandlesNestedRulesMediaAndPseudoSelectors()
    {
        var map = new[] { ("Aaa", "bbb-"), ("Ccc", "ddd-") };

        Assert.Equal(
            "@media (min-width:.5em){:is(.Aaa,.bbb-) :is(.Ccc,.ddd-):not(:is(.Aaa,.bbb-)){x:y}}",
            Apply("@media (min-width:.5em){.Aaa .Ccc:not(.Aaa){x:y}}", map));
        Assert.Equal(
            ":is(.Aaa,.bbb-){color:red;&:hover :is(.Ccc,.ddd-){x:y} :is(.Ccc,.ddd-):is(.Aaa,.bbb-){z:w}}",
            Apply(".Aaa{color:red;&:hover .Ccc{x:y} .Ccc.Aaa{z:w}}", map));
        Assert.Equal(":is(.Aaa,.bbb-)::before,:is(.Ccc,.ddd-):focus-within{x:y}", Apply(".Aaa::before,.Ccc:focus-within{x:y}", map));
        Assert.Equal(".x:is(:is(.Aaa,.bbb-),.y){x:y}", Apply(".x:is(.Aaa,.y){x:y}", map));
    }

    [Fact]
    public void KeepsKeyframesImportsAndUnknownClasses()
    {
        var css = "@import url(\"a;b.css\");@keyframes k{from{opacity:0}50%{opacity:1}}.Other{x:y}";

        Assert.Equal(css, Apply(css, ("Aaa", "bbb-")));
    }

    [Fact]
    public void ReportsEachStableClassOnceInOrderOfAppearance()
    {
        var result = ClassUnion.Apply(".Ccc .Aaa{x:y}.Aaa{x:y}.Zzz{x:y}", Map(("Aaa", "a-"), ("Ccc", "c-")));

        Assert.Equal(new[] { "Ccc", "Aaa" }, result.Keys);
    }

    [Fact]
    public void ADeclarationWithoutATrailingSemicolonIsNotASelector()
    {
        var css = ".x{margin:.Aaa}";

        Assert.Equal(css, Apply(css, ("Aaa", "bbb-")));
    }

    [Fact]
    public void AnEmptyMapReturnsTheTextUntouched()
    {
        var result = ClassUnion.Apply(".Aaa{x:y}", SteamClassMap.Empty);

        Assert.Equal(".Aaa{x:y}", result.Css);
        Assert.Empty(result.Keys);
    }

    [Fact]
    public void TheEmbeddedMapCarriesBothBuildsAndTranslatesARealClass()
    {
        var map = SteamClassMap.Embedded;

        Assert.True(map.Count > 9000);
        Assert.False(string.IsNullOrEmpty(map.StableClstamp));
        Assert.False(string.IsNullOrEmpty(map.BetaClstamp));
        Assert.True(map.TryGetBeta("-AETeIlbutpdtPQANmNIa", out var beta));
        Assert.Equal("eCdQEGAxYXk-", beta);
        Assert.Equal(
            ":is(.-AETeIlbutpdtPQANmNIa,.eCdQEGAxYXk-){x:y}",
            ClassUnion.Apply(".-AETeIlbutpdtPQANmNIa{x:y}", map).Css);
    }

    [Fact]
    public void AliasKeysAreAcceptedDirectlyAndStampsChangeTheFingerprint()
    {
        var map = SteamClassMap.Parse("""{"stable":{"clstamp":"1"},"beta":{"clstamp":"2"},"map":{"Aaa":"b-"},"aliases":{"vk_Key_2KhPX":"c-"}}""");

        Assert.Equal(":is(.vk_Key_2KhPX,.c-){x:y}", ClassUnion.Apply(".vk_Key_2KhPX{x:y}", map).Css);
        Assert.NotEqual(
            map.Fingerprint,
            SteamClassMap.Parse("""{"stable":{"clstamp":"1"},"beta":{"clstamp":"3"},"map":{"Aaa":"b-"},"aliases":{"vk_Key_2KhPX":"c-"}}""").Fingerprint);
        Assert.True(SteamClassMap.Embedded.Count > 15000);
    }

    [Theory]
    [InlineData("abc", "abc")]
    [InlineData("1abc", "\\31 abc")]
    [InlineData("-1abc", "-\\31 abc")]
    [InlineData("a.b", "a\\.b")]
    [InlineData("a-1", "a-1")]
    public void EscapeAndDecodeRoundTrip(string name, string escaped)
    {
        Assert.Equal(escaped, CssIdentifiers.Escape(name));
        Assert.Equal(name, CssIdentifiers.Decode(escaped));
    }

    [Fact]
    public void DecodeReadsHexEscapesWithAndWithoutTheClosingSpace()
    {
        Assert.Equal("1abc", CssIdentifiers.Decode("\\31 abc"));
        Assert.Equal("1", CssIdentifiers.Decode("\\000031"));
        Assert.Equal("a b", CssIdentifiers.Decode("a\\ b"));
    }

    [Fact]
    public void TheMapFingerprintChangesWithItsPairs()
    {
        Assert.Equal(Map(("A", "b-")).Fingerprint, Map(("A", "b-")).Fingerprint);
        Assert.NotEqual(Map(("A", "b-")).Fingerprint, Map(("A", "c-")).Fingerprint);
    }

    [Fact]
    public void TheTranslatorFingerprintIncludesTheMapSoCachedSheetsAreRebuilt()
    {
        var table = ClassTranslator.ParseTable("""{"b": ["Menu_Item", "_live333"]}""");
        var live = new HashSet<string> { "_live333" };

        Assert.NotEqual(
            ClassTranslator.Create(table, live, Map(("A", "b-"))).Fingerprint,
            ClassTranslator.Create(table, live, Map(("A", "c-"))).Fingerprint);
        Assert.NotEqual(ClassTranslator.Create(table, live).Fingerprint, ClassTranslator.Create(table, live, Map(("A", "b-"))).Fingerprint);
    }

    [Fact]
    public void TheTranslatorTranslatesFirstAndUnionsTheResultOnce()
    {
        var table = ClassTranslator.ParseTable("""{"a": ["Old_Name", "Aaa"]}""");
        var translator = ClassTranslator.Create(table, null, Map(("Aaa", "bbb-")));

        var result = translator.TranslateWithKeys(".Old_Name{x:y}");

        Assert.Equal(":is(.Aaa,.bbb-){x:y}", result.Css);
        Assert.Equal(new[] { "Aaa" }, result.Keys);
    }

    [Fact]
    public void TheTranslatorFindsClassesThatStartWithADigitOrADash()
    {
        var table = ClassTranslator.ParseTable("""{"a": ["-old", "1old", "new-"], "b": ["Zzz", "9new-"]}""");
        var translator = ClassTranslator.Create(table, null);

        Assert.Equal(".new- .new- .\\39 new-", translator.Translate(".-old .\\31 old .Zzz"));
    }
}
