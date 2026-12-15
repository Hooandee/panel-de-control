# Steam class map

`map.json` pairs (`map`, by stable hash, and `aliases`, by legible class name such as `virtualkeyboard_KeyboardKey_2KhPX`) the hashed CSS class names of the stable Steam client (webpack build) with the ones of the Vite
build used by the Steam client beta. Pairs come from comparing identical CSS rules of both builds, seeded with the
Millennium class map (https://github.com/SteamClientHomebrew/Millennium, `src/class_maps/11255874.json`), distributed
under the MIT License (see `LICENSE.millennium`). Copyright (c) 2026 Project Millennium.
