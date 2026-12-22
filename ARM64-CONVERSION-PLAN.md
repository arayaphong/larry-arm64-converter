# แผนพัฒนาเครื่องมือแปลง Leisure Suit Larry: Reloaded 1.50 จาก XAPK เป็น APK ARM64

สถานะ 21 ธันวาคม 2026 · **ผ่าน G1 ยังไม่มีตัวแปลงหรือ APK รุ่นใหม่** · เครื่องพัฒนาอ้างอิง Linux x86_64

**เป้าหมาย:** หลังเตรียมเครื่องมือและสิทธิ์ใช้งานบนเครื่องพัฒนาครั้งแรก ผู้ใช้ระบุ XAPK ต้นฉบับเพียงไฟล์เดียว สั่งครั้งเดียว ได้ APK ที่เซ็นแล้ว ติดตั้งบน Android ARM64 และเล่นเนื้อหาในเครื่องได้โดยไม่ต้องวาง OBB หรือดาวน์โหลดข้อมูลเกมเพิ่ม

```bash
# ตัวอย่างสัญญาการใช้งานเมื่อพัฒนาเสร็จ ไม่ใช่คำสั่งที่รันได้ในตอนนี้
# เรียกจากรากโปรเจกต์
./convert.sh 'Leisure+Suit+Larry_+Reloaded+-_1.50_APKPure.xapk'
```

ผลสำเร็จ: `output/LeisureSuitLarry-1.50-arm64.apk` เพียงไฟล์เดียวใน `output/` รายงานและไฟล์ชั่วคราวอยู่คนละที่ ไม่ติดตั้งลงมือถือเอง

**จุดเริ่มงานรอบถัดไป:** อ่านผล G1 ใน [handoff.md](handoff.md) แล้วทำ 2.1–2.3 ก่อนติดตั้ง Android Build Support หรือเขียนตัวสั่งงาน เป้าหมายคืออ่านค่าจริงของสคริปต์และตามการเชื่อมโยงไปถึงวัตถุปลายทางได้ ไม่ใช่แค่หา DLL เจอ

## 0. ข้อตกลงและวิธีอ่านแผน

- **ยืนยันแล้ว** = อ่านจากไฟล์ที่มีอยู่หรือเห็นจากการทดสอบเดิม ระบุขอบเขตเสมอ **ข้อกำหนด** = สภาพที่ต้องการให้เกิด **ต้องทดลอง** = งานที่ต้องมีหลักฐานก่อนสรุป ห้ามกรอกว่า PASS จากการคาดเดา
- เป้าหมายเฉพาะ package `com.replay.LeisureSuitLarry` รุ่น `1.50` รหัส `449` ตามลายนิ้วมือในข้อ 1.1 ไม่รองรับ XAPK ทั่วไป ไม่แก้ไฟล์ต้นฉบับ ไม่อาศัย APK แยกหรือโฟลเดอร์ที่แตกไว้ก่อน
- ออกแบบเป็น **สร้างเกมด้วย Unity Player รุ่นใหม่จากข้อมูลที่กู้ได้** ไม่ใช่เปลี่ยนชื่อ ABI, ย้าย `libunity.so` ข้ามรุ่น, บรรจุเครื่องจำลอง 32 บิต หรือคัดลอก OBB เข้า APK แล้วหวังว่า Player ใหม่อ่านข้อมูล Unity 4 ได้
- เป้าหมายทดสอบหลัก Android 15/16 (API 35/36) บนอุปกรณ์ `arm64-v8a` จริง รวมสภาพแวดล้อม page size 16 KB กำหนด `minSdk=31`, `targetSdk=36` เป็นค่าเริ่มต้นของโครงการ ไม่ใช่หลักฐานว่าผ่าน Android 12–14 แล้ว ทดสอบเพิ่มก่อนประกาศรองรับรุ่นอื่น
- ใช้ application ID ใหม่ที่เสนอ `local.larry.reloaded.arm64` ให้ติดตั้งคู่ของเดิมได้ ตั้งชื่อแสดงผลให้แยกออก ไม่อัปเดตทับของเดิม ไม่ย้ายเซฟเก่าอัตโนมัติ ไม่ใช้ลายเซ็นของผู้พัฒนาเดิม
- เตรียม Unity ที่เปิดใช้งานถูกต้อง เครื่องมือที่ล็อกรุ่น และกุญแจเซ็นของผู้ใช้ครั้งเดียว ไม่ขอให้ผู้ใช้เปิด Editor หรือคลิกเลือกไฟล์ระหว่างแปลง เครื่องที่เพิ่งติดตั้งอาจต้องใช้อินเทอร์เน็ตสำหรับเครื่องมือ/สิทธิ์ Unity/แพ็กเกจ ไม่ใช่เพื่อดาวน์โหลดเนื้อหาเกม
- ใช้เฉพาะข้อมูลที่ผู้ใช้มีสิทธิ์ใช้งานและดัดแปลงในเครื่อง ไม่เผยแพร่เกม โค้ดที่กู้ได้ ทรัพยากรหรือกุญแจ ไม่สร้างผลตรวจสิทธิ์ปลอม ไม่ปลดล็อกของซื้อ ไม่ข้ามการตรวจอายุหรือสิทธิ์ หากเส้นทางหลักต้องใช้สิทธิ์ออนไลน์ที่ไม่สามารถยืนยันได้ ให้รายงานเป็นตัวบล็อก ไม่เรียกเวอร์ชันลดความสามารถว่างานสำเร็จ
- งานวิจัยทำมือได้ แต่ผลที่จำเป็นต้องแปลงเป็นกฎทำซ้ำได้ทั้งหมด ห้ามมีขั้นตอนสุดท้ายประเภท “เปิด Editor แล้วแก้ตามความเหมาะสม” การสร้างซ้ำหมายถึงเนื้อหา พฤติกรรม และตัวตนผู้เซ็นตรงกัน ไม่บังคับ APK เหมือนกันทุกไบต์

### ลำดับและจุดตัดสินใจ

| เฟส | สิ่งที่ต้องตอบ | หลักฐานที่อนุญาตให้ไปต่อ |
|---|---|---|
| 1 ข้อมูลต้นฉบับ | มีข้อมูลอะไร ต้องเก็บอะไรเป็นตัวเทียบ | G1: ลายนิ้วมือ รายการไฟล์ แผนที่ฉาก และขั้นตอนทดสอบต้นฉบับ |
| 2 กู้โปรเจกต์ | กู้ค่าและความเชื่อมโยงกลับมาได้จริงหรือไม่ | G2a: ตัวอย่างอ่านครบ → G2b: export และจับคู่ผลได้ |
| 3 ย้ายระบบ | โค้ดและข้อมูลทำงานบน Unity ใหม่ได้หรือไม่ | G3: เล่นเส้นทางตัวอย่างใน Editor ได้จากการสร้างซ้ำ |
| 4 ARM64 | APK เดี่ยวทำงานบนมือถือได้หรือไม่ | G4a: ตัวอย่างบน ARM64 → G4b: รวมทั้งเกม ผ่านการตรวจแพ็กเกจ |
| 5 ตรวจเกม | เกมใหม่เล่นได้ใกล้เคียงต้นฉบับจริงหรือไม่ | G5: หลักฐานติดตั้ง ออฟไลน์ เซฟ เล่นจนจบ และความต่าง |
| 6 ทำอัตโนมัติ | ลบผลวิจัยออกจากสมการได้หรือไม่ | G6: สร้างใหม่สองรอบจาก XAPK อย่างเดียว ผ่านชุดทดสอบสุดท้าย |

หาก G2a ไม่ผ่าน อย่าลงทุนกับการสร้าง APK ทั้งเกม หาก G3 ผ่านแต่ G4a ไม่ผ่าน ให้แยกปัญหา Editor กับ IL2CPP ด้วย APK ฉากเปล่าก่อน ห้ามใช้ผลสร้าง APK สำเร็จแทนการทดสอบเล่น

### โครงสร้างที่จะใช้ในอนาคต

```text
larry/
  ARM64-CONVERSION-PLAN.md          เอกสารนี้
  Leisure+Suit+Larry_+Reloaded+-_1.50_APKPure.xapk
  apk-unpacked/                    ข้อมูลศึกษาเดิม อ่านอย่างเดียว
  rea-evidence.json                หลักฐานเดิม อ่านอย่างเดียว
  convert.sh                       จุดเข้าเดียว สร้างในเฟส 6 เท่านั้น
  tools/                           ตัวประสานงานและตัวตรวจที่เขียนเอง
  profiles/larry-449/              ล็อกรุ่น กฎแปลง และเกณฑ์ตรวจ ไม่ใส่ข้อมูลเกม
  template/                        โปรเจกต์ Unity เปล่าและเครื่องมือ Editor ที่เขียนเอง
  .work/<run-id>/                  raw/ data/ export/ project/ build/ logs/
  reports/<run-id>/                หลักฐานที่คงไว้ ไม่ใส่ข้อมูลลับ
  output/                          เฉพาะ APK ที่ตรวจผ่าน
```

โครงสร้างนี้เป็น **แบบที่เสนอ** ข้อมูลเกมและหลักฐานเดิมสามรายการอยู่เฉพาะเครื่องที่ใช้ศึกษา ไม่รวมใน Git ทุก path ที่ใช้แปลงต้องคำนวณจากรากเครื่องมือและ path อินพุตจริง ไม่ผูกกับชื่อผู้ใช้ สร้างพื้นที่งานส่วนตัวใหม่ต่อรอบ ห้ามใช้โฟลเดอร์บ้านหรือโฟลเดอร์โปรเจกต์เป็นปลายทาง export

## เฟส 1 — ตรึงข้อมูลต้นฉบับและเก็บพฤติกรรมอ้างอิง

**เข้า:** XAPK, หลักฐาน REA เดิม, AVD อ้างอิง `Larry_API_29_x86` · **ออก:** `input.json`, `inventory.json`, `scenes.json`, `baseline/`, `environment.json`

### 1.1 ระบุตัวอย่างให้ตรงกันก่อนเขียนไฟล์

| รายการ | ขนาดไบต์ | SHA-256 ที่ตรวจจากเครื่องนี้ |
|---|---:|---|
| XAPK ทั้งไฟล์ | 344,618,916 | `fc9d74af17c00748e625f146ff0879b7c73763becc084a3106e34805f679b9ee` |
| `com.replay.LeisureSuitLarry.apk` ภายใน | 18,112,269 | `00ca74ae25d01d0f72e18b97c1b8663a675877386650ce71f76fa0c9167e2af5` |
| `Android/obb/com.replay.LeisureSuitLarry/main.449.com.replay.LeisureSuitLarry.obb` | 326,447,979 | `ccfe265aa76b99ff936fe9accc878b28ced0eef7b19342be0c457c37732cd6ad` |

ตรวจแบบอ่านอย่างเดียวจากรากโปรเจกต์:

```bash
XAPK='Leisure+Suit+Larry_+Reloaded+-_1.50_APKPure.xapk'
sha256sum -- "$XAPK"
unzip -t "$XAPK"
unzip -p "$XAPK" manifest.json
unzip -p "$XAPK" com.replay.LeisureSuitLarry.apk | sha256sum
unzip -p "$XAPK" Android/obb/com.replay.LeisureSuitLarry/main.449.com.replay.LeisureSuitLarry.obb | sha256sum
```

