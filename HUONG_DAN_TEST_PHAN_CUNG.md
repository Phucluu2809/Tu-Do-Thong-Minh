# Hướng dẫn test phần cứng LockerHub trên Raspberry Pi 4

**Cập nhật chuyển đổi V2:** các bài test thành phần đã được người dùng xác nhận đạt. Luồng chính cấu hình mở 0°, đóng 140°, tốc độ 70%; auto-close 8 giây chỉ còn trong demo giả lập, không áp dụng cho GPIO thật. Xem [HUONG_DAN_CHAY_HE_THONG.md](HUONG_DAN_CHAY_HE_THONG.md). Các mục bên dưới dùng để chẩn đoán lại từng phần khi cần.

Áp dụng cho Raspberry Pi điều khiển trực tiếp GPIO, webcam USB và mã nguồn hiện tại. Nếu đấu qua Arduino, không dùng các lệnh GPIO trong tài liệu này. Các bước dưới đây do người đứng tại tủ thực hiện; chưa có lệnh servo nào được người hỗ trợ chạy từ xa.

## 1. Kiểm tra dây và cơ khí trước khi chạy

Tắt nguồn trước khi đổi dây. Đối chiếu theo bảng `.env` hiện tại:

| Ngăn | Servo signal | Siêu âm TRIG | Siêu âm ECHO qua giảm mức điện áp |
|---|---|---|---|
| 01 | BCM17 / chân vật lý 11 | BCM5 / chân 29 | BCM12 / chân 32 |
| 02 | BCM18 / chân 12 | BCM6 / chân 31 | BCM16 / chân 36 |
| 03 | BCM27 / chân 13 | BCM13 / chân 33 | BCM20 / chân 38 |
| 04 | BCM22 / chân 15 | BCM19 / chân 35 | BCM21 / chân 40 |

- BCM và số chân vật lý là hai cách đánh số khác nhau. Dây thực tế khác bảng thì sửa `SERVO_PINS`, `TRIG_PINS`, `ECHO_PINS` tương ứng trước khi test.
- Nguồn servo phải đúng điện áp và đủ dòng theo model; nối chung GND nguồn servo, Pi và cảm biến. Không cấp servo từ chân GPIO tín hiệu hoặc nguồn 3.3 V của Pi.
- HC-SR04 thông thường dùng ECHO 5 V, phải qua chia áp/level shifter trước GPIO Pi. GPIO Pi không chịu được tín hiệu 5 V. Ví dụ chia áp trong tài liệu GPIO Zero: ECHO → 330 Ω → điểm GPIO; điểm GPIO → 470 Ω → GND, mức ra khoảng 3 V. Nếu dùng module khác, kiểm tra thông số module trước.
- Tháo liên kết cơ khí với cửa/chốt khi hiệu chỉnh servo lần đầu. Giữ vùng chuyển động trống; nếu servo kêu rít liên tục, kẹt hoặc nóng, ngắt nguồn servo.
- Góc trong phần mềm là quy đổi từ xung PWM; cần hiệu chỉnh với servo thật. Không giả định số 0°/100° đã khớp hành trình cơ khí.

