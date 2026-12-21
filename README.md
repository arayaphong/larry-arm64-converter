# Larry ARM64 Converter

โครงการทดลองสร้างเครื่องมือสำหรับ **Leisure Suit Larry: Reloaded 1.50 (449)** โดยเฉพาะ เป้าหมายคือรับ XAPK ที่ผู้ใช้มีสิทธิ์ใช้งาน แล้วสร้าง APK `arm64-v8a` ที่เซ็นแล้วเพียงไฟล์เดียว ไม่ต้องแยกติดตั้ง OBB หรือดาวน์โหลดเนื้อหาเกมเพิ่ม

**สถานะ: ผ่านเฟส 2 (G2a และ G2b)** ตรวจโปรเจกต์ Unity ที่กู้ได้แบบ static แล้ว ยังไม่มีตัวแปลงให้เรียกใช้หรือ APK ให้ดาวน์โหลด การทดสอบเมนูและ Tutorial ที่ผ่านแล้วเป็นผลจากเกมต้นฉบับ 32 บิต ไม่ใช่รุ่น ARM64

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
