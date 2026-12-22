using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;

namespace Larry.Editor
{
    // Shared by command-line builds and the Editor's Build button.
    public sealed class PlayerSplash : IPreprocessBuildWithReport
    {
        public int callbackOrder => 0;

        public void OnPreprocessBuild(BuildReport report)
        {
            PlayerSettings.SplashScreen.show = false;
            if (PlayerSettings.SplashScreen.show)
                throw new BuildFailedException("Could not disable the Unity splash screen.");
        }
    }
}
