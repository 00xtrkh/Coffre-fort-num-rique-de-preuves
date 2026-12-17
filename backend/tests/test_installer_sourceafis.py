"""Tests réseau simulés du téléchargement SourceAFIS."""

import hashlib
import io
import os
import stat
from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import format_datetime
from urllib.error import HTTPError

import pytest

from scripts import installer_sourceafis


class ReponseHTTP:
    def __init__(self, contenu: bytes):
        self._flux = io.BytesIO(contenu)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self._flux.close()

    def read(self) -> bytes:
        return self._flux.read()


def _http_error(code: int, retry_after: str | None = None) -> HTTPError:
    entetes = Message()
    if retry_after is not None:
        entetes["Retry-After"] = retry_after
    return HTTPError("https://maven.invalid/file", code, f"HTTP {code}", entetes, io.BytesIO())


def _configurer_reponses(monkeypatch, reponses):
    appels = []

    def ouvrir(requete, *, timeout):
        appels.append((requete.full_url, timeout))
        resultat = reponses.pop(0)
        if isinstance(resultat, BaseException):
            raise resultat
        return resultat

    monkeypatch.setattr(installer_sourceafis.urllib.request, "urlopen", ouvrir)
    return appels


def test_telecharger_reussit_a_la_premiere_tentative(monkeypatch):
    appels = _configurer_reponses(monkeypatch, [ReponseHTTP(b"jar")])
    attentes = []
    monkeypatch.setattr(installer_sourceafis.time, "sleep", attentes.append)

    assert installer_sourceafis._telecharger("https://maven.invalid/file") == b"jar"
    assert len(appels) == 1
    assert appels[0][1] == installer_sourceafis.TIMEOUT_RESEAU
    assert attentes == []


def test_telecharger_reessaie_apres_http_429(monkeypatch):
    appels = _configurer_reponses(
        monkeypatch,
        [_http_error(429), ReponseHTTP(b"jar")],
    )
    attentes = []
    monkeypatch.setattr(installer_sourceafis.time, "sleep", attentes.append)

    assert installer_sourceafis._telecharger("https://maven.invalid/file") == b"jar"
    assert len(appels) == 2
    assert attentes == [1]


def test_telecharger_reessaie_apres_http_503(monkeypatch):
    appels = _configurer_reponses(
        monkeypatch,
        [_http_error(503), ReponseHTTP(b"jar")],
    )
    attentes = []
    monkeypatch.setattr(installer_sourceafis.time, "sleep", attentes.append)

    assert installer_sourceafis._telecharger("https://maven.invalid/file") == b"jar"
    assert len(appels) == 2
    assert attentes == [1]


def test_telecharger_respecte_retry_after(monkeypatch):
    _configurer_reponses(
        monkeypatch,
        [_http_error(429, retry_after="7"), ReponseHTTP(b"jar")],
    )
    attentes = []
    monkeypatch.setattr(installer_sourceafis.time, "sleep", attentes.append)

    assert installer_sourceafis._telecharger("https://maven.invalid/file") == b"jar"
    assert attentes == [7]


def test_retry_after_accepte_aussi_une_date_http(monkeypatch):
    maintenant = datetime(2026, 1, 1, tzinfo=UTC)

    class HorlogeFixe:
        @classmethod
        def now(cls, _fuseau):
            return maintenant

    monkeypatch.setattr(installer_sourceafis, "datetime", HorlogeFixe)
    erreur = _http_error(
        503,
        retry_after=format_datetime(maintenant + timedelta(seconds=9), usegmt=True),
    )

    assert installer_sourceafis._delai_retry(erreur, tentative=1) == 9


def test_telecharger_echoue_apres_le_nombre_maximal_de_tentatives(monkeypatch):
    appels = _configurer_reponses(
        monkeypatch,
        [_http_error(503) for _ in range(installer_sourceafis.MAX_TENTATIVES)],
    )
    attentes = []
    monkeypatch.setattr(installer_sourceafis.time, "sleep", attentes.append)

    with pytest.raises(HTTPError) as erreur:
        installer_sourceafis._telecharger("https://maven.invalid/file")

    assert erreur.value.code == 503
    assert len(appels) == installer_sourceafis.MAX_TENTATIVES
    assert len(attentes) == installer_sourceafis.MAX_TENTATIVES - 1
    assert attentes == [1, 2, 4, 8]


