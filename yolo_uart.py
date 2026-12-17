"""Run with an ESP32 COM port, for example: python yolo_uart.py --port COM3."""

import argparse
import time
from pathlib import Path

import cv2
import serial
from ultralytics import YOLO


BAUD_RATE = 115200
BOX_DISPLAY_SECONDS = 1.0
MOTION_DISPLAY_SECONDS = 3.0
MODEL_PATH = Path(__file__).resolve().with_name("yolo11n.pt")
WINDOW = "Ultrasonic + YOLO"
SIDES = ("LEFT", "RIGHT")
CAMERA_SIZE = (1024, 768)  # Preserve the USB webcam's full 4:3 view.
PREVIEW_BOUNDS = (1280, 720)
DETECTION_STYLES = {
    0: ("PERSON", (0, 255, 0)),
    2: ("CAR", (0, 165, 255)),
    3: ("MOTORCYCLE", (255, 170, 0)),
}


def classify(model, frame, split, thresholds, swap_sides, active):
    result = model.predict(
        frame, classes=list(DETECTION_STYLES), conf=min(thresholds.values()),
        imgsz=640, verbose=False,
    )[0]
    found = [set(), set()]
    for box in result.boxes:
        class_id = int(box.cls.item())
        confidence = box.conf.item()
        threshold = thresholds.get(class_id)
        if threshold is None or confidence < threshold:
            continue
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        side = int((x1 + x2) / 2 >= split)
        if swap_sides:
            side = 1 - side
        if not active[side]:
            continue
        label, color = DETECTION_STYLES[class_id]
        found[side].add(label)
        cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
        cv2.putText(
            frame, f"{SIDES[side]} {label} {confidence:.2f}",
            (int(x1), max(20, int(y1) - 8)),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2,
        )
    return found


def reply_to_check(message, uart, model, frame, args):
    fields = message.split(",")
    if len(fields) != 6:
        return None
    _, identifier, left, right, left_cm, right_cm = fields
    if not identifier.isdecimal() or left not in ("0", "1") or right not in ("0", "1"):
        return None
    if left == right == "0":
        return None

    active = (left == "1", right == "1")
    print(f"CHECK {identifier}: left {left_cm} cm, right {right_cm} cm", flush=True)
    states = ["UNKNOWN" if triggered else "NOT_CHECKED" for triggered in active]
    detection_frame = None
    vehicles = []
    if frame is not None:
        snapshot = frame.copy()
        thresholds = {0: args.confidence, 2: args.car_confidence, 3: args.motorcycle_confidence}
        try:
            found = classify(
                model, snapshot, snapshot.shape[1] * args.split,
                thresholds, args.swap_sides, active,
            )
        except Exception as exc:
            print(f"Inference error: {exc}", flush=True)
        else:
            if any(found):
                detection_frame = snapshot
            for side, labels in enumerate(found):
                if active[side]:
                    # The UART result controls the person alarm. Vehicles are shown locally.
                    states[side] = "PERSON" if "PERSON" in labels else "NO_PERSON"
                vehicles.extend(f"{SIDES[side]} {label}" for label in sorted(labels - {"PERSON"}))

    response = f"RESULT,{identifier},{states[0]},{states[1]}"
    uart.write(f"{response}\n".encode("ascii"))
    print(response, flush=True)
    if vehicles:
        print(f"VEHICLES {identifier}: {', '.join(vehicles)}", flush=True)
    return f"Last check: L={states[0]} R={states[1]}", detection_frame


