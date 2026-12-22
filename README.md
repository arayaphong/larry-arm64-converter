# Larry ARM64 Converter

โครงการทดลองสร้างเครื่องมือสำหรับ **Leisure Suit Larry: Reloaded 1.50 (449)** โดยเฉพาะ เป้าหมายคือรับ XAPK ที่ผู้ใช้มีสิทธิ์ใช้งาน แล้วสร้าง APK `arm64-v8a` ที่เซ็นแล้วเพียงไฟล์เดียว ไม่ต้องแยกติดตั้ง OBB หรือดาวน์โหลดเนื้อหาเกมเพิ่ม

**สถานะ: เฟส 2 ผ่านแล้ว; เฟส 3 ยังดำเนินการ** Unity 6 คอมไพล์โค้ดและตรวจฉากครบ 51 ฉากโดยไม่พบสคริปต์ที่ขาด ใน Play Mode บน Linux ใช้เมาส์เข้า Tutorial เปลี่ยนหน้าคำแนะนำและเปิด Options ได้แล้ว แก้แถบดำบนเมนูหลักแล้ว ยังไม่มีตัวแปลงหรือ APK ARM64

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

### G2c: patch GameManager ตามคำขอ

เมื่อ G2b ผ่านแล้ว ให้ใช้ `GameManager.cs` ในรากโปรเจกต์ `EXPORT` ที่จะส่งต่อให้เฟส 3 โดยตรง ตัวอย่างนี้ใช้ผลรอบ A ตามขั้นตอนด้านบน หากรันใน sandbox ให้เปิดสิทธิ์เขียนเฉพาะไฟล์เดิมและตรวจผลจากภายนอกหลังจบคำสั่ง ห้ามย้ายไฟล์ไปทดสอบในโฟลเดอร์ชั่วคราวแล้วทิ้งผล

```bash
EXPORT="$PWD/.work/g2b-a-repaired/raw/ExportedProject"
.venv/bin/python -B tools/phase2/patch_game_manager.py \
  --input "$EXPORT/Assets/Scripts/Assembly-CSharp/GameManager.cs"
```

เก็บชุดส่งออกดิบและรอบ B ไว้เทียบกับผลก่อน G2c การตรวจ G2b ซ้ำหลังแก้ไฟล์รอบ A จะพบความต่างที่ตั้งใจไว้

ตัวสคริปต์ตรวจบรรทัด 86 และ 230 ก่อนกำหนดค่าเริ่มต้นของ `m_GamePurchased` เป็น `true` และแทน `b` ด้วย `true` ใน `LoadGamePurchase` แล้วเขียนทับไฟล์ที่ระบุโดยตรง ไม่สร้างไฟล์ใหม่ หากแก้บรรทัดหนึ่งแล้วจะปรับเฉพาะบรรทัดที่เหลือ แต่ถ้าแก้ทั้งคู่แล้วจะหยุดโดยไม่เขียนซ้ำ ไม่เปลี่ยนผลตรวจ G2b **การแก้นี้บังคับสถานะซื้อใน GameManager เป็นจริง** แต่ `LoadGamePurchase` ยังส่งค่า `b` เดิมให้ GameVariables จึงอาจมีสถานะไม่ตรงกัน การทำ patch สำเร็จไม่ใช่หลักฐานว่าการตรวจสิทธิ์หรือเกมทำงานถูกต้อง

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

### การเริ่มเกมทุกแพลตฟอร์มและใน Unity Editor

เมื่อสร้างสำเนาด้วย `--repair-syntax` ทั้ง Player และ Editor จะใช้สถานะปัจจุบันจาก `GameManager` ตอนตั้งค่าเริ่มต้นของ `GameVariables` โดยไม่อ่านสถานะซื้อจาก `PlayerPrefs` ในขั้นตอนนี้ หากเปิดเกมใหม่แบบออฟไลน์และมีข้อมูลซื้อเฉพาะใน `PlayerPrefs` เกมจะไม่กู้สิทธิ์จากข้อมูลนั้นตอนเริ่มเกม การตรวจสิทธิ์ระหว่างเล่นและการย้ายค่าของเกมเมื่อเวอร์ชันเปลี่ยนยังเหมือนเดิม

ตรวจการเริ่มเกมทั้งกรณีสถานะยังไม่ยืนยันและกรณียืนยันแล้ว โดยกำหนด `UNITY_ANDROID` และ `UNITY_STANDALONE_LINUX` แยกกัน และทดสอบซ้ำเมื่อกำหนด `UNITY_EDITOR` ร่วมด้วย ทุกกรณีต้องคงค่าเดิมใน `GameManager` และสะท้อนค่านั้นในตัวแปรเกม การทดสอบด้วยสัญลักษณ์คอมไพเลอร์ยังต้องตรวจซ้ำบนอุปกรณ์ Android จริง

ตรวจซ้ำโดยเปิด Linux Portable ด้วยโปรไฟล์ทดสอบใหม่ ปิดเพลงใน Options แล้วกลับเมนูและปิดเกม เปิดอีกครั้งด้วยโปรไฟล์เดิม ตรวจว่าเพลงยังปิดอยู่ คะแนนยังอยู่ และเข้า New Game ได้ การไม่มีข้อความ `Game purchased` ตอนเริ่มเกมไม่ได้ยืนยันว่ามีสิทธิ์เล่นเกมเต็ม

### การตัด Facebook และ Twitter ออกจากโปรเจกต์ที่สร้างใหม่

