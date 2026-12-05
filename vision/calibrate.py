import argparse
import os

import cv2

from vision.calibration import CONFIG_PATH, calibrate_from_points, save_config


class _Picker:
    def __init__(self):
        self.points = []
        self.done = False

    def callback(self, event, x, y, flags, param):
        if event != cv2.EVENT_LBUTTONDOWN or self.done or len(self.points) >= 2:
            return
        self.points.append((x, y))
        print(f"Point {len(self.points)}: ({x}, {y})")


def _load_frame(image_path, camera_index):
    if image_path:
        frame = cv2.imread(image_path)
        if frame is None:
            raise RuntimeError(f"Could not read image: {image_path}")
        return frame, None

    backend = cv2.CAP_DSHOW if os.name == "nt" else 0
    capture = cv2.VideoCapture(camera_index, backend)
    if not capture.isOpened() and backend != 0:
        capture.release()
        capture = cv2.VideoCapture(camera_index)
    if not capture.isOpened():
        raise RuntimeError(f"Could not open webcam index {camera_index}")

    ok, frame = capture.read()
    if not ok or frame is None:
        capture.release()
        raise RuntimeError("Could not capture a frame from the webcam")
    return frame, capture


def calibrate_image(frame, height_mm, top_y, bottom_y, output):
    frame_height = frame.shape[0]
    top_y = float(top_y)
    bottom_y = float(bottom_y)
    if not 0 <= top_y < bottom_y <= frame_height:
        raise ValueError(
            f"top-y and bottom-y must satisfy 0 <= top-y < bottom-y <= {frame_height}"
        )

    calibration = calibrate_from_points(top_y, bottom_y, height_mm)
    save_config(calibration, path=output)
    print(f"Reference height: {calibration['reference_height_px']:.1f} px")
    print(f"Scale: {calibration['pixels_per_mm']:.4f} px/mm")
    print(f"Saved calibration to {output}")
    return calibration


def _run_interactive(frame, height_mm, output):
    picker = _Picker()
    cv2.namedWindow("Calibration")
    cv2.setMouseCallback("Calibration", picker.callback)

    print("Click the TOP of the reference object, then the BOTTOM. Press q to cancel.")
    try:
        while True:
            view = frame.copy()
            for index, (x, y) in enumerate(picker.points, start=1):
                cv2.circle(view, (x, y), 5, (0, 0, 255), -1)
                cv2.putText(view, str(index), (x + 8, y - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
            if len(picker.points) == 2:
                cv2.line(view, picker.points[0], picker.points[1], (0, 255, 0), 2)

            cv2.imshow("Calibration", view)
            key = cv2.waitKey(30) & 0xFF
            if key == ord("q"):
                break

            if len(picker.points) == 2 and not picker.done:
                calibration = calibrate_from_points(
                    picker.points[0][1], picker.points[1][1], height_mm
                )
                save_config(calibration, path=output)
                print(f"Reference height: {calibration['reference_height_px']:.1f} px")
                print(f"Scale: {calibration['pixels_per_mm']:.4f} px/mm")
                print(f"Saved calibration to {output}")
                picker.done = True
                cv2.putText(view, "CALIBRATION SAVED", (20, 40),
                            cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                cv2.imshow("Calibration", view)
                cv2.waitKey(1500)
                break
    finally:
        cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", help="Path to a still image of the reference object")
    parser.add_argument("--camera-index", type=int, default=0)
    parser.add_argument("--height-mm", type=float, help="True height of the reference object")
    parser.add_argument("--top-y", "--top", dest="top_y", type=float,
                        help="Top edge y coordinate for non-interactive calibration")
    parser.add_argument("--bottom-y", "--bottom", dest="bottom_y", type=float,
                        help="Bottom edge y coordinate for non-interactive calibration")
    parser.add_argument("--output", default=CONFIG_PATH)
    args = parser.parse_args()

    if (args.top_y is None) != (args.bottom_y is None):
        parser.error("--top-y and --bottom-y must be provided together")

    height_mm = args.height_mm
    if height_mm is None:
        height_mm = float(input("Enter the true reference height in mm: "))

    frame, capture = _load_frame(args.image, args.camera_index)
    try:
        if args.top_y is not None:
            calibrate_image(frame, height_mm, args.top_y, args.bottom_y, args.output)
            return

        try:
            _run_interactive(frame, height_mm, args.output)
        except cv2.error as exc:
            raise SystemExit(
                "Interactive calibration needs an OpenCV GUI build, but this "
                "installation is headless. Re-run with --top-y and --bottom-y "
                "using coordinates measured in an image viewer.\n"
                f"OpenCV error: {exc}"
            ) from exc
    finally:
        if capture is not None:
            capture.release()


if __name__ == "__main__":
    main()
