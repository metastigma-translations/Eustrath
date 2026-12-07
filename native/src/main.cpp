#include "eustrath/field_map.hpp"
#include "eustrath/mobility.hpp"
#include "eustrath/scenario.hpp"
#include "eustrath/stage_setup.hpp"

#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <exception>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <string>
#include <utility>

namespace {

struct Options {
    std::string scenarioPath;
    std::string mapPath;
};

Options parseArguments(int argc, char** argv) {
    Options options;
    for (int i = 1; i < argc; ++i) {
        const std::string argument = argv[i];
        if ((argument == "--scenario" || argument == "--map") && i + 1 >= argc) {
            throw std::runtime_error("missing value after " + argument);
        }
        if (argument == "--scenario") options.scenarioPath = argv[++i];
        else if (argument == "--map") options.mapPath = argv[++i];
        else if (argument == "--help" || argument == "-h") {
            std::cout << "Usage: Eustrath --scenario <Stage01.isn|Stage01.txt> --map <Stage01.fd>\n";
            std::exit(0);
        } else {
            throw std::runtime_error("unknown argument: " + argument);
        }
    }
    if (options.scenarioPath.empty() || options.mapPath.empty()) {
        throw std::runtime_error("both --scenario and --map are required (use --help)");
    }
    return options;
}

struct View {
    float zoom = 1.0F;
    float panX = 0.0F;
    float panY = 0.0F;
    int selectedX = -1;
    int selectedY = -1;
};

struct Geometry {
    float cellSize = 1.0F;
    float left = 0.0F;
    float top = 0.0F;
};

Geometry calculateGeometry(
    const eustrath::FieldMap& map, int width, int height, const View& view) {
    constexpr float margin = 30.0F;
    const float availableWidth = std::max(100.0F, static_cast<float>(width) - margin * 2.0F);
    const float availableHeight = std::max(100.0F, static_cast<float>(height) - margin * 2.0F);
    const float fit = std::min(
        availableWidth / static_cast<float>(map.width),
        availableHeight / static_cast<float>(map.height));
    const float cell = std::clamp(fit * view.zoom, 3.0F, 96.0F);
    const float mapWidth = cell * static_cast<float>(map.width);
    const float mapHeight = cell * static_cast<float>(map.height);
    return {
        cell,
        (static_cast<float>(width) - mapWidth) * 0.5F + view.panX,
        (static_cast<float>(height) - mapHeight) * 0.5F + view.panY
    };
}

std::optional<std::pair<int, int>> pointToCell(
    float x, float y, const eustrath::FieldMap& map, const Geometry& geometry) {
    const auto mapX = static_cast<int>(std::floor((x - geometry.left) / geometry.cellSize));
    const auto mapY = static_cast<int>(std::floor((y - geometry.top) / geometry.cellSize));
    if (mapX < 0 || mapY < 0 ||
        mapX >= static_cast<int>(map.width) || mapY >= static_cast<int>(map.height)) {
        return std::nullopt;
    }
    return std::pair<int, int>{mapX, mapY};
}

void updateWindowTitle(
    SDL_Window* window,
    const eustrath::ScenarioSummary& scenario,
    const eustrath::FieldMap& map,
    const eustrath::OpeningStage& stage,
    const eustrath::NativeMobilityMap* mobility,
    const std::string& activePlayerUnit,
    const std::string& movementStatus,
    const View& view) {
    std::string title = "Eustrath | " + stage.title +
        " | " + std::to_string(scenario.sectionCount) + " sections" +
        " | " + std::to_string(stage.liveUnits.size()) + " live units" +
        " | map " + std::to_string(map.width) + "x" + std::to_string(map.height);
    if (view.selectedX >= 0 && view.selectedY >= 0) {
        title += " | cell (" + std::to_string(view.selectedX) + "," +
            std::to_string(view.selectedY) + ") = " +
            map.at(static_cast<std::size_t>(view.selectedX),
                   static_cast<std::size_t>(view.selectedY));
        if (const auto* unit = eustrath::findUnitAt(stage, view.selectedX, view.selectedY)) {
            title += " | " + unit->name + " / " +
                (unit->pilotName ? *unit->pilotName : std::string("no pilot")) +
                " | HP " + std::to_string(unit->currentHp) + "/" + std::to_string(unit->maxHp) +
                " EN " + std::to_string(unit->currentEnergy) + "/" + std::to_string(unit->maxEnergy) +
                " | gauge " + std::to_string(unit->actionGauge) +
                (unit->faction == 0 ? " | player" : " | enemy");
            if (unit->pilotName) {
                if (const auto* pilot = eustrath::findPilot(stage, *unit->pilotName)) {
                    title += " | Will " + std::to_string(pilot->currentWill);
                }
            }
        }
    }
    if (mobility && view.selectedX >= 0 && view.selectedY >= 0) {
        const eustrath::CellPosition selected{view.selectedX, view.selectedY};
        if (mobility->canReach(selected) &&
            eustrath::findUnitAt(stage, selected.x, selected.y) == nullptr) {
            title += " | move points left " + std::to_string(mobility->remainingAt(selected) - 1);
        }
    }
    if (!activePlayerUnit.empty() && !stage.playerDidMove) {
        title += " | left-click highlighted cell to move " + activePlayerUnit;
    }
    if (stage.playerDidMove) {
        title += " | moved " + stage.lastMovedUnit +
            " (" + std::to_string(stage.lastMovementPath.size()) + " steps)";
    }
    if (!movementStatus.empty()) title += " | " + movementStatus;
    title += " | wheel/+/- zoom, arrows pan, Esc quit";
    SDL_SetWindowTitle(window, title.c_str());
}

void renderMap(
    SDL_Renderer* renderer,
    const eustrath::FieldMap& map,
    int width,
    int height,
    const eustrath::OpeningStage& stage,
    const eustrath::NativeMobilityMap* mobility,
    const View& view) {
    SDL_SetRenderDrawColor(renderer, 20, 22, 26, 255);
    SDL_RenderClear(renderer);

    const auto geometry = calculateGeometry(map, width, height, view);
    const float right = geometry.left + geometry.cellSize * static_cast<float>(map.width);
    const float bottom = geometry.top + geometry.cellSize * static_cast<float>(map.height);

    if (right >= 0.0F && bottom >= 0.0F &&
        geometry.left < static_cast<float>(width) &&
        geometry.top < static_cast<float>(height)) {
        const int firstX = std::max(
            0, static_cast<int>(std::floor(-geometry.left / geometry.cellSize)));
        const int firstY = std::max(
            0, static_cast<int>(std::floor(-geometry.top / geometry.cellSize)));
        const int lastX = std::min(
            static_cast<int>(map.width),
            static_cast<int>(std::ceil(
                (static_cast<float>(width) - geometry.left) / geometry.cellSize)));
        const int lastY = std::min(
            static_cast<int>(map.height),
            static_cast<int>(std::ceil(
                (static_cast<float>(height) - geometry.top) / geometry.cellSize)));

        for (int y = firstY; y < lastY; ++y) {
            for (int x = firstX; x < lastX; ++x) {
                SDL_FRect cell{
                    geometry.left + static_cast<float>(x) * geometry.cellSize,
                    geometry.top + static_cast<float>(y) * geometry.cellSize,
                    geometry.cellSize,
                    geometry.cellSize
                };
                const bool reachable = mobility && !stage.playerDidMove &&
                    mobility->canReach({x, y}) &&
                    eustrath::findUnitAt(stage, x, y) == nullptr;
                if (reachable) {
                    SDL_SetRenderDrawColor(renderer, 29, 66, 59, 255);
                    SDL_RenderFillRect(renderer, &cell);
                }
                if (x == view.selectedX && y == view.selectedY) {
                    SDL_SetRenderDrawColor(renderer, 65, 92, 116, 255);
                    SDL_RenderFillRect(renderer, &cell);
                    SDL_SetRenderDrawColor(renderer, 178, 213, 238, 255);
                } else {
                    SDL_SetRenderDrawColor(renderer, 57, 62, 69, 255);
                }
                SDL_RenderRect(renderer, &cell);
            }
        }
    }

    // Diagnostic Unit markers use scenario coordinates and factions; they are
    // deliberately not substitutes for the missing original Unit sprites.
    for (const auto& name : stage.liveUnits) {
        const auto unitIt = std::find_if(stage.units.begin(), stage.units.end(),
            [&](const eustrath::UnitInstance& unit) { return unit.name == name; });
        if (unitIt == stage.units.end() || !unitIt->position) continue;
        const auto& unit = *unitIt;
        SDL_FRect marker{
            geometry.left + (static_cast<float>(unit.position->x) + 0.18F) * geometry.cellSize,
            geometry.top + (static_cast<float>(unit.position->y) + 0.18F) * geometry.cellSize,
            geometry.cellSize * 0.64F,
            geometry.cellSize * 0.64F
        };
        if (unit.faction == 0) SDL_SetRenderDrawColor(renderer, 55, 190, 170, 255);
        else SDL_SetRenderDrawColor(renderer, 205, 85, 82, 255);
        SDL_RenderFillRect(renderer, &marker);
        if (view.selectedX == unit.position->x && view.selectedY == unit.position->y) {
            SDL_SetRenderDrawColor(renderer, 245, 235, 190, 255);
            SDL_RenderRect(renderer, &marker);
        }
    }
    for (const auto& cellPosition : stage.lastMovementPath) {
        SDL_FRect routeCell{
            geometry.left + static_cast<float>(cellPosition.x) * geometry.cellSize,
            geometry.top + static_cast<float>(cellPosition.y) * geometry.cellSize,
            geometry.cellSize,
            geometry.cellSize
        };
        SDL_SetRenderDrawColor(renderer, 237, 211, 133, 255);
        SDL_RenderRect(renderer, &routeCell);
    }
    SDL_RenderPresent(renderer);
}

int runApplication(
    const eustrath::FieldMap& map,
    const eustrath::ScenarioSummary& scenario,
    eustrath::OpeningStage& stage) {
    if (!SDL_Init(SDL_INIT_VIDEO)) {
        throw std::runtime_error(std::string("SDL_Init failed: ") + SDL_GetError());
    }

    SDL_Window* window = SDL_CreateWindow(
        "Eustrath Native", 1280, 800,
        SDL_WINDOW_RESIZABLE | SDL_WINDOW_HIGH_PIXEL_DENSITY);
    if (!window) {
        const std::string message = std::string("SDL_CreateWindow failed: ") + SDL_GetError();
        SDL_Quit();
        throw std::runtime_error(message);
    }

    SDL_Renderer* renderer = SDL_CreateRenderer(window, "opengl");
    if (!renderer) {
        std::cerr << "OpenGL SDL renderer unavailable (" << SDL_GetError()
                  << "); using SDL3 default renderer.\n";
        renderer = SDL_CreateRenderer(window, nullptr);
    }
    if (!renderer) {
        const std::string message = std::string("SDL_CreateRenderer failed: ") + SDL_GetError();
        SDL_DestroyWindow(window);
        SDL_Quit();
        throw std::runtime_error(message);
    }

    const char* rendererName = SDL_GetRendererName(renderer);
    std::cout << "Renderer: " << (rendererName ? rendererName : "unknown") << "\n";
    std::cout << "Scenario sections: " << scenario.sectionCount
              << "; section 1 directives: " << scenario.sectionOneDirectiveCount << "\n";
    std::cout << "Field map: " << map.width << "x" << map.height << "\n";
    std::cout << "Stage setup: " << stage.units.size() << " Units, "
              << stage.liveUnits.size() << " visible, " << stage.pilots.size()
              << " Pilot instances, " << stage.eventDescriptors.size()
              << " event descriptors\n";

    View view;
    std::string movementStatus;
    const auto activePlayerUnit = eustrath::firstPlayerControlledUnit(stage);
    std::optional<eustrath::NativeMobilityMap> mobility;
    if (!activePlayerUnit.empty()) {
        mobility = eustrath::buildUnitMobilityMap(stage, map, activePlayerUnit);
        const auto reachable = std::count_if(
            mobility->cellMobility.begin(), mobility->cellMobility.end(),
            [](std::int32_t value) { return value > 0; });
        std::cout << "Player movement: " << activePlayerUnit
                  << ", mobility " << eustrath::calculateNativeUnitMobility(stage, activePlayerUnit)
                  << ", movement type " << eustrath::calculateNativeMovementType(stage, activePlayerUnit)
                  << ", reachable cells " << reachable << "\n";
    } else {
        std::cout << "No player-controlled Unit is present in the opening Map.unitList.\n";
    }
    updateWindowTitle(window, scenario, map, stage,
                      mobility ? &*mobility : nullptr, activePlayerUnit, movementStatus, view);
    bool running = true;
    while (running) {
        SDL_Event event;
        while (SDL_PollEvent(&event)) {
            switch (event.type) {
                case SDL_EVENT_QUIT:
                    running = false;
                    break;
                case SDL_EVENT_KEY_DOWN:
                    switch (event.key.key) {
                        case SDLK_ESCAPE: running = false; break;
                        case SDLK_EQUALS:
                        case SDLK_KP_PLUS:
                            view.zoom = std::min(8.0F, view.zoom * 1.15F);
                            break;
                        case SDLK_MINUS:
                        case SDLK_KP_MINUS:
                            view.zoom = std::max(0.15F, view.zoom / 1.15F);
                            break;
                        case SDLK_LEFT: view.panX += 35.0F; break;
                        case SDLK_RIGHT: view.panX -= 35.0F; break;
                        case SDLK_UP: view.panY += 35.0F; break;
                        case SDLK_DOWN: view.panY -= 35.0F; break;
                        default: break;
                    }
                    break;
                case SDL_EVENT_MOUSE_WHEEL:
                    if (event.wheel.y > 0.0F) view.zoom = std::min(8.0F, view.zoom * 1.15F);
                    else if (event.wheel.y < 0.0F) view.zoom = std::max(0.15F, view.zoom / 1.15F);
                    break;
                case SDL_EVENT_MOUSE_MOTION:
                case SDL_EVENT_MOUSE_BUTTON_DOWN: {
                    int width = 0;
                    int height = 0;
                    SDL_GetWindowSize(window, &width, &height);
                    const float mouseX = event.type == SDL_EVENT_MOUSE_MOTION
                        ? event.motion.x : event.button.x;
                    const float mouseY = event.type == SDL_EVENT_MOUSE_MOTION
                        ? event.motion.y : event.button.y;
                    const auto geometry = calculateGeometry(map, width, height, view);
                    const auto point = pointToCell(mouseX, mouseY, map, geometry);
                    if (point) {
                        view.selectedX = point->first;
                        view.selectedY = point->second;
                        const bool leftClick = event.type == SDL_EVENT_MOUSE_BUTTON_DOWN &&
                            event.button.button == SDL_BUTTON_LEFT;
                        if (leftClick && mobility && !activePlayerUnit.empty()) {
                            try {
                                const auto route = eustrath::executeNativePlayerMove(
                                    stage, activePlayerUnit, *mobility,
                                    {point->first, point->second});
                                movementStatus = "movement completed, " +
                                    std::to_string(route.size()) + " steps";
                                mobility.reset();
                            } catch (const std::exception& exception) {
                                movementStatus = exception.what();
                            }
                        }
                    } else {
                        view.selectedX = -1;
                        view.selectedY = -1;
                    }
                    break;
                }
                default:
                    break;
            }
        }

        int width = 0;
        int height = 0;
        SDL_GetWindowSize(window, &width, &height);
        renderMap(renderer, map, width, height, stage,
                  mobility ? &*mobility : nullptr, view);
        updateWindowTitle(window, scenario, map, stage,
                          mobility ? &*mobility : nullptr, activePlayerUnit,
                          movementStatus, view);
        SDL_Delay(16);
    }

    SDL_DestroyRenderer(renderer);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    try {
        const auto options = parseArguments(argc, argv);
        const auto scenarioText = eustrath::loadScenarioText(options.scenarioPath);
        const auto scenario = eustrath::inspectScenarioStructure(scenarioText);
        const auto stage = eustrath::loadOpeningStage(scenarioText);
        const auto mapText = eustrath::readTextFile(options.mapPath);
        const auto map = eustrath::parseFieldMap(mapText);
        return runApplication(map, scenario, stage);
    } catch (const std::exception& exception) {
        std::cerr << "Eustrath: " << exception.what() << "\n";
        return 1;
    }
}
