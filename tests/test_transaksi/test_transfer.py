import pytest, datetime
from bank_djago.services.transaksi.transaksi_service import TransaksiService
from bank_djago.services.exceptions import PinTidakCocok, RekeningTerkunci, InputTidakValid, StatusTidakValid, RekeningTidakDitemukan
from bank_djago.penyimpanan.loaders.rekening_loaders import RekeningLoader
from bank_djago.penyimpanan.repositories.rekening_repository import RekeningRepository
from bank_djago.services.rekening.rekening_service import RekeningService

from bank_djago.utils.utility import JenisTransaksi
class TestTransfer:


    @staticmethod
    def _ambil_snapshot_transfer(
            koneksi,
            norek_pengirim,
            norek_penerima
    ):
        return {
            "saldo_pengirim": koneksi.execute(
                """
                SELECT saldo
                FROM rekening
                WHERE norek = ?
                """,
                (norek_pengirim,)
            ).fetchone()["saldo"],

            "saldo_penerima": koneksi.execute(
                """
                SELECT saldo
                FROM rekening
                WHERE norek = ?
                """,
                (norek_penerima,)
            ).fetchone()["saldo"],

            "riwayat_pengirim": koneksi.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COUNT(DISTINCT transaksi_id) AS total_id,
                    MAX(transaksi_id) AS id_transaksi
                FROM riwayat
                WHERE norek = ? AND jenis = 'transfer saldo'
                """,
                (norek_pengirim,)
            ).fetchone(),

            "riwayat_penerima": koneksi.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COUNT(DISTINCT transaksi_id) AS total_id,
                    MAX(transaksi_id) AS id_transaksi
                FROM riwayat
                WHERE norek = ? AND jenis = 'terima saldo'
                """,
                (norek_penerima,)
            ).fetchone(),

            "audit_pengirim": koneksi.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COUNT(DISTINCT transaksi_id) AS total_id,
                    MAX(transaksi_id) AS id_transaksi
                FROM audit
                WHERE norek = ? AND aksi = 'transfer_keluar'
                """,
                (norek_pengirim,)
            ).fetchone(),

            "audit_penerima": koneksi.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COUNT(DISTINCT transaksi_id) AS total_id,
                    MAX(transaksi_id) AS id_transaksi
                FROM audit
                WHERE norek = ? AND aksi = 'penerimaan_transfer'
                """,
                (norek_penerima,)
            ).fetchone(),

            "transaksi": koneksi.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COUNT(DISTINCT id) AS total_id,
                    MAX(id) AS id_transaksi
                FROM transaksi
                WHERE norek_sumber = ?
                  AND norek_tujuan = ?
                  AND jenis = ?
                """,
                (
                    norek_pengirim,
                    norek_penerima,
                    JenisTransaksi.TRANSFER.value
                )
            ).fetchone()
        }

    @staticmethod
    def _kwargs_valid(data_pengirim, data_penerima):
        return {
            'norek_pengirim':data_pengirim['norek'],
            'nik_masuk':data_pengirim['nik'],
            'norek_penerima': data_penerima['norek'],
            'pin':data_pengirim['pin'],
            'nominal' : 1_000_000

        }
    def test_transfer_happy_path(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
    ):

        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        norek_pengirim = kwargs['norek_pengirim']
        norek_penerima = kwargs['norek_penerima']
        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_penerima=norek_penerima, norek_pengirim=norek_pengirim)
        pajak = 2_000
        total = pajak + kwargs['nominal']

        TransaksiService.transfer(
            **kwargs
        )

        hasil = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)


        assert hasil["saldo_pengirim"] == (
                snapshot["saldo_pengirim"] - total
        )

        assert hasil["saldo_penerima"] == (
                snapshot["saldo_penerima"] + kwargs['nominal']
        )

        for key in (
                "riwayat_pengirim",
                "riwayat_penerima",
                "audit_pengirim",
                "audit_penerima",
                "transaksi"
        ):
            assert hasil[key]["total"] == (
                    snapshot[key]["total"] + 1
            )

        id_transaksi = hasil["transaksi"]["id_transaksi"]

        for key in (
                "riwayat_pengirim",
                "riwayat_penerima",
                "audit_pengirim",
                "audit_penerima"
        ):
            assert hasil[key]["id_transaksi"] == id_transaksi
            assert hasil[key]["total_id"] == 1



    def test_transfer_dengan_limit_tak_terbatas(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
    ):



        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        norek_pengirim = kwargs['norek_pengirim']
        norek_penerima = kwargs['norek_penerima']

        koneksi_test.execute(
            "UPDATE rekening SET saldo = 250_000_000, level = 4 WHERE norek = ?",
            (norek_pengirim,),
        )

        koneksi_test.commit()

        # limit_sisa_rekening = koneksi_test.execute(
        #     "SELECT limit_sisa FROM rekening WHERE norek = ?", (norek_pengirim,)
        # ).fetchone()
        # assert limit_sisa_rekening["limit_sisa"] is None

        rekening_pengirim = RekeningLoader.muat_rekening(
            norek=norek_pengirim, koneksi=koneksi_test
        )

        pajak = rekening_pengirim.pajak
        total = kwargs['nominal'] + pajak

        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_penerima=norek_penerima, norek_pengirim=norek_pengirim)

        TransaksiService.transfer(
            **kwargs
        )

        hasil = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)

        assert hasil["saldo_pengirim"] == (
                snapshot["saldo_pengirim"] - total
        )

        assert hasil["saldo_penerima"] == (
                snapshot["saldo_penerima"] + kwargs['nominal']
        )

        for key in (
                "riwayat_pengirim",
                "riwayat_penerima",
                "audit_pengirim",
                "audit_penerima",
                "transaksi"
        ):
            assert hasil[key]["total"] == (
                    snapshot[key]["total"] + 1
            )

        id_transaksi = hasil["transaksi"]["id_transaksi"]

        for key in (
                "riwayat_pengirim",
                "riwayat_penerima",
                "audit_pengirim",
                "audit_penerima"
        ):
            assert hasil[key]["id_transaksi"] == id_transaksi
            assert hasil[key]["total_id"] == 1





    def test_transfer_dengan_nominal_pas_dengan_saldo_minimum(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
    ):

        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        norek_penerima = kwargs['norek_penerima']
        norek_pengirim = kwargs['norek_pengirim']

        rekening_pengirim = RekeningLoader.muat_rekening(norek=norek_pengirim, koneksi=koneksi_test)
        nominal = rekening_pengirim.saldo - rekening_pengirim.saldosetor_min
        kwargs['nominal'] = nominal
        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)


        with pytest.raises(StatusTidakValid) as info_error:

            TransaksiService.transfer(
                **kwargs
            )

        assert self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima) == snapshot
        assert "Saldo Anda tidak cukup" in str(info_error.value)

    @pytest.mark.parametrize(
        "kwargs_salah, exception, potongan_pesan",
        [
            (
                {"norek_pengirim": "4" * 16},
                RekeningTidakDitemukan,
                "Rekening tidak terdaftar",
            ),
            (
                {"nik_masuk": "2" * 16},
                RekeningTidakDitemukan,
                "Rekening tidak terdaftar",
            ),
            (
                {"norek_penerima": "0" * 16},
                RekeningTidakDitemukan,
                "Rekening penerima tidak terdaftar",
            ),
        ],
        ids=["pengirim_tidak_ada", "nik_salah", "penerima_tidak_ada"],
    )
    def test_transfer_dengan_identitas_tidak_valid(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
        kwargs_salah,
        exception,
        potongan_pesan,
    ):



        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        norek_pengirim = siapkan_data_rekening_dan_nasabah['norek']
        norek_penerima = siapkan_data_rekening_penerima['norek']

        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)


        kwargs.update(kwargs_salah)

        with pytest.raises(exception) as info_error:
            TransaksiService.transfer(**kwargs)


        assert self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima) == snapshot
        assert potongan_pesan in str(info_error.value)

    @pytest.mark.parametrize(
        "peran, status, exception, pesan_error",
        [
            ("pengirim", "blokir", StatusTidakValid, " Anda saat ini sedang"),
            ("pengirim", "tutup", StatusTidakValid, " Anda saat ini sedang"),
            ("penerima", "blokir", StatusTidakValid, "Rekening penerima saat ini"),
            ("penerima", "tutup", StatusTidakValid, "Rekening penerima saat ini"),
        ],
    )
    def test_transfer_dengan_status_rekeninng_pengirim_atau_penerima_tidak_valid(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
        pesan_error,
        peran,
        status,
        exception,
    ):

        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        norek_pengirim = kwargs['norek_pengirim']
        norek_penerima = kwargs['norek_penerima']

        norek_yang_diubah = {"pengirim": norek_pengirim, "penerima": norek_penerima}

        norek_sesi_sekarang = norek_yang_diubah[peran]

        koneksi_test.execute(
            "UPDATE rekening SET status = ? WHERE norek = ?",
            (status, norek_sesi_sekarang),
        )

        koneksi_test.commit()

        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)


        with pytest.raises(exception) as info_error:
            TransaksiService.transfer(
                **kwargs
            )



        assert self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima) == snapshot
        assert pesan_error in str(info_error.value)


    def test_transfer_ke_rekening_sendiri(
        self, koneksi_test, siapkan_data_rekening_dan_nasabah, siapkan_data_rekening_penerima
    ):

        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        kwargs['norek_penerima'] = kwargs['norek_pengirim']
        norek_penerima = siapkan_data_rekening_penerima['norek']
        norek_pengirim = kwargs['norek_pengirim']

        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)


        with pytest.raises(InputTidakValid) as info_error:
            TransaksiService.transfer(
                **kwargs
            )


        assert self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima) == snapshot
        assert "Tidak dapat transfer" in str(info_error.value)

    def test_transfer_dengan_limit_harian_habis_atau_tidak_cukup(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
    ):

        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        norek_pengirim = kwargs['norek_pengirim']
        norek_penerima = kwargs['norek_penerima']
        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)


        rekening_pengirim = RekeningLoader.muat_rekening(
            norek=norek_pengirim, koneksi=koneksi_test
        )

        nominal = rekening_pengirim.limit_sisa + 1


        kwargs['nominal'] = nominal

        with pytest.raises(StatusTidakValid) as info_error:
            TransaksiService.transfer(
                **kwargs
            )


        assert self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_penerima=norek_penerima, norek_pengirim=norek_pengirim) == snapshot
        assert "untuk melakukan transfer" in str(info_error.value)

    def test_transfer_dengan_nominal_pas_limit_harian(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
    ):



        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        norek_pengirim = kwargs['norek_pengirim']
        norek_penerima = kwargs['norek_penerima']
        rekening_pengirim = RekeningLoader.muat_rekening(norek=norek_pengirim, koneksi=koneksi_test)
        kwargs['nominal'] = rekening_pengirim.limit_harian
        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_penerima=norek_penerima, norek_pengirim=norek_pengirim)
        pajak = rekening_pengirim.pajak
        total = pajak + kwargs['nominal']

        TransaksiService.transfer(
            **kwargs
        )

        hasil = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)
        limit_sisa_pengirim = koneksi_test.execute(
            "SELECT limit_sisa FROM rekening WHERE norek = ?", (norek_pengirim,)
        ).fetchone()['limit_sisa']

        assert limit_sisa_pengirim == 0

        assert hasil["saldo_pengirim"] == (
                snapshot["saldo_pengirim"] - total
        )

        assert hasil["saldo_penerima"] == (
                snapshot["saldo_penerima"] + kwargs['nominal']
        )

        for key in (
                "riwayat_pengirim",
                "riwayat_penerima",
                "audit_pengirim",
                "audit_penerima",
                "transaksi"
        ):
            assert hasil[key]["total"] == (
                    snapshot[key]["total"] + 1
            )

        id_transaksi = hasil["transaksi"]["id_transaksi"]

        for key in (
                "riwayat_pengirim",
                "riwayat_penerima",
                "audit_pengirim",
                "audit_penerima"
        ):
            assert hasil[key]["id_transaksi"] == id_transaksi
            assert hasil[key]["total_id"] == 1

    def test_transfer_hingga_mencapai_minimal_saldo(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
    ):

        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        norek_pengirim = kwargs['norek_pengirim']
        norek_penerima = kwargs['norek_penerima']
        koneksi_test.execute(
            "UPDATE rekening SET limit_sisa = ? WHERE norek = ?",
            (20_000_000, norek_pengirim),
        )
        koneksi_test.commit()

        rekening_pengirim = RekeningLoader.muat_rekening(
            norek=norek_pengirim, koneksi=koneksi_test
        )
        pajak = rekening_pengirim.pajak
        nominal = rekening_pengirim.saldo - (rekening_pengirim.saldosetor_min + pajak)
        kwargs['nominal'] = nominal
        total = pajak + nominal

        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)


        TransaksiService.transfer(
            **kwargs
        )

        hasil  = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)
        assert hasil["saldo_pengirim"] == (
                snapshot["saldo_pengirim"] - total
        )

        assert hasil["saldo_penerima"] == (
                snapshot["saldo_penerima"] + kwargs['nominal']
        )

        for key in (
                "riwayat_pengirim",
                "riwayat_penerima",
                "audit_pengirim",
                "audit_penerima",
                "transaksi"
        ):
            assert hasil[key]["total"] == (
                    snapshot[key]["total"] + 1
            )

        id_transaksi = hasil["transaksi"]["id_transaksi"]

        for key in (
                "riwayat_pengirim",
                "riwayat_penerima",
                "audit_pengirim",
                "audit_penerima"
        ):
            assert hasil[key]["id_transaksi"] == id_transaksi
            assert hasil[key]["total_id"] == 1



    def test_transfer_di_hari_berikutnya_mereset_limit(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
    ):

        nik = siapkan_data_rekening_dan_nasabah["nik"]
        norek_pengirim = siapkan_data_rekening_dan_nasabah["norek"]
        pin = siapkan_data_rekening_dan_nasabah["pin"]
        norek_penerima = siapkan_data_rekening_penerima["norek"]

        hari_ini = datetime.date.today()

        rekening_pengirim = RekeningLoader.muat_rekening(
            norek=norek_pengirim, koneksi=koneksi_test
        )
        nominal = 1_000_000
        pajak = rekening_pengirim.pajak

        saldo_pengirim_sebelum = RekeningRepository.ambil_saldo(
            norek=norek_pengirim, koneksi=koneksi_test
        )
        saldo_penerima_sebelum = RekeningRepository.ambil_saldo(
            norek=norek_penerima, koneksi=koneksi_test
        )

        TransaksiService.transfer(
            nik_masuk=nik,
            norek_pengirim=norek_pengirim,
            norek_penerima=norek_penerima,
            nominal=nominal,
            hari_ini=hari_ini,
            pin=pin,
        )

        rekening_pengirim = RekeningLoader.muat_rekening(
            norek=norek_pengirim, koneksi=koneksi_test
        )

        riwayat = koneksi_test.execute(
            "SELECT COUNT (*) FROM riwayat WHERE jenis = 'reset limit' AND norek = ?",
            (norek_pengirim,),
        ).fetchone()[0]

        assert riwayat == 0
        assert rekening_pengirim.limit_sisa == rekening_pengirim.limit_harian - nominal
        assert rekening_pengirim.reset == hari_ini

        hari_esok = hari_ini + datetime.timedelta(days=1)

        nominal_hari_kedua = 1_500_000

        TransaksiService.transfer(
            nik_masuk=nik,
            norek_pengirim=norek_pengirim,
            norek_penerima=norek_penerima,
            nominal=nominal_hari_kedua,
            hari_ini=hari_esok,
            pin=pin,
        )
        riwayat = koneksi_test.execute(
            "SELECT COUNT (*) FROM riwayat WHERE jenis = 'reset limit' AND norek = ?",
            (norek_pengirim,),
        ).fetchone()[0]

        saldo_pengirim = RekeningRepository.ambil_saldo(
            norek=norek_pengirim, koneksi=koneksi_test
        )
        saldo_penerima = RekeningRepository.ambil_saldo(
            norek=norek_penerima, koneksi=koneksi_test
        )

        rekening_pengirim = RekeningLoader.muat_rekening(
            norek=norek_pengirim, koneksi=koneksi_test
        )

        assert riwayat == 1
        assert (
            rekening_pengirim.limit_sisa
            == rekening_pengirim.limit_harian - nominal_hari_kedua
        )
        assert rekening_pengirim.reset == hari_esok
        assert saldo_pengirim == saldo_pengirim_sebelum - (
            nominal + nominal_hari_kedua + pajak * 2
        )
        assert saldo_penerima == saldo_penerima_sebelum + (nominal + nominal_hari_kedua)

    def test_transfer_lebih_dari_sekali_dalam_sehari(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
    ):

        nik = siapkan_data_rekening_dan_nasabah["nik"]
        norek_pengirim = siapkan_data_rekening_dan_nasabah["norek"]
        pin = siapkan_data_rekening_dan_nasabah["pin"]
        norek_penerima = siapkan_data_rekening_penerima["norek"]

        rekening_pengirim = RekeningLoader.muat_rekening(
            norek=norek_pengirim, koneksi=koneksi_test
        )
        hari_ini = datetime.date.today()
        pajak = rekening_pengirim.pajak
        saldo_pengirim_sebelum = RekeningRepository.ambil_saldo(
            norek=norek_pengirim, koneksi=koneksi_test
        )
        saldo_penerima_sebelum = RekeningRepository.ambil_saldo(
            norek=norek_penerima, koneksi=koneksi_test
        )

        nominal_pertama = 1_000_000
        limit_fresh = koneksi_test.execute(
            "SELECT limit_sisa FROM rekening WHERE norek = ?", (norek_pengirim,)
        ).fetchone()["limit_sisa"]
        TransaksiService.transfer(
            nik_masuk=nik,
            norek_pengirim=norek_pengirim,
            norek_penerima=norek_penerima,
            nominal=nominal_pertama,
            pin=pin
        )
        limit_putaran_pertama = koneksi_test.execute(
            "SELECT limit_sisa FROM rekening WHERE norek = ?", (norek_pengirim,)
        ).fetchone()["limit_sisa"]

        assert limit_putaran_pertama == limit_fresh - nominal_pertama

        nominal_kedua = 3_000_000
        TransaksiService.transfer(
            nik_masuk=nik,
            norek_pengirim=norek_pengirim,
            norek_penerima=norek_penerima,
            nominal=nominal_kedua,
            hari_ini=hari_ini,
            pin=pin,
        )

        limit_putaran_kedua = koneksi_test.execute(
            "SELECT limit_sisa FROM rekening WHERE norek = ?", (norek_pengirim,)
        ).fetchone()["limit_sisa"]

        assert limit_putaran_kedua == limit_putaran_pertama - nominal_kedua

        nominal_ketiga = limit_fresh - (nominal_pertama + nominal_kedua)
        assert nominal_ketiga >= 10_000
        TransaksiService.transfer(
            nik_masuk=nik,
            norek_pengirim=norek_pengirim,
            norek_penerima=norek_penerima,
            nominal=nominal_ketiga,
            hari_ini=hari_ini,
            pin=pin,
        )

        limit_putaran_ketiga = koneksi_test.execute(
            "SELECT limit_sisa FROM rekening WHERE norek = ?", (norek_pengirim,)
        ).fetchone()["limit_sisa"]

        assert limit_putaran_ketiga == limit_putaran_kedua - nominal_ketiga

        nominal_keempat = 10_000
        with pytest.raises(StatusTidakValid) as info_error:
            TransaksiService.transfer(
                nik_masuk=nik,
                norek_pengirim=norek_pengirim,
                norek_penerima=norek_penerima,
                nominal=nominal_keempat,
                hari_ini=hari_ini,
                pin=pin,
            )
        limit_putaran_keempat = koneksi_test.execute(
            "SELECT limit_sisa FROM rekening WHERE norek = ?", (norek_pengirim,)
        ).fetchone()["limit_sisa"]
        assert limit_putaran_keempat == 0
        print(f"pesan error : {info_error.value}")
        assert "Limit harian tidak cukup" in str(info_error.value)

        saldo_pengirim = RekeningRepository.ambil_saldo(
            norek=norek_pengirim, koneksi=koneksi_test
        )
        saldo_penerima = RekeningRepository.ambil_saldo(
            norek=norek_penerima, koneksi=koneksi_test
        )

        assert saldo_penerima == (
            saldo_penerima_sebelum + nominal_pertama + nominal_kedua + nominal_ketiga
        )
        assert saldo_pengirim == saldo_pengirim_sebelum - (
            nominal_pertama + nominal_kedua + nominal_ketiga + pajak * 3
        )





    def test_transfer_dengan_pin_salah_mencatat_percobaan_gagal(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
    ):
        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        norek_penerima = kwargs['norek_penerima']
        norek_pengirim = kwargs['norek_pengirim']
        kwargs['pin'] = '123457'

        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_penerima=norek_penerima, norek_pengirim=norek_pengirim)
        percobaan_sebelum = koneksi_test.execute(
            "SELECT percobaan_gagal FROM rekening WHERE norek = ?", (norek_pengirim,)
        ).fetchone()["percobaan_gagal"]
        assert percobaan_sebelum == 0

        with pytest.raises(PinTidakCocok) as info_error:
            TransaksiService.transfer(
                **kwargs
            )

        percobaan_sesudah = koneksi_test.execute(
            "SELECT percobaan_gagal FROM rekening WHERE norek = ?", (norek_pengirim,)
        ).fetchone()["percobaan_gagal"]

        assert percobaan_sesudah == 1
        assert self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima) == snapshot
        assert "PIN yang dimasukkan salah" in str(info_error.value)

    def test_transfer_rekening_terkunci_dengan_pin_benar(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
    ):

        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        norek_pengirim = kwargs['norek_pengirim']
        norek_penerima = kwargs['norek_penerima']


        waktu_kunci = (
            datetime.datetime.now() + datetime.timedelta(minutes=5)
        ).isoformat()
        koneksi_test.execute(
            "UPDATE rekening SET percobaan_gagal = 3, terkunci_sampai = ? WHERE norek = ?",
            (waktu_kunci, norek_pengirim),
        )
        koneksi_test.commit()


        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)

        with pytest.raises(RekeningTerkunci) as info_error:
            TransaksiService.transfer(
                **kwargs
            )

        waktu_kunci_sesudah = koneksi_test.execute(
            "SELECT terkunci_sampai FROM rekening WHERE norek = ?", (norek_pengirim,)
        ).fetchone()["terkunci_sampai"]


        assert waktu_kunci_sesudah == waktu_kunci
        assert self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima) == snapshot
        assert RekeningService.PESAN_REKENING_TERKUNCI in str(info_error.value)

    @pytest.mark.parametrize(
        "kwargs_salah, pesan_error",
        [
            pytest.param({"nik_masuk": None}, "NIK tidak boleh kosong", id="nik None"),
            pytest.param({"nik_masuk": ""}, "NIK tidak boleh kosong", id="nik kosong"),
            pytest.param({"nik_masuk": " "}, "NIK tidak boleh kosong", id="nik spasi"),
            pytest.param(
                {
                    "nik_masuk": "12345ewdt",
                },
                "NIK tidak boleh mengandung huruf",
                id="nik ada huruf",
            ),
            pytest.param(
                {"nik_masuk": "3" * 15},
                "Jumlah digit NIK tidak valid",
                id="nik 15 digit",
            ),
            pytest.param(
                {"nik_masuk": "3" * 17},
                "Jumlah digit NIK tidak valid",
                id="nik 17 digit",
            ),
            pytest.param(
                {"norek_penerima": None},
                "Nomor rekening penerima tidak boleh kosong",
                id="penerima None",
            ),
            pytest.param(
                {"norek_penerima": ""},
                "Nomor rekening penerima tidak boleh kosong",
                id="penerima kosong",
            ),
            pytest.param(
                {"norek_penerima": " "},
                "Nomor rekening penerima tidak boleh kosong",
                id="penerima spasi",
            ),
            pytest.param(
                {"norek_penerima": "12345abcde123456"},
                "Nomor rekening penerima tidak boleh mengandung huruf",
                id="penerima ada huruf",
            ),
            pytest.param(
                {"norek_penerima": "2" * 15},
                "Jumlah digit nomor rekening penerima tidak valid",
                id="penerima 15 digit",
            ),
            pytest.param(
                {"norek_penerima": "2" * 17},
                "Jumlah digit nomor rekening penerima tidak valid",
                id="penerima 17 digit",
            ),
            pytest.param(
                {"norek_penerima": "SAMA_DENGAN_PENGIRIM"},
                "Tidak dapat transfer ke nomor rekening sendiri",
                id="penerima sama dengan pengirim",
            ),
            pytest.param({"pin": None}, "PIN tidak boleh kosong", id="pin None"),
            pytest.param(
                {"pin": "1234"}, "PIN harus berupa 6 digit angka", id="pin kurang"
            ),
            pytest.param(
                {"pin": "12345q"}, "PIN harus berupa 6 digit angka", id="pin ada huruf"
            ),
            # membuktikan urutan: cek murah sebelum PIN, jadi PIN salah tidak sempat dihitung
            pytest.param(
                {"norek_penerima": "123", "pin": "123457"},
                "Jumlah digit nomor rekening penerima tidak valid",
                id="penerima cacat dan pin salah",
            ),
            pytest.param({'nominal': -9999}, "Minimal transaksi adalah Rp10.000",id='nominal negatif'),
            pytest.param({'nominal': 9999}, "Minimal transaksi adalah Rp10.000",id='nominal kurang'),
            pytest.param({'nominal': True}, "Nominal tidak valid",id='nominal kurang')
        ],
    )
    def test_transfer_dengan_input_tidak_valid(
        self,
        koneksi_test,
        siapkan_data_rekening_dan_nasabah,
        siapkan_data_rekening_penerima,
        kwargs_salah,
        pesan_error,
    ):
        kwargs = self._kwargs_valid(data_pengirim=siapkan_data_rekening_dan_nasabah, data_penerima=siapkan_data_rekening_penerima)
        norek_pengirim = siapkan_data_rekening_dan_nasabah['norek']
        norek_penerima = siapkan_data_rekening_penerima['norek']
        kwargs.update(kwargs_salah)
        if kwargs["norek_penerima"] == "SAMA_DENGAN_PENGIRIM":
            kwargs["norek_penerima"] = norek_pengirim

        snapshot = self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima)

        with pytest.raises(InputTidakValid) as info_error:
            TransaksiService.transfer(**kwargs)

        percobaan_sesudah = koneksi_test.execute(
            "SELECT percobaan_gagal FROM rekening WHERE norek = ?", (norek_pengirim,)
        ).fetchone()["percobaan_gagal"]


        assert percobaan_sesudah == 0
        assert self._ambil_snapshot_transfer(koneksi=koneksi_test, norek_pengirim=norek_pengirim, norek_penerima=norek_penerima) == snapshot

        assert pesan_error in str(info_error.value)
