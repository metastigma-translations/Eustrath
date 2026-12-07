#include "eustrath/stage_setup.hpp"

#include "eustrath/scenario.hpp"

#include <algorithm>
#include <array>
#include <cctype>
#include <sstream>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace eustrath {
namespace {

struct UnitInfo {
    const char* modelName;
    int unitId, maxHp, maxEnergy, armor, barrier, power, mobility, movementType;
};
struct PilotDefinition { const char* name; int id; int initialWill; };

constexpr std::array<UnitInfo, 43> kUnitInfo{{
    {"Tianerx",0,2100,150,0,150,15,7,1}, {"Super Tianerx",1,3200,200,50,250,25,8,2},
    {"Huben Draknir",2,2300,140,50,150,10,6,0}, {"Super Huben Draknir",3,3800,210,100,300,25,7,1},
    {"Yughelle",4,3100,120,250,200,10,6,0}, {"Rhimstol",5,2400,150,0,200,15,8,2},
    {"Ignar Trakhis",6,5000,190,150,500,20,7,1}, {"Ignar Trakhis Optimus",7,12000,220,300,900,40,9,2},
    {"Fraghion",8,3000,210,100,250,25,7,2}, {"Inishiard",9,2800,150,100,300,20,7,1},
    {"Razhikale",10,3900,140,250,250,15,7,0}, {"Phalarinx",11,2600,190,0,200,25,9,2},
    {"Legnus",12,3500,300,100,500,15,8,2}, {"Legnus Optimus",13,30000,350,300,1000,50,10,2},
    {"Celtakroth",14,20000,230,1000,1000,40,8,1}, {"Hekanticlus",15,30000,240,2500,0,45,7,1},
    {"Amorsyth",16,1200,100,0,0,10,7,2}, {"Darmthir",17,2700,170,50,100,15,6,2},
    {"Wiveather",18,2600,180,0,250,15,7,2}, {"Yudenthile",19,2500,130,100,250,10,6,0},
    {"Ghallianne",20,2800,160,50,200,15,8,0}, {"Zeeyown",21,4000,210,150,150,10,7,1},
    {"Juthersse",22,2500,150,100,200,10,7,0}, {"Devikher",23,2600,160,50,200,25,8,0},
    {"Riebenhile",24,2500,170,0,250,15,6,1}, {"PyroKnight",25,2300,150,100,150,15,7,1},
    {"HydroKnight",26,2000,130,150,150,15,7,0}, {"AeroKnight",27,1900,120,50,100,20,7,2},
    {"GeoKnight",28,2500,140,200,200,10,6,0}, {"Centurion Altered",29,3500,160,600,0,25,7,1},
    {"Centurion",30,2500,140,500,0,20,6,1}, {"Swordsman Altered",31,3200,140,500,0,15,7,0},
    {"Swordsman",32,2100,120,300,0,10,6,0}, {"Defender Altered",33,3400,130,700,0,10,6,0},
    {"Defender",34,2600,100,400,0,5,5,0}, {"Sniper Altered",35,2700,120,300,0,15,6,0},
    {"Sniper",36,1900,100,200,0,10,5,0}, {"Cavalry Altered",37,3000,130,400,0,15,7,1},
    {"Cavalry",38,2200,110,250,0,10,6,1}, {"Infantry Altered",39,2800,140,250,0,10,6,0},
    {"Infantry",40,2100,120,100,0,5,5,0}, {"Scout Altered",41,2400,120,300,0,10,7,2},
    {"Scout",42,1400,100,150,0,5,6,2}
}};
constexpr std::array<PilotDefinition, 34> kPilots{{
    {"Tiana",0,113},{"Luke",1,115},{"Harvein",2,103},{"Sarah",3,96},{"Wenceslas",4,116},
    {"Ellion",5,105},{"Felder",6,107},{"Duran",7,114},{"Millia",8,106},{"Ascard",9,150},
    {"Tys",10,95},{"Evelin",11,99},{"Elvin",12,101},{"Esteban",13,94},{"Robin",14,86},
    {"Clause",15,108},{"Frederick",16,102},{"Arvel",17,98},{"Karl",18,93},{"Wilbert",19,109},
    {"Halbert",20,90},{"Phyllis",21,97},{"Libria",22,110},{"Rinia",23,111},{"Officer A",24,92},
    {"Officer B",25,112},{"Officer C",26,104},{"Swordsman",27,88},{"Defender",28,91},
    {"Sniper",29,87},{"Cavalry",30,89},{"Infantry",31,85},{"Scout",32,84},{"Mad Elemental",33,100}
}};

struct Reference { std::string name; std::string argument; };

std::string trim(std::string_view value) {
    const auto first = value.find_first_not_of(" \t\r\n");
    if (first == std::string_view::npos) return {};
    const auto last = value.find_last_not_of(" \t\r\n");
    return std::string(value.substr(first, last - first + 1));
}
std::string lower(std::string value) {
    std::transform(value.begin(), value.end(), value.begin(),
        [](unsigned char ch) { return static_cast<char>(std::tolower(ch)); });
    return value;
}
std::string withoutInlineComment(const std::string& source) {
    int depth = 0; char quote = 0; bool escaped = false;
    for (std::size_t i = 0; i < source.size(); ++i) {
        const char ch = source[i];
        if (quote != 0) {
            if (escaped) escaped = false;
            else if (ch == '\\') escaped = true;
            else if (ch == quote) quote = 0;
            continue;
        }
        if (ch == '"' || ch == '\'') quote = ch;
        else if (ch == '(') ++depth;
        else if (ch == ')' && depth > 0) --depth;
        else if (ch == ';' && depth == 0) return trim(std::string_view(source).substr(0, i));
    }
    return trim(source);
}
bool sectionMarker(const std::string& source, const char* kind, std::string& label) {
    const auto line = withoutInlineComment(source);
    const std::string prefix = std::string("<") + kind;
    if (line.size() <= prefix.size() || line.compare(0, prefix.size(), prefix) != 0) return false;
    if (line[prefix.size()] != ' ' && line[prefix.size()] != '\t') return false;
    if (line.back() != '>') return false;
    label = trim(std::string_view(line).substr(prefix.size(), line.size() - prefix.size() - 1));
    return !label.empty();
}
std::pair<std::string,std::string> splitDirective(const std::string& source) {
    const auto line = withoutInlineComment(source);
    if (line.empty() || line.front() != '#') return {};
    std::size_t end = 1;
    while (end < line.size() &&
           (std::isalnum(static_cast<unsigned char>(line[end])) != 0 ||
            line[end] == '_' || line[end] == '-')) ++end;
    if (end == 1) return {};
    auto payload = trim(std::string_view(line).substr(end));
    if (!payload.empty() && payload.front() == ':') {
        payload = trim(std::string_view(payload).substr(1));
    }
    return {lower(line.substr(1, end - 1)), payload};
}
std::vector<Reference> references(const std::string& payload) {
    std::vector<Reference> result;
    for (std::size_t i = 0; i < payload.size();) {
        if (payload[i] != '$') { ++i; continue; }
        const auto start = i++;
        const auto nameStart = i;
        while (i < payload.size() &&
               (std::isalnum(static_cast<unsigned char>(payload[i])) != 0 ||
                payload[i] == '_' || payload[i] == '-')) ++i;
        if (i == nameStart || i >= payload.size() || payload[i] != '(') {
            i = start + 1; continue;
        }
        const auto name = lower(payload.substr(nameStart, i - nameStart));
        const auto argumentStart = ++i;
        int depth = 1; char quote = 0; bool escaped = false;
        while (i < payload.size() && depth > 0) {
            const char ch = payload[i];
            if (quote != 0) {
                if (escaped) escaped = false;
                else if (ch == '\\') escaped = true;
                else if (ch == quote) quote = 0;
            } else if (ch == '"' || ch == '\'') quote = ch;
            else if (ch == '(') ++depth;
            else if (ch == ')') --depth;
            ++i;
        }
        if (depth != 0) throw std::runtime_error("unbalanced scenario reference in: " + payload);
        result.push_back({name, trim(std::string_view(payload).substr(argumentStart, i - argumentStart - 1))});
    }
    return result;
}
const UnitInfo& resolveUnitInfo(const std::string& instanceName) {
    for (const auto& info : kUnitInfo) if (instanceName == info.modelName) return info;
    for (const auto& info : kUnitInfo) {
        const std::string prefix = std::string(info.modelName) + "-";
        if (instanceName.rfind(prefix, 0) == 0) return info;
    }
    throw std::runtime_error("no native UnitInfo entry for scenario unit: " + instanceName);
}
const PilotDefinition& resolvePilot(const std::string& name) {
    const auto found = std::find_if(kPilots.begin(), kPilots.end(),
        [&](const PilotDefinition& pilot) { return name == pilot.name; });
    if (found == kPilots.end()) throw std::runtime_error("no native PilotInfo entry for scenario pilot: " + name);
    return *found;
}
UnitInstance* findUnit(OpeningStage& stage, const std::string& name) {
    const auto it = std::find_if(stage.units.begin(), stage.units.end(),
        [&](const UnitInstance& unit) { return unit.name == name; });
    return it == stage.units.end() ? nullptr : &*it;
}
PilotInstance* findPilotMutable(OpeningStage& stage, const std::string& name) {
    const auto it = std::find_if(stage.pilots.begin(), stage.pilots.end(),
        [&](const PilotInstance& pilot) { return pilot.name == name; });
    return it == stage.pilots.end() ? nullptr : &*it;
}
PilotInstance* findPilotByTemplate(OpeningStage& stage, const std::string& templateName,
                                   bool requireUnmounted) {
    for (auto& pilot : stage.pilots) {
        if (pilot.templateName == templateName && (!requireUnmounted || !pilot.unitName)) return &pilot;
    }
    return nullptr;
}
PilotInstance& createPilot(OpeningStage& stage, const std::string& templateName) {
    const auto& definition = resolvePilot(templateName);
    PilotInstance pilot;
    pilot.templateName = templateName;
    pilot.pilotId = definition.id;
    pilot.initialWill = definition.initialWill;
    pilot.currentWill = definition.initialWill;
    pilot.faction = 1;
    pilot.playerControlled = false;
    pilot.name = templateName;
    if (findPilotMutable(stage, pilot.name) != nullptr) {
        std::size_t suffix = 2;
        do { pilot.name = templateName + "#" + std::to_string(suffix++); }
        while (findPilotMutable(stage, pilot.name) != nullptr);
    }
    stage.pilots.push_back(std::move(pilot));
    return stage.pilots.back();
}
PilotInstance& getOrCreatePilotForMount(OpeningStage& stage, const std::string& templateName) {
    if (auto* existing = findPilotByTemplate(stage, templateName, true)) return *existing;
    return createPilot(stage, templateName);
}
void recalculateMaxima(UnitInstance& unit, const PilotInstance& pilot) {
    const bool mechanical = unit.unitInfoId == 15 || unit.unitInfoId > 28;
    unit.maxHp = unit.baseMaxHp + pilot.level * (mechanical ? 30 : 10);
    unit.maxEnergy = unit.baseMaxEnergy + pilot.level;
}
void applyJoin(OpeningStage& stage, const std::string& pilotName) {
    auto* pilot = findPilotByTemplate(stage, pilotName, false);
    if (!pilot) pilot = &createPilot(stage, pilotName);
    pilot->faction = 0;
    pilot->playerControlled = true;
}
void applyMount(OpeningStage& stage, const std::string& unitName, const std::string& pilotTemplate) {
    if (findUnit(stage, unitName)) throw std::runtime_error("duplicate native Unit mount: " + unitName);
    const auto& info = resolveUnitInfo(unitName);
    auto& pilot = getOrCreatePilotForMount(stage, pilotTemplate);
    UnitInstance unit;
    unit.name = unitName; unit.modelName = info.modelName; unit.unitInfoId = info.unitId;
    unit.baseMaxHp = info.maxHp; unit.baseMaxEnergy = info.maxEnergy;
    unit.baseMobility = info.mobility; unit.baseMovementType = info.movementType;
    unit.maxHp = info.maxHp + pilot.level * ((info.unitId == 15 || info.unitId > 28) ? 30 : 10);
    unit.maxEnergy = info.maxEnergy + pilot.level;
    unit.currentHp = unit.maxHp; unit.currentEnergy = unit.maxEnergy;
    unit.faction = pilot.faction; unit.pilotName = pilot.name; pilot.unitName = unitName;
    stage.units.push_back(std::move(unit));
}
int integerValue(const std::string& raw, const std::string& attribute) {
    std::istringstream input(raw); int value = 0; std::string trailing;
    if (!(input >> value) || (input >> trailing)) {
        throw std::runtime_error(attribute + " expects one integer: " + raw);
    }
    return value;
}
void applyUnitAttribute(OpeningStage& stage, UnitInstance& unit,
                        const std::string& key, const std::string& rawValue) {
    const auto attribute = lower(trim(key)); const auto value = trim(rawValue);
    if (attribute == "ablevel") {
        if (!unit.pilotName) throw std::runtime_error("#set ablevel requires a mounted Pilot");
        auto* pilot = findPilotMutable(stage, *unit.pilotName);
        if (!pilot) throw std::runtime_error("mounted Pilot reference is missing");
        pilot->level = std::min(99, integerValue(value, attribute));
        recalculateMaxima(unit, *pilot);
    } else if (attribute == "actcount") {
        unit.actionGauge = integerValue(value, attribute);
    } else if (attribute == "will" || attribute == "abwill") {
        if (!unit.pilotName) return;
        auto* pilot = findPilotMutable(stage, *unit.pilotName);
        if (!pilot) throw std::runtime_error("mounted Pilot reference is missing");
        const auto change = integerValue(value, attribute);
        if (attribute == "abwill") {
            pilot->currentWill = change;
        } else if (pilot->pilotId != 9 && pilot->pilotId != 33) {
            pilot->currentWill = std::clamp(pilot->currentWill + change, 20, 180);
        }
    } else if (attribute == "mobility") {
        unit.mobilityUpgrade = std::max(0, unit.mobilityUpgrade + integerValue(value, attribute));
    } else if (attribute == "attackpreference") {
        const auto mode = lower(value);
        if (mode == "passive") unit.attackPreference = 0;
        else if (mode == "restricted") unit.attackPreference = 1;
        else if (mode == "allout") unit.attackPreference = 2;
        else throw std::runtime_error("unsupported attackpreference value: " + value);
    } else if (attribute == "movepattern") {
        const auto mode = lower(value.substr(0, value.find(' ')));
        if (mode == "nearenemy") unit.movePattern = 0;
        else if (mode == "mincostenemy") unit.movePattern = 1;
        else if (mode == "specificunit") unit.movePattern = 2;
        else if (mode == "specificpos") unit.movePattern = 3;
        else if (mode == "specificregion") unit.movePattern = 4;
        else if (mode == "nomovement" || mode == "stayuntil") unit.movePattern = 5;
        else throw std::runtime_error("unsupported movepattern value: " + value);
    } else if (attribute == "bossunit") {
        const auto* boss = findUnit(stage, value);
        if (!boss) throw std::runtime_error("bossunit references missing Unit: " + value);
        unit.bossUnitName = value;
        const int bossMovementType = boss->movementTypeAsBoss.value_or(
            std::max(boss->baseMovementType, boss->equippedMovementTypeIncrement));
        const int ownMovementType = std::max(
            unit.baseMovementType, unit.equippedMovementTypeIncrement);
        if (bossMovementType > ownMovementType) unit.movementTypeAsBoss = bossMovementType;
    } else {
        throw std::runtime_error("unsupported Stage01 startup Unit attribute: " + attribute);
    }
}
void applySet(OpeningStage& stage, const std::vector<Reference>& refs) {
    if (refs.empty() || refs.front().name != "unit") {
        throw std::runtime_error("#set requires a leading $unit(...) reference");
    }
    auto* unit = findUnit(stage, refs.front().argument);
    if (!unit) throw std::runtime_error("#set references a Unit which is not mounted: " + refs.front().argument);
    for (std::size_t i = 1; i < refs.size(); ++i) {
        const auto& ref = refs[i];
        if (ref.name == "pos") {
            std::istringstream position(ref.argument); CellPosition cell; std::string trailing;
            if (!(position >> cell.x >> cell.y) || (position >> trailing)) {
                throw std::runtime_error("$pos expects exactly two integer coordinates: " + ref.argument);
            }
            unit->position = cell;
        } else if (ref.name == "attr") {
            const auto equals = ref.argument.find('=');
            if (equals == std::string::npos) throw std::runtime_error("$attr requires name=value");
            applyUnitAttribute(stage, *unit, ref.argument.substr(0, equals), ref.argument.substr(equals + 1));
        } else if (ref.name == "item") {
            unit->storedItemName = ref.argument;
            if (ref.argument == "Fire Jewel") unit->storedItemId = 2;
            else throw std::runtime_error("unmapped native stored item in Stage01: " + ref.argument);
        } else {
            throw std::runtime_error("unsupported reference in startup #set: $" + ref.name);
        }
    }
}
void applyAppear(OpeningStage& stage, const std::string& unitName) {
    auto* unit = findUnit(stage, unitName);
    if (!unit) throw std::runtime_error("#appear references an unmounted Unit: " + unitName);
    if (unit->visible) throw std::runtime_error("duplicate #appear for Unit: " + unitName);
    unit->visible = true; stage.liveUnits.push_back(unitName);
}
void applyHeaderMetadata(OpeningStage& stage, const std::string& name, const std::string& payload) {
    if (name == "stage") stage.title = payload;
    else if (name == "mapimage") stage.mapImage = payload;
    else if (name == "mapfield") stage.mapData = payload;
    else if (name == "bgm") stage.bgm = payload;
    else if (name == "win") stage.winCondition = payload;
    else if (name == "lose") stage.loseCondition = payload;
}

} // namespace