1. เปิดไฟล์ปกติที่อ่านได้ ตรวจขนาดและ digest ทั้งไฟล์ก่อนแตก ไม่เลือกจากชื่อไฟล์อย่างเดียว รับไฟล์ที่เปลี่ยนชื่อแต่เนื้อหาเดิมได้ รุ่นแรกปฏิเสธแม้แต่ archive ที่แพ็กใหม่หาก digest ต่าง แจ้งค่าที่คาดและค่าจริง
2. ใน XAPK ต้องพบ `manifest.json`, `icon.png`, APK หนึ่งรายการที่ `split_apks[0].id=base` และ OBB หนึ่งรายการใน `expansions` ตรวจ path และ `package_name`, `version_name`, `version_code` โดยรหัสใน JSON นี้เป็นสตริง `"449"` เทียบ manifest ภายใน APK ด้วย `apkanalyzer manifest print` อีกชั้น
3. อ่าน ZIP ทีละสมาชิก ตรวจ CRC, ขนาดที่อ่านจริงและ digest ไม่ใช้ `extractall` โดยไม่ตรวจ ปฏิเสธ absolute path, `..`, backslash ที่เปลี่ยนความหมาย path, symlink, รายการซ้ำหลัง normalize, ไฟล์เข้ารหัส และปลายทางหลุดจากราก ตรวจทั้งสาม archive จำกัดจำนวนและขนาดจาก profile ที่ตรึงไว้ ตรวจพื้นที่ก่อนเขียน แตก OBB ลงไฟล์ชั่วคราวครั้งเดียวเพื่อให้ seek ได้
4. เก็บ APK กับ OBB ใน `raw/` แยกกัน อย่าแกะทับ `apk-unpacked/` ในเครื่อง เก็บ hash ก่อน/หลัง XAPK ตรวจทุกครั้ง ข้อมูลเดิมไม่ใช่ dependency ของตัวแปลง ลายนิ้วมือยืนยันว่าเป็นตัวอย่างเดียวกัน ไม่ยืนยันผู้เผยแพร่หรือสิทธิ์

### 1.2 ตรึงเครื่องมือและแหล่งข้อมูล

| ส่วน | ค่าที่ใช้วางแผน | วิธีตรวจ/งานที่ยังต้องทำ |
|---|---|---|
| เครื่องพัฒนา | Linux x86_64, Python 3.14.10 | `uname -m`, `python3 --version`, `df -h .`, `free -h` เริ่มเผื่อพื้นที่ว่าง 40 GiB เป็นงบทดลอง ไม่ใช่ค่าที่วัดได้จริง เก็บ peak disk/RSS แล้วปรับ |
| REA | CLI 6.10.1 ที่ `~/.local/bin/rea` | `rea --version` ใช้ใน R&D; อ่าน `normalized_result` และ `coverage` ไม่เอา log มาปน JSON |
| UnityPy | 1.25.2 เคยอ่าน scene ได้ | venv เดิมลบแล้ว สร้างใหม่เฉพาะงานนี้ เพิ่ม `TypeTreeGeneratorAPI==0.0.10` เพื่อทดลองฟิลด์ |
| AssetRipper | Free 2.0.0 Linux x64 **ตัวเลือกทดลอง** | ยังไม่ติดตั้ง/ไม่เคย export เกมนี้ ดูข้อ 2.4 ไม่ถือว่ารองรับสมบูรณ์เพราะเปิดไฟล์ได้ |
| Unity | `~/Unity/Hub/Editor/6000.3.28f1/Editor/Unity` + CLI `1.0.0-beta.13` | มี LinuxStandaloneSupport และ uGUI 2.0.0 ยังไม่มี Android Build Support ตรวจ license ก่อน batch |
| Android SDK สำหรับตรวจ | `~/Android/Sdk`, build-tools `36.0.0`, platform `android-36` | `cmdline-tools/latest/bin/apkanalyzer`, `platform-tools/adb`, `build-tools/36.0.0/{aapt2,apksigner,zipalign}` |
| Android สำหรับ Unity | SDK Build Tools 36.0.0, command-line tools 21.0, platform-tools 37.0.1, NDK r27c `27.2.12479018`, OpenJDK 17 | ใช้โมดูลที่มากับ Editor รุ่นนี้ อย่าเลือก NDK สูงสุดของเครื่องเอง `27.0.12077973` ไม่ใช่ r27c ดูข้อ 4.1 |

