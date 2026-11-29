from bank_djago.core.pinjaman import Pinjaman
from datetime import date

class TestHItungDenda:

    def test_hitung_denda_nol_saat_jatuh_tempo(self):

        pinjaman = Pinjaman(
            pemilik=None,
            rekening=None,
            nominal_pinjaman=10_000_000,
            bunga=0.12,
            tenor=12,
            id=3,
        )

        pinjaman.cicilan_tetap = 888_848
        pinjaman.tanggal_jatuh_tempo = date(2026, 9, 18)

        denda = pinjaman.hitung_denda(hari_ini=date(2026, 9, 18))

        assert denda == 0

    def test_hitung_denda_nol_satu_hari_sebelum_jatuh_tempo(self):
        pinjaman = Pinjaman(
            pemilik=None,
            rekening=None,
            nominal_pinjaman=10_000_000,
            bunga=0.12,
            tenor=12,
            id=3,
        )

        pinjaman.cicilan_tetap = 888_848
        pinjaman.tanggal_jatuh_tempo = date(2026, 9, 18)

        denda = pinjaman.hitung_denda(hari_ini=date(2026, 9, 17))

        assert denda == 0

    def test_hitung_denda_nol_satu_hari_setelah_jatuh_tempo(self):

        pinjaman = Pinjaman(
            pemilik=None,
            rekening=None,
            nominal_pinjaman=10_000_000,
            bunga=0.12,
            tenor=12,
            id=3,
        )

        pinjaman.cicilan_tetap = 888_848
        pinjaman.tanggal_jatuh_tempo = date(2026, 9, 18)

        denda = pinjaman.hitung_denda(hari_ini=date(2026, 9, 19))

        assert denda == 0

    def test_hitung_denda_nol_saat_masa_toleransi_tepat_7_hari(self):

        pinjaman = Pinjaman(
            pemilik=None,
            rekening=None,
            nominal_pinjaman=10_000_000,
            bunga=0.12,
            tenor=12,
            id=3,
        )

        pinjaman.cicilan_tetap = 888_848
        pinjaman.tanggal_jatuh_tempo = date(2026, 9, 18)

        denda = pinjaman.hitung_denda(hari_ini=date(2026, 9, 25))

        assert denda == 0

    def test_hitung_denda_saat_masa_toleransi_berakhir(self):

        pinjaman = Pinjaman(
            pemilik=None,
            rekening=None,
            nominal_pinjaman=1_000_000,
            bunga=0.12,
            tenor=12,
            id=3,
        )

        pinjaman.cicilan_tetap = 888_848
        pinjaman.tanggal_jatuh_tempo = date(2026, 9, 18)

        denda = pinjaman.hitung_denda(hari_ini=date(2026, 9, 29))

        assert denda != 0
