#ifndef W33_STRUCTURE_ENTRY_COMPARISON
#ifdef W33_EMA_RUNNER
#ifdef W33_EMA_SHORT_ONLY
#define W33_CURRENT_VERSION "2.09"
#else
#define W33_CURRENT_VERSION "2.08"
#endif
#else
#ifdef W33_BOTH_ONE_R
#ifdef W33_MATURITY_1R
#define W33_CURRENT_VERSION "2.11"
#else
#define W33_CURRENT_VERSION "2.10"
#endif
#else
#property strict
#property version "2.07"
#property description "Confirmed structural W1 and lower reversal. At least 1R to W1, full-position 1R TP, original SL, 24h. Tester orders only."
#define W33_CURRENT_VERSION "2.07"
#endif
#endif
#else
#define W33_CURRENT_VERSION "2.06"
#endif
#include "../Include/Wave33Visual/OppositeConflictEngine.mqh"
#include "../Include/Wave33Visual/ChopDisplay.mqh"
#include "../Include/Wave33Visual/Ledger.mqh"
#include "../Include/Wave33Visual/Room.mqh"
#include "../Include/Wave33Visual/BarOrder.mqh"
#include "../Include/Wave33Visual/OppositeExit.mqh"
#include "../Include/Wave33Visual/TesterRun.mqh"
#include "../Include/Wave33Visual/Wave1Target.mqh"
#include "../Include/Wave33Visual/Chop.mqh"
#include "../Include/Wave33Visual/PriorContext.mqh"
#include "../Include/Wave33Visual/ScaleOut.mqh"
#include "../Include/Wave33Visual/DayTrade.mqh"
#include "../Include/Wave33Visual/DayTradePartial.mqh"
#include "../Include/Wave33Visual/H1EfficiencyTests.mqh"
#include "../Include/Wave33Visual/HTFHumanObserver.mqh"
#include "../Include/Wave33Visual/HTFSnapshotTimingTests.mqh"
#include "../Include/Wave33Visual/HTFChannelSelectionTests.mqh"
#include "../Include/Wave33Visual/HTFBreakoutPolicyTests.mqh"
#include "../Include/Wave33Visual/HTFStructureCoreTests.mqh"
#include "../Include/Wave33Visual/HTFHumanCoreTests.mqh"

#include "../Include/Wave33Visual/H1BreakoutWaitTests.mqh"
#include "../Include/Wave33Visual/OppositeConflictTests.mqh"
#include "../Include/Wave33Visual/Wave1StructuralBreakTests.mqh"
#include "../Include/Wave33Visual/RewardRatioTests.mqh"
#include "../Include/Wave33Visual/Wave1CapTests.mqh"
#include "../Include/Wave33Visual/RelativeCostRiskTests.mqh"
#include "../Include/Wave33Visual/FixedEntryRRObserver.mqh"
#include "../Include/Wave33Visual/FixedEntryRRObserverTests.mqh"

enum W33Pattern {M15_M5=0,M5_M1=1};
enum W33ObstacleMode {DISPLAY_ONLY=0,SKIP_IF_BLOCKED=1,CAP_TP=2};
// Upper structure observation only; no entry/exit veto is introduced.
input bool InpHTFStructure=true;
input W33HTFSnapshotMoment InpHTFCaptureMoment=W33_HTF_W2_REVERSAL_CONFIRMED; // W2-only view: setting W1 is rejected, never backdated to its extreme.
input ENUM_TIMEFRAMES InpHTFContext1=PERIOD_H1;
input ENUM_TIMEFRAMES InpHTFContext2=PERIOD_H4;
input int InpHTFSwingLeft=2;
input int InpHTFSwingRight=2;
input int InpHTFHistoryBars=256;
input int InpHTFForwardChartBars=480;
input bool InpHTFDraw=true;
input bool InpHTFLabels=true; // Compact tooltips carry source/known times; avoid overlapping text.
input bool InpHTFSourceLinks=true; // Grey retrospective source connectors, not historical active lines.
input bool InpHTFKeepHistory=false; // Show current context lines; CSV retains every observation.
input double InpHTFTouchPoints=0.0;
input int InpHTFRetestBars=12;
input int InpHTFWaveSnapshotHistory=3;
input bool InpHTFVerifySourcePoints=true; // Check actual native source candles only at capture.
input bool InpHTFFocusView=true; // Exterior support and resistance plus channel; quality is explicit, no trade filter.
input bool InpHTFChannelPairs=true; // Focus adds both channel boundaries; false retains the v196 focus selection.
input bool InpHTFChartBreaks=true; // Closed chart crossings are provisional observations only.
input bool InpHTFBreakMarkers=true;
input int InpHTFBreakHistory=4; // Most recent marker groups, not a winner/loser selection.

input bool InpH1BreakoutWait=false; // Human geometry is observation-only. This version rejects true.
input int InpH1WaitMinutes=60; // Frozen experiment: maximum 60 elapsed minutes.
input W33Pattern InpPattern=M5_M1;
input bool InpSkipH1LowEfficiency=false; // Only changed policy: closed native H1 ER12 <= 0.25.
input W33TriggerMode InpTriggerMode=W33_PIVOT_BREAK;
input int InpSwingLeft=2;
input int InpSwingRight=2;
input double InpFibMin=0.382;
input double InpFibMax=0.618;
input bool InpRequireFibTouch=true;
input bool InpExtendWave1BeforeFib=true; // シグナル前・初回Fib38.2%到達前の高安更新で①終点を再追跡
input bool InpRejectDeepFib=false;
input bool InpRejectDeepFibClose=true; // 上位足の確定終値がFib61.8%より深ければ候補終了（ヒゲは許容）
input bool InpStrictWaveLifecycle=true; // 同じ第2波に属する転換だけを使い、初動を逃した候補を終了
#ifndef W33_STRUCTURE_ENTRY_COMPARISON
#ifdef W33_BOTH_ONE_R
input W33LowerRecognitionMode InpLowerRecognition=W33_NORMALIZED_OR_SIMPLE; // 2は山谷4点に加え、②後の最初の確定反応の終値突破も許可
#else
input W33LowerRecognitionMode InpLowerRecognition=W33_NORMALIZED_COUNTERTREND; // 下位足の転換に山2点・谷2点が必要。旧設定値2は1として動作
#endif
#ifdef W33_EMA_RUNNER
const bool InpFixedOneRWithWave1Room=true;
#else
input bool InpFixedOneRWithWave1Room=true; // ①頂点まで1R以上で発注・全量を固定1Rで利確
#endif
#else
const bool InpFixedOneRWithWave1Room=false;
#endif
input double InpMinWave1RoomR=0.25; // 固定1RモードOFF時の①終点までの最小余地（R）
input int InpTimeoutUpperBars=96;
input W33ObstacleMode InpObstacleMode=DISPLAY_ONLY;
input double InpRewardR=1.0; // 固定1RモードOFF時の基準TP倍率（R）
input bool InpReduceHighRelativeCostRisk=true; // spread/元SL比が境界より大きい場合だけrisk予算を縮小。
input double InpRelativeCostThreshold=0.0305; // 境界3.05%。等しい場合は縮小しない。
input double InpHighRelativeCostMultiplier=0.5; // 対象のrisk予算を半分。lot刻みは切り下げ。
input bool InpCapTPAtWave1=true; // 固定1RモードOFF時、基準TPを①手前で短縮
input bool InpExtendTPToWave1=false; // 現行版は延長なし。trueは起動拒否。
input bool InpScaleOut=false; // 現行版は全量決済。trueは起動拒否。
input double InpTPWave1BufferPoints=10.0; // ①手前の追加余裕（ポイント。実際はスプレッド・1ティック以上）
input double InpRiskPercent=1.0;
input double InpSLExtraPoints=10.0;
input bool InpEnableTesterOrders=true; // 過去データで売買する（MT5テスター内のみ）
input bool InpAllowTesterBatchRuns=true; // 全銘柄一括テストなど、最適化扱いのテスター実行を許可
input bool InpCancelConnectedOpposite=true; // ①終点から逆方向①候補が出たら、古い未発注候補を終了
input bool InpSkipBothConnectedWave1=true; // 両方が未発注なら、接続する逆①の古い側・新しい側を両方見送る（優先）。
input bool InpSkipBothConfirmedOpposite=true; // 両方向の①が確定・有効・未発注なら双方終了。同じ下位足の両方向更新後に判定。
input bool InpExitOnOppositeWave1=false; // 保有後に逆方向の青い①が確定したら、推定コスト込み損益がプラスの最初のティックで決済
input bool InpAuditOppositeExitTicks=false; // 決済待ち全ティックの監査CSV（検証用）
input ulong InpMagic=3325261106;
input uint InpDeviationPoints=20;
input bool InpDraw=true;
input bool InpShowInfoPanel=false; // 左下の小さな凡例を表示
input bool InpDiagnosticLabels=false; // 詳細なスイング・診断文字を表示
input bool InpShowSwingPaths=true; // 確定した山谷を破線で結ぶ
input bool InpReadableLabels=false; // ラベルを短くして間隔を空け、元の判断位置へ有限引出線を表示。
input bool InpKeepObjects=true;
input bool InpScreenshots=false;
input int InpScreenshotLimit=12;
#ifndef W33_STRUCTURE_ENTRY_COMPARISON
#ifdef W33_EMA_RUNNER
#ifdef W33_EMA_SHORT_ONLY
input string InpRunTag="wave33_ema_short_only";
#else
input string InpRunTag="wave33_ema_runner";
#endif
#else
#ifdef W33_BOTH_ONE_R
input string InpRunTag="wave33_both_one_r";
#else
input string InpRunTag="wave33_current_v207";
#endif
#endif
#endif
input bool InpChopDiagnostic=true; // 往復指標を記録。除外ON時はfalseでも必要な観測を継続する。
input bool InpSkipChoppyWave1=false; // true: ①内部の逆行合計/①値幅が0.5以上なら未発注シグナルを見送る。
input bool InpChopLabels=true; // Compact labels at knowledge availability, no panel.
input bool InpPriorContext=true; // 以前のM15/H1高安帯との位置関係を記録・描画。除外ON時は必ず観測する。
input bool InpSkipPriorLevelRetest=false; // true: ①終点が未突破の既知高安帯に重なり、最終TPが帯の先なら見送る。
input double InpPriorContextBandFraction=0.05; // 高安帯の片幅/固定①値幅（0.05なら上下各5%、全幅10%）。
// Manual important zones intentionally remain outside the automatic signal engine.
input string InpManualLevels=""; // Semicolon-separated prices, display from attach time only.

// Execution-adapter compatibility inputs; partial and step SL remain disabled in this RR comparison.
input double InpPartialAtR=1.0; // Inactive: full-position parameterized RR experiment.
input bool InpFixedEntryRRAudit=false; // 固定347入口の価格経路診断。注文・候補判定に使わない。
input string InpFixedEntryRRFile=""; // FILE_COMMONの凍結CSV。診断ON時に必須。
input bool InpStepSL=false; // 現行版は元SL固定。trueは起動拒否。
input double InpStepStartR=1.5;
input double InpStepSizeR=0.5;
input double InpStepLagR=0.5;
input double InpMaxHoldHours=24.0; // elapsed hours from FIRST actual fill; 0<hours<=24
input bool InpCloseBeforeWeekend=false;
input int InpWeekendBufferMinutes=5; // close before the final session preceding a >=24h scheduled gap

double EffectiveMinWave1RoomR() { return InpFixedOneRWithWave1Room ? 1.0 : InpMinWave1RoomR; }
double EffectiveRewardR() { return InpFixedOneRWithWave1Room ? 1.0 : InpRewardR; }
bool EffectiveCapTPAtWave1() { return !InpFixedOneRWithWave1Room && InpCapTPAtWave1; }

W33DayTradeConfig g_day_config;
int g_day_file=INVALID_HANDLE;
datetime g_session_cache_at=0;long g_weekend_end_msc=0;
CWave33ChopObserver g_chop;
CWave33PriorContext g_prior;
CWave33HTFHumanObserver g_htf;
CWave33ConflictEngine g_engine;
CWave33FixedEntryRRObserver g_rr_observer;
CWave33ChopDisplay g_display;
CWave33Ledger g_ledger;
ENUM_TIMEFRAMES g_upper,g_lower,g_frames[4];
datetime g_lastOpen[4];
bool g_ready=false;
string g_prefix,g_lastReason="",g_tag;
int g_shots=0;
int g_exit_tick_file=INVALID_HANDLE;
int g_scale_file=INVALID_HANDLE,g_deal_file=INVALID_HANDLE;
int g_cap_file=INVALID_HANDLE;
ulong g_seen_deals[];
int g_run_claim=INVALID_HANDLE;
bool g_effective_draw=false;
string g_input_hash="";
ulong g_knowledge_order=0,g_tick_order=0;
W33Setup g_last;
struct W33Execution
  {
   W33Setup setup;
#ifdef W33_MATURITY_1R
   W33MaturityObservation frozen_maturity;
#endif
   W33RelativeCostRiskResult relative_cost_plan;
   double relative_raw_lots,relative_volume,relative_one_lot_loss;
   W33H1WaitState h1_wait;
   bool h1_delayed_entry;
#ifdef W33_EMA_RUNNER
   bool runner,lock_due,lock_confirmed;
   double ema_now,ema_prior,runner_trigger,runner_stop;
   datetime ema_bar;
   long runner_retry_ms;
#endif
   double fixed_tp_confirmed;
   datetime fixed_tp_next_retry;
   string fixed_tp_wait_reason;
   bool cap_frozen;
   double cap_frozen_target,cap_frozen_peak,cap_buffer_points,cap_order_spread_points;
   datetime cap_peak_time,cap_peak_known_at;
   double cap_last_logged_target;
   bool cap_last_logged_crossed;
   ulong position_id;
   double initial_risk_money;
   double net_cash;
   double exit_volume;
   double filled_volume;
   bool pending;
   ulong fill_order_key;
   double entry_costs;
   W33OppositeExitState opposite;
   ulong close_order_ticket;
   uint close_request_id;
   double close_prior_exit_volume;
   W33DayTradeState day;
   W33DayTradePartialState half;
   bool half_unavailable;
   long day_first_fill_msc;
   bool day_sl_pending,day_close_pending;
   double day_sl_target,day_close_prior_exit;
   uint day_sl_request_id,day_close_request_id;
   ulong day_close_order;
   datetime day_sl_sent_at,day_next_retry;
   string day_close_reason,day_last_wait;
   W33ScaleOutState scale;
   W33ScaleOutPlan scale_plan;
   bool scale_fallback,scale_be_request_pending;
   ulong entry_order_ticket;
   double initial_sl_price,scale_be_target;
   datetime scale_next_close_at,scale_next_be_at,scale_be_sent_at;
   uint scale_be_request_id;
   string scale_last_wait,scale_last_be_reason;
  };
W33Execution g_records[];
// Append-only ledger. The fill callback is the sole writer of position_id
// and reuses the existing record on subsequent fills of the same position.
int g_last_fill_record=-1;
void TickPositionRange(int &first,int &limit)
  {
   first=0;
   limit=ArraySize(g_records);
   int total=PositionsTotal();
   if(total==0){limit=0;return;}
   // Unknown ownership, multiple positions, or a delayed deal callback:
   // retain the original scan. OwnedPosition still checks every selected row.
   if(total!=1 || g_last_fill_record<0 || g_last_fill_record>=limit)return;
   if(PositionGetTicket(0)==0)return;
   ulong id=(ulong)PositionGetInteger(POSITION_IDENTIFIER);
   if(id==0 || g_records[g_last_fill_record].position_id!=id)return;
   first=g_last_fill_record;
   limit=first+1;
  }
