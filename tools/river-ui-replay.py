#!/usr/bin/env python3
"""Run bounded UI replays on River over SSH. Stop and preserve evidence on failure."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shlex
import subprocess
import time
import zlib

UI_SHA = "51c940fd789134e543fa6e382ce05721bcb53c3f3e51cb15509ebbb450146012"
BIN = "/usr/local/bin/"
TRACE = BIN + "river-fb-trace344"
CANVAS = (0, 0, 1125, 2436)
PANEL = (1080, 2270)
PROCESSES = ("backboardd", "SpringBoard", "Spotlight", "searchd")


def utc():
    return datetime.now(timezone.utc).isoformat()


def panel_point(x, y, viewport):
    if not (0 <= x < PANEL[0] and 0 <= y < PANEL[1]):
        raise ValueError("gesture coordinate is outside the panel")
    if viewport == "crop":
        return (x + 20) / 1125, (y + 83) / 2436
    logical_x = max(0, min(1124, ((x - 16) * 1125 + 524) // 1048))
    return logical_x / 1125, ((y * 2436 + 1135) // 2270) / 2436


def gesture_args(values, viewport):
    x, y, x2, y2, duration = values
    if not 32 <= duration <= 1200:
        raise ValueError("gesture duration must be 32–1200 ms")
    points = panel_point(x, y, viewport) + panel_point(x2, y2, viewport)
    args = ["gesture", *(f"{point:.7f}" for point in points), str(duration)]
    if min(x, y, PANEL[0] - 1 - x, PANEL[1] - 1 - y) < 48:
        args.append("edge")
    return args


FRAME_FORMATS = ((b"P5\n225 487\n255\n", 225, 487, 1),
                 (b"P6\n375 812\n255\n", 375, 812, 3))


def frame_signature(frame):
    for header, width, height, channels in FRAME_FORMATS:
        if frame.startswith(header) and len(frame) == len(header) + width * height * channels:
            break
    else:
        raise ValueError("invalid 0349 screen frame")
    pixels = memoryview(frame)[len(header):]
    # Ignore the status clock and dock. Match the icon and search-field region.
    signature = []
    for y in range(56, 520, 5):
        row = (y * height // 812) * width
        for x in range(12, 363, 5):
            i = channels * (row + x * width // 375)
            brightness = pixels[i] if channels == 1 else (pixels[i] + 2 * pixels[i + 1] + pixels[i + 2]) / 4
            signature.append(brightness / 255)
    return signature


def reference_state(frame, refs):
    signature = frame_signature(frame)
    distances = sorted((sum(abs(a - b) for a, b in zip(signature, ref)) / len(signature), name)
                       for name, ref in refs.items())
    best, name = distances[0]
    return name if best < .14 and distances[1][0] - best > .035 else "unknown"


def timing_ns(times):
    gaps = sorted(right - left for left, right in zip(times, times[1:]))
    return {
        "count": len(times),
        "max_gap_ns": gaps[-1] if gaps else None,
        "p95_gap_ns": gaps[math.ceil(.95 * len(gaps)) - 1] if gaps else None,
    }


class NoPresentation(RuntimeError):
    pass


class GestureNoPresentation(NoPresentation):
    pass


def process_ids(rows):
    result = {}
    for row in rows.decode(errors="replace").splitlines():
        fields = row.split()
        if len(fields) == 5 and fields[0].isdecimal() and fields[-1] in PROCESSES:
            result[fields[-1]] = fields[0]
    return result


class River:
    def __init__(self, args, directory):
        self.directory = directory
        self.refs = {name: frame_signature(path.read_bytes()) for name, path in
                     (("home", args.home_reference), ("spotlight", args.spotlight_reference)) if path}
        self.ssh = ["ssh", "-F", "/dev/null", "-o", "Compression=yes", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                    "-o", "IdentityAgent=none", "-o", "StrictHostKeyChecking=yes",
                    "-o", "HostKeyAlias=192.168.7.2", "-o", "ConnectTimeout=5",
                    "-o", "KexAlgorithms=curve25519-sha256,curve25519-sha256@libssh.org",
                    "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=4",
                    "-i", str(args.identity), f"root@{args.host}"]
        self.helper = None
        self.trace = TRACE
        self.viewport = None

    def stage(self, name, path):
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        target = f"/private/var/tmp/{name}-{digest[:12]}"
        self.read(f"{name}-stage", [BIN + "rput", target, "0755"], data=data)
        installed = self.read(f"{name}-sha", [BIN + "river-file-sha339", target])
        if installed.split() != [digest.encode(), str(len(data)).encode()]:
            raise RuntimeError(f"deployed {name} does not match the local binary")
        return target

    def prepare(self, args):
        if args.mode != "capture":
            sha = self.read("installed-ui-sha", [BIN + "river-file-sha339", "/usr/local/lib/libcgprobe.dylib"])
            if sha.split()[:1] != [args.ui_sha.encode()]:
                raise RuntimeError("installed SpringBoard library does not match the selected candidate")
        self.helper = self.stage("river-ui-replay", args.helper)
        if args.trace_helper and args.mode != "capture":
            self.trace = self.stage("river-fb-trace", args.trace_helper)
        if args.mode in ("spotlight", "gesture") or (args.trace_helper and args.mode == "observe"):
            self.viewport = self.read("viewport", [self.helper, "viewport"]).decode().strip()
            if args.mode != "observe" and self.viewport != args.viewport:
                raise RuntimeError(f"installed viewport is {self.viewport}; replay requested {args.viewport}")

    def read(self, name, argv, timeout=18, data=None):
        command = argv if isinstance(argv, str) else shlex.join(argv)
        with (self.directory / name).open("xb") as out, (self.directory / f"{name}.stderr").open("xb") as err:
            r = subprocess.run(self.ssh + [command], input=data, stdin=subprocess.DEVNULL if data is None else None,
                               stdout=out, stderr=err, timeout=timeout)
        if r.returncode:
            raise RuntimeError(f"{name} exited {r.returncode}; see its stderr")
        return (self.directory / name).read_bytes()

    def mark(self, name, **fields):
        with (self.directory / "events.jsonl").open("a") as out:
            out.write(json.dumps({"utc": utc(), "event": name, **fields}) + "\n")

    def snapshot(self, name, gesture=None, observation_seconds=1.25):
        self.read(f"{name}-trace-start", [self.trace, "--start"], timeout=10)
        try:
            if gesture:
                self.mark("gesture-start", step=name, gesture=gesture)
                self.read(f"{name}-gesture", [self.helper, *gesture], timeout=8)
                self.mark("gesture-return", step=name)
            time.sleep(observation_seconds)
        finally:
            self.read(f"{name}-trace-stop", [self.trace, "--stop"], timeout=10)
        trace = json.loads(self.read(f"{name}-trace.json", [self.trace, "--read"], timeout=12))
        records = trace["records"]
        selected = records
        timing = {"attempts": timing_ns([r["time_ns"] for r in records]),
                  "retained_all_attempts": len(records) == trace["total"]}
        if trace.get("version") == 2 and self.viewport == "fit":
            selected = [r for r in records if r["scanout_submit_ns"]]
            finished = sum(bool(r["fit_finished_ns"]) for r in records)
            timing.update(scanout_submissions=timing_ns([r["scanout_submit_ns"] for r in selected]),
                          finished_without_scanout=finished - len(selected),
                          unfinished_attempts=len(records) - finished)
        self.mark("presentation-timing", step=name, **timing)
        if not records:
            error = GestureNoPresentation if gesture else NoPresentation
            raise error(f"{name}: no new presentation attempt")
        if not selected:
            raise RuntimeError(f"{name}: no completed scanout submission in the trace")
        latest = selected[-1]
        layer = latest["layers"][0]
        if (latest["mask"] != 1 or tuple(layer["source"]) != CANVAS or
                tuple(layer["destination"]) != CANVAS or layer["surface"] <= 0):
            raise RuntimeError(f"{name}: last attempt is not a full single-layer canvas")
        packed = self.read(f"{name}.pgm.zlib", [self.helper, "screen", str(layer["surface"])], timeout=32)
        decoder = zlib.decompressobj()
        frame = decoder.decompress(packed, 1_000_000)
        if not decoder.eof or decoder.unused_data:
            raise RuntimeError(f"{name}: incomplete or invalid frame transfer")
        state = reference_state(frame, self.refs) if self.refs else "unclassified"
        (self.directory / f"{name}.pgm").write_bytes(frame)
        self.mark("observed", step=name, state=state, surface=layer["surface"], swap=latest["swap"],
                  attempts=len(records), device_time_ns=latest["time_ns"],
                  scanout_submit_ns=latest.get("scanout_submit_ns") or None)
        print(f"{name}: {state} (surface {layer['surface']}, {len(records)} present attempts)", flush=True)
        return state

    def capture_vnode_pressure(self, name):
        try:
            return self.read(name, [self.helper, "vnode-pressure"], timeout=4)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
            print(f"{name}: {e}", flush=True)
            return b""

    def diagnose(self, *, resample_stall=False, system_stall=False, vnode_stall=False):
        self.mark("diagnostics-start")

        def capture(name, command, timeout):
            try:
                return self.read(name, command, timeout=timeout)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
                print(f"{name}: {e}", flush=True)
                return b""

        if system_stall and self.helper:
            self.mark("stall-system-start")
            saved = capture("stall-system.kcdata", [self.helper, "stackshot", "system"], 16)
            self.mark("stall-system-end", captured=bool(saved))
        if vnode_stall and self.helper:
            self.capture_vnode_pressure("stall-vnode-pressure.txt")

        with ThreadPoolExecutor(max_workers=2) as pool:
            kernel = pool.submit(capture, "failure-kernel.txt", [BIN + "river-kmsg"], 30)
            initial = process_ids(capture("failure-processes.txt", [BIN + "psx"], 12))
            pending = {}
            for name, pid in initial.items():
                helpers = [("txt", [BIN + "pstack"])]
                if self.helper:
                    helpers.append(("kcdata", [self.helper, "stackshot"]))
                for kind, helper in helpers:
                    pending[name, kind] = pool.submit(capture, f"failure-{name}-{pid}.{kind}",
                                                       [*helper, pid], 16)
            results = {key: bool(job.result()) for key, job in pending.items()}
            kernel_ok = bool(kernel.result())
            if resample_stall and self.helper:
                self.mark("stall-resample-start")
                latest = process_ids(capture("resample-processes.txt", [BIN + "psx"], 12))
                stable = {name: initial[name] for name in PROCESSES[:2]
                          if name in initial and initial[name] == latest.get(name)}
                repeated = {name: pool.submit(capture, f"resample-{name}-{pid}.kcdata",
                                              [self.helper, "stackshot", pid], 16)
                            for name, pid in stable.items()}
                self.mark("stall-resample-end", stable_pids=stable,
                          captured={name: bool(job.result()) for name, job in repeated.items()})
        ok = kernel_ok and all(results.get((name, kind), False)
                               for name in PROCESSES[:2] for kind in ("kcdata", "txt"))
        self.mark("diagnostics-end", kernel=kernel_ok, files_with_data=sum(results.values()),
                  attempted=len(results), core_capture_complete=ok)
        return ok



@contextmanager
def panel_video(river, camera, fps):
    if camera is None:
        yield
        return
    # The selected Mac camera must physically face the panel. No audio input.
    with (river.directory / "panel-video.stderr").open("xb") as log:
        video = river.directory / "panel.mp4"
        command = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-f", "avfoundation",
                   "-framerate", str(fps), "-i", f"{camera}:none", "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
                   "-pix_fmt", "yuv420p", "-fps_mode", "passthrough", "-movflags", "+faststart", str(video)]
        child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log)
        river.mark("camera-start", source=camera, fps=fps)
        try:
            time.sleep(1)
            if child.poll() is not None:
                raise RuntimeError("camera could not start; see panel-video.stderr")
            yield child
            if child.poll() is not None:
                raise RuntimeError("camera stopped during capture; see panel-video.stderr")
        finally:
            try:
                if child.poll() is None:
                    child.communicate(b"q\n", timeout=8)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            river.mark("camera-end", exit=child.returncode)
        if child.returncode != 0 or not video.is_file() or not video.stat().st_size:
            raise RuntimeError("camera did not finalize a recording; see panel-video.stderr")


def replay(args, river):
    try:
        state = river.snapshot("baseline")
    except NoPresentation:
        if not args.confirmed_home or args.mode not in ("spotlight", "gesture") or args.from_state != "home":
            raise
        state = "home"
        river.mark("baseline-confirmed-home", reason="no new attempt on idle screen")
    if args.mode == "observe":
        return
    home = gesture_args((540, 990, 540, 990, 50), args.viewport)
    if state == "spotlight" and args.mode == "spotlight" and args.start_spotlight:
        state = river.snapshot("initial-return-home", home)
    if state != "home":
        if args.mode != "gesture" or state != args.from_state:
            raise RuntimeError("active replay requires its verified starting screen")
    if args.mode == "gesture":
        if state != args.from_state:
            raise RuntimeError(f"gesture requires {args.from_state}; observed {state}")
        if river.snapshot("gesture", gesture_args(args.points, args.viewport)) != args.expect:
            raise RuntimeError(f"gesture did not reach {args.expect}")
        return
    for attempt in range(1, args.runs + 1):
        down = gesture_args((540, 635, 540, 1450, 320), args.viewport)
        if river.snapshot(f"{attempt:02}-open-spotlight", down) != "spotlight":
            raise RuntimeError("Spotlight did not reach the Search field and keyboard")
        if river.snapshot(f"{attempt:02}-return-home", home) != "home":
            raise RuntimeError("Spotlight did not return to Home")
    print(f"Completed {args.runs} Spotlight open/close cycles.", flush=True)

    if args.edge_checks:
        for side, x in (("left", 40), ("right", 1039)):
            down = gesture_args((x, 635, x, 1450, 320), args.viewport)
            if river.snapshot(f"{side}-edge-swipe", down) != "spotlight":
                raise RuntimeError(f"{side} edge swipe did not open Spotlight")
            tap = gesture_args((x, 990, x, 990, 50), args.viewport)
            if river.snapshot(f"{side}-edge-tap", tap) != "home":
                raise RuntimeError(f"{side} edge tap did not return to Home")
        print("Completed both fitted edge transitions.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("spotlight", "observe", "capture", "gesture"))
    parser.add_argument("--helper", type=Path, required=True)
    parser.add_argument("--trace-helper", type=Path, help="Optional signed trace reader with fit scanout timing")
    parser.add_argument("--home-reference", type=Path)
    parser.add_argument("--spotlight-reference", type=Path)
    parser.add_argument("--confirmed-home", action="store_true", help="Use a just-confirmed physical Home if idle produces no new frame")
    stall = parser.add_mutually_exclusive_group()
    stall.add_argument("--stall-resample", action="store_true",
                       help="Collect a second compositor stackshot pair if a gesture produces no attempts")
    stall.add_argument("--stall-system-stackshot", action="store_true",
                       help="Collect one system stackshot before other diagnostics on a zero-attempt gesture")
    parser.add_argument("--vnode-pressure", action="store_true",
                        help="Read vnode counts before replay and after a zero-attempt gesture")
    parser.add_argument("--edge-checks", action="store_true", help="Append left and right fit-mode Spotlight transitions")
    parser.add_argument("--start-spotlight", action="store_true", help="Dismiss a verified Spotlight baseline before replay")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--host", choices=("192.168.1.232", "192.168.7.2"), default="192.168.1.232")
    parser.add_argument("--ui-sha", default=UI_SHA)
    parser.add_argument("--runs", type=int, default=2, choices=range(1, 11))
    parser.add_argument("--points", nargs=5, type=int, metavar=("X", "Y", "X2", "Y2", "MS"))
    parser.add_argument("--expect", choices=("home", "spotlight"))
    parser.add_argument("--from-state", choices=("home", "spotlight"), default="home")
    parser.add_argument("--viewport", choices=("crop", "fit"), default="crop")
    parser.add_argument("--camera", type=int, help="AVFoundation video input index for an external panel recording")
    parser.add_argument("--camera-fps", type=int, choices=(24, 25, 30, 50, 60), default=30)
    args = parser.parse_args()
    if args.camera is not None and (args.camera < 0 or args.mode == "capture"):
        parser.error("--camera must be a nonnegative video input index on a replay or observe run")
    if bool(args.home_reference) != bool(args.spotlight_reference):
        parser.error("supply both reference frames together")
    if args.mode in ("spotlight", "gesture") and not args.home_reference:
        parser.error("screen checks require both reference frames")
    if (args.stall_resample or args.stall_system_stackshot) and args.mode not in ("spotlight", "gesture"):
        parser.error("stall stackshot options require spotlight or gesture mode")
    if args.vnode_pressure and args.mode not in ("spotlight", "gesture"):
        parser.error("--vnode-pressure requires spotlight or gesture mode")
    if args.edge_checks and (args.mode != "spotlight" or args.viewport != "fit"):
        parser.error("--edge-checks requires spotlight mode with --viewport fit")
    if args.mode == "gesture" and (not args.points or not args.expect):
        parser.error("gesture requires --points and --expect")
    if args.points:
        try:
            gesture_args(args.points, args.viewport)
        except ValueError as e:
            parser.error(str(e))
    os.umask(0o077)
    directory = args.output.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    print(f"Evidence: {directory}", flush=True)
    river = River(args, directory)
    try:
        river.prepare(args)
        if args.mode == "capture":
            if not river.diagnose():
                raise SystemExit("diagnostics incomplete; check evidence")
            return
        if args.vnode_pressure:
            river.capture_vnode_pressure("baseline-vnode-pressure.txt")
        with panel_video(river, args.camera, args.camera_fps):
            replay(args, river)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
        river.mark("failure", error=str(e))
        print(f"Replay stopped: {e}", flush=True)
        stalled = isinstance(e, GestureNoPresentation)
        river.diagnose(resample_stall=stalled and args.stall_resample,
                       system_stall=stalled and args.stall_system_stackshot,
                       vnode_stall=stalled and args.vnode_pressure)
        raise SystemExit(1) from e


if __name__ == "__main__":
    main()
