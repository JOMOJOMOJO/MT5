#ifndef WAVE33_RELATIVE_COST_RISK_MQH
#define WAVE33_RELATIVE_COST_RISK_MQH

// Request-time geometry only. No outcome, bar after entry, account query or TP
// mutation is available to this decision. A disabled policy preserves budget bits.
struct W33RelativeCostRiskResult
  {
   bool valid,ratio_known,applied;
   double spread_points,risk_points,ratio,scale,base_budget,effective_budget;
   string reason;
  };
W33RelativeCostRiskResult W33RelativeCostRiskPlan(const bool enabled,const int direction,
   const double entry,const double original_sl,const double point,const double spread_points,
   const double base_budget,const double threshold,const double multiplier)
  {
   W33RelativeCostRiskResult r;ZeroMemory(r);r.scale=1.0;r.base_budget=base_budget;
   r.effective_budget=base_budget;r.spread_points=spread_points;r.reason="RELATIVE_COST_RISK_OFF";
   if(!MathIsValidNumber(base_budget) || base_budget<=0)
     {r.reason="RELATIVE_COST_INVALID_BASE_BUDGET";return r;}
   if((direction==1 || direction==-1) && MathIsValidNumber(entry) && entry>0 &&
      MathIsValidNumber(original_sl) && original_sl>0 && MathIsValidNumber(point) && point>0 &&
      MathIsValidNumber(spread_points) && spread_points>=0)
     {
      r.risk_points=direction*(entry-original_sl)/point;
      if(MathIsValidNumber(r.risk_points) && r.risk_points>0)
        {r.ratio=spread_points/r.risk_points;r.ratio_known=MathIsValidNumber(r.ratio) && r.ratio>=0;}
     }
   if(!enabled){r.valid=true;return r;}
   if(!MathIsValidNumber(threshold) || threshold<=0 || threshold>=1 ||
      !MathIsValidNumber(multiplier) || multiplier<=0 || multiplier>1)
     {r.reason="RELATIVE_COST_INVALID_POLICY";return r;}
   if(!r.ratio_known){r.reason="RELATIVE_COST_INVALID_ORDER_GEOMETRY";return r;}
   // No numerical tolerance is an economic allowance: equality is NOT reduced.
   bool above=r.ratio>threshold;
   r.scale=above?multiplier:1.0;
   r.effective_budget=base_budget*r.scale;
   if(!MathIsValidNumber(r.effective_budget) || r.effective_budget<=0 || r.effective_budget>base_budget)
     {r.reason="RELATIVE_COST_INVALID_EFFECTIVE_BUDGET";return r;}
   r.applied=above && r.scale<1;
   r.valid=true;
   r.reason=r.applied?"RELATIVE_COST_RISK_REDUCED":(above?"RELATIVE_COST_NO_SCALE_CHANGE":"RELATIVE_COST_BASE_RISK");
   return r;
  }

// This is the former native lot expression, after the effective budget is known.
// Never round up to the minimum lot or borrow risk from another position.
bool W33RelativeCostRiskVolume(const double budget,const double one_lot_loss,
   const double minimum,const double step,const double maximum,
   double &raw,double &capped,double &volume,string &reason)
  {
   raw=0;capped=0;volume=0;reason="RELATIVE_COST_INVALID_VOLUME_INPUT";
   if(!MathIsValidNumber(budget) || budget<=0 || !MathIsValidNumber(one_lot_loss) || one_lot_loss<=0 ||
      !MathIsValidNumber(minimum) || minimum<=0 || !MathIsValidNumber(step) || step<=0 ||
      !MathIsValidNumber(maximum) || maximum<minimum)return false;
   raw=budget/one_lot_loss;capped=MathMin(raw,maximum);
   if(!MathIsValidNumber(raw) || !MathIsValidNumber(capped))return false;
   volume=NormalizeDouble(MathFloor(capped/step+1e-9)*step,8);
   if(volume<minimum || volume<=0){reason="RISK_SIZE_BELOW_MIN_LOT";return false;}
   reason="RELATIVE_COST_SIZE_READY";return true;
  }
#endif
