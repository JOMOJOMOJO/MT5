#property strict
#property version "2.11"
#property description "Tester only. Symmetric M5/M1 fixed 1R. Compare baseline, late weak reaction, and prior H1 breakout."
#define W33_MATURITY_1R
#include "../Include/Wave33Visual/MaturityFilter.mqh"
input W33MaturityArm InpMaturityArm=W33_MATURITY_A; // 0=基準、1=A、2=A＋B、3=A＋Bのうち発注前にH1境界内
#include "Wave33BothOneR.mq5"
