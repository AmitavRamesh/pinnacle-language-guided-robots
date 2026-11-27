# Formulas, Principles and the Code That Implements Them

Every equation the simulation uses, why it is there, and the exact line that computes it.
Paths are relative to `sim/dronenav/` unless stated. Line numbers refer to commit `a17164f`.

Pipeline order (one control tick = 50 ms, camera pipeline every 0.2 s):

```
SENSE → PERCEIVE (pixel + depth → 3-D) → TRACK / REMEMBER → PLAN (state machine + potential field)
      → SAFETY FILTER (no AI) → ADAPTER (drone dynamics | unicycle | inverse kinematics) → PHYSICS
```

---

## 1. Perception: from a pixel to a point in the world

### 1.1 Camera frame from yaw ψ and pitch θ (rotation / direction cosines)

$$\mathbf f = [\cos\psi\cos\theta,\ \sin\psi\cos\theta,\ \sin\theta],\quad \mathbf r = [\sin\psi,\ -\cos\psi,\ 0],\quad \mathbf u = \mathbf r \times \mathbf f$$

| What | Code |
|---|---|
| forward axis **f** | `perception.py:25` |
| right axis **r** (horizontal, no roll) | `perception.py:26` |
| up axis **u** = r × f (cross product keeps the frame orthonormal) | `perception.py:27` |

**Principle:** a camera's orientation is three orthonormal unit vectors; the gimbal only changes θ (−15° for search, −90° for landing).

### 1.2 Pinhole back-projection

Pixel (u, v) with depth z → camera coordinates → world point:

$$x_c = \frac{u-c_x}{f_x}\,z,\qquad y_c = \frac{v-c_y}{f_y}\,z,\qquad \mathbf p = \mathbf e + z\,\mathbf f + x_c\,\mathbf r - y_c\,\mathbf u$$

with focal length from the vertical field of view, $f_y = \frac{H/2}{\tan(\text{VFOV}/2)}$.

| What | Code |
|---|---|
| $x_c$ | `perception.py:49` `xc = (u - cam.cx) / cam.fx * z` |
| world point **p** | `perception.py:51` `return eye + fwd * z + right * xc - up * yc` |

**Principle:** pinhole camera model (similar triangles). This is what turns a 2-D detector box into a 3-D goal.

### 1.3 Surface-to-centre correction

The depth camera sees the *near surface* of a sphere, not its centre. Estimated radius from box width $w$:

$$r \approx \tfrac12\,\frac{w\,z}{f_x},\qquad z_{\text{centre}} = z_{\text{surface}} + \min(r,\,0.3)$$

| Code | `perception.py:56–57` |
|---|---|

