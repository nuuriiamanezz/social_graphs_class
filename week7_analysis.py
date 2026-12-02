# Week 7 post: three ways to group the 303 Marvel pages (Louvain on links, LDA on words, k-means on
# sentence embeddings) and where they agree. Run from the repo root after unzipping data_5/marvel_pages.zip.
# The first run encodes 4,473 passages with all-MiniLM-L6-v2 (about 10 minutes on a laptop CPU) and caches
# the 303 page vectors in data_7/; later runs load the cache.
import re, glob, os, urllib.parse, numpy as np, pandas as pd, networkx as nx
from collections import Counter
from sklearn.feature_extraction.text import CountVectorizer, ENGLISH_STOP_WORDS
from sklearn.decomposition import LatentDirichletAllocation
from sklearn.cluster import KMeans
from sklearn.metrics import normalized_mutual_info_score as nmi, adjusted_rand_score as ari

nodes = pd.read_csv('data_1/week1_nodes.tsv', sep='\t', comment='#')
edges = pd.read_csv('data_1/week1_edges.tsv', sep='\t', comment='#', names=['source', 'target'])
edges = edges[edges.source != 'source']
G = nx.DiGraph(); G.add_nodes_from(nodes.node_id); G.add_edges_from(zip(edges.source, edges.target))
U = G.to_undirected()
texts = {}
for f in glob.glob('data_5/marvel_pages/marvel_pages/*.txt'):
    s = os.path.basename(f)[:-4]
    if s == 'README': continue
    texts[urllib.parse.unquote(s)] = open(f, encoding='utf-8').read()
names = sorted(texts); docs = [texts[n] for n in names]; K = 7

# ---------- 1. sentence embeddings: <=180-word passages on sentence boundaries, mean, renormalise
EMB = 'data_7/marvel_minilm_page_embeddings.npy'
if os.path.exists(EMB):
    emb = np.load(EMB)
else:
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer('all-MiniLM-L6-v2')          # max_seq_length 256 word pieces
    def chunks(t, maxw=180):
        out, cur = [], []
        for s in re.split(r'(?<=[.!?])\s+', t.replace('\n', ' ')):
            w = s.split()
            if cur and len(cur) + len(w) > maxw: out.append(' '.join(cur)); cur = []
            cur += w
        return out + ([' '.join(cur)] if cur else [])
    P = [chunks(d) for d in docs]; print('passages', sum(map(len, P)))
    E = model.encode([p for ps in P for p in ps], batch_size=64, normalize_embeddings=True)
    emb, k = [], 0
    for ps in P:
        v = E[k:k + len(ps)].mean(0); emb.append(v / np.linalg.norm(v)); k += len(ps)
    emb = np.array(emb); os.makedirs('data_7', exist_ok=True); np.save(EMB, emb)

# ---------- 2. LDA on counts, with the course's name filter
cnt, cap = Counter(), Counter()
for d in docs:
    for w in re.findall(r"[A-Za-z]+", d): cnt[w.lower()] += 1; cap[w.lower()] += w[0].isupper()
proper = {w for w in cnt if cap[w] / cnt[w] > .5}
cv = CountVectorizer(stop_words=list(ENGLISH_STOP_WORDS | proper), token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z]+\b", min_df=5, max_df=0.5)
X = cv.fit_transform(docs); vocab = cv.get_feature_names_out(); print('LDA matrix', X.shape)
def lda(seed):
    m = LatentDirichletAllocation(n_components=K, random_state=seed, learning_method='batch', max_iter=50)
    return m.fit_transform(X).argmax(1), m

# ---------- 3. Louvain on the undirected hyperlink network (singletons -> -1)
def louvain(seed):
    lab = {}
    for i, c in enumerate(sorted(nx.community.louvain_communities(U, seed=seed), key=len, reverse=True)):
        for n in c: lab[n] = i if len(c) > 1 else -1
    return np.array([lab[n] for n in names])
def kmeans(seed): return KMeans(K, n_init=10, random_state=seed).fit_predict(emb)

runs = {'network\n(Louvain)': [louvain(s) for s in (42, 1, 2)],
        'words\n(LDA)': [lda(s)[0] for s in (0, 1, 2)],
        'embeddings\n(k-means)': [kmeans(s) for s in (0, 1, 2)]}
