# AGENTS.md — Jarvis ESP32-S3 + MCP

## Read first

This is a local development project owned by Farel. Before editing, read the companion documentation **`JARVIS_HANDOFF.md`** in this directory (or at `~/Projects/xiaozhi-s3/xiaozhi-esp32/JARVIS_HANDOFF.md` if working in the Python MCP repo). It contains the full hardware configuration, firmware architecture, confirmed progress, diagnostic history, detailed audio state-machine constraints, next-phase plan, and test matrix. Follow the current repository's more specific instructions where applicable.

The handoff was prepared on 2027-01-01 from the owner's pasted source/log excerpts and reports of working hardware. It is not a complete repository snapshot. Always verify actual files, APIs, configuration, and Git status; the live checkout is authoritative.

## Project mission

Develop an extensible, personalized voice companion named Jarvis on an ESP32-S3, with an expressive 128×64 monochrome OLED, I2S microphone/speaker, Xiaozhi cloud voice conversation, and MCP-based tools. Preserve existing working behavior. The owner's priority is to make local music playback accessible through MCP, followed by a local catalog. Self-hosting the AI backend is deferred.

## Local workspaces

| Project | Path |
|---|---|
| Firmware (C/C++, ESP-IDF, LVGL) | `~/Projects/xiaozhi-s3/xiaozhi-esp32` |
| Host MCP (Python) | `~/Projects/jarvis-mcp` |
| SDK | `~/esp/esp-idf` (release/v6.1) |

OS: CachyOS; terminal: Fish. Firmware branch at handoff: `feature/jarvis-robot-face`, with modifications. MCP branch: `main`, with modifications. Python venv: `.venv`; Python 3.14 observed. Serial: `/dev/ttyACM0`, verify current device. Do not treat old branch names, SDK versions or IPs as permanent.

## Engineering rules

- Inspect `git status --short --branch`, `git diff`, relevant untracked files and current configuration before edits. Preserve all owner modifications; never reset, clean, overwrite, switch/rebase/pull dirty branches, or revert unrelated work.
- Implement the smallest coherent change. Reuse existing application/session/audio/player mechanisms. Do not refactor working hardware, OLED, wake word, LangSearch or cloud transport unnecessarily.
- Keep asynchronous audio state changes serialized on the existing application event loop; avoid main-loop blocking, arbitrary delay-based synchronization, stale callback effects and unbounded work.
- Distinguish requests accepted from operations actually completed. Validate return values and errors. Do not report successful build, flash, network access or hardware test without evidence.
- Keep secrets private: no endpoint tokens, actual API keys, private URLs with credentials, Wi-Fi passwords or .env contents in source, commits, logs or answers. Never expose the LAN server publicly or disable the firewall. Request owner approval before firewall or other privileged modifications.
- Only use authorized user-provided/local media for music. Do not download protected recordings, scrape/bypass streaming services or reconstruct protected music.
- Do not upgrade dependencies, SDK, OS or alter flash partitions/NVS casually. **Build/checks are allowed; flashing or erasing hardware requires explicit owner authorization.** Never erase flash merely to troubleshoot.
- Explain in informal Indonesian, with precise paths and commands. State decisions, limitations, trade-offs, build/test results and manual hardware tests still required. The owner values direct technical feedback.
- Keep unrelated phases separate. Do not invent APIs from old Xiaozhi versions; inspect current definitions and examples.

## Working baseline to preserve

- ESP32-S3 N16R8: 16 MB flash, 8 MB PSRAM, custom SPI board profile `bread-compact-wifi-spi`; `CONFIG_BOARD_TYPE_BREAD_COMPACT_WIFI_SPI=y`, `CONFIG_OLED_SSD1306_128X64=y`, octal PSRAM.
- OLED SSD1306: 128×64, SPI2 host. Historical SCK42, MOSI41, RST38, DC39, CS40; verify config.h. Preserve tested SPI DC flags; GPIO39/40 are NOT free volume-button pins.
- I2S simplex mic WS4/SCK5/SD6, amplifier DIN7/BCLK15/LRC16; input 16 kHz, output 24 kHz. Audio conversion was corrected to avoid 16× gain/clipping. No direct mic-to-speaker feedback loop.
- WakeNet AFE model `wn9_jarvis_tts`; Jarvis wake phrase works with appropriate pronunciation. Model packed in assets bundle.
- OLED adaptive face, synchronized clock, user/assistant text handling and status indicators; preserve these.
- Official Xiaozhi model/cloud ASR/LLM/TTS and session currently work; host MCP external tools for connection/system/time and **LangSearch** web search work. No provider change.
- Authorized local Ogg/Opus music served over LAN HTTP; **Phase 5A test playback on device was confirmed by the owner**. Inspect latest implementation and reverify stop, EOF, wake interruption and chat after music, which were not individually confirmed.
- Current Phase 5A test uses a fixed local URL historically `http://192.168.100.34:8086/test.ogg`; confirm LAN address. Docker owns port 8085; do not stop it. HTTP test server port 8086, cache dir only.

