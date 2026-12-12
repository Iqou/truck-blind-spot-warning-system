# Truck blind spot warning system

I built this prototype for my Aplikasi Sistem Embedded (Embedded Systems Application) course. I wanted to see whether affordable sensors and a USB camera could warn a driver and nearby road users about someone in a truck's blind spot. In the bench prototype, a nearby obstacle starts a camera check. The LED for that side lights if the camera detects a person there.

## What the prototype does

- Two ultrasonic sensors measure left and right proximity. An obstacle in range prompts the ESP32 to request a camera check from the host computer.
- The host runs YOLO11n for the person class and maps detections to the left or right side of the image. The ESP32 uses the result to control the two active-high LEDs.
- Two passive infrared (PIR) sensors monitor movement only. The console logs their events, and the preview briefly shows which side moved. The ultrasonic reading and YOLO result drive the LED decision.
- The LEDs and host preview are the prototype's warning outputs. A dedicated in-cab interface and road-facing warning placement are part of the intended design.

## Hardware and connections

| Component | Quantity | How it is used |
| --- | ---: | --- |
| Classic ESP32 DevKit | 1 | Drives the range sensors and LEDs, reads the PIR inputs, and exchanges messages over USB serial. |
| HC-SR04 ultrasonic module | 2 | Measures proximity from the time it takes a pulse to return. |
| PIR sensor | 2 | Reports movement on each side. A stationary person may produce no motion event. The source gives the pin assignments for both modules. |
| USB webcam | 1 | Supplies frames to the host. Position it so both monitored sides are visible. |
| Active-high LED | 2 | Gives a visible person warning on the matching side. |
| Echo voltage divider | 2 | Brings each HC-SR04 echo signal down to the ESP32 input level. |

| Signal | Left GPIO | Right GPIO |
| --- | ---: | ---: |
| HC-SR04 TRIG | 25 | 26 |
| HC-SR04 ECHO, through individual dividers | 34 | 35 |
| Warning LED, active high | 18 | 19 |
| PIR OUT, input pull-down | 32 | 33 |

