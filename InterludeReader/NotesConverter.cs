using System.Text.Json.Serialization;

namespace InterludeReader;

public sealed record InterludeFrame(
    [property: JsonPropertyName("ok")] bool Ok,
    [property: JsonPropertyName("game_dir")] string GameDir,
    [property: JsonPropertyName("screen_type")] int ScreenType,
    [property: JsonPropertyName("hash")] string Hash,
    [property: JsonPropertyName("keys")] int Keys,
    [property: JsonPropertyName("title")] string Title,
    [property: JsonPropertyName("diff")] string Diff,
    [property: JsonPropertyName("rate")] float Rate,
    [property: JsonPropertyName("time_ms")] float TimeMs,
    [property: JsonPropertyName("playing")] bool Playing,
    [property: JsonPropertyName("state_tag")] int StateTag,
    [property: JsonPropertyName("loading")] bool Loading,
    [property: JsonPropertyName("mods_sig")] string ModsSig,
    [property: JsonPropertyName("no_ln")] bool NoLn,
    [property: JsonPropertyName("notes")]
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
    List<double[]>? Notes);

public sealed record InterludeErrorFrame(
    [property: JsonPropertyName("ok")] bool Ok,
    [property: JsonPropertyName("error")] string Error);

public static class NotesConverter
{
    public const int ScreenTypeReplay = 7;

    private const byte NoteNothing = 0;
    private const byte NoteNormal = 1;
    private const byte NoteHoldHead = 2;
    private const byte NoteHoldBody = 3;
    private const byte NoteHoldTail = 4;

    /// <summary>
    /// Convert Interlude TimeItem&lt;byte[]&gt; rows into sorted [col, head_ms, tail_ms] tuples (tail_ms = -1 for taps).
    /// Preserves sub-ms timing and respects the actual keycount by iterating up to min(keys, row.Length).
    /// </summary>
    public static List<double[]> ConvertNoteRows(IReadOnlyList<(float TimeMs, byte[] Row)> rows, int keys)
    {
        var notes = new List<double[]>();
        if (rows is null || rows.Count == 0 || keys <= 0)
        {
            return notes;
        }

        var pendingHeads = new Dictionary<int, double>();

        for (int i = 0; i < rows.Count; i++)
        {
            var (timeMs, row) = rows[i];
            if (row is null || row.Length == 0)
            {
                continue;
            }

            double tMs = Math.Round((double)timeMs, 3);
            int cols = Math.Min(keys, row.Length);

            for (int col = 0; col < cols; col++)
            {
                byte noteType = row[col];
                switch (noteType)
                {
                    case NoteNothing:
                    case NoteHoldBody:
                        break;
                    case NoteNormal:
                        notes.Add([col, tMs, -1.0]);
                        break;
                    case NoteHoldHead:
                        if (pendingHeads.TryGetValue(col, out double prevHead))
                        {
                            notes.Add([col, prevHead, -1.0]);
                        }
                        pendingHeads[col] = tMs;
                        break;
                    case NoteHoldTail:
                        if (pendingHeads.Remove(col, out double headMs))
                        {
                            notes.Add([col, headMs, tMs]);
                        }
                        break;
                }
            }
        }

        foreach (var kvp in pendingHeads)
        {
            notes.Add([kvp.Key, kvp.Value, -1.0]);
        }

        notes.Sort(static (a, b) =>
        {
            int cmp = a[1].CompareTo(b[1]);
            return cmp != 0 ? cmp : a[0].CompareTo(b[0]);
        });

        return notes;
    }

    /// <summary>
    /// Build a deterministic, order-independent signature string for active mods.
    /// </summary>
    public static string BuildModsSignature(IEnumerable<string>? modNames)
    {
        if (modNames is null)
        {
            return string.Empty;
        }

        var normalized = modNames
            .Where(static m => !string.IsNullOrWhiteSpace(m))
            .Select(static m => m.Trim())
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .OrderBy(static m => m, StringComparer.OrdinalIgnoreCase)
            .ThenBy(static m => m, StringComparer.Ordinal);

        return string.Join(",", normalized);
    }

    /// <summary>
    /// Returns true if the NoLN mod is present in modNames (case-insensitive).
    /// </summary>
    public static bool IsNoLnActive(IEnumerable<string>? modNames)
    {
        if (modNames is null)
        {
            return false;
        }

        foreach (string name in modNames)
        {
            if (string.Equals(name?.Trim(), "noln", StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }
        }

        return false;
    }

    /// <summary>
    /// Select effective chart rate: uses replayRate on Replay screen (7), otherwise selectedRate (falling back to songPlayerRate).
    /// </summary>
    public static float SelectEffectiveRate(int screenType, float selectedRate, float replayRate, float songPlayerRate)
    {
        if (screenType == ScreenTypeReplay && IsPositiveFinite(replayRate))
        {
            return replayRate;
        }

        if (IsPositiveFinite(selectedRate))
        {
            return selectedRate;
        }

        if (IsPositiveFinite(songPlayerRate))
        {
            return songPlayerRate;
        }

        return 1.0f;
    }

    private static bool IsPositiveFinite(float value) => value > 0f && float.IsFinite(value);
}