คำสั่งเตรียมสภาพแวดล้อม **ในรอบพัฒนาภายหลัง** จากรากโปรเจกต์ เมื่อยังไม่มี `.venv` ของงานนี้:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install 'UnityPy[ttgen]==1.25.2' 'TypeTreeGeneratorAPI==0.0.10'
.venv/bin/python -m pip check
.venv/bin/python -c 'from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator; print(TypeTreeGenerator("4.7.2f1"))'
.venv/bin/python -m pip freeze
rea --version
unity --version
unity --no-pager install-modules -e 6000.3.28f1 --list
```

บันทึกเวอร์ชันจริงรวม dependencies ทางอ้อมและ SHA-256 ของไฟล์ติดตั้งใน toolchain lock หลังทดสอบผ่าน เก็บ package manifest/lock ของ Unity ด้วย หาก type generator เริ่มไม่ได้ ให้แยกปัญหาการโหลด native wheel กับการไม่รองรับ Unity รุ่นเก่า ห้าม fallback เป็นการอ่านเฉพาะหัวแล้วนับว่าสำเร็จ

### 1.3 ทำบัญชีข้อมูลให้ครอบคลุมทั้ง OBB

**ข้อค้นพบที่เปลี่ยนขอบเขต:** การตรวจเดิมจับคู่ชื่อคลาสได้ 7,938 + 907 ครั้ง แต่ยังมีไฟล์ Unity แบบไม่มีนามสกุลอีก 7,015 ไฟล์ นอกชุด scene และ shared assets ต้องตรวจเพิ่มก่อนรู้ยอดจริงทั้งเกม

| กลุ่มไฟล์ใน `assets/bin/Data/` ของ OBB | จำนวนไฟล์จริง | วิธีจัดการ |
|---|---:|---|
| `level0` ถึง `level49` | 50 | scene ตาม BuildSettings ไม่เรียงตามตัวอักษร |
| `sharedassetsN.assets.splitK` | 871 | รวมกลับเป็น 49 กลุ่มตามเลข `K` |
| `sharedassets43.assets` | 1 | ใช้ตรง ๆ ไม่เติม split |
| ชื่อเลขฐาน 16 ยาว 32 ตัว ไม่มีนามสกุล | 7,015 | ทุกไฟล์มี header Unity `4.7.2f1`, format 9, ขนาดตรง header ยังไม่ทราบองค์ประกอบทั้งหมด |
| `.resS` | 6,868 | 6,837 ชื่อคู่กับไฟล์ฐาน 16 + 31 ชื่อคู่กับ shared assets ที่ต้องรวม split ก่อน |
| **รวม** | **14,805** | **1,146,268,280 ไบต์หลังคลาย ZIP** ไม่รวมไฟล์ฝั่ง APK |

1. สร้าง `inventory.json` มี `sourceArchive, relativePath, bytes, crc32, sha256, kind, logicalContainer, splitIndex` แยก path จริงกับชื่อ logical ห้ามแปลงตัวพิมพ์เล็กใหญ่หรือทิ้งไฟล์ไม่มีนามสกุล
2. APK มี `mainData`, `sharedassets0.assets.split0/.split1`, `Managed/` 16 DLL, `Resources/unity_builtin_extra`, `unity default resources` และไฟล์ตั้งค่า นำ Data สองฝั่งมาแสดงใน staging เดียว `data/assets/bin/Data/` ตรวจ collision ก่อนรวม ถ้า path เหมือนกันแต่ hash ต่างต้องระบุวิธีแก้ก่อนทำต่อ
3. รวม split ต่อกลุ่มแบบ stream โดยแปลง suffix เป็นจำนวนเต็ม ตรวจ `0..max` ไม่ขาด ไม่ซ้ำ สร้าง logical file แยกจาก raw และไม่ทิ้งชิ้นส่วนซ้ำใน staging ตรวจ format 9: ขนาดที่ offset 4 และ version ที่ offset 8 เป็น unsigned 32-bit big-endian; สตริงรุ่นเริ่มที่ offset 20 ตรวจช่วงข้อมูลก่อน parse
4. หลังรวม OBB ต้องมี serialized containers กลุ่มที่รู้จัก `50 + 50 + 7,015 = 7,115` เพิ่ม `mainData` และ `sharedassets0.assets` จาก APK เป็น 7,117 **ก่อน** นับ built-in resources แยกต่างหาก ตรวจ `.resS` รวม 189,120,442 ไบต์ มีไฟล์ฐาน 16 จำนวน 178 ที่ไม่มี stream ชื่อเดียวกัน ไม่ถือว่าหายจนกว่าจะพบ pointer ที่ต้องใช้จริง
5. อ่าน `BuildSettings` จาก `mainData` (รอบเดิม path ID 11) ตรวจชนิดก่อนใช้ สร้าง 51 แถว `buildIndex, sourceFile, originalPath, sceneName, exportedPath, targetPath` ยืนยันจุดต่อไปนี้ ห้ามจัดลำดับใหม่เพราะชื่อห้องไม่เรียงเลข

| Index | Source | Scene path ใต้ `Assets/` |
|---:|---|---|
| 0 | mainData | `ScenesGUI/sceneLoader.unity` |
| 1 | level0 | `ScenesGUI/Startup.unity` |
| 2 | level1 | `ScenesGUI/MainMenu.unity` |
| 3 | level2 | `ScenesGUI/AgeVerification.unity` |
| 4 | level3 | `ScenesGUI/Credits.unity` |
| 5 | level4 | `ScenesGUI/GameSceneList.unity` |
| 6 | level5 | `ScenesGUI/Tutorial.unity` |
| 7 | level6 | `Scenes/Room100BarExterior.unity` |
| 8 | level7 | `Scenes/Room110BarInterior.unity` |
| 50 | level49 | `Scenes/Room900LarryFactory.unity` |

### 1.4 เก็บหลักฐาน REA และสร้าง baseline ที่ทดสอบซ้ำได้

`rea-evidence.json` ในเครื่องที่ใช้ศึกษา มี 6 records เดิมเท่านั้น ห้ามเขียนทับ ตัวระบุที่อ่านตรวจได้จากไฟล์:

- APK `inspect_artifact`: `ev_88c2a5f5b80096a35a130a6b7f78cd5e8681dd7944ab10d07ae3b1741b888625`
- Android graph: `ev_a0ee41a7dcac9987c14ea1c3b5a7cc29d9511f16cdd1b4a7d519d7da414d98ac`
- Managed assembly: `ev_98274f276ee58c7a9683a5ada3873fbc4b13b93512f486156eed04a62a54872d`

คำสั่งอ่านซ้ำใน R&D โดยใช้ข้อมูลเดิมหรือเปลี่ยน `DATA` เป็น staging ที่ตรวจแล้ว เก็บ stdout ของแต่ละคำสั่งแยกไฟล์ใน `reports/<run-id>/rea/` และตรวจ exit status:

```bash
DATA="$PWD/apk-unpacked/assets/bin/Data"
rea inspect-managed-artifact "$DATA/Managed/Assembly-CSharp.dll" --json
rea inspect-managed-members "$DATA/Managed/Assembly-CSharp.dll" --json
rea inspect-managed-members "$DATA/Managed/Assembly-CSharp-firstpass.dll" --json
rea inspect-managed-members "$DATA/Managed/Assembly-UnityScript.dll" --json
rea inspect-managed-native-boundaries "$DATA/Managed/Assembly-CSharp.dll" --json
rea inspect-elf-dependencies "$PWD/apk-unpacked/lib/armeabi-v7a/libunity.so" --json
```

- ยืนยัน `libmain.so`, `libmono.so`, `libunity.so` เดิมเป็น ELF32 ทั้ง ARMv7 และ x86 ไม่มี runtime ARM64; `libunity.so` พึ่ง `libmono.so` และ `libmain.so` โดยตรง ไม่เอา `.so` หรือ `classes.dex` เก่ามาปะกับ Player ใหม่
- REA พบ `Assembly-CSharp` 491 TypeDef / 2,894 MethodDef, firstpass 358 / 3,709, UnityScript 3 / 6 เป็น IL-only AnyCPU ไม่รับประกันว่า API ใช้กับ Unity 6 ได้ ตรวจ `coverage` แยก metadata กับ user strings ซึ่งเคยอ่านได้บางส่วน ไม่สรุปว่าไม่มีการเรียกเพียงเพราะค้น string ไม่พบ
- อ่านเพิ่ม `UnityEngine.UI`, `GPGSUtils`, `IFacebook`, `P31RestKit` เพื่อจับคู่คลาส รวมถึง native boundaries ของไลบรารีอื่นที่ต้องนำไปใช้ แยก P/Invoke ออกจาก JNI และ reflection ไม่บังคับใช้ JADX หาก provider ยังไม่มีและไม่ได้ต้องการข้อมูล DEX เพิ่ม
- ตรวจ `adb devices -l` แล้วใช้ `adb -s <serial> emu avd name` ยืนยันชื่อ AVD เสมอ ไม่ยึด `emulator-5554` ห้ามลบ AVD, เคลียร์ข้อมูล, เปลี่ยนสิทธิ์หรือติดตั้งทับเกมอ้างอิง ถ้าต้องเริ่มใหม่ให้ใช้ AVD ทดสอบแยกที่ได้รับอนุญาต
- รอบเดิมเห็นโหลด OBB ในเครื่อง เมนู และ Tutorial หน้าบาร์เท่านั้น ยังไม่ยืนยันทั้งเกม เก็บจุดเปรียบเทียบเพิ่มเติมเมื่อทำ R&D: เปิดใหม่ → หน้าต่างที่ปรากฏจริง → เมนู → Tutorial → รับ input → เปลี่ยนห้อง → เซฟ → เปิดใหม่ → โหลด ตำแหน่งจริงอาจต่างจากลำดับ BuildSettings
- แต่ละจุดเก็บ `caseId, serialAlias, API, ABI, resolution, locale, startState, action, expectedState, actualState, elapsedMs, screenshot, relevantLog` บันทึกพิกัดแบบสัดส่วน viewport ไม่เก็บข้อมูลบัญชี เลือกเฉพาะ log เกม ตรวจภาพพร้อมเสียงและผลของการแตะ ไม่ถือว่าภาพนิ่งคือเล่นได้

**G1**

- [x] ตรงทั้งสาม digest, CRC, manifest และจำนวนไฟล์ ไม่มี collision ที่ยังไม่ทราบสาเหตุ
- [x] ระบุ 51 ฉากและ 7,117 containers ตามขอบเขตข้างต้นครบ รวม split ฝั่ง APK ด้วย
- [x] มีรายงาน toolchain และ baseline อย่างน้อยเมนู + Tutorial ส่วนที่ยังไม่ได้เล่นระบุ `NOT_TESTED` ไม่ใช่ `PASS`

วิธีรันตัวตรวจต้นฉบับซ้ำอยู่ใน [README.md](README.md) ส่วนรายงาน G1 และข้อมูล staging เก็บเฉพาะในเครื่องตาม [handoff.md](handoff.md)

## เฟส 2 — พิสูจน์ว่ากู้ข้อมูล Unity และสคริปต์ได้จริง

**เข้า:** staging จาก G1, DLL เดิม, REA metadata · **ออก:** `objects.jsonl`, `components.jsonl`, `references.jsonl`, `streams.jsonl`, `recovery.json`, `export-map.jsonl` และ raw export ส่วนตัว

### 2.1 อ่าน index ก่อนอ่านข้อมูลหนัก

1. ใช้ `UnityPy.load` ต่อ logical file เริ่มจาก `sharedassets0.assets` แล้ว `mainData` และฉากตัวอย่าง เก็บ `(container, pathID)` เป็นคีย์เสมอ ไม่ใช้ pathID เดี่ยว ๆ เพราะซ้ำข้ามไฟล์ได้ บันทึก class ID, ชื่อชนิด, byte offset/size, external table และตำแหน่งต้นทาง
2. สแกนเป็นสองรอบ รอบแรกสร้าง index ทุก container จัดกลุ่มตาม class ID และนับ MonoBehaviour เพิ่มในไฟล์ฐาน 16 รอบสองอ่านค่าและตาม reference แบบโหลดเมื่อต้องใช้ ปล่อย texture/audio ที่ถอดรหัสแล้ว ไม่อ่านทั้ง Data เป็น environment เดียวโดยไม่ได้วัดหน่วยความจำ
3. สร้างตาราง `MonoScript` จาก `sharedassets0.assets` ควรเจอ 450 records ใช้ `(assembly, namespace, class)` เทียบ REA รวม nested owner/token เมื่อชื่อซ้ำ ตัวอย่าง pathID 343 → `FontManager` ใน `Assembly-CSharp.dll` ใช้ทดสอบความถูกต้อง ไม่ hardcode ในตัวแปลง
4. อ่าน `parse_monobehaviour_head().m_Script` ก่อน อ่าน `m_GameObject` ประกอบ `m_PathID=0` คือ null; ถ้าไม่เป็นศูนย์ `m_FileID=0` ค้นในไฟล์เอง, `m_FileID>0` ใช้ `externals[m_FileID-1]` แล้วค้น pathID ที่ปลายทาง ตรวจขอบเขตทุกครั้ง แยก built-in, null ที่ตั้งใจ, missing, ambiguous และปลายทางชนิดผิด
5. ตรวจแยกชนิดของ ScriptableObject, prefab, component ในฉาก และข้อมูลที่ไม่มีเจ้าของ GameObject ไม่ตัดสินว่าหายเพราะไม่มี GameObject เสมอ ตรวจว่า registry ที่ไม่มีคลาสตรงเป็นรายการไม่ใช้จริงก่อนจัดเป็นข้อยกเว้น

| ชุดตรวจเดิม | ตัวเลขที่ต้องทำซ้ำได้ | ไม่ได้พิสูจน์อะไร |
|---|---|---|
| 51 ฉาก | 7,938 references ตรง 7,938, ใช้ 150 class identities | ไม่ได้แปลว่าอ่านฟิลด์ครบ |
| OBB shared assets 50 ชุด | 907 ตรง 907; header size ตรงทุกชุด | ไม่รวมไฟล์ฐาน 16 หรือทุก pointer ภายใน |
| ตัวอย่าง loader/startup/menu/tutorial/exterior | 8 + 12 + 69 + 65 + 214 = 368 instances, 50 คลาสรวม | ไม่ใช่ชุด dependency ทั้งหมด |
| OBB shared assets เท่านั้น | 503 Texture2D, 282 AudioClip, 506 Material, 15 Shader, 168 AnimationClip | ไม่ใช่ยอดทั้งเกม |
| Texture ATC ในชุดนั้น | 37 RGB4 + 26 RGBA8 ถอดรหัสในหน่วยความจำได้ครบขนาด | ไม่ยืนยันสี alpha mipmaps หรือภาพบน GPU |

**กฎรายงาน:** ให้ยอดเดิม 8,845 เป็นชุดตรวจถดถอย รายงานยอดเพิ่มจาก 7,015 ไฟล์และ built-ins แยกคอลัมน์ ต่อกลุ่มต้องมี `total, identityMatched, fullRead, noCustomFields, failed, untested` โดย `noCustomFields` เป็นส่วนย่อยของ `fullRead` ห้ามนำไปบวกซ้ำ

### 2.2 ทดลอง serialized fields ก่อนทำ full export

1. เลือกอย่างน้อยหนึ่ง instance ต่อ 50 คลาสในชุดตัวอย่าง แล้วขยายเป็น 368 instances ตรวจว่ามี type tree จริงหรือเป็นเพียง MonoBehaviour header เทียบกับฟิลด์ใน metadata ของ DLL และ base classes เลือกเคสที่มี scalar, string, enum, array/list, nested serializable type และ Unity object reference เมื่อมี
2. กรณีมี tree ให้ลอง `read_typetree()` แบบตรวจจำนวนไบต์ที่อ่าน กรณีไม่มีหรือมีแต่หัว ให้ใช้ `UnityPy.helpers.TypeTreeGenerator.TypeTreeGenerator("4.7.2f1")` → `load_local_dll_folder(<Data/Managed>)` → ตั้ง `env.typetree_generator` ก่อน `parse_as_object()` ต้องทำให้ environment รู้จักปลายทางของ `m_Script` ด้วย ใช้ไฟล์มีชื่อจริงและลงทะเบียน dependency ที่อ้างถึง ไม่หวังว่า `load(bytes)` ไฟล์เดียวจะหา registry ได้เอง
3. เก็บ snapshot ต่อชนิด: assembly, class, ลำดับและชนิด field, inheritance, array element type, ชนิด pointer, ต้นทาง schema และความต่างกับ REA พิจารณา public instance field / private `[SerializeField]` ตามกฎ Unity รุ่นเดิม ไม่เหมารวม static, property, `[NonSerialized]` หรือทุก field ของ .NET
4. ตรวจแต่ละ instance ว่าอ่านพอดี `byte_size` รวม padding ตาม format, ไม่มี EOF หรือข้อมูลท้ายที่ไม่อธิบาย, ขนาด array สมเหตุสมผล, pointer ที่ไม่ null ปลายทางถูกชนิด เก็บชื่อฟิลด์และ hash ของค่าที่จัดรูปแบบคงที่ ไม่ต้องคัดลอกบทสนทนาหรือรูปภาพลงรายงาน
5. ตรวจไขว้ค่าฟิลด์และ pointer กับ AssetRipper ผ่าน JSON ของวัตถุต้นทางได้โดยไม่ export สำหรับ G2a ตามคำสั่งใน [README](README.md#ทำซ้ำการตรวจ-g2a-ด้วย-assetripper) หากอ่านได้พอดีแต่ค่าไม่ตรง ให้นับ `semantic_mismatch` ไม่ใช่ผ่าน ส่วนการคงค่าเหล่านั้นในโปรเจกต์ที่ export และการเทียบฉากกับภาพ baseline ให้ตรวจอีกครั้งใน 2.5
6. ถ้าอ่านไม่ได้ เก็บ `(file,pathID,class,field,offset,expectedBytes,readBytes,error)` แยกสาเหตุ script pointer ไม่ถึง, DLL ผิดรุ่น, class ชนกัน, base field/order, array alignment, generator ไม่รองรับ เทียบกับ AssetRipper ด้วยตัวอย่างเดียวกัน ถ้าเครื่องมือหนึ่งอ่านได้ให้ยืนยันกับค่าอิสระก่อนใช้เป็นตัวหลัก ถ้าทั้งคู่ไม่ได้ ให้หยุดที่คลาสแรกและขอข้อมูลโครงการ/metadata ที่มีสิทธิ์เพิ่มเติม ไม่เติมค่า default เดา

### 2.3 ตรวจทรัพยากรและการเข้าถึงแบบไดนามิก

- เริ่ม `level1 → sharedassets1,0,2, unity default resources`; `level5 → 1,6,2,0`; `level6 → 6,7, unity default resources,0,1` ตาม external ที่พบจริง แล้วตามทุก pointer ต่อจนไม่มีปลายทางใหม่ รวม prefab, animation event, material, texture, font, audio และข้อมูลใน Resources
- ทำตาราง stream `owner, field, resourcePath, offset, size, fileSize, result` ใช้ค่าจากข้อมูลจริง ตรวจ `0 ≤ offset`, `0 ≤ size`, `offset + size ≤ fileSize` และอ่านได้จริง แยก inline data และรูปแบบเก่าที่ไม่ใช้ field ชื่อเดียวกับ Unity ใหม่ การมี basename ตรงไม่ใช่หลักฐานว่า bytes ถูกต้อง
- ตรวจ `ResourceManager`/container mapping, `Resources.Load`, `LoadAll`, string-based scene calls, `WWW`, `AssetBundle.CreateFromMemory`, `StreamingAssets`, reflection และ event handlers สร้าง `logicalKey → object(s)` รักษา case, subasset และชื่อซ้ำ บันทึก key ที่ประกอบตอนรันเพื่อเทียบ runtime ภายหลัง ห้ามตัดไฟล์ที่ graph ไปไม่ถึงหากยังไม่รู้ว่าโหลดด้วยชื่อหรือไม่
- สำหรับไฟล์ฐาน 16 สรุปชนิดวัตถุ กลุ่มที่มี/ไม่มี stream และเส้นทางเรียก ตรวจตัวอย่างทุกกลุ่มก่อนสแกนครบ 7,015 รายการ ทำบัญชี `included / replaced / built-in / proven-unused / unresolved` พร้อมเหตุผลทุกชิ้น ข้อมูลที่ขาดอาจเป็นเสียงหรือข้อมูลห้องที่ไม่ปรากฏในเมนู

**G2a — PASS** ([ผลตรวจ](handoff.md))

- [x] ทำซ้ำ 8,845 identity matches เดิมและนับส่วนเพิ่มแยกได้ครบ ไม่มีไฟล์ที่ parse ไม่ได้โดยไม่รายงาน
- [x] อ่านครบ 368 ตัวอย่างทั้งฟิลด์และ pointer ที่ใช้จริง หรือมีผลตรวจเทียบเท่าจาก exporter อีกตัว มีชุดตัวอย่างสำหรับฟิลด์ที่ซับซ้อน
- [x] เส้นทางตัวอย่างไม่มี missing script, missing required reference หรือ stream เกินขอบเขต ถ้ามีให้แก้ที่ schema/ตัวอ่านก่อนนำเข้า Editor

### 2.4 ทดลอง export แบบไม่ต้องคลิก

**ตัวเลือกแรก:** AssetRipper Free 2.0.0 (`1ac666f47d8e9dedf96afb0b914c70d7656151ea`) บน Linux x64 ใช้เป็น process ภายนอก ไม่รวม binary ในตัวแปลงโดยไม่ตรวจ license ก่อน ผลทดสอบจริงและคำสั่งรันซ้ำอยู่ใน [handoff](handoff.md) และ [README](README.md)

```bash
# ทำในโฟลเดอร์เครื่องมือใหม่ที่ว่างเท่านั้น
curl -fL -o AssetRipper_linux_x64.tar.xz https://github.com/AssetRipper/AssetRipper/releases/download/2.0.0/AssetRipper_linux_x64.tar.xz
printf '%s\n' '6f5d4352d36795b944243eb3ec790ec37dbca6d6756e52605bc8616e042d384e  AssetRipper_linux_x64.tar.xz' | sha256sum -c -
tar -tf AssetRipper_linux_x64.tar.xz
```

เมื่อ hash ตรงและตรวจรายการ path แล้วจึงแตกในโฟลเดอร์เครื่องมือเฉพาะด้วย `tar -xJf AssetRipper_linux_x64.tar.xz` ระบุ executable จริงจากรายการ `tar` เป็น `AR` ตรวจ `"$AR" --help` ก่อนใช้ ไม่สมมติชื่อ binary จากชื่อ archive

1. เริ่ม instance ใหม่ที่จำกัดการเข้าถึงเฉพาะงานนี้ `"$AR" --headless --port 0` อ่าน port จาก log ของ child ที่ตนเปิด ใช้เฉพาะ `127.0.0.1` และ GET `/` ตรวจพร้อมใช้งาน จำกัดเวลาเริ่มต้น 60 วินาที ห้ามเปิดสู่ LAN บนเครื่องแชร์ให้ใช้พื้นที่/สภาพแวดล้อมแยกผู้ใช้งาน ปิด child ที่เปิดเองเมื่อจบหรือเกิดข้อผิดพลาด
2. ให้ `BASE` เป็น URL ของ instance นั้น, `STAGE` เป็น absolute path ของราก `data/` ที่มี `assets/bin/Data` รวมแล้ว, `EXPORT` เป็น path ใหม่ที่ยังไม่เคยใช้ใต้ `.work/<run-id>/` **ห้ามส่งโฟลเดอร์ที่มีข้อมูลอยู่แล้ว** เพราะ exporter มีเส้นทางลบของเดิม ส่งฟอร์มทีละคำสั่ง ไม่ follow redirect โดยไม่ตรวจ

```bash
curl --fail --max-time 1800 -i --data-urlencode "Path=$STAGE" "$BASE/LoadFolder"
curl --fail --max-time 3600 -i --data-urlencode "Path=$EXPORT" --data-urlencode 'CreateSubfolder=false' "$BASE/Export/UnityProject"
```

3. ตรวจ redirect ไป `/`, log การ load และ export จริง รวมรายการ failed files; HTTP สำเร็จอย่างเดียวไม่พอ ตรวจโครงสร้างโปรเจกต์ที่มี `Assets/`, `.meta`, scene, script, prefab และ configuration หากไม่รู้จัก layout Android ให้ทดสอบใน instance ใหม่โดยชี้ `STAGE` ไปที่ `assets/bin/Data` โดยตรงแล้วเทียบรายการกับ index ห้ามเอาผลสองรอบมาปะรวมแบบไม่ทราบต้นทาง
4. ค่าเริ่มต้นใน source รุ่นนี้คือ `ScriptExportMode=Hybrid` และ `ShaderExportMode=Dummy` อ่านค่า effective จาก log เพราะมีการโหลด settings เดิม ตรวจว่า game assemblies ออกเป็นโค้ดที่เหมาะกับการย้าย ไม่ได้เป็น stub และ **ห้ามถือว่า shader ที่ export ได้แปลว่าใช้ได้** ล็อกการตั้งค่าที่ผ่านและทดสอบต่อใน environment สะอาด
5. ค้นรากโปรเจกต์ที่ export ได้จากหลักฐาน ไม่เดา path เก็บ raw export แยกจากโปรเจกต์ที่จะเปิดใน Unity ห้ามเปิดสคริปต์ Editor/postprocessor หรือโหลด DLL จากผล export อัตโนมัติก่อนตรวจและอนุมัติรายการที่จำเป็น

### 2.5 ตรวจว่า export ไม่สูญเสียข้อมูล

1. ทำ `export-map.jsonl` ต่อวัตถุ `sourceContainer, pathID, class, targetPath, guid, localFileID, matchBasis, status` ใช้ข้อมูล mapping ที่ exporter ให้ก่อน หากไม่มี ให้เทียบ scene + hierarchy รวม sibling index + ชนิด + component index + field fingerprint ตรวจชื่อซ้ำ ไม่ใช้ชื่ออย่างเดียว บันทึก one-to-many และ many-to-one ตามจริง
2. ตรวจว่า `.meta` อยู่คู่ asset และ GUID ไม่ซ้ำ ข้ามไฟล์ใช้ GUID + local fileID; built-in ใช้กฎเฉพาะ ตรวจ GameObject active state, parent, sibling order, Transform, enabled, prefab override, UnityEvent target/method และ `m_Script` รวม inactive objects
3. เปรียบเทียบฟิลด์จาก 2.2 กับผล export หลังแปลง pointer เป็น logical ID เดียวกัน ค่า string/int/bool ตรงทุกค่า float เริ่ม tolerance `1e-5` สำหรับค่าทั่วไป ระบุข้อยกเว้นตามชนิด ห้ามเทียบ pathID กับ GUID ตรง ๆ รอพิสูจน์ซ้ำหลัง import ใน 3.5
4. รัน export สองครั้งคนละโฟลเดอร์ ถ้า GUID เปลี่ยน ให้กฎแปลงค้นจาก logical identity ในรอบนั้น ไม่ใช้ GUID จากรอบแรก เก็บ canonical diff ที่ตัดเฉพาะ timestamp และ path ของเครื่อง ไม่ตัดความแตกต่างของฟิลด์จริง
5. ถ้า exporter ไม่บันทึกข้อมูลสำคัญ ให้ใช้ตัวอ่านที่ผ่าน G2a กับตัวนำเข้า Unity Editor ที่เขียนเฉพาะชนิดนั้น: สร้างวัตถุและตาราง local IDs ก่อน แล้วค่อยผูก pointer ย้อนหลัง ตรวจแบบเดียวกับ exporter ถ้าเสียทั้ง scene structure หรือ logic จำนวนมาก ให้หยุดและประเมินการขอโครงการต้นฉบับ ไม่ขยายเป็นการเขียนเกมใหม่โดยอัตโนมัติ

**G2b — PASS สำหรับการตรวจ static** ([ผลตรวจ](handoff.md))

- [x] เจอฉาก 51 รายการและระบุต้นทางได้ครบ หรือมีวิธีกู้ที่พิสูจน์แล้วสำหรับฉากที่ขาด
- [x] จับคู่ครบ 3,505 วัตถุในกราฟที่ตรวจของเส้นทางตัวอย่าง ทั้งสองรอบไม่พบ mapping กำกวม ค่า pilot หรือ native pointer ที่ตรวจไม่ตรง
- [x] มีรายงานแยก recovered / placeholder / missing สำหรับ code, audio, shader และ dynamic resource รวมทั้งแผนแก้ระดับชนิด ไม่เหมารวม placeholder ว่าผ่าน
- [x] สั่ง export ซ้ำแบบไม่เปิด GUI ได้ หากต้องคลิกแก้ทุกครั้งยังไม่ผ่านเงื่อนไขตัวแปลง

ผลที่แก้แล้วและสิ่งที่ต้องตรวจในเฟส 3:

- **Asset identities:** ยืนยัน built-in จาก collection และ path ID และ texture สองรายการจาก material slot และ RGBA ที่ตรงกัน คืน material ต้นฉบับในสำเนาแทน redirect ที่เทียบเพียงชื่อและ shader ตรวจ pointer ทุกตำแหน่งที่แก้ใน 10 ฉาก
- **Shader:** `ShaderExportMode=Dummy` ให้เพียง placeholder ให้จำแนก built-in, shader เกม และ material ที่ใช้จริง แล้วพิสูจน์ shader ทดแทนตามชนิด ไม่ใช้การมีไฟล์ `.shader` เป็นหลักฐานภาพตรง
- **Audio/Resources:** คืนคีย์จาก ResourceManager ครบ 7,022 รายการ รวมช่องว่างท้ายชื่อ MP3 โดยไม่เปลี่ยน bytes หรือ GUID ยังต้องทดสอบ key ที่ประกอบตอนรัน และตรวจ Resources prefab นอกกราฟตัวอย่าง 1 ไฟล์ที่มี local file ID ซ้ำก่อนนำเข้า
- **Code:** ตรวจไฟล์ source/DLL กับ type และ method จาก REA แยกไฟล์ที่พบ marker `NotImplementedException` ไปตรวจว่าเป็น logic เดิมหรือ stub จาก decompiler ตรวจ `.cs` ที่ AssetRipper ไม่เขียน `.meta` แยกจาก `m_Script` ที่อ้าง GUID จริง ห้ามเปลี่ยน GUID ที่ถูกอ้างแล้ว

### G2c — patch GameManager ตามคำขอ

หลัง G2b ใช้ `tools/phase2/patch_game_manager.py` ตรวจบรรทัด 86 และ 230 แล้วกำหนดค่าเริ่มต้นของ `m_GamePurchased` และค่าที่เมธอดกำหนดเป็น `true` ในไฟล์ที่ระบุโดยตรง ดูคำสั่งใน [README](README.md#g2c-patch-gamemanager-ตามคำขอ) ขั้นนี้เป็นข้อยกเว้นเฉพาะตามคำขอ ไม่ใช่การยืนยันสิทธิ์: สถานะซื้อใน GameManager จะเริ่มเป็นจริงและเป็นจริงเมื่อเรียกเมธอดนี้ ขณะที่ GameVariables ยังรับ `b` เดิม การ patch สำเร็จไม่ยืนยันผล runtime หรือเปลี่ยนผล G2b

## เฟส 3 — ย้ายเข้า Unity 6 และพิสูจน์การเล่นใน Editor

**เข้า:** raw export และสำเนาที่ตรวจ G2b แล้ว, ตาราง mapping และ baseline · **ออก:** template เปล่า, กฎ migration, `compatibility.json`, `editor-audit.json`, `playmode-results.json`

### 3.1 สร้างปลายทางที่สะอาดและควบคุมการ import

1. สร้างโปรเจกต์เปล่าด้วย Editor รุ่นที่ตรึง ใช้ Built-in Render Pipeline ก่อน ไม่เปิด URP/HDRP หรือเปลี่ยน color space โดยไม่มีภาพเทียบ เริ่มด้วย uGUI 2.0.0 และ legacy Input Manager หากพบการเรียก `UnityEngine.Input` ตรวจ package lock และแยก `Library/` ต่อโปรเจกต์
2. เก็บเฉพาะ template เปล่า การตั้งค่า และเครื่องมือ Editor ที่เขียนเองในส่วนถาวร คัดลอก template ไป `.work/<run-id>/project/` ก่อนทุกครั้ง ไม่เปิด `raw export` ทับตรง ๆ ไม่ยก `ProjectSettings`, manifest Android หรือ Gradle รุ่นเก่ามาทั้งชุด
3. ตรวจ tag/layer หมายเลขเดิม, sorting layer, physics masks, input axes, quality, ภาษา, orientation, viewport, เวลาและ execution order จากข้อมูลที่กู้ได้ ถ้าขาดให้เทียบพฤติกรรม baseline จดที่มาของค่า ห้ามสร้าง GUID ใหม่โดยทิ้ง `.meta` เดิมแล้วหวังว่า Editor ซ่อมให้
4. เตรียม scene list ตาม index 0–50 แม้ทดสอบเพียงบางฉาก ถ้าเป็น prototype ที่ลดจำนวนฉากจริง ต้องรักษา index ที่ถูกเรียกหรือทำ mapping ที่ตรวจได้ ห้ามเรียงตาม filename และห้ามลัดข้ามหน้าจอสำคัญเพราะทดสอบยาก

### 3.2 จัดการ assembly และโค้ดเก่า

| ต้นทาง | วิธีจัดการเริ่มต้น | หลักฐานผ่าน |
|---|---|---|
| `Assembly-CSharp.dll` | ใช้ผลกู้โค้ดในเครื่องที่ได้รับอนุญาต ตรวจ type และ method กับ REA ไม่ import DLL และ source ที่นิยามซ้ำ | compile ได้, คลาสและ method ที่ใช้งานมี logic ไม่ใช่ stub |
| `Assembly-CSharp-firstpass.dll` | รักษาทิศทาง dependency ให้ game เรียกชั้น plugin ได้ เลือกโครงสร้าง Plugins/assembly definition ตามผลทดสอบ | ไม่มี circular reference, duplicate type หรือ script หลุด |
| `Assembly-UnityScript.dll` | ตรวจ 3 TypeDef / 6 MethodDef แยก `<Module>` ออก ตรวจสอง MonoScript ที่ลงทะเบียน ถ้าใช้งานย้ายพฤติกรรมเป็น C# โดยรักษา field และ binding | callback, coroutine และ serialized reference ทำงาน หรือมีหลักฐานว่าไม่ใช้ |
| `UnityEngine`, `UnityEngine.UI`, `mscorlib`, `System*`, `Mono.Security` | ใช้ runtime และแพ็กเกจของ Editor ใหม่ ไม่วาง DLL ระบบเก่าทับ | ไม่มี assembly ชนกัน ไม่มี type forwarding ที่หาไม่เจอ |
| `GPGSUtils`, `IFacebook`, `P31RestKit`, `UnishareSocketLib`, `ICSharpCode.SharpZipLib`, `Ionic.Zlib` | ตรวจผู้เรียกจริง compatibility และสิทธิ์ทีละตัว นำมาเฉพาะที่จำเป็นและรองรับ AOT | ไม่โหลดบริการเก่าจน crash ไม่ทำให้เส้นทางเกมหาย |

- ทำตารางปัญหา `assembly, type, method, originalSignature, error, proposedRule, affectedScenes, testId` แก้ตามลำดับ reference → type/namespace → signature → coroutine/iterator → runtime behavior
- REA รอบเดิมพบ AndroidJava-related call sites 143 จุดใน main และ 52 ใน firstpass ไม่ใช่ 195 ปลั๊กอิน ไล่จาก `Awake`, `OnEnable`, `Start`, static constructor, callback, coroutine `MoveNext`, nested class, event และ `SendMessage` ไปถึง JNI เก็บ `caller → callee → service → required/optional → offline result` แยก static possibility กับ observed execution
- ค้น source ที่กู้ได้สำหรับ `NotImplementedException`, body ว่างผิดคาด, type ที่หาย, `dynamic`, reflection, runtime code generation, pointer cast และ serialization ชื่อ assembly เดิม ตรวจไขว้กับ REA ก่อนแก้ ห้ามแก้ให้ compile ด้วยเมธอดว่างหรือคืน success ปลอม
- กฎแปลงหนึ่งรายการระบุ precondition, จำนวนจุดที่ต้องตรง, transformation, postcondition, test และพฤติกรรมเมื่อรันซ้ำ ใช้ symbol/โครงสร้าง syntax เมื่อเปลี่ยนโค้ด ไม่แทนข้อความทั่วโปรเจกต์ ถ้าตรง 0 หรือเกินจำนวนคาดให้หยุดพร้อมตำแหน่ง

### 3.3 ย้าย API และทางโหลดข้อมูล

| จุดตรวจ | วิธีตัดสินใจและการทดสอบ |
|---|---|
| `Application.LoadLevel` (9 จุดใน main, 1 ใน firstpass), `loadedLevelName` (12 ใน main) | เปลี่ยนเป็น `SceneManager.LoadScene` และ `GetActiveScene().name` เมื่อ semantics ตรง ตรวจชื่อ/index, synchronous vs async, additive, initialization และ `DontDestroyOnLoad` ไม่สร้าง manager ซ้ำหลังกลับเมนู |
| `WWW` / cache / local URI | แยกอ่านไฟล์ท้องถิ่น, ภาพ, เสียง, bundle และ network ก่อนเลือก `Resources`, `UnityWebRequest` หรือ API เฉพาะ รักษา coroutine, error, cancellation และเวลาแจ้งเสร็จ บน Android อย่าใช้ `File.ReadAllBytes` กับ `jar:file://` โดยตรง |
| `AssetBundle.CreateFromMemory` | ระบุ payload จริงก่อน ถ้าเป็น bundle รุ่นเก่าต้องนำข้อมูลกลับมา build สำหรับ Android Unity ใหม่หรือใช้ native assets หากยังเป็น bundle ที่เข้ากันได้จึงพิจารณา `AssetBundle.LoadFromMemory` ไม่เปลี่ยนเพียงชื่อ method |
| `DownloadObbExample`, `GooglePlayDownloader`, `GameManager` | แยกหน้าที่ตรวจความพร้อมเนื้อหาจากสิทธิ์และการเปลี่ยนฉาก ใช้ catalog ที่สร้างจากข้อมูลในแพ็กเกจใหม่ ตรวจทรัพยากรที่ต้องใช้จริงก่อนเข้าเกม ถ้าหายต้องระบุ key และหยุด ห้ามปลอมการซื้อ ใบอนุญาตหรือการดาวน์โหลดสำเร็จ |
| Facebook, Play Games, billing, Prime31, PayPal | ระบุเส้นทางจำเป็น/ไม่จำเป็นจากพฤติกรรมเดิม บริการเสริมที่ไม่พร้อมให้แสดงว่าไม่พร้อมและไม่ค้าง หากจำเป็นต่อสิทธิ์หรือความคืบหน้า ให้หยุดเพื่อหา integration ที่ได้รับอนุญาต ไม่ลบเงื่อนไขทิ้ง |
| เซฟและ settings | สำรวจ `PlayerPrefs`, `persistentDataPath`, ไฟล์เฉพาะ และ version ของ schema ใช้พื้นที่ส่วนตัวของ app ใหม่ คงชื่อ key ที่จำเป็น ตรวจเขียนแล้วอ่านใน process ใหม่ และกรณีข้อมูลเสียโดยไม่ทับเซฟดี |

