"""
scoap_security_features.py
Person 2 Module: SCOAP Testability Metrics & Custom Security Features

Builds on Person 1's parser (netlist_graph.parse_verilog_netlist) and adds,
for every net in the netlist:

  SCOAP (Goldstein 1979, combinational, full-scan assumption)
    CC0              combinational 0-controllability
    CC1              combinational 1-controllability
    CO               combinational observability
    CO_Unobservable  1 if the net cannot reach any PO / DFF-D (CO = infinity)

  Custom security features
    Signal_Prob_1        P(net = 1) from bit-parallel random simulation
    Rarity_Score         -log2(P(rare value)), higher = rarer
    Rare_Fanin_Count     number of distinct rare nets feeding this net's driver gate
    Reconvergence_Index  share of the driver gate's fan-in cone reached by >= 2 of its inputs
    CC_Skew              log2((CC1+1)/(CC0+1)), signed controllability asymmetry

Sequential handling matches Person 1's build_combinational_dag():
  DFF Q outputs act as pseudo-primary inputs (CC0 = CC1 = 1, random in simulation)
  DFF D inputs act as pseudo-primary outputs (CO = 0)
  Clock pins are not data paths (a net feeding only clock pins is unobservable)
"""

import math
import random
import re
from collections import deque
from pathlib import Path
from typing import Dict, List, Optional

import networkx as nx

from .netlist_graph import parse_verilog_netlist, strip_comments

INF = math.inf
INF_CAP = 9999  # value written to CSV in place of infinity
RARE_THRESHOLD = 0.10  # a net is "rare" if P(rare value) < this
DEFAULT_VECTORS = 1 << 16
EXHAUSTIVE_MAX_INPUTS = 16

COMB_GATES = {"and", "nand", "or", "nor", "xor", "xnor", "not", "buf"}

SECURITY_COLUMNS = [
    "CC0",
    "CC1",
    "CO",
    "CO_Unobservable",
    "Signal_Prob_1",
    "Rarity_Score",
    "Rare_Fanin_Count",
    "Reconvergence_Index",
    "CC_Skew",
]


# ---------------------------------------------------------------------------
# 1. Pin-accurate gate list
# ---------------------------------------------------------------------------
def _read_pin_lists(filepath: str) -> Dict[str, List[str]]:
    """
    Re-read each instance's input pins in order, keeping duplicates.

    Person 1's DiGraph stores one edge per (net, gate) pair, so a gate such as
    `xor U(n23, n9, n9, Q13, n21)` loses its second n9. For AND/OR that is
    harmless, but for XOR it changes the logic (n9 ^ n9 = 0). SCOAP and
    simulation need the real pin list, so we recover it from the source.
    """
    text = strip_comments(Path(filepath).read_text(encoding="utf-8", errors="ignore"))
    pins: Dict[str, List[str]] = {}
    for stmt in text.split(";"):
        m = re.match(
            r"^\s*([A-Za-z_][\w$]*)\s+([A-Za-z_][\w$\[\]]*)\s*\((.+)\)\s*$",
            stmt,
            flags=re.DOTALL,
        )
        if not m or m.group(1).lower() not in COMB_GATES | {"dff"}:
            continue
        ports = [p.strip() for p in m.group(3).split(",") if p.strip()]
        if ports and ports[0].startswith("."):
            continue  # named-port cells: fall back to graph edges
        pins[m.group(2)] = ports[1:]
    return pins


def build_gate_table(G: nx.DiGraph, filepath: Optional[str] = None) -> List[dict]:
    """Return [{'name', 'type', 'out', 'ins'}] for every gate in G."""
    pin_lists = _read_pin_lists(filepath) if filepath else {}
    table = []
    for g in G.graph["gates"]:
        gtype = G.nodes[g]["gate_type"]
        outs = list(G.successors(g))
        if not outs:
            continue
        if "inputs" in G.nodes[g]:  # if Person 1 adds this attr
            ins = list(G.nodes[g]["inputs"])
        elif g in pin_lists:
            ins = pin_lists[g]
        else:
            ins = [u for u in G.predecessors(g) if G.edges[u, g].get("role") != "clk"]
        if gtype == "dff":
            ins = ins[:1]  # D pin only
        table.append({"name": g, "type": gtype, "out": outs[0], "ins": ins})
    return table


def _topo_comb_gates(gates: List[dict], sources: set) -> List[dict]:
    """Kahn's algorithm over combinational gates; leftover gates (loops) appended last."""
    comb = [g for g in gates if g["type"] in COMB_GATES]
    loads: Dict[str, List[int]] = {}
    waiting = []
    for idx, g in enumerate(comb):
        need = {n for n in g["ins"] if n not in sources}
        waiting.append(need)
        for n in need:
            loads.setdefault(n, []).append(idx)
    ready = deque(i for i, w in enumerate(waiting) if not w)
    order, done = [], set()
    while ready:
        i = ready.popleft()
        if i in done:
            continue
        done.add(i)
        order.append(comb[i])
        for j in loads.get(comb[i]["out"], []):
            waiting[j].discard(comb[i]["out"])
            if not waiting[j] and j not in done:
                ready.append(j)
    order += [comb[i] for i in range(len(comb)) if i not in done]
    return order


