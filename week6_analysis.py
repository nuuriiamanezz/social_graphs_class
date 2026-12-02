# Week 6 post: TF-IDF similarity vs the hyperlink network, and what is left once names are removed.
# Run from the repo root after unzipping data_5/marvel_pages.zip into data_5/marvel_pages/.
import re, glob, os, urllib.parse, numpy as np, pandas as pd, networkx as nx
from collections import Counter
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.metrics import roc_auc_score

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
names = sorted(texts); docs = [texts[n] for n in names]; N = len(names)

# --- name filter (as on the course page): a word is "proper" if capitalised in more than half its uses
cnt, cap = Counter(), Counter()
for d in docs:
    for w in re.findall(r"[A-Za-z]+", d):
        cnt[w.lower()] += 1; cap[w.lower()] += w[0].isupper()
proper = {w for w in cnt if cap[w] / cnt[w] > 0.5}

# --- a deliberately broad list of explicitly gendered words, for the robustness check
GENDERED = {'female', 'females', 'woman', 'women', 'girl', 'girls', 'feminist', 'feminism', 'sexual', 'sexually',
            'sexualized', 'sexy', 'lady', 'ladies', 'male', 'males', 'man', 'men', 'boy', 'boys', 'wife', 'husband',
            'mother', 'father', 'daughter', 'son', 'sister', 'brother', 'girlfriend', 'boyfriend', 'queen', 'king',
            'princess', 'prince', 'actress', 'actor', 'heroine', 'hero', 'gender', 'pregnant', 'superheroine'}

def tfidf(stop):
    v = TfidfVectorizer(lowercase=True, token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z]+\b", stop_words=list(stop),
                        min_df=2, max_df=0.5, sublinear_tf=True)
    X = v.fit_transform(docs); S = cosine_similarity(X); np.fill_diagonal(S, np.nan)
    return v, X, S

variants = {'words':            tfidf(ENGLISH_STOP_WORDS),
            'no names':         tfidf(ENGLISH_STOP_WORDS | proper),
            'no names, no gendered words': tfidf(ENGLISH_STOP_WORDS | proper | GENDERED)}

# --- gender from pronoun counts (a crude label: >60% she/her -> F, <40% -> M, else unknown)
def fem_share(t):
    c = Counter(re.findall(r"[a-z]+", t.lower()))
    f = c['she'] + c['her'] + c['hers'] + c['herself']; m = c['he'] + c['his'] + c['him'] + c['himself']
    return f / (f + m) if f + m else 0.5
g = np.array(['F' if fem_share(texts[n]) > .6 else 'M' if fem_share(texts[n]) < .4 else '?' for n in names])
print('labels', Counter(g))

iu = np.triu_indices(N, 1)
linked = np.array([U.has_edge(names[i], names[j]) for i, j in zip(*iu)])
sp = dict(nx.all_pairs_shortest_path_length(U))
dist = np.array([sp[names[i]].get(names[j], -1) for i, j in zip(*iu)])

def top5_female_share(S, gl):
    nb = np.argsort(-np.nan_to_num(S, nan=-1), axis=1)[:, :5]
    return (gl[nb[gl == 'F']] == 'F').mean()

# length-matched null: shuffle labels within page-length deciles
L = np.array([len(texts[n].split()) for n in names]); bins = pd.qcut(np.log(L), 10, labels=False)
rng = np.random.default_rng(0)
def null(S, reps=1000):
    out = []
    for _ in range(reps):
        gp = g.copy()
        for b in range(10):
            ix = np.where(bins == b)[0]; gp[ix] = rng.permutation(g[ix])
        out.append(top5_female_share(S, gp))
    return np.array(out)

res = {}
for k, (v, X, S) in variants.items():
    s = S[iu]
    res[k] = dict(auc=roc_auc_score(linked, s), by_d={d: np.nanmean(s[dist == d]) for d in [1, 2, 3, 4, 5, -1]},
                  fshare=top5_female_share(S, g), null=null(S))
    print(k, 'AUC %.3f' % res[k]['auc'], 'F top5 %.3f' % res[k]['fshare'],
          'null %.3f [%.3f, %.3f]' % (res[k]['null'].mean(), *np.percentile(res[k]['null'], [2.5, 97.5])))
    print('   mean cos by hop distance', {d: round(x, 3) for d, x in res[k]['by_d'].items()})
    o = np.argsort(-s)[:10]
    print('   top pairs', [(names[iu[0][t]], names[iu[1][t]], round(s[t], 3), int(dist[t])) for t in o])

net_share = np.mean([g[names.index(m)] == 'F' for i, n in enumerate(names) if g[i] == 'F' for m in U[n]])
base = (g == 'F').mean()
print('base %.3f network neighbours %.3f  median length F %d M %d' % (base, net_share, np.median(L[g == 'F']), np.median(L[g == 'M'])))

# terms that most separate the two groups in the no-names model
v, X, S = variants['no names']; f = v.get_feature_names_out(); Xa = X.toarray()
diff = Xa[g == 'F'].mean(0) - Xa[g == 'M'].mean(0)
print('F-leaning terms', [f[t] for t in np.argsort(-diff)[:20]])
print('M-leaning terms', [f[t] for t in np.argsort(diff)[:20]])
for n in ['Storm_(Marvel_Comics)', 'Jean_Grey', 'She-Hulk']:
    for k in ['words', 'no names']:
        i = names.index(n); nb = np.argsort(-np.nan_to_num(variants[k][2][i], nan=-1))[:5]
        print(n, k, [names[j] for j in nb])

