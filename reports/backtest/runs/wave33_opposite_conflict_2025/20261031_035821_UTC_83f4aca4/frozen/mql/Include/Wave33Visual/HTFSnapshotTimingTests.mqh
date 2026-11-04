#ifndef WAVE33_HTF_SNAPSHOT_TIMING_TESTS_MQH
#define WAVE33_HTF_SNAPSHOT_TIMING_TESTS_MQH
#include "HTFSnapshotTiming.mqh"

// Pure synthetic fixtures: no history, charts, files, orders, or live clock.
void W33HTFTimingCheck(const bool ok,const string name,int &checks,int &failures)
  {
   checks++;if(!ok){failures++;Print("HTF_SNAPSHOT_TIMING_TEST_FAIL ",name);}
  }

W33Event W33HTFTimingFixture()
  {
   W33Event event;ZeroMemory(event);
   event.at=D'2026.01.02 10:10';event.event_type="SIGNAL";
   event.setup.setup_id="TIMING_SYNTHETIC_LONG";event.setup.direction=1;
   event.setup.wave1_peak_fixed=true;event.setup.wave1_peak_known_at=D'2026.01.02 09:50';
   event.setup.wave2_extreme_time=D'2026.01.02 10:00';
   event.setup.wave2_extreme_known_at=D'2026.01.02 10:01';event.setup.wave2_extreme_price=155.25;
   event.setup.signal_emitted=true;event.setup.signal_known_at=event.at;
   event.setup.entry_status="DIAGNOSTIC_SIGNAL";
   return event;
  }

int W33HTFRunSnapshotTimingTests()
  {
   int checks=0,failures=0;W33Event event=W33HTFTimingFixture();
   event.event_type="WAVE1_PEAK_CONFIRMED";
   event.setup.signal_emitted=false;event.setup.signal_known_at=0;event.setup.wave2_extreme_time=0;
   event.setup.wave2_extreme_known_at=0;event.setup.wave2_extreme_price=0;
   W33HTFTimingCheck(W33HTFShouldCapture(W33_HTF_W1_CONFIRMED,event),"W1 confirmation captures before W2 or SIGNAL exists",checks,failures);
   event.event_type="WAVE1_EXTENDED_CONFIRMED";
   W33HTFTimingCheck(W33HTFShouldCapture(W33_HTF_W1_CONFIRMED,event),"extended W1 confirmation captures",checks,failures);
   event=W33HTFTimingFixture();
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W1_CONFIRMED,event),"W1 mode does not capture SIGNAL",checks,failures);
   W33HTFTimingCheck(W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"W2 selected reversal captures",checks,failures);
   event.setup.entry_status="SIGNAL_RISK_REJECTED";event.setup.entry_price=0;event.setup.risk_points=0;
   W33HTFTimingCheck(W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"risk-rejected signal without executable quote still captures",checks,failures);
   event=W33HTFTimingFixture();event.setup.direction=-1;
   W33HTFTimingCheck(W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"short direction captures symmetrically",checks,failures);
   event=W33HTFTimingFixture();event.event_type="WAVE2_EXTREME";
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"provisional W2 extreme is not reversal confirmation",checks,failures);
   event.event_type="LOWER_STRUCTURE_CONFIRMED";
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"lower structure readiness is not selected reversal",checks,failures);
   event.event_type="WAVE1_PEAK_CONFIRMED";
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"W2 mode does not capture W1",checks,failures);
   event=W33HTFTimingFixture();event.setup.setup_id="";
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"blank setup ID rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.direction=0;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"invalid direction rejected",checks,failures);
   event=W33HTFTimingFixture();event.at=0;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"zero observation time rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.wave1_peak_fixed=false;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"provisional W1 rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.wave1_peak_known_at=0;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"unknown W1 availability rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.wave1_peak_known_at=event.at+1;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"future W1 availability rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.signal_emitted=false;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"unemitted reversal rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.signal_known_at=0;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"unknown reversal availability rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.signal_known_at=event.at+1;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"future reversal availability rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.wave2_extreme_time=0;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"missing W2 source candle rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.wave2_extreme_time=event.at+1;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"future W2 source candle rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.wave2_extreme_price=0;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"zero W2 price rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.wave2_extreme_known_at=0;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"unknown W2 availability rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.wave2_extreme_known_at=event.at+1;
   W33HTFTimingCheck(!W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"future W2 availability rejected",checks,failures);
   event=W33HTFTimingFixture();event.setup.wave1_peak_known_at=event.at;event.setup.wave2_extreme_time=event.at;
   event.setup.wave2_extreme_known_at=event.at;event.setup.signal_known_at=event.at;
   W33HTFTimingCheck(W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event),"same publication time is available without backdating",checks,failures);
   W33HTFTimingCheck(!W33HTFShouldCapture((W33HTFSnapshotMoment)2,event),"unknown timing mode rejected",checks,failures);
   Print("HTF_SNAPSHOT_TIMING_TEST_RESULT checks=",checks," failures=",failures);
   return failures;
  }
#endif