#include "../Include/Wave33Visual/DayTradePartialExecution.mqh"
#include "../Include/Wave33Visual/DayTradePartialStops.mqh"
#include "../Include/Wave33Visual/H1EfficiencyExecution.mqh"
#ifdef W33_EMA_RUNNER
#include "../Include/Wave33Visual/EmaRunner.mqh"
#endif
#include "../Include/Wave33Visual/CurrentCapExecution.mqh"
#include "../Include/Wave33Visual/CurrentCostObservation.mqh"
#include "../Include/Wave33Visual/RelativeCostRiskAudit.mqh"

bool TesterExecutionContext()
  {
   return W33TesterContextAllowed((bool)MQLInfoInteger(MQL_TESTER),(bool)MQLInfoInteger(MQL_OPTIMIZATION),InpAllowTesterBatchRuns);
  }
#ifndef W33_STRUCTURE_ENTRY_COMPARISON
bool CurrentStructuralWave1() { return true; }
W33LowerRecognitionMode CurrentLowerRecognition()
  {
#ifdef W33_BOTH_ONE_R
   return InpLowerRecognition;
#else
   return InpLowerRecognition==W33_NORMALIZED_OR_SIMPLE ? W33_NORMALIZED_COUNTERTREND : InpLowerRecognition;
#endif
  }
#endif
string RunInputHash()
  {
#ifdef W33_STRUCTURE_ENTRY_COMPARISON
   string value="2.06_STRUCTURE_ENTRY_COMPARISON|"+EnumToString(InpResearchArm)+"|"+(string)CurrentStructuralWave1()+"|"+EnumToString(InpPattern)+"|"+EnumToString(InpTriggerMode);
   value+="|ENTRY_CUTOFF|"+(string)(long)InpEntryCutoff;
#else
#ifdef W33_BOTH_ONE_R
   string value=W33_CURRENT_VERSION+"_BOTH_1R|SHORT_MAX_AGE="+(string)InpShortMaxAgeMinutes+"|"+EnumToString(InpPattern)+"|"+EnumToString(InpTriggerMode);
#ifdef W33_MATURITY_1R
   value+="|MATURITY_V1|"+EnumToString(InpMaturityArm);
#endif
#else
   string value="2.07_CURRENT|STRUCTURAL_W1|APEX_1R_ENTRY|"+(string)InpFixedOneRWithWave1Room+"|"+EnumToString(InpPattern)+"|"+EnumToString(InpTriggerMode);
#endif
#endif
   value+="|"+(string)InpSwingLeft+"|"+(string)InpSwingRight+"|"+DoubleToString(InpFibMin,16)+"|"+DoubleToString(InpFibMax,16);
   value+="|"+(string)InpRequireFibTouch+"|"+(string)InpExtendWave1BeforeFib+"|"+(string)InpRejectDeepFib+"|"+(string)InpRejectDeepFibClose;
   value+="|"+(string)InpStrictWaveLifecycle+"|"+EnumToString(CurrentLowerRecognition())+"|"+DoubleToString(EffectiveMinWave1RoomR(),16);
   value+="|"+(string)InpTimeoutUpperBars+"|"+EnumToString(InpObstacleMode)+"|"+DoubleToString(EffectiveRewardR(),16)+"|"+DoubleToString(InpRiskPercent,16);
   value+="|"+DoubleToString(InpSLExtraPoints,16)+"|"+(string)InpEnableTesterOrders+"|"+(string)InpAllowTesterBatchRuns;
   value+="|"+(string)InpCancelConnectedOpposite+"|"+(string)InpExtendTPToWave1+"|"+DoubleToString(InpTPWave1BufferPoints,16);
   value+="|"+(string)InpExitOnOppositeWave1+"|"+(string)InpAuditOppositeExitTicks+"|"+(string)InpMagic+"|"+(string)InpDeviationPoints;
   value+="|"+(string)InpDraw+"|"+(string)InpShowInfoPanel+"|"+(string)InpDiagnosticLabels+"|"+(string)InpShowSwingPaths;
   value+="|"+(string)InpKeepObjects+"|"+(string)InpScreenshots+"|"+(string)InpScreenshotLimit+"|"+InpManualLevels;
   value+="|"+(string)InpChopDiagnostic+"|"+(string)InpSkipChoppyWave1+"|"+(string)InpChopLabels+"|"+W33_CHOP_VERSION+"|0.5|UNAVAILABLE_ALLOW";
   value+="|"+(string)InpPriorContext+"|"+(string)InpSkipPriorLevelRetest+"|"+DoubleToString(InpPriorContextBandFraction,16)+"|"+W33_PRIOR_CONTEXT_VERSION+"|UNAVAILABLE_ALLOW";
   value+="|"+(string)InpSkipBothConnectedWave1+"|"+(string)InpReadableLabels;
   value+="|"+(string)InpScaleOut+"|EXACT_HALF_FIXED_INITIAL_R_V1|"+DoubleToString(InpPartialAtR,16);
   value+="|"+(string)InpStepSL+"|"+DoubleToString(InpStepStartR,16)+"|"+DoubleToString(InpStepSizeR,16)+"|"+DoubleToString(InpStepLagR,16);
   value+="|"+DoubleToString(InpMaxHoldHours,16)+"|"+(string)InpCloseBeforeWeekend+"|"+(string)InpWeekendBufferMinutes+"|FULL_FIXED_RR_ORIGINAL_SL_24H";
   value+="|"+(string)InpSkipH1LowEfficiency+"|NATIVE_H1_CLOSED_ER12_025_V1|NA_ALLOW|GAP_OBSERVED";
   value+="|HTF_OBSERVATION_V1|"+(string)InpHTFStructure+"|"+EnumToString(InpHTFContext1)+"|"+EnumToString(InpHTFContext2);
   value+="|"+(string)InpHTFSwingLeft+"|"+(string)InpHTFSwingRight+"|"+(string)InpHTFHistoryBars+"|"+(string)InpHTFForwardChartBars;
   value+="|"+(string)InpHTFDraw+"|"+(string)InpHTFLabels+"|"+(string)InpHTFSourceLinks+"|"+(string)InpHTFKeepHistory;
   value+="|"+DoubleToString(InpHTFTouchPoints,16)+"|"+(string)InpHTFRetestBars;
   value+="|HTF_BREAK_VIEW_V1|"+(string)InpHTFFocusView+"|"+(string)InpHTFChartBreaks+"|"+(string)InpHTFBreakMarkers+"|"+(string)InpHTFBreakHistory;
   value+="|WAVE1_FROZEN_STATIC_V1|"+(string)InpHTFWaveSnapshotHistory+"|"+(string)InpHTFVerifySourcePoints;
   value+="|WAVE_SNAPSHOT_MOMENT_V2|"+(string)InpHTFCaptureMoment;
   value+="|CHANNEL_PAIR_VIEW_V1|"+(string)InpHTFChannelPairs;
   value+="|"+W33_H1_BREAKOUT_WAIT_VERSION+"|"+(string)InpH1BreakoutWait+"|"+(string)InpH1WaitMinutes;
   value+="|CONFIRMED_OPPOSITE_W1_CONFLICT_V1|"+(string)InpSkipBothConfirmedOpposite;
   value+="|PARAMETERIZED_REWARD_R_V1|"+(string)InpFixedEntryRRAudit+"|"+InpFixedEntryRRFile;
   value+="|W1_CAP_ONLY_V1|"+(string)EffectiveCapTPAtWave1();
   value+="|RELATIVE_COST_RISK_V204|"+(string)InpReduceHighRelativeCostRisk+"|"+DoubleToString(InpRelativeCostThreshold,16)+"|"+DoubleToString(InpHighRelativeCostMultiplier,16);
#ifdef W33_EMA_RUNNER
   value+="|"+W33_CURRENT_VERSION+"_EMA_SHORT|"+(string)InpShortRunner+"|"+DoubleToString(InpLockR,12);
#endif
   return W33Hash(value);
  }

int RecordIndex(const string id)
  {
   for(int i=0;i<ArraySize(g_records);i++)if(g_records[i].setup.setup_id==id)return i;
   return -1;
  }
void MergeExecution(W33Setup &s)
  {
   int i=RecordIndex(s.setup_id);if(i<0)return;
   W33Setup saved=g_records[i].setup;
   s.entry_price=saved.entry_price;s.sl_price=saved.sl_price;s.tp_price=saved.tp_price;
   s.tp_rr_price=saved.tp_rr_price;s.tp_wave1_target_price=saved.tp_wave1_target_price;
   s.tp_wave1_buffer_points=saved.tp_wave1_buffer_points;s.tp_extended_to_wave1=saved.tp_extended_to_wave1;
   s.tp_adjustment_reason=saved.tp_adjustment_reason;
   s.risk_points=saved.risk_points;s.intended_rr=saved.intended_rr;
   s.order_sent_at=saved.order_sent_at;s.fill_at=saved.fill_at;
   if(!s.connected_opposite_cancelled && s.skip_reason!="OPPOSITE_CONFIRMED_W1_CONFLICT")s.entry_status=saved.entry_status;
   if(s.skip_reason=="")s.skip_reason=saved.skip_reason;s.exit_at=saved.exit_at;s.exit_reason=saved.exit_reason;
   s.realized_r=saved.realized_r;s.spread_points=saved.spread_points;
   s.nearest_obstacle_price=saved.nearest_obstacle_price;s.nearest_obstacle_tf=saved.nearest_obstacle_tf;
   s.nearest_obstacle_known_at=saved.nearest_obstacle_known_at;s.obstacle_distance_r=saved.obstacle_distance_r;
   s.nearest_obstacle_time=saved.nearest_obstacle_time;s.nearest_obstacle_source=saved.nearest_obstacle_source;
   s.nearest_obstacle_is_high=saved.nearest_obstacle_is_high;
   s.wave1_room_price=saved.wave1_room_price;s.wave1_room_r=saved.wave1_room_r;s.wave1_room_rejected=saved.wave1_room_rejected;
   s.h1_direction=saved.h1_direction;
   s.actual_rr=saved.actual_rr;s.candle_body_ratio=saved.candle_body_ratio;s.candle_body_atr=saved.candle_body_atr;
   s.exit_deal_reason=saved.exit_deal_reason;s.exit_price=saved.exit_price;
   s.opposite_exit_armed=saved.opposite_exit_armed;s.opposite_setup_id=saved.opposite_setup_id;
   s.opposite_wave_known_at=saved.opposite_wave_known_at;s.opposite_wave_peak_time=saved.opposite_wave_peak_time;s.opposite_wave_price=saved.opposite_wave_price;
   s.opposite_exit_requested_at=saved.opposite_exit_requested_at;s.opposite_exit_net_estimate=saved.opposite_exit_net_estimate;s.opposite_exit_cost_estimate=saved.opposite_exit_cost_estimate;
   s.execution_net_cash=saved.execution_net_cash;s.execution_initial_risk_money=saved.execution_initial_risk_money;
   s.execution_position_id=saved.execution_position_id;s.opposite_close_order_ticket=saved.opposite_close_order_ticket;
  }
double PriceRound(const double p,const int direction)
  {
   double tick=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);
   if(tick<=0)tick=_Point;
   double v=p/tick;
   return NormalizeDouble((direction>0?MathCeil(v-1e-9):MathFloor(v+1e-9))*tick,_Digits);
  }
void Publish(W33Event &e)
  {
   g_chop.Event(e); // Observe exactly this published prefix; the entry policy runs separately.
   g_prior.Event(e);
   g_ledger.Write(e);g_htf.WaveEvent(e);
   W33Event drawing=e;if(e.event_type=="SIGNAL")drawing.setup.entry_status="SIGNAL_RISK_REJECTED";
   g_display.Event(drawing);DayTradeHideTarget(e.setup); // ENTRY only at native ORDER/FILL, never while merely waiting.
   if(e.setup.setup_id!="")g_last=e.setup;
   if(e.reason_kind=="EXCLUSION")g_lastReason=e.reason;
  }
void Emit(W33Setup &s,const string event,const string kind,const string reason)
  {
   W33Event e;ZeroMemory(e);e.at=TimeCurrent();e.event_type=event;e.reason_kind=kind;e.reason=reason;e.setup=s;Publish(e);
  }
bool OwnedPosition(const int record,ulong &ticket)
  {
   ticket=0;
   if(record<0 || record>=ArraySize(g_records) || g_records[record].position_id==0)return false;
   for(int p=PositionsTotal()-1;p>=0;p--)
     {
      ulong candidate=PositionGetTicket(p);if(candidate==0)continue;
      if(PositionGetString(POSITION_SYMBOL)!=_Symbol || (ulong)PositionGetInteger(POSITION_MAGIC)!=InpMagic ||
         (ulong)PositionGetInteger(POSITION_IDENTIFIER)!=g_records[record].position_id)continue;
      long type=PositionGetInteger(POSITION_TYPE);
      if((type==POSITION_TYPE_BUY?1:-1)!=g_records[record].setup.direction)return false;
      ticket=candidate;return true;
     }
   return false;
  }
bool AcceptedDeal(const uint retcode)
  {return retcode==TRADE_RETCODE_DONE || retcode==TRADE_RETCODE_DONE_PARTIAL || retcode==TRADE_RETCODE_PLACED;}
void ArmOppositeExit(const W33Event &source,const ulong orderKey)
  {
   if(!InpExitOnOppositeWave1 || !InpEnableTesterOrders || !TesterExecutionContext() ||
      source.event_type!="WAVE1_PEAK_CONFIRMED")return;
   for(int i=0;i<ArraySize(g_records);i++)
     {
      ulong ticket;if(!OwnedPosition(i,ticket))continue;
      if(!W33ArmOppositeExit(g_records[i].opposite,g_records[i].setup.direction,g_records[i].setup.fill_at,g_records[i].fill_order_key,
                            source.setup.setup_id,source.setup.direction,source.at,orderKey))continue;
      W33Setup s=g_records[i].setup;s.opposite_exit_armed=true;s.opposite_setup_id=source.setup.setup_id;
      s.opposite_wave_known_at=source.at;s.opposite_wave_peak_time=source.setup.wave1_peak_time;s.opposite_wave_price=source.setup.wave1_peak_price;
      g_records[i].setup=s;
      Emit(s,"OPPOSITE_WAVE1_ARMED","OBSERVATION","source="+s.opposite_setup_id+" | first profitable executable quote after blue W1 confirmation");
     }
  }
void AuditOppositeTick(const int index,const ulong ticket,const MqlTick &tick,const double volume,
                       const double quoteProfit,const double swap,const double entryCostRate,const double net,const string status)
  {
   if(g_exit_tick_file==INVALID_HANDLE)return;
   FileWrite(g_exit_tick_file,g_records[index].setup.setup_id,W33Time(TimeCurrent()),(long)tick.time_msc,(long)g_tick_order,(long)g_knowledge_order,
      (long)ticket,(long)g_records[index].position_id,DoubleToString(tick.bid,10),DoubleToString(tick.ask,10),DoubleToString(volume,8),
      DoubleToString(quoteProfit,10),DoubleToString(g_records[index].net_cash,10),DoubleToString(swap,10),DoubleToString(entryCostRate,10),
      DoubleToString(entryCostRate*volume,10),DoubleToString(net,10),g_records[index].opposite.request_pending?1:0,
      g_records[index].opposite.attempts,status,g_records[index].setup.opposite_setup_id);
  }
void CloseOppositeRejected(const int index,const string reason)
  {
   W33ResolveOppositeExitRequest(g_records[index].opposite,true);
   W33Setup s=g_records[index].setup;Emit(s,"OPPOSITE_CLOSE_REJECTED","OBSERVATION",reason);
   g_records[index].close_order_ticket=0;g_records[index].close_request_id=0;
  }
