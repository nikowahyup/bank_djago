import pytest, datetime
from bank_djago.services.transaksi.transaksi_service import TransaksiService
from bank_djago.utils.utility import JenisTransaksi
from bank_djago.services.exceptions import InputTidakValid, StatusTidakValid, RekeningTerkunci, PinTidakCocok
from bank_djago.penyimpanan.loaders.rekening_loaders import RekeningLoader


class TestTarikTunai:

    @staticmethod
    def _ambil_snapshot_setor_tunai(
            koneksi, norek, jenis_riwayat, aksi_audit, jenis_transaksi
    ):
        return {
            "saldo": koneksi.execute(
                """
                SELECT saldo
                FROM rekening
                WHERE norek = ?
                """,
                (norek,)
            ).fetchone()["saldo"],

            "riwayat": koneksi.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COUNT(DISTINCT transaksi_id) AS total_id,
                    MAX(transaksi_id) AS id_transaksi
                FROM riwayat
                WHERE norek = ? AND jenis = ?
                """,
                (norek, jenis_riwayat)
            ).fetchone(),

            "audit": koneksi.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COUNT(DISTINCT transaksi_id) AS total_id,
                    MAX(transaksi_id) AS id_transaksi
                FROM audit
                WHERE norek = ? AND aksi = ?
                """,
                (norek, aksi_audit)
            ).fetchone(),

            "transaksi": koneksi.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COUNT(DISTINCT id) AS total_id,
                    MAX(id) AS id_transaksi
                FROM transaksi
                WHERE norek_sumber = ? AND jenis = ?
                """,
                (norek, jenis_transaksi)
            ).fetchone()
        }

    @staticmethod
    def _kwargs_valid(data):
        return {
            'nik_masuk':data['nik'],
            'norek':data['norek'],
            'pin':data['pin'],
            'nominal':100_000
        }
    def test_tarik_tunai_happy_path(
        self, koneksi_test, siapkan_data_rekening_dan_nasabah
    ):

        kwargs = self._kwargs_valid(siapkan_data_rekening_dan_nasabah)
        norek = kwargs['norek']

        snapshot_sebelum = self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang',aksi_audit='tarik_tunai',jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)


        TransaksiService.tarik_tunai(
            **kwargs
        )

        snapshot_sesudah = self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang',aksi_audit='tarik_tunai',jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)
        assert snapshot_sesudah['saldo'] == snapshot_sebelum['saldo'] - kwargs['nominal']
        assert snapshot_sesudah['riwayat']['total'] == snapshot_sebelum['riwayat']['total'] + 1
        assert snapshot_sesudah['audit']['total'] == snapshot_sebelum['audit']['total'] + 1
        assert snapshot_sesudah['transaksi']['total'] == snapshot_sebelum['transaksi']['total'] + 1

        assert snapshot_sesudah['audit']['id_transaksi'] == snapshot_sesudah['transaksi']['id_transaksi']
        assert snapshot_sesudah['riwayat']['id_transaksi'] == snapshot_sesudah['transaksi']['id_transaksi']

        assert snapshot_sesudah["riwayat"]["total_id"] == 1
        assert snapshot_sesudah["audit"]["total_id"] == 1
        assert snapshot_sesudah["transaksi"]["total_id"] == 1

    @pytest.mark.parametrize(
        "kwargs_salah,pesan_error",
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
                {"norek": None}, "Nomor rekening tidak boleh kosong", id="norek None"
            ),
            pytest.param(
                {"norek": "123456werqrq"},
                "Nomor rekening tidak boleh mengandung huruf",
                id="norek ada huruf",
            ),
            pytest.param(
                {"norek": ""}, "Nomor rekening tidak boleh kosong", id="norek kosong"
            ),
            pytest.param(
                {"norek": " "}, "Nomor rekening tidak boleh kosong", id="norek spasi"
            ),
            pytest.param(
                {"norek": "2" * 15},
                "Jumlah digit nomor rekening tidak valid",
                id="norek 15 digit",
            ),
            pytest.param(
                {"norek": "2" * 17},
                "Jumlah digit nomor rekening tidak valid",
                id="norek 17 digit",
            ),
            pytest.param({"nominal": "abc"}, "Nominal tidak valid", id="nominal huruf"),
            pytest.param({"nominal": None}, "Nominal tidak valid", id="nominal None"),
            pytest.param(
                {"nominal": 0}, "Minimal transaksi adalah Rp10.000", id="nominal 0"
            ),
            pytest.param(
                {"nominal": -9999},
                "Minimal transaksi adalah Rp10.000",
                id="nominal minus",
            ),
            pytest.param(
                {"nominal": 9999},
                "Minimal transaksi adalah Rp10.000",
                id="nominal kurang",
            ),
            pytest.param({"nominal": True}, "Nominal tidak valid", id='nominal boolean'),
            pytest.param({"pin": None}, "PIN tidak boleh kosong", id="pin None"),
            pytest.param({"pin": ""}, "PIN tidak boleh kosong", id="pin kosong"),
            pytest.param({"pin": " "}, "PIN tidak boleh kosong", id="pin spasi"),
            pytest.param(
                {"pin": "1234"}, "PIN harus berupa 6 digit angka", id="pin kurang"
            ),
            pytest.param(
                {"pin": "12345q"}, "PIN harus berupa 6 digit angka", id="pin ada huruf"
            ),
        ],
    )
    def test_tarik_tunai_dengan_input_tidak_valid(
        self, koneksi_test, siapkan_data_rekening_dan_nasabah, kwargs_salah, pesan_error
    ):

        norek = siapkan_data_rekening_dan_nasabah['norek']
        kwargs = self._kwargs_valid(data=siapkan_data_rekening_dan_nasabah)

        kwargs.update(kwargs_salah)

        snapshot = self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang', aksi_audit='tarik_tunai', jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)

        with pytest.raises(InputTidakValid) as info_error:
            TransaksiService.tarik_tunai(**kwargs)


        percobaan_gagal = koneksi_test.execute(
            "SELECT percobaan_gagal FROM rekening WHERE norek = ?", (norek,)
        ).fetchone()["percobaan_gagal"]






        assert percobaan_gagal == 0

        assert snapshot == self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang', aksi_audit='tarik_tunai', jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)
        assert pesan_error in str(info_error.value)

    @pytest.mark.parametrize("status_salah", ["blokir", "tutup"])
    def test_tarik_tunai_dengan_status_rekening_tidak_valid(
        self, koneksi_test, siapkan_data_rekening_dan_nasabah, status_salah
    ):
        kwargs = self._kwargs_valid(data=siapkan_data_rekening_dan_nasabah)
        norek = kwargs['norek']
        koneksi_test.execute(
            "UPDATE rekening SET status = ? WHERE norek = ?", (status_salah, norek)
        )
        koneksi_test.commit()

        snapshot = self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang', aksi_audit='tarik_tunai', jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)

        with pytest.raises(StatusTidakValid) as info_error:
            TransaksiService.tarik_tunai(
                **kwargs
            )

        assert snapshot == self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang', aksi_audit='tarik_tunai', jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)
        assert f"Rekening Anda saat ini sedang di{status_salah}" in str(
            info_error.value
        )

    def test_tarik_tunai_hingga_saldo_menyentuh_batas_minimal(
        self, koneksi_test, siapkan_data_rekening_dan_nasabah
    ):

        kwargs = self._kwargs_valid(data=siapkan_data_rekening_dan_nasabah)
        norek = kwargs['norek']
        rekening = RekeningLoader.muat_rekening(norek=norek, koneksi=koneksi_test)

        nominal = rekening.saldo - rekening.saldosetor_min
        kwargs['nominal'] = nominal

        snapshot_sebelum =  self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang',aksi_audit='tarik_tunai',jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)
        TransaksiService.tarik_tunai(
            **kwargs
        )

        snapshot_sesudah = self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang',aksi_audit='tarik_tunai',jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)
        assert snapshot_sesudah['saldo'] == snapshot_sebelum['saldo'] - kwargs['nominal']
        assert snapshot_sesudah['riwayat']['total'] == snapshot_sebelum['riwayat']['total'] + 1
        assert snapshot_sesudah['audit']['total'] == snapshot_sebelum['audit']['total'] + 1
        assert snapshot_sesudah['transaksi']['total'] == snapshot_sebelum['transaksi']['total'] + 1

        assert snapshot_sesudah['audit']['id_transaksi'] == snapshot_sesudah['transaksi']['id_transaksi']
        assert snapshot_sesudah['riwayat']['id_transaksi'] == snapshot_sesudah['transaksi']['id_transaksi']

        assert snapshot_sesudah["riwayat"]["total_id"] == 1
        assert snapshot_sesudah["audit"]["total_id"] == 1
        assert snapshot_sesudah["transaksi"]["total_id"] == 1



    def test_tarik_tunai_dengan_hingga_saldo_tidak_memenuhi_batas_minimal(
        self, koneksi_test, siapkan_data_rekening_dan_nasabah
    ):

        kwargs = self._kwargs_valid(data=siapkan_data_rekening_dan_nasabah)
        norek = kwargs['norek']

        rekening = RekeningLoader.muat_rekening(norek=norek, koneksi=koneksi_test)

        nominal = (rekening.saldo - rekening.saldosetor_min) + 1
        kwargs['nominal'] = nominal
        snapshot =  self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang',aksi_audit='tarik_tunai',jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)

        with pytest.raises(StatusTidakValid) as info_error:
            TransaksiService.tarik_tunai(
                **kwargs
            )


        assert snapshot ==  self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang',aksi_audit='tarik_tunai',jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)
        assert "saldo minimum jika Anda" in str(info_error.value)

    def test_tarik_tunai_dengan_pin_salah_menghitung_percobaan_gagal(
        self, koneksi_test, siapkan_data_rekening_dan_nasabah
    ):

        kwargs = self._kwargs_valid(data=siapkan_data_rekening_dan_nasabah)
        kwargs['pin'] = '123457'
        norek = kwargs['norek']

        snapshot =  self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang',aksi_audit='tarik_tunai',jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)

        percobaan_gagal_sebelum = koneksi_test.execute(
            "SELECT percobaan_gagal FROM rekening WHERE norek = ?", (norek,)
        ).fetchone()["percobaan_gagal"]

        assert percobaan_gagal_sebelum == 0
        with pytest.raises(PinTidakCocok) as info_error:
            TransaksiService.tarik_tunai(
                **kwargs
            )



        percobaan_gagal_sesudah = koneksi_test.execute(
            "SELECT percobaan_gagal FROM rekening WHERE norek = ?", (norek,)
        ).fetchone()["percobaan_gagal"]

        assert percobaan_gagal_sesudah == 1
        assert snapshot ==  self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang',aksi_audit='tarik_tunai',jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)
        assert "PIN yang dimasukkan salah" in str(info_error.value)

    def test_tarik_tunai_rekening_terkunci_setelah_tiga_kali_percobaan(
        self, koneksi_test, siapkan_data_rekening_dan_nasabah
    ):

        kwargs = self._kwargs_valid(data=siapkan_data_rekening_dan_nasabah)
        norek = kwargs['norek']

        waktu_kunci = (
            datetime.datetime.now() + datetime.timedelta(minutes=1)
        ).isoformat()
        koneksi_test.execute(
            "UPDATE rekening SET percobaan_gagal = 3, terkunci_sampai = ? WHERE norek = ?",
            (waktu_kunci, norek),
        )
        koneksi_test.commit()
        snapshot =  self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang',aksi_audit='tarik_tunai',jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)
        data_rekening = koneksi_test.execute("SELECT percobaan_gagal, terkunci_sampai FROM rekening WHERE norek = ?",(norek,)).fetchone()
        assert data_rekening['terkunci_sampai'] == waktu_kunci
        assert data_rekening['percobaan_gagal'] == 3

        with pytest.raises(RekeningTerkunci) as info_error:
            TransaksiService.tarik_tunai(
                **kwargs
            )



        data_rekening_sesudah = koneksi_test.execute("SELECT percobaan_gagal, terkunci_sampai FROM rekening WHERE norek = ?",(norek,)).fetchone()
        assert data_rekening_sesudah['terkunci_sampai'] == waktu_kunci
        assert data_rekening_sesudah['percobaan_gagal'] == 3

        assert data_rekening_sesudah['percobaan_gagal'] == 3
        assert data_rekening_sesudah['terkunci_sampai'] == waktu_kunci
        assert snapshot ==  self._ambil_snapshot_setor_tunai(koneksi=koneksi_test, norek=norek, jenis_riwayat='tarik uang',aksi_audit='tarik_tunai',jenis_transaksi=JenisTransaksi.TARIK_TUNAI.value)
        assert (
            "Rekening terkunci sementara karena terlalu banyak percobaan PIN salah"
            in str(info_error.value)
        )