# ---------------------------------------------------------------------------
# 2. SCOAP
# ---------------------------------------------------------------------------
def _xor_cc(ins, CC0, CC1):
    """Min cost to make the XOR of the inputs even (0) or odd (1)."""
    even, odd = 0.0, INF
    for n in ins:
        c0, c1 = CC0[n], CC1[n]
        even, odd = min(even + c0, odd + c1), min(even + c1, odd + c0)
    return even, odd


def _gate_cc(t, ins, CC0, CC1):
    c0s = [CC0[n] for n in ins]
    c1s = [CC1[n] for n in ins]
    if t == "and":
        return min(c0s) + 1, sum(c1s) + 1
    if t == "nand":
        return sum(c1s) + 1, min(c0s) + 1
    if t == "or":
        return sum(c0s) + 1, min(c1s) + 1
    if t == "nor":
        return min(c1s) + 1, sum(c0s) + 1
    if t == "not":
        return c1s[0] + 1, c0s[0] + 1
    if t == "buf":
        return c0s[0] + 1, c1s[0] + 1
    even, odd = _xor_cc(ins, CC0, CC1)
    if t == "xor":
        return even + 1, odd + 1
    if t == "xnor":
        return odd + 1, even + 1
    raise ValueError(t)


def compute_scoap(nets, gates, sources, sinks):
    CC0 = {n: INF for n in nets}
    CC1 = {n: INF for n in nets}
    for n in sources:
        CC0[n] = CC1[n] = 1
    order = _topo_comb_gates(gates, sources)

    # Controllability: forward. Repeat passes only matter for combinational loops.
    for _ in range(len(order) + 1):
        changed = False
        for g in order:
            c0, c1 = _gate_cc(g["type"], g["ins"], CC0, CC1)
            o = g["out"]
            if c0 < CC0[o] or c1 < CC1[o]:
                CC0[o], CC1[o] = min(CC0[o], c0), min(CC1[o], c1)
                changed = True
        if not changed:
            break

    # Observability: backward from POs and DFF D pins.
    CO = {n: INF for n in nets}
    for n in sinks:
        CO[n] = 0
    for _ in range(len(order) + 1):
        changed = False
        for g in reversed(order):
            co_out = CO[g["out"]]
            if co_out == INF:
                continue
            t = g["type"]
            for n in set(g["ins"]):
                others = [m for m in g["ins"] if m != n]
                if t in ("and", "nand"):
                    side = sum(CC1[m] for m in others)
                elif t in ("or", "nor"):
                    side = sum(CC0[m] for m in others)
                elif t in ("xor", "xnor"):
                    side = sum(min(CC0[m], CC1[m]) for m in others)
                else:
                    side = 0
                cand = co_out + side + 1
                if cand < CO[n]:
                    CO[n] = cand
                    changed = True
        if not changed:
            break
    return CC0, CC1, CO


# ---------------------------------------------------------------------------
# 3. Signal probability (bit-parallel random / exhaustive simulation)
# ---------------------------------------------------------------------------
def simulate_signal_probability(
    nets, gates, sources, n_vectors=DEFAULT_VECTORS, seed=683
):
    """
    Each net's value over N input vectors is packed into one Python int,
    so one bitwise op evaluates a gate for all N vectors at once.
    If there are <= 16 free inputs, all 2^k combinations are used (exact).
    """
    srcs = sorted(sources)
    if len(srcs) <= EXHAUSTIVE_MAX_INPUTS:
        N = 1 << len(srcs)
        val = {}
        for k, s in enumerate(srcs):  # standard truth-table bit patterns
            block = 1 << k
            pattern = 0
            for start in range(block, N, 2 * block):
                pattern |= ((1 << block) - 1) << start
            val[s] = pattern
    else:
        N = n_vectors
        rng = random.Random(seed)
        val = {s: rng.getrandbits(N) for s in srcs}
    mask = (1 << N) - 1
    half = N >> 1
    for g in _topo_comb_gates(gates, sources):
        vs = [val.get(n, mask >> half) for n in g["ins"]]  # unknown -> ~0.5
        t = g["type"]
        if t in ("and", "nand"):
            r = mask
            for v in vs:
                r &= v
        elif t in ("or", "nor"):
            r = 0
            for v in vs:
                r |= v
        elif t in ("xor", "xnor"):
            r = 0
            for v in vs:
                r ^= v
        else:  # not / buf
            r = vs[0]
        if t in ("nand", "nor", "xnor", "not"):
            r ^= mask
        val[g["out"]] = r
    return {n: (val[n].bit_count() / N if n in val else 0.5) for n in nets}, N