`--repair-syntax` ตัดสคริปต์เฉพาะบริการ 34 ไฟล์และ `IFacebook.dll` ออกจากชุดคอมไพล์ แก้โค้ดที่ใช้ร่วมกันเพื่อนำการเริ่ม SDK การล็อกอิน และการแชร์คะแนนออก รวมถึงตัด Windows bridge และ `UnishareSocketLib.dll` ที่อ้างถึงบริการเดิมโดยอัตโนมัติ หากต้องการวัด baseline ของโค้ดต้นฉบับโดยตัดเฉพาะ Windows bridge ให้ใช้ `--without-windows-bridge` โดยไม่ใส่ `--repair-syntax`

ขั้นเตรียม `code-import` ตัดปุ่มและหน้าต่างที่เกี่ยวข้องใน `Startup`, `MainMenu` และ `AchievementPanel` ลบทรัพยากรเฉพาะบริการ 15 รายการ และเก็บไอคอน Google ในภาพที่ใช้ร่วมกันโดยรักษา GUID และตำแหน่งเดิม ยังใช้การแจ้งคะแนนในเกมและการตรวจอินเทอร์เน็ตเดิมของ Google Play กับระบบซื้อสินค้า

ใช้ผล G2b และโปรเจกต์ `assets-only` เดิมได้ ให้สร้าง `compile-probe` และ `code-import` ในโฟลเดอร์ผลลัพธ์ใหม่ทั้งคู่ ขั้นตอนนี้ไม่แก้ XAPK หรือผลการตรวจต้นฉบับ หากพบ GUID ที่ลบไปหรือการเรียกบริการเดิมค้างอยู่ในสำเนาใหม่ ตัวตรวจจะหยุดก่อนนำเข้า

### การตัดหน้าร้านสั่งสินค้าจัดส่ง

ขั้น `code-import` ตัด prefab 6 ไฟล์ใน `Resources/storefrontprefabs` และไฟล์ `.meta` ที่เกี่ยวข้องออกจากโปรเจกต์ที่ใช้เล่นทุกแพลตฟอร์ม รายชื่อคีย์อยู่ใน `excludedResources` ของ `code-import-plan.json` ข้อมูลต้นทางและโปรเจกต์ `assets-only` ยังเก็บไว้ครบเพื่อตรวจเทียบ การเปลี่ยนแปลงนี้ไม่แตะร้านในเนื้อเรื่องหรือระบบซื้อเกม

หากรายการไฟล์หรือจำนวนช่องสคริปต์ว่างเปลี่ยน มีการผูกสคริปต์กลับเข้ามา หรือพบ GUID ที่ยังอ้างถึงไฟล์ที่ตัดออก ให้ตรวจการอ้างอิงก่อนสร้างโปรเจกต์ใหม่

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

คำสั่งตรวจสอบ build scenes ว่างก่อนสร้างโปรเจกต์ ตรวจสคริปต์ใน Player assemblies 504 ไฟล์ (ไฟล์ที่ย้ายมา 503 ไฟล์และ SceneNavigation.cs) ปลั๊กอิน 4 ไฟล์ ผลคอมไพล์ และยืนยันว่าไม่มีฉากเกมถูกโหลด หาก Editor log มี C# errors หรือ report ไม่ผ่าน ห้ามถือว่า standalone Roslyn เท่ากับ Unity compile ผลนี้ไม่ใช่ Play Mode

### ตรวจฉากครบชุดโดยไม่บันทึกฉากที่กู้คืน

ก่อนบิลด์ทุกครั้ง Unity จะเรียก [PlayerSplash.cs](tools/phase3/PlayerSplash.cs) ใน `Assets/Editor` เพื่อปิดหน้าจอ Unity ด้วย `PlayerSettings.SplashScreen.show = false` ทั้ง Linux และ Android ทุกโปรไฟล์ โดยคงฉากเปิดของเกมไว้ สคริปต์เฟส 3 ติดตั้งไฟล์นี้ในโปรเจกต์ที่สร้างใหม่ และ `prepare_player.py` ในเฟส 4 จะใส่ให้ด้วยเมื่อใช้โปรเจกต์ G3 รุ่นเก่า ต้องบิลด์ใหม่จึงจะเห็นผล

ตัวแปลงใช้ `icon.png` ขนาด 192 × 192 จาก XAPK รุ่น 1.50 (449) เป็นไอคอนตัวเปิดเกมโดยตรวจ SHA-256 ก่อนคัดลอกลงสำเนาโปรเจกต์ หากมี XAPK เพียงไฟล์เดียวที่รากของ repo จะเลือกไฟล์นั้นอัตโนมัติ หากเก็บไว้ที่อื่นให้ระบุ `--xapk "/path/to/game.xapk"` ในคำสั่ง `prepare_code_probe.py` หรือ `prepare_player.py` เมื่อใช้ G3 เก่า เฟส 4 ใช้ไอคอนที่ตรวจแล้วใน G3 ได้โดยตรง [LauncherIcon.cs](tools/phase3/LauncherIcon.cs) ตั้งไอคอนของ Unity Player และสร้าง adaptive icon ทั้งปกติและแบบกลมบน Android ไฟล์ภาพจะอยู่ในโปรเจกต์ที่สร้างในเครื่องเท่านั้น

หลัง code import ผ่าน ให้รัน scene audit บนสำเนาแยกเท่านั้น การตรวจนี้ตั้ง build index ให้ตรง manifest เดิม เปิดฉากทั้ง 51 แบบ additive ตรวจจำนวน GameObject และ missing MonoBehaviours แล้วปิดแต่ละฉากโดยทิ้งการเปลี่ยนแปลงในหน่วยความจำ:

