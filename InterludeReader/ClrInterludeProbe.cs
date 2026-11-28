using Microsoft.Diagnostics.Runtime;

namespace InterludeReader;

public sealed class ClrInterludeProbe : IDisposable
{
    private const int MaxFSharpMapNodes = 256;
    private const int MaxReplayBfsDepth = 5;
    private const int MaxReplayBfsObjects = 512;
    private const int MaxStringLength = 512;

    private readonly DataTarget _dataTarget;
    private readonly ClrRuntime _runtime;
    private readonly ClrAppDomain _appDomain;
    private readonly string _gameDir;

    private string? _lastNotesCacheKey;

    private ClrInterludeProbe(DataTarget dataTarget, ClrRuntime runtime, ClrAppDomain appDomain, string gameDir)
    {
        _dataTarget = dataTarget;
        _runtime = runtime;
        _appDomain = appDomain;
        _gameDir = gameDir;
    }

    public static ClrInterludeProbe Attach(int pid, string gameDir)
    {
        var symCache = Path.Combine(Path.GetTempPath(), "clrmd_symcache");
        Directory.CreateDirectory(symCache);

        var options = new DataTargetOptions
        {
            SymbolCachePath = symCache,
        };

        var dataTarget = DataTarget.AttachToProcess(pid, suspend: false, options);
        try
        {
            var clrVersion = dataTarget.ClrVersions.FirstOrDefault()
                ?? throw new InvalidOperationException("No CLR runtime found in target process.");

            var runtime = clrVersion.CreateRuntime();
            var appDomain = runtime.AppDomains.FirstOrDefault()
                ?? throw new InvalidOperationException("No AppDomain found in target runtime.");

            return new ClrInterludeProbe(dataTarget, runtime, appDomain, gameDir);
        }
        catch
        {
            dataTarget.Dispose();
            throw;
        }
    }

