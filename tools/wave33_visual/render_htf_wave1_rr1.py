"""Standalone explanation and balanced real-source chart gallery, not MT5 UI."""
from pathlib import Path
import html
import json

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from htf_wave1_relation_features import source_paths, load_m1

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'reports/backtest/analysis/wave33_htf_wave1_rr1_20261028'
ARM = OUT / 'native_sensitivity'
PRIOR = ROOT / 'reports/backtest/analysis/wave33_winner_features_20261027/paths'
plt.rcParams.update({'font.family': ['Meiryo', 'Yu Gothic', 'DejaVu Sans'], 'font.size': 10,
                     'axes.unicode_minus': False})
BLUE, RED, GREEN, GREY = '#167fbd', '#bd453e', '#188865', '#6c7884'
COLORS = {'PERIOD_H1': '#b47b09', 'PERIOD_H4': '#008ca1'}


def stamp(value):
    return pd.to_datetime(value, format='%Y.%m.%d %H:%M:%S')


def truth(values):
    return values.astype(str).str.lower().eq('true')


def line_value(row, values):
    times = pd.DatetimeIndex(values).to_numpy(dtype='datetime64[ns]').astype('int64') / 1e9
    a, b = stamp(row.a_at).timestamp(), stamp(row.b_at).timestamp()
    return np.repeat(row.geometry1_price, len(times)) if a == b else (
        row.geometry1_price + (row.geometry2_price - row.geometry1_price) * (times - a) / (b - a))


def explanation():
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.6), layout='constrained')
    for ax, side in zip(axes, [1, -1]):
        x = np.linspace(0, 10, 200)
        base = side * .36 * x + (1 if side == 1 else 7)
        parallel = base + side * 2.3
        ax.fill_between(x, base, parallel, color=BLUE, alpha=.13)
        ax.plot(x, base, color=BLUE, lw=2.2, label='基線：AとBを結ぶ')
        ax.plot(x, parallel, color=BLUE, lw=2.2, ls='--', label='Cを通る平行線')
        for xx, label in [(1, 'A'), (8, 'B')]:
            yy = side * .36 * xx + (1 if side == 1 else 7)
            ax.scatter(xx, yy, color=BLUE, s=60, zorder=4)
            ax.annotate(label + ('：確定安値' if side == 1 else '：確定高値'), (xx, yy),
                        xytext=(0, -26 if side == 1 else 14), textcoords='offset points', ha='center')
        xx = 4.5
        yy = side * .36 * xx + (1 if side == 1 else 7) + side * 2.3
        ax.scatter(xx, yy, color=RED, s=60, zorder=4)
        ax.annotate('C：A〜B間の反対側の確定点\n基線からの最大幅を決める', (xx, yy),
                    xytext=(0, 15 if side == 1 else -38), textcoords='offset points', ha='center')
        ex = 8.8
        ey = side * .36 * ex + (1 if side == 1 else 7) + side * 1.1
        ax.scatter(ex, ey, marker='*', color=GREEN, s=170, zorder=5)
        ax.annotate('入口がこの帯の間なら「チャネル内」', (ex, ey), xytext=(-8, 30),
                    textcoords='offset points', ha='right', arrowprops={'arrowstyle': '->', 'color': GREEN})
        ax.set_title('上昇：安値A→Bを基線にする' if side == 1 else '下降：高値A→Bを基線にする')
        ax.set_xlim(-.4, 11); ax.set_ylim(.2, 8.3); ax.set_xticks([]); ax.set_yticks([])
        ax.set_xlabel('時刻 →'); ax.set_ylabel('価格'); ax.legend(loc='upper left' if side == 1 else 'lower left', fontsize=9)
    fig.suptitle('チャネルの定義（説明用の模式図）\nH1/H4ごとに、入口時点で確定済みの元点から構成。①との距離・突破履歴は別に測る。', fontsize=13)
    fig.savefig(OUT / 'channel_definition.png', dpi=150); plt.close(fig)


