"""Follow up two surfaced entry features at the same fixed 1R reward, no fitted cutoff."""
import numpy as np
import pandas as pd

from net_expectancy import DEST, week_interval


def main():
    positions = pd.read_csv(DEST / 'entry_positions.csv')
    paths = pd.read_csv(DEST / 'rr_paths.csv')
    fixed = paths.loc[paths.target.eq('R1')]
    df = positions.merge(fixed, on=['window', 'setup_id'], how='outer', validate='one_to_one', indicator=True)
    assert len(df) == 535 and df._merge.eq('both').all() and np.allclose(df.net_r, df.original_r)
    df['h4_toward'] = np.where(df.h4_channel.eq('outside_against_trade'), 'yes', 'no')
    assert df.h4_channel.isin(['outside_against_trade', 'inside', 'beyond_in_trade_direction']).all()
    df['choppy_w1'] = df.wave1_backtrack.map({'ge1': 'yes', '0.5-1': 'no', 'lt0.5': 'no',
                                              'unavailable': 'unavailable'})
    assert df.choppy_w1.notna().all()
    df['quarter'] = pd.to_datetime(df.entry_msc, unit='ms').dt.to_period('Q').astype(str)
    results = []
    for feature in ['h4_toward', 'choppy_w1']:
        for split in ['window', 'quarter']:
            for (period, condition), g in df.groupby([split, feature]):
                for rule, r in [('current_native', g.original_r), ('fixed_1R_quote', g.proxy_r)]:
                    ci_low, ci_high = week_interval(g, r)
                    pay = r[r>0].mean()
                    loss = -r[r<0].mean()
                    results.append(dict(period=period, feature=feature, flag=condition, exit=rule, n=len(g),
                                        wins=int(r.gt(0).sum()), win_rate=r.gt(0).mean(),
                                        strict_1r_hits=int(g.strict_hit.sum()), mean_win=pay, mean_loss_abs=loss,
                                        p_break_even=loss/(pay+loss), mean_r=r.mean(), sum_r=r.sum(),
                                        week_ci_low=ci_low, week_ci_high=ci_high))
    result = pd.DataFrame(results)
    result.to_csv(DEST / 'same_entry_fixed_1r.csv', index=False)
    print(result.loc[result.period.str.startswith('year') & result.flag.eq('yes'),
                     ['period', 'feature', 'exit', 'n', 'wins', 'strict_1r_hits', 'win_rate', 'mean_r', 'week_ci_low', 'week_ci_high']].round(4))


if __name__ == '__main__':
    main()
