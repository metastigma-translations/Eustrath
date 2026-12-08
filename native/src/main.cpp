#include "eustrath/assets.hpp"
#include "eustrath/field_map.hpp"
#include "eustrath/mobility.hpp"
#include "eustrath/scenario.hpp"
#include "eustrath/stage_setup.hpp"

#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>

#include <algorithm>
#include <array>
#include <filesystem>
#include <string_view>
#include <system_error>
#include <vector>
#include <cmath>
#include <cstdlib>
#include <exception>
#include <iostream>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>

namespace {

struct Options {
    std::string scenarioPath;
    std::string mapPath;
    std::string renderer = "vulkan";
    bool smokeTest = false;
};

Options parseArguments(int argc, char** argv) {
    Options options;
    for (int i = 1; i < argc; ++i) {
        const std::string argument = argv[i];
        if ((argument == "--scenario" || argument == "--map" ||
             argument == "--renderer") && i + 1 >= argc) {
            throw std::runtime_error("missing value after " + argument);
        }
        if (argument == "--scenario") options.scenarioPath = argv[++i];
        else if (argument == "--map") options.mapPath = argv[++i];
        else if (argument == "--renderer") {
            options.renderer = argv[++i];
            if (options.renderer != "vulkan" &&
                options.renderer != "opengl" &&
                options.renderer != "direct3d") {
                throw std::runtime_error(
                    "unsupported renderer '" + options.renderer +
                    "' (choose vulkan, opengl, or direct3d)");
            }
        }
        else if (argument == "--startup-smoke-test") options.smokeTest = true;
        else if (argument == "--help" || argument == "-h") {
            std::cout
                << "Usage: Eustrath [--renderer vulkan|opengl|direct3d] "
                   "[--scenario <Stage01.isn|Stage01.txt> --map <Stage01.fd>]\n"
                << "       Eustrath --startup-smoke-test [--renderer vulkan|opengl|direct3d]\n"
                << "Default renderer: vulkan. Backend selection is explicit; there is no silent fallback.\n"
                << "Direct3D tries SDL's Direct3D 12, 11, then 9 drivers.\n";
            std::exit(0);
        } else {
            throw std::runtime_error("unknown argument: " + argument);
        }
    }
    if (options.scenarioPath.empty() != options.mapPath.empty()) {
        throw std::runtime_error("--scenario and --map must be supplied together");
    }
    return options;
}

std::string rendererDriverList(std::string_view backend) {
    if (backend == "direct3d") {
        return "direct3d12,direct3d11,direct3d";
    }
    return std::string(backend);
}

bool rendererMatchesBackend(std::string_view backend, std::string_view actual) {
    if (backend == "direct3d") {
        return actual == "direct3d12" || actual == "direct3d11" ||
            actual == "direct3d";
    }
    return backend == actual;
}

std::string availableRendererDrivers() {
    std::ostringstream result;
    bool first = true;
    const int count = SDL_GetNumRenderDrivers();
    for (int i = 0; i < count; ++i) {
        const char* name = SDL_GetRenderDriver(i);
        if (!name) continue;
        if (!first) result << ", ";
        result << name;
        first = false;
    }
    return first ? std::string("none reported") : result.str();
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
    title += " | wheel/+/- zoom, arrows pan, Esc menu";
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
    SDL_SetRenderScale(renderer, 1.0F, 1.0F);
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


enum class Screen {
    Title,
    StageSelect,
    Opening,
    Options,
    About,
    Gameplay
};

struct StagePaths {
    std::string scenarioPath;
    std::string mapPath;
};

struct GameSession {
    eustrath::ScenarioSummary scenario;
    eustrath::FieldMap map;
    eustrath::OpeningStage stage;
    View view;
    std::string activePlayerUnit;
    std::string movementStatus;
    std::optional<eustrath::NativeMobilityMap> mobility;
};

struct UiButton {
    SDL_FRect bounds;
    std::u32string_view label;
    bool enabled = true;
    const char* imageNormal = nullptr;
    const char* imageHighlighted = nullptr;
};

using GlyphRows = std::array<std::uint8_t, 7>;

GlyphRows bitmapGlyph(char32_t cp) {
    if (cp >= U'a' && cp <= U'z') cp -= U'a' - U'A';
    if (cp >= U'\u0430' && cp <= U'\u044f') cp -= U'\u0430' - U'\u0410';
    if (cp == U'\u0451') cp = U'\u0401';
    if (cp == U'\u2013' || cp == U'\u2014' || cp == U'\u2212') cp = U'-';
    if (cp == U'\u00ab' || cp == U'\u00bb' || cp == U'\u201c' || cp == U'\u201d') cp = U'"';
    if (cp == U'\u2018' || cp == U'\u2019') cp = U'\'';

    switch (cp) {
        case U'A': case U'\u0410': return {{14,17,17,31,17,17,17}};
        case U'B': case U'\u0412': return {{30,17,17,30,17,17,30}};
        case U'C': case U'\u0421': return {{15,16,16,16,16,16,15}};
        case U'D': return {{30,17,17,17,17,17,30}};
        case U'E': case U'\u0415': return {{31,16,16,30,16,16,31}};
        case U'F': return {{31,16,16,30,16,16,16}};
        case U'G': return {{15,16,16,19,17,17,15}};
        case U'H': case U'\u041d': return {{17,17,17,31,17,17,17}};
        case U'I': return {{14,4,4,4,4,4,14}};
        case U'J': return {{7,2,2,2,18,18,12}};
        case U'K': case U'\u041a': return {{17,18,20,24,20,18,17}};
        case U'L': return {{16,16,16,16,16,16,31}};
        case U'M': case U'\u041c': return {{17,27,21,21,17,17,17}};
        case U'N': return {{17,25,21,19,17,17,17}};
        case U'O': case U'\u041e': return {{14,17,17,17,17,17,14}};
        case U'P': case U'\u0420': return {{30,17,17,30,16,16,16}};
        case U'Q': return {{14,17,17,17,21,18,13}};
        case U'R': return {{30,17,17,30,20,18,17}};
        case U'S': return {{15,16,16,14,1,1,30}};
        case U'T': case U'\u0422': return {{31,4,4,4,4,4,4}};
        case U'U': return {{17,17,17,17,17,17,14}};
        case U'V': return {{17,17,17,17,10,10,4}};
        case U'W': return {{17,17,17,21,21,21,10}};
        case U'X': case U'\u0425': return {{17,17,10,4,10,17,17}};
        case U'Y': case U'\u0423': return {{17,17,10,4,4,4,4}};
        case U'Z': return {{31,1,2,4,8,16,31}};

        case U'\u0411': return {{31,16,16,30,17,17,30}};
        case U'\u0413': return {{31,16,16,16,16,16,16}};
        case U'\u0414': return {{14,10,10,10,17,31,17}};
        case U'\u0401': return {{10,0,31,16,30,16,31}};
        case U'\u0416': return {{17,17,10,4,10,17,17}};
        case U'\u0417': return {{30,1,2,6,2,1,30}};
        case U'\u0418': return {{17,25,21,19,17,17,17}};
        case U'\u0419': return {{10,0,17,25,21,19,17}};
        case U'\u041b': return {{7,9,17,17,17,17,17}};
        case U'\u041f': return {{31,17,17,17,17,17,17}};
        case U'\u0424': return {{4,14,21,21,21,14,4}};
        case U'\u0426': return {{17,17,17,17,17,31,1}};
        case U'\u0427': return {{17,17,17,15,1,1,1}};
        case U'\u0428': return {{21,21,21,21,21,21,31}};
        case U'\u0429': return {{21,21,21,21,21,31,1}};
        case U'\u042a': return {{24,8,8,14,9,9,14}};
        case U'\u042b': return {{17,17,17,29,21,21,29}};
        case U'\u042c': return {{16,16,16,30,17,17,30}};
        case U'\u042d': return {{14,17,1,7,1,17,14}};
        case U'\u042e': return {{19,21,21,29,21,21,19}};
        case U'\u042f': return {{15,17,17,15,5,9,17}};

        case U'0': return {{14,17,19,21,25,17,14}};
        case U'1': return {{4,12,4,4,4,4,14}};
        case U'2': return {{14,17,1,2,4,8,31}};
        case U'3': return {{30,1,1,14,1,1,30}};
        case U'4': return {{2,6,10,18,31,2,2}};
        case U'5': return {{31,16,16,30,1,1,30}};
        case U'6': return {{14,16,16,30,17,17,14}};
        case U'7': return {{31,1,2,4,8,8,8}};
        case U'8': return {{14,17,17,14,17,17,14}};
        case U'9': return {{14,17,17,15,1,1,14}};

        case U'.': return {{0,0,0,0,0,6,6}};
        case U',': return {{0,0,0,0,0,6,4}};
        case U':': return {{0,6,6,0,6,6,0}};
        case U';': return {{0,6,6,0,6,4,0}};
        case U'!': return {{4,4,4,4,4,0,4}};
        case U'?': return {{14,17,1,2,4,0,4}};
        case U'-': return {{0,0,0,31,0,0,0}};
        case U'\'': return {{4,4,2,0,0,0,0}};
        case U'"': return {{10,10,0,0,0,0,0}};
        case U'(': return {{2,4,8,8,8,4,2}};
        case U')': return {{8,4,2,2,2,4,8}};
        case U'/': return {{1,1,2,4,8,16,16}};
        case U'+': return {{0,4,4,31,4,4,0}};
        case U'=': return {{0,31,0,31,0,0,0}};
        default: return {{14,17,1,2,4,0,4}};
    }
}

std::vector<std::u32string> wrapParagraph(std::u32string_view paragraph, std::size_t maxColumns) {
    std::vector<std::u32string> lines;
    std::u32string line;
    std::u32string word;
    auto emitWord = [&]() {
        if (word.empty()) return;
        std::size_t offset = 0;
        while (offset < word.size()) {
            if (line.empty()) {
                const auto count = std::min(maxColumns, word.size() - offset);
                line.append(word.substr(offset, count));
                offset += count;
                if (offset < word.size()) {
                    lines.push_back(line);
                    line.clear();
                }
            } else if (line.size() + 1 + word.size() - offset <= maxColumns) {
                line.push_back(U' ');
                line.append(word.substr(offset));
                offset = word.size();
            } else {
                lines.push_back(line);
                line.clear();
            }
        }
        word.clear();
    };

    for (const auto cp : paragraph) {
        if (cp == U' ' || cp == U'\t') emitWord();
        else word.push_back(cp);
    }
    emitWord();
    if (!line.empty()) lines.push_back(line);
    if (lines.empty()) lines.emplace_back();
    return lines;
}

float drawTextLine(
    SDL_Renderer* renderer,
    float x,
    float y,
    std::u32string_view text,
    int glyphScale,
    std::uint8_t red,
    std::uint8_t green,
    std::uint8_t blue) {
    SDL_SetRenderDrawColor(renderer, red, green, blue, 255);
    float cursorX = x;
    const float pixel = static_cast<float>(glyphScale);
    for (const auto cp : text) {
        if (cp != U' ') {
            const auto rows = bitmapGlyph(cp);
            for (std::size_t row = 0; row < rows.size(); ++row) {
                for (int col = 0; col < 5; ++col) {
                    if ((rows[row] & (1U << (4 - col))) == 0) continue;
                    SDL_FRect dot{
                        cursorX + static_cast<float>(col) * pixel,
                        y + static_cast<float>(row) * pixel,
                        pixel,
                        pixel
                    };
                    SDL_RenderFillRect(renderer, &dot);
                }
            }
        }
        cursorX += 6.0F * pixel;
    }
    return cursorX - x;
}

void drawCenteredText(
    SDL_Renderer* renderer,
    float centerX,
    float y,
    std::u32string_view text,
    int glyphScale,
    std::uint8_t red,
    std::uint8_t green,
    std::uint8_t blue) {
    const float width = text.empty()
        ? 0.0F
        : static_cast<float>((text.size() * 6 - 1) * static_cast<std::size_t>(glyphScale));
    drawTextLine(renderer, centerX - width * 0.5F, y, text, glyphScale, red, green, blue);
}

float drawWrappedText(
    SDL_Renderer* renderer,
    float x,
    float y,
    std::u32string_view paragraph,
    std::size_t maxColumns,
    int glyphScale,
    std::uint8_t red,
    std::uint8_t green,
    std::uint8_t blue) {
    const auto lines = wrapParagraph(paragraph, maxColumns);
    float currentY = y;
    for (const auto& line : lines) {
        drawTextLine(renderer, x, currentY, line, glyphScale, red, green, blue);
        currentY += 9.0F * static_cast<float>(glyphScale);
    }
    return currentY - y;
}

std::vector<UiButton> makeButtons(
    Screen screen,
    float logicalWidth,
    float logicalHeight,
    bool fullscreen) {
    std::vector<UiButton> buttons;
    const float width = 270.0F;
    const float height = 25.0F;
    const float centeredX = (logicalWidth - width) * 0.5F;
    const auto add = [&](float x, float y, std::u32string_view label, bool enabled = true) {
        buttons.push_back({SDL_FRect{x, y, width, height}, label, enabled});
    };

    if (screen == Screen::Title) {
        const float titleWidth = 250.0F;
        const float x = (logicalWidth - titleWidth) * 0.5F;
        const float firstY = logicalHeight * 0.5F - 82.0F;
        const auto addTitle = [&](int row, std::u32string_view label, bool enabled = true,
                                   const char* normal = nullptr, const char* highlighted = nullptr) {
            buttons.push_back({SDL_FRect{x, firstY + static_cast<float>(row) * 32.0F,
                titleWidth, height}, label, enabled, normal, highlighted});
        };
        addTitle(0, U"\u041d\u043e\u0432\u0430\u044f \u0438\u0433\u0440\u0430", true,
            "Title_Start_Normal.png", "Title_Start_Highlighted.png");
        addTitle(1, U"\u041f\u0440\u043e\u0434\u043e\u043b\u0436\u0438\u0442\u044c", false,
            "Title_Continue_Normal.png", "Title_Continue_Highlighted.png");
        addTitle(2, U"\u041d\u0430\u0441\u0442\u0440\u043e\u0439\u043a\u0438", true,
            "Title_Option_Normal.png", "Title_Option_Highlighted.png");
        addTitle(3, U"\u041e\u0431 \u0438\u0433\u0440\u0435", true,
            "Title_About_Normal.png", "Title_About_Highlighted.png");
        addTitle(4, U"\u0422\u0435\u0441\u0442\u043e\u0432\u044b\u0439 \u0431\u043e\u0439", false);
        addTitle(5, U"\u0412\u044b\u0445\u043e\u0434");
    } else if (screen == Screen::StageSelect) {
        const float firstY = logicalHeight * 0.5F + 5.0F;
        add(centeredX, firstY, U"\u041d\u0430\u0447\u0430\u0442\u044c \u0433\u043b\u0430\u0432\u0443 01");
        add(centeredX, firstY + 32.0F, U"\u041d\u0430\u0437\u0430\u0434");
    } else if (screen == Screen::Opening) {
        const float rowY = logicalHeight - 58.0F;
        add(logicalWidth * 0.5F - 250.0F, rowY, U"\u0414\u0430\u043b\u0435\u0435");
        add(logicalWidth * 0.5F + 20.0F, rowY, U"\u041d\u0430\u0437\u0430\u0434");
    } else if (screen == Screen::Options) {
        const float firstY = logicalHeight * 0.5F - 10.0F;
        add(centeredX, firstY, fullscreen
            ? U"\u041f\u043e\u043b\u043d\u044b\u0439 \u044d\u043a\u0440\u0430\u043d: \u0432\u043a\u043b\u044e\u0447\u0451\u043d"
            : U"\u041f\u043e\u043b\u043d\u044b\u0439 \u044d\u043a\u0440\u0430\u043d: \u0432\u044b\u043a\u043b\u044e\u0447\u0435\u043d");
        add(centeredX, firstY + 32.0F, U"\u041d\u0430\u0437\u0430\u0434");
    } else if (screen == Screen::About) {
        add(centeredX, logicalHeight - 58.0F, U"\u041d\u0430\u0437\u0430\u0434");
    }
    return buttons;
}

void drawButton(
    SDL_Renderer* renderer,
    const UiButton& button,
    bool selected,
    const eustrath::MenuAssets& assets) {
    const auto& r = button.bounds;
    const char* imageName = selected && button.imageHighlighted
        ? button.imageHighlighted : button.imageNormal;
    if (imageName) {
        SDL_Texture* texture = assets.texture(imageName);
        if (!texture) {
            throw std::runtime_error(std::string("Required menu texture was not loaded: ") + imageName);
        }
        const SDL_FRect destination{r.x, r.y, r.w, r.h};
        SDL_RenderTexture(renderer, texture, nullptr, &destination);
    }
    // Controls without image names in the original nib are caption-only.
    // Do not synthesize replacement button panels for them.

    // UIKit button images are separate from the localized button caption.
    const float textWidth = static_cast<float>((button.label.size() * 6 - 1));
    const float textX = r.x + (r.w - textWidth) * 0.5F;
    const float textY = r.y + (r.h - 7.0F) * 0.5F;
    if (button.enabled) drawTextLine(renderer, textX, textY, button.label, 1, 236, 232, 214);
    else drawTextLine(renderer, textX, textY, button.label, 1, 108, 116, 121);
}

void renderMenu(
    SDL_Renderer* renderer,
    Screen screen,
    int width,
    int height,
    int selected,
    bool fullscreen,
    bool filesAvailable,
    int openingPage,
    const std::string& status,
    const eustrath::MenuAssets& assets,
    const std::vector<std::u32string>& openingText,
    const std::vector<std::u32string>& aboutText) {
    SDL_SetRenderScale(renderer, 2.0F, 2.0F);
    const float logicalWidth = static_cast<float>(width) * 0.5F;
    const float logicalHeight = static_cast<float>(height) * 0.5F;
    SDL_RenderClear(renderer);

    SDL_Texture* titleBackground = screen == Screen::Title
        ? assets.texture("Title_Background.png") : nullptr;
    if (titleBackground) {
        const SDL_FRect destination{0.0F, 0.0F, logicalWidth, logicalHeight};
        SDL_RenderTexture(renderer, titleBackground, nullptr, &destination);
    } else {
        SDL_SetRenderDrawColor(renderer, 8, 15, 23, 255);
        SDL_RenderClear(renderer);
    }

    if (!titleBackground) {
        SDL_FRect frame{12.0F, 12.0F, logicalWidth - 24.0F, logicalHeight - 24.0F};
        SDL_SetRenderDrawColor(renderer, 43, 76, 83, 255);
        SDL_RenderRect(renderer, &frame);
        SDL_FRect upperLine{25.0F, 31.0F, logicalWidth - 50.0F, 2.0F};
        SDL_SetRenderDrawColor(renderer, 171, 137, 83, 255);
        SDL_RenderFillRect(renderer, &upperLine);
    }

    if (screen == Screen::Title) {
        if (!titleBackground) {
            drawCenteredText(renderer, logicalWidth * 0.5F, 48.0F, U"\u0412\u041e\u0419\u041d\u0410 \u0415\u0412\u0421\u0422\u0420\u0410\u0422\u0410", 2, 226, 204, 153);
            drawCenteredText(renderer, logicalWidth * 0.5F, 78.0F, U"THE WAR OF EUSTRATH", 1, 156, 190, 188);
        }
    } else if (screen == Screen::StageSelect) {
        drawCenteredText(renderer, logicalWidth * 0.5F, 55.0F, U"\u0412\u042b\u0411\u041e\u0420 \u0413\u041b\u0410\u0412\u042b", 2, 226, 204, 153);
        drawCenteredText(renderer, logicalWidth * 0.5F, 104.0F, U"\u0413\u041b\u0410\u0412\u0410 01 \u2014 \u041d\u0410\u0427\u0410\u041b\u041e", 1, 192, 211, 205);
        drawCenteredText(renderer, logicalWidth * 0.5F, 136.0F,
            filesAvailable ? U"Stage01.isn + Stage01.fd: \u041d\u0410\u0419\u0414\u0415\u041d\u042b" : U"Stage01.isn \u0418 Stage01.fd \u041d\u0415 \u041d\u0410\u0419\u0414\u0415\u041d\u042b",
            1, filesAvailable ? 125 : 220, filesAvailable ? 196 : 137, filesAvailable ? 163 : 120);
        if (!filesAvailable) {
            drawCenteredText(renderer, logicalWidth * 0.5F, 150.0F, U"\u041f\u041e\u041b\u041e\u0416\u0418 \u041e\u0411\u0410 \u0424\u0410\u0419\u041b\u0410 \u0420\u042f\u0414\u041e\u041c \u0421 Eustrath.exe \u0418\u041b\u0418 \u0412 GameData", 1, 187, 165, 133);
        }
    } else if (screen == Screen::Opening) {
        drawCenteredText(renderer, logicalWidth * 0.5F, 48.0F, U"\u041f\u0420\u0415\u0414\u042b\u0421\u0422\u041e\u0420\u0418\u042f", 2, 226, 204, 153);
        static const std::array<std::u32string_view, 7> paragraphs{{
            U"\u0414\u0432\u0430 \u043a\u043e\u0440\u043e\u043b\u0435\u0432\u0441\u0442\u0432\u0430 \u0436\u0438\u043b\u0438 \u043d\u0430 \u043e\u0434\u043d\u043e\u043c \u043a\u043e\u043d\u0442\u0438\u043d\u0435\u043d\u0442\u0435, \u043d\u043e \u0438\u0445 \u0441\u0443\u0434\u044c\u0431\u044b \u0441\u043e\u0432\u0435\u0440\u0448\u0435\u043d\u043d\u043e \u0440\u0430\u0437\u043b\u0438\u0447\u0430\u043b\u0438\u0441\u044c. \u0412\u0435\u0444\u0440\u0430\u0434 \u0431\u044b\u043b \u043f\u0440\u043e\u0446\u0432\u0435\u0442\u0430\u044e\u0449\u0435\u0439 \u0437\u0435\u043c\u043b\u0435\u0439 \u0441 \u0431\u043e\u0433\u0430\u0442\u044b\u043c\u0438 \u043f\u043b\u043e\u0434\u043e\u0440\u043e\u0434\u043d\u044b\u043c\u0438 \u0440\u0430\u0432\u043d\u0438\u043d\u0430\u043c\u0438. \u041e\u0434\u043d\u0430\u043a\u043e \u043d\u0430 \u0437\u0435\u043c\u043b\u044f\u0445 \u041a\u0440\u0430\u0434\u0438\u043e\u043d\u0430 \u0441\u0443\u0440\u043e\u0432\u0430\u044f \u0438 \u0445\u043e\u043b\u043e\u0434\u043d\u0430\u044f \u043f\u043e\u0433\u043e\u0434\u0430 \u043f\u043e\u0447\u0442\u0438 \u043d\u0435 \u043f\u043e\u0437\u0432\u043e\u043b\u044f\u043b\u0430 \u0440\u0430\u0441\u0442\u0438 \u043f\u043e\u0441\u0435\u0432\u0430\u043c.",
    U"\u0425\u043e\u0442\u044f \u0431\u0435\u0441\u043f\u043b\u043e\u0434\u043d\u0430\u044f \u0437\u0435\u043c\u043b\u044f \u043d\u0435 \u043c\u043e\u0433\u043b\u0430 \u0434\u0430\u0432\u0430\u0442\u044c \u0443\u0440\u043e\u0436\u0430\u0439, \u041a\u0440\u0430\u0434\u0438\u043e\u043d \u0431\u044b\u043b \u0431\u043e\u0433\u0430\u0442 \u043c\u0438\u043d\u0435\u0440\u0430\u043b\u0430\u043c\u0438, \u043a\u043e\u0442\u043e\u0440\u044b\u0435 \u043e\u043d\u0438 \u0438\u0441\u043f\u043e\u043b\u044c\u0437\u043e\u0432\u0430\u043b\u0438 \u0434\u043b\u044f \u0440\u0430\u0437\u0432\u0438\u0442\u0438\u044f \u0441\u0432\u043e\u0438\u0445 \u0442\u0435\u0445\u043d\u043e\u043b\u043e\u0433\u0438\u0439 \u041c\u0415\u0425\u043e\u0432. \u041a\u043e\u0440\u043e\u043b\u0435\u0432\u0441\u0442\u0432\u043e \u0441\u043b\u0430\u0432\u0438\u043b\u043e\u0441\u044c \u0441\u0432\u043e\u0438\u043c\u0438 \u0441\u0438\u043b\u044c\u043d\u044b\u043c\u0438 \u0438 \u044d\u043d\u0435\u0440\u0433\u0438\u0447\u043d\u044b\u043c\u0438 \u0441\u043e\u043b\u0434\u0430\u0442\u0430\u043c\u0438-\u043d\u0430\u0451\u043c\u043d\u0438\u043a\u0430\u043c\u0438 \u0438 \u043c\u0430\u0441\u0441\u043e\u0432\u043e \u0432\u044b\u043f\u0443\u0441\u043a\u0430\u0435\u043c\u044b\u043c\u0438 \u041c\u0415\u0425'\u0430\u043c\u0438.",
    U"\u041a\u0440\u0430\u0434\u0438\u043e\u043d \u0438 \u0412\u0435\u0444\u0440\u0430\u0434 \u0436\u0438\u043b\u0438 \u0432 \u043c\u0438\u0440\u0435... \u043f\u043e\u043a\u0430 \u0432\u0435\u043b\u0438\u043a\u0438\u0439 \u0433\u043e\u043b\u043e\u0434 \u043d\u0435 \u043e\u0445\u0432\u0430\u0442\u0438\u043b \u0437\u0435\u043c\u043b\u0438... \u041d\u0438 \u0443 \u043a\u043e\u0433\u043e \u043d\u0435 \u0431\u044b\u043b\u043e \u0443\u0440\u043e\u0436\u0430\u044f, \u043a\u043e\u0442\u043e\u0440\u044b\u043c \u043c\u043e\u0436\u043d\u043e \u0431\u044b\u043b\u043e \u0431\u044b \u043f\u043e\u0434\u0435\u043b\u0438\u0442\u044c\u0441\u044f \u0441 \u041a\u0440\u0430\u0434\u0438\u043e\u043d\u043e\u043c. \u041a\u0440\u0430\u0434\u0438\u043e\u043d\u0443 \u043f\u0440\u0438\u0448\u043b\u043e\u0441\u044c \u043d\u0430\u0439\u0442\u0438 \u0441\u043f\u043e\u0441\u043e\u0431, \u0438 \u0433\u0435\u043d\u0438\u0430\u043b\u044c\u043d\u044b\u0439 \u0432\u043e\u0435\u043d\u0430\u0447\u0430\u043b\u044c\u043d\u0438\u043a \u043f\u043e \u0438\u043c\u0435\u043d\u0438 \u0412\u0430\u0446\u043b\u0430\u0432 \u0414\u0438\u0444\u0435\u043d\u0434\u043e\u0440\u0444, \u0431\u044b\u0432\u0448\u0438\u0439 \u043d\u0430\u0435\u043c\u043d\u0438\u043a, \u043d\u0430\u0448\u0435\u043b \u0435\u0433\u043e.",
    U"\u041f\u043e\u0434 \u0440\u0443\u043a\u043e\u0432\u043e\u0434\u0441\u0442\u0432\u043e\u043c \u0412\u0430\u0446\u043b\u0430\u0432\u0430 \u043e\u0433\u0440\u043e\u043c\u043d\u043e\u0435 \u043a\u043e\u043b\u0438\u0447\u0435\u0441\u0442\u0432\u043e \u0441\u0438\u043b\u044c\u043d\u044b\u0445 \u0438 \u0445\u043e\u0440\u043e\u0448\u043e \u043f\u043e\u0434\u0433\u043e\u0442\u043e\u0432\u043b\u0435\u043d\u043d\u044b\u0445 \u0441\u043e\u043b\u0434\u0430\u0442 \u041a\u0440\u0430\u0434\u0438\u043e\u043d\u0430 \u043b\u0435\u0433\u043a\u043e \u043e\u0434\u043e\u043b\u0435\u043b\u043e \u0432\u0435\u0440\u043d\u044b\u0445 \u0438 \u0433\u043e\u0440\u0434\u044b\u0445 \u0412\u0435\u0444\u0440\u0430\u0434\u0441\u043a\u0438\u0445 \u0420\u044b\u0446\u0430\u0440\u0435\u0439.",
    U"\u041d\u0435\u0441\u043c\u043e\u0442\u0440\u044f \u043d\u0430 \u0442\u043e, \u0447\u0442\u043e \u0441\u0442\u043e\u0439\u043a\u0438\u0435 \u0432\u0435\u0444\u0440\u0438\u0439\u0446\u044b \u0431\u044b\u043b\u0438 \u043f\u043e\u0447\u0442\u0438 \u043f\u043e\u0431\u0435\u0436\u0434\u0435\u043d\u044b \u0438 \u043e\u0431\u0435\u0441\u0441\u0438\u043b\u0435\u043d\u044b, \u043e\u043d\u0438 \u043d\u0435 \u0441\u0434\u0430\u0432\u0430\u043b\u0438\u0441\u044c. \u041a \u0441\u043e\u043f\u0440\u043e\u0442\u0438\u0432\u043b\u0435\u043d\u0438\u044e \u043f\u0440\u0438\u0441\u043e\u0435\u0434\u0438\u043d\u0438\u043b\u0438\u0441\u044c \u0432\u0441\u0435, \u043a\u0442\u043e \u043c\u043e\u0433 \u0441\u0440\u0430\u0436\u0430\u0442\u044c\u0441\u044f.",
    U"\u0421\u0440\u0435\u0434\u0438 \u043d\u0438\u0445 \u0431\u044b\u043b \u043c\u043e\u043b\u043e\u0434\u043e\u0439 \u043c\u0430\u0441\u0442\u0435\u0440-\u0440\u044b\u0446\u0430\u0440\u044c \u041b\u044e\u043a \u0411\u0440\u0430\u0444\u0435\u0440\u0434 \u043f\u043e \u043f\u0440\u043e\u0437\u0432\u0438\u0449\u0443 \u00ab\u0421\u0438\u043d\u0435\u0435 \u041a\u0440\u044b\u043b\u043e\u00bb. \u0425\u043e\u0442\u044f \u0435\u0433\u043e \u041c\u0415\u0425 \u0431\u044b\u043b \u043f\u043e\u0432\u0440\u0435\u0436\u0434\u0451\u043d \u0432 \u043d\u0435\u0440\u0430\u0432\u043d\u044b\u0445 \u0441\u0440\u0430\u0436\u0435\u043d\u0438\u044f\u0445, \u041b\u044e\u043a \u0438 \u0435\u0433\u043e \u0434\u0440\u0443\u0437\u044c\u044f \u043e\u0441\u0442\u0430\u043b\u0438\u0441\u044c \u0441\u0438\u043b\u044c\u043d\u044b.",
    U"\u0421 \u044d\u0442\u043e\u0439 \u0432\u0441\u0442\u0440\u0435\u0447\u0438 \u0440\u044b\u0446\u0430\u0440\u044f \u0438 \u0434\u0435\u0440\u0435\u0432\u0435\u043d\u0441\u043a\u043e\u0439 \u0434\u0435\u0432\u0443\u0448\u043a\u0438 \u043f\u043e-\u043d\u0430\u0441\u0442\u043e\u044f\u0449\u0435\u043c\u0443 \u043d\u0430\u0447\u0438\u043d\u0430\u0435\u0442\u0441\u044f \u043d\u0430\u0448\u0430 \u0438\u0441\u0442\u043e\u0440\u0438\u044f. \u042d\u0442\u043e - \u0418\u0441\u0442\u043e\u0440\u0438\u044f \u00ab\u0421\u0438\u043b\u044b\u00bb \u0432 \u0444\u043e\u0440\u043c\u0435 \u042d\u043b\u0435\u043c\u0435\u043d\u0442\u0430\u043b\u044c\u043d\u044b\u0445 \u041c\u0415\u0425'\u043e\u0432."
        }};
        const std::size_t paragraphCount = openingText.empty() ? paragraphs.size() : openingText.size();
        const std::size_t page = static_cast<std::size_t>(std::clamp(openingPage, 0, 2));
        const std::size_t firstParagraph = paragraphCount * page / 3;
        const std::size_t endParagraph = paragraphCount * (page + 1) / 3;
        float y = 93.0F;
        for (std::size_t i = firstParagraph; i < endParagraph; ++i) {
            const std::u32string_view paragraph = openingText.empty()
                ? std::u32string_view(paragraphs[i])
                : std::u32string_view(openingText[i]);
            y += drawWrappedText(renderer, 32.0F, y, paragraph, 90, 1, 220, 224, 220);
            y += 8.0F;
        }
        drawTextLine(renderer, 32.0F, logicalHeight - 82.0F,
            U"\u0412\u041e\u0419\u041d\u0410 \u041c\u0415\u0416\u0414\u0423 \u0412\u0415\u0424\u0420\u0410\u0414\u041e\u041c \u0418 \u041a\u0420\u0410\u0414\u0418\u041e\u041d\u041e\u041c", 1, 151, 185, 183);
        const std::u32string pageLabel = openingPage == 0 ? U"1 / 3" :
            (openingPage == 1 ? U"2 / 3" : U"3 / 3");
        drawCenteredText(renderer, logicalWidth * 0.5F, logicalHeight - 82.0F,
            pageLabel, 1, 198, 180, 138);
    } else if (screen == Screen::About) {
        drawCenteredText(renderer, logicalWidth * 0.5F, 55.0F, U"ABOUT", 2, 226, 204, 153);
        float y = 88.0F;
        for (const auto& paragraph : aboutText) {
            if (y > logicalHeight - 78.0F) break;
            y += drawWrappedText(renderer, 34.0F, y, paragraph, 88, 1, 220, 224, 220);
            y += 3.0F;
        }
    } else if (screen == Screen::Options) {
        drawCenteredText(renderer, logicalWidth * 0.5F, 55.0F, U"\u041d\u0410\u0421\u0422\u0420\u041e\u0419\u041a\u0418", 2, 226, 204, 153);
    }

    const auto buttons = makeButtons(screen, logicalWidth, logicalHeight, fullscreen);
    for (std::size_t i = 0; i < buttons.size(); ++i) {
        drawButton(renderer, buttons[i], static_cast<int>(i) == selected, assets);
    }

    if (!status.empty()) {
        const auto statusText = status == "missing"
            ? std::u32string_view(U"\u041f\u041e\u041b\u041e\u0416\u0418 \u041e\u0411\u0410 \u0424\u0410\u0419\u041b\u0410 \u0420\u042f\u0414\u041e\u041c \u0421 Eustrath.exe \u0418\u041b\u0418 \u0412 GameData")
            : (status == "continue"
                ? std::u32string_view(U"\u0421\u041e\u0425\u0420\u0410\u041d\u0415\u041d\u0418\u042f \u041f\u041e\u041a\u0410 \u041d\u0415 \u041f\u041e\u0414\u0414\u0415\u0420\u0416\u0418\u0412\u0410\u042e\u0422\u0421\u042f")
                : (status == "test"
                    ? std::u32string_view(U"\u0422\u0415\u0421\u0422\u041e\u0412\u042b\u0419 \u0411\u041e\u0419 \u041f\u041e\u041a\u0410 \u041d\u0415 \u041f\u041e\u0414\u041a\u041b\u042e\u0427\u0401\u041d")
                    : std::u32string_view(U"\u041d\u0415 \u0423\u0414\u0410\u041b\u041e\u0421\u042c \u0417\u0410\u0413\u0420\u0423\u0417\u0418\u0422\u042c \u0421\u0426\u0415\u041d\u0410\u0420\u0418\u0419 \u2014 \u041f\u0420\u041e\u0412\u0415\u0420\u042c \u0424\u0410\u0419\u041b\u042b")));
        drawCenteredText(renderer, logicalWidth * 0.5F, logicalHeight - 28.0F,
            statusText, 1, 218, 164, 132);
    } else {
        drawCenteredText(renderer, logicalWidth * 0.5F, logicalHeight - 28.0F,
            (screen == Screen::Title ? U"ENTER \u2014 \u0412\u042b\u0411\u0420\u0410\u0422\u042c    ESC \u2014 \u0412\u042b\u0425\u041e\u0414" : U"ENTER \u2014 \u0412\u042b\u0411\u0420\u0410\u0422\u042c    ESC \u2014 \u041d\u0410\u0417\u0410\u0414"), 1, 128, 155, 159);
    }
    SDL_RenderPresent(renderer);
}

bool hitButton(const UiButton& button, float x, float y) {
    return x >= button.bounds.x && y >= button.bounds.y &&
        x < button.bounds.x + button.bounds.w &&
        y < button.bounds.y + button.bounds.h;
}

std::optional<StagePaths> findStageFiles(const Options& options) {
    if (!options.scenarioPath.empty()) {
        return StagePaths{options.scenarioPath, options.mapPath};
    }

    std::vector<std::filesystem::path> roots;
    if (const char* base = SDL_GetBasePath(); base && *base) roots.emplace_back(base);
    std::error_code error;
    const auto current = std::filesystem::current_path(error);
    if (!error) roots.push_back(current);

    const std::vector<std::string> scenarioFolders{
        "", "GameData", "Data", "data", "scenarios", "Scenarios"
    };
    const std::vector<std::string> mapFolders{
        "", "GameData", "Data", "data", "maps", "Maps"
    };

    for (const auto& root : roots) {
        for (const auto& scenarioFolder : scenarioFolders) {
            const auto scenarioDir = scenarioFolder.empty() ? root : root / scenarioFolder;
            const auto scenarioPath = scenarioDir / "Stage01.isn";
            if (!std::filesystem::is_regular_file(scenarioPath, error) || error) {
                error.clear();
                continue;
            }
            for (const auto& mapFolder : mapFolders) {
                const auto mapDir = mapFolder.empty() ? root : root / mapFolder;
                const auto mapPath = mapDir / "Stage01.fd";
                if (std::filesystem::is_regular_file(mapPath, error) && !error) {
                    return StagePaths{scenarioPath.string(), mapPath.string()};
                }
                error.clear();
            }
            const auto siblingMap = scenarioDir / "Stage01.fd";
            if (std::filesystem::is_regular_file(siblingMap, error) && !error) {
                return StagePaths{scenarioPath.string(), siblingMap.string()};
            }
            error.clear();
        }
    }
    return std::nullopt;
}

GameSession loadGameSession(const StagePaths& paths) {
    GameSession session;
    const auto scenarioText = eustrath::loadScenarioText(paths.scenarioPath);
    session.scenario = eustrath::inspectScenarioStructure(scenarioText);
    session.stage = eustrath::loadOpeningStage(scenarioText);
    session.map = eustrath::parseFieldMap(eustrath::readTextFile(paths.mapPath));
    session.activePlayerUnit = eustrath::firstPlayerControlledUnit(session.stage);

    if (!session.activePlayerUnit.empty()) {
        session.mobility = eustrath::buildUnitMobilityMap(
            session.stage, session.map, session.activePlayerUnit);
        const auto reachable = std::count_if(
            session.mobility->cellMobility.begin(), session.mobility->cellMobility.end(),
            [](std::int32_t value) { return value > 0; });
        std::cout << "Player movement: " << session.activePlayerUnit
                  << ", mobility " << eustrath::calculateNativeUnitMobility(
                      session.stage, session.activePlayerUnit)
                  << ", movement type " << eustrath::calculateNativeMovementType(
                      session.stage, session.activePlayerUnit)
                  << ", reachable cells " << reachable << "\n";
    }

    std::cout << "Scenario sections: " << session.scenario.sectionCount
              << "; section 1 directives: " << session.scenario.sectionOneDirectiveCount << "\n";
    std::cout << "Field map: " << session.map.width << "x" << session.map.height << "\n";
    std::cout << "Stage setup: " << session.stage.units.size() << " Units, "
              << session.stage.liveUnits.size() << " visible, "
              << session.stage.pilots.size() << " Pilot instances, "
              << session.stage.eventDescriptors.size() << " event descriptors\n";
    return session;
}

int runApplication(const Options& options, bool smokeTest = false) {
    if (!SDL_Init(SDL_INIT_VIDEO)) {
        throw std::runtime_error(std::string("SDL_Init failed: ") + SDL_GetError());
    }

    SDL_WindowFlags windowFlags =
        SDL_WINDOW_RESIZABLE | SDL_WINDOW_HIGH_PIXEL_DENSITY;
    if (smokeTest) {
        windowFlags |= SDL_WINDOW_HIDDEN;
    }
    SDL_Window* window = SDL_CreateWindow(
        "The War of Eustrath", 1280, 800, windowFlags);
    if (!window) {
        const std::string message = std::string("SDL_CreateWindow failed: ") + SDL_GetError();
        SDL_Quit();
        throw std::runtime_error(message);
    }

    const std::string requestedDrivers = rendererDriverList(options.renderer);
    SDL_Renderer* renderer = SDL_CreateRenderer(window, requestedDrivers.c_str());
    if (!renderer) {
        const std::string message =
            "Could not create requested renderer '" + options.renderer +
            "' (tried: " + requestedDrivers + "): " + SDL_GetError() +
            ". Available SDL renderers: " + availableRendererDrivers();
        SDL_DestroyWindow(window);
        SDL_Quit();
        throw std::runtime_error(message);
    }

    const char* rendererName = SDL_GetRendererName(renderer);
    const std::string actualRenderer = rendererName ? rendererName : "unknown";
    if (!rendererMatchesBackend(options.renderer, actualRenderer)) {
        SDL_DestroyRenderer(renderer);
        SDL_DestroyWindow(window);
        SDL_Quit();
        throw std::runtime_error(
            "Requested renderer '" + options.renderer +
            "', but SDL activated unexpected renderer '" + actualRenderer + "'");
    }
    std::cout << "Renderer: " << actualRenderer
              << " (requested: " << options.renderer << ")\n";

    // CI smoke-tests the selected SDL renderer without requiring any
    // proprietary title art. Full resource loading remains mandatory normally.
    if (smokeTest) {
        SDL_DestroyRenderer(renderer);
        SDL_DestroyWindow(window);
        SDL_Quit();
        return 0;
    }

    eustrath::MenuAssets menuAssets;
    const auto loadedMenuImages = menuAssets.load(renderer);
    std::cout << "Title PNG assets loaded: " << loadedMenuImages << " / 9\n";
    const auto openingText = eustrath::loadOpeningTextAsset();
    const auto aboutText = eustrath::loadAboutTextAsset();
    std::cout << "Opening text paragraphs loaded: " << openingText.size()
              << (openingText.empty() ? " (using embedded fallback)" : " from Opening.txt") << "\n";
    std::cout << "About text paragraphs loaded: " << aboutText.size() << "\n";
    eustrath::MusicPlayer music;
    music.initialize();

    const auto stagePaths = findStageFiles(options);
    if (stagePaths) {
        std::cout << "Stage01 files: " << stagePaths->scenarioPath
                  << " + " << stagePaths->mapPath << "\n";
    } else {
        std::cout << "Stage01 files not found; title menu remains available.\n";
    }

    Screen screen = Screen::Title;
    int selected = 0;
    int openingPage = 0;
    bool running = true;
    bool fullscreen = false;
    std::string menuStatus;
    std::optional<GameSession> session;
    music.stop();

    const auto toggleFullscreen = [&]() {
        fullscreen = !fullscreen;
        if (!SDL_SetWindowFullscreen(window, fullscreen)) {
            fullscreen = !fullscreen;
            std::cerr << "Fullscreen toggle failed: " << SDL_GetError() << "\n";
        }
    };

    const auto activateSelection = [&]() {
        menuStatus.clear();
        switch (screen) {
            case Screen::Title:
                switch (selected) {
                    case 0:
                        screen = Screen::StageSelect;
                        selected = 0;
                        break;
                    case 1:
                        menuStatus = "continue";
                        break;
                    case 2:
                        screen = Screen::Options;
                        selected = 0;
                        break;
                    case 3:
                        screen = Screen::About;
                        selected = 0;
                        break;
                    case 4:
                        menuStatus = "test";
                        break;
                    case 5:
                        running = false;
                        break;
                    default: break;
                }
                break;

            case Screen::StageSelect:
                if (selected == 0) {
                    if (!stagePaths) {
                        menuStatus = "missing";
                        break;
                    }
                    try {
                        session = loadGameSession(*stagePaths);
                        openingPage = 0;
                        screen = Screen::Opening;
                        selected = 0;
                    } catch (const std::exception& exception) {
                        std::cerr << "Stage01 load failed: " << exception.what() << "\n";
                        menuStatus = "load";
                    }
                } else {
                    screen = Screen::Title;
                    selected = 0;
                }
                break;

            case Screen::Opening:
                if (selected == 0) {
                    if (openingPage < 2) {
                        ++openingPage;
                    } else {
                        screen = Screen::Gameplay;
                        selected = 0;
                    }
                } else if (openingPage > 0) {
                    --openingPage;
                } else {
                    screen = Screen::StageSelect;
                    selected = 0;
                }
                break;

            case Screen::Options:
                if (selected == 0) toggleFullscreen();
                else {
                    screen = Screen::Title;
                    selected = 0;
                }
                break;

            case Screen::About:
                screen = Screen::Title;
                selected = 0;
                break;

            case Screen::Gameplay:
                break;
        }
    };

    while (running) {
        SDL_Event event;
        while (SDL_PollEvent(&event)) {
            if (event.type == SDL_EVENT_QUIT) {
                running = false;
                continue;
            }

            if (event.type == SDL_EVENT_KEY_DOWN) {
                const auto key = event.key.key;
                if (key == SDLK_F11) {
                    toggleFullscreen();
                    continue;
                }
                if (key == SDLK_ESCAPE) {
                    if (screen == Screen::Title) running = false;
                    else if (screen == Screen::StageSelect) {
                        screen = Screen::Title;
                        selected = 0;
                    } else if (screen == Screen::Opening) {
                        screen = Screen::StageSelect;
                        selected = 0;
                    } else if (screen == Screen::Gameplay) {
                        screen = Screen::StageSelect;
                        selected = 0;
                    } else {
                        screen = Screen::Title;
                        selected = 0;
                    }
                    menuStatus.clear();
                    continue;
                }

                if (screen == Screen::Gameplay && session) {
                    switch (key) {
                        case SDLK_EQUALS:
                        case SDLK_KP_PLUS:
                            session->view.zoom = std::min(8.0F, session->view.zoom * 1.15F);
                            break;
                        case SDLK_MINUS:
                        case SDLK_KP_MINUS:
                            session->view.zoom = std::max(0.15F, session->view.zoom / 1.15F);
                            break;
                        case SDLK_LEFT: session->view.panX += 35.0F; break;
                        case SDLK_RIGHT: session->view.panX -= 35.0F; break;
                        case SDLK_UP: session->view.panY += 35.0F; break;
                        case SDLK_DOWN: session->view.panY -= 35.0F; break;
                        default: break;
                    }
                } else {
                    int width = 0;
                    int height = 0;
                    SDL_GetWindowSize(window, &width, &height);
                    const auto buttons = makeButtons(
                        screen, static_cast<float>(width) * 0.5F,
                        static_cast<float>(height) * 0.5F, fullscreen);
                    if (key == SDLK_UP || key == SDLK_DOWN) {
                        if (!buttons.empty()) {
                            const int direction = key == SDLK_UP ? -1 : 1;
                            int next = selected;
                            for (std::size_t step = 0; step < buttons.size(); ++step) {
                                next = (next + direction + static_cast<int>(buttons.size())) %
                                    static_cast<int>(buttons.size());
                                if (buttons[static_cast<std::size_t>(next)].enabled) {
                                    selected = next;
                                    break;
                                }
                            }
                        }
                    } else if (key == SDLK_RETURN || key == SDLK_KP_ENTER || key == SDLK_SPACE) {
                        activateSelection();
                    } else if (key == SDLK_PAGEUP && screen == Screen::Opening && openingPage > 0) {
                        --openingPage;
                    } else if (key == SDLK_PAGEDOWN && screen == Screen::Opening) {
                        if (openingPage < 2) ++openingPage;
                        else {
                            screen = Screen::Gameplay;
                            selected = 0;
                        }
                    }
                }
                continue;
            }

            if (event.type == SDL_EVENT_MOUSE_WHEEL &&
                screen == Screen::Gameplay && session) {
                if (event.wheel.y > 0.0F) {
                    session->view.zoom = std::min(8.0F, session->view.zoom * 1.15F);
                } else if (event.wheel.y < 0.0F) {
                    session->view.zoom = std::max(0.15F, session->view.zoom / 1.15F);
                }
                continue;
            }

            if (event.type == SDL_EVENT_MOUSE_MOTION ||
                event.type == SDL_EVENT_MOUSE_BUTTON_DOWN) {
                const bool leftClick = event.type == SDL_EVENT_MOUSE_BUTTON_DOWN &&
                    event.button.button == SDL_BUTTON_LEFT;
                const float mouseX = event.type == SDL_EVENT_MOUSE_MOTION
                    ? event.motion.x : event.button.x;
                const float mouseY = event.type == SDL_EVENT_MOUSE_MOTION
                    ? event.motion.y : event.button.y;

                if (screen != Screen::Gameplay) {
                    int width = 0;
                    int height = 0;
                    SDL_GetWindowSize(window, &width, &height);
                    const auto buttons = makeButtons(
                        screen, static_cast<float>(width) * 0.5F,
                        static_cast<float>(height) * 0.5F, fullscreen);
                    const float logicalX = mouseX * 0.5F;
                    const float logicalY = mouseY * 0.5F;
                    for (std::size_t i = 0; i < buttons.size(); ++i) {
                        if (hitButton(buttons[i], logicalX, logicalY)) {
                            if (buttons[i].enabled) selected = static_cast<int>(i);
                            if (leftClick && buttons[i].enabled) activateSelection();
                            break;
                        }
                    }
                    continue;
                }

                if (!session) continue;
                int width = 0;
                int height = 0;
                SDL_GetWindowSize(window, &width, &height);
                const auto geometry = calculateGeometry(session->map, width, height, session->view);
                const auto point = pointToCell(mouseX, mouseY, session->map, geometry);
                if (point) {
                    session->view.selectedX = point->first;
                    session->view.selectedY = point->second;
                    if (leftClick && session->mobility && !session->activePlayerUnit.empty()) {
                        try {
                            const auto route = eustrath::executeNativePlayerMove(
                                session->stage, session->activePlayerUnit, *session->mobility,
                                {point->first, point->second});
                            session->movementStatus = "movement completed, " +
                                std::to_string(route.size()) + " steps";
                            session->mobility.reset();
                        } catch (const std::exception& exception) {
                            session->movementStatus = exception.what();
                        }
                    }
                } else {
                    session->view.selectedX = -1;
                    session->view.selectedY = -1;
                }
            }
        }

        if (session && (screen == Screen::Opening || screen == Screen::Gameplay)) {
            music.playBgmName(session->stage.bgm);
        } else {
            music.stop();
        }

        if (screen == Screen::Gameplay && session) {
            int width = 0;
            int height = 0;
            SDL_GetWindowSize(window, &width, &height);
            renderMap(renderer, session->map, width, height, session->stage,
                session->mobility ? &*session->mobility : nullptr, session->view);
            updateWindowTitle(window, session->scenario, session->map, session->stage,
                session->mobility ? &*session->mobility : nullptr,
                session->activePlayerUnit, session->movementStatus, session->view);
        } else {
            int width = 0;
            int height = 0;
            SDL_GetWindowSize(window, &width, &height);
            const bool filesAvailable = stagePaths.has_value();
            renderMenu(renderer, screen, width, height, selected, fullscreen,
                filesAvailable, openingPage, menuStatus, menuAssets, openingText, aboutText);
            SDL_SetWindowTitle(window, "The War of Eustrath");
        }
        SDL_Delay(16);
        // The smoke test follows the normal initialization and render path,
        // then exits after the first complete title-menu frame.
        if (smokeTest) {
            running = false;
        }
    }

    music.shutdown();
    menuAssets.destroy();
    SDL_SetRenderScale(renderer, 1.0F, 1.0F);
    SDL_DestroyRenderer(renderer);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    try {
        const auto options = parseArguments(argc, argv);
        return runApplication(options, options.smokeTest);
    } catch (const std::exception& exception) {
        std::cerr << "Eustrath: " << exception.what() << "\n";
        return 1;
    }
}
