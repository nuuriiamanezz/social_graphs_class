"""Export week3_null.json for the interactive Scorpio null-model chart on posts/week3.html.

Reproduces week3.ipynb cells 3, 8 and 9 exactly (RNG_SEED=42, same call order),
and additionally records who Scorpio ends up linked to in each rewiring.
Run from the repo root.
"""
import json
import random
import sys

import networkx as nx
import numpy as np
import pandas as pd

RNG_SEED = 42
random.seed(RNG_SEED)
np.random.seed(RNG_SEED)

edges_df = pd.read_csv("data_1/week1_edges.tsv", sep="\t", comment="#", names=["source", "target"])
nodes_df = pd.read_csv("data_1/week1_nodes.tsv", sep="\t", comment="#", header=0)
G_directed = nx.DiGraph()
G_directed.add_nodes_from(nodes_df["node_id"])
G_directed.add_edges_from(edges_df[["source", "target"]].itertuples(index=False, name=None))
G = nx.Graph(G_directed)
G.remove_edges_from(nx.selfloop_edges(G))
m = G.number_of_edges()

explore = json.load(open("assets/data/explore_data.json", encoding="utf-8"))
name_of = {n["id"]: n["name"] for n in explore["nodes"]}

# round before ranking: exact ties (e.g. Scorpio / Black Marvel / Fabio Medina, all 114)
# otherwise get broken by floating-point noise that differs between machines
harmonic = {k: round(v, 9) for k, v in nx.harmonic_centrality(G).items()}
degree = dict(G.degree())
df = pd.DataFrame({"node": list(G.nodes())})
df["degree_rank"] = df["node"].map(degree).rank(ascending=False, method="min")
df["harmonic_rank"] = df["node"].map(harmonic).rank(ascending=False, method="min")
df["rank_gap"] = df["degree_rank"] - df["harmonic_rank"]
top = df.sort_values("rank_gap", ascending=False).iloc[0]
node = top["node"]

def nbrs(g):
    return sorted(([name_of.get(x, x), g.degree(x)] for x in g.neighbors(node)), key=lambda t: -t[1])

runs = []
rng = random.Random(RNG_SEED)
for _ in range(200):
    G_rand = G.copy()
    try:
        nx.double_edge_swap(G_rand, nswap=4 * m, max_tries=40 * m, seed=rng.randint(0, 10**9))
    except nx.NetworkXError:
        pass
    ranks = pd.Series({k: round(v, 9) for k, v in nx.harmonic_centrality(G_rand).items()}).rank(ascending=False, method="min")
    runs.append({"rank": int(ranks[node]), "nbrs": nbrs(G_rand)})

r = np.array([x["rank"] for x in runs])
out = {
    "node": name_of.get(node, node), "degree": degree[node],
    "real_rank": int(top["harmonic_rank"]), "degree_rank": int(top["degree_rank"]),
    "n_nodes": G.number_of_nodes(), "real_nbrs": nbrs(G),
    "mean": float(r.mean()), "std": float(r.std()),
    "z": float((top["harmonic_rank"] - r.mean()) / r.std()),
    "runs": runs,
}
json.dump(out, open(sys.argv[1], "w"), separators=(",", ":"))
print(out["node"], "deg", out["degree"], "real", out["real_rank"], "degree rank", out["degree_rank"])
print(f"null mean {out['mean']:.1f} std {out['std']:.1f} z {out['z']:.2f}; better-or-equal runs: {(r <= out['real_rank']).sum()}")
print("real nbrs", out["real_nbrs"])
