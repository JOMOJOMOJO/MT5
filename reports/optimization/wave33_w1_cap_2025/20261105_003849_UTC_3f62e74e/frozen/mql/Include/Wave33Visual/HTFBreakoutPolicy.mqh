#ifndef WAVE33_HTF_BREAKOUT_POLICY_MQH
#define WAVE33_HTF_BREAKOUT_POLICY_MQH
#include "HTFStructureCore.mqh"

// Pure closed-bar boundary crossing. The tested bar may be M1 while the
// geometry came from H1/H4, so its duration is not inferred from line.tf.
// +1 = crossed above; -1 = crossed below; 0 = no supported assertion.
// This is an observation, never an entry permission or an order request.
int W33HTFClosedCross(const W33HTFLine &line,const W33HTFBar &bar,
                      const double previous_close,const datetime previous_closed_at,
                      const double touch)
  {
   if(bar.time<=0 || bar.closed_at<=bar.time || bar.known_at<bar.closed_at ||
      previous_closed_at!=bar.time || line.known_at<=0 || line.known_at>bar.time ||
      line.t1>line.known_at || line.t2>line.known_at ||
      !MathIsValidNumber(touch) || touch<0 ||
      !W33HTFValidPrice(previous_close) || !W33HTFValidPrice(bar.open) ||
      !W33HTFValidPrice(bar.high) || !W33HTFValidPrice(bar.low) ||
      !W33HTFValidPrice(bar.close) || bar.high<bar.low ||
      bar.high<MathMax(bar.open,bar.close) || bar.low>MathMin(bar.open,bar.close))return 0;
   double at_open=0,at_close=0;
   if(!W33HTFLineValue(line,bar.time,at_open) ||
      !W33HTFLineValue(line,bar.closed_at,at_close))return 0;
   double open_above=at_open+touch,close_above=at_close+touch;
   double open_below=at_open-touch,close_below=at_close-touch;
   if(!MathIsValidNumber(open_above) || !MathIsValidNumber(close_above) ||
      !MathIsValidNumber(open_below) || !MathIsValidNumber(close_below))return 0;
   if(previous_close<=open_above && bar.close>close_above)return 1;
   if(previous_close>=open_below && bar.close<close_below)return -1;
   return 0;
  }
#endif