void ManageOppositeExits()
  {
   // This guard also applies on normal demo/live charts: no closing or SL/TP changes there.
   if(!InpExitOnOppositeWave1 || !InpEnableTesterOrders || !TesterExecutionContext())return;
   MqlTick tick;if(!SymbolInfoTick(_Symbol,tick) || tick.bid<=0 || tick.ask<tick.bid)return;
   for(int i=0;i<ArraySize(g_records);i++)
     {
      if(!g_records[i].opposite.armed)continue;
      if(g_records[i].scale.request_pending || g_records[i].scale_be_request_pending || g_records[i].day_close_pending || g_records[i].day_sl_pending)continue;
      ulong ticket;if(!OwnedPosition(i,ticket))continue;
      if(!ScaleOutEntrySettled(i) || !ScaleOutLedgerMatchesPosition(i))continue;
      if(g_records[i].opposite.request_pending)
        {
         // An IOC partial fill may leave a remainder. An active close order still owns it.
         bool activeOrder=g_records[i].close_order_ticket>0 && OrderSelect(g_records[i].close_order_ticket);
         if(!activeOrder && g_records[i].exit_volume>g_records[i].close_prior_exit_volume+HalfExecutionTolerance(i))
            W33ResolveOppositeExitRequest(g_records[i].opposite,true);
         else if(!activeOrder && g_records[i].close_order_ticket>0 && HistoryOrderSelect(g_records[i].close_order_ticket))
           {
            ENUM_ORDER_STATE state=(ENUM_ORDER_STATE)HistoryOrderGetInteger(g_records[i].close_order_ticket,ORDER_STATE);
            if(state==ORDER_STATE_CANCELED || state==ORDER_STATE_REJECTED || state==ORDER_STATE_EXPIRED)
               CloseOppositeRejected(i,"close order terminated "+EnumToString(state));
           }
        }
      // History/order selection does not change the selected position, but reselect the exact ticket explicitly.
      if(!PositionSelectByTicket(ticket))continue;
      double volume=PositionGetDouble(POSITION_VOLUME),open=PositionGetDouble(POSITION_PRICE_OPEN),swap=PositionGetDouble(POSITION_SWAP),quoteProfit=0;
      int direction=g_records[i].setup.direction;double closePrice=direction>0?tick.bid:tick.ask;
      if(!OrderCalcProfit(direction>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL,_Symbol,volume,open,closePrice,quoteProfit))
        {AuditOppositeTick(i,ticket,tick,volume,0,swap,0,0,"PROFIT_CALC_FAILED");continue;}
      double entryCostRate=g_records[i].filled_volume>0?g_records[i].entry_costs/g_records[i].filled_volume:0;
      double net=W33OppositeNetEstimate(quoteProfit,g_records[i].net_cash,swap,entryCostRate,volume);
      g_records[i].setup.opposite_exit_net_estimate=net;g_records[i].setup.opposite_exit_cost_estimate=entryCostRate*volume;
      bool ready=W33ShouldRequestOppositeExit(g_records[i].opposite,true,true,true,net);
      AuditOppositeTick(i,ticket,tick,volume,quoteProfit,swap,entryCostRate,net,ready?"READY":(g_records[i].opposite.request_pending?"REQUEST_PENDING":"WAIT_PROFIT"));
      if(!ready)continue;
      MqlTradeRequest closeRequest;MqlTradeResult closeResult;MqlTradeCheckResult check;
      ZeroMemory(closeRequest);ZeroMemory(closeResult);ZeroMemory(check);
      closeRequest.action=TRADE_ACTION_DEAL;closeRequest.position=ticket;closeRequest.symbol=_Symbol;closeRequest.magic=InpMagic;
      closeRequest.type=direction>0?ORDER_TYPE_SELL:ORDER_TYPE_BUY;closeRequest.volume=volume;closeRequest.price=closePrice;
      closeRequest.deviation=InpDeviationPoints;closeRequest.comment="W33_OPPOSITE_W1_PROFIT";
      long filling=SymbolInfoInteger(_Symbol,SYMBOL_FILLING_MODE);
      closeRequest.type_filling=(filling&SYMBOL_FILLING_FOK)!=0?ORDER_FILLING_FOK:((filling&SYMBOL_FILLING_IOC)!=0?ORDER_FILLING_IOC:ORDER_FILLING_RETURN);
      W33MarkOppositeExitRequested(g_records[i].opposite,TimeCurrent(),++g_knowledge_order);
      g_records[i].close_prior_exit_volume=g_records[i].exit_volume;
      g_records[i].setup.opposite_exit_requested_at=TimeCurrent();
      W33Setup s=g_records[i].setup;
      if(!OrderCheck(closeRequest,check))
        {CloseOppositeRejected(i,"ORDER_CHECK "+IntegerToString((int)check.retcode)+" "+check.comment);continue;}
      Emit(s,"OPPOSITE_CLOSE_REQUEST","OBSERVATION","net_estimate="+DoubleToString(net,10)+" | bid="+DoubleToString(tick.bid,_Digits)+" ask="+DoubleToString(tick.ask,_Digits));
      bool sent=OrderSend(closeRequest,closeResult);
      g_records[i].close_order_ticket=closeResult.order;g_records[i].close_request_id=closeResult.request_id;
      if(!sent || !AcceptedDeal(closeResult.retcode))
         CloseOppositeRejected(i,"ORDER_SEND "+IntegerToString((int)closeResult.retcode)+" "+closeResult.comment);
      else {s.opposite_close_order_ticket=closeResult.order;g_records[i].setup.opposite_close_order_ticket=closeResult.order;
         Emit(s,"OPPOSITE_CLOSE_ACCEPTED","OBSERVATION","order="+IntegerToString((long)closeResult.order)+" | retcode="+IntegerToString((int)closeResult.retcode));}
     }
   if(g_exit_tick_file!=INVALID_HANDLE)FileFlush(g_exit_tick_file);
  }
void Screenshot(const W33Setup &s,const string event)
  {
   if(!InpScreenshots || !InpDraw || g_shots>=InpScreenshotLimit || !MQLInfoInteger(MQL_VISUAL_MODE))return;
   Panel();g_display.Layout(true);ChartRedraw();
   string name="W33_"+W33Hash(g_tag)+"_"+W33Hash(s.setup_id)+"_"+event+".png";
   bool ok=ChartScreenShot(0,name,1600,1000,ALIGN_RIGHT);g_shots++;
   W33Setup copy=s;Emit(copy,"DRAWING_CAPTURE","OBSERVATION",ok?name:"ChartScreenShot failed "+IntegerToString(GetLastError()));
  }
void Obstacle(W33Setup &s)
  {
   W33Pivot pivots[];g_engine.GetObstacles(pivots);
   double best=DBL_MAX;s.nearest_obstacle_price=0;s.nearest_obstacle_source="";
   s.nearest_obstacle_time=0;s.nearest_obstacle_known_at=0;s.nearest_obstacle_tf=PERIOD_CURRENT;s.nearest_obstacle_is_high=false;
   for(int i=0;i<ArraySize(pivots);i++)
     {
      double delta=s.direction*(pivots[i].price-s.entry_price);
      if(delta>0 && delta<best && pivots[i].known_at<=TimeCurrent())
        {
         best=delta;s.nearest_obstacle_price=pivots[i].price;s.nearest_obstacle_tf=pivots[i].tf;
         s.nearest_obstacle_time=pivots[i].time;s.nearest_obstacle_known_at=pivots[i].known_at;
         s.nearest_obstacle_is_high=pivots[i].is_high;
         s.nearest_obstacle_source=pivots[i].is_high?"SWING_HIGH":"SWING_LOW";
        }
     }
   double peakDelta=s.direction*(s.wave1_peak_price-s.entry_price);
   if(peakDelta>0 && peakDelta<best)
     {best=peakDelta;s.nearest_obstacle_price=s.wave1_peak_price;s.nearest_obstacle_tf=s.upper_tf;
      s.nearest_obstacle_time=s.wave1_peak_time;s.nearest_obstacle_known_at=s.wave1_peak_known_at;
      s.nearest_obstacle_is_high=s.direction>0;s.nearest_obstacle_source="WAVE1";}
   // An identical native swing can win the loop first. Preserve its W1 identity.
   if(s.nearest_obstacle_price>0 && MathAbs(s.nearest_obstacle_price-s.wave1_peak_price)<=_Point*0.5 &&
      s.nearest_obstacle_tf==s.upper_tf && s.nearest_obstacle_time==s.wave1_peak_time)
      s.nearest_obstacle_source="WAVE1";
   s.obstacle_distance_r=(s.nearest_obstacle_price>0 && s.risk_points>0)?best/(s.risk_points*_Point):-1;
   s.h1_direction=g_engine.H1Direction(s.direction);
  }
bool Plan(W33Setup &s,string &why)
  {
   MqlTick tick;if(!SymbolInfoTick(_Symbol,tick)){why="NO_QUOTE";return false;}
   s.entry_price=s.direction>0?tick.ask:tick.bid;s.spread_points=(tick.ask-tick.bid)/_Point;
   double minDist=(double)MathMax(SymbolInfoInteger(_Symbol,SYMBOL_TRADE_STOPS_LEVEL),SymbolInfoInteger(_Symbol,SYMBOL_TRADE_FREEZE_LEVEL))*_Point;
   double pad=(s.spread_points+InpSLExtraPoints)*_Point+minDist;
   s.sl_price=PriceRound(s.wave2_extreme_price-s.direction*pad,-s.direction);
   double risk=s.direction*(s.entry_price-s.sl_price);s.risk_points=risk/_Point;s.intended_rr=EffectiveRewardR();
   if(s.wave2_extreme_price<=0 || risk<=0){why="INVALID_STRUCTURAL_SL";return false;}
   double rewardTick=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);if(rewardTick<=0)rewardTick=_Point;
   if(!W33RewardTarget(s.entry_price,s.sl_price,s.direction,EffectiveRewardR(),rewardTick,_Digits,s.tp_price))
     {why="INVALID_REWARD_TARGET";return false;}
   s.tp_rr_price=s.tp_price;
   s.tp_extended_to_wave1=false;s.tp_wave1_target_price=0;
   s.tp_adjustment_reason="FULL_FIXED_RR_ORIGINAL_SL";
   if(!Wave1CapPlan(s,why))return false;
   Obstacle(s);
   s.actual_rr=s.direction*(s.tp_price-s.entry_price)/risk;
   if(InpFixedOneRWithWave1Room)
     {if(!W33CheckFixedOneRRoom(s,s.tp_rr_price,TimeCurrent(),why))return false;}
   else if(!W33CheckWave1Room(s,EffectiveMinWave1RoomR())){why="WAVE1_ROOM_TOO_SMALL";return false;}
   double reference=s.direction>0?tick.bid:tick.ask;
   if(s.direction*(reference-s.sl_price)<minDist){why="BROKER_STOPS_OR_FREEZE_LEVEL";return false;}
   return true;
  }
bool PositionBusy()
  {
   // Netting and hedging: never merge with or alter any other position on this symbol.
   for(int i=0;i<ArraySize(g_records);i++)if(g_records[i].pending || g_records[i].day_close_pending || g_records[i].day_sl_pending || g_records[i].scale.request_pending || g_records[i].opposite.request_pending)return true;
   return PositionSelect(_Symbol);
  }
void HandleSignal(W33Event &signal)
  {
   W33Setup s=signal.setup;if(RecordIndex(s.setup_id)>=0)return;
   // The engine stages SIGNAL before finishing this bar's other direction.
   // Preserve that raw observation, but never plan or submit a cancelled pair.
   W33Setup current;g_engine.GetActive(s.direction,current);
   if(InpSkipBothConfirmedOpposite && current.setup_id==s.setup_id && !current.active &&
      current.skip_reason=="OPPOSITE_CONFIRMED_W1_CONFLICT")
     {
      Publish(signal);
      Emit(current,"SIGNAL_CONFLICT_BLOCKED","EXCLUSION","OPPOSITE_CONFIRMED_W1_CONFLICT");
      return;
     }
   // Snapshot before SIGNAL itself or later events in the engine drain are
   // published. Same timestamp alone cannot establish pivot availability.
   W33ChopResult chop;g_chop.Evaluate(s,signal.at,chop);
   bool chopRejected=W33ChopShouldSkip(InpSkipChoppyWave1,chop);
   MqlRates bars[];int count=CopyRates(_Symbol,g_lower,1,15,bars);
   if(count>=2)
     {
      int last=count-1;double span=bars[last].high-bars[last].low,body=MathAbs(bars[last].close-bars[last].open),atr=0;
      for(int j=1;j<count;j++)atr+=MathMax(bars[j].high-bars[j].low,MathMax(MathAbs(bars[j].high-bars[j-1].close),MathAbs(bars[j].low-bars[j-1].close)));
      atr/=(count-1);s.candle_body_ratio=span>0?body/span:0;s.candle_body_atr=atr>0?body/atr:0;
     }
   string reason="";bool valid=Plan(s,reason);
   g_htf.Snapshot(s,TimeCurrent()); // Instrumentation only; result never gates Plan or orders.
   // Use final TP and executable quote, but only already published pivots and
   // accepted closed source-TF bars. Later events in this drain are unknown.
   W33PriorContextResult context;g_prior.Evaluate(s,signal.at,context);
   bool contextRejected=W33PriorContextShouldSkip(InpSkipPriorLevelRetest,context);
   datetime h1Decision=TimeCurrent();MqlRates h1Window[];
   W33H1EfficiencyResult h1ER=ReadH1Efficiency(h1Decision,h1Window);
   bool h1Rejected=W33H1EfficiencyShouldSkip(InpSkipH1LowEfficiency,h1ER);
   // Reuse the display's rejected-signal status so a filtered setup does not
   // paint a green ENTRY arrow. The canonical SKIP reason below identifies chop.
   bool ageRejected=false;
#ifdef W33_BOTH_ONE_R
   ageRejected=!BothOneRAgeOK(s.direction,s.wave2_extreme_time,signal.at,InpShortMaxAgeMinutes);
#endif
   int maturityDecision=0;
#ifdef W33_MATURITY_1R
   W33MaturityObservation maturity=W33MeasureMaturity(g_maturity_hours,s.direction,(long)s.wave1_start_time,
      (long)s.wave2_extreme_time,(long)signal.at,s.wave1_peak_price,s.wave2_extreme_price,s.entry_price);
   if(valid)maturityDecision=W33MaturityDecision((int)InpMaturityArm,maturity);
#endif
   s.entry_status=(chopRejected || contextRejected || h1Rejected || ageRejected || maturityDecision!=0)?"SIGNAL_RISK_REJECTED":(valid?"DIAGNOSTIC_SIGNAL":"SIGNAL_RISK_REJECTED");
   signal.setup=s;Publish(signal); // Preserve the decision snapshot; rejected signals never paint a filled ENTRY.
   if(s.tp_extended_to_wave1)Emit(s,"TP_WAVE1_EXTENDED","OBSERVATION",s.tp_adjustment_reason);
   int n=ArraySize(g_records);ArrayResize(g_records,n+1,64);ZeroMemory(g_records[n]);g_records[n].setup=s;
   PrepareDayPartial(n);
   H1EfficiencyObservation(s,h1ER,h1Window,h1Decision,h1Rejected,
      chopRejected?"CHOP_PRECEDENCE":(contextRejected?"PRIOR_PRECEDENCE":(!valid?"RISK_PRECEDENCE":"ELIGIBLE")));
   s.state=RESISTANCE_AND_RISK_CHECK;Emit(s,"RISK_CHECK","OBSERVATION","actual_rr="+DoubleToString(s.actual_rr,6));
   if(InpChopDiagnostic || InpSkipChoppyWave1)
     {
      string outcome=chopRejected?"SKIP":(chop.status=="UNAVAILABLE"?"ALLOW_UNAVAILABLE":"ALLOW");
      string measurement="status="+chop.status+" ratio="+(chop.status=="UNAVAILABLE"?"NA":DoubleToString(chop.ratio,16));
      measurement+=" threshold="+DoubleToString(W33_CHOP_THRESHOLD,16)+" adverse="+DoubleToString(chop.adverse,16)+" span="+DoubleToString(chop.span,16);
      measurement+=" start="+W33Time(s.wave1_start_time)+" start_known="+W33Time(s.wave1_start_known_at);
      measurement+=" peak="+W33Time(s.wave1_peak_time)+" peak_known="+W33Time(s.wave1_peak_known_at);
      measurement+=" evaluated_at="+W33Time(signal.at)+" published_pivots="+(string)chop.raw_pivots+" outcome="+outcome;
      measurement+=" filter="+(InpSkipChoppyWave1?"ON":"OFF")+" missing_policy=ALLOW reason="+chop.reason;
      Emit(s,"CHOP_ENTRY_FILTER","OBSERVATION",measurement);
     }
   if(InpPriorContext || InpSkipPriorLevelRetest)
     {
      string measurement="status="+context.status+" reason="+context.reason;
      measurement+=" filter="+(InpSkipPriorLevelRetest?"ON":"OFF")+" outcome="+(contextRejected?(chopRejected?"WOULD_SKIP_CHOP_PRECEDENCE":"SKIP"):(context.status=="UNAVAILABLE"?"ALLOW_UNAVAILABLE":"ALLOW"));
      measurement+=" band_halfwidth_fraction="+DoubleToString(InpPriorContextBandFraction,16);
      measurement+=" source_tf="+EnumToString(context.selected.tf)+" source_at="+W33Time(context.selected.time)+" source_known="+W33Time(context.selected.known_at);
      measurement+=" source_price="+DoubleToString(context.selected.price,16)+" band_low="+DoubleToString(context.band_low,16)+" band_high="+DoubleToString(context.band_high,16);
      measurement+=" entry="+DoubleToString(s.entry_price,16)+" final_tp="+DoubleToString(s.tp_price,16)+" room_r="+DoubleToString(context.room_r,16);
      measurement+=" latest_close_at="+W33Time(context.latest_close_time)+" latest_close_known="+W33Time(context.latest_close_known_at)+" latest_close="+DoubleToString(context.latest_close,16);
      measurement+=" candidates="+(string)context.candidate_count+" near="+(string)context.near_count+" missing_policy=ALLOW";
      Emit(s,"PRIOR_CONTEXT_FILTER","OBSERVATION",measurement);
     }
   if(chopRejected)
     {
      s.skip_reason="CHOPPY_WAVE1";s.entry_status="SKIPPED";g_records[n].setup=s;
      Emit(s,"SKIP","EXCLUSION",s.skip_reason);
      // No submission exists here. Release the lane immediately, retaining all
      // historical evidence and preventing a later retry of this setup ID.
      if(!g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason))
         Emit(s,"CHOP_FINISH_REJECTED","OBSERVATION","unsubmitted setup could not be completed; no order attempted");
      Screenshot(s,"SKIP");return;
     }
   if(contextRejected)
     {
      s.skip_reason="PRIOR_LEVEL_RETEST";s.entry_status="SKIPPED";g_records[n].setup=s;
      Emit(s,"SKIP","EXCLUSION",s.skip_reason);
      if(!g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason))
         Emit(s,"CONTEXT_FINISH_REJECTED","OBSERVATION","unsubmitted setup could not be completed; no order attempted");
      Screenshot(s,"SKIP");return;
     }
   if(!valid)
     {
      s.skip_reason=reason;s.entry_status="SKIPPED";Emit(s,"SKIP","EXCLUSION",reason);g_records[n].setup=s;
      // This signal has no order or position. The new room exclusion must not
      // hold the direction slot until timeout and suppress the next real wave.
      if(reason=="WAVE1_ROOM_TOO_SMALL" || reason=="WAVE1_APEX_UNAVAILABLE" || (EffectiveCapTPAtWave1() && StringFind(reason,"W1_CAP_")==0))
         g_engine.FinishUnordered(s.setup_id,TimeCurrent(),reason);
      Screenshot(s,"SKIP");return;
     }
   if(h1Rejected)
     {
      s.skip_reason="H1_ER_LOW";s.entry_status="SKIPPED";g_records[n].setup=s;
      Emit(s,"SKIP","EXCLUSION",s.skip_reason+" er="+DoubleToString(h1ER.er,12)+" roundtrip="+DoubleToString(h1ER.roundtrip,12));
      if(!g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason))Emit(s,"H1_ER_FINISH_REJECTED","OBSERVATION","unsubmitted lane release failed; no order attempted");
      Screenshot(s,"SKIP");return;
     }
