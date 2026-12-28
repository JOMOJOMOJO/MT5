#property strict
#property version "2.10"
#property description "Tester only. M5 structural W1, M1 reversal or confirmed reaction. Both sides fixed 1R. Short age measured from W2 high."
#define W33_BOTH_ONE_R

input int InpShortMaxAgeMinutes=8; // 売りのみ②高値の足の開始からシグナルまで（分）。0で制限なし

bool BothOneRAgeOK(const int direction,const datetime extreme,const datetime signal,const int minutes)
  {
   if(direction>0 || minutes==0)return true;
   return extreme>0 && signal>=extreme && signal-extreme<=60*(long)minutes;
  }

bool BothOneRTests()
  {
   return BothOneRAgeOK(-1,1000,1480,8) && !BothOneRAgeOK(-1,1000,1481,8) &&
          BothOneRAgeOK(1,1000,1800,8) && BothOneRAgeOK(-1,1000,1800,0) &&
          !BothOneRAgeOK(-1,1000,999,8) && !BothOneRAgeOK(-1,0,100,8);
  }

#include "Wave33Current.mq5"