stab = {k: np.mean([nmi(v[0], v[1]), nmi(v[0], v[2])]) for k, v in runs.items()}
net, words, embc = (runs[k][0] for k in runs); m = net >= 0
pairs = {'links vs\nembeddings': (net, embc), 'links vs\nwords': (net, words), 'words vs\nembeddings': (words, embc)}
agree = {k: nmi(a[m], b[m]) for k, (a, b) in pairs.items()}
rng = np.random.default_rng(0)
null = np.mean([nmi(rng.permutation(net[m]), embc[m]) for _ in range(500)])
print('seed stability (NMI)', {k.split()[0]: round(v, 2) for k, v in stab.items()})
print('agreement (NMI)', {k.replace('\n', ' '): round(v, 3) for k, v in agree.items()}, 'shuffled', round(null, 3))
print('ARI', {k.replace('\n', ' '): round(ari(a[m], b[m]), 3) for k, (a, b) in pairs.items()})
_, ldam = lda(0)
print('LDA topic sizes', Counter(words))
for t in range(K): print('  LDA', t, (words == t).sum(), [vocab[i] for i in np.argsort(-ldam.components_[t])[:8]])
for c in range(K):
    ix = np.where(embc == c)[0]; o = ix[np.argsort(-emb[ix] @ emb[ix].mean(0))]
    print('  EMB', c, len(ix), [names[i] for i in o[:8]])
for c in range(8): print('  NET', c, (net == c).sum(), sorted([n for n, l in zip(names, net) if l == c], key=lambda n: -U.degree(n))[:5])

cap6 = [names[i] for i in np.where(embc == 6)[0]]
print('legacy cluster', [(n, int(net[names.index(n)])) for n in cap6])
print('  internal edges', U.subgraph(cap6).number_of_edges(), 'components', nx.number_connected_components(U.subgraph(cap6)))
mentions = {n: texts[n].count('Captain America') for n in names}
top = sorted(mentions, key=mentions.get, reverse=True)[:12]
print('most "Captain America" mentions', [(n, mentions[n], int(embc[names.index(n)])) for n in top])
print('Captain America page in corpus?', any(n.startswith('Captain_America') for n in names))

# gender check carried over from week 6
def fem(t):
    c = Counter(re.findall(r"[a-z]+", t.lower())); f = c['she'] + c['her'] + c['hers'] + c['herself']
    mm = c['he'] + c['his'] + c['him'] + c['himself']; return f / (f + mm) if f + mm else .5
g = np.array(['F' if fem(texts[n]) > .6 else 'M' if fem(texts[n]) < .4 else '?' for n in names])
S = emb @ emb.T; np.fill_diagonal(S, -1); nb = np.argsort(-S, 1)[:, :5]
L = np.array([len(t.split()) for t in docs]); bins = pd.qcut(np.log(L), 10, labels=False)
def fshare(gl): return (gl[nb[gl == 'F']] == 'F').mean()
nulls = []
for _ in range(1000):
    gp = g.copy()
    for b in range(10): ix = np.where(bins == b)[0]; gp[ix] = rng.permutation(g[ix])
    nulls.append(fshare(gp))
print('embedding top-5 female share %.2f, length-matched null %.2f [%.2f, %.2f]' % (fshare(g), np.mean(nulls), *np.percentile(nulls, [2.5, 97.5])))

# ---------- figure
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
BG = '#120014'; PINK = '#ff2e9c'; CY = '#00e5ff'; YE = '#ffe14d'; TX = '#fdf1fb'; DIM = '#cba8c9'; GR = '#3a1f3f'
plt.rcParams.update({'figure.facecolor': BG, 'axes.facecolor': BG, 'savefig.facecolor': BG, 'text.color': TX,
                     'axes.labelcolor': TX, 'xtick.color': DIM, 'ytick.color': DIM, 'axes.edgecolor': '#4a2450', 'font.size': 11})
fig, (a1, a2) = plt.subplots(1, 2, figsize=(15, 6.6), dpi=130, gridspec_kw={'width_ratios': [1.55, 1]})

row_lab = ['Black Panther, Luke Cage', 'X-Men (Wolverine, Storm)', 'cosmic (Adam Warlock, Nova)', 'Spider-Man, Venom',
           'Hulk, She-Hulk, Union Jack', 'Doctor Strange, Deadpool', 'Scarlet Witch, Human Torch', 'Morituri', 'no community (isolates)']