ตรวจเพิ่มว่า `achievementDismissButtonReady` เป็นจริง เพื่อยืนยันว่าพรีแฟบแจ้งความสำเร็จไม่มีสคริปต์ขาดและปุ่มปิดยังผูกกับเมธอดเดิม

กำหนด `SCENES` เป็น path แบบ absolute ของ `scenes.json` ที่สร้างจากเฟส 1 บนเครื่องนี้ รายงานนั้นไม่ได้อยู่ใน Git:

```bash
unshare -Urn sh -c 'ip link set lo up && exec "$@"' sh "$EDITOR" \
  -batchmode -nographics -quit -projectPath "$WORK/code-import" \
  -executeMethod Larry.Editor.AssetProbe.RunSceneAudit \
  -larryScenes "$SCENES" \
  -larrySceneAuditReport "$WORK/scene-audit.json" \
  -logFile "$WORK/scene-audit.log"
```

ผลที่ยืนยันบน Unity `6000.3.28f1` ตรงกับ manifest **51/51 ฉาก** ไม่มี missing scripts และไม่มีฉากเกมค้างใน Editor หลังจบ ไฟล์ scene/prefab และ `.meta` ทั้ง **370 ไฟล์** ตรงกับสำเนาที่เตรียมไว้ก่อนเปิด Unity การเตรียมสำเนาปรับ `Startup`, `MainMenu` และ `AchievementPanel` เพื่อตัดระบบแชร์ และปรับ `Room170MuggersAlley` เพื่อเลื่อนการเปิดตัวนำทางของ NPC การตรวจฉากนี้รัน callback ที่ระบุ `ExecuteInEditMode` ได้

### ตรวจการเดินใน 27 ฉาก

Unity 6 อ่านข้อมูล NavMesh เดิมจาก Unity 4 ไม่ได้ เมื่อโหลดห้อง `SceneNavigation.cs` สร้างพื้นที่เดินจากพื้น 36 ชิ้นและสิ่งกีดขวาง 167 ชิ้นที่กระจายอยู่ใน 27 ฉาก รวมพื้นเอียง พื้นต่างระดับ และ MeshCollider ของห้องลับ โดยข้ามวัตถุสำหรับรับคลิกอย่างเดียว เมื่อออกจากฉากจะคืนทรัพยากรของห้องนั้น โค้ดนี้ใช้ร่วมกันใน Editor และทุกแพลตฟอร์ม

จุดเริ่มของเส้นทางเดินเข้าห้องบางจุดอยู่สูงหรือต่ำกว่าพื้น เช่น ทางเข้าตรอกข้างบาร์ต่ำกว่าพื้นประมาณ 3.43 หน่วย เกมปรับตำแหน่ง `m_WalkFromObject` ไปยังผิว NavMesh ภายในรัศมี 4 หน่วยก่อนสร้าง Larry ส่วน `NPCThug` จะเปิด NavMeshAgent ใน `Start` หลังมีพื้นและตั้งตำแหน่งแล้ว ตัวเตรียมสำเนาตรวจการเชื่อมโยงของฉากก่อนเปลี่ยน `m_Enabled` เพียงค่าเดียวใน `Room170MuggersAlley`

หลัง `RunSceneAudit` ให้ใช้สำเนาทดสอบเดิมที่มี build scenes ครบ 51 ฉาก คำสั่งนี้เปิดทีละฉากแบบ Single และทิ้งการปรับตำแหน่งในหน่วยความจำโดยไม่บันทึกฉาก

```bash
unshare -Urn sh -c 'ip link set lo up && exec "$@"' sh "$EDITOR" \
  -batchmode -nographics -quit -projectPath "$WORK/code-import" \
  -executeMethod Larry.Editor.NavigationAudit.Run \
  -larryNavigationReport "$WORK/navigation.tsv" -logFile "$WORK/navigation.log"
```

เกณฑ์ผ่านครอบคลุมจุดเกิด 125 จุด เส้นทางเดินเข้าฉากอัตโนมัติ 42 เส้น ทางลงรถ 5 จุด ทางไปประตูคาสิโน และทางเดินของ NPC ในตรอก ตัวตรวจแยกชั้นที่เกมย้ายตัวละครด้วยเหตุการณ์ตกหรือลงพื้นใน `Room160` และ `Room380` ออกจากเส้นทางเดินปกติ รายงานนี้ตรวจการหาเส้นทางใน Editor การรับคลิก เหตุการณ์เนื้อเรื่อง และการแสดงผลบน Android ต้องทดสอบในเกมแยกต่างหาก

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

เมื่อใช้ `--repair-syntax` ตัวแปลงจะตรวจว่า `UIManager.PollMouseAndTouchpad` ในโค้ดจาก Android อ่านเฉพาะการสัมผัส ทั้ง Player และ Editor จะเลือกอินพุตสำหรับ `AUTO_TOUCHPAD` ด้วยกฎเดียวกัน โดยคงโหมดที่กำหนดเองไว้

- ถ้ารองรับทั้งสองอย่าง ให้ใช้จอสัมผัสบนอุปกรณ์พกพาและเมาส์บนเดสก์ท็อป เพราะ Unity อาจรายงานว่ารองรับการสัมผัสแม้เครื่องไม่มีจอสัมผัส
- ถ้ารองรับการสัมผัสอย่างเดียว ให้ใช้จอสัมผัส ถ้าไม่รองรับการสัมผัส ให้ใช้เมาส์
- การเปิดและอ่านคีย์บอร์ดบนจอใช้ `TouchScreenKeyboard.isSupported` เหมือนกัน

สำเนาที่สร้างก่อนแก้ต้องสร้าง overlay และนำเข้าโค้ดใหม่