Fixes a measured 12 cm bias (problem #4 in the report).

### 1.4 Robust depth: 30th percentile

$z = P_{30}\{\text{depth pixels inside the box}\}$ — picks the object, not the background behind it (the median would mix both). `perception.py:65`.

### 1.5 Depth-buffer linearisation (OpenGL)

The renderer stores non-linear depth $d\in[0,1]$. Metric depth:

$$z = \frac{\text{far}\cdot\text{near}}{\text{far} - (\text{far}-\text{near})\,d}$$

`sim_world.py:318`. **Principle:** inverse of the perspective projection matrix.

### 1.6 Colour baseline (HSV thresholding + morphology)

1. RGB → HSV, keep pixels with H ∈ [5, 22], S ≥ 150, V ≥ 150 (`perception.py:92`, `:97`)
2. Morphological closing with a 5×5 kernel (dilate then erode) to merge peel-texture fragments (`perception.py:98`)
3. Connected-component labelling → blobs with area and centroid (`perception.py:99`)

**Principle:** classical segmentation. It fails on any orange-coloured object (orange ball, wood), which is why the AI verifier exists.

### 1.7 Detector + verifier (proposal / verification)

| Rule | Value | Code |
|---|---|---|
| Detector confidence (high recall) | 0.002 | `models.py:146` |
| Smallest crop the VLM may judge | 12 px | `models.py:147` |
| Re-verify when the crop is 1.5× wider than at the last check | 1.5 | `models.py:176` |

**Principle:** cascade classification. A cheap, permissive detector (YOLO-World) proposes boxes; an expensive, precise yes/no check (SmolVLM) accepts or rejects them. Overall precision ≈ verifier precision, overall recall ≈ detector recall.

### 1.8 Helipad verification: rotation invariance and majority vote

- Ask the VLM on the crop **and** on the crop rotated 90° (`np.rot90`); accept if either says yes → an H seen sideways is not read as an "I". `world_agent.py:107`
- Each pad collects votes over several frames; label = helipad if $\sum v_i \cdot 2 \ge n$ (at least half yes). `world_agent.py:115`

**Principles:** test-time augmentation; majority voting reduces the error of independent noisy votes.

---

## 2. Tracking and memory

### 2.1 Gated nearest-neighbour association + exponential moving average

$$\text{match if } \lVert \mathbf p_{\text{det}} - \hat{\mathbf p}\rVert < 0.6\ \text{m},\qquad \hat{\mathbf p} \leftarrow (1-\alpha)\,\hat{\mathbf p} + \alpha\,\mathbf p_{\text{det}},\ \alpha = 0.4$$

| What | Code |
|---|---|
| gate | `perception.py:153` |
| EMA update | `perception.py:156` |
| needs 3 hits before the target is trusted | `perception.py:141` (`confirm_hits=3`) |

**Principle:** a first-order low-pass filter (a fixed-gain Kalman filter) smooths noisy detections.

### 2.2 Persistent semantic memory

Same gating in the horizontal plane (0.5 m, `world_agent.py:174`), heavier smoothing for long-term memory:

$$\mathbf p_{\text{mem}} \leftarrow 0.7\,\mathbf p_{\text{mem}} + 0.3\,\mathbf p_{\text{det}}$$

`world_agent.py:177`. Rooms are marked explored after the robot has turned ≥ 360°:
$\sum |\text{wrap}(\psi_t-\psi_{t-1})| \ge 2\pi$ (`world_agent.py:404`).

### 2.3 Route through doors: breadth-first search

Room graph (rooms = nodes, doors = edges) → BFS gives the path with the fewest doors. `world_agent.py:214` (`deque` queue).

### 2.4 Angle wrapping

$$\text{wrap}(a) = \big((a+\pi) \bmod 2\pi\big) - \pi \in [-\pi,\pi)$$

`planner.py:20–21`. Prevents a 359° turn when 1° is enough.

---

## 3. Planning: where to move

### 3.1 Proportional controller towards a goal

$$\mathbf v = k_p\,(\mathbf g - \mathbf x),\quad k_p = 0.9,\ \lVert\mathbf v\rVert \le v_{\max}$$

`world_agent.py:340`; the approach uses $v_{\max}$ = 0.4 m/s far away and 0.2 m/s close (`world_agent.py:465`).

### 3.2 Artificial potential field: repulsion from obstacles

For each range beam with direction **d** and distance r < 0.7 m:

$$w = 0.22\left(\frac{1}{\max(r,0.15)} - \frac{1}{0.7}\right),\qquad \mathbf v_{\text{rep}} = -w\,\mathbf d + 0.6\,w\,\mathbf t,\quad \mathbf t = [-d_y,\ d_x]$$

| What | Code |
|---|---|
| repulsive weight (Khatib-style 1/r potential) | `world_agent.py:347` |
| tangent (perpendicular) vector | `world_agent.py:350` |
| tangential slide component | `world_agent.py:353` |
| detour side when stuck (local-minimum escape) | `world_agent.py:361` |

**Principle:** attractive + repulsive potential fields. The tangential term makes the robot *slide around* an obstacle instead of stopping in front of it (the classic local-minimum problem).

### 3.3 Stand-off goal and final descent

Unit vector to the target $\mathbf{\hat u}$; goal = target − 0.45 m · $\mathbf{\hat u}$ (drone; 0.8 m for the rover):
`world_agent.py:464`. Final descent to target height + 0.15 m (at least 0.6 m) so the target stays in the camera's field of view: `world_agent.py:470`.

### 3.4 Landing: align then descend

- Align over the pad: $\mathbf v_{xy} = \text{clip}(0.8\,\mathbf e,\ \pm 0.25)$ — `world_agent.py:493`
- Descend at 0.25 m/s only while the horizontal error is < 0.15 m — `world_agent.py:515`

**Principle:** visual servoing with a dead-band; never descend while misaligned.

### 3.5 Grid A\* (reference path for the SPL metric)

$f(n) = g(n) + h(n)$, with Euclidean heuristic $h = \sqrt{\Delta x^2+\Delta y^2}$ (admissible, so optimal). `runner.py:61`.

### 3.6 Depth image → obstacle sectors

Keep depth points within a height band (`planner.py:40/42`), split into angular sectors, take the **2nd percentile** distance per sector (robust minimum, ignores single noisy pixels): `planner.py:57`.

---

## 4. Safety filter (no AI, only raw sensors)

Velocity projection for every beam (unit direction **d**, range r) — `planner.py:85–112`:

| Zone | Rule | Code |
|---|---|---|
| r < 0.25 m (`D_STOP`) | remove the velocity component towards the obstacle: $\mathbf v \leftarrow \mathbf v - (\mathbf v\cdot\mathbf d)\,\mathbf d$ | `planner.py:91` |
| 0.25–0.60 m (`D_SLOW`) | allowed approach speed rises linearly: $v_{\text{allow}} = V_{\max}\frac{r-0.25}{0.60-0.25}$ | `planner.py:93` |
| r < 0.18 m (`D_PUSH`) | push away: $\mathbf v \leftarrow \mathbf v - 0.15\,\mathbf d$ | `planner.py:97` |
| geofence | room half-width − 0.4 m | `planner.py:99` |
| altitude band | ceiling 1.8 m; climb at 0.15 m/s if < 0.5 m or < 0.35 m above a surface | `planner.py:109` |
| intervention counter | $\lVert \mathbf v_{\text{out}} - \mathbf v_{\text{in}} \rVert > 0.05$ | `planner.py:111` |

**Principles:** vector projection (dot product); a simple **control barrier function** (allowed approach speed is proportional to the remaining distance, so the robot can never reach the obstacle); defence in depth (the filter is independent of the AI).

Range beams are cast from the body surface: the offset along angle b is $\min\!\big(\frac{h_x}{|\cos b|},\frac{h_y}{|\sin b|}\big)$ (ray–box intersection), `sim_world.py:177`; batch ray casting `sim_world.py:345`.

---

## 5. Adapters and dynamics (the only robot-specific code)

### 5.1 Drone: cascaded velocity → acceleration → force (PyBullet)

$$\mathbf a_{\text{des}} = \frac{\mathbf v_{\text{cmd}} - \mathbf v}{\tau_v},\ \tau_v = 0.35\ \text{s}$$
$$\dot{\mathbf a} = \frac{\mathbf a_{\text{des}} - \mathbf a}{\tau_{\text{att}}},\ \tau_{\text{att}} = 0.08\ \text{s (first-order lag, Euler step)}$$
$$\mathbf F = m(\mathbf a + g\,\hat{\mathbf z}) - 0.05\,\mathbf v,\quad m = 0.35\ \text{kg}$$

| What | Code |
|---|---|
| velocity loop | `sim_world.py:247` |
| acceleration limits 3.0 / 2.5 m/s² | `sim_world.py:248–251` |
| attitude/thrust lag | `sim_world.py:252` |
| Newton's 2nd law + linear drag | `sim_world.py:253` |
| yaw-rate lag (τ = 0.1 s) and integration | `sim_world.py:254–255` |
| force applied to the body | `sim_world.py:256` |

**Principles:** Newton's second law; cascaded control (as in PX4: velocity loop outside, attitude loop inside); first-order systems $\dot x = (u-x)/\tau$ model motor and attitude response.

### 5.2 Drone: full 6-DOF geometric control on SO(3) (MuJoCo cross-check)

| Equation | Code |
|---|---|
| box inertia $I_{xx} = \frac{m}{12}(b^2+c^2)$ … | `sim_mujoco.py:34` |
| gains from natural frequency and damping: $K_R = \omega_n^2 I,\ K_\omega = 2\zeta\omega_n I$ ($\omega_n$ = 25/25/8 rad/s, ζ = 0.9) | `sim_mujoco.py:38–39` |
| vee map (skew matrix → vector) | `sim_mujoco.py:42` |
| desired body z-axis $\mathbf z_b = \mathbf F/\lVert\mathbf F\rVert$ | `sim_mujoco.py:196` |
| rotation error $\mathbf e_R = \tfrac12 (R_d^\top R - R^\top R_d)^\vee$ | `sim_mujoco.py:202` |
| torque $\boldsymbol\tau = -K_R\mathbf e_R - K_\omega\boldsymbol\omega + \boldsymbol\omega\times I\boldsymbol\omega$ | `sim_mujoco.py:203` |
| collective thrust $T = \mathbf F\cdot R\,\hat{\mathbf z}$ | `sim_mujoco.py:204` |
| motor lag (τ = 30 ms) | `sim_mujoco.py:206` |

**Principles:** rigid-body dynamics (Euler's equations), the geometric controller of Lee, Leok & McClamroch (2010), and second-order system tuning (ω_n, ζ).

### 5.3 Ground robot: unicycle (differential-drive) model

$$e = \text{wrap}(\operatorname{atan2}(v_y,v_x) - \psi),\quad \omega = \text{clip}(2.5\,e,\ \pm1.2),\quad v = \min(\lVert\mathbf v\rVert, 0.6)\cdot\max(0,\cos e)^2$$

`sim_world.py:204–206`. The $\cos^2$ term makes the robot turn on the spot first and drive only when roughly facing the goal (a wheeled robot cannot move sideways: the **non-holonomic constraint**). Wheel lag τ = 0.3 s: `sim_world.py:231`; heading integration `sim_world.py:233`.

### 5.4 Robot arm: inverse kinematics + grasp constraint

- 3-D point → 7 joint angles by PyBullet's iterative Jacobian-based IK (200 iterations, residual 1e-4): `arm.py:162`
- grasp when the gripper is < 3 cm from the object: `arm.py:186`
- attach with a fixed joint constraint: `arm.py:189`

**Principle:** inverse kinematics via the Jacobian; each iteration solves $\Delta\mathbf q \approx J^{+}\Delta\mathbf x$ (pseudo-inverse; the damped form $J^\top(JJ^\top+\lambda^2 I)^{-1}$ is used when joint damping is set).

### 5.5 Flight-controller fail-safe (state machine)

No command for > 0.5 s → HOVER; > 3 s → LAND (`sim_world.py:219`, `:216`; constants `:27`). Same values as a PX4 offboard-loss configuration.

---

## 6. Disturbances and sensor noise

| Model | Equation | Code |
|---|---|---|
| Wind gust: Ornstein–Uhlenbeck process (mean-reverting random walk) | $g_{t+1} = g_t - \frac{g_t}{1.5}\Delta t + \sigma\sqrt{\Delta t}\,\mathcal N(0,1)$ | `sim_pybullet.py:158` |
| Odometry drift: random walk proportional to speed | $\delta_{t+1} = \delta_t + \mathcal N(0,1)\,\sigma\,|v|\,\Delta t$ | `sim_pybullet.py:179` |
| Model latency in simulated time | result arrives at $t + \max(0.2\,\text{s},\ \text{measured ms})$ | `world_agent.py:566`, `runner.py:115` |

---

## 7. Metrics and statistics

| Metric | Formula | Code |
|---|---|---|
| Success (object) | label correct, horizontal error < 0.35 m, stand-off error < 0.2 m | `world_agent.py:639` |
| Success (landing) | landed on a real helipad, error < 0.20 m | `world_agent.py:628` |
| SPL (Success weighted by Path Length) | $\text{SPL} = S\cdot\frac{\ell^*}{\max(\ell^*,\ \ell)}$ | `runner.py:185` |
| Wilson 95 % confidence interval | $\dfrac{\hat p + \frac{z^2}{2n} \pm z\sqrt{\frac{\hat p(1-\hat p)}{n}+\frac{z^2}{4n^2}}}{1+\frac{z^2}{n}}$, z = 1.96 | `report/report_figs.py:30–36` |

The Wilson interval is used instead of $\hat p \pm 1.96\sqrt{\hat p(1-\hat p)/n}$ because it stays inside [0, 1] and is reliable for n = 10 and for 0 % or 100 % results.

---

## 8. Principles in one list

| Principle | Where it shows up |
|---|---|
| Pinhole camera model, rigid transforms | §1.1–1.2 |
| Robust statistics (percentiles instead of mean/min) | §1.4, §3.6 |
| Cascade / proposal-verification classification | §1.7 |
| Active perception (move the camera to make the decision easy) | gimbal −90° before reading a helipad, §1.8 |
| Low-pass filtering (EMA) and data association | §2.1–2.2 |
| Graph search (BFS, A\*) | §2.3, §3.5 |
| Potential fields | §3.2 |
| Proportional control, visual servoing | §3.1, §3.4 |
| Control barrier / safety filter, defence in depth | §4 |
| Newton–Euler dynamics, cascaded control, first-order lags | §5.1–5.2 |
| Non-holonomic kinematics | §5.3 |
| Inverse kinematics | §5.4 |
| Stochastic processes (OU, random walk) | §6 |
| Separation of concerns: AI decides *what*, classical control decides *how* | whole pipeline |
| Hardware abstraction (adapter pattern) | §5 — the only code that changes between drone, rover and arm |
