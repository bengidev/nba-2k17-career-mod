# Desain: NBA 2K17 Offline MyCAREER Customization Suite (macOS CrossOver)

## 1. Tujuan & Latar Belakang
Server resmi NBA 2K17 telah tutup permanen sejak 31 Desember 2018. Pada instalasi di `cwd` (`NBA 2K17/NBA2K17.exe`, Patch 1.12 CODEX, Steam AppId `385760`, CrossOver macOS `arm64`), seluruh aset kosmetik dan animasi sudah ada secara lokal di arsip `0A`–`3H`, namun `ONLINE_STORE` (`0x14952f120`) selalu kosong karena katalog (`0x1423e7bd0`) dan inventory (`0x143c03130`) 100% berasal dari server 2K dan `local/SYNC.BIN` kosong.

Workspace sudah memiliki patcher statis yang aman & reversible (`patch_nba2k17_offline_currency.py`) untuk SP offline (`999,999,999`) dan `150` attribute upgrade. Proyek ini menambahkan sistem kustomisasi MyPLAYER offline secara native — **Animasi, Aksesori, Sepatu, dan Tato** — yang dikendalikan nyaman dari macOS tanpa trainer Windows eksternal (Limnono/Cheat Engine).

## 2. Goals, Non-Goals, dan Anti-Goals

### Goals
- **G1 — Animasi:** Melihat dan mengganti seluruh animasi signature MyPLAYER (`SIG_SHOT_JUMPER`, `SIG_SHOT_RELEASE`, `SIG_SHOT_TIMING`, `SIG_SHOT_CONTESTED`, `SIG_FREE_THROW`, `SIG_SHOT_DRIBBLE_PULLUP`, `SIG_SHOT_SPIN`, `SIG_SHOT_SIDE_HOP`, `SIG_POST_*`, `SIG_ISO_*`, `SIG_LAYUP`, `PLAYERDATA_DUNK_PACKAGE`, `SIG_PREGAME_INTRO`, `SIG_JUMPBALL_STAND`) secara satuan (berdasarkan nama asli game) maupun **Copy Signature** dari pemain NBA mana pun di roster aktif, dan tersimpan permanen melalui save native game.
- **G2 — Aksesori:** Mengatur aksesori pertandingan NBA (`PLAYER_APPEARANCE_*`: arm/leg sleeve, knee/elbow/wrist/ankle/finger gear, socks, shirts/shorts, headband, accessory colors), menyalin aksesori dari pemain NBA lain, serta mem-bypass restriksi/strip MyCAREER agar tetap terpasang saat masuk pertandingan dan setelah save/reload.
- **G3 — Sepatu:** Mencari & memasang sepatu lokal (berdasarkan nama/brand dari cache katalog RAM atau menyalin dari pemain NBA) serta mem-bypass restriksi kepemilikan/kontrak agar permanen di pertandingan dan save.
- **G4 — Tato:** Membuka menu tersembunyi `Options > MyPLAYER Appearance > Tattoos` secara offline, mencari tato berdasarkan nama/ID dari katalog lokal, dan menyuntikkan tato ke slot MyPLAYER agar bisa diatur posisi/skala/rotasinya di editor tato native game lalu disimpan ke `remote/userdatatattoos`.
- **G5 — Ergonomi & Keamanan di macOS CrossOver:** Semua dikendalikan via CLI Python stdlib di macOS melalui IPC file ke proxy `dinput8.dll` in-process, dilengkapi backup/restore save `CODEX/385760/remote/`, 100% reversible, dan sepenuhnya kompatibel dengan `patch_nba2k17_offline_currency.py`.

### Non-Goals
- Membangun ulang katalog storefront online `2K Store / MyPLAYER Store` (16.4 MB server schema di `0x1423e7bd0`).
- Fitur online (MyPARK, Pro-Am, MyTEAM) atau modifikasi DRM/jaringan.
- Overlay grafis DX11/ImGui di dalam game (rawan konflik dengan DXMT/D3DMetal/MoltenVK CrossOver).
- Editing biner langsung ke file save `userdata`/`MyCAREEROffline*` dengan checksum buatan sendiri (semua perubahan ditulis di RAM lalu disimpan oleh engine game sendiri).
- Menggantikan atau mengubah fungsi `patch_nba2k17_offline_currency.py`.

### Anti-Goals
- Merusak save MyCAREER atau merusak alur `--status`/`--restore` pada `patch_nba2k17_offline_currency.py`.
- Mematahkan input controller/keyboard (`DirectInput8Create`).
- Crash saat startup, di Main Menu (ketika belum ada save MyCAREER yang dimuat), alt-tab, atau masuk pertandingan NBA di CrossOver.
- Gagal diam-diam tanpa pesan error atau log diagnostik yang jelas.