#ifdef W33_BOTH_ONE_R
   if(ageRejected)
     {
      s.skip_reason="SHORT_W2_AGE";s.entry_status="SKIPPED";g_records[n].setup=s;
      Emit(s,"SKIP","EXCLUSION",s.skip_reason+" elapsed_sec="+(string)(signal.at-s.wave2_extreme_time));
      if(!g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason))
         Emit(s,"AGE_FINISH_REJECTED","OBSERVATION","unsubmitted lane release failed");
      Screenshot(s,"SKIP");return;
     }
#endif
#ifdef W33_MATURITY_1R
   string detail="arm="+(string)(int)InpMaturityArm+" elapsed_sec="+(string)maturity.elapsed+
      " progress="+(maturity.available_a?DoubleToString(maturity.progress,12):"NA")+
      " edge_atr="+(maturity.available_b?DoubleToString(maturity.edge,12):"NA")+
      " h1_level="+DoubleToString(maturity.level,_Digits)+" atr14="+DoubleToString(maturity.atr,12)+
      " last_known="+(string)maturity.last_known+" A="+(string)(int)maturity.late_weak+" B="+(string)(int)maturity.beyond;
   Emit(s,"MATURITY_CHECK","OBSERVATION",detail);
   if(InpMaturityArm==W33_MATURITY_A_INSIDE)g_records[n].frozen_maturity=maturity;
   if(maturityDecision!=0)
     {
      s.skip_reason=maturityDecision==1?"W2_LATE_WEAK":"W1_BEYOND_H1_24";
      s.entry_status="SKIPPED";g_records[n].setup=s;
      Emit(s,"SKIP","EXCLUSION",s.skip_reason+" "+detail);
      if(!g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason))
         Emit(s,"MATURITY_FINISH_REJECTED","OBSERVATION","unsubmitted lane release failed");
      Screenshot(s,"SKIP");return;
     }
#endif
   EvaluateH1Wait(n,s);
  }
void SubmitFixedOrder(const int n,W33Setup &s)
  {
   string reason="";
   if(!InpEnableTesterOrders)
     {s.entry_status="DIAGNOSTIC_ONLY";Emit(s,"ORDER_DISABLED","OBSERVATION","tester orders disabled");g_records[n].setup=s;Screenshot(s,"SIGNAL");return;}
   if(!TesterExecutionContext())reason="TESTER_ONLY_ORDER_GUARD";
#ifdef W33_STRUCTURE_ENTRY_COMPARISON
   else if(!W33ProtectedEntryAllowed(TimeCurrent(),InpEntryCutoff))reason="ENTRY_WINDOW_CUTOFF";
#endif
   else if(DayTradeWeekendDue())reason="WEEKEND_ENTRY_GUARD";
   else if(PositionBusy())reason="SYMBOL_POSITION_BUSY";
   else if(SymbolInfoInteger(_Symbol,SYMBOL_TRADE_MODE)==SYMBOL_TRADE_MODE_DISABLED)reason="SYMBOL_TRADE_DISABLED";
   if(reason!="")
     {s.skip_reason=reason;s.entry_status="SKIPPED";Emit(s,"SKIP","EXCLUSION",reason);g_records[n].setup=s;
      if(reason=="WEEKEND_ENTRY_GUARD" || reason=="ENTRY_WINDOW_CUTOFF")g_engine.FinishUnordered(s.setup_id,TimeCurrent(),reason);
      Screenshot(s,"SKIP");return;}
   if(!RefreshFixedEntry(n,s,reason))
     {s.entry_status="SKIPPED";s.skip_reason=reason;g_records[n].setup=s;Emit(s,"SKIP","EXCLUSION",reason);g_engine.FinishUnordered(s.setup_id,TimeCurrent(),reason);return;}
#ifdef W33_MATURITY_1R
   if(InpMaturityArm==W33_MATURITY_A_INSIDE)
     {
      W33MaturityObservation frozen=g_records[n].frozen_maturity;
      int loc=W33MaturityLocation(frozen,s.direction,s.entry_price);
      bool skipInside=W33SkipInside((int)InpMaturityArm,frozen,loc);
      string location=loc==0?"MISSING":(loc==1?"INSIDE":(loc==2?"EQUAL":"OUTSIDE"));
      string audit="location="+location+" pre_order="+DoubleToString(s.entry_price,_Digits)+
         " side="+(s.direction>0?"ASK":"BID")+" level="+(frozen.available_b?DoubleToString(frozen.level,_Digits):"NA")+
         " last_known="+(string)frozen.last_known+" B="+(string)(int)frozen.beyond+" skip="+(string)(int)skipInside;
      Emit(s,"H1_PREORDER","OBSERVATION",audit);
      if(skipInside)
        {
         s.skip_reason="W1_BEYOND_H1_INSIDE";s.entry_status="SKIPPED";g_records[n].setup=s;
         Emit(s,"SKIP","EXCLUSION",s.skip_reason+" "+audit);
         if(!g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason))
            Emit(s,"MATURITY_FINISH_REJECTED","OBSERVATION","unsubmitted lane release failed");
         Screenshot(s,"SKIP");return;
        }
     }
#endif
#ifdef W33_EMA_RUNNER
#ifdef W33_EMA_SHORT_ONLY
   // Retain both directions in the structural engine. Only gate submission.
   if(!RunnerEligible(s.direction,g_ema_count,g_ema[0],g_ema[3]))
     {
      s.entry_status="SKIPPED";
      s.skip_reason=s.direction>0?"RUNNER_ONLY_LONG":(g_ema_count<4?"RUNNER_ONLY_NOT_READY":"RUNNER_ONLY_EMA_NOT_DOWN");
      g_records[n].setup=s;
      Emit(s,"SKIP","EXCLUSION",s.skip_reason);
      if(!g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason))
         Emit(s,"RUNNER_FINISH_REJECTED","MEASUREMENT",s.skip_reason);
      return;
     }
#endif
   if(!RunnerPlan(n,s))
     {s.entry_status="SKIPPED";s.skip_reason="RUNNER_INVALID_TARGET";g_records[n].setup=s;Emit(s,"SKIP","EXCLUSION",s.skip_reason);return;}
#endif
   W33CostObserve("PRE_ORDER",s.setup_id); // 観測のみ。為替換算tick値やswap変更で入口を止めない。
   ENUM_ORDER_TYPE type=s.direction>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL;
   double loss=0;
   if(!OrderCalcProfit(type,_Symbol,1.0,s.entry_price,s.sl_price,loss) || loss>=0)
     {s.skip_reason="ORDER_CALC_PROFIT_FAILED";s.entry_status="SKIPPED";Emit(s,"SKIP","EXCLUSION",s.skip_reason);g_records[n].setup=s;return;}
   double baseBudget=AccountInfoDouble(ACCOUNT_EQUITY)*InpRiskPercent/100.0;
   W33RelativeCostRiskResult riskPlan=W33RelativeCostRiskPlan(InpReduceHighRelativeCostRisk,s.direction,s.entry_price,g_records[n].initial_sl_price,_Point,s.spread_points,baseBudget,InpRelativeCostThreshold,InpHighRelativeCostMultiplier);
   g_records[n].relative_cost_plan=riskPlan;
   if(!riskPlan.valid)
     {s.skip_reason=riskPlan.reason;s.entry_status="SKIPPED";g_records[n].setup=s;RelativeRiskLog(n,s,"SIZE_REJECT");Emit(s,"SKIP","EXCLUSION",s.skip_reason);g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason);return;}
   double budget=riskPlan.effective_budget;
   double step=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP),minLot=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN),maxLot=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MAX);
   double rawLots=0,cappedLots=0,volume=0;string sizingReason="";
   bool sized=W33RelativeCostRiskVolume(budget,-loss,minLot,step,maxLot,rawLots,cappedLots,volume,sizingReason);
   g_records[n].relative_raw_lots=rawLots;g_records[n].relative_volume=volume;g_records[n].relative_one_lot_loss=-loss;
   RelativeRiskLog(n,s,sized?"SIZE_READY":"SIZE_REJECT",sizingReason);
   if(!sized)
     {s.skip_reason=sizingReason;s.entry_status="SKIPPED";Emit(s,"SKIP","EXCLUSION",s.skip_reason);g_records[n].setup=s;
      if(InpReduceHighRelativeCostRisk)g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason);return;}
   if(InpScaleOut)
     {
      double riskSized=volume;volume=W33DayTradeSplittableVolumeDown(volume,minLot,step,maxLot);
      if(volume<=0)
        {s.skip_reason="HALF_SIZE_BELOW_MIN_LOT";s.entry_status="SKIPPED";g_records[n].setup=s;Emit(s,"SKIP","EXCLUSION",s.skip_reason);
         g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason);return;}
      if(volume<riskSized-W33HalfVolumeTolerance(step,riskSized))Emit(s,"HALF_VOLUME_ROUNDED_DOWN","OBSERVATION","risk-sized="+DoubleToString(riskSized,8)+" splittable="+DoubleToString(volume,8)+"; risk never increased");
     }
   MqlTradeRequest request;MqlTradeResult result;MqlTradeCheckResult check;
   ZeroMemory(request);ZeroMemory(result);ZeroMemory(check);
   request.action=TRADE_ACTION_DEAL;request.symbol=_Symbol;request.magic=InpMagic;request.type=type;
   request.volume=volume;request.price=s.entry_price;request.sl=s.sl_price;request.tp=s.tp_price;
   request.deviation=InpDeviationPoints;request.comment=StringSubstr(s.setup_id,0,31);
   long filling=SymbolInfoInteger(_Symbol,SYMBOL_FILLING_MODE);
   request.type_filling=(filling&SYMBOL_FILLING_FOK)!=0?ORDER_FILLING_FOK:((filling&SYMBOL_FILLING_IOC)!=0?ORDER_FILLING_IOC:ORDER_FILLING_RETURN);
   if(!OrderCheck(request,check))
     {s.entry_status="SKIPPED";s.skip_reason="ORDER_CHECK "+IntegerToString((int)check.retcode)+" "+check.comment;
      Emit(s,"SKIP","EXCLUSION",s.skip_reason);g_records[n].setup=s;return;}
   if(g_records[n].h1_delayed_entry)
     {
      MqlTick final_tick;
      if(!SymbolInfoTick(_Symbol,final_tick) || !H1WaitFinalGate(n,final_tick,reason))
        {if(reason=="")reason="H1_WAIT_NO_FINAL_QUOTE";s.entry_status="SKIPPED";s.skip_reason=reason;g_records[n].setup=s;
         H1WaitLog(n,"WAIT_FINAL_SUBMISSION_REJECTED",reason);Emit(s,"SKIP","EXCLUSION",reason);g_engine.FinishUnordered(s.setup_id,TimeCurrent(),reason);return;}
     }
   bool marked=g_engine.MarkOrderSubmitted(s.setup_id,true,TimeCurrent());
   if(!marked)
     {
      s.entry_status="SKIPPED";s.skip_reason="SETUP_NOT_ACTIVE_AT_ORDER_SEND";
      Emit(s,"SKIP","EXCLUSION",s.skip_reason);g_records[n].setup=s;return;
     }
   s.order_sent_at=TimeCurrent();s.entry_status="ORDER_SENT";
   g_records[n].setup=s;g_records[n].initial_risk_money=(-loss)*volume;g_records[n].pending=true;
   Emit(s,"ORDER","OBSERVATION","volume="+DoubleToString(volume,8)+" risk_budget="+DoubleToString(budget,2));
   RelativeRiskLog(n,s,"ORDER_SEND");
   bool sent=OrderSend(request,result);
   RelativeRiskLog(n,s,"ORDER_SEND_RESULT",IntegerToString((int)result.retcode));
   g_records[n].entry_order_ticket=result.order;
   if(!sent || (result.retcode!=TRADE_RETCODE_DONE && result.retcode!=TRADE_RETCODE_DONE_PARTIAL && result.retcode!=TRADE_RETCODE_PLACED))
     {s.entry_status="ORDER_REJECTED";s.skip_reason="ORDER_SEND "+IntegerToString((int)result.retcode)+" "+result.comment;
      g_records[n].pending=false;g_engine.MarkOrderSubmitted(s.setup_id,false,TimeCurrent());
      Emit(s,"SKIP","EXCLUSION",s.skip_reason);g_records[n].setup=s;}
   Screenshot(s,"ORDER");
  }
