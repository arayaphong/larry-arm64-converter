from collections import Counter
import io
import unittest
import zipfile

import prepare_player
import verify_trial


class StagingTests(unittest.TestCase):
    def test_embedded_data_short_circuits_downloader_without_writing_preferences(self):
        result = prepare_player.loader(
            "runningOnAndroid = GooglePlayDownloader.RunningOnAndroid();\n"
            "label.enabled = !runningOnAndroid;")
        self.assertIn('CanStreamedLevelBeLoaded("Room100BarExterior")', result)
        self.assertIn("!embedded && GooglePlayDownloader.RunningOnAndroid()", result)
        self.assertNotIn("PlayerPrefs", result)
        with self.assertRaises(ValueError):
            prepare_player.loader(result)

    def test_boundary_only_changes_the_transition(self):
        source = "public void LoadScene(string sceneName)\n\t{\n\t\tNext(sceneName);\n\t}"
        updated = prepare_player.trial_boundary(source)
        self.assertIn("!Application.CanStreamedLevelBeLoaded(sceneName)", updated)
        self.assertIn('sceneName = "MainMenu";', updated)
        self.assertTrue(updated.endswith("Next(sceneName);\n\t}"))
        with self.assertRaises(ValueError):
            prepare_player.trial_boundary(source + source)

    def test_retired_scene_component_requires_one_owner_and_no_surviving_reference(self):
        header = b"--- !u!1 &1\nGameObject:\n  m_Component:\n"
        row = b"  - 92: {fileID: 4}\n"
        layer = b"--- !u!92 &4\nGUILayer:\n  m_GameObject: {fileID: 1}\n"
        counts = Counter()
        self.assertEqual(prepare_player.strip_retired(header + row + layer, counts), header)
        self.assertEqual(counts, {b"GUILayer": 1})
        for bad in [header + layer, header + row + row + layer,
                    header + row + b"  target: {fileID: 4}\n" + layer,
                    header + row + layer.replace(b"GUILayer", b"Unexpected")]:
            with self.assertRaises(ValueError):
                prepare_player.strip_retired(bad, Counter())

    def test_unexpected_billing_bridge_is_rejected(self):
        with self.assertRaises(ValueError):
            prepare_player.billing_bridge("class Different {}")


class ArtifactTests(unittest.TestCase):
    XML = """<manifest xmlns:android="http://schemas.android.com/apk/res/android"
      package="local.larry.reloaded.arm64" android:versionName="1.50" android:versionCode="449">
      <uses-sdk android:minSdkVersion="31" android:targetSdkVersion="36"/>
      <application>
        <activity android:exported="true" android:screenOrientation="6" android:name="launcher">
          <intent-filter>
            <action android:name="android.intent.action.MAIN"/>
            <category android:name="android.intent.category.LAUNCHER"/>
          </intent-filter>
        </activity>
      </application>
    </manifest>"""

    def test_manifest(self):
        verify_trial.manifest(self.XML)
        for before, after in [
            ('"449"', '"448"'), ('"31"', '"30"'), ('"36"', '"35"'), ('"true"', '"false"'),
            ('<application>', '<application android:debuggable="true">'),
            ('<application>', '<uses-permission android:name="android.permission.INTERNET"/><application>'),
            ('<application>', '<uses-permission android:name="android.permission.ACCESS_FINE_LOCATION"/><application>'),
            ('<application>', '<uses-split android:name="other"/><application>'),
            ('<application>', '<uses-permission android:name="com.android.vending.BILLING"/><application>'),
            ('<application>', '<application><provider android:authorities="foreign"/>'),
        ]:
            with self.subTest(after=after), self.assertRaises(ValueError):
                verify_trial.manifest(self.XML.replace(before, after))

    def test_bar_is_a_separate_install_and_cannot_claim_the_trial_provider(self):
        bar = self.XML.replace(verify_trial.PACKAGE, verify_trial.PACKAGE + ".bar")
        verify_trial.manifest(bar, bar=True)
        with self.assertRaises(ValueError):
            verify_trial.manifest(bar)
        with self.assertRaises(ValueError):
            verify_trial.manifest(self.XML, bar=True)
        conflicting = bar.replace("<application>", "<application>"
                                  '<provider android:authorities="local.larry.reloaded.arm64.androidx-startup"/>')
        with self.assertRaises(ValueError):
            verify_trial.manifest(conflicting, bar=True)

    def test_full_install_is_separate_and_needs_all_scenes_in_order(self):
        xml = self.XML.replace(verify_trial.PACKAGE, verify_trial.PACKAGE + ".full")
        verify_trial.manifest(xml, full=True)
        with self.assertRaises(ValueError):
            verify_trial.manifest(xml, bar=True)
        with self.assertRaises(ValueError):
            verify_trial.manifest(self.XML, full=True)
        paths = [f"scene{i}" for i in range(51)]
        expected = [{"buildIndex": i, "originalPath": path} for i, path in enumerate(paths)]
        verify_trial.check_order(paths, expected, full=True)
        for invalid in (paths[:9], paths[:-1], paths[:49] + paths[49:][::-1]):
            with self.assertRaises(ValueError):
                verify_trial.check_order(invalid, expected, full=True)

    def test_unity_data_chunks_are_read_in_numeric_order(self):
        with zipfile.ZipFile(io.BytesIO(), "w") as archive:
            for i in reversed(range(12)):
                archive.writestr(verify_trial.DATA + f"level1.split{i}", bytes([i]))
            self.assertEqual(verify_trial.read_data(archive, "level1"), bytes(range(12)))
            with self.assertRaises(ValueError):
                verify_trial.read_data(archive, "level2")


if __name__ == "__main__":
    unittest.main()