ตรวจปุ่มใน Play Mode ด้วยเมาส์จาก `sceneLoader` บน Unity `6000.3.28f1` ดังนี้

1. รอให้ผ่าน `Startup` ถึง `MainMenu` ตรวจว่าไม่มีปุ่ม Facebook หรือ Twitter และปุ่ม Google ยังอยู่ คลิก Tutorial หนึ่งครั้ง ตรวจว่า log มี `Click Tutorial` และฉากเปลี่ยนเป็น `Tutorial`
2. คลิกลูกศรถัดไปแล้วคลิกย้อนกลับ ตรวจว่าหน้าคำแนะนำเปลี่ยนและกลับมาหน้าแรกได้
3. กด Esc แล้วเลือก Yes เพื่อกลับเมนู คลิก Options ตรวจ `Click Options` และหน้าตั้งค่า กด Resume แล้วเข้า Tutorial ซ้ำ

รอบทดสอบ Linux หลังถอดระบบแชร์ผ่านทั้งสามข้อ ไม่พบการเรียก `FB.Init` หรือ `MissingMethodException` เดิมในบันทึก Play Mode ตรวจปุ่มปิดหน้าความสำเร็จจากการผูกเมธอดในพรีแฟบ ยังไม่ได้เล่นจนปลดล็อกความสำเร็จจริง เฟสนี้ยังไม่ผ่าน G3 ยังต้องทดสอบเสียงและเล่นต่อถึงหน้าบาร์ ส่วนอินพุตบน Android ยังไม่ได้ทดสอบ

### การจัดการ Mesh ของสไปรต์และข้อความ

กฎ `--repair-syntax` สำหรับ `SpriteRoot` และ `SpriteText` ให้ `Awake` ปลด `MeshFilter.sharedMesh` เดิมโดยไม่เก็บไว้ทำลายใน `Start` เพราะวัตถุอื่นอาจใช้ Mesh นั้นร่วมกัน ส่วน `Delete` ยังคงคืน Mesh ที่สร้างระหว่างเล่นตามเดิม หากมีผลลัพธ์จากก่อนแก้ ให้สร้าง `source-overlay` และสำเนา `code-import` ใหม่ตามขั้นตอนข้างต้น

ทดสอบซ้ำตามสามขั้นตอนข้างต้นแล้วหยุด Play Mode ตรวจบันทึกตั้งแต่เริ่มจนปิด Editor รอบทดสอบบน Linux พบ `Destroying assets is not permitted` ลดจาก 110 ครั้ง (`SpriteRoot` 78 ครั้ง และ `SpriteText` 32 ครั้ง) เหลือ 0 ครั้ง โดยลำดับการโหลดฉากและปุ่มที่กดตรงกับรอบก่อนแก้

### ทดสอบพื้นหลัง MainMenu และการเปิด Play Mode ซ้ำ

สร้างสำเนา `code-import` ใหม่ด้วย `prepare_code_probe.py` จาก `assets-only` ที่นำเข้าแล้ว ตัวเตรียมโปรเจกต์ใช้เชเดอร์ที่มากับ Unity 6000.3.28f1 เฉพาะวัสดุเมนู 4 ตัว โดยเลือก `Unlit/Texture` สำหรับท้องฟ้าและ `Legacy Shaders/Particles/Alpha Blended` สำหรับกรอบ เมฆ และเส้นขอบฟ้า อ้างอิงด้วย ID ของ Unity เพื่อหลีกเลี่ยงเชเดอร์ชื่อเดียวกันที่ตัวส่งออกสร้างเป็นวัตถุทึบแสง เปิดอ่านช่อง alpha ของภาพกรอบและโลโก้เดิม โดยไม่แก้ไฟล์ PNG หรือเชเดอร์ที่ใช้ร่วมกับฉากอื่น

ขั้นตอนนี้ตรวจและคืนแท็ก `MenuObject`, `UIManager`, `PlayerWalkArea`, `WalkTransition`, `Larry` และ `Backdrop` จากรายการเดิมลงในรายการแท็กว่างของโปรเจกต์ทดลอง เพื่อให้การค้นหา UIManager ใน Startup ทำงานเมื่อกด Play ซ้ำ

ใน Editor เดียวกันให้เริ่มจาก sceneLoader เข้า Tutorial แล้วกลับ MainMenu จากนั้นหยุดและกด Play อีกครั้ง ตรวจว่าทั้งสองรอบเห็นกรอบ ดวงจันทร์ ท้องฟ้า และเส้นขอบฟ้าครบโดยไม่มีแถบดำบัง และเปิด Options แล้วกลับเมนูได้ รอบทดสอบ Linux ผ่าน ไม่พบข้อผิดพลาดเรื่องแท็กในรอบสุดท้าย

### ตรวจ Shader ทั้งโปรเจกต์

เมื่อสร้างสำเนาใหม่ด้วย `prepare_code_probe.py` ให้ดูหัวข้อ `shaderRepair` ใน `code-import-plan.json` รายงานนับ Material หลังแก้จุดเฉพาะในเมนู หน้าเลือกอายุ Credits และบาร์แล้ว จากนั้น `shader_repair.py` จะแก้ส่วนที่เหลือโดยตรวจ GUID และประเภท Shader ในสำเนาชั่วคราว

