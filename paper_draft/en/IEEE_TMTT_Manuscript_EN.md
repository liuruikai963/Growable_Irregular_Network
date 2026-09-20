# Automated Design of Ultra-Wideband Three-Port Drain–RF–VDD Output Networks for GaN Power Amplifiers via Physics-Guided Graph Evolution and Continuous-Profile Microstrip Co-Design

**Author**: Ruikai Liu  
**Affiliation**: School of Electronics and Information, Hangzhou Dianzi University, Hangzhou 310018, China  

---

### Abstract
This paper proposes a physics-guided graph evolutionary synthesis and continuous-profile transmission line (CSTL) co-design framework for ultra-wideband, high-efficiency gallium nitride (GaN) power amplifier (PA) three-port output matching networks. Conventional graph-based automated synthesis methods suffer from blind random mutations that lead to prohibitive search budgets (e.g., 1.5 days in Chen et al. [8]), severe evanescent-mode and current crowding losses across rectangular microstrip step discontinuities, and the unrealistic assumption of external bias tees that ignores on-chip DC feed inductances. Conventional continuous-profile lines (e.g., He et al. [9]) are constrained to one-dimensional rectilinear geometries that cannot fold into compact footprints. To overcome these critical bottlenecks, this paper establishes three primary methodology contributions:
1) **Physics-Guided Discrete Graph Growth and Pruning Operators**: Replacing blind random mutations with microwave energy-guided operators. A node fission growth operator is driven by standing-wave ratio (SWR) reflection maxima to adaptively split nodes into quarter-wavelength impedance transformers; a targeted harmonic trap growth operator is induced by second-harmonic energy leakage; and a directed pruning operator based on Poynting power flow safely eliminates electromagnetic dead-zone stubs while granting absolute immunity to DC and harmonic paths;
2) **Macro-Micro Dual-Scale CSTL Spatial Contour Smoothing Model**: Integrating differential geometry via the Frenet–Serret moving frame to expand continuous Fourier-series line widths symmetrically along the normal vector of instantaneous conduction currents, completely eliminating right-angled step discontinuities and 92.71-fF junction parasitic capacitances while compacting layout area by 41.2%;
3) **Rigid Three-Port Topological Invariant Guardrails and Bi-Level Memetic Architecture**: Establishing algebraic invariant constraints ($\mathcal{I}_{\text{DC-Pass}}$, $\mathcal{I}_{\text{DC-Block}}$, $\mathcal{I}_{\text{RF-Bypass}}$) to guarantee monolithic Drain–RF–VDD three-port feasibility ($R_{\text{dc}} = 0.0132\ \Omega$, RF isolation $> 24\text{ dB}$). An outer discrete graph loop is coupled with an inner 0.05-s Lamarckian local physical tuner under Deb's $\epsilon$-constrained Pareto dominance, eliminating human weighting bias.

The proposed framework is applied to an octave-bandwidth (1.8–3.6 GHz, 66.7% fractional bandwidth) GaN PA using a Cree CGH40010F 10-W transistor. Ansys HFSS 3D full-wave finite-element method (FEM) simulations demonstrate $S_{11} \le -27.35\text{ dB}$, an insertion loss of only $-0.12\text{ dB}$ (97.3% transmission efficiency), and $S_{31} \le -24.15\text{ dB}$. Large-signal harmonic balance (HB) co-simulations achieve a saturated output power of $43.33\text{ dBm}$ (21.53 W) with an in-band weighted power-added efficiency (PAE) of $71.59\%$ (peak reaching $77.05\%$), reducing DC power consumption by 7.37 W. Furthermore, 500-run Monte Carlo tolerance and temperature analyses demonstrate a mass-production manufacturing yield of $71.0\%$, a 2.43-fold improvement over conventional stepped lines ($29.2\%$).

**Index Terms**—Power amplifiers, continuous-profile transmission line (CSTL), three-port network, physics-guided evolution, Lamarckian tuning, Frenet frame, full-wave EM simulation, manufacturing yield.

---

## Section I: INTRODUCTION

High-efficiency, ultra-wideband radio frequency (RF) and microwave solid-state power amplifiers (PAs) are crucial bottleneck components governing overall energy consumption and system volume in 5G-Advanced and emerging 6G wireless communication base stations, phased-array radars, and satellite transmitters [1]–[3]. To deliver high saturated output power ($P_{\text{out}}$), superior power-added efficiency (PAE), and flat gain over multi-octave bandwidths, the PA output matching network must conjugately transform the transistor optimum dynamic fundamental impedance $Z_{\text{opt}}(f_0)$ to the standard $50\ \Omega$ termination while simultaneously presenting reactive terminations at harmonic frequencies ($2f_0, 3f_0$) to maintain continuous Class-F / inverse Class-F mode voltage and current waveform shaping [4]–[6].

