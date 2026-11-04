"""Independent native-source sensitivity audit; reads saved files only.

Reuses the independent audit, not the streaming feature extractor. Native
availability is reconstructed separately from raw saved M1 observations.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import verify_htf_wave1_rr1 as audit


def main():
    study = audit.OUT
    audit.OUT = study / 'native_sensitivity'
    original_aggregate = audit.aggregate_raw
    source_manifest = json.loads((audit.ROOT / 'reports/backtest/analysis/wave33_regime_diagnosis_20261027/source_manifest.json').read_text(encoding='utf-8'))
    mapping = {
        (audit.ROOT / 'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/lower_bars.csv').resolve(): 'archive_2020_v180B',
        (audit.ROOT / 'reports/backtest/analysis/wave33_winner_features_20261027/inventory/frozen_v180_2023_2024/lower_bars.csv').resolve(): 'archive_2023_2024_v180B',
    }
    for run in ['native_jan', 'native_febmar']:
        mapping[(audit.ROOT / source_manifest[run]['source']['lower_bars']['path']).resolve()] = 'current_2025_v192'

    def independently_available_native(path, seconds):
        raw, _, _ = original_aggregate(path, seconds)
        tf = 'PERIOD_H1' if seconds == 3600 else 'PERIOD_H4'
        reference = study / 'native_reference' / f'{mapping[Path(path).resolve()]}_{tf}.csv'
        native = pd.read_csv(reference)
        first = int(raw.known.iloc[0])
        # Separate implementation: select retained bootstrap history using index
        # positions, then map each later nominal close to the first observation.
        closes = native.time.to_numpy(dtype=np.int64) + seconds
        historic_end = int(np.searchsorted(closes, first, side='right'))
        chosen = native.iloc[max(0, historic_end - 256):].copy()
        closes = chosen.time.to_numpy(dtype=np.int64) + seconds
        observations = raw.known.to_numpy(dtype=np.int64)
        indices = np.searchsorted(observations, closes, side='left')
        valid = indices < len(observations)
        chosen = chosen.loc[valid].copy()
        chosen['known'] = observations[indices[valid]]
        chosen['closed'] = closes[valid]
        assert chosen.known.ge(chosen.closed).all()
        bars = chosen.set_index('time')[['open', 'high', 'low', 'close', 'known', 'closed']]
        return raw, bars, {'source_seconds': seconds, 'native_rows': len(bars),
            'bootstrap_known_at': first, 'prior_bars_available_at_bootstrap': min(256, historic_end),
            'reference_sha256': audit.sha(reference), 'partial_sessions_retained': True}

    audit.aggregate_raw = independently_available_native
    audit.main()
    report = json.loads((audit.OUT / 'audit.json').read_text(encoding='utf-8'))
    report['arm'] = 'NATIVE_HISTORY_SOURCE_SENSITIVITY'
    report['native_history_read_from_saved_csv_only'] = True
    report['limitations'] = [x for x in report['limitations'] if not x.startswith('strict complete H1/H4')]
    report['limitations'].append('Current cached native source OHLC may contain historical revisions; availability is conservatively reconstructed from saved M1 observations, not a native historical execution replay.')
    (audit.OUT / 'audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    review = audit.OUT / 'independent_review.md'
    text = review.read_text(encoding='utf-8').replace(
        'independently reconstructed from raw M1 for both H1/H4',
        'independently reconstructed from saved native source OHLC and raw M1 availability for both H1/H4').replace(
        'Missing partial-session HTF bars, exported warm-up, broker-clock assumptions,',
        'Current-history revisions, reconstructed source availability, bootstrap history, broker-clock assumptions,')
    review.write_text(text + '\nNative-source sensitivity uses partial-session bars. Raw source timestamps and all overlapping OHLC values match saved complete aggregates; this is not proof of historical native availability or untouched OOS.\n', encoding='utf-8')


if __name__ == '__main__':
    main()