- ในชุดข้อมูลปัจจุบันมี 509 Material และ Shader ที่ส่งออก 16 ตัว พบตัวแทนแบบ Lambert 10 ตัว โดย 6 ตัวใช้ Shader ในตัวของ Unity 6000.3.28f1 ได้ ตัวเตรียมจะตรวจการอ้างอิงก่อนนำไฟล์ตัวแทนเหล่านี้ออกจากสำเนา และปรับการค้นหา Shader ตอนเล่นใน `MaterialTintAnim` ให้ตรงกัน
- อีก 4 ตัวใช้ไฟล์ `Scroll.cginc`, `Arc.cginc` และ `Glow.cginc` เพื่อคืนการเลื่อน UV สองชั้น แสงและการเคลื่อนไหวของกระแสไฟฟ้า โดยคง GUID และ Properties เดิมไว้ สำหรับ `Glass` ตรวจว่าใช้กับ `NavMeshTesting` และช่อง cubemap ว่างก่อนตัดรอบวาดภาพสะท้อนที่ทำให้จุดเกิดตัวละครสว่างเกินจริง
- เมื่อ Material ใช้ความโปร่งใส ให้เปิดการอ่าน Alpha เฉพาะ PNG ที่มีพิกเซลโปร่งใสจริง ตรวจขอบตัวละคร โน้ตดนตรี ควัน น้ำ และไฟในฉาก พร้อมตรวจการเปลี่ยนภาพหลายเฟรม การเรนเดอร์กล้องใน Editor อาจเห็นจุดเกิดตัวละครก่อนสคริปต์ลบออก หรือเห็นฉากดำใน Startup ก่อนสคริปต์ใส่ภาพ
- ทดสอบกฎด้วย `PYTHONPATH=tools/phase1:tools/phase2 .venv/bin/python -m unittest discover -s tools/phase3` และตรวจผลที่แสดงจริงแยกจากผลคอมไพล์ เก็บภาพทดสอบและรายงานไว้ใน `.work/` เท่านั้น

### ตรวจภาพพื้นหลังหน้า Credits

`prepare_code_probe.py` แก้วัสดุของหน้า Credits ในสำเนา `code-import` ด้วยวิธีเดียวกับเมนูหลัก โดยให้ `CreditsBackground` ใช้ `Unlit/Texture` และให้ `CreditsAlpha`, `CreditsAlpha2` และ `CreditsWindowBlink` ใช้ `Legacy Shaders/Particles/Alpha Blended` เพื่อให้มองเห็นท้องฟ้าผ่านส่วนโปร่งใสของเมฆ อาคาร และไฟหน้าต่าง การแก้ส่วนนี้คงไฟล์ภาพ ตำแหน่ง UV ลำดับการเคลื่อนไหว และไฟล์ฉากเดิมไว้

1. เปิด Play Mode จาก sceneLoader เลือก Credits แล้วตรวจว่ามองเห็นดวงจันทร์ เมฆ และแนวอาคาร ไฟสีส้มควรอยู่ในช่องหน้าต่างโดยไม่มีแผ่นสีทึบบังฉาก
2. รอให้โลโก้เลื่อนพ้นจอ ตรวจว่ารายชื่ออ่านได้ตลอดการเลื่อน เมื่อจบแล้วเกมต้องกลับ MainMenu เอง
3. เปิด Credits ซ้ำแล้วกด Esc ตรวจว่าเกมกลับเมนูได้และบันทึก Play Mode ไม่มีข้อผิดพลาดเกี่ยวกับเชเดอร์หรือการโหลดฉาก

### ตรวจเสียงใน Play Mode และการออกจาก Tutorial

เลือกอุปกรณ์เสียงที่ทำงานได้ก่อนเริ่ม Editor หากพบ `FMOD failed to initialize any audio devices` ให้แก้เอาต์พุตก่อนสรุปผล บนเครื่อง Linux ที่ไม่มีการ์ดเสียง ใช้ PulseAudio null sink แยกและวัดสัญญาณ PCM จาก monitor ของ sink นั้นได้ ตรวจเวลาควบคู่กับสถานะ AudioSource และ AudioListener แยกผลการถอดรหัสไฟล์ออกจากผลเล่นเสียงในเกม

1. เริ่มจาก sceneLoader เปิด Options ปิด Music รอให้เสียงกดปุ่มจบ ตรวจว่าช่วงเงียบไม่มีเพลงและเมื่อกดปุ่มอื่นยังมีเสียงเอฟเฟกต์ เปิด Music คืน เลื่อน Volume ลงต่ำสุด ผ่านกึ่งกลาง แล้วกลับค่าสูงสุด ตรวจว่าเสียงเงียบและกลับมาได้
2. เข้า Tutorial ด้วย Voice Only และ Voice & Subtitles ตรวจว่ามีเสียงพูด กด Esc ขณะบรรยาย เลือก No แล้วฟังว่าเล่นต่อจากตำแหน่งที่พักไว้ได้ เปลี่ยนเป็น Subtitles Only ตรวจว่ามีข้อความและเสียงบรรยากาศโดยไม่มีเสียงพูด ลอง Esc → No แล้ว Esc → Yes ให้กลับเมนู กฎย้ายโค้ดใน `LegacySyntax.cs` ตรวจว่ามีตัวเล่นเสียงก่อนพัก เล่นต่อ หรือลดเสียงระหว่างออกจากฉาก เพราะโหมดนี้ไม่สร้างตัวเล่นเสียงบรรยาย
3. เลือก New Game ทดสอบผ่านขั้นตอนตรวจอายุจริง ตรวจฉากที่โหลดตามลำดับ และยืนยันภาพ อินพุต และเสียงบริเวณหน้าบาร์แยกจาก Tutorial

### ตรวจ New Game ถึงหน้าบาร์ Lefty’s

