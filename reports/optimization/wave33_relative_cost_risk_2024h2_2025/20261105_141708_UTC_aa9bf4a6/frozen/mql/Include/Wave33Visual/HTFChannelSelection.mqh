#ifndef WAVE33_HTF_CHANNEL_SELECTION_MQH
#define WAVE33_HTF_CHANNEL_SELECTION_MQH
#include "HTFStructureCore.mqh"

// Pure display selection. No symbol, chart, clock, history or trading access.
bool W33HTFSameGeometry(const W33HTFLine &a,const W33HTFLine &b,const double tolerance)
  {
   if(a.tf!=b.tf || a.t1!=b.t1 || a.t2!=b.t2 || !MathIsValidNumber(tolerance) || tolerance<0)return false;
   return MathAbs(a.p1-b.p1)<=tolerance && MathAbs(a.p2-b.p2)<=tolerance;
  }
bool W33HTFChannelPair(const W33HTFLine &base,const W33HTFLine &parallel,const datetime at,const double tolerance)
  {
   if(!MathIsValidNumber(tolerance) || tolerance<0 || base.kind!="CHANNEL_BASE" || parallel.kind!="CHANNEL_PARALLEL" || base.channel_parallel || !parallel.channel_parallel ||
      base.tf!=parallel.tf || base.known_at<=0 || parallel.known_at<=0 || base.known_at>at || parallel.known_at>at ||
      base.t1!=parallel.t1 || base.t2!=parallel.t2 || base.t2<=base.t1 ||
      base.origin1_known_at!=parallel.origin1_known_at || base.origin2_known_at!=parallel.origin2_known_at ||
      base.origin1_known_at<=0 || base.origin2_known_at<=0 || base.origin1_known_at>at || base.origin2_known_at>at ||
      base.third_time<=0 || base.third_time!=parallel.third_time || base.third_known_at<=0 ||
      base.third_known_at!=parallel.third_known_at || base.third_known_at>at ||
      base.channel_direction!=parallel.channel_direction || (base.channel_direction!=1 && base.channel_direction!=-1) ||
      !MathIsValidNumber(base.channel_width) || base.channel_width<=0 ||
      MathAbs(base.channel_width-parallel.channel_width)>tolerance ||
      !W33HTFValidPrice(base.third_price) || !W33HTFValidPrice(parallel.third_price) ||
      MathAbs(base.third_price-parallel.third_price)>tolerance)return false;
   double shift=base.channel_direction*base.channel_width,lo=0,hi=0,at_c=0;
   return MathAbs(parallel.p1-base.p1-shift)<=tolerance && MathAbs(parallel.p2-base.p2-shift)<=tolerance &&
      W33HTFLineValue(base,at,lo) && W33HTFLineValue(parallel,at,hi) &&
      base.third_time>=base.t1 && base.third_time<=base.t2 &&
      W33HTFLineValue(parallel,base.third_time,at_c) && MathAbs(at_c-base.third_price)<=tolerance;
  }
int W33HTFChannelFocusIndex(const W33HTFLine &lines[],const double reference,const datetime at,const double tolerance)
  {
   int chosen=-1,best_priority=3;double nearest=DBL_MAX;
   for(int i=0;i<ArraySize(lines);i++)
     {
      double level=0;if(lines[i].known_at>at || !W33HTFLineValue(lines[i],at,level))continue;
      int priority=StringFind(lines[i].kind,"TREND_")==0?0:(StringFind(lines[i].kind,"CHANNEL_")==0?1:2);
      double distance=MathAbs(level-reference);
      bool diagonal=priority<2,previous_diagonal=best_priority<2;
      if(chosen<0 || (diagonal && !previous_diagonal) || (diagonal==previous_diagonal &&
         (distance<nearest-tolerance || (MathAbs(distance-nearest)<=tolerance && priority<best_priority))))
        {chosen=i;nearest=distance;best_priority=priority;}
     }
   return chosen;
  }
int W33HTFSelectChannelSnapshot(const W33HTFLine &lines[],const double reference,const datetime at,
                              const double tolerance,const bool focus,const bool pairs,int &selected[],
                              int &nearest,int &merged_focus)
  {
   ArrayResize(selected,0);merged_focus=-1;
   nearest=W33HTFChannelFocusIndex(lines,reference,at,tolerance*0.1);
   if(nearest<0)return 0;
   if(!focus)
     {
      for(int i=0;i<ArraySize(lines);i++)
        {double level=0;if(lines[i].known_at>at || !W33HTFLineValue(lines[i],at,level))continue;
         int n=ArraySize(selected);ArrayResize(selected,n+1);selected[n]=i;}
      return ArraySize(selected);
     }
   int base=-1,parallel=-1;
   if(pairs)
      for(int i=0;i<ArraySize(lines) && base<0;i++)
         for(int j=0;j<ArraySize(lines);j++)
            if(W33HTFChannelPair(lines[i],lines[j],at,tolerance)){base=i;parallel=j;break;}
   if(base<0){ArrayResize(selected,1);selected[0]=nearest;return 1;}
   // Keep the original focus observation through an explicit alias when the
   // channel side is exactly the same anchored geometry. No duplicate ink.
   if(nearest!=base && nearest!=parallel)
     {
      if(W33HTFSameGeometry(lines[nearest],lines[base],tolerance))merged_focus=base;
      else if(W33HTFSameGeometry(lines[nearest],lines[parallel],tolerance))merged_focus=parallel;
     }
   bool extra=nearest!=base && nearest!=parallel && merged_focus<0;
   ArrayResize(selected,extra?3:2);int n=0;if(extra)selected[n++]=nearest;
   selected[n++]=base;selected[n]=parallel;return ArraySize(selected);
  }
#endif