### 3.4 สื่อ ภาพ และอินพุต

1. **Texture/Sprite:** ตรวจ dimensions, alpha, channels, sRGB/linear, wrap/filter, mipmaps, pivot, pixels per unit, border, atlas และ UV เทียบ ATC ทั้ง 63 ตัวกับภาพอ้างอิง เริ่ม Android ETC2 เมื่อเลือก OpenGL ES 3 และตรวจคุณภาพจริง ใช้ RGBA เฉพาะที่จำเป็น ไม่ขยาย texture ทั้งเกมเป็น raw โดยไม่วัดขนาด
2. **Shader/Material:** inventory shader ทุกตัวที่ถูกใช้และ material properties แยก dummy ออก จับคู่ด้วยลักษณะ transparent/cutout/blend, queue, depth, tint, texture scale/offset ทดสอบขอบภาพโปร่งใส ลำดับซ้อน UI และการเคลื่อนไหว ไม่ใช้เพียงเกณฑ์ “ไม่มีสีชมพู”
3. **Mesh/Animation:** ตรวจ vertex/UV, skin/rig ถ้ามี, legacy Animation เทียบ Animator, clip length, curve path, wrap, frame rate, events และ callback ที่ส่งผลต่อเกม ตรวจเหตุการณ์เกิดตามจำนวนและลำดับ ไม่ใช่แค่เล่นภาพเคลื่อนไหวได้
4. **Audio:** ตรวจจำนวนหลังรวมไฟล์ฐาน 16, channels, sample rate, duration, loop, load type, volume, ภาษาและ key ของบทพูด ถอดรหัสจริงและเทียบช่วงต้น/ท้ายอย่างน้อยหนึ่งตัวอย่างต่อรูปแบบ ระยะเวลาต่างไม่เกินค่าที่มากกว่าระหว่าง 100 ms กับ 1% เป็นเกณฑ์เริ่มต้น ตรวจการซิงก์และเสียงหายแยก
5. **UI/Input:** เทียบ font, glyph, anchor, hitbox, touch เทียบ mouse, ปุ่มย้อนกลับ Android, pause/resume, system bars และ safe area ทดสอบ 16:9 และจอยาวอย่างน้อย 20:9 ห้ามยืด viewport จนตำแหน่งกดเหลื่อม