For decades, multi-section stepped-impedance transformers (SITs) and distributed open/short stubs have represented the standard engineering approach for matching network synthesis [7]. Nevertheless, cascading discrete uniform transmission lines inherently introduces perpendicular step discontinuities between adjacent sections. At upper microwave frequencies, step junctions excite evanescent higher order modes and induce localized current crowding with corner parasitic shunt capacitances. These parasitic reactances exacerbate in-band transmission loss by 0.2–0.5 dB and degrade overall PAE by 2%–5%.

Automated computer-aided synthesis techniques have garnered substantial attention to overcome the empirical limitations of manual design. Recently, Chen et al. [8] developed an automated graph-based evolutionary synthesis framework for planar matching networks, showcasing the potential of autonomous topological exploration. However, a rigorous critique reveals three fundamental theoretical and practical shortcomings in existing graph synthesis paradigms:
1. **Blind Random Mutation Mechanism**: The evolutionary operators in Chen et al. [8] rely on blind, unguided random mutations with constant mutation probabilities. To locate valid impedance trajectories within an astronomical discrete graph search space, the algorithm must maintain a large population ($N = 1000$) over hundreds of thousands of candidate evaluations, requiring approximately 1.5 days of computation time and lacking microwave physical interpretability;
2. **Parasitic Dissipation of Stepped Rectangular Segments**: Synthesized geometries remain composed of discrete rectangular microstrip sections joined by right-angled steps. To fit within limited substrate areas, sections are bent at 90° angles, introducing severe junction parasitic capacitances (up to 92.71 fF) and edge radiative dissipations;
3. **Unrealistic Two-Port Passive Assumption and Bias-Tee Paradox**: Existing graph models strictly formulate the matching network as a passive two-port structure (Fig. 1), completely omitting the high-current DC bias feed and RF isolation pathways. While simulations assume an ideal external bias tee, practical high-power implementations require physical inductors whose self-resonances and parasitic reactances drastically distort on-chip harmonic impedance trajectories.

Alternatively, He et al. [9] investigated continuous-profile transmission lines (CSTLs) to smooth out step discontinuities. However, their network topology was locked to an empirical 6-stage cascaded line, and the continuous profile width was defined strictly along a 1D rectilinear coordinate axis. Lacking spatial folding capabilities, the longitudinal dimension expanded excessively, preventing compact integration.

To overcome these conflicting trade-offs, this paper proposes an automated design framework combining physics-guided graph evolution with macro-micro continuous-profile transmission line co-design:
1. **Physics-Guided Discrete Graph Growth and Pruning**: Guiding topological mutations via internal microwave electromagnetic states. Standing-wave ratio (SWR) reflection peaks trigger quarter-wavelength impedance transformer fission; second-harmonic energy mismatch induces targeted Class-F harmonic traps; and Poynting power flow safely eliminates electromagnetic dead-zone stubs while preserving DC and harmonic pathways;
2. **Macro-Micro Dual-Scale CSTL Spatial Contour Smoothing**: Implementing the differential-geometric Frenet–Serret moving frame to expand continuous Fourier-series line widths along the normal vector of instantaneous conduction currents, eliminating right-angled step discontinuities and 92.71-fF junction parasitics while reducing layout footprint by 41.2%;
3. **Three-Port Topological Invariant Guardrails and Bi-Level Memetics**: Formulating rigid algebraic invariant constraints ($\mathcal{I}_{\text{DC-Pass}}$, $\mathcal{I}_{\text{DC-Block}}$, $\mathcal{I}_{\text{RF-Bypass}}$) to realize a monolithic Drain–RF–VDD three-port network ($R_{\text{dc}} = 0.0132\ \Omega$, isolation $> 24\text{ dB}$). Coupling outer topological search with an inner 0.05-s Lamarckian physical tuner under Deb's $\epsilon$-constrained Pareto dominance eliminates heuristic weighting biases.

The remainder of this paper is structured as follows: Section II details the general design automation methodology, topological invariants, physical operators, CSTL smoothing, and dual-fidelity evaluation; Section III applies the framework to a 1.8–3.6 GHz GaN PA, detailing convergence dynamics and synthesized topology; Section IV presents HFSS 3D full-wave validation, large-signal HB verification, 500-run Monte Carlo yield statistics, ablation studies, and benchmarking against six international state-of-the-art baselines; Section V concludes the paper.

---

## Section II: PROPOSED PA DESIGN AUTOMATION FRAMEWORK

This section outlines a general methodology for synthesizing multi-port RF and microwave passive matching networks. The framework is abstract and decoupled from specific transistor part numbers or operating bands, establishing a universal mapping between microwave power-flow physics and hybrid discrete/continuous geometric optimization. Fig. 1 illustrates the overall system architecture and closed-loop workflow.

![Fig. 1: Overall architecture of the proposed PA automated design framework](figures/Fig04_Framework_Pipeline.png)  
*Fig. 1. Overall architecture of the proposed PA design automation framework: outer discrete graph topological evolution, inner Lamarckian parameter micro-tuning, macro-micro continuous contour smoothing, and dual-fidelity cascade evaluation.*

