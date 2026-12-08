#pragma once

#include <cstddef>
#include <optional>
#include <string>
#include <vector>

namespace eustrath {

struct CellPosition {
    int x = 0;
    int y = 0;

    friend bool operator==(const CellPosition& left, const CellPosition& right) noexcept {
        return left.x == right.x && left.y == right.y;
    }
    friend bool operator!=(const CellPosition& left, const CellPosition& right) noexcept {
        return !(left == right);
    }
};

struct PilotInstance {
    std::string name;
    std::string templateName;
    int pilotId = -1;
    int faction = 1;
    bool playerControlled = false;
    int level = 0;
    int initialWill = 0;
    int currentWill = 0;
    std::optional<std::string> unitName;
};

struct UnitInstance {
    std::string name;
    std::string modelName;
    int unitInfoId = -1;
    int baseMaxHp = 0;
    int baseMaxEnergy = 0;
    int maxHp = 0;
    int maxEnergy = 0;
    int currentHp = 0;
    int currentEnergy = 0;
    int actionGauge = 0;
    int baseMobility = 0;
    int mobilityUpgrade = 0;
    int equippedMobilityIncrement = 0;
    int pilotActiveMobilityPP = 0;
    int baseMovementType = 0;
    int equippedMovementTypeIncrement = 0;
    int faction = 1;
    int attackPreference = 0;
    int movePattern = 0;
    std::optional<CellPosition> position;
    std::optional<std::string> pilotName;
    std::optional<std::string> bossUnitName;
    std::optional<int> movementTypeAsBoss;
    std::optional<std::string> storedItemName;
    std::optional<int> storedItemId;
    bool visible = false;
};

struct OpeningStage {
    std::string title, mapImage, mapData, bgm, winCondition, loseCondition;
    std::vector<PilotInstance> pilots;
    std::vector<UnitInstance> units;
    std::vector<std::string> liveUnits;
    std::vector<std::string> eventDescriptors;
    std::vector<std::string> effectRequests;
    std::size_t commandCount = 0;
    std::size_t chatMarkers = 0;
    bool playerDidMove = false;
    std::string lastMovedUnit;
    std::vector<CellPosition> lastMovementPath;
};

OpeningStage loadOpeningStage(const std::string& scenarioText);
const UnitInstance* findUnitAt(const OpeningStage& stage, int x, int y);
const PilotInstance* findPilot(const OpeningStage& stage, const std::string& instanceName);

} // namespace eustrath
