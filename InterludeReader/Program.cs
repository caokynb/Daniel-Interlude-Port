using System.Diagnostics;
using System.Text.Json;

namespace InterludeReader;

internal static class Program
{
    private const int PollIntervalMs = 30;
    private const int MaxConsecutiveReadFailures = 10;

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        WriteIndented = false,
    };

    public static int Main(string[] args)
    {
        bool once = false;
        int? explicitPid = null;

        foreach (string arg in args)
        {
            if (string.Equals(arg, "--once", StringComparison.OrdinalIgnoreCase))
            {
                once = true;
            }
            else if (int.TryParse(arg, out int parsedPid) && parsedPid > 0)
            {
                explicitPid = parsedPid;
            }
        }

        Process? targetProcess = null;
        try
        {
            targetProcess = ResolveTargetProcess(explicitPid);
            if (targetProcess is null)
            {
                WriteError("interlude_not_running");
                return 1;
            }

            string gameDir = ResolveGameDir(targetProcess);
            using ClrInterludeProbe probe = ClrInterludeProbe.Attach(targetProcess.Id, gameDir);

            if (once)
            {
                InterludeFrame frame = probe.ReadFrame();
                WriteJson(frame);
                return 0;
            }

            int consecutiveFailures = 0;
            while (true)
            {
                if (targetProcess.HasExited)
                {
                    WriteError("process_exited");
                    return 0;
                }

                try
                {
                    InterludeFrame frame = probe.ReadFrame();
                    WriteJson(frame);
                    consecutiveFailures = 0;
                }
                catch (Exception ex)
                {
                    if (targetProcess.HasExited)
                    {
                        WriteError("process_exited");
                        return 0;
                    }

                    consecutiveFailures++;
                    if (consecutiveFailures >= MaxConsecutiveReadFailures)
                    {
                        WriteError($"read_failed: {ex.Message}");
                        return 1;
                    }
                }

                Thread.Sleep(PollIntervalMs);
            }
        }
        catch (Exception ex)
        {
            WriteError(ex.Message);
            return 1;
        }
        finally
        {
            targetProcess?.Dispose();
        }
    }

    private static Process? ResolveTargetProcess(int? explicitPid)
    {
        if (explicitPid.HasValue)
        {
            try
            {
                var proc = Process.GetProcessById(explicitPid.Value);
                return proc.HasExited ? null : proc;
            }
            catch
            {
                return null;
            }
        }

        Process[] candidates = Process.GetProcessesByName("Interlude");
        Process? selected = null;
        foreach (Process candidate in candidates)
        {
            if (selected is null && !candidate.HasExited)
            {
                selected = candidate;
            }
            else
            {
                candidate.Dispose();
            }
        }

        return selected;
    }

    private static string ResolveGameDir(Process process)
    {
        try
        {
            string? exePath = process.MainModule?.FileName;
            return string.IsNullOrEmpty(exePath) ? string.Empty : (Path.GetDirectoryName(exePath) ?? string.Empty);
        }
        catch
        {
            return string.Empty;
        }
    }

    private static void WriteJson<T>(T value)
    {
        Console.Out.WriteLine(JsonSerializer.Serialize(value, JsonOptions));
        Console.Out.Flush();
    }

    private static void WriteError(string error)
    {
        WriteJson(new InterludeErrorFrame(Ok: false, Error: error));
    }
}
