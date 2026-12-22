using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Compilation;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace Larry.Editor
{
    public static class AssetProbe
    {
        [Serializable]
        private sealed class ResourceRow
        {
            public string key = "";
            public string status = "";
            public string targetPath = "";
        }

        [Serializable]
        private sealed class SceneRow
        {
            public string originalPath = "";
        }

        [Serializable]
        private sealed class SceneList
        {
            public SceneRow[] rows = Array.Empty<SceneRow>();
        }

        [Serializable]
        private sealed class ProbeResult
        {
            public string unityVersion = "";
            public int resources;
            public int resourcesWithExactPathAndGuid;
            public int scenes;
            public int scenesWithExactPathAndGuid;
            public int repairedPrefabGameObjects;
            public bool trailingSpaceAudioLoadsInEditor;
            public string[] missingOrRenamed = Array.Empty<string>();
        }

        [Serializable]
        private sealed class CodeImportPlan
        {
            public string[] sourceFiles = Array.Empty<string>();
        }

        [Serializable]
        private sealed class PlayerAssemblyRow
        {
            public string name = "";
            public int sourceFiles;
            public bool outputExists;
            public bool referencesWindowsSocketPlugin;
        }

        [Serializable]
        private sealed class CodeImportResult
        {
            public string unityVersion = "";
            public int buildScenes;
            public string[] loadedProjectScenes = Array.Empty<string>();
            public int expectedSourceFiles;
            public int actualSourceFiles;
            public string[] missingSources = Array.Empty<string>();
            public string[] unexpectedSources = Array.Empty<string>();
            public PlayerAssemblyRow[] assemblies = Array.Empty<PlayerAssemblyRow>();
            public bool usesWindowsSocketPlugin;
        }

        [Serializable]
        private sealed class SceneAuditRow
        {
            public string path = "";
            public int rootObjects;
            public int gameObjects;
            public int missingScripts;
            public string[] missingScriptObjects = Array.Empty<string>();
        }

        [Serializable]
        private sealed class SceneAuditResult
        {
            public string unityVersion = "";
            public bool achievementDismissButtonReady;
            public int expectedScenes;
            public int enabledBuildScenes;
            public int missingScripts;
            public string[] buildOrder = Array.Empty<string>();
            public string[] loadedProjectScenesAtEnd = Array.Empty<string>();
            public string[] missingScriptObjects = Array.Empty<string>();
            public SceneAuditRow[] scenes = Array.Empty<SceneAuditRow>();
        }

        private const string RepairedPrefab = "Assets/Resources/storefrontprefabs/storefrontui.prefab";

        public static void Run()
        {
            string original = Argument("-larryOriginalProject");
            string report = Argument("-larryProbeReport");
            var resources = File.ReadLines(Argument("-larryResourceKeys"))
                .Select(line => JsonUtility.FromJson<ResourceRow>(line)).ToArray();
            var scenes = JsonUtility.FromJson<SceneList>(
                "{\"rows\":" + File.ReadAllText(Argument("-larryScenes")) + "}").rows;
            if (resources.Length != 7022 || resources.Any(row => row.status != "exact") || scenes.Length != 51)
                throw new InvalidDataException("Expected the verified G2b Resources and Phase 1 scene inventories.");

            var known = new HashSet<string>(AssetDatabase.GetAllAssetPaths(), StringComparer.Ordinal);
            var failures = new List<string>();
            bool VerifyAsset(string path)
            {
                string guid = File.ReadLines(Path.Combine(original, path + ".meta"))
                    .Single(line => line.StartsWith("guid: ", StringComparison.Ordinal)).Substring(6).Trim();
                if (known.Contains(path) && AssetDatabase.GUIDToAssetPath(guid) == path)
                    return true;
                failures.Add(path);
                return false;
            }

            var result = new ProbeResult
            {
                unityVersion = Application.unityVersion,
                resources = resources.Length,
                resourcesWithExactPathAndGuid = resources.Count(row => VerifyAsset(row.targetPath)),
                scenes = scenes.Length,
                scenesWithExactPathAndGuid = scenes.Count(row => VerifyAsset(row.originalPath)),
            };
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(RepairedPrefab);
            result.repairedPrefabGameObjects = prefab != null ? prefab.GetComponentsInChildren<Transform>(true).Length : 0;
            var trailing = resources.Single(row => row.key.EndsWith(" ", StringComparison.Ordinal));
            var clip = Resources.Load<AudioClip>(trailing.key);
            result.trailingSpaceAudioLoadsInEditor = clip != null && AssetDatabase.GetAssetPath(clip) == trailing.targetPath;
            result.missingOrRenamed = failures.ToArray();

            using (var stream = new FileStream(report, FileMode.CreateNew))
            using (var writer = new StreamWriter(stream))
                writer.WriteLine(JsonUtility.ToJson(result, true));

            bool passed = failures.Count == 0 && result.repairedPrefabGameObjects == 157
                && result.trailingSpaceAudioLoadsInEditor;
            Debug.Log($"Larry asset probe: {result.resourcesWithExactPathAndGuid}/{resources.Length} Resources, "
                + $"{result.scenesWithExactPathAndGuid}/{scenes.Length} scene paths, "
                + $"{result.repairedPrefabGameObjects} prefab GameObjects; report: {report}");
            EditorApplication.Exit(passed ? 0 : 1);
        }

        public static void RunCodeImport()
        {
            string planPath = Argument("-larryCodePlan");
            string report = Argument("-larryCodeImportReport");
            var plan = JsonUtility.FromJson<CodeImportPlan>(File.ReadAllText(planPath));
            if (plan == null || plan.sourceFiles.Distinct(StringComparer.Ordinal).Count() != 504
                || plan.sourceFiles.Length != 504 || !plan.sourceFiles.Contains("Assets/Scripts/SceneNavigation.cs"))
                throw new InvalidDataException("Expected 503 migrated sources and the scene navigation component.");
            var plugins = Directory.EnumerateFiles(Application.dataPath, "*.dll", SearchOption.AllDirectories)
                .Select(path => Path.GetRelativePath(Application.dataPath, path).Replace('\\', '/'))
                .ToHashSet(StringComparer.Ordinal);
            if (!plugins.SetEquals(new[] { "Plugins/GPGSUtils.dll", "Plugins/ICSharpCode.SharpZipLib.dll",
                                           "Plugins/Ionic.Zlib.dll", "Plugins/P31RestKit.dll" }))
                throw new InvalidDataException("Unexpected plugin inventory for the migrated project.");

            var expected = new HashSet<string>(plan.sourceFiles, StringComparer.Ordinal);
            var projectRoot = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
            string SourcePath(string path)
            {
                string absolute = Path.GetFullPath(Path.IsPathRooted(path) ? path : Path.Combine(projectRoot, path));
                string root = Path.GetFullPath(Application.dataPath) + Path.DirectorySeparatorChar;
                return absolute.StartsWith(root, StringComparison.Ordinal)
                    ? "Assets/" + Path.GetRelativePath(Application.dataPath, absolute).Replace('\\', '/')
                    : "";
            }

            var player = CompilationPipeline.GetAssemblies(AssembliesType.Player);
            var actual = new HashSet<string>(player.SelectMany(assembly => assembly.sourceFiles)
                .Select(SourcePath).Where(path => path.StartsWith("Assets/", StringComparison.Ordinal)
                    && path.EndsWith(".cs", StringComparison.OrdinalIgnoreCase)), StringComparer.Ordinal);
            var required = new[] { "Assembly-CSharp-firstpass", "Assembly-CSharp" };
            var rows = player.Where(assembly => required.Contains(assembly.name, StringComparer.Ordinal))
                .Select(assembly => new PlayerAssemblyRow
                {
                    name = assembly.name,
                    sourceFiles = assembly.sourceFiles.Count(path => path.EndsWith(".cs", StringComparison.OrdinalIgnoreCase)),
                    outputExists = File.Exists(assembly.outputPath),
                    referencesWindowsSocketPlugin = assembly.allReferences.Any(path =>
                        Path.GetFileNameWithoutExtension(path) == "UnishareSocketLib"),
                }).ToArray();
            var loadedScenes = EditorSceneManager.GetSceneManagerSetup()
                .Where(scene => scene.isLoaded && scene.path.StartsWith("Assets/", StringComparison.Ordinal))
                .Select(scene => scene.path).ToArray();
            var result = new CodeImportResult
            {
                unityVersion = Application.unityVersion,
                buildScenes = EditorBuildSettings.scenes.Length,
                loadedProjectScenes = loadedScenes,
                expectedSourceFiles = expected.Count,
                actualSourceFiles = actual.Count,
                missingSources = expected.Except(actual).OrderBy(path => path, StringComparer.Ordinal).ToArray(),
                unexpectedSources = actual.Except(expected).OrderBy(path => path, StringComparer.Ordinal).ToArray(),
                assemblies = rows,
                usesWindowsSocketPlugin = rows.Any(row => row.referencesWindowsSocketPlugin),
            };

            using (var stream = new FileStream(report, FileMode.CreateNew))
            using (var writer = new StreamWriter(stream))
                writer.WriteLine(JsonUtility.ToJson(result, true));

            bool passed = result.unityVersion == "6000.3.28f1" && result.buildScenes == 0
                && loadedScenes.Length == 0 && result.missingSources.Length == 0
                && result.unexpectedSources.Length == 0 && rows.Length == required.Length
                && rows.All(row => row.outputExists && row.sourceFiles > 0) && !result.usesWindowsSocketPlugin;
            Debug.Log($"Larry code import probe: {result.actualSourceFiles}/{result.expectedSourceFiles} player "
                + $"sources, {rows.Length} compiled assemblies, {loadedScenes.Length} game scenes loaded; report: {report}");
            EditorApplication.Exit(passed ? 0 : 1);
        }

        // The same editor probe is compiled in the data-only project, before the
        // game classes exist. Inspect the retained callback via serialized fields.
        private static bool CheckAchievementDismissButton()
        {
            var panel = AssetDatabase.LoadAssetAtPath<GameObject>("Assets/GameObject/AchievementPanel.prefab");
            if (panel == null)
                return false;
            var nodes = panel.GetComponentsInChildren<Transform>(true);
            if (nodes.Length != 8 || nodes.Any(node =>
                    GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(node.gameObject) != 0))
                return false;
            var controls = panel.GetComponentsInChildren<MonoBehaviour>(true);
            var controller = controls.SingleOrDefault(c => c.GetType().Name == "AchievementPanel");
            if (controller == null || controller.GetType().GetMethod("NotNowButtonPressed", Type.EmptyTypes) == null)
                return false;
            foreach (var control in controls.Where(c => c.gameObject.name == "notNowbutton"))
            {
                using var button = new SerializedObject(control);
                if (button.FindProperty("methodToInvoke")?.stringValue == "NotNowButtonPressed"
                    && button.FindProperty("scriptWithMethodToInvoke")?.objectReferenceValue == controller)
                    return true;
            }
            return false;
        }

        public static void RunSceneAudit()
        {
            var expected = JsonUtility.FromJson<SceneList>(
                "{\"rows\":" + File.ReadAllText(Argument("-larryScenes")) + "}").rows;
            if (expected.Length != 51)
                throw new InvalidDataException("Expected the verified 51-scene inventory.");

            var buildScenes = expected.Select(row =>
            {
                if (AssetDatabase.LoadAssetAtPath<SceneAsset>(row.originalPath) == null)
                    throw new InvalidDataException($"Missing scene asset: {row.originalPath}");
                return new EditorBuildSettingsScene(row.originalPath, true);
            }).ToArray();
            EditorBuildSettings.scenes = buildScenes;
            if (EditorBuildSettings.scenes.Length != expected.Length
                || !EditorBuildSettings.scenes.Select(scene => scene.path)
                    .SequenceEqual(expected.Select(row => row.originalPath), StringComparer.Ordinal))
                throw new InvalidDataException("Unity did not preserve the original ordered scene list.");

            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var sceneRows = new List<SceneAuditRow>();
            var missingObjects = new List<string>();
            foreach (var row in expected)
            {
                var scene = EditorSceneManager.OpenScene(row.originalPath, OpenSceneMode.Additive);
                var rowMissing = new List<string>();
                int missingCount = 0;
                int gameObjects = 0;
                foreach (var root in scene.GetRootGameObjects())
                {
                    foreach (var transform in root.GetComponentsInChildren<Transform>(true))
                    {
                        gameObjects++;
                        int count = GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(transform.gameObject);
                        if (count > 0)
                        {
                            missingCount += count;
                            rowMissing.Add($"{row.originalPath}:{transform.name}:{count}");
                        }
                    }
                }

                missingObjects.AddRange(rowMissing);
                sceneRows.Add(new SceneAuditRow
                {
                    path = row.originalPath,
                    rootObjects = scene.rootCount,
                    gameObjects = gameObjects,
                    missingScripts = missingCount,
                    missingScriptObjects = rowMissing.ToArray(),
                });
                if (!EditorSceneManager.CloseScene(scene, true))
                    throw new InvalidOperationException($"Could not discard the in-memory scene copy: {row.originalPath}");
            }

            var loaded = EditorSceneManager.GetSceneManagerSetup()
                .Where(scene => scene.isLoaded && scene.path.StartsWith("Assets/", StringComparison.Ordinal))
                .Select(scene => scene.path).ToArray();
            var result = new SceneAuditResult
            {
                unityVersion = Application.unityVersion,
                achievementDismissButtonReady = CheckAchievementDismissButton(),
                expectedScenes = expected.Length,
                enabledBuildScenes = EditorBuildSettings.scenes.Count(scene => scene.enabled),
                missingScripts = sceneRows.Sum(scene => scene.missingScripts),
                buildOrder = EditorBuildSettings.scenes.Select(scene => scene.path).ToArray(),
                loadedProjectScenesAtEnd = loaded,
                missingScriptObjects = missingObjects.ToArray(),
                scenes = sceneRows.ToArray(),
            };
            string report = Argument("-larrySceneAuditReport");
            using (var stream = new FileStream(report, FileMode.CreateNew))
            using (var writer = new StreamWriter(stream))
                writer.WriteLine(JsonUtility.ToJson(result, true));

            bool passed = result.unityVersion == "6000.3.28f1" && result.expectedScenes == 51
                && result.achievementDismissButtonReady && result.enabledBuildScenes == 51
                && result.missingScripts == 0 && loaded.Length == 0
                && result.scenes.All(item => item.gameObjects >= item.rootObjects);
            Debug.Log($"Larry scene audit: {result.scenes.Length} ordered scenes, {result.missingScripts} missing scripts, "
                + $"{loaded.Length} game scenes left loaded; report: {report}");
            EditorApplication.Exit(passed ? 0 : 1);
        }

        public static void OpenBuildIndexZero()
        {
            var scenes = EditorBuildSettings.scenes;
            if (scenes.Length != 51 || !scenes[0].enabled
                || scenes[0].path != "Assets/ScenesGUI/sceneLoader.unity")
                throw new InvalidDataException("Expected the verified build scene list with sceneLoader at index zero.");
            if (EditorApplication.isPlayingOrWillChangePlaymode)
                throw new InvalidOperationException("Exit Play Mode before opening build index zero.");

            var scene = EditorSceneManager.OpenScene(scenes[0].path, OpenSceneMode.Single);
            if (!scene.IsValid() || !scene.isLoaded)
                throw new InvalidOperationException("Could not load build index zero in the Editor.");

            Debug.Log($"Larry Play Mode test prepared at build index 0: {scene.path}; enter Play Mode from the Editor.");
        }

        private static string Argument(string name)
        {
            var args = Environment.GetCommandLineArgs();
            int index = Array.IndexOf(args, name);
            if (index < 0 || index + 1 == args.Length || !Path.IsPathRooted(args[index + 1]))
                throw new ArgumentException($"Missing absolute file or directory argument: {name}");
            return args[index + 1];
        }
    }
}
