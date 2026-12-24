#ifndef WAVE33_WAVE1_CAP_MQH
#define WAVE33_WAVE1_CAP_MQH
#include "RewardRatio.mqh"

struct W33Wave1CapResult
  {
   bool valid,applied,fill_crossed;
   double final_tp,frozen_target,minimum_buffer_points,effective_buffer_points;
   string reason;
  };

// The endpoint is the signal-known W1. The caller freezes this price using the
// final order quote's spread; later fill reconciliation must never call this
// geometry function again or replace the source endpoint.
W33Wave1CapResult W33FreezeWave1Cap(const int direction,const double entry,
                                  const bool peak_fixed,const double peak,
                                  const double point,const double tick,const int digits,
                                  const double spread_points,const double extra_points)
  {
   W33Wave1CapResult r;ZeroMemory(r);r.reason="W1_CAP_INVALID_INPUT";
   if((direction!=1 && direction!=-1) || !peak_fixed || digits<0 || digits>8 ||
      !MathIsValidNumber(entry) || !MathIsValidNumber(peak) || entry<=0 || peak<=0 ||
      !MathIsValidNumber(point) || !MathIsValidNumber(tick) || point<=0 || tick<=0 ||
      !MathIsValidNumber(spread_points) || !MathIsValidNumber(extra_points) || spread_points<0 || extra_points<0)
      return r;
   if(MathAbs(NormalizeDouble(tick,digits)-tick)>tick*1e-9)
     {r.reason="W1_CAP_TICK_PRECISION";return r;}
   double buffer=MathMax(MathMax(spread_points*point,extra_points*point),tick);
   double raw=peak-direction*buffer,units=raw/tick;
   if(!MathIsValidNumber(buffer) || !MathIsValidNumber(raw) || !MathIsValidNumber(units) || raw<=0)
     {r.reason="W1_CAP_INVALID_ARITHMETIC";return r;}
   double tol=MathMax(1e-9,MathAbs(units)*8.8817841970012523e-16);
   if(tol>=0.25){r.reason="W1_CAP_TICK_RESOLUTION";return r;}
   double nearest=MathRound(units);if(MathAbs(units-nearest)<=tol)units=nearest;
   double price=NormalizeDouble((direction>0?MathFloor(units):MathCeil(units))*tick,digits);
   r.minimum_buffer_points=buffer/point;r.effective_buffer_points=direction*(peak-price)/point;
   r.frozen_target=price;
   if(!MathIsValidNumber(price) || price<=0 || !MathIsValidNumber(r.minimum_buffer_points) ||
      !MathIsValidNumber(r.effective_buffer_points))
     {r.reason="W1_CAP_INVALID_ARITHMETIC";return r;}
   if(direction*(price-entry)<=0)
     {r.reason="W1_CAP_NOT_PROFITABLE_AT_ORDER";return r;}
   r.valid=true;r.reason="W1_CAP_GEOMETRY_FROZEN";return r;
  }

// Base RR always uses the current actual weighted fill and ORIGINAL structural
// SL. The already frozen W1 price only caps that base; it can never extend it.
// If slippage consumes the entire cap, retain the cap even if no longer profitable; executable quote governs close.
W33Wave1CapResult W33SelectFrozenWave1Cap(const bool enabled,const int direction,
                                       const double entry,const double base_tp,
                                       const double frozen_target,const double tick)
  {
   W33Wave1CapResult r;ZeroMemory(r);r.final_tp=base_tp;r.frozen_target=frozen_target;
   r.valid=true;r.reason="W1_CAP_OFF";
   if(!enabled)return r; // Exact OFF equivalence, without normalization.
   r.valid=false;r.reason="W1_CAP_INVALID_FROZEN_TARGET";
   if((direction!=1 && direction!=-1) || !MathIsValidNumber(entry) || entry<=0 ||
      !MathIsValidNumber(base_tp) || base_tp<=0 || direction*(base_tp-entry)<=0 ||
      !MathIsValidNumber(frozen_target) || frozen_target<=0 || !MathIsValidNumber(tick) || tick<=0)return r;
   r.valid=true;
   if(direction*(frozen_target-entry)<=0)
     {r.final_tp=frozen_target;r.applied=true;r.fill_crossed=true;r.reason="W1_CAP_CROSSED_BY_FILL";return r;}
   if(direction*(frozen_target-base_tp)<-tick*1e-9)
     {r.final_tp=frozen_target;r.applied=true;r.reason="W1_CAP_SHORTENED";return r;}
   r.reason="W1_CAP_BASE_RR_RETAINED";return r;
  }
#endif
