#include "eustrath/scenario.hpp"
#include "eustrath/des.hpp"
#include <algorithm>
#include <cctype>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <sstream>
#include <stdexcept>
namespace eustrath { namespace {
std::string trim(const std::string& v){auto a=v.find_first_not_of(" \t\r\n");if(a==std::string::npos)return {};auto b=v.find_last_not_of(" \t\r\n");return v.substr(a,b-a+1);}
std::string lower(std::string v){std::transform(v.begin(),v.end(),v.begin(),[](unsigned char c){return static_cast<char>(std::tolower(c));});return v;}
bool marker(const std::string& source,const char* name,std::string& label){
 auto line=source;auto comment=line.find(';');if(comment!=std::string::npos)line=trim(line.substr(0,comment));
 std::string p=std::string("<")+name;if(line.size()<=p.size()||line.compare(0,p.size(),p)!=0)return false;
 if(line[p.size()]!=' '&&line[p.size()]!='\\t')return false;if(line.back()!='>')return false;
 label=trim(line.substr(p.size(),line.size()-p.size()-1));return !label.empty();
}
}
std::vector<unsigned char> readBinaryFile(const std::string& path){
 std::ifstream in(path,std::ios::binary);if(!in)throw std::runtime_error("cannot open file: "+path);
 return {std::istreambuf_iterator<char>(in),std::istreambuf_iterator<char>()};
}
std::string loadScenarioText(const std::string& path){
 auto bytes=readBinaryFile(path);
 if(lower(std::filesystem::path(path).extension().string())==".isn"){
  std::vector<std::uint8_t> encrypted(bytes.begin(),bytes.end());auto plain=decryptScenarioBytes(encrypted,kScenarioKey);return {plain.begin(),plain.end()};
 }
 return {bytes.begin(),bytes.end()};
}
ScenarioSummary inspectScenarioStructure(const std::string& text){
 ScenarioSummary out;std::istringstream in(text);std::string raw,open;bool inOne=false,closedOne=false;
 while(std::getline(in,raw)){auto line=trim(raw);if(line.empty()||line.front()==';')continue;std::string label;
  if(marker(line,"begin",label)){if(!open.empty())throw std::runtime_error("nested scenario section marker: "+label);open=label;out.sectionLabels.push_back(label);++out.sectionCount;inOne=label=="1";continue;}
  if(marker(line,"end",label)){if(open.empty()||open!=label)throw std::runtime_error("unmatched scenario end marker: "+label);if(label=="1")closedOne=true;open.clear();inOne=false;continue;}
  if(inOne&&line.front()=='#')++out.sectionOneDirectiveCount;
 }
 if(!open.empty())throw std::runtime_error("unclosed scenario section: "+open);
 auto found=std::find(out.sectionLabels.begin(),out.sectionLabels.end(),"1");
 if(found==out.sectionLabels.end()||!closedOne)throw std::runtime_error("scenario does not contain a complete <begin 1> section");
 return out;
}
} // namespace eustrath