`LegacySyntax.cs` ใช้ `ResetPath()` ใน `PlayerController.CancelInteraction` เพื่อยกเลิกเส้นทางเดิม เมื่อสั่งเดินใหม่ทั้งจากการคลิกและจากสคริปต์ จะตรวจว่า NavMeshAgent อยู่บนพื้นและรับปลายทางได้ก่อนปลด `isStopped` และเปลี่ยนสถานะเป็นเดิน ให้ทดสอบซ้ำหลัง Larry หันไปโต้ตอบกับสิ่งของแล้วปิดหน้าต่างด้วย

1. เริ่มที่ sceneLoader เลือก Voice & Subtitles แล้วกด New ผ่านการตรวจอายุตามปกติ ตรวจว่า Editor โหลด `Assets/Scenes/Room100BarExterior.unity` แท็กซี่ขับมาส่ง Larry แล้วขับออกไป ตรวจเสียงประตูรถ บทพูดผู้บรรยายและ Larry เทียบกับคำบรรยาย
2. ตรวจป้ายไฟ พื้นหลัง เศษกระดาษและขอบตัวละคร วัสดุที่แก้ใน `prepare_code_probe.py` ใช้เชเดอร์ของ Unity ตามรายการที่กำหนดไว้ ภาพ Larry ในท่ายืน เดิน นั่งเก้าอี้บาร์ และตอบสนองต่อสุนัขใช้ Unlit/Transparent เพื่อแสดงสีจากภาพเดิม
3. หลังบทพูดจบ ใช้รูปตาคลิกดาวบนทางเท้าแล้วตรวจเสียงตอบกลับ ใช้ล้อเมาส์เปลี่ยนเป็นรูปขา คลิกทางเท้าคนละด้าน รอเหตุการณ์สุนัข กด Resume แล้วลองเดินไปหน้าประตูอีกครั้ง ตรวจว่าตำแหน่งเปลี่ยนจริงและไม่มีข้อผิดพลาด NavMesh ในบันทึก

### ทดสอบ Restart และเซฟในเครื่อง

ใช้โปรไฟล์ทดสอบแยกจากเซฟผู้เล่นและปิดเครือข่าย เริ่ม Play Mode จากฉาก 0 ตามขั้นตอนข้างต้น

1. เริ่ม New Game แล้วเดินไปจุดสังเกตหน้าบาร์ บันทึกตำแหน่ง เงิน และรายการของ เลือก Save แล้วตั้งชื่อใหม่
2. กด Restart ตรวจว่า Larry กลับจุดเริ่ม จากนั้นออกไปเมนูหลักและโหลดเซฟ ตรวจว่ากลับไปยังตำแหน่งที่บันทึกพร้อมเงินและของเดิม
3. เปิดเกมใหม่ด้วยข้อมูลทดสอบเดิม โหลดอีกครั้ง เดินไปอีกจุดแล้วบันทึกช่องที่สอง เปิด Load ทันที ภาพย่อทั้งสองช่องต้องแสดงโดยไม่ต้องปิดเมนูแล้วเปิดใหม่
4. เปลี่ยนตำแหน่งแล้วเซฟทับช่องที่สอง ตรวจว่ารูปเปลี่ยนโดยจำนวนช่องไม่เพิ่ม เดินไปจุดอื่นก่อนโหลดเพื่อตรวจว่าคืนตำแหน่งล่าสุด
5. ตรวจจำนวน GameManager, UIManager, AudioManager และ InventoryManager หลังเปลี่ยนฉากแต่ละครั้ง ต้องไม่มีตัวซ้อน กลับเมนูหลักแล้วทดสอบลูกศรใน Tutorial

กฎแปลง `SaveWithImage` ใช้ขนาดของ RenderTexture และอัปโหลดภาพก่อนส่งให้ปุ่มและรายการเซฟ ส่วน `code-import` ย้าย Mesh สามไฟล์ที่ชื่อชนกันพร้อม `.meta` เพื่อรักษา GUID เดิม ดูรายการใน `renamedMeshes` ของ `code-import-plan.json`

### ทดสอบคุยกับ Lefty และตรวจของในกระเป๋า

`SceneNavigation.cs` ใช้พื้น WalkArea ของ `Room110BarInterior` กับกล่องกั้นเคาน์เตอร์ เก้าอี้ด้านข้าง ผนังสองด้าน และตู้เกมที่อยู่ใต้ NavigationStatics ของห้องนี้ แยกจากทางเดินหน้าบาร์ เมื่อเปิดเมนูที่เลื่อนเข้ามาหลังหยุดเวลา `UIManager.Update` เรียก `Physics.SyncTransforms()` ก่อนส่งอินพุตเพื่อให้ตำแหน่งที่กดได้ตรงกับปุ่มที่แสดง กฎนี้อยู่ใน `LegacySyntax.cs` และใช้เมื่อ `Time.timeScale` เป็นศูนย์

1. ใช้รูปขาคลิกประตูหน้า Lefty’s ตรวจการเปลี่ยนจาก Room100BarExterior ไป Room110BarInterior ลองใช้รูปคำพูดกับ Lefty ตอนยืน เกมควรบอกให้นั่งก่อน
2. ใช้รูปมือคลิกเก้าอี้ว่างกลางเคาน์เตอร์ รอให้บทพูดลูกค้าจบแล้วใช้รูปคำพูดกับ Lefty ตรวจเสียงตอบและเมนูเครื่องดื่ม คลิก Whiskey ในเกม ตรวจว่า log ระบุ 7_WhiskeyButton จากนั้นกด Resume เมื่อได้รับ 100 คะแนน
3. รอให้เสิร์ฟและบรรยายจบ เลื่อนเมาส์ขึ้นขอบบนแล้วกดรูปกระเป๋า ต้องมี Wallet, BreathSpray และ Whiskey เลือกลูกศรแล้วคลิกแก้ว ตรวจว่าเคอร์เซอร์ถือแก้ว จากนั้นกด OK
4. ใช้รูปขาคลิกพื้นเพื่อลุก เดินออกทางขอบล่างของฉาก แล้วกลับเข้าบาร์อีกครั้ง เปิดกระเป๋า ตรวจว่ามีวิสกี้หนึ่งแก้วและใช้รูปตาดูคำบรรยายได้ การทดสอบนี้ตรวจการเปลี่ยนห้องภายในการเล่นครั้งเดียว การบันทึกและโหลดเกมต้องทดสอบแยก

