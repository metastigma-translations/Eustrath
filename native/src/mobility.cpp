#include "eustrath/mobility.hpp"

#include <algorithm>
#include <array>
#include <limits>
#include <queue>
#include <stdexcept>
#include <string>
#include <unordered_set>
#include <utility>

namespace eustrath {
namespace {

struct Neighbour { int dx; int dy; std::uint8_t backpointer; };

constexpr std::array<Neighbour, 4> kFromOrigin{{
    {1,0,2}, {0,1,3}, {-1,0,4}, {0,-1,5}
}};
constexpr std::array<Neighbour, 4> kFromDown{{
    {0,1,3}, {1,0,2}, {-1,0,4}, {0,-1,5}
}};
constexpr std::array<Neighbour, 4> kFromLeft{{
    {-1,0,4}, {1,0,2}, {0,1,3}, {0,-1,5}
}};
constexpr std::array<Neighbour, 4> kFromUp{{
    {0,-1,5}, {1,0,2}, {0,1,3}, {-1,0,4}
}};

const std::array<Neighbour, 4>& neighboursFor(std::uint8_t code) {
    switch (code) {
        case 3: return kFromDown;
        case 4: return kFromLeft;
        case 5: return kFromUp;
        case 1:
        case 2:
        default: return kFromOrigin;
    }
}

struct QueueNode {
    std::int32_t priority;
    std::uint64_t sequence;
    std::size_t index;
};

struct QueueOrder {
    bool operator()(const QueueNode& left, const QueueNode& right) const {
        if (left.priority != right.priority) return left.priority > right.priority;
        // The native sorted array inserts equal-priority new nodes before old ones.
        return left.sequence < right.sequence;
    }
};

const UnitInstance* findUnit(const OpeningStage& stage, const std::string& name) {
    const auto found = std::find_if(stage.units.begin(), stage.units.end(),
        [&](const UnitInstance& unit) { return unit.name == name; });
    return found == stage.units.end() ? nullptr : &*found;
}

const PilotInstance* findPilot(const OpeningStage& stage, const std::string& name) {
    return eustrath::findPilot(stage, name);
}

int mobilityRecursive(
    const OpeningStage& stage,
    const std::string& name,
    std::unordered_set<std::string>& visiting
) {
    const auto* unit = findUnit(stage, name);
    if (!unit) throw std::runtime_error("mobility requested for unknown Unit: " + name);
    if (!visiting.insert(name).second) {
        throw std::runtime_error("bossUnit mobility cycle detected at " + name);
    }

    int result = 0;
    if (unit->bossUnitName) {
        result = mobilityRecursive(stage, *unit->bossUnitName, visiting);
    } else {
        const long long calculated = static_cast<long long>(unit->baseMobility) +
            unit->mobilityUpgrade + unit->equippedMobilityIncrement +
            unit->pilotActiveMobilityPP;
        if (calculated < 0 || calculated > std::numeric_limits<int>::max()) {
            throw std::runtime_error("resolved Unit mobility is outside the native integer range");
        }
        result = static_cast<int>(calculated);
    }

    visiting.erase(name);
    return result;
}

bool inside(const FieldMap& map, CellPosition cell) {
    return cell.x >= 0 && cell.y >= 0 &&
        static_cast<std::size_t>(cell.x) < map.width &&
        static_cast<std::size_t>(cell.y) < map.height;
}

} // namespace

std::size_t NativeMobilityMap::index(CellPosition cell) const {
    if (cell.x < 0 || cell.y < 0 ||
        static_cast<std::size_t>(cell.x) >= width ||
        static_cast<std::size_t>(cell.y) >= height) {
        throw std::out_of_range("mobility cell is outside the map");
    }
    return static_cast<std::size_t>(cell.y) * width + static_cast<std::size_t>(cell.x);
}

std::int32_t NativeMobilityMap::remainingAt(CellPosition cell) const {
    return cellMobility[index(cell)];
}

bool NativeMobilityMap::canReach(CellPosition cell) const {
    return remainingAt(cell) > 0;
}

std::vector<std::uint8_t> buildUnitPlacementGrid(
    std::size_t width,
    std::size_t height,
    const std::vector<CellPosition>& positions
) {
    if (width == 0 || height == 0) throw std::invalid_argument("map dimensions must be positive");
    if (width > std::numeric_limits<std::size_t>::max() / height) {
        throw std::invalid_argument("map dimensions overflow native address range");
    }

    std::vector<std::uint8_t> placed(width * height, 0);
    for (std::size_t i = 0; i < positions.size(); ++i) {
        const auto cell = positions[i];
        if (cell.x < 0 || cell.y < 0 ||
            static_cast<std::size_t>(cell.x) >= width ||
            static_cast<std::size_t>(cell.y) >= height) {
            throw std::out_of_range(
                "Map.unitList position " + std::to_string(i) + " is outside the map");
        }
        const auto index = static_cast<std::size_t>(cell.y) * width +
                           static_cast<std::size_t>(cell.x);
        placed[index] = 1;
    }
    return placed;
}

std::vector<CellPosition> mapUnitPositions(const OpeningStage& stage) {
    std::vector<CellPosition> positions;
    positions.reserve(stage.liveUnits.size());
    for (const auto& name : stage.liveUnits) {
        const auto* unit = findUnit(stage, name);
        if (!unit) throw std::runtime_error("live Unit is missing from native stage: " + name);
        if (!unit->position) throw std::runtime_error("live Unit has no position: " + name);
        positions.push_back(*unit->position);
    }
    return positions;
}

NativeMobilityMap buildNativeMobilityMap(
    const FieldMap& map,
    CellPosition start,
    int mobility,
    int movementType,
    const std::vector<std::uint8_t>& unitPlaced
) {
    if (map.width == 0 || map.height == 0) {
        throw std::invalid_argument("field map dimensions must be positive");
    }
    if (map.width > std::numeric_limits<std::size_t>::max() / map.height) {
        throw std::invalid_argument("field map dimensions overflow native address range");
    }
    const auto area = map.width * map.height;
    if (map.fieldTypes.size() != area) {
        throw std::invalid_argument("field map is missing its native fieldType grid");
    }
    if (mobility < 0 || mobility == std::numeric_limits<int>::max()) {
        throw std::invalid_argument("mobility is outside the native signed 32-bit range");
    }
    if (movementType < 0 || movementType > 2) {
        throw std::invalid_argument("movementType must be Walk(0), Hover(1), or Fly(2)");
    }
    if (unitPlaced.size() != area) {
        throw std::invalid_argument("unitPlaced grid size does not match field map");
    }
    if (!inside(map, start)) throw std::out_of_range("mobility start is outside the map");

    NativeMobilityMap result;
    result.width = map.width;
    result.height = map.height;
    result.start = start;
    result.cellMobility.assign(area, 0);
    result.backpointers.assign(area, 0);

    const auto startIndex = static_cast<std::size_t>(start.y) * map.width +
                            static_cast<std::size_t>(start.x);
    const auto startRemaining = static_cast<std::int32_t>(mobility + 1);
    result.cellMobility[startIndex] = startRemaining;
    result.backpointers[startIndex] = 1;

    std::priority_queue<QueueNode, std::vector<QueueNode>, QueueOrder> queue;
    std::uint64_t sequence = 0;
    queue.push({startRemaining, sequence++, startIndex});

    while (!queue.empty()) {
        const auto current = queue.top();
        queue.pop();

        // Native visitCell reads the current cellMobility again, not the queued score.
        const auto currentRemaining = result.cellMobility[current.index];
        if (currentRemaining <= 0) continue;

        const auto x = static_cast<int>(current.index % map.width);
        const auto y = static_cast<int>(current.index / map.width);
        const auto& neighbours = neighboursFor(result.backpointers[current.index]);

        for (const auto& direction : neighbours) {
            const int nextX = x + direction.dx;
            const int nextY = y + direction.dy;
            const CellPosition next{nextX, nextY};
            if (!inside(map, next)) continue;

            const auto nextIndex = static_cast<std::size_t>(nextY) * map.width +
                                   static_cast<std::size_t>(nextX);
            std::int32_t cost = 36;
            if (unitPlaced[nextIndex] == 0) {
                cost = nativeMovementCost(map.fieldTypes[nextIndex], movementType);
                if (cost < 0) throw std::runtime_error("negative native movement cost is unsupported");
            }

            const auto candidate = currentRemaining - cost;
            if (candidate > result.cellMobility[nextIndex]) {
                result.cellMobility[nextIndex] = candidate;
                result.backpointers[nextIndex] = direction.backpointer;
                queue.push({candidate, sequence++, nextIndex});
            }
        }
    }

    return result;
}

int calculateNativeUnitMobility(const OpeningStage& stage, const std::string& unitName) {
    std::unordered_set<std::string> visiting;
    return mobilityRecursive(stage, unitName, visiting);
}

int calculateNativeMovementType(const OpeningStage& stage, const std::string& unitName) {
    const auto* unit = findUnit(stage, unitName);
    if (!unit) throw std::runtime_error("movementType requested for unknown Unit: " + unitName);
    if (unit->movementTypeAsBoss) return *unit->movementTypeAsBoss;
    return std::max(unit->baseMovementType, unit->equippedMovementTypeIncrement);
}

NativeMobilityMap buildUnitMobilityMap(
    const OpeningStage& stage,
    const FieldMap& map,
    const std::string& unitName
) {
    const auto* unit = findUnit(stage, unitName);
    if (!unit) throw std::runtime_error("mobility map requested for unknown Unit: " + unitName);
    if (!unit->position) throw std::runtime_error("mobility map Unit has no cellPosition: " + unitName);
    const auto positions = mapUnitPositions(stage);
    const auto placed = buildUnitPlacementGrid(map.width, map.height, positions);
    return buildNativeMobilityMap(
        map, *unit->position,
        calculateNativeUnitMobility(stage, unitName),
        calculateNativeMovementType(stage, unitName),
        placed
    );
}

std::vector<CellPosition> reconstructNativeBackpointerPath(
    const std::vector<std::uint8_t>& backpointers,
    std::size_t width,
    std::size_t height,
    CellPosition start,
    CellPosition destination
) {
    if (width == 0 || height == 0 || width > std::numeric_limits<std::size_t>::max() / height ||
        backpointers.size() != width * height) {
        throw std::invalid_argument("backpointer grid dimensions do not match");
    }
    const auto inBounds = [&](CellPosition cell) {
        return cell.x >= 0 && cell.y >= 0 &&
            static_cast<std::size_t>(cell.x) < width &&
            static_cast<std::size_t>(cell.y) < height;
    };
    if (!inBounds(start) || !inBounds(destination)) {
        throw std::out_of_range("movement path endpoint is outside the map");
    }
    const auto indexOf = [&](CellPosition cell) {
        return static_cast<std::size_t>(cell.y) * width + static_cast<std::size_t>(cell.x);
    };
    const auto originIndex = indexOf(start);
    if (backpointers[originIndex] != 1) {
        throw std::runtime_error("movement path origin does not contain native marker 1");
    }
    if (start.x == destination.x && start.y == destination.y) return {};

    std::vector<CellPosition> reversePath;
    std::vector<std::uint8_t> visited(width * height, 0);
    auto current = destination;
    while (current.x != start.x || current.y != start.y) {
        const auto index = indexOf(current);
        if (visited[index] != 0) throw std::runtime_error("movement backpointer grid contains a cycle");
        visited[index] = 1;
        const auto code = backpointers[index];
        reversePath.push_back(current);
        switch (code) {
            case 2: --current.x; break; // predecessor is left
            case 3: --current.y; break; // predecessor is up
            case 4: ++current.x; break; // predecessor is right
            case 5: ++current.y; break; // predecessor is down
            case 0: throw std::runtime_error("movement destination has no native predecessor");
            case 1: throw std::runtime_error("unexpected native origin marker inside movement path");
            default: throw std::runtime_error("invalid native movement backpointer code");
        }
        if (!inBounds(current)) throw std::runtime_error("movement backpointer escaped the field map");
    }
    std::reverse(reversePath.begin(), reversePath.end());
    return reversePath;
}

std::string firstPlayerControlledUnit(const OpeningStage& stage) {
    for (const auto& name : stage.liveUnits) {
        const auto* unit = findUnit(stage, name);
        if (!unit || unit->faction != 0 || !unit->pilotName) continue;
        const auto* pilot = findPilot(stage, *unit->pilotName);
        if (pilot && pilot->playerControlled) return name;
    }
    return {};
}

std::vector<CellPosition> executeNativePlayerMove(
    OpeningStage& stage,
    const std::string& unitName,
    const NativeMobilityMap& mobility,
    CellPosition destination
) {
    if (stage.playerDidMove) throw std::runtime_error("the active player's movement action is already used");
    UnitInstance* unit = nullptr;
    for (auto& candidate : stage.units) if (candidate.name == unitName) { unit = &candidate; break; }
    if (!unit) throw std::runtime_error("movement actor is not loaded: " + unitName);
    if (!unit->position || mobility.start.x != unit->position->x ||
        mobility.start.y != unit->position->y) {
        throw std::runtime_error("mobility map does not belong to the Unit's current position");
    }
    if (firstPlayerControlledUnit(stage) != unitName) {
        throw std::runtime_error("only the scheduler's first player-controlled Unit may move in this slice");
    }
    if (!inside(FieldMap{mobility.width,mobility.height,{},{}}, destination)) {
        throw std::out_of_range("movement destination is outside the map");
    }
    if (destination.x == unit->position->x && destination.y == unit->position->y) {
        throw std::runtime_error("movement destination is the current cell");
    }
    for (const auto& name : stage.liveUnits) {
        if (name == unitName) continue;
        const auto* other = findUnit(stage, name);
        if (other && other->position &&
            other->position->x == destination.x && other->position->y == destination.y) {
            throw std::runtime_error("movement destination is occupied by Unit " + name);
        }
    }
    if (!mobility.canReach(destination)) {
        throw std::runtime_error("movement destination is outside native mobility reach");
    }
    auto path = reconstructNativeBackpointerPath(
        mobility.backpointers, mobility.width, mobility.height, mobility.start, destination);
    if (path.empty()) throw std::runtime_error("movement route is empty");
    unit->position = destination;
    stage.playerDidMove = true;
    stage.lastMovedUnit = unitName;
    stage.lastMovementPath = path;
    return path;
}

} // namespace eustrath