void Drain()
  {
   W33Event events[];g_engine.Drain(events);
   for(int i=0;i<ArraySize(events);i++)
     {
      ulong orderKey=++g_knowledge_order;
      if(events[i].event_type=="SIGNAL")HandleSignal(events[i]);
      else {MergeExecution(events[i].setup);Publish(events[i]);
         ArmOppositeExit(events[i],orderKey);
         if(events[i].event_type=="INVALIDATE" || events[i].event_type=="SKIP")Screenshot(events[i].setup,events[i].event_type);}
     }
  }
void FeedClosed()
  {
   // Merge every newly closed TF bar by close time. No old LTF replay against new upper anchors.
   MqlRates pending[];ENUM_TIMEFRAMES periods[];
   datetime now=TimeCurrent();
   for(int f=0;f<4;f++)
     {
      datetime current=iTime(_Symbol,g_frames[f],0);if(current==0 || current==g_lastOpen[f])continue;
      MqlRates bars[];int copied=CopyRates(_Symbol,g_frames[f],g_lastOpen[f],now,bars);
      if(copied<0)continue;
      for(int b=0;b<copied;b++)if(bars[b].time>=g_lastOpen[f] && bars[b].time+PeriodSeconds(g_frames[f])<=now)
        {int n=ArraySize(pending);ArrayResize(pending,n+1);ArrayResize(periods,n+1);pending[n]=bars[b];periods[n]=g_frames[f];}
      g_lastOpen[f]=current;
     }
   int n=ArraySize(pending);
   W33SortClosedBars(pending,periods);
   for(int i=0;i<n;i++)
     {
      bool accepted=g_engine.Feed(periods[i],pending[i],now);
#ifdef W33_MATURITY_1R
      if(accepted && periods[i]==PERIOD_M1)W33MaturityBar(pending[i],now);
#endif
#ifdef W33_EMA_RUNNER
      if(accepted && periods[i]==PERIOD_M1)RunnerBar(pending[i]);
#endif
      if(accepted)g_prior.ClosedBar(periods[i],pending[i],now);
      if(accepted && periods[i]==g_upper)g_ledger.WriteUpperBar(_Symbol,g_upper,pending[i],now);
      if(accepted && periods[i]==g_lower)
        {g_chop.AcceptedLowerBar(pending[i].time);g_ledger.WriteLowerBar(_Symbol,g_lower,pending[i],now);}
      Drain();
     }
  }
void Panel()
  {
   if(!InpShowInfoPanel)return; // Avoid building a hidden panel every second.
   W33Setup a,b;g_engine.GetActive(1,a);g_engine.GetActive(-1,b);
   string text="Wave33 v"+W33_CURRENT_VERSION+" | "+_Symbol+" "+EnumToString(g_upper)+" x "+EnumToString(g_lower)+" | orders="+(InpEnableTesterOrders?"TESTER ON":"OFF")+"\n";
   text+="LONG "+W33StateName(a.state)+" "+a.setup_id+"\nSHORT "+W33StateName(b.state)+" "+b.setup_id+"\n";
   text+="Last "+g_last.setup_id+" | "+g_last.entry_status+"\nW1 "+W33Time(g_last.wave1_start_time)+" @"+DoubleToString(g_last.wave1_start_price,_Digits)+" -> "+DoubleToString(g_last.wave1_peak_price,_Digits)+"\n";
   text+="Peak located "+W33Time(g_last.wave1_peak_time)+" | known "+W33Time(g_last.wave1_peak_known_at)+"\n";
   text+="Fib "+DoubleToString(g_last.retracement_ratio*100,1)+"% | trigger "+DoubleToString(g_last.trigger_line_price,_Digits)+"\n";
#ifdef W33_EMA_RUNNER
   text+="Initial risk "+DoubleToString(g_last.risk_points,1)+" pt | hold 24h\n";
#else
   text+="Initial risk "+DoubleToString(g_last.risk_points,1)+" pt | full TP "+DoubleToString(EffectiveRewardR(),2)+"R / original SL | hold "+DoubleToString(InpMaxHoldHours,1)+"h | W1 room "+DoubleToString(g_last.wave1_room_r,2)+"R\n";
#endif
#ifdef W33_EMA_RUNNER
#ifdef W33_EMA_SHORT_ONLY
   text+="売り限定 | EMA20下降・TP5R、1RでSL +"+DoubleToString(InpLockR,2)+"R\n";
#else
   text+=InpShortRunner?"①余地1R以上 | EMA下降売りTP5R、1RでSL +"+DoubleToString(InpLockR,2)+"R\n":"固定1R\n";
#endif
#else
   if(InpFixedOneRWithWave1Room)text+="①頂点まで1R以上・全量固定1R\n";
#endif
   text+="Candidate "+W33Time(g_last.candidate_detected_at)+"\nSignal "+W33Time(g_last.signal_at)+" | known "+W33Time(g_last.signal_known_at)+"\n";
   text+="Order "+W33Time(g_last.order_sent_at)+" | fill "+W33Time(g_last.fill_at)+"\nH1 "+g_last.h1_direction+"\nLast skip "+g_lastReason;
   g_display.Panel(text);
  }
