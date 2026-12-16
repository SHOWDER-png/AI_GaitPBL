# ต่อและควบคุมบอร์ด FRDM-i.MX95 ทีละขั้น

คู่มือนี้ใช้กับ Mac และอิมเมจของบอร์ดที่ตั้งค่าไว้ตอน 29 พ.ย. 2026 (Wi-Fi จะต่อเองตอนเปิดเครื่อง และบอร์ดคอมไพล์แอปเองได้)
คำสั่งทั้งหมดรันจากโฟลเดอร์ราก (root) ของ repo บน Mac

## 0. เตรียมครั้งแรก (ทำครั้งเดียว)

```
python3 -m venv ~/.venv-imx && ~/.venv-imx/bin/pip install pyserial
```
จากนี้ทุกคำสั่งที่ขึ้นต้นด้วย `~/.venv-imx/bin/python` คือการใช้ Python ตัวนี้

## 1. ต่อสายฮาร์ดแวร์

| สาย | ต่อที่ | หมายเหตุ |
|---|---|---|
| ไฟเลี้ยง | USB-C ช่อง POWER | ต้องใช้หัวชาร์จ **USB-PD 65 W ขึ้นไป** ถ้าไฟไม่พอบอร์ดจะรีเซ็ตเองทุก 2-3 วินาที |
| สาย debug | USB-C ช่อง DEBUG ต่อเข้า Mac | บน Mac จะเห็นเป็น 4 พอร์ต `/dev/cu.usbmodem0123456789{1,3,5,7}` พอร์ตแรก (`...891`) คือ Linux console |
| กล้อง | OS08A20 ที่ MIPI CSI1 | |
| จอ | HDMI | บอร์ดส่งภาพแค่ 1920x1080 จอ Lenovo L1950wD ย่อภาพมาแสดงให้เองได้ |

เช็กว่า Mac เห็นบอร์ดแล้ว: `ls /dev/cu.usbmodem*` ต้องขึ้น 4 พอร์ต

## 2. เข้า console ผ่านสาย USB (ใช้ได้ตลอด แม้ไม่มีเน็ต)

**แบบพิมพ์เอง:**
```
~/.venv-imx/bin/python -m serial.tools.miniterm /dev/cu.usbmodem01234567891 115200
```
กด Enter แล้วถ้าขึ้น `login:` ให้พิมพ์ `root` (ไม่มีรหัสผ่าน) ออกจากโปรแกรมด้วย **Ctrl-]**
- ไม่แนะนำ `screen` บน Mac เพราะเจอปัญหา "Sorry, could not find a PTY" ได้
- ถ้าพิมพ์แล้วไม่ขึ้นตัวอักษร ให้พิมพ์ `stty echo` (มองไม่เห็นตอนพิมพ์ เป็นเรื่องปกติ) แล้วกด Enter
- เปิด console ค้างไว้ได้ทีละโปรแกรมเท่านั้น ถ้า miniterm เปิดอยู่ สคริปต์อื่นจะใช้สายนี้ไม่ได้

**แบบสั่งคำสั่งเดียวจากสคริปต์** (ใช้ใน automation ได้):
```
~/.venv-imx/bin/python nxp-edge/vision/board/imx_serial.py run 'uptime; ip -4 -br addr show mlan0'
~/.venv-imx/bin/python nxp-edge/vision/board/imx_serial.py push local.file /root/gait/local.file   # ~7 KB/s
~/.venv-imx/bin/python nxp-edge/vision/board/imx_serial.py pull /root/gait/x.json x.json
```

## 3. ต่อ Wi-Fi (ทำครั้งแรก หรือเมื่อเปลี่ยน hotspot หรือรหัส)

ใช้ **hotspot มือถือ** ที่ใช้แค่รหัสผ่าน ใช้ Wi-Fi มหาลัยที่ต้องใส่ username ไม่ได้ (เช่น KMITL-HiSpeed ต่อได้แต่ไม่ได้ IP)

1. iPhone: Settings → **Personal Hotspot** → เปิด **Allow Others to Join** และ **Maximize Compatibility** แล้ว**เปิดหน้านี้ค้างไว้** (ถ้าปิด Allow Others to Join บอร์ดจะโดนปฏิเสธแม้รหัสถูก)
2. ให้ **Mac ต่อ hotspot เดียวกัน**
3. เปลี่ยนคีย์บอร์ด Mac เป็น**ภาษาอังกฤษ** แล้วรัน:
   ```
   ~/.venv-imx/bin/python nxp-edge/vision/board/wifi_join.py
   ```
4. เลือกหมายเลขของ hotspot แล้วพิมพ์รหัส (ไม่ขึ้นบนจอตอนพิมพ์) รหัสจริงไม่ถูกส่งไปที่บอร์ด สคริปต์ส่งไปแค่ค่าที่แปลงแล้ว
5. ต้องขึ้น `Connected. Board IP address: 10.x.x.x`

จากนั้นบอร์ด**ต่อเองทุกครั้งที่เปิดเครื่อง** ผ่าน service `wpa_supplicant@mlan0` และ `gait-wifi-dhcp` ไม่ต้องรันข้อ 3 ซ้ำ จนกว่าจะเปลี่ยนชื่อหรือรหัส hotspot