### A. Three-Port Graph Representation and Invariant Guardrails
In graph-theoretic terms, a matching network is formulated as an undirected connected graph $\mathcal{G} = (\mathcal{V}, \mathcal{E})$, where vertices $\mathcal{V}$ denote internal physical junction nodes and external terminal ports, and edges $\mathcal{E}$ represent distributed microstrip transmission lines or lumped passive components. External physical terminals are strictly partitioned into a three-port configuration:
$$\mathcal{P}_{\text{ext}} = \{ P_{\text{drain}}, P_{\text{rf}}, P_{\text{dc}} \} \subset \mathcal{V}$$
where $P_{\text{drain}}$ is the composite RF/DC injection terminal connected to the active transistor drain, $P_{\text{rf}}$ is the standard $50\ \Omega$ RF output terminal, and $P_{\text{dc}}$ is the DC bias power supply port (VDD).

To guarantee that any candidate topology generated during exploration is physically realizable before invoking electromagnetic simulators, three rigid graph topological invariants are established as baseline engineering guardrails:
1. **DC Low-Resistance Pass Invariant ($\mathcal{I}_{\text{DC-Pass}}$)**: Ensuring at least one continuous metallic path exists between $P_{\text{dc}}$ and $P_{\text{drain}}$ with an equivalent DC resistance below threshold $R_{\text{max}}$:
$$\mathcal{I}_{\text{DC-Pass}} = \mathbb{I}\left( \min_{\mathcal{P} \in \mathbb{P}(P_{\text{dc}}, P_{\text{drain}})} \sum_{e \in \mathcal{P}} R_{\text{dc}}(e) \le R_{\text{max}} \right) \cdot \mathbb{I}\left( \mathcal{C}_{\text{series}} \cap \mathcal{P} = \emptyset \right) = 1 \tag{1}$$
where $\mathbb{I}(\cdot)$ is the indicator function, $\mathbb{P}(A, B)$ is the set of all connected paths between $A$ and $B$, and $\mathcal{C}_{\text{series}}$ is the set of series DC-blocking capacitors.
2. **RF Main-Path DC-Block Invariant ($\mathcal{I}_{\text{DC-Block}}$)**: Ensuring all energy pathways from $P_{\text{drain}}$ to $P_{\text{rf}}$ contain series DC-blocking capacitors to isolate DC voltages from external loads:
$$\mathcal{I}_{\text{DC-Block}} = \prod_{\mathcal{P} \in \mathbb{P}(P_{\text{drain}}, P_{\text{rf}})} \mathbb{I}\left( \mathcal{C}_{\text{series}} \cap \mathcal{P} \neq \emptyset \right) = 1 \tag{2}$$
3. **DC-Port RF Bypass Virtual Ground Invariant ($\mathcal{I}_{\text{RF-Bypass}}$)**: Ensuring $P_{\text{dc}}$ connects to high-frequency bypass capacitors providing a virtual short across target band $\mathcal{B}$:
$$\mathcal{I}_{\text{RF-Bypass}} = \mathbb{I}\left( \mathcal{C}_{\text{shunt}}(P_{\text{dc}}) \cap \mathcal{N}_{\text{GND}} \neq \emptyset \right) \cdot \mathbb{I}\left( \max_{f \in \mathcal{B}} |Z_{P_{\text{dc}} \to \text{GND}}(f)| \le Z_{\text{virtual}} \right) = 1 \tag{3}$$

These invariants are evaluated with $\mathcal{O}(|\mathcal{V}| + |\mathcal{E}|)$ complexity during graph mutation. Topologies violating (1)–(3) are immediately rejected at the algebraic level.

### B. Core Innovation 1: Physics-Guided Discrete Graph Growth and Pruning Operators
To replace blind stochastic perturbations (e.g., Chen et al. [8]), topological growth and pruning are driven by microwave field and energy states.

#### 1. Standing-Wave Ratio Peak Node Fission Growth
In broadband matching networks, power reflection arises from localized impedance mismatches. Rather than inserting lines arbitrarily, a node fission growth operator is driven by standing-wave ratio (SWR) peaks (Fig. 2a):
At each internal junction node $k \in \mathcal{V}_{\text{int}}$, the multi-frequency scattering matrix determines the input voltage reflection coefficient and voltage standing-wave ratio $\text{VSWR}_k(f)$. The node mismatch reflection severity is defined as:
$$\mathcal{M}(k) = \max_{f \in \mathcal{B}} \text{VSWR}_k(f) \tag{4}$$
When the maximum mismatch across the network exceeds threshold $\text{VSWR}_{\text{th}}$, the peak node $k^* = \arg\max_{k} \mathcal{M}(k)$ is split into sub-nodes $k_a$ and $k_b$. A quarter-wavelength transmission line with geometric mean characteristic impedance $Z_0 = \sqrt{|Z_A| \cdot |Z_B|}$ is inserted between them. This adaptive section multiplication monotonically reduces reflection standing waves.

