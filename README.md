# Truck blind spot warning system

This is my final project for **Application Embedded Systems** (Aplikasi Sistem Embedded). I wanted to find out if two ultrasonic sensors and a webcam could help spot a person in a truck's blind spot. I set up an ESP32 to measure distance on each side and ask YOLO11n to check the webcam whenever something comes close.

[Watch the demo](#project-demonstration) · [Set up and run](#set-up-and-run) · [See the wiring](#hardware-and-connections)

## Project demonstration

<table>
  <tr>
    <th width="34%" align="center">Pedestrian detection</th>
    <th width="33%" align="center">Outdoor vehicle test</th>
    <th width="33%" align="center">Bench demo</th>
  </tr>
  <tr>
    <td align="center" valign="middle"><a href="docs/assets/pedestrian-detection.webp"><img src="docs/assets/pedestrian-detection.webp" alt="YOLO preview showing a green RIGHT PERSON box and the result R=PERSON" width="250"></a></td>
    <td align="center" valign="middle"><a href="docs/assets/vehicle-detection.webp"><img src="docs/assets/vehicle-detection.webp" alt="Laptop preview with detection boxes beside a parked car, with both visible license plates obscured" width="130"></a></td>
    <td align="center" valign="middle"><a href="docs/assets/bench-demo.gif"><img src="docs/assets/bench-demo.gif" alt="Looping GIF of the bench test showing the webcam preview, ultrasonic sensors, and warning LED" width="120"></a></td>
  </tr>
  <tr>
    <td valign="top">Here, YOLO picked up a person on the right. You can see the green box and the <code>R=PERSON</code> result in the preview.</td>
    <td valign="top">We pointed the webcam at a parked car to see how the detector behaved outdoors. The laptop shows YOLO's boxes during the test.</td>
    <td valign="top">This is the bench setup we used to check the sensor and LED together.</td>
  </tr>
</table>

![Illustrated workflow showing ultrasonic ranging, an ESP32 trigger, YOLO checking the webcam frame, and a right-side person warning](docs/assets/system-workflow.gif)

*An illustration of one check. The default range is 2–30 cm on either side.*

## What it does

| Feature | What you see |
| --- | --- |
| Left and right proximity checks | The ESP32 takes turns reading the distance sensors and asks for a camera check when something comes close. |
| Person, car, and motorcycle detection | The preview shows the class, confidence, and side. Each class has an adjustable confidence threshold. |
| Person warnings | Confirmation lights the matching LED. Both buzzers share a two-beep alert when either side confirms a person. Press **B** in the preview to mute or enable the buzzers. |
| Supporting PIR motion data | After warm-up, a motion event appears in the terminal and briefly in the preview. |
| Camera-only test | Run `yolo_vehicle_test.py` to see what YOLO picks up using just the webcam. |

## How it works

1. The ESP32 takes turns pinging the left and right sensors, 65 ms apart. If something is in range, it sends a `CHECK` to Python over USB serial for the side that saw it. It handles one request at a time and leaves at least 400 ms between them.
2. The webcam preview stays live. When Python gets a `CHECK`, YOLO looks at one frame. The center of each box tells the script which side the detection belongs to, and Python uses the boxes from the requested zones.
3. If YOLO finds a person on a side that stayed in range, that LED lights up and the buzzers beep. Cars and motorcycles show up in the preview and terminal. An echo on its own tells us there's an obstacle, with a person still unconfirmed.
4. After confirmation is lost, the LED holds for 500 ms and fades over another 500 ms. The buzzer stops when both sides have cleared their hold. A missing frame or inference error yields `UNKNOWN` for the requested side. An ESP32 response timeout clears both alerts immediately.

Using distance as the trigger lets me keep the preview open and run the model only when there's something nearby to check.

I planned for two buzzers so people inside and outside the truck could hear the warning. One is for the truck driver in the cab. The other is meant to face outward to let a nearby driver or rider know they may be in the blind spot. Both beep together when the prototype confirms a person.

### What PIR contributes

I tried the two PIR sensors to get an extra clue that something moved. When the truck is parked, they can pick up motion in dim light or just outside the camera frame, as long as it's within their range. A person standing still can be missed because PIR responds to changes in infrared radiation. [Panasonic PIR guide](https://na.industrial.panasonic.com/panasonics-pir-motion-sensors)

Once we moved the truck, the PIR sensors kept reporting motion. As the sensors move, they see different surfaces and temperatures, which can trigger a report on its own. For us, that made PIR much less useful while the truck was moving. I kept the readings as supporting motion data. The distance sensors and YOLO still decide when to turn on the warning. [Panasonic FAQ on PIR sensors mounted on moving objects](https://industry.panasonic.eu/products/components/sensors/passive-infrared-motion-sensors-papirs/passive-infrared-motion-sensors-faq)

## System architecture

```mermaid
---
config:
  flowchart:
    nodeSpacing: 42
    rankSpacing: 42
---
flowchart TD
    Range["ESP32 alternates left and right ultrasonic readings"] --> Near{"Any echo within 2–30 cm?"}
    Near -->|No| Range
    Near -->|Yes| Check["Send CHECK over USB serial"]
    Camera["USB webcam and OpenCV"] --> Vision["YOLO11n checks the requested zones"]
    Check --> Vision
    Vision --> Kind{"What did the camera find?"}
    Kind -->|Person| Person["Send PERSON over serial"]
    Person --> Alert["Matching LED and shared buzzer pattern"]
    Kind -->|Car or motorcycle| Vehicle["Show vehicle class in preview and terminal"]
    Kind -->|No supported detection| Unknown["Report no person confirmed"]
    Vehicle --> Range
    Unknown --> Range
    Alert --> Range
    Pir["Left and right PIR sensors"] --> Motion["Log MOTION and show it in the preview"]
```

A frame can contain multiple classes. The serial reply carries a person status per side, while the host shows any vehicle detections independently.

## Hardware and connections

| Component | Quantity | Purpose |
| --- | ---: | --- |
| Classic ESP32 DevKit | 1 | Reads the sensors, drives the warnings, and talks to Python over USB. |
| HC-SR04 with an echo voltage divider | 2 | Measures proximity in each zone. |
| HC-SR501 PIR module | 2 | Reports movement in each zone after a 60-second warm-up. |
| USB webcam | 1 | Supplies the live preview and frames for YOLO. |
| LED with a 220 Ω series resistor | 2 | Shows a confirmed person on the corresponding side. |
| D4184 MOSFET module and active buzzers | 1 driver, 2 buzzers | Switches the cabin and rear buzzers together. |

| Signal | Left GPIO | Right GPIO |
| --- | ---: | ---: |
| HC-SR04 TRIG | 25 | 26 |
| HC-SR04 ECHO through individual dividers | 34 | 35 |
| Person-warning LED | 18 | 19 |
| PIR OUT | 32 | 33 |
| Shared MOSFET control | 23 | 23 |

Bring each 5 V HC-SR04 echo down to the ESP32's 3.3 V input level with its own divider. Use a shared signal ground for the sensor circuit. GPIO23 goes to the MOSFET module's control input. The sketch uses active-high control. Check that your module accepts a 3.3 V signal and power the two buzzers through the driver at their rated voltage. [HC-SR04 wiring guide](https://make.cs.umass.edu/uc/ultrasonic.html) · [Active buzzer drive notes](https://www.sameskydevices.com/blog/buzzer-basics-technologies-tones-and-driving-circuits)

## Set up and run

I used Windows, Python 3.12, and a USB webcam. For the full setup, install Arduino IDE and the Espressif `esp32` board package. I built the sketches with core 3.3.8 for **ESP32 Dev Module**. [Espressif installation guide](https://docs.espressif.com/projects/arduino-esp32/en/latest/installing.html)

1. Clone the repository and install the Python packages in PowerShell.

   ```powershell
   git clone https://github.com/Iqou/truck-blind-spot-warning-system.git
   cd truck-blind-spot-warning-system
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Download the [official YOLO11n weights](https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo11n.pt) and save `yolo11n.pt` beside the Python scripts.

3. Try the camera on its own first. Use `--camera 0` if your webcam is camera 0.

   ```powershell
   .\.venv\Scripts\python.exe yolo_vehicle_test.py --camera 1
   ```

4. For the full system, wire the ESP32, upload [`ultrasonic_yolo.ino`](ultrasonic_yolo/ultrasonic_yolo.ino), and close Arduino Serial Monitor. Substitute your ESP32 port for `COM3`.

   ```powershell
   .\.venv\Scripts\python.exe yolo_uart.py --port COM3 --camera 1
   ```

Press **q** in either preview to exit. The scripts request 1024 × 768 capture. Use `--camera-size` to request another mode, `--split` to move the center boundary, or `--swap-sides` if the camera mapping is reversed.

| Script | Confidence defaults and controls |
| --- | --- |
| `yolo_vehicle_test.py` | 0.30 for each class. `--confidence` sets the shared fallback. Override it per class with `--person-confidence`, `--car-confidence`, or `--motorcycle-confidence`. |
| `yolo_uart.py` | 0.50 for person and 0.70 for each vehicle class. Use the same three per-class flags. `--confidence` is also accepted for people. |

For a separate wiring check, upload [`ultrasonic_led_test.ino`](ultrasonic_led_test/ultrasonic_led_test.ino) and open Serial Monitor at 115200 baud. An obstacle from 2 to 30 cm should light the corresponding LED. Reload the main sketch before running the UART host.

## Technology stack

| Technology | Role |
| --- | --- |
| Arduino-ESP32 | Sensor timing, alert outputs, and USB serial messages. |
| Python and pySerial | Receives requests and returns person results. |
| OpenCV | Reads the webcam and draws the left/right overlay and detection boxes. |
| Ultralytics YOLO11n | Detects people, cars, and motorcycles using pretrained weights. |

## Project structure

| Path | Purpose |
| --- | --- |
| [`ultrasonic_yolo/`](ultrasonic_yolo/) | Main ESP32 sketch with ranging, motion reports, and warning logic. |
| [`ultrasonic_led_test/`](ultrasonic_led_test/) | Standalone sensor and LED wiring check. |
| [`yolo_uart.py`](yolo_uart.py) | Sensor-triggered webcam inference, preview, and serial replies. |
| [`yolo_vehicle_test.py`](yolo_vehicle_test.py) | Continuous camera-only test for the three classes. |
| [`requirements.txt`](requirements.txt) | Python dependencies. |
| [`docs/assets/`](docs/assets/) | Optimized demonstration images and animations. |

## What I learned and what I'd test next

- A distance reading and a YOLO box can agree on the side even if they come from two different objects. That's a limitation of splitting the image into two zones.
- Lighting, camera angle, and the size of the object in the frame can change what YOLO sees. The outdoor photo shows one test setup. I'd need more runs to measure accuracy.
- I used 30 cm for the bench setup. Checking coverage and alert placement on a full-size truck would be a separate test.
- Next, I'd log false alerts, missed detections, and response times on both sides, with different lighting and a mix of vehicles and everyday objects.

## Further reading

- Driver visual attention and cyclists near trucks. [Jansen and Varotto, 2022](https://doi.org/10.1016/j.aap.2022.106759)
- Field evaluation of a heavy-vehicle warning system. [Tomasch and Smit, 2023](https://doi.org/10.1016/j.ssci.2023.107242)
- Ultrasonic coverage on heavy vehicles. [Jeong and Kim, 2025](https://doi.org/10.3390/s25175287)
- Camera pedestrian detection under occlusion and at different scales. [Dollár et al., 2012](https://doi.org/10.1109/TPAMI.2011.155)
- A related truck blind-spot detection prototype. [Rahmi and Yusfi, 2026](https://doi.org/10.25077/jfu.15.5.490-496.2026)

The project source is published without a license declaration. [Ultralytics model licensing](https://www.ultralytics.com/license) applies to the upstream weights.
