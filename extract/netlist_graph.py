"""
netlist_graph.py
Person 1 Module: General Gate-Level Structural Verilog Netlist Parser
Constructs a bipartite NetworkX DiGraph separating Net nodes and Gate nodes,
and slices sequential flip-flop (DFF) boundaries for combinational analysis.
"""

import re
from pathlib import Path
from typing import List, Set, Tuple

import networkx as nx

SUPPORTED_GATES: Set[str] = {
    "and",
    "nand",
    "or",
    "nor",
    "xor",
    "xnor",
    "not",
    "buf",
    "dff",
}


def strip_comments(verilog_text: str) -> str:
    """Remove single-line (//) and multi-line (/* ... */) comments."""
    no_single = re.sub(r"//.*", "", verilog_text)
    no_multi = re.sub(r"/\*.*?\*/", "", no_single, flags=re.DOTALL)
    return no_multi


def expand_bus_signals(signal_tokens: List[str]) -> List[str]:
    """
    Expand simple vector/bus declarations if encountered (e.g., [3:0] data -> data[3], data[2], data[1], data[0]),
    while preserving scalar identifiers untouched.
    """
    expanded: List[str] = []
    bus_range = None
    for tok in signal_tokens:
        tok = tok.strip()
        if not tok:
            continue
        range_match = re.match(r"^\[(\d+):(\d+)\]$", tok)
        if range_match:
            msb, lsb = int(range_match.group(1)), int(range_match.group(2))
            step = -1 if msb >= lsb else 1
            bus_range = list(range(msb, lsb + step, step))
            continue
        # Handle inline range like "[3:0] sig"
        inline_match = re.match(r"^\[(\d+):(\d+)\]\s*(.+)$", tok)
        if inline_match:
            msb, lsb, sig_name = (
                int(inline_match.group(1)),
                int(inline_match.group(2)),
                inline_match.group(3).strip(),
            )
            step = -1 if msb >= lsb else 1
            for idx in range(msb, lsb + step, step):
                expanded.append(f"{sig_name}[{idx}]")
            bus_range = None
            continue

        if bus_range is not None:
            for idx in bus_range:
                expanded.append(f"{tok}[{idx}]")
        else:
            expanded.append(tok)
    return expanded