Use a common ground, a series resistor for each LED, and a separate divider for each 5 V echo line. Verify the supply and output voltage of the PIR modules before wiring their outputs to the ESP32. Exact PIR and camera models, resistor values, and placement dimensions are unrecorded. [ESP32 DevKitC pin reference](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html) · [HC-SR04 wiring guidance](https://make.cs.umass.edu/uc/ultrasonic.html)

## Set up and run

1. Install Arduino IDE and the Espressif `esp32` board package. Open [`ultrasonic_yolo.ino`](ultrasonic_yolo/ultrasonic_yolo.ino), select **ESP32 Dev Module** for the classic DevKit, and upload over USB. The checked build used core **3.3.8**. [Espressif installation guide](https://docs.espressif.com/projects/arduino-esp32/en/latest/installing.html)
2. Connect the webcam to the host computer. Close Arduino Serial Monitor before running the host so Python can open the serial port.
3. From the repository root, set up Python 3.12 with Ultralytics, OpenCV, and pySerial. These commands use PowerShell.

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

4. Download the [official `yolo11n.pt` weights](https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo11n.pt) and save them next to `yolo_uart.py`. The local weights used in verification match the upstream v8.4.0 asset digest.
5. Start the host and substitute the ESP32's serial port for `COM3`. Press `q` in the preview to exit.

   ```powershell
   .\.venv\Scripts\python.exe yolo_uart.py --port COM3
   ```

The webcam index defaults to `0`. Use `--camera` to select another device. Adjust `--split` if the boundary between sides is off center, or use `--swap-sides` if the camera mapping is reversed. The default split and confidence are both `0.5`. The host requests a capture size of 1024 × 768, which the webcam driver may override.

## System architecture

```mermaid
flowchart LR
    US["Two HC-SR04 sensors"] -->|"Left and right range"| ESP["ESP32 DevKit"]
    PIR["Two PIR sensors"] -->|"Movement edges"| ESP
    CAM["USB webcam"] -->|"Frames"| HOST["Host computer<br/>OpenCV and YOLO11n"]
    ESP -->|"USB serial · CHECK"| HOST
    HOST -->|"USB serial · RESULT"| ESP
    ESP --> LED["Left and right LEDs"]
    ESP -->|"USB serial · MOTION"| UI["Host preview and console"]
    HOST --> UI
```

## Detection and warning logic

1. The ESP32 initializes the inputs and outputs, turns off both LEDs, and starts serial at 115200 baud. The host sends `READY`, and the ESP32 replies with `ACK`.
2. The ESP32 alternates sensors at 65 ms intervals to reduce crosstalk. A reading from 2 to 100 cm inclusive makes that side eligible for a check. After sampling both sides, the ESP32 can send one `CHECK` with a sequence number, two side flags, and the latest distances. Requests are spaced at least 400 ms apart, with one in flight.
3. The host runs YOLO on a webcam frame for each accepted request. It uses the horizontal midpoint of each person box to assign a side and accepts detections on requested sides. It replies with `PERSON`, `NO_PERSON`, `UNKNOWN`, or `NOT_CHECKED` for each side. A missing frame or inference error yields `UNKNOWN` for a requested side.
4. The ESP32 accepts a well-formed result for the current sequence only. For a side that has stayed in range, `PERSON` turns on its LED and other valid states turn it off. A side going out of range clears its LED and invalidates that side's part of the pending request. A response timeout clears both LEDs. The first inference has an 8 s deadline, which changes to 2.5 s after the first successful inference.
5. After a 60 s PIR warm-up, the first settled readings establish a baseline. Later rising edges send `MOTION,LEFT` or `MOTION,RIGHT`. The host logs each event and shows recent movement in the preview for 3 s.

```mermaid
flowchart TD
    A["Establish READY / ACK over serial"] --> B["Sample both sides alternately"]
    B --> C{"Any side within 2–100 cm?"}
    C -->|No| B
    C -->|Yes| D["Send CHECK when eligible"]
    D --> E["Run YOLO11n on the webcam frame"]
    E --> F["Report a state for each side"]
    D -->|"Deadline expires"| G["Clear both LEDs"]
    F --> H{"Current result and side still valid?"}
    H -->|Yes| K{"State is PERSON?"}
    H -->|No| B
    K -->|Yes| I["Light the corresponding LED"]
    K -->|No| J["Clear the corresponding LED"]
    I --> B
    J --> B
    G --> B
    P["PIR rising edge after warm-up"] --> Q["Log motion and update preview"]
```

## Demonstration and verification

Both Arduino sketches compiled for `esp32:esp32:esp32` with Arduino CLI 1.5.1 and Espressif core 3.3.8. The host loaded the original YOLO11n model and produced these responses in a headless check using the Ultralytics sample image and simulated serial requests.

```text
RESULT,17,PERSON,PERSON
RESULT,18,PERSON,NOT_CHECKED
RESULT,19,UNKNOWN,NOT_CHECKED
```

The third request used no frame. The test ran on Python 3.12.0 with Ultralytics 8.4.234, OpenCV 5.1.0.95, and pySerial 3.5. A physical serial loop, camera preview, and warning placement still need bench verification. The original project folder contained no prototype photos or video.

For a bench demonstration, upload [`ultrasonic_led_test.ino`](ultrasonic_led_test/ultrasonic_led_test.ino) first to check each range sensor and LED within 2–30 cm using Serial Monitor at 115200 baud. Then upload the main sketch and start the host. Trigger each side separately with a person visible in the corresponding half of the preview. Check that the matching LED clears after the person leaves range. Move outside the ultrasonic check area to observe PIR reporting on its own after warm-up.

## Technical limitations

- Vehicles can trigger an ultrasonic range check. The visual detector classifies people only.
- Association is by image half. The camera might see a person elsewhere in the same half as an unrelated ultrasonic obstacle. The image split alone leaves that ambiguity unresolved.
- Ultrasonic readings depend on sensor placement and the echo returned by a surface. Camera detection depends on visibility and can miss small or occluded people.
- The 100 cm threshold is a prototype setting. Truck blind spot coverage, warning placement, latency on a vehicle, and performance in traffic remain unvalidated. This coursework prototype is for bench use.

## Research background

Using range to trigger inference lets the ESP32 handle echo timing and keeps the model on the host. The camera adds a person label to a side check, while PIR records when movement occurs.

- Jansen and Varotto studied where truck drivers looked for cyclists at intersections, giving context for the project's goal of making nearby people easier to notice. [Caught in the blind spot of a truck (2022)](https://doi.org/10.1016/j.aap.2022.106759)
- Tomasch and Smit studied an aftermarket warning system on heavy goods vehicles and buses in regular use. Their study illustrates the field evidence needed to assess a driver warning beyond a bench demonstration. [Naturalistic driving study on blind spot monitoring (2023)](https://doi.org/10.1016/j.aap.2023.107242)
- Jeong and Kim studied multi-directional ultrasonic coverage on heavy vehicles, including tests under adverse weather. Their vehicle-specific layouts put the prototype's two fixed measurement points in context. [Empirical validation of multidirectional ultrasonic detection (2025)](https://doi.org/10.3390/s25175287)
- Dollár and colleagues evaluated camera pedestrian detectors by factors such as pedestrian size and occlusion. These factors matter when positioning the webcam and evaluating missed detections. [Pedestrian detection benchmark (2012)](https://doi.org/10.1109/TPAMI.2011.155)
- Aulia Rahmi and Yusfi used an ESP32-CAM, a trained YOLO model, and MQTT in a truck blind spot prototype. This project uses a USB webcam, pretrained YOLO11n on a host computer, and USB serial for the two side checks. [Truck blind spot detection with computer vision and ultrasonic sensing (2026)](https://doi.org/10.25077/jfu.15.5.490-496.2026)

## Repository structure

| File | Purpose |
| --- | --- |
| [`ultrasonic_yolo/ultrasonic_yolo.ino`](ultrasonic_yolo/ultrasonic_yolo.ino) | Main ESP32 sketch for ranging, LED decisions, PIR events, and serial exchange |
| [`yolo_uart.py`](yolo_uart.py) | Webcam capture, host inference, preview, and UART replies |
| [`ultrasonic_led_test/ultrasonic_led_test.ino`](ultrasonic_led_test/ultrasonic_led_test.ino) | Standalone test for the ultrasonic sensors and LEDs |
| [`requirements.txt`](requirements.txt) | Python package requirements |
| [`.gitignore`](.gitignore) | Local model weights, environments, and build output exclusions |

## Acknowledgments and licensing

The project uses [Arduino-ESP32](https://github.com/espressif/arduino-esp32), [OpenCV for Python](https://github.com/opencv/opencv-python), [pySerial](https://pyserial.readthedocs.io/en/latest/), and [Ultralytics YOLO11](https://docs.ultralytics.com/models/yolo11). The weights come from Ultralytics under its [upstream licensing terms](https://www.ultralytics.com/license). The supplied coursework source had no project license.
