# Truck blind spot warning system

I built this ESP32 and camera prototype as my final project for Application Embedded Systems (Aplikasi Sistem Embedded). It explores how a truck blind-spot warning could distinguish a person from another nearby object. When one of the left or right distance sensors sees an object in range, the ESP32 asks a laptop to check the webcam image with YOLO11n.

[Watch the demo](#project-demonstration) · [Set up and run](#set-up-and-run) · [See the wiring](#hardware-and-connections)

## Project demonstration

![Illustrated workflow showing ultrasonic ranging, an ESP32 trigger, YOLO checking the webcam frame, and a right-side person warning](docs/assets/system-workflow.gif)

*Workflow illustration. The default check range is 2–30 cm on each side.*

<table>
  <tr>
    <th width="50%" align="left">Pedestrian detection</th>
    <th width="50%" align="left">Outdoor vehicle test</th>
  </tr>
  <tr>
    <td valign="top"><a href="docs/assets/pedestrian-detection.webp"><img src="docs/assets/pedestrian-detection.webp" alt="YOLO preview showing a green RIGHT PERSON box and the result R=PERSON" height="240"></a></td>
    <td valign="top"><a href="docs/assets/vehicle-detection.webp"><img src="docs/assets/vehicle-detection.webp" alt="Laptop preview with detection boxes beside a parked car, with both visible license plates obscured" height="240"></a></td>
  </tr>
  <tr>
    <td valign="top">The preview labels a person on the right and displays the corresponding result.</td>
    <td valign="top">A USB camera points at a parked car during an outdoor test. The laptop shows the detector overlays.</td>
  </tr>
</table>

<details>
<summary>Bench hardware in action</summary>

![Short bench clip showing a hand near the ultrasonic sensors and an illuminated warning LED](docs/assets/bench-demo.webp)

*Excerpt from the supplied bench recording.*

</details>

## Key features

| Feature | What you see |
| --- | --- |
| Left and right proximity checks | The ESP32 alternates the ultrasonic sensors and sends a camera request for whichever sides are in range. |
| Person, car, and motorcycle detection | The preview shows the class, confidence, and side. Each class has an adjustable confidence threshold. |
| Person warnings | Confirmation lights the matching LED. Both buzzers share a two-beep alert when either side confirms a person. Press **B** in the preview to mute or enable the buzzers. |
| Supporting PIR motion data | After warm-up, a motion event appears in the terminal and briefly in the preview. |
| Camera-only test | Test YOLO with the webcam alone using `yolo_vehicle_test.py`. |

## How it works

1. The ESP32 alternates the left and right range readings every 65 ms. An in-range echo lets it send a `CHECK` over USB serial for the relevant side. It keeps one request in flight and spaces requests at least 400 ms apart.
2. OpenCV keeps the webcam preview live. Each accepted `CHECK` runs YOLO once on the current frame. The center of each detection box determines its side. Python uses detections in the requested zones.
3. A `PERSON` result on a side that stayed in range turns on that LED and starts the shared buzzer pattern. Car and motorcycle labels appear in the preview and terminal. An in-range object without a supported camera detection leaves the person unconfirmed.
4. After confirmation is lost, the LED holds for 500 ms and fades over another 500 ms. The buzzer stops when both sides have cleared their hold. A missing frame or inference error yields `UNKNOWN` for the requested side. An ESP32 response timeout clears both alerts immediately.

The distance check keeps model inference idle between nearby-object checks. The camera supplies the object label.

### What PIR contributes

The two PIR sensors provide supporting motion data. When the truck is parked, they can flag movement in dim light or just outside the camera frame, within their own coverage. A person standing still can escape detection because PIR responds to changes in infrared radiation. [Panasonic PIR guide](https://na.industrial.panasonic.com/panasonics-pir-motion-sensors)

In our tests, the PIR sensors kept reporting motion whenever the truck moved. As the sensor travels, its view shifts across surfaces at different temperatures and can trigger a motion report. We found that this drawback outweighed the benefit while moving. The prototype logs PIR events for context and uses ultrasonic readings and YOLO person confirmation for the warnings. [Panasonic FAQ on PIR sensors mounted on moving objects](https://industry.panasonic.eu/products/components/sensors/passive-infrared-motion-sensors-papirs/passive-infrared-motion-sensors-faq)

## System architecture

```mermaid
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

Use Windows, Python 3.12, and a USB webcam to reproduce the host setup. For the full prototype, install Arduino IDE and the Espressif `esp32` board package. The sketches were built with core 3.3.8 for **ESP32 Dev Module**. [Espressif installation guide](https://docs.espressif.com/projects/arduino-esp32/en/latest/installing.html)

1. Clone the repository and install the Python packages in PowerShell.

   ```powershell
   git clone https://github.com/Iqou/truck-blind-spot-warning-system.git
   cd truck-blind-spot-warning-system
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Download the [official YOLO11n weights](https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo11n.pt) and save `yolo11n.pt` beside the Python scripts.

3. To test the camera without the ESP32, run the command below. Use `--camera 0` if your webcam is camera 0.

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

## Limitations and future improvements

- The camera and ultrasonic sensor agree at the zone level. A person and a separate nearby object can occupy the same half of the image.
- Camera labels depend on light, angle, occlusion, and object size. The outdoor example documents a test scene. Accuracy across conditions is still unmeasured.
- The 30 cm range and warning placement are bench settings. Full-size truck coverage and driving performance still need validation.
- A next bench test could record missed detections, false alerts, and response times across both zones, different lighting conditions, and a set of vehicle and non-vehicle objects.

## Further reading

- Driver visual attention and cyclists near trucks. [Jansen and Varotto, 2022](https://doi.org/10.1016/j.aap.2022.106759)
- Field evaluation of a heavy-vehicle warning system. [Tomasch and Smit, 2023](https://doi.org/10.1016/j.ssci.2023.107242)
- Ultrasonic coverage on heavy vehicles. [Jeong and Kim, 2025](https://doi.org/10.3390/s25175287)
- Camera pedestrian detection under occlusion and at different scales. [Dollár et al., 2012](https://doi.org/10.1109/TPAMI.2011.155)
- A related truck blind-spot detection prototype. [Rahmi and Yusfi, 2026](https://doi.org/10.25077/jfu.15.5.490-496.2026)

The project source is published without a license declaration. [Ultralytics model licensing](https://www.ultralytics.com/license) applies to the upstream weights.