## เฟส 4a สร้าง APK ทดลองสำหรับ ARM64

รุ่นทดลองใช้ฉาก 0–7 ตามลำดับเดิม รวม Credits และ GameSceneList ที่เมนูอ้างถึง สิ้นสุดที่หน้าบาร์ เมื่อขอเปลี่ยนไปฉากนอกชุดผ่าน GameManager.LoadScene ให้กลับเมนู เครื่องมือเตรียมสำเนาใช้ร่วมกับ Player ทุกแพลตฟอร์ม ตรวจว่าโหลดฉากที่ฝังไว้ได้ก่อนเรียกตัวดาวน์โหลด OBB และรองรับกรณีไม่มีปลั๊กอิน Java สำหรับบริการ Google เดิม ไม่บันทึกสถานะติดตั้งหรือให้สิทธิ์ซื้อจากการพบฉาก

ในสำเนา Player เครื่องมือจะตัด GUILayer และคอมโพเนนต์อนุภาคแบบเก่าที่ Unity 6 โหลดไม่ได้ หลังตรวจชนิด จำนวน และการอ้างอิงแล้ว เฉพาะการบิลด์ทดลองให้ติดตั้ง TrialBuild.cs ใน Assets/Editor ของสำเนานี้ เพื่อกรองสิทธิ์อินเทอร์เน็ตและตำแหน่งออกก่อน Gradle รวม manifest ยังคงสิทธิ์อ่านสถานะเครือข่ายสำหรับตรวจการเชื่อมต่อ

ใช้ Linux, JDK 17, Unity 6000.3.28f1 พร้อม AndroidPlayer และ Python ตามเฟส 1 ตั้งตัวแปรเป็น absolute path โดยให้ `G3` เป็นโปรเจกต์สะอาดที่มี code-import-plan.json และไม่มี Library, `SCENES` เป็น JSON ลำดับ 51 ฉาก, `CATALOG` เป็น resource-keys.jsonl จาก G2b, `WARM_GRADLE` เป็น Gradle user home ที่ผ่านการบิลด์ template แล้ว ใช้สำเนา cache ส่วนตัวแยกจากงานอื่น

```bash
set -euo pipefail
umask 077
mkdir -p .work
D=$(mktemp -d "$PWD/.work/g4a.XXXXXXXX")
E="$HOME/Unity/Hub/Editor/6000.3.28f1/Editor/Unity"
A="${E%/*}/Data/PlaybackEngines/AndroidPlayer"
export JAVA_HOME="$A/OpenJDK" GRADLE_USER_HOME="$D/gradle-home"
export PATH="$JAVA_HOME/bin:$PATH"
mkdir -p "$GRADLE_USER_HOME/init.d"
cp -a "$WARM_GRADLE/caches" "$GRADLE_USER_HOME/"
cp tools/phase4/unsigned.gradle "$GRADLE_USER_HOME/init.d/"
python3 tools/phase4/prepare_player.py "$G3" "$D/project" --trial
cp tools/phase4/TrialBuild.cs "$D/project/Assets/Editor/"
run_trial_editor() {
  unshare -Urn sh -c 'ip link set lo up && exec "$@"' sh "$E" -batchmode -nographics -quit \
    -projectPath "$D/project" -buildTarget Android "$@"
}
run_trial_editor -executeMethod Larry.Editor.AssetProbe.RunSceneAudit \
  -larryScenes "$SCENES" -larrySceneAuditReport "$D/scenes.json" -logFile "$D/audit.log"
run_trial_editor -executeMethod Larry.Editor.TrialBuild.Android -logFile "$D/build.log"
```

ตรวจ BuildReport ใน build.log ก่อนลงนาม ต้องได้ Succeeded และ errors=0 ใช้ unsigned.gradle เฉพาะในโฟลเดอร์ Gradle ที่แยกไว้ข้างต้นเพราะจะปิดการเซ็น release อัตโนมัติของ Unity และใช้ cache แบบออฟไลน์

### ลายเซ็นเฉพาะการทดลอง

`sign_once.sh` ใช้กุญแจครั้งเดียวใน tmpfs แยกจาก Unity ลบกุญแจเมื่อจบ เก็บเฉพาะ SHA-256 ของใบรับรองไว้ข้าง APK การเปลี่ยนกุญแจทำให้ติดตั้งทับแอป ID เดียวกันไม่ได้ การถอนแอปจะลบเซฟในเครื่อง ควรสำรองเซฟก่อนถอน รุ่นที่ต้องการอัปเดตทับให้ใช้กุญแจถาวรตามแผนข้อ 4.1 ตั้งแต่ครั้งแรกและข้าม sign_once.sh

```bash
APK="$D/Larry-ARM64-4a.apk"
bash tools/phase4/sign_once.sh "$A" "$D/trial-unsigned.apk" "$APK"
.venv/bin/python tools/phase4/verify_trial.py "$APK" "$A" "$SCENES" "$CATALOG" \
  "$D/project/code-import-plan.json" --cert-sha256 "$(cat "$APK.cert-sha256")"
.venv/bin/python -B -m unittest discover -s tools/phase4
```

