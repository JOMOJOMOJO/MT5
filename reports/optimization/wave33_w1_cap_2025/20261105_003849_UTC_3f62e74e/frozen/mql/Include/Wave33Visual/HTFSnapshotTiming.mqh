#ifndef WAVE33_HTF_SNAPSHOT_TIMING_MQH
#define WAVE33_HTF_SNAPSHOT_TIMING_MQH
#include "Types.mqh"

enum W33HTFSnapshotMoment
  {
   W33_HTF_W1_CONFIRMED=0,
   W33_HTF_W2_REVERSAL_CONFIRMED=1
  };

string W33HTFSnapshotStageLabel(const W33HTFSnapshotMoment moment)
  {
   if(moment==W33_HTF_W1_CONFIRMED)return "①確定時点";
   if(moment==W33_HTF_W2_REVERSAL_CONFIRMED)return "②転換確認時";
   return "";
  }

// Pure observation policy. W2's deepest closed-bar extreme stays provisional
// until the selected lower-timeframe reversal emits SIGNAL and freezes it.
// Use event.at as capture time; never backdate to wave2_extreme_time.
// Entry status, risk rejection, quote availability and order mode are not gates.
bool W33HTFShouldCapture(const W33HTFSnapshotMoment moment,const W33Event &event)
  {
   if(event.setup.setup_id=="" || (event.setup.direction!=1 && event.setup.direction!=-1) ||
      event.at<=0 || !event.setup.wave1_peak_fixed || event.setup.wave1_peak_known_at<=0 ||
      event.setup.wave1_peak_known_at>event.at)return false;
   if(moment==W33_HTF_W1_CONFIRMED)
      return event.event_type=="WAVE1_PEAK_CONFIRMED" || event.event_type=="WAVE1_EXTENDED_CONFIRMED";
   if(moment!=W33_HTF_W2_REVERSAL_CONFIRMED || event.event_type!="SIGNAL")return false;
   return event.setup.signal_emitted && event.setup.signal_known_at>0 &&
      event.setup.signal_known_at<=event.at && event.setup.wave2_extreme_time>0 &&
      event.setup.wave2_extreme_time<=event.at && MathIsValidNumber(event.setup.wave2_extreme_price) &&
      event.setup.wave2_extreme_price>0 && event.setup.wave2_extreme_known_at>0 &&
      event.setup.wave2_extreme_known_at<=event.at;
  }
#endif