    public InterludeFrame ReadFrame()
    {
        _runtime.FlushCachedData();

        ClrModule? interludeMod = FindModule("Interlude");
        ClrModule? fluxMod = FindModule("Percyqaz.Flux");

        // 1. Screen type and current screen object
        int screenType = 0;
        ClrObject currentScreen = default;
        ClrType? screenStartupType = FindType(interludeMod, "<StartupCode$Interlude>.$Screen");
        if (screenStartupType is not null)
        {
            if (TryReadStaticInt(screenStartupType, "current_type@", out int st))
            {
                screenType = st;
            }
            TryReadStaticObject(screenStartupType, "current@", out currentScreen);
        }

        // 2. SelectedChart metadata & rate
        string hash = string.Empty;
        string title = string.Empty;
        string diff = string.Empty;
        int keys = 0;
        float selectedRate = 0f;
        ClrObject selectedModdedChart = default;

        ClrType? selectedChartType = FindType(interludeMod, "<StartupCode$Interlude>.$SelectedChart");
        if (selectedChartType is not null)
        {
            if (TryReadStaticObject(selectedChartType, "CACHE_DATA@", out ClrObject cacheOpt)
                && TryUnwrapOption(cacheOpt, out ClrObject chartMeta))
            {
                hash = ReadStringFieldByPrefix(chartMeta, "Hash@") ?? string.Empty;
                title = ReadStringFieldByPrefix(chartMeta, "Title@") ?? string.Empty;
                diff = ReadStringFieldByPrefix(chartMeta, "DifficultyName@") ?? string.Empty;
                if (TryReadIntFieldByPrefix(chartMeta, "Keys@", out int metaKeys))
                {
                    keys = metaKeys;
                }
            }

            if (TryReadStaticObject(selectedChartType, "_rate@", out ClrObject rateSetting))
            {
                selectedRate = ReadSettingFloat(rateSetting);
            }

            if (TryReadStaticObject(selectedChartType, "WITH_MODS@", out ClrObject withModsOpt))
            {
                TryUnwrapOption(withModsOpt, out selectedModdedChart);
            }
        }

        // 3. Replay overrides when screen_type == 7 (Replay)
        float replayRate = 0f;
        ClrObject activeModdedChart = selectedModdedChart;
        ulong replayControlsAddress = 0;

        if (screenType == NotesConverter.ScreenTypeReplay)
        {
            ClrObject replayControls = FindReplayControls(currentScreen);
            if (!replayControls.IsNull && replayControls.IsValid)
            {
                replayControlsAddress = replayControls.Address;
                if (TryReadFloatFieldByPrefix(replayControls, "rate", out float rRate))
                {
                    replayRate = rRate;
                }
                if (TryReadObjectFieldByPrefix(replayControls, "with_mods", out ClrObject replayWithMods)
                    && !replayWithMods.IsNull && replayWithMods.IsValid)
                {
                    activeModdedChart = replayWithMods;
                }
            }
        }

        // 4. SongPlayer state
        ReadSongPlayer(fluxMod, out float timeMs, out float songPlayerRate, out bool loading, out int stateTag, out bool playing);

        // 5. Effective rate
        float effectiveRate = NotesConverter.SelectEffectiveRate(screenType, selectedRate, replayRate, songPlayerRate);

        // 6. ModdedChart keys, active mods, and cached-on-change notes
        List<string> modNames = new();
        if (!activeModdedChart.IsNull && activeModdedChart.IsValid)
        {
            if (TryReadIntFieldByPrefix(activeModdedChart, "Keys@", out int modKeys) && modKeys > 0)
            {
                keys = modKeys;
            }

            modNames = ReadModNames(activeModdedChart);
        }

        string modsSig = NotesConverter.BuildModsSignature(modNames);
        bool noLn = NotesConverter.IsNoLnActive(modNames);

        string chartKey = screenType == NotesConverter.ScreenTypeReplay
            ? (replayControlsAddress != 0 ? $"replay:{replayControlsAddress:x}" : $"{hash}:{replayRate:R}")
            : hash;

        string cacheKey = $"{chartKey}|{modsSig}";
        List<double[]>? notes = null;

        if (!string.Equals(cacheKey, _lastNotesCacheKey, StringComparison.Ordinal)
            && !string.IsNullOrEmpty(chartKey)
            && !activeModdedChart.IsNull
            && activeModdedChart.IsValid
            && keys > 0
            && TryReadObjectFieldByPrefix(activeModdedChart, "Notes@", out ClrObject notesObj)
            && !notesObj.IsNull
            && notesObj.IsValid
            && notesObj.IsArray)
        {
            var rawRows = ReadTimeItemRows(notesObj.AsArray());
            notes = NotesConverter.ConvertNoteRows(rawRows, keys);
            _lastNotesCacheKey = cacheKey;
        }

        return new InterludeFrame(
            Ok: true,
            GameDir: _gameDir,
            ScreenType: screenType,
            Hash: hash,
            Keys: keys,
            Title: title,
            Diff: diff,
            Rate: effectiveRate,
            TimeMs: timeMs,
            Playing: playing,
            StateTag: stateTag,
            Loading: loading,
            ModsSig: modsSig,
            NoLn: noLn,
            Notes: notes);
    }

    public void Dispose()
    {
        _runtime.Dispose();
        _dataTarget.Dispose();
    }

    private ClrModule? FindModule(string simpleName)
    {
        string dllName = simpleName + ".dll";
        string asmPrefix = simpleName + ",";

        foreach (ClrModule module in _runtime.EnumerateModules())
        {
            if (!string.IsNullOrEmpty(module.Name)
                && string.Equals(Path.GetFileName(module.Name), dllName, StringComparison.OrdinalIgnoreCase))
            {
                return module;
            }

            if (!string.IsNullOrEmpty(module.AssemblyName)
                && (string.Equals(module.AssemblyName, simpleName, StringComparison.OrdinalIgnoreCase)
                    || module.AssemblyName.StartsWith(asmPrefix, StringComparison.OrdinalIgnoreCase)))
            {
                return module;
            }
        }

        return null;
    }

    private ClrType? FindType(ClrModule? preferredModule, string fullTypeName)
    {
        ClrType? t = preferredModule?.GetTypeByName(fullTypeName);
        if (t is not null)
        {
            return t;
        }

        foreach (ClrModule module in _runtime.EnumerateModules())
        {
            t = module.GetTypeByName(fullTypeName);
            if (t is not null)
            {
                return t;
            }
        }

        return null;
    }