OpeningStage loadOpeningStage(const std::string& scenarioText) {
    (void)inspectScenarioStructure(scenarioText);
    OpeningStage stage;
    std::istringstream input(scenarioText);
    std::string rawLine, currentSection;
    bool inSectionOne = false, inHeader = false;
    std::size_t lineNumber = 0;
    while (std::getline(input, rawLine)) {
        ++lineNumber; const auto line = trim(rawLine);
        if (line.empty() || line.front() == ';') continue;
        std::string label;
        if (sectionMarker(line, "begin", label)) {
            currentSection = label; inSectionOne = label == "1"; inHeader = label == "header";
            continue;
        }
        if (sectionMarker(line, "end", label)) {
            currentSection.clear(); inSectionOne = false; inHeader = false; continue;
        }
        if (line.front() != '#') continue;
        const auto [name, payload] = splitDirective(line);
        if (name.empty()) continue;
        try {
            if (inHeader) { applyHeaderMetadata(stage, name, payload); continue; }
            if (!inSectionOne) continue;
            const auto refs = references(payload);
            if (name == "join" && refs.size() == 1 && refs[0].name == "pilot") {
                applyJoin(stage, refs[0].argument);
            } else if (name == "mount" && refs.size() == 2 &&
                       refs[0].name == "unit" && refs[1].name == "pilot") {
                applyMount(stage, refs[0].argument, refs[1].argument);
            } else if (name == "set") {
                applySet(stage, refs);
            } else if (name == "appear" && refs.size() == 1 && refs[0].name == "unit") {
                applyAppear(stage, refs[0].argument);
            } else if (name == "ignite" && refs.size() == 1) {
                stage.effectRequests.push_back("ignite:" + refs[0].name + ":" + refs[0].argument);
            } else if (name == "when") {
                stage.eventDescriptors.push_back(payload);
            } else if (name == "endchat") {
                ++stage.chatMarkers;
            } else {
                throw std::runtime_error("unsupported active startup directive #" + name);
            }
            ++stage.commandCount;
        } catch (const std::exception& exception) {
            throw std::runtime_error("scenario section 1 line " + std::to_string(lineNumber) +
                                     ": " + exception.what());
        }
    }
    if (stage.units.empty()) throw std::runtime_error("scenario section 1 did not create any Units");
    return stage;
}

const UnitInstance* findUnitAt(const OpeningStage& stage, int x, int y) {
    for (auto it = stage.units.rbegin(); it != stage.units.rend(); ++it) {
        if (it->visible && it->position && it->position->x == x && it->position->y == y) return &*it;
    }
    return nullptr;
}
const PilotInstance* findPilot(const OpeningStage& stage, const std::string& instanceName) {
    const auto it = std::find_if(stage.pilots.begin(), stage.pilots.end(),
        [&](const PilotInstance& pilot) { return pilot.name == instanceName; });
    return it == stage.pilots.end() ? nullptr : &*it;
}
} // namespace eustrath
