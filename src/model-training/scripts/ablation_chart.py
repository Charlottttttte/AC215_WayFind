"""Draw docs/ms3/screenshots/ablation-chart.png from an ablation_report.json.

Run: uv run --no-project --with matplotlib python src/model-training/scripts/ablation_chart.py <ablation_report.json> <out.png>
"""
import json, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
r = json.load(open(sys.argv[1])); out = sys.argv[2]
label = {"all_five": "All five (current model)", "no_lexical": "No keyword signals", "without_chunk_cos": "Without original search score",
         "without_title_cos": "Without title match", "without_doc_cos": "Without full-description match",
         "without_lex_title": "Without title keywords", "without_lex_doc": "Without description keywords",
         "embeddings_only_chunk_title": "Search score + title only", "chunk_only": "Original search score only (= baseline)"}
rows = r["variants"][::-1]
panels = [("cv", "All held-out queries\n(grouped CV, 90)"), ("finance", "Finance + econometrics\n(grouped CV, 16)"), ("test", "Official test\n(22, no finance)")]
SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
color = {"all_five": "#2a78d6", "without_title_cos": "#eb6834"}
fig, axes = plt.subplots(1, 3, figsize=(13, 5.2), sharey=True, facecolor=SURF)
for ax, (key, title) in zip(axes, panels):
    ax.set_facecolor(SURF)
    for i, row in enumerate(rows):
        d = row[f"{key}_delta"]; lo, hi = row[f"{key}_delta_ci95"]
        c = color.get(row["variant"], "#a3a29b")
        ax.barh(i, d, height=0.62, color=c, zorder=2)
        ax.plot([lo, hi], [i, i], color=INK2, lw=1.2, zorder=3)
        ax.text(max(d, hi, 0) + 0.006, i, f"{d:+.3f}", va="center", fontsize=8.5, color=INK2)
    ax.axvline(0, color=INK, lw=1, zorder=4)
    ax.set_title(title, fontsize=10.5, color=INK, loc="left")
    ax.grid(axis="x", color=GRID, lw=0.8, zorder=0)
    for s in ax.spines.values(): s.set_visible(False)
    ax.tick_params(colors=INK2, labelsize=8.5, length=0)
    ax.set_xlim(-0.17, 0.24)
    ax.set_xlabel("NDCG@5 change vs. original search", fontsize=8.5, color=INK2)
axes[0].set_yticks(range(len(rows))); axes[0].set_yticklabels([label[x["variant"]] for x in rows], fontsize=9, color=INK)
fig.suptitle("Feature ablation: which signals help the reranker?  (bars = change, lines = 95% interval)",
             x=0.01, ha="left", fontsize=12, color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.95))
fig.savefig(out, dpi=150, facecolor=SURF)
