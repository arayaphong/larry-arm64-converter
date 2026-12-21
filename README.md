# Larry ARM64 Converter

โครงการทดลองสร้างเครื่องมือสำหรับ **Leisure Suit Larry: Reloaded 1.50 (449)** โดยเฉพาะ เป้าหมายคือรับ XAPK ที่ผู้ใช้มีสิทธิ์ใช้งาน แล้วสร้าง APK `arm64-v8a` ที่เซ็นแล้วเพียงไฟล์เดียว ไม่ต้องแยกติดตั้ง OBB หรือดาวน์โหลดเนื้อหาเกมเพิ่ม

**สถานะ: เฟส 2 ผ่านแล้ว; เฟส 3 ยังดำเนินการ** Unity 6 คอมไพล์โค้ดและตรวจฉากครบ 51 ฉากโดยไม่พบสคริปต์ที่ขาด Play Mode ไปถึงเมนูหลักจากฉากเริ่มต้นได้ แต่กด Tutorial แล้วไม่เปลี่ยนฉาก และภาพเมนูยังต่างจากต้นฉบับ จึงยังไม่มีตัวแปลงหรือ APK ARM64

## เริ่มอ่าน

- [บันทึกส่งต่องาน](handoff.md) — ผลที่ยืนยันแล้ว ข้อจำกัด และจุดเริ่มงานถัดไป
- [แผนการพัฒนา 6 เฟส](ARM64-CONVERSION-PLAN.md) — ข้อมูลต้นฉบับ การกู้โปรเจกต์ Unity การย้าย API การสร้าง ARM64 การทดสอบ และการทำให้เป็นคำสั่งเดียว
- [กติกาสำหรับ AI](AGENTS.md) — อ่านก่อนลงมือ และเพิ่มบันทึกเฉพาะสิ่งที่เปลี่ยนทุกครั้ง

## ขอบเขตข้อมูล

Repository นี้เก็บเอกสารและเครื่องมือที่เขียนสำหรับโครงการ ไม่รวมเกม ไฟล์ที่แตกออกมา หลักฐาน REA ดิบ หรือกุญแจเซ็น ผู้พัฒนาต้องจัดเตรียมต้นฉบับที่มีสิทธิ์ใช้เอง ตรวจรุ่นและ SHA-256 ตามข้อ 1.1 ของแผนก่อนเริ่ม ไม่ต้องมีไฟล์เกมเพื่ออ่านเอกสาร

## รันตัวตรวจต้นฉบับเฟส 1

จากรากโปรเจกต์บน Linux ใช้ Python 3.14 และ `apkanalyzer` จาก Android SDK ไม่ต้องติดตั้ง Unity Android Build Support สำหรับขั้นตอนนี้ คำสั่งนี้ตรวจอินพุตและจัดเตรียมข้อมูลในเครื่องเท่านั้น ไม่สร้าง APK ใหม่

```bash
umask 077
python3 -m venv .venv
.venv/bin/python -m pip install -r tools/phase1/requirements.txt
.venv/bin/python tools/phase1/audit_input.py 'Leisure+Suit+Larry_+Reloaded+-_1.50_APKPure.xapk' \
  --work .work/phase1-recheck --reports reports/phase1-recheck \
  --apkanalyzer "$HOME/Android/Sdk/cmdline-tools/latest/bin/apkanalyzer"
.venv/bin/python -m unittest discover -s tools/phase1 -v
```

ใช้ชื่อโฟลเดอร์งานและรายงานใหม่ในแต่ละรอบ เผื่อพื้นที่ว่าง 40 GiB ตามแผน ผลตรวจอัตโนมัติอยู่ใน `input.json`, `inventory.json` และ `scenes.json` ส่วน REA, toolchain และ baseline จากเครื่องจำลองเป็นหลักฐานแยกตามข้อ 1.2 และ 1.4

## รันดัชนีเฟส 2

ใช้ `.venv` เดิมและผล G1 ที่ตรวจแล้ว ระบุ `--phase1` เป็นโฟลเดอร์ที่มี `input.json` และ `inventory.json` ตัวตรวจนำ REA metadata เดิมมาใช้เมื่อ SHA-256 ตรง และเรียก REA CLI ในเครื่องเฉพาะ assembly ที่ยังไม่มีรายงาน ไม่ต้องใช้ AI, API key หรือ Unity Editor ในการสแกน

```bash
umask 077
.venv/bin/python tools/phase2/index_assets.py \
  --data .work/phase1-recheck/data/assets/bin/Data \
  --phase1 reports/phase1-recheck \
  --out reports/phase2-recheck
.venv/bin/python -m unittest discover -s tools/phase2 -v
```