# ---------------- figure ----------------
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
BG = '#120014'; PINK = '#ff2e9c'; CY = '#00e5ff'; YE = '#ffe14d'; TX = '#fdf1fb'; DIM = '#cba8c9'; GR = '#3a1f3f'
plt.rcParams.update({'figure.facecolor': BG, 'axes.facecolor': BG, 'savefig.facecolor': BG, 'text.color': TX,
                     'axes.labelcolor': TX, 'xtick.color': DIM, 'ytick.color': DIM, 'axes.edgecolor': '#4a2450', 'font.size': 12})
fig, (a1, a2) = plt.subplots(1, 2, figsize=(14, 6.2), dpi=130, gridspec_kw={'width_ratios': [1, 1.15]})

ds = [1, 2, 3, 4, 5, -1]; xl = ['1', '2', '3', '4', '5', 'none']; x = np.arange(len(ds))
for k, c, m in [('words', CY, 'o'), ('no names', PINK, 's')]:
    a1.plot(x, [res[k]['by_d'][d] for d in ds], marker=m, c=c, lw=2, ms=7,
            label=f"TF-IDF, {k}  (AUC for a link = {res[k]['auc']:.2f})")
a1.set_xticks(x, xl); a1.set_xlabel('hops between the two pages in the hyperlink network')
a1.set_ylabel('mean TF-IDF cosine similarity'); a1.set_ylim(0, None)
a1.set_title('Pages that link also read alike', color=TX, pad=10); a1.legend(frameon=False, fontsize=10)

bars = [('all pages\n(base rate)', base, DIM), ('hyperlink\nneighbours', net_share, CY),
        ('TF-IDF\nwith names', res['words']['fshare'], YE), ('TF-IDF\nno names', res['no names']['fshare'], PINK),
        ('no names,\nno gendered\nwords', res['no names, no gendered words']['fshare'], PINK)]
xb = np.arange(len(bars))
a2.set_axisbelow(True)
a2.bar(xb - .12, [b[1] for b in bars], color=[b[2] for b in bars], width=.5, alpha=.9)
for i, (lab, val, c) in enumerate(bars):
    a2.text(i - .12, val + .012, f'{val:.0%}', ha='center', color=TX, fontsize=11)
for j, (i, k) in enumerate([(2, 'words'), (3, 'no names'), (4, 'no names, no gendered words')]):
    lo, hi = np.percentile(res[k]['null'], [2.5, 97.5]); mu = res[k]['null'].mean()
    a2.errorbar(i + .26, mu, yerr=[[mu - lo], [hi - mu]], fmt='o', mfc=BG, mec=TX, ecolor=TX, ms=6, capsize=4,
                label='same, after shuffling gender within page-length deciles (mean, 95%)' if j == 0 else None)
a2.set_xticks(xb, [b[0] for b in bars], fontsize=10); a2.set_ylim(0, .7)
a2.set_ylabel("share of women among a female\ncharacter's neighbours (top 5 for TF-IDF)")
a2.set_title(f'Remove the names and the text sorts by gender  ({(g == "F").sum()} women)', color=TX, pad=10)
a2.legend(frameon=False, fontsize=9, loc='upper left')
for ax in (a1, a2): ax.grid(True, axis='y', color=GR, lw=.5, alpha=.6)
fig.tight_layout(); fig.savefig('assets/img/fig_tfidf_names_gender.png')

# ---------------- data for the interactive charts in posts/week6.html ----------------
import json
def nice(n): return n.replace('_', ' ')
out = {'byDist': [], 'bars': [], 'women': []}
for d in ds:
    sel = np.where(dist == d)[0]
    row = {'d': d, 'label': 'none' if d == -1 else str(d), 'pairs': int(len(sel))}
    for k, key in [('words', 'withNames'), ('no names', 'noNames')]:
        s = variants[k][2][iu]; row[key] = round(float(np.nanmean(s[sel])), 4)
        top = sel[np.argsort(-s[sel])[:3]]
        row[key + 'Top'] = [[nice(names[iu[0][t]]), nice(names[iu[1][t]]), round(float(s[t]), 3)] for t in top]
    out['byDist'].append(row)
out['auc'] = {'withNames': round(res['words']['auc'], 3), 'noNames': round(res['no names']['auc'], 3)}
bar_info = [('all pages (base rate)', base, None, 'Share of the 303 pages that are about a woman.'),
            ('hyperlink neighbours', net_share, None, 'Of all the pages a female character links to or is linked from, the share that are about women.'),
            ('TF-IDF with names', res['words']['fshare'], 'words', 'Her five most similar pages by TF-IDF, names kept.'),
            ('TF-IDF no names', res['no names']['fshare'], 'no names', 'Her five most similar pages once every capitalised name is dropped.'),
            ('no names, no gendered words', res['no names, no gendered words']['fshare'], 'no names, no gendered words',
             'As before, also dropping 41 words such as female, women, wife and queen.')]
for lab, val, k, desc in bar_info:
    b = {'label': lab, 'value': round(float(val), 4), 'desc': desc}
    if k: b['null'] = [round(float(x), 4) for x in (res[k]['null'].mean(), *np.percentile(res[k]['null'], [2.5, 97.5]))]
    out['bars'].append(b)
gender = dict(zip(names, g))
def nbrs(S, i): return [[nice(names[j]), str(g[j]), round(float(S[i, j]), 3)] for j in np.argsort(-np.nan_to_num(S[i], nan=-1))[:5]]
for i, n in enumerate(names):
    if g[i] != 'F': continue
    out['women'].append({'name': nice(n), 'withNames': nbrs(variants['words'][2], i), 'noNames': nbrs(variants['no names'][2], i),
                         'links': sorted([[nice(m), str(gender[m])] for m in U[n]], key=lambda x: x[0])})
out['women'].sort(key=lambda w: w['name'])
json.dump(out, open('assets/data/week6_data.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