### 3.5 ตรวจแบบ batch และ Play Mode

เครื่องมือที่จะเขียนในเฟสนี้มี entry point ที่เสนอ `Larry.Editor.Audit.Run` สำหรับอ่านผลหลัง import และ `Larry.Editor.Build.Android` สำหรับเฟส 4 ชื่อเหล่านี้ยังไม่มีอยู่จริง ต้องเป็น static method ที่ Unity เรียกผ่าน `-executeMethod` ได้

1. ทำ batch import แยกจาก audit เพื่อให้ compile/domain reload จบก่อน เปิดเฉพาะสำเนาที่ตรวจแล้ว เก็บ log แยกทุกครั้ง หยุดเมื่อมี compiler error, package resolve error หรือผล audit ไม่ถูกสร้าง แม้ process คืน 0
2. ใช้ `EditorSceneManager.OpenScene` ทีละฉาก ตรวจทุก root รวม inactive, `GameObjectUtility.GetMonoBehavioursWithMissingScriptCount`, `SerializedObject`/`SerializedProperty`, persistent event และการ resolve ของ `AssetDatabase` ทำเช่นเดียวกับ prefab ตรวจ null ที่ตั้งใจเทียบตารางเดิม ไม่บังคับทุก reference ต้องไม่ null
3. ตรวจค่าหลัง Unity deserialize กับข้อ 2.5 รวมชื่อ field ที่เปลี่ยน รักษาชื่อเดิมก่อน ใช้ `FormerlySerializedAs` เมื่อ type รองรับและพิสูจน์ผลได้ ถ้า field เปลี่ยนชนิดต้องมีกฎแปลงค่าและทดสอบเฉพาะ
4. Play Mode เริ่มจาก scene 0 ตาม flow จริง การเปิดห้องเดี่ยวใช้วินิจฉัยเท่านั้น ตรวจเมนู → Tutorial → การโต้ตอบ → ภายนอกบาร์และการเปลี่ยนห้องที่ทำได้จริง มีภาพ, log, active scene และ state ก่อน/หลังแต่ละครั้ง ใช้ display/GPU สำหรับตรวจภาพ ไม่สรุปจาก `-nographics`

**G3**

- [ ] compile errors = 0 ไม่มี missing script/reference ที่จำเป็นหรือ dummy shader ในเส้นทางตัวอย่าง
- [ ] เล่นตาม flow ได้จริง มี input ที่ทำให้ state เปลี่ยน เสียง/ภาพที่ตรวจไม่หาย การเริ่มซ้ำไม่เพิ่ม manager ซ้อน
- [ ] สร้างโปรเจกต์ทดลองใหม่จาก raw export และกฎที่บันทึกแล้วได้โดยไม่ลากแก้ใน Editor ความต่างที่ขึ้นกับ Android ระบุเป็นงาน G4a

## เฟส 4 — พิสูจน์ ARM64 แล้วขยายเป็น APK เดี่ยวทั้งเกม

