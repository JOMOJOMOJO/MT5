#ifndef WAVE33_CSV_CELL_MQH
#define WAVE33_CSV_CELL_MQH
// FileWrite inserts delimiters but does not quote embedded CSV delimiters.
string W33CSVCell(const string value)
  {
   if(StringFind(value,";")<0 && StringFind(value,"\"")<0 && StringFind(value,"\r")<0 && StringFind(value,"\n")<0)return value;
   string escaped=value;StringReplace(escaped,"\"","\"\"");return "\""+escaped+"\"";
  }
#endif