def parse_verilog_netlist(filepath: str) -> nx.DiGraph:
    """
    Parse a structural gate-level Verilog (.v) file into a bipartite DiGraph.

    Graph Node Schema:
      - Net nodes:  node_id = <net_name>, attrs = {'kind': 'net', 'is_pi': bool, 'is_po': bool}
      - Gate nodes: node_id = <inst_name>, attrs = {'kind': 'gate', 'gate_type': str}

    Graph Edge Schema:
      - Driver Gate -> Output Net: {'role': 'out'}
      - Input Net -> Load Gate:    {'role': 'data' | 'clk'}

    Graph Metadata (G.graph):
      - 'module_name': str
      - 'pis': Set[str]
      - 'pos': Set[str]
      - 'nets': List[str] (sorted)
      - 'gates': List[str]
      - 'dffs': List[str]
    """
    raw_text = Path(filepath).read_text(encoding="utf-8", errors="ignore")
    clean_text = strip_comments(raw_text)

    G = nx.DiGraph()
    pis: Set[str] = set()
    pos: Set[str] = set()
    nets: Set[str] = set()
    gates: List[str] = []
    dffs: List[str] = []
    module_name = Path(filepath).stem

    # Parse module header (supports both ANSI and non-ANSI Verilog-1995/2001 headers)
    mod_match = re.search(
        r"\bmodule\s+([A-Za-z_][A-Za-z0-9_$]*)\s*\((.*?)\)\s*;",
        clean_text,
        flags=re.DOTALL,
    )
    if mod_match:
        module_name = mod_match.group(1)
        header_body = mod_match.group(2)
        current_dir = None
        for token in header_body.split(","):
            tok = token.strip()
            if not tok:
                continue
            parts = tok.split()
            if parts[0] in ("input", "output", "inout", "wire"):
                current_dir = parts[0]
                sig_part = " ".join(parts[1:])
            else:
                sig_part = tok

            if current_dir in ("input", "output", "inout", "wire"):
                for sig in expand_bus_signals([sig_part]):
                    nets.add(sig)
                    if sig not in G:
                        G.add_node(sig, kind="net", is_pi=False, is_po=False)
                    if current_dir in ("input", "inout"):
                        pis.add(sig)
                        G.nodes[sig]["is_pi"] = True
                    if current_dir in ("output", "inout"):
                        pos.add(sig)
                        G.nodes[sig]["is_po"] = True

    body_text = clean_text[mod_match.end() :] if mod_match else clean_text
    statements = [s.strip() for s in body_text.split(";") if s.strip()]

    for stmt in statements:
        if stmt.startswith("endmodule"):
            break

        # Handle input / output / wire declarations
        decl_match = re.match(
            r"^(input|output|inout|wire)\b\s*(.+)$", stmt, flags=re.DOTALL
        )
        if decl_match:
            decl_type = decl_match.group(1)
            raw_sigs = [s.strip() for s in decl_match.group(2).split(",")]
            for sig in expand_bus_signals(raw_sigs):
                nets.add(sig)
                if sig not in G:
                    G.add_node(sig, kind="net", is_pi=False, is_po=False)
                if decl_type in ("input", "inout"):
                    pis.add(sig)
                    G.nodes[sig]["is_pi"] = True
                if decl_type in ("output", "inout"):
                    pos.add(sig)
                    G.nodes[sig]["is_po"] = True
            continue

        # Handle continuous assign statements (e.g., assign y = a;) as buffer primitives
        assign_match = re.match(
            r"^assign\s+([^=]+?)\s*=\s*(.+)$", stmt, flags=re.DOTALL
        )
        if assign_match:
            lhs, rhs = assign_match.group(1).strip(), assign_match.group(2).strip()
            inst_name = f"__assign_{len(gates)}"
            gates.append(inst_name)
            G.add_node(inst_name, kind="gate", gate_type="buf")
            for n in (lhs, rhs):
                if n not in G:
                    G.add_node(n, kind="net", is_pi=(n in pis), is_po=(n in pos))
                nets.add(n)
            G.add_edge(rhs, inst_name, role="data")
            G.add_edge(inst_name, lhs, role="out")
            continue

        # Handle standard gate instantiations: gate_type instance_name (port0, port1, ...);
        gate_match = re.match(
            r"^([A-Za-z_][A-Za-z0-9_$]*)\s+([A-Za-z_][A-Za-z0-9_$\[\]]*)\s*\((.+)\)$",
            stmt,
            flags=re.DOTALL,
        )
        if gate_match:
            g_type_raw, inst_name, ports_blob = gate_match.groups()
            g_type = g_type_raw.lower()
            if g_type not in SUPPORTED_GATES:
                continue

            # Support both positional ports (out, in1, in2, ...) and named ports (.Q(q), .D(d), .CK(clk))
            raw_ports = [p.strip() for p in ports_blob.split(",") if p.strip()]
            named_ports = {}
            positional_ports = []
            for p in raw_ports:
                nm = re.match(
                    r"^\.([A-Za-z_][A-Za-z0-9_$]*)\s*\((.+?)\)$", p, flags=re.DOTALL
                )
                if nm:
                    named_ports[nm.group(1).upper()] = nm.group(2).strip()
                else:
                    positional_ports.append(p)

            if named_ports:
                out_net = (
                    named_ports.get("Q")
                    or named_ports.get("Y")
                    or named_ports.get("Z")
                    or named_ports.get("OUT")
                )
                in_nets = [v for k, v in named_ports.items() if v != out_net]
            else:
                out_net = positional_ports[0]
                in_nets = positional_ports[1:]

            if not out_net:
                continue

            gates.append(inst_name)
            if g_type == "dff":
                dffs.append(inst_name)

            G.add_node(inst_name, kind="gate", gate_type=g_type)
            for n in [out_net] + in_nets:
                if n not in G:
                    G.add_node(n, kind="net", is_pi=(n in pis), is_po=(n in pos))
                nets.add(n)

            d_pin = named_ports.get("D") if named_ports else None
            for idx, in_n in enumerate(in_nets):
                if g_type == "dff":
                    is_data = (in_n == d_pin) if d_pin else (idx == 0)
                    role = "data" if is_data else "clk"
                else:
                    role = "data"
                G.add_edge(in_n, inst_name, role=role)
            G.add_edge(inst_name, out_net, role="out")

    G.graph["module_name"] = module_name
    G.graph["pis"] = pis
    G.graph["pos"] = pos
    G.graph["nets"] = sorted(nets)
    G.graph["gates"] = gates
    G.graph["dffs"] = dffs
    return G


def build_combinational_dag(G: nx.DiGraph) -> Tuple[nx.DiGraph, List[str], List[str]]:
    """
    Create a combinational DAG by slicing sequential DFF boundaries:
      - Remove DFF -> Q output edges so DFF Q outputs act as Pseudo-Primary Inputs (PPIs).
      - Remove DFF clock/reset control edges so global clock trees do not create false PO paths.
      - DFF D inputs remain sinks and act as Pseudo-Primary Outputs (PPOs).

    Returns:
      (comb_G, pseudo_pis, pseudo_pos)
    """
    comb_G = G.copy()
    for node, data in G.nodes(data=True):
        if data.get("kind") == "gate" and data.get("gate_type") == "dff":
            for succ in list(comb_G.successors(node)):
                comb_G.remove_edge(node, succ)
            for pred in list(comb_G.predecessors(node)):
                if comb_G.edges[pred, node].get("role") == "clk":
                    comb_G.remove_edge(pred, node)

    pos = G.graph["pos"]
    pseudo_pis = [n for n in G.graph["nets"] if comb_G.in_degree(n) == 0]
    # A net is a Pseudo-PO if it is an explicit PO OR feeds a DFF data ('D') pin
    dff_data_sinks = {
        u
        for u, v, d in G.edges(data=True)
        if G.nodes[v].get("kind") == "gate"
        and G.nodes[v].get("gate_type") == "dff"
        and d.get("role") == "data"
    }
    pseudo_pos = [n for n in G.graph["nets"] if n in pos or n in dff_data_sinks]
    return comb_G, pseudo_pis, pseudo_pos