**เข้า:** G3, Unity ที่เปิดใช้งาน, กุญแจผู้ใช้ที่เตรียมไว้ · **ออก:** APK ทดลองภายใน `.work/`, `build-report.json`, `apk-audit.json`, รายงานเครื่อง ARM64

### 4.1 ติดตั้งเฉพาะส่วนที่ยังขาดในรอบสร้างจริง

```bash
unity --no-pager install-modules -e 6000.3.28f1 -m android --child-modules --dry-run
# หลังตรวจขนาด เงื่อนไขการใช้งาน และได้รับอนุญาตให้ติดตั้งแล้วเท่านั้น
unity --no-pager install-modules -e 6000.3.28f1 -m android --child-modules
```

ตรวจ `Editor/Data/PlaybackEngines/AndroidPlayer` และ `SDK`, `NDK/source.properties`, `OpenJDK/bin/java -version` รวม `platforms/android-36` ตรวจ path ที่ Unity ใช้จริงจาก build log ไม่ใช่แค่ path ใน shell ตรวจสิทธิ์ Unity batch และยอมรับ license ด้วยขั้นตอนทางการ หากขาดให้หยุดใน preflight ไม่ดาวน์โหลดหลาย GB ระหว่างแปลงโดยอัตโนมัติ

1. ทำ smoke build ของ template เปล่า (ไม่รวมเกม) ด้วยค่าข้อ 4.2 ติดตั้งบนเครื่องทดสอบที่เลือก ยืนยันภาพแรกและ log ABI เพื่อแยก toolchain, driver, Gradle และลายเซ็นออกจากปัญหาเกม
2. ใช้ keystore สำหรับงานนี้โดยเฉพาะนอกโปรเจกต์ เตรียมครั้งเดียวผ่าน `keytool` ของ JDK 17 หรือเครื่องมือมาตรฐาน ให้ผู้ใช้ตั้งรหัสผ่านเอง สำรองอย่างปลอดภัย จำกัดการเข้าถึงของไฟล์ บันทึกเฉพาะ alias และ SHA-256 ของ certificate สาธารณะในค่าท้องถิ่น ไม่เก็บรหัสผ่านใน source, arguments, logs, cache หรือรายงาน
3. ใช้ Unity custom keystore ผ่านระบบจัดเก็บข้อมูลลับของเครื่องสำหรับขั้นตอน build เท่านั้น ห้ามส่งความลับไปยัง exporter หรือโค้ดเกมที่ยังไม่ตรวจ ถ้าแยกผู้เซ็นต่างหากให้ใช้ unsigned output ที่รองรับจริง → align → sign → verify เลือกวิธีเดียวต่อ profile ห้ามเซ็นซ้อนหรือแก้ไฟล์หลังเซ็น

### 4.2 ค่าตั้งต้นที่ตัว build ต้องกำหนดและอ่านกลับ

| ค่า | เป้าหมาย |
|---|---|
| BuildTarget / NamedBuildTarget | `Android` / `NamedBuildTarget.Android` |
| ScriptingBackend / Architecture | `ScriptingImplementation.IL2CPP` / `AndroidArchitecture.ARM64` เท่านั้น |
| `EditorUserBuildSettings.buildAppBundle` | `false` |
| `PlayerSettings.Android.splitApplicationBinary` | `false` เพื่อรวมข้อมูลไว้ใน APK |
| `PlayerSettings.Android.buildApkPerCpuArchitecture` | `false` |
| Export Gradle project | ปิดสำหรับเส้นทาง build ตรง ไม่ส่งออกโฟลเดอร์แทน APK |
| Package / version | `local.larry.reloaded.arm64`, `1.50`, เริ่ม `versionCode=449` ของ ID ใหม่ เพิ่มเมื่อออกรุ่นอัปเดต |
| Minimum / target API | 31 / 36 อ่านกลับจาก merged manifest หาก Editor ไม่รองรับให้รายงาน ไม่ลดค่าเงียบ ๆ |
| Graphics | เริ่ม OpenGLES3, Built-in RP ทดสอบ Vulkan แยกเมื่อมีเหตุผล ไม่ใช้ GLES2 เดิม |
| Stripping / AOT | เริ่ม Minimal ที่รองรับกับ IL2CPP; ใช้ `link.xml`/`Preserve` เจาะจง reflection, callback และ generic ที่พิสูจน์ว่าต้องใช้ |
| ฉาก / ข้อมูล | 51 scene paths ตาม mapping ในฉบับเต็ม `Resources` และข้อมูล dynamic ต้องมี catalog ตรวจได้ ไม่ใช้ Play Asset Delivery หรือ remote catalog |
| Release | ปิด development, debugger, profiler, test-only code; ใช้ลายเซ็นที่กำหนด ไม่ fallback เป็น debug key |

ตัวอย่างรูปคำสั่งเมื่อมี Editor methods แล้ว ตัวแปร `PROJECT`, `LOG` ต้องเป็น absolute path ของสำเนาและ log ประจำรอบ:

```bash
EDITOR="$HOME/Unity/Hub/Editor/6000.3.28f1/Editor/Unity"
"$EDITOR" -batchmode -quit -projectPath "$PROJECT" -buildTarget Android \
  -executeMethod Larry.Editor.Audit.Run -logFile "$LOG/audit.log"
"$EDITOR" -batchmode -quit -projectPath "$PROJECT" -buildTarget Android \
  -executeMethod Larry.Editor.Build.Android -logFile "$LOG/build.log"
```

ให้ method เรียก `BuildPipeline.BuildPlayer(BuildPlayerOptions)` ระบุ `scenes`, `target`, `locationPathName`, `options` ชัดเจน ตรวจ `BuildReport.summary.result == BuildResult.Succeeded`, `totalErrors == 0` และไฟล์ใหม่มีขนาดมากกว่า 0 ถ้าไม่ผ่านให้ออก nonzero และบันทึกสาเหตุ ห้ามใช้ APK เก่าที่ค้างอยู่เป็นหลักฐาน

### 4.3 จากตัวอย่างสู่ทั้งเกม

1. **G4a ตัวอย่าง:** ใช้ loader, startup, menu, tutorial, exterior และฉาก/asset ที่ถูกเรียกจริงรวม age verification เมื่อ flow ต้องใช้ เปิด airplane mode ก่อนเปิดครั้งแรกบนเครื่องทดสอบสะอาด กดเมนูและทำให้สถานะ tutorial เปลี่ยน ตรวจเสียงและกลับเข้าเกมได้ เทียบกับ G3
2. หาก Editor ผ่านแต่ IL2CPP ล้ม ให้จำแนกจาก log: `MissingMethodException` → ตรวจ stripping/reflection; `ExecutionEngineException` → AOT/generic; `AndroidJavaException` → class/plugin และ lifecycle; `DllNotFoundException` → native dependency; ภาพชมพู → shader/variant/GPU; ข้อมูลไม่พบ → key/packing/URI ทดสอบแก้ทีละเหตุแล้วสร้างใหม่ ไม่ปิดการตรวจทั้งหมด
3. **G4b ทั้งเกม:** ขยายตาม build index เป็นกลุ่ม `0–8`, `9–16`, `17–30`, `31–38`, `39–44`, `45–50` เพื่อแยกความผิดพลาด ไม่ใช่ลำดับการเล่น ทุกกลุ่มต้องผ่าน object/field audit, dynamic resources, shader/audio และฉากเข้าออก กรณีฉากพึ่ง state ให้ทดสอบด้วย state ที่เข้าถึงจากการเล่นจริง
4. รวมเนื้อหาด้วย Unity build จาก asset ที่นำเข้าใหม่ ไม่ฝังทั้ง OBB ซ้ำข้างข้อมูลที่แปลงแล้ว ตรวจรายงานขนาดต่อกลุ่มและ top assets ถ้า APK ใหญ่เกินที่เครื่องมือติดตั้งรองรับ ให้หาข้อมูลซ้ำและปรับ encoding โดยทดสอบภาพ/เสียงซ้ำ ถ้ายังไม่ได้ให้หยุด ไม่เปลี่ยนเป้าหมายเป็นหลาย APK/OBB/AAB เอง
5. ตรวจ merged manifest: launcher มี `exported` เหมาะสม ไม่มี provider authority ชนของเดิม ไม่ขอ location, broad storage หรือ billing โดยไม่มีเหตุผล ตรวจ Android 15/16 edge-to-edge, back navigation, orientation, audio focus และ resume ตรวจว่าไม่มีหน้าดาวน์โหลดข้อมูลภายนอกใน flow ที่ต้องเล่น

### 4.4 ตรวจ APK ก่อนส่งทดสอบ

กำหนด `APK` เป็นไฟล์ที่เพิ่ง build ในรอบนี้ ไม่ใช่ไฟล์เผยแพร่เก่า:

```bash
SDK="$HOME/Android/Sdk"
BT="$SDK/build-tools/36.0.0"
"$BT/apksigner" verify --verbose --print-certs "$APK"
"$BT/zipalign" -c -P 16 -v 4 "$APK"
"$BT/aapt2" dump badging "$APK"
"$SDK/cmdline-tools/latest/bin/apkanalyzer" manifest print "$APK"
unzip -t "$APK"
unzip -Z1 "$APK" | grep '^lib/'
```

- ตรวจ signer กับ fingerprint ที่ตั้งใจ มีลายเซ็น v2 หรือใหม่กว่าที่ตรวจผ่าน ตรวจ package, version, min/target, launcher, ไม่มี split ที่จำเป็น ไม่มี external OBB, ไม่มี `.aab`, `.apks` หรือ companion APK ที่จำเป็น
- ตรวจทุก native library ไม่ใช่แค่ชื่อโฟลเดอร์ ใช้ `llvm-readelf -h -lW <ไฟล์.so>` จาก `NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/` กับ `.so` ที่แตกแยกไว้ ต้องเป็น ELF64, machine AArch64, มี Unity Player และ `libil2cpp.so` ไม่มี runtime 32 บิต ตรวจ `DT_NEEDED` ว่ามีผู้ให้ dependency ที่ใช้ได้
- ตรวจ `PT_LOAD` ทุก segment มี `p_align` อย่างน้อย `0x4000` และ offset/virtual address สอดคล้องกันที่ 16 KB แยกจากการตรวจ ZIP alignment ด้วย `zipalign` การผ่านอย่างใดอย่างหนึ่งไม่ทดแทนอีกอย่าง ถ้าตกให้เปลี่ยน/rebuild ไลบรารีที่เป็นปัญหา ไม่แก้แค่ header
- ตรวจ content catalog **ใน build จริง** เทียบ source mapping ทุกรายการจำเป็น ตรวจว่าค้น key และโหลดได้ใน runtime ไม่ตัดสินจากชื่อไฟล์เดิมใน ZIP เพราะ Unity อาจแพ็กใหม่ รายงาน omissions และเหตุผลทุกชิ้น

**G4**

- [ ] ผ่าน template smoke และ G4a บน ARM64 จริง ไม่มีการแปล x86/ARM32 มาช่วย
- [ ] G4b มี 51 ฉากตาม mapping, ไม่มี unresolved required asset/field/script; APK เดี่ยวผ่าน signature, ABI, manifest, ZIP และ ELF alignment
- [ ] เก็บ digest, ขนาด, certificate fingerprint, Unity build report, log และรายการข้อแตกต่างไว้ครบ ยังไม่ปล่อยเป็นผลลัพธ์สุดท้ายก่อน G5

## เฟส 5 — ตรวจการเล่นและติดตั้งบน Android รุ่นใหม่

**เข้า:** APK release candidate ที่ตรวจแล้ว, baseline, เครื่องทดสอบที่อนุญาต · **ออก:** `devices.json`, `cases.jsonl`, ภาพและ log เฉพาะเกม, `differences.json`, `acceptance.json`

### 5.1 เตรียมชุดอุปกรณ์

