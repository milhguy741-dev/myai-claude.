# Release notes & signing
Version 0.1.0 (`buildozer.spec`: `version`). Change `package.domain` first.
Signing (keep keystore private, never commit it):
`keytool -genkey -v -keystore myai.keystore -alias myai -keyalg RSA -keysize 2048 -validity 10000`
Set env `P4A_RELEASE_KEYSTORE`, `P4A_RELEASE_KEYALIAS`, `P4A_RELEASE_KEYSTORE_PASSWD`, `P4A_RELEASE_KEYALIAS_PASSWD`, then `buildozer android release`. Store these as GitHub Actions secrets for CI. No Play Store approval or compliance is claimed.