    private static ClrStaticField? FindStaticFieldByPrefix(ClrType type, string prefix)
    {
        foreach (ClrStaticField field in type.StaticFields)
        {
            if (field.Name is not null && field.Name.StartsWith(prefix, StringComparison.Ordinal))
            {
                return field;
            }
        }

        string trimmed = prefix.TrimEnd('@');
        foreach (ClrStaticField field in type.StaticFields)
        {
            if (string.Equals(field.Name, trimmed, StringComparison.Ordinal))
            {
                return field;
            }
        }

        return null;
    }

    private bool TryReadStaticObject(ClrType type, string prefix, out ClrObject value)
    {
        ClrStaticField? field = FindStaticFieldByPrefix(type, prefix);
        if (field is not null && field.IsObjectReference)
        {
            value = field.ReadObject(_appDomain);
            return !value.IsNull && value.IsValid;
        }

        value = default;
        return false;
    }

    private bool TryReadStaticInt(ClrType type, string prefix, out int value)
    {
        ClrStaticField? field = FindStaticFieldByPrefix(type, prefix);
        if (field is not null)
        {
            try
            {
                value = field.ElementType switch
                {
                    ClrElementType.Int32 or ClrElementType.UInt32 => field.Read<int>(_appDomain),
                    ClrElementType.Int16 => field.Read<short>(_appDomain),
                    ClrElementType.UInt16 => field.Read<ushort>(_appDomain),
                    ClrElementType.Int8 => field.Read<sbyte>(_appDomain),
                    ClrElementType.UInt8 => field.Read<byte>(_appDomain),
                    _ => field.Read<int>(_appDomain),
                };
                return true;
            }
            catch
            {
                // Ignore transient or unsupported static read
            }
        }

        value = 0;
        return false;
    }

    private static ClrInstanceField? FindInstanceField(ClrType? type, string nameOrPrefix)
    {
        string trimmed = nameOrPrefix.TrimEnd('@');
        string atPrefix = trimmed + "@";

        for (ClrType? cur = type; cur is not null; cur = cur.BaseType)
        {
            foreach (ClrInstanceField f in cur.Fields)
            {
                if (string.Equals(f.Name, nameOrPrefix, StringComparison.Ordinal))
                {
                    return f;
                }
            }
        }

        for (ClrType? cur = type; cur is not null; cur = cur.BaseType)
        {
            foreach (ClrInstanceField f in cur.Fields)
            {
                if (f.Name is not null && (f.Name.StartsWith(atPrefix, StringComparison.Ordinal) || string.Equals(f.Name, trimmed, StringComparison.OrdinalIgnoreCase)))
                {
                    return f;
                }
            }
        }

        return null;
    }

    private static bool TryReadObjectFieldByPrefix(ClrObject obj, string nameOrPrefix, out ClrObject value)
    {
        if (!obj.IsNull && obj.IsValid)
        {
            ClrInstanceField? field = FindInstanceField(obj.Type, nameOrPrefix);
            if (field is not null && field.IsObjectReference)
            {
                value = obj.ReadObjectField(field);
                return true;
            }
        }

        value = default;
        return false;
    }

    private static bool TryReadValueTypeFieldByPrefix(ClrObject obj, string nameOrPrefix, out ClrValueType value)
    {
        if (!obj.IsNull && obj.IsValid)
        {
            ClrInstanceField? field = FindInstanceField(obj.Type, nameOrPrefix);
            if (field is not null && field.IsValueType)
            {
                value = obj.ReadValueTypeField(field);
                return value.IsValid;
            }
        }

        value = default;
        return false;
    }

    private static string? ReadStringFieldByPrefix(ClrObject obj, string nameOrPrefix)
    {
        if (obj.IsNull || !obj.IsValid)
        {
            return null;
        }

        ClrInstanceField? field = FindInstanceField(obj.Type, nameOrPrefix);
        if (field is null)
        {
            return null;
        }

        try
        {
            return obj.ReadStringField(field, MaxStringLength);
        }
        catch
        {
            return null;
        }
    }