## 3. Batasan & Fakta Lingkungan Terverifikasi
- **Host/Runtime:** macOS `arm64`, CrossOver `Windows 10 Bottle` (`/Users/beng/Library/Application Support/CrossOver/Bottles/Windows 10 Bottle`).
- **Workspace:** `/Users/beng/Library/Application Support/CrossOver/Bottles/Windows 10 Bottle/drive_c/Games/NBA.2K17-SteamRIP.com`.
- **Biner Target:** `NBA 2K17/NBA2K17.exe` (`65,101,904` B, Patch 1.12 CODEX; `.bak` SHA-256 `26c318a652aab89d7c8ac8607707d030fa56471f90dcd3b8d819c6203bdd4f42`).
- **Compiler:** `/opt/homebrew/bin/x86_64-w64-mingw32-gcc` (compile DLL PE32+ x64 langsung di macOS).
- **Entry Point Proxy:** Terverifikasi di `0x1412e2040` (`VCController_DINPUT_GetDirectInput8Create`): game memuat `dinput8.dll` via `LoadLibraryA` dan hanya memanggil 1 export (`DirectInput8Create`). CrossOver `user.reg` membutuhkan override `"dinput8"="native,builtin"` di `[Software\\Wine\\DllOverrides]`.
- **Entry Point Engine Terverifikasi:** `GetMyPlayer` (`0x140bc8060` -> `[0x149516258]`), `GetPlayerCount` (`0x1409a9810`), `GetPlayerByIndex` (`0x1409a9ec0`), `GetPlayerProperty` (`0x140d241f0`), `SetPlayerProperty` (`0x140d800e0`), `GetUserData` (`0x1407964d0`), `USERDATA_MYPLAYER::ValidateClothes` (`0x1407a0510`).
- **Lokasi Save:** `drive_c/users/Public/Documents/Steam/CODEX/385760/remote/` (`userdata`, `userdatatattoos`, `savedescriptions`, dll.).

## 4. Pendekatan yang Dipertimbangkan
- **Pendekatan A (Limnono Modifier / Cheat Engine Windows di CrossOver):** Ditolak — packer closed-source rawan crash di Wine/Rosetta 2, hotkey global tidak stabil di jendela DirectX CrossOver, friksi locale & alur manual per sesi.
- **Pendekatan B (Hybrid Native Custom: Proxy `dinput8.dll` In-Process + Runtime Memory Patches + CLI Python macOS via File IPC) — DIPILIH:** Eksekusi native di ruang memori `NBA2K17.exe`, nol masalah cross-process Wine, UI CLI manusiawi di macOS, open-source, dan save dijamin valid oleh engine game.
- **Pendekatan C (Save-File Binary Editor murni di Python):** Ditolak sebagai metode utama karena kompresi & checksum internal save rawan korup.

## 5. Arsitektur & Keputusan Desain

### 5.1 Proxy DLL In-Process (`mod_src/` -> `NBA 2K17/dinput8.dll`)
- **Pass-through Aman:** Meneruskan `DirectInput8Create` ke `%SystemRoot%\System32\dinput8.dll` (via `GetSystemDirectoryA` agar bebas rekursi). Memverifikasi proses `NBA2K17.exe` dan fingerprint biner sebelum mengaktifkan modul mod (jika tidak cocok, menjadi pass-through murni).
- **Runtime In-Memory Patching (Sinkron saat Startup):** Membaca `NBA 2K17/mod_ipc/config.json` saat inisialisasi awal DLL (sebelum save MyCAREER dimuat) dan menerapkan byte patch via `VirtualProtect` setelah memverifikasi byte asli secara persis:
  - `bypass_accessory_restrictions` (default: `true`)
  - `bypass_shoe_restrictions` (default: `true`)
  - `unlock_tattoos_menu` (default: `true`)
  - Patch dapat di-toggle live dan selalu tersimpan ke `config.json` agar tahan restart.
- **File-Based IPC (`NBA 2K17/mod_ipc/`):**
  - `config.json`: flag bypass persisten lintas sesi.
  - `command.json` -> `response.json`: antrean perintah atomik (`req_id`), dipolling worker thread (~200ms) dengan marshaling aman ke state game.
  - `status.json`: status game (`main_menu` vs `career_loaded`), nama/posisi MyPLAYER, status bypass aktif, status cache katalog.
  - `roster_dump.json`: daftar pemain aktif di RAM untuk fitur pencarian & `copy --from`.
  - `catalog_cache.json`: **Live-Game RAM Catalog Cache** — otomatis diekspor sekali saat tabel animasi, sepatu, aksesori, dan tato sudah dimuat engine ke RAM (atau dipicu ulang via `catalog refresh`), berisi pemetaan ID <-> nama asli game (plus brand sepatu & nama file tato lokal) agar pencarian di CLI bekerja baik saat game berjalan maupun offline setelah run pertama.
  - `presets/*.json` & `mod_debug.log`.

