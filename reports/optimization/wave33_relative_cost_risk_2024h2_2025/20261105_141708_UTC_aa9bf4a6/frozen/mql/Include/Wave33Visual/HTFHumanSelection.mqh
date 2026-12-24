#ifndef WAVE33_HTF_HUMAN_SELECTION_MQH
#define WAVE33_HTF_HUMAN_SELECTION_MQH
#include "HTFHumanCore.mqh"
#include "HTFChannelSelection.mqh"

// Observation only. Show both support and resistance, independently of trade
// direction; a line's physical side and broken status are explicit evidence.
int W33HTFSelectHumanSnapshot(const W33HTFLine &lines[],const datetime at,const double tolerance,
                            const bool focus,const bool pairs,int &selected[],string &aliases[])
  {
   ArrayResize(selected,0);ArrayResize(aliases,0);
   int desired[];ArrayResize(desired,0);
   if(!focus)
     {
      for(int i=0;i<ArraySize(lines);i++)
        {double level=0;if(lines[i].known_at>at || !W33HTFLineValue(lines[i],at,level))continue;
         int n=ArraySize(desired);ArrayResize(desired,n+1);desired[n]=i;}
     }
   else
     {
      for(int side=0;side<2;side++)
        {
         string trend=side==0?"TREND_LOW":"TREND_HIGH";
         string horizontal=side==0?"HORIZONTAL_LOW":"HORIZONTAL_HIGH";
         int best=-1,fallback=-1;
         for(int i=0;i<ArraySize(lines);i++)
           {double level=0;if(lines[i].known_at>at || !W33HTFLineValue(lines[i],at,level))continue;
            if(lines[i].kind==trend)best=i;
            if(lines[i].kind==horizontal)fallback=i;}
         if(best<0)best=fallback;
         if(best>=0){int n=ArraySize(desired);ArrayResize(desired,n+1);desired[n]=best;}
        }
      if(pairs)
         for(int i=0;i<ArraySize(lines);i++)
           if(lines[i].kind=="CHANNEL_BASE")
              for(int j=0;j<ArraySize(lines);j++)
                 if(W33HTFChannelPair(lines[i],lines[j],at,tolerance))
                   {int n=ArraySize(desired);ArrayResize(desired,n+2);desired[n]=i;desired[n+1]=j;break;}
     }
   for(int pick=0;pick<ArraySize(desired);pick++)
     {
      int i=desired[pick],same=-1;
      for(int j=0;j<ArraySize(selected);j++)
         if(W33HTFSameGeometry(lines[i],lines[selected[j]],tolerance)){same=j;break;}
      if(same>=0)
        {
         // Prefer channel provenance for coincident base/TL geometry. Its
         // tooltip still names the original support/resistance line alias.
         if(StringFind(lines[i].kind,"CHANNEL_")==0)
           {aliases[same]=lines[selected[same]].id;selected[same]=i;}
         else aliases[same]=lines[i].id;
         continue;
        }
      int n=ArraySize(selected);ArrayResize(selected,n+1);ArrayResize(aliases,n+1);
      selected[n]=i;aliases[n]="";
     }
   return ArraySize(selected);
  }
#endif