    private static bool TryReadIntFieldByPrefix(ClrObject obj, string nameOrPrefix, out int value)
    {
        if (!obj.IsNull && obj.IsValid)
        {
            ClrInstanceField? field = FindInstanceField(obj.Type, nameOrPrefix);
            if (field is not null)
            {
                try
                {
                    value = field.ElementType switch
                    {
                        ClrElementType.Int32 or ClrElementType.UInt32 => obj.ReadField<int>(field),
                        ClrElementType.Int16 => obj.ReadField<short>(field),
                        ClrElementType.UInt16 => obj.ReadField<ushort>(field),
                        ClrElementType.Int8 => obj.ReadField<sbyte>(field),
                        ClrElementType.UInt8 or ClrElementType.Boolean => obj.ReadField<byte>(field),
                        _ => obj.ReadField<int>(field),
                    };
                    return true;
                }
                catch
                {
                    // Fallback below
                }
            }
        }

        value = 0;
        return false;
    }

    private static bool TryReadIntFieldByPrefix(ClrValueType val, string nameOrPrefix, out int value)
    {
        if (val.IsValid)
        {
            ClrInstanceField? field = FindInstanceField(val.Type, nameOrPrefix);
            if (field is not null)
            {
                try
                {
                    value = field.ElementType switch
                    {
                        ClrElementType.Int32 or ClrElementType.UInt32 => val.ReadField<int>(field),
                        ClrElementType.Int16 => val.ReadField<short>(field),
                        ClrElementType.UInt16 => val.ReadField<ushort>(field),
                        ClrElementType.Int8 => val.ReadField<sbyte>(field),
                        ClrElementType.UInt8 or ClrElementType.Boolean => val.ReadField<byte>(field),
                        _ => val.ReadField<int>(field),
                    };
                    return true;
                }
                catch
                {
                    // Fallback
                }
            }
        }

        value = 0;
        return false;
    }

    private static bool TryReadFloatFieldByPrefix(ClrObject obj, string nameOrPrefix, out float value)
    {
        if (!obj.IsNull && obj.IsValid)
        {
            ClrInstanceField? field = FindInstanceField(obj.Type, nameOrPrefix);
            if (field is not null)
            {
                try
                {
                    value = field.ElementType == ClrElementType.Double
                        ? (float)obj.ReadField<double>(field)
                        : obj.ReadField<float>(field);
                    return true;
                }
                catch
                {
                    // Fallback
                }
            }
        }

        value = 0f;
        return false;
    }

    private static bool TryReadBoolFieldByPrefix(ClrObject obj, string nameOrPrefix, out bool value)
    {
        if (!obj.IsNull && obj.IsValid)
        {
            ClrInstanceField? field = FindInstanceField(obj.Type, nameOrPrefix);
            if (field is not null)
            {
                try
                {
                    value = obj.ReadField<bool>(field);
                    return true;
                }
                catch
                {
                    // Fallback
                }
            }
        }

        value = false;
        return false;
    }

    private static bool TryUnwrapOption(ClrObject optionObj, out ClrObject inner)
    {
        if (optionObj.IsNull || !optionObj.IsValid)
        {
            inner = default;
            return false;
        }

        if (TryReadObjectFieldByPrefix(optionObj, "value", out inner) && !inner.IsNull && inner.IsValid)
        {
            return true;
        }

        inner = default;
        return false;
    }

    private static float ReadSettingFloat(ClrObject settingObj)
    {
        if (settingObj.IsNull || !settingObj.IsValid)
        {
            return 0f;
        }

        // Setting<float32, ...> -> Get@.x.contents@
        if (TryReadObjectFieldByPrefix(settingObj, "Get@", out ClrObject getObj) && !getObj.IsNull && getObj.IsValid)
        {
            if (TryReadObjectFieldByPrefix(getObj, "x", out ClrObject xObj) && !xObj.IsNull && xObj.IsValid
                && TryReadFloatFieldByPrefix(xObj, "contents@", out float valFromX))
            {
                return valFromX;
            }

            if (TryReadFloatFieldByPrefix(getObj, "contents@", out float valFromGet))
            {
                return valFromGet;
            }
        }

        if (TryReadObjectFieldByPrefix(settingObj, "x", out ClrObject directX) && !directX.IsNull && directX.IsValid
            && TryReadFloatFieldByPrefix(directX, "contents@", out float valDirectX))
        {
            return valDirectX;
        }

        if (TryReadFloatFieldByPrefix(settingObj, "contents@", out float directContents))
        {
            return directContents;
        }

        return 0f;
    }

