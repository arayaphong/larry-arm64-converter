using System;
using System.IO;
using System.Linq;
using System.Xml.Linq;
using UnityEditor;
using UnityEditor.Android;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;
using UnityEngine.Rendering;

namespace Larry.Editor
{
    // Unity infers permissions even from legacy samples that do not occur in the trial.
    // Keep network state for reachability checks, without allowing outbound connections.
    public sealed class OfflineManifest : IPostGenerateGradleAndroidProject
    {
        public int callbackOrder => 100;

        public void OnPostGenerateGradleAndroidProject(string path)
        {
            string app = PlayerSettings.GetApplicationIdentifier(NamedBuildTarget.Android);
            if (app != TrialBuild.Package && app != TrialBuild.BarPackage && app != TrialBuild.FullPackage)
                return;
            string file = Path.Combine(path, "src/main/AndroidManifest.xml");
            var manifest = XDocument.Load(file);
            XNamespace android = "http://schemas.android.com/apk/res/android";
            string[] excluded = {
                "android.permission.INTERNET",
                "android.permission.ACCESS_FINE_LOCATION",
                "android.permission.ACCESS_COARSE_LOCATION"
            };
            manifest.Root.Elements("uses-permission")
                .Where(x => excluded.Contains((string)x.Attribute(android + "name"))).Remove();
            manifest.Root.Elements("uses-feature")
                .Where(x => ((string)x.Attribute(android + "name") ?? "")
                    .StartsWith("android.hardware.location", StringComparison.Ordinal)).Remove();
            manifest.Save(file);
        }
    }

    public static class TrialBuild
    {
        internal const string Package = "local.larry.reloaded.arm64";

        // A separate sandbox lets testers keep G4a saves when the disposable signer changes.
        internal const string BarPackage = Package + ".bar";
        internal const string FullPackage = Package + ".full";

        // Preserve the indices used by the loader and the two other menu actions.
        static readonly string[] Scenes = {
            "Assets/ScenesGUI/sceneLoader.unity",
            "Assets/ScenesGUI/Startup.unity",
            "Assets/ScenesGUI/MainMenu.unity",
            "Assets/ScenesGUI/AgeVerification.unity",
            "Assets/ScenesGUI/Credits.unity",
            "Assets/ScenesGUI/GameSceneList.unity",
            "Assets/ScenesGUI/Tutorial.unity",
            "Assets/Scenes/Room100BarExterior.unity"
        };

        public static void Android() => Build(Package, "G4a", "trial-unsigned.apk", 8);
        public static void Bar() => Build(BarPackage, "Bar", "bar-unsigned.apk", 9);
        public static void Full() => Build(FullPackage, "Full", "full-unsigned.apk", 51);

