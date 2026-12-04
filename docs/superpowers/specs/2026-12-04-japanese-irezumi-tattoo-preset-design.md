# Desain Singkat: Preset Tato Japanese Irezumi (Greyscale)

**Tanggal:** 2026-12-04  
**Status:** Disetujui

## Tujuan & Alasan
Memasang set tato bergaya Jepang (*irezumi* hitam-abu) seperti foto lampiran secara rapi dan bebas tumpang tindih ke MyCAREER aktif, sekaligus menyimpannya sebagai preset 1-klik di mod karena tab Tato saat ini hanya menyediakan input koordinat manual tanpa *live GUI*.

## Target (Goals), Bukan Target (Non-Goals), & Anti-Target
- **Target:**
  1. Menyediakan preset `japanese_irezumi_greyscale` (65 slot, layout `dense` v2) berisi komposisi *bodysuit* tato Jepang *greyscale* (aset asli NBA 2K17) yang rapat, menyatu, dan berlapis (*painter's order*) untuk **Dada + Perut** (`chest`), **Punggung** (`back`), **Kedua Lengan Penuh** (`left_arm`, `right_arm`), dan **Leher** (`head_neck`).
  2. Setiap koordinat `(x, y, scale, rotation)` diverifikasi secara matematis memakai kuantisasi `int8` game (`floor(v * 127.5 - 0.5) -> (q + 1) / 127.5`), proyeksi UV compositor (`0x140a5c000` / `0x140a9e340..0x140a9ef50`), dan *bounding box* alpha DXT5 `.dds` asli sehingga *hero centerpiece* bebas tabrakan, *base tile* saling mengunci rapat tanpa menumpuk berlebih (`norm_dist >= 0.45`), serta tidak melewati batas bungkus torso (`x in [-0.50, +0.50]` untuk `chest`/`back`).
  3. Menyediakan tombol **1-Klik Apply** di tab **Tattoos** Web Studio (`GET /api/tattoos/presets`, `POST /api/tattoos/presets/apply`) dan perintah CLI (`nba2k17_mod.py tattoos preset list|apply`).
  4. Backup save `remote/` terlebih dulu sebelum menyuntikkan preset ke MyCAREER yang sedang aktif agar segera tampil di game.
- **Bukan Target:** Mengubah `dinput8.dll` (`mod_src/`), menambah kanvas pratinjau 2D interaktif, atau menato area kaki (`left_leg`/`right_leg`).
- **Anti-Target:** Tato jarang/terpisah terlalu jauh, bertumpuk buram hingga motif hilang, terpotong ke area wajah atau membungkus dari dada ke punggung, merusak slot animasi/aksesori/sepatu, atau menambah dependensi di luar Python 3 stdlib.

## Batasan Teknis
- Python 3.10+ stdlib saja (tanpa paket eksternal).
- Tidak memodifikasi `mod_src/` atau memaksa menghentikan proses `NBA2K17` maupun `nba2k17_mod.py ui` yang sedang berjalan.
- Memakai protokol IPC atomik (`tattoo_clear` dan `tattoo_inject`) ke `dinput8.dll`.

## Pendekatan yang Dipertimbangkan
- **A (Dipilih) — Preset Tato 1-Klik di Mod + Pasang Langsung:** Menyelesaikan kebutuhan saat ini secara presisi sekaligus menyediakan tombol preset di Web Studio & perintah CLI untuk pemasangan ulang 1 klik kapan saja.
- **B — Suntik Langsung Saja:** Nol perubahan kode, tetapi tidak dapat dipasang ulang 1 klik jika tato terhapus.
- **C — Pendekatan A + Kanvas 2D UV Preview:** Lingkup jauh lebih besar dari kebutuhan saat ini.

## Cakupan Komposisi & Perubahan Kode (v2 Dense 65-Slot)
- **Komposisi 65 Slot (`japanese_irezumi_greyscale`, `layout: "dense"`):**
  - `chest` (16 slot — 13 panel dasar rapat + 3 *hero centerpiece* di lapisan depan): `Japanese Demon 4` (`#145`), `Japanese Demon 6` (`#149`), `Hannya 4` (`#132`), `Japanese Demon 5` (`#147`), `Snake 1` (`#192`), `Oni 4` (`#162`), `Japanese Demon 2` (`#141`), `Yamajijii` (`#214`), 4 bridge `Dragon Sleeve 1` (`#94`) miring, `Japanese Demon 1` (`#139`), serta *centerpiece* depan `Hannya 2` (`#128` dada atas `y=-0.98`), `Peony` (`#170` tengah dada), dan `Dragon 1` (`#86` perut tengah).
  - `back` (14 slot — 11 panel dasar rapat + 3 *hero centerpiece* di lapisan depan): `Japanese Demon 6` (`#149`), `Japanese Demon 4` (`#145`), `Japanese Demon 1` (`#139`), `Japanese Demon 3` (`#143`), `Tiger 1` (`#203`), `Tiger 3` (`#207`), `Snake 1` (`#192`), `Oni 4` (`#162`), `Hannya 4` (`#132`), `Tengu 2` (`#201`), `Japanese Demon 2` (`#141`), serta *centerpiece* belakang `Chrysanthemum` (`#80`), `Dragon 2` (`#88`), dan `Japanese Demon 5` (`#147`).
  - `left_arm` (15 slot — grid 5 baris × 3 kolom *brick-staggered* dari bahu `y=-0.78` hingga pergelangan `y=+0.06`): kombinasi `Japanese Demon 1–6`, `Hannya 4`, `Dragon Sleeve 1`, `Snake 1`, `Peony`, `Oni 4`, `Tiger 3`, `Yamajijii`.
  - `right_arm` (15 slot — grid 5 baris × 3 kolom *brick-staggered* dari bahu `y=-0.78` hingga pergelangan `y=+0.06`): kombinasi `Japanese Demon 1–6`, `Hannya 4`, `Dragon Sleeve 1`, `Tengu 1–2`, `Oni 4`, `Snake 1`, `Peony`.
  - `head_neck` (5 slot): `Japanese Demon 4` (`#145`), `Hannya 4` (`#132`), `Peony` (`#170`), `Japanese Demon 1` (`#139`), `Japanese Demon 6` (`#149`) melingkari pangkal leher secara kontinu di bawah garis rahang.
- **File Baru:** `mod_cli/tattoo_presets.py`, `tests/test_tattoo_presets.py`.
- **File Diperbarui:** `nba2k17_mod.py`, `mod_cli/web_ui.py`, `tests/test_catalog_and_cli.py`, `tests/test_web_ui.py`.