bool Config()
  {
   int file=FileOpen(g_tag+"_config.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON, ';',CP_UTF8);
   if(file==INVALID_HANDLE){Print("Wave33 INIT_CONFIG_OPEN_FAILED symbol=",_Symbol," tag=",g_tag," error=",GetLastError());return false;}
   FileWrite(file,"parameter","value");
   FileWrite(file,"version","1.0");FileWrite(file,"ea_version",W33_CURRENT_VERSION);FileWrite(file,"symbol",_Symbol);FileWrite(file,"upper_tf",EnumToString(g_upper));FileWrite(file,"lower_tf",EnumToString(g_lower));
   FileWrite(file,"resolved_run_tag",g_tag);
   FileWrite(file,"chop_diagnostic",InpChopDiagnostic);FileWrite(file,"chop_labels",InpChopLabels);
   FileWrite(file,"skip_choppy_wave1",InpSkipChoppyWave1);
   FileWrite(file,"chop_effective_observation",InpChopDiagnostic || InpSkipChoppyWave1);
   FileWrite(file,"chop_observation_policy","filter ON forces causal pivot observation and CSV even if diagnostic OFF");
   FileWrite(file,"chop_formula_version",W33_CHOP_VERSION);FileWrite(file,"chop_threshold",W33_CHOP_THRESHOLD);
   FileWrite(file,"chop_policy","optional entry-only filter; known lower pivots strictly inside fixed W1 anchors; sum adverse moves / positive directional span");
   FileWrite(file,"chop_formula","sum(max(0,-direction*(path[i]-path[i-1]))) / (direction*(peak-start)); normalize same-side interior pivots to most extreme; fixed anchors");
   FileWrite(file,"chop_exclusion_policy","enabled AND status CHOPPY only; ratio >= fixed 0.5; SIGNAL prefix before any submission or ORDER_DISABLED; canonical SKIP CHOPPY_WAVE1; release unsubmitted lane");
   FileWrite(file,"chop_missing_policy","UNAVAILABLE allows entry with explicit measurement reason; numeric zero is never substituted for missing evidence");
   FileWrite(file,"prior_context",InpPriorContext);FileWrite(file,"skip_prior_level_retest",InpSkipPriorLevelRetest);
   FileWrite(file,"prior_context_band_fraction",InpPriorContextBandFraction);FileWrite(file,"prior_context_formula",W33_PRIOR_CONTEXT_VERSION);
   FileWrite(file,"prior_context_effective_observation",InpPriorContext || InpSkipPriorLevelRetest);
   FileWrite(file,"prior_context_source_policy","published M15/H1 HIGH for LONG or LOW for SHORT; source before W1 start; known by signal; all prospective observed history; no manual levels");
   FileWrite(file,"prior_context_band_policy","halfwidth=fraction*fixed directional W1 span; peak inside inclusive; executable entry not beyond outer edge; final TP strictly beyond; latest accepted source-TF close not beyond");
   FileWrite(file,"prior_context_selection_policy","evaluate all; blocking first, near next, closest peak next; ties H1 then newer source; same-move M15/H1 are not independent touches");
   FileWrite(file,"prior_context_missing_policy","UNAVAILABLE allows with explicit reason; no level allows; filter ON forces observation even diagnostic OFF; invalid fraction rejects init");
   FileWrite(file,"prior_context_exclusion_policy","optional entry-only PRIOR_LEVEL_RETEST; pre-submission skip and release; chop exclusion retains precedence; default OFF; not completed double-top prediction");
   FileWrite(file,"allow_tester_batch_runs",InpAllowTesterBatchRuns);FileWrite(file,"optimization",MQLInfoInteger(MQL_OPTIMIZATION));
   FileWrite(file,"effective_draw",g_effective_draw);FileWrite(file,"input_hash",g_input_hash);
   FileWrite(file,"batch_namespace",MQLInfoInteger(MQL_OPTIMIZATION)?"symbol/context hash + exclusive persistent claim":"single-run tag");
   FileWrite(file,"swing_left",InpSwingLeft);FileWrite(file,"swing_right",InpSwingRight);FileWrite(file,"fib_min",InpFibMin);FileWrite(file,"fib_max",InpFibMax);
   FileWrite(file,"require_fib_touch",InpRequireFibTouch);FileWrite(file,"reject_deep_fib",InpRejectDeepFib);FileWrite(file,"timeout_upper_bars",InpTimeoutUpperBars);
   FileWrite(file,"reject_deep_fib_close",InpRejectDeepFibClose);
   FileWrite(file,"extend_wave1_before_fib",InpExtendWave1BeforeFib);
   FileWrite(file,"upper_wave1_break_rule",CurrentStructuralWave1() ? "fresh close across initiating pivot of the last countertrend extreme, both known by bar open" :
                                                                    "fresh close across the latest opposite pivot of the ordered countertrend, known by bar open");
   FileWrite(file,"wave1_extension_assumption","active pre-signal only; before first minimum Fib penetration; closed upper new extreme; re-confirm upper pivot; fixed origin; no revival");
   FileWrite(file,"wave1_extension_ambiguity","same upper candle new extreme and old minimum retracement: lock without extension; OHLC order unknown");
   FileWrite(file,"wave1_extension_exit_identity","extension confirmation has separate event type; never a fresh opposite W1 exit source");
   FileWrite(file,"deep_fib_close_basis","upper timeframe closed candle; strict beyond configured fib_max; wick alone allowed; pre-signal only");
   FileWrite(file,"equal_close_feed_order","H1 M15 M5 M1; upper before lower, including backlog");
   FileWrite(file,"strict_wave_lifecycle",InpStrictWaveLifecycle);FileWrite(file,"initial_move_boundary","strict lower close beyond fixed W1 after prior qualifying pullback; same-bar valid signal allowed");
   FileWrite(file,"lower_wave2_binding","countertrend extreme price matches current deepest W2 within half a point; equal-price retest allowed");
#ifdef W33_STRUCTURE_ENTRY_COMPARISON
   FileWrite(file,"research_arm",(int)InpResearchArm);
   FileWrite(file,"research_arm_name",EnumToString(InpResearchArm));
   FileWrite(file,"structural_wave1",(int)CurrentStructuralWave1());
   FileWrite(file,"entry_cutoff",TimeToString(InpEntryCutoff,TIME_DATE|TIME_SECONDS));
   FileWrite(file,"entry_cutoff_msc",(long)InpEntryCutoff*1000);
#else
   FileWrite(file,"lower_recognition_requested",EnumToString(InpLowerRecognition));
#endif
   FileWrite(file,"lower_recognition_mode",EnumToString(CurrentLowerRecognition()));
#ifdef W33_BOTH_ONE_R
   FileWrite(file,"short_max_age_minutes",InpShortMaxAgeMinutes);
#ifdef W33_MATURITY_1R
   FileWrite(file,"maturity_arm",(int)InpMaturityArm);
   if(InpMaturityArm==W33_MATURITY_A_INSIDE)
      FileWrite(file,"h1_preorder","A or (B and direction*(preorder_quote-frozen_level)<0). Equal and missing pass H1 check.");
   FileWrite(file,"maturity_rules","A elapsed >480s and progress <=1/3 | B prior 24 H1 extreme exceeded by >0.25 ATR14 at W1 origin | missing allows");
#endif
   FileWrite(file,"short_age_reference","signal.at minus wave2_extreme_time; inclusive; 0 disables");
#endif
   FileWrite(file,"minimum_wave1_room_r",EffectiveMinWave1RoomR());FileWrite(file,"wave1_room_assumption",InpFixedOneRWithWave1Room?"at signal and pre-order, executable 1R TP must be at or inside the known raw W1 endpoint; no buffer":"signed executable quote to fixed W1 endpoint divided by rounded structural stop risk; zero disables");
#ifndef W33_STRUCTURE_ENTRY_COMPARISON
   FileWrite(file,"fixed_one_r_with_wave1_room",InpFixedOneRWithWave1Room);
#endif
   FileWrite(file,"obstacle_source_policy","all known swing highs and lows; source trace and W1 room separate; no claim of current importance");
   FileWrite(file,"trigger_mode",EnumToString(InpTriggerMode));FileWrite(file,"obstacle_mode",EnumToString(InpObstacleMode));FileWrite(file,"reward_r",EffectiveRewardR());
   FileWrite(file,"cancel_connected_opposite",InpCancelConnectedOpposite);
   FileWrite(file,"skip_both_connected_wave1",InpSkipBothConnectedWave1);
   FileWrite(file,"connected_pair_policy","both ON overrides old-only flag; existing shared-endpoint predicate; both unordered only; invalidate each once and release both lanes; no future evidence");
   FileWrite(file,"skip_both_confirmed_opposite",InpSkipBothConfirmedOpposite);
   FileWrite(file,"confirmed_opposite_policy","CONFIRMED_OPPOSITE_W1_CONFLICT_V1; same symbol/TF pair; both active endpoint-fixed not extension-pending; both unsubmitted/unfilled; after BOTH lower Feed updates before any order; no geometry intersection threshold");
   FileWrite(file,"confirmed_opposite_evidence","paired OPPOSITE_W1_CONFLICT snapshots plus INVALIDATE; counterpart IDs in reason; endpoints and known times in each setup; existing connected-endpoint policy kept separate");
   FileWrite(file,"connected_pair_position_policy","submitted/open prior trade protected; reverse candidate continues; post-fill opposite exit OFF in RR comparison");
   FileWrite(file,"connected_opposite_policy","new accepted opposite W1_BREAK shares the old fixed endpoint; strictly older unsubmitted candidate only; submitted/open positions preserved");
   FileWrite(file,"extend_tp_to_wave1",InpExtendTPToWave1);FileWrite(file,"tp_wave1_buffer_points",InpTPWave1BufferPoints);
   FileWrite(file,"h1_breakout_wait",InpH1BreakoutWait);FileWrite(file,"h1_wait_minutes",InpH1WaitMinutes);
   FileWrite(file,"h1_wait_rule","nearest ahead native H1 geometry <=1 original plannedR AND line at original entry decision within0.25R W1 endpoint; freeze A/B/C; full new M1 Bid close crossing; next quote, frozen original SL, fresh sizing and 1R target");
   FileWrite(file,"h1_wait_source","native H1 closed256 bars; strict2/2 pivots; first snapshot known at bootstrap; later bar observed at current tick; H4 remains diagnostic only");
   FileWrite(file,"h1_wait_cancel","max60 elapsed minutes; executable originalSL touch; engine inactive/revision/origin/timeout/connected-pair; no additional post-signal Fib-close filter");
   FileWrite(file,"h1_wait_room",InpFixedOneRWithWave1Room?"fixed 1R room checked at signal and refreshed order quote":"original minW1room check only; deliberate delayed breakout must not be vetoed by reapplying W1 room on release");
   FileWrite(file,"h1_wait_missing","ALLOW_UNAVAILABLE; no fabricated numeric zero or line; OFF still logs gate selection");
#ifdef W33_EMA_RUNNER
   FileWrite(file,"daytrade_mode",InpShortRunner?"SHORT_EMA20_LAG3_5R_ONCE_24H":"FULL_FIXED_RR_ORIGINAL_SL_24H");
#ifdef W33_EMA_SHORT_ONLY
   FileWrite(file,"runner_only",true);
#endif
   FileWrite(file,"lock_r",InpLockR);
#else
   FileWrite(file,"daytrade_mode","FULL_FIXED_RR_ORIGINAL_SL_24H");
#endif
   FileWrite(file,"partial_at_r",InpPartialAtR);
   FileWrite(file,"skip_h1_low_efficiency",InpSkipH1LowEfficiency);FileWrite(file,"h1_er_definition","NATIVE_H1_CLOSED_ER12_025_V1");
   FileWrite(file,"h1_er_lookback",12);FileWrite(file,"h1_er_close_count",13);FileWrite(file,"h1_er_threshold",0.25);
   FileWrite(file,"h1_er_source","CopyRates native PERIOD_H1 shift1 13 observed CLOSED bars; each open+3600<=decision; not reconstructed M5; past pre-start history may be used");
   FileWrite(file,"h1_er_math","ER=abs(last-first)/sum12abs(close[i]-close[i-1]); roundtrip=1-ER; not reversal count; not direction predictor");
   FileWrite(file,"h1_er_missing_policy","ALLOW with explicit unavailable reason including ZERO_PATH; never impute ER=0");
   FileWrite(file,"h1_er_gaps","13 observed bars; session gaps and price jumps included; gap count and span reported; no extra veto");
   FileWrite(file,"h1_er_numerical_edge","ER<=0.25+1e-12; numerical boundary only; no threshold optimization");
   FileWrite(file,"step_sl",InpStepSL);FileWrite(file,"step_start_r",InpStepStartR);FileWrite(file,"step_size_r",InpStepSizeR);FileWrite(file,"step_lag_r",InpStepLagR);
   FileWrite(file,"max_hold_hours",InpMaxHoldHours);FileWrite(file,"close_before_weekend",InpCloseBeforeWeekend);FileWrite(file,"weekend_buffer_minutes",InpWeekendBufferMinutes);
   FileWrite(file,"time_exit_policy","FIRST actual fill millisecond +24 elapsed hours, first executable tick; no weekend early exit in this experiment");
#ifdef W33_EMA_RUNNER
#ifdef W33_EMA_SHORT_ONLY
   FileWrite(file,"fixed_tp","only short with falling EMA20, full 5R");
#else
   FileWrite(file,"fixed_tp",InpShortRunner?"falling EMA shorts 5R, others 1R":"all 1R");
#endif
#else
   FileWrite(file,"fixed_tp",InpFixedOneRWithWave1Room?"full volume; fixed 1R from actual weighted fill to original SL; round outward to symbol tick, verify broker TP":"W1_CAP_ONLY_V1; base=actualweightedfill+direction*originalSLrisk*InpRewardR; nearer frozen W1 target caps base; broker confirmation required; original SL unchanged");
#endif
   FileWrite(file,"scale_out",InpScaleOut);FileWrite(file,"scale_out_policy","DISABLED_BY_INIT_GUARD; full-position requested RR only");
   FileWrite(file,"scale_out_small_volume","NORMAL_RISK_VOLUME_DOWN; no even-half sizing requirement");
#ifdef W33_EMA_RUNNER
   FileWrite(file,"scale_out_break_even",InpShortRunner?"NO_PARTIAL; one SL adjustment at 1R":"NO_PARTIAL; original SL");
#else
   FileWrite(file,"scale_out_break_even","NO_PARTIAL_NO_BE_NO_STEP; original SL immutable");
#endif
   FileWrite(file,"tp_wave1_policy",InpFixedOneRWithWave1Room?"fixed signal-known W1 endpoint gates entry only; inclusive 1R, no W1 buffer or TP cap":"W1_CAP_ONLY_V1; no extension; freeze signal-known peak/order-spread buffer; cap current actual-fill requestedRR; original SL unchanged; fill-cross retained until quote reaches");
   FileWrite(file,"cap_tp_at_wave1",EffectiveCapTPAtWave1());
   FileWrite(file,"reduce_high_relative_cost_risk",InpReduceHighRelativeCostRisk);
   FileWrite(file,"relative_cost_threshold",DoubleToString(InpRelativeCostThreshold,16));
   FileWrite(file,"high_relative_cost_multiplier",DoubleToString(InpHighRelativeCostMultiplier,16));
   FileWrite(file,"relative_cost_formula","final pre-order spread_points / originalSL risk_points; strict > threshold; budget scaled BEFORE lot-floor; no new SLTP or exclusion");
   FileWrite(file,"cost_contract_initial_fingerprint",g_cost_initial_hash);
   FileWrite(file,"cost_contract_shared_file",g_cost_guard);
   FileWrite(file,"cost_contract_shared_status",g_cost_guard_status);
   FileWrite(file,"cost_contract_initial_payload",g_cost_initial);
   FileWrite(file,"cost_contract_policy","CURRENT_RUN_LOCAL_OBSERVATION_ONLY; changes and unavailable fields logged; no shared guard, no entry veto, no broker specification override; not strict paired-contract research mode");
   FileWrite(file,"commission_policy","Actual native deal charges logged; no assumed universal flat commission; historical cost fidelity not established by current observer");
   FileWrite(file,"cap_invalid_policy",InpFixedOneRWithWave1Room?"W1 cap disabled; loss of W1 room before submission skips entry; drift after fill is recorded":"ORDER invalid/nonprofitable or broker distance: explicit skip; FILL crossed: immutable target retained, executable quote crossing requests market close; no fallback");
   FileWrite(file,"risk_percent",InpRiskPercent);FileWrite(file,"sl_extra_points",InpSLExtraPoints);FileWrite(file,"tester_orders",InpEnableTesterOrders);
   FileWrite(file,"exit_on_opposite_wave1",InpExitOnOppositeWave1);FileWrite(file,"audit_opposite_exit_ticks",InpAuditOppositeExitTicks);
   FileWrite(file,"opposite_exit_trigger","WAVE1_PEAK_CONFIRMED known after actual fill; same upper/lower pair; sticky first opposite source");
   FileWrite(file,"opposite_exit_profit_basis","current executable bid/ask profit + booked cash + remaining swap - estimated exit commission/fee; strict >0; no SL/TP change");
   FileWrite(file,"opposite_exit_fee_estimate","remaining volume times observed negative entry commission+fee per filled volume; future fee/slippage unknown, actual net not guaranteed");
   FileWrite(file,"magic",InpMagic);FileWrite(file,"deviation_points",InpDeviationPoints);FileWrite(file,"manual_levels_display_only",InpManualLevels);
   FileWrite(file,"draw",InpDraw);FileWrite(file,"keep_objects",InpKeepObjects);FileWrite(file,"screenshots",InpScreenshots);FileWrite(file,"screenshot_limit",InpScreenshotLimit);
   FileWrite(file,"show_info_panel",InpShowInfoPanel);FileWrite(file,"diagnostic_labels",InpDiagnosticLabels);FileWrite(file,"show_swing_paths",InpShowSwingPaths);
   FileWrite(file,"readable_labels",InpReadableLabels);FileWrite(file,"label_layout_policy","display only; compact captions, full provenance in tips/logs; collision spacing from original anchors; finite leaders");
   FileWrite(file,"fixed_entry_rr_audit",InpFixedEntryRRAudit);FileWrite(file,"fixed_entry_rr_file",InpFixedEntryRRFile);
   FileWrite(file,"fixed_entry_rr_cost_policy","quote-path reference only; changed exit swap/fee unverified; native EA accounting is separate");
   FileWrite(file,"tester",MQLInfoInteger(MQL_TESTER));FileWrite(file,"visual",MQLInfoInteger(MQL_VISUAL_MODE));FileWrite(file,"terminal_build",TerminalInfoInteger(TERMINAL_BUILD));
   FileWrite(file,"chart_tf",EnumToString((ENUM_TIMEFRAMES)_Period));FileWrite(file,"point",_Point);FileWrite(file,"tick_size",SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE));
   FileWrite(file,"account_currency",AccountInfoString(ACCOUNT_CURRENCY));FileWrite(file,"symbol_currency_profit",SymbolInfoString(_Symbol,SYMBOL_CURRENCY_PROFIT));
   FileWrite(file,"symbol_calc_mode",SymbolInfoInteger(_Symbol,SYMBOL_TRADE_CALC_MODE));
   FileWrite(file,"volume_min",SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN));FileWrite(file,"volume_step",SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP));FileWrite(file,"contract_size",SymbolInfoDouble(_Symbol,SYMBOL_TRADE_CONTRACT_SIZE));
   FileWrite(file,"htf_structure",InpHTFStructure);FileWrite(file,"htf_tf1",EnumToString(InpHTFContext1));FileWrite(file,"htf_tf2",EnumToString(InpHTFContext2));
   FileWrite(file,"htf_swing_left",InpHTFSwingLeft);FileWrite(file,"htf_swing_right",InpHTFSwingRight);FileWrite(file,"htf_history_bars",InpHTFHistoryBars);
   FileWrite(file,"htf_touch_points",InpHTFTouchPoints);FileWrite(file,"htf_retest_bars",InpHTFRetestBars);FileWrite(file,"htf_forward_chart_bars",InpHTFForwardChartBars);
   FileWrite(file,"htf_labels",InpHTFLabels);FileWrite(file,"htf_source_links",InpHTFSourceLinks);FileWrite(file,"htf_keep_history",InpHTFKeepHistory);
   FileWrite(file,"htf_policy","OBSERVATION_ONLY; confirmed rising-low support/falling-high resistance; exterior endpoint-body check; bounded12-pivot pairs; 2-point provisional or independent third touch; broken explicit; W2 only");
   FileWrite(file,"htf_availability","bootstrap source history available at first update only; no historical break replay; old lines tested before new pivot feed; line known before tested source candle");
   FileWrite(file,"htf_retest_assumption","OHLC-envelope overlap with closes on breakout side; candidate only; unknown intrabar moving-line intersection");
   FileWrite(file,"htf_display","coloured projection starts at availability; optional grey source connectors are retrospective evidence; finite endpoints and current lines by default");
   FileWrite(file,"htf_channel_pairs",InpHTFChannelPairs);
   FileWrite(file,"htf_channel_pair_policy","focus: exterior support and resistance or horizontal fallback plus paired BASE/PARALLEL; same anchored geometry merged; channel quality describes BASE; no invented channel");
   FileWrite(file,"htf_channel_source_policy","real A/B base pivots, C opposite extreme; paired native checks before draw; static shared evidence once; no entry filter");
   FileWrite(file,"htf_focus_view",InpHTFFocusView);FileWrite(file,"htf_chart_breaks",InpHTFChartBreaks);
   FileWrite(file,"htf_break_markers",InpHTFBreakMarkers);FileWrite(file,"htf_break_history",InpHTFBreakHistory);
   FileWrite(file,"htf_chart_break_policy","closed chart candle before HTF update; line known before chart candle; no bootstrap/gap replay; chart marker does not confirm source TF");
   FileWrite(file,"htf_marker_policy","only frozen selected-stage lines; latest snapshot per direction; stop on setup end, extension start or fixed display horizon; no entry filter");
   FileWrite(file,"htf_wave_snapshot_history",InpHTFWaveSnapshotHistory);FileWrite(file,"htf_verify_source_points",InpHTFVerifySourcePoints);
   FileWrite(file,"htf_capture_moment",EnumToString(InpHTFCaptureMoment));
   FileWrite(file,"htf_capture_stage",W33HTFSnapshotStageLabel(InpHTFCaptureMoment));
   FileWrite(file,"htf_capture_events",InpHTFCaptureMoment==W33_HTF_W2_REVERSAL_CONFIRMED?
      "SIGNAL at actual event.at; W2 frozen by lower reversal; includes later rejected entries; no extreme-time backdating":
      "WAVE1_PEAK_CONFIRMED or WAVE1_EXTENDED_CONFIRMED at actual event.at");
   FileWrite(file,"htf_focus_reference",InpHTFCaptureMoment==W33_HTF_W2_REVERSAL_CONFIRMED?
      "signal entry reference; fallback W2 extreme if quote unavailable; all lines logged":"W1 peak; all lines logged");
   FileWrite(file,"htf_human_geometry","HUMAN_V1; ATR14=SMA(TR); tolerance=max(tick,0.05ATR14); min_anchor_bars=left+right+1; candidate_pivots=12; endpoints open@bar_time close@closed_at; touches assessed at snapshot; no future knowledge");
   FileWrite(file,"htf_static_display","source A/B dates and prices; grey retrospective connector; solid effective line from snapshot; no per-chart-bar redraw");
   FileWrite(file,"htf_csv_schema","v197: 29 columns with explicit CSV quoting; source point audit in separate 15-column CSV");
   FileWrite(file,"stops_level",SymbolInfoInteger(_Symbol,SYMBOL_TRADE_STOPS_LEVEL));FileWrite(file,"freeze_level",SymbolInfoInteger(_Symbol,SYMBOL_TRADE_FREEZE_LEVEL));
   FileClose(file);return true;
  }
