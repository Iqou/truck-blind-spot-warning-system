"""Test person, car, and motorcycle detection from a webcam."""

import argparse
from pathlib import Path

import cv2
from ultralytics import YOLO

MODEL_PATH = Path(__file__).resolve().with_name("yolo11n.pt")
WINDOW = "YOLO Vehicle Test"
CAMERA_SIZE = (1024, 768)
PREVIEW_BOUNDS = (1280, 720)
SIDES = ("LEFT", "RIGHT")
DETECTION_LABELS = {0: "PERSON", 2: "CAR", 3: "MOTORCYCLE"}
DETECTION_COLORS = {
    "PERSON": (220, 100, 255),
    "CAR": (0, 255, 0),
    "MOTORCYCLE": (255, 170, 0),
}


def annotate_frame(model, frame, args, thresholds):
    height, width = frame.shape[:2]
    divider = width * args.split
    result = model.predict(
        frame,
        classes=list(DETECTION_LABELS),
        conf=min(thresholds.values()),
        imgsz=640,
        verbose=False,
    )[0]

    guide_color = (0, 255, 255)
    labels = SIDES[::-1] if args.swap_sides else SIDES
    cv2.line(frame, (int(divider), 0), (int(divider), height - 1), guide_color, 2)
    for x, side in zip((10, int(divider) + 10), labels):
        cv2.putText(
            frame, side, (x, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.65, guide_color, 2
        )

    detected = [set(), set()]
    for box in result.boxes:
        class_id = int(box.cls.item())
        confidence = box.conf.item()
        threshold = thresholds.get(class_id)
        if threshold is None or confidence < threshold:
            continue
        label = DETECTION_LABELS[class_id]

        x1, y1, x2, y2 = box.xyxy[0].tolist()
        side = int((x1 + x2) / 2 >= divider)
        if args.swap_sides:
            side = 1 - side
        detected[side].add(label)

        color = DETECTION_COLORS[label]
        cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
        cv2.putText(
            frame,
            f"{SIDES[side]} {label} {confidence:.2f}",
            (int(x1), max(45, int(y1) - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            color,
            2,
        )

    left, right = (" + ".join(sorted(objects)) or "No detection" for objects in detected)
    cv2.putText(
        frame,
        f"L: {left}   R: {right}",
        (10, height - 15),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        guide_color,
        1,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Test YOLO person, car, and motorcycle detection with a webcam."
    )
    parser.add_argument(
        "--camera", type=int, default=1, help="Camera index (default: 1, USB webcam)"
    )
    parser.add_argument(
        "--camera-size",
        type=int,
        nargs=2,
        metavar=("WIDTH", "HEIGHT"),
        default=CAMERA_SIZE,
        help="Requested camera size (default: 1024 768)",
    )
    parser.add_argument(
        "--confidence",
        type=float,
        default=0.3,
        help="Fallback threshold for each class (default: %(default)s)",
    )
    for label in DETECTION_LABELS.values():
        parser.add_argument(
            f"--{label.lower()}-confidence",
            type=float,
            help=f"Threshold for {label.lower()} detections (defaults to --confidence)",
        )
    parser.add_argument(
        "--split",
        type=float,
        default=0.5,
        help="Left/right dividing line as a fraction of width",
    )
    parser.add_argument(
        "--swap-sides", action="store_true", help="Reverse the camera-to-side mapping"
    )
    args = parser.parse_args()

    if not 0 < args.confidence <= 1:
        parser.error("--confidence must be greater than 0 and at most 1")
    thresholds = {}
    for class_id, label in DETECTION_LABELS.items():
        name = label.lower()
        override = getattr(args, f"{name}_confidence")
        threshold = args.confidence if override is None else override
        if not 0 < threshold <= 1:
            parser.error(f"--{name}-confidence must be greater than 0 and at most 1")
        thresholds[class_id] = threshold
    if not 0 < args.split < 1:
        parser.error("--split must be between 0 and 1")
    if any(dimension < 1 for dimension in args.camera_size):
        parser.error("--camera-size requires positive width and height")
    if not MODEL_PATH.is_file():
        raise SystemExit(f"Model file missing: {MODEL_PATH}")

    camera = cv2.VideoCapture(args.camera)
    try:
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, args.camera_size[0])
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, args.camera_size[1])
        ok, frame = camera.read()
        if not ok:
            camera.release()
            camera = cv2.VideoCapture(args.camera)
            ok, frame = camera.read()
        if not ok:
            raise SystemExit(
                f"Cannot read camera {args.camera}. Check the camera index and availability."
            )

        height, width = frame.shape[:2]
        print(
            f"Camera {args.camera} capture: {width}x{height}. Press Q to quit.",
            flush=True,
        )
        model = YOLO(str(MODEL_PATH))
        scale = min(PREVIEW_BOUNDS[0] / width, PREVIEW_BOUNDS[1] / height)
        cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow(WINDOW, round(width * scale), round(height * scale))

        while True:
            annotate_frame(model, frame, args, thresholds)
            cv2.imshow(WINDOW, frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                return
            try:
                if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    return
            except cv2.error:
                return
            ok, frame = camera.read()
            if not ok:
                raise SystemExit(f"Lost the video feed from camera {args.camera}.")
    except KeyboardInterrupt:
        pass
    finally:
        camera.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
