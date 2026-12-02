# Week 4: data for the interactive disparity-filter backbone in posts/week4.html.
# Rebuilds the post's network (sum both directions, giant component: 1,374 philosophers, 9,139 edges),
# weighted Louvain (seed 0: 9 communities, 298/249/201/.../75) and the disparity filter, where an edge is
# kept if it is significant for at least one endpoint and degree-1 endpoints always keep their edge.
# Checks against the post: alpha=0.05 -> 130 (9.5%), 0.2 -> 871 (63.4%) with 1,511 edges, 0.5 -> 1,325 (96.4%).
import json, numpy as np, pandas as pd, networkx as nx

e = pd.read_csv('data_4/week4_philosophers_edges.tsv', sep='\t', comment='#')
nd = pd.read_csv('data_4/week4_philosophers_nodes.tsv', sep='\t', comment='#')
G = nx.Graph(); G.add_nodes_from(nd.node_id)
for s, t, w in e[['source', 'target', 'weight']].itertuples(index=False):
    if s == t: continue
    if G.has_edge(s, t): G[s][t]['weight'] += w
    else: G.add_edge(s, t, weight=w)
H = G.subgraph(max(nx.connected_components(G), key=len)).copy()
print('giant component', H.number_of_nodes(), H.number_of_edges())

s = dict(H.degree(weight='weight')); k = dict(H.degree())
def p_end(u, w): return 0.0 if k[u] == 1 else (1 - w / s[u]) ** (k[u] - 1)
P = {(u, v): min(p_end(u, d['weight']), p_end(v, d['weight'])) for u, v, d in H.edges(data=True)}

ALPHAS = [0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5]
for a in ALPHAS:
    B = nx.Graph(); B.add_edges_from([x for x, p in P.items() if p < a])
    g2 = max(nx.connected_components(B), key=len)
    print(f'alpha {a}: giant {len(g2)} ({len(g2) / H.number_of_nodes():.1%}), edges in giant {B.subgraph(g2).number_of_edges()}')

comms = sorted(nx.community.louvain_communities(H, weight='weight', seed=0), key=len, reverse=True)
print('communities', [len(c) for c in comms])
name = dict(zip(nd.node_id, nd.name)); era = dict(zip(nd.node_id, nd.era))
labels = [' / '.join(name[n] for n in sorted(c, key=lambda n: (-s[n], name[n]))[:3]) for c in comms]  # ties broken by name
cid = {n: i for i, c in enumerate(comms) for n in c}

# layout: ForceAtlas2 on the full weighted giant component (positions stay fixed while alpha changes),
# then a rank-based radial squash so a few far-flung leaves don't shrink everything else
pos = nx.forceatlas2_layout(H, max_iter=400, scaling_ratio=2.0, gravity=1.0, strong_gravity=False,
                            linlog=False, weight='weight', seed=1)
xy = np.array([pos[n] for n in H]); xy -= np.median(xy, 0)
r = np.hypot(xy[:, 0], xy[:, 1]); rr = r.argsort().argsort() / (len(r) - 1)   # radius -> rank in [0, 1]
xy = xy / np.maximum(r, 1e-9)[:, None] * (0.25 * rr + 0.75 * rr ** 2)[:, None]

idx = {n: i for i, n in enumerate(H)}
out = {
    'alphas': ALPHAS,
    'communities': [{'label': l, 'n': len(c)} for l, c in zip(labels, comms)],
    'nodes': [{'name': name[n], 'x': round(float(xy[i, 0]), 4), 'y': round(float(xy[i, 1]), 4), 'c': cid[n],
               's': int(s[n]), 'era': era[n] if isinstance(era[n], str) else ''} for i, n in enumerate(H)],
    'edges': [[idx[u], idx[v], round(float(p), 5)] for (u, v), p in P.items() if p < max(ALPHAS)],
    'highlight': [idx['Augustine_of_Hippo'], idx['Nicolas_Malebranche']] if 'Augustine_of_Hippo' in idx and 'Nicolas_Malebranche' in idx else None,
}
print('labels', labels, 'edges exported', len(out['edges']), 'highlight', out['highlight'])
json.dump(out, open('assets/data/week4_backbone.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
