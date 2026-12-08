#include "eustrath/des.hpp"
#include "eustrath/field_map.hpp"
#include "eustrath/mobility.hpp"
#include "eustrath/scenario.hpp"
#include "eustrath/stage_setup.hpp"

#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
void testDesKnownVectorAndScenarioTail() {
    const eustrath::DesKey key{0x13,0x34,0x57,0x79,0x9b,0xbc,0xdf,0xf1};
    const eustrath::DesBlock cipher{0x85,0xe8,0x13,0x54,0x0f,0x0a,0xb4,0x05};
    const eustrath::DesBlock expected{0x01,0x23,0x45,0x67,0x89,0xab,0xcd,0xef};
    require(eustrath::desDecryptBlock(cipher,key)==expected,"DES known vector failed");
    std::vector<std::uint8_t> input(cipher.begin(),cipher.end());
    input.insert(input.end(),{0xaa,0xbb,0xcc});
    const auto output=eustrath::decryptScenarioBytes(input,key);
    require(output.size()==input.size(),"DES scenario changed file length");
    for(std::size_t i=0;i<expected.size();++i)require(output[i]==expected[i],"DES scenario block mismatch");
    require(output[8]==0xaa&&output[9]==0xbb&&output[10]==0xcc,"DES short tail must remain unchanged");
}
void testFieldMap() {
    const auto map=eustrath::parseFieldMap("pl rd --\nwd hl ff\n");
    require(map.width==3&&map.height==2,".fd dimensions wrong");
    require(map.at(0,0)=="pl"&&map.at(2,0)=="--",".fd tile order wrong");
    require(map.typeAt(0,0)==1&&eustrath::nativeMovementCost(map.typeAt(0,0),0)==1,
            "native fieldType / Walk cost lookup wrong");
    require(eustrath::nativeMovementCost(eustrath::nativeFieldTypeForCode("cf"),2)==1,
            "native Fly cost for Cliff wrong");
    bool rejected=false;try{(void)eustrath::parseFieldMap("pl rd\nwd\n");}
    catch(const std::runtime_error&){rejected=true;}
    require(rejected,"ragged .fd map was not rejected");
}
void testScenarioSectionOne() {
    const std::string script="<begin header>\n#stage: sample\n<end header>\n"
        "<begin 1> ; annotation\n; #ignored\n#unit: UnitA\n<end 1>\n";
    require(eustrath::inspectScenarioStructure(script).sectionCount==2,"section count wrong");
}
void testOpeningStageSetup() {
    const std::string script=
        "<begin header>\n#stage: Sample Stage\n#mapfield: SampleMap\n#bgm: 08\n<end header>\n"
        "<begin 1>\n"
        "#join $pilot(Luke)\n#join $pilot(Tiana)\n"
        "#mount $unit(Huben Draknir) $pilot(Luke)\n"
        "#mount $unit(Scout-1) $pilot(Scout)\n#mount $unit(Scout-2) $pilot(Scout)\n"
        "#set $unit(Huben Draknir) $pos(11 22) $attr(ablevel=8) $attr(will=10) $attr(actcount=7000)\n"
        "#set $unit(Scout-1) $pos(22 7) $attr(ablevel=8)\n"
        "#appear $unit(Huben Draknir)\n#appear $unit(Scout-1)\n#appear $unit(Scout-2)\n"
        "#when $unit(any-enemy) isdestroyed, go 2\n"
        "#ignite $unit(Huben Draknir)\n#endchat\n<end 1>\n";
    const auto stage=eustrath::loadOpeningStage(script);
    require(stage.title=="Sample Stage"&&stage.mapData=="SampleMap","header fields lost");
    require(stage.bgm=="08","scenario BGM identifier was not preserved");
    require(stage.units.size()==3&&stage.liveUnits.size()==3,"opening Unit set incorrect");
    require(stage.pilots.size()==4,"repeated Pilot template was not cloned");
    require(stage.eventDescriptors.size()==1&&stage.effectRequests.size()==1&&stage.chatMarkers==1,
            "event/effect/chat setup incomplete");
    const auto* huben=eustrath::findUnitAt(stage,11,22);
    require(huben&&huben->name=="Huben Draknir","Unit coordinates did not resolve");
    require(huben->currentHp==2300&&huben->maxHp==2380,"native HP refill/level order incorrect");
    require(huben->currentEnergy==140&&huben->maxEnergy==148,"native EN refill/level order incorrect");
    const auto* luke=eustrath::findPilot(stage,"Luke");
    require(luke&&luke->currentWill==125,"native #will adjustment was not applied");
    require(huben->actionGauge==7000,"native #actcount was not applied");
    const auto* scout=eustrath::findPilot(stage,"Scout");
    const auto* scout2=eustrath::findPilot(stage,"Scout#2");
    require(scout&&scout2&&scout->pilotId==32&&scout2->pilotId==32,"Scout instances not distinct");
}

void testNativeMobilityMapAndBackpointerPath() {
    const auto map=eustrath::parseFieldMap("pl pl pl\npl pl pl\n");
    const auto placed=eustrath::buildUnitPlacementGrid(3,2,{{0,0}});
    const auto mobility=eustrath::buildNativeMobilityMap(map,{0,0},2,0,placed);
    require(mobility.cellMobility==std::vector<std::int32_t>({3,2,1,2,1,0}),
            "native mobility scores or queue tie order changed");
    const auto path=eustrath::reconstructNativeBackpointerPath(
        mobility.backpointers,3,2,{0,0},{1,1});
    require(path==std::vector<eustrath::CellPosition>({{0,1},{1,1}}),
            "native backpointer path order changed");

    const auto blocked=eustrath::buildUnitPlacementGrid(2,1,{{1,0}});
    const auto blockedMap=eustrath::parseFieldMap("pl pl\n");
    require(!eustrath::buildNativeMobilityMap(blockedMap,{0,0},4,0,blocked).canReach({1,0}),
            "occupied cell must use the native 36-point cost");
    require(eustrath::buildNativeMobilityMap(blockedMap,{0,0},36,0,blocked).canReach({1,0}),
            "occupied cell cost 36 boundary changed");
}