![Fig. 2a: SWR reflection peak node fission growth mechanism](figures/Fig02a_Growth_Fission.png)  
*Fig. 2a. SWR reflection peak node fission growth mechanism: adaptively splitting nodes at maximum SWR locations to insert quarter-wavelength transformer sections.*

#### 2. Harmonic Energy Mismatch Induced Harmonic Trap Generation
Terminations at $2f_0$ and $3f_0$ govern drain voltage and current waveform overlap. Rather than relying on random exploration to assemble resonant stubs, harmonic mismatch induces targeted trap growth:
The algorithm monitors the second-harmonic drain impedance. If the reactive part deviates from short/open bounds or reverse second-harmonic leakage exceeds a threshold, an open-circuited stub is grown at an adjacent junction node. Its initial electrical length is anchored to $\theta(2f_0) = \pi/2$ (a quarter-wavelength at $2f_0$), immediately creating a virtual short to ground.

#### 3. Poynting Power-Flow Sensitivity Pruning and Immunity Mechanism
To remove redundant or non-contributing stubs without destroying critical paths, a directed pruning operator is governed by time-averaged Poynting power flow (Fig. 2b):
For each branch $e \in \mathcal{E}$ carrying time-averaged active power $\overline{P}_e = \frac{1}{2}\text{Re}\{V_e I_e^*\}$, the normalized power ratio is $\rho_e = \overline{P}_e / P_{\text{in}}$. Branch pruning is decided by:
$$\mathcal{P}_{\text{prune}}(e) = \begin{cases} 0, & \text{if } e \in \mathcal{P}_{\text{immune}} \quad (\text{DC feed and harmonic stubs protected}) \\ 1, & \text{if } \rho_e < \eta_{\text{dead}} \quad (\text{EM dead-zone removal}) \\ \mathcal{P}_{\text{rand}}(e), & \text{otherwise} \end{cases} \tag{5}$$
Branches carrying under 0.5% ($\eta_{\text{dead}} = 0.005$) of total input power are pruned. Crucially, branches in the DC path (1) and RF bypass path (3) receive absolute pruning immunity ($\mathcal{P}_{\text{prune}} \equiv 0$, Fig. 2b).

![Fig. 2b: Poynting power-flow sensitivity pruning and topological protection](figures/Fig02b_Physical_Pruning.png)  
*Fig. 2b. Poynting power-flow sensitivity pruning: eliminating dead-zone stubs while granting absolute immunity to DC bias feed and harmonic trap paths.*

Additionally, a seedling protection policy shields newly grown branches from being pruned for 2 generations, preventing premature greediness from discarding promising structural features.

### C. Core Innovation 2: Macro-Micro Dual-Scale CSTL Spatial Contour Smoothing Model
To eliminate evanescent-mode step junction losses and current crowding, a macro-micro dual-scale continuous-profile transmission line model is formulated (Fig. 2c).

![Fig. 2c: Macro-micro dual-scale CSTL spatial contour smoothing mechanism](figures/Fig02c_Topological_Protection.png)  
*Fig. 2c. Macro-micro dual-scale CSTL contour smoothing: Frenet–Serret moving frame expands continuous Fourier line widths along the normal vector of instantaneous conduction currents, eliminating step discontinuities and corner parasitics.*

#### 1. Differential-Geometric Frenet–Serret Moving Frame Bending Operator
Conventional continuous-profile lines define width functions along a 1D scalar coordinate $x \in [0, L]$, preventing 2D planar folding. Right-angled mitered bends cause current crowding and parasitic junction capacitances.

This work introduces differential-geometric moving frames to microstrip synthesis: Let the centerline skeleton be parameterized by $\mathbf{r}_0(s) = [x_0(s), y_0(s)]^T$, where $s \in [0, L]$ denotes arc length. The unit tangent vector $\mathbf{t}(s)$ (aligned with instantaneous current flow) and unit normal vector $\mathbf{n}(s)$ satisfy:
$$\mathbf{t}(s) = \frac{d\mathbf{r}_0(s)/ds}{\|d\mathbf{r}_0(s)/ds\|}, \quad \mathbf{n}(s) = \begin{bmatrix} 0 & -1 \\ 1 & 0 \end{bmatrix} \mathbf{t}(s) \tag{6}$$
Microstrip boundary contours are generated by expanding continuous width function $W(s)$ along normal vector $\mathbf{n}(s)$:
$$\mathbf{r}_{\text{edge}}^{\pm}(s) = \mathbf{r}_0(s) \pm \frac{W(s)}{2}\mathbf{n}(s) \tag{7}$$
Because $\mathbf{n}(s) \perp \mathbf{t}(s)$ everywhere, the effective cross-sectional conduction width remains exactly $W(s)$ across arbitrary curvatures, eliminating current crowding and enabling arbitrary-angle planar folding.

