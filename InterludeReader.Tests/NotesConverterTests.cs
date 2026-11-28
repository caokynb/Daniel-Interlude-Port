using InterludeReader;
using Xunit;

namespace InterludeReader.Tests;

public class NotesConverterTests
{
    [Fact]
    public void ConvertRows_TapsAndHolds_ProducesExpectedTuples()
    {
        var rows = new List<(float TimeMs, byte[] Row)>
        {
            (100f, new byte[] { 1, 0, 2, 0 }),
            (200f, new byte[] { 0, 0, 3, 1 }),
            (300f, new byte[] { 0, 0, 4, 0 }),
        };

        var result = NotesConverter.ConvertNoteRows(rows, keys: 4);

        Assert.Equal(3, result.Count);
        Assert.Equal(new double[] { 0, 100, -1 }, result[0]);
        Assert.Equal(new double[] { 2, 100, 300 }, result[1]);
        Assert.Equal(new double[] { 3, 200, -1 }, result[2]);
    }

    [Fact]
    public void ConvertRows_PreservesSubMsPrecision()
    {
        var rows = new List<(float TimeMs, byte[] Row)>
        {
            (100.25f, new byte[] { 1, 0, 0, 0 }),
            (100.75f, new byte[] { 0, 1, 0, 0 }),
        };

        var result = NotesConverter.ConvertNoteRows(rows, keys: 4);

        Assert.Equal(2, result.Count);
        Assert.Equal(new double[] { 0, 100.25, -1 }, result[0]);
        Assert.Equal(new double[] { 1, 100.75, -1 }, result[1]);
    }

    [Fact]
    public void ConvertRows_HandlesUnclosedHoldAndEmpty()
    {
        var emptyResult = NotesConverter.ConvertNoteRows(Array.Empty<(float, byte[])>(), keys: 4);
        Assert.Empty(emptyResult);

        var unclosed = new List<(float TimeMs, byte[] Row)>
        {
            (150f, new byte[] { 0, 2, 0, 0 }),
        };

        var result = NotesConverter.ConvertNoteRows(unclosed, keys: 4);

        Assert.Single(result);
        Assert.Equal(new double[] { 1, 150, -1 }, result[0]);
    }

    [Fact]
    public void DetectNoLnMod_CaseInsensitive()
    {
        Assert.True(NotesConverter.IsNoLnActive(new[] { "Mirror", "NoLN" }));
        Assert.True(NotesConverter.IsNoLnActive(new[] { "noln" }));
        Assert.False(NotesConverter.IsNoLnActive(new[] { "Mirror", "Inverse" }));

        var sig1 = NotesConverter.BuildModsSignature(new[] { "NoLN", "Mirror" });
        var sig2 = NotesConverter.BuildModsSignature(new[] { "Mirror", "NoLN" });
        Assert.Equal(sig1, sig2);
    }

    [Fact]
    public void SelectRate_UsesReplayRateOnReplayScreen()
    {
        var replayEffective = NotesConverter.SelectEffectiveRate(
            screenType: 7,
            selectedRate: 1.0f,
            replayRate: 1.25f,
            songPlayerRate: 1.5f);
        Assert.Equal(1.25f, replayEffective, precision: 4);

        var playEffective = NotesConverter.SelectEffectiveRate(
            screenType: 4,
            selectedRate: 1.1f,
            replayRate: 1.25f,
            songPlayerRate: 1.5f);
        Assert.Equal(1.1f, playEffective, precision: 4);

        var fallbackEffective = NotesConverter.SelectEffectiveRate(
            screenType: 4,
            selectedRate: 0f,
            replayRate: 1.25f,
            songPlayerRate: 1.5f);
        Assert.Equal(1.5f, fallbackEffective, precision: 4);
    }
}