| อุปกรณ์ | หน้าที่ | สิ่งที่ใช้แทนไม่ได้ |
|---|---|---|
| `Larry_API_29_x86` Android 10 | ต้นฉบับ 32-bit + OBB เป็นตัวเทียบ | ไม่พิสูจน์ ARM64 ห้ามแก้ข้อมูลเดิม |
| Android 15 หรือ 16 ARM64 จริง | ติดตั้งใหม่ เปิดออฟไลน์ GPU, touch, audio, save | ต้องมีอย่างน้อยหนึ่งเครื่องที่ไม่มี ABI 32-bit สำหรับเกณฑ์หลัก |
| Android อีก API ระหว่าง 35/36 | ตรวจความต่างระบบและจอ | หากไม่มี ให้ระบุรุ่นนั้นยังไม่ผ่าน ไม่รายงานครอบคลุมทั้งสอง |
| ARM64 page size 16 KB | ยืนยัน native runtime โดยไม่อาศัย compatibility mode | ใช้เครื่องเดียวกับด้านบนได้หากวัดจริงเป็น 16384; emulator ที่รองรับใช้เสริมได้ |

เลือก serial โดยผู้ทดสอบ ไม่เลือกเครื่องแรกเอง ห้าม uninstall หรือ clear app เดิมโดยอัตโนมัติ ใช้เครื่อง/โปรไฟล์ทดสอบที่ไม่มี package ใหม่และไม่มี OBB ของเกมทั้งสอง ID ห้ามใช้เครื่องอ้างอิงเป็นเป้าติดตั้ง

```bash
ADB="$HOME/Android/Sdk/platform-tools/adb"
"$ADB" devices -l
"$ADB" -s "$SERIAL" shell getprop ro.build.version.sdk
"$ADB" -s "$SERIAL" shell getprop ro.product.cpu.abilist
"$ADB" -s "$SERIAL" shell getprop ro.product.cpu.abilist32
"$ADB" -s "$SERIAL" shell getconf PAGE_SIZE
"$ADB" -s "$SERIAL" shell pm path local.larry.reloaded.arm64
# ต่อเมื่อยืนยันว่าเลือกเครื่องถูกและอนุญาตให้ติดตั้งรอบทดสอบแล้ว
"$ADB" -s "$SERIAL" install "$APK"
"$ADB" -s "$SERIAL" shell pm path local.larry.reloaded.arm64
"$ADB" -s "$SERIAL" shell dumpsys package local.larry.reloaded.arm64
```

ต้องเห็น `arm64-v8a`, ไม่มี 32-bit ABI ในเครื่องที่ใช้พิสูจน์ 64-bit-only, ค่า page size ของแต่ละเครื่อง, ติดตั้ง `Success` โดยไม่ใช้ `-g`, bypass flags หรือ `install-multiple` หลังติดตั้งตรวจ base APK เดียวและ ABI ที่ระบบเลือกจริง หาก storage ถูกจำกัดจนอ่าน OBB ไม่ได้ ให้ใช้โปรไฟล์สะอาดที่ทราบประวัติ ไม่สรุปจาก permission denied

### 5.2 ชุดทดสอบที่ต้องบันทึก

| ID | เงื่อนไขและการกระทำ | ผลที่ต้องได้ |
|---|---|---|
| T01 | ติดตั้งบนเครื่องสะอาด ปิด Wi-Fi และ mobile data ก่อนเปิดครั้งแรก | ผ่านหน้าที่ต้องทำตามปกติถึงเมนู ไม่มีดาวน์โหลด OBB, crash, ANR หรือวนรอ service |
| T02 | ปิด process และเปิดใหม่ 3 ครั้ง แยกเวลาโต้ตอบของผู้ใช้ออกจากเวลารอ | ถึงเมนูครบ 3/3 เก็บเวลาแต่ละครั้ง ตั้ง timeout วินิจฉัย 120 วินาทีต่อการเปิด หากเกินต้องสืบสาเหตุ |
| T03 | เลือก Tutorial แตะเป้าหมายจริง ต่อไปยังภายนอกบาร์และฉากถัดไปตามเกม | input ทำให้ state เปลี่ยน ถูกห้อง UI ไม่เหลื่อม ไม่มีการข้ามเงื่อนไข |
| T04 | เทียบเฟรมที่หยุดนิ่งกับ baseline ที่ aspect เดียวกัน แล้วทดสอบจอยาว | ข้อความครบ ไม่ถูกบัง สี/alpha/ลำดับภาพถูกต้อง กดปุ่มริมจอได้ บันทึกภาพคู่และพื้นที่ที่ต่าง |
| T05 | เล่นบทพูด เพลง เสียงเอฟเฟกต์ เปลี่ยนห้องแล้วกลับ | ไม่มีเสียงหาย เล่นซ้อนผิดปกติ หรือ animation event ขาด ตรวจอย่างน้อยหนึ่งกรณีต่อชนิด/ภาษาที่รองรับ |
| T06 | เก็บของ เปลี่ยน state เซฟ ปิด process เปิดใหม่และโหลด | ห้อง ไอเทม flag ที่สังเกตได้ และ settings ตรงก่อนปิด ไม่ใช้เซฟจาก package เดิม |
| T07 | พักแอป/กลับ 5 รอบ ล็อกจอแล้วกลับ ทดสอบ Back และ audio focus | ไม่จอดำ เสียงไม่ซ้อน อินพุตไม่ค้าง เซฟไม่เสีย |
| T08 | สลับสองห้องที่ย้อนกลับได้ 10 รอบ เก็บ `dumpsys meminfo` หลัง warm-up และทุกคู่รอบ | ไม่มี crash/OOM/ANR จำนวน manager ไม่เพิ่ม หาก memory เพิ่มติดต่อกันให้ตรวจ retention ก่อนอนุมัติ |
| T09 | ทดสอบทุก scene ด้วย state ที่เหมาะสม และเล่นเส้นทางหลักตั้งแต่ต้นจนจบอย่างน้อยหนึ่งรอบแบบออฟไลน์ | เก็บ transition log, checkpoint หลักและผลจบจริง แยกฉาก optional/test ที่ไม่อยู่ใน flow พร้อมหลักฐาน ไม่ถือว่าเปิด scene ได้เท่ากับเล่นจบ |
| T10 | ใช้ APK รอบสร้างใหม่ ID และ signer เดิม ติดตั้งอัปเดตเฉพาะแอปทดสอบหลังอนุญาต | ไม่ต้องถอนติดตั้ง เซฟ T06 ยังอ่านได้ หากย้าย schema ต้องมีการทดสอบ migration |
| T11 | ไม่มีบริการเสริม/ผู้ใช้ปฏิเสธ permission ที่ไม่จำเป็น | ไม่เรียกซื้อจริง ไม่รายงานสิทธิ์ปลอม ไม่ค้างและไม่เปลี่ยนความคืบหน้าผิดเงื่อนไข |
| T12 | ทดสอบรุ่น release บน ARM64 16 KB โดยเปิดใหม่ เข้า Tutorial เปลี่ยนห้อง เซฟและเปิดซ้ำ | ไม่เกิด linker error, alignment warning หรืออาศัยโหมด compatibility |

เก็บ log เฉพาะ package/PID ขณะรันและข้อมูลการออกจาก process เมื่อ crash ไม่ล้าง logcat ทั้งเครื่อง ไม่เผยแพร่ภาพ/เสียงหรือข้อมูลผู้ใช้ สำหรับกรณีเทียบภาพ ใช้จุด state เดียวกัน crop เฉพาะ viewport และบันทึกความต่างของข้อความ/ปุ่มแยกจาก animation ไม่ใช้คะแนน pixel similarity ตัดสินว่าเล่นได้

**ระดับข้อผิดพลาด:** P0 = ติดตั้ง/เปิดไม่ได้, crash/ANR, เซฟเสีย, ไปต่อไม่ได้, ข้อมูลต้องโหลดเพิ่ม, ตรวจสิทธิ์ผิด; P1 = ฟังก์ชันหลัก ภาพ เสียง หรือการควบคุมผิดจนเล่นไม่ตรงต้นฉบับ; P2 = ความต่างเล็กน้อยที่ไม่กระทบการเล่น มีหลักฐานและผู้ใช้ยอมรับ แต่ละรายการมีอุปกรณ์, APK digest, ขั้นตอนทำซ้ำ, expected/actual, ผู้รับผิดชอบตามเฟส และผล retest

**G5**

- [ ] T01–T12 มีผลจริงตามอุปกรณ์ที่เกี่ยวข้อง ไม่ใช้ `NOT_TESTED` เป็น PASS ระบุชัดว่า API ใดผ่านแล้ว
- [ ] ไม่มี P0/P1 ค้าง มีบัญชีทุกฉากและอย่างน้อยหนึ่งเส้นทางเล่นจนจบจริงบน ARM64 ไม่ใช้ผลจาก Editor แทน
- [ ] APK เดียวติดตั้งและเล่นได้ตั้งแต่เปิดครั้งแรกโดยไม่มี OBB ภายนอกหรือดาวน์โหลดเนื้อหา ข้อแตกต่าง P2 ถูกบันทึกและยอมรับ

## เฟส 6 — ทำกระบวนการที่ผ่านแล้วให้เป็นคำสั่งเดียว

**เริ่มเมื่อ:** ผ่าน G1–G5 หรือมีการอนุมัติให้ทำรุ่นทดลองที่ระบุข้อจำกัดอย่างชัดเจน **ไม่สร้าง `convert.sh` ในงานเขียนแผนครั้งนี้**

### 6.1 แบ่งหน้าที่และป้องกันการพึ่งไฟล์วิจัย

- `convert.sh` ในอนาคตเป็นจุดเข้าเดียว รับ positional argument หนึ่งค่า ส่ง path โดยรักษาอักขระทุกตัวให้ตัวประสานงาน Python ในสภาพแวดล้อมที่ล็อกรุ่น ไม่ใช้ `eval` หรือสร้าง shell string จากชื่อไฟล์ เรียกจาก working directory ใดก็ได้
- ตัวประสานงานเรียกโปรแกรมด้วย argument list ตรวจ exit code, timeout และผลที่ต้องมีจริง อ่านเฉพาะ profile ตรง digest ไม่รันคำสั่งจาก manifest ในเกม ใช้ Unity Editor methods ที่ผ่านการตรวจแล้วสำหรับ import/audit/build
- ในตัวแปลงสุดท้ายให้ใช้เฉพาะเครื่องมือที่จำเป็นต่อการสร้างจริง REA ใช้ยืนยัน metadata ระหว่างวิจัย ไม่บังคับติดตั้ง REA server ถ้ากฎและตัวตรวจที่ตรึงไว้ทำงานได้ครบโดยไม่ต้องวิเคราะห์ซ้ำ ห้ามใช้ AI, agent, การแก้มือ, การค้นเว็บหรือการดาวน์โหลดไฟล์เกมระหว่างแปลง
- สิ่งที่อยู่กับเครื่องมือได้: template ว่าง, กฎแปลงที่เขียนเอง, schema, ค่า hash และชื่อ logical ที่จำเป็น, test fixture จำลอง สิ่งที่ต้องได้จาก input ทุกครั้ง: เกม โค้ดต้นทางที่กู้ขึ้นระหว่างงาน ภาพ เสียง ฉาก และเนื้อหาอื่น ไม่มีการแจกสำเนาแฝงหรืออาศัย `.work/` จากผู้พัฒนา

### 6.2 สัญญาระหว่างขั้นตอน

| Stage | รับ → ส่ง | หยุดเมื่อ / exit code ที่เสนอ |
|---|---|---|
| `preflight` | path, profile, toolchain, signing readiness → `environment.json` | argument ผิด `2`, เครื่องมือ/พื้นที่/license ไม่พร้อม `10` |
| `verify-input` | XAPK → `input.json` | digest, manifest หรือ ZIP ไม่ผ่าน `20` |
| `stage-data` | archive → raw แยก + Data ที่รวม split + inventory | path ไม่ปลอดภัย, overflow, split หาย, header ผิด `21` |
| `index` | Data + DLL → scene/object/stream maps | schema, identity หรือข้อมูลจำเป็นไม่ครบ `30` |
| `recover` | staging → export และ mapping | export ล้ม, stub, mapping คลุมเครือ `31` |
| `migrate` | template + export + profile → project | rule count ผิดหรือการเปลี่ยนค่าผิด `40` |
| `audit` | project → editor audit | compile, missing script, field, shader หรือ scene audit ไม่ผ่าน `41` |
| `build` | project + Android toolchain → candidate + BuildReport | Gradle/IL2CPP/Unity ล้ม `50` |
| `sign-and-check` | candidate + signer → APK ที่ตรวจแล้ว | signer ผิด/ไม่พร้อม `51`, ABI, page size, content หรือ manifest ผิด `52` |
| `publish` | APK ผ่าน → final path + digest ในรายงาน | กำลังรันชนกัน, เขียน/ย้าย/ตรวจซ้ำไม่ได้ `60` |