Tham khảo: [mức điện GPIO Raspberry Pi](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#gpio), [đấu HC-SR04](https://gpiozero.readthedocs.io/en/stable/api_input.html#distancesensor-hc-sr04), [hiệu chỉnh AngularServo](https://gpiozero.readthedocs.io/en/stable/api_output.html#angularservo).

## 2. Mở terminal và tránh hai tiến trình cùng điều khiển tủ

```bash
cd /home/pi/IoT_TuDoThongMinh
source .venv/bin/activate
```

Trong thời gian test độc lập, không để gateway production hoặc script GPIO khác chạy đồng thời. Nếu đang chạy gateway bằng terminal, dùng Ctrl+C tại terminal đó. Nếu dùng service, khi tủ đã dừng giao nhận:

```bash
sudo systemctl stop lockerhub
```

Nếu báo chưa có service `lockerhub`, tiếp tục. Không dừng service giữa lúc có khách giao nhận.

Kiểm tra daemon và thiết bị mà chưa phát lệnh servo:

```bash
command -v pigpiod
systemctl is-active pigpiod
lsusb
v4l2-ctl --list-devices
```

Kết quả mong đợi: có pigpiod; camera USB xuất hiện trong `lsusb` và có node video tương ứng. Nếu camera CSI dùng Picamera2, backend OpenCV hiện tại có thể cần điều chỉnh; không suy ra CSI được hỗ trợ chỉ vì cáp đã cắm.

## 3. Cài thư viện GPIO tối thiểu và kiểm tra pigpio

Trong `.venv`:

```bash
python -m pip install 'gpiozero>=2.0,<3' 'pigpio>=1.78,<2'
```

Máy hiện tại đã có chương trình `pigpiod`. Nếu chưa có trên máy khác, dùng package phù hợp Raspberry Pi OS/Debian đang chạy; không thay thế toàn bộ hệ điều hành để test.

Nếu có service pigpiod, có thể bật daemon:

```bash
sudo systemctl start pigpiod
systemctl is-active pigpiod
```

**Chú ý về IPv4 và IPv6:** `.env` mặc định đặt `PIGPIO_ADDR=127.0.0.1`, và client `pigpio` của dự án cần kết nối qua IPv4 loopback. Trên một số Pi, chạy `pigpiod -l` chỉ mở socket `[::1]:8888` (IPv6); khi đó daemon báo active nhưng kết nối tới `127.0.0.1:8888` vẫn thất bại. Kiểm tra địa chỉ lắng nghe bằng:

```bash
sudo ss -ltnp | grep ':8888'
```

Nếu đầu ra cho thấy `[::1]:8888` trong khi `.env` dùng `127.0.0.1`, sửa đối số khởi chạy daemon để chỉ cho phép client IPv4 loopback. Nếu daemon hiện có đang giữ khóa, **không** chạy thêm daemon: dừng service trước rồi khởi động lại với địa chỉ cho phép phù hợp.

Sửa cấu hình systemd:

```bash
sudo systemctl edit pigpiod
```

Trong editor, thêm override sau; lưu và thoát:

```ini
[Service]
ExecStart=
ExecStart=/usr/bin/pigpiod -n 127.0.0.1
```

Sau đó áp dụng:

```bash
sudo systemctl daemon-reload
sudo systemctl restart pigpiod
systemctl is-active pigpiod
pgrep -a pigpiod
sudo ss -ltnp | grep ':8888'
```

Xác nhận tiến trình chạy với `-n 127.0.0.1`; tiếp theo chạy đoạn Python kiểm tra kết nối bên dưới. Đối số `-n` giới hạn địa chỉ client được daemon cho phép. Không bỏ giới hạn này hoặc mở cổng pigpio ra ngoài mạng.

Nếu máy không có systemd unit `pigpiod`, chỉ chạy tạm **sau khi đã xác nhận không có daemon nào đang chạy** bằng `pgrep -a pigpiod`:

```bash
sudo pigpiod -n 127.0.0.1
```

Không chạy lặp lệnh này nếu daemon đã hoạt động; lỗi `Can't lock /var/run/pigpio.pid` thường có nghĩa là đã có tiến trình giữ khóa.

Kiểm tra kết nối; lệnh này chỉ hỏi trạng thái kết nối daemon:

```bash
python - <<'PY'
import os
from gateway.settings import Settings
import pigpio

Settings()  # đọc và kiểm tra .env
connection = pigpio.pi(os.getenv("PIGPIO_ADDR", "127.0.0.1"))
try:
    print("Kết nối pigpiod:", connection.connected)
    if not connection.connected:
        raise SystemExit("Chưa kết nối được pigpiod; dừng trước bước servo.")
finally:
    connection.stop()
PY
```

Phải nhận `Kết nối pigpiod: True`. PiGPIOFactory cần daemon pigpiod; cài package Python `pigpio` riêng chưa tạo daemon. [Tài liệu PiGPIOFactory](https://gpiozero.readthedocs.io/en/stable/api_pins.html#pigpio).

## 4. Test riêng từng servo

Chưa cần chuyển `APP_MODE=production`, chưa cần Firebase. Đoạn sau điều khiển servo thật dù `.env` đang là demo, vì nó khởi tạo AngularServo trực tiếp.

### 4.1. Chọn ngăn rồi nhập góc, lặp lại cho cả 4 servo

```bash
python tools/test_servos.py
```

Script dùng cùng `AngularServo` + `PiGPIOFactory` như `gateway/hardware.py`, đọc cấu hình chân, xung PWM và tốc độ từ `.env`. Không cần cảm biến siêu âm hoặc Firebase để chạy bài test này.

Mặc định đã giảm mức tốc độ đặt xuống 70% bằng cách chia nhỏ góc, cập nhật khoảng mỗi 20 ms:

```dotenv
SERVO_SPEED_PERCENT=70
SERVO_BASE_DEG_PER_SECOND=300
SERVO_SETTLE_SECONDS=1.5
```

`SERVO_BASE_DEG_PER_SECOND` là mốc tốc độ ước lượng ở 100%, cần hiệu chỉnh theo servo thực tế. Với mốc 300°/giây, mức 70% đặt mục tiêu khoảng 210°/giây; hành trình 100° mất khoảng 0.48 giây, sau đó chờ ổn định thêm 1.5 giây. Đây không phải phép đo hay cam kết chính xác 70% tốc độ cơ khí trước đây. Nếu biết servo quay 60° trong 0.2 giây ở điều kiện sử dụng, mốc tham khảo là `60 / 0.2 = 300`. Có thể giảm tiếp xuống 50%; đặt 100% để gửi góc trực tiếp như cách cũ. Khởi động lại script/gateway sau khi đổi `.env`.

Lần đầu điều khiển mỗi ngăn, script hỏi thêm **góc hiện tại** đã kiểm tra để biết điểm bắt đầu. Ví dụ servo đang đóng ở 100°, muốn mở đến 0° thì nhập ngăn, góc đích 0, rồi góc hiện tại 100. Nếu chưa biết vị trí, dừng để kiểm tra, không nhập đoán; nhập sai góc xuất phát có thể làm servo giật nhanh về góc đó. Những lượt sau trong cùng phiên dùng góc đã ra lệnh gần nhất.

Ví dụ thao tác:

```text
Chọn ngăn [1-4, q để thoát]: 1
Góc cho ngăn 1 [0-180, q để thoát]: 0
Góc hiện tại của ngăn 1 [0-180, q để thoát]: 100
Đã gửi góc 0° tới ngăn 1 · BCM GPIO17.

Chọn ngăn [1-4, q để thoát]: 3
Góc cho ngăn 3 [0-180, q để thoát]: 100
Góc hiện tại của ngăn 3 [0-180, q để thoát]: 0
Đã gửi góc 100° tới ngăn 3 · BCM GPIO27.

Chọn ngăn [1-4, q để thoát]: q
```

Mỗi lần chỉ đặt góc cho ngăn được chọn, rồi trở lại câu hỏi chọn ngăn. Góc hợp lệ là 0–180°, có thể nhập số thập phân. Ngăn sai sẽ được hỏi lại; góc sai sẽ được hỏi lại cho ngăn đang chọn. Nhập `q` ở một trong hai câu hỏi, Ctrl+C hoặc Ctrl+D để thoát.

Khi khởi động, cả 4 servo đều dùng `initial_angle=None`, chưa nhận lệnh vị trí. Sau khi nhận góc, servo tiếp tục giữ PWM như gateway cho đến lệnh tiếp theo hoặc khi thoát. Khi thoát, đóng các đối tượng GPIO và ngắt PWM, không tự quay về 0°. Góc hiển thị chỉ là góc đã ra lệnh, không phải góc đo thực tế. Dừng gateway và các script GPIO khác trước khi chạy; không chạy đồng thời hai bài test servo.

Gateway dùng chung bộ điều khiển `gateway/servo_motion.py`. Sau khi khởi động, gateway chưa biết vị trí servo nên **lệnh đầu tiên của mỗi ngăn vẫn gửi trực tiếp**, có cảnh báo trong log; không tự quay về 0° để giả định vị trí. Các lệnh tiếp theo mới được chia bước theo tốc độ cấu hình. Muốn giới hạn chính xác cả lượt đầu sau mất điện cần bổ sung phản hồi vị trí hoặc quy trình xác lập vị trí đầu. Không di chuyển servo bằng tay trong khi chương trình đang dùng góc đã nhớ làm mốc.

### 4.2. Chỉ test servo ngăn 1 tại BCM17

Đoạn bên dưới dành riêng cho **servo ngăn 1, chân BCM GPIO17 (chân vật lý 11)**. Nó bỏ chọn chỉ số ngăn khỏi script để không thể lỡ chọn nhầm chân. Script bắt đầu ở giữa hành trình rồi chờ bạn nhập các góc.

Script dùng cùng cấu hình xung với ứng dụng: `SERVO_MIN_PULSE_MS`/`SERVO_MAX_PULSE_MS` trong `.env` (mặc định 0.5–2.5 ms). Dải xung ảnh hưởng trực tiếp tới hành trình thực tế; hãy xác nhận servo hỗ trợ dải này theo datasheet và tháo tải cơ khí. Nhập góc nhỏ gần 90° trước, rồi tăng/giảm từng bước. Góc hiển thị là góc quy ước theo xung, chưa chắc trùng góc cơ khí.

```bash
python tools/test_servo_gpio17.py
```

Script chỉ điều khiển BCM17. Nó bắt đầu ở 90° bằng lệnh trực tiếp vì chưa biết vị trí ban đầu; những lệnh sau dùng cấu hình tốc độ chung. Script chờ bạn nhập góc và ngắt PWM khi nhập `q`. Kết quả mong đợi: servo ngăn 1 chuyển động; servo các ngăn khác không nhận lệnh vị trí. Khi thoát, servo không tự quay về góc đóng; kiểm tra bằng mắt. Để nhập góc xuất phát và làm chậm ngay lượt đầu, dùng script 4 servo ở mục 4.1.

Trong ứng dụng, góc đóng/mở lấy từ `SERVO_CLOSED_ANGLE`/`SERVO_OPEN_ANGLE` (hiện tại 100°/0°), còn dải xung lấy từ `SERVO_MIN_PULSE_MS`/`SERVO_MAX_PULSE_MS`. Script test dùng cùng dải xung và góc chuẩn hóa 0°–180° như ứng dụng. Giao diện lấy góc từ cấu hình gateway; các số này là lệnh phần mềm, không phải phản hồi đo góc.

## 5. Test siêu âm bằng đúng bộ đọc của dự án

### 5.1. Chỉ đọc 4 cảm biến, chu kỳ mục tiêu 1 giây

```bash
.venv/bin/python tools/test_ultrasonic.py
```

Script đọc và in khoảng cách của cả 4 ngăn liên tục, Ctrl+C để dừng. Nó chỉ khởi tạo GPIO TRIG/ECHO, không khởi tạo servo, không cần Firebase. Chân lấy từ `TRIG_PINS`/`ECHO_PINS` trong `.env`, cùng bảng đấu dây ở mục 1.

Để có thể đọc đủ 4 ngăn mỗi giây, mỗi vòng lấy **một mẫu mới/cảm biến** bằng đúng hàm đo xung ECHO của gateway. Kích các cảm biến lần lượt, chừa khoảng nghỉ 60 ms để hạn chế nhiễu chéo. Khác bài đọc trung vị 5 mẫu ở mục 5.3, bài test 1 Hz nhạy nhiễu hơn. Hệ điều hành và kết nối pigpiod có thể làm chu kỳ chậm hơn khi quá tải; đây không phải bộ điều khiển thời gian thực cứng.

### 5.2. Siêu âm kết hợp servo: mở 0°, tự đóng 100°

```bash
.venv/bin/python tools/test_ultrasonic_servo.py
```

Script hỏi góc hiện tại của 4 servo trước khi khởi tạo GPIO để biết điểm bắt đầu cho chuyển động chậm. Nhập góc đã kiểm tra, không nhập đoán. Nếu đã xác nhận cả 4 đang mở đúng 0° có thể chạy:

```bash
.venv/bin/python tools/test_ultrasonic_servo.py --initial-angles 0,0,0,0
```

Quy tắc riêng của bài test này:

- **Mở = 0°, đóng = 100°.** Hệ thống chính đã được đồng bộ cùng quy ước theo xác nhận ngày 11/11/2026. Script này vẫn hoạt động độc lập, không tự sửa dữ liệu/cấu hình gateway.
- Mỗi ngăn có bộ đếm riêng. Khoảng cách hợp lệ **dưới 10 cm liên tục đủ 8 giây** thì gửi lệnh đóng servo tương ứng tới 100°. Lượt đo đầu là mốc 0 giây; phải tới ít nhất lượt ở giây thứ 8 mới đủ điều kiện.
- Số đo từ 10 cm trở lên, mất ECHO, giá trị không hợp lệ hoặc gián đoạn lấy mẫu trên 2 giây sẽ xóa bộ đếm. Vùng dưới 2 cm nằm ngoài dải đo hợp lệ của bộ đọc HC-SR04 hiện tại nên không được dùng để đóng cửa.
- Dùng chung `ServoMotion`, `SERVO_SPEED_PERCENT` (hiện tại 70%), mốc tốc độ và dải PWM trong `.env`. Góc xuất phát do bạn xác nhận giúp chia bước ngay từ lệnh đầu. Không tự chạy servo khi vừa khởi động.
- Việc đo/in khoảng cách vẫn chạy mỗi giây khi servo di chuyển. Mỗi servo xử lý lệnh riêng; các ngăn có thể đóng đồng thời nếu cùng đủ điều kiện, nên nguồn servo phải đủ dòng cho cả cụm.
- Ngăn đã đóng không nhận lặp lệnh tự đóng. Nếu mở lại khi vật vẫn ở dưới 10 cm, sau khi lệnh mở hoàn tất hệ thống bắt đầu đếm một chu kỳ 8 giây mới.
- Lỗi servo sẽ tạm dừng tự đóng ngăn đó; kiểm tra phần cứng rồi có thể yêu cầu mở lại để thử. Script không dùng hoặc cập nhật trạng thái đơn/ngăn trong Firebase.

Trong khi số đo đang in liên tục, nhập lệnh rồi Enter:

| Lệnh | Tác dụng |
|---|---|
| `mo 1` | Mở ngăn 1 về 0° |
| `mo 2`, `mo 3`, `mo 4` | Mở ngăn tương ứng về 0° |
| `mo all` | Mở cả 4 ngăn về 0° |
| `q` hoặc Ctrl+C | Dừng đo, hủy lệnh đang chạy và ngắt PWM; không tự quay về góc khác |

Lệnh mở ưu tiên hủy hành trình đóng đang chạy của chính ngăn đó, rồi quay về 0° từ góc đã ra lệnh gần nhất. Mất số đo sẽ reset thời gian chờ, không tự đảo chiều một lệnh đóng đã bắt đầu. Siêu âm này phát hiện vật trong ngăn, **không phải cảm biến chống kẹt cửa**. Chỉ thử có giám sát, giữ tay/vật cản khỏi vùng cửa. Dừng gateway và mọi script GPIO khác trước khi chạy, chỉ chạy một bài test phần cứng tại một thời điểm.

### 5.3. Đọc trung vị và phân loại theo ngưỡng của gateway

Kết thúc script servo trước khi chạy. Đoạn này tạo PiHardware với servo ban đầu không phát lệnh vị trí; chỉ kích TRIG để đo. Không gọi `open()`/`close()`.

```bash
python -u - <<'PY'
import time
from gateway.settings import Settings
from gateway.hardware import PiHardware
from gateway.domain import LockerService

settings = Settings()
hardware = PiHardware(settings)
classifier = LockerService(None, hardware, None, settings)
try:
    for turn in range(20):
        distances = hardware.measure_all()
        values = []
        for index, distance in enumerate(distances):
            status = classifier.occupancy(index, distance)
            values.append(f"Ngăn {index+1}: {distance} cm / {status}")
        print(" | ".join(values), flush=True)
        time.sleep(0.5)
except KeyboardInterrupt:
    print("\nDừng đo")
finally:
    hardware.shutdown()
PY
```

Mỗi lượt đọc đủ bốn ngăn có thể mất vài giây, nhất là khi cảm biến không phản hồi. Nếu mới nối một bộ ở ngăn 1, các ngăn khác có thể in `None / unknown`.

Thực hiện ba lượt chạy:

- Để ngăn trống và ghi khoảng cách ổn định của từng ngăn.
- Đặt kiện mẫu vào đúng vùng đo; khoảng cách phải giảm và trạng thái phải phù hợp ngưỡng.
- Lấy kiện ra; khoảng cách phải trở lại gần mức ngăn trống.

`None` không có nghĩa là trống: có thể do mất ECHO, dây sai, vật ngoài vùng đo, thiếu mẫu hợp lệ hoặc số đo dao động. `unknown` khi có số đo cũng có thể do ngưỡng chưa khớp.

## 6. Hiệu chỉnh ngưỡng trước khi test giao nhận

Mở `.env` bằng trình soạn thảo:

```bash
nano .env
```

Đặt `EMPTY_CM` theo số đo thực tế của bốn ngăn trống, theo thứ tự 1–4. Ví dụ sau chỉ áp dụng nếu bạn thực sự đo được các giá trị đó:

```dotenv
EMPTY_CM=49,48,50,49
DROP_CM=7
EMPTY_TOLERANCE_CM=3
SENSOR_MAX_CM=100
```

Với riêng ngăn có `EMPTY_CM=49`:

- 46–52 cm: `empty`.
- Từ 2 đến 42 cm: `occupied` khi đáp ứng giới hạn đo của phần mềm.
- 42–46 cm, lớn hơn 52 cm hoặc số đo không hợp lệ: `unknown` (hai biên 42/46 lần lượt thuộc occupied/empty).

Mỗi lần chỉnh cần chạy lại script đo để đọc cấu hình mới. Giữ `0 < EMPTY_TOLERANCE_CM < DROP_CM < min(EMPTY_CM)` và `max(EMPTY_CM) + EMPTY_TOLERANCE_CM < SENSOR_MAX_CM - 1` để tránh vùng sát giới hạn bị phân loại unknown. Thử thêm kiện nhỏ, mềm và lệch vị trí; chỉnh vị trí cảm biến/khay trước khi nới ngưỡng quá rộng.

## 7. Test camera USB

Cài riêng OpenCV trước để chưa phải chờ dlib:

```bash
python -m pip install 'opencv-python-headless>=4.9,<5'
v4l2-ctl --list-devices
```

Chọn index tương ứng node capture camera thật trong `CAMERA_INDEX`. Một camera có thể tạo nhiều `/dev/video*`; không phải mọi node đều đọc được ảnh.

Đóng/tắt mọi ứng dụng đang sử dụng camera rồi chạy:

```bash
python - <<'PY'
import cv2
from gateway.settings import Settings

settings = Settings()
camera = cv2.VideoCapture(settings.camera)
try:
    if not camera.isOpened():
        raise SystemExit("Không mở được camera; kiểm tra index, quyền hoặc ứng dụng đang chiếm camera")
    good = 0
    for _ in range(10):
        ok, frame = camera.read()
        if ok and frame is not None:
            good += 1
            print("Đọc được frame:", frame.shape)
        else:
            print("Không đọc được frame")
    print("Số frame đọc được:", good, "/ 10")
    if good == 0:
        raise SystemExit(1)
finally:
    camera.release()
PY
```

Đạt khi đọc được ảnh ổn định. Để xem hình/QR trong hệ thống chính, chạy gateway demo, bấm Bật webcam Pi. Hình được Python trên Pi gửi về trình duyệt; trình duyệt không mở camera laptop. Không chạy script test và phần xem camera trên web cùng lúc.

### Test riêng webcam và mã QR

Dùng script riêng, không cần Firebase, `face-recognition` hoặc GPIO:

```bash
cd /home/pi/IoT_TuDoThongMinh
.venv/bin/python tools/test_camera_qr.py
```

Trên trình duyệt **của Pi**, mở **http://127.0.0.1:8765**. Trang hiển thị hình webcam, khoanh vùng QR và nội dung đọc được. Dùng được với `opencv-python-headless`, không cần thay sang OpenCV có GUI. Đưa một QR chứa `VN1001` hoặc mã khác trước webcam; kết quả cũng in ra terminal. Ctrl+C tại terminal để dừng và giải phóng camera; đóng trang preview riêng không dừng script.

Script đọc `CAMERA_INDEX` trong `.env`; có thể chọn camera khác hoặc chỉ chạy terminal:

```bash
.venv/bin/python tools/test_camera_qr.py --camera 2
.venv/bin/python tools/test_camera_qr.py --no-preview --once --timeout 30
.venv/bin/python tools/test_camera_qr.py --port 8766
```

Nếu không có `/dev/video*`, kiểm tra kết nối webcam USB bằng `lsusb` và `v4l2-ctl --list-devices`. Tắt webcam trong trình duyệt LockerHub, script nhận diện mặt hoặc ứng dụng camera khác trước khi test. Preview chỉ lắng nghe localhost; nếu làm qua SSH, dùng chuyển tiếp cổng, ví dụ `ssh -L 8765:127.0.0.1:8765 pi@DIA_CHI_PI`, rồi mở localhost:8765 ở máy của bạn.

Đọc QR trong một ảnh, không mở camera:

```bash
.venv/bin/python tools/test_camera_qr.py --image artifacts/qr-VN1001.png
```

Ảnh mẫu `artifacts/qr-VN1001.png` nếu có chứa nội dung `VN1001`. Có thể mở ảnh trên điện thoại và đưa trước webcam để thử. Bài test chỉ dành cho **QR**, chưa đọc barcode 1D. QR chứa URL/JSON vẫn được in nguyên nội dung, nhưng sẽ báo không đúng định dạng mã vận đơn LockerHub; không tự trích mã hoặc đối chiếu với database. Tham khảo [OpenCV QRCodeDetector](https://docs.opencv.org/4.x/de/dc3/classcv_1_1QRCodeDetector.html).

### So camera với model nhận diện khuôn mặt

Model của dự án cần thư viện `face-recognition`/`dlib` và một ảnh tham chiếu có đúng một khuôn mặt. Lệnh dưới đây không cần Firebase, không điều khiển GPIO và không lưu frame camera. Chọn ảnh chân dung cục bộ mà bạn có quyền dùng; giữ camera ở nơi đủ sáng và chỉ có một khuôn mặt trong khung hình.

```bash
python -m pip install 'opencv-python-headless>=4.9,<5' 'face-recognition>=1.3,<2'
python tools/test_camera_face.py /duong/dan/anh_chan_dung.jpg
```

Script dùng `CAMERA_INDEX` và `FACE_THRESHOLD` trong `.env`, cùng phép tính embedding/khoảng cách của `LocalFaces`. Đạt khi khoảng cách không vượt ngưỡng trong 3 frame liên tiếp. Nếu báo không mở được camera, quay lại bước dò index ở trên. Nếu `face-recognition`/`dlib` cài lỗi trên Pi, giữ nguyên thông báo lỗi để xử lý cài đặt trước khi tiếp tục.

## 8. Test giao diện demo trước khi nối Firebase

Đóng tất cả script GPIO/camera trước. Với `.env` đang `APP_MODE=demo`:

```bash
python -m uvicorn gateway.server:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

Trên trình duyệt Pi mở `http://127.0.0.1:8000`, bấm Bật webcam Pi, thử đọc QR. QR được giải mã bằng OpenCV tại Pi; không phụ thuộc BarcodeDetector. Có thể nhập tay hoặc dùng đầu đọc USB. Chọn tài khoản demo để thử giao diện quản lý/cư dân.

Gửi/nhận trong demo không làm servo chuyển động và không xác thực mặt; đây là hành vi đúng của demo. Dừng gateway bằng Ctrl+C trước khi chuyển sang production.

## 9. Chuẩn bị test giao nhận thật

Chỉ làm bước này sau khi servo, siêu âm, camera đã đạt độc lập.

```bash
sudo apt update
sudo apt install -y python3-dev build-essential cmake libopenblas-dev
python -m pip install -r gateway/requirements-pi.txt
python -c 'import gpiozero, pigpio, cv2, face_recognition; print("Thư viện phần cứng OK")'
```

`face-recognition` cần dlib; quá trình cài trên Pi có thể lâu. Nếu lỗi biên dịch/cài đặt, ghi lại lỗi và xử lý trước khi chạy production.

Làm theo mục 4 trong `readme.MD`: tạo project Firebase thử nghiệm, bật Email/Password, tạo Firestore, áp dụng rules, tạo tài khoản và lấy UID. Giữ credential Admin ngoài thư mục web.

Sửa `.env`:

```dotenv
APP_MODE=production
STATION_ORIGIN=http://127.0.0.1:8000
GOOGLE_APPLICATION_CREDENTIALS=/home/pi/locker-secrets/firebase-admin.json
FIREBASE_WEB_API_KEY=DIEN_GIA_TRI_THAT
FIREBASE_AUTH_DOMAIN=TEN_PROJECT.firebaseapp.com
FIREBASE_PROJECT_ID=TEN_PROJECT
FACE_DIR=/home/pi/locker-secrets/faces
CAMERA_INDEX=0
FACE_THRESHOLD=0.45
```

Giữ cấu hình GPIO/servo/ngưỡng bạn vừa hiệu chỉnh. Những từ viết hoa bên trên là chỗ cần thay, không phải credential dùng được.

Khởi tạo và cấp quyền (thay UID và đường dẫn ảnh thật):

```bash
python -m gateway.provision init
python -m gateway.provision user ADMIN_UID admin --name "Ban quản lý"
python -m gateway.provision user RESIDENT_UID resident --apt A-0601 --name "Cư dân thử" --portrait /duong/dan/anh-cu-dan.jpg
```

Ảnh phải có đúng một khuôn mặt và được người đó đồng ý cung cấp. `init` tạo ngăn còn thiếu, không xóa ngăn đã có. Nếu Firestore từng có dữ liệu, kiểm tra ngăn/đơn trước; không coi init là lệnh reset tủ.

## 10. Test xác thực mặt riêng, không mở servo

Thực hiện sau khi provision mẫu mặt, đóng camera trong trình duyệt và thay RESIDENT_UID bằng UID đã provision:

```bash
python - <<'PY'
from gateway.settings import Settings
from gateway.faces import LocalFaces
from gateway.domain import Problem

try:
    LocalFaces(Settings()).verify("RESIDENT_UID")
    print("Mặt khớp; test này không phát lệnh mở ngăn")
except Problem as exc:
    print("Từ chối/lỗi:", exc.message)
    raise SystemExit(1)
PY
```

Thử chủ mẫu, người khác, không có mặt và hai người trong khung. Chủ mẫu cần đạt; các tình huống còn lại cần bị từ chối. Không dùng ảnh in/video làm bằng chứng hệ thống chống giả vì hiện chưa có liveness. Thời hạn vòng lặp được cấu hình 15 giây, nhưng tổng thời gian có thể lâu hơn do tốc độ xử lý frame trên Pi.

## 11. Test một vòng gửi và nhận thật trên web

Chạy gateway production duy nhất:

```bash
python -m uvicorn gateway.server:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

Mở đúng `http://127.0.0.1:8000` trên Pi; không đổi sang localhost nếu STATION_ORIGIN vẫn là 127.0.0.1.

1. Đăng nhập cư dân, đăng ký một mã mới chưa từng dùng, ví dụ `TESTHW001` nếu mã chưa tồn tại. Kết quả: Chờ giao.
2. Đăng xuất, về trạm, chọn Gửi hàng, nhập mã đó và xác nhận mở. Kết quả: một servo đúng ngăn được ra lệnh mở, đơn Đang gửi.
3. Đặt kiện đã thử cảm biến vào ngăn, bảo đảm tay/vật cản rời vùng chuyển động rồi bấm Hoàn tất & đóng cửa. Kết quả: servo ra lệnh đóng; sau ba lần xác nhận có kiện, đơn Đã gửi tủ.
4. Xem dashboard quản lý: đúng ngăn gắn mã, cảm biến occupied, không còn phase/pending sau hoàn tất; có nhật ký. Góc hiển thị là góc đã ra lệnh, không phải phản hồi vị trí.
5. Đăng xuất, chọn Nhận hàng, nhập cùng mã. Trước tiên thử người không có mặt khớp: phải từ chối và không phát lệnh mở.
6. Chủ mẫu thử lại: đúng ngăn mở; lấy toàn bộ kiện ra, bấm Hoàn tất & đóng cửa. Kết quả: đo trống ba lượt, đơn Đã nhận, ngăn trở lại sẵn sàng.
7. Thử lại mã đã nhận: không mở. Đăng ký lại mã đó: bị từ chối.

Nếu chỉ nối ngăn 1, những ngăn khác unknown sẽ không được cấp phát. Để kiểm tra đủ 4 ngăn, đăng ký bốn mã mới và gửi lần lượt khi các ngăn trước vẫn chứa kiện; sau đó thử một đơn thứ năm để kiểm tra báo đầy. Cuối cùng nhận từng kiện, quan sát đúng ngăn theo mã. Luôn kiểm tra không có lượt cũ đang bị giữ trước khi bắt đầu.

## 12. Test lỗi có kiểm soát và đối soát

Không tháo dây GPIO/ECHO khi đang cấp điện. Không cố tình chặn cơ khí servo để tạo lỗi. Thử lỗi nghiệp vụ trước:

| Test | Thao tác | Kết quả cần thấy |
|---|---|---|
| Gửi không đặt kiện | Mở ngăn gửi, để trống, bấm hoàn tất | Báo cảm biến chưa xác nhận; đơn/ngăn vẫn bị giữ |
| Lấy chưa hết kiện | Mở nhận nhưng vẫn để kiện trong vùng đo, bấm hoàn tất | Báo chưa trống; không chuyển done |
| Khôi phục lượt | Tải lại tab sau khi mở, trước khi hoàn tất | Khôi phục đúng lượt và ngăn; chỉ thử sau khi kiểm tra thực tế |
| Mã sai | Nhập mã chưa đăng ký | Không mở servo |
| Ngăn đầy | 4 kiện đã gửi thành công; thử gửi mã thứ năm | Báo không còn ngăn; không ghi đè |
| Tài khoản khác | Hai UID cùng căn hộ xem đơn | Mỗi UID chỉ thấy đơn của mình |

Với hai test đầu, dùng Mở lại ngăn khi có nút đó, đặt/lấy kiện đúng rồi thử hoàn tất. Trong lúc một ngăn có phase/pending, cả cụm sẽ từ chối lượt mới; đây là hành vi hiện tại.

Nếu không thể hoàn tất hoặc mất ticket, dừng nhận lượt mới, kiểm tra vật lý ngăn/kiện/mã, rồi xem mục 9 trong `readme.MD` để đối soát đúng kết quả. Không xóa riêng phase/pending trong Firebase. Không dùng reconcile để bỏ qua việc kiểm tra thật.

Nếu giao dịch đã hoàn tất trên server nhưng tab báo ticket hết hiệu lực, xác minh đơn/ngăn bằng tài khoản quản lý trước khi đóng tab cũ và mở tab mới. Tránh lặp lại lệnh mở/hoàn tất khi chưa biết trạng thái.

## 13. Chẩn đoán nhanh

| Triệu chứng | Kiểm tra trước |
|---|---|
| `No module named gpiozero/pigpio/cv2` | Đúng `.venv`; cài bằng `python -m pip` trong môi trường đó |
| Không kết nối được pigpio | Daemon đang chạy; host/port đúng; chỉ một daemon |
| Servo không quay | Nguồn servo, GND chung, chân signal, dải xung và model; tách cơ khí để kiểm tra |
| Servo rung/kêu/nóng | Dừng test, kiểm tra nguồn và giới hạn cơ khí/xung |
| Siêu âm luôn None | TRIG/ECHO, giảm áp ECHO, GND, khoảng cách đo, vật phản xạ và dây |
| Có khoảng cách nhưng unknown | EMPTY_CM chưa hiệu chỉnh, khoảng cách ngoài vùng cho phép hoặc vùng giữa hai ngưỡng |
| Camera không thấy | USB/cáp/nguồn, `lsusb`, `v4l2-ctl --list-devices`, quyền thiết bị |
| Camera thấy nhưng không mở được | Sai node/index hoặc đang bị ứng dụng khác giữ |
| Web chạy nhưng servo không quay | Kiểm tra có đang APP_MODE=demo không |
| API trạm báo 403 | Phải mở ngay trên Pi, đúng STATION_ORIGIN; không đi qua proxy/máy khác |
| Có ngăn trống nhưng không gửi được | Có lượt phase/pending đang giữ; cảm biến trống phải thực sự empty, không phải unknown |
| Production không khởi động | Xem log terminal: thiếu thư viện, credential/Firestore, đủ 4 document ngăn, pigpiod, cấu hình chân |

Hệ thống hiện không có đầu vào công tắc cửa hoặc phản hồi chốt. Khi kết quả phần mềm thành công vẫn phải kiểm tra bằng mắt cửa và chốt trong các lần test. Kiểm thử cửa đóng kín hoặc kẹt cửa không thể đạt chỉ với servo và siêu âm hiện có.

## 14. Biên bản ghi kết quả

| Ngăn | Servo đúng vị trí/chiều | Trống (cm) | Có kiện (cm) | Gửi đạt | Nhận đạt | Ghi chú |
|---|---|---|---|---|---|---|
| 01 | | | | | | |
| 02 | | | | | | |
| 03 | | | | | | |
| 04 | | | | | | |

Ghi thêm model servo/cảm biến, dải xung đã dùng, nguồn cấp, camera/index, ngưỡng đo, mã đơn thử, trường hợp mặt đúng/sai và lỗi gặp phải. Mỗi bước chỉ chuyển tiếp khi đã quan sát kết quả mong đợi.
