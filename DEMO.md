# Demo Guide

How to run the live simulation demo for a reviewer, and how the code works.

---

## 1. Setup (once, on the demo laptop)

Windows, Python 3.12, an NVIDIA GPU with ≥ 6 GB for the AI models (CPU-only works for the `oracle`/`hsv` options).

```powershell
cd D:\pinnacle
py -3.12 -m venv .venv
.venv\Scripts\pip install pybullet mujoco numpy opencv-python matplotlib pandas pyyaml tabulate
.venv\Scripts\pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
.venv\Scripts\pip install ultralytics transformers accelerate
. .\env.ps1            # activates the venv, keeps model caches in .cache\, moves to sim\
```

The first run of `helipad`, `orange` or `arm` downloads the models (YOLO-World ~25 MB + CLIP ~340 MB, SmolVLM ~1 GB). **Run every scenario once before the review** so nothing downloads in front of the reviewer.

---

## 2. Running the demo

```powershell
python demo.py              # menu — everything is in here, no flags needed
```

```
  1. DRONE  Find the orange among look-alike objects
  2. DRONE  Find an orange hidden behind a wall
  3. DRONE  Find the nearest helipad among decoys and land
  4. DRONE  House: find 3 objects, then 3 more (memory)
  5. ROVER  Find the orange among look-alike objects
  6. ROVER  Find an orange hidden behind a wall
  7. ROVER  House: find 3 objects, then 3 more (memory)
  8. ARM    Pick up the orange among look-alikes
  9. YOU    Fly the drone yourself with the keyboard
```

| Menu | What the reviewer sees | ≈ time |
|---|---|---|
| 1 | Drone searches a room with look-alikes (orange ball, cube, apple, lemon), verifies the real orange, stops 0.45 m away | 30 s |
| 2 | Drone explores around a wall to find a hidden orange | 40 s |
| 3 | Drone surveys at 1.6 m, flies to the nearest pad, tilts the camera straight down, **rejects an X decoy**, lands on the H | 40 s |
| 4 | House with 4 rooms: second mission goes straight to remembered objects ("memory has it → go directly") | 60–90 s |
| 5–7 | **Rover** (Husky) doing the same tasks with the same code — only the adapter differs | 20–90 s |
| 8 | Franka arm picks the orange, ignores the orange ball, cube and lemon | 20 s |
| 9 | **Reviewer flies the drone**; the safety filter stops crashes; `x` cuts the link → hover → land | free |

Direct commands (same scenarios, with options): `python demo.py helipad`, `python demo.py hidden --robot ground`, `python demo.py arm`.

Useful options:
- `--perception hsv` → show a **failure case**: colour-only perception flies to the orange ball (`python demo.py orange --perception hsv`).
- `--memory none` → the memory demo without memory, for a side-by-side comparison of mission time.
- `--seed N` → a different random (unseen) layout. `--slow 2` → half speed. `--save` → also write an MP4 to `sim\out\`.
- Press **q** in the window to stop a run.

**Backup if something fails live:** the recorded videos in `sim\out\` (`video_landing.mp4`, `video_memory_drone.mp4`, `video_memory_ground.mp4`, `video_orange_ground.mp4`, `demo_pybullet_C5_T5_0.mp4`).

### The demo window

```
| robot camera + detections | observer camera | map: trajectory + remembered objects (×) | agent state + memory |
```
The console prints every decision: subtask start, state changes (`SPIN → EXPLORE → GOTO → APPROACH`, `ALIGN → DESCEND`), and the final result with distances.

### Suggested 10-minute demo script

1. **Problem (1 min):** "Language instruction → safe action on cheap robots, without robot-specific training. The AI understands; a classical planner and an independent safety filter act."
2. **`orange` (1 min):** point at the labelled detections and the stop at 0.45 m.
3. **`orange --perception hsv` (1 min):** same scene, colour-only → wrong object. *This is why we verify with a VLM.*
4. **`helipad` (1.5 min):** the decoy rejection is the highlight — explain *active perception* (change the viewpoint to make the decision easy).
5. **Menu 6, rover (1 min):** same brain, different body — only the adapter changed.
6. **`memory --seed 1` (1.5 min):** second mission goes straight to remembered objects (−35 % mission time in the experiments).
7. **`arm` (1 min):** third embodiment.
8. **`fly` (1 min):** let the reviewer try to crash into a pillar; the safety filter prevents it.
9. **Code (1 min):** open the files listed in Section 3 — show how short the adapters are.

---

## 3. How the code works

### The big picture

```
"find the orange"                                                    every 50 ms (20 Hz)
      │                                                             ┌───────────────────────────┐
      ▼                                                             │ 1. SENSE   pose, range ring│
 mission (subtasks) ──► 2. PERCEIVE (every 0.2 s) ──► 3. REMEMBER ──► 4. PLAN ──► 5. SAFETY ──► 6. ADAPTER ──► robot
                        detector + VLM verifier        semantic       state      filter        drone / ground
                        + depth → 3-D position         memory         machine    (no AI)       / arm
