# Larry ARM64 Converter

โครงการทดลองสร้างเครื่องมือสำหรับ **Leisure Suit Larry: Reloaded 1.50 (449)** โดยเฉพาะ เป้าหมายคือรับ XAPK ที่ผู้ใช้มีสิทธิ์ใช้งาน แล้วสร้าง APK `arm64-v8a` ที่เซ็นแล้วเพียงไฟล์เดียว ไม่ต้องแยกติดตั้ง OBB หรือดาวน์โหลดเนื้อหาเกมเพิ่ม

**สถานะ: ผ่าน G1 (ตรวจต้นฉบับและเก็บข้อมูลอ้างอิง)** ยังไม่มีตัวแปลงให้เรียกใช้หรือ APK ให้ดาวน์โหลด การทดสอบเมนูและ Tutorial ที่ผ่านแล้วเป็นผลจากเกมต้นฉบับ 32 บิต ไม่ใช่รุ่น ARM64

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
