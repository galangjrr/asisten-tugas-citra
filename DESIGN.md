# Desain Asisten Tugas Citra

Diturunkan dari `gcnet/assets/DESIGN.md`: palet Tokyo Light dan Tokyo Night, font Nunito, tata letak tiga panel, serta ilustrasi kucing pastel. Nilai token hidup di `static/theme.css`. Beberapa warna digeser sedikit dari gcnet supaya teks lolos kontras 4.5 banding 1.

## Warna

| Token | Light | Dark | Pakai |
|---|---|---|---|
| `--color-canvas-bg` | `#eeeff4` | `#1a1b26` | latar halaman |
| `--color-surface-card` | `#fbfbfd` | `#24283b` | navbar, kartu, input |
| `--color-surface-subtle` | `#eeeff4` | `#1e2030` | wadah di dalam kartu |
| `--color-surface-soft` | `#e3e5ee` | `#2f3449` | tombol sekunder, badge, skeleton |
| `--color-surface-elevated` | `#fbfbfd` | `#2a2f45` | dialog dan menu |
| `--color-border-subtle` | `#d5d8e4` | `#343a55` | garis pembatas |
| `--color-border-default` | `#c3c7d6` | `#475078` | bingkai input |
| `--color-border-focus` | `#34548a` | `#7aa2f7` | cincin fokus keyboard |
| `--color-text-primary` | `#343b58` | `#c0caf5` | teks utama |
| `--color-text-secondary` | `#565c78` | `#9aa5ce` | teks pendukung, label |
| `--color-text-tertiary` | `#5d6380` | `#929dc6` | placeholder, metadata |
| `--color-rail` | `#e3e5ee` | `#16161e` | sidebar |
| `--color-accent-primary` | `#34548a` | `#7aa2f7` | tombol utama, tahap aktif, pilihan aktif |
| `--color-accent-primary-fg` | `#ffffff` | `#16161e` | teks di atas accent |
| `--color-accent-hover` | `#2a4473` | `#94b5fa` | hover tombol utama |
| `--color-accent-soft` | `#dfe5f1` | `#343e5d` | latar pilihan aktif dan hover baris |
| `--color-ok-bg` | `#e6ebe6` | `#2c3a3a` | latar status sukses |
| `--color-ok-border` | `#b9cdb1` | `#4d6549` | bingkai status sukses |
| `--color-ok-text` | `#3f6633` | `#9ece6a` | teks status sukses |
| `--color-ok` | `#4e7a3f` | `#9ece6a` | titik status, centang selesai |
| `--color-warn` | `#c58a1a` | `#e0af68` | status jeda Gemini |
| `--color-danger-bg` | `#f2e3e2` | `#412f3f` | latar galat |
| `--color-danger-border` | `#dfb3ad` | `#75475a` | bingkai galat |
| `--color-danger-text` | `#a42f1c` | `#f98a9f` | teks galat |

Accent hanya untuk aksi utama, posisi aktif, dan pilihan aktif. Hijau hanya untuk hal yang sudah selesai atau terverifikasi.

## Tipografi
- **UI:** Nunito dari `static/fonts/Nunito.ttf`, jadi tetap tampil tanpa internet. Bobot 600 untuk isian, 700 untuk label, 800 untuk judul.
- **Lembar naskah A4:** Newsreader, hanya di dalam `.paper`.
- **Skala:** 12, 13, 14, 16, 18, 24, dan 30 khusus sapaan Beranda. Tidak ada teks di bawah 12px.
- Tanpa label kecil huruf besar di atas judul dan tanpa nomor seksi hiasan.

## Tata letak
- **Sidebar 264px:** logo, tombol Tugas baru, pintasan Beranda, Tuton, dan Ruang Baca Virtual yang selalu ada untuk semua jenis tugas, pencarian, riwayat naskah per waktu seperti sesi chat, lalu tombol tema di bawah. Bisa ditutup. Di jendela 1100px ke bawah sidebar tertutup dan menumpang di atas panel utama saat dibuka.
- **Navbar 56px:** tombol sidebar, tahap Soal, Rujukan, Naskah, lalu status akun dan mesin tulis. Di Electron navbar sekaligus title bar, jadi tingginya harus sama dengan `TITLEBAR_HEIGHT` di `desktop/main.js`.
- **Panel utama:** isi pekerjaan maksimal 56rem, dengan kartu setelan 312 sampai 372px tepat di kanannya, dan keduanya dipusatkan di layar lebar. Tinggi kartu mengikuti isinya, tombol aksi utama selalu di bawah kartu.
- **Setelan Tahap 1:** baris hasil baca soal di atas, lalu sumber jawaban dan gaya bahasa sebagai pilihan pendek dengan satu baris keterangan untuk pilihan aktif. Setelan lain dilipat. Deteksi soal tidak menimpa pilihan yang sudah diubah sendiri.
- Kalau lebar panel utama di bawah 800px, kartu setelan turun ke bawah isi. Di Tahap 3 kartu aksi pindah ke atas naskah.

## Radius dan spasi
Kontrol 7px, kartu 10px, badge 20px. Spasi 4, 8, 12, 16, 20, 24. Kartu memakai garis tipis tanpa bayangan, bayangan hanya untuk menu, dialog, toast, dan lembar A4.

## Interaksi
- Hover mengubah warna latar, tekan mengecil ke 0.98, fokus keyboard selalu terlihat.
- Transisi 150ms. `prefers-reduced-motion` mematikan animasi.
- Empat status wajib: loading, kosong, error, sukses.
- Pesan galat menyebut apa yang gagal, penyebabnya, dan langkah berikutnya, dengan tombol coba lagi kalau bisa diulang. Merah untuk gagal, bingkai kuning untuk berhasil tapi perlu dicek. Toast hanya untuk kabar singkat, bukan galat yang butuh tindakan.

## Aset
- `static/brand/logo-mark.svg`: badge GC, di sidebar dan ikon tab.
- `static/img/hero-light.webp`, `hero-dark.webp`: potongan `lock-bg` dan `desktop-bg` gcnet, hanya di Beranda.
- `static/img/cat-study.webp`: saat naskah disusun. `static/img/cat-empty.webp`: status kosong.