ถ้า Unity เซ็นระหว่าง build ขั้น `sign-and-check` ทำเฉพาะตรวจลายเซ็น ไม่เซ็นซ้ำ การทดสอบมือถือทั้งเกมเป็นเกณฑ์อนุมัติ **รุ่นของเครื่องมือ** ไม่บังคับเสียบมือถือหรือเล่นเกมระหว่างการแปลงแต่ละครั้ง สรุปรอบแปลงแยก `package_verified` จาก `device_tested` เสมอ

### 6.3 ข้อกำหนดด้านความเชื่อถือได้

1. เลือก `run-id` ไม่ซ้ำ ตรวจ lock ของ output สร้าง workdir ส่วนตัว รายงานต่อ stage มี `schemaVersion, runId, stage, startedAt, durationMs, inputDigest, toolVersions, ruleVersion, status, counts, errors, outputDigests` ระบุ path แบบ relative ปิดบังข้อมูลลับและไม่พิมพ์ environment ทั้งก้อน
2. ใช้ clean run เป็นค่าเริ่มต้น ไม่ทำระบบ cache เพิ่มจนวัดว่าจำเป็น ถ้าต้องมีให้ key ครอบคลุม input + toolchain + config + template + rules และตรวจ hash ของผลก่อนใช้ ไม่ reuse งานค้างหรือผลที่ไม่ผ่าน
3. เขียน candidate ลงพื้นที่งาน filesystem เดียวกับ output ตรวจครบแล้ว publish ด้วย atomic rename ภายใต้ lock เท่านั้น ถ้ามีผลเก่าที่ถูกต้องและอินพุตที่รู้จัก ให้แจ้งว่าแทนที่เมื่อรอบใหม่ผ่านเท่านั้น หากปลายทางเป็น symlink/ไฟล์ที่ไม่รู้จักให้หยุด เมื่อรอบใหม่ล้มไม่ทำลายผลเก่าหรือชี้ว่าผลเก่าคือของรอบนี้
4. หาก timeout, ยกเลิก, ดิสก์เต็ม หรือ child ล้ม ให้หยุด child เฉพาะที่เริ่มเอง ปิด handle ปลด lock เก็บรายงานความผิดพลาดพร้อมแนวทางแก้ ลบเฉพาะพื้นที่รอบที่ตรวจเจ้าของได้และไฟล์ชั่วคราวที่สร้างเอง ห้ามลบ input, AVD, project root, key หรือหลักฐานเดิม ห้ามใช้คำสั่งลบกว้างโดยอิง path ที่ผู้ใช้ส่งมา
5. ความสำเร็จคืน `0` พร้อม path, SHA-256, ขนาด, package, version, ABI และที่อยู่รายงาน ความล้มเหลวคืน nonzero พร้อม `stage, cause, nextAction, reportPath` ไม่แสดงข้อความพร้อมติดตั้ง หากไม่ได้ทดสอบบนมือถือในรอบนั้นให้ระบุว่าเป็นผลตรวจแพ็กเกจเท่านั้น

### 6.4 ทดสอบตัวแปลงก่อนส่งมอบ

| กรณี | วิธีจัดฉาก | เกณฑ์ |
|---|---|---|
| Clean A | เครื่องมือ + dependencies ที่เตรียมไว้ + XAPK เท่านั้น ใน workspace ใหม่ ไม่มี APK แยก, `apk-unpacked`, evidence, export หรือ project เดิม | คำสั่งเดียว ไม่มี prompt ระหว่างแปลง ได้ APK เดียวผ่าน 4.4 |
| Clean B | workspace ใหม่อีกแห่ง เปลี่ยนชื่อไฟล์ให้มีช่องว่าง `+` และอักษรไทย เรียกจาก directory อื่น ใช้ key เดิม | เทียบ canonical inventory, scene order, content keys, assembly coverage, signer และ ABI ตรงรอบ A ทดสอบ T01–T03, T06, T10 ซ้ำ |
| Input ผิด | สำเนาทดสอบ truncated, digest ผิด, package ผิด, ไม่มี OBB, คนละ version | หยุดที่ verify-input ไม่มีผลสำเร็จและไม่แก้ต้นฉบับ |
| Test fixture ภายใน | ZIP จำลอง path หลุด, ชื่อชน, split 2/10 เรียงผิด, ชิ้นหาย, stream เกินขอบเขต, สองไฟล์มี pathID ซ้ำ | ทดสอบตัวอ่านโดยตรงเพราะ digest ด้านหน้าจะปฏิเสธก่อนถึง parser ไม่ปิด digest check ในเส้นทางใช้งานจริง |
| Recovery ผิด | fixture มี class ไม่ตรง, tree อ่านได้แค่หัว, field หาย, GUID ชน, stub หรือ dummy shader ใช้งานจริง | ระบุไฟล์/วัตถุ/ฟิลด์ที่ผิด ไม่ปล่อย candidate |
| สภาพแวดล้อมผิด | ขาด module, license, key, tool version ผิด, disk เต็ม, export timeout, Unity ออก 0 แต่ไม่มีรายงาน | รหัสผิดพลาดตรงขั้น ไม่มีความลับใน log ไม่มี child ค้าง |
| ผลลัพธ์ผิด | fixture ลายเซ็นผิด, ELF32 แอบอยู่, alignment ผิด, ต้องพึ่ง split/OBB | ไม่ publish แม้ Unity รายงาน build สำเร็จ |
| การกู้จากความล้มเหลว | ยกเลิกกลางรอบ รันชนกัน แล้วเริ่มใหม่ | ผลดีเดิมยังอยู่ อินพุต hash เดิม lock ไม่ค้าง รอบใหม่ไม่หยิบงานเก่า |

บันทึกเวลาจริงและ peak disk/RSS ต่อ stage จากสอง clean runs ปรับเกณฑ์ preflight และ timeout ให้มีระยะเผื่อ อัปเดตวิธีเตรียมเครื่องครั้งเดียวพร้อมรุ่นที่พิสูจน์แล้ว หากเปลี่ยน Unity, exporter, กฎทรัพยากร, signing หรือ Android target ให้ตรวจ G2–G5 ที่ได้รับผลกระทบซ้ำก่อนอนุมัติรุ่นใหม่

**G6 / Definition of Done**

- [ ] ผู้ใช้เตรียมเครื่องครั้งเดียว จากนั้นระบุเพียง XAPK หนึ่งไฟล์ รันคำสั่งเดียวแบบไม่ต้องตอบคำถามและไม่ต้องเปิด Unity เอง
- [ ] Clean A และ Clean B ผ่าน ไม่มี dependency ซ่อนอยู่ในโฟลเดอร์เดิม ไม่มีเกมหรือโค้ดกู้คืนบรรจุอยู่ในตัวเครื่องมือ
- [ ] APK จากตัวแปลงจริงผ่าน G4 และทดสอบ G5 กับรุ่นที่จะส่งมอบ ไม่ใช้ผลของ prototype มาแทน
- [ ] ติดตั้งบน ARM64-only ได้โดยไม่ใช้ OBB หรือดาวน์โหลดข้อมูลเกม เล่นจนจบ เซฟ/โหลดและอัปเดตได้ตามเกณฑ์ มีรายงานรุ่น Android และข้อจำกัดจริง
- [ ] ทดสอบกรณีล้มเหลวแล้ว ต้นฉบับและ AVD อ้างอิงไม่เปลี่ยน ไม่มีการเผยแพร่โดยอัตโนมัติ

## รายการงานเปิดสำหรับเริ่มพัฒนาครั้งถัดไป

| ลำดับ | ลงมือทำ | สิ่งที่ต้องส่งกลับก่อนปิดงาน |
|---:|---|---|
| 1 | **เสร็จแล้ว (G1):** ตรวจต้นฉบับและ toolchain ตาม 1.1–1.2 | digest สามค่า, เวอร์ชัน, พื้นที่, รายการที่ขาด |
| 2 | **เสร็จแล้ว (G1):** สร้างบัญชี logical files และ scene map จาก XAPK จริง | จำนวนตาม 1.3, ผลตรวจ collision, 51 scene paths |
| 3 | ทำ index ไฟล์ฐาน 16 ทั้งหมดและตรวจ resource pointers | สรุปประเภทวัตถุเพิ่มเติม ยอด MonoBehaviour ใหม่ และ stream ที่อ้างถึงไม่ได้ |
| 4 | พิสูจน์ type tree กับ 50 คลาสก่อนขยายเป็น 368 instances | ตาราง full-read/failed แยกจาก header-only พร้อมตัวอย่าง field และปลายทาง |
| 5 | ทดลอง AssetRipper ตาม 2.4 ในที่แยก เปรียบเทียบกับข้อ 4 | ยอด mapping จริง รายการ shader/stub และคำตัดสิน G2a/G2b |

**คำตัดสินเมื่อจบรอบกู้ข้อมูล:** `GO` เมื่อข้อมูลสำคัญของเส้นทางตัวอย่างกู้และตรวจเทียบได้, `RETRY` เมื่อรู้ชนิดข้อมูลที่เสียและมีวิธีทดลองแก้เฉพาะจุด, `BLOCKED` เมื่อขาดข้อมูลหรือสิทธิ์ที่จำเป็น ระบุหลักฐานและสิ่งที่ต้องขอเพิ่มก่อนลงทุนกับเฟสถัดไป

## เอกสารอ้างอิงที่ผูกกับการตัดสินใจ

- [UnityPy 1.25.2 และ extra สำหรับ type tree](https://pypi.org/project/UnityPy/1.25.2/) · [API และตัวอย่างการตั้ง generator](https://github.com/K0lb3/UnityPy#readme) · [TypeTreeGeneratorAPI 0.0.10](https://pypi.org/project/TypeTreeGeneratorAPI/0.0.10/)
- [AssetRipper release 2.0.0](https://github.com/AssetRipper/AssetRipper/releases/tag/2.0.0) · [arguments](https://github.com/AssetRipper/AssetRipper/blob/2.0.0/Source/AssetRipper.GUI.Web/Arguments.cs) · [HTTP routes](https://github.com/AssetRipper/AssetRipper/blob/2.0.0/Source/AssetRipper.GUI.Web/WebApplicationLauncher.cs) · [form fields](https://github.com/AssetRipper/AssetRipper/blob/2.0.0/Source/AssetRipper.GUI.Web/Pages/Commands.cs) · [เงื่อนไขโฟลเดอร์ปลายทาง](https://github.com/AssetRipper/AssetRipper/blob/2.0.0/Source/AssetRipper.GUI.Web/GameFileLoader.cs) · [ค่า export เริ่มต้น](https://github.com/AssetRipper/AssetRipper/blob/2.0.0/Source/AssetRipper.Export/Configuration/ExportSettings.cs)
- [Unity 6000.3: SDK, NDK, JDK ที่รองรับ](https://docs.unity3d.com/6000.3/Documentation/Manual/android-supported-dependency-versions.html) · [BuildPipeline.BuildPlayer](https://docs.unity3d.com/6000.3/Documentation/ScriptReference/BuildPipeline.BuildPlayer.html) · [splitApplicationBinary](https://docs.unity3d.com/6000.3/Documentation/ScriptReference/PlayerSettings.Android-splitApplicationBinary.html) · [buildApkPerCpuArchitecture](https://docs.unity3d.com/6000.3/Documentation/ScriptReference/PlayerSettings.Android-buildApkPerCpuArchitecture.html)
- [Android ABI 64-bit](https://developer.android.com/google/play/requirements/64-bit) · [ตรวจ page size 16 KB](https://developer.android.com/guide/practices/page-sizes) · [zipalign](https://developer.android.com/tools/zipalign) · [apksigner](https://developer.android.com/tools/apksigner) · [APK expansion files](https://developer.android.com/google/play/expansion-files)
