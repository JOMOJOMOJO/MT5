#ifndef W33_MATURITY_FILTER_MQH
#define W33_MATURITY_FILTER_MQH
enum W33MaturityArm
  {
   W33_MATURITY_OFF=0,
   W33_MATURITY_A=1,
   W33_MATURITY_AB=2,
   W33_MATURITY_A_INSIDE=3
  };

struct W33MaturityHour
  {
   long start,known;
   double high,low,close;
  };
struct W33MaturityObservation
  {
   long elapsed,last_known;
   double progress,edge,level,atr;
   bool available_a,available_b,late_weak,beyond;
  };

// Aggregate the same accepted M1 prefix used by the offline analysis. Never
// backfill pre-test history or use the hour containing the wave origin.
W33MaturityHour g_maturity_hours[];
void W33MaturityBar(const MqlRates &bar,const datetime known)
  {
   long start=(long)bar.time/3600*3600;
   int n=ArraySize(g_maturity_hours);
   if(n==0 || g_maturity_hours[n-1].start!=start)
     {
      ArrayResize(g_maturity_hours,n+1,512);
      g_maturity_hours[n].start=start;
      g_maturity_hours[n].known=start+3600;
      g_maturity_hours[n].high=bar.high;
      g_maturity_hours[n].low=bar.low;
      n++;
     }
   int i=n-1;
   if((long)known>g_maturity_hours[i].known)g_maturity_hours[i].known=(long)known;
   if(bar.high>g_maturity_hours[i].high)g_maturity_hours[i].high=bar.high;
   if(bar.low<g_maturity_hours[i].low)g_maturity_hours[i].low=bar.low;
   g_maturity_hours[i].close=bar.close;
  }

W33MaturityObservation W33MeasureMaturity(const W33MaturityHour &hours[],const int d,
   const long origin,const long extreme,const long signal,const double peak,const double pull,const double entry)
  {
   W33MaturityObservation r;
   ZeroMemory(r);
   if((d!=1 && d!=-1) || !MathIsValidNumber(peak) || peak<=0)return r;
   if(extreme>0 && signal>=extreme && MathIsValidNumber(entry) && entry>0 &&
      MathIsValidNumber(pull) && pull>0 && d*(peak-pull)>0)
     {
      r.elapsed=signal-extreme;
      r.progress=(entry-pull)/(peak-pull);
      r.available_a=true;
      r.late_weak=r.elapsed>480 && r.progress<=1.0/3.0+1e-10;
     }
   if(origin<=0 || origin>=signal)return r;
   int j=ArraySize(hours)-1;
   while(j>=0 && hours[j].known>origin)j--;
   if(j<23)return r;
   r.last_known=hours[j].known;
   r.level=d>0 ? hours[j].high : hours[j].low;
   for(int i=j-23;i<=j;i++)
     {
      double price=d>0 ? hours[i].high : hours[i].low;
      if(d*(price-r.level)>0)r.level=price;
      if(i>j-14)
         r.atr+=MathMax(hours[i].high,hours[i-1].close)-MathMin(hours[i].low,hours[i-1].close);
     }
   r.atr/=14.0;
   if(r.atr<=0 || !MathIsValidNumber(r.atr))return r;
   r.available_b=true;
   r.edge=d*(peak-r.level)/r.atr;
   r.beyond=r.edge>0.25+1e-10;
   return r;
  }

int W33MaturityDecision(const int arm,const W33MaturityObservation &r)
  {
   if(arm==0)return 0;
   if(r.late_weak)return 1;
   if(arm==2 && r.beyond)return 2;
   return 0;
  }

// Arm 3 keeps A at signal time. Test B only at the executable pre-order quote.
// 0 missing, 1 inside, 2 equal, 3 outside. Never infer the intervening path.
int W33MaturityLocation(const W33MaturityObservation &r,const int d,const double quote)
  {
   if(!r.available_b || (d!=1 && d!=-1) || !MathIsValidNumber(quote) || quote<=0 ||
      !MathIsValidNumber(r.level) || r.level<=0)return 0;
   double gap=d*(quote-r.level);
   if(gap<0)return 1;
   return gap>0 ? 3 : 2;
  }
bool W33SkipInside(const int arm,const W33MaturityObservation &r,const int location)
  {
   return arm==3 && r.available_b && r.beyond && location==1;
  }
#endif
