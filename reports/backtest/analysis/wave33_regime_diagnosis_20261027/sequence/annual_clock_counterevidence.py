"""All fixed weekday and six-hour cells in separately inventoried 2020 runs."""
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd

repo=Path.cwd();out=Path(__file__).resolve().parent
sources=[
 ('v170',repo/'reports/backtest/runs/wave33_v170_2020/analysis/trades.csv','arm'),
 ('v180',repo/'reports/backtest/runs/wave33_v180_2020/analysis/trades.csv','arm'),
 ('v185scale',repo/'reports/backtest/runs/wave33_v185_2020/20261026_100045_50909ab6/analysis/positions.csv','run'),
 ('v185prior',repo/'reports/backtest/runs/wave33_v185_prior_2020/20261026_164002_b8936809/analysis/positions.csv','run'),
]
records=[];hashes={}
for label,path,groupkey in sources:
    data=pd.read_csv(path)
    hashes[str(path.relative_to(repo))]=hashlib.sha256(path.read_bytes()).hexdigest()
    data['entry_ts']=pd.to_datetime(data.entry_at.str.replace('.','-',regex=False))
    assert (data.entry_ts.dt.year==2020).all()
    data['month']=data.entry_ts.dt.strftime('%Y-%m')
    data['weekday']=data.entry_ts.dt.day_name()
    data['source_hour_6h']=data.entry_ts.dt.hour.apply(lambda h:f'{h//6*6:02d}-{h//6*6+6:02d}')
    for arm,original in data.groupby(groupkey):
        for month in ['ALL']+[f'2020-{m:02d}' for m in range(1,13)]:
            for side in ['ALL','LONG','SHORT']:
                sub=original
                if month!='ALL':sub=sub[sub.month==month]
                if side!='ALL':sub=sub[sub.direction==side]
                for feature,levels in [('weekday',['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']),('source_hour_6h',['00-06','06-12','12-18','18-24'])]:
                    for level in levels:
                        s=sub[sub[feature]==level]
                        r=s.net_r.to_numpy()
                        records.append(dict(source=label,arm=arm,year=2020,symbol='XAUUSD+',
                                            timeframes='M15xM5' if arm=='A' or '_a_' in arm else 'M5xM1',
                                            month=month,direction=side,feature=feature,level=level,n=len(s),
                                            wins=sum(r>0),losses=sum(r<0),sum_r=sum(r),mean_r=r.mean() if len(r) else np.nan,
                                            net_cash=s.net_cash.sum(),comparison_scope='DIFFERENT_YEAR_VERSION_EXITS_GENERATEDTICKS_SUPPLEMENTARY_ONLY'))
pd.DataFrame(records).to_csv(out/'annual_clock_cells.csv',index=False,encoding='utf-8-sig')
(out/'annual_clock_audit.json').write_text(json.dumps(dict(status='PASS',all_cells=len(records),source_hashes=hashes,
                                                        no_pooling=True,no_native_runs=True,
                                                        caution='sameunderlying2020year andduplicatedbaseline; notindependentconfirmations'),indent=2),encoding='utf-8')
print(json.dumps(dict(status='PASS',cells=len(records))))