## Current task — Phase 5B

When the owner asks to resume, first audit the Phase 5A wrappers `PlayLocalMusic()` / `StopLocalMusic()`, board button hookup, app state transitions, TTS lifecycle, playback drain, notification worker and MCP API. Then implement board-scoped device tools `self.music.play`, `self.music.stop`, `self.music.status` (proposed names; verify no conflicts). For the first MVP, use the already verified fixed local authorized track, not externally supplied URLs.

Critical constraints:
1. Board-specific registration in `main/boards/bread-compact-wifi-spi/compact_wifi_spi_board.cc`'s `InitializeTools()` (the upstream common-tools code explicitly directs custom tools there). Continue existing tool signatures. MCP callbacks are scheduled on the application main task.
2. Reuse `main/notify/notify_player.h/.cc` and existing `Application::StartNotification()`/stop lifecycle; no parallel player or direct I2S writes.
3. Music request can arrive while Listening/Speaking. StartNotification requires Idle and a non-busy NotifyPlayer. Return a pending/accepted response, allow the normal TTS acknowledgement to finish, wait for software queues **and physical output drain**, then end the current conversation using the existing session mechanism, reach Idle and start. Auto listening may return to Listening rather than Idle, so do not merely wait for Idle forever. Inspect actual callback order before implementation; guard against late TTS/channel closure and stale callbacks.
4. Track music ownership separately from ordinary notification playback; associate the request/generation with the actual playback ID. Stop/cancel only the owned music, invalidate pending starts, prevent late callback effects. NotifyPlayer::IsBusy includes worker still running.
5. Report pending/starting/active/failed states truthfully, only report audible playback if supported by evidence. Handle unavailable HTTP server, duplicate requests, cancel, bounded timeout, EOF and wake interruption. Preserve remote notifications, normal conversation and power-saving behavior.
6. Build and validate. Do not flash until approved. Discuss Phase 5C only after Phase 5B's on-device acceptance tests pass.

The full plan and test matrix are in `JARVIS_HANDOFF.md`, sections 10–15. Phase 5C extends to a validated local catalog and track IDs with an allowlisted LAN origin; arbitrary remote URL fetching is out of scope. Do not implement pause/seek or self-hosting as part of Phase 5B.

## Primary paths

- `main/application.h`, `main/application.cc`, `main/device_state_machine.cc`
- `main/audio/audio_service.*`, `main/audio/engines/afe_audio_engine.*`
- `main/notify/notify_player.*`
- `main/mcp_server.*`, `main/mcp_tools.*`
- `main/boards/bread-compact-wifi-spi/{config.h,config.json,compact_wifi_spi_board.cc}`
- `main/display/{oled_display.h,oled_display.cc,robot_face.h}`
- Host: `jarvis_server.py`, `mcp_pipe.py`, probable `tools/web_search.py`, `music/library/`, `music/cache/`. Verify exact filenames.

## Useful commands (Fish)

Firmware:

```fish
cd ~/Projects/xiaozhi-s3/xiaozhi-esp32
git status --short --branch
git diff --check
source ~/esp/esp-idf/export.fish
idf.py --version
idf.py build
idf.py size
git diff --check
git diff --stat
```

MCP (if not already running):

```fish
cd ~/Projects/jarvis-mcp
source .venv/bin/activate.fish
python mcp_pipe.py jarvis_server.py
```

Test HTTP service (only if not already running, on trusted LAN; serve cache only):

```fish
cd ~/Projects/jarvis-mcp
python -m http.server 8086 --bind 0.0.0.0 --directory music/cache
```

Check current IP and listener before testing; do not assume the historical IP:
```fish
ip -br addr
ss -ltnp 'sport = :8086'
ls /dev | grep -E '^tty(ACM|USB)[0-9]+$'
```

Only after explicit approval, use the appropriate IDF flashing command for the current firmware/OTA/asset state. Protect existing NVS, pairing and assets. If there is no on-device access, state exactly what the owner needs to verify manually.

## Definition of done

Return a concise explanation of the mechanism, changed files, tests actually executed and outcomes, remaining uncertainty, and hardware verification steps. Preserve current project status. Once a phase is verified, update the corresponding section of `JARVIS_HANDOFF.md` with actual results, not assumptions.


# AGENTS.md

## Project

XiaoZhi is an ESP-IDF C/C++ voice-assistant firmware supporting many chips, boards, displays, audio devices, and network transports. A build selects exactly one board implementation.

