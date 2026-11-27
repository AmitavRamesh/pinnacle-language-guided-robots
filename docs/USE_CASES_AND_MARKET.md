# Real-World Fit, Use Cases and Market

Does the project fit a real-world scenario? Where, for whom, and what do those markets use today?
Market figures are third-party estimates (sources at the end). Analyst firms define markets differently, so read every number as a range, not a fact.

---

## 1. Does it fit the real world? Honest answer

**Yes, as an architecture. Not yet as a product.**

| What transfers to real life | What does not yet |
|---|---|
| The split "AI decides *what*, classical control decides *how*, an independent filter keeps it safe". Commercial autonomy stacks use the same split (Skydio, PX4 offboard control). | Perception was tested on rendered scenes. Real camera noise, motion blur and lighting were not tested; the dim-light helipad case already failed in sim (0 %). |
| The adapter pattern: one mission brain, three bodies (drone, rover, arm). | Pose comes from the simulator. A real indoor robot needs VIO/SLAM, which drifts. |
| The safety filter and fail-safe use only raw range data and are standard engineering (PX4-style offboard loss: hover, then land). | The room graph (floor plan) is given; real deployment must build it online. |
| Persistent semantic memory ("where did I last see X") cut mission time by 27–35 %. Repeat missions are the norm in warehouses, homes and plants. | Latency was modelled on a laptop GPU; the onboard companion (Radxa Zero 3W) cannot run SmolVLM at that speed, so the VLM must run off-board or be replaced by a smaller model. |
| Zero-shot, open-vocabulary prompts: new objects need no retraining. | Regulation: indoor flight near people, privacy of cameras in homes and workplaces. |

**Technology readiness:** roughly TRL 3–4 (validated in simulation). Phase 4 (real hardware) would move it to TRL 5.

**Where it fits best:** *indoor, GPS-denied, repeated, semi-structured* environments where the object or place to find changes from task to task and a cheap robot is preferable to a specialist one.

---

## 2. Use cases, mapped to what we built

| # | Use case | Example instruction | Project feature it uses | Robot |
|---|---|---|---|---|
| 1 | **Warehouse inventory / cycle counting** | "find pallet bay C-14, read the label" | open-vocabulary detection + verification, memory of locations, repeat missions | drone |
| 2 | **Industrial inspection in confined spaces** (boilers, tanks, sewers, plant rooms) | "go to the pressure gauge in room 3, look at it" | GPS-free indoor navigation, safety filter, stand-off approach | drone / rover |
| 3 | **Facility security patrol** | "check the server room door, then the storage room" | multi-room routing (BFS through doors), state machine, persistent memory | drone-in-a-box / rover |
| 4 | **Search and rescue / first-responder scouting** | "search the building for a person" | exploration of unseen rooms, 360° look, link-loss fail-safe | small guarded drone |
| 5 | **Home assistance and elder care** | "where are my glasses?", "bring the medicine box" | semantic memory across days, language commands, arm for pick-up | rover + arm |
| 6 | **Hospitals and labs** | "take this sample to lab 2", "find the free wheelchair" | routing, open-vocabulary objects, safety near people | rover |
| 7 | **Precision landing / docking** | "land on the charging pad, not the other markings" | helipad verifier v3, active perception (camera −90°) | drone |
| 8 | **Retail shelf audit** | "find empty shelves in aisle 4" | detection + memory diff between missions | rover / drone |
| 9 | **Agriculture (greenhouses, indoor farms)** | "find ripe tomatoes", "pick the orange" | the orange/look-alike task *is* this problem; arm picking | arm / rover |
| 10 | **Education and research** | low-cost platform for teaching embodied AI | whole open, Windows-native simulation stack | all |

The strongest near-term fits are **1, 2 and 7**: indoor, repeatable, with clear success criteria and buyers who already pay for robots.

---

## 3. Markets, sizes and what they use today

### 3.1 Warehouse inventory drones

- **Current solutions:**
  - **Corvus Robotics:** Corvus One, aimed at lights-out distribution centres. Southern Glazer's runs 40+ drones across its US network.
  - **Verity:** autonomous drones that fly off-hours; a DSV case study reports 50 % lower direct inventory costs.
  - **Gather AI:** off-the-shelf drones plus computer vision; $40 M Series B, $74 M raised in total. It also acquired the software-focused competitor Ware.
- **How they work:** pre-mapped aisles, barcode/label reading, fixed missions.
- **Gap we address:** they are tied to specialised hardware and fixed tasks. A language command such as "check the bay with the damaged box" is not their interface.
- **Market context:** warehousing as a whole is projected at USD 1.26 trillion by 2030 (7.7 % CAGR). No reliable drone-only figure was found.

### 3.2 Inspection drones (industrial, confined space)

- **Current solutions:**
  - **Flyability Elios 3:** caged, collision-tolerant, LiDAR SLAM; used in oil & gas, power, mining, nuclear, cement and sewers. Price on request; one third-party listing says about $25,000.
  - **Skydio X10 + Dock:** drone-in-a-box for scheduled inspection and patrol; 1,070 Docks operating (DroneDJ, 2026).
