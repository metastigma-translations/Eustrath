#pragma once

#include "eustrath/field_map.hpp"
#include "eustrath/stage_setup.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace eustrath {

struct NativeMobilityMap {
    std::size_t width = 0;
    std::size_t height = 0;
    std::vector<std::int32_t> cellMobility;
    std::vector<std::uint8_t> backpointers;
    CellPosition start;

    std::size_t index(CellPosition cell) const;
    std::int32_t remainingAt(CellPosition cell) const;
    bool canReach(CellPosition cell) const;
};

std::vector<std::uint8_t> buildUnitPlacementGrid(
    std::size_t width,
    std::size_t height,
    const std::vector<CellPosition>& positions
);

std::vector<CellPosition> mapUnitPositions(const OpeningStage& stage);

NativeMobilityMap buildNativeMobilityMap(
    const FieldMap& map,
    CellPosition start,
    int mobility,
    int movementType,
    const std::vector<std::uint8_t>& unitPlaced
);

NativeMobilityMap buildUnitMobilityMap(
    const OpeningStage& stage,
    const FieldMap& map,
    const std::string& unitName
);

std::vector<CellPosition> reconstructNativeBackpointerPath(
    const std::vector<std::uint8_t>& backpointers,
    std::size_t width,
    std::size_t height,
    CellPosition start,
    CellPosition destination
);

int calculateNativeUnitMobility(const OpeningStage& stage, const std::string& unitName);
int calculateNativeMovementType(const OpeningStage& stage, const std::string& unitName);
std::string firstPlayerControlledUnit(const OpeningStage& stage);

// Mirrors the logical route/position update only. SDL animation is deliberately
// outside the game-state core; a successful move consumes this turn's move flag.
std::vector<CellPosition> executeNativePlayerMove(
    OpeningStage& stage,
    const std::string& unitName,
    const NativeMobilityMap& mobility,
    CellPosition destination
);

} // namespace eustrath