int OnInit()
  {
#ifdef W33_MATURITY_1R
   ArrayResize(g_maturity_hours,0);
   if(InpShortMaxAgeMinutes!=0 || InpMaturityArm<W33_MATURITY_OFF || InpMaturityArm>W33_MATURITY_A_INSIDE ||
      InpLowerRecognition!=W33_NORMALIZED_OR_SIMPLE)return INIT_PARAMETERS_INCORRECT;
#endif
#ifdef W33_BOTH_ONE_R
   if(!MQLInfoInteger(MQL_TESTER) || _Period!=PERIOD_M1 || InpPattern!=M5_M1 ||
      !InpFixedOneRWithWave1Room || InpTriggerMode!=W33_PIVOT_BREAK ||
      InpShortMaxAgeMinutes<0 || InpMaxHoldHours!=24.0 || InpScaleOut || InpStepSL ||
      InpExitOnOppositeWave1 || InpCloseBeforeWeekend)
     {Print("BothOneR requires MT5 tester, M5/M1 pivot, fixed 1R, 24h, original SL and nonnegative age");return INIT_PARAMETERS_INCORRECT;}
   if(!BothOneRTests())return INIT_FAILED;
#endif
#ifdef W33_STRUCTURE_ENTRY_COMPARISON
   if(!MQLInfoInteger(MQL_TESTER)) {Print("Structure entry comparison requires Strategy Tester.");return INIT_FAILED;}
   if(InpEntryCutoff<=0 || InpResearchArm<W33_OLD_W1_ALLOW_SIMPLE || InpResearchArm>W33_STRUCTURAL_W1_FOUR_PIVOTS)
      return INIT_PARAMETERS_INCORRECT;
#endif
#ifdef W33_EMA_RUNNER
   if(!MQLInfoInteger(MQL_TESTER) || InpPattern!=M5_M1 || _Period!=PERIOD_M1 ||
      !MathIsValidNumber(InpLockR) || InpLockR<0 || InpLockR>=1 || !InpEnableTesterOrders)
     {Print("EMA runner requires Strategy Tester M1, M5_M1, tester orders ON and 0 <= lock < 1.");return INIT_PARAMETERS_INCORRECT;}
#endif
   if(MQLInfoInteger(MQL_TESTER) && W33RunStructuralBreakTests()!=0)
     {Print("INIT_STRUCTURAL_WAVE1_TEST_FAILED");return INIT_FAILED;}
#ifndef W33_STRUCTURE_ENTRY_COMPARISON
   if(InpLowerRecognition!=CurrentLowerRecognition())
      Print("Wave33Current v",W33_CURRENT_VERSION,": InpLowerRecognition=2 uses 1 (W33_NORMALIZED_COUNTERTREND); four lower pivots required.");
#endif
   if(MQLInfoInteger(MQL_TESTER) && W33RunRelativeCostRiskTests()!=0)
     {Print("INIT_RELATIVE_COST_RISK_TEST_FAILED");return INIT_FAILED;}
   if(!MathIsValidNumber(InpRelativeCostThreshold) || InpRelativeCostThreshold<=0 || InpRelativeCostThreshold>=1 ||
      !MathIsValidNumber(InpHighRelativeCostMultiplier) || InpHighRelativeCostMultiplier<=0 || InpHighRelativeCostMultiplier>1)
     {Print("Current risk inputs require 0<threshold<1 and 0<multiplier<=1");return INIT_PARAMETERS_INCORRECT;}
   if(MQLInfoInteger(MQL_TESTER) && W33RunWave1CapTests()!=0)
     {Print("INIT_WAVE1_CAP_TEST_FAILED");return INIT_FAILED;}
   if(MQLInfoInteger(MQL_TESTER) && W33RunRewardRatioTests()!=0)
     {Print("INIT_REWARD_RATIO_TEST_FAILED");return INIT_FAILED;}
   if(MQLInfoInteger(MQL_TESTER) && W33RunFixedEntryRRObserverTests()!=0)
     {Print("INIT_FIXED_ENTRY_RR_TEST_FAILED");return INIT_FAILED;}
   if(InpFixedEntryRRAudit && _Symbol!="XAUUSD+")
     {Print("The frozen347 audit cohort belongs to XAUUSD+ only; disable audit for other symbols");return INIT_PARAMETERS_INCORRECT;}
   if(InpFixedEntryRRAudit && (!MQLInfoInteger(MQL_TESTER) || InpFixedEntryRRFile==""))
     {Print("Fixed-entry audit requires tester and an explicit frozen FILE_COMMON cohort");return INIT_PARAMETERS_INCORRECT;}
   if(MQLInfoInteger(MQL_TESTER) && W33RunOppositeConflictTests()!=0)
     {Print("INIT_OPPOSITE_CONFLICT_TEST_FAILED");return INIT_FAILED;}
   if(InpHTFCaptureMoment!=W33_HTF_W2_REVERSAL_CONFIRMED || InpH1BreakoutWait)
     {Print("Current requires W2 capture=1 and H1BreakoutWait=false. Human geometry is observation only.");return INIT_PARAMETERS_INCORRECT;}
   if(MQLInfoInteger(MQL_TESTER) && W33HTFRunHumanCoreTests()!=0)
     {Print("INIT_HTF_HUMAN_CORE_TEST_FAILED");return INIT_FAILED;}
   if(MQLInfoInteger(MQL_TESTER) && W33HTFRunChannelSelectionTests()!=0)
     {Print("INIT_HTF_CHANNEL_SELECTION_TEST_FAILED");return INIT_FAILED;}
   if(MQLInfoInteger(MQL_TESTER) && W33H1RunBreakoutWaitTests()!=0)
     {Print("INIT_H1_BREAKOUT_WAIT_TEST_FAILED");return INIT_FAILED;}
   if((InpPattern!=M15_M5 && InpPattern!=M5_M1) || InpFixedEntryRRAudit)
     {Print("Current requires pattern M15_M5 or M5_M1; frozen-cohort observer remains OFF.");return INIT_PARAMETERS_INCORRECT;}
   if(InpScaleOut || InpStepSL || InpExtendTPToWave1 || InpExitOnOppositeWave1 || InpCloseBeforeWeekend ||
      InpH1WaitMinutes!=60 || MathAbs(InpMaxHoldHours-24.0)>1e-12)
     {Print("Current uses full volume, original SL, no partial/trail/W1 extension/opposite/weekend exit, 24h, wait60.");return INIT_PARAMETERS_INCORRECT;}
   if(InpHTFCaptureMoment!=W33_HTF_W1_CONFIRMED && InpHTFCaptureMoment!=W33_HTF_W2_REVERSAL_CONFIRMED)
     {Print("Wave33 HTF invalid capture moment");return INIT_PARAMETERS_INCORRECT;}
   if(MQLInfoInteger(MQL_TESTER) && W33HTFRunSnapshotTimingTests()!=0)
     {Print("INIT_HTF_SNAPSHOT_TIMING_TEST_FAILED");return INIT_FAILED;}
   if(InpHTFStructure && (InpHTFContext1==InpHTFContext2 || InpHTFContext1==PERIOD_CURRENT || InpHTFContext2==PERIOD_CURRENT ||
      InpHTFContext1==PERIOD_MN1 || InpHTFContext2==PERIOD_MN1 ||
      InpHTFSwingLeft<1 || InpHTFSwingRight<1 || InpHTFHistoryBars<InpHTFSwingLeft+InpHTFSwingRight+3 || InpHTFHistoryBars>2000 ||
      InpHTFForwardChartBars<1 || InpHTFForwardChartBars>10000 ||
      InpHTFWaveSnapshotHistory<1 || InpHTFWaveSnapshotHistory>100 || InpHTFRetestBars<1 || InpHTFRetestBars>200 ||
      InpHTFBreakHistory<1 || InpHTFBreakHistory>64 ||
      !MathIsValidNumber(InpHTFTouchPoints) || InpHTFTouchPoints<0))
     {Print("Wave33 HTF invalid observation parameters");return INIT_PARAMETERS_INCORRECT;}
   if(MQLInfoInteger(MQL_TESTER) && W33HTFRunBreakoutPolicyTests()!=0)
     {Print("INIT_HTF_BREAKOUT_POLICY_TEST_FAILED");return INIT_FAILED;}
   if(MQLInfoInteger(MQL_TESTER) && W33HTFRunCoreTests()!=0)
     {Print("INIT_HTF_CORE_TEST_FAILED");return INIT_FAILED;}
   if(InpSwingLeft<1 || InpSwingRight<1 || InpFibMin<=0 || InpFibMax<=InpFibMin || InpFibMax>=1 || !MathIsValidNumber(EffectiveRewardR()) || EffectiveRewardR()<=0 || InpRiskPercent<=0 || InpRiskPercent>100 || InpTimeoutUpperBars<1 || InpSLExtraPoints<0 || EffectiveMinWave1RoomR()<0 || !MathIsValidNumber(InpTPWave1BufferPoints) || InpTPWave1BufferPoints<0 || !MathIsValidNumber(InpPriorContextBandFraction) || InpPriorContextBandFraction<0 || InpPriorContextBandFraction>1)
     {Print("Wave33 INIT_PARAMETERS_INCORRECT: check swings, Fib, RR, risk, timeout and SL/room inputs.");return INIT_PARAMETERS_INCORRECT;}
   g_day_config.enable_step=InpStepSL;g_day_config.start_r=InpStepStartR;g_day_config.step_r=InpStepSizeR;g_day_config.lag_r=InpStepLagR;g_day_config.max_hold_hours=InpMaxHoldHours;
   if(!W33DayTradeConfigValid(g_day_config) || !MathIsValidNumber(InpPartialAtR) || InpPartialAtR<=0 || (InpScaleOut && InpStepStartR<=InpPartialAtR) || InpObstacleMode!=DISPLAY_ONLY || InpSkipPriorLevelRetest || InpWeekendBufferMinutes<1 || InpWeekendBufferMinutes>120)
     {Print("Wave33 DayTrade invalid: maxHold (0,24], valid steps, partial R>0 and step start>partial R, obstacle DISPLAY_ONLY, prior skip OFF, weekend buffer 1..120");return INIT_PARAMETERS_INCORRECT;}
   bool optimizing=(bool)MQLInfoInteger(MQL_OPTIMIZATION);
   if(optimizing && !InpAllowTesterBatchRuns)
     {Print("Wave33 INIT_BATCH_DISABLED: Market Watch all-symbol runs also use optimization mode. Set InpAllowTesterBatchRuns=true.");return INIT_FAILED;}
   g_tag=InpRunTag;if(g_tag=="")return INIT_PARAMETERS_INCORRECT;
   StringReplace(g_tag,"/","_");StringReplace(g_tag,"\\","_");StringReplace(g_tag,":","_");
   g_input_hash=RunInputHash();
   if(optimizing)
     {
      string requested=g_tag,problem="";
      string context=W33Hash(TerminalInfoString(TERMINAL_DATA_PATH)+"|"+g_input_hash+"|"+EnumToString((ENUM_TIMEFRAMES)_Period));
      if(!W33ReserveBatchRunTag(requested,_Symbol,context,g_tag,g_run_claim,problem))
        {Print("Wave33 INIT_BATCH_TAG_FAILED symbol=",_Symbol," ",problem);return INIT_FAILED;}
     }
   else if(FileIsExist(g_tag+"_events.csv",FILE_COMMON))
      g_tag+="_"+IntegerToString((long)TimeLocal())+"_"+IntegerToString((long)GetTickCount());
   Print("Wave33 resolved run tag: ",g_tag);
   if(MQLInfoInteger(MQL_TESTER) && W33RunH1EfficiencyTests(g_tag)!=0)
     {Print("INIT_H1_EFFICIENCY_POLICY_TEST_FAILED");return INIT_FAILED;}
   g_upper=InpPattern==M15_M5?PERIOD_M15:PERIOD_M5;g_lower=InpPattern==M15_M5?PERIOD_M5:PERIOD_M1;
   g_frames[0]=PERIOD_H1;g_frames[1]=PERIOD_M15;g_frames[2]=PERIOD_M5;g_frames[3]=PERIOD_M1;
   for(int i=0;i<4;i++)
     {
      ResetLastError();g_lastOpen[i]=iTime(_Symbol,g_frames[i],0);
      if(g_lastOpen[i]==0){Print("Wave33 INIT_HISTORY_NOT_READY symbol=",_Symbol," tf=",EnumToString(g_frames[i])," error=",GetLastError());return INIT_FAILED;}
     }
   g_engine.Configure(g_upper,g_lower,InpSwingLeft,InpSwingRight,InpFibMin,InpFibMax,InpTimeoutUpperBars,InpRejectDeepFib,InpRequireFibTouch);
   g_engine.Reset(_Symbol);g_engine.SetTriggerMode(InpTriggerMode);g_engine.SetPoint(_Point);g_engine.SetLifecyclePolicy(InpStrictWaveLifecycle);
   g_engine.SetStructuralWave1Policy(CurrentStructuralWave1());
   g_engine.SetLowerRecognition(CurrentLowerRecognition());
   g_engine.SetDeepFibClosePolicy(InpRejectDeepFibClose);
   g_engine.SetWave1ExtensionPolicy(InpExtendWave1BeforeFib);
   g_engine.SetConnectedOppositePolicy(InpCancelConnectedOpposite);
   g_engine.SetConnectedPairPolicy(InpSkipBothConnectedWave1);
   g_engine.SetConfirmedOppositePolicy(InpSkipBothConfirmedOpposite);
   g_effective_draw=InpDraw && !optimizing;
   ResetLastError();
   if(!g_ledger.Open(g_tag)){Print("Wave33 INIT_LEDGER_OPEN_FAILED symbol=",_Symbol," tag=",g_tag," error=",GetLastError());return INIT_FAILED;}
   if(!Wave1CapOpen())return INIT_FAILED;
   if(!W33CostOpen(g_tag,InpRunTag) || !RelativeRiskOpen())return INIT_FAILED;
   if(!Config())return INIT_FAILED;
   if(InpAuditOppositeExitTicks)
     {
      g_exit_tick_file=FileOpen(g_tag+"_opposite_ticks.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
      if(g_exit_tick_file==INVALID_HANDLE){Print("Wave33 INIT_TICK_AUDIT_OPEN_FAILED symbol=",_Symbol," tag=",g_tag," error=",GetLastError());g_ledger.Close();return INIT_FAILED;}
      FileWrite(g_exit_tick_file,"setup_id","known_at","tick_time_msc","tick_order","knowledge_order","position_ticket","position_id","bid","ask","volume",
         "quote_profit","booked_cash","remaining_swap","entry_cost_rate","estimated_exit_cost","net_estimate","request_pending","attempts","status","opposite_setup_id");
     }
   g_prefix="W33_"+W33Hash(g_tag)+"_"+IntegerToString((int)InpPattern)+"_";
   g_display.Init(g_prefix,g_effective_draw);ZeroMemory(g_last);
   g_display.ConfigureReadability(InpReadableLabels);
#ifndef W33_STRUCTURE_ENTRY_COMPARISON
   g_display.ConfigureVideoEvidence(g_effective_draw && (!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_VISUAL_MODE)),EffectiveMinWave1RoomR());
#endif
   if(!g_htf.Open(g_tag,g_prefix,InpHTFStructure,g_effective_draw && InpHTFDraw,InpHTFContext1,InpHTFContext2,
      InpHTFSwingLeft,InpHTFSwingRight,InpHTFHistoryBars,InpHTFForwardChartBars,InpHTFTouchPoints,InpHTFRetestBars,
      InpHTFLabels,InpHTFSourceLinks,InpHTFKeepHistory,InpHTFFocusView,InpHTFChartBreaks,InpHTFBreakMarkers,InpHTFBreakHistory,InpHTFWaveSnapshotHistory,InpHTFVerifySourcePoints,InpHTFCaptureMoment,InpHTFChannelPairs))
     {Print("INIT_HTF_OBSERVER_OPEN_FAILED");return INIT_FAILED;}
   if(!g_chop.Open(g_tag,g_prefix,g_lower,InpChopDiagnostic,g_effective_draw && InpChopLabels,InpSkipChoppyWave1))
     {Print("Wave33 INIT_CHOP_CSV_OPEN_FAILED tag=",g_tag," error=",GetLastError());g_ledger.Close();return INIT_FAILED;}
   if(!g_prior.Open(g_tag,g_prefix,InpPriorContext,g_effective_draw,InpSkipPriorLevelRetest,InpPriorContextBandFraction))
     {Print("Wave33 INIT_CONTEXT_CSV_OPEN_FAILED tag=",g_tag," error=",GetLastError());g_chop.Close();g_ledger.Close();return INIT_FAILED;}
#ifdef W33_EMA_RUNNER
#ifdef W33_EMA_SHORT_ONLY
   if(!RunnerEligibilityTests()){Print("RUNNER_GATE_TEST_FAILED");return INIT_FAILED;}
#endif
   if(!RunnerOpen())return INIT_FAILED;
#endif
   if(!ScaleOutOpen()){Print("Wave33 INIT_SCALEOUT_OR_RAW_DEALS_OPEN_FAILED tag=",g_tag," error=",GetLastError());return INIT_FAILED;}
   if(!DayTradeOpen())return INIT_FAILED;
   if(!H1EfficiencyOpen() || !H1WaitOpen())return INIT_FAILED;
   if(!g_rr_observer.Open(g_tag,InpFixedEntryRRFile,EffectiveRewardR(),InpFixedEntryRRAudit))
     {Print("INIT_FIXED_ENTRY_RR_OBSERVER_OPEN_FAILED");return INIT_FAILED;}
   g_display.SetFrames(g_upper,g_lower);
   g_display.ConfigureVisuals(InpShowInfoPanel,InpDiagnosticLabels,InpShowSwingPaths);g_display.SetTriggerMode(InpTriggerMode);
   string levels[];int count=StringSplit(InpManualLevels,';',levels);
   for(int j=0;g_effective_draw && j<count;j++)
     {
      double p=StringToDouble(levels[j]);if(p<=0)continue;
      string name=g_prefix+"MANUAL_DISPLAY_ONLY_"+IntegerToString(j);
      ObjectCreate(0,name,OBJ_TREND,0,TimeCurrent(),p,TimeCurrent()+12*PeriodSeconds(g_lower),p);ObjectSetInteger(0,name,OBJPROP_RAY_RIGHT,false);
      ObjectSetInteger(0,name,OBJPROP_RAY_LEFT,false);ObjectSetInteger(0,name,OBJPROP_COLOR,clrViolet);
      ObjectSetString(0,name,OBJPROP_TOOLTIP,"MANUAL DISPLAY ONLY known since "+W33Time(TimeCurrent()));
     }
   Print("Wave33 starts without historical setup replay; warm-up pivots accrue prospectively. Tester orders ",InpEnableTesterOrders," visual ",MQLInfoInteger(MQL_VISUAL_MODE));
   W33Setup initial;ZeroMemory(initial);initial.symbol=_Symbol;initial.upper_tf=g_upper;initial.lower_tf=g_lower;initial.state=SEARCH_STRUCTURE;
   Emit(initial,"INIT","OBSERVATION","SEARCH_STRUCTURE | prospective warmup | max(stops,freeze) SL buffer | manual display only");
   g_ready=true;return INIT_SUCCEEDED;
  }
