"""Stage a private, embedded-data Player copy of the audited G3 project, on any platform."""
import argparse
from collections import Counter
import re
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phase3"))
from player_assets import install_player_assets, read_icon


def replace(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError(f"unexpected source shape around {old!r}")
    return text.replace(old, new)


def loader(text):
    # Prove that both the startup and the playable content are present before touching the
    # legacy downloader. Do not mark an external installation as complete in PlayerPrefs.
    text = replace(text, "runningOnAndroid = GooglePlayDownloader.RunningOnAndroid();",
                   'bool embedded = Application.CanStreamedLevelBeLoaded(nextScene)\n'
                   '\t\t\t&& Application.CanStreamedLevelBeLoaded("MainMenu")\n'
                   '\t\t\t&& Application.CanStreamedLevelBeLoaded("Room100BarExterior");\n'
                   '\t\trunningOnAndroid = !embedded && GooglePlayDownloader.RunningOnAndroid();')
    return replace(text, "enabled = !runningOnAndroid;", "enabled = !embedded && !runningOnAndroid;")


def games(text):
    text = replace(text, "if (Application.isEditor)", "if (!HasGameServices())")
    return replace(text, "internal static IPlayGamesClient GetPlatformPlayGamesClient()", """private static bool HasGameServices()
        {
            if (Application.platform != RuntimePlatform.Android)
                return false;
            try
            {
                using (var helper = new AndroidJavaClass("com.google.example.games.pluginsupport.SignInHelperManager"))
                    return helper.GetRawClass() != System.IntPtr.Zero;
            }
            catch (AndroidJavaException)
            {
                Debug.LogWarning("Google Play Games is unavailable.");
                return false;
            }
        }

        internal static IPlayGamesClient GetPlatformPlayGamesClient()""".replace("    ", "\t"))


def billing_bridge(text):
    # Keep all calls and verification logic intact when the optional Java provider exists.
    start = 'using (AndroidJavaClass androidJavaClass = new AndroidJavaClass("com.prime31.GoogleIABPlugin"))'
    before, separator, rest = text.partition(start)
    body, end, methods = rest.partition("\n\t}\n")
    if not separator or not end or "_plugin =" not in body:
        raise ValueError("unexpected GoogleIAB constructor")
    methods = replace(methods, "Application.platform == RuntimePlatform.Android", "_plugin != null", 8)
    methods = replace(methods, "Application.platform != RuntimePlatform.Android", "_plugin == null")
    constructor = ("try\n\t\t{\n\t\t\t" + start + body.replace("\n", "\n\t") +
                   '\n\t\t}\n\t\tcatch (AndroidJavaException)\n\t\t{\n'
                   '\t\t\tDebug.LogWarning("Google billing plugin is unavailable.");\n\t\t}')
    return before + constructor + end + methods


def trial_boundary(text):
    # Missing rooms would leave the screen faded out after the walk transition.
    entry = "public void LoadScene(string sceneName)\n\t{"
    return replace(text, entry, entry + """
        if (!Application.CanStreamedLevelBeLoaded(sceneName))
        {
            Debug.LogWarning("End of trial. Returning to menu from " + sceneName);
            sceneName = "MainMenu";
        }""".replace("    ", "\t"))


RETIRED = {12: b"ParticleAnimator", 15: b"EllipsoidParticleEmitter",
           26: b"ParticleRenderer", 92: b"GUILayer"}


def strip_retired(data, counts):
    """Unity 6 cannot deserialize these built-in Unity 4 components during a Player build."""
    kept, removed = [], []
    for part in re.split(rb"(?m)(?=^--- !u!)", data):
        header = re.match(rb"--- !u!(\d+) &(\d+)\r?\n(\w+):", part)
        if not header or int(header[1]) not in RETIRED:
            kept.append(part)
            continue
        kind, file_id, name = header.groups()
        if RETIRED[int(kind)] != name:
            raise ValueError("unexpected retired component type")
        removed.append((kind, file_id))
        counts[name] += 1
    data = b"".join(kept)
    for kind, file_id in removed:
        reference = b"{fileID: " + file_id + b"}"
        row = rb"(?m)^  - " + kind + b": " + re.escape(reference) + rb"\r?\n"
        data, total = re.subn(row, b"", data)
        if total != 1 or reference in data:
            raise ValueError("unexpected or surviving retired component reference")
    return data


def clean_scenes(source):
    counts = Counter()
    scenes = {scene.relative_to(source): strip_retired(scene.read_bytes(), counts)
              for scene in source.glob("Assets/Scenes*/*.unity")}
    if len(scenes) != 51 or counts != {name: 51 if kind == 92 else 26 for kind, name in RETIRED.items()}:
        raise ValueError("unexpected G3 scene or retired component counts")
    return scenes


def prepare(source, out, trial, *, xapk=None):
    source = source.resolve(strict=True)
    out = out.resolve()
    if out.exists() or out.is_relative_to(source) or (source / "Library").exists():
        raise ValueError("expected a clean G3 source and a new output outside it")
    if not (source / "code-import-plan.json").is_file() or any(p.is_symlink() for p in source.rglob("*")):
        raise ValueError("expected an isolated G3 project without symbolic links")
    scripts = Path("Assets/Scripts/Assembly-CSharp")
    rules = {
        scripts / "DownloadObbExample.cs": loader,
        scripts / "GooglePlayGames/PlayGamesClientFactory.cs": games,
        Path("Assets/Plugins/Assembly-CSharp-firstpass/GoogleIAB.cs"): billing_bridge,
    }
    if trial:
        rules[scripts / "GameManager.cs"] = trial_boundary
    edits = {path: transform((source / path).read_text()) for path, transform in rules.items()}
    scenes = clean_scenes(source)
    icon = read_icon(source / "Assets", xapk)
    shutil.copytree(source, out)
    # Also update G3 exports made before the shared player hooks were added.
    install_player_assets(out / "Assets", icon)
    for path, data in scenes.items():
        (out / path).write_bytes(data)
    for path, text in edits.items():
        (out / path).write_text(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--trial", action="store_true", help="return to the menu at the end of the sample")
    parser.add_argument("--xapk", type=Path, help="original Larry XAPK for the launcher icon")
    args = parser.parse_args()
    prepare(args.source, args.out, args.trial, xapk=args.xapk)
