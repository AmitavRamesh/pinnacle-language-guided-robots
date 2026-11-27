"""Live demo for reviewers.

  python demo.py                 # interactive menu
  python demo.py helipad         # run one scenario directly
  python demo.py memory --robot ground --seed 2
  python demo.py orange --perception hsv      # show a failure case with colour-only perception
  python demo.py orange --save   # also write out/demo_live_<name>.mp4

Window:  robot camera (with detections) | observer camera | live map (trajectory, memory)
Console: every decision the agent makes (state changes, subtasks, final result)
Press  q  in the window to stop a run early.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import dronenav  # noqa: E402,F401  (keeps caches on D:)
import cv2  # noqa: E402
import numpy as np  # noqa: E402

from dronenav.sim_world import WorldSim  # noqa: E402
from dronenav.world_agent import OrangeHSV, PadRing, WorldOracle, run_world_episode  # noqa: E402
from dronenav.world_scenarios import WORLD_TASKS, make_world  # noqa: E402
from showcase import fpv_with_dets, label, topdown  # noqa: E402

SCENARIOS = {
    "orange": ("O3", "drone", "Find the orange among look-alike objects"),
    "hidden": ("O2", "drone", "Find an orange hidden behind a wall (search first)"),
    "helipad": ("L3", "drone", "Find the NEAREST helipad among decoy pads and land on it"),
    "memory": ("M2", "drone", "House: find 3 objects, then 3 more (persistent memory)"),
    "arm": ("A2", "arm", "Robot arm: pick up the orange among look-alikes"),
}


def perception(name, task):
    if name == "auto":  # same perception as the corresponding experiment
        name = "padvlm" if task.startswith("L") else "oracle" if task.startswith("M") else "hybrid"
    if name == "oracle":
        return WorldOracle()
    if name == "hsv":
        return OrangeHSV()
    if name == "ring":
        return PadRing()
    from dronenav.world_agent import ObjectHybrid, PadHybrid
    return PadHybrid() if name == "padvlm" else ObjectHybrid()


def info_panel(lines, w=480, h=480):
    img = np.full((h, w, 3), 245, np.uint8)
    y = 28
    for t in lines:
        bold = t.startswith("#")
        t = t.lstrip("# ")
        cv2.putText(img, t, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55 if bold else 0.47, (0, 0, 0), 2 if bold else 1, cv2.LINE_AA)
        y += 26 if bold else 22
    return img


def run_world(name, robot, seed, perc_name, mem_mode, show, save, slow):
    task, default_robot, desc = SCENARIOS[name]
    robot = robot or default_robot
    sc = make_world(task, seed, robot)
    P = perception(perc_name, task)
    sim = WorldSim()
    print(f"\n=== {name}: {desc}\n    robot={robot}  scenario={task} ({WORLD_TASKS[task]})  seed={seed}  perception={P.name}  memory={mem_mode}")
    print(f"    command: \"{sc['command']}\"\n")
    out = None
    if save:
        path = ROOT / "out" / f"demo_live_{name}_{robot}_s{seed}.mp4"
        out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 5, (640 + 640 + 480 + 480, 480))
    traj, last = [], {"state": None, "k": -1}
    show_det = PadRing() if task.startswith("L") else WorldOracle()
    t0 = time.time()

    def rec(s, pose, ms, mem, g):
        traj.append(g["pos"][:2].copy())
        cur = ms.current()
        if ms.k != last["k"] and cur:
            print(f"  t={s.time():6.1f}s  SUBTASK {ms.k + 1}/{len(ms.queue)}: {cur[1][0]} '{cur[1][1]}'"
                  f"{'  (memory has it -> go directly)' if ms.sub_log and ms.sub_log[-1].get('from_memory') else ''}")
            last["k"] = ms.k
        if ms.state != last["state"]:
            print(f"  t={s.time():6.1f}s  state {last['state']} -> {ms.state}")
            last["state"] = ms.state
        if not (show or out):
            return
        dets = show_det.detect(s, s.get_pose())
        if task.startswith("L"):
            for d in dets:
                near = [(lab, e) for lab, lst in mem.entries.items() for e in lst if np.linalg.norm(e["pos"][:2] - d.pos[:2]) < 0.4]
                d.label = near[0][0] if near else "pad?"
        cam = label(cv2.resize(fpv_with_dets(s, dets, 2), (640, 480)), f"{robot} camera  (gimbal {s.cam_pitch:.0f} deg)")
        obs = label(s.chase_image(w=640, h=480, dist=1.8, height=1.0), "observer camera")
        mp = cv2.resize(topdown(s, sc, traj, mem=mem, size=480), (480, 480))
        lines = ["# AGENT STATE", f"time        {s.time():6.1f} s", f"state       {ms.state}",
                 f"subtask     {ms.k + 1}/{len(ms.queue)}: {cur[1][0]} {cur[1][1]}" if cur else "subtask     done",
                 f"FC mode     {s.fc_mode()}", f"collisions  {g['collisions']}", "",
                 "# MEMORY", f"objects     {mem.n_objects()}", f"rooms done  {', '.join(sorted(mem.explored)) or '-'}"]
        lines += [f"  {lab}: {len(v)}" for lab, v in sorted(mem.entries.items())][:6]
        lines += ["", "# PIPELINE (every 50 ms)", "sense -> perceive -> remember", "-> plan -> SAFETY FILTER", "-> adapter -> robot"]
        frame = cv2.cvtColor(np.hstack([cam, obs, mp, info_panel(lines)]), cv2.COLOR_RGB2BGR)
        if out:
            out.write(frame)
        if show:
            cv2.imshow("Pinnacle demo", cv2.resize(frame, (1680, 386)))
            if (cv2.waitKey(max(1, int(slow * 40))) & 0xFF) == ord("q"):
                raise KeyboardInterrupt

    try:
        r = run_world_episode(sim, sc, P, use_memory=mem_mode != "none", persist=mem_mode == "persistent", record=rec)
    except KeyboardInterrupt:
        print("  stopped by user")
        r = None
    if out:
        out.release()
    if r:
        print(f"\n  RESULT: success={r['success']}  subtasks {r['n_sub_ok']}/{r['n_sub']}  sim time {r['time']} s  "
              f"path {r['path_len']} m  collisions {r['collisions']}  (wall {time.time() - t0:.0f} s)")
        for sl in r["subtasks"]:
            extra = f"landed on {sl.get('landed_on')}, error {sl.get('land_err')} m" if sl["kind"] == "land" else \
                f"stopped {sl.get('final_dh')} m from {sl.get('at')}"
            print(f"    - {sl['kind']} {sl['label']}: {'OK ' if sl['success'] else 'FAIL'}  {sl['duration']} s  "
                  f"{'(from memory) ' if sl['from_memory'] else ''}{extra}")
    if show:
        cv2.waitKey(1500)
        cv2.destroyAllWindows()
    sim.close()


def run_arm(seed, perc_name, show, save):
    from dronenav.arm import ArmSim, make_arm_task, run_arm_episode
    sc = make_arm_task("A2", seed)
    P = perception(perc_name if perc_name != "auto" else "hybrid", "A")
    a = ArmSim()
    print(f"\n=== arm: {SCENARIOS['arm'][2]}\n    objects on table: {', '.join(str(k) for k, _ in sc['items'])}  perception={P.name}\n")
    out = cv2.VideoWriter(str(ROOT / "out" / f"demo_live_arm_s{seed}.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 8, (1280, 480)) if save else None

    def rec(s):
        frame = cv2.cvtColor(np.hstack([label(cv2.resize(s.get_rgb(), (640, 480)), "fixed RGB-D camera"),
                                        label(s.scene_image((1.25, -0.75, 1.15), (0.5, 0, 0.7), 640, 480), "observer")]), cv2.COLOR_RGB2BGR)
        if out:
            out.write(frame)
        if show:
            cv2.imshow("Pinnacle demo", frame)
            cv2.waitKey(30)

    r = run_arm_episode(a, sc, P, record=rec)
    print(f"  aimed at: {r.get('aimed_at')}   picked: {r.get('picked')}   success={r['success']}   "
          f"position error {r.get('est_err')} m   latency {r['lat_med']:.0f} ms")
    if out:
        out.release()
    if show:
        cv2.waitKey(1500)
        cv2.destroyAllWindows()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenario", nargs="?", choices=list(SCENARIOS) + ["fly"])
    ap.add_argument("--robot", choices=["drone", "ground"])
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--perception", default="auto", choices=["auto", "oracle", "hsv", "hybrid", "ring", "padvlm"])
    ap.add_argument("--memory", default="persistent", choices=["none", "per-mission", "persistent"])
    ap.add_argument("--save", action="store_true", help="also save an mp4 in out/")
    ap.add_argument("--no-show", action="store_true", help="no window (for testing)")
    ap.add_argument("--slow", type=float, default=1.0, help="playback slow-down factor (2 = half speed)")
    a = ap.parse_args()
    choice = a.scenario
    if choice is None:
        menu = [("DRONE", "orange", "drone", "Find the orange among look-alike objects"),
                ("DRONE", "hidden", "drone", "Find an orange hidden behind a wall"),
                ("DRONE", "helipad", "drone", "Find the nearest helipad among decoys and land"),
                ("DRONE", "memory", "drone", "House: find 3 objects, then 3 more (memory)"),
                ("ROVER", "orange", "ground", "Find the orange among look-alike objects"),
                ("ROVER", "hidden", "ground", "Find an orange hidden behind a wall"),
                ("ROVER", "memory", "ground", "House: find 3 objects, then 3 more (memory)"),
                ("ARM", "arm", None, "Pick up the orange among look-alikes"),
                ("YOU", "fly", None, "Fly the drone yourself with the keyboard")]
        print("\nPINNACLE — live simulation demo\n")
        for i, (who, _, _, d) in enumerate(menu, 1):
            print(f"  {i}. {who:6s} {d}")
        sel = menu[int(input(f"\nchoose 1-{len(menu)}: ")) - 1]
        choice = sel[1]
        a.robot = a.robot or sel[2]
        if choice == "memory" and a.seed == 0:
            a.seed = 1  # the layout used in the report figures
    if choice == "fly":
        import subprocess
        subprocess.run([sys.executable, str(ROOT / "fly.py"), "--scenario", "T4", "--seed", str(a.seed)])
    elif choice == "arm":
        run_arm(a.seed, a.perception, not a.no_show, a.save)
    else:
        run_world(choice, a.robot, a.seed, a.perception, a.memory, not a.no_show, a.save, a.slow)


if __name__ == "__main__":
    main()
