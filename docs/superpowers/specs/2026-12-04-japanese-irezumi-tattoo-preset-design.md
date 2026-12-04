# Desain Singkat: Preset Tato Japanese Irezumi (Greyscale)

**Tanggal:** 2026-12-04  
**Status:** Disetujui

## Tujuan & Alasan
Memasang set tato bergaya Jepang (*irezumi* hitam-abu) seperti foto lampiran secara rapi dan bebas tumpang tindih ke MyCAREER aktif, sekaligus menyimpannya sebagai preset 1-klik di mod karena tab Tato saat ini hanya menyediakan input koordinat manual tanpa *live GUI*.

## Target (Goals), Bukan Target (Non-Goals), & Anti-Target
- **Target:**
  1. Menyediakan preset `japanese_irezumi_greyscale` (27 slot) berisi komposisi tato Jepang *greyscale* (aset asli NBA 2K17) untuk **Dada + Perut** (`chest`), **Punggung** (`back`), **Kedua Lengan Penuh** (`left_arm`, `right_arm`), dan **Leher** (`head_neck`).
  2. Setiap koordinat `(x, y, scale, rotation)` diverifikasi secara matematis memakai kuantisasi `int8` game (`floor(v * 127.5 - 0.5) -> (q + 1) / 127.5`), proyeksi UV compositor (`0x140a5c000` / `0x140a9e340..0x140a9ef50`), dan *bounding box* alpha DXT5 `.dds` asli sehingga tidak saling bertumpuk dan tidak melewati batas area kulit/bungkus depan-belakang (`x in [-0.47, +0.47]` untuk `chest`/`back`).
  3. Menyediakan tombol **1-Klik Apply** di tab **Tattoos** Web Studio (`GET /api/tattoos/presets`, `POST /api/tattoos/presets/apply`) dan perintah CLI (`nba2k17_mod.py tattoos preset list|apply`).
  4. Backup save `remote/` terlebih dulu sebelum menyuntikkan preset ke MyCAREER yang sedang aktif agar segera tampil di game.
- **Bukan Target:** Mengubah `dinput8.dll` (`mod_src/`), menambah kanvas pratinjau 2D interaktif, atau menato area kaki (`left_leg`/`right_leg`).
- **Anti-Target:** Tato saling tumpang tindih, terpotong ke area wajah atau membungkus dari dada ke punggung, merusak slot animasi/aksesori/sepatu, atau menambah dependensi di luar Python 3 stdlib.

## Batasan Teknis
- Python 3.10+ stdlib saja (tanpa paket eksternal).
- Tidak memodifikasi `mod_src/` atau memaksa menghentikan proses `NBA2K17` maupun `nba2k17_mod.py ui` yang sedang berjalan.
- Memakai protokol IPC atomik (`tattoo_clear` dan `tattoo_inject`) ke `dinput8.dll`.

## Pendekatan yang Dipertimbangkan
- **A (Dipilih) — Preset Tato 1-Klik di Mod + Pasang Langsung:** Menyelesaikan kebutuhan saat ini secara presisi sekaligus menyediakan tombol preset di Web Studio & perintah CLI untuk pemasangan ulang 1 klik kapan saja.
- **B — Suntik Langsung Saja:** Nol perubahan kode, tetapi tidak dapat dipasang ulang 1 klik jika tato terhapus.
- **C — Pendekatan A + Kanvas 2D UV Preview:** Lingkup jauh lebih besar dari kebutuhan saat ini.

## Cakupan Komposisi & Perubahan Kode
- **Komposisi 27 Slot (`japanese_irezumi_greyscale`):**
  - `chest` (7 slot): `Hannya 2` (`#128`) dada atas, `Peony` (`#170`) tengah dada, `Japanese Demon 4` (`#145`) & `Chrysanthemum` (`#80`) dada kiri/kanan, `Dragon 1` (`#86`) perut tengah, `Snake 1` (`#192`) & `Oni 1` (`#157`) rusuk/perut kiri-kanan.
  - `back` (6 slot): `Dragon 2` (`#88`) punggung atas-tengah, `Chrysanthemum` (`#80`) & `Peony` (`#170`) bahu belakang kiri/kanan, `Japanese Demon 5` (`#147`) punggung bawah, `Tiger 1` (`#203`) & `Oni 4` (`#162`) pinggang belakang kiri-kanan.
  - `left_arm` (6 slot): `Dragon Sleeve 1` (`#94`), `Hannya 1` (`#126`), `Dragon 3` (`#90`), `Oni 3` (`#161`), `Dragon Sleeve 1` (`#94`), `Snake 2` (`#194`) dalam 3 tingkat vertikal × sisi luar & dalam.
  - `right_arm` (6 slot): `Dragon Sleeve 1` (`#94`), `Hannya 3` (`#130`), `Tiger 3` (`#207`), `Dragon 3` (`#90`), `Dragon Sleeve 1` (`#94`), `Oni 2` (`#159`) dalam 3 tingkat vertikal × sisi luar & dalam.
  - `head_neck` (2 slot): `Rose 2` (`#230`) & `Rose 1` (`#174`) di sisi kiri/kanan pangkal leher.
- **File Baru:** `mod_cli/tattoo_presets.py`, `tests/test_tattoo_presets.py`.
- **File Diperbarui:** `nba2k17_mod.py`, `mod_cli/web_ui.py`, `tests/test_catalog_and_cli.py`, `tests/test_web_ui.py`.
