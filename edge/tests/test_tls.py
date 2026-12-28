import ssl

from corridor_edge.stream.reader import tls_context


def test_missing_intermediate_is_trusted_and_verification_stays_on():
    context = tls_context()
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname
    names = {dict(x[0] for x in ca["subject"])["commonName"] for ca in context.get_ca_certs()
             if any(x[0][0] == "commonName" for x in ca["subject"])}  # fmt: skip
    assert "RapidSSL TLS RSA CA G1" in names
