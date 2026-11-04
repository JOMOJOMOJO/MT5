"""Read HTF reference candles from an already running matching terminal only.

No orders, settings, tester, login or EA commands. Raw times are arithmetic
source-clock labels until checked against saved bars, not claimed UTC truth.
"""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import subprocess
import pandas as pd
import MetaTrader5 as mt5

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/native_reference'
TERMINAL=Path(r'C:\Program Files\XMTrading MT5\terminal64.exe')
DATA=Path(r'C:\Users\windows\AppData\Roaming\MetaQuotes\Terminal\2FA8A7E69CED7DC259B1AD86A247F675')
PERIODS={'archive_2020_v180B':('2019-10-01','2021-01-01'),
    'archive_2023_2024_v180B':('2022-10-01','2025-01-01'),
    'current_2025_v192':('2024-10-01','2025-04-01')}


def main():
    running=subprocess.check_output(['powershell','-NoProfile','-Command',
        '(Get-Process -Name terminal64 -ErrorAction SilentlyContinue).Path'],text=True).splitlines()
    assert str(TERMINAL).casefold() in [x.strip().casefold() for x in running], 'Do not start a terminal'
    assert mt5.initialize(path=str(TERMINAL),timeout=5000), str(mt5.last_error())
    try:
        info=mt5.terminal_info();assert info and Path(info.data_path)==DATA
        assert mt5.symbol_info('XAUUSD+') is not None
        OUT.mkdir(parents=True,exist_ok=True)
        records=[]
        for cohort,(first,end) in PERIODS.items():
            start=datetime.fromisoformat(first).replace(tzinfo=timezone.utc)
            finish=datetime.fromisoformat(end).replace(tzinfo=timezone.utc)
            for tf,code,seconds in [('PERIOD_H1',mt5.TIMEFRAME_H1,3600),('PERIOD_H4',mt5.TIMEFRAME_H4,14400)]:
                rates=mt5.copy_rates_range('XAUUSD+',code,start,finish)
                record={'cohort':cohort,'tf':tf,'query_raw_start':first,'query_raw_end':end,
                    'raw_times_not_verified_utc':True}
                if rates is None or len(rates)==0:
                    record.update(status='UNAVAILABLE',error=str(mt5.last_error()));records.append(record);continue
                f=pd.DataFrame(rates);f=f.loc[f.time+seconds<=int(finish.timestamp())].copy()
                f['bar_time']=pd.to_datetime(f.time,unit='s').dt.strftime('%Y.%m.%d %H:%M:%S')
                f['closed_at']=pd.to_datetime(f.time+seconds,unit='s').dt.strftime('%Y.%m.%d %H:%M:%S')
                path=OUT/(cohort+'_'+tf+'.csv');f.to_csv(path,index=False,encoding='utf-8')
                record.update(status='READ',rows=len(f),first=str(f.bar_time.iloc[0]),last=str(f.bar_time.iloc[-1]),
                    file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                records.append(record)
        # Same-source clock/price crosscheck, before trusting any H4 comparison.
        rates=mt5.copy_rates_range('XAUUSD+',mt5.TIMEFRAME_M1,
            datetime(2025,1,2,tzinfo=timezone.utc),datetime(2025,1,3,tzinfo=timezone.utc))
        if rates is not None and len(rates):
            f=pd.DataFrame(rates);path=OUT/'clock_probe_m1_20250102.csv'
            f.to_csv(path,index=False,encoding='utf-8')
            records.append({'tf':'PERIOD_M1','cohort':'clock_probe','status':'READ','rows':len(f),
                'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
        result={'mode':'READ_EXISTING_MATCHING_TERMINAL_ONLY','terminal_data_path':str(DATA),
            'terminal_started_by_script':False,'ea_or_tester_started':False,'orders_or_settings_changed':False,
            'symbol':'XAUUSD+','records':records,'availability':'Current native history is reference only; historical known_at must be derived conservatively from saved M1; revisions possible.'}
        (OUT/'manifest.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({'records':[{k:r[k] for k in ['cohort','tf','status','rows'] if k in r} for r in records]}))
    finally:
        mt5.shutdown()


if __name__=='__main__':main()
