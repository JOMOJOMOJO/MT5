# Exercise the BothOneR OnTick branch with stubbed terminal readers. No MT5 launch.
$ErrorActionPreference='Stop'
$mql=Join-Path $PSScriptRoot '../../../mql'
$src=Get-Content "$mql/Experts/Wave33Current.mq5" -Raw -Encoding UTF8
$htf=Get-Content "$mql/Include/Wave33Visual/HTFHumanObserver.mqh" -Raw -Encoding UTF8
$ctx=Get-Content "$mql/Include/Wave33Visual/PriorContext.mqh" -Raw -Encoding UTF8
$eval=[regex]::Match($ctx,'(?ms)^bool W33PriorContextEvaluate\(.*?^  \}').Value
$key=[regex]::Match($ctx,'(?ms)^   bool SameObservation\(.*?^     \}').Value
$fields=[regex]::Matches($eval,'\bs\.(\w+)') | ForEach-Object {$_.Groups[1].Value} | Sort-Object -Unique
if (!$fields -or !$key) {throw 'Missing observer'}
foreach ($field in $fields) {
    if (!$key.Contains("m_cached_setup.$field==s.$field")) {throw "Missing context field $field"}
}
if ([regex]::Matches($ctx,'m_cached=false;').Count -ne 3) {throw 'Cache must reset on open, source bar and pivot'}
$current=[regex]::Match($htf,'(?ms)^   bool CurrentAt\(.*?^     \}').Value.Replace('const datetime','long').Replace(') const',')').Replace('(ENUM_TIMEFRAMES)','')
$ready=[regex]::Match($src,'(?ms)^bool BothSourcesCurrent\(.*?^  \}').Value.Replace('const datetime','long').Replace('g_htf.CurrentAt','CurrentAt')
$tick=[regex]::Match($src,'(?ms)^   datetime now=TimeCurrent\(\);\s+bool poll=true;.*?ReconcileRewardRatio\(first,limit\);').Value
if (!$current -or !$ready -or !$tick) {throw 'Missing gate'}
$tick=($tick -replace '(?m)^#(ifdef W33_BOTH_ONE_R|endif)\s*','').Replace('static datetime processed_minute=-1;','').Replace('datetime now','long now').Replace('TickPositionRange(first,limit)','TickPositionRange(out first,out limit)').Replace('g_htf.Update','Update').Replace('SymbolInfoTick(_Symbol,cohortTick)','SymbolInfoTick(out cohortTick)').Replace('g_rr_observer.Tick','Audit')
Add-Type -TypeDefinition @"
public class MinuteGate {
    long processed_minute=-1,clock,g_tick_order,orders,checks,exits,rebases,probes,reads,audits;
    bool m_enabled=true,m_dirty=false,m_chart_breaks=true,g_h1_wait_source_ready=true;
    bool InpFixedEntryRRAudit,InpShowInfoPanel=false,InpReadableLabels=false,InpH1BreakoutWait=false,InpCloseBeforeWeekend=false;
    long g_h1_wait_source_open,m_chart_seen_open;
    long[] g_lastOpen=new long[4],m_open_seen=new long[2];
    int[] g_frames={3600,900,300,60},m_tf={3600,14400};
    bool[] m_primed={true,true};
    int _Period=60,fail=-1,positions;
    int PeriodSeconds(int period){return period;}
    long TimeCurrent(){return clock;}
    long Open(int period){return clock/period*period;}
    int PositionsTotal(){return positions;}
    void TickPositionRange(out int first,out int limit){first=0;limit=positions;}
    struct MqlTick {}
    bool SymbolInfoTick(out MqlTick t){t=new MqlTick();return true;}
    void Audit(MqlTick t){audits++;}
    void ProcessH1Waits(){throw new System.Exception("wait");}
    void DayTradeReconcile(int a,int b){checks++;}
    void ManageDayTradeTimeExits(int a,int b){exits++;}
    void ReconcileRewardRatio(int a,int b){rebases++;}
    void UpdateH1WaitSource(){g_h1_wait_source_ready=fail!=4;g_h1_wait_source_open=Open(3600);}
    void Update(long now){
        m_chart_seen_open=fail==5?0:Open(60);
        for(int i=0;i<2;i++){m_open_seen[i]=Open(m_tf[i]);m_primed[i]=fail!=6+i;}
    }
    void FeedClosed(){
        probes++;
        for(int i=0;i<4;i++)if(fail!=i && g_lastOpen[i]!=Open(g_frames[i])){reads++;g_lastOpen[i]=Open(g_frames[i]);}
    }
    $current
    $ready
    void Step(){
        $tick
    }
    public string Run(){
        long expected=0,expectedAudit=0;
        long[] last=new long[4];
        for(int minute=0;minute<4320;minute++){
            long start=172800+minute*60+(minute>=1500?172800:0);
            for(int k=0;k<100;k++){
                clock=start+k*59/100;
                positions=(minute%8==0 && k>=20 && k<65)?1:0;
                InpFixedEntryRRAudit=minute%31==0;
                // At each hourly boundary even the H1/M15/M5 feeds are due.
                fail=k==0 && minute%60==0?(minute/60)%8:-1;
                if(positions>0)orders++;
                if(InpFixedEntryRRAudit)expectedAudit++;
                for(int i=0;i<4;i++)if(fail!=i && last[i]!=Open(g_frames[i])){expected++;last[i]=Open(g_frames[i]);}
                Step();
                if(reads!=expected || audits!=expectedAudit || orders!=checks || orders!=exits || orders!=rebases ||
                   (fail<0 && !BothSourcesCurrent(clock)))throw new System.Exception("Tick mismatch at "+clock);
            }
        }
        if(g_tick_order!=432000 || probes!=4320+72)throw new System.Exception("Poll count "+probes);
        return "PASS simulated ticks="+g_tick_order+" source polls="+probes+" frame updates="+reads+" position checks="+checks+" audit ticks="+audits;
    }
}
"@
(New-Object MinuteGate).Run()
Write-Output "PASS cache key covers $($fields.Count) input fields and three invalidation sites (static)"