Use the ESP-IDF `release/v6.1` branch when possible. The minimum supported SDK is ESP-IDF v6.0.1. IDF 5.x is not supported.

## Architecture

- `main/application.*`: main event loop, protocol lifecycle, and high-level behavior.
- `main/device_state_machine.*`: legal runtime state transitions.
- `main/boards/common/`: board interfaces and reusable hardware/network helpers.
- `main/boards/**/`: board-specific pins, initialization, and build variants.
- `main/audio/`: codecs, audio tasks, engines, wake words, and queues.
- `main/protocols/`: transport-neutral API plus WebSocket and MQTT/UDP.
- `main/display/` and `main/led/`: reusable UI implementations.
- `main/mcp_server.*`: common device-side MCP tools and dispatch.
- `main/Kconfig.projbuild`: board and feature configuration.
- `main/CMakeLists.txt`: source, board, locale, font, and asset selection.
- `scripts/build.py`: canonical board/variant build entry point.

Read the closest existing implementation before adding a new one. Prefer the narrowest owning layer; do not put board-specific behavior into core modules.

## Required Rules

- Preserve unrelated worktree changes and keep patches focused.
- A build must export exactly one board factory through `DECLARE_BOARD(...)`.
- Never alter an existing board's pins to support different hardware. Add a uniquely named board or release variant; board identity affects OTA compatibility.
- Core code depends on `Board` interfaces, never a concrete board class or board `config.h`.
- Treat camera, backlight, display, LED, battery, and similar capabilities as optional.
- Change runtime state through `Application::SetDeviceState()` and the state machine.
- Callbacks may run outside the main task. Schedule application mutations with `Application::Schedule()` or event bits.
- Do not block the main event loop or audio tasks. Avoid unbounded queues and repeated large allocations in audio paths.
- Keep shared message semantics in `Protocol`; verify both transports when changing its contract.
- Validate network input and preserve `cJSON` ownership. NVS keys are persistent API and require migration when changed.
- Guard target-specific features with Kconfig/component rules. Do not assume every target has PSRAM or S3/P4 resources.
- Respect the tight SRAM budget: some no-PSRAM boards have only ~10–20 KB of free SRAM at runtime. Keep shared/core code lean and avoid unnecessary tasks, static state, or large/baseline heap allocations (e.g., `std::deque`). See `CONTRIBUTING.md`.
- Do not manually edit generated/vendor output: `build/`, `releases/`, `managed_components/`, `components/`, `sdkconfig*`, `main/assets/lang_config.h`, or generated mmap headers.
- Format only touched C/C++ files with the repository `.clang-format`; avoid unrelated mass formatting.

## Boards and Configuration

Board selection is a coupled chain:

`config.json` -> `scripts/build.py` -> `main/Kconfig.projbuild` -> `main/CMakeLists.txt` -> board source and `config.h`.

When adding a board or variant, update every relevant link in that chain. Include a unique board identity, correct chip target, flash/partition settings, exactly one `DECLARE_BOARD`, and board documentation. Follow `docs/custom-board.md`.

## Commands

Source the intended ESP-IDF environment first:

```sh
source /path/to/esp-idf/export.sh
idf.py --version
```

```sh
# Discover exact board and variant names
python3 scripts/build.py --list-boards

# Canonical variant build
python3 scripts/build.py <board-directory> --name <variant-name>

# Host-side build tests
python3 -m unittest discover -s scripts/tests -v

# Format/check touched files
clang-format -i <files>
clang-format --dry-run -Werror <files>
```

The build script changes local `sdkconfig` and build state. Do not assume the build directory still represents a previous target.

## Validation

- Board-only change: build affected variants and smoke-test changed hardware.
- Core, common-board, audio, protocol, display, dependency, Kconfig, or CMake change: run host tests and build representative affected chip/network paths.
- Protocol changes: verify WebSocket and MQTT/UDP when shared behavior changes.
- Audio changes: verify capture, playback, wake/VAD, interruption, reconnect, and applicable AEC modes.
- UI/assets changes: verify applicable no-display/OLED/LVGL paths and partition size.
- Always report what was tested and what still needs physical hardware. A successful build is not hardware validation.

## Authoritative Documentation

- Overview and SDK policy: `README.md`
- Contribution & review guidelines: `CONTRIBUTING.md` (`CONTRIBUTING_zh.md`)
- Board guide: `docs/custom-board.md`
- Audio design: `main/audio/README.md`
- Code style: `docs/code_style.md`
- Protocols: `docs/websocket.md`, `docs/mqtt-udp.md`, `docs/mcp-protocol.md`
- CI matrix: `.github/workflows/build.yml`

Keep detailed or fast-changing information in those files, not here. Add a nested `AGENTS.md` only when a subsystem needs specialized instructions.