## 4. หา IP ของบอร์ด

IP อาจเปลี่ยนเมื่อ hotspot เปิดใหม่ ดูผ่านสาย USB ได้เสมอ:
```
~/.venv-imx/bin/python nxp-edge/vision/board/imx_serial.py run 'ip -4 -br addr show mlan0'
```

## 5. ควบคุมบอร์ดผ่าน Wi-Fi (เร็วกว่าสาย USB หลายร้อยเท่า)

```
ssh root@<IP>                                   # เข้า shell (ไม่มีรหัสผ่าน)
scp model.onnx root@<IP>:/root/gait/Camera/models/   # ส่งไฟล์ไปบอร์ด
scp root@<IP>:/root/gait/Camera/results/x.json .     # ดึงไฟล์กลับ
```
ถ้า ssh ขึ้น `Operation timed out` ให้ทำทีละข้อ:
1. ดูว่าหน้า Personal Hotspot ยังเปิดอยู่ไหม
2. Mac ยังอยู่ใน hotspot เดียวกันไหม
3. ดู IP ใหม่ตามข้อ 4
4. ถ้ายังไม่ได้ ให้ใช้สาย USB ไปก่อน (ข้อ 2)

## 6. งานประจำบนบอร์ด

โค้ดและไฟล์อยู่ที่ `/root/gait` (`Camera/`, `analysis/`, `edge_receiver/`, `imx95_sdk/`; ยังเป็นชื่อโฟลเดอร์เดิมบนบอร์ด)

```
cd /root/gait/Camera
# คอมไพล์ใหม่หลังแก้โค้ด (ประมาณ 90 วินาที) รายละเอียดใน BOARD_BUILD.md
cmake --build build -j6
# รันเทสต์ทั้งหมด
(cd build && GAIT_MODEL=models/yolov8n-pose-int8-head_fp32.onnx ctest)
# รันแอปจากกล้อง ไม่เปิดหน้าต่าง 30 วินาที
export LIBCAMERA_PIPELINES_MATCH_LIST=nxp/neo
GAIT_MODEL=models/yolov8n-pose-int8-head_fp32.onnx ./build/posture_detection --headless --seconds 30 --stats live.json
# รันแอปแบบแสดงบนจอ HDMI ต้องรันจาก shell ที่ส่งภาพเข้า Weston ได้
export XDG_RUNTIME_DIR=/run/user/0 WAYLAND_DISPLAY=wayland-0
GAIT_MODEL=models/yolov8n-pose-int8-head_fp32.onnx ./build/posture_detection
# สคริปต์ทดสอบ
sh board/camera_pipeline_test.sh      # ทดสอบท่อกล้อง (ไม่ต้องมีคน)
sh board/live_walk_test.sh            # ทดสอบเดินจริง (ต้องมีคน 1 คน) ดู HUMAN_STEPS.md
sh board/thermal_stress.sh 1800       # ทดสอบความร้อน 30 นาที
```
ใช้โมเดล **INT8** เสมอ (`yolov8n-pose-int8-head_fp32.onnx`) เพราะโมเดล FP32 ช้าเกินบน CPU ของบอร์ด ทุกเฟรมจะถูกตัดเป็น STALE

ทดสอบว่าจอแสดงภาพจากบอร์ด (ขึ้นแถบสี 20 วินาที):
```
XDG_RUNTIME_DIR=/run/user/0 WAYLAND_DISPLAY=wayland-0 timeout 20 gst-launch-1.0 -q videotestsrc pattern=smpte ! waylandsink fullscreen=true
```

## 7. รีบูต / ปิดเครื่อง

```
ssh root@<IP> systemctl reboot        # หรือ poweroff
```
หลังรีบูตประมาณ 1 นาที Wi-Fi จะกลับมาเอง IP อาจเปลี่ยน ให้ดูตามข้อ 4

## 8. ข้อควรระวัง

- **อย่าแก้ค่า `cma=` ใน U-Boot:** หน่วยความจำส่วนนี้ต้องอยู่ช่วงต่ำกว่า 4 GB ซึ่งว่างติดกันมากสุดประมาณ 1.5 GB ถ้าขอมากกว่านี้ kernel จะจองได้ 0 MB แล้วกล้องกับจอจะใช้ไม่ได้ (ลองแล้วเมื่อ 29 พ.ย. และคืนค่าเดิมแล้ว ดู SCRUM-194)
- ถ้าบูตเข้า Linux ไม่ได้: ต่อ console ตามข้อ 2 แล้วกดปุ่มใดก็ได้ตอนขึ้น `Hit any key to stop autoboot` เพื่อเข้า U-Boot (`u-boot=>`) ค่าเริ่มต้นที่ถูกต้องคือ
  `mmcargs=setenv bootargs ${jh_clk} ${mcore_args} console=${console} root=${mmcroot}`
- นาฬิกาบอร์ด: ถ้าเวลาผิดหลังถอดไฟนาน ให้ต่อ Wi-Fi แล้วรอ NTP ตั้งเวลาเอง หรือตั้งเองด้วย `date -u -s 'YYYY-MM-DD HH:MM:SS' && hwclock -w -u`
