# Exercise the MQL range selector with stubbed terminal state, without starting MT5.
$ErrorActionPreference = 'Stop'
$path = Join-Path $PSScriptRoot '../../../mql/Experts/Wave33Current.mq5'
$source = Get-Content -LiteralPath $path -Raw -Encoding UTF8
$body = [regex]::Match($source, '(?ms)^void TickPositionRange\(.*?^  \}').Value
if (!$body) { throw 'Missing selector' }
$body = $body.Replace('int &','ref int ')
$chop = Get-Content (Join-Path $PSScriptRoot '../../../mql/Include/Wave33Visual/Chop.mqh') -Raw -Encoding UTF8
$search = [regex]::Match($chop, '(?s)int begin=0,upper=ArraySize\(published\);.*?peak_time\)break;').Value
$order = [regex]::Match($chop, 'if\(n>0 && e.pivot.time<.*?m_time_sorted=false;').Value
if (!$search -or !$order) { throw 'Missing pivot search or order check' }
Add-Type -TypeDefinition @"
public class RangeCheck {
    struct Record { public ulong position_id; }
    Record[] g_records;
    int g_last_fill_record, total;
    ulong live, ticket;
    const int POSITION_IDENTIFIER=0;
    int ArraySize(Record[] records) { return records.Length; }
    int PositionsTotal() { return total; }
    ulong PositionGetTicket(int index) { return ticket; }
    ulong PositionGetInteger(int field) { return live; }
    $body
    struct Pivot { public int time; }
    struct Setup { public int wave1_start_time, wave1_peak_time; }
    struct Event { public Pivot pivot; }
    int ArraySize(Pivot[] values) { return values.Length; }
    public int CheckPivots() {
        int cases=0;
        foreach (int size in new int[]{0,1,2,30,10000})
        foreach (bool shuffle in new bool[]{false,true}) {
            Pivot[] m_pivots=new Pivot[size];
            bool m_time_sorted=true;
            for(int n=0;n<size;n++) {
                Event e=new Event();
                e.pivot.time=shuffle && n==size/2 ? -1 : n/2;
                $order
                m_pivots[n]=e.pivot;
            }
            if(shuffle && size>=2 && m_time_sorted) throw new System.Exception("Missed disorder");
            Pivot[] published=m_pivots;
            bool time_sorted=m_time_sorted;
            foreach(int start in new int[]{-2,-1,0,1,3,8,4998,5000})
            foreach(int width in new int[]{1,2,4,10000}) {
                Setup s=new Setup();
                s.wave1_start_time=start; s.wave1_peak_time=start+width;
                var actual=new System.Collections.Generic.List<int>();
                $search
                    if(published[i].time>start && published[i].time<start+width) actual.Add(i);
                }
                int offset=0;
                for(int j=0;j<size;j++) if(published[j].time>start && published[j].time<start+width)
                    if(actual[offset++]!=j) throw new System.Exception("Changed pivot selection");
                if(offset!=actual.Count) throw new System.Exception("Extra pivot");
                cases++;
            }
        }
        return cases;
    }
    public int Run() {
        int cases=0;
        foreach (int n in new int[] {0,1,9,10000}) {
            g_records=new Record[n];
            for(int i=0;i<n;i++) if(i%3!=1) g_records[i].position_id=(ulong)i+1;
            foreach (int hint in new int[] {-1,0,1,n/2,n-1,n})
            foreach (int positions in new int[] {0,1,2})
            foreach (ulong id in new ulong[] {0,1,2,3,(ulong)n,123456})
            foreach (ulong available in new ulong[] {0,1}) {
                g_last_fill_record=hint; total=positions; live=id; ticket=available;
                int first=-1,limit=-1;
                TickPositionRange(ref first,ref limit);
                bool match=positions==1 && available!=0 && id!=0 && hint>=0 &&
                           hint<n && g_records[hint].position_id==id;
                if (first!=(match?hint:0) || limit!=(positions==0?0:match?hint+1:n))
                    throw new System.Exception("Bad fallback or bounds");
                for(int j=0;j<n;j++) {
                    ulong key=g_records[j].position_id;
                    bool owned=positions>0 && key!=0 && (key==id || (positions>1 && key==3));
                    if(owned && (j<first || j>=limit)) throw new System.Exception("Missed position");
                }
                cases++;
            }
        }
        return cases;
    }
}
"@
$cases = (New-Object RangeCheck).Run()
Write-Output "PASS $cases simulated range cases"
$pivots = (New-Object RangeCheck).CheckPivots()
Write-Output "PASS $pivots pivot window comparisons"