col_lab = ['Spider-\nfamily', 'young\nheroes', 'cosmic\n& captains', 'solo\nheroes', 'Morituri\n& gods', 'X-Men\n(Summers)', 'Cap\'s\nlegacy']
rows = list(range(8)) + [-1]
M = np.array([[((net == r) & (embc == c)).sum() for c in range(K)] for r in rows])
cmap = LinearSegmentedColormap.from_list('w', [BG, '#5a1450', PINK, YE])
a1.imshow(M, cmap=cmap, aspect='auto')
for i in range(M.shape[0]):
    for j in range(K):
        if M[i, j]: a1.text(j, i, M[i, j], ha='center', va='center', color=BG if M[i, j] > 15 else TX, fontsize=10)
a1.set_yticks(range(len(rows)), [f'{l}  ({(net == r).sum()})' for l, r in zip(row_lab, rows)])
a1.set_xticks(range(K), [f'{l}\n({(embc == c).sum()})' for c, l in enumerate(col_lab)], fontsize=9.5)
a1.set_ylabel('hyperlink community (Louvain)'); a1.set_xlabel('sentence-embedding cluster (k-means, k = 7)')
a1.add_patch(plt.Rectangle((5.5, -.5), 1, 9, fill=False, ec=CY, lw=2))
a1.set_title('Links vs meaning: pages per cell', color=TX, pad=10)
for s in a1.spines.values(): s.set_visible(False)

lab = list(stab) + list(agree); val = list(stab.values()) + list(agree.values())
col = [CY, YE, PINK] + [DIM] * 3
y = np.arange(len(lab))[::-1]
a2.barh(y, val, color=col, height=.6); a2.set_axisbelow(True)
for yi, v in zip(y, val): a2.text(v + .01, yi, f'{v:.2f}', va='center', color=TX)
a2.axvline(null, color=TX, ls=':', lw=1); a2.text(null + .01, -.75, 'shuffled labels', color=DIM, fontsize=9)
a2.set_yticks(y, [l.replace('\n', ' ') for l in lab], fontsize=10); a2.set_xlim(0, 1.0); a2.set_ylim(-1, len(lab) - .4)
a2.axhline(2.5, color=GR, lw=1)
a2.text(.98, 3.0, 'same method,\ndifferent seed', ha='right', va='center', color=DIM, fontsize=9)
a2.text(.98, 0.0, 'two methods\nagainst each other', ha='right', va='center', color=DIM, fontsize=9)
a2.set_xlabel('NMI  (1 = identical grouping)')
a2.set_title('Who agrees with whom, and with itself', color=TX, pad=10)
a2.grid(True, axis='x', color=GR, lw=.5, alpha=.6)
fig.tight_layout(); fig.savefig('assets/img/fig_three_groupings.png')

# ---------- data for the interactive chart in posts/week7.html
import json
def nice(n): return n.replace('_', ' ')
out = {'rows': [], 'cols': [], 'cells': [], 'bars': [], 'shuffled': round(float(null), 4)}
for r, l in zip(rows, row_lab):
    mem = [n for n, x in zip(names, net) if x == r]
    out['rows'].append({'label': l, 'n': len(mem), 'hubs': [nice(n) for n in sorted(mem, key=lambda n: -U.degree(n))[:6]]})
for c, l in enumerate(col_lab):
    ix = np.where(embc == c)[0]; o = ix[np.argsort(-emb[ix] @ emb[ix].mean(0))]
    out['cols'].append({'label': l.replace('\n', ' '), 'n': int(len(ix)), 'central': [nice(names[i]) for i in o[:6]],
                        'female': round(float((g[ix] == 'F').mean()), 2)})
for ri, r in enumerate(rows):
    for c in range(K):
        mem = sorted(nice(n) for n, a, b in zip(names, net, embc) if a == r and b == c)
        if mem: out['cells'].append({'r': ri, 'c': c, 'pages': mem})
desc = {'network\n(Louvain)': 'Louvain on the hyperlinks, seed 42 against seeds 1 and 2.',
        'words\n(LDA)': 'LDA with 7 topics, seed 0 against seeds 1 and 2. One topic takes 157 of 303 pages.',
        'embeddings\n(k-means)': 'k-means (k = 7) on MiniLM page vectors, seed 0 against seeds 1 and 2.',
        'links vs\nembeddings': 'Louvain communities against embedding clusters (isolates left out).',
        'links vs\nwords': 'Louvain communities against top LDA topic.',
        'words vs\nembeddings': 'Top LDA topic against embedding cluster.'}
for k, v in list(stab.items()) + list(agree.items()):
    out['bars'].append({'label': k.replace('\n', ' '), 'value': round(float(v), 4), 'group': 'self' if k in stab else 'cross', 'desc': desc[k]})
json.dump(out, open('assets/data/week7_data.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
