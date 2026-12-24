#ifndef WAVE33_STRUCTURAL_BREAK_MQH
#define WAVE33_STRUCTURAL_BREAK_MQH
#include "Types.mqh"

// One tracker per upper-timeframe direction. Update after each bar closes.
// CounterPivots supplies the two ordered, aligned highs and lows known at bar open.
class CWave33StructuralBreak
  {
private:
   bool m_armed;
   W33Pivot m_level,m_origin;
   datetime m_last_examined_origin,m_first_allowed_origin;

   bool BeyondOrigin(const int direction,const MqlRates &bar,const double origin) const
     {
      return direction>0 ? bar.low<origin : bar.high>origin;
     }

   void Consider(const int direction,const W33Pivot &h1,const W33Pivot &h2,
                 const W33Pivot &l1,const W33Pivot &l2,const MqlRates &bars[],const int last)
     {
      W33Pivot level,origin;
      if(direction>0)
        {
         origin=l2;
         if(h2.time<origin.time) level=h2; else level=h1;
        }
      else
        {
         origin=h2;
         if(l2.time<origin.time) level=l2; else level=l1;
        }
      if(origin.time<=m_last_examined_origin || origin.time<m_first_allowed_origin) return;
      if(h1.known_at>bars[last].time || h2.known_at>bars[last].time ||
         l1.known_at>bars[last].time || l2.known_at>bars[last].time) return;
      m_last_examined_origin=origin.time;
      if(level.time<=0 || level.time>=origin.time || origin.time>=bars[last].time ||
         direction*(level.price-origin.price)<=0) return;
      // A smaller internal swing cannot replace the line protecting the last trend extreme.
      if(m_armed && direction*(origin.price-m_origin.price)>=0) return;
      m_armed=false;
      // Pivots have right-hand confirmation lag. An old close above/below the
      // line during that lag (or before structure acquisition) cannot be replayed as new.
      for(int i=last-1;i>=0 && bars[i].time>=origin.time;i--)
        {
         if(direction*(bars[i].close-level.price)>0)
           {
            m_first_allowed_origin=bars[i].time+1;
            return;
           }
         if(BeyondOrigin(direction,bars[i],origin.price))
           {
            m_first_allowed_origin=bars[i].time;
            return;
           }
        }
      m_level=level;
      m_origin=origin;
      m_armed=true;
     }

public:
   CWave33StructuralBreak(void) { Reset(); }
   void Reset()
     {
      m_armed=false;
      m_last_examined_origin=0;
      m_first_allowed_origin=0;
     }

   bool Update(const int direction,const bool hasCounter,const W33Pivot &h1,const W33Pivot &h2,
               const W33Pivot &l1,const W33Pivot &l2,const MqlRates &bars[],
               W33Pivot &level,W33Pivot &origin)
     {
      int last=ArraySize(bars)-1;
      if(last<1 || (direction!=1 && direction!=-1)) return false;
      if(hasCounter) Consider(direction,h1,h2,l1,l2,bars,last);
      if(!m_armed) return false;
      if(BeyondOrigin(direction,bars[last],m_origin.price))
        {
         // A new underlying trend extreme needs its own confirmed pivot. A
         // candle both extending the old trend and crossing the line cannot
         // produce an entry with the stale origin.
         m_first_allowed_origin=bars[last].time;
         m_armed=false;
         return false;
        }
      if(direction*(bars[last-1].close-m_level.price)>0 ||
         direction*(bars[last].close-m_level.price)<=0) return false;
      level=m_level;
      origin=m_origin;
      m_first_allowed_origin=bars[last].time+1;
      m_armed=false;
      return true;
     }
  };
#endif
