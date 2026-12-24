#ifndef WAVE33_VISUAL_ROOM_MQH
#define WAVE33_VISUAL_ROOM_MQH
#include "Types.mqh"

// Apply to the executable quote and rounded structural stop, never a signal's
// historical close. Zero minimum is an explicit legacy-comparison switch.
bool W33CheckWave1Room(W33Setup &s,const double minimum)
  {
   double risk=s.direction*(s.entry_price-s.sl_price);
   s.wave1_room_price=s.direction*(s.wave1_peak_price-s.entry_price);
   s.wave1_room_r=risk>0 ? s.wave1_room_price/risk : -1;
   s.wave1_room_rejected=minimum>0 && (risk<=0 || s.wave1_room_r+1e-12<minimum);
   return !s.wave1_room_rejected;
  }

// Call after calculating the 1R target on the symbol's tradable tick grid.
// Comparing the two quoted prices keeps exact equality, even where subtracting
// large prices first would display a room ratio of 0.99999999998.
bool W33CheckFixedOneRRoom(W33Setup &s,const double oneRTarget,const datetime observedAt,string &reason)
  {
   W33CheckWave1Room(s,0.0);
   if(!s.wave1_peak_fixed || s.wave1_peak_known_at<=0 || s.wave1_peak_known_at>observedAt ||
      !MathIsValidNumber(s.wave1_peak_price) || s.wave1_peak_price<=0)
      reason="WAVE1_APEX_UNAVAILABLE";
   else if((s.direction!=1 && s.direction!=-1) || !MathIsValidNumber(s.entry_price) || s.entry_price<=0 ||
           !MathIsValidNumber(s.sl_price) || s.sl_price<=0 || !MathIsValidNumber(oneRTarget) || oneRTarget<=0 ||
           s.direction*(oneRTarget-s.entry_price)<=0 || s.direction*(s.entry_price-s.sl_price)<=0 ||
           s.direction*(s.wave1_peak_price-oneRTarget)<0)
      reason="WAVE1_ROOM_TOO_SMALL";
   else reason="";
   s.wave1_room_rejected=(reason!="");
   return !s.wave1_room_rejected;
  }
#endif
