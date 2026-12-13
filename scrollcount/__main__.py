import argparse
import sys


def main():
    p = argparse.ArgumentParser(prog="scrollcount", description="Satirical GitHub stats: your doomscrolling, committed.")
    sub = p.add_subparsers(dest="cmd", required=True)

    w = sub.add_parser("watch", help="track thumb scrolls via webcam")
    w.add_argument("--camera", type=int, default=0)
    w.add_argument("--threshold", type=float, default=0.35, help="flick size in hand-lengths (lower = more sensitive)")
    w.add_argument("--window", type=float, default=0.45, help="seconds a flick must happen within")
    w.add_argument("--cooldown", type=float, default=0.5, help="min seconds between scrolls")
    w.add_argument("--direction", choices=["up", "down", "any"], default="up")
    w.add_argument("--dry-run", action="store_true", help="count on screen only, save nothing")
    w.add_argument("--push-every", type=int, default=300, help="seconds between widget updates on GitHub (0 = only on exit)")
    w.add_argument("--no-window", action="store_true", help="don't show the camera preview")

    r = sub.add_parser("record", help="record one event (used by hooks)")
    r.add_argument("kind", choices=["scroll", "enter"])

    sub.add_parser("render", help="regenerate assets/scroll-graph.svg")
    sub.add_parser("sync", help="render and publish the widget to the stats branch")
    sub.add_parser("stats", help="print stats")

    a = p.parse_args()
    if a.cmd == "watch":
        from .webcam import run
        run(a.camera, a.threshold, a.window, a.cooldown, a.direction, a.dry_run, a.push_every, not a.no_window)
    elif a.cmd == "record":
        from .store import record
        try:
            record(a.kind)
        except Exception as e:  # hooks must never break Claude
            print(f"scrollcount: {e}", file=sys.stderr)
    elif a.cmd == "render":
        from .render import write_all
        print(write_all())
    elif a.cmd == "sync":
        from .store import sync
        print("published to stats branch" if sync() else "rendered locally (no git remote yet)")
    elif a.cmd == "stats":
        from .render import stats, _verdict
        from .store import load_events
        s = stats(load_events())
        s.pop("per_day")
        for k, v in s.items():
            print(f"{k:>8}: {v}")
        print(f"    rank: {_verdict(s)}")


if __name__ == "__main__":
    main()