def overview():
    groups = pd.read_csv(ARM / 'feature_groups.csv')
    names = [('obstacle_within_1r', '入口の先1R以内に線'),
             ('obstacle_near_w1_peak', 'その線が①終点の±0.25R'),
             ('breakout_held_3', '入口前の突破後、3本以上維持')]
    fig, axes = plt.subplots(2, 3, figsize=(15.6, 9), sharex=True, sharey=True, layout='constrained')
    for row, tf in enumerate(['h1', 'h4']):
        for col, (name, title) in enumerate(names):
            ax = axes[row, col]
            for label, offset, color in [('TRUE', -.13, BLUE), ('FALSE', .13, GREY)]:
                data = groups.loc[groups.feature.eq(tf + '_' + name) & groups.value.eq(label)].sort_values('year')
                for i, z in enumerate(data.itertuples()):
                    low, high = z.tp_rate_lower_all * 100, z.tp_rate_upper_all * 100
                    ax.plot([i + offset] * 2, [low, high], color=color, lw=5, alpha=.75)
                    ax.scatter(i + offset, low, color=color, s=27, label=('該当' if label == 'TRUE' else '非該当') if i == 0 else None)
                    if label == 'TRUE':
                        ax.annotate(f'{int(z.confirmed_win)}/{int(z.n)}', (i + offset, high), xytext=(0, 7),
                                    textcoords='offset points', ha='center', color=color, fontsize=9)
            ax.axhline(50, color='#444', ls='--', lw=.9)
            ax.set_title(tf.upper() + '｜' + title, fontsize=11)
            ax.set_xticks(range(4), ['2020', '2023', '2024', '2025*']); ax.set_ylim(0, 106)
            ax.grid(axis='y', alpha=.17)
            if col == 0: ax.set_ylabel('全件を分母にした1R到達率 (%)')
            if row == 0 and col == 0: ax.legend(loc='lower left')
    fig.suptitle('固定1:1・部分利確なし｜同じ特徴が別年にも残るか\n端末のH1/H4元足を使う感度確認。太線は未解決例をすべてSL/TPとした上下限（信頼区間ではない）。', fontsize=13)
    fig.supxlabel('ラベル＝確定TP/該当全件。*2025年は1〜3月・少数例。50%線は追加費用ゼロの理想値。', fontsize=10)
    fig.savefig(OUT / 'native_summary.png', dpi=150); plt.close(fig)


def candles(ax, frame, seconds):
    x = mdates.date2num(pd.to_datetime(frame.time, unit='s'))
    color = np.where(frame.close.ge(frame.open), '#368374', '#ad6460')
    ax.vlines(x, frame.low, frame.high, colors=color, lw=.7, alpha=.8)
    ax.bar(x, frame.close - frame.open, bottom=frame.open, color=color,
           width=seconds / 86400 * .60, linewidth=0, alpha=.85)