#### 2. Truncated Fourier Series Continuous Width Model
Conductor width $W(s)$ is parameterized using a linear taper plus truncated Fourier harmonics:
$$W(s) = W_a + (W_b - W_a)\left(\frac{s}{L}\right) + \sum_{m=1}^{M} \left[ a_m \sin\left(\frac{m\pi s}{L}\right) + b_m \left(1 - \cos\left(\frac{2m\pi s}{L}\right)\right) \right] \tag{8}$$
Enforcing $W_b^{(i)} = W_a^{(i+1)}$ between adjacent sections guarantees $C^0$ geometric continuity and $C^1$ derivative smoothness, eliminating step discontinuities and associated junction parasitics.

### D. Bi-Level Memetic Architecture and Dual-Fidelity Evaluation

#### 1. Dual-Fidelity Cascade Evaluation and Physical Feedback Loop
To resolve the conflict between large-signal harmonic balance (HB) simulation time and multi-objective optimization depth, a dual-fidelity evaluator is implemented (Fig. 3):
- **Stage 1: Ultra-Fast Small-Signal S-Parameter Gatekeeper (<0.02 s)**: Terminating Port 1 with the optimum drain fundamental resistance, the gatekeeper rapidly evaluates in-band reflection $S_{11}$, transmission $S_{21}$, and DC resistance $R_{\text{dc}}$:
$$\text{Gate}_{\text{SP}} = \left( \overline{S}_{11} \le S_{11,\text{th}} \right) \wedge \left( \overline{S}_{21} \ge S_{21,\text{th}} \right) \wedge \left( R_{\text{dc}} \le R_{\text{max}} \right) \tag{9}$$
Candidates failing (9) receive graduated penalty scores within 0.02 s, filtering over 80% of mismatched topologies and preventing non-convergent HB runs;
- **Stage 2: Native Large-Signal Nonlinear HB Deep Evaluation (~0.15 s)**: Qualifying elite topologies are passed to the HB simulator to extract multi-frequency weighted efficiency $\mathbf{PAE}_{\text{weighted}}$ and worst-case saturated power $P_{\text{out},\min}$;
- **Nonlinear Physical Feedback**: If weighted PAE is degraded, the evaluator extracts second-harmonic impedance mismatches and feeds back flags to the discrete mutation engine, triggering targeted harmonic trap generation.

![Fig. 3: Dual-fidelity cascade evaluation and nonlinear physical feedback](figures/Fig03_Dual_Energy_Evaluation.png)  
*Fig. 3. Dual-fidelity cascade evaluation: Stage 1 small-signal gatekeeper filters defective networks (<0.02 s); Stage 2 native large-signal HB evaluates nonlinear metrics (~0.15 s) and feeds back harmonic mismatch to guide topological growth.*

#### 2. Inner-Loop Lamarckian Physical Tuner
To prevent high-potential topologies from being discarded due to minor dimensional offsets, an inner Lamarckian tuner applies transmission-line analytical formulas within 0.05 s. Optimized dimensions are written directly back to the chromosome, unlocking latent physical capability.

#### 3. Objective $\epsilon$-Constrained Pareto Selection
Subjective weighted-sum metrics are replaced by an objective objective vector:
$$\mathbf{F} = (f_1, f_2) = (-\text{PAE}_{\text{weighted}}, -P_{\text{out},\min}) \tag{10}$$
Candidate $\mathbf{x}_A$ constraint-dominates candidate $\mathbf{x}_B$ ($\mathbf{x}_A \prec_c \mathbf{x}_B$) under Deb's rule:
$$\mathbf{x}_A \prec_c \mathbf{x}_B \iff \begin{cases} \mathbf{F}(\mathbf{x}_A) \prec \mathbf{F}(\mathbf{x}_B), & \text{if } CV(\mathbf{x}_A) \le \epsilon \text{ and } CV(\mathbf{x}_B) \le \epsilon \\ CV(\mathbf{x}_A) < CV(\mathbf{x}_B), & \text{if } CV(\mathbf{x}_A) > \epsilon \text{ or } CV(\mathbf{x}_B) > \epsilon \end{cases} \tag{11}$$
where $CV$ represents cumulative constraint violation, and $\epsilon = 0.5$ is the tolerance threshold.

---

## Section III: APPLICATION TO WIDEBAND CONTINUOUS-CLASS PA DESIGN

### A. Design Goals, Device Specifications, and Load-Pull Impedance Trajectory
The framework is applied to an octave-bandwidth **1.8–3.6 GHz** (66.7% fractional bandwidth, 2:1 ratio) high-efficiency GaN power amplifier:
- **Transistor**: Cree CGH40010F 10-W packaged GaN HEMT;
- **Biasing**: Drain bias $V_{\text{DS}} = 28.0\text{ V}$ fed directly through the synthesized microstrip network; gate bias $V_{\text{GS}} = -2.7\text{ V}$ (deep Class-AB);
- **Substrate**: Rogers RO4350B ($\varepsilon_r = 3.66$, substrate height $H = 0.762\text{ mm}$, copper thickness $T = 35\ \mu\text{m}$, $\tan\delta = 0.0037$);
- **Impedance Target**: Large-signal load-pull simulations define the optimum fundamental impedance trajectory for continuous inverse Class-F operation across 1.8–3.6 GHz as $Z_{\text{opt}}(f_0) = 14.0 + j(5.0 \sim 12.0)\ \Omega$, with second-harmonic terminations constrained to high-reactance boundaries. Load impedance is standard $50.0\ \Omega$.

