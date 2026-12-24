#ifndef WAVE33_PROTECTED_RUNNER_MQH
#define WAVE33_PROTECTED_RUNNER_MQH
// Pure quote policy. No clock, position, symbol, order or future path access.
struct W33ProtectedRunnerState
  {
   bool initialized,armed;
   int direction,stage;
   long first_fill_msc,armed_msc;
   double entry,original_sl,risk_price,trigger_price,trigger_r,peak_r,desired_sl_r,observed_sl;
  };
struct W33ProtectedRunnerSLPlan
  {bool valid,can_modify,already_protected,floor_crossed;double target_sl,quote;string reason;};
bool W33ProtectedEntryAllowed(const datetime now,const datetime cutoff)
  {return cutoff>0 && now<cutoff;}
bool W33ProtectedInit(W33ProtectedRunnerState &s,const int direction,const long first_fill_msc,
   const double entry,const double original_sl,const double frozen_trigger)
  {
   if(s.initialized || (direction!=1 && direction!=-1) || first_fill_msc<=0 ||
      !MathIsValidNumber(entry) || !MathIsValidNumber(original_sl) || !MathIsValidNumber(frozen_trigger) ||
      entry<=0 || original_sl<=0 || frozen_trigger<=0 || direction*(entry-original_sl)<=0 || direction*(frozen_trigger-entry)<=0)return false;
   s.initialized=true;s.armed=false;s.direction=direction;s.stage=-1;s.first_fill_msc=first_fill_msc;s.armed_msc=0;
   s.entry=entry;s.original_sl=original_sl;s.risk_price=direction*(entry-original_sl);s.trigger_price=frozen_trigger;
   s.trigger_r=direction*(frozen_trigger-entry)/s.risk_price;s.peak_r=0;s.desired_sl_r=0;s.observed_sl=original_sl;return true;
  }
bool W33ProtectedObserve(W33ProtectedRunnerState &s,const long now_msc,const double bid,const double ask)
  {
   if(!s.initialized || now_msc<s.first_fill_msc || !MathIsValidNumber(bid) || !MathIsValidNumber(ask) || bid<=0 || ask<bid)return false;
   double quote=s.direction>0?bid:ask,r=s.direction*(quote-s.entry)/s.risk_price;
   s.peak_r=MathMax(s.peak_r,r);bool changed=false;
   if(!s.armed && s.direction*(quote-s.trigger_price)>=0)
     {s.armed=true;s.armed_msc=now_msc;s.stage=0;s.desired_sl_r=0;changed=true;}
   if(!s.armed)return changed;
   double units=(s.peak_r-s.trigger_r)/0.5,nearest=MathRound(units);
   // Numerical grid repair only; no economic allowance around a half-R stage.
   if(MathAbs(units-nearest)<=1e-10)units=nearest;
   int stage=(int)MathMax(0,MathFloor(units));
   if(stage>s.stage){s.stage=stage;s.desired_sl_r=stage*0.5;changed=true;}
   return changed;
  }
bool W33ProtectedDeadlineDue(const W33ProtectedRunnerState &s,const long now_msc)
  {return s.initialized && now_msc>=s.first_fill_msc+86400000;}
W33ProtectedRunnerSLPlan W33ProtectedStopPlan(const W33ProtectedRunnerState &s,const double current_sl,
   const double bid,const double ask,const double point,const double tick_size,const int digits,
   const long stops_points,const long freeze_points)
  {
   W33ProtectedRunnerSLPlan p;ZeroMemory(p);p.reason="NOT_ARMED";
   if(!s.initialized || !s.armed)return p;
   if(!MathIsValidNumber(current_sl) || current_sl<0 || !MathIsValidNumber(bid) || !MathIsValidNumber(ask) ||
      bid<=0 || ask<bid || !MathIsValidNumber(point) || point<=0 || !MathIsValidNumber(tick_size) || tick_size<=0 ||
      digits<0 || digits>8 || stops_points<0 || freeze_points<0){p.reason="INVALID_QUOTE_OR_SPEC";return p;}
   double raw=s.entry+s.direction*s.risk_price*s.desired_sl_r;
   double units=raw/tick_size,nearest=MathRound(units);
   if(MathAbs(units-nearest)<=1e-9)units=nearest;
   p.target_sl=NormalizeDouble((s.direction>0?MathCeil(units):MathFloor(units))*tick_size,digits);
   if(!MathIsValidNumber(p.target_sl) || p.target_sl<=0){p.reason="INVALID_SL_TARGET";return p;}
   p.valid=true;p.quote=s.direction>0?bid:ask;double epsilon=tick_size*1e-8;
   if(current_sl>0 && s.direction*(current_sl-p.target_sl)>=-epsilon)
     {p.already_protected=true;p.reason="BROKER_SL_ALREADY_PROTECTS_FLOOR";return p;}
   if(s.direction*(p.quote-p.target_sl)<=epsilon)
     {p.floor_crossed=true;p.reason="UNCONFIRMED_DESIRED_FLOOR_CROSSED";return p;}
   double distance=(MathMax((double)stops_points,(double)freeze_points)+1.0)*point;
   if(s.direction*(p.quote-p.target_sl)<distance){p.reason="STOPS_FREEZE_OR_PULLBACK_WAIT";return p;}
   p.can_modify=true;p.reason="PROTECTED_SL_READY";return p;
  }
#endif