- **Market size:**

  | Definition | 2025 estimate |
  |---|---|
  | Narrow "inspection drone" | USD 4.0 B (Fortune Business Insights; growing to USD 12.3 B by 2032, ≈ 17.6 % CAGR) |
  | Broad "inspection & monitoring" | USD 10–15 B (Mordor USD 11.75 B; Expert Market Research USD 14.95 B) |

- **Gap we address:** these systems cost $10k–$250k+ and an expert pilot or engineer plans each mission. Our safety filter + cheap 4" guarded frame + language tasking aims at the low end that cannot afford them.

### 3.3 Autonomous mobile robots (AMRs)

- **Current solutions:** Locus, Geek+, OTTO / Rockwell, MiR / Teradyne. They follow mapped routes and fixed pick-and-drop tasks.
- **Market size (2025):**

  | Source | Estimate |
  |---|---|
  | MarketsandMarkets | USD 2.4 B, rising to USD 7.1 B by 2032 |
  | GMI | USD 3.1 B |
  | Persistence | USD 5.1 B |

  Growth is about 14–20 % a year.
- **Gap we address:** task flexibility. Today a new task means reprogramming the routes; we offer a sentence and a zero-shot detector instead.

### 3.4 Robot foundation models ("one brain, many bodies")

This is the closest technical competitor to our cross-embodiment idea, and it is where the big money is.

- **Physical Intelligence (π0):**
  - 3.3 B-parameter vision-language-action model trained on data from 8 robot types.
  - Funding: $400 M (2024) and $600 M Series B at a $5.6 B valuation (Nov 2025).
- **Skild AI:**
  - "Omni-bodied" Skild Brain.
  - Reported raise of $1.4 B at a $14 B valuation.
  - Reports about $30 M revenue across security, warehouses and other domains.
- **NVIDIA Isaac GR00T N1 / N1.6:**
  - Open humanoid foundation model with a dual system: a VLM for reasoning plus a fast action model.
- **How they work:** large end-to-end models trained on thousands of hours of robot data, running on large GPUs; arms and humanoids first, very few drones.
- **Our position:** the *opposite design point*.
  - No robot training data, small pretrained models, and a classical controller under them.
  - We showed that a small VLM used directly as the pilot fails (0 %), while VLM-as-verifier reaches 96 %.
  - That makes the project a **low-cost, explainable, safety-first alternative** for small robots that cannot carry a 3 B-parameter model.

### 3.5 Home, assistive and elder-care robots

- **Current solutions:**
  - **Amazon Astro (home):** invitation-only; Amazon discontinued Astro for Business in 2024, after about 8 months.
  - **Robot vacuums with object recognition:** these are the mass-market home robot today.
  - **Research platforms:** Hello Robot Stretch, and others.
- **Market:** elder-care assistive robots are about USD 3–3.5 B in 2025, growing 12–17 % a year (Business Research Company, Future Market Insights). Home care and ageing-in-place is the largest application (≈ 46 %).
- **Gap we address:** "remember where things are and fetch them on request" is exactly the persistent-memory feature (M1/M2), and the rover + arm combination is the body for it.

### 3.6 Search and rescue / public safety

- **Current solutions:**
  - Manually piloted FPV and caged drones.
  - Research systems for autonomous multi-room exploration: CMU (2024), Penn State (2025), TU Delft swarm, ResQDrone.
  - Most of these are prototypes; field use still depends on manual piloting.
- **Gap we address:** autonomous room-by-room search with a hard safety layer and a link-loss fail-safe, on a cheap airframe you can afford to lose.

### 3.7 Drone delivery and precision landing

- **Current solutions:** neither lands at the customer.
  - **Wing:** hovers about 7 m up and lowers the package on a tether.
  - **Zipline P2:** lowers a droid with its own thrusters, for precision in wind.
  - **Docking:** done on fiducial markers (ArUco/AprilTag) or RTK GPS.
- **Gap we address:** our helipad task (pick the *nearest real* pad among decoys, read it from above) is a language-level version of marker landing. It works without special markers, but it is less robust than fiducials today (87 % strict nearest; 0 % in dim light).

### 3.8 India-specific context (where the team is)

- **Policy:** Drone Rules 2021 liberalised operations. A PLI scheme (₹120 crore over 3 years) and Drone Shakti support made-in-India drones and drones-as-a-service. The goal is a "global drone hub by 2030".
- **Market estimates for 2030 vary widely:**

  | Source | 2030 estimate |
  |---|---|
  | MarketsandMarkets | USD 1.39 B (from USD 0.47 B in 2025) |
  | NITI Aayog, as cited | USD 15 B |
  | EY–FICCI | USD 23 B (manufacturing potential) |

- **Fit:** low-cost hardware and an open software stack match the price-sensitive Indian enterprise and education market better than $25k imported inspection drones.

---

## 4. Competitive position at a glance