def show_preview(frame, args, status, motion_sides):
    height, width = frame.shape[:2]
    divider = int(width * args.split)
    color = (0, 255, 255)
    cv2.line(frame, (divider, 0), (divider, height - 1), color, 2)
    labels = SIDES[::-1] if args.swap_sides else SIDES
    for x, label in zip((10, divider + 10), labels):
        cv2.putText(frame, label, (x, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.65, color, 2)
    cv2.putText(
        frame, status, (10, height - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1
    )
    if motion_sides:
        cv2.putText(
            frame, f"Recent motion: {', '.join(motion_sides)}", (10, height - 36),
            cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2,
        )
    cv2.imshow(WINDOW, frame)


def run_session(uart, camera, model, args):
    # Many classic ESP32 boards reset when USB serial opens.
    time.sleep(2)
    uart.reset_input_buffer()
    buffer = bytearray()
    acknowledged = False
    last_ready = -float("inf")
    status = "Waiting for ESP32"
    detection_frame = None
    show_detection_until = 0.0
    motion_until = {}
    while True:
        now = time.monotonic()
        if not acknowledged and now - last_ready >= 1:
            uart.write(b"READY\n")
            last_ready = now

        ok, frame = camera.read()
        if not ok:
            frame = None

        buffer.extend(uart.read(uart.in_waiting or 1))
        while b"\n" in buffer:
            raw, _, buffer = buffer.partition(b"\n")
            message = raw.decode("ascii", errors="replace").rstrip("\r")
            if message == "ACK":
                if not acknowledged:
                    print("ESP32 connected", flush=True)
                    status = "Waiting for ultrasonic trigger"
                acknowledged = True
            elif message == "STATUS,BOOT,WAITING":
                acknowledged = False
                last_ready = -float("inf")
                status = "Waiting for ESP32"
                detection_frame = None
                motion_until.clear()
            elif message.startswith("MOTION,"):
                _, side = message.split(",", 1)
                if side in SIDES:
                    motion_until[side] = time.monotonic() + MOTION_DISPLAY_SECONDS
                    print(f"MOTION: {side}", flush=True)
            elif message.startswith("STATUS,"):
                print(message, flush=True)
                if message == "STATUS,TIMEOUT,UNKNOWN":
                    status = "ESP32 timed out waiting for a result"
                    detection_frame = None
            elif acknowledged and message.startswith("CHECK,"):
                result = reply_to_check(message, uart, model, frame, args)
                if result is not None:
                    status, detection_frame = result
                    show_detection_until = time.monotonic() + BOX_DISPLAY_SECONDS

        if len(buffer) > 4096:
            buffer.clear()
        now = time.monotonic()
        motion_sides = [side for side in SIDES if motion_until.get(side, 0.0) > now]
        # Keep the annotated snapshot visible between live frames.
        if detection_frame is not None and now < show_detection_until:
            show_preview(detection_frame.copy(), args, status, motion_sides)
        elif frame is not None:
            show_preview(frame, args, status, motion_sides)
        else:
            time.sleep(0.05)
        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            return
        if acknowledged and key in (ord("b"), ord("B")):
            uart.write(b"BUZZER,TOGGLE\n")


def main():
    parser = argparse.ArgumentParser(description="Detect people, cars, and motorcycles on ESP32 ultrasonic triggers.")
    parser.add_argument("--port", required=True, help="ESP32 serial port, such as COM3")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    parser.add_argument(
        "--camera-size", type=int, nargs=2, metavar=("WIDTH", "HEIGHT"),
        default=CAMERA_SIZE, help="Requested capture size (default: %(default)s)",
    )
    parser.add_argument(
        "--confidence", "--person-confidence", type=float, default=0.5,
        help="Person confidence threshold (default: %(default)s)",
    )
    parser.add_argument(
        "--car-confidence", type=float, default=0.70,
        help="Car confidence threshold (default: %(default)s)",
    )
    parser.add_argument(
        "--motorcycle-confidence", type=float, default=0.70,
        help="Motorcycle confidence threshold (default: %(default)s)",
    )
    parser.add_argument("--split", type=float, default=0.5, help="Left/right divider as a fraction of image width")
    parser.add_argument("--swap-sides", action="store_true", help="Reverse the camera-to-sensor side mapping")
    args = parser.parse_args()
    if any(dimension < 1 for dimension in args.camera_size):
        parser.error("--camera-size requires positive width and height")
    if not 0 < args.split < 1:
        parser.error("--split must be between 0 and 1")
    if not 0 < args.confidence <= 1:
        parser.error("--confidence must be greater than 0 and at most 1")
    if not 0 < args.car_confidence <= 1:
        parser.error("--car-confidence must be greater than 0 and at most 1")
    if not 0 < args.motorcycle_confidence <= 1:
        parser.error("--motorcycle-confidence must be greater than 0 and at most 1")

    camera = cv2.VideoCapture(args.camera)
    try:
        width, height = args.camera_size
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        ok, frame = camera.read()
        if not ok:
            # Some webcam drivers fail to deliver frames after a mode change.
            camera.release()
            camera = cv2.VideoCapture(args.camera)
            ok, frame = camera.read()
        if not ok:
            raise SystemExit(f"Cannot read camera {args.camera}. Check the camera index and USB connection.")
        height, width = frame.shape[:2]
        print(f"Camera {args.camera} capture: {width}x{height}", flush=True)
        model = YOLO(str(MODEL_PATH))
        with serial.Serial(args.port, BAUD_RATE, timeout=0, write_timeout=1) as uart:
            # Fit the full camera image in a resizable window at its original aspect ratio.
            scale = min(PREVIEW_BOUNDS[0] / width, PREVIEW_BOUNDS[1] / height)
            cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
            cv2.resizeWindow(WINDOW, round(width * scale), round(height * scale))
            run_session(uart, camera, model, args)
    except serial.SerialException as exc:
        raise SystemExit(f"Serial error on {args.port}: {exc}") from exc
    except KeyboardInterrupt:
        pass
    finally:
        camera.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
