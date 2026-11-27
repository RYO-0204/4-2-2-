"""CSV（名前,所属,スコア）を読み込み、円グラフ・棒グラフ・ヒストグラムを作成して保存する。

使い方:
    python3 score_charts.py [CSVファイルのパス]

CSVのパスを省略した場合は ../課題２CSV収集システム/課題3.csv を読み込む。
CSVは読み込むだけで、上書き・変更はしない。
"""

import csv
import math
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # 画面を出さずにPNGへ保存するだけのバックエンド
import matplotlib.pyplot as plt
from matplotlib import font_manager

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CSV = SCRIPT_DIR.parent / "課題２CSV収集システム" / "課題3.csv"
REQUIRED_COLUMNS = ("名前", "所属", "スコア")

# Macに標準で入っている日本語フォントを優先順に試す
JAPANESE_FONT_CANDIDATES = (
    "Hiragino Sans",
    "Hiragino Kaku Gothic ProN",
    "Hiragino Maru Gothic Pro",
    "YuGothic",
    "BIZ UDGothic",
    "Noto Sans CJK JP",
)


def setup_japanese_font():
    """使える日本語フォントを探して Matplotlib に設定する。"""
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in JAPANESE_FONT_CANDIDATES:
        if name in installed:
            plt.rcParams["font.family"] = name
            plt.rcParams["axes.unicode_minus"] = False
            return name
    print("警告: 日本語フォントが見つからないため、文字化けする可能性があります。")
    return None


def read_rows(csv_path):
    """CSVを読み込み、(名前, 所属, スコア) のリストを返す。"""
    rows = []
    # utf-8-sig: Excel等で付くBOMがあっても先頭列名を正しく読める
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise ValueError(f"CSVに必要な列がありません: {', '.join(missing)}（実際の列: {header}）")
        reader.fieldnames = header

        for line_no, row in enumerate(reader, start=2):
            name = (row.get("名前") or "").strip()
            dept = (row.get("所属") or "").strip()
            score_text = (row.get("スコア") or "").strip()
            if not (name or dept or score_text):
                continue  # 空行は無視
            if not (name and dept and score_text):
                print(f"警告: {line_no}行目に空欄があるためスキップしました: {row}")
                continue
            try:
                score = float(score_text)
            except ValueError:
                print(f"警告: {line_no}行目のスコアが数値ではないためスキップしました: {score_text}")
                continue
            rows.append((name, dept, score))

    if not rows:
        raise ValueError("集計できるデータがありません。")
    return rows


def round2(value):
    """小数第3位を四捨五入して小数第2位までの文字列にする。"""
    return str(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def make_pie_chart(rows, out_path):
    """所属ごとの参加者数（同じ名前は1人として数える）の割合を円グラフにする。"""
    members = {}  # 所属 -> 参加者名の集合（CSVに出てきた所属の順を保つ）
    for name, dept, _ in rows:
        members.setdefault(dept, set()).add(name)

    depts = list(members)
    counts = [len(members[d]) for d in depts]
    total = sum(counts)
    labels = [f"{d}\n{c / total * 100:.1f}%（{c}人）" for d, c in zip(depts, counts)]

    fig, ax = plt.subplots(figsize=(7, 7))
    ax.pie(
        counts,
        labels=labels,
        startangle=90,
        counterclock=False,
        labeldistance=1.12,
        wedgeprops={"edgecolor": "white", "linewidth": 1.5},
        textprops={"fontsize": 12},
    )
    ax.set_title(f"所属ごとの参加者数の割合（全{total}人）", fontsize=14, pad=20)
    ax.axis("equal")
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def make_bar_chart(rows, out_path):
    """所属ごとの平均スコアを棒グラフにする。"""
    scores = {}
    for _, dept, score in rows:
        scores.setdefault(dept, []).append(score)

    depts = list(scores)
    averages = [sum(scores[d]) / len(scores[d]) for d in depts]

    fig, ax = plt.subplots(figsize=(8, 5.5))
    bars = ax.bar(depts, averages, color="#4C78A8", label="平均スコア")
    ax.bar_label(bars, labels=[round2(a) for a in averages], padding=3, fontsize=11)

    ax.set_title("所属ごとの平均スコア", fontsize=14)
    ax.set_xlabel("所属", fontsize=12)
    ax.set_ylabel("平均スコア", fontsize=12)
    ax.set_ylim(0, max(averages) * 1.15)  # 棒の上の数値と凡例が収まる余白
    ax.legend(loc="upper right")
    ax.grid(axis="y", alpha=0.3)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def decide_bins(scores):
    """スタージェスの公式で区間数を決め、区切りのよい整数幅のビン境界を返す。"""
    n = len(scores)
    low = math.floor(min(scores))
    high = math.ceil(max(scores))
    bin_count = math.ceil(math.log2(n)) + 1 if n > 1 else 1
    width = max(1, math.ceil((high - low) / bin_count))
    # 最大値が最後の区間に必ず入るよう、必要なら区間を足す
    edges = [low + width * i for i in range(bin_count + 1)]
    while edges[-1] < high:
        edges.append(edges[-1] + width)
    if edges[-1] == edges[0]:
        edges.append(edges[0] + width)
    return edges


def make_histogram(rows, out_path):
    """CSVに記録されている全スコアの分布をヒストグラムにする。"""
    scores = [score for _, _, score in rows]
    edges = decide_bins(scores)

    fig, ax = plt.subplots(figsize=(8, 5.5))
    counts, _, patches = ax.hist(scores, bins=edges, color="#F58518", edgecolor="white")
    ax.bar_label(patches, labels=[str(int(c)) if c else "" for c in counts], padding=2)

    ax.set_title("スコアの分布", fontsize=14)
    ax.set_xlabel("スコア", fontsize=12)
    ax.set_ylabel("件数", fontsize=12)
    ax.set_xticks(edges)
    ax.yaxis.get_major_locator().set_params(integer=True)
    ax.set_ylim(0, max(counts) * 1.15)
    ax.grid(axis="y", alpha=0.3)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return len(edges) - 1, edges[1] - edges[0]


def main():
    if len(sys.argv) > 2:
        print("使い方: python3 score_charts.py [CSVファイルのパス]")
        sys.exit(1)
    csv_path = Path(sys.argv[1]) if len(sys.argv) == 2 else DEFAULT_CSV

    try:
        rows = read_rows(csv_path)
    except FileNotFoundError:
        print(f"エラー: CSVファイルが見つかりません: {csv_path}")
        sys.exit(1)
    except (ValueError, UnicodeDecodeError) as e:
        print(f"エラー: {e}")
        sys.exit(1)

    setup_japanese_font()

    pie_path = SCRIPT_DIR / "pie_chart.png"
    bar_path = SCRIPT_DIR / "bar_chart.png"
    hist_path = SCRIPT_DIR / "histogram.png"

    make_pie_chart(rows, pie_path)
    make_bar_chart(rows, bar_path)
    bin_count, width = make_histogram(rows, hist_path)

    print(f"読み込み: {csv_path}（{len(rows)}件）")
    print(f"ヒストグラムの区間: {bin_count}個（幅 {width}点）")
    for p in (pie_path, bar_path, hist_path):
        print(f"保存しました: {p}")


if __name__ == "__main__":
    main()
