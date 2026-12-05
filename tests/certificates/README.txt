Throwaway certificates for the automatic tests only (test_certificate_sign_in.py).
They were made for this purpose, belong to no account and protect nothing.
test_certificate.pem   a certificate and its private key, in one file
certificate_only.pem   the certificate without its key
locked_key.pem         the certificate with its key locked by the password "testonly"
fingerprints.txt       the certificate's SHA-512, SHA-256 and SHA-1 fingerprints, from OpenSSL