# ---------------------------------------------------------------------------
# 4. Reconvergence index
# ---------------------------------------------------------------------------
def compute_reconvergence(nets, gates, sources):
    """
    For a net driven by gate g with distinct inputs i1..ik:
        cone(ij) = ij plus every net in its transitive fan-in (stopping at PIs / DFF Q)
        shared   = nets that lie in the cones of >= 2 different inputs
        index    = |shared| / |union of cones|     (0 = independent inputs)
    Cones are stored as int bitsets so this stays fast on s1488-sized netlists.
    """
    idx = {n: i for i, n in enumerate(nets)}
    cone = {n: 1 << idx[n] for n in sources if n in idx}
    driver_ins = {}
    for g in _topo_comb_gates(gates, sources):
        ins = list(dict.fromkeys(g["ins"]))
        driver_ins[g["out"]] = ins
        c = 1 << idx[g["out"]]
        for n in ins:
            c |= cone.get(n, 1 << idx.get(n, 0))
        cone[g["out"]] = c
    result = {}
    for n in nets:
        ins = driver_ins.get(n, [])
        if len(ins) < 2:
            result[n] = 0.0
            continue
        seen_once, seen_twice = 0, 0
        for i in ins:
            ci = cone.get(i, 1 << idx[i])
            seen_twice |= seen_once & ci
            seen_once |= ci
        result[n] = seen_twice.bit_count() / seen_once.bit_count()
    return result, driver_ins


# ---------------------------------------------------------------------------
# 5. Public entry point
# ---------------------------------------------------------------------------
def _fmt(x):
    if x == INF:
        return INF_CAP
    return int(x) if float(x).is_integer() else round(x, 4)


def compute_security_features(
    G: nx.DiGraph,
    filepath: Optional[str] = None,
    n_vectors: int = DEFAULT_VECTORS,
    rare_threshold: float = RARE_THRESHOLD,
    seed: int = 683,
) -> List[Dict[str, object]]:
    """Compute all Person 2 features for every net; rows keyed by Net_Name like Person 1."""
    nets = list(G.graph["nets"])
    gates = build_gate_table(G, filepath)
    driven = {g["out"] for g in gates if g["type"] in COMB_GATES}
    sources = {n for n in nets if n not in driven}  # PIs, DFF Q, undriven
    sinks = set(G.graph["pos"]) | {
        g["ins"][0] for g in gates if g["type"] == "dff" and g["ins"]
    }

    CC0, CC1, CO = compute_scoap(nets, gates, sources, sinks)
    P1, _ = simulate_signal_probability(nets, gates, sources, n_vectors, seed)
    RI, driver_ins = compute_reconvergence(nets, gates, sources)

    def rare_p(n):
        return min(P1[n], 1 - P1[n])

    floor = 1.0 / max(n_vectors, 2)
    rows = []
    for n in sorted(nets):
        p_rare = rare_p(n)
        cc0, cc1 = CC0[n], CC1[n]
        skew = math.log2((cc1 + 1) / (cc0 + 1)) if cc0 != INF and cc1 != INF else 0.0
        rows.append(
            {
                "Net_Name": n,
                "CC0": _fmt(cc0),
                "CC1": _fmt(cc1),
                "CO": _fmt(CO[n]),
                "CO_Unobservable": int(CO[n] == INF),
                "Signal_Prob_1": round(P1[n], 6),
                "Rarity_Score": round(-math.log2(max(p_rare, floor)), 4),
                "Rare_Fanin_Count": sum(
                    1 for i in driver_ins.get(n, []) if rare_p(i) < rare_threshold
                ),
                "Reconvergence_Index": round(RI[n], 4),
                "CC_Skew": round(skew, 4),
            }
        )
    return rows


def compute_from_file(filepath: str, **kw) -> List[Dict[str, object]]:
    G = parse_verilog_netlist(filepath)
    return compute_security_features(G, filepath, **kw)


def graph_inputs(
    G: nx.DiGraph, filepath: Optional[str] = None
) -> tuple[List[str], List[dict], set, set]:
    """Return ``(nets, gates, sources, sinks)`` for SCOAP and simulation."""
    nets = list(G.graph["nets"])
    gates = build_gate_table(G, filepath)
    driven = {g["out"] for g in gates if g["type"] in COMB_GATES}
    sources = {n for n in nets if n not in driven}
    sinks = set(G.graph["pos"]) | {
        g["ins"][0] for g in gates if g["type"] == "dff" and g["ins"]
    }
    return nets, gates, sources, sinks


def scoap_values(G: nx.DiGraph, filepath: Optional[str] = None) -> Dict[str, tuple]:
    """Compatibility view: ``net -> (CC0, CC1, CO)`` with infinity as 9999."""
    nets, gates, sources, sinks = graph_inputs(G, filepath)
    CC0, CC1, CO = compute_scoap(nets, gates, sources, sinks)
    return {n: (_fmt(CC0[n]), _fmt(CC1[n]), _fmt(CO[n])) for n in nets}
