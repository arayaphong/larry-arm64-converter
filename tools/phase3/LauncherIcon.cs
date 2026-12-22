using System.IO;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;

namespace Larry.Editor
{
    // Keep the original pixels for the sizes Unity generates from the source PNG.
    public sealed class LauncherIconImporter : AssetPostprocessor
    {
        void OnPreprocessTexture()
        {
            if (assetPath != LauncherIcon.AssetPath)
                return;
            var importer = (TextureImporter)assetImporter;
            importer.textureCompression = TextureImporterCompression.Uncompressed;
            importer.npotScale = TextureImporterNPOTScale.None;
            importer.mipmapEnabled = false;
        }
    }

    public sealed class LauncherIcon : IPreprocessBuildWithReport
    {
        internal const string AssetPath = "Assets/LauncherIcon.png";
        public int callbackOrder => 0;

        public void OnPreprocessBuild(BuildReport report)
        {
            var icon = AssetDatabase.LoadAssetAtPath<Texture2D>(AssetPath);
            if (!icon)
                throw new BuildFailedException("Missing launcher icon: " + AssetPath);

            PlayerSettings.SetIcons(NamedBuildTarget.Unknown, new[] { icon }, IconKind.Application);
            var saved = PlayerSettings.GetIcons(NamedBuildTarget.Unknown, IconKind.Application);
            if (saved.Length == 0 || saved[0] != icon)
                throw new BuildFailedException("Could not set the default launcher icon.");
        }
    }

#if UNITY_ANDROID
    // Android gives adaptive XML precedence over the legacy PNG, including on incremental builds.
    public sealed class AdaptiveLauncherIcon : UnityEditor.Android.IPostGenerateGradleAndroidProject
    {
        public int callbackOrder => 100;

        public void OnPostGenerateGradleAndroidProject(string path)
        {
            string res = Path.Combine(path, "../launcher/src/main/res");
            string images = Directory.CreateDirectory(Path.Combine(res, "drawable-nodpi")).FullName;
            File.Copy(Path.Combine(Application.dataPath, "LauncherIcon.png"),
                      Path.Combine(images, "larry_launcher.png"), true);

            // Keep the square artwork inside the launcher mask on a 108 dp adaptive canvas.
            const string xml = @"<adaptive-icon xmlns:android=""http://schemas.android.com/apk/res/android"">
    <background android:drawable=""@android:color/black"" />
    <foreground>
        <inset android:drawable=""@drawable/larry_launcher"" android:inset=""24%"" />
    </foreground>
</adaptive-icon>";
            string icons = Directory.CreateDirectory(Path.Combine(res, "mipmap-anydpi-v26")).FullName;
            File.WriteAllText(Path.Combine(icons, "app_icon.xml"), xml);
            File.WriteAllText(Path.Combine(icons, "app_icon_round.xml"), xml);
        }
    }
#endif
}
