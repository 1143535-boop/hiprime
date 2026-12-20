# REV60 — detached distribution authentication

Optional dependency: cryptography (tested 46.0.4). Existing compiler and installer are unchanged. Sign the SHA-256 digest of the entire final archive, with the fixed domain prefix defined in release_signature.py, using Ed25519. This also covers the manifest and audit file. No production key or signature is included.

Publisher: generate and protect an Ed25519 PEM key outside the source tree; use sign_archive(Path(archive), Path(private_key), Path(signature), password=...) from compiler_lab.release_signature. Publish the public key fingerprint via an independent trusted channel. Never distribute the private key.

Recipient: use an independently trusted copy of the verifier and public key before extracting or running the archive. `python -m compiler_lab.release_signature archive.zip trusted-public.pem archive.sig` returns 0 only on successful verification. Keep the verified archive immutable until extraction. This does not enforce freshness, prevent rollback, certify the publisher's identity independently, or make extraction safe. No automatic installer policy is changed.

Finite evidence: 19 targeted tests passed; C217 five obligations proved, C220 H_PINNED_SIGNATURE survives. Full regression not completed. Publication and distribution rights remain pending.