การตรวจ APK อ่าน BuildSettings และ ResourceManager จากข้อมูลที่แพ็กจริง ตรวจลายเซ็น manifest, ABI, dependency และ alignment ทั้ง ZIP และ ELF การผ่าน G4a ยังต้องทดสอบ template และเกมบน ARM64 จริงตามแผนข้อ 4.3 เปิดโหมดเครื่องบินก่อนเปิดครั้งแรก ตรวจเมนู การเปลี่ยนหน้า Tutorial เสียง การพักและกลับเข้าเกม รวมถึง New Game จนถึงหน้าบาร์

### ชุดทดลองเข้าผับ (ฉาก 0–8)

ใช้โปรเจกต์ที่เตรียมด้วย `--trial` ตามวิธีข้างต้นและผ่าน RunSceneAudit แล้ว ชุดนี้เพิ่ม Room110BarInterior ต่อท้าย 8 ฉากแรก ใช้ชื่อ Larry ARM64 Bar และ ID `local.larry.reloaded.arm64.bar` เพื่อให้ติดตั้งข้าง G4a ได้แม้ใช้กุญแจทดลองคนละตัว เซฟและการตั้งค่าจะเริ่มใหม่เฉพาะในแอปนี้

```bash
run_trial_editor -executeMethod Larry.Editor.TrialBuild.Bar -logFile "$D/bar.log"
grep -q '^Bar Succeeded errors=0 ' "$D/bar.log"
APK="$D/Larry-ARM64-Bar-1.50-449.apk"
bash tools/phase4/sign_once.sh "$A" "$D/bar-unsigned.apk" "$APK"
.venv/bin/python tools/phase4/verify_trial.py "$APK" "$A" "$SCENES" "$CATALOG" \
  "$D/project/code-import-plan.json" --bar --cert-sha256 "$(cat "$APK.cert-sha256")"
```

ตัวเลือก `--bar` ตรวจ ID และลำดับ 9 ฉาก อ่านการอ้างอิงสคริปต์ เสียง วัสดุ และ shader จากฉากหน้าผับและในผับ ตรวจชื่อปลายทางในข้อมูลสคริปต์ประตูที่เปิดใช้งานทั้งสองทิศทาง ผลนี้ยังยืนยันการเดินจริงไม่ได้

บนมือถือให้ติดตั้งแยก เปิดโหมดเครื่องบินก่อนเปิดแอปครั้งแรก ทดสอบเลื่อนหน้า Tutorial และกลับเมนู แล้วเล่น New Game จนถึงหน้าผับ ใช้รูปขาแตะประตู เมื่อเข้าผับให้ลองใช้รูปมือแตะเก้าอี้เพื่อคุยกับ Lefty ตรวจเสียง ลองสลับแอปแล้วกลับมา และเดินออกทางด้านล่างกลับหน้าผับ ฉากถัดไป เช่น โถงทางเดินและเครื่องสล็อต ยังอยู่นอกชุดนี้

### Android ARM64 Full สำหรับทดสอบทั้ง 51 ฉาก

รุ่นนี้ใช้รหัสแอป `local.larry.reloaded.arm64.full` จึงติดตั้งคู่กับ Trial และ Bar ได้ เซฟของทั้งสามแอปแยกกัน เก็บแอปเดิมไว้หากยังต้องใช้เซฟเดิม การบิลด์ครบทุกฉากยังต้องตรวจการเล่นจริงตาม G4b และ G5

ใช้ตัวแปร ฟังก์ชัน `run_trial_editor` และ Gradle แบบออฟไลน์ตามขั้นตอนข้างบน เริ่มในโฟลเดอร์งานใหม่ที่ไม่มี `project` และเตรียมจาก G3 โดยละ `--trial` เพื่อใช้การเปลี่ยนฉากแบบปกติ ตัวอย่างนี้ใช้ลายเซ็นครั้งเดียวสำหรับทดสอบ เมื่อต้องการอัปเดตทับในอนาคตให้ใช้กุญแจถาวรตามข้อ 4.1 ตั้งแต่การติดตั้งครั้งแรก

```bash
python3 tools/phase4/prepare_player.py "$G3" "$D/project"
cp tools/phase4/TrialBuild.cs "$D/project/Assets/Editor/"
run_trial_editor -executeMethod Larry.Editor.AssetProbe.RunSceneAudit \
  -larryScenes "$SCENES" -larrySceneAuditReport "$D/scenes.json" -logFile "$D/audit.log"
run_trial_editor -executeMethod Larry.Editor.TrialBuild.Full -logFile "$D/full.log"
grep -q '^Full Succeeded errors=0 ' "$D/full.log" || exit 1
APK="$D/Larry-ARM64-Full-1.50-449.apk"
bash tools/phase4/sign_once.sh "$A" "$D/full-unsigned.apk" "$APK"
.venv/bin/python tools/phase4/verify_trial.py "$APK" "$A" "$SCENES" "$CATALOG" \
  "$D/project/code-import-plan.json" --full --cert-sha256 "$(cat "$APK.cert-sha256")"
```

ตัวตรวจอ่านลำดับฉากจาก APK เทียบกับต้นทาง ตรวจสคริปต์ วัสดุและ shader ของ MeshRenderer และคลิปที่ผูกกับ AudioSource ในแต่ละฉาก รวมถึงทรัพยากรที่โหลดตามชื่อ การตรวจนี้ยังยืนยันผลการเล่น เสียงที่ได้ยิน และการเปลี่ยนฉากตามเหตุการณ์บนมือถือไม่ได้
