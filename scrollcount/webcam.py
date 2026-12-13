"""Watch the webcam, detect thumb-scroll flicks, log each one."""
import queue
import select
import sys
import termios
import tty
import threading
import time
import urllib.request
from collections import deque

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

from . import store

MODEL = store.ROOT / "models" / "hand_landmarker.task"
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/latest/hand_landmarker.task")

WRIST, THUMB_TIP, INDEX_MCP, MIDDLE_MCP = 0, 4, 5, 9


def ensure_model():
    if not MODEL.exists():
        MODEL.parent.mkdir(parents=True, exist_ok=True)
        print("downloading hand model…")
        urllib.request.urlretrieve(MODEL_URL, MODEL)
    return str(MODEL)


class FlickDetector:
    """One per hand. Tracks thumb tip relative to the hand and fires on a fast flick.

    v = vertical offset of thumb tip from index knuckle, in units of hand size,
    so moving the whole hand / phone doesn't count, only the thumb.
    """

    def __init__(self, threshold, window, cooldown, direction):
        self.threshold, self.window, self.cooldown, self.direction = threshold, window, cooldown, direction
        self.hist = deque()
        self.last_fire = 0.0
        self.last_v = None

    def update(self, t, lm):
        size = ((lm[WRIST].x - lm[MIDDLE_MCP].x) ** 2 + (lm[WRIST].y - lm[MIDDLE_MCP].y) ** 2) ** 0.5
        if size < 0.04:  # hand too far away to trust
            return False
        v = (lm[THUMB_TIP].y - lm[INDEX_MCP].y) / size
        self.last_v = v
        self.hist.append((t, v))
        while self.hist and t - self.hist[0][0] > self.window:
            self.hist.popleft()
        if t - self.last_fire < self.cooldown or len(self.hist) < 3:
            return False
        vals = [x for _, x in self.hist]
        up = max(vals) - v      # thumb moved up (y decreases) recently
        down = v - min(vals)
        swing = {"up": up, "down": down, "any": max(up, down)}[self.direction]
        if swing > self.threshold:
            self.last_fire = t
            self.hist.clear()
            return True
        return False


def _recorder(q, dry_run):
    while True:
        kind = q.get()
        if kind is None:
            return
        if dry_run:
            continue
        try:
            store.record(kind)
        except Exception as e:  # never kill the camera loop
            print("record failed:", e)


def _pusher(interval, stop):
    while not stop.wait(interval):
        try:
            if store.sync():
                print("widget updated on github ✅")
        except Exception as e:
            print("sync failed:", e)


def _key_listener(quit_evt):
    """Let 'q' typed in the terminal quit too (cv2 only sees keys when its window is focused)."""
    fd = sys.stdin.fileno()
    while not quit_evt.is_set():
        r, _, _ = select.select([fd], [], [], 0.2)
        if r and sys.stdin.read(1).lower() == "q":
            quit_evt.set()


def run(camera=0, threshold=0.35, window=0.45, cooldown=0.5, direction="up",
        dry_run=False, push_interval=300, show=True):
    landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=ensure_model()),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=2,
        min_hand_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    ))
    cap = cv2.VideoCapture(camera)
    if not cap.isOpened():
        raise SystemExit("couldn't open webcam. on macOS: System Settings → Privacy & Security → Camera → allow your terminal")

    start = 0 if dry_run else sum(e.get("kind") == "scroll" for e in store.load_events())
    q, counter, stop = queue.Queue(), {"n": start}, threading.Event()
    threading.Thread(target=_recorder, args=(q, dry_run), daemon=True).start()
    if not dry_run and push_interval > 0:
        threading.Thread(target=_pusher, args=(push_interval, stop), daemon=True).start()

    quit_evt = threading.Event()
    term_state = None
    if sys.stdin.isatty():
        term_state = termios.tcgetattr(sys.stdin.fileno())
        tty.setcbreak(sys.stdin.fileno())
        threading.Thread(target=_key_listener, args=(quit_evt,), daemon=True).start()

    detectors = {}
    flash_until = 0.0
    t0 = time.monotonic()
    last_ts = -1
    print(f"watching… {'(dry run, nothing saved) ' if dry_run else ''}press q (here or in the camera window) or ctrl+c to quit")
    try:
        while not quit_evt.is_set():
            ok, frame = cap.read()
            if not ok:
                break
            now = time.monotonic()
            ts = max(int((now - t0) * 1000), last_ts + 1)
            last_ts = ts
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            res = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)

            vs = []
            for i, lm in enumerate(res.hand_landmarks):
                side = res.handedness[i][0].category_name if res.handedness else str(i)
                det = detectors.setdefault(side, FlickDetector(threshold, window, cooldown, direction))
                if det.update(now, lm):
                    q.put("scroll")
                    counter["n"] += 1
                    flash_until = now + 0.25
                    print(f"scroll #{counter['n']}")
                if det.last_v is not None:
                    vs.append(f"{side[0]}:{det.last_v:+.2f}")
                if show:
                    h, w = frame.shape[:2]
                    for j in (WRIST, INDEX_MCP, MIDDLE_MCP):
                        cv2.circle(frame, (int(lm[j].x * w), int(lm[j].y * h)), 4, (200, 200, 200), -1)
                    cv2.circle(frame, (int(lm[THUMB_TIP].x * w), int(lm[THUMB_TIP].y * h)), 9, (147, 92, 255), -1)

            if show:
                frame = cv2.flip(frame, 1)
                if now < flash_until:
                    cv2.rectangle(frame, (0, 0), (frame.shape[1] - 1, frame.shape[0] - 1), (147, 92, 255), 12)
                cv2.putText(frame, f"scrolls: {counter['n']}", (16, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 2)
                cv2.putText(frame, f"thumb {' '.join(vs) or '-'}  thr {threshold}", (16, 72),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
                cv2.imshow("scroll-count", frame)
                if (cv2.waitKey(1) & 0xFF) in (ord("q"), 27):
                    break
                if cv2.getWindowProperty("scroll-count", cv2.WND_PROP_VISIBLE) < 1:
                    break  # window closed
    except KeyboardInterrupt:
        pass
    finally:
        quit_evt.set()
        if term_state is not None:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, term_state)
        stop.set()
        q.put(None)
        cap.release()
        cv2.destroyAllWindows()
        landmarker.close()
        time.sleep(0.3)
        if not dry_run:
            print("final sync…")
            store.sync()