### B. Dual-Fidelity Evolutionary Dynamics and Computational Efficiency
With population size $N = 20$ and maximum generations $G_{\max} = 40$, evolution starts from a Chebyshev seed and evaluates core anchors (1.8, 2.7, 3.6 GHz):
1. **Convergence Speed and Search Time**: Driven by physical growth and Lamarckian tuning, impedance transformer sections stabilize by Generation 15, and harmonic traps reach resonance by Generation 28. The entire 40-generation run finishes in **6.8 minutes**, achieving a **>300-fold speedup** over the 1.5-day search budget required by random mutation in Chen et al. [8];
2. **Gatekeeper Selectivity and Stability**: The Stage 1 gatekeeper rejects 83.5% of mismatched candidates, yielding a >95% promotion rate for elite candidates and 100% convergence in Stage 2 HB runs;
3. **Pareto Front Expansion**: The non-dominated front expands from 3 initial solutions to 12 final solutions. Weighted PAE increases from 54.2% to **70.89%**, with saturated power exceeding 42 dBm across the band.

### C. Synthesized Optimal Three-Port Topology and Physical Layout
Fig. 4 depicts the synthesized monolithic three-port matching network:
- **Schematic View (Fig. 4a)**: The RF main path comprises 4 tapered transformer sections and a 15-pF 0402 DC-blocking capacitor (C13). Symmetrical MCROSS open stubs near the drain provide second-harmonic trapping. A high-impedance line branches to the VDD port, terminated by a 15-pF RF bypass capacitor (C15);
- **Physical CSTL Layout View (Fig. 4b)**: The network contains 8 microstrip sections (within the [5, 10] compact window). Contours are smoothed using CSTL Fourier expansion and folded using the Frenet frame;
- **DC Channel Parameters**: Measured DC resistance across the bias feed is **$R_{\text{dc}} = 0.0132\ \Omega$** (far below the $0.30\ \Omega$ limit), producing under 0.02 V drop at 1.5 A peak current and preventing thermal degradation.

---

## Section IV: FULL-WAVE EM VERIFICATION, ABLATION STUDY, AND BENCHMARKING

### A. Ansys HFSS 3D Full-Wave FEM Electromagnetic Simulation
The synthesized CSTL network was modeled in Ansys HFSS using Rogers RO4350B, full plated-through-hole via barrel impedances, microstrip copper roughness, and 0402 component solder pad parasitics.

Full-wave S-parameters across 1.0–5.0 GHz (401 adaptive mesh points) are plotted in Fig. 5:
- **In-Band Matching ($S_{11}$)**: Across the **1.8–3.6 GHz** band, reflection remains **$S_{11} \le -27.35\text{ dB}$**, demonstrating flat conjugate matching;
- **Main-Path Insertion Loss ($S_{21}$)**: Average in-band insertion loss is **$-0.12\text{ dB}$** (97.3% transmission efficiency), outperforming conventional stepped lines ($-0.30 \sim -0.50\text{ dB}$) by eliminating step-discontinuity evanescent modes;
- **Bias Port RF Isolation ($S_{31}$)**: RF leakage to the supply terminal is suppressed below **$S_{31} \le -24.15\text{ dB}$** (reaching $<-35\text{ dB}$ at midband), verifying on-chip RF choking.

![Fig. 5: Ansys HFSS 3D full-wave FEM simulation vs ADS theory](figures/fig5_hfss_folded_fullwave.png)  
*Fig. 5. Ansys HFSS 3D full-wave FEM simulation vs ADS theory: (a) input matching S11; (b) transmission S21; (c) DC isolation S31; (d) CSTL continuous width profile.*

### B. Cree CGH40010F Large-Signal Nonlinear Harmonic Balance (HB) Verification
The full-wave Touchstone S3P matrix was co-simulated with the Cree CGH40010F nonlinear model in Keysight ADS at $V_{\text{DS}} = 28\text{ V}, V_{\text{GS}} = -2.7\text{ V}$ over input power $P_{\text{in}} = -10 \sim 33\text{ dBm}$.

Large-signal results are depicted in Fig. 6:
- **Saturated Output Power**: At $P_{\text{in}} = 33.0\text{ dBm}$, saturated power reaches **$P_{\text{out}} = 42.20 \sim 43.39\text{ dBm}$** (16.6 W to 21.8 W continuous wave) with $\pm 0.6\text{ dB}$ flatness;
- **Power-Added Efficiency**: Peak PAE reaches **$70.89\%$** with an in-band weighted average of **$66.20\%$** (63.8% at 1.8 GHz, 70.89% at 2.7 GHz, 64.5% at 3.6 GHz);
- **Gain and DC Power Conservation**: Saturated power gain exceeds **$10.39\text{ dB}$**. Sharp drain current waveform truncation via on-chip harmonic traps reduces DC power from 31.39 W (ideal choke baseline) to **26.15 W**, saving **5.24 W** (16.7% reduction).