| | Specialist drones (Elios, Skydio, Corvus) | AMRs (Locus, MiR) | Robot foundation models (π0, Skild, GR00T) | **Pinnacle** |
|---|---|---|---|---|
| Task interface | mission planner / fixed workflow | fixed routes | language | **language** |
| New object without retraining | no | no | partly | **yes (open-vocabulary + verifier)** |
| Multiple robot types | no | no | yes | **yes (adapter)** |
| Hardware cost | $10k–$250k+ | $20k+ per robot | large GPU + robot | **hobby-grade 4" drone, rover, desktop arm (BOM to be costed)** |
| Safety | certified, proprietary | certified | learned (hard to verify) | **independent rule-based filter** |
| Maturity | products | products | research → early revenue | **simulation (TRL 3–4)** |

**Honest summary:** we do not compete with these products on robustness. The niche is *cheap, explainable, language-tasked indoor robots* for operators, schools and SMEs who cannot buy the specialist systems. It is also a research platform for the question the big labs face: how to share one brain across bodies.

---

## 5. What would be needed to go from here to a real use case

1. Real-camera evaluation (Neo 2 shadow mode → custom drone) and a real-image calibration of the verifier.
2. VIO/SLAM pose instead of simulator pose; online room discovery.
3. Onboard or edge inference budget (smaller verifier, or Wi-Fi offload with the fail-safe kept onboard).
4. Fiducial fallback for landing in low light.
5. A pilot customer in one domain (warehouse cycle counting or plant-room inspection) with measurable KPIs: scan time, error rate, interventions per hour.

---

## Sources

- TechTarget, *Autonomous warehouse drones streamline inventory control* — https://www.techtarget.com/ai/feature/Autonomous-warehouse-drones-streamline-inventory-control
- FreightWaves, Corvus deployment — https://www.freightwaves.com/?p=570229
- DroneLife, Gather AI coverage — https://dronelife.com/tag/warehouse-drones/ ; https://dronelife.com/2025/08/20/gather-ai-and-burwell-partner-to-deliver-ai-powered-warehouse-optimization-with-drone-inventory-scanning/
- MMH, Gather AI acquires Ware — https://www.mmh.com/article/gather_ai_acquires_software_focused_drone_inventory_competitor_ware
- Flyability Elios 3 (reseller pages) — https://mfe-is.com/product/elios-3/ ; https://robotomated.com/explore/drone/flyability-elios-3
- Skydio Dock — https://skydio.com/skydio-dock ; DroneDJ milestone — https://dronedj.com/2026/07/07/skydio-drone-dock-deployment-milestone/
- Drone-in-a-box buyer's guide — https://www.thedroneu.com/blog/drone-in-the-box-systems/
- Inspection drone market — https://www.fortunebusinessinsights.com/inspection-drone-market-114612 ; https://www.mordorintelligence.com/industry-reports/inspection-drones-market ; https://www.expertmarketresearch.com/reports/drone-inspection-and-monitoring-market
- AMR market — https://www.marketsandmarkets.com/Market-Reports/autonomous-mobile-robots-market-107280537.html ; https://www.gminsights.com/industry-analysis/autonomous-mobile-robot-market ; https://www.persistencemarketresearch.com/market-research/autonomous-mobile-robotics-market.asp
- Physical Intelligence funding — https://www.therobotreport.com/physical-intelligence-raises-600m-advance-robot-foundation-models/ ; https://www.therobotreport.com/physical-intelligence-raises-400m-for-foundation-models-for-robotics/
- Skild AI — https://techcrunch.com/?p=3088314 ; https://sacra.com/research/physical-intelligence
- NVIDIA GR00T — https://nvidianews.nvidia.com/news/nvidia-isaac-gr00t-n1-open-humanoid-robot-foundation-model-simulation-frameworks ; https://siliconangle.com/2025/10/02/new-open-models-simulation-libraries-nvidia-aims-accelerate-robotics-rd/
- Amazon Astro for Business discontinued — https://techcrunch.com/2024/07/03/amazon-discontinues-astro-for-business-security-robot/
- Elder-care robots market — https://www.futuremarketinsights.com/reports/eldercare-assistive-robots-Market ; https://www.marketresearch.com/Business-Research-Company-v4006/Elder-Care-Assistive-Robots-Global-42274121
- Search and rescue research — https://www.cmu.edu/news/stories/archives/2024/july/autonomous-aerial-robots-communicate-prioritize-rooms-in-multiroom-exploration ; https://news.engr.psu.edu/2025/autonomous-robotics-club-indoor-search-paper.aspx ; https://arxiv.org/pdf/2503.10027
- Drone delivery — https://wing.com/about-delivery/ ; https://spectrum.ieee.org/zipline-drone-delivery
- India drone policy and market — https://www.india-briefing.com/news/investing-in-indias-drone-industry-liberalized-rules-pli-beneficiaries-list-incentives-details-23181.html ; https://www.marketsandmarkets.com/Market-Reports/india-drone-market-136782206.html ; https://yourstory.com/2024/07/take-off-what-drone-sector-stakeholders-union-budget-2024-accelerate-adoption