    private ClrObject FindReplayControls(ClrObject currentScreen)
    {
        const string replayControlsTypeName = "Interlude.Features.Play.Replay.ReplayControls";

        if (!currentScreen.IsNull && currentScreen.IsValid)
        {
            var visited = new HashSet<ulong>();
            var queue = new Queue<(ClrObject Obj, int Depth)>();
            visited.Add(currentScreen.Address);
            queue.Enqueue((currentScreen, 0));

            while (queue.Count > 0 && visited.Count < MaxReplayBfsObjects)
            {
                var (obj, depth) = queue.Dequeue();
                if (obj.Type?.Name == replayControlsTypeName)
                {
                    return obj;
                }

                if (depth >= MaxReplayBfsDepth)
                {
                    continue;
                }

                foreach (ClrObject child in obj.EnumerateReferences(carefully: true, considerDependantHandles: false))
                {
                    if (child.IsNull || !child.IsValid)
                    {
                        continue;
                    }

                    if (child.Type?.Name == replayControlsTypeName)
                    {
                        return child;
                    }

                    if (visited.Add(child.Address))
                    {
                        queue.Enqueue((child, depth + 1));
                    }
                }
            }
        }

        // Fallback heap scan for ReplayControls
        foreach (ClrObject obj in _runtime.Heap.EnumerateObjects())
        {
            if (obj.IsValid && obj.Type?.Name == replayControlsTypeName)
            {
                return obj;
            }
        }

        return default;
    }

    private void ReadSongPlayer(
        ClrModule? fluxMod,
        out float timeMs,
        out float rate,
        out bool loading,
        out int stateTag,
        out bool playing)
    {
        timeMs = 0f;
        rate = 1.0f;
        loading = false;
        stateTag = 0;
        playing = false;

        ClrObject songPlayer = default;
        ClrType? audioStartup = FindType(fluxMod, "<StartupCode$Percyqaz-Flux>.$Audio");
        if (audioStartup is not null)
        {
            TryReadStaticObject(audioStartup, "Song@", out songPlayer);
        }

        if (songPlayer.IsNull || !songPlayer.IsValid)
        {
            foreach (ClrObject obj in _runtime.Heap.EnumerateObjects())
            {
                if (obj.IsValid && obj.Type?.Name == "Percyqaz.Flux.Audio.SongPlayer")
                {
                    songPlayer = obj;
                    break;
                }
            }
        }

        if (songPlayer.IsNull || !songPlayer.IsValid)
        {
            return;
        }

        if (TryReadFloatFieldByPrefix(songPlayer, "time_at_start_of_frame", out float t))
        {
            timeMs = t;
        }

        if (TryReadFloatFieldByPrefix(songPlayer, "rate", out float r))
        {
            rate = r;
        }

        if (TryReadBoolFieldByPrefix(songPlayer, "loading", out bool l))
        {
            loading = l;
        }

        if (TryReadObjectFieldByPrefix(songPlayer, "state", out ClrObject stateObj) && !stateObj.IsNull && stateObj.IsValid)
        {
            if (TryReadIntFieldByPrefix(stateObj, "_tag", out int tag))
            {
                stateTag = tag;
            }
        }
        else if (TryReadValueTypeFieldByPrefix(songPlayer, "state", out ClrValueType stateVal))
        {
            if (TryReadIntFieldByPrefix(stateVal, "_tag", out int tag))
            {
                stateTag = tag;
            }
        }

        if (TryReadObjectFieldByPrefix(songPlayer, "song", out ClrObject songObj) && !songObj.IsNull && songObj.IsValid)
        {
            if (TryReadBoolFieldByPrefix(songObj, "Playing@", out bool isPlaying))
            {
                playing = isPlaying;
            }
        }
    }

