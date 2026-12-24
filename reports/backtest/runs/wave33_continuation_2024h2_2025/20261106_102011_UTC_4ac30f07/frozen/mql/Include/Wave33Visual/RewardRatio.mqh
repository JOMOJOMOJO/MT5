#ifndef WAVE33_REWARD_RATIO_MQH
#define WAVE33_REWARD_RATIO_MQH

// Prices and the immutable original stop define 1R. RewardR changes only the
// distance to full-position TP, including after a weighted native entry fill.
bool W33RewardTarget(const double entry,const double originalSL,const int direction,
                     const double rewardR,const double tick,const int digits,double &target)
  {
   target=0;
   if((direction!=1 && direction!=-1) || digits<0 || digits>8 ||
      !MathIsValidNumber(entry) || !MathIsValidNumber(originalSL) ||
      !MathIsValidNumber(rewardR) || !MathIsValidNumber(tick) ||
      entry<=0 || originalSL<=0 || rewardR<=0 || tick<=0) return false;
   // A tick must be expressible in the symbol's quoted decimal precision.
   double tickQuoted=NormalizeDouble(tick,digits);
   if(tickQuoted<=0 || MathAbs(tickQuoted-tick)>tick*1e-9) return false;
   double risk=direction*(entry-originalSL);
   if(!MathIsValidNumber(risk) || risk<=0) return false;
   double raw=entry+direction*risk*rewardR,units=raw/tick;
   if(!MathIsValidNumber(raw) || raw<=0 || !MathIsValidNumber(units)) return false;
   // Keep the original 1e-9-tick floor while allowing representation error to
   // scale on high-priced five/eight-decimal symbols. This is numerical error
   // tolerance, never a tradable allowance or an optimization parameter.
   double machine=2.2204460492503131e-16;
   double unitTolerance=MathMax(1e-9,MathAbs(units)*machine*4);
   if(unitTolerance>=0.25) return false; // Requested tick is not reliably resolvable.
   double rounded=direction>0?MathCeil(units-unitTolerance):MathFloor(units+unitTolerance);
   double price=NormalizeDouble(rounded*tick,digits);
   if(!MathIsValidNumber(price) || price<=0 || direction*(price-entry)<=0) return false;
   double tolerance=MathMax(tick*1e-8,MathAbs(raw)*machine*8);
   if(direction*(price-raw)<-tolerance) return false;
   if(MathAbs(price/tick-MathRound(price/tick))>MathMax(1e-7,MathAbs(price/tick)*machine*8)) return false;
   target=price;return true;
  }

// The caller supplies executable LONG Bid or SHORT Ask; this helper deliberately
// knows nothing about chart closes or a possibly stale broker TP.
bool W33RewardTargetReached(const int direction,const double executableQuote,const double target)
  {
   return (direction==1 || direction==-1) && MathIsValidNumber(executableQuote) &&
      MathIsValidNumber(target) && executableQuote>0 && target>0 &&
      direction*(executableQuote-target)>=0;
  }
#endif