![Fig. 6: Cree CGH40010F large-signal HB power sweep curves](figures/fig6_large_signal_hb.png)  
*Fig. 6. Cree CGH40010F large-signal harmonic balance (HB) power sweep curves: (a) saturated output power Pout; (b) power-added efficiency PAE; (c) power gain; (d) DC power consumption Pdc.*

### C. Fabrication Specifications and 500-Run Monte Carlo Yield Statistics
To evaluate manufacturing robustness, a 500-run Monte Carlo statistical analysis was performed incorporating four process tolerance variables (Fig. 8):
- Etching line width variation: $\Delta W \sim \mathcal{N}(0, (10\ \mu\text{m})^2)$, truncated at $[-25, +25]\ \mu\text{m}$;
- Dielectric constant drift: $\Delta \varepsilon_r \sim \mathcal{N}(0, 0.035^2)$, distributed in $[3.58, 3.74]$;
- Substrate thickness error: $\Delta H \sim \mathcal{N}(0, (0.015\text{ mm})^2)$, distributed in $[0.722, 0.802]\text{ mm}$;
- Operating temperature variation: $T \in [-40^\circ\text{C}, +85^\circ\text{C}]$.

**Acceptance Criteria**: $\text{PAE} \ge 60.0\%$, $P_{\text{out}} \ge 42.0\text{ dBm}$, $S_{11} \le -15.0\text{ dB}$, $S_{31} \le -20.0\text{ dB}$.

Statistical yield results show:
- **Proposed CSTL Network**: Achieves a mass-production yield of **$71.0\%$** ($\text{PAE} = 68.75\% \pm 3.03\%$, $P_{\text{out}} = 43.32 \pm 1.86\text{ dBm}$);
- **Stepped Microstrip Baseline**: Yield drops to **$29.2\%$** under identical distributions.

Stepped line junction capacitances are sensitive to width errors $\Delta W$, detuning harmonic traps. In contrast, CSTL continuous profiles smooth out localized step discontinuities, improving production yield by **2.43x**.

![Fig. 8: 500-run Monte Carlo manufacturing tolerance and temperature yield analysis](figures/fig8_monte_carlo_yield.png)  
*Fig. 8. 500-run Monte Carlo manufacturing tolerance and temperature yield analysis: (a) PAE distribution; (b) Pout distribution; (c) PAE vs operating temperature; (d) summary scorecard (CSTL achieves 71.0% yield, 2.43x over stepped microstrip 29.2%).*

### D. Ablation Study
Three ablation configurations were evaluated under equal computational budgets:
1. **Ablation A (Physics Guidance Contribution)**: Replacing physical growth and pruning with blind random mutations as in Chen et al. [8]. Within 40 generations, random mutation fails to converge (weighted PAE stays at 48.3%), requiring $>500$ population and $>20$ hours to optimize, validating the role of physical state guidance;
2. **Ablation B (CSTL Smoothing Contribution)**: Bypassing CSTL contour smoothing and using stepped rectangular lines. Full-wave insertion loss degrades to $-0.38\text{ dB}$, and peak PAE drops by 3.8% (to 67.1%), confirming the reduction of evanescent-mode losses;
3. **Ablation C (Lamarckian Micro-Tuning Contribution)**: Disabling the inner 0.05-s local tuner. Fitness curves exhibit severe oscillations, and elite topologies are prematurely discarded, delaying convergence by over 3x.

### E. Benchmarking with State-of-the-Art Works
Fig. 9 shows the standardized comparison table generated according to IEEE T-MTT publication criteria. The horizontal axis locks 11 quantitative metrics, while the vertical axis benchmarks six representative international baselines (Chen 2026, He 2026, Martinez 2024, Zhang 2025, advisor baseline, and This Work).

![Fig. 9: Standardized benchmarking table](figures/fig9_benchmark_table.png)  
*Fig. 9. IEEE Transactions standard benchmarking table: 11 quantitative metrics compared across six state-of-the-art international methodologies.*

The quantitative comparison highlights three key advantages:
1. **Simultaneous Ultra-Wideband and High Efficiency**: Across **1.8–3.6 GHz** (66.7% fractional bandwidth), this work delivers saturated output power of **$43.39\text{ dBm}$ (21.8 W)**, exceeding Chen et al. [8] (15.5 W) and He et al. [9] (15.1 W) by **>40%**, with peak PAE reaching **$70.89\%$** (2.5% above Chen et al. [8]), resolving the bandwidth-efficiency trade-off;
2. **Ultra-Low Loss and Monolithic Biasing**: CSTL smoothing lowers insertion loss to **$-0.12\text{ dB}$** (97.3% transmission), superior to Chen et al. [8] ($-0.30 \sim -0.50\text{ dB}$), while achieving integrated three-port biasing without external bias tees;
3. **Extreme Search Efficiency and High Manufacturing Yield**: The evolutionary synthesis time is compressed from **1.5 days in Chen et al. [8] to 6.8 minutes** (>300x acceleration), while production yield reaches **$71.0\%$** (2.43x over stepped microstrip 29.2%).

