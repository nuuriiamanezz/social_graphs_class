"""Export week3_mixing.json for the interactive homophily + clique-loyalty charts on posts/week3.html.

Reproduces week3.ipynb cells 3, 12, 15 and 16 exactly (RNG_SEED=42; the clique shuffles
continue the same rng2 stream as the mixing shuffles, as in the notebook). Extras computed
from those same shuffles: per-team in-team edge share, and clique loyalty for every
minimum clique size 3..8 (size >= 4 is the published figure). Run from the repo root.
"""
import json
import random
import sys
from collections import Counter
from itertools import combinations

import networkx as nx
import numpy as np
import pandas as pd

RNG_SEED = 42
random.seed(RNG_SEED)
np.random.seed(RNG_SEED)

edges_df = pd.read_csv("data_1/week1_edges.tsv", sep="\t", comment="#", names=["source", "target"])
nodes_df = pd.read_csv("data_1/week1_nodes.tsv", sep="\t", comment="#", header=0)
D = nx.DiGraph()
D.add_nodes_from(nodes_df["node_id"])
D.add_edges_from(edges_df[["source", "target"]].itertuples(index=False, name=None))
G = nx.Graph(D)
G.remove_edges_from(nx.selfloop_edges(G))

explore = json.load(open("assets/data/explore_data.json", encoding="utf-8"))
clabel = {n["id"]: n["clabel"] for n in explore["nodes"]}
ctag = {n["id"]: n["ctag"] for n in explore["nodes"]}
name_of = {n["id"]: n["name"] for n in explore["nodes"]}

nodes_list = list(G.nodes())
labels_true = {n: clabel[n] for n in nodes_list}
label_values = [labels_true[n] for n in nodes_list]
edges = list(G.edges())
teams = sorted({l for l in label_values if l != "Isolates"})


def team_stats(labels):
    """Per team: edges touching the team, and how many of those stay inside it."""
    touch, inside = Counter(), Counter()
    for u, v in edges:
        lu, lv = labels[u], labels[v]
        if lu == lv:
            touch[lu] += 1
            inside[lu] += 1
        else:
            touch[lu] += 1
            touch[lv] += 1
    return touch, inside


def same_frac(labels):
    return sum(labels[u] == labels[v] for u, v in edges) / len(edges)


# ---- mixing (cell 12) ----
observed = same_frac(labels_true)
t_touch, t_inside = team_stats(labels_true)
rng2 = random.Random(RNG_SEED)
null = np.empty(1000)
team_null = {t: [] for t in teams}
for i in range(1000):
    sh = label_values[:]
    rng2.shuffle(sh)
    lab = dict(zip(nodes_list, sh))
    null[i] = same_frac(lab)
    tt, ti = team_stats(lab)
    for t in teams:
        team_null[t].append(ti[t] / tt[t] if tt[t] else 0.0)

team_rows = []
for t in teams:
    members = [n for n in nodes_list if labels_true[n] == t]
    tag = ctag[members[0]]
    arr = np.array(team_null[t])
    top = sorted(members, key=lambda n: -G.degree(n))[:4]
    team_rows.append({
        "team": t, "tag": tag, "size": len(members),
        "touch": t_touch[t], "inside": t_inside[t], "share": t_inside[t] / t_touch[t],
        "null_mean": float(arr.mean()), "null_std": float(arr.std()),
        "top": [name_of[n] for n in top],
    })
team_rows.sort(key=lambda r: -r["share"])

# ---- cliques (cells 15-16), all minimum sizes from the same shuffles ----
cliques = list(nx.find_cliques(G))
pairs_by_k = {k: [p for c in cliques if len(c) >= k for p in combinations(c, 2)] for k in range(3, 9)}


def pair_frac(pairs, labels):
    return sum(labels[u] == labels[v] for u, v in pairs) / len(pairs)


clique_null = {k: np.empty(1000) for k in range(3, 9)}
for i in range(1000):
    sh = label_values[:]
    rng2.shuffle(sh)
    lab = dict(zip(nodes_list, sh))
    for k in range(3, 9):
        clique_null[k][i] = pair_frac(pairs_by_k[k], lab)


def clique_info(c):
    return {"members": [[name_of[n], labels_true[n]] for n in sorted(c, key=lambda n: -G.degree(n))],
            "same": pair_frac(list(combinations(c, 2)), labels_true)}


by_k = {}
for k in range(3, 9):
    big = [c for c in cliques if len(c) >= k]
    obs = pair_frac(pairs_by_k[k], labels_true)
    arr = clique_null[k]
    largest = max(len(c) for c in big)
    # most cross-team big clique: lowest same-team share, ties -> bigger clique
    mixed = min(big, key=lambda c: (clique_info(c)["same"], -len(c)))
    by_k[k] = {
        "n_cliques": len(big), "n_pairs": len(pairs_by_k[k]), "observed": obs,
        "null_mean": float(arr.mean()), "null_std": float(arr.std()), "z": float((obs - arr.mean()) / arr.std()),
        "null": [round(float(v), 5) for v in arr],
        "pure": sum(clique_info(c)["same"] == 1.0 for c in big),
        "largest_size": largest,
        "largest": [clique_info(c) for c in big if len(c) == largest][:6],
        "mixed": clique_info(mixed),
    }

out = {
    "mixing": {
        "observed": observed, "n_edges": len(edges), "same_edges": int(round(observed * len(edges))),
        "null": [round(float(v), 5) for v in null],
        "null_mean": float(null.mean()), "null_std": float(null.std()),
        "z": float((observed - null.mean()) / null.std()),
        "teams": team_rows,
    },
    "cliques": {"total": len(cliques), "by_k": by_k},
}
json.dump(out, open(sys.argv[1], "w"), separators=(",", ":"))
m = out["mixing"]
print(f"mixing observed {m['observed']:.4f} null {m['null_mean']:.4f}±{m['null_std']:.4f} z {m['z']:.2f}")
for k, v in by_k.items():
    print(f"k>={k}: {v['n_cliques']} cliques, obs {v['observed']:.4f}, null {v['null_mean']:.4f}±{v['null_std']:.4f}, z {v['z']:.2f}, pure {v['pure']}")
for r in team_rows:
    print(f"{r['team']:32s} {r['inside']:4d}/{r['touch']:4d} = {r['share']:.3f}  null {r['null_mean']:.3f}")
