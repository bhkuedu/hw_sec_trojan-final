"""
structural_features.py
Person 1 Module: Structural & Topological Feature Computation
Extracts 8 gate-level topological features per net from the bipartite DiGraph:
  1. immediate_fanout
  2. immediate_fanin
  3. Level_2_Fanout
  4. Level_2_Fanin
  5. Nearest_PI_Dist
  6. Nearest_PO_Dist
  7. Max_Logic_Depth
  8. Rare_Gate_Context
"""

from typing import Dict, List

import networkx as nx

from .netlist_graph import build_combinational_dag

RARE_TRIGGER_GATES = {"and", "nand", "nor", "xor"}


def compute_max_logic_depth(comb_G: nx.DiGraph, nets: List[str]) -> Dict[str, int]:
    """Compute longest combinational gate path from any PI/PPI to each net."""
    max_depth: Dict[str, int] = {n: 0 for n in nets}
    try:
        topo_order = list(nx.topological_sort(comb_G))
    except nx.NetworkXUnfeasible:
        # Fallback if a combinational feedback loop exists in an adversarial netlist
        topo_order = list(comb_G.nodes())

    for node in topo_order:
        if comb_G.nodes[node].get("kind") == "net":
            preds = list(comb_G.predecessors(node))
            if preds:
                driver_gate = preds[0]
                gate_inputs = list(comb_G.predecessors(driver_gate))
                if gate_inputs:
                    max_depth[node] = max(max_depth[inp] for inp in gate_inputs) + 1
    return max_depth


def extract_structural_features(G: nx.DiGraph) -> List[Dict[str, object]]:
    """
    Compute all 8 structural features for every net in G.
    Returns a list of dictionaries ordered deterministically by Net_Name.
    """
    comb_G, pseudo_pis, pseudo_pos = build_combinational_dag(G)

    # Multi-source shortest path lengths in bipartite graph (divide by 2 because net -> gate -> net)
    dist_from_pi = (
        nx.multi_source_dijkstra_path_length(comb_G, pseudo_pis) if pseudo_pis else {}
    )
    dist_to_po = (
        nx.multi_source_dijkstra_path_length(comb_G.reverse(), pseudo_pos)
        if pseudo_pos
        else {}
    )
    max_depth = compute_max_logic_depth(comb_G, G.graph["nets"])

    feature_rows: List[Dict[str, object]] = []

    for net in G.graph["nets"]:
        # 1. immediate_fanout: number of load gates directly driven by this net
        load_gates = list(G.successors(net))
        immediate_fanout = len(load_gates)

        # 2. immediate_fanin: number of input nets feeding the gate that drives this net (0 for PIs)
        drivers = list(G.predecessors(net))
        if drivers:
            driver_gate = drivers[0]
            driver_inputs = list(G.predecessors(driver_gate))
            immediate_fanin = len(driver_inputs)
        else:
            driver_gate = None
            driver_inputs = []
            immediate_fanin = 0

        # 3. Level_2_Fanout: sum of immediate_fanout of all nets driven by load_gates
        level_2_fanout = 0
        for lg in load_gates:
            for downstream_net in G.successors(lg):
                level_2_fanout += G.out_degree(downstream_net)

        # 4. Level_2_Fanin: sum of immediate_fanin of all nets feeding driver_gate
        level_2_fanin = 0
        for inp_net in driver_inputs:
            upstream_drivers = list(G.predecessors(inp_net))
            if upstream_drivers:
                level_2_fanin += G.in_degree(upstream_drivers[0])

        # 5. Nearest_PI_Dist: shortest gate levels from any PI or DFF-Q (-1 if unreachable)
        nearest_pi_dist = dist_from_pi[net] // 2 if net in dist_from_pi else -1

        # 6. Nearest_PO_Dist: shortest gate levels to any PO or DFF-D (-1 for clock/unobservable nets)
        nearest_po_dist = dist_to_po[net] // 2 if net in dist_to_po else -1

        # 7. Max_Logic_Depth: longest combinational gate path from PI/DFF-Q to net
        m_depth = max_depth.get(net, 0)

        # 8. Rare_Gate_Context: count of trigger-prone gates (AND/NAND/NOR/XOR) in immediate neighborhood
        neighborhood_gates = ([driver_gate] if driver_gate else []) + load_gates
        rare_gate_context = sum(
            1
            for g in neighborhood_gates
            if G.nodes[g].get("gate_type") in RARE_TRIGGER_GATES
        )

        feature_rows.append(
            {
                "Net_Name": net,
                "immediate_fanout": immediate_fanout,
                "immediate_fanin": immediate_fanin,
                "Level_2_Fanout": level_2_fanout,
                "Level_2_Fanin": level_2_fanin,
                "Nearest_PI_Dist": nearest_pi_dist,
                "Nearest_PO_Dist": nearest_po_dist,
                "Max_Logic_Depth": m_depth,
                "Rare_Gate_Context": rare_gate_context,
            }
        )

    return feature_rows