def real_cases():
    features = pd.read_csv(ARM / 'entry_features.csv', keep_default_na=False)
    lines = pd.read_csv(ARM / 'line_features.csv', keep_default_na=False)
    labels = pd.read_csv(PRIOR / 'barrier_labels.csv', keep_default_na=False)
    labels = labels.loc[labels.rr.eq(1) & labels.price_model.isin(['LONG_BID_OHLC', 'SHORT_FIXED_ENTRY_SPREAD_PROXY'])]
    meta = pd.read_csv(PRIOR / 'metadata.csv', keep_default_na=False).set_index('sample_id')
    joined = features.merge(labels[['sample_id', 'status', 'target_price', 'terminal_observed_bar']], on='sample_id', validate='one_to_one')
    selected, used = [], set()
    for tf in ['h1', 'h4']:
        for flag, role in [('obstacle_near_w1_peak', '①終点に近い障害線'), ('breakout_held_3', '入口前に突破後3本以上維持')]:
            for status in ['CONFIRMED_WIN', 'CONFIRMED_LOSS']:
                eligible = joined.loc[joined.year.isin([2023, 2024]) & truth(joined[tf + '_' + flag]) & joined.status.eq(status)
                    & ~joined.sample_id.isin(used)].sort_values(['order_at', 'sample_id'])
                assert len(eligible), (tf, flag, status)
                item = eligible.iloc[0]
                selected.append((tf, flag, role, item)); used.add(item.sample_id)
    folder = OUT / 'cases'; folder.mkdir(exist_ok=True)
    bars_cache, native_cache = {}, {}
    paths = source_paths()
    records = []
    for no, (short, flag, role, t) in enumerate(selected, 1):
        tf = 'PERIOD_' + short.upper(); seconds = 3600 if short == 'h1' else 14400
        subset = lines.loc[lines.sample_id.eq(t.sample_id) & lines.source_tf.eq(tf)]
        chosen_id = t[short + ('_nearest_ahead_line_id' if flag.startswith('obstacle') else '_nearest_line_id')]
        focus = subset.loc[subset.line_id.eq(chosen_id)].iloc[0]
        channel = subset.loc[subset.line_kind.str.startswith('CHANNEL')]
        key = (t.cohort, tf)
        if key not in native_cache:
            native_cache[key] = pd.read_csv(OUT / 'native_reference' / f'{t.cohort}_{tf}.csv')
        source_id = t.run if t.run.startswith('native_') else t.cohort
        if source_id not in bars_cache: bars_cache[source_id] = load_m1(paths[source_id]['lower_bars'])
        raw = bars_cache[source_id]
        order = stamp(t.order_at); start, peak = stamp(t.wave1_start_at), stamp(t.wave1_peak_at)
        terminal = pd.Timestamp(t.terminal_observed_bar)
        actual = meta.loc[t.sample_id]; fill = stamp(actual.fill_at)
        source = native_cache[key]
        min_anchor = min([stamp(focus.a_at)] + [stamp(r.a_at) for r in channel.itertuples()])
        source = source.loc[source.time.ge(min_anchor.timestamp() - 2 * seconds)
            & source.time.add(seconds).le(order.timestamp())]
        path = raw.loc[raw.closed.ge(start.timestamp() - 1200) & raw.t.le(terminal.timestamp())].copy()
        x = pd.to_datetime(path.closed, unit='s')
        fig, axes = plt.subplots(2, 1, figsize=(16, 10.4), gridspec_kw={'height_ratios': [1, 1.3]})
        fig.subplots_adjust(top=.90, bottom=.25, hspace=.38, left=.065, right=.97)
        source_ax, ax = axes
        candles(source_ax, source, seconds)
        source_x = pd.to_datetime(source.time, unit='s')
        color = COLORS[tf]
        for row in channel.itertuples():
            source_ax.plot(source_x, line_value(row, source_x), color=color, alpha=.42, lw=1, ls='--')
        # A->B is shown retrospectively to identify provenance, not as a line
        # available before its known_at. The source panel contains no post-ORDER bars.
        source_ax.plot(source_x, line_value(focus, source_x), color=color, lw=1.6, ls=':', label='入口で採用した線（左側は遡及投影）')
        same = focus.a_at == focus.b_at
        for name in (['AB'] if same else ['A', 'B']):
            field = 'a' if name in ['A', 'AB'] else 'b'
            at, price = stamp(focus[field + '_at']), float(focus[field + '_price'])
            source_ax.scatter(at, price, color=color, s=60, zorder=5)
            source_ax.annotate(name, (at, price), xytext=(0, 12 if field == 'a' else -20), textcoords='offset points', ha='center', weight='bold')
        channel_source = channel.iloc[0] if len(channel) else None
        if channel_source is not None:
            for field in ['a', 'b', 'c']:
                if channel_source[field + '_at']:
                    at, price = stamp(channel_source[field + '_at']), float(channel_source[field + '_price'])
                    source_ax.scatter(at, price, marker='s', s=46, facecolors='none', edgecolors=GREY, zorder=4)
                    source_ax.annotate('Ch.' + field.upper(), (at, price), xytext=(6, -24 if field == 'c' else 20),
                                       textcoords='offset points', fontsize=8, color=GREY)
        source_ax.axvline(order, color=GREEN, lw=.8, ls='--')
        source_low, source_high = source.low.min(), source.high.max()
        source_margin = (source_high - source_low) * .18
        source_ax.set_ylim(source_low - source_margin, source_high + source_margin)
        source_ax.set_title(f'{short.upper()}元足｜実線ローソクの高安がA/B/C。点線は入口で固定した直線の遡及投影。', loc='left', fontsize=11)
        source_ax.legend(loc='upper left', fontsize=8)
        # Do not draw a fabricated continuous price segment across a missing M1.
        price = path.close.copy(); price.loc[path.t.diff().ne(60)] = np.nan
        ax.plot(x, price, color='#364b53', lw=.95, label='M1終値（Bid参考）')
        ax.fill_between(x, path.low, path.high, color='#87969c', alpha=.16, linewidth=0)
        for row in channel.itertuples(): ax.plot(x, line_value(row, x), color=color, lw=.9, ls='--', alpha=.40)
        before, after = x.le(order), x.ge(order)
        values = line_value(focus, x)
        ax.plot(x.loc[before], values[before], color=color, ls=':', lw=1.3)
        ax.plot(x.loc[after], values[after], color=color, lw=2, label=f'{short.upper()}注目線：{focus.line_kind}')
        ax.plot([start, peak], [t.wave1_start_price, t.wave1_peak_price], color=BLUE, lw=2.6, label='①（発注時に記録された元点）')
        ax.scatter([start, peak], [t.wave1_start_price, t.wave1_peak_price], color=BLUE, s=30)
        for level, label, col in [(actual.entry_price, '約定入口', GREY), (actual.initial_sl, '初期SL（-1R）', RED), (t.target_price, '固定TP（+1R）', GREEN)]:
            ax.hlines(level, fill, terminal, color=col, lw=1.1, ls='--', label=label)
        ax.axvline(fill, color=GREEN, lw=1, ls=':')
        ax.axvspan(terminal, terminal + pd.Timedelta(minutes=1), color=RED if t.status == 'CONFIRMED_LOSS' else GREEN, alpha=.16)
        ax.set_xlim(path.t.iloc[0] / 86400, (terminal + pd.Timedelta(minutes=1)).timestamp() / 86400)
        # Crop very steep retrospective projections to the observed price path;
        # off-screen lines are not made to look like nearby resistance.
        prices = [path.low.min(), path.high.max(), actual.initial_sl, t.target_price, t.wave1_start_price, t.wave1_peak_price]
        lo, hi = min(prices), max(prices); margin = (hi - lo) * .09
        ax.set_ylim(lo - margin, hi + margin)
        ax.set_title('M1実行側｜色の太線は発注後の固定線。右端の帯はTP/SL到達を含む1分足（足内順序は不明）。', loc='left', fontsize=11)
        ax.legend(loc='upper center', bbox_to_anchor=(.5, -.15), fontsize=8, ncol=3, frameon=False)
        for pane in axes:
            pane.grid(alpha=.17); pane.xaxis.set_major_formatter(mdates.DateFormatter('%m/%d\n%H:%M'))
            pane.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=3, maxticks=9))
        title_outcome = '+1R TP' if t.status == 'CONFIRMED_WIN' else '-1R SL'
        fig.suptitle(f'{no:02d}｜{short.upper()} {role}｜{t.direction}｜{title_outcome}\n{t.order_at} / XAUUSD+ / 同条件・同勝敗の2023〜24年の先頭例', fontsize=13)
        fields = [f'注目線 {focus.line_kind}｜入口から {focus.distance_r:+.3f}R｜元点Bと①：{focus.lineage}',
                  f'A {focus.a_at} @ {focus.a_price:.3f} / B {focus.b_at} @ {focus.b_price:.3f}',
                  f'この線が利用可能になった時刻 {focus.line_available_at}（A/Bは足の開始時刻）']
        if channel_source is not None:
            fields.append(f'灰色のCh元点：A {channel_source.a_at} @ {channel_source.a_price:.3f} / B {channel_source.b_at} @ {channel_source.b_price:.3f} / C {channel_source.c_at} @ {float(channel_source.c_price):.3f}')
        fields.extend(['採用規則：同特徴×H1/H4×TP/SLごとに日時の早い1件、重複除外。好都合な形を目視選別していない。',
                       '保存OHLCによる仮想1:1。部分利確・建値移動・逆①決済なし。MT5の実取引損益や足内の反発因果は示さない。'])
        fig.text(.065, .035, '\n'.join(fields), fontsize=9, va='bottom', linespacing=1.5)
        file = f'{no:02d}_{short}_{flag}_{"TP" if t.status == "CONFIRMED_WIN" else "SL"}.png'
        fig.savefig(folder / file, dpi=140); plt.close(fig)
        records.append(dict(case=no, sample_id=t.sample_id, source_tf=tf, feature=flag, status=t.status,
                            line_id=focus.line_id, line_kind=focus.line_kind, order_at=t.order_at,
                            source_a_at=focus.a_at, source_b_at=focus.b_at, source_c_at=focus.c_at,
                            line_known_at=focus.line_available_at, file=file, selection='earliest_2023_2024_in_tf_feature_outcome_cell_no_duplicate'))
    pd.DataFrame(records).to_csv(folder / 'index.csv', index=False)
    cards = '\n'.join(f'<article><h2>{r["case"]:02d} {html.escape(r["source_tf"])} / {html.escape(r["feature"])} / {r["status"]}</h2><p>{html.escape(r["order_at"])} | {html.escape(r["line_kind"])}</p><a href="{r["file"]}"><img src="{r["file"]}" loading="lazy"></a></article>' for r in records)
    (folder / 'index.html').write_text('<!doctype html><meta charset="utf-8"><title>H1/H4 元点と①・固定1:1</title><style>body{font:16px sans-serif;background:#edf1f3;color:#19313e;margin:25px}article{background:white;margin:25px 0;padding:16px}img{width:100%;height:auto}h2{font-size:18px}</style><h1>H1/H4の元点と①・固定1:1</h1><p>8例は形を説明する対照例です。集計全体の勝率を代表するサンプルではありません。上段は元のH1/H4足、下段はM1。点線を過去へ延ばしても、その時点で線が確定していたとは限りません。</p>' + cards, encoding='utf-8')
    return records


def main():
    explanation(); overview(); records = real_cases()
    (OUT / 'render_audit.json').write_text(json.dumps({'status': 'GENERATED_PENDING_VISUAL_REVIEW', 'case_n': len(records),
        'source_arm': 'native_sensitivity', 'illustrative_cases_not_inference': True,
        'mt5_screenshots': False, 'ea_or_tester_started': False}, indent=2) + '\n', encoding='utf-8')
    print(f'Rendered definition, summary and {len(records)} paired-source cases.')


if __name__ == '__main__': main()