ผลหลักคือ `recovery.json` (สรุปและผล G2a), `asset-index.sqlite` และ JSONL รายตาราง `pilot_schemas.jsonl` เก็บลำดับและชนิดของฟิลด์ ส่วน `components.jsonl` เก็บ SHA-256 ของค่าที่อ่านได้ ไม่เก็บบทสนทนาหรือค่าเกมโดยตรง `byte_read` คืออ่านจบพอดีทุกไบต์ ส่วน `no_custom_fields` คืออ่านจบพอดีที่หัว MonoBehaviour การรันโดยไม่มีหลักฐานจากตัวอ่านอิสระให้ผล G2a เป็น `UNVERIFIED` แม้การตรวจโครงสร้างทั้งหมดผ่าน

### ทำซ้ำการตรวจ G2a ด้วย AssetRipper

ดาวน์โหลดและตรวจ SHA-256 ของ AssetRipper Free 2.0.0 ตาม [แผน §2.4](ARM64-CONVERSION-PLAN.md#24-ทดลอง-export-แบบไม่ต้องคลิก) แต่ **ไม่เรียกคำสั่ง export** ตั้ง `AR` เป็น path ของ executable ที่ตรวจแล้ว บน Linux ที่รองรับ `unshare -Urn` ให้รันคำสั่งต่อไปนี้หลังสร้างดัชนีรอบแรก:

```bash
umask 077
unshare -Urn sh -c 'ip link set lo up && exec "$@"' sh \
  .venv/bin/python tools/phase2/probe_assetripper.py \
  --assetripper "$AR" \
  --stage .work/phase1-recheck/data \
  --index reports/phase2-recheck/asset-index.sqlite \
  --out .work/g2a-oracle
.venv/bin/python tools/phase2/index_assets.py \
  --data .work/phase1-recheck/data/assets/bin/Data \
  --phase1 reports/phase1-recheck \
  --oracle-json .work/g2a-oracle/oracle.json \
  --out reports/phase2-g2a-recheck
```

ตัวอ่านอิสระเปิดเฉพาะ loopback ใน network namespace แยก และปิดเมื่ออ่านจบ เก็บ `oracle.json` ในพื้นที่ส่วนตัวเฉพาะตอนเทียบ เพราะมีค่าเกมจริง ลบไฟล์นี้เมื่อไม่ต้องใช้ ตรวจ `g2a: PASS` และ `pilot_semantics: {"matched": 368}` ในสรุป ผลนี้ไม่ครอบคลุมการโหลดทรัพยากรด้วยชื่อขณะรันหรือการ export/import ใน G2b

### ทำซ้ำการ export และตรวจ G2b

ใช้ AssetRipper ตัวที่ตรวจ SHA-256 แล้วและ staging เดิม ไม่เปิดโปรเจกต์ใน Unity ระหว่างตรวจ ติดตั้งตัวอ่าน Unity YAML ที่ตรึงไว้ใน `.venv` และใช้ `ffprobe` เพื่อตรวจตัวอย่างไฟล์เสียง หลัง export ให้สร้างสำเนาแยกเพื่อคืน path ของ Resources และ material จากต้นฉบับ:

```bash
.venv/bin/python -m pip install -r tools/phase2/requirements.txt
umask 077
for run in a b; do
  unshare -Urn sh -c 'ip link set lo up && exec "$@"' sh \
    .venv/bin/python tools/phase2/export_project.py \
    --assetripper "$AR" --stage .work/phase1-recheck/data \
    --out ".work/g2b-$run"
  .venv/bin/python tools/phase2/repair_export.py \
    --data .work/phase1-recheck/data/assets/bin/Data \
    --phase1 reports/phase1-recheck \
    --index reports/phase2-g2a-recheck/asset-index.sqlite \
    --run ".work/g2b-$run" --out ".work/g2b-$run-repaired"
done
.venv/bin/python tools/phase2/audit_export.py \
  --data .work/phase1-recheck/data/assets/bin/Data \
  --phase1 reports/phase1-recheck \
  --index reports/phase2-g2a-recheck/asset-index.sqlite \
  --run-a .work/g2b-a-repaired --run-b .work/g2b-b-repaired \
  --out reports/phase2-g2b-recheck
```

ใช้โฟลเดอร์ใหม่ทุกครั้ง เก็บทั้ง raw export สำเนาและรายงานไว้นอก Git ดู `repair.json` สำหรับสิ่งที่คืนจากต้นฉบับ, `g2b.json` สำหรับเกณฑ์ผ่านแยกข้อ, `export-map.jsonl` สำหรับ source → target และ `resource-keys.jsonl` สำหรับผลตรวจคีย์จาก ResourceManager ตัวตรวจเทียบผลซ้ำโดยแทน GUID ด้วย path ปลายทางที่ไม่กำกวมและไม่นับ `timeCreated` ใน `.meta` แต่ไม่ตัดความต่างของฟิลด์เกม `NOT_PASSED` คืน exit code 1 แม้ export แล้วและเขียนรายงานสำเร็จ

## เริ่มเฟส 3: ตรวจ Editor และเตรียม prefab

เปิดใช้งานไลเซนส์ Unity Editor `6000.3.28f1` ให้รัน batch ได้ก่อน ตรวจด้วยโปรเจกต์เปล่า ไม่ใช้โปรเจกต์เกมตรวจไลเซนส์ ถ้าพบ `No valid Unity Editor license found` ให้เปิดใช้งานผ่าน Unity Hub หรือ Unity CLI ตามสิทธิ์ของบัญชี แล้วรันโปรเจกต์เปล่าซ้ำก่อน import

สร้าง overlay สำหรับแก้ local ID ซ้ำใน Resources prefab จากสำเนาที่ผ่าน G2b โดยไม่แก้สำเนาหรือต้นฉบับ:

```bash
PYTHONPATH=tools/phase2 .venv/bin/python tools/phase3/repair_prefab.py \
  --project .work/g2b-a-repaired/raw/ExportedProject \
  --out .work/g3-prefab-overlay
```

ปรับ `--project` ให้ตรงรากโปรเจกต์ในสำเนาที่ผ่าน G2b และใช้ `--out` ที่ยังไม่มี ผลลัพธ์มีเฉพาะ prefab ที่แก้และ `.meta` เดิม ให้นำ overlay ไปใช้กับสำเนาสำหรับ import ในเฟส 3 เท่านั้น ตัวตรวจ static ยังไม่ยืนยันว่า Unity 6 import หรือเล่นได้

### ทดสอบนำเข้าเฉพาะข้อมูล

ใช้ `EDITOR` เป็น path ของ Unity รุ่นที่ตรึง, `WORK` เป็นโฟลเดอร์งานใหม่ที่มีอยู่แล้ว, `EXPORT` เป็นรากสำเนาที่ผ่าน G2b และ `OVERLAY` เป็นผลคำสั่งข้างต้น ตัวเตรียมโปรเจกต์ไม่คัดลอก `.cs`, `.dll` หรือ ProjectSettings ของเกม:

```bash
umask 077
unshare -Urn sh -c 'ip link set lo up && exec "$@"' sh "$EDITOR" \
  -batchmode -nographics -quit -createProject "$WORK/template" -logFile "$WORK/template.log"
PYTHONPATH=tools/phase2 .venv/bin/python tools/phase3/prepare_asset_probe.py \
  --template "$WORK/template" --export "$EXPORT" --overlay "$OVERLAY" --out "$WORK/assets-only"
unshare -Urn sh -c 'ip link set lo up && exec "$@"' sh "$EDITOR" \
  -batchmode -nographics -quit -projectPath "$WORK/assets-only" -logFile "$WORK/import.log"
```

หลังรอบนำเข้าเสร็จ คัดลอก [AssetProbe.cs](tools/phase3/AssetProbe.cs) ไป `Assets/Editor/` ในสำเนา `assets-only` แล้วรัน batch แยกด้วย `-executeMethod Larry.Editor.AssetProbe.Run` ระบุ path แบบ absolute ด้วย `-larryOriginalProject` (ราก `$EXPORT`), `-larryResourceKeys` (`resource-keys.jsonl` จาก G2b), `-larryScenes` (`scenes.json` จากเฟส 1) และ `-larryProbeReport` (ไฟล์ JSON ใหม่อยู่นอกโปรเจกต์) ตรวจทั้ง log และ JSON ผลนี้ตรวจ AssetDatabase และลองโหลดเสียงหนึ่งรายการใน Editor เท่านั้น ยังไม่ใช่ผล compile หรือ Play Mode ของเกม

### ทดสอบคอมไพล์โค้ดเกมนอก Editor

หลังรัน AssetProbe สำเร็จ กำหนด `MANAGED` เป็นโฟลเดอร์ `Managed` จาก staging ที่ผ่าน G1 แล้วใช้ Roslyn ที่มากับ Unity และอ้าง DLL ปลั๊กอินต้นฉบับเป็น metadata เท่านั้น ไม่โหลดหรือรัน DLL และไม่คัดลอก framework เก่าเข้า Unity:

```bash
unshare -Urn sh -c 'ip link set lo up && exec "$@"' sh \
  .venv/bin/python tools/phase3/compile_probe.py \
  --editor "$EDITOR" --project "$WORK/assets-only" --export "$EXPORT" \
  --managed "$MANAGED" --out "$WORK/compile-probe" --repair-syntax
```

ไม่ใส่ `--repair-syntax` เพื่อวัด baseline; เมื่อใส่จะใช้ Roslyn ตรวจ syntax และสัญลักษณ์ก่อนเขียนสำเนาเฉพาะไฟล์ที่แก้ลง `source-overlay/` โดยแปลง assembly หลักหลังจาก `firstpass` คอมไพล์ผ่านและใช้ DLL ที่เพิ่งสร้างเพื่อตรวจสัญลักษณ์ ถ้า `firstpass` ไม่ผ่าน ตัวตรวจจะข้ามการแปลง assembly หลักและใช้อ้างอิงต้นฉบับสำหรับ diagnostics เท่านั้น (`main_syntax_overlay_applied: false`) ผลรวมยังไม่ผ่าน ดู `syntax-edits.log`, `compile-probe.json` และ log ราย assembly ไฟล์ผลลัพธ์ทั้งหมดอยู่นอก Git

กฎสำหรับ assembly หลักเก็บสคริปต์ตัวอย่างทั้งสามไว้และเปลี่ยน field `GUIText` เป็น `UnityEngine.UI.Text` โดยยังไม่ได้ทดสอบการผูก UI ใน Editor ส่วน overload ของ Play Games ส่งผลสำเร็จหรือล้มเหลวจาก callback เดิม ไม่สร้างผล auth เอง

Unity 6 ไม่รองรับ `Security.LoadAndVerifyAssembly` จึงปิดเฉพาะ `FB.RemoteFacebookLoader.LoadFacebookClass` ใน overlay เมื่อเรียกจะบันทึก error แล้วจบ coroutine ทันที ไม่ดาวน์โหลดหรือโหลด DLL และไม่เรียก callback สำเร็จ เส้นทาง Facebook ที่ต้องใช้ DLL ระยะไกลจึงไม่พร้อมใช้งาน ตัวโหลด Android ที่คอมไพล์มากับเกมไม่ได้เปลี่ยน การคอมไพล์ผ่านไม่ได้ยืนยันว่า Facebook ทำงานในเกม

เพิ่ม `--without-windows-bridge` เพื่อทดสอบ build สำหรับปลายทางที่ไม่ใช้ Windows: ตัวตรวจจะไม่ส่ง `UniShareWindowsWebview.cs` และ `UnishareSocketLib.dll` ให้คอมไพเลอร์ และจะหยุดหากพบชื่อ bridge, ชื่อปลั๊กอิน หรือ GUID ของสคริปต์ในไฟล์โค้ด/ฉาก/prefab/asset/text อื่นใน export ไม่แก้ไขไฟล์ต้นฉบับ ตัวเลือกนี้ยังไม่ใช่ผลทดสอบบน ARM64

### คอมไพล์โค้ดใน Unity โดยไม่เปิดฉากเกม

สร้างสำเนาใหม่จาก data-only project ที่ตรวจแล้ว โดยเพิ่ม source migration และ DLL ปลั๊กอินที่จำเป็น แต่ไม่รวม Windows WebView bridge, ปลั๊กอิน 32-bit หรือ system facades ไฟล์ `AssemblyInfo.cs` ที่มีเพียง `AssemblyVersion("0.0.0.0")` ก็ไม่คัดลอก เพราะ Unity สร้าง assembly version เดียวกันให้อยู่แล้ว:

```bash
.venv/bin/python -B tools/phase3/prepare_code_probe.py \
  --source-project "$WORK/assets-only" --export "$EXPORT" \
  --syntax-overlay "$WORK/compile-probe/source-overlay" --out "$WORK/code-import"
unshare -Urn sh -c 'ip link set lo up && exec "$@"' sh "$EDITOR" \
  -batchmode -nographics -quit -projectPath "$WORK/code-import" \
  -executeMethod Larry.Editor.AssetProbe.RunCodeImport \
  -larryCodePlan "$WORK/code-import/code-import-plan.json" \
  -larryCodeImportReport "$WORK/code-import-report.json" \
  -logFile "$WORK/code-import.log"
```

คำสั่งตรวจสอบ build scenes ว่างก่อนสร้างโปรเจกต์ รายงานตรวจรายการ source ใน Player assemblies, DLL output และยืนยันว่าไม่มีฉากเกมถูกโหลด หาก Editor log มี C# errors หรือ report ไม่ผ่าน ห้ามถือว่า standalone Roslyn เท่ากับ Unity compile ผลนี้ไม่ใช่ Play Mode

### ตรวจฉากครบชุดโดยไม่บันทึกฉากที่กู้คืน

หลัง code import ผ่าน ให้รัน scene audit บนสำเนาแยกเท่านั้น การตรวจนี้ตั้ง build index ให้ตรง manifest เดิม เปิดฉากทั้ง 51 แบบ additive ตรวจจำนวน GameObject และ missing MonoBehaviours แล้วปิดแต่ละฉากโดยทิ้งการเปลี่ยนแปลงในหน่วยความจำ:

กำหนด `SCENES` เป็น path แบบ absolute ของ `scenes.json` ที่สร้างจากเฟส 1 บนเครื่องนี้ รายงานนั้นไม่ได้อยู่ใน Git:

```bash
unshare -Urn sh -c 'ip link set lo up && exec "$@"' sh "$EDITOR" \
  -batchmode -nographics -quit -projectPath "$WORK/code-import" \
  -executeMethod Larry.Editor.AssetProbe.RunSceneAudit \
  -larryScenes "$SCENES" \
  -larrySceneAuditReport "$WORK/scene-audit.json" \
  -logFile "$WORK/scene-audit.log"
```

ผลที่ยืนยันบน Unity `6000.3.28f1`: ลำดับ build index ตรงกับ manifest **51/51**, ไม่มี missing scripts, และไม่มีฉากเกมค้างใน Editor หลังจบ ไฟล์ scene/prefab และ `.meta` ทั้ง **370 ไฟล์** ตรง byte-for-byte กับโปรเจกต์ assets-only ก่อนนำเข้าโค้ด การตรวจนี้รัน callback ที่ระบุ `ExecuteInEditMode` ได้ แต่ไม่ทดสอบการทำงานใน Play Mode หรือบน ARM64

### เริ่ม Play Mode จาก scene 0

หลังตรวจฉากครบชุดแล้ว ให้เปิดโปรเจกต์ทดลองที่นำเข้าแล้วจาก Linux desktop session ของผู้ใช้ปกติ (ไม่ใช้ `sudo`, `-batchmode` หรือ `-nographics`) คำสั่งนี้ใช้ `unshare` แยกเครือข่ายให้มีเฉพาะ loopback และ bind mount โฟลเดอร์ว่างทับ path ข้อมูลของโปรเจกต์ทดลอง (`DefaultCompany/template` เมื่อใช้ XDG config path ปกติ) เฉพาะใน namespace ของ Editor เพื่อให้เริ่มด้วย PlayerPrefs ว่างโดยไม่เขียนทับ prefs เดิม:

```bash
PREFS_PATH="$HOME/.config/unity3d/DefaultCompany/template"
mkdir -p -- "$PREFS_PATH"
TEST_PREFS="$(mktemp -d "$WORK/playmode-prefs.XXXXXX")"
unshare --map-current-user --net --mount --keep-caps --propagation private -- \
  sh -c 'ip link set lo up && mount --bind "$1" "$2" || exit 1
    shift 2
    exec setpriv --bounding-set=-all --inh-caps=-all --ambient-caps=-all -- "$@"' \
  sh "$TEST_PREFS" "$PREFS_PATH" "$EDITOR" \
  -projectPath "$WORK/code-import" \
  -executeMethod Larry.Editor.AssetProbe.OpenBuildIndexZero \
  -logFile "$TEST_PREFS.log"
```

วิธีนี้เปิด scene 0 (`sceneLoader`) ใน Editor; หลังตรวจว่าหน้าต่าง Editor โหลดและ license ปกติแล้ว ให้กด Play เองเพื่อเริ่มทดสอบ transition, input/state, ภาพและเสียงด้วยหน้าจอจริง ห้ามบันทึกฉากที่ถูกแก้ในหน่วยความจำ ไม่ใช้ `-nographics` เพื่ออ้างผลภาพ/เสียง หรือเปลี่ยนเส้นทาง auth/license เพื่อให้ผ่าน

ผลรอบแรกบน Unity `6000.3.28f1`: `sceneLoader` → `Startup` → `MainMenu` ไปได้เอง แต่คลิก Tutorial แล้วไม่เปลี่ยนฉาก พื้นหลังเมนูแสดงไม่ครบ และพบ `MissingMethodException` จาก Facebook SDK ที่เรียก Unity Web Player API เก่า ยังไม่สรุปว่า error นี้เป็นสาเหตุของปัญหาอินพุต และยังไม่ผ่าน G3