```

The AI (steps 2–3) decides **what** and **where**. Steps 4–6 decide **how to move**, and step 5 can always overrule everything above it.

### Where each step lives

| Step | File | Key code |
|---|---|---|
| Episode loop (ties everything together) | `sim/dronenav/world_agent.py` | `run_world_episode` (line ~529) |
| 1 Sense: simulated robot, cameras, range beams | `sim/dronenav/sim_world.py` | `WorldSim.get_rgb/get_depth/get_ranges`, `step` (~209) |
| 2 Perceive: detections → 3-D | `sim/dronenav/perception.py` | `pixel_to_world` (~47), `HSVPerception` (~89) |
| 2 Perceive: AI models | `sim/dronenav/models.py` | `YoloWorldPerception` (~28), `VLM.ask` (~91), `HybridPerception` (~139) |
| 2 Perceive: helipads | `sim/dronenav/world_agent.py` | `PadRing` (~50), `PadHybrid` (~79, top-down + rotation-invariant check) |
| 3 Remember | `sim/dronenav/world_agent.py` | `SemanticMemory` (~165), `route` through doors (~202) |
| 4 Plan: mission state machine | `sim/dronenav/world_agent.py` | `WorldMission.tick` (~368) |
| 4 Plan: obstacle data | `sim/dronenav/planner.py` | `depth_obstacles` (~25), `obstacle_rays` (~61) |
| 5 Safety filter | `sim/dronenav/planner.py` | `SafetyFilter.__call__` (~80) |
| 6 Adapters | `sim/dronenav/sim_world.py` / `sim/dronenav/arm.py` | `ground_adapter` (~197, ~10 lines), drone dynamics in `step`; arm `move_to` (inverse kinematics, ~159) |
| Scenarios (unseen random layouts) | `sim/dronenav/world_scenarios.py` | `make_world` |
| Experiments and metrics | `sim/run_world.py`, `world_agent.evaluate` (~598) | success, distances, memory recall |

### One tick, step by step

1. **Sense** — read the robot's pose and its 24 range beams (`get_pose`, `get_ranges`).
2. **Perceive** (every 0.2 s, with the model's real latency applied in sim time):
   - the detector proposes boxes for the requested object;
   - the small VLM answers *"Is this an orange (the citrus fruit)? yes/no"* on each candidate crop (once per location, cached);
   - the depth image gives the distance; `pixel_to_world` turns pixel + depth into a 3-D world position.
3. **Remember** — `SemanticMemory.update` merges each detection into a per-object list (positions closer than 0.5 m are the same object); rooms are marked explored after a 360° look.
4. **Plan** — `WorldMission.tick` is a state machine:
   `TAKEOFF → SPIN (look around) → EXPLORE (next room, through doors) → GOTO (remembered object) → APPROACH (stop at 0.45 m) → next subtask`
   For landing: `SPIN at 1.6 m → GOTO nearest pad → ALIGN (camera −90°, read the marking; reject decoys) → DESCEND`.
   Velocity = pull towards the goal + push away from nearby obstacles.
5. **Safety filter** — using *raw* range and depth data only: removes any velocity towards an obstacle closer than 0.25 m, slows down below 0.6 m, enforces speed limits, geofence and altitude band. It never consults the AI.
6. **Adapter** — the only robot-specific code:
   - drone: velocity loop with motor/attitude lag; flight-controller fail-safe (no command 0.5 s → hover, 3 s → land);
   - ground robot: `(vx, vy, yaw-rate) → (forward speed, turn rate)`;
   - arm: 3-D point → inverse kinematics → joint angles.

---

## 4. Likely reviewer questions

| Question | Answer |
|---|---|
| Why not one end-to-end VLA model? | VLAs (SmolVLA, X-VLA) are trained on robot arms and output arm actions; a small VLM used directly as the pilot scored **0 %** in our tests. We use it for what it is good at — checking *what* an object is. |
| Is it trained on these scenes? | No. All models are pretrained and used zero-shot; every layout is randomly generated and unseen. |
| What happens if WiFi drops? | The flight controller hovers after 0.5 s without commands and lands after 3 s (shown with `fly.py`, key `x`). |
| Can the AI crash the drone? | The safety filter sits between the AI and the motors and uses only raw sensors; filter off → 2 collisions in our manual test, filter on → 0. |
| Why does the house know its rooms? | The room connectivity (floor plan) is given; object locations are not. Discovering rooms online is Phase 3. |
| What does not work yet? | Dim-light helipad detection (colour proposals fail), separating an orange from a plain orange ball, real hardware (Phase 4). |
| How were results measured? | ~1,900 episodes, 10 seeds per condition, hypotheses written before testing — see the report, Section 3.7. |