void testStage01FromExternalFiles(const char* scenarioPath,const char* mapPath) {
    const auto text=eustrath::loadScenarioText(scenarioPath);
    auto stage=eustrath::loadOpeningStage(text);
    const auto map=eustrath::parseFieldMap(eustrath::readTextFile(mapPath));
    require(map.width==30&&map.height==30,"original Stage01 map dimensions changed");
    require(stage.title=="An Encounter"&&stage.mapData=="Stage01","Stage01 header mismatch");
    require(stage.bgm=="08","original Stage01 BGM id mismatch");
    require(stage.units.size()==8&&stage.liveUnits.size()==8,"Stage01 Unit count mismatch");
    require(stage.pilots.size()==9,"Stage01 Pilot instance count mismatch");
    require(stage.eventDescriptors.size()==6&&stage.effectRequests.size()==1&&stage.chatMarkers==2,
            "Stage01 event/effect/chat registration mismatch");
    require(stage.commandCount==37,"Stage01 command count mismatch");
    const auto* huben=eustrath::findUnitAt(stage,11,22);
    require(huben&&huben->name=="Huben Draknir"&&huben->faction==0,"Huben placement/faction mismatch");
    require(huben->currentHp==2300&&huben->maxHp==2380&&huben->currentEnergy==140&&huben->maxEnergy==148,
            "Huben native stat/level setup mismatch");
    const auto* luke=eustrath::findPilot(stage,"Luke");
    require(luke&&luke->currentWill==125,"Stage01 native #will result mismatch");
    require(huben->actionGauge==7000,"Stage01 native #actcount result mismatch");
    const auto* pyro=eustrath::findUnitAt(stage,23,10);
    require(pyro&&pyro->attackPreference==0&&pyro->movePattern==4,"PyroKnight AI attributes mismatch");
    require(pyro->storedItemId&&*pyro->storedItemId==2,"Fire Jewel stored item mismatch");
    require(pyro->maxHp==2400&&pyro->currentHp==2300,"PyroKnight HP/level setup mismatch");
    const auto* scout=eustrath::findUnitAt(stage,22,7);
    require(scout&&scout->maxHp==1640&&scout->currentHp==1400,"Scout mechanical HP rule mismatch");
    require(stage.liveUnits.front()=="PyroKnight"&&stage.liveUnits.back()=="Huben Draknir",
            "native appear order mismatch");
    require(eustrath::firstPlayerControlledUnit(stage)=="Huben Draknir",
            "Stage01 first player-controlled Unit mismatch");
    require(eustrath::calculateNativeUnitMobility(stage,"Huben Draknir")==6 &&
            eustrath::calculateNativeMovementType(stage,"Huben Draknir")==0,
            "Huben native movement stats mismatch");
    require(eustrath::calculateNativeUnitMobility(stage,"Scout-1")==7 &&
            eustrath::calculateNativeMovementType(stage,"Scout-1")==2,
            "Scout boss mobility delegation / movement type mismatch");
    auto movement=eustrath::buildUnitMobilityMap(stage,map,"Huben Draknir");
    eustrath::CellPosition destination{-1,-1};
    for(int y=0;y<static_cast<int>(map.height)&&destination.x<0;++y) {
        for(int x=0;x<static_cast<int>(map.width);++x) {
            if(!movement.canReach({x,y}) || (x==11&&y==22)) continue;
            if(!eustrath::findUnitAt(stage,x,y)) { destination={x,y}; break; }
        }
    }
    require(destination.x>=0,"Stage01 has no reachable empty cell for Huben");
    const auto route=eustrath::executeNativePlayerMove(stage,"Huben Draknir",movement,destination);
    require(!route.empty()&&stage.playerDidMove&&stage.lastMovedUnit=="Huben Draknir",
            "native player move did not commit the reconstructed route");
    const auto* moved=eustrath::findUnitAt(stage,destination.x,destination.y);
    require(moved&&moved->name=="Huben Draknir","native player move did not update Unit position");
    bool secondMoveRejected=false;
    try { (void)eustrath::executeNativePlayerMove(stage,"Huben Draknir",movement,{11,22}); }
    catch(const std::runtime_error&) { secondMoveRejected=true; }
    require(secondMoveRejected,"second movement action was not gated");
    std::cout<<"Original Stage01 mobility/move passed: Huben mobility 6, route steps "
             <<route.size()<<", destination ("<<destination.x<<","<<destination.y<<")\n";
    std::cout<<"Original Stage01 setup passed: "<<stage.units.size()<<" Units, "
             <<stage.pilots.size()<<" Pilots, "<<stage.eventDescriptors.size()
             <<" events, map "<<map.width<<"x"<<map.height<<"\n";
}
}
int main(int argc,char** argv) {
    try {
        testDesKnownVectorAndScenarioTail();
        testFieldMap();
        testScenarioSectionOne();
        testOpeningStageSetup();
        testNativeMobilityMapAndBackpointerPath();
        if(argc==3)testStage01FromExternalFiles(argv[1],argv[2]);
        else if(argc!=1)throw std::runtime_error("usage: core_tests [Stage01.isn|Stage01.txt Stage01.fd]");
        std::cout<<"Eustrath native core tests passed\n";
        return 0;
    } catch(const std::exception& exception) {
        std::cerr<<"Native core test failed: "<<exception.what()<<"\n";
        return 1;
    }
}