def test_installer_refuse_un_jar_dont_le_checksum_est_incorrect(monkeypatch, tmp_path):
    bibliotheques = [("org.example", "demo", "1.0")]
    monkeypatch.setattr(installer_sourceafis, "BIBLIOTHEQUES", bibliotheques)
    monkeypatch.setattr(installer_sourceafis, "DEPOT", "https://maven.invalid/maven2")

    def telecharger(url):
        if url.endswith(".sha256"):
            return ("0" * 64).encode("ascii")
        return b"jar-corrompu"

    monkeypatch.setattr(installer_sourceafis, "_telecharger", telecharger)
    cible = tmp_path / "demo-1.0.jar"

    assert installer_sourceafis.installer(tmp_path) == 1
    assert not cible.exists()
    assert list(tmp_path.iterdir()) == []


def test_installer_conserve_un_jar_present_et_valide_sans_retelecharger_le_jar(
    monkeypatch, tmp_path
):
    contenu = b"jar-deja-valide"
    digest = hashlib.sha256(contenu).hexdigest()
    url_jar = "https://maven.invalid/maven2/org/example/demo/1.0/demo-1.0.jar"
    monkeypatch.setattr(
        installer_sourceafis,
        "BIBLIOTHEQUES",
        [("org.example", "demo", "1.0")],
    )
    monkeypatch.setattr(installer_sourceafis, "DEPOT", "https://maven.invalid/maven2")
    cible = tmp_path / "demo-1.0.jar"
    cible.write_bytes(contenu)
    appels = []

    def telecharger(url):
        appels.append(url)
        if url == f"{url_jar}.sha256":
            return digest.encode("ascii")
        raise AssertionError("Le JAR déjà valide ne doit pas être retéléchargé")

    monkeypatch.setattr(installer_sourceafis, "_telecharger", telecharger)

    assert installer_sourceafis.installer(tmp_path) == 0
    assert appels == [f"{url_jar}.sha256"]
    assert cible.read_bytes() == contenu


def test_installer_utilise_sha1_seulement_si_sha256_absent(monkeypatch, tmp_path):
    contenu = b"jar-publie-avec-sha1"
    digest = hashlib.sha1(contenu).hexdigest()
    url_jar = "https://maven.invalid/maven2/org/example/demo/1.0/demo-1.0.jar"
    monkeypatch.setattr(
        installer_sourceafis,
        "BIBLIOTHEQUES",
        [("org.example", "demo", "1.0")],
    )
    monkeypatch.setattr(installer_sourceafis, "DEPOT", "https://maven.invalid/maven2")
    appels = []

    def telecharger(url):
        appels.append(url)
        if url == f"{url_jar}.sha256":
            raise HTTPError(url, 404, "Not Found", Message(), io.BytesIO())
        if url == f"{url_jar}.sha1":
            return digest.encode("ascii")
        if url == url_jar:
            return contenu
        raise AssertionError(f"URL inattendue : {url}")

    monkeypatch.setattr(installer_sourceafis, "_telecharger", telecharger)

    assert installer_sourceafis.installer(tmp_path) == 0
    assert appels == [f"{url_jar}.sha256", f"{url_jar}.sha1", url_jar]
    assert (tmp_path / "demo-1.0.jar").read_bytes() == contenu
    assert list(tmp_path.iterdir()) == [tmp_path / "demo-1.0.jar"]


@pytest.mark.skipif(os.name == "nt", reason="Les permissions POSIX ne sont pas appliquées sous Windows")
def test_installer_rend_les_jars_lisibles_par_l_utilisateur_applicatif(monkeypatch, tmp_path):
    contenu = b"jar-lisible"
    digest = hashlib.sha256(contenu).hexdigest()
    url_jar = "https://maven.invalid/maven2/org/example/demo/1.0/demo-1.0.jar"
    monkeypatch.setattr(
        installer_sourceafis,
        "BIBLIOTHEQUES",
        [("org.example", "demo", "1.0")],
    )
    monkeypatch.setattr(installer_sourceafis, "DEPOT", "https://maven.invalid/maven2")

    def telecharger(url):
        if url == f"{url_jar}.sha256":
            return digest.encode("ascii")
        if url == url_jar:
            return contenu
        raise AssertionError(f"URL inattendue : {url}")

    monkeypatch.setattr(installer_sourceafis, "_telecharger", telecharger)

    assert installer_sourceafis.installer(tmp_path) == 0
    cible = tmp_path / "demo-1.0.jar"
    assert cible.read_bytes() == contenu
    assert stat.S_IMODE(cible.stat().st_mode) == 0o644

    # Un JAR déjà valide mais resté en 0600 (ancienne installation) est réparé.
    cible.chmod(0o600)
    assert installer_sourceafis.installer(tmp_path) == 0
    assert stat.S_IMODE(cible.stat().st_mode) == 0o644
