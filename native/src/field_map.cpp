#include "eustrath/field_map.hpp"
#include <cctype>
#include <fstream>
#include <sstream>
#include <stdexcept>
namespace eustrath {
const std::string& FieldMap::at(std::size_t x,std::size_t y) const {
 if(x>=width||y>=height)throw std::out_of_range("field-map coordinate out of range");return tiles[y*width+x];
}
FieldMap parseFieldMap(const std::string& text){
 FieldMap map;std::istringstream input(text);std::string line;std::size_t lineNo=0;
 while(std::getline(input,line)){++lineNo;std::istringstream rowStream(line);std::vector<std::string> row;std::string token;
  while(rowStream>>token){bool ok=token=="--"||(token.size()==2&&std::isalnum(static_cast<unsigned char>(token[0]))&&std::isalnum(static_cast<unsigned char>(token[1])));
   if(!ok)throw std::runtime_error("invalid .fd tile token at line "+std::to_string(lineNo)+": "+token);row.push_back(token);}
  if(row.empty())continue;if(map.width==0)map.width=row.size();
  if(row.size()!=map.width)throw std::runtime_error(".fd row width mismatch at line "+std::to_string(lineNo));
  map.tiles.insert(map.tiles.end(),row.begin(),row.end());++map.height;
 }
 if(map.width==0||map.height==0)throw std::runtime_error(".fd map is empty");return map;
}
std::string readTextFile(const std::string& path){
 std::ifstream in(path,std::ios::binary);if(!in)throw std::runtime_error("cannot open file: "+path);
 std::ostringstream s;s<<in.rdbuf();if(in.bad())throw std::runtime_error("failed reading file: "+path);return s.str();
}
} // namespace eustrath
