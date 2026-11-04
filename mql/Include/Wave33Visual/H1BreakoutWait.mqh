#ifndef WAVE33_H1_BREAKOUT_WAIT_MQH
#define WAVE33_H1_BREAKOUT_WAIT_MQH
#include "HTFBreakoutPolicy.mqh"

// Pure entry-delay policy. No history, clock, chart or trading API calls.
// Distances always use the ORIGINAL executable entry and original planned SL.
// The adapter owns setup invalidation, submission, and terminal wait outcomes.
#define W33_H1_BREAKOUT_WAIT_VERSION "H1_W1_NEAR_BREAKOUT_WAIT_V1"

struct W33H1WaitSelection
  {
   bool available,blocked;
   W33HTFLine line;
   double level,room_r;
   string reason;
  };

struct W33H1WaitState
  {
   bool active;
   int direction;
   W33HTFLine line;
   datetime armed_at,deadline,last_bar_close;
   double original_entry,original_sl,original_risk;
  };

int W33H1WaitFamilyRank(const string kind)
  {
   if(kind=="TREND_HIGH" || kind=="TREND_LOW")return 0;
   if(kind=="CHANNEL_BASE" || kind=="CHANNEL_PARALLEL")return 1;
   if(kind=="HORIZONTAL_HIGH" || kind=="HORIZONTAL_LOW")return 2;
   return 3;
  }

bool W33H1WaitLineValid(const W33HTFLine &line,const datetime at,double &level)
  {
   level=0;
   return line.tf==PERIOD_H1 && W33H1WaitFamilyRank(line.kind)<3 &&
      at>0 && line.known_at>0 && line.known_at<=at &&
      line.t1<=line.known_at && line.t2<=line.known_at &&
      W33HTFLineValue(line,at,level);
  }

W33H1WaitSelection W33SelectH1Wait(const W33HTFLine &lines[],const int direction,
                                  const double entry,const double sl,const double w1peak,
                                  const datetime at)
  {
   W33H1WaitSelection result;ZeroMemory(result);result.room_r=-1;
   result.reason="H1_UNAVAILABLE_ALLOW";
   if((direction!=1 && direction!=-1) || at<=0 ||
      !W33HTFValidPrice(entry) || !W33HTFValidPrice(sl) || !W33HTFValidPrice(w1peak))
     {result.reason="INVALID_ORIGINAL_PLAN";return result;}
   double risk=direction*(entry-sl);
   if(!MathIsValidNumber(risk) || risk<=0)
     {result.reason="INVALID_ORIGINAL_PLAN";return result;}
   bool found=false;double nearest=DBL_MAX;int nearest_rank=4;
   for(int i=0;i<ArraySize(lines);i++)
     {
      double level=0;if(!W33H1WaitLineValid(lines[i],at,level))continue;
      result.available=true;
      double distance=direction*(level-entry);
      if(!MathIsValidNumber(distance) || distance<=0)continue;
      int rank=W33H1WaitFamilyRank(lines[i].kind);
      // Exact distance ties cover same-geometry aliases without double voting.
      // Do not use a price tolerance to replace a genuinely nearer obstacle.
      bool better=!found || distance<nearest ||
         (distance==nearest && (rank<nearest_rank ||
          (rank==nearest_rank && StringCompare(lines[i].id,result.line.id)<0)));
      if(!better)continue;
      found=true;nearest=distance;nearest_rank=rank;result.line=lines[i];result.level=level;
     }
   if(!result.available)return result;
   if(!found){result.reason="NO_H1_AHEAD";return result;}
   result.room_r=nearest/risk;
   if(nearest>risk){result.reason="NEAREST_H1_BEYOND_1R";return result;}
   if(MathAbs(result.level-w1peak)>0.25*risk)
     {result.reason="NEAREST_H1_NOT_NEAR_W1";return result;}
   result.blocked=true;result.reason="H1_W1_NEAR_WAIT";return result;
  }

bool W33ArmH1Wait(W33H1WaitState &state,const W33H1WaitSelection &selection,
                  const int direction,const double entry,const double sl,
                  const datetime at,const int wait_minutes)
  {
   // Failed arming is terminally inactive, never a partly initialized wait.
   ZeroMemory(state);
   if(!selection.available || !selection.blocked || (direction!=1 && direction!=-1) ||
      !W33HTFValidPrice(entry) || !W33HTFValidPrice(sl) || at<=0 || wait_minutes<=0)return false;
   double level=0;if(!W33H1WaitLineValid(selection.line,at,level))return false;
   double risk=direction*(entry-sl),distance=direction*(level-entry);
   if(!MathIsValidNumber(risk) || risk<=0 || !MathIsValidNumber(distance) ||
      distance<=0 || distance>risk)return false;
   datetime deadline=(datetime)((long)at+(long)wait_minutes*60);
   if(deadline<=at)return false;
   state.active=true;state.direction=direction;state.line=selection.line;
   state.armed_at=at;state.deadline=deadline;state.last_bar_close=0;
   state.original_entry=entry;state.original_sl=sl;state.original_risk=risk;
   return true;
  }

string W33H1WaitQuoteCancel(const W33H1WaitState &state,const datetime now,
                           const double bid,const double ask)
  {
   if(!state.active)return "";
   // The expiry wins a simultaneous expiry/stop/breakout decision.
   if(now>=state.deadline)return "H1_WAIT_EXPIRED";
   if(now<state.armed_at || (state.direction!=1 && state.direction!=-1) ||
      !W33HTFValidPrice(state.original_sl))return "H1_WAIT_INVALID_STATE";
   if(!W33HTFValidPrice(bid) || !W33HTFValidPrice(ask) || ask<bid)return "H1_WAIT_INVALID_QUOTE";
   // This is the executable liquidation side, unlike the Bid source candles.
   if(state.direction>0 ? bid<=state.original_sl : ask>=state.original_sl)
      return "H1_WAIT_INITIAL_SL_TOUCHED";
   return "";
  }

bool W33ObserveH1Wait(W33H1WaitState &state,const W33HTFBar &bar,
                     const double previous_close,const datetime previous_closed_at)
  {
   if(!state.active || (state.direction!=1 && state.direction!=-1) ||
      bar.time<state.armed_at || bar.closed_at-bar.time!=60 ||
      bar.known_at<bar.closed_at || bar.known_at>=state.deadline ||
      bar.closed_at<=state.last_bar_close || previous_closed_at!=bar.time ||
      !W33HTFValidPrice(previous_close) || !W33HTFValidPrice(bar.open) ||
      !W33HTFValidPrice(bar.high) || !W33HTFValidPrice(bar.low) ||
      !W33HTFValidPrice(bar.close) || bar.high<bar.low ||
      bar.high<MathMax(bar.open,bar.close) || bar.low>MathMin(bar.open,bar.close))return false;
   double level=0;if(!W33H1WaitLineValid(state.line,bar.time,level))return false;
   state.last_bar_close=bar.closed_at;
   // Caller must inspect quote cancellation BEFORE this and the current Bid
   // side after this. The crossing candle's close is never an execution price.
   // active, geometry, original SL/R and expiry remain frozen until the caller
   // has accepted/rejected the release. A returned true is not an order.
   return W33HTFClosedCross(state.line,bar,previous_close,previous_closed_at,0)==state.direction;
  }
#endif