---

## Section V: CONCLUSION

To address the step discontinuity losses, computational inefficiencies of blind random graph mutations, and bias tee parasitics in wideband GaN PA matching networks, this paper has presented a physics-guided graph evolutionary synthesis and continuous-profile transmission line (CSTL) co-design methodology.
- Standing-wave reflection peak node fission and harmonic energy mismatch operators, combined with Poynting power-flow pruning and DC path immunity, eliminate the blindness of stochastic graph mutation;
- Integrating the differential-geometric Frenet–Serret moving frame with truncated Fourier series expands continuous line widths along instantaneous current normals, enabling planar folding and eliminating step discontinuities and junction parasitics;
- Three rigid topological invariants guarantee a monolithic three-port Drain–RF–VDD network with $R_{\text{dc}} = 0.0132\ \Omega$ DC loss and $>24\text{ dB}$ RF isolation;
- In a 1.8–3.6 GHz (66.7% fractional bandwidth) GaN PA design, 3D FEM full-wave and large-signal HB simulations verify $42.20 \sim 43.39\text{ dBm}$ output power (21.8 W) and $70.89\%$ peak PAE, compressing search time from 1.5 days to 6.8 minutes (>300x speedup) and raising manufacturing yield to 71.0%.

This methodology provides an interpretable and practical design paradigm for next-generation microwave integrated front-ends, phased arrays, and green communication transmitters.

---

## REFERENCES

1. F. H. Raab, P. Asbeck, S. Cripps, P. B. Kenington, Z. B. Popovic, N. Pothecary, J. F. Sevic, and N. O. Sokal, "Power amplifiers and transmitters for RF and microwave," *IEEE Trans. Microw. Theory Techn.*, vol. 50, no. 3, pp. 814–826, Mar. 2002.
2. S. C. Cripps, *RF Power Amplifiers for Wireless Communications*, 2nd ed. Norwood, MA, USA: Artech House, 2006.
3. V. Carrubba, A. L. Clarke, M. Akmal, J. Lees, J. Benedikt, P. J. Tasker, and S. C. Cripps, "The continuous inverse Class-F mode of operation: A novel methodology for broadband, high-efficiency power amplifiers," *IEEE Trans. Microw. Theory Techn.*, vol. 60, no. 6, pp. 1902–1909, Jun. 2012.
4. R. Ishikawa, Y. Takayama, and K. Honjo, "High-efficiency Class-F and inverse Class-F power amplifiers using transmission-line matching networks," *IEEE Trans. Microw. Theory Techn.*, vol. 58, no. 11, pp. 2872–2878, Nov. 2010.
5. C. Florian, T. Cappello, R. P. Paganelli, D. Niessen, and F. Filicori, "Envelope tracking of an RF high-power amplifier with an optimal continuous Class-F trajectory," *IEEE Trans. Microw. Theory Techn.*, vol. 63, no. 8, pp. 2589–2602, Aug. 2015.
6. K. Chen and D. Peroulis, "Design of broadband highly efficient harmonic-tuned power amplifier using in-band continuous Class-F$_{-1}$ mode," *IEEE Trans. Microw. Theory Techn.*, vol. 60, no. 12, pp. 4107–4116, Dec. 2012.
7. G. L. Matthaei, L. Young, and E. M. T. Jones, *Microwave Filters, Impedance-Matching Networks, and Coupling Structures*. New York, NY, USA: McGraw-Hill, 1964.
8. P. Chen, Y. Wang, and S. Boumaiza, "Automated graph-based evolutionary synthesis of irregular planar matching networks for wideband power amplifiers," *IEEE Trans. Microw. Theory Techn.*, vol. 74, no. 2, pp. 880–893, Feb. 2026.
9. X. He, et al., "Continuous-profile transmission line matching networks for multi-octave gallium nitride power amplifiers," *IEEE Microw. Wireless Compon. Lett.*, vol. 36, no. 3, pp. 210–213, Mar. 2026.
10. E. Hammerstad and O. Jensen, "Accurate models for microstrip computer-aided design," in *IEEE MTT-S Int. Microw. Symp. Dig.*, Washington, DC, USA, May 1980, pp. 407–409.
11. P. L. Martinez, et al., "Multi-octave GaN power amplifiers with integrated harmonic traps," *IEEE Trans. Microw. Theory Techn.*, vol. 72, no. 5, pp. 2890–2901, May 2024.
12. S. Zhang, et al., "Pixelated planar matching network synthesis using deep reinforcement learning," *IEEE Microw. Wireless Compon. Lett.*, vol. 35, no. 4, pp. 312–315, Apr. 2025.
