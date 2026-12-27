// Per-process saved folder for the installed UE 5.8 build tools.
// UE chooses %LOCALAPPDATA% for Trace.uba even with an explicit -Log.
// Only the two build tool processes launched by localbuild.py use this setting.
using System;
using System.IO;
using System.Reflection;
public class StartupHook
{
    public static void Initialize()
    {
        string entry = Assembly.GetEntryAssembly()?.GetName().Name;
        if (entry != "UnrealBuildTool" && entry != "AutomationTool") return;
        string folder = Environment.GetEnvironmentVariable("DINO_BUILD_SAVED");
        if (String.IsNullOrEmpty(folder)) return;
        var stage = Environment.GetEnvironmentVariable("DINO_STAGE_SCRIPTS");
        if (entry == "AutomationTool" && !String.IsNullOrEmpty(stage))
        {
            var localScripts = Assembly.LoadFrom(stage);
            if (localScripts.Location != stage) throw new InvalidOperationException("Staging scripts path");
        }
        Type settings = Assembly.Load("EpicGames.Build").GetType("UnrealBuildBase.Unreal", true);
        const BindingFlags stat = BindingFlags.Static | BindingFlags.NonPublic;
        var path = settings.GetField("s_userSettingDirectory", stat).GetValue(null);
        var value = path.GetType().GetProperty("Value");
        object local = Activator.CreateInstance(value.PropertyType, new object[] { folder });
        _ = value.GetValue(path);
        path.GetType().GetField("_value", BindingFlags.Instance | BindingFlags.NonPublic).SetValue(path, local);
        if (!ReferenceEquals(value.GetValue(path), local)) throw new InvalidOperationException("UE local log path");
    }
}