    private static List<string> ReadModNames(ClrObject moddedChart)
    {
        if (TryReadObjectFieldByPrefix(moddedChart, "ModsApplied@", out ClrObject appliedMap)
            && !appliedMap.IsNull && appliedMap.IsValid)
        {
            var applied = ExtractFSharpMapKeys(appliedMap);
            if (applied.Count > 0)
            {
                return applied;
            }
        }

        if (TryReadObjectFieldByPrefix(moddedChart, "ModsSelected@", out ClrObject selectedMap)
            && !selectedMap.IsNull && selectedMap.IsValid)
        {
            return ExtractFSharpMapKeys(selectedMap);
        }

        return new List<string>();
    }

    private static List<string> ExtractFSharpMapKeys(ClrObject mapObj)
    {
        var keys = new List<string>();
        if (mapObj.IsNull || !mapObj.IsValid)
        {
            return keys;
        }

        // FSharpMap<K, V> holds `tree` (or `tree@`) pointing to MapTree<K, V>
        ClrObject root = mapObj;
        if (TryReadObjectFieldByPrefix(mapObj, "tree", out ClrObject treeObj))
        {
            root = treeObj;
        }

        if (root.IsNull || !root.IsValid)
        {
            return keys;
        }

        var visited = new HashSet<ulong>();
        var stack = new Stack<ClrObject>();
        stack.Push(root);

        while (stack.Count > 0 && visited.Count < MaxFSharpMapNodes)
        {
            ClrObject node = stack.Pop();
            if (node.IsNull || !node.IsValid || !visited.Add(node.Address))
            {
                continue;
            }

            string? key = ReadStringFieldByPrefix(node, "Key@")
                ?? ReadStringFieldByPrefix(node, "k");

            if (!string.IsNullOrWhiteSpace(key))
            {
                keys.Add(key);
            }

            if (TryReadObjectFieldByPrefix(node, "Right@", out ClrObject right) && !right.IsNull && right.IsValid)
            {
                stack.Push(right);
            }
            else if (TryReadObjectFieldByPrefix(node, "right", out ClrObject rightLower) && !rightLower.IsNull && rightLower.IsValid)
            {
                stack.Push(rightLower);
            }

            if (TryReadObjectFieldByPrefix(node, "Left@", out ClrObject left) && !left.IsNull && left.IsValid)
            {
                stack.Push(left);
            }
            else if (TryReadObjectFieldByPrefix(node, "left", out ClrObject leftLower) && !leftLower.IsNull && leftLower.IsValid)
            {
                stack.Push(leftLower);
            }
        }

        return keys;
    }

    private static List<(float TimeMs, byte[] Row)> ReadTimeItemRows(ClrArray notesArray)
    {
        int len = notesArray.Length;
        var rows = new List<(float TimeMs, byte[] Row)>(len);
        if (len <= 0)
        {
            return rows;
        }

        ClrInstanceField? timeField = null;
        ClrInstanceField? dataField = null;

        for (int i = 0; i < len; i++)
        {
            ClrValueType item = notesArray.GetStructValue(i);
            if (!item.IsValid)
            {
                continue;
            }

            timeField ??= FindInstanceField(item.Type, "Time@");
            dataField ??= FindInstanceField(item.Type, "Data@");

            if (timeField is null || dataField is null)
            {
                break;
            }

            float timeMs = timeField.ElementType == ClrElementType.Double
                ? (float)item.ReadField<double>(timeField)
                : item.ReadField<float>(timeField);

            ClrObject dataObj = item.ReadObjectField(dataField);
            if (dataObj.IsNull || !dataObj.IsValid || !dataObj.IsArray)
            {
                continue;
            }

            ClrArray byteArr = dataObj.AsArray();
            byte[] rowBytes = byteArr.ReadValues<byte>(0, byteArr.Length) ?? Array.Empty<byte>();
            rows.Add((timeMs, rowBytes));
        }

        return rows;
    }
}