### 5.2 Helper CLI macOS (`nba2k17_mod.py`, Python 3 stdlib-only)
- **Manajemen & Keamanan:** `setup` (compile DLL + deploy + backup & update `user.reg` + backup save), `uninstall` (hapus DLL + restore `user.reg`), `status`, `catalog refresh`, `backup-saves`, `restore-saves`.
- **Roster & Preset:** `roster [--search NAMA]`, `preset save|apply|list <nama>`.
- **Animasi:** `animations list [--field ...] [--search ...]`, `animations get`, `animations set --field <nama> --value <nama|id>`, `animations copy --from "<Pemain NBA>" [--only jumpshot,dribble,layup,dunk]`.
- **Aksesori:** `accessories list [--slot ...]`, `accessories get`, `accessories set --<slot> <nama|id> [--color ...]`, `accessories copy --from "<Pemain NBA>"`, `accessories unlock --on|--off`.
- **Sepatu:** `shoes list [--brand ...] [--search ...]`, `shoes get`, `shoes set --shoe <nama|id>`, `shoes copy --from "<Pemain NBA>"`, `shoes unlock --on|--off`.
- **Tato:** `tattoos unlock --on|--off`, `tattoos list [--search ...]`, `tattoos slots`, `tattoos inject --zone <zona> --style <nama|id> [--slot <idx>]` *(default append ke slot kosong berikutnya; `--slot` untuk menimpa)*, `tattoos remove --slot <idx>`, `tattoos clear`.
  - *Alur Tato & Batas Fallback:* Target utamanya adalah menyuntikkan tato ke MyPLAYER lalu pengguna mengatur posisi/skala/rotasi secara visual lewat editor native `MyPLAYER Appearance > Tattoos` dan menekan Save. Jika hasil disassembly Fase 4 menunjukkan editor native mewajibkan ID tato tercatat sebagai "owned" di `ONLINE_STORE_INV_ARR` (`0x143c03130`) agar bisa diedit/disimpan, kita mengizinkan **minimal in-memory tattoo-ownership bypass/spoofing khusus untuk ID tato yang disuntikkan** (tanpa menyentuh katalog storefront `0x1423e7bd0`), dengan opsi parameter transform CLI (`--x/--y/--scale/--rotation`) sebagai cadangan terakhir jika editor native tetap menolak.

### 5.3 Roadmap Implementasi Modular (4 Fase)
1. **Fase 1 — Foundation & Bridge:** Proxy `dinput8.dll`, `user.reg` setup/uninstall, save backup/restore, protokol IPC + `config.json`, `status`, `roster`, dan fondasi `catalog_cache.json` + unit test Python.
2. **Fase 2 — Modul Animasi:** Integrasi seluruh getter/setter `SIG_*` & `PLAYERDATA_DUNK_PACKAGE`, dump nama animasi ke `catalog_cache.json`, `animations get/set/copy`, preset, dan verifikasi save/reload di CrossOver.
3. **Fase 3 — Modul Aksesori & Sepatu + Strip Bypass:** Integrasi `PLAYER_APPEARANCE_*` & field sepatu, dump katalog sepatu/aksesori ke `catalog_cache.json`, patch bypass restriksi aksesori & sepatu saat startup, dan verifikasi gear/sepatu tampil permanen di pertandingan NBA & save/reload.
4. **Fase 4 — Modul Tato:** Disassembly & patch gate menu `MyPLAYER Appearance > Tattoos` offline, pemetaan buffer `UserDataTattoos` (dan minimal ownership spoof jika diperlukan), dump katalog tato, perintah `tattoos *`, dan verifikasi skala/posisi/save di editor native game.

## 6. Yang Diserahkan ke Tahap Rencana & Implementasi (Builder)
- Ekstraksi detail tabel `.data` `PropertyDesc` / VA getter-setter / offset bitfield untuk tiap field `SIG_*`, `PLAYERDATA_DUNK_PACKAGE`, `PLAYER_APPEARANCE_*`, dan sepatu pada `NBA2K17.exe.bak`.
- Verifikasi thread-safety pemanggilan getter/setter engine (apakah aman dari worker thread atau perlu marshaling ke main loop via hook ringan).
- Disassembly alamat VA & signature byte persis untuk bypass restriksi aksesori/sepatu, gate menu `Tattoos` offline, serta struktur memori `UserDataTattoos` dan string table RAM untuk `catalog_cache.json`.
- Implementasi parser JSON C ringan (bebas dependensi eksternal), parser `user.reg` yang menjaga format Wine, suite unit test (`test_nba2k17_mod.py`), dan checklist verifikasi runtime di CrossOver.
