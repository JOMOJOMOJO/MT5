#property strict
#property version "2.08"
#property description "Tester only M5/M1. W1 room >=1R. Short with falling M1 EMA20: 5R TP, lock once at 1R. Other trades: full 1R."
#define W33_EMA_RUNNER
input bool InpShortRunner=true; // 売りで確定M1の20EMAが3本前より低いときだけ全量5R
input double InpLockR=0.15; // 1R到達で確保する利益幅（R）。0は建値
#include "Wave33Current.mq5"