        static void Build(string package, string profile, string output, int sceneCount)
        {
            var target = NamedBuildTarget.Android;
            const BuildTarget platform = BuildTarget.Android;
            string apk = Path.GetFullPath(Path.Combine(Application.dataPath, "../../" + output));
            if (File.Exists(apk) || Application.unityVersion != "6000.3.28f1"
                || EditorUserBuildSettings.activeBuildTarget != platform
                || !BuildPipeline.IsBuildTargetSupported(BuildTargetGroup.Android, platform))
                throw new InvalidOperationException("Expected a fresh output and Unity 6000.3.28f1 Android.");
            var enabled = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray();
            var scenes = enabled.Take(sceneCount).ToArray();
            if (enabled.Length != 51 || !enabled.Take(Scenes.Length).SequenceEqual(Scenes)
                || enabled[8] != "Assets/Scenes/Room110BarInterior.unity"
                || scenes.Distinct().Count() != sceneCount
                || scenes.Any(s => AssetDatabase.LoadAssetAtPath<SceneAsset>(s) == null))
                throw new InvalidDataException("Unexpected G3 scene order or missing scene.");

            PlayerSettings.productName = "Larry ARM64 " + (package == Package ? "Trial" : profile);
            PlayerSettings.companyName = "Local";
            PlayerSettings.SetApplicationIdentifier(target, package);
            PlayerSettings.bundleVersion = "1.50";
            PlayerSettings.Android.bundleVersionCode = 449;
            PlayerSettings.Android.minSdkVersion = (AndroidSdkVersions)31;
            PlayerSettings.Android.targetSdkVersion = (AndroidSdkVersions)36;
            PlayerSettings.SetScriptingBackend(target, ScriptingImplementation.IL2CPP);
            PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;
            PlayerSettings.SetManagedStrippingLevel(target, ManagedStrippingLevel.Minimal);
            PlayerSettings.SetUseDefaultGraphicsAPIs(platform, false);
            PlayerSettings.SetGraphicsAPIs(platform, new[] { GraphicsDeviceType.OpenGLES3 });
            PlayerSettings.defaultInterfaceOrientation = UIOrientation.AutoRotation;
            PlayerSettings.allowedAutorotateToPortrait = false;
            PlayerSettings.allowedAutorotateToPortraitUpsideDown = false;
            PlayerSettings.allowedAutorotateToLandscapeLeft = true;
            PlayerSettings.allowedAutorotateToLandscapeRight = true;
            PlayerSettings.Android.splitApplicationBinary = false;
            PlayerSettings.Android.buildApkPerCpuArchitecture = false;
            // The isolated Gradle profile clears release signing. No signing key enters Unity.
            PlayerSettings.Android.useCustomKeystore = false;
            EditorUserBuildSettings.buildAppBundle = false;
            EditorUserBuildSettings.exportAsGoogleAndroidProject = false;
            EditorUserBuildSettings.development = false;
            EditorUserBuildSettings.allowDebugging = false;
            EditorUserBuildSettings.connectProfiler = false;

            if (PlayerSettings.GetApplicationIdentifier(target) != package
                || PlayerSettings.bundleVersion != "1.50" || PlayerSettings.Android.bundleVersionCode != 449
                || (int)PlayerSettings.Android.minSdkVersion != 31 || (int)PlayerSettings.Android.targetSdkVersion != 36
                || PlayerSettings.GetScriptingBackend(target) != ScriptingImplementation.IL2CPP
                || PlayerSettings.Android.targetArchitectures != AndroidArchitecture.ARM64
                || PlayerSettings.GetManagedStrippingLevel(target) != ManagedStrippingLevel.Minimal
                || PlayerSettings.GetUseDefaultGraphicsAPIs(platform)
                || !PlayerSettings.GetGraphicsAPIs(platform).SequenceEqual(new[] { GraphicsDeviceType.OpenGLES3 })
                || GraphicsSettings.defaultRenderPipeline != null || QualitySettings.renderPipeline != null
                || PlayerSettings.Android.splitApplicationBinary || PlayerSettings.Android.buildApkPerCpuArchitecture
                || PlayerSettings.Android.useCustomKeystore || EditorUserBuildSettings.buildAppBundle
                || EditorUserBuildSettings.exportAsGoogleAndroidProject || EditorUserBuildSettings.development
                || EditorUserBuildSettings.allowDebugging || EditorUserBuildSettings.connectProfiler)
                throw new InvalidOperationException("Android trial settings failed readback.");

            Debug.Log($"{profile} SDK={AndroidExternalToolsSettings.sdkRootPath} NDK={AndroidExternalToolsSettings.ndkRootPath}"
                + $" JDK={AndroidExternalToolsSettings.jdkRootPath} Gradle={AndroidExternalToolsSettings.Gradle.path}");
            var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions {
                scenes = scenes, target = platform, locationPathName = apk, options = BuildOptions.None
            });
            var result = report.summary;
            Debug.Log($"{profile} {result.result} errors={result.totalErrors} warnings={result.totalWarnings} bytes={result.totalSize}");
            if (result.result != BuildResult.Succeeded || result.totalErrors != 0
                || !File.Exists(apk) || new FileInfo(apk).Length == 0)
                throw new InvalidOperationException("No successful Android trial build.");
        }
    }
}