#ifdef W33_BOTH_ONE_R
// This tester runs on M1. All source periods are whole minutes, and their
// readers consume closed candles only. Never cache a failed boundary read.
bool BothSourcesCurrent(const datetime now)
  {
   if(!g_h1_wait_source_ready || g_h1_wait_source_open<=0 ||
      now<g_h1_wait_source_open || now>=g_h1_wait_source_open+3600)return false;
   for(int f=0;f<4;f++)
      if(g_lastOpen[f]<=0 || now<g_lastOpen[f] || now>=g_lastOpen[f]+PeriodSeconds(g_frames[f]))return false;
   return g_htf.CurrentAt(now);
  }
#endif
void OnTick()
  {
#ifdef W33_EMA_RUNNER
   if(!g_ready)return;
   g_tick_order++;
   RunnerTick();
   // H1 wait and cohort audit are disabled by OnInit. Poll all closed frames on the first M1 tick.
   static datetime last_minute=0;
   datetime minute=TimeCurrent()/60;
   if(minute==last_minute)return;
   UpdateH1WaitSource();g_htf.Update(TimeCurrent());FeedClosed();
   if(g_lastOpen[3]/60==minute)last_minute=minute;
#else
   if(!g_ready)return;
   datetime now=TimeCurrent();
   bool poll=true;
#ifdef W33_BOTH_ONE_R
   static datetime processed_minute=-1;
   poll=(now/60!=processed_minute);
#endif
   if(poll){UpdateH1WaitSource();g_htf.Update(now);}
   g_tick_order++;
#ifdef W33_BOTH_ONE_R
   // This variant rejects H1 waits and weekend exits at initialization.
   // Orders and fills still arrive through OnTradeTransaction.
   if(!poll && !InpFixedEntryRRAudit && !InpShowInfoPanel && !InpReadableLabels &&
      !InpH1BreakoutWait && !InpCloseBeforeWeekend && PositionsTotal()==0)return;
#endif
   int first,limit;
   TickPositionRange(first,limit);
   if(first<limit)DayTradeReconcile(first,limit);
   if(first<limit || InpCloseBeforeWeekend)ManageDayTradeTimeExits(first,limit);
   if(InpFixedEntryRRAudit)
     {MqlTick cohortTick;if(SymbolInfoTick(_Symbol,cohortTick))g_rr_observer.Tick(cohortTick);}
   if(poll)
     {
      FeedClosed();
#ifdef W33_BOTH_ONE_R
      processed_minute=BothSourcesCurrent(now) ? now/60 : -1;
#endif
     }
   if(InpH1BreakoutWait)ProcessH1Waits();
   // Time exits and new orders may have changed the terminal's positions.
   TickPositionRange(first,limit);
   if(first<limit)ReconcileRewardRatio(first,limit);
#endif
   static datetime last=0;if(last!=TimeCurrent()){last=TimeCurrent();Panel();if(InpReadableLabels)g_display.Layout(g_htf.TakeLayoutDirty());}
  }
void OnChartEvent(const int id,const long &lparam,const double &dparam,const string &sparam)
  {if(g_ready && InpReadableLabels && id==CHARTEVENT_CHART_CHANGE)g_display.Layout(true);}
void OnTradeTransaction(const MqlTradeTransaction &trans,const MqlTradeRequest &request,const MqlTradeResult &result)
  {
   if(g_ready && trans.type==TRADE_TRANSACTION_REQUEST && request.magic==InpMagic && request.symbol==_Symbol)
     {
      HandleDayPartialRequest(request,result);DayTradeRequestResult(request,result);
      for(int i=0;i<ArraySize(g_records);i++)
         if(g_records[i].opposite.request_pending && result.request_id==g_records[i].close_request_id)
           {
            if(!AcceptedDeal(result.retcode))CloseOppositeRejected(i,"TRADE_TRANSACTION_REQUEST "+IntegerToString((int)result.retcode)+" "+result.comment);
            else if(result.order>0){g_records[i].close_order_ticket=result.order;g_records[i].setup.opposite_close_order_ticket=result.order;}
           }
     }
   if(!g_ready || trans.type!=TRADE_TRANSACTION_DEAL_ADD || !HistoryDealSelect(trans.deal))return;
   if(SeenExecutionDeal(trans.deal))return;
   if(HistoryDealGetString(trans.deal,DEAL_SYMBOL)!=_Symbol || (ulong)HistoryDealGetInteger(trans.deal,DEAL_MAGIC)!=InpMagic)return;
   ulong pos=(ulong)HistoryDealGetInteger(trans.deal,DEAL_POSITION_ID);
   ENUM_DEAL_ENTRY entry=(ENUM_DEAL_ENTRY)HistoryDealGetInteger(trans.deal,DEAL_ENTRY);
   int index=-1;
   for(int i=0;i<ArraySize(g_records);i++)if(g_records[i].position_id==pos && pos>0){index=i;break;}
   if(index<0 && entry==DEAL_ENTRY_IN)
      for(int i=ArraySize(g_records)-1;i>=0;i--)if(g_records[i].pending){index=i;break;}
   if(index<0)return;
   W33CostObserve("DEAL",g_records[index].setup.setup_id);
   RememberExecutionDeal(trans.deal);WriteExecutionDeal(index,trans.deal);
   W33Setup s=g_records[index].setup;
   double price=HistoryDealGetDouble(trans.deal,DEAL_PRICE),volume=HistoryDealGetDouble(trans.deal,DEAL_VOLUME);
   datetime when=(datetime)HistoryDealGetInteger(trans.deal,DEAL_TIME);
   g_records[index].net_cash+=HistoryDealGetDouble(trans.deal,DEAL_PROFIT)+HistoryDealGetDouble(trans.deal,DEAL_COMMISSION)+HistoryDealGetDouble(trans.deal,DEAL_SWAP)+HistoryDealGetDouble(trans.deal,DEAL_FEE);
   if(entry==DEAL_ENTRY_IN)
     {
      if(g_records[index].fill_order_key==0)g_records[index].fill_order_key=++g_knowledge_order;
      g_records[index].entry_costs+=MathMax(0,-HistoryDealGetDouble(trans.deal,DEAL_COMMISSION))+MathMax(0,-HistoryDealGetDouble(trans.deal,DEAL_FEE));
      g_records[index].position_id=pos;double prior=g_records[index].filled_volume;
      g_last_fill_record=index;
      g_records[index].entry_order_ticket=(ulong)HistoryDealGetInteger(trans.deal,DEAL_ORDER);
      s.entry_price=(s.entry_price*prior+price*volume)/(prior+volume);g_records[index].filled_volume+=volume;
      long fillMSC=(long)HistoryDealGetInteger(trans.deal,DEAL_TIME_MSC);
      if(g_records[index].day_first_fill_msc==0 || fillMSC<g_records[index].day_first_fill_msc)g_records[index].day_first_fill_msc=fillMSC;
      s.fill_at=(datetime)(g_records[index].day_first_fill_msc/1000);s.risk_points=MathAbs(s.entry_price-s.sl_price)/_Point;s.entry_status="FILLED";s.state=POSITION_TRACKING;
      s.actual_rr=s.risk_points>0?s.direction*(s.tp_price-s.entry_price)/(s.risk_points*_Point):0; // Request TP drift; native confirmation reconciles to fill R.
      // A fill may differ from the checked executable quote. Record the actual
      // room without pretending an already-filled order was rejected.
      bool preOrderRejected=s.wave1_room_rejected;
      bool fillRoom;
      if(InpFixedOneRWithWave1Room)
        {
         double tick=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);if(tick<=0)tick=_Point;
         string fillRoomReason="";
         W33RewardTarget(s.entry_price,g_records[index].initial_sl_price,s.direction,1.0,tick,_Digits,s.tp_rr_price);
         fillRoom=W33CheckFixedOneRRoom(s,s.tp_rr_price,TimeCurrent(),fillRoomReason);
        }
      else fillRoom=W33CheckWave1Room(s,EffectiveMinWave1RoomR());
      s.wave1_room_rejected=preOrderRejected;
      if(!fillRoom)Emit(s,"FILL_ROOM_DRIFT","MEASUREMENT","actual fill room below pre-order minimum");
      double risk=0;
      if(OrderCalcProfit(s.direction>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL,_Symbol,g_records[index].filled_volume,s.entry_price,g_records[index].initial_sl_price,risk))
         g_records[index].initial_risk_money=MathAbs(risk);
      else Emit(s,"RISK_RECALC_FAILED","MEASUREMENT","fill risk uses pre-order estimate error="+IntegerToString(GetLastError()));
      s.execution_net_cash=g_records[index].net_cash;s.execution_initial_risk_money=g_records[index].initial_risk_money;s.execution_position_id=pos;
      g_records[index].pending=false;
#ifdef W33_EMA_RUNNER
      g_runner_index=index;
      RunnerLog(index,"FILL","");
#endif
      Wave1CapFillObservation(index,s);
      RelativeRiskLog(index,s,"FILL");
      g_engine.MarkExecution(s.setup_id,true,TimeCurrent());Emit(s,"FILL","OBSERVATION","position filled");
     }
   else if(entry==DEAL_ENTRY_OUT || entry==DEAL_ENTRY_OUT_BY)
     {
      g_records[index].exit_volume+=volume;
      bool closed=g_records[index].exit_volume>=g_records[index].filled_volume-HalfExecutionTolerance(index);
      s.exit_at=when;s.exit_price=price;s.exit_deal_reason=EnumToString((ENUM_DEAL_REASON)HistoryDealGetInteger(trans.deal,DEAL_REASON));
      ulong dealOrder=(ulong)HistoryDealGetInteger(trans.deal,DEAL_ORDER);
      bool scaleDeal=AccountDayPartialDeal(index,trans.deal,volume);
      // Transaction delivery order is not guaranteed. A deal can arrive before
      // the REQUEST callback that supplies a previously unassigned order ticket.
      if(g_records[index].opposite.request_pending && g_records[index].close_order_ticket==0 &&
         (StringFind(HistoryDealGetString(trans.deal,DEAL_COMMENT),"W33_OPPOSITE_W1_PROFIT")==0 ||
          StringFind(HistoryOrderGetString(dealOrder,ORDER_COMMENT),"W33_OPPOSITE_W1_PROFIT")==0))
         g_records[index].close_order_ticket=dealOrder;
      bool oppositeDeal=g_records[index].close_order_ticket>0 && dealOrder==g_records[index].close_order_ticket;
      if(StringFind(HistoryDealGetString(trans.deal,DEAL_COMMENT),"W33_FIXED_RR_FILL_DRIFT")==0)
        {g_records[index].day_close_reason="FIXED_RR_TP_FILL_DRIFT";DayTradeRegisterClose(index,dealOrder);}
      if(StringFind(HistoryDealGetString(trans.deal,DEAL_COMMENT),"W33_W1_CAP_FILL_DRIFT")==0)
        {g_records[index].day_close_reason="W1_CAP_TP_FILL_DRIFT";DayTradeRegisterClose(index,dealOrder);}
      bool dayDeal=DayTradeAccountCloseDeal(index,trans.deal,dealOrder);
      s.exit_reason=dayDeal?g_records[index].day_close_reason:(oppositeDeal?"OPPOSITE_WAVE1_PROFIT":(scaleDeal?"DAY_PARTIAL_TP1":s.exit_deal_reason));
      s.realized_r=g_records[index].initial_risk_money>0?g_records[index].net_cash/g_records[index].initial_risk_money:0;
      s.execution_net_cash=g_records[index].net_cash;s.execution_initial_risk_money=g_records[index].initial_risk_money;s.execution_position_id=pos;
      s.opposite_close_order_ticket=g_records[index].close_order_ticket;
      s.entry_status=closed?"CLOSED":"PARTIAL_EXIT";
      RelativeRiskLog(index,s,closed?"EXIT":"PARTIAL_EXIT");
      Emit(s,closed?"EXIT":"PARTIAL_EXIT","OBSERVATION",s.exit_reason);
      g_records[index].setup=s;
      if(scaleDeal)DayPartialEvent(index,"DAY_PARTIAL_FILLED","deal="+(string)trans.deal+" volume="+DoubleToString(volume,8)+" confirmed="+DoubleToString(g_records[index].scale.confirmed_closed_volume,8));
#ifdef W33_EMA_RUNNER
      if(closed && g_runner_index==index){RunnerLog(index,"EXIT",s.exit_reason);g_runner_index=-1;}
#endif
      if(closed){g_engine.MarkExecution(s.setup_id,false,TimeCurrent());W33ResolveOppositeExitRequest(g_records[index].opposite,false);}
     }
   // MarkExecution queues observations at the actual callback time. Publish
   // them now: a fast SL/TP may arrive before the next closed candle, and
   // deferring the fill acknowledgement would backdate rows after that EXIT.
   g_records[index].setup=s;DayTradeAfterDeal(index,entry);
   if(entry==DEAL_ENTRY_IN)DayPartialEnsure(index);
   if(entry==DEAL_ENTRY_OUT || entry==DEAL_ENTRY_OUT_BY)DayPartialDraw(index,"UPDATE");Drain();Panel();g_display.Layout();
  }
void OnDeinit(const int reason)
  {
#ifdef W33_EMA_RUNNER
   if(g_runner_file!=INVALID_HANDLE)FileClose(g_runner_file);
#endif
   Wave1CapClose();
   g_rr_observer.Close();
   for(int i=0;i<ArraySize(g_records);i++)if(g_records[i].h1_wait.active)
      H1WaitLog(i,"WAIT_TEST_END_CENSORED","tester/EA stopped before a wait decision");
   H1WaitClose();g_htf.Close(InpKeepObjects);
   if(!g_ready)
     {
      H1EfficiencyClose();DayTradeClose();ScaleOutCloseFiles();
      g_prior.Close();g_chop.Close();g_ledger.Close();if(g_exit_tick_file!=INVALID_HANDLE){FileClose(g_exit_tick_file);g_exit_tick_file=INVALID_HANDLE;}
      RelativeRiskClose();W33CostClose();
      W33ReleaseBatchRunTag(g_run_claim);return;
     }
   Drain();
   for(int d=-1;d<=1;d+=2)
     {
      W33Setup s;g_engine.GetActive(d,s);if(s.setup_id=="" || !s.active)continue;
      MergeExecution(s);Emit(s,"TEST_END","OBSERVATION","CENSORED_AT_STOP reason="+IntegerToString(reason));
     }
   g_prior.Close();g_chop.Close();g_ledger.Close();if(g_exit_tick_file!=INVALID_HANDLE){FileClose(g_exit_tick_file);g_exit_tick_file=INVALID_HANDLE;}
   H1EfficiencyClose();DayTradeClose();ScaleOutCloseFiles();
   W33ReleaseBatchRunTag(g_run_claim);
   RelativeRiskClose();W33CostClose();
   if(!InpKeepObjects){g_prior.Clear();g_chop.Clear();g_display.Clear();}ChartRedraw();g_ready=false;
  }
