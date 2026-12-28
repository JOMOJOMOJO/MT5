#property strict
#property version "2.09"
#property description "Tester only. M5/M1 W1 room>=1R. Only short trades with closed M1 EMA20 below 3 bars ago. TP 5R, one SL change at 1R."
#define W33_EMA_RUNNER
#define W33_EMA_SHORT_ONLY
const bool InpShortRunner=true;
input double InpLockR=0.15; // 売りが1Rに達したときのSL利益幅（R）。0は建値
#include "Wave33Current.mq5"
