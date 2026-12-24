#property strict
#property version "2.06"
#property description "Tester-only comparison of M5 wave-1 structure and M1 reversal recognition."

#include "../Include/Wave33Visual/Types.mqh"
#include "../Include/Wave33Visual/ProtectedRunner.mqh"
enum W33StructureEntryArm
  {
   W33_OLD_W1_ALLOW_SIMPLE=0,
   W33_OLD_W1_FOUR_PIVOTS=1,
   W33_STRUCTURAL_W1_ALLOW_SIMPLE=2,
   W33_STRUCTURAL_W1_FOUR_PIVOTS=3
  };
input W33StructureEntryArm InpResearchArm=W33_OLD_W1_ALLOW_SIMPLE;
input datetime InpEntryCutoff=D'2026.01.01 00:00'; // Broker time. Open positions retain normal exit handling.
input string InpRunTag="wave33_structure_entry_comparison";

bool CurrentStructuralWave1()
  {
   return InpResearchArm==W33_STRUCTURAL_W1_ALLOW_SIMPLE || InpResearchArm==W33_STRUCTURAL_W1_FOUR_PIVOTS;
  }
W33LowerRecognitionMode CurrentLowerRecognition()
  {
   if(InpResearchArm==W33_OLD_W1_ALLOW_SIMPLE || InpResearchArm==W33_STRUCTURAL_W1_ALLOW_SIMPLE)
      return W33_NORMALIZED_OR_SIMPLE;
   return W33_NORMALIZED_COUNTERTREND;
  }

#define W33_STRUCTURE_ENTRY_COMPARISON
#include "Wave33Current.mq5"
